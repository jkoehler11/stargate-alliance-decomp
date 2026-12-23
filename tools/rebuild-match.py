#!/usr/bin/env python3
"""Score a rebuilt `System/` against the shipped one, function by function (PLAN 3.8, milestone D).

`uscript-dis.py --baseline` compares the shipped packages with themselves, which gives the ceiling and no result. This
runs the same comparator over packages the project's own compiler wrote:

    tools/build.sh --target hybrid --emit
    python3 tools/rebuild-match.py --built <run>/workdir/System --shipped <dump>/System -o inventory

`l2` is the opcode sequence and `l3` the bytes of the script; `payload` is the whole export with its header, and covers the
natives and operators that have no script. A function that only one side has counts as `missing` or `extra`.
Exit 1 when a function with a script does not reach L2. `--check` reads the committed table only.
"""
import argparse
import csv
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
NAME = "rebuild_match.csv"
FIELDS = ["package", "functions", "scripted", "l2", "l3", "payload", "missing", "extra", "file_identical"]


def comparator():
    spec = importlib.util.spec_from_file_location("uscript_dis", os.path.join(HERE, "uscript-dis.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def score(dis, table, built, shipped):
    """One row, and the names of the functions that do not match."""
    (new, ours), (old, theirs) = dis.function_index(built), dis.function_index(shipped)
    n, off = dict.fromkeys(FIELDS[1:], 0), []
    n["functions"], n["extra"] = len(theirs), len(set(ours) - set(theirs))
    for key in sorted(theirs):
        want = dis.script_of(old, theirs[key], table)
        n["scripted"] += want is not None
        if key not in ours:
            n["missing"] += 1
            off.append(key)
            continue
        payload = [pkg.data[e["offset"]:e["offset"] + e["size"]] for pkg, e in ((new, ours[key]), (old, theirs[key]))]
        n["payload"] += payload[0] == payload[1]
        got = dis.script_of(new, ours[key], table)
        same = {"opcodes": want is None and got is None, "bytes": False}
        if want is not None and got is not None:
            same = dis.compare_tokens(got, want)
            n["l2"] += same["opcodes"]
            n["l3"] += same["bytes"]
        if not same["opcodes"] or (payload[0] != payload[1]):
            off.append(key)
    n["file_identical"] = int(new.data == old.data)
    return n, off


def verdict(rows):
    total = {k: sum(int(r[k]) for r in rows) for k in FIELDS[1:]}
    return total, bool(rows) and total["scripted"] > 0 and total["l2"] == total["scripted"] and not total["missing"]


def line(total, packages):
    return ("%d packages, %d functions: %d of %d scripts reach L2, %d L3, %d whole payloads equal, %d missing, %d extra, "
            "%d files identical" % (packages, total["functions"], total["l2"], total["scripted"], total["l3"],
                                    total["payload"], total["missing"], total["extra"], total["file_identical"]))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--built", help="the System directory of a build")
    ap.add_argument("--shipped", help="the System directory of the dump")
    ap.add_argument("-o", "--out", help="write %s into this directory" % NAME)
    ap.add_argument("--check", action="store_true", help="the committed table against the baseline, no dump needed")
    args = ap.parse_args()
    if args.check:
        with open(os.path.join(ROOT, "inventory", NAME), encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        with open(os.path.join(ROOT, "inventory", "matching_baseline.csv"), encoding="utf-8") as fh:
            base = {r["package"]: (r["functions"], r["scripted"]) for r in csv.DictReader(fh)}
        total, ok = verdict(rows)
        same = {r["package"]: (r["functions"], r["scripted"]) for r in rows} == base
        print("%s rebuild-match: %s%s" % ("ok  " if ok and same else "FAIL", line(total, len(rows)),
                                          "" if same else "; the counts are not matching_baseline.csv's"))
        return 0 if ok and same else 1
    if not args.built or not args.shipped:
        ap.error("give --built and --shipped, or --check")
    dis = comparator()
    table, rows = dis.Table(), []
    for name in sorted(f for f in os.listdir(args.shipped) if f.lower().endswith(".u")):
        built = os.path.join(args.built, name)
        if not os.path.exists(built):
            sys.exit("FAIL rebuild-match: the build has no %s" % name)
        n, off = score(dis, table, built, os.path.join(args.shipped, name))
        rows.append(dict(n, package=name))
        for key in off[:20]:
            print("differs  %s %s" % (name, key))
    total, ok = verdict(rows)
    if args.out:
        with open(os.path.join(args.out, NAME), "w", newline="", encoding="utf-8") as fh:
            out = csv.DictWriter(fh, FIELDS, lineterminator="\n")
            out.writeheader()
            out.writerows(rows)
    print("%s rebuild-match: %s" % ("ok  " if ok else "FAIL", line(total, len(rows))))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
