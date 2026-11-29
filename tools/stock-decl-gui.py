#!/usr/bin/env python3
"""The 126-primary GUI table (PLAN 4.8x).

The main `stock_decl_diff.csv` is taken against the 3374 UT2004 primary; `GUI` has no 3374 twin, so its 126/0
stock declarations are not in that table. This tool reads only the 126 tree, takes `GUI` as the package, and
writes the same per-kind counts and fork-name rows for it. It is a separate primary on purpose: a GUI row is
not comparable with a 3374-primary row, and 71 of the fork's 148 GUI classes have a 126 twin (38 same, 33 fork),
77 have no stock class.

    python3 tools/stock-decl-gui.py --dump $(SYSTEM_DIR) \
        --stock 126=$(HOME)/sg1/tools/ue2rt/x/System -o inventory
    python3 tools/stock-decl-gui.py --check       # committed artifacts, no trees, no writes
"""
import argparse
import collections
import csv
import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("stock_decl_diff", os.path.join(ROOT, "tools", "stock-decl-diff.py"))
sd = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sd)

FIELDS = sd.DIFF_FIELDS
NAME_FIELDS = ["package", "class", "kind", "name", "side"]


def rows_for(dump, stock):
    rows, names, _ = sd.build(dump, [("126", stock)], "126")
    return ([r for r in rows if r["package"] == "GUI"],
            [r for r in names if r["package"] == "GUI"])


def summary(rows, names):
    verdicts = collections.Counter(r["verdict"] for r in rows)
    return [
        ("package", "GUI", ""),
        ("classes_ours", 148, ""),
        ("classes_compared", len(rows), ""),
        ("verdict_same", verdicts["same"], ""),
        ("verdict_fork", verdicts["fork"], ""),
        ("verdict_no-stock", verdicts["no-stock"], ""),
        ("name_rows", len(names), ""),
    ]


def write(rows, names, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    for fn, fields, data in (
        ("stock_decl_gui.csv", FIELDS, rows),
        ("stock_decl_gui_names.csv", NAME_FIELDS, names),
    ):
        with open(os.path.join(out_dir, fn), "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
            w.writeheader()
            for r in data:
                w.writerow({k: r.get(k, "") for k in fields})
        print("wrote", os.path.join(out_dir, fn))
    with open(os.path.join(out_dir, "stock_decl_gui_summary.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["metric", "value", "detail"])
        for row in summary(rows, names):
            w.writerow(row)
    print("wrote", os.path.join(out_dir, "stock_decl_gui_summary.csv"))


def check():
    base = os.path.join(ROOT, "inventory")
    paths = {n: os.path.join(base, n) for n in
             ("stock_decl_gui.csv", "stock_decl_gui_names.csv", "stock_decl_gui_summary.csv")}
    for n, p in paths.items():
        if not os.path.isfile(p):
            print("FAIL stock-decl-gui: missing %s" % os.path.relpath(p, ROOT))
            return 1
    with open(paths["stock_decl_gui.csv"], newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames != FIELDS:
            print("FAIL stock-decl-gui: stock_decl_gui.csv header is %r" % (reader.fieldnames,))
            return 1
        rows = list(reader)
    if len(rows) != 148:
        print("FAIL stock-decl-gui: %d rows, expected 148" % len(rows))
        return 1
    claimed = collections.Counter()
    for r in rows:
        if r["verdict"] not in ("same", "fork", "no-stock"):
            print("FAIL stock-decl-gui: %s verdict %r" % (r["class"], r["verdict"]))
            return 1
        for kind in sd.KINDS:
            ours, st = int(r["%s_ours" % kind]), int(r["%s_stock" % kind])
            add, rem = int(r["%s_added" % kind]), int(r["%s_removed" % kind])
            if ours != st + add - rem:
                print("FAIL stock-decl-gui: %s %s does not reconcile" % (r["class"], kind))
                return 1
            if r["verdict"] == "fork":
                claimed[(r["package"], r["class"], kind, "ours")] += add
                claimed[(r["package"], r["class"], kind, "stock")] += rem
        if r["verdict"] == "fork" and r["super_ours"] != r["super_stock"]:
            claimed[(r["package"], r["class"], "super", "ours")] += 1
            claimed[(r["package"], r["class"], "super", "stock")] += 1
    with open(paths["stock_decl_gui_names.csv"], newline="", encoding="utf-8") as fh:
        have = collections.Counter((r["package"], r["class"], r["kind"], r["side"])
                                   for r in csv.DictReader(fh))
    if have != claimed:
        over = {k: (have[k], claimed[k]) for k in set(have) | set(claimed) if have[k] != claimed[k]}
        print("FAIL stock-decl-gui: names do not match the fork rows (%d keys)" % len(over))
        return 1
    print("ok   stock-decl-gui: %d GUI rows and %d differing declarations" % (len(rows), sum(claimed.values())))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump", help="the fork's System directory")
    ap.add_argument("--stock", metavar="LABEL=DIR", help="the 126 tree, labelled")
    ap.add_argument("-o", "--out", help="artifact directory")
    ap.add_argument("--check", action="store_true", help="reconcile the committed artifacts; no trees, no writes")
    args = ap.parse_args()
    if args.check:
        return check()
    if not args.dump or not args.stock or not args.out:
        ap.error("--dump, --stock and -o are required (or --check)")
    if "=" not in args.stock:
        ap.error("--stock wants LABEL=DIR")
    label, path = args.stock.split("=", 1)
    if label != "126":
        ap.error("--stock must be labelled 126")
    rows, names = rows_for(args.dump, path)
    write(rows, names, args.out)
    print("%d GUI rows, %d fork declarations" % (len(rows), len(names)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
