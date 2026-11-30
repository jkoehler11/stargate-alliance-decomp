#!/usr/bin/env python3
"""What a checkpoint writes, property by property, against what its class declares.

`inventory/sgs_schema.csv` lists every property tag the nine shipped `.sgs` files carry, keyed by the
export's class. `inventory/class_properties.csv` lists every property each class *declares*, and
`inventory/classes.csv` carries the `super` edge. Nothing joins them: the schema's rows name
inherited properties too (`APCM60GunAmmo,Level` is `Actor.Level`), so the declaration has to be
found by walking the class chain to `Object`.

This tool does that walk and classifies every declared property of every class that appears in a
checkpoint into **written** (at least one file carries the tag) and **unwritten**, the latter split
by the property flag that would explain the omission -- `Transient`, `Config`, `Const`, or none.
That split is what a rebuilt writer (PLAN 6.4) needs: a property that is declared, not transient,
and still never written is a rule the writer has to reproduce, and one that is transient is a rule
it must not break by writing.

Two controls run in the same pass and are reported beside the census:

* **every written tag's property is declared somewhere on its class chain** -- a row the walk cannot
  place is a hole in the join, not a writer rule;
* **no `Transient` property is written** -- if one is, the flag rule is not what decides, and the
  per-cause counts must not be read as a rule.

    tools/checkpoint-schema-coverage.py -o inventory   # writes inventory/checkpoint_schema_coverage.csv
    tools/checkpoint-schema-coverage.py --check        # dump-free: rebuild + compare, self-test

`--check` reads the committed CSVs, rebuilds the artifact in memory and fails on any difference, so a
hand-edited row is caught. Its self-test drives the chain walk on a synthetic three-class corpus and
asserts both controls would fire (a transient written, a tag with no declaration).
"""
import argparse
import csv
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ARTIFACT = os.path.join("inventory", "checkpoint_schema_coverage.csv")
COLUMNS = ["class", "declared_on", "property", "kind", "flags", "files", "instances", "verdict"]
CENSUS_KEYS = ["classes", "classes_unknown", "pairs", "written", "unwritten_none",
               "unwritten_transient", "unwritten_config", "unwritten_const",
               "written_undeclared", "transient_written", "schema_instances", "placed_instances"]
FLAG_WORDS = (("Transient", "unwritten_transient"),
              ("Config", "unwritten_config"),
              ("Const", "unwritten_const"))


def read_csv(path):
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def load(root):
    classes = read_csv(os.path.join(root, "inventory", "classes.csv"))
    props = read_csv(os.path.join(root, "inventory", "class_properties.csv"))
    schema = read_csv(os.path.join(root, "inventory", "sgs_schema.csv"))
    return classes, props, schema


def index(classes, props, schema):
    """Name-keyed tables the walk needs. All keys lowercase: the engine's names are case-insensitive."""
    parent, spelling = {}, {}
    for r in classes:
        k = r["class"].lower()
        spelling.setdefault(k, r["class"])
        parent[k] = r["super"].lower()
    declared, written = {}, {}
    for r in props:
        k = r["class"].lower()
        spelling.setdefault(k, r["class"])
        declared.setdefault(k, []).append(
            (r["property"].lower(), r["class"], r["kind"], r["property_flags"]))
    for r in schema:
        # a static-array property writes one row per element; the pair's instance count is the sum,
        # and its file count is the number of files that carry any element of it
        cur = written.setdefault(r["class"].lower(), {}).get(r["property"].lower())
        files, inst = int(r["files"]), int(r["instances"])
        if cur:
            files, inst = max(cur[0], files), cur[1] + inst
        written[r["class"].lower()][r["property"].lower()] = (files, inst)
    return parent, spelling, declared, written


def chain_of(cls_l, parent):
    out, seen, cur = [], set(), cls_l
    while cur and cur not in seen:
        seen.add(cur)
        out.append(cur)
        cur = parent.get(cur, "")
    return out


def build(classes, props, schema):
    """Return (rows, census). Deterministic: rows sorted by (class lower, property)."""
    parent, spelling, declared, written = index(classes, props, schema)
    rows = []
    census = dict.fromkeys(CENSUS_KEYS, 0)
    census["schema_instances"] = sum(int(r["instances"]) for r in schema)
    for cls_l, tags in sorted(written.items()):
        census["classes"] += 1
        if cls_l not in parent:
            census["classes_unknown"] += 1
            continue
        seen = {}
        for name in chain_of(cls_l, parent):
            for prop_l, decl_on, kind, flags in declared.get(name, ()):
                seen.setdefault(prop_l, (decl_on, kind, flags))
        for prop_l, (decl_on, kind, flags) in sorted(seen.items()):
            hits = tags.get(prop_l)
            files, inst = hits if hits else (0, 0)
            census["pairs"] += 1
            if hits:
                verdict = "written"
                census["written"] += 1
                census["placed_instances"] += inst
                if "Transient" in flags:
                    census["transient_written"] += 1
            else:
                verdict = "unwritten_none"
                for word, name in FLAG_WORDS:
                    if word in flags:
                        verdict = name
                        break
                census[verdict] += 1
            rows.append([spelling.get(cls_l, cls_l), decl_on, prop_l, kind, flags,
                         files, inst, verdict])
        for prop_l in sorted(set(tags) - set(seen)):
            census["written_undeclared"] += 1
            rows.append([spelling.get(cls_l, cls_l), "", prop_l, "", "",
                         tags[prop_l][0], tags[prop_l][1], "written_undeclared"])
    rows.sort(key=lambda r: (r[0].lower(), r[2]))
    return rows, census


