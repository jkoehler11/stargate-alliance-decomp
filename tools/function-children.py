#!/usr/bin/env python3
"""What a `Function` export owns: the records a declaration's removal takes with it.

A declaration edit in `tools/uscript-package.py --drop` removes a `Function`'s export and payload -- and, since
2026-11-30, every record whose `outer` chain reaches it, because a function's **parameters and its return value
are exports of their own**. That is not a corner case: most declarations take arguments, so a writer that drops
one record drops a set, and the set is not contiguous (`SGPageBase.InitComponent` is export 5 and its two
parameters are 762 and 765 -- the class's other records sit between them).

This is the census the cascade rests on, measured from the shipped tables:

    python3 tools/function-children.py --system "$SG1_DUMP/System" -o inventory/function_children.csv
    python3 tools/function-children.py --check       # dump-free: the committed artifact's shape and sums

Rows are one per package plus a `total` row: `kind,package,functions,owning,child_records,max_children,kinds`,
where `owinng` counts `Function` exports with at least one child, `child_records` counts those children, and
`kinds` is the child kind histogram, `kind:count` pairs heaviest first.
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

CSV_PATH = os.path.join(ROOT, "inventory", "function_children.csv")
FIELDS = ["kind", "package", "functions", "owning", "child_records", "max_children", "kinds"]


def census(system):
    rows = []
    total = collections.Counter()
    kinds_total = collections.Counter()
    for name in sorted(os.listdir(system)):
        if not name.lower().endswith(".u"):
            continue
        pkg = Package(os.path.join(system, name))
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        kinds = {e["index"] + 1: pkg.class_name_of(e) for e in pkg.exports}
        kids = collections.Counter(e["outer"] for e in pkg.exports if e["outer"] > 0)
        functions = owning = records = 0
        biggest = 0
        hist = collections.Counter()
        for e in pkg.exports:
            if kinds.get(e["index"] + 1) != "Function":
                continue
            functions += 1
            n = kids.get(e["index"] + 1, 0)
            if not n:
                continue
            owning += 1
            records += n
            biggest = max(biggest, n)
            for x in pkg.exports:
                if x["outer"] == e["index"] + 1:
                    hist[kinds.get(x["index"] + 1, "?")] += 1
        rows.append({"kind": "package", "package": name, "functions": functions, "owning": owning,
                     "child_records": records, "max_children": biggest,
                     "kinds": ",".join("%s:%d" % kv for kv in hist.most_common()) or "-"})
        total["functions"] += functions
        total["owning"] += owning
        total["child_records"] += records
        total["max_children"] = max(total["max_children"], biggest)
        kinds_total.update(hist)
    rows.append({"kind": "total", "package": "-", "functions": total["functions"], "owning": total["owning"],
                 "child_records": total["child_records"], "max_children": total["max_children"],
                 "kinds": ",".join("%s:%d" % kv for kv in kinds_total.most_common())})
    return rows


def check():
    """The committed artifact against itself: shape, the one total row, and the sums it claims."""
    problems = []
    try:
        with open(CSV_PATH, newline="") as fh:
            rows = list(csv.DictReader(fh))
    except OSError as exc:
        return ["%s: %s" % (os.path.relpath(CSV_PATH, ROOT), exc)]
    if not rows:
        return ["%s is empty" % os.path.relpath(CSV_PATH, ROOT)]
    if list(rows[0].keys()) != FIELDS:
        problems.append("columns are %s, want %s" % (",".join(rows[0].keys()), ",".join(FIELDS)))
        return problems
    totals = [r for r in rows if r["kind"] == "total"]
    packages = [r for r in rows if r["kind"] == "package"]
    if len(totals) != 1 or rows[-1]["kind"] != "total":
        problems.append("%d total row(s), and the last row is %r" % (len(totals), rows[-1]["kind"]))
    if len(packages) != 18:
        problems.append("%d package rows, the tree has 18" % len(packages))
    for col in ("functions", "owning", "child_records", "max_children"):
        want = sum(int(r[col]) for r in packages)
        if totals and col != "max_children" and int(totals[0][col]) != want:
            problems.append("total %s is %s, the package rows sum to %d" % (col, totals[0][col], want))
        if totals and col == "max_children" and int(totals[0][col]) != max(int(r[col]) for r in packages):
            problems.append("total max_children is %s, the package rows' largest is %d"
                            % (totals[0][col], max(int(r[col]) for r in packages)))
    for r in packages:
        if int(r["owning"]) > int(r["functions"]):
            problems.append("%s: %s of %s functions own children" % (r["package"], r["owning"], r["functions"]))
        hist = collections.Counter()
        for part in (r["kinds"] or "-").split(","):
            if part and part != "-":
                kind, _, n = part.partition(":")
                hist[kind] += int(n)
        if sum(hist.values()) != int(r["child_records"]):
            problems.append("%s: the kind histogram sums to %d, child_records says %s"
                            % (r["package"], sum(hist.values()), r["child_records"]))
    return problems


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--system", help="the 18-package System directory")
    ap.add_argument("-o", "--out", default=CSV_PATH)
    ap.add_argument("--check", action="store_true", help="validate the committed CSV without the dump")
    args = ap.parse_args()
    if args.check:
        problems = check()
        for p in problems:
            print("FAIL function-children: %s" % p)
        if not problems:
            print("ok function-children: %s" % os.path.relpath(CSV_PATH, ROOT))
        return 1 if problems else 0
    system = args.system or os.path.join(os.environ.get("SG1_DUMP", ""), "System")
    if not os.path.isdir(system):
        print("FAIL function-children: no System directory at %r" % system)
        return 2
    rows = census(system)
    with open(args.out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    total = rows[-1]
    print("functions %s, owning %s, child records %s (largest %s)"
          % (total["functions"], total["owning"], total["child_records"], total["max_children"]))
    print("wrote %s" % args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
