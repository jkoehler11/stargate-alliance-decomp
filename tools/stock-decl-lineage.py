#!/usr/bin/env python3
"""Which stock line is the fork on? The 4.8x drift rows, attributed declaration by declaration.

`tools/stock-decl-diff.py` answers "does the fork differ from the stock text", and calls a class `drift` when the
stock trees disagree with *each other*. That verdict says nothing about the fork: a class where the fork equals
both UT2004 builds and only the older UE2 Runtime (126/0) differs is a stock-lineage disagreement the fork has
nothing to do with, yet it was counted with the classes nobody can attribute. This tool asks the fork's side of
the same question -- for every class the diff table does not call `same`, does the fork's declaration set equal
one stock line's, both UT2004 lines', their union, or none -- and records the declarations that decide it.

    python3 tools/stock-decl-lineage.py --dump $(SYSTEM_DIR) \\
        --stock 3374=$(WORK)/ut2004/patch/System \\
        --stock 3339=$(WORK)/ut2004/server3339/ut-server/System \\
        --stock 126=$(HOME)/sg1/tools/ue2rt/x/System -o inventory
    python3 tools/stock-decl-lineage.py --check     # committed artifacts, no trees, no writes

The class population is not re-derived: it is exactly the rows of `inventory/stock_decl_diff.csv` whose verdict
is not `same`, so the two artifacts cannot disagree about which classes exist. A declaration is `(kind, name)`
from `tools/uscript-decls.py`'s `parse()`, the same name-level read the diff and the front end use.

Artifacts:
  inventory/stock_decl_lineage.csv         one row per non-`same` class of the diff table
  inventory/stock_decl_lineage_names.csv   one row per declaration that decides that row
  inventory/stock_decl_lineage_summary.csv totals, one row of (metric, value, detail)
"""
import argparse
import collections
import csv
import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

_spec = importlib.util.spec_from_file_location("stock_decl_diff", os.path.join(ROOT, "tools", "stock-decl-diff.py"))
sd = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sd)

LINES = ("3374", "3339", "126")        # UT2004 patch, UT2004 server, UE2 Runtime 2226
UT2004 = ("3374", "3339")
SOURCE = os.path.join(ROOT, "inventory", "stock_decl_diff.csv")
FIELDS = ["package", "class", "source_verdict", "present", "matching", "lineage", "declarations",
          "differs_from", "deviations", "missing", "contested", "super_ours", "super_differs"]
NAME_FIELDS = ["package", "class", "kind", "name", "ours"] + list(LINES) + ["verdict"]
LINEAGES = ("all-lines", "ut2004-line", "126-line", "one-line", "union", "none", "no-stock")
NAME_VERDICTS = ("fork-add", "fork-drop", "fork-with-ut2004", "fork-with-126",
                 "fork-with-3374", "fork-with-3339", "stock-ut2004-only", "stock-126-only", "split")


def source_rows():
    """The diff table's non-`same` rows, in file order."""
    with open(SOURCE, newline="", encoding="utf-8") as fh:
        return [r for r in csv.DictReader(fh) if r["verdict"] != "same"]


def name_verdict(ours, mask, present):
    """One declaration's verdict from its presence over the fork and the present stock lines."""
    vals = {lab: mask[lab] for lab in present}
    if len(set(vals.values())) == 1:
        v = vals[present[0]]
        if v == ours:
            return ""                       # every line agrees with the fork: not a deciding declaration
        return "fork-add" if ours else "fork-drop"
    if ours:
        agree = [lab for lab, v in vals.items() if v == 1]
        if agree == list(UT2004):
            return "fork-with-ut2004"
        if agree == ["126"]:
            return "fork-with-126"
        if agree == ["3374"]:
            return "fork-with-3374"
        if agree == ["3339"]:
            return "fork-with-3339"
        return "split"
    if vals.get("126") == 1 and all(vals.get(lab, 0) == 0 for lab in UT2004):
        return "stock-126-only"
    if vals.get("126", 0) == 0 and all(vals.get(lab, 0) == 1 for lab in UT2004 if lab in vals):
        return "stock-ut2004-only"
    return "split"


def attribute(me, key, stock, present):
    """Every declaration's presence vector and verdict for one class, and the row's tallies."""
    kinds = set(me["names"])
    have = {lab: stock[lab][key] for lab in present}
    for h in have.values():
        kinds |= set(h["names"])
    out, tallies = [], collections.Counter()
    for kind, name in sorted(kinds):
        mask = {"ours": 1 if (kind, name) in me["names"] else 0}
        for lab in present:
            mask[lab] = 1 if (kind, name) in have[lab]["names"] else 0
        verdict = name_verdict(mask["ours"], mask, present)
        if not verdict:
            continue
        if verdict == "fork-add":
            tallies["deviations"] += 1
        elif verdict == "fork-drop":
            tallies["missing"] += 1
        else:
            tallies["contested"] += 1
        out.append({"kind": kind, "name": name, "ours": mask["ours"], "mask": mask, "verdict": verdict})
    return out, tallies


