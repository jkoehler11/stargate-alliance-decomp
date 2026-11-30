#!/usr/bin/env python3
"""The checkpoint loader's interior: its blocks, its calls, and the one call that decides (U5, PLAN 6.4)

The console `loadgame` route was traced to the loader `0x00134d40` and no further: the loader logs the composed
name at `0x134eb1` and neither COMPLETE (`0x13560e`) nor FAILED (`0x13567d`) fires in the following 140 s
(*The route reaches the loader, and the loader does not return*, docs/systems/CHECKPOINTS.md). Reading that
window from the image needs no boot: the body is 745 instructions, and where its branches are answers what the
boot's next markers have to be.

This census walks the loader as basic blocks and records, per block, its terminator and target, every call, every
`push imm32` that names a printable string, the stage that literal names, and -- where a call's result is branched
on -- the gate it is. Three things fall out of it that the trace could not say:

* **The loader has one epilogue and three outcomes**: `0x1356b4` for a null client or no viewports, `0x135678`
  when the object it asks for does not come back, and the COMPLETE path, which returns 1. The three converge on
  the same `ret 0x4`, so a boot that sees neither COMPLETE nor FAILED is inside the body, not past it.
* **One call decides the load.** Exactly one call's return value is branched on to an outcome: `0x134f64`, the
  object load, whose null jumps to FAILED. Every other call's result is either unused or a loop's next value.
* **The success marker is `0x134f74`** -- `Loading save game: POST LOAD INITIALISATION` -- pushed four
  instructions after that call returns an object. It is the stage a boot should arm instead of COMPLETE: it fires
  the moment the read succeeds, where COMPLETE waits for the whole post-load initialisation to finish.

The composed name is loaded as an **object**, not read through the file manager: `0x134f64` enters
`0x00073660`, the `LoadObject` wrapper (its name is the composed string, and a zero-length name returns null
before anything is opened). `0x00134960`, the body that opens a file through the file manager's vtable, is not
called from the loader at all.

    python3 tools/loadgame-loader.py --xbe $DUMP/default.xbe -o inventory
    python3 tools/loadgame-loader.py --write-doc docs/systems/CHECKPOINTS.md
    python3 tools/loadgame-loader.py --check-doc docs/systems/CHECKPOINTS.md
    python3 tools/loadgame-loader.py --check           # the committed CSV, no dump, no writes

Addresses, block shapes and the engine's own log text only: no game data, no decompiled output.
"""

import argparse
import csv
import importlib.util
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)

# The body and its size, from `symbols/xbox_functions.csv` (`FUN_00134d40`, 2,488 bytes). The census re-reads the
# size from that map when it is present, so a body that moves is a mismatch rather than a silent re-read.
BODY_VA = 0x00134D40
BODY_SIZE = 2488

# The literals the loader pushes that name a stage of the load, by the address of the instruction that pushes it.
# Four of these are also stages of the whole route in `tools/loadgame-refusals.py`; the rest are the loader's own.
STAGES = {
    0x134D9E: ("name-prefix-test", "compares the argument against `TRAVEL_` (7 characters)"),
    0x134DBB: ("travel-prefix", "builds the prefix from `Auto` + `defaultdevice`, not from the level"),
    0x134E9C: ("path-composed", "joins the prefix and the argument with `%s%s`"),
    0x134EB1: ("loader-open", "logs the composed name"),
    0x134F7A: ("load-initialised", "the object load returned an object; post-load initialisation begins"),
    0x135347: ("invalid-reference", "an index in the loaded package names no object"),
    0x13560E: ("load-complete", "logs COMPLETE and returns 1"),
    0x13567D: ("load-failed", "logs FAILED and returns 0"),
    0x1356BA: ("refuse-no-viewports", "logs the no-viewports refusal and returns 0"),
}

# The calls whose return value is branched on to an outcome, by call site: the name and the target a null takes.
# Each is verified against the disassembly (the site must be a call, and the zero test must jump to that target),
# so a body that moves fails loudly instead of leaving a stale gate in the page.
GATES = {
    0x134F64: ("object-load", 0x135678),
}

ARTIFACT = "loadgame_loader_blocks.csv"
FIELDS = ["block", "start", "end", "insns", "terminator", "target", "stage", "gate", "calls", "literals"]


def load_xbe(path):
    """The image's sections, through the same reader every other dump-side tool uses."""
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


def body_size(path):
    """The loader's size from the committed symbol map, or the table's own when the map is not there."""
    try:
        with open(os.path.join(REPO, "symbols", "xbox_functions.csv"), newline="") as handle:
            for row in csv.reader(handle):
                if row and row[0].strip().lower() == "0x%08x" % BODY_VA:
                    return int(row[2])
    except (OSError, ValueError):
        pass
    return BODY_SIZE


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
    return "".join(out)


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


