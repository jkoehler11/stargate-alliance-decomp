#!/usr/bin/env python3
"""`UObject::EndLoad` -- what the batch a checkpoint load closes is walked for, one block at a time (U5, PLAN 6.4)

The checkpoint load's object resolves, passes the typed wrapper's class check and calls `Core_UnObj` `0x00066470`
with the object it just read (`docs/systems/CHECKPOINTS.md`, *The wrapper returns the object*). That body's own
literals name it: `GObjBeginLoadCount>0` and `Obj->GetLinker()` are both asserted from
`\\alienbrainWork\\Stargate-sg1\\Game\\GameXBOX\\Core\\Src\\UnObj.cpp`, which is `UObject::EndLoad`.

This census walks the 496-byte body as basic blocks and records, per block, every call, every `push imm32` that
names a printable string, and the arm each of a fixed table of sites belongs to. Each arm is **verified** against
the instruction at its site, so a body that moves fails loudly instead of leaving a stale row in the page.

What the arms add up to:

* **Only the last load of a batch does the work.** The body asserts the counter, decrements `0x6c20f8` and jumps
  to its epilogue while the count is still non-zero, so every load but the last returns immediately. The
  checkpoint's own load is the one that reaches the walk.
* **The pending objects are copied out and sorted before they are touched.** It builds a local array from
  `0x6c2194` (data) / `0x6c2198` (count), empties the global, sorts through `FUN_00074a20`, and logs
  `Loading objects...` -- the pass announces itself before it walks, which is what makes a stop inside the walk
  distinguishable from a load that never got there.
* **The walk preloads what still needs loading.** Per object it tests flag bit `0x200` (`test ah,0x2`) at
  `+0x1c`; a set bit means the object still needs its data, so it calls the object's linker (`+0x10`, asserted
  non-null by `Obj->GetLinker()`) and dispatches that linker's `+0xb8` vtable slot 4 -- `call [edx+0x10]` --
  with the object as its only argument. That is the preload that can block: it reads the object's serialised
  body, and if it blocks, the loader behind the whole call never returns.
* **Two more virtuals follow a preload, gated on the linker.** When the linker's `+0xf4` word is non-zero the
  body calls the object's own vtable slots `0x3c` and `0x6c` (`(0)` and `(0,1)`); a zero word skips both. The
  slots are resolved against every class table in the image: `0x6c` holds one body (`0x00062520`) in all 492
  tables -- a 70-byte `ret 8` that sets flag `0x8000` when the class word `+0x498` carries `0x4000000` -- and
  `0x3c` holds a one-instruction `ret 4` (`0x00031e70`) in 327 tables and `0x000c6bf0` in the other 165.
* **A second pass runs after the walk, and it is the post-load dispatch.** Once the pending list is empty the
  body calls `FUN_00062f40` once per object of the copied array -- unconditionally on the flag test. That body
  is the conditional post-load: it tests `ObjectFlags` bit `0x01000000`, clears it (`and eax,0xdeffffff`),
  calls the object's vtable slot `0x24` with `(this)` (`[eax+0x24]` at `0x62f57`), and logs
  `%s failed to route PostLoad` when the callee did not set bit `0x20000000`. So the second loop is
  `UObject::ConditionalPostLoad` per loaded object, not a sweep.
* **The tail sweeps the loaded packages' import maps, and a counter gates it.** Only when the dword at
  `0x6c2100` is non-zero (the same word the 28-byte record constructor `ctor_FObjectImport` increments) does the body
  walk the loaded-package array (`0x6c2188` data / `0x6c218c` count); each package's entry array at `+0x7c` with
  count `+0x80` holds 28-byte records, and an entry's object pointer at `+0x10` is zeroed when that object does
  not carry flag `0x4000000`. The body then clears `0x6c2100` and destroys the local list.

    python3 tools/loadgame-endload.py --xbe $DUMP/default.xbe -o inventory
    python3 tools/loadgame-endload.py --write-doc docs/systems/CHECKPOINTS.md
    python3 tools/loadgame-endload.py --check-doc docs/systems/CHECKPOINTS.md
    python3 tools/loadgame-endload.py --check           # no dump, no writes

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

# The body and its size, from `symbols/xbox_functions.csv` (`Core_UnObj`, 496 bytes). The census re-reads the size
# from that map when it is present, so a body that moves is a mismatch rather than a silent re-read.
BODY_VA = 0x00066470
BODY_SIZE = 496

# The literals the body pushes, by address, so the renderer needs no image.
LITERALS = {
    0x4DDDFC: "GObjBeginLoadCount>0",
    0x4DDDC0: "Obj->GetLinker()",
    0x4DDDD4: "Loading objects...",
    0x4DD358: "\\\\alienbrainWork\\\\Stargate-sg1\\\\Game\\\\GameXBOX\\\\Core\\\\Src\\\\UnObj.cpp",
}

# The arms, by the address of the instruction that carries them. `kind` is what the site must be:
#   literal  -- a `push imm32` of this string address (an assert's text, or the pass's own log line)
#   call     -- a direct call of this target
#   read     -- an instruction whose text contains this operand
ARMS = [
    (0x6648B, "load-counter", "read", "ds:0x6c20f8",
     "reads the batch counter `GObjBeginLoadCount` before the assert"),
    (0x664A6, "count-assert", "literal", 0x4DDDFC,
     "asserts `GObjBeginLoadCount>0` (line 0x1066 of `UnObj.cpp`)"),
    (0x664B3, "count-dec", "read", "dec DWORD PTR ds:0x6c20f8",
     "decrements the batch counter"),
    (0x664B9, "count-test", "read", "0x6664f",
     "`jne` to the epilogue: every load but the batch's last returns here"),
    (0x664CD, "pending-count", "read", "ds:0x6c2198",
     "reads the pending list's count; zero skips the whole pass"),
    (0x6650E, "list-copy", "read", "ds:0x6c2194",
     "takes the pending list's data pointer for the copy into the local array"),
    (0x66520, "list-drain", "read", "ds:0x6c2198",
     "zeroes the global list's count (and `0x6c219c`, its max) after the copy"),
    (0x66539, "list-sort", "call", 0x74A20,
     "orders the copied list before any object is touched"),
    (0x66544, "loading-log", "literal", 0x4DDDD4,
     "logs `Loading objects...`, the pass's own announcement"),
    (0x66560, "walk-head", "read", "edi,ecx",
     "the walk's head: the index against the copied list's count"),
    (0x6656D, "need-load-test", "read", "ah,0x2",
     "tests flag bit `0x200` at `+0x1c` -- the object still needs its data"),
    (0x66581, "linker-assert", "literal", 0x4DDDC0,
     "asserts `Obj->GetLinker()` (line 0x1093) before the preload"),
    (0x6659E, "preload-virtual", "read", "[edx+0x10]",
     "calls the linker's vtable slot `+0x10` with the object -- the preload"),
    (0x665A4, "postload-gate", "read", "[eax+0xf4]",
     "tests the linker's `+0xf4` word, which gates the two calls after the preload"),
    (0x665B1, "postload-first", "read", "[eax+0x3c]",
     "the object's own vtable slot `0x3c`, called with `(0)`"),
    (0x665BB, "postload-second", "read", "[edx+0x6c]",
     "the object's own vtable slot `0x6c`, called with `(0,1)`"),
    (0x665E1, "post-pass", "call", 0x62F40,
     "the second pass: one call per copied object, unconditional on the flag test"),
    (0x665F1, "tail-gate", "read", "ds:0x6c2100",
     "the counter whose zero skips the whole tail; the body clears it at `0x66641`"),
    (0x66610, "package-head", "read", "ds:0x6c2188",
     "the tail's loop head: one element is a loaded package"),
    (0x66619, "package-count", "read", "[ecx+0x80]",
     "the package's entry count, against the entry index in `edx`"),
    (0x66623, "package-stride", "read", ",0x1c",
     "the entry stride: 28-byte records, the size `Core_UnLinker` walks at `0x50af1`"),
    (0x66635, "package-slot-clear", "read", "[eax+0x10],ebx",
     "zeroes an entry's object pointer when the object lacks flag `0x4000000`"),
    (0x66641, "tail-reset", "read", "ds:0x6c2100,ebx",
     "clears the counter the tail was gated on, before the local list's destructor"),
    (0x6664F, "epilogue", "read", "mov ecx,DWORD PTR [ebp-0xc]",
     "the epilogue the count test and the fall-through both reach"),
]

# The globals the body reads, in the order it first touches them. `what` is what the code does with the word, which
# is the whole of the evidence: the image carries no symbol names for them.
GLOBALS = [
    ("0x6c20f8", "GObjBeginLoadCount", "asserted >0, decremented, and tested for zero -- the batch counter"),
    ("0x6c2194", "pending objects, data", "the array pointer copied into the local list"),
    ("0x6c2198", "pending objects, count", "zero skips the pass; drained before the list is copied"),
    ("0x6c219c", "pending objects, max", "cleared with the count when the list is emptied"),
    ("0x6c2100", "the tail's counter", "a zero skips the import-map sweep; incremented by the 28-byte record constructor `ctor_FObjectImport` and cleared by the tail"),
    ("0x6c2188", "loaded packages, data", "the array the tail walks, one loaded package per element"),
    ("0x6c218c", "loaded packages, count", "the tail's outer loop bound"),
    ("0x5bf508", "the log handle", "the first argument of the `Loading objects...` log"),
]

ARTIFACT = "loadgame_endload_blocks.csv"
FIELDS = ["block", "start", "end", "insns", "terminator", "target", "arm", "calls", "literals"]
DOC_MARK_A = "<!-- generated:loadgame-endload -->"
DOC_MARK_B = "<!-- /generated:loadgame-endload -->"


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


def body_size():
    """The body's size from the committed symbol map, or the module constant when the map is not there."""
    try:
        with open(os.path.join(REPO, "symbols", "xbox_functions.csv"), newline="") as handle:
            for row in csv.reader(handle):
                if row and row[0].strip().lower() == "0x%08x" % BODY_VA:
                    return int(row[2])
    except (OSError, ValueError):
        pass
    return BODY_SIZE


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
    """Binutils answers `'-': No such file` for stdin, so the window goes to a real file."""
    with tempfile.NamedTemporaryFile(prefix="sg1-endload-", suffix=".bin", delete=False) as handle:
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


