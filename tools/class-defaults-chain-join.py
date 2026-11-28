#!/usr/bin/env python3
"""Join the defaults chooser's published block start to the class record's own closing group.

The chooser (`tools/class-defaults.py`) and the record walk (`tools/class-record-chain.py`) locate the defaults block
from opposite ends: the chooser scans the payload for a tag stream that names properties the class declares, the
record walks the front, the array and the closing four-field group and ends on the block's first byte. The second
walk knows no property grammar at all, so where the two agree the start has two independent witnesses -- and where
they disagree the disagreement is the measurement.

This reads the two committed artifacts and nothing else (no dump, no packages): one row per class the record closes,
its published start, the record's group end, the distance between them, what the record's end opens (an empty block,
a one-tag block, or nothing this reader can see) and the verdict the artifact's own columns support.

    python3 tools/class-defaults-chain-join.py --sweep -o inventory
    python3 tools/class-defaults-chain-join.py --report
    python3 tools/class-defaults-chain-join.py --class Engine.PlaylistParserBase
    python3 tools/class-defaults-chain-join.py --check        # synthetic rows, no artifacts, writes nothing

Written by `make class-defaults-chain-join`.
"""
import argparse
import collections
import csv
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INV = os.path.join(ROOT, "inventory")
ARTIFACT = "class_defaults_chain_join.csv"
PER = "class_defaults_per_class.csv"
CHAIN = "class_record_chain.csv"
SILENT = "class_defaults_silent.csv"

# The empty-block tail the chooser offers past a group end (`class-defaults.GROUP_TAIL`); a start inside it is the
# block that follows a record whose group ends on the stream's `None`.
TAIL = 12

COLUMNS = ["package", "class", "published_start", "group_end", "delta", "placement", "record_close",
           "witness_props", "witness_first", "witness_len", "block_tail", "record_block", "verdict",
           "declared_fraction", "fully_declared"]


def placement(start, group_end, witness_props):
    """How the chooser's start sits relative to the record's group end.

    `on-group-end` is the agreement the join is made for. `in-empty-tail` is the block behind a record whose group
    ends on the defaults stream's `None` (the chooser's `GROUP_TAIL` window). `early` is a start the record's own
    array and group say cannot be the block's first byte; `late` is past the window with no witness.
    """
    if group_end == "":
        return "no-group"
    if start == "":
        return "no-start"
    s, g = int(start), int(group_end)
    d = s - g
    if d == 0:
        return "on-group-end"
    if 0 < d < TAIL and witness_props == "0":
        return "in-empty-tail"
    return "early" if d < 0 else "late"


def record_block(witness_props, witness_len, record_close):
    """What the record's group end opens, in the reader's own terms.

    A `close (empty block)` row is the defaults stream's `None` alone: `witness_len` 1, no tags, the payload ends
    after it. A `close (group end)` row is a block the walk read whole (`witness_props` tags, `witness_first` the
    first). Anything else is the walk's own refusal.
    """
    if record_close == "":
        return "no-record"
    if witness_props == "":
        return "group-end"
    if witness_props == "0":
        return "empty" if witness_len == "1" else "empty"
    return "one-tag" if witness_props == "1" else "tags"


def verdict(place, block, fully):
    """One word for what the row says, so the page can count a column instead of re-deriving it.

    `agree`/`agree-tail` are the two witnesses meeting. `empty-block` is the chooser publishing nothing where the
    record's end is the stream's `None` -- the class sets no defaults, which is a reading rather than a miss.
    `one-tag` is a class whose whole block is one property the record witnesses. `disagree` is anything left.
    """
    if place == "on-group-end":
        return "agree"
    if place == "in-empty-tail":
        return "agree-tail"
    if place == "no-group":
        return "no-record-group"
    if place == "no-start":
        return "empty-block" if block == "empty" else ("one-tag" if block == "one-tag" else "withheld")
    return "disagree"


def load(path):
    try:
        with open(os.path.join(INV, path), newline="", encoding="utf-8") as fh:
            return list(csv.DictReader(fh))
    except OSError as exc:
        sys.exit("class-defaults-chain-join: %s" % exc)


def rows_from_artifacts():
    per = {(r["package"], r["class"]): r for r in load(PER)}
    chain = {(r["package"], r["class"]): r for r in load(CHAIN)}
    rows = []
    for key in sorted(chain):
        c, p = chain[key], per.get(key)
        start = p["block_start"] if p else ""
        frac = p["declared_fraction"] if p else ""
        fully = p["fully_declared"] if p else ""
        place = placement(start, c["group_end"], c["witness_props"])
        block = record_block(c["witness_props"], c["witness_len"], c["chain"])
        delta = "" if (start == "" or c["group_end"] == "") else int(start) - int(c["group_end"])
        rows.append({"package": key[0], "class": key[1], "published_start": start, "group_end": c["group_end"],
                     "delta": delta, "placement": place, "record_close": c["chain"],
                     "witness_props": c["witness_props"], "witness_first": c["witness_first"],
                     "witness_len": c["witness_len"], "block_tail": c["block_tail"], "record_block": block,
                     "verdict": verdict(place, block, fully), "declared_fraction": frac,
                     "fully_declared": fully})
    return rows, per, chain


def sweep(outdir):
    rows, per, chain = rows_from_artifacts()
    loose = [k for k in per if k not in chain and per[k]["block_start"]]
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, ARTIFACT)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print("wrote %s (%d rows)" % (path, len(rows)))
    report(rows, extra={"in per_class only": len(set(per) - set(chain)),
                        "of those publishing a start": len(loose)})
    return 0


