#!/usr/bin/env python3
"""Census the tuning corpus: `System/tweak/**.ini`, its sections, its keys, and what each key can reach (PLAN 2.5x).

`System/tweak` is 137 INIs whose sections are *class paths* (`[StargateGame.BotEnemy]`), not file names: the file
carries one class's tuning and the section names the class those keys belong to. The corpus therefore answers
three questions the rest of the tree cannot:

* **Which sections are live?** A section is only read for an object of that class, so a section whose class is not
  in the class table is dead, and one whose package prefix is not the class's own package names nothing.
* **Which keys can the engine apply?** UE2 loads a key into a property only when the class chain declares it
  `config` (`CPF_Config`, `0x4000` in `inventory/class_properties.csv`), so a key that names a non-config property,
  or no property at all, is inert however plausible it looks.
* **How much of the corpus is only reachable through inheritance?** The port reports that the 2005 engine gave a
  class the keys of its ancestors' sections for every key its own section omitted. That rule is not measured here;
  what is measured is the *surface* it would cover: keys a class omits and an ancestor's section carries.

Values are game content and are never written. Every artifact row is a name, a count or a verdict, and the
comparison against the decoded class defaults (`tools/class-defaults.py`) publishes only whether a tuned value
equals the decoded one -- never either value.

    python3 tools/tweak-census.py --dump $(SG1_DUMP)/System -o inventory
    python3 tools/tweak-census.py --check            # committed artifacts and the doc block, no dump
    python3 tools/tweak-census.py --write-doc

Artifacts:
  inventory/tweak_sections.csv  one row per section occurrence
  inventory/tweak_keys.csv      one row per (class, key) pair the corpus sets, with what it can reach
  inventory/tweak_summary.csv   metric/value/detail totals the doc's table is rendered from
"""
import argparse
import collections
import csv
import importlib.util
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import ue2pkg  # noqa: E402

DOC = os.path.join(ROOT, "docs", "systems", "TUNING.md")
SECTION_RE = re.compile(r"^\s*\[([^\]]+)\]\s*$")
KV_RE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)(\[[0-9]+\])?\s*=\s*(.*?)\s*$")
CLASS_RE = re.compile(r"\bclass\s+[A-Za-z_][A-Za-z0-9_]*[^;{]*;", re.I | re.S)
CONFIG_RE = re.compile(r"\bconfig\s*\(\s*([A-Za-z0-9_]+)\s*\)", re.I)

SECTION_FIELDS = ["file", "line", "section", "package", "class", "resolution", "keys", "key_lines",
                  "config_keys", "declared_keys", "undeclared_keys", "empty", "duplicate_occurrence",
                  "duplicate_conflict_keys", "file_match", "config_flag"]
KEY_FIELDS = ["class", "key", "indexed", "occurrences", "declaration", "config", "kind", "source", "default"]
RESOLUTIONS = ("ok", "package_mismatch", "absent", "no_package")
DECLARATIONS = ("own", "inherited", "absent")
DEFAULTS = ("same", "differs", "no_default", "no_block", "uncompared", "conflict")
FILE_MATCH = ("match", "other_file", "config_other", "no_config", "class_absent")


# ------------------------------------------------------------------ the corpus

def parse_ini(path):
    """Section occurrences in one INI: name, 1-based line, and (key, index, value) triples.

    A key line's value runs to `//`, which is how the corpus carries its comments (`YawRateMultiplier=1.0 // How
    fast bots turn`), and an index (`Chapters[0]=`) is kept apart from the key so an array's elements collapse to
    one key. Repeated key lines are data, not noise: 52 sections spell an array element per line.
    """
    with open(path, "rb") as fh:
        text = fh.read().decode("latin-1")
    out, cur = [], None
    for ln, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if not s or s.startswith(";") or s.startswith("//"):
            continue
        m = SECTION_RE.match(line)
        if m:
            cur = {"name": m.group(1).strip(), "line": ln, "pairs": []}
            out.append(cur)
            continue
        m = KV_RE.match(line)
        if m and cur is not None:
            value = re.sub(r"\s*//.*$", "", m.group(3))
            cur["pairs"].append((m.group(1).lower(), m.group(2) or "", value))
    return out


