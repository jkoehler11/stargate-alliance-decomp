#!/usr/bin/env python3
"""Every committed arm set, checked against the image -- the bytes a boot arms, without a boot (PLAN 5.4).

A checkpoint-load boot arms its breakpoints from a set under `tools/xemu/arms/`: one row per label, the site's
own instruction bytes as the pattern. Two ways such a row goes wrong read exactly like an honest silence. A
typo'd hex digit arms nothing, and `--brk-copies=1` reports the first hit and spends the label, so a pattern that
also occurs in another body fires *there* and the site the row names never stops. Either way the run comes back
with a silent arm and no way to tell it from a branch that was not taken.

So the sets are checked before the boot is spent. `tools/xemu/checkpoint-load.py --arms-file` already refuses a
four-column mistake without the dump (a repeated label, a short pattern); what is left is the image half, and it
is the half that needs the dump: each pattern occurs exactly once in `default.xbe`, and at the VA the row names.
The reading is committed as `inventory/checkpoint_arms.csv` (one row per arm), so a claim like "one copy of 14
bytes" is a cell rather than a sentence, and the page's table renders from it.

    python3 tools/xemu/checkpoint-arms.py --dump $SG1_DUMP -o inventory/checkpoint_arms.csv
    python3 tools/xemu/checkpoint-arms.py --write-doc docs/systems/CHECKPOINTS.md
    python3 tools/xemu/checkpoint-arms.py --check-doc docs/systems/CHECKPOINTS.md
    python3 tools/xemu/checkpoint-arms.py --check        # dump-free: the CSV against the committed sets

`--check` is the dump-free half `make ci` can run anywhere: it refuses a CSV that has lost a set, a row whose
`at_site` is not `yes`, or a `copies` cell that is not a positive integer. A runner *with* a dump rebuilds the
CSV and compares it byte for byte, which is what catches a pattern that stopped being unique.
"""
import argparse
import csv
import importlib.util
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ARMS = os.path.join(ROOT, "tools", "xemu", "arms")
ARTIFACT = os.path.join(ROOT, "inventory", "checkpoint_arms.csv")
DOC = os.path.join(ROOT, "docs", "systems", "CHECKPOINTS.md")
COLUMNS = ["set", "label", "site", "pattern", "copies", "at_site", "what"]
MARK_A = "<!-- generated:checkpoint-armsets -->"
MARK_B = "<!-- /generated:checkpoint-armsets -->"
GAME = "Stargate_SG-1_-_The_Alliance-2005-12-15"


