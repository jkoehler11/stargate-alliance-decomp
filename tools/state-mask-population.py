#!/usr/bin/env python3
"""Which declaration, if any, separates the classes that newly set a `ProbeMask` bit.

`docs/UNKNOWNS.md` U17's twenty-second entry leaves one instrument for the state header's mask: the bit indexes a
map the payload does not carry (`UState::FuncMap` arrives at version 160; this build is 130) and no reader in
`default.xbe` tests a bit of it, so the only population left is the classes themselves -- for each of the mask's
positions, the classes whose mask sets it and whose nearest ancestor's mask does not, against the declarations those
classes carry. A bit is **named** when one declaration (a `Function` or `State` export whose `Outer` is the class)
appears in every newly-setting class and in few of the classes that do not set it.

That comparison needs a base rate or it is the same circularity as the export-order readings: `Trigger` is declared
by hundreds of classes, so "8 of the 8 classes that newly set bit 6 declare `Trigger`" says nothing until it is put
beside the share of `Trigger` among the classes that do *not* set the bit. The artifact carries both sides per
(bit, name) pair, and `--report` prints the separation with its base rate.

The ancestor is walked through `inventory/classes.csv` (`super`, `package_of_super`), not by class name, because a
super lives in another package on most rows; the nearest ancestor that carries a record front is the parent whose
mask the child's is compared against, and a class with no such ancestor is counted in `parent_missing` rather than
silently treated as zero (a zero parent mask would make every set bit look new).

    python3 tools/state-mask-population.py --dump $SG1_DUMP -o inventory
    python3 tools/state-mask-population.py --report
    python3 tools/state-mask-population.py --check          # synthetic, no dump, writes nothing

Reads the packages, `inventory/classes.csv` and the committed front artifact; no boot, no Ghidra round, no value
decoded beyond the mask the front table already holds.
"""
import argparse
import collections
import csv
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from ue2pkg import Package  # noqa: E402

FRONT_ARTIFACT = "class_record_front_fields.csv"
CLASSES_ARTIFACT = "classes.csv"
ARTIFACT = "state_mask_population.csv"
MAX_DEPTH = 16
COLUMNS = ["space", "bit", "pop_key", "set_classes", "new_classes", "parent_missing", "kind", "name", "in_new", "out_new", "pop_classes",
           "in_new_share", "in_out", "out_out", "out_share", "rank"]


