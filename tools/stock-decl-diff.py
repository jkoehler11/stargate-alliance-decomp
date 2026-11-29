#!/usr/bin/env python3
"""Diff the fork's shipped script declarations against stock UE2.5 trees (PLAN 4.8x).

`docs/systems/FORK_SURFACE.md` ends on a missing instrument: *a stock UE2.5 class table to diff against*,
without which "changed" only means "subclassed". UT2004's packages ship their `ScriptText` too, so the table
exists in the stock trees themselves -- this tool reads it and joins it to the fork's by package and class.

    python3 tools/stock-decl-diff.py --dump $(SYSTEM_DIR) \
        --stock 3374=$(WORK)/ut2004/patch/System \
        --stock 3339=$(WORK)/ut2004/server3339/ut-server/System \
        --stock 126=$(HOME)/sg1/tools/ue2rt/x/System -o inventory
    python3 tools/stock-decl-diff.py --census --stock 3374=... --stock 3339=...
    python3 tools/stock-decl-diff.py --check          # committed artifacts, no trees needed

Three stock trees are read on purpose. 3339 and 3374 are UT2004 builds, so a class whose declarations differ
between them is version drift; 126 is the older UE2 Runtime lineage, and a class absent from the primary but
present in 126 is a secondary row compared against 126. A class where the present stocks agree and the fork
differs is the fork's own change. That split is the whole point.

The declaration read is `tools/uscript-decls.py`'s `parse()` -- the same name-level parser the front end uses,
so "a declaration" means the same thing on both sides. Nothing game-derived is written: the artifacts are
names, counts and verdicts, and the texts themselves stay in the dump and the stock trees.

Artifacts:
  inventory/stock_decl_diff.csv   one row per class in a package the three trees share
  inventory/stock_decl_names.csv  one row per declaration that differs on a `fork` row
  inventory/stock_decl_summary.csv one row of totals (the doc's table is rendered from it)
"""
import argparse
import collections
import csv
import glob
import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import ue2pkg  # noqa: E402

_spec = importlib.util.spec_from_file_location("uscript_decls", os.path.join(ROOT, "tools", "uscript-decls.py"))
decls = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(decls)

KINDS = list(decls.KINDS)                     # var, function, native_function, state, struct, enum, const
PACKAGE_CASE = {"gameplay": "GamePlay"}      # Unreal package names are case-insensitive
VERDICTS = ("same", "fork", "drift", "no-stock", "no-text")
DIFF_FIELDS = (["package", "class", "super_ours", "super_stock", "stock_package", "present",
                "drift", "text_chars"]
               + ["%s_%s" % (k, side) for k in KINDS for side in ("ours", "stock", "added", "removed")]
               + ["verdict"])


def read_tree(system_dir, packages=None):
    """(package, class) -> {"super", "names": {(kind, name)}, "status", "chars"} over a package directory.

    Returns the rows and a census of the `TextBuffer` layouts it read: the prologue's length index sits at a
    different offset in each stock writer (`docs/PACKAGE_SCRIPT_TEXT.md`), and the census is how many exports
    needed each offset -- 9 in the fork and in three v119-v121 stock packages, 10 in 29 stock packages, 11 in
    the stock `Engine.u`.
    """
    rows, census = {}, collections.Counter()
    for path in sorted(glob.glob(os.path.join(system_dir, "*.u"))):
        package = os.path.basename(path)[:-2]
        package = PACKAGE_CASE.get(package.lower(), package)
        if packages is not None and package not in packages:
            continue
        pkg = ue2pkg.Package(path)
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        census["package v%d" % pkg.version] += 1
        for e in pkg.exports:
            if pkg.class_name_of(e) != "Class":
                continue
            name = pkg.name(e["name"])
            raw = None
            kid = pkg.child(e, "TextBuffer", "ScriptText")
            if kid is not None:
                raw = pkg.data[kid["offset"]:kid["offset"] + kid["size"]]
                census["text index at %d" % ue2pkg.text_layout(raw)] += 1
            try:
                text = pkg.script_text(e)
            except ValueError:
                census["unreadable text"] += 1
                continue
            if text is None:
                census["class without text"] += 1
                continue
            d = decls.parse(text, name)
            if d is None or d.get("status") != "ok":
                census["unparseable text"] += 1
                continue
            rows[(package, name)] = {"super": d.get("super") or "",
                                     "names": set(d.get("names") or []),
                                     "chars": len(text)}
            census["parsed"] += 1
    return rows, census


def kind_set(names, kind):
    return {n for k, n in names if k == kind}