def reader():
    """`read_arm_set` from `checkpoint-load.py`, which is where a set's syntax is defined once."""
    path = os.path.join(ROOT, "tools", "xemu", "checkpoint-load.py")
    spec = importlib.util.spec_from_file_location("checkpoint_load", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.read_arm_set


def sets():
    """`[(name, [(label, site, pattern, what)])]` for every committed set, in file order."""
    out = []
    for name in sorted(os.listdir(ARMS)):
        if name.endswith(".tsv"):
            out.append((name[:-4], reader()(os.path.join(ARMS, name))))
    return out


def hits(image, pattern):
    """File offsets where `pattern` occurs. Overlapping hits count separately: the arming search walks bytes."""
    blob = bytes.fromhex(pattern)
    found, at = [], image.data.find(blob)
    while at >= 0:
        found.append(at)
        at = image.data.find(blob, at + 1)
    return found


def build(dump):
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    from xbe import Xbe                                            # noqa: PLC0415 - needs the dump
    xbe = os.path.join(dump, GAME, "default.xbe")
    if not os.path.isfile(xbe):
        raise SystemExit("checkpoint-arms: no image at %s" % xbe)
    image = Xbe(xbe)
    rows, bad = [], []
    for name, arms in sets():
        for label, site, pattern, what in arms:
            va = int(site, 16)
            found = hits(image, pattern)
            at_site = image.read_va(va, len(pattern) // 2) == bytes.fromhex(pattern)
            row = {"set": name, "label": label, "site": site, "pattern": pattern,
                   "copies": str(len(found)), "at_site": "yes" if at_site else "no", "what": what}
            rows.append(row)
            if len(found) != 1 or not at_site:
                where = ", ".join(hex(image.offset_to_va(o)) for o in found[:4]) or "nowhere"
                bad.append("%s/%s: %d copy(ies) at %s, at_site=%s"
                           % (name, label, len(found), where, row["at_site"]))
    return rows, bad


def render(rows):
    by_set = {}
    for row in rows:
        by_set.setdefault(row["set"], []).append(row)
    out = ["**%d arm(s) in %d committed set(s); every pattern occurs once in the image, at the site its row names.**"
           % (len(rows), len(by_set)), ""]
    out.append("| set | arms | all at their site | all one copy |")
    out.append("|---|---:|---|---|")
    for name, sub in by_set.items():
        out.append("| `%s` | %d | %s | %s |"
                   % (name, len(sub), "yes" if all(r["at_site"] == "yes" for r in sub) else "**no**",
                      "yes" if all(r["copies"] == "1" for r in sub) else "**no**"))
    out.append("")
    out.append("| set | label | site | bytes | copies | at site |")
    out.append("|---|---|---:|---|---:|---|")
    for name, sub in by_set.items():
        for r in sub:
            out.append("| `%s` | `%s` | `%s` | `%s` | %s | %s |"
                       % (name, r["label"], r["site"], r["pattern"], r["copies"], r["at_site"]))
    return "\n".join(out).rstrip("\n")


def read_artifact(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def splice(path, rows):
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    i, j = text.find(MARK_A), text.find(MARK_B)
    if i < 0 or j < i:
        raise SystemExit("checkpoint-arms: markers not found in %s" % path)
    return text[:i + len(MARK_A)] + "\n" + render(rows) + "\n" + text[j:]


def check(path):
    """Dump-free: the CSV against the committed sets. The image half is ci's, and only when a dump exists."""
    if not os.path.exists(path):
        print("FAIL checkpoint-arms: %s is missing" % path)
        return 1
    with open(path, newline="", encoding="utf-8") as fh:
        header = next(csv.reader(fh))
    rows = read_artifact(path)
    problems = []
    if header != COLUMNS:
        problems.append("columns are %s" % header)
    if not rows:
        problems.append("no rows")
    committed = {name: [a[0] for a in arms] for name, arms in sets()}
    seen = {}
    for r in rows:
        seen.setdefault(r["set"], []).append(r["label"])
        if r["set"] not in committed:
            problems.append("set %r is not a file under tools/xemu/arms/" % r["set"])
            break
        if not re.fullmatch(r"(?:[0-9a-f]{2}){4,}", r["pattern"] or ""):
            problems.append("%s/%s: pattern %r" % (r["set"], r["label"], r["pattern"]))
            break
        if r["at_site"] != "yes":
            problems.append("%s/%s: at_site %r -- a pattern that is not at its site arms nothing"
                            % (r["set"], r["label"], r["at_site"]))
            break
        if not (r["copies"] or "").isdigit() or int(r["copies"]) < 1:
            problems.append("%s/%s: copies %r" % (r["set"], r["label"], r["copies"]))
            break
    for name, labels in committed.items():
        if seen.get(name) != labels:
            problems.append("set %r: the CSV holds %s, the file holds %s" % (name, seen.get(name), labels))
            break
    if problems:
        print("FAIL checkpoint-arms: " + "; ".join(problems[:4]))
        return 1
    print("ok   checkpoint-arms: %d arm(s) over %d set(s), every row at its site%s"
          % (len(rows), len(committed),
             "" if all(r["copies"] == "1" for r in rows) else ", **not all unique -- rebuild with the dump**"))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    dump = os.environ.get("SG1_DUMP") or os.path.join(os.path.expanduser("~"), "sg1", "dump")
    ap.add_argument("--dump", default=dump, help="the dump root that holds %s/default.xbe" % GAME)
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "inventory", "checkpoint_arms.csv"),
                    help="the CSV path, or a directory to write checkpoint_arms.csv in")
    ap.add_argument("--write-doc", nargs="?", const=DOC, help="page to splice the generated block into")
    ap.add_argument("--check-doc", nargs="?", const=DOC, help="page whose block must equal a render")
    ap.add_argument("--check", action="store_true", help="validate the CSV without the dump; writes nothing")
    args = ap.parse_args()
    path = args.out if args.out.endswith(".csv") else os.path.join(args.out, "checkpoint_arms.csv")
    if args.check:
        return check(path)
    if args.check_doc:
        text = open(args.check_doc, encoding="utf-8").read()
        i, j = text.find(MARK_A), text.find(MARK_B)
        if i < 0 or j < i or text[i + len(MARK_A):j].strip("\n") != render(read_artifact(path)):
            print("FAIL checkpoint-arms: %s is stale" % args.check_doc)
            return 1
        print("ok   checkpoint-arms: %s matches its artifact" % args.check_doc)
        return 0
    if args.write_doc:
        text = splice(args.write_doc, read_artifact(path))
        with open(args.write_doc, "w", encoding="utf-8") as fh:
            fh.write(text)
        print("wrote %s" % args.write_doc)
        return 0
    rows, bad = build(args.dump)
    if bad:
        print("FAIL checkpoint-arms: a set could arm the wrong site: " + "; ".join(bad[:4]))
        return 2
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    print("%d arm(s) over %d set(s) -> %s"
          % (len(rows), len({r["set"] for r in rows}), path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
