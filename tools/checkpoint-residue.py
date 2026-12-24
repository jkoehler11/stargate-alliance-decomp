#!/usr/bin/env python3
"""Where the checkpoint's runtime residue is constructed (PLAN 6.4, `docs/systems/CHECKPOINTS.md`).

A checkpoint exports between 114 and 245 objects; 664 of the nine files' 1,776 exports name an object their
mission's `.unr` also holds, and the rest -- **1,112 objects over 86 classes** -- are the runtime residue: ammo
piles, attachments, grenades, ragdoll params, replication infos. The loader constructs none of them (it rebuilds
the level's actor array from objects the package reader made, `docs/systems/CHECKPOINTS.md`, *Where the bind
happens*), so a rebuilt engine that has to restore one has to know what creates it. This tool answers that from
the shipped tree, class by class, with the *form* of the naming:

* `script-literal` -- a function body spells `class'<Class>'` and the statement that does is a `spawn(`, a
  `new`, or something else; the enclosing class and function are recorded;
* `script-cast` -- the class appears only as a `class<Type>` operand (an `IsA`, a cast), so the script names the
  type but never constructs it;
* `script-string` -- the class is named as text, `"Pkg.Class"`, which is how `GiveWeapon` and
  `DynamicLoadObject` take a class;
* `defaults` -- another class's `defaultproperties` block holds the reference, which is how a weapon names its
  ammo class and a `GameInfo` its replication-info class;
* `config` -- an `.ini`/`.int` section names it (a `config(...)` class's class still has to come from somewhere);
* `unnamed` -- nothing in the shipped tree names it, so the instance can only come from native code.

The census is not a proof of each instance's parent; it is the record of which names exist to be read, and the
object table carries the other half: the tag inside the same file that points at the object (holder class and
property), which is what a loader applies whether or not it builds the object.

    python3 tools/checkpoint-residue.py --dump DUMP/Stargate_SG-1_-_The_Alliance-2005-12-15 \\
        --scripts WORK/scripts --defaults WORK/defaults -o inventory
    python3 tools/checkpoint-residue.py --write-doc docs/systems/CHECKPOINTS.md
    python3 tools/checkpoint-residue.py --check-doc docs/systems/CHECKPOINTS.md

`--scripts` and `--defaults` are the two trees the repository already knows how to write, and neither belongs in
git (both are game-derived): `tools/pkg-script-text.py DUMP/System/*.u --all --write WORK/scripts` and
`tools/defaults-emit.py DUMP/System --emit WORK/defaults`. The nine shipped files and the seven maps they belong
to are the other inputs.
"""
import argparse
import collections
import csv
import glob
import importlib.util
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
from ue2pkg import Package  # noqa: E402

OBJECT_COLUMNS = ["file", "mission", "class", "object", "bytes", "tags", "refs_in", "holders"]
CLASS_COLUMNS = ["class", "package", "super", "objects", "files", "tags", "refs_in",
                 "holder_pairs", "literal_sites", "cast_sites", "string_sites", "defaults_sites",
                 "config_sites", "type_sites", "verdict", "call_sites", "names"]