def read_corpus(tweak_dir):
    files = []
    for root, _, names in os.walk(tweak_dir):
        for n in names:
            if n.lower().endswith(".ini"):
                files.append(os.path.join(root, n))
    files.sort()
    sections = []
    for path in files:
        for s in parse_ini(path):
            s["file"] = os.path.relpath(path, tweak_dir).replace(os.sep, "/")
            sections.append(s)
    return files, sections


# ------------------------------------------------------------------ the class table

def load_class_table(inv):
    """classes.csv + class_properties.csv -> supers, class -> packages, class -> {property: (kind, type, flags)}."""
    supers, pkgs_of, flags = {}, collections.defaultdict(set), {}
    with open(os.path.join(inv, "classes.csv"), newline="") as fh:
        for r in csv.DictReader(fh):
            supers.setdefault(r["class"], r["super"])
            pkgs_of[r["class"]].add(r["package"])
            flags.setdefault(r["class"], r["class_flags"])
    decl = collections.defaultdict(dict)
    with open(os.path.join(inv, "class_properties.csv"), newline="") as fh:
        for r in csv.DictReader(fh):
            decl[r["class"]].setdefault(r["property"].lower(),
                                        (r["kind"], r["friendly_type"], r["property_flags"]))
    return supers, pkgs_of, decl, flags


def chain_of(cls, supers):
    out, cur, seen = [], cls, set()
    while cur and cur not in seen:
        seen.add(cur)
        out.append(cur)
        cur = supers.get(cur)
    return out


# ------------------------------------------------------------------ decoded defaults