def instruction_immediate(text):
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


LITERAL_SITES = {}


def verify_arms(insns):
    """Every arm must be the instruction it claims to be, or the table is stale about this body."""
    by_va = dict(insns)
    problems = []
    for site, name, kind, expect, _note in ARMS:
        text = by_va.get(site)
        if text is None:
            problems.append("%s at 0x%06x: no instruction" % (name, site))
            continue
        if kind == "literal":
            if instruction_immediate(text) != expect:
                problems.append("%s at 0x%06x: expected push 0x%x, found %r" % (name, site, expect, text))
            elif site in LITERAL_SITES:
                found = LITERAL_SITES[site]
                if found != LITERALS[expect]:
                    problems.append("%s at 0x%06x: the literal reads %r, not %r"
                                    % (name, site, found, LITERALS[expect]))
        elif kind == "call":
            if not text.startswith("call") or operand_target(text) != expect:
                problems.append("%s at 0x%06x: expected call 0x%x, found %r" % (name, site, expect, text))
        else:
            if expect not in text:
                problems.append("%s at 0x%06x: expected %r in the operand, found %r"
                                % (name, site, expect, text))
    return problems


def census(xbe_path):
    xbe = load_xbe(xbe_path)
    sections = sections_of(xbe)
    data = open(xbe_path, "rb").read()
    size = body_size()
    insns = objdump(read_va(sections, data, BODY_VA, size), BODY_VA)
    LITERAL_SITES.clear()
    for site, _name, kind, expect, _note in ARMS:
        if kind == "literal":
            LITERAL_SITES[site] = literal_at(sections, data, expect)
    problems = verify_arms(insns)
    if problems:
        for problem in problems:
            print("FAIL loadgame-endload: %s" % problem)
        raise SystemExit("the arm table does not match the body")
    by_site = {site: name for site, name, _kind, _expect, _note in ARMS}
    rows = []
    for block in blocks_of(insns):
        start, end = block[0][0], block[-1][0]
        terminator = block[-1][1].split()[0]
        target = operand_target(block[-1][1]) if terminator.startswith("j") else None
        calls, literals, arms = [], [], []
        for va, text in block:
            if text.startswith("call"):
                called = operand_target(text)
                calls.append("%s->%s" % ("0x%06x" % va, "0x%x" % called if called else text.split(None, 1)[1]))
            immediate = instruction_immediate(text)
            if immediate is not None and immediate > 0x10000:
                literal = literal_at(sections, data, immediate)
                if literal is None:
                    continue
                literals.append("%s=%s" % ("0x%06x" % va, literal))
            if va in by_site:
                arms.append("%s:0x%06x" % (by_site[va], va))
        rows.append({
            "block": "0x%06x" % start,
            "start": "0x%06x" % start,
            "end": "0x%06x" % end,
            "insns": len(block),
            "terminator": terminator,
            "target": "0x%06x" % target if target is not None else "",
            "arm": ";".join(arms),
            "calls": ";".join(calls),
            "literals": ";".join(literals),
        })
    return rows, insns


