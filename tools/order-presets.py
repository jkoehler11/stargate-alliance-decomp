#!/usr/bin/env python3
"""Read the order presets: `MOVE_ORDER_*`, `SHOOT_ORDER_*` and `ENGAGE_ORDER_*`.

`docs/systems/SQUADS.md` ends its chain at "the rosters say which preset, the preset class says how" and left
the second half unread. This is that half: for each of the presets the build declares, whether its class record
carries a defaults block, which properties that block sets (and whether they are the class's own or an
ancestor's), the functions the class itself declares against its base's, and who consumes the class -- the
rosters that name it and the properties the AI declares with one of the three base types.

    python3 tools/order-presets.py DUMP/System -o inventory      # order_presets.csv + order_preset_sites.csv
    python3 tools/order-presets.py DUMP/System --class MOVE_ORDER_Charge
    python3 tools/order-presets.py --check                       # the committed artifacts, no dump
    python3 tools/order-presets.py --report
    python3 tools/order-presets.py --write-doc docs/systems/SQUADS.md
    python3 tools/order-presets.py --check-doc docs/systems/SQUADS.md

**A preset with no defaults block is not a preset with no defaults.** Three of the fourteen carry no block at
any offset of their payload: `class_defaults_misses.csv` calls them `empty-block` and this tool re-derives the
control per class -- **every** offset of the payload parses, and the most declared property names any parse
holds is 0. They inherit every number from their base and say how they differ in code: `MOVE_ORDER_Charge` is
the only `MoveOrder` any roster names, and it declares four functions the base does not.

**An eight-of-eleven population is not "the presets set one property".** Eight of the eleven blocks hold a
single tag, and that tag names a property the *base* declares; only three presets set a property of their own.
The two columns (`own_set`, `inherited_set`) exist so neither reading can be quoted alone.

Property names, counts and offsets only. No value of any property is written here.
"""
import argparse
import collections
import csv
import importlib.util
import os
import re
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ue2pkg import Package  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INVENTORY = os.path.join(ROOT, "inventory")
CLASSES = os.path.join(INVENTORY, "classes.csv")
PROPERTIES = os.path.join(INVENTORY, "class_properties.csv")
ROSTERS = os.path.join(INVENTORY, "squad_rosters.csv")
OUT = os.path.join(INVENTORY, "order_presets.csv")
SITES = os.path.join(INVENTORY, "order_preset_sites.csv")

PRESETS = os.path.join(INVENTORY, "order_presets.csv")
HEADER = ["package", "kind", "class", "family", "super", "own_properties", "function_exports", "functions",
          "overrides", "flags", "payload", "status", "start", "tags", "trailer", "own_set", "inherited_set",
          "set_properties", "set_kinds", "declaration_sites", "rosters", "offsets", "max_declared", "best_names"]
SITE_HEADER = ["package", "class", "property", "kind", "family", "flags"]

# The three bases are the classes `RosterEntry` declares its presets with, and each names its own family.
FAMILIES = ("MoveOrder", "ShootOrder", "EngagementOrder")
PREFIX = re.compile(r"^(MOVE|SHOOT|ENGAGE)_ORDER_")
ROSTER_COLUMNS = ("move_preset", "shoot_preset", "engage_preset")
TAG_LIMIT = 64


def load(name, filename):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), filename)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


de = load("de_order", "defaults-emit.py")
cd = de.cd
ps = de.ps
pst = de.pst


