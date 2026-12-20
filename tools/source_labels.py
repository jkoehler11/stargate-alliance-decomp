#!/usr/bin/env python3
"""The source file each assert names, kept apart from the function names (docs/LINUX_NAMES.md, docs/NAMING.md).

A function that asserts was first named after the file of the assert: `Engine_UnChan` is `Engine\\Src\\UnChan.cpp`. That is
evidence of a module and a file, and several tools read it. It is not the function's name, and a function that gets its real
name must not lose it. So the labels live in `inventory/source_labels.csv`, and `restore()` gives a tool the labels back.

    source_labels.py            # add the labels of the map that the artifact does not have yet; none is ever dropped
    source_labels.py --check    # committed files only
"""
import argparse
import csv
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "inventory", "source_labels.csv")
FUNCTIONS = os.path.join(ROOT, "symbols", "xbox_functions.csv")
OVERRIDES = os.path.join(ROOT, "symbols", "xbe_overrides.csv")
LABEL = re.compile(r"^(Core|Engine|D3DDrv|Fire|IpDrv|Gui|XboxDrv|XboxAudio|XboxLive|Gameplay|stargategame|stargatevehicles)_\w+$")
# A name of the same shape that an override gives is a name, unless the override only put the body in the map.
PLACED = "added to the map by symbols/xbe_boundaries.csv"
SLOT = re.compile(r"_vt\d+$")


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def load(path=OUT):
    """{address: label}; a missing file is an empty map."""
    return {int(r["address"], 16): r["label"] for r in read_csv(path)} if os.path.isfile(path) else {}


def restore(names, path=OUT):
    """A copy of {address: name} in which each function that asserts has its source label again."""
    return {**names, **{va: label for va, label in load(path).items() if va in names}}


def corrected(overrides=OVERRIDES):
    """{address: the name a later, better witness replaced}: overrides whose evidence starts with `corrected from <name>: `."""
    found = ((r["address"].lower(), re.match(r"corrected from (\S+): ", r["evidence"])) for r in read_csv(overrides))
    return {a: m[1] for a, m in found if m}


def labels_of(functions, overrides):
    """{address: label} for the rows of the map whose name still is a source label."""
    given = {int(r["address"], 16): r["evidence"] for r in overrides}
    out = {}
    for r in functions:
        va = int(r["address"], 16)
        if LABEL.match(r["name"]) and not SLOT.search(r["name"]) and given.get(va, PLACED).startswith(PLACED):
            out[va] = r["name"]
    return out


def check(path):
    rows, functions = read_csv(path), read_csv(FUNCTIONS)
    have, known = load(path), {int(r["address"], 16) for r in functions}
    bad = ["0x%08x is not in the map" % va for va in have if va not in known]
    bad += ["0x%08x: %s is no label" % x for x in have.items() if not LABEL.match(x[1])]
    bad += ["0x%08x: %s is not recorded" % x for x in labels_of(functions, read_csv(OVERRIDES)).items() if have.get(x[0]) != x[1]]
    if [r["address"] for r in rows] != ["0x%08x" % va for va in sorted(have)]:
        bad.append("the rows are not sorted, or an address is there twice")
    got = labels_of([{"address": a, "name": n} for a, n in (("1", "Core_UnObj"), ("2", "Engine_vt3"), ("3", "Core_Given"), ("4", "FUN_4"))],
                    [{"address": "3", "evidence": "read"}])
    if got != {1: "Core_UnObj"}:
        bad.append("synthetic case: %r" % got)
    if bad or not rows:
        print("FAIL source-labels: " + "; ".join(bad[:8]))
        return 1
    names = {int(r["address"], 16): r["name"] for r in functions}
    print("ok   source-labels: %d functions assert, %d of them have a name of their own" % (
        len(have), sum(names[va] != label for va, label in have.items())))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("-o", "--out", default=OUT)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check(args.out)
    have = {**labels_of(read_csv(FUNCTIONS), read_csv(OVERRIDES)), **load(args.out)}
    with open(args.out, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["address", "label"])
        w.writerows(("0x%08x" % va, label) for va, label in sorted(have.items()))
    print("%d labels -> %s" % (len(have), args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