def write_rows(rows, outdir, artifact, fields):
    path = os.path.join(outdir, artifact)
    with open(path, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    return path


def read_rows(path):
    with open(path, newline="") as handle:
        return list(csv.DictReader(handle))


def callee_name(va):
    try:
        with open(os.path.join(REPO, "symbols", "xbox_functions.csv"), newline="") as handle:
            for row in csv.reader(handle):
                if row and row[0].strip().lower() == "0x%08x" % va:
                    return row[1]
    except OSError:
        pass
    return "0x%06x" % va


def doc_block(rows):
    arms = 0
    calls = 0
    literals = 0
    for row in rows:
        arms += len([a for a in row["arm"].split(";") if a])
        calls += len([c for c in row["calls"].split(";") if c])
        literals += len([l for l in row["literals"].split(";") if l])
    lines = [DOC_MARK_A,
             "**`UObject::EndLoad` is %d instructions in %d basic blocks, %d calls and %d literals: %d named "
             "arms, one batch counter, one pending list, one preload walk, one post-load dispatch and the "
             "export-map tail.**"
             % (sum(int(r["insns"]) for r in rows), len(rows), calls, literals, arms), "",
             "| arm | site | what the instruction is |",
             "|---|---:|---|"]
    by_site = {}
    for row in rows:
        for entry in row["arm"].split(";"):
            if entry:
                name, site = entry.split(":", 1)
                by_site[site] = name
    evidence = {site: (kind, expect, note) for site, _name, kind, expect, note in ARMS}
    for site in sorted(by_site, key=lambda s: int(s, 16)):
        name = by_site[site]
        kind, expect, note = evidence[int(site, 16)]
        if note:
            what = note
        elif kind == "literal":
            what = "pushes `%s`" % LITERALS[expect].replace("|", "\\|")
        elif kind == "call":
            what = "calls `%s`" % callee_name(expect)
        else:
            what = "reads `%s`" % expect.replace("|", "\\|")
        lines.append("| `%s` | `%s` | %s |" % (name, site, what))
    lines.append("")
    lines.append("The globals it touches, in the order it first touches them:")
    lines.append("")
    lines.append("| global | what the code does with it |")
    lines.append("|---|---|")
    for address, name, what in GLOBALS:
        lines.append("| `%s` %s | %s |" % (address, name, what))
    lines.append(DOC_MARK_B)
    return "\n".join(lines)


def replace_block(path, block):
    text = open(path).read()
    if DOC_MARK_A not in text or DOC_MARK_B not in text:
        raise SystemExit("%s has no %s block" % (path, DOC_MARK_A))
    head, rest = text.split(DOC_MARK_A, 1)
    _old, tail = rest.split(DOC_MARK_B, 1)
    open(path, "w").write(head + block + tail)


def check_shape(rows):
    problems = []
    if not rows:
        problems.append("the block artifact is empty")
    previous = -1
    for row in rows:
        try:
            start, end = int(row["start"], 16), int(row["end"], 16)
            insns = int(row["insns"])
        except (KeyError, ValueError):
            problems.append("%r: block bounds or count is not a number" % row.get("block"))
            continue
        if not BODY_VA <= start <= end < BODY_VA + BODY_SIZE:
            problems.append("%s: outside the body's span" % row["block"])
        if start <= previous:
            problems.append("%s: blocks are not in address order" % row["block"])
        if insns < 1:
            problems.append("%s: no instructions" % row["block"])
        previous = start
    seen = set()
    for row in rows:
        for entry in row["arm"].split(";"):
            if entry:
                seen.add(entry.split(":", 1)[0])
    missing = [name for _site, name, _kind, _expect, _note in ARMS if name not in seen]
    if missing:
        problems.append("the artifact is missing arm(s): %s" % ", ".join(missing))
    return problems


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xbe", help="default.xbe to read")
    ap.add_argument("-o", "--out", default="inventory", help="artifact directory")
    ap.add_argument("--write-doc", metavar="PAGE", help="replace the generated block in this page")
    ap.add_argument("--check-doc", metavar="PAGE", help="fail if this page's block is stale")
    ap.add_argument("--check", action="store_true", help="validate the artifact; no dump, no writes")
    ap.add_argument("--report", action="store_true", help="print the block census")
    args = ap.parse_args()

    if args.check:
        rows = read_rows(os.path.join(args.out, ARTIFACT))
        problems = check_shape(rows)
        for problem in problems:
            print("FAIL loadgame-endload: %s" % problem)
        if problems:
            return 1
        print("ok loadgame-endload: %d block(s), %d arm(s)"
              % (len(rows), len({e.split(":")[0] for r in rows for e in r["arm"].split(";") if e})))
        return 0

    if args.check_doc:
        rows = read_rows(os.path.join(args.out, ARTIFACT))
        page = open(args.check_doc).read()
        if doc_block(rows) not in page:
            print("FAIL loadgame-endload: %s's generated block is stale" % args.check_doc)
            return 1
        print("ok loadgame-endload: %s's block matches %d row(s)" % (args.check_doc, len(rows)))
        return 0

    if args.write_doc and not args.xbe:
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
            print("%-10s %3s %-8s %-10s %-30s %s"
                  % (row["block"], row["insns"], row["terminator"], row["target"],
                     row["arm"] or "-", row["literals"] or row["calls"]))
    if args.out:
        path = write_rows(rows, args.out, ARTIFACT, FIELDS)
        print("wrote %s (%d row(s))" % (path, len(rows)))
    if args.write_doc:
        replace_block(args.write_doc, doc_block(rows))
        print("wrote the generated block in %s" % args.write_doc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