def table(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def classes_table():
    """(supers, own properties per class, exports per class, flags per class), all from the committed census."""
    supers, own, exports, flags, package = {}, collections.defaultdict(set), {}, {}, {}
    for r in table(CLASSES):
        cls = r["class"]
        supers[cls] = r.get("super") or ""
        exports[cls] = int(r["functions"])
        flags[cls] = r.get("class_flags") or ""
        package[cls] = r["package"]
    for r in table(PROPERTIES):
        own[r["class"]].add(r["property"])
    return supers, own, exports, flags, package


def declared_all_maps(own):
    """`{class: {names it and its ancestors declare}}` -- the closure the chooser scores against."""
    supers, _own, _exports, _flags, _pkg = classes_table()
    out = {}
    for cls in supers:
        decl, cur, seen = set(), cls, set()
        while cur and cur not in seen:
            seen.add(cur)
            decl |= own.get(cur, set())
            cur = supers.get(cur)
        out[cls] = decl
    return out


def family_of(cls, supers):
    """The base a preset extends, by walking the chain; a name prefix alone is not the test."""
    cur, seen = supers.get(cls, ""), set()
    while cur and cur not in seen:
        seen.add(cur)
        if cur in FAMILIES:
            return cur
        cur = supers.get(cur, "")
    return ""


def function_names(text):
    """`[(name, native)]` for the live declarations -- a commented body is not a function."""
    live, _head = pst.live_text(text)
    names = []
    for line in live.splitlines():
        m = pst.FUNC_START.match(line)
        if m:
            names.append((m.group(1), bool(re.search(r"\bnative\b", line, re.I))))
    return names


def kind_of(name, cls, declared_kinds):
    cur = cls
    while cur:
        kind = declared_kinds.get((cur, name))
        if kind:
            return kind
        cur = declared_kinds.get(("__super__", cur), "")
    return ""


def all_offset_control(pkg, exp, declared, data):
    """(offsets walked, most declared names any offset's parse holds, that parse's names).

    The control the refusals need: a class with no block must have *no* offset whose parse names a declared
    property. Without it, "the chooser found nothing" and "the payload holds nothing" read the same.
    """
    best = (0, [])
    for start in range(len(data)):
        try:
            tags, _end, reason = ps.read_block(data[start:], pkg, False, limit=TAG_LIMIT)
        except Exception:                               # noqa: BLE001 - an unparsable offset is the control
            continue
        if reason not in ("None", "limit") or not tags or any(t["name"] == "?" for t in tags):
            continue
        n = sum(1 for t in tags if t["name"] in declared)
        if n > best[0]:
            best = (n, [t["name"] for t in tags])
    return len(data), best[0], best[1]


def read_class(pkg, cls, supers, own, declared_all, kinds, roster_refs, site_counts, flags):
    exp = None
    for e in pkg.exports:
        if pkg.class_name_of(e) == "Class" and pkg.name(e["name"]) == cls:
            exp = e
            break
    if exp is None:
        return None
    data = pkg.data[exp["offset"]:exp["offset"] + exp["size"]]
    offsets, max_declared, best_names = all_offset_control(pkg, exp, declared_all.get(cls, set()), data)
    got, why = de.block_of(pkg, cls, supers, declared_all)
    row = {k: "" for k in HEADER}
    row.update({"package": pkg_name(pkg), "kind": "base" if cls in FAMILIES else "preset",
                "class": cls, "family": family_of(cls, supers) or cls,
                "super": supers.get(cls, ""), "own_properties": len(own.get(cls, ())),
                "flags": flags.get(cls, ""),
                "payload": len(data), "offsets": offsets, "max_declared": max_declared,
                "best_names": ";".join(best_names[:6]), "rosters": roster_refs.get(cls, 0),
                "declaration_sites": site_counts.get(family_of(cls, supers) or cls, 0)})
    text = pst.script_text(pkg, exp)
    funct = function_names(text) if text else []
    row["functions"] = ";".join(n for n, _nat in funct)
    # An override is a name the class declares *and* its chain already declares; a new function is its own.
    inherited = set()
    cur = supers.get(cls, "")
    while cur:
        anc = pkg_export(pkg, cur)
        if anc is not None and pst.script_text(pkg, anc):
            inherited |= {n for n, _nat in function_names(pst.script_text(pkg, anc))}
        cur = supers.get(cur, "")
    row["overrides"] = ";".join(n for n, _nat in funct if n in inherited)
    if got is None:
        row["status"] = why
        return row
    props, start, trailer = got
    names = [p["name"] for p in props]
    row.update({"status": "clean", "start": start, "tags": len(names), "trailer": trailer,
                "set_properties": ";".join(names),
                "set_kinds": ";".join("%s=%s" % (n, kind_of(n, cls, kinds) or "?") for n in names),
                "own_set": sum(1 for n in names if n in own.get(cls, ())),
                "inherited_set": sum(1 for n in names if n not in own.get(cls, ()))})
    return row


def pkg_export(pkg, cls):
    for e in pkg.exports:
        if pkg.class_name_of(e) == "Class" and pkg.name(e["name"]) == cls:
            return e
    return None


def pkg_name(pkg):
    return getattr(pkg, "package_name", None) or os.path.splitext(os.path.basename(pkg.path))[0]


def systems(system_dir):
    return sorted(os.path.join(system_dir, n) for n in os.listdir(system_dir) if n.lower().endswith(".u"))


def load_pkg(path):
    """A `Package` with its three tables read: `exports` only exists after `read_exports()`."""
    pkg = Package(path)
    pkg.read_names()
    pkg.read_imports()
    pkg.read_exports()
    return pkg


def roster_refs():
    """`{class: rosters naming it}`, from the roster artifact's three preset columns.

    The roster spells the package `Gameplay.` while the file is `GamePlay.u` (U49), so the join is by class
    name, which is what a preset is.
    """
    out = collections.Counter()
    if not os.path.isfile(ROSTERS):
        return out
    for row in table(ROSTERS):
        for col in ROSTER_COLUMNS:
            value = (row.get(col) or "").strip()
            if value:
                out[value.rsplit(".", 1)[-1]] += 1
    return out


def site_rows():
    """Every property the build declares with one of the three preset types."""
    out = []
    for r in table(PROPERTIES):
        if r["friendly_type"] in FAMILIES:
            out.append([r["package"], r["class"], r["property"], r["kind"], r["friendly_type"],
                        r.get("property_flags") or ""])
    return out


def sweep(system_dir, outdir, only=None):
    supers, own, exports, flags, packages = classes_table()
    declared_all = declared_all_maps(own)
    kinds = {}
    for r in table(PROPERTIES):
        kinds[(r["class"], r["property"])] = r["kind"]
        kinds[("__super__", r["class"])] = r.get("super") or ""
    refs = roster_refs()
    sites = site_rows()
    per_family = collections.Counter(r[4] for r in sites)
    rows = []
    for path in systems(system_dir):
        pkg = load_pkg(path)
        for e in pkg.exports:
            if pkg.class_name_of(e) != "Class":
                continue
            cls = pkg.name(e["name"])
            if not (PREFIX.match(cls) or cls in FAMILIES) or cls not in supers:
                continue
            row = read_class(pkg, cls, supers, own, declared_all, kinds, refs, per_family, flags)
            if row is None:
                continue
            row["function_exports"] = exports.get(cls, "")
            rows.append(row)
            if only and cls == only:
                print("  ".join("%s=%s" % (k, row[k]) for k in HEADER if row[k] != ""))
    rows.sort(key=lambda r: (r["family"], r["class"]))
    if outdir:
        os.makedirs(outdir, exist_ok=True)
        write(os.path.join(outdir, "order_presets.csv"), HEADER, [[r[k] for k in HEADER] for r in rows])
        write(os.path.join(outdir, "order_preset_sites.csv"), SITE_HEADER, sites)
    return rows, sites


def write(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def rows_of(path, header):
    if not os.path.isfile(path):
        return None, "no such file"
    got = table(path)
    if got and list(got[0]) != header:
        return None, "header is %r" % (list(got[0]),)
    return [[r[k] for k in header] for r in got], None


def report(rows=None, sites=None):
    if rows is None:
        rows = [dict(zip(HEADER, r)) for r in (rows_of(OUT, HEADER)[0] or [])]
    if sites is None:
        sites = rows_of(SITES, SITE_HEADER)[0] or []
    presets = [r for r in rows if r["kind"] == "preset"]
    bases = [r for r in rows if r["kind"] == "base"]
    fam = collections.Counter(r["family"] for r in presets)
    clean = [r for r in presets if r["status"] == "clean"]
    none = [r for r in presets if r["status"] != "clean"]
    one = [r for r in clean if int(r["tags"] or 0) == 1]
    ownset = [r for r in clean if int(r["own_set"] or 0) > 0]
    over = sum(len([n for n in r["overrides"].split(";") if n]) for r in presets)
    funct = sum(len([n for n in r["functions"].split(";") if n]) for r in presets)
    print("%d preset classes: %d MoveOrder, %d ShootOrder, %d EngagementOrder"
          % (len(presets), fam["MoveOrder"], fam["ShootOrder"], fam["EngagementOrder"]))
    print("%d carry a defaults block, %d do not (%s); %d of the blocks hold one tag, %d set a property of "
          "their own" % (len(clean), len(none), ", ".join("%s (%s)" % (r["class"], r["status"]) for r in none)
                         or "-", len(one), len(ownset)))
    print("%d functions declared over the %d presets: %d override one the base chain declares, %d are new"
          % (funct, len(presets), over, funct - over))
    print("the three bases: %s" % ", ".join("%s %s (%s tags)" % (r["class"], r["status"], r["tags"] or "0")
                                            for r in bases))
    print("%d declaration sites name one of the three base types: %s"
          % (len(sites), ", ".join("%s %d" % kv for kv in sorted(collections.Counter(r[4] for r in sites).items()))))
    used = [r for r in rows if int(r["rosters"] or 0) > 0]
    print("%d presets are named by a roster: %s" % (len(used), ", ".join("%s x%s" % (r["class"], r["rosters"])
                                                                         for r in used) or "-"))
    if none:
        print("no block at any offset: %s" % ", ".join("%s (max_declared 0 over %s offsets, %d functions)"
                                                       % (r["class"], r["offsets"], len([n for n in r["functions"].split(";") if n]))
                                                       for r in none))


def doc_block(rows):
    lines = ["| preset | sets | own | rosters |", "|---|---|---:|---:|"]
    for r in rows:
        if r["kind"] != "preset":
            continue
        sets = r["set_properties"].replace(";", ", ") if r["set_properties"] else "*no block*"
        lines.append("| `%s` | %s | %s | %s |" % (r["class"], sets, r["own_set"] or "-", r["rosters"]))
    return "\n".join(lines)


def doc_target(path, block, check_only=False):
    start, end = "<!-- generated:order-presets -->", "<!-- /generated:order-presets -->"
    if not os.path.exists(path):
        print("FAIL %s: no such page" % path)
        return 1
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    if start not in text or end not in text:
        print("FAIL %s: no %s markers" % (path, start))
        return 1
    head, rest = text.split(start, 1)
    _old, tail = rest.split(end, 1)
    new = head + start + "\n" + block + "\n" + end + tail
    if check_only:
        if new != text:
            print("FAIL %s: the generated block is stale (run --write-doc)" % path)
            return 1
        print("ok   %s: the order-presets block is on the artifact" % path)
        return 0
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(new)
    print("wrote %s" % path)
    return 0


def check(path_presets=OUT, path_sites=SITES):
    """Everything the two artifacts say about themselves, against the censuses they join. No dump."""
    fails = []
    rows, why = rows_of(path_presets, HEADER)
    if rows is None:
        return ["order_presets.csv: %s" % why]
    sites, why = rows_of(path_sites, SITE_HEADER)
    if sites is None:
        fails.append("order_preset_sites.csv: %s" % why)
        sites = []
    supers, own, exports, flags, packages = classes_table()
    declared_all = declared_all_maps(own)
    refs = roster_refs()
    per_family = collections.Counter(r[4] for r in site_rows())
    expected = {cls for cls, s in supers.items() if (PREFIX.match(cls) or cls in FAMILIES) and s}
    seen = set()
    for r in rows:
        r = dict(zip(HEADER, r))
        cls = r["class"]
        seen.add(cls)
        if cls not in supers:
            fails.append("order_presets.csv: %s is not a class the census declares" % cls)
            continue
        if r["family"] not in FAMILIES:
            fails.append("order_presets.csv: %s has family %r" % (cls, r["family"]))
        if r["kind"] not in ("preset", "base") or (r["kind"] == "base") != (cls in FAMILIES):
            fails.append("order_presets.csv: %s is kind %r" % (cls, r["kind"]))
        if int(r["offsets"] or 0) != int(r["payload"] or 0):
            fails.append("order_presets.csv: %s walked %s offsets of a %s-byte payload"
                         % (cls, r["offsets"], r["payload"]))
        if int(r["function_exports"] or -1) != exports.get(cls):
            fails.append("order_presets.csv: %s says %s function exports, the census %s"
                         % (cls, r["function_exports"], exports.get(cls)))
        if r["rosters"] != str(refs.get(cls, 0)):
            fails.append("order_presets.csv: %s says %s rosters, the roster artifact %d"
                         % (cls, r["rosters"], refs.get(cls, 0)))
        if r["declaration_sites"] != str(per_family.get(r["family"], 0)):
            fails.append("order_presets.csv: %s says %s sites, the property census %d"
                         % (cls, r["declaration_sites"], per_family.get(r["family"], 0)))
        # The control and the verdict are two claims about the same bytes, so they must agree: a located
        # block means some parse named a declared property, and a refusal means none did at any offset.
        located = r["status"] == "clean"
        if located and not r["start"]:
            fails.append("order_presets.csv: %s is clean and has no start" % cls)
        if located and int(r["max_declared"] or 0) < 1:
            fails.append("order_presets.csv: %s is clean and no parse named a declared property" % cls)
        if not located:
            if r["start"] or r["tags"]:
                fails.append("order_presets.csv: %s is %r and carries a block" % (cls, r["status"]))
            if int(r["max_declared"] or 0) != 0:
                fails.append("order_presets.csv: %s is %r and offset(s) name %s declared properties"
                             % (cls, r["status"], r["max_declared"]))
            continue
        names = [n for n in r["set_properties"].split(";") if n]
        if len(names) != int(r["tags"]):
            fails.append("order_presets.csv: %s has %d tags and %d names" % (cls, int(r["tags"]), len(names)))
        for n in names:
            if n not in declared_all.get(cls, set()):
                fails.append("order_presets.csv: %s sets %r, which its chain does not declare" % (cls, n))
        own_n = sum(1 for n in names if n in own.get(cls, ()))
        if own_n != int(r["own_set"] or 0):
            fails.append("order_presets.csv: %s own_set is %s, the census says %d" % (cls, r["own_set"], own_n))
        if int(r["own_set"] or 0) + int(r["inherited_set"] or 0) != len(names):
            fails.append("order_presets.csv: %s own+inherited is not its tag count" % cls)
        over = [n for n in r["overrides"].split(";") if n]
        if any(n not in r["functions"] for n in over):
            fails.append("order_presets.csv: %s calls %r an override it does not declare" % (cls, over))
    for cls in sorted(expected - seen):
        fails.append("order_presets.csv: %s is a preset the walk did not reach" % cls)
    for r in sites:
        r = dict(zip(SITE_HEADER, r))
        if r["family"] not in FAMILIES:
            fails.append("order_preset_sites.csv: %s.%s names %r" % (r["class"], r["property"], r["family"]))
    if len(sites) != sum(per_family.values()):
        fails.append("order_preset_sites.csv: %d rows, the property census says %d"
                     % (len(sites), sum(per_family.values())))
    return fails


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("path", nargs="?", help="the dump's System directory (not needed for --check)")
    ap.add_argument("-o", "--out", help="directory for the two artifacts (usually inventory)")
    ap.add_argument("--class", dest="cls", help="print one preset's row")
    ap.add_argument("--sweep", action="store_true", help="measure every package (the default with a path)")
    ap.add_argument("--report", action="store_true", help="the counts the page quotes, from the artifact")
    ap.add_argument("--write-doc", metavar="PAGE", help="render the page's generated block")
    ap.add_argument("--check-doc", metavar="PAGE", help="check that block instead of writing it")
    ap.add_argument("--check", action="store_true", help="the committed artifacts, no dump")
    args = ap.parse_args()

    if args.check and args.path:
        with tempfile.TemporaryDirectory() as tmp:
            rows, sites = sweep(args.path, tmp)
            for name, header, new_rows in (("order_presets.csv", HEADER, [[r[k] for k in HEADER] for r in rows]),
                                           ("order_preset_sites.csv", SITE_HEADER, sites)):
                new = open(os.path.join(tmp, name), "rb").read()
                old = open(os.path.join(INVENTORY, name), "rb").read()
                if new != old:
                    sys.exit("inventory/%s drifted (%d vs %d bytes)" % (name, len(new), len(old)))
        print("ok   order-presets: inventory/order_presets.csv and order_preset_sites.csv reproduce")
        return 0
    if args.check:
        fails = check()
        for f in fails:
            print("FAIL order-presets: %s" % f)
        if fails:
            return 1
        print("ok   order-presets: %d rows agree with the class, property, roster and site censuses"
              % len(rows_of(OUT, HEADER)[0] or []))
        return 0
    if args.write_doc or args.check_doc:
        page = args.write_doc or args.check_doc
        rows = [dict(zip(HEADER, r)) for r in (rows_of(OUT, HEADER)[0] or [])]
        return doc_target(page, doc_block(rows), check_only=bool(args.check_doc))
    if args.report:
        report()
        return 0
    if not args.path:
        ap.error("a System directory is needed unless --check/--report/--write-doc")
    rows, _sites = sweep(args.path, args.out, only=args.cls)
    if not args.cls:
        report(rows, _sites)
    return 0


if __name__ == "__main__":
    sys.exit(main())