def report(rows, extra=None):
    """The split the page quotes: how the start sits, what the record's end opens, and the one-byte controls."""
    if not rows:
        print("no rows")
        return 0
    verdicts = collections.Counter(r["verdict"] for r in rows)
    print("%d classes with a closed record: %s"
          % (len(rows), ", ".join("%s %d" % kv for kv in verdicts.most_common())))
    for v in ("agree", "agree-tail", "empty-block", "one-tag", "withheld", "disagree", "no-record-group"):
        pop = [r for r in rows if r["verdict"] == v]
        if not pop:
            continue
        print("  %-15s %4d  close: %s" % (v, len(pop), _share(pop, "record_close")))
    dis = [r for r in rows if r["verdict"] == "disagree"]
    if dis:
        print("  the disagreements:")
        for r in dis:
            print("    %-42s start %-5s group end %-5s delta %-4s %s -> %s"
                  % (r["package"] + "." + r["class"], r["published_start"], r["group_end"], r["delta"],
                     r["record_block"], r["fully_declared"]))
    # The control the agreement needs: how often a start lands one byte either side of the group end.
    for step in (-1, 1, 2):
        n = sum(1 for r in rows if r["delta"] not in ("", None) and r["delta"] == step)
        print("  control: %d start(s) sit at the group end %+d" % (n, step))
    print("  record blocks beside the starts: %s" % _share(rows, "record_block"))
    silent = _silent()
    if silent is not None:
        empty = {(r["package"], r["class"]) for r in rows if r["verdict"] == "empty-block"}
        print("  of the %d starts that name no declared property (%s), %d are rows the record calls an empty block"
              % (len(silent), SILENT, len(silent & empty)))
    if extra:
        print("  " + ", ".join("%s %d" % kv for kv in extra.items()))
    return 0


def _silent():
    """The silent table's keys, when it is committed: the 196 starts that name none of the class's properties."""
    path = os.path.join(INV, SILENT)
    try:
        with open(path, newline="", encoding="utf-8") as fh:
            return {(r["package"], r["class"]) for r in csv.DictReader(fh)}
    except OSError:
        return None


def _share(rows, key):
    c = collections.Counter(r[key] for r in rows)
    return ", ".join("%s %d" % kv for kv in c.most_common())


def one_class(want):
    rows, _per, _chain = rows_from_artifacts()
    got = [r for r in rows if r["class"] == want or "%s.%s" % (r["package"], r["class"]) == want]
    if not got:
        print("%s: no row (the class has no closed record)" % want)
        return 1
    for r in got:
        print("  ".join("%s=%s" % (k, r[k]) for k in COLUMNS))
    return 0


def check():
    """Synthetic rows: the placement rule, the record's block, the verdict and the controls. No files."""
    bad = []
    cases = [("96", "96", "1", "on-group-end"), ("97", "96", "0", "in-empty-tail"),
             ("107", "96", "0", "in-empty-tail"), ("108", "96", "0", "late"),
             ("75", "96", "0", "early"), ("", "96", "0", "no-start"), ("96", "", "0", "no-group")]
    for start, gend, wp, want in cases:
        got = placement(start, gend, wp)
        if got != want:
            bad.append("start %r / group end %r placed %s, expected %s" % (start, gend, got, want))
    # A start inside the tail window only counts as one when the group closes on an empty block: a two-tag witness
    # means the block is at the group's end and a later start is something else.
    if placement("97", "96", "2") != "late":
        bad.append("a tail placement was granted past a two-tag witness")
    for wp, wl, close, want in (("0", "1", "close (empty block)", "empty"),
                                ("1", "5", "close (group end)", "one-tag"),
                                ("4", "20", "close", "tags"),
                                ("", "", "", "no-record")):
        got = record_block(wp, wl, close)
        if got != want:
            bad.append("record block %r/%r/%r answered %s, expected %s" % (wp, wl, close, got, want))
    if verdict("on-group-end", "tags", "1") != "agree":
        bad.append("an agreeing start was not called agree")
    if verdict("no-start", "empty", "0") != "empty-block":
        bad.append("a no-start row on an empty block was not called empty-block")
    if verdict("no-start", "one-tag", "0") != "one-tag":
        bad.append("a no-start row on a one-tag block was not called one-tag")
    if verdict("early", "empty", "0") != "disagree":
        bad.append("an early start was not called a disagreement")
    if bad:
        print("FAIL class-defaults-chain-join: " + "; ".join(bad))
        return 1
    print("ok   class-defaults-chain-join: %d placements, 4 record blocks, 4 verdicts" % len(cases))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("-o", "--out", default=INV)
    ap.add_argument("--sweep", action="store_true", help="write the artifact from the two committed ones")
    ap.add_argument("--report", action="store_true", help="print the split from the committed artifact")
    ap.add_argument("--class", dest="klass", help="one class, printed instead of written")
    ap.add_argument("--check", action="store_true", help="synthetic rows; no artifacts, writes nothing")
    args = ap.parse_args()
    if args.check:
        return check()
    if args.klass:
        return one_class(args.klass)
    if args.report:
        path = os.path.join(INV, ARTIFACT)
        with open(path, newline="", encoding="utf-8") as fh:
            return report(list(csv.DictReader(fh)))
    if args.sweep:
        return sweep(args.out)
    ap.error("one of --sweep, --report, --class or --check is required")


if __name__ == "__main__":
    sys.exit(main())
