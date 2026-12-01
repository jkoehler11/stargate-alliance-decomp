#!/usr/bin/env python3
"""Record every vintage the class map passed through, from the artifact's own history.

`covered elsewhere` -- why this exists. `docs/NATIVE_CLASS_TREE.md` was written section by section
against a class map that still had unnamed rows, so its sections say "the 26 unnamed tables", "the 24",
"the 18", "the 14". Those counts are true statements about a date, and 2026-12-01's sweep of the page
could not tell which tables a given count meant: the artifact on disk carries names only (492 of 492
since 2026-11-21), and a section written on 2026-11-10 does not say which 24 it saw.

The history does know. A vintage is a revision of `inventory/xbe_class_table_names.csv` at which the
set of rows with an empty `class` *shrank*: the rows in the smaller set are the ones still open, and
the rows in `previous - current` are the ones that revision named. Both directions are measurable
without the image, so this tool reads the artifact's revisions (`git log`) and writes one row per
(vintage, table) with the name and the naming rule that table carries **today**:

    inventory/class_tree_vintages.csv
        vintage_date,vintage_commit,tables_unnamed,table_va,class_today,name_rule_today

Five vintages exist -- 26 unnamed on 2026-10-24, 24 on 2026-11-14, 18 on 2026-11-15, 14 on 2026-11-20,
3 on 2026-11-21 -- and they nest (24 ⊂ 26, 18 ⊂ 24, 14 ⊂ 18, 3 ⊂ 14), so the 26 rows are the whole
population and each vintage is a date at which some of them stopped being open. `tools/class-tree-docs.py`
renders the page's closure block from this CSV.

    python3 tools/class-tree-vintages.py --git      # walk the artifact's history, write the CSV
    python3 tools/class-tree-vintages.py --check    # validate the CSV against the class map; no git, no dump
    python3 tools/class-tree-vintages.py --check --git   # both: re-walk and compare, writing nothing

`--check` is the `make ci` half and reads no history: it asserts that every row's table is in the class
map with the name and rule the CSV records, that each vintage holds exactly the row count it claims,
and that the sets nest in date order. A later rename therefore fails the gate instead of leaving the
page's closure table quoting a name the map no longer carries -- the failure mode the page itself had
before this sweep. `--git` re-derives the CSV from the revisions, which needs the clone's history but
not the game.

Why a vintage is a *set* and not a size: a revision that swaps one name for another (a correction) has
the same count and would be invisible to a size test. The walk asserts the sets nest, so a swap fails
loudly with the revision named rather than being recorded as a vintage.
"""
import argparse
import collections
import csv
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

NAMES = os.path.join("inventory", "xbe_class_table_names.csv")
OUT = os.path.join("inventory", "class_tree_vintages.csv")
COLUMNS = ["vintage_date", "vintage_commit", "tables_unnamed", "table_va", "class_today",
           "name_rule_today"]

# A correctness floor, not a count the renderer uses: the page's five sentences are these five dates.
# `--check` compares against the CSV; `--git` compares the walk against this list so a history rewrite
# (a rebase, a squashed merge) cannot silently change what the page calls a vintage. The walk ends with
# the vintage that holds nobody -- the revision at which the map reached 492 of 492 -- and that one has
# no rows to record, so it is asserted separately rather than listed here.
EXPECTED = [
    ("2026-10-24", 26),
    ("2026-11-14", 24),
    ("2026-11-15", 18),
    ("2026-11-20", 14),
    ("2026-11-21", 3),
]


def va(text):
    """A table address, one spelling: the artifact writes `0x004c78c0`, the joins lowercase it."""
    return "0x%08x" % int(text, 16)


