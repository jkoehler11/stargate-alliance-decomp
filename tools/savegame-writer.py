#!/usr/bin/env python3
"""The save writer's name grammar and its serializer call, measured from the image (U5, PLAN 6.4)

`0x00138680` is the body behind `[VL:SAVEGAME]: Saving game to file: %s` -- the writer the console's
`SaveGame <letter> <text>` reaches through the `GameEngine` vtable's slot 59. Two things `docs/UNKNOWNS.md` U5
left open are both *in this body*:

* **The name grammar.** The writer picks a label from its three stack arguments and builds the file name from a
  small set of format literals. The page states the set; nothing committed records which instruction pushes which
  literal and which `sprintf` consumes it, so a later reader cannot tell a format that is used from one that is
  left over. This census lists every literal the body pushes with its site and the call that consumes it.
* **The serializer's arity.** U5 says "seven words are pushed, the caller cleans 16 -- its epilogue is not where
  its Ghidra body size puts it". That is two facts about the image and one about Ghidra, and they can be separated:
  the pushes before `0x138cf2`, the cleanup after it, and the callee's own returns, counted inside the span the
  committed symbol map gives it.

What the second measurement says, and why it looked wrong: the callee (`Core_UnObjBas`, `0x0006f4b0`) has exactly
three `ret`s in its 5,612-byte span, **all plain `ret`s**, the last one at the span's last byte. A plain `ret` pops
nothing, so the call's seven pushed words are the serializer's arguments and the caller's `add esp,0x10` reclaims
four of them; the other three stay on the stack until the caller's own `mov esp,ebp` epilogue, which is why a
disassembly that follows `esp` from the call alone reads as an arity of four.

    python3 tools/savegame-writer.py --xbe $DUMP/default.xbe -o inventory
    python3 tools/savegame-writer.py --write-doc docs/formats/sgs-checkpoint.md
    python3 tools/savegame-writer.py --check-doc docs/formats/sgs-checkpoint.md
    python3 tools/savegame-writer.py --check           # the committed CSV, no dump, no writes

Addresses, counts and the engine's own log text only: no game data, no decompiled output.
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

# The writer and the serializer it calls, with the sizes `symbols/xbox_functions.csv` gives them. The sizes are
# re-read from that map so a body that moves is a mismatch rather than a silent re-read.
WRITER_VA = 0x00138680
WRITER_SIZE = 2278
SERIALIZER_VA = 0x0006F4B0
SERIALIZER_SIZE = 5612
CALL_SITE = 0x138CF2

# The literals the writer pushes that name a part of the file name, in the order the body reaches them. Each is
# verified against the instruction at the site when the census measures, so the table cannot go stale silently.
# `role` is what the literal is: a label (which of the five formats this arm writes) or a join.
NAME_LITERALS = [
    (0x138A87, "TRAVEL_%s", "travel"),
    (0x138AE1, "%s_%s.sgs", "manual-join"),
    (0x138B0D, "%s%s", "join"),
    (0x138B7E, "Q_A_%s", "quicksave"),
    (0x138BB3, "C_%s", "checkpoint"),
    (0x138BE9, "MATINEE_%s", "matinee"),
    (0x138C32, "%s.sgs", "extension"),
    (0x138C5E, "%s%s", "join"),
]

# The load side's own travel name, from `tools/loadgame-refusals.py`'s census: the console's composer builds
# `TRAVEL_%s.sgs` in one format call, where the writer's arm is two (`TRAVEL_%s`, then a join, then `%s_%s.sgs`).
LOAD_TRAVEL_SITE = 0x136CC6
LOAD_TRAVEL_LITERAL = 0x509760

ARTIFACT = "savegame_writer.csv"
FIELDS = ["kind", "site", "target", "text", "value"]


def load_xbe(path):
    spec = importlib.util.spec_from_file_location("xbe", os.path.join(HERE, "xbe.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.Xbe(path)


def sections_of(xbe):
    return [(sec.va, sec.foff, sec.fsize) for sec in xbe.sections]


def read_va(sections, data, va, count):
    for sva, foff, fsize in sections:
        if sva <= va < sva + fsize:
            off = foff + (va - sva)
            return data[off:off + max(0, min(count, sva + fsize - va))]
    return b""


def symbol_size(va, default):
    try:
        with open(os.path.join(REPO, "symbols", "xbox_functions.csv"), newline="") as handle:
            for row in csv.reader(handle):
                if row and row[0].strip().lower() == "0x%08x" % va:
                    return int(row[2])
    except (OSError, ValueError):
        pass
    return default


def as_wide(raw):
    out = []
    for i in range(0, len(raw) - 1, 2):
        code = raw[i] | (raw[i + 1] << 8)
        if code == 0:
            break
        if code < 0x20 or code > 0x7E:
            return None
        out.append(chr(code))
    return "".join(out)


def literal_at(sections, data, va):
    raw = read_va(sections, data, va, 240)
    wide = as_wide(raw)
    if wide is not None:
        return wide
    end = raw.find(b"\x00")
    if end >= 0:
        raw = raw[:end]
    try:
        text = raw.decode("ascii")
    except UnicodeDecodeError:
        return None
    return text if len(text) >= 4 and all(0x20 <= ord(c) <= 0x7E for c in text) else None


def objdump(blob, base):
    with tempfile.NamedTemporaryFile(prefix="sg1-writer-", suffix=".bin", delete=False) as handle:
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
        rows.append((va, " ".join(cols[2].split())))
    return rows


def operand_target(text):
    if "PTR" in text:
        return None
    parts = text.split()
    if len(parts) < 2:
        return None
    try:
        return int(parts[1].split(",")[0].rstrip(","), 16)
    except ValueError:
        return None


def immediate(text):
    if not text.startswith("push") or "PTR" in text:
        return None
    parts = text.split()
    if len(parts) < 2:
        return None
    try:
        return int(parts[1], 16)
    except ValueError:
        return None


def consumer_of(insns, index):
    """The first direct call after this instruction, within two dozen instructions: what consumes a pushed
    literal. The three label formats (`Q_A_%s`, `C_%s`, `MATINEE_%s`) are pushed on the branches and consumed by
    the shared `sprintf` both branches reach, which is more than a handful of instructions away."""
    for va, text in insns[index + 1:index + 25]:
        if text.startswith("call"):
            target = operand_target(text)
            if target is None:
                return ""
            return "0x%06x" % target
    return ""


def census(xbe_path):
    xbe = load_xbe(xbe_path)
    sections = sections_of(xbe)
    data = open(xbe_path, "rb").read()
    writer_size = symbol_size(WRITER_VA, WRITER_SIZE)
    serializer_size = symbol_size(SERIALIZER_VA, SERIALIZER_SIZE)
    writer = objdump(read_va(sections, data, WRITER_VA, writer_size), WRITER_VA)
    serializer = objdump(read_va(sections, data, SERIALIZER_VA, serializer_size), SERIALIZER_VA)

    rows = []
    index_of = {va: i for i, (va, _text) in enumerate(writer)}

    def in_image(va):
        return any(sva <= va < sva + fsize for sva, _foff, fsize in sections)

    # 1. Every literal the writer pushes, with its consumer -- the format grammar in the body's own terms. A
    # pushed word outside the image's sections is a flag or a mask, not a string: `push 0xffffffff` is the SEH
    # frame, and reading it as an address yields an empty literal that reads like a format with no text.
    for index, (va, text) in enumerate(writer):
        value = immediate(text)
        if value is None or not in_image(value):
            continue
        literal = literal_at(sections, data, value)
        if not literal:
            continue
        rows.append({"kind": "literal", "site": "0x%06x" % va, "target": consumer_of(writer, index),
                     "text": literal, "value": "0x%x" % value})

    # 2. The name literals the page names, verified against the instruction at each site.
    problems = []
    for site, literal, role in NAME_LITERALS:
        index = index_of.get(site)
        if index is None:
            problems.append("%s at 0x%06x: no instruction" % (role, site))
            continue
        found = immediate(writer[index][1])
        text = literal_at(sections, data, found) if found else None
        if text != literal:
            problems.append("%s at 0x%06x: expected %r, found %r" % (role, site, literal, text))
    if problems:
        for problem in problems:
            print("FAIL savegame-writer: %s" % problem)
        raise SystemExit("the name-literal table does not match the writer")

    # 3. The serializer call: the pushes before it, the cleanup after it, and the callee's own returns.
    index = index_of.get(CALL_SITE)
    if index is None or not writer[index][1].startswith("call") or operand_target(writer[index][1]) != SERIALIZER_VA:
        raise SystemExit("0x%06x is not a call to 0x%06x in the writer" % (CALL_SITE, SERIALIZER_VA))
    pushed = 0
    for va, text in reversed(writer[:index]):
        if text.startswith("push"):
            pushed += 1
            continue
        if text.startswith("call") or text.startswith("j") or text.startswith("mov esp"):
            break
    cleanup = 0
    for va, text in writer[index + 1:index + 5]:
        if text.startswith("add esp,"):
            cleanup = int(text.split(",")[1], 16)
            break
        if text.startswith("call"):
            break
    returns = [(va, text) for va, text in serializer if text == "ret" or text.startswith("ret ")]
    last = returns[-1][0] if returns else None
    rows.append({"kind": "call", "site": "0x%06x" % CALL_SITE, "target": "0x%06x" % SERIALIZER_VA,
                 "text": "pushes=%d cleanup=%d" % (pushed, cleanup), "value": str(pushed)})
    rows.append({"kind": "returns", "site": "0x%06x" % SERIALIZER_VA, "target": "",
                 "text": "in %d bytes" % serializer_size, "value": str(len(returns))})
    for va, text in returns:
        rows.append({"kind": "return", "site": "0x%06x" % va, "target": "",
                     "text": text, "value": "%d" % (va - SERIALIZER_VA)})
    if last is not None:
        rows.append({"kind": "span", "site": "0x%06x" % SERIALIZER_VA, "target": "",
                     "text": "last return at the span's last byte",
                     "value": "yes" if last == SERIALIZER_VA + serializer_size - 1 else "no"})
    return rows, pushed, cleanup, returns, serializer_size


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


def doc_block(rows, pushed, cleanup, returns, serializer_size):
    formats = [(site, literal, role) for site, literal, role in NAME_LITERALS]
    lines = ["<!-- generated:savegame-writer -->",
             "**The writer's serializer is a %d-argument call: %d words pushed, %d bytes cleaned, and a callee "
             "whose %d returns are all plain `ret`s (the last at the span's last byte of %d).**"
             % (pushed, pushed, cleanup, len(returns), serializer_size), "",
             "| format literal | site | role |", "|---|---:|---|"]
    for site, literal, role in formats:
        lines.append("| `%s` | `0x%06x` | %s |" % (literal, site, role))
    lines.append("")
    lines.append("The load side composes its travel name in one call (`TRAVEL_%s.sgs`, site `"
                 + ("0x%06x" % LOAD_TRAVEL_SITE) + "`); the writer's travel arm pushes `TRAVEL_%s` and joins it, so "
                 "the two sides spell the family differently: only the writer's checkpoint arm (`C_%s` + `%s.sgs`) "
                 "is a complete file name on its own, and it is the one the nine shipped files carry.")
    lines.append("")
    lines.append("| measurement | value |")
    lines.append("|---|---:|")
    lines.append("| words pushed before the call | %d |" % pushed)
    lines.append("| bytes the caller cleans | %d |" % cleanup)
    lines.append("| returns inside the callee's span | %d |" % len(returns))
    lines.append("| last return | `0x%06x` |" % returns[-1][0])
    lines.append("<!-- /generated:savegame-writer -->")
    return "\n".join(lines)


def replace_block(path, block):
    begin, end = "<!-- generated:savegame-writer -->", "<!-- /generated:savegame-writer -->"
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
    kinds = {}
    for row in rows:
        kinds[row["kind"]] = kinds.get(row["kind"], 0) + 1
        if not row["site"].startswith("0x"):
            problems.append("%r: site is not an address" % row.get("kind"))
    for kind in ("literal", "call", "returns", "span"):
        if kind not in kinds:
            problems.append("the artifact has no %s row" % kind)
    call = [row for row in rows if row["kind"] == "call"]
    if call:
        pushes = int(call[0]["text"].split()[0].split("=")[1])
        cleanup = int(call[0]["text"].split()[1].split("=")[1])
        if pushes < 1 or cleanup < 0:
            problems.append("the call row's arity does not parse: %r" % call[0]["text"])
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
            print("FAIL savegame-writer: %s" % problem)
        if problems:
            return 1
        print("ok savegame-writer: %d row(s)" % len(rows))
        return 0

    if args.check_doc or (args.write_doc and not args.xbe):
        rows = read_rows(os.path.join(args.out, ARTIFACT))
        call = [row for row in rows if row["kind"] == "call"][0]
        pushes = int(call["text"].split()[0].split("=")[1])
        cleanup = int(call["text"].split()[1].split("=")[1])
        returns = [(int(row["site"], 16), row["text"]) for row in rows if row["kind"] == "return"]
        size = int([row for row in rows if row["kind"] == "returns"][0]["text"].split()[1])
        block = doc_block(rows, pushes, cleanup, returns, size)
        if args.check_doc:
            page = open(args.check_doc).read()
            if block not in page:
                print("FAIL savegame-writer: %s's generated block is stale" % args.check_doc)
                return 1
            print("ok savegame-writer: %s's block matches %d row(s)" % (args.check_doc, len(rows)))
            return 0
        replace_block(args.write_doc, block)
        print("wrote the generated block in %s from %d committed row(s)" % (args.write_doc, len(rows)))
        return 0

    if not args.xbe:
        raise SystemExit("--xbe is required to measure (or --check for the committed artifact)")
    rows, pushed, cleanup, returns, size = census(args.xbe)
    print("%d row(s): %d literal(s), %d pushed, %d cleaned, %d return(s) in the serializer"
          % (len(rows), len([r for r in rows if r["kind"] == "literal"]), pushed, cleanup, len(returns)))
    if args.report:
        for row in rows:
            print("%-8s %-10s %-10s %-40s %s" % (row["kind"], row["site"], row["target"], row["text"], row["value"]))
    if args.out:
        path = write_rows(rows, args.out)
        print("wrote %s (%d row(s))" % (path, len(rows)))
    if args.write_doc:
        replace_block(args.write_doc, doc_block(rows, pushed, cleanup, returns, size))
        print("wrote the generated block in %s" % args.write_doc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