def classes():
    """`(package, class) -> (super, super package)`; the super's own package is not always the class's."""
    out = {}
    with open(os.path.join(ROOT, "inventory", CLASSES_ARTIFACT), newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r.get("class"):
                out[(r["package"], r["class"])] = (r.get("super") or "",
                                                   r.get("package_of_super") or r["package"])
    return out


def masks():
    out = {}
    with open(os.path.join(ROOT, "inventory", FRONT_ARTIFACT), newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r.get("probe_mask", "") != "":
                out[(r["package"], r["class"])] = int(r["probe_mask"])
    return out


def parent_mask(key, sup, masks, depth=MAX_DEPTH):
    """The nearest ancestor that carries a front: `(key, mask)` or `(None, None)`."""
    seen = set()
    k = key
    while depth > 0:
        ent = sup.get(k)
        if not ent:
            return (None, None)
        sup_name, sup_pkg = ent
        if not sup_name:
            return (None, None)
        k = (sup_pkg, sup_name)
        if k in seen:
            return (None, None)
        seen.add(k)
        if k in masks:
            return (k, masks[k])
        depth -= 1
    return (None, None)


def declarations(dump, wanted):
    """`(package, class) -> {name: kind}` for the class's own and its ancestors' `Function`/`State` exports."""
    out = {}
    by_pkg = collections.defaultdict(set)
    for (p, c) in wanted:
        by_pkg[p].add(c)
    for p in sorted(by_pkg):
        path = os.path.join(dump, "System", p + ".u")
        if not os.path.exists(path):
            continue
        pkg = Package(path)
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        index = {}
        for i, e in enumerate(pkg.exports, 1):
            e["_index"] = i
            if pkg.class_name_of(e) == "Class":
                index[pkg.name(e["name"])] = i
        for c in by_pkg[p]:
            i = index.get(c)
            if i is None:
                continue
            own = {}
            for e in pkg.exports:
                if e.get("outer") != i:
                    continue
                kind = pkg.class_name_of(e)
                if kind in ("Function", "State"):
                    own.setdefault(pkg.name(e["name"]), kind)
            out[(p, c)] = own
    return out


def chain_declarations(decls, sup, key, depth=MAX_DEPTH):
    """`{name: kind}` over the class and every ancestor, the class's own kind winning."""
    out = {}
    k = key
    seen = set()
    while depth > 0 and k is not None and k not in seen:
        seen.add(k)
        for n, kind in decls.get(k, {}).items():
            out.setdefault(n, kind)
        ent = sup.get(k)
        k = (ent[1], ent[0]) if ent and ent[0] else None
        depth -= 1
    return out


def population(masks, sup, decls, chain):
    """Per bit and per space: the classes that set it, the ones that newly set it, and both populations."""
    rows = []
    newly = collections.defaultdict(list)
    missing = collections.Counter()
    parent_of = {}
    for key, m in masks.items():
        if not m:
            continue
        pkey, pm = parent_mask(key, sup, masks)
        parent_of[key] = pkey
        if pkey is None:
            for b in range(64):
                if m >> b & 1:
                    missing[b] += 1
            continue
        for b in range(64):
            if m >> b & 1 and not pm >> b & 1:
                newly[b].append(key)
    sig = collections.defaultdict(list)
    for b, pop in newly.items():
        sig[frozenset(pop)].append(b)
    pop_key = {}
    for key, bits in sig.items():
        for b in bits:
            pop_key[b] = "+".join(str(x) for x in sorted(bits))
    for space, table in (("own", decls), ("chain", chain)):
        names = collections.defaultdict(lambda: [0, 0])
        for key, m in masks.items():
            if not m:
                continue
            mine = table.get(key, {})
            pkey = parent_of.get(key)
            pm = masks.get(pkey, 0) if pkey else None
            for b in range(64):
                if not m >> b & 1:
                    continue
                is_new = pm is not None and not pm >> b & 1
                for name, kind in mine.items():
                    if is_new:
                        names[(b, name, kind)][0] += 1
        for b in sorted(newly):
            pop = newly[b]
            set_n = sum(1 for m in masks.values() if m >> b & 1)
            others = [k for k, m in masks.items() if m and not m >> b & 1]
            out_have = collections.Counter()
            for k in others:
                for name in table.get(k, {}):
                    out_have[name] += 1
            cand = []
            for (bit, name, kind), cell in names.items():
                if bit != b or cell[0] == 0:
                    continue
                in_out = out_have[name]
                sep = cell[0] / len(pop) - (in_out / len(others) if others else 0.0)
                cand.append((sep, kind, name, cell[0], in_out, len(others)))
            cand.sort(reverse=True)
            for rank, (sep, kind, name, in_new, in_out, nout) in enumerate(cand[:4]):
                rows.append({"space": space, "bit": b, "pop_key": pop_key[b], "set_classes": set_n,
                             "new_classes": len(pop),
                             "pop_classes": " ".join("%s.%s" % k for k in sorted(pop)[:8]),
                             "parent_missing": missing[b], "kind": kind, "name": name,
                             "in_new": in_new, "out_new": len(pop) - in_new,
                             "in_new_share": "%.4f" % (in_new / len(pop)),
                             "in_out": in_out, "out_out": nout - in_out,
                             "out_share": "%.4f" % (in_out / nout if nout else 0.0),
                             "rank": rank})
    return rows, newly, missing


def _typed(r):
    """A CSV row is all strings; the report formats numbers, so type the numeric columns once."""
    out = {}
    for k, v in r.items():
        try:
            out[k] = int(v)
        except (TypeError, ValueError):
            out[k] = v
    return out


def report(rows, space="own"):
    rows = [r if isinstance(r.get("bit"), int) else _typed(r) for r in rows]
    bits = collections.defaultdict(list)
    for r in rows:
        if r.get("space", "own") == space:
            bits[r["bit"]].append(r)
    print("[%s declarations] %d bits carry a candidate; %d (bit, name) rows" % (space, len(bits), len(rows)))
    for b in sorted(bits):
        r = bits[b][0]
        print("bit %2d  set %3d  newly %3d  no-parent %3d   %-8s %-24s %d/%d new (%.2f) vs %d/%d other (%.2f)" % (
            b, r["set_classes"], r["new_classes"], r["parent_missing"], r["kind"], r["name"],
            r["in_new"], r["new_classes"], float(r["in_new_share"]),
            r["in_out"], r["out_out"] + r["in_out"], float(r["out_share"])))
        for other in bits[b][1:2]:
            print("                                                        next: %-8s %-24s %d/%d vs %d/%d" % (
                other["kind"], other["name"], other["in_new"], other["new_classes"],
                other["in_out"], other["out_out"] + other["in_out"]))
    named = [r for r in rows if r["space"] == space and r["rank"] == 0
             and r["in_new"] == r["new_classes"] and r["new_classes"] >= 2]
    uniq = [r for r in named if "+" not in r["pop_key"]]
    print("\ncarried by every newly-setting class: %d of %d bits; a population of its own: %d" % (
        len(named), len(bits), len(uniq)))
    for r in named:
        print("  bit %2d = %-8s %-22s %d/%d new, %d/%d other   same population as bits %s" % (
            r["bit"], r["kind"], r["name"], r["in_new"], r["new_classes"],
            r["in_out"], r["out_out"] + r["in_out"], r["pop_key"]))


def self_check():
    """Two synthetic families: a bit that one shared declaration separates, and one that nothing does."""
    sup = {("P", "A"): ("", "P"), ("P", "B"): ("A", "P"), ("P", "C"): ("A", "P"),
           ("P", "D"): ("", "P"), ("P", "E"): ("D", "P")}
    masks = {("P", "A"): 0, ("P", "B"): 1 << 6, ("P", "C"): 1 << 6, ("P", "D"): 0, ("P", "E"): 1 << 9}
    decls = {("P", "A"): {}, ("P", "B"): {"Trigger": "Function"},
             ("P", "C"): {"Trigger": "Function", "Tick": "Function"}, ("P", "D"): {}, ("P", "E"): {}}
    chain = {k: chain_declarations(decls, sup, k) for k in masks}
    rows, newly, _missing = population(masks, sup, decls, chain)
    assert sorted(newly[6]) == [("P", "B"), ("P", "C")], newly[6]
    assert sorted(newly[9]) == [("P", "E")], newly[9]
    top = [r for r in rows if r["bit"] == 6 and r["rank"] == 0 and r["space"] == "own"][0]
    assert (top["name"], top["in_new"], top["out_new"]) == ("Trigger", 2, 0), top
    assert len(newly) == 2, newly
    # a class whose ancestor carries no front is `parent_missing`, never a zero parent
    masks2 = {("P", "E"): 1 << 9}
    _rows, newly2, missing2 = population(masks2, sup, decls, chain)
    assert not newly2 and missing2[9] == 1, (newly2, missing2)
    print("state-mask-population: 6 assertions ok (bit 6 separated by Trigger, bit 9 unseparated, "
          "a missing ancestor counted, not zeroed)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump")
    ap.add_argument("-o", "--out")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        self_check()
        return 0
    if args.report:
        with open(os.path.join(ROOT, "inventory", ARTIFACT), newline="", encoding="utf-8") as fh:
            report(list(csv.DictReader(fh)))
        return 0
    if not args.dump or not args.out:
        ap.error("--dump and -o are required to measure")
    if not os.path.isdir(os.path.join(args.dump, "System")):
        ap.error("--dump %r has no System/ directory (the Makefile's SG1_DUMP is the dump's parent)" % args.dump)
    masks_in = masks()
    if not masks_in:
        sys.exit("no record front carries a mask: run from the repo root")
    sup = classes()
    decls = declarations(args.dump, masks_in)
    if not decls:
        sys.exit("no class payload was read from %s/System -- refusing to write an empty artifact" % args.dump)
    chain = {k: chain_declarations(decls, sup, k) for k in masks_in}
    rows, _newly, _missing = population(masks_in, sup, decls, chain)
    path = os.path.join(args.out, ARTIFACT)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in COLUMNS})
    print("wrote %s (%d rows)" % (path, len(rows)))
    report(rows, "own")
    print()
    report(rows, "chain")
    return 0


if __name__ == "__main__":
    sys.exit(main())