def load_defaults_module():
    spec = importlib.util.spec_from_file_location("class_defaults", os.path.join(ROOT, "tools", "class-defaults.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def decode_defaults(system_dir, wanted):
    """{class: {property_lower: (kind, value)}} for the classes in `wanted`, through `tools/class-defaults.py`.

    The same locator the `defaults-emit` sweep uses (`candidates` -> `guarded` -> `choose`), so a class whose
    block the committed coverage calls unlocated stays unlocated here rather than being forced. Properties are
    decoded with values (`read_block(..., True)`) because the comparison needs them; only the verdict is written.
    """
    cd = load_defaults_module()
    prop = cd.load_prop_stream()
    declared = cd.declared_properties()
    kinds = cd.declared_kinds()
    supers = cd.super_map()

    wanted_l = {w.lower(): w for w in wanted}

    def known_for(cls):
        out, seen, cur = set(), set(), cls
        while cur and cur not in seen:
            seen.add(cur)
            out |= declared.get(cur, set())
            cur = supers.get(cur)
        return out

    out = {}
    for name in sorted(os.listdir(system_dir)):
        if not name.lower().endswith(".u"):
            continue
        pkg = ue2pkg.Package(os.path.join(system_dir, name))
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        for exp in pkg.exports:
            if pkg.class_name_of(exp) != "Class":
                continue
            cls = pkg.name(exp["name"])
            if cls.lower() not in wanted_l:
                continue
            cls = wanted_l[cls.lower()]
            kinds_cls = cd.kinds_for(cls, kinds, supers)
            known = known_for(cls)
            cands, data = cd.candidates(pkg, prop, exp, kinds=kinds_cls, floor=cd.MIN_PROPERTIES)
            cands, _origins = cd.guarded(cands, data, pkg, known, kinds_cls, len(pkg.imports or []))
            if not cands:
                continue
            _score, _count, start, _names, _bad = cd.choose(cands, known, declared.get(cls, set()))
            props, _end, _reason = prop.read_block(data[start:], pkg, True)
            block = {}
            for p in props:
                block.setdefault(p["name"].lower(), (kinds_cls.get(p["name"]), p.get("value")))
            out.setdefault(cls, {}).update(block)
    return out


def config_names(system_dir, wanted):
    """{(package, class): config name} from the class declaration in the shipped `ScriptText`.

    The file a class reads is its own `config(...)` name -- the `Tweak_<name>` composition is
    `docs/systems/CHECKPOINTS.md` -- so the config name decides whether a section's *placement* can be read at all,
    independent of the section name.
    """
    out = {}
    for name in sorted(os.listdir(system_dir)):
        if not name.lower().endswith(".u"):
            continue
        pkgname = name[:-2]
        pkg = ue2pkg.Package(os.path.join(system_dir, name))
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        for exp in pkg.exports:
            if pkg.class_name_of(exp) != "Class":
                continue
            cls = pkg.name(exp["name"])
            if (pkgname.lower(), cls.lower()) not in wanted:
                continue
            try:
                text = pkg.script_text(exp)
            except ValueError:
                text = None
            if not text:
                out[(pkgname.lower(), cls.lower())] = None
                continue
            m = CLASS_RE.search(text[:4000])
            cm = CONFIG_RE.search(m.group(0)) if m else CONFIG_RE.search(text[:4000])
            out[(pkgname.lower(), cls.lower())] = cm.group(1) if cm else None
    return out


def file_for_config(config):
    """`Tweak_Misc_StargateHUD` -> `misc/stargatehud.ini` under `System/tweak`; None for another prefix."""
    if not config or not config.lower().startswith("tweak_"):
        return None
    parts = config[len("Tweak_"):].split("_")
    if not parts or not all(parts):
        return None
    return "/".join(parts).lower() + ".ini"


# ------------------------------------------------------------------ value comparison

COMPARABLE = {"UFloatProperty": "float", "UIntProperty": "int", "UByteProperty": "int", "UBoolProperty": "bool",
              "UNameProperty": "name", "UStrProperty": "string", "UObjectProperty": "object",
              "UClassProperty": "object"}


def ini_value(shape, raw):
    """The tuned value in a comparable form, or None when the shape is out of scope (struct, array, ...)."""
    if shape is None:
        return None
    raw = raw.strip()
    try:
        if shape == "float":
            return float(raw)
        if shape == "int":
            return int(raw, 0)
        if shape == "bool":
            low = raw.lower()
            return {"1": True, "true": True, "0": False, "false": False}.get(low)
        if shape == "name":
            if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "\"'":
                raw = raw[1:-1]
            return raw.lower()
        if shape == "string":
            if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "\"'":
                raw = raw[1:-1]
            return raw
        if shape == "object":
            if "'" in raw:
                raw = raw.split("'")[1]
            return raw.rsplit(".", 1)[-1].lower()
    except ValueError:
        return None
    return None


def decoded_value(shape, value):
    """The decoded default in the same form; `read_block` types the tag, not the property, so bools/ints are strict."""
    if shape is None or value is None:
        return None
    if shape == "float":
        return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None
    if shape == "int":
        return int(value) if isinstance(value, int) and not isinstance(value, bool) else None
    if shape == "bool":
        return value if isinstance(value, bool) else None
    if shape == "name":
        return value.lower() if isinstance(value, str) else None
    if shape == "string":
        return value if isinstance(value, str) else None
    if shape == "object":
        return value.split("'")[1].rsplit(".", 1)[-1].lower() if isinstance(value, str) and "'" in value else None
    return None


# ------------------------------------------------------------------ the measurement

def build(system_dir, tweak_dir, inv):
    files, sections = read_corpus(tweak_dir)
    supers, pkgs_of, decl, flags = load_class_table(inv)

    for s in sections:
        pkg, _, cls = s["name"].partition(".")
        s["package"], s["class"] = (pkg, cls) if cls else ("", pkg)

    # UnrealScript names are case-insensitive and the corpus spells them inconsistently, so every lookup below
    # goes through the class table's own spelling; a section's text is kept as written for the artifact.
    canon = {c.lower(): c for c in supers}
    for s in sections:
        s["class_l"] = s["class"].lower()
        s["canon"] = canon.get(s["class"].lower(), s["class"])

    by_class = collections.defaultdict(list)
    for s in sections:
        by_class[s["class_l"]].append(s)

    # Every class on a section class's chain needs a decoded block: an inherited property's default lives on the
    # ancestor, and a comparison that decodes only the 324 section classes calls 1,201 of them "no default".
    needed = set()
    for s in sections:
        needed.update(chain_of(s["canon"], supers))
    defaults = decode_defaults(system_dir, needed)
    cfgs = config_names(system_dir, {(s["package"].lower(), s["class_l"]) for s in sections})

    def declaration(cls, key):
        """(kind, friendly, flags, declaring class) for `key` on `cls`'s chain, or (None, ...)."""
        for c in chain_of(cls, supers):
            hit = decl.get(c, {}).get(key)
            if hit is not None:
                return hit + (c,)
        return None

    def effective_default(cls, key):
        """(kind, value) for `key` on the nearest class in `cls`'s chain that decodes it, or None; plus whether
        any class on the chain decodes a block at all."""
        known = False
        for c in chain_of(cls, supers):
            block = defaults.get(c)
            if block:
                known = True
                if key in block:
                    return block[key], True
        return None, known

    # ---- section rows
    section_rows = []
    for cls_key, group in sorted(by_class.items()):
        cls, pkg = group[0]["canon"], group[0]["package"]
        pkgs = pkgs_of.get(cls) if cls in pkgs_of else pkgs_of.get(group[0]["class"])
        if not pkg:
            resolution = "no_package"
        elif pkgs is None:
            resolution = "absent"
        elif pkg.lower() in {p.lower() for p in pkgs}:
            resolution = "ok"
        else:
            resolution = "package_mismatch"
        conflicts = set()
        if len(group) > 1:
            vals = collections.defaultdict(set)
            for s in group:
                for k, idx, v in s["pairs"]:
                    vals[(k, idx)].add(v.strip())
            conflicts = {k for (k, _i), seen in vals.items() if len(seen) > 1}
        for occ, s in enumerate(group, 1):
            keys = {(k, i) for k, i, _v in s["pairs"]}
            cfg_keys = dec_keys = und_keys = 0
            for k, _idx in keys:
                hit = declaration(cls, k)
                if hit is None:
                    und_keys += 1
                elif "0x4000" in hit[2]:
                    cfg_keys += 1
                else:
                    dec_keys += 1
            cfgname = cfgs.get((s["package"].lower(), s["class_l"]))
            want = file_for_config(cfgname)
            if pkgs is None:
                match = "class_absent"
            elif want is None:
                match = "config_other" if cfgname else "no_config"
            elif want == s["file"].lower():
                match = "match"
            else:
                match = "other_file"
            section_rows.append({
                "file": s["file"], "line": s["line"], "section": s["name"], "package": s["package"],
                "class": s["class"], "resolution": resolution, "keys": len(keys),
                "key_lines": len(s["pairs"]),
                "config_keys": cfg_keys, "declared_keys": dec_keys, "undeclared_keys": und_keys,
                "empty": 1 if not s["pairs"] else 0, "duplicate_occurrence": occ if len(group) > 1 else 1,
                "duplicate_conflict_keys": len(conflicts) if len(group) > 1 else 0, "file_match": match,
                "config_flag": "yes" if "0x4:Config" in flags.get(cls, "") else "no",
            })

    def compare(cls, key, idx, values):
        """How a tuned value relates to the class chain's decoded default: one rule for own and inherited keys.

        The chain's nearest explicit default is the comparison base, so an inherited key is judged against the
        value the derived class would otherwise have -- which is what makes an inherited key's consequence
        visible rather than only its existence.
        """
        if idx:
            return "uncompared"
        hit = declaration(cls, key)
        shape = COMPARABLE.get(hit[0]) if hit else None
        dflt, known = effective_default(cls, key)
        if not known:
            return "no_block"
        if dflt is None:
            return "no_default"
        verdicts = set()
        for value in values:
            a = ini_value(shape, value)
            b = decoded_value(shape, dflt[1])
            if a is None or b is None:
                verdicts.add("uncompared")
            elif shape == "float":
                verdicts.add("same" if abs(a - b) <= 1e-6 * max(1.0, abs(b)) else "differs")
            else:
                verdicts.add("same" if a == b else "differs")
        return verdicts.pop() if len(verdicts) == 1 else "conflict"

    # ---- key rows: one per (class, key[, index]) with the reach that key has
    key_rows = []
    for cls_key, group in sorted(by_class.items()):
        cls = group[0]["canon"]
        ch = chain_of(cls, supers)
        own = collections.OrderedDict()
        for s in group:
            for k, idx, v in s["pairs"]:
                own.setdefault((k, idx), []).append(v.strip())
        ancestors = [c for c in ch[1:] if c.lower() in by_class]
        inherited = collections.OrderedDict()
        for c in ancestors:
            for s in by_class[c.lower()]:
                for k, idx, v in s["pairs"]:
                    if (k, idx) not in own:
                        inherited.setdefault((k, idx), (c, v.strip()))
        for (k, idx), values in own.items():
            hit = declaration(cls, k)
            verdict = compare(cls, k, idx, values)
            key_rows.append({
                "class": cls, "key": k, "indexed": 1 if idx else 0, "occurrences": len(values),
                "declaration": "own" if hit and hit[3].lower() == cls.lower() else ("inherited" if hit else "absent"),
                "config": "yes" if hit and "0x4000" in hit[2] else "no",
                "kind": hit[0] if hit else "", "source": "own", "default": verdict,
            })
        for (k, idx), (owner, _value) in inherited.items():
            hit = declaration(cls, k)
            key_rows.append({
                "class": cls, "key": k, "indexed": 1 if idx else 0, "occurrences": 0,
                "declaration": "own" if hit and hit[3].lower() == cls.lower() else ("inherited" if hit else "absent"),
                "config": "yes" if hit and "0x4000" in hit[2] else "no",
                "kind": hit[0] if hit else "", "source": "ancestor:" + owner,
                "default": compare(cls, k, idx, [_value]),
            })
    key_rows.sort(key=lambda r: (r["class"].lower(), r["key"], r["indexed"], r["source"]))
    summary = summarise(files, section_rows, key_rows)
    return section_rows, key_rows, summary


def summarise(files, section_rows, key_rows):
    """The totals the doc renders, each recomputable from the two row artifacts (that is what `--check` does)."""
    own = [r for r in key_rows if r["source"] == "own"]
    anc = [r for r in key_rows if r["source"] != "own"]
    repeated = collections.Counter(r["section"].lower() for r in section_rows)
    m = collections.OrderedDict()
    m["files"] = (len(files), "`System/tweak/**.ini`")
    m["section_occurrences"] = (len(section_rows), "every `[Class.Path]` line in the corpus")
    m["section_names"] = (len(repeated), "case-insensitive; UnrealScript names are")
    m["section_names_exact"] = (len({r["section"] for r in section_rows}), "byte-distinct headers")
    m["classes"] = (len({r["class"].lower() for r in section_rows}), "distinct class paths")
    m["class_resolved"] = (sum(1 for r in section_rows if r["resolution"] == "ok"),
                           "package prefix is the class's own package")
    m["class_package_mismatch"] = (sum(1 for r in section_rows if r["resolution"] == "package_mismatch"),
                                   "class exists under another package")
    m["class_absent"] = (sum(1 for r in section_rows if r["resolution"] == "absent"),
                         "no class of that name in the 2,319-class table")
    m["empty_sections"] = (sum(1 for r in section_rows if str(r["empty"]) == "1"), "header with no key line")
    m["duplicate_sections"] = (sum(1 for n, c in repeated.items() if c > 1), "names occurring more than once")
    m["duplicate_conflicts"] = (sum(1 for r in section_rows
                                    if str(r["duplicate_conflict_keys"]) not in ("", "0")),
                                "occurrences that disagree on a key's value")
    m["key_lines"] = (sum(int(r["key_lines"]) for r in section_rows), "key lines over all occurrences")
    m["keys_distinct"] = (sum(int(r["keys"]) for r in section_rows), "distinct (key, index) pairs per section")
    m["keys_own"] = (len(own), "distinct (class, key, index) triples a class's own section sets")
    m["keys_inherited"] = (len(anc), "keys only an ancestor's section carries")
    m["keys_inherited_config"] = (sum(1 for r in anc if r["config"] == "yes"),
                                  "inherited keys the loader could apply")
    m["keys_inherited_undeclared"] = (sum(1 for r in anc if r["declaration"] == "absent"),
                                      "inherited keys naming no property")
    m["keys_config"] = (sum(1 for r in own if r["config"] == "yes"),
                        "naming a `CPF_Config` property: the loader can apply them")
    m["keys_declared_not_config"] = (sum(1 for r in own if r["config"] == "no" and r["declaration"] != "absent"),
                                     "property exists but is not `CPF_Config`")
    m["keys_undeclared"] = (sum(1 for r in own if r["declaration"] == "absent"), "no such property on the chain")
    m["keys_indexed"] = (sum(1 for r in own if str(r["indexed"]) == "1"), "array-element keys (`Key[0]`)")
    m["classes_with_ancestor_section"] = (len({r["class"] for r in anc}), "classes an ancestor section feeds")
    m["flags_config"] = (sum(1 for r in section_rows if r["config_flag"] == "yes"),
                         "class record carries `0x4:Config`")
    m["flags_no_config"] = (sum(1 for r in section_rows if r["config_flag"] == "no"),
                            "class record has no `Config` flag: the loader never asks it for an ini")
    m["flags_config_no_name"] = (sum(1 for r in section_rows
                                     if r["config_flag"] == "yes" and r["file_match"] == "no_config"),
                                 "flagged `Config` but declaring no `config(...)` name")
    for field, label in (("match", "the class's own config file"),
                         ("other_file", "another class's file"),
                         ("config_other", "a class with a non-`Tweak_` config name"),
                         ("no_config", "a class declaring no `config(...)`"),
                         ("class_absent", "a class not in the table")):
        m["file_" + field] = (sum(1 for r in section_rows if r["file_match"] == field), label)
    for verdict, label in (("same", "restate the decoded default"), ("differs", "tune it"),
                           ("no_default", "name a property the chain decodes no default for"),
                           ("no_block", "name a property on a chain with no located defaults block"),
                           ("uncompared", "carry a shape out of scope (struct, array, object)"),
                           ("conflict", "disagree between duplicate occurrences")):
        m["default_" + verdict] = (sum(1 for r in own if r["default"] == verdict), label)
        m["inherited_" + verdict] = (sum(1 for r in anc if r["default"] == verdict),
                                     "inherited keys that would " + label)
    return m


# ------------------------------------------------------------------ writing

def write(section_rows, key_rows, summary, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    written = []
    path = os.path.join(out_dir, "tweak_sections.csv")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=SECTION_FIELDS, lineterminator="\n")
        w.writeheader()
        for r in section_rows:
            w.writerow({k: r.get(k, "") for k in SECTION_FIELDS})
    written.append(path)
    path = os.path.join(out_dir, "tweak_keys.csv")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=KEY_FIELDS, lineterminator="\n")
        w.writeheader()
        for r in key_rows:
            w.writerow({k: r.get(k, "") for k in KEY_FIELDS})
    written.append(path)
    path = os.path.join(out_dir, "tweak_summary.csv")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["metric", "value", "detail"])
        for metric, (value, detail) in summary.items():
            w.writerow([metric, value, detail])
    written.append(path)
    for p in written:
        print("wrote %s" % os.path.relpath(p, ROOT))
    return written


