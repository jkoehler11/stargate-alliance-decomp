#!/usr/bin/env python3
"""Which payloads hold lazy arrays, and whether the package writer finds them all.

A `TLazyArray` in a payload starts with the position of its own end **in the file**. A writer that moves such a payload
has to rewrite the position, or the loader seeks into the middle of something else: the game dies at the splash screen
(`docs/L1_READINESS.md`), and nothing that reads the package back notices. `tools/pkg-write.py` knows the classes and
the shape of each (`LAZY_ARRAYS`); this tool counts how many payloads of those classes follow it.

    python3 tools/lazy-arrays.py GAME_DIR -o inventory     # every package of the game, a few seconds
    python3 tools/lazy-arrays.py --check                   # the committed table, no dump

A payload without its arrays is one the writer refuses to move.
"""
import argparse
import collections
import csv
import importlib.util
import os
import sys
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
CSV = os.path.join(os.path.dirname(HERE), "inventory", "lazy_arrays.csv")
FIELDS = ["directory", "class", "payloads", "found", "arrays"]
EXTENSIONS = (".u", ".unr", ".utx", ".usx", ".uax", ".ukx")


def _writer():
    spec = importlib.util.spec_from_file_location("pkg_write", os.path.join(HERE, "pkg-write.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def count(path):
    pw = _writer()
    pkg = pw.Package(path)
    pkg.read_names()
    pkg.read_imports()
    pkg.read_exports()
    out = collections.Counter()
    for e in pkg.exports:
        kind = pkg.class_name_of(e)
        if kind not in pw.LAZY_ARRAYS or not e["size"]:
            continue
        shape = pw.LAZY_ARRAYS[kind]
        payload = pkg.data[e["offset"]:e["offset"] + e["size"]]
        arrays = len(pw.lazy_fields(payload, e["offset"], shape)) if shape else 0
        out[kind, "payloads"] += 1
        out[kind, "found"] += bool(arrays)
        out[kind, "arrays"] += arrays
    return os.path.basename(os.path.dirname(path)), out


def check(path=CSV):
    known = set(_writer().LAZY_ARRAYS)
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    bad = [r for r in rows if r["class"] not in known or int(r["found"]) > int(r["payloads"])
           or int(r["arrays"]) < int(r["found"])]
    scripts = [r for r in rows if r["directory"] == "System"]
    # An edited script package has to move everything in it.
    bad += [r for r in scripts if r["found"] != r["payloads"]]
    if bad or not scripts:
        print("FAIL lazy-arrays: %s" % (bad[:3] or "no row for the script packages"))
        return 1
    print("ok   lazy-arrays: %d rows; the writer finds the arrays of all %d payloads in the script packages"
          % (len(rows), sum(int(r["payloads"]) for r in scripts)))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("game", nargs="?", help="the game directory of the dump")
    ap.add_argument("-o", "--out", default=None, help="directory for lazy_arrays.csv")
    ap.add_argument("--check", action="store_true", help="check the committed table (no dump needed)")
    args = ap.parse_args()
    if args.check:
        return check()
    if not args.game:
        ap.error("the game directory, or --check")
    paths = sorted(os.path.join(d, f) for d, _s, files in os.walk(args.game) for f in files
                   if f.lower().endswith(EXTENSIONS))
    total = collections.defaultdict(collections.Counter)
    with ProcessPoolExecutor() as pool:
        for directory, counts in pool.map(count, paths, chunksize=4):
            for (kind, field), n in counts.items():
                total[directory, kind][field] += n
    rows = [dict(zip(FIELDS, (d, k, c["payloads"], c["found"], c["arrays"]))) for (d, k), c in sorted(total.items())]
    for r in rows:
        print("%-14s %-14s %6d payload(s), arrays found in %6d (%d arrays)" % tuple(r[f] for f in FIELDS))
    if args.out:
        with open(os.path.join(args.out, "lazy_arrays.csv"), "w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, FIELDS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    print("%d packages" % len(paths))
    return 0


if __name__ == "__main__":
    sys.exit(main())
