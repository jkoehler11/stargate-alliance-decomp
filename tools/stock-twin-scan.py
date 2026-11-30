#!/usr/bin/env python3
"""Does any stock package declare this class? A whole-tree twin scan for the 4.8x fork surface.

`tools/stock-decl-diff.py` compares a fork class with the stock class of the *same name in the same package*.
That leaves the eleven packages with no stock twin, and the `no-stock` rows inside the shared packages, on the
weaker claim "no stock class of that name in that package" -- which says nothing about a class that exists under
another package (`GUI` -> `GUI2K4`) or was moved. This tool reads every class export of every stock package in
the three trees and answers the wider question per fork class: which stock packages, of any name, declare a class
of this name.

    python3 tools/stock-twin-scan.py \\
        --stock 3374=$(WORK)/ut2004/patch/System \\
        --stock 3339=$(WORK)/ut2004/server3339/ut-server/System \\
        --stock 126=$(HOME)/sg1/tools/ue2rt/x/System -o inventory
    python3 tools/stock-twin-scan.py --check     # committed artifacts, no trees, no writes

Only the class export names are read (no `ScriptText`, no declaration parse), so the scan is a header read per
package and its row count is the fork's class population, not a sample. The class list is the fork's own
`inventory/classes.csv`, so the artifact cannot drift from the inventory the rest of the project reads.

Artifacts:
  inventory/stock_twin_scan.csv      one row per fork class: which stock packages declare that class name
  inventory/stock_twin_summary.csv   totals by group, one row of (metric, value, detail)
"""
import argparse
import collections
import csv
import glob
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import ue2pkg  # noqa: E402

LINES = ("3374", "3339", "126")
SOURCE = os.path.join(ROOT, "inventory", "classes.csv")
FIELDS = ["package", "class", "group", "stock_packages", "stock_lines"]


def fork_classes():
    """(package, class) rows of the fork's committed class inventory."""
    with open(SOURCE, newline="", encoding="utf-8") as fh:
        return [(r["package"], r["class"]) for r in csv.DictReader(fh)]


def stock_packages_dir(system_dir):
    """package name -> path, honouring the `Gameplay`/`GamePlay` spelling the trees use."""
    out = {}
    for path in sorted(glob.glob(os.path.join(system_dir, "*.u"))):
        out[os.path.basename(path)[:-2]] = path
    return out


def fold(package):
    """Unreal package names are case-insensitive (`Gameplay` in the 126 tree, `GamePlay` in the fork)."""
    return package.lower()


def classes_in(path):
    """The class names a package exports, case-folded for the join (UnrealScript names are case-insensitive)."""
    pkg = ue2pkg.Package(path)
    pkg.read_names()
    pkg.read_imports()
    pkg.read_exports()
    return {pkg.name(e["name"]).lower() for e in pkg.exports if pkg.class_name_of(e) == "Class"}


def build(trees):
    want = fork_classes()
    pkgdirs = {lab: stock_packages_dir(path) for lab, path in trees}
    census = {lab: collections.Counter() for lab in pkgdirs}
    index = {}                                   # folded class name -> [(label, package)]
    for lab in pkgdirs:
        for package, path in pkgdirs[lab].items():
            names = classes_in(path)
            census[lab][package] = len(names)
            for name in names:
                index.setdefault(name, []).append((lab, package))
    rows = []
    for package, cls in want:
        hits = index.get(cls.lower(), [])
        row = {"package": package, "class": cls,
               "group": "stock-package" if any(fold(package) in {fold(p) for p in pkgdirs[lab]} for lab in pkgdirs)
                        else "fork-package",
               "stock_packages": ";".join(sorted({p for _, p in hits})) or "-",
               "stock_lines": ";".join(sorted({lab for lab, _ in hits})) or "-"}
        rows.append(row)
    summary = summarize(rows, census, pkgdirs)
    return rows, summary


