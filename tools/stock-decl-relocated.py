#!/usr/bin/env python3
"""The 50 fork classes that exist in stock only under another package, declaration by declaration.

`inventory/stock_twin_scan.csv` finds every fork class name that a stock package of any name declares. Most are
the same package or a case variant; **50** are genuinely relocated (`StargateGame` -> `UnrealGame`,
`StargateContent` -> `XWeapons`, `GUI` -> `XInterface`, `StargateMenus` -> `RTInterface`, ...). This tool reads the
fork class and its stock namesake and asks whether the fork class is a copy, a fork that reuses the name, or a
stock-line variant.

    python3 tools/stock-decl-relocated.py --dump $(WORK)/scripts-all \
        --stock 3374=$(WORK)/ut2004/patch/System \
        --stock 3339=$(WORK)/ut2004/server3339/ut-server/System \
        --stock 126=$(HOME)/sg1/tools/ue2rt/x/System -o inventory
    python3 tools/stock-decl-relocated.py --check     # committed artifacts, no trees, no writes

The population comes from `inventory/stock_twin_scan.csv` (rows whose stock packages do not include the fork
package, case-folded), so it cannot drift from the twin scan. The declaration read is `stock-decl-diff.py`'s
`read_tree`; the class pair comparison is its `compare`, so the `(kind, name)` rules are the same as the 4.8x diff.
"""

from __future__ import annotations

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

LINES = ("3374", "3339", "126")
UT2004 = ("3374", "3339")
TWIN = os.path.join(ROOT, "inventory", "stock_twin_scan.csv")
FIELDS = ["package", "class", "target_package", "present", "matching", "verdict", "declarations",
          "deviations", "missing", "super_ours", "super_differs"]
NAME_FIELDS = ["package", "class", "target_package", "kind", "name", "ours"] + list(LINES) + ["verdict"]
VERDICTS = ("same", "fork", "ut2004-line", "126-line", "one-line", "no-stock-text")
NAME_VERDICTS = ("fork-add", "fork-drop", "split")


def relocated_rows():
    """(package, class, target_package) for the twin scan's genuinely relocated classes."""
    with open(TWIN, newline="", encoding="utf-8") as fh:
        out = []
        for r in csv.DictReader(fh):
            pkgs = [p for p in r["stock_packages"].split(";") if p and p != "-"]
            if not pkgs:
                continue
            if r["package"].lower() in {p.lower() for p in pkgs}:
                continue
            for target in pkgs:
                out.append((r["package"], r["class"], target))
    return out


def index_tree(rows):
    """((package, class) lower) -> (package, class) for case-insensitive target lookup."""
    out = {}
    for package, cls in rows:
        out[(package.lower(), cls.lower())] = (package, cls)
    return out


def name_verdict(ours, masks):
    vals = [masks[lab] for lab in LINES if masks[lab] != ""]
    if not vals:
        return "split"
    if ours and not any(vals):
        return "fork-add"
    if not ours and any(vals):
        return "fork-drop"
    return "split"


def build(dump, trees):
    labels = [lab for lab, _ in trees]
    relocated = relocated_rows()
    targets = {target for _, _, target in relocated}
    fork_packages = {package for package, _, _ in relocated}
    fork, _ = sd.read_tree(dump, packages=fork_packages)
    stock = {}
    for lab, path in trees:
        stock[lab], _ = sd.read_tree(path, packages=targets)
    stock_index = {lab: index_tree(stock[lab]) for lab in labels}
    rows, name_rows = [], []
    counts = collections.Counter()
    for package, cls, target in relocated:
        key = (package, cls)
        base_row = {"package": package, "class": cls, "target_package": target,
                    "present": "", "matching": "", "verdict": "", "declarations": "",
                    "deviations": 0, "missing": 0, "super_ours": "", "super_differs": 0}
        if key not in fork:
            base_row["verdict"] = "no-stock-text"
            counts["no-stock-text"] += 1
            rows.append(base_row)
            continue
        me = fork[key]
        target_key = None
        present = []
        for lab in labels:
            got = stock_index[lab].get((target.lower(), cls.lower()))
            if got:
                present.append(lab)
                if target_key is None:
                    target_key = got
        if not present or target_key is None:
            base_row["verdict"] = "no-stock-text"
            counts["no-stock-text"] += 1
            rows.append(base_row)
            continue
        base_row["present"] = ";".join(present)
        base_row["declarations"] = len(me["names"])
        base_row["super_ours"] = me["super"]
        base_row["super_differs"] = int(any(stock[lab][target_key]["super"] != me["super"] for lab in present))
        base = stock[present[0]][target_key]
        pair, differing = sd.compare(me, base, present[0])
        base_row["deviations"] = sum(1 for _, _, side in differing if side == "ours")
        base_row["missing"] = sum(1 for _, _, side in differing if side == "stock")
        matching = [lab for lab in present
                    if not sd.compare(me, stock[lab][target_key], lab)[1]]
        base_row["matching"] = ";".join(matching) or "-"
        if len(matching) == len(present):
            verdict = "same"
        elif matching and all(lab in UT2004 for lab in matching):
            verdict = "ut2004-line"
        elif matching == ["126"]:
            verdict = "126-line"
        elif matching:
            verdict = "one-line"
        else:
            verdict = "fork"
        base_row["verdict"] = verdict
        counts[verdict] += 1
        rows.append(base_row)

        # Every declaration, with its presence over the fork and the present stock lines.
        keys = set(me["names"])
        for lab in present:
            keys |= set(stock[lab][target_key]["names"])
        for kind, name in sorted(keys):
            masks = {"ours": 1 if (kind, name) in me["names"] else 0}
            for lab in present:
                masks[lab] = 1 if (kind, name) in stock[lab][target_key]["names"] else 0
            for lab in LINES:
                masks.setdefault(lab, "")
            verdict_name = name_verdict(masks["ours"], masks)
            if not verdict_name:
                continue
            if verdict_name == "fork-add" and masks["ours"] == 0:
                continue
            if verdict_name == "fork-drop" and masks["ours"] == 1:
                continue
            if verdict_name == "split" and all(masks[lab] == masks["ours"] for lab in present):
                continue
            name_rows.append({"package": package, "class": cls, "target_package": target,
                              "kind": kind, "name": name, "ours": masks["ours"],
                              **{lab: masks.get(lab, "") for lab in LINES}, "verdict": verdict_name})
    rows.sort(key=lambda r: (r["package"], r["class"].lower()))
    name_rows.sort(key=lambda r: (r["package"], r["class"].lower(), r["kind"], r["name"].lower()))
    return rows, name_rows, counts, labels