BLOCK_MARK = ("<!-- generated:checkpoint-residue -->", "<!-- /generated:checkpoint-residue -->")


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(TOOLS, filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


cr = _load("checkpoint_refs", "checkpoint-refs.py")
ps = _load("prop_stream", "prop-stream.py")

CLASS_HEADER = re.compile(r"^\s*class\s+([A-Za-z_]\w*)\s*(?:extends\s+([A-Za-z_]\w*))?", re.M)
DECL = re.compile(r"^\s*(?:simulated\s+|native\s+|final\s+|latent\s+|exec\s+|static\s+|singular\s+)*"
                  r"(?:function|event|state|delegate)\s+(?:[A-Za-z_0-9<>., ]+?\s+)?([A-Za-z_]\w*)\s*[\(\{]")
LITERAL = re.compile(r"\bclass\s*'\s*([A-Za-z_]\w*)\s*'", re.I)
CAST = re.compile(r"\bclass\s*<\s*([A-Za-z_]\w*)\s*>", re.I)
QUOTED = re.compile(r"\"([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+)\"")
DEFAULTS_LITERAL = re.compile(r"\bclass\s*'\s*(?:[A-Za-z_]\w*\.)?([A-Za-z_]\w*)\s*'", re.I)
DEFAULTS_OBJECT = re.compile(r"\b([A-Za-z_]\w*)'\1[0-9A-Za-z_]*'")
INI_TOKEN = re.compile(r"[^A-Za-z0-9_]\"?'?")


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def write_csv(path, columns, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(columns)
        for row in rows:
            writer.writerow([row.get(c, "") for c in columns])


# ------------------------------------------------------------------ the script side

def scan_script(text):
    """`(form, container, function, line)` for every `class'X'`, `class<X>` and `"Pkg.X"` in one class text."""
    out = []
    depth = 0
    function = ""
    for number, line in enumerate(text.splitlines(), 1):
        match = DECL.match(line)
        if match and depth <= 1:
            function = match.group(1)
        low = line.lower()
        for literal in LITERAL.finditer(line):
            before = line[:literal.start()]
            if re.search(r"\bspawn\s*\(", before, re.I):
                form = "spawn"
            elif re.search(r"\bnew\b", before):
                form = "new"
            else:
                form = "other"
            out.append((form, function, number, literal.group(1)))
        for cast in CAST.finditer(line):
            out.append(("cast", function, number, cast.group(1)))
        for quoted in QUOTED.finditer(line):
            out.append(("string", function, number, quoted.group(1).split(".")[-1]))
        depth += line.count("{") - line.count("}")
        if depth < 0:
            depth = 0
    return out


TEXTS = {}


def script_index(directory):
    """`{class name: [(form, container class, function, line, path)]}` over the dumped `.uc` tree."""
    found = collections.defaultdict(list)
    TEXTS.clear()
    for path in sorted(glob.glob(os.path.join(directory, "**", "*.uc"), recursive=True)):
        container = os.path.basename(path)[:-3]
        text = open(path, errors="replace").read()
        TEXTS[container] = text
        header = CLASS_HEADER.search(text)
        self_name = header.group(1) if header else container
        for form, function, number, name in scan_script(text):
            if name == self_name and form == "string":
                continue
            found[name].append((form, container, function, number))
    return found


def property_calls_chain(container, prop, supers):
    """The same, walking the naming class's ancestors -- `Controller.Spawn(PlayerReplicationInfoClass)` is two
    classes above the `BotEnemy` whose defaults name the class."""
    seen, out, cursor = set(), [], container
    while cursor and cursor not in seen:
        seen.add(cursor)
        for function, line in property_calls(cursor, prop):
            out.append("%s.%s:%d" % (cursor, function or "?", line))
        cursor = supers.get(cursor, "")
    return out


def property_calls(container, prop):
    """`[(function, line)]` where `container`'s own text constructs `prop`, i.e. `Spawn(prop)`/`new(prop)`."""
    text = TEXTS.get(container, "")
    if not text:
        return []
    pattern = re.compile(r"\b(?:[Ss]pawn|new)\s*\(\s*(?:class<[^>]*>\s*\()?\s*" + re.escape(prop) + r"\b")
    out = []
    depth = 0
    function = ""
    for number, line in enumerate(text.splitlines(), 1):
        match = DECL.match(line)
        if match and depth <= 1:
            function = match.group(1)
        if pattern.search(line):
            out.append((function, number))
        depth += line.count("{") - line.count("}")
        if depth < 0:
            depth = 0
    return out


def defaults_index(directory):
    """`{class name: [(container class, property)]}` from the rendered `defaultproperties` tree."""
    found = collections.defaultdict(list)
    for path in sorted(glob.glob(os.path.join(directory, "*", "*.defaultproperties.uc"))):
        container = os.path.basename(path).split(".")[0]
        property_name = ""
        for line in open(path, errors="replace"):
            stripped = line.strip()
            if stripped.startswith("Begin Object") or stripped == "defaultproperties":
                property_name = ""
                continue
            if stripped == "}":
                property_name = ""
                continue
            if "=" in stripped:
                property_name = stripped.split("=", 1)[0].strip()
            for match in DEFAULTS_LITERAL.finditer(stripped):
                found[match.group(1)].append((container, property_name))
            if "class'" not in stripped.lower():
                for match in DEFAULTS_OBJECT.finditer(stripped):
                    found[match.group(1)].append((container, property_name))
    return found


def config_index(directory):
    """`{class name: [(file, section, key)]}` for the `.ini`/`.int` files of the dump's `System`."""
    found = collections.defaultdict(list)
    for path in sorted(glob.glob(os.path.join(directory, "*.ini")) + glob.glob(os.path.join(directory, "*.int"))):
        section = ""
        label = os.path.basename(path)
        for line in open(path, errors="replace"):
            stripped = line.strip()
            if stripped.startswith("[") and stripped.endswith("]"):
                section = stripped[1:-1]
                continue
            if not stripped or stripped.startswith(";") or "=" not in stripped:
                continue
            key, value = stripped.split("=", 1)
            for word in re.findall(r"[A-Za-z_]\w*", value):
                found[word].append((label, section, key.strip()))
    return found


# ------------------------------------------------------------------ the file side

def maps_of(dump):
    """`{stem: {name: class}}` for every `.unr` beside the checkpoints."""
    out = {}
    for path in sorted(glob.glob(os.path.join(dump, "Maps", "*.unr"))):
        try:
            pkg = Package(path)
            pkg.read_names()
            pkg.read_imports()
            pkg.read_exports()
        except Exception:                                    # noqa: BLE001 - an unreadable map is skipped
            continue
        out[os.path.basename(path)[:-4]] = {pkg.name(e["name"]): pkg.class_name_of(e) for e in pkg.exports}
    return out


def packages_of(dump):
    """`{class name: (package, super)}` from the shipped packages' own class headers."""
    out = {}
    for path in sorted(glob.glob(os.path.join(dump, "System", "*.u"))):
        pkg = Package(path)
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        label = os.path.basename(path)[:-2]
        for e in pkg.exports:
            if pkg.class_name_of(e) in ("Class",) and e["size"]:
                name = pkg.name(e["name"])
                out.setdefault(name, (label, ""))
    return out


def supers_of(scripts):
    out = {}
    for path in sorted(glob.glob(os.path.join(scripts, "**", "*.uc"), recursive=True)):
        header = CLASS_HEADER.search(open(path, errors="replace").read())
        if header:
            out[header.group(1)] = header.group(2) or ""
    return out


def property_types(path):
    """`{type name: [(class, property, kind, flags)]}` from `inventory/class_properties.csv`."""
    out = collections.defaultdict(list)
    for row in read_csv(path):
        out[row["friendly_type"]].append((row["class"], row["property"], row["kind"], row["property_flags"]))
    return out


def join(dump, scripts, defaults, schema, outdir):
    declared = cr.read_schema(schema)
    missions = {r["file"]: r["mission"] for r in read_csv(os.path.join(ROOT, "inventory", "checkpoint_files.csv"))}
    maps = maps_of(dump)
    packages = packages_of(dump)
    supers = supers_of(scripts)
    literals = script_index(scripts)
    default_refs = defaults_index(defaults)
    config_refs = config_index(os.path.join(dump, "System"))
    type_refs = property_types(os.path.join(ROOT, "inventory", "class_properties.csv"))

    objects, classes = [], collections.defaultdict(lambda: collections.Counter())
    holders = collections.defaultdict(collections.Counter)
    per_class_files = collections.defaultdict(set)
    for path in sorted(glob.glob(os.path.join(dump, "System", "Profiles", "*", "*.sgs"))):
        label = os.path.basename(path)
        mission = missions.get(label)
        if not mission or mission not in maps:
            continue
        byname = maps[mission]
        pkg = Package(path)
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        residue = set()
        for index, export in enumerate(pkg.exports):
            name, cls = pkg.name(export["name"]), pkg.class_name_of(export)
            if byname.get(name) == cls:
                continue
            residue.add(index)
        referrers = collections.defaultdict(list)
        tag_count = {}
        for index, export in enumerate(pkg.exports):
            if not export["size"]:
                continue
            data = pkg.data[export["offset"]:export["offset"] + export["size"]]
            got = cr.locate(pkg, pkg.class_name_of(export), data, declared, flags=export["flags"])
            if not got:
                continue
            _count, start, props = got
            tag_count[index] = _count
            for prop in props:
                if prop["type"] != "Object":
                    continue
                ref, _used = cr.read_index(data, start + prop["value_offset"])
                if 0 < ref <= len(pkg.exports) and (ref - 1) in residue:
                    referrers[ref - 1].append((pkg.class_name_of(export), pkg.name(export["name"]), prop["name"]))
        for index in sorted(residue):
            export = pkg.exports[index]
            cls = pkg.class_name_of(export)
            refs = referrers.get(index, [])
            pairs = sorted({(holder, prop) for holder, _name, prop in refs})
            for holder, prop in pairs:
                holders[cls][(holder, prop)] += 1
            classes[cls]["objects"] += 1
            classes[cls]["bytes"] += export["size"]
            classes[cls]["tags"] += tag_count.get(index, 0)
            classes[cls]["refs_in"] += len(refs)
            per_class_files[cls].add(label)
            objects.append({"file": label, "mission": mission, "class": cls,
                            "object": pkg.name(export["name"]), "bytes": export["size"],
                            "refs_in": len(refs), "tags": tag_count.get(index, 0),
                            "holders": ";".join("%s.%s" % pair for pair in pairs[:6])})

    class_rows = []
    for cls in sorted(classes):
        counter = classes[cls]
        literal = literals.get(cls, [])
        spawn_sites = [s for s in literal if s[0] in ("spawn", "new")]
        other_sites = [s for s in literal if s[0] == "other"]
        casts = [s for s in literal if s[0] == "cast"]
        strings = [s for s in literal if s[0] == "string"]
        defaults_sites = default_refs.get(cls, [])
        config_sites = config_refs.get(cls, [])
        type_sites = type_refs.get(cls, [])
        if spawn_sites:
            verdict = "script-literal"
        elif defaults_sites:
            verdict = "defaults"
        elif strings:
            verdict = "script-string"
        elif casts or other_sites:
            verdict = "script-cast"
        elif config_sites:
            verdict = "config"
        elif type_sites:
            verdict = "property-type"
        else:
            verdict = "unnamed"
        call_sites = 0
        if spawn_sites:
            names = ";".join(sorted({"%s.%s" % (site[1], site[2] or "?") for site in spawn_sites})[:3])
            call_sites = len(spawn_sites)
        elif defaults_sites:
            called = []
            for container, prop in sorted(set(defaults_sites)):
                called.extend(property_calls_chain(container, prop, supers))
            if called:
                names = ";".join(called[:3])
                call_sites = len(called)
            else:
                names = ";".join(sorted({"%s.%s" % pair for pair in defaults_sites})[:3])
        elif strings:
            names = ";".join(sorted({"%s.%s" % (site[1], site[2] or "?") for site in strings})[:3])
        elif casts or other_sites:
            names = ";".join(sorted({"%s.%s" % (site[1], site[2] or "?") for site in casts + other_sites})[:3])
        elif config_sites:
            names = ";".join(sorted({"%s:%s" % (site[0], site[1]) for site in config_sites})[:3])
        elif type_sites:
            names = ";".join(sorted({"%s.%s" % (site[0], site[1]) for site in type_sites})[:3])
        else:
            names = ""
        package, _super = packages.get(cls, ("", ""))
        class_rows.append({
            "class": cls, "package": package, "super": supers.get(cls, ""),
            "objects": counter["objects"], "files": len(per_class_files[cls]),
            "tags": counter["tags"], "refs_in": counter["refs_in"],
            "holder_pairs": ";".join("%s.%s" % pair for pair, _n in holders[cls].most_common(4)),
            "literal_sites": len(spawn_sites) + len(other_sites),
            "cast_sites": len(casts), "string_sites": len(strings),
            "defaults_sites": len(defaults_sites), "config_sites": len(config_sites),
            "type_sites": len(type_sites),
            "verdict": verdict, "names": names, "call_sites": call_sites})

    if outdir:
        os.makedirs(outdir, exist_ok=True)
        write_csv(os.path.join(outdir, "checkpoint_residue.csv"), OBJECT_COLUMNS, objects)
        write_csv(os.path.join(outdir, "checkpoint_residue_classes.csv"), CLASS_COLUMNS, class_rows)
    return objects, class_rows


# ------------------------------------------------------------------ the page block

def render(objects, class_rows):
    verdicts = collections.Counter(r["verdict"] for r in class_rows)
    verdict_objects = collections.Counter()
    for row in class_rows:
        verdict_objects[row["verdict"]] += int(row["objects"])
    named = sum(1 for r in class_rows if r["verdict"] in ("script-literal", "defaults", "script-string",
                                                          "property-type"))
    lines = ["**%d residue objects over %d classes; %d of the classes are named by a construct form, and %d by "
             "nothing the packages carry.**" % (len(objects), len(class_rows), named, verdicts["unnamed"]), ""]
    lines.append("| verdict | classes | objects |")
    lines.append("|---|---:|---:|")
    for verdict in ("defaults", "script-literal", "script-string", "property-type", "script-cast", "config",
                    "unnamed"):
        if verdicts[verdict]:
            lines.append("| `%s` | %d | %d |" % (verdict, verdicts[verdict], verdict_objects[verdict]))
    lines.append("")
    lines.append("| class | objects | tags | held by | verdict | named or constructed at |")
    lines.append("|---|---:|---:|---|---|---|")
    for row in sorted(class_rows, key=lambda r: (-int(r["objects"]), r["class"]))[:14]:
        lines.append("| `%s` | %s | %s | %s | `%s` | %s |"
                     % (row["class"], row["objects"], row["tags"],
                        row["holder_pairs"].split(";")[0] if row["holder_pairs"] else "-",
                        row["verdict"], row["names"].split(";")[0] if row["names"] else "-"))
    lines.append("")
    return "\n".join(lines)


def splice(text, block):
    start, end = BLOCK_MARK
    i, j = text.find(start), text.find(end)
    if i < 0 or j < 0:
        raise SystemExit("no %s/%s markers in the page" % BLOCK_MARK)
    return text[:i + len(start)] + "\n" + block.rstrip("\n") + "\n" + text[j:]


def write_doc(path, objects, class_rows):
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    new = splice(text, render(objects, class_rows))
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(new)


def check_doc(path, objects, class_rows):
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    if splice(text, render(objects, class_rows)) != text:
        raise SystemExit("docs/systems/CHECKPOINTS.md: the checkpoint-residue block is stale")


def from_csv(outdir):
    objects = read_csv(os.path.join(outdir, "checkpoint_residue.csv"))
    class_rows = read_csv(os.path.join(outdir, "checkpoint_residue_classes.csv"))
    return objects, class_rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dump", default=os.environ.get("SG1_DUMP"), help="the game directory")
    ap.add_argument("--scripts", help="the .uc tree written by tools/pkg-script-text.py --all --write")
    ap.add_argument("--defaults", help="the tree written by tools/defaults-emit.py --emit")
    ap.add_argument("-o", "--out", default="inventory", help="artifact directory")
    ap.add_argument("--write-doc", help="splice the generated block into this page")
    ap.add_argument("--check-doc", help="fail if that page's block is stale")
    args = ap.parse_args(argv)

    if args.check_doc or (args.write_doc and not args.scripts):    # --dump comes from the environment too
        objects, class_rows = from_csv(args.out)
        if args.check_doc:
            check_doc(args.check_doc, objects, class_rows)
            print("%s: checkpoint-residue block is current (%d objects, %d classes)"
                  % (args.check_doc, len(objects), len(class_rows)))
        else:
            write_doc(args.write_doc, objects, class_rows)
            print("%s: checkpoint-residue block written" % args.write_doc)
        return 0
    if not (args.dump and args.scripts and args.defaults):
        ap.error("--dump, --scripts and --defaults are all needed to measure")
    schema = os.path.join(ROOT, "inventory", "sgs_schema.csv")
    objects, class_rows = join(args.dump, args.scripts, args.defaults, schema, args.out)
    print("%d residue object(s) over %d class(es); %d named by the shipped tree"
          % (len(objects), len(class_rows),
             sum(1 for r in class_rows if r["verdict"] != "unnamed")))
    if args.write_doc:
        write_doc(args.write_doc, objects, class_rows)
        print("%s: checkpoint-residue block written" % args.write_doc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