def summarize(rows, census, pkgdirs):
    out = [("classes_fork", len(rows), "inventory/classes.csv")]
    for group in ("stock-package", "fork-package"):
        sel = [r for r in rows if r["group"] == group]
        out.append(("group_%s" % group, len(sel), ""))
        twins = [r for r in sel if r["stock_packages"] != "-"]
        out.append(("group_%s_twin" % group, len(twins), ""))
        out.append(("group_%s_twin_own" % group,
                    sum(1 for r in twins if fold(r["package"]) in {fold(p) for p in r["stock_packages"].split(";")}), ""))
        out.append(("group_%s_twin_elsewhere" % group,
                    sum(1 for r in twins if fold(r["package"]) not in {fold(p) for p in r["stock_packages"].split(";")}), ""))
        out.append(("group_%s_no_twin" % group, sum(1 for r in sel if r["stock_packages"] == "-"), ""))
    own = 0
    moved = 0
    for r in rows:
        pkgs = r["stock_packages"].split(";") if r["stock_packages"] != "-" else []
        if fold(r["package"]) in {fold(p) for p in pkgs}:
            own += 1
        elif pkgs:
            moved += 1
    out.append(("twin_in_own_package", own, "a stock package of the same name declares the class"))
    out.append(("twin_in_another_package", moved, "only a stock package of a different name declares it"))
    out.append(("no_twin_anywhere", len(rows) - own - moved, ""))
    out.append(("stock_packages_read", sum(len(d) for d in pkgdirs.values()), ""))
    for lab in pkgdirs:
        out.append(("census_%s_packages" % lab, len(census[lab]), "%s tree" % lab))
    return out


def write(rows, summary_rows, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "stock_twin_scan.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in FIELDS})
    with open(os.path.join(out_dir, "stock_twin_summary.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["metric", "value", "detail"])
        for m, v, d in summary_rows:
            w.writerow([m, v, d])
    print("wrote %d class rows" % len(rows))


def check():
    base = os.path.join(ROOT, "inventory")
    scan = os.path.join(base, "stock_twin_scan.csv")
    summary_path = os.path.join(base, "stock_twin_summary.csv")
    for p in (scan, summary_path):
        if not os.path.isfile(p):
            print("FAIL stock-twin-scan: missing inventory/%s" % os.path.basename(p))
            return 1
    with open(scan, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames != FIELDS:
            print("FAIL stock-twin-scan: header is %r" % (reader.fieldnames,))
            return 1
        rows = list(reader)
    want = set(fork_classes())
    have = {(r["package"], r["class"]) for r in rows}
    if want != have:
        print("FAIL stock-twin-scan: rows do not cover inventory/classes.csv (%d missing, %d extra)"
              % (len(want - have), len(have - want)))
        return 1
    if len(have) != len(rows):
        print("FAIL stock-twin-scan: %d rows for %d classes" % (len(rows), len(have)))
        return 1
    for r in rows:
        if (r["stock_packages"] == "-") != (r["stock_lines"] == "-"):
            print("FAIL stock-twin-scan: %s.%s has packages %r and lines %r"
                  % (r["package"], r["class"], r["stock_packages"], r["stock_lines"]))
            return 1
        if r["group"] not in ("stock-package", "fork-package"):
            print("FAIL stock-twin-scan: %s.%s group %r" % (r["package"], r["class"], r["group"]))
            return 1
    with open(summary_path, newline="", encoding="utf-8") as fh:
        summary = {m: v for m, v, _ in csv.reader(fh) if m != "metric"}
    twin = sum(1 for r in rows if r["stock_packages"] != "-")
    for metric, value in (("classes_fork", len(rows)), ("group_stock-package", sum(1 for r in rows if r["group"] == "stock-package"))):
        if int(summary.get(metric, -1)) != value:
            print("FAIL stock-twin-scan: summary %s is %r, the rows say %d"
                  % (metric, summary.get(metric), value))
            return 1
    if int(summary.get("no_twin_anywhere", -1)) != len(rows) - twin:
        print("FAIL stock-twin-scan: no_twin_anywhere %r does not match the %d twinless rows"
              % (summary.get("no_twin_anywhere"), len(rows) - twin))
        return 1
    print("ok   stock-twin-scan: %d class rows, %d with a twin, %d without"
          % (len(rows), twin, len(rows) - twin))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stock", action="append", default=[], metavar="LABEL=DIR")
    ap.add_argument("--check", action="store_true", help="reconcile the committed artifacts; no trees needed")
    ap.add_argument("-o", "--out")
    args = ap.parse_args()
    if args.check:
        return check()
    trees = []
    for spec in args.stock:
        label, path = spec.split("=", 1)
        trees.append((label, os.path.expanduser(path)))
    if not trees:
        ap.error("at least one --stock tree is required")
    rows, summary_rows = build(trees)
    for metric, value, detail in summary_rows:
        if metric.startswith(("twin_", "no_twin", "group_")):
            print("  %-28s %s" % (metric, value))
    if args.out:
        write(rows, summary_rows, args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
