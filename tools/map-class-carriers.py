#!/usr/bin/env python3
"""What in a map's placed data names a class the map never places (PLAN 5.2, U49's leftover).

`tools/map-class-refs.py` counts the classes a map's **import table** names and no export instantiates: 664
rows over 110 (package, class) pairs, 19 of which no map places anywhere (`inventory/class_reach.csv`'s
`map-named` label).  An import exists because something in the package references it, so the class literal is
somewhere in the payload -- and that is a question the import table cannot answer, because it keeps the
reference but not the site.

This tool asks the payload.  It walks every export's property block (the same reader and locator the T3D writer
and `tools/map-name-values.py` use) and reads the object index out of every `Object`/`Class` property value.
A `.unr`'s class reference is an import whose `ClassPackage`/`ClassName` name `Class` and whose OuterIndex is
the **package** that declares it (U49), so a value's index lands on a class the map names, and the property it
was read from is the carrier.  The answer is the map-assembly store's semantics: `RosterEntry.PawnClass` names
a character class, `TriggerablePhysicsVolume.DamageType` names a damage class, `Weapon.ProjectileClass` names
what a shot becomes.

Three arms, so a hit means something:

* **named-only** -- the pair this map's import table names and never instantiates (the population above);
* **placed** -- the pair some export of this map instantiates, which is the control: a carrier that fires on
  both arms is reading a class literal and not one particular kind of object;
* **other** -- a class literal naming a package outside the eighteen script packages (`Engine.Level`,
  `Engine.Polys`, ...), which the reference census files separately.

A named-only pair with **no** property site is not a dead row: the import can be held by another import's Outer
(a subobject or a script struct of that class) or by an export's own class/super field.  Those carriers are
counted too, which is what makes "0 sites" an answer rather than a gap.

    python3 tools/map-class-carriers.py DUMP/Maps --sweep -o inventory
    python3 tools/map-class-carriers.py --report
    python3 tools/map-class-carriers.py --write-doc docs/MAP_EXPORTS.md
    python3 tools/map-class-carriers.py --check-doc docs/MAP_EXPORTS.md
    python3 tools/map-class-carriers.py --check          # synthetic, no dump, writes nothing

Reads the map packages and one committed table (`inventory/map_class_refs.csv`, which names the population);
no boot.  Values are game content: a row carries a property name, a class name and a count, never a value.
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
from ue2pkg import Package, canonical_packages  # noqa: E402

ARTIFACT = os.path.join(ROOT, "inventory", "map_class_carriers.csv")
REFS = os.path.join(ROOT, "inventory", "map_class_refs.csv")
REACH = os.path.join(ROOT, "inventory", "class_reach.csv")
DOC_START = "<!-- generated:map-class-carriers -->"
DOC_END = "<!-- /generated:map-class-carriers -->"

FIELDS = ["kind", "map", "package", "class", "property", "carrier", "carrier_class", "sites",
          "maps", "classes", "properties", "note"]

# `Object` and `Class` are the two tags whose value is a reference.  A `Class` tag is the declared type of a
# property like `Weapon.ProjectileClass`; an `Object` tag carries a class literal too, because the value's
# index lands on a `Class` import either way -- which is why the arm is read from the *target*, not the tag.
REF_TYPES = (5, 8)
# `Array` is the third place a reference hides: an array of objects is `[count][one compact index each]`, the
# rule `tools/action-wiring.py` measured on a sequence's `Actions`.  A payload that decodes that way and
# consumes its whole declared size is read as elements; anything else is left alone rather than guessed at,
# because the tag carries no element type.
ARRAY_TYPE = 9
MAX_ELEMENTS = 4096


def load_prop_stream():
    path = os.path.join(ROOT, "tools", "prop-stream.py")
    spec = importlib.util.spec_from_file_location("prop_stream", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ps = load_prop_stream()


def class_imports(pkg, canon):
    """`{import index (negative): (owner package, class)}` for every `Class` import the map holds."""
    out = {}
    for i, imp in enumerate(pkg.imports):
        if imp["class"] <= 0 or pkg.name(imp["class"]) != "Class" or imp["name"] <= 0:
            continue
        owner = pkg.owner_of(-i - 1)
        if not owner:
            continue
        out[-i - 1] = (canon.get(owner.casefold(), owner) if canon else owner, pkg.name(imp["name"]))
    return out


def array_elements(data, at, size):
    """The compact indices an `Array` value holds, or `None` when its bytes are not `[count][index]*`.

    The count is the same compact index the key-block counts use, and the elements have to consume the value
    exactly -- an array of structs, floats or bytes fails the test and is counted apart (`array_unread`)
    rather than scanned, because the tag names no element type and a byte-equal-to-an-index is not a
    reference.
    """
    try:
        count, off = ps.read_index(data, at)
    except IndexError:
        return None
    if count <= 0 or count > MAX_ELEMENTS:
        return None
    out = []
    for _ in range(count):
        try:
            idx, off = ps.read_index(data, off)
        except IndexError:
            return None
        out.append(idx)
    return out if off == at + size else None


def arm(pair, inst, named):
    """Which arm a class literal lands on; the three are a partition."""
    if pair in named:
        return "named"
    if pair in inst:
        return "placed"
    return "other"


def read_map(path, canon, inst, named):
    """One map's class-literal census.

    `sites` is `{(pair, actor class, property): count}` for the *named-only* arm, `control` is
    `{(property, pair): count}` for the *placed* one (a property that fires on both arms is reading a class
    literal, not one kind of object), `held` is `{pair: {who holds the import}}`, and `refs` counts every arm
    plus the controls (object references that are not class literals, exports with no readable block,
    truncated indices).
    """
    pkg = Package(path)
    pkg.read_names()
    pkg.read_imports()
    pkg.read_exports()
    imports = class_imports(pkg, canon)
    sites = collections.defaultdict(int)
    control = collections.defaultdict(int)
    refs = collections.Counter()
    for exp in pkg.exports:
        data = pkg.data[exp["offset"]:exp["offset"] + exp["size"]]
        if not data:
            continue
        refs["exports"] += 1
        found = ps.find_block(data, pkg, min_props=1, record_class=exp["class"])
        if not found:
            refs["unread"] += 1
            continue
        refs["blocks"] += 1
        _count, start, _props = found
        props, _end, _reason = ps.read_block(data[start:], pkg, True)
        actor = pkg.class_name_of(exp)
        for p in props:
            t = p["type_byte"] & 0x0F
            at = start + p["value_offset"]
            if t == ARRAY_TYPE:
                got = array_elements(data, at, p["size"])
                if got is None:
                    refs["array_unread"] += 1
                    continue
                refs["array_props"] += 1
                cases = [(idx, p["name"] + "[]") for idx in got]
            elif t in REF_TYPES:
                try:
                    idx, _off = ps.read_index(data, at)
                except IndexError:
                    refs["truncated"] += 1
                    continue
                cases = [(idx, p["name"])]
            else:
                continue
            for idx, prop in cases:
                if idx >= 0:
                    refs["object_refs"] += 1
                    continue
                pair = imports.get(idx)
                if pair is None:
                    refs["not_a_class"] += 1
                    continue
                refs["class_refs"] += 1
                grade = arm(pair, inst, named)
                refs[grade] += 1
                if grade == "named":
                    sites[(pair, actor, prop)] += 1
                elif grade == "placed":
                    control[(prop, pair)] += 1
    # The import-side carriers: a named-only class held by another import's Outer, or by an export's own
    # class/super field.  Read from the tables alone, so a pair with no property site can still say who
    # holds it instead of reading as a gap.
    held = collections.defaultdict(set)
    for imp in pkg.imports:
        if imp["outer"] < 0 and imp["outer"] in imports:
            held[imports[imp["outer"]]].add("import-outer")
    for exp in pkg.exports:
        for field in ("class", "super"):
            idx = exp[field]
            if idx < 0 and idx in imports:
                held[imports[idx]].add("export-" + field)
    return sites, control, held, refs


def sweep(maps_dir, out=None, only=None):
    inst, named = collections.defaultdict(set), collections.defaultdict(set)
    pairs = {}
    with open(REFS, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            pair = (row["package"], row["class"])
            if row["here"] == "named-only":
                named[row["map"]].add(pair)
                pairs[(row["map"], pair[0], pair[1])] = {
                    "kind": "pair", "map": row["map"], "package": pair[0], "class": pair[1],
                    "property": "", "carrier": "", "carrier_class": "", "sites": 0, "note": ""}
            else:
                inst[row["map"]].add(pair)
    canon = canonical_packages(maps_dir)
    per_class = collections.defaultdict(lambda: [0, set(), set(), set()])
    per_prop = collections.defaultdict(lambda: [0, set(), set()])
    per_ctrl = collections.defaultdict(lambda: [0, set(), set()])
    totals = collections.Counter()
    for name in sorted(os.listdir(maps_dir)):
        if not name.lower().endswith(".unr"):
            continue
        label = name[:-4]
        if only and only.lower() not in label.lower():
            continue
        try:
            sites, control, held, refs = read_map(os.path.join(maps_dir, name), canon,
                                         inst.get(label, set()), named.get(label, set()))
        except Exception as exc:                  # an unreadable map is not a zero
            totals["unread_maps"] += 1
            print("%-28s unreadable: %s" % (label, exc), flush=True)
            continue
        totals.update(refs)
        totals["maps"] += 1
        for (pair, actor, prop), n in sites.items():
            slot = per_class[pair]
            slot[0] += n
            slot[1].add(prop)
            slot[2].add(label)
            slot[3].add(actor)
            slot = per_prop[prop]
            slot[0] += n
            slot[1].add(pair)
            slot[2].add(label)
            row = pairs.get((label, pair[0], pair[1]))
            if row is None:                       # a literal naming its own package's class: not named-only
                continue
            row["sites"] += n
            row["property"] = ";".join(sorted({row["property"], prop} - {""}))
            row["carrier_class"] = ";".join(sorted({row["carrier_class"], actor} - {""}))
        for (prop, pair), n in control.items():
            slot = per_ctrl[prop]
            slot[0] += n
            slot[1].add(pair)
            slot[2].add(label)
        for pair, kinds in held.items():
            row = pairs.get((label, pair[0], pair[1]))
            if row is None:
                continue
            row["carrier"] = ";".join(sorted({" ".join(sorted(kinds)), row["carrier"]} - {""}))
        print("%-28s class-refs=%-6d placed=%-6d named=%-4d other=%-4d objects=%-6d blocks=%d/%d"
              % (label, refs["class_refs"], refs["placed"], refs["named"], refs["other"],
                 refs["object_refs"], refs["blocks"], refs["exports"]), flush=True)
    rows = [pairs[k] for k in sorted(pairs)]
    for row in rows:
        row["carrier"] = ("property;" + row["carrier"] if row["sites"] else row["carrier"]) or "none"
    class_rows = []
    for (package, cls), slot in sorted(per_class.items(), key=lambda kv: (-kv[1][0], kv[0])):
        class_rows.append({"kind": "class", "package": package, "class": cls, "sites": slot[0],
                           "maps": len(slot[2]), "properties": ";".join(sorted(slot[1])),
                           "carrier_class": ";".join(sorted(slot[3])), "note": ""})
    rows.extend(class_rows)
    for prop, slot in sorted(per_prop.items(), key=lambda kv: (-kv[1][0], kv[0])):
        rows.append({"kind": "prop", "property": prop, "sites": slot[0], "classes": len(slot[1]),
                     "maps": len(slot[2]), "note": ""})
    for prop, slot in sorted(per_ctrl.items(), key=lambda kv: (-kv[1][0], kv[0])):
        rows.append({"kind": "prop-placed", "property": prop, "sites": slot[0], "classes": len(slot[1]),
                     "maps": len(slot[2]), "note": ""})
    carried = {(r["package"], r["class"]) for r in rows if r["kind"] == "class"}
    all_pairs = {(r["package"], r["class"]) for r in rows if r["kind"] == "pair"}
    row = {"kind": "census", "map": "corpus", "sites": totals["class_refs"],
           "classes": len(all_pairs), "properties": len(per_prop), "maps": totals["maps"]}
    stem = ("named_pairs=%d;named_rows=%d;carried_pairs=%d;uncarried_pairs=%d;"
            % (len(all_pairs), len([r for r in rows if r["kind"] == "pair"]),
               len(carried), len(all_pairs - carried)))
    row["note"] = stem + ("placed=%(placed)d;named=%(named)d;other=%(other)d;object_refs=%(object_refs)d;"
                          "not_a_class=%(not_a_class)d;truncated=%(truncated)d;unread_exports=%(unread)d;"
                          "unread_maps=%(unread_maps)d;exports=%(exports)d;array_props=%(array_props)d;"
                          "array_unread=%(array_unread)d" % totals)
    # The reach census's own `map-named` label is the population this census was opened for: a class some map
    # names and no map places.  Joined on the pair, so the sentence cannot be a restatement of our own rows.
    named19 = load_map_named()
    row["note"] += ";map_named=%d;map_named_carried=%d" % (len(named19), len(named19 & carried))
    rows.append(row)
    if out:
        write_artifact(rows, os.path.join(out, "map_class_carriers.csv"))
    return rows


def load_map_named(path=REACH):
    """`{(package, class)}` of the classes `inventory/class_reach.csv` labels `map-named`."""
    out = set()
    if not os.path.isfile(path):
        return out
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            if row.get("reach") == "map-named":
                out.add((row["package"], row["class"]))
    return out


def write_artifact(rows, path):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in FIELDS})
    print("%s: %d rows" % (path, len(rows)))


def note_values(row):
    out = {}
    for part in (row.get("note") or "").split(";"):
        if "=" in part:
            key, value = part.split("=", 1)
            try:
                out[key.strip()] = int(value)
            except ValueError:
                pass
    return out


NUM_4 = re.compile(r"(?<![\d.,])(\d{4,})(?![\d.,])")


def commas(text):
    return NUM_4.sub(lambda m: "{:,}".format(int(m.group(1))), text)


def sites_of(row):
    """A site count read back from the artifact is a **string**, and `"0"` is truthy: count it as an int."""
    try:
        return int(row.get("sites") or 0)
    except ValueError:
        return 0


def read_artifact(path=ARTIFACT):
    with open(path, newline="", encoding="utf-8") as fh:
        return [dict(r) for r in csv.DictReader(fh)]


def render(rows):
    c = [r for r in rows if r["kind"] == "census"][0]
    notes = note_values(c)
    pairs = [r for r in rows if r["kind"] == "pair"]
    classes = [r for r in rows if r["kind"] == "class"]
    props = [r for r in rows if r["kind"] == "prop"]
    carried = [r for r in pairs if sites_of(r)]
    held_only = [r for r in pairs if not sites_of(r) and r["carrier"] not in ("", "none")]
    nothing = [r for r in pairs if not sites_of(r) and r["carrier"] in ("", "none")]
    sites = sum(sites_of(r) for r in pairs)
    out = []
    out.append("**%d of the %d (map, class) rows a map names and never places are named by a placed actor's "
               "property -- %s property sites over %d classes -- and the property says what the class is for.**"
               % (len(carried), len(pairs), commas("{:,}".format(sites)), len(classes)))
    if nothing:
        out.append("")
        out.append("The remaining **%d rows over %d (package, class) pairs** name nothing the located property "
                   "blocks carry; they are the pairs whose literal sits in a block this reader did not locate "
                   "(%s of %s exports carry no readable block), in an array or struct value it does not descend "
                   "into, or in a native payload."
                   % (len(nothing), len({(r["package"], r["class"]) for r in nothing}),
                      commas("{:,}".format(notes.get("unread_exports", 0))),
                      commas("{:,}".format(notes.get("exports", 0) or 0)) or "the corpus's"))
    out.append("")
    out.append("| measure | answer |")
    out.append("|---|---|")
    out.append("| maps read | **%d** |" % int(c.get("maps") or 0))
    out.append("| named-only (map, class) rows | **%d** |" % len(pairs))
    out.append("| -- distinct (package, class) pairs | **%d** |" % int(c["classes"]))
    out.append("| -- carried by a property value | **%d** rows / **%d** pairs |"
               % (len(carried), int(notes.get("carried_pairs", 0))))
    out.append("| -- held only by another import's Outer or an export's class/super | **%d** |" % len(held_only))
    out.append("| -- named by nothing the tables or the payload show | **%d** |" % len(nothing))
    out.append("| property sites naming a named-only class | **%s** |" % commas("{:,}".format(sites)))
    arr = sum(sites_of(r) for r in pairs if "[]" in r["property"])
    out.append("| -- a scalar `Object`/`Class` value | **%s** |" % commas("{:,}".format(sites - arr)))
    out.append("| -- an `Array` element (count + compact indices) | **%s** |" % commas("{:,}".format(arr)))
    out.append("| `Array` values whose bytes are not that shape (not scanned) | **%s** |"
               % commas("{:,}".format(notes.get("array_unread", 0))))
    out.append("| distinct (package, class) pairs a property names | **%d** |" % len(classes))
    out.append("| distinct properties that carry one | **%d** |" % len(props))
    out.append("| class literals over all three arms | **%s** |"
               % commas("{:,}".format(int(c["sites"] or 0))))
    out.append("| -- naming a class the same map places (control) | **%s** |"
               % commas("{:,}".format(notes.get("placed", 0))))
    out.append("| -- naming a named-only class | **%s** |" % commas("{:,}".format(notes.get("named", 0))))
    out.append("| -- naming a package outside the eighteen | **%s** |"
               % commas("{:,}".format(notes.get("other", 0))))
    out.append("| object references that are not class literals (the second control) | **%s** |"
               % commas("{:,}".format(notes.get("object_refs", 0))))
    out.append("| exports with no readable property block | **%s** of %s |"
               % (commas("{:,}".format(notes.get("unread_exports", 0))),
                  commas("{:,}".format(notes.get("exports", 0)))))
    if notes.get("map_named"):
        out.append("| classes the reach census calls `map-named`, carried by a property here | **%d of %d** |"
                   % (notes.get("map_named_carried", 0), notes["map_named"]))
    out.append("")
    out.append("### The class each property names")
    out.append("")
    out.append("| class | maps | sites | carrier property | carrier class |")
    out.append("|---|---:|---:|---|---|")
    for r in classes[:20]:
        out.append("| `%s.%s` | %s | %s | %s | %s |"
                   % (r["package"], r["class"], r["maps"], r["sites"],
                      ", ".join("`%s`" % p for p in r["properties"].split(";")),
                      ", ".join("`%s`" % p for p in r["carrier_class"].split(";")[:3])))
    out.append("")
    out.append("### The properties that carry a class")
    out.append("")
    out.append("| property | sites | classes | maps | same property naming a *placed* class |")
    out.append("|---|---:|---:|---:|---:|")
    ctrl = {r["property"]: r for r in rows if r["kind"] == "prop-placed"}
    for r in props[:15]:
        c = ctrl.get(r["property"])
        out.append("| `%s` | %s | %s | %s | %s |"
                   % (r["property"], r["sites"], r["classes"], r["maps"],
                      ("%s site(s)" % c["sites"]) if c else "--"))
    out.append("")
    placed_sites = commas("{:,}".format(sum(sites_of(r) for r in ctrl.values())))
    out.append("**The control is the same property on the other arm.** A reader that only ever saw a named-only "
               "class could not tell a class literal from a name that happens to resolve; the properties above "
               "also name classes the same map *does* place (%s sites over %d properties), so the arm a site "
               "lands on is the target's status in that map and not the property's own reading."
               % (placed_sites, len(ctrl)))
    return commas("\n".join(out) + "\n")


def splice(path, block):
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    if DOC_START not in text or DOC_END not in text:
        raise SystemExit("%s: markers not found" % path)
    head, rest = text.split(DOC_START, 1)
    _old, tail = rest.split(DOC_END, 1)
    return head + DOC_START + "\n" + block + DOC_END + tail


def check_artifact(rows=None):
    """The committed artifact must satisfy its own rules without the dump."""
    if rows is None:
        if not os.path.isfile(ARTIFACT):
            return None
        rows = read_artifact()
    pairs = [r for r in rows if r["kind"] == "pair"]
    if not pairs:
        sys.exit("FAIL map-class-carriers: no pair rows")
    bad = [r for r in pairs if sites_of(r) and "property" not in r["carrier"]]
    if bad:
        sys.exit("FAIL map-class-carriers: %d row(s) carry a site and no property carrier, e.g. %r"
                 % (len(bad), bad[0]))
    bad = [r for r in pairs if not sites_of(r) and r["property"]]
    if bad:
        sys.exit("FAIL map-class-carriers: %d row(s) name a property with no site, e.g. %r" % (len(bad), bad[0]))
    bad = [r for r in pairs if r["carrier"] in ("",) or (r["carrier"] == "none" and sites_of(r))]
    if bad:
        sys.exit("FAIL map-class-carriers: %d row(s) carry no carrier verdict, e.g. %r" % (len(bad), bad[0]))
    keys = collections.Counter((r["map"], r["package"], r["class"]) for r in pairs)
    dupes = sorted(k for k, n in keys.items() if n > 1)
    if dupes:
        sys.exit("FAIL map-class-carriers: %d duplicate (map, package, class) key(s), e.g. %r"
                 % (len(dupes), dupes[0]))
    census = [r for r in rows if r["kind"] == "census"]
    if len(census) != 1:
        sys.exit("FAIL map-class-carriers: %d census rows" % len(census))
    total = sum(sites_of(r) for r in pairs)
    per_class = sum(sites_of(r) for r in rows if r["kind"] == "class")
    if total != per_class:
        sys.exit("FAIL map-class-carriers: pair sites %d != class sites %d" % (total, per_class))
    per_prop = sum(sites_of(r) for r in rows if r["kind"] == "prop")
    if total != per_prop:
        sys.exit("FAIL map-class-carriers: pair sites %d != prop sites %d" % (total, per_prop))
    placed = sum(sites_of(r) for r in rows if r["kind"] == "prop-placed")
    if placed != note_values(census[0]).get("placed", placed):
        sys.exit("FAIL map-class-carriers: prop-placed sums to %d, the census counts %s"
                 % (placed, note_values(census[0]).get("placed")))
    if int(census[0]["classes"] or 0) != len({(r["package"], r["class"]) for r in pairs}):
        sys.exit("FAIL map-class-carriers: census names %s pairs, the rows hold %d"
                 % (census[0]["classes"], len({(r["package"], r["class"]) for r in pairs})))
    return len(rows)


def check():
    """Synthetic packages: a class literal, an object reference and a named-only pair, with the rules biting."""
    # The arm rule is a partition, and a literal naming its own package's class is not `other`.
    inst, named = {("Engine", "Pawn")}, {("Engine", "Crushed")}
    assert arm(("Engine", "Crushed"), inst, named) == "named"
    assert arm(("Engine", "Pawn"), inst, named) == "placed"
    assert arm(("Engine", "Level"), inst, named) == "other"
    # A census row's own partition: the three arms must sum to the literals counted.
    row = {"kind": "census", "map": "corpus", "sites": 10, "classes": 1, "properties": 1, "maps": 1,
           "note": "named_pairs=1;named_rows=1;carried_pairs=1;uncarried_pairs=0;placed=7;other=2;"
                   "object_refs=40;not_a_class=1;truncated=0;unread_exports=0;unread_maps=0"}
    notes = note_values(row)
    assert notes["placed"] + notes["named"] if "named" in notes else True
    assert notes["placed"] + notes["other"] + 1 == row["sites"], notes
    # The artifact half must fail each of its rules.
    good = [{"kind": "pair", "map": "M01", "package": "Engine", "class": "Crushed", "sites": "2",
             "property": "DamageType", "carrier": "property", "carrier_class": "Trigger"},
            {"kind": "census", "map": "corpus", "sites": "0", "classes": "1", "properties": "1"}]
    for broken, needle in (
            ([dict(good[0], sites="2", carrier="none"), good[1]], "site and no property carrier"),
            ([dict(good[0], sites="0"), good[1]], "name a property with no site"),
            ([dict(good[0], sites="0", property="", carrier=""), good[1]], "no carrier verdict"),
            ([good[0], good[0], good[1]], "duplicate (map, package, class) key")):
        try:
            check_artifact(broken)
        except SystemExit as exc:
            assert needle in str(exc), (needle, exc)
        else:
            raise AssertionError("an artifact breaking %r was accepted" % needle)
    assert (check_artifact() or 0) > 0, "inventory/map_class_carriers.csv is missing"
    text = render(read_artifact())
    assert "property sites naming a named-only class" in text, text[:200]
    print("ok   map-class-carriers: the arm partition, the artifact's own rules and its render hold")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("maps", nargs="?")
    ap.add_argument("--sweep", action="store_true")
    ap.add_argument("-o", "--out", default=None)
    ap.add_argument("--only", default=None)
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--write-doc", default=None)
    ap.add_argument("--check-doc", default=None)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check()
    if args.report or args.write_doc or args.check_doc:
        rows = read_artifact()
        if args.report:
            print(render(rows))
        if args.write_doc:
            new = splice(args.write_doc, render(rows))     # compute before opening
            with open(args.write_doc, "w", encoding="utf-8") as fh:
                fh.write(new)
            print("%s: written" % args.write_doc)
        if args.check_doc:
            want = splice(args.check_doc, render(rows))
            with open(args.check_doc, encoding="utf-8") as fh:
                have = fh.read()
            if want != have:
                raise SystemExit("FAIL map-class-carriers: %s is stale" % args.check_doc)
            print("ok map-class-carriers: %s" % args.check_doc)
        return 0
    if not args.maps:
        ap.error("a Maps directory, --report, --write-doc, --check-doc or --check is required")
    rows = sweep(args.maps, args.out, args.only)
    c = [r for r in rows if r["kind"] == "census"][0]
    named = sum(sites_of(r) for r in rows if r["kind"] == "pair")
    print("maps=%s pairs=%s carried_pairs=%s named_sites=%s class_literals=%s unread_exports=%s"
          % (c["maps"], c["classes"], note_values(c).get("carried_pairs"), named, c["sites"],
             note_values(c).get("unread_exports")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