def compare(ours, stock, stock_label):
    """Counts and the differing declaration names for one class pair."""
    row = {"super_ours": ours["super"], "super_stock": stock["super"] if stock else "",
           "text_chars": stock["chars"] if stock else ""}
    differing = []
    for kind in KINDS:
        a = kind_set(ours["names"], kind)
        b = kind_set(stock["names"], kind) if stock else set()
        row["%s_ours" % kind] = len(a)
        row["%s_stock" % kind] = len(b)
        row["%s_added" % kind] = len(a - b)
        row["%s_removed" % kind] = len(b - a)
        differing += [(kind, n, "ours") for n in sorted(a - b)]
        differing += [(kind, n, "stock") for n in sorted(b - a)]
    if stock and stock["super"] != ours["super"]:
        differing.append(("super", ours["super"], "ours"))
        differing.append(("super", stock["super"], "stock"))
    return row, differing


def build(dump, trees, primary):
    labels = [label for label, _ in trees]
    our_rows, census = read_tree(dump)
    stock = {}
    stock_census = {}
    for label, path in trees:
        stock[label], stock_census[label] = read_tree(path)
    shared = {pkg for pkg, _ in our_rows} & {pkg for pkg, _ in stock[primary]}
    rows, names_rows = [], []
    counts = collections.Counter()
    for (package, cls), ours in sorted(our_rows.items(), key=lambda kv: (kv[0][0], kv[0][1].lower())):
        if package not in shared:
            counts["class outside a shared package"] += 1
            continue
        present = [label for label in labels if (package, cls) in stock[label]]
        row = {"package": package, "class": cls, "stock_package": package,
               "present": ";".join(present) or "-", "drift": "", "verdict": ""}
        if not present:
            counts["no-stock"] += 1
            row.update(compare(ours, None, primary)[0])
            row["verdict"] = "no-stock"
            rows.append(row)
            continue
        base_label = primary if primary in present else present[0]
        secondary = base_label != primary
        base = stock[base_label][(package, cls)]
        pair, differing = compare(ours, base, base_label)
        row.update(pair)
        if secondary:
            row["stock_package"] = base_label
            counts["secondary"] += 1
        # drift: the stock trees themselves disagree about this class
        drift = ""
        if len(present) > 1:
            sets = [stock[label][(package, cls)]["names"] for label in present]
            if any(s != sets[0] for s in sets[1:]):
                drift = "declarations"
            elif len({stock[label][(package, cls)]["super"] for label in present}) > 1:
                drift = "super"
        row["drift"] = drift
        verdict = "same" if not differing and not drift else ("drift" if drift else "fork")
        row["verdict"] = verdict
        counts[verdict] += 1
        rows.append(row)
        if verdict == "fork":
            for kind, name, side in differing:
                names_rows.append({"package": package, "class": cls, "kind": kind, "name": name, "side": side})
    names_rows.sort(key=lambda r: (r["package"], r["class"].lower(), r["kind"], r["name"].lower(), r["side"]))
    summary = summarize(rows, names_rows, counts, our_rows, shared, census, stock_census, labels, primary)
    return rows, names_rows, summary


def summarize(rows, names_rows, counts, our_rows, shared, census, stock_census, labels, primary):
    """Totals over the diff rows; one CSV row per (metric, value, detail)."""
    out = []
    out.append(("packages_shared", len(shared), ",".join(sorted(shared))))
    out.append(("classes_ours", len(our_rows), "all 18 packages"))
    out.append(("classes_compared", len(rows), "in the shared packages"))
    for verdict in VERDICTS:
        out.append(("verdict_%s" % verdict, counts[verdict], ""))
    totals = collections.Counter()
    for r in rows:
        if r["verdict"] == "fork":
            for kind in KINDS:
                totals["%s_added" % kind] += int(r["%s_added" % kind])
                totals["%s_removed" % kind] += int(r["%s_removed" % kind])
    for key in sorted(totals):
        out.append(("fork_" + key, totals[key], "declarations on fork rows"))
    out.append(("fork_rows_with_a_difference", sum(1 for r in rows if r["verdict"] == "fork"), ""))
    out.append(("drift_rows", sum(1 for r in rows if r["drift"]), "stock trees disagree"))
    out.append(("secondary_rows", counts["secondary"], "compared against a non-primary stock"))
    out.append(("name_rows", len(names_rows), ""))
    for label in labels:
        for key, n in sorted(stock_census[label].items()):
            if key.startswith("text index at") or key == "parsed":
                out.append(("census_%s_%s" % (label, key.replace(" ", "_")), n, ""))
    for key, n in sorted(census.items()):
        if key.startswith("text index at") or key in ("parsed", "unreadable text"):
            out.append(("census_dump_%s" % key.replace(" ", "_"), n, ""))
    return out


def write(rows, names_rows, summary, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    written = []
    path = os.path.join(out_dir, "stock_decl_diff.csv")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=DIFF_FIELDS, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in DIFF_FIELDS})
    written.append(path)
    path = os.path.join(out_dir, "stock_decl_names.csv")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["package", "class", "kind", "name", "side"], lineterminator="\n")
        w.writeheader()
        for r in names_rows:
            w.writerow(r)
    written.append(path)
    path = os.path.join(out_dir, "stock_decl_summary.csv")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["metric", "value", "detail"])
        for metric, value, detail in summary:
            w.writerow([metric, value, detail])
    written.append(path)
    for p in written:
        print("wrote %s" % os.path.relpath(p, ROOT))
    return written


