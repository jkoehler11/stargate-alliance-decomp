#!/usr/bin/env python3
"""The name table's flags word, measured over every name the eighteen packages carry.

A name entry is `length, text, flags dword` (`ue2pkg.Package.read_names`), and the dword is the one field a writer
that **appends** a name has to invent: `tools/uscript-package.py --add` can write a declaration whose name the table
does not carry, and the entry it appends needs a word. This tool is the measurement that word rests on -- one row per
(package, word), with the shell of the rule in the docstring below rather than in a spreadsheet nobody re-runs.

The census, over 37,094 names in 18 `System/*.u` packages:

    word        names
    0x70010     35,612   (96.0%)
    0x4070010    1,229
    0x4070410      253

The three words differ in exactly two bits above the low ones (bit 26, bit 10), and the two rarer words sit on names
this build does **not** own: the engine seeds its own type and package names (`None`, `Class`, `Function`, `State`,
`Package`, `Struct`, `Vector`, `Rotator`, `Color`, `Enum`, ... -- 253 of them, the same set in package after package,
`None` at index 0), and 1,229 more are names an ancestor package owns and this one imports. No name any of these
packages **declares** carries either high bit on its own account: 24,326 of the 25,552 export names read `0x70010`,
and the exceptions are names that are also an import in the same package. So the writer appends `0x70010`, and
`--name-flags` is the input for a caller that has a reason to write something else.

    make name-flags            # inventory/name_flags.csv, from the dump
    tools/name-flags.py --check # the spreadsheet's own arithmetic, no dump and no write
"""

import argparse
import collections
import csv
import glob
import os
import sys

ROOT = os.environ.get("SG1_ROOT") or (os.getcwd() if os.path.exists(os.path.join(os.getcwd(), "tools", "ue2pkg.py"))
                                      else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from ue2pkg import Package                                        # noqa: E402

COLUMNS = ["package", "flags", "names", "package_names", "share", "example"]

DEFAULT_CSV = os.path.join(ROOT, "inventory", "name_flags.csv")


def census(system_dir):
    """One row per (package, flags word), sorted by package then by descending count."""
    rows = []
    for path in sorted(glob.glob(os.path.join(system_dir, "*.u"))):
        pkg = Package(path)
        pkg.read_names()
        counts = collections.Counter(flags for _name, flags in pkg.names)
        examples = {}
        for name, flags in pkg.names:
            examples.setdefault(flags, name)
        total = len(pkg.names)
        for flags, count in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
            rows.append({"package": os.path.basename(path), "flags": "0x%x" % flags, "names": str(count),
                         "package_names": str(total), "share": "%.1f" % (100.0 * count / total),
                         "example": examples[flags]})
    return rows


def write_csv(path, rows):
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        out = csv.DictWriter(fh, fieldnames=COLUMNS)
        out.writeheader()
        out.writerows(rows)


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def check(path):
    """The arithmetic the rows claim: per package the words sum to its name count, and each share follows.

    It answers without the dump, which is the contract every `--check` in `make ci` keeps: a check that needs the
    game files is a check that cannot run on a machine without them.
    """
    if not os.path.exists(path):
        print("FAIL name-flags: %s is missing" % path)
        return 1
    rows = read_csv(path)
    if not rows:
        print("FAIL name-flags: %s carries no rows" % path)
        return 1
    per_package = collections.defaultdict(list)
    for row in rows:
        per_package[row["package"]].append(row)
    bad = 0
    for package, group in sorted(per_package.items()):
        totals = {int(r["package_names"]) for r in group}
        if len(totals) != 1:
            print("FAIL name-flags: %s carries %d different name counts" % (package, len(totals)))
            bad += 1
            continue
        total = totals.pop()
        added = sum(int(r["names"]) for r in group)
        if added != total:
            print("FAIL name-flags: %s sums %d names over its words, the table holds %d" % (package, added, total))
            bad += 1
        for row in group:
            want = "%.1f" % (100.0 * int(row["names"]) / total)
            if row["share"] != want:
                print("FAIL name-flags: %s %s reads %s, the count says %s"
                      % (package, row["flags"], row["share"], want))
                bad += 1
    if bad:
        return 1
    names = sum(int(r["names"]) for r in rows)
    words = collections.Counter(r["flags"] for r in rows)
    print("ok   name-flags: %d names over %d packages, %d distinct flags words (%s)"
          % (names, len(per_package), len({r["flags"] for r in rows}),
             ", ".join("%s on %d packages" % (w, c) for w, c in sorted(words.items()))))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--system", help="the dump's System directory (default: $SG1_DUMP/System)")
    ap.add_argument("--csv", default=DEFAULT_CSV)
    ap.add_argument("--check", action="store_true", help="verify the committed CSV's arithmetic, no dump")
    args = ap.parse_args()
    if args.check:
        return check(args.csv)
    system = args.system or (os.path.join(os.environ["SG1_DUMP"], "System") if os.environ.get("SG1_DUMP") else None)
    if not system:
        print("FAIL name-flags: --system or SG1_DUMP is required")
        return 2
    rows = census(system)
    write_csv(args.csv, rows)
    words = collections.Counter()
    for row in rows:
        words[row["flags"]] += int(row["names"])
    print("wrote %s: %d rows, %d names, %s"
          % (args.csv, len(rows), sum(words.values()), ", ".join("%s %d" % (w, c) for w, c in sorted(words.items()))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