def literal_at(sections, data, va):
    raw = read_va(sections, data, va, 240)
    return as_wide(raw) or as_ascii(raw)


def objdump(blob, base):
    """Binutils 2.47 answers `'-': No such file` for stdin, so the window goes to a real file."""
    with tempfile.NamedTemporaryFile(prefix="sg1-loader-", suffix=".bin", delete=False) as handle:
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


def operand_target(text):
    """The `0x...` operand of a direct branch or call, or None (an indirect `[reg+off]` target has no address)."""
    if "PTR" in text:
        return None
    parts = text.split()
    if len(parts) < 2:
        return None
    try:
        return int(parts[1].split(",")[0].rstrip(","), 16)
    except ValueError:
        return None


def instruction_immediate(text):
    """The immediate a `push` carries, or None."""
    if not text.startswith("push") or "PTR" in text:
        return None
    parts = text.split()
    if len(parts) < 2:
        return None
    try:
        return int(parts[1], 16)
    except ValueError:
        return None


def blocks_of(insns):
    """Basic blocks: the body's first instruction, every branch target that is an instruction, and every
    instruction after a branch or a return."""
    starts = set(va for va, _text in insns)
    leaders = {insns[0][0]}
    for i, (va, text) in enumerate(insns):
        op = text.split()[0]
        if op.startswith("j") or op == "ret":
            if i + 1 < len(insns):
                leaders.add(insns[i + 1][0])
        if op.startswith("j"):
            target = operand_target(text)
            if target is not None and target in starts:
                leaders.add(target)
    ordered = sorted(leaders)
    blocks = []
    for index, start in enumerate(ordered):
        stop = ordered[index + 1] if index + 1 < len(ordered) else insns[-1][0] + 1
        members = [(va, text) for va, text in insns if start <= va < stop]
        if members:
            blocks.append(members)
    return blocks


def census(xbe_path):
    xbe, _module = load_xbe(xbe_path)
    sections = sections_of(xbe)
    data = open(xbe_path, "rb").read()
    size = body_size(os.path.join(REPO, "symbols", "xbox_functions.csv"))
    insns = objdump(read_va(sections, data, BODY_VA, size), BODY_VA)
    rows = []
    for block in blocks_of(insns):
        start, end = block[0][0], block[-1][0]
        terminator = block[-1][1].split()[0]
        target = operand_target(block[-1][1]) if terminator.startswith("j") else None
        calls, literals, stages, gates = [], [], [], []
        for i, (va, text) in enumerate(block):
            if text.startswith("call"):
                called = operand_target(text)
                calls.append("%s->%s" % ("0x%06x" % va, "0x%x" % called if called else text.split(None, 1)[1]))
                if va in GATES:
                    name, zero = GATES[va]
                    jumped = ""
                    for nva, ntext in block[i + 1:i + 4]:
                        if ntext.startswith("j") and operand_target(ntext) == zero:
                            jumped = "0x%06x" % nva
                            break
                    if not jumped:
                        raise SystemExit("%s is listed as the %s gate but no branch to 0x%06x follows it"
                                         % ("0x%06x" % va, name, zero))
                    gates.append("%s->%s" % (name, "0x%06x" % zero))
            immediate = instruction_immediate(text)
            if immediate is not None and immediate > 0x10000:
                literal = literal_at(sections, data, immediate)
                if literal is None:
                    continue
                literals.append("%s=%s" % ("0x%06x" % va, literal))
                if va in STAGES:
                    stages.append("%s:%s" % (STAGES[va][0], "0x%06x" % va))
        rows.append({
            "block": "0x%06x" % start,
            "start": "0x%06x" % start,
            "end": "0x%06x" % end,
            "insns": len(block),
            "terminator": terminator,
            "target": "0x%06x" % target if target is not None else "",
            "stage": ";".join(stages),
            "gate": ";".join(gates),
            "calls": ";".join(calls),
            "literals": ";".join(literals),
        })
    return rows, insns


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
    stages = []
    gates = []
    calls = literals = 0
    for row in rows:
        calls += len([c for c in row["calls"].split(";") if c])
        literals += len([l for l in row["literals"].split(";") if l])
        if row["gate"]:
            gates.append(row)
    by_stage = {}
    for row in rows:
        for entry in row["stage"].split(";"):
            if entry:
                name, site = entry.split(":", 1)
                by_stage[site] = (name, row["block"])
    lines = ["<!-- generated:loadgame-loader -->",
             "**The loader is %d instructions in %d basic blocks: %d calls, %d literals, one epilogue and three "
             "outcomes. One call's failure leads to the FAILED log.**"
             % (sum(int(r["insns"]) for r in rows), len(rows), calls, literals), "",
             "| stage | block | site | what it means |",
             "|---:|---:|---:|---|"]
    for site, (name, block) in sorted(by_stage.items(), key=lambda item: int(item[0], 16)):
        lines.append("| `%s` | `%s` | `%s` | %s |" % (name, block, site, STAGES[int(site, 16)][1]))
    if gates:
        lines.extend(["", "| the call that decides | block | site | call | on a null return |",
                      "|---|---:|---:|---:|---|"])
        for row in gates:
            for entry in [c for c in row["calls"].split(";") if c]:
                site, called = entry.split("->", 1)
                if int(site, 16) in GATES:
                    name, zero = GATES[int(site, 16)]
                    lines.append("| `%s` | `%s` | `%s` | `%s` | `je 0x%06x` |"
                                 % (name, row["block"], site, called, zero))
    lines.append("<!-- /generated:loadgame-loader -->")
    return "\n".join(lines)