def doc_table(summary):
    """The generated block: the corpus in one table, every number from `tweak_summary.csv`."""
    s = {k: v[0] for k, v in summary.items()}
    lines = ["| | count | |", "|---|---:|---|"]
    rows = [
        ("INI files", "files", ""),
        ("section headers", "section_occurrences", "%d distinct names, %d byte-distinct spellings"
         % (s["section_names"], s["section_names_exact"])),
        ("classes named", "classes", "a section is a class path, not a file name"),
        ("  resolved to the class's own package", "class_resolved", "live section"),
        ("  package prefix names another package", "class_package_mismatch", "names nothing"),
        ("  no such class", "class_absent", "dead section"),
        ("empty sections", "empty_sections", "header, no key line"),
        ("names occurring more than once", "duplicate_sections", "%d occurrences disagree on a value"
         % s["duplicate_conflicts"]),
        ("key lines", "key_lines", "%d distinct (key, index) pairs once a section's repeats collapse"
         % s["keys_distinct"]),
        ("keys a class's own section sets", "keys_own", "distinct (class, key, index)"),
        ("  naming a `config` property", "keys_config", "`CPF_Config` on the chain: the loader can apply them"),
        ("  naming a declared, non-config property", "keys_declared_not_config", "declared, never loaded"),
        ("  naming no property at all", "keys_undeclared", "inert"),
        ("  array-element keys", "keys_indexed", "`Key[0]` and friends"),
        ("**only an ancestor's section carries**", None, ""),
        ("keys on that surface", "keys_inherited", "reachable only through the inheritance rule"),
        ("  naming a `config` property", "keys_inherited_config", "the part of it the loader can apply"),
        ("  naming no property", "keys_inherited_undeclared", "inert even if the rule holds"),
        ("classes an ancestor section feeds", "classes_with_ancestor_section", "the inheritance rule's population"),
        ("sections in the class's own config file", "file_match", "the file the class reads"),
        ("sections in another class's file", "file_other_file", "read only if sections are looked up corpus-wide"),
        ("classes declaring another config name", "file_config_other", "e.g. `config(User)`"),
        ("classes declaring no `config(...)`", "file_no_config", "no file name to open"),
        ("class record with `0x4:Config`", "flags_config", "the flag the loader tests"),
        ("  flagged but naming no `config(...)`", "flags_config_no_name", "flag set, file name missing"),
    ]
    for label, key, note in rows:
        if key is None:
            lines.append("| %s | | |" % label)
        else:
            lines.append("| %s | %d | %s |" % (label, s[key], note))
    lines.append("| | | |")
    lines.append("| **own keys against the decoded class defaults** | | |")
    for verdict in DEFAULTS:
        lines.append("| %s | %d | %s |" % (verdict, s["default_" + verdict], summary["default_" + verdict][1]))
    lines.append("| | | |")
    lines.append("| **inherited keys against the same defaults** | | |")
    for verdict in DEFAULTS:
        lines.append("| %s | %d | %s |"
                     % (verdict, s["inherited_" + verdict], summary["inherited_" + verdict][1]))
    return "\n".join(lines)