def read_names(root):
    with open(os.path.join(root, NAMES), newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def parse(text):
    """The artifact as the walk reads it: rows in file order, with `class` stripped."""
    out = []
    for row in csv.DictReader(io.StringIO(text)):
        out.append((va(row["table_va"]), row["class"].strip()))
    return out


def git(root, *args):
    proc = subprocess.run(["git", "-C", root] + list(args), capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit("git %s failed: %s" % (" ".join(args), proc.stderr.strip()))
    return proc.stdout


def walk(root):
    """Every revision at which the unnamed set shrank, oldest first."""
    log = git(root, "log", "--reverse", "--format=%H\t%ad", "--date=short", "--", NAMES)
    revisions = [line.split("\t") for line in log.splitlines() if line.strip()]
    if not revisions:
        raise SystemExit("no history for %s -- a shallow clone cannot be walked" % NAMES)
    total = None
    vintages = []
    for commit, date in revisions:
        rows = parse(git(root, "show", "%s:%s" % (commit, NAMES)))
        if total is None:
            total = len(rows)
        elif len(rows) != total:
            raise SystemExit("%s %s: %d rows, the artifact has had %d since the first revision"
                             % (commit[:7], date, len(rows), total))
        blank = [addr for addr, name in rows if not name]
        if vintages and len(blank) == len(vintages[-1][3]):
            # A rename or a comment change: same population, not a vintage.
            if set(blank) != set(vintages[-1][3]):
                raise SystemExit("%s %s: %d unnamed as in the previous vintage but not the same "
                                 "tables -- a name moved rather than arrived"
                                 % (commit[:7], date, len(blank)))
            continue
        if vintages and not set(blank) < set(vintages[-1][3]):
            raise SystemExit("%s %s: %d unnamed is not a subset of the previous vintage's %d -- the "
                             "history does not shrink, so a vintage cannot be read as a closure"
                             % (commit[:7], date, len(blank), len(vintages[-1][3])))
        vintages.append((date, commit, total, blank))
    if not vintages:
        raise SystemExit("no revision of %s has an unnamed row" % NAMES)
    # A vintage is recorded until the next one: the rows it still holds are the rows that stopped
    # being open at the *next* date, and the last vintage's rows are the ones the map closed.
    return vintages


def build(vintages, names):
    """One row per (vintage, still-open table), with the name that table carries today."""
    by_va = {va(r["table_va"]): r for r in names}
    out = []
    for date, commit, _total, blank in vintages:
        for addr in blank:
            row = by_va.get(addr)
            if row is None:
                raise SystemExit("%s: table %s is not in the class map" % (date, addr))
            out.append({
                "vintage_date": date,
                "vintage_commit": commit[:7],
                "tables_unnamed": str(len(blank)),
                "table_va": addr,
                "class_today": row["class"],
                "name_rule_today": row["name_rule"],
            })
    return out


def write(path, out):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(out)


def check(root, out):
    """Validate the CSV against the class map and against itself. No history, no dump, no write."""
    bad = []
    names = {va(r["table_va"]): r for r in read_names(root)}
    groups = collections.OrderedDict()
    for row in out:
        if row["table_va"] not in names:
            bad.append("%s: not in the class map" % row["table_va"])
            continue
        current = names[row["table_va"]]
        if current["class"] != row["class_today"]:
            bad.append("%s: the map says %r, the CSV %r" % (row["table_va"], current["class"],
                                                            row["class_today"]))
        if current["name_rule"] != row["name_rule_today"]:
            bad.append("%s: the map says rule %r, the CSV %r"
                       % (row["table_va"], current["name_rule"], row["name_rule_today"]))
        groups.setdefault((row["vintage_date"], row["tables_unnamed"]), []).append(row["table_va"])

    previous = None
    for (date, count), tables in groups.items():
        if int(count) != len(tables):
            bad.append("%s: %s rows, the vintage says %s unnamed" % (date, len(tables), count))
        if len(set(tables)) != len(tables):
            bad.append("%s: a table is recorded twice" % date)
        if previous is not None:
            if not set(tables) < set(previous):
                bad.append("%s: its %d tables are not a subset of the previous vintage's %d"
                           % (date, len(tables), len(previous)))
        previous = tables
    if not groups:
        bad.append("no vintages in the CSV")

    seen = [(date, int(count)) for (date, count) in groups]
    if seen != EXPECTED:
        bad.append("vintages %r, the page's sentences name %r" % (seen, EXPECTED))

    if bad:
        print("FAIL class-tree-vintages: " + "; ".join(bad[:6]))
        return 1
    print("class-tree-vintages: %d vintages, %d row(s), all named in the map"
          % (len(groups), len(out)))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--git", action="store_true",
                    help="walk the artifact's history and write inventory/class_tree_vintages.csv")
    ap.add_argument("--check", action="store_true",
                    help="validate the committed CSV against the class map; no history, writes nothing")
    ap.add_argument("--root", default=ROOT, help="repository root (default: the tree holding tools/)")
    args = ap.parse_args()
    root = os.path.abspath(args.root)
    path = os.path.join(root, OUT)
    names = read_names(root)

    if args.git:
        vintages = walk(root)
        closed = [v for v in vintages if not v[3]]
        if len(closed) != 1 or vintages[-1][3]:
            raise SystemExit("the walk does not end at a complete map -- the head revision still has "
                             "%d unnamed row(s)" % len(vintages[-1][3]))
        out = build(vintages, names)
        walked = [(date, len(blank)) for date, _commit, _total, blank in vintages if blank]
        if walked != EXPECTED:
            print("FAIL class-tree-vintages: the walk gives %r, the page names %r"
                  % (walked, EXPECTED))
            return 1
        if args.check:
            rc = check(root, out)
            if rc:
                return rc
            print("class-tree-vintages: the history re-derives the committed CSV")
            return 0
        write(path, out)
        print("class-tree-vintages: wrote %s (%d vintages, %d rows; the map closed %s at %s)"
              % (OUT, len(walked), len(out), closed[0][0], closed[0][1][:7]))
        return 0

    if args.check:
        with open(path, newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            if reader.fieldnames != COLUMNS:
                print("FAIL class-tree-vintages: columns %r, expected %r"
                      % (reader.fieldnames, COLUMNS))
                return 1
            out = list(reader)
        return check(root, out)

    ap.error("one of --git or --check is required")
    return 2


if __name__ == "__main__":
    sys.exit(main())