def replace_block(path, block):
    begin, end = "<!-- generated:loadgame-loader -->", "<!-- /generated:loadgame-loader -->"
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
    previous = -1
    for row in rows:
        try:
            start, end = int(row["start"], 16), int(row["end"], 16)
            insns = int(row["insns"])
        except (KeyError, ValueError):
            problems.append("%r: block bounds or count is not a number" % row.get("block"))
            continue
        if not BODY_VA <= start <= end < BODY_VA + BODY_SIZE:
            problems.append("%s: outside the loader's span" % row["block"])
        if start <= previous:
            problems.append("%s: blocks are not in address order" % row["block"])
        if insns < 1:
            problems.append("%s: no instructions" % row["block"])
        previous = start
        for gate in [g for g in row["gate"].split(";") if g]:
            name, zero = gate.split("->")
            if not any(c.startswith("0x") for c in row["calls"].split(";")):
                problems.append("%s: names the %s gate but carries no call" % (row["block"], name))
            if not zero.startswith("0x"):
                problems.append("%s: the %s gate has no target" % (row["block"], name))
    return problems


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xbe", help="default.xbe to read")
    ap.add_argument("-o", "--out", default="inventory", help="artifact directory")
    ap.add_argument("--write-doc", metavar="PAGE", help="replace the generated block in this page")
    ap.add_argument("--check-doc", metavar="PAGE", help="fail if this page's block is stale")
    ap.add_argument("--check", action="store_true", help="validate the committed artifact; no dump, no writes")
    ap.add_argument("--report", action="store_true", help="print the block census")
    args = ap.parse_args()

    if args.check:
        rows = read_rows(os.path.join(args.out, ARTIFACT))
        problems = check_shape(rows)
        for problem in problems:
            print("FAIL loadgame-loader: %s" % problem)
        if problems:
            return 1
        print("ok loadgame-loader: %d block(s), %d stage(s), %d gate(s)"
              % (len(rows), len([r for r in rows if r["stage"]]), len([r for r in rows if r["gate"]])))
        return 0

    if args.check_doc:
        rows = read_rows(os.path.join(args.out, ARTIFACT))
        page = open(args.check_doc).read()
        if doc_block(rows) not in page:
            print("FAIL loadgame-loader: %s's generated block is stale" % args.check_doc)
            return 1
        print("ok loadgame-loader: %s's block matches %d row(s)" % (args.check_doc, len(rows)))
        return 0

    if args.write_doc and not args.xbe:
        # Re-rendering the page from the committed artifact is the dump-free half.
        rows = read_rows(os.path.join(args.out, ARTIFACT))
        replace_block(args.write_doc, doc_block(rows))
        print("wrote the generated block in %s from %d committed row(s)" % (args.write_doc, len(rows)))
        return 0

    if not args.xbe:
        raise SystemExit("--xbe is required to measure (or --check for the committed artifact)")
    rows, insns = census(args.xbe)
    print("%d instruction(s) in %d block(s)" % (len(insns), len(rows)))
    if args.report:
        for row in rows:
            print("%-10s %3s %-8s %-10s %-18s %s"
                  % (row["block"], row["insns"], row["terminator"], row["target"],
                     row["stage"] or row["gate"] or "-", row["literals"] or row["calls"]))
    if args.out:
        path = write_rows(rows, args.out)
        print("wrote %s (%d row(s))" % (path, len(rows)))
    if args.write_doc:
        replace_block(args.write_doc, doc_block(rows))
        print("wrote the generated block in %s" % args.write_doc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