def census(trees):
    """Per-tree `TextBuffer` layout census: which index offset each package's texts needed."""
    for label, path in trees:
        _, c = read_tree(path)
        print("%s  %s" % (label, path))
        for key in sorted(c):
            print("  %-22s %d" % (key, c[key]))
    return 0


def check():
    """Reconcile the three committed artifacts with each other. No trees, no writing.

    The count artifact cannot be re-derived without the stock trees, but its own identity can be checked:
    `|ours| = |stock| + added - removed` per kind per row, and the name artifact must carry exactly the
    added/removed declarations the rows claim. A hand-edited or half-regenerated artifact fails here.
    """
    base = os.path.join(ROOT, "inventory")
    diff = os.path.join(base, "stock_decl_diff.csv")
    names = os.path.join(base, "stock_decl_names.csv")
    summary = os.path.join(base, "stock_decl_summary.csv")
    for p in (diff, names, summary):
        if not os.path.isfile(p):
            print("FAIL stock-decl-diff: missing %s" % os.path.relpath(p, ROOT))
            return 1
    with open(diff, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames != DIFF_FIELDS:
            print("FAIL stock-decl-diff: stock_decl_diff.csv header is %r" % (reader.fieldnames,))
            return 1
        rows = list(reader)
    if not rows:
        print("FAIL stock-decl-diff: stock_decl_diff.csv has no rows")
        return 1
    claimed = collections.Counter()
    for r in rows:
        if r["verdict"] not in VERDICTS:
            print("FAIL stock-decl-diff: %s.%s verdict %r" % (r["package"], r["class"], r["verdict"]))
            return 1
        for kind in KINDS:
            ours, st = int(r["%s_ours" % kind]), int(r["%s_stock" % kind])
            add, rem = int(r["%s_added" % kind]), int(r["%s_removed" % kind])
            if ours != st + add - rem:
                print("FAIL stock-decl-diff: %s.%s %s: ours %d != stock %d + added %d - removed %d"
                      % (r["package"], r["class"], kind, ours, st, add, rem))
                return 1
            if r["verdict"] == "fork":
                claimed[(r["package"], r["class"], kind, "ours")] += add
                claimed[(r["package"], r["class"], kind, "stock")] += rem
        if r["verdict"] == "fork" and r["super_ours"] != r["super_stock"]:
            claimed[(r["package"], r["class"], "super", "ours")] += 1
            claimed[(r["package"], r["class"], "super", "stock")] += 1
    with open(names, newline="", encoding="utf-8") as fh:
        have = collections.Counter((r["package"], r["class"], r["kind"], r["side"])
                                   for r in csv.DictReader(fh))
    if have != claimed:
        over = {k: (have[k], claimed[k]) for k in set(have) | set(claimed) if have[k] != claimed[k]}
        print("FAIL stock-decl-diff: stock_decl_names.csv does not match the diff rows (%d keys, e.g. %r)"
              % (len(over), list(over.items())[:2]))
        return 1
    print("ok   stock-decl-diff: %d class rows reconcile and %d differing declarations are on them"
          % (len(rows), sum(claimed.values())))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump", help="the fork's System directory (the 18 shipped packages)")
    ap.add_argument("--stock", action="append", default=[], metavar="LABEL=DIR",
                    help="a stock System directory, labelled (repeatable; the first is the diff base)")
    ap.add_argument("--primary", help="label of the stock tree the diff is taken against (default: the first)")
    ap.add_argument("--census", action="store_true", help="only report the TextBuffer layout census")
    ap.add_argument("--check", action="store_true", help="reconcile the committed artifacts; no trees needed")
    ap.add_argument("-o", "--out")
    args = ap.parse_args()

    if args.check:
        return check()
    trees = []
    for spec in args.stock:
        if "=" not in spec:
            ap.error("--stock wants LABEL=DIR, got %r" % spec)
        label, path = spec.split("=", 1)
        trees.append((label, path))
    if not trees:
        ap.error("--stock LABEL=DIR is required (see docs/PACKAGE_SCRIPT_TEXT.md)")
    if args.census:
        return census(trees)
    if not args.dump:
        ap.error("--dump is required to build the diff (or pass --check)")
    primary = args.primary or trees[0][0]
    if primary not in dict(trees):
        ap.error("--primary %r is not one of the --stock labels" % primary)
    rows, names_rows, summary = build(args.dump, trees, primary)
    print("%d classes compared, %d differing declarations" % (len(rows), len(names_rows)))
    for metric, value, detail in summary:
        if metric.startswith("verdict_") or metric in ("packages_shared", "drift_rows"):
            print("  %-24s %s" % (metric, value))
    if args.out:
        write(rows, names_rows, summary, args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
