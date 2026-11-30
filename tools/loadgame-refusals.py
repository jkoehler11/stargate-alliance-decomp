#!/usr/bin/env python3
"""Every string the console load route pushes, in the order the route reaches it (U5, PLAN 6.4)

The acceptance run's last reading was a negative: `loadgame c_m02b_secondsymbol.sgs` typed at the console tears
the world down and the checkpoint file is never opened (*The first acceptance boot*, docs/systems/CHECKPOINTS.md).
What the page could not say is **which refusal the route takes**, because the console keeps no scrollback and the
composed name is not in RAM afterwards. The literals are: the engine's own log lines name each stage, and each one
is pushed by one instruction in one of three bodies.

This census reads the route's three bodies out of the image and lists every `push imm32` whose target is a
printable string -- the site, the literal, and the call that consumes it -- so a breakpoint on any of them is a
statement about a named stage rather than an address. The three bodies:

* **`0x00149370`** `GameInfo.LoadSaveGame(string)`, 237 bytes: the native the scripts declare. It decodes its
  argument and calls the loader.
* **`0x00136a40`** the engine's console-command body, 4,829 bytes: `LOADSAVEGAME` / `LOADCHECKPOINT` /
  `LOADQUICK` / `LOADTRAVEL` arrive here as a console *string*, and this is what composes the file name, checks
  the argument and the client, builds the travel URL and hands it to the engine.
* **`0x00134d40`** the loader, 2,472 bytes: reached in the *travelled-to* level, it opens the package, raises
  `LoadSaveGameInfo` / `PostLoadSavedGame`, and logs COMPLETE / FAILED.

The interesting property is that a stage's literal is pushed *in the stage*, so the set of literals a boot's
breakpoints saw is the route's own trace, and the first one that did not fire names the refusal.

    python3 tools/loadgame-refusals.py --xbe $DUMP/default.xbe -o inventory
    python3 tools/loadgame-refusals.py --write-doc docs/systems/CHECKPOINTS.md
    python3 tools/loadgame-refusals.py --check-doc docs/systems/CHECKPOINTS.md
    python3 tools/loadgame-refusals.py --check           # the committed CSV, no dump, no writes

Addresses, counts and the engine's own log text only: no game data, no decompiled output.
"""

import argparse
import csv
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)

# The route, in the order a boot walks it. Sizes are the committed symbol map's, so a body that moves is a
# change to this table rather than a silent re-read of whatever the next function happens to be.
BODIES = [
    ("exec", 0x00149370, 237),
    ("composer", 0x00136A40, 4829),
    ("loader", 0x00134D40, 2472),
]
# The stage each marker names, by the address of the instruction that pushes it. Everything else in the three
# bodies is listed in the artifact with `stage` empty: a body that holds the console command and the URL handler
# together holds many literals that are not stages of a load, and calling them all "the route" is how a census
# stops being a reading.
STAGES = {
    0x136B13: "refuse-empty-argument",
    0x136E28: "refuse-no-client",
    0x136B71: "file-composed",
    0x136CC6: "travel-save-name",
    0x136D18: "level-name",
    0x136D96: "travel-url",
    0x137085: "browse",
    0x1370DE: "refuse-invalid-url",
    0x1372D6: "refuse-obsolete-load",
    0x137439: "refuse-networking-failed",
    0x134EB1: "loader-open",
    0x134F7A: "load-initialised",
    0x13560E: "load-complete",
    0x13567D: "load-failed",
    0x1356BA: "refuse-no-viewports",
}
ARTIFACT = "loadgame_refusals.csv"
FIELDS = ["body", "body_va", "body_size", "site", "stage", "literal_va", "form", "text", "consumed_by"]