def splice(text, name, block):
    start = "<!-- generated:%s -->" % name
    end = "<!-- /generated:%s -->" % name
    i, j = text.find(start), text.find(end)
    if i < 0 or j < 0 or j < i:
        return None
    return text[:i + len(start)] + "\n" + block + "\n" + text[j:]


def read_summary():
    path = os.path.join(ROOT, "inventory", "tweak_summary.csv")
    if not os.path.isfile(path):
        return None
    out = collections.OrderedDict()
    with open(path, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            out[r["metric"]] = (int(r["value"]), r["detail"])
    return out


def write_doc(path=DOC):
    summary = read_summary()
    if summary is None:
        print("FAIL tweak-census: inventory/tweak_summary.csv is missing or unreadable")
        return 1
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    new = splice(text, "tuning", doc_table(summary))
    if new is None:
        print("FAIL tweak-census: %s has no <!-- generated:tuning --> markers" % os.path.relpath(path, ROOT))
        return 1
    if new != text:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(new)
        print("wrote %s" % os.path.relpath(path, ROOT))
    else:
        print("ok   tweak-census: %s is current" % os.path.relpath(path, ROOT))
    return 0


# ------------------------------------------------------------------ the check

def check(path=DOC):
    """Reconcile the three committed artifacts with each other and the doc block. No dump, no writing.

    The corpus cannot be re-read without the dump, but its own arithmetic can be: the section rows' key counts
    must equal the key rows' occurrences, every verdict must be a declared name, each section's key split must add
    up, the summary must equal the counts recomputed from the rows, and the doc block must be the one those rows
    render. A hand-edited or half-regenerated artifact fails on one of those.
    """
    base = os.path.join(ROOT, "inventory")
    paths = {n: os.path.join(base, "tweak_%s.csv" % n) for n in ("sections", "keys", "summary")}
    for n, p in paths.items():
        if not os.path.isfile(p):
            print("FAIL tweak-census: missing %s" % os.path.relpath(p, ROOT))
            return 1
    with open(paths["sections"], newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames != SECTION_FIELDS:
            print("FAIL tweak-census: tweak_sections.csv header is %r" % (reader.fieldnames,))
            return 1
        sections = list(reader)
    with open(paths["keys"], newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames != KEY_FIELDS:
            print("FAIL tweak-census: tweak_keys.csv header is %r" % (reader.fieldnames,))
            return 1
        keys = list(reader)
    if not sections or not keys:
        print("FAIL tweak-census: an artifact has no rows")
        return 1

    total_lines = 0
    for r in sections:
        for field, allowed in (("resolution", RESOLUTIONS), ("file_match", FILE_MATCH)):
            if r[field] not in allowed:
                print("FAIL tweak-census: %s %s %r" % (r["section"], field, r[field]))
                return 1
        split = int(r["config_keys"]) + int(r["declared_keys"]) + int(r["undeclared_keys"])
        if split != int(r["keys"]):
            print("FAIL tweak-census: %s:%s keys %s != %d + %d + %d"
                  % (r["file"], r["line"], r["keys"], int(r["config_keys"]), int(r["declared_keys"]),
                     int(r["undeclared_keys"])))
            return 1
        if int(r["key_lines"]) < int(r["keys"]):
            print("FAIL tweak-census: %s:%s carries fewer key lines than distinct keys" % (r["file"], r["line"]))
            return 1
        total_lines += int(r["key_lines"])
    occ = 0
    for r in keys:
        if r["declaration"] not in DECLARATIONS:
            print("FAIL tweak-census: %s.%s declaration %r" % (r["class"], r["key"], r["declaration"]))
            return 1
        if r["default"] and r["default"] not in DEFAULTS:
            print("FAIL tweak-census: %s.%s default %r" % (r["class"], r["key"], r["default"]))
            return 1
        is_own = r["source"] == "own"
        if not is_own and not r["source"].startswith("ancestor:"):
            print("FAIL tweak-census: %s.%s source %r" % (r["class"], r["key"], r["source"]))
            return 1
        if not r["default"]:
            print("FAIL tweak-census: %s.%s carries no default verdict" % (r["class"], r["key"]))
            return 1
        if is_own and int(r["occurrences"]) < 1:
            print("FAIL tweak-census: %s.%s is an own key with no occurrence" % (r["class"], r["key"]))
            return 1
        if not is_own and int(r["occurrences"]):
            print("FAIL tweak-census: %s.%s is inherited but carries occurrences" % (r["class"], r["key"]))
            return 1
        occ += int(r["occurrences"])
    if occ != total_lines:
        print("FAIL tweak-census: key rows account for %d key lines, the section rows carry %d" % (occ, total_lines))
        return 1
    summary = read_summary()
    if summary is None:
        print("FAIL tweak-census: tweak_summary.csv does not parse")
        return 1
    recomputed = summarise([""] * summary["files"][0], sections, keys)
    for metric, (value, _detail) in recomputed.items():
        if summary[metric][0] != value:
            print("FAIL tweak-census: summary %s says %d, the rows say %d"
                  % (metric, summary[metric][0], value))
            return 1
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        new = splice(text, "tuning", doc_table(summary))
        if new is None:
            print("FAIL tweak-census: %s lost its generated markers" % os.path.relpath(path, ROOT))
            return 1
        if new != text:
            print("FAIL tweak-census: %s's generated block is stale (`--write-doc`)" % os.path.relpath(path, ROOT))
            return 1
    print("ok   tweak-census: %d sections, %d key rows, %d key lines reconcile; doc block current"
          % (len(sections), len(keys), total_lines))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump", help="the fork's System directory (the corpus is under its `tweak/`)")
    ap.add_argument("--tweak", help="corpus directory (default: <dump>/tweak)")
    ap.add_argument("--inventory", default=os.path.join(ROOT, "inventory"),
                    help="where classes.csv and class_properties.csv are read from")
    ap.add_argument("--check", action="store_true", help="reconcile the committed artifacts; no dump, no writing")
    ap.add_argument("--write-doc", action="store_true", help="render the generated block from the artifacts")
    ap.add_argument("-o", "--out", help="artifact directory (default: inventory/ beside the tool)")
    args = ap.parse_args()

    if args.check:
        return check()
    if args.write_doc:
        return write_doc()
    if not args.dump:
        ap.error("--dump is required to read the corpus (or pass --check / --write-doc)")
    system_dir = args.dump
    tweak_dir = args.tweak or os.path.join(system_dir, "tweak")
    if not os.path.isdir(tweak_dir):
        ap.error("no corpus at %r" % tweak_dir)
    section_rows, key_rows, summary = build(system_dir, tweak_dir, args.inventory)
    for metric in ("files", "section_occurrences", "section_names", "classes", "class_resolved", "key_lines",
                   "keys_own", "keys_inherited", "keys_config", "keys_undeclared", "default_same", "default_differs",
                   "file_match", "file_other_file"):
        print("  %-26s %s" % (metric, summary[metric][0]))
    write(section_rows, key_rows, summary, args.out or os.path.join(ROOT, "inventory"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