def build(dump, trees):
    labels = [lab for lab, _ in trees]
    packages = {r["package"] for r in source_rows()}
    ours, _ = sd.read_tree(dump, packages=packages)
    stock, census = {}, {}
    for lab, path in trees:
        stock[lab], census[lab] = sd.read_tree(path, packages=packages)
    rows, name_rows = [], []
    for src in source_rows():
        key = (src["package"], src["class"])
        row = {"package": key[0], "class": key[1], "source_verdict": src["verdict"],
               "present": "", "matching": "", "lineage": "", "declarations": "",
               "differs_from": "", "deviations": 0, "missing": 0, "contested": 0,
               "super_ours": "", "super_differs": 0}
        present = [lab for lab in labels if key in stock[lab]]
        row["present"] = ";".join(present) or "-"
        if key not in ours:
            row["lineage"] = "no-stock"
            rows.append(row)
            continue
        me = ours[key]
        row["declarations"] = len(me["names"])
        row["super_ours"] = me["super"]
        if not present:
            # no stock line declares the class at all: nothing is *contested*, the absence is the verdict
            row["lineage"] = "no-stock"
            rows.append(row)
            continue
        row["super_differs"] = int(any(stock[lab][key]["super"] != me["super"] for lab in present))
        matching = [lab for lab in present
                    if stock[lab][key]["names"] == me["names"] and stock[lab][key]["super"] == me["super"]]
        row["matching"] = ";".join(matching) or "-"
        row["differs_from"] = ";".join(lab for lab in present if lab not in matching) or "-"
        if len(matching) == len(present):
            lineage = "all-lines"
        elif len(matching) and all(lab in UT2004 for lab in matching):
            lineage = "ut2004-line"
        elif matching == ["126"]:
            lineage = "126-line"
        elif len(matching) == 1:
            lineage = "one-line"
        else:
            lineage = "none"
            for i in range(len(present)):
                for j in range(i + 1, len(present)):
                    a, b = stock[present[i]][key]["names"], stock[present[j]][key]["names"]
                    if a != b and me["names"] == a | b:
                        lineage = "union"
        row["lineage"] = lineage
        decl, tallies = attribute(me, key, stock, present)
        row.update(tallies)
        for d in decl:
            name_rows.append({"package": key[0], "class": key[1], "kind": d["kind"], "name": d["name"],
                              "ours": d["ours"], **{lab: d["mask"].get(lab, "") for lab in LINES},
                              "verdict": d["verdict"]})
        rows.append(row)
    name_rows.sort(key=lambda r: (r["package"], r["class"].lower(), r["kind"], r["name"].lower()))
    return rows, name_rows, census, labels


def summarize(rows, name_rows, census, labels):
    out = [("classes_covered", len(rows), "non-`same` rows of inventory/stock_decl_diff.csv")]
    for v in ("fork", "drift", "no-stock"):
        out.append(("source_%s" % v, sum(1 for r in rows if r["source_verdict"] == v), ""))
    for lin in LINEAGES:
        out.append(("lineage_%s" % lin, sum(1 for r in rows if r["lineage"] == lin), ""))
    for src in ("drift", "fork"):
        for lin in LINEAGES:
            n = sum(1 for r in rows if r["source_verdict"] == src and r["lineage"] == lin)
            if n:
                out.append(("source_%s_at_%s" % (src, lin), n, ""))
    out.append(("declarations_deciding", len(name_rows), ""))
    for v in NAME_VERDICTS:
        n = sum(1 for r in name_rows if r["verdict"] == v)
        if n:
            out.append(("names_%s" % v, n, ""))
    out.append(("rows_with_deviations", sum(1 for r in rows if r["deviations"]), "a fork declaration on no stock line"))
    out.append(("rows_with_missing", sum(1 for r in rows if r["missing"]), "a stock declaration the fork lacks everywhere"))
    out.append(("rows_with_contested", sum(1 for r in rows if r["contested"]), "the lines disagree, and with the fork"))
    out.append(("deviations", sum(r["deviations"] for r in rows), "declarations on no stock line"))
    out.append(("missing", sum(r["missing"] for r in rows), "stock declarations the fork lacks"))
    out.append(("contested", sum(r["contested"] for r in rows), ""))
    for lab in labels:
        out.append(("census_%s_parsed" % lab, census[lab].get("parsed", 0), "classes read in the %s tree" % lab))
    return out


def write(rows, name_rows, summary_rows, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "stock_decl_lineage.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in FIELDS})
    with open(os.path.join(out_dir, "stock_decl_lineage_names.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=NAME_FIELDS, lineterminator="\n")
        w.writeheader()
        for r in name_rows:
            w.writerow({k: r.get(k, "") for k in NAME_FIELDS})
    with open(os.path.join(out_dir, "stock_decl_lineage_summary.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["metric", "value", "detail"])
        for m, v, d in summary_rows:
            w.writerow([m, v, d])
    print("wrote %d class rows and %d declaration rows" % (len(rows), len(name_rows)))


def check():
    base = os.path.join(ROOT, "inventory")
    paths = {n: os.path.join(base, n) for n in
             ("stock_decl_lineage.csv", "stock_decl_lineage_names.csv", "stock_decl_lineage_summary.csv")}
    for label, p in paths.items():
        if not os.path.isfile(p):
            print("FAIL stock-decl-lineage: missing inventory/%s" % label)
            return 1
    with open(paths["stock_decl_lineage.csv"], newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames != FIELDS:
            print("FAIL stock-decl-lineage: header is %r" % (reader.fieldnames,))
            return 1
        rows = list(reader)
    want = {(r["package"], r["class"]): r["verdict"] for r in source_rows()}
    have = {(r["package"], r["class"]): r for r in rows}
    if set(want) != set(have):
        print("FAIL stock-decl-lineage: population differs from the diff table (extra %r, missing %r)"
              % (sorted(set(have) - set(want))[:3], sorted(set(want) - set(have))[:3]))
        return 1
    for key, verdict in want.items():
        if have[key]["source_verdict"] != verdict:
            print("FAIL stock-decl-lineage: %s.%s carries source verdict %r, the diff table says %r"
                  % (key[0], key[1], have[key]["source_verdict"], verdict))
            return 1
        if have[key]["lineage"] not in LINEAGES:
            print("FAIL stock-decl-lineage: %s.%s lineage %r" % (key[0], key[1], have[key]["lineage"]))
            return 1
    with open(paths["stock_decl_lineage_names.csv"], newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames != NAME_FIELDS:
            print("FAIL stock-decl-lineage: names header is %r" % (reader.fieldnames,))
            return 1
        names = list(reader)
    tally = collections.Counter()
    for n in names:
        if n["verdict"] not in NAME_VERDICTS:
            print("FAIL stock-decl-lineage: %s.%s %s:%s verdict %r"
                  % (n["package"], n["class"], n["kind"], n["name"], n["verdict"]))
            return 1
        tally[(n["package"], n["class"], n["verdict"])] += 1
    for r in rows:
        key = (r["package"], r["class"])
        adds, drops = tally[key + ("fork-add",)], tally[key + ("fork-drop",)]
        if adds != int(r["deviations"] or 0) or drops != int(r["missing"] or 0):
            print("FAIL stock-decl-lineage: %s.%s claims %s deviations / %s missing, the names carry %d / %d"
                  % (key[0], key[1], r["deviations"], r["missing"], adds, drops))
            return 1
        contested = sum(n for (p, c, v), n in tally.items()
                        if (p, c) == key and v not in ("fork-add", "fork-drop"))
        if contested != int(r["contested"] or 0):
            print("FAIL stock-decl-lineage: %s.%s claims %s contested, the names carry %d"
                  % (key[0], key[1], r["contested"], contested))
            return 1
    with open(paths["stock_decl_lineage_summary.csv"], newline="", encoding="utf-8") as fh:
        summary = {m: v for m, v, _ in csv.reader(fh) if m != "metric"}
    checks = {"classes_covered": len(rows), "declarations_deciding": len(names),
              "deviations": sum(int(r["deviations"] or 0) for r in rows),
              "source_drift": sum(1 for r in rows if r["source_verdict"] == "drift"),
              "source_fork": sum(1 for r in rows if r["source_verdict"] == "fork")}
    for metric, value in checks.items():
        if int(summary.get(metric, -1)) != value:
            print("FAIL stock-decl-lineage: summary %s is %r, the rows say %d"
                  % (metric, summary.get(metric), value))
            return 1
    print("ok   stock-decl-lineage: %d class rows (%d drift) reconcile with %d deciding declarations"
          % (len(rows), checks["source_drift"], len(names)))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump", help="the fork's System directory")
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
    if not args.dump or len(trees) < 2:
        ap.error("--dump and at least two --stock trees are required")
    rows, name_rows, census, labels = build(os.path.expanduser(args.dump), trees)
    summary_rows = summarize(rows, name_rows, census, labels)
    for metric, value, detail in summary_rows:
        if metric.startswith(("lineage_", "source_")) or metric in ("classes_covered", "declarations_deciding"):
            print("  %-28s %s" % (metric, value))
    if args.out:
        write(rows, name_rows, summary_rows, args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