def render(rows):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(COLUMNS)
    for r in rows:
        w.writerow(r)
    return buf.getvalue()


def report(census):
    return ("checkpoint schema coverage: %d class(es) (%d unknown to the packages), %d declared "
            "propert(ies) on their chains; written %d; unwritten none %d, transient %d, config %d, "
            "const %d; control: written-undeclared %d, transient-written %d, placed instances %d of %d"
            % (census["classes"], census["classes_unknown"], census["pairs"], census["written"],
               census["unwritten_none"], census["unwritten_transient"],
               census["unwritten_config"], census["unwritten_const"],
               census["written_undeclared"], census["transient_written"],
               census["placed_instances"], census["schema_instances"]))


def selftest():
    classes = [
        {"package": "P", "class": "Base", "super": "Object", "package_of_super": "Core"},
        {"package": "P", "class": "Mid", "super": "Base", "package_of_super": "P"},
        {"package": "P", "class": "Leaf", "super": "Mid", "package_of_super": "P"},
    ]
    props = [
        {"package": "P", "class": "Base", "property": "Tag", "kind": "UNameProperty",
         "property_flags": "None", "friendly_type": "name"},
        {"package": "P", "class": "Base", "property": "Saved", "kind": "UIntProperty",
         "property_flags": "None", "friendly_type": "int"},
        {"package": "P", "class": "Base", "property": "Cache", "kind": "UIntProperty",
         "property_flags": "0x2000:Transient", "friendly_type": "int"},
        {"package": "P", "class": "Mid", "property": "Setup", "kind": "UIntProperty",
         "property_flags": "0x4000:Config", "friendly_type": "int"},
        {"package": "P", "class": "Mid", "property": "Spare", "kind": "UIntProperty",
         "property_flags": "None", "friendly_type": "int"},
    ]
    schema = [
        {"class": "Leaf", "property": "Tag", "type": "NameProperty", "size": "1",
         "array_index": "-1", "files": "9", "instances": "9"},
        {"class": "Leaf", "property": "Saved", "type": "IntProperty", "size": "1",
         "array_index": "-1", "files": "9", "instances": "9"},
        {"class": "Leaf", "property": "Cache", "type": "IntProperty", "size": "1",
         "array_index": "-1", "files": "2", "instances": "2"},
        {"class": "Leaf", "property": "Ghost", "type": "IntProperty", "size": "1",
         "array_index": "-1", "files": "1", "instances": "1"},
        {"class": "Orphan", "property": "Whatever", "type": "IntProperty", "size": "1",
         "array_index": "-1", "files": "1", "instances": "1"},
    ]
    rows, census = build(classes, props, schema)
    by = {(r[0], r[2]): r[7] for r in rows}
    assert by[("Leaf", "tag")] == "written", by
    assert by[("Leaf", "cache")] == "written" and census["transient_written"] == 1, census
    assert by[("Leaf", "setup")] == "unwritten_config", by
    assert by[("Leaf", "spare")] == "unwritten_none", by
    assert by[("Leaf", "ghost")] == "written_undeclared" and census["written_undeclared"] == 1, census
    assert census["classes_unknown"] == 1, census          # Orphan is not in class_properties.csv
    assert [r[1] for r in rows if r[2] == "saved"] == ["Base"], rows
    # a chain classes.csv cannot walk to Object still reports what it found
    short = build(classes[:1], props, schema)
    assert short[1]["classes"] == 2, short[1]
    # the walk must not loop on an edge that names itself
    loop = dict(classes[0]); loop["super"] = "Base"
    rows2, census2 = build([loop] + classes[1:], props, schema)
    assert census2["pairs"] == census["pairs"], census2
    return True


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=ROOT, help="repo root (default: this tool's repo)")
    ap.add_argument("-o", "--out", default=None, help="directory to write %s into" % ARTIFACT)
    ap.add_argument("--check", action="store_true", help="dump-free: rebuild and compare, then self-test")
    ap.add_argument("--report", action="store_true", help="print the census only")
    args = ap.parse_args(argv)

    classes, props, schema = load(args.root)
    rows, census = build(classes, props, schema)
    text = render(rows)

    if args.check:
        selftest()
        path = os.path.join(args.root, ARTIFACT)
        with open(path, newline="") as fh:
            committed = fh.read()
        problems = []
        if committed != text:
            problems.append("artifact is stale: %s" % path)
        if census["written_undeclared"]:
            problems.append("%d written tag(s) have no declaration on their class chain"
                            % census["written_undeclared"])
        if census["placed_instances"] != census["schema_instances"]:
            problems.append("the walk places %d of the schema's %d tag instances"
                            % (census["placed_instances"], census["schema_instances"]))
        if census["transient_written"]:
            problems.append("%d Transient propert(ies) are written -- the flag rule is not the rule"
                            % census["transient_written"])
        for p in problems:
            print("FAIL checkpoint-schema-coverage: %s" % p)
        print("ok checkpoint-schema-coverage: %s (self-test passed)" % report(census))
        return 1 if problems else 0

    print(report(census))
    if args.report:
        return 0
    if args.out:
        path = os.path.join(args.out, os.path.basename(ARTIFACT))
        with open(path, "w", newline="") as fh:
            fh.write(text)
        print("wrote %s (%d rows)" % (path, len(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