def summarize(rows, name_rows, counts, labels):
    out = [("classes_relocated", len(rows), "rows of stock_twin_scan.csv whose stock package differs")]
    for target, n in sorted(collections.Counter(r["target_package"] for r in rows).items()):
        out.append(("target_%s" % target, n, ""))
    for verdict in VERDICTS:
        if counts[verdict]:
            out.append(("verdict_%s" % verdict, counts[verdict], ""))
    out.append(("declarations", sum(int(r["declarations"] or 0) for r in rows), ""))
    out.append(("deviations", sum(int(r["deviations"] or 0) for r in rows), "fork declarations not in the stock namesake"))
    out.append(("missing", sum(int(r["missing"] or 0) for r in rows), "stock declarations the fork lacks"))
    out.append(("name_rows", len(name_rows), ""))
    for v in NAME_VERDICTS:
        n = sum(1 for r in name_rows if r["verdict"] == v)
        if n:
            out.append(("names_%s" % v, n, ""))
    return out


def write(rows, name_rows, summary, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "stock_decl_relocated.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in FIELDS})
    with open(os.path.join(out_dir, "stock_decl_relocated_names.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=NAME_FIELDS, lineterminator="\n")
        w.writeheader()
        for r in name_rows:
            w.writerow({k: r.get(k, "") for k in NAME_FIELDS})
    with open(os.path.join(out_dir, "stock_decl_relocated_summary.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["metric", "value", "detail"])
        for metric, value, detail in summary:
            w.writerow([metric, value, detail])
    print("wrote %d class rows and %d declaration rows" % (len(rows), len(name_rows)))


def check():
    base = os.path.join(ROOT, "inventory")
    paths = {n: os.path.join(base, n) for n in
             ("stock_decl_relocated.csv", "stock_decl_relocated_names.csv", "stock_decl_relocated_summary.csv")}
    for label, p in paths.items():
        if not os.path.isfile(p):
            print("FAIL stock-decl-relocated: missing inventory/%s" % label)
            return 1
    with open(paths["stock_decl_relocated.csv"], newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames != FIELDS:
            print("FAIL stock-decl-relocated: header is %r" % (reader.fieldnames,))
            return 1
        rows = list(reader)
    want = {(p, c) for p, c, _ in relocated_rows()}
    have = {(r["package"], r["class"]) for r in rows}
    if want != have:
        print("FAIL stock-decl-relocated: population differs (extra %r, missing %r)"
              % (sorted(have - want)[:3], sorted(want - have)[:3]))
        return 1
    for r in rows:
        if r["verdict"] not in VERDICTS:
            print("FAIL stock-decl-relocated: %s.%s verdict %r" % (r["package"], r["class"], r["verdict"]))
            return 1
    with open(paths["stock_decl_relocated_names.csv"], newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames != NAME_FIELDS:
            print("FAIL stock-decl-relocated: names header is %r" % (reader.fieldnames,))
            return 1
        names = list(reader)
    for n in names:
        if n["verdict"] not in NAME_VERDICTS:
            print("FAIL stock-decl-relocated: %s.%s %s:%s verdict %r"
                  % (n["package"], n["class"], n["kind"], n["name"], n["verdict"]))
            return 1
    with open(paths["stock_decl_relocated_summary.csv"], newline="", encoding="utf-8") as fh:
        summary = {m: v for m, v, _ in csv.reader(fh) if m != "metric"}
    checks = {"classes_relocated": len(rows), "deviations": sum(int(r["deviations"] or 0) for r in rows),
              "missing": sum(int(r["missing"] or 0) for r in rows), "name_rows": len(names)}
    for metric, value in checks.items():
        if int(summary.get(metric, -1)) != value:
            print("FAIL stock-decl-relocated: summary %s is %r, rows say %d"
                  % (metric, summary.get(metric), value))
            return 1
    print("ok stock-decl-relocated: %d classes, %d verdicts, %d name rows"
          % (len(rows), sum(int(v) for k, v in summary.items() if k.startswith("verdict_")), len(names)))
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
        if "=" not in spec:
            ap.error("--stock wants LABEL=DIR")
        label, path = spec.split("=", 1)
        trees.append((label, os.path.expanduser(path)))
    if not args.dump or len(trees) < 2:
        ap.error("--dump and at least two --stock trees are required")
    rows, name_rows, counts, labels = build(os.path.expanduser(args.dump), trees)
    summary = summarize(rows, name_rows, counts, labels)
    for metric, value, _ in summary:
        if metric.startswith(("verdict_", "target_")) or metric in ("classes_relocated", "declarations",
                                                                    "deviations", "missing"):
            print("  %-24s %s" % (metric, value))
    if args.out:
        write(rows, name_rows, summary, args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