def load_xbe(path):
    """The image's sections, through the same reader every other dump-side tool uses."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("xbe", os.path.join(HERE, "xbe.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.Xbe(path), module


def sections_of(xbe):
    return [(sec.va, sec.foff, sec.fsize) for sec in xbe.sections]


def read_va(sections, data, va, count):
    for sva, foff, fsize in sections:
        if sva <= va < sva + fsize:
            off = foff + (va - sva)
            return data[off:off + max(0, min(count, sva + fsize - va))]
    return b""


def as_wide(raw):
    """A UTF-16LE string of at least three printable characters, or None."""
    out = []
    for i in range(0, len(raw) - 1, 2):
        code = raw[i] | (raw[i + 1] << 8)
        if code == 0:
            break
        if code < 0x20 or code > 0x7E:
            return None
        out.append(chr(code))
    return "".join(out) if len(out) >= 3 else None


def as_ascii(raw):
    end = raw.find(b"\x00")
    if end >= 0:
        raw = raw[:end]
    if len(raw) < 4:
        return None
    try:
        text = raw.decode("ascii")
    except UnicodeDecodeError:
        return None
    return text if all(0x20 <= ord(c) <= 0x7E for c in text) else None


def objdump(blob, base):
    """Binutils 2.47 answers `'-': No such file` for stdin, so the window goes to a real file."""
    with tempfile.NamedTemporaryFile(prefix="sg1-body-", suffix=".bin", delete=False) as handle:
        handle.write(blob)
        path = handle.name
    try:
        out = subprocess.run(["objdump", "-D", "-b", "binary", "-mi386", "-Mintel",
                              "--adjust-vma=0x%x" % base, path],
                             capture_output=True, text=True, check=True).stdout
    finally:
        os.unlink(path)
    rows = []
    for line in out.splitlines():
        cols = line.split("\t")
        if len(cols) < 3:
            continue
        try:
            va = int(cols[0].strip().rstrip(":"), 16)
        except ValueError:
            continue
        rows.append((va, cols[2].strip()))
    return rows


def census(xbe_path):
    xbe, _module = load_xbe(xbe_path)
    sections = sections_of(xbe)
    data = open(xbe_path, "rb").read()
    rows = []
    for body, body_va, body_size in BODIES:
        blob = read_va(sections, data, body_va, body_size)
        insns = objdump(blob, body_va)
        for i, (va, text) in enumerate(insns):
            if not text.startswith("push") or "0x" not in text:
                continue
            try:
                imm = int(text.split("0x")[1].split()[0].rstrip(","), 16)
            except ValueError:
                continue
            if imm <= 0x10000:
                continue
            raw = read_va(sections, data, imm, 240)
            literal = as_wide(raw)
            form = "wide"
            if literal is None:
                literal = as_ascii(raw)
                form = "ascii"
            if literal is None:
                continue
            consumed = ""
            for nva, ntext in insns[i + 1:i + 12]:
                if ntext.startswith("call"):
                    consumed = ntext.split()[-1]
                    break
            rows.append({"body": body, "body_va": "0x%06x" % body_va, "body_size": body_size,
                         "site": "0x%06x" % va, "stage": STAGES.get(va, ""),
                         "literal_va": "0x%06x" % imm, "form": form,
                         "text": literal, "consumed_by": consumed})
    return rows, [len(objdump(read_va(sections, data, va, size), va)) for _n, va, size in BODIES]


def write_rows(rows, outdir):
    path = os.path.join(outdir, ARTIFACT)
    with open(path, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    return path


def read_rows(path):
    with open(path, newline="") as handle:
        return list(csv.DictReader(handle))


def doc_block(rows):
    stages = [row for row in rows if row.get("stage")]
    lines = ["<!-- generated:loadgame-refusals -->",
             "**%d of the %d literals the three bodies push are stage markers; the rest are the same body's "
             "other work (the artifact carries every row).**" % (len(stages), len(rows)), "",
             "| stage | body | site | literal | consumed by |",
             "|---|---|---:|---|---|"]
    for row in stages:
        lines.append("| `%s` | `%s` | `%s` | `%s` | `%s` |"
                     % (row["stage"], row["body"], row["site"],
                        row["text"].replace("|", "\\|"), row["consumed_by"]))
    lines.append("<!-- /generated:loadgame-refusals -->")
    return "\n".join(lines)


def replace_block(path, block):
    begin, end = "<!-- generated:loadgame-refusals -->", "<!-- /generated:loadgame-refusals -->"
    text = open(path).read()
    if begin not in text or end not in text:
        raise SystemExit("%s has no %s block" % (path, begin))
    head, rest = text.split(begin, 1)
    _old, tail = rest.split(end, 1)
    open(path, "w").write(head + block + tail)


def check_shape(rows):
    problems = []
    if not rows:
        problems.append("the artifact is empty")
    spans = {name: (va, size) for name, va, size in BODIES}
    for row in rows:
        body = row.get("body")
        if body not in spans:
            problems.append("%s: unknown body %r" % (row.get("site"), body))
            continue
        va, size = spans[body]
        try:
            site = int(row["site"], 16)
        except (KeyError, ValueError):
            problems.append("%r: site is not hex" % row.get("site"))
            continue
        if not va <= site < va + size:
            problems.append("%s: outside %s's span" % (row["site"], body))
        if not row.get("text"):
            problems.append("%s: no text" % row["site"])
    return problems


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xbe", help="default.xbe to read")
    ap.add_argument("-o", "--out", default="inventory", help="artifact directory")
    ap.add_argument("--write-doc", metavar="PAGE", help="replace the generated block in this page")
    ap.add_argument("--check-doc", metavar="PAGE", help="fail if this page's block is stale")
    ap.add_argument("--check", action="store_true", help="validate the committed artifact; no dump, no writes")
    ap.add_argument("--report", action="store_true", help="print the census")
    args = ap.parse_args()

    if args.check:
        rows = read_rows(os.path.join(args.out, ARTIFACT))
        problems = check_shape(rows)
        for problem in problems:
            print("FAIL loadgame-refusals: %s" % problem)
        if problems:
            return 1
        print("ok loadgame-refusals: %d row(s) over %d bodies" % (len(rows), len(BODIES)))
        return 0

    if args.check_doc:
        rows = read_rows(os.path.join(args.out, ARTIFACT))
        page = open(args.check_doc).read()
        if doc_block(rows) not in page:
            print("FAIL loadgame-refusals: %s's generated block is stale" % args.check_doc)
            return 1
        print("ok loadgame-refusals: %s's block matches %d row(s)" % (args.check_doc, len(rows)))
        return 0

    if args.write_doc and not args.xbe:
        # Re-rendering the page from the committed artifact is the dump-free half: the census is the artifact's,
        # and a page that cannot be regenerated without the dump is a page nobody can check.
        rows = read_rows(os.path.join(args.out, ARTIFACT))
        replace_block(args.write_doc, doc_block(rows))
        print("wrote the generated block in %s from %d committed row(s)" % (args.write_doc, len(rows)))
        return 0

    if not args.xbe:
        raise SystemExit("--xbe is required to measure (or --check for the committed artifact)")
    rows, counts = census(args.xbe)
    for (body, va, size), count in zip(BODIES, counts):
        print("%-9s %#08x %5d byte(s) %5d instruction(s)" % (body, va, size, count))
    for row in rows:
        print("%-9s %s %-8s %-24s %s" % (row["body"], row["site"], row["form"], row["stage"] or "-", row["text"]))
    if args.out:
        path = write_rows(rows, args.out)
        print("wrote %s (%d row(s))" % (path, len(rows)))
    if args.write_doc:
        replace_block(args.write_doc, doc_block(rows))
        print("wrote the generated block in %s" % args.write_doc)
    return 0


if __name__ == "__main__":
    sys.exit(main())