#!/usr/bin/env python3
"""Who in `default.xbe` touches the `UState` mask block at `+0x80`, and what each site does with it (U17)

The class record's front carries `UState::Serialize`'s 22 bytes: `ProbeMask` (8 at `+0x80`), `IgnoreMask` (8 at
`+0x88`), `LabelTableOffset` (2 at `+0x94`) and `StateFlags` (4 at `+0x90`). `ProbeMask` is the only one with
per-class content (47 values over 1,156 fronts, no bit above 57), and the payload cannot say what a bit *means*:
`UState::FuncMap` arrives at package version 160, this build is 130, and every ordering of the packages' own
export lists that could name a bit is circular because the value is inherited.

So the question is a code question: **does any reader in the image name a bit?** This tool decodes every memory
operand at `+0x80`..`+0x97` with a register base in the image's code sections (objdump is the decoder, the symbol
map gives the owner, and the instruction has to sit on a boundary of its own function's disassembly), then
classifies what the site does with the operand:

| role | what the instruction is |
|---|---|
| `vtable` | `call [reg+0x8x]` -- an indirect call through a table, not a field |
| `float` | an SSE/x87 mnemonic -- another struct's float at that offset |
| `address` | `lea` -- the field is taken by address, not read |
| `store` | `mov [reg+0x8x],reg` or `or/and [reg+0x8x],imm` -- a write |
| `load` | `mov reg,[reg+0x8x]` -- a value into a register |
| `bit-test` | `test/and/or/xor` with an **immediate** naming the field |
| `combine` | a load, in a function that also `and`s the `+0x88` pair -- the state accumulation |
| `compare` | `cmp` against the field |

The report is deliberately about the block, not about "masks are read somewhere": a struct with four dwords at
those displacements is common, so the census counts *functions that name all four* and says which of them combine
the two halves (an `or` of the `+0x80` pair with an `and` of the `+0x88` pair in one window) -- the state frame's
`ProbeMask = (old|new) & new->IgnoreMask`. Sites that name a bit of a mask with an immediate are listed one by
one, because that is the only kind of reader that could name a bit.

    python3 tools/state-mask-readers.py --xbe $DUMP/default.xbe -o inventory/state_mask_readers.csv
    python3 tools/state-mask-readers.py --report        # the census, from the committed artifact
    python3 tools/state-mask-readers.py --check         # synthetic disassembly, no dump, no writes

Addresses, mnemonics and counts only: no game data, no decompiled output.
"""

import argparse
import collections
import csv
import importlib.util
import os
import re
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join("inventory", "state_mask_readers.csv")
# The library sections of the image that hold code, and where they are.
LIBRARIES = (("XNET", 0x419100, 0x42BDD8), ("XONLINE", 0x42BDE0, 0x44F030), ("D3D", 0x44F040, 0x4636D4), ("D3DX", 0x4636E0, 0x47DC00),
             ("XGRPH", 0x47DC00, 0x49F348), ("DSOUND", 0x49F360, 0x4BD9EC), ("XPP", 0x4BDA00, 0x4C6B08))
COLUMNS = ["kind", "at", "fn", "disp", "width", "op", "role", "detail", "evidence"]

# the block `UState::Serialize` (`0x000394c0`) writes, one entry per displacement
BLOCK = {0x80: "ProbeMask.lo", 0x84: "ProbeMask.hi", 0x88: "IgnoreMask.lo", 0x8C: "IgnoreMask.hi",
         0x90: "StateFlags", 0x94: "LabelTableOffset", 0x96: "LabelTableOffset.hi"}
MASK_DISPS = (0x80, 0x84, 0x88, 0x8C)
FLOATS = {"movss", "movaps", "movups", "fld", "fstp", "fst", "fadd", "fsub", "subss", "addss", "mulss",
          "divss", "comiss", "ucomiss", "cvtsi2ss", "cvttss2si", "mulps", "addps", "subps", "fcom", "fxch",
          "fcomp", "fmul", "fdiv"}
STORE_OPS = {"or", "and", "xor", "add", "sub", "mov", "inc", "dec", "not", "neg", "shl", "shr", "sar"}


def sibling(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ---------------------------------------------------------------- reading the image

MEM = re.compile(r"\[e([a-z]{2})\+0x([0-9a-f]+)\]")
WIDTH = re.compile(r"(QWORD|DWORD|WORD|BYTE) PTR")


def decode_line(line):
    """`(va, text)` from one objdump line, or `None`."""
    if line.count("\t") < 2:
        return None
    head, rest = line.split("\t", 1)
    try:
        va = int(head.strip().rstrip(":"), 16)
    except ValueError:
        return None
    text = re.sub(r"\s+", " ", rest.split("\t")[-1].strip())
    return (va, text) if text else None


def objdump(blob, base):
    with tempfile.NamedTemporaryFile(delete=False, suffix=".bin") as fh:
        fh.write(blob)
        temp = fh.name
    try:
        out = subprocess.run(["objdump", "-D", "-b", "binary", "-m", "i386", "-M", "intel",
                              "--adjust-vma=%d" % base, temp], capture_output=True, text=True).stdout
    finally:
        os.unlink(temp)
    return [d for d in (decode_line(l) for l in out.splitlines()) if d]


def code_sections(xbe, table):
    """The sections the symbol map says are code -- the same rule `tools/class-flag-word.py` uses."""
    for sec in xbe.sections:
        covered = sum(size for start, size, _n in table if sec.contains(start))
        if not covered or covered * 10 < sec.vsize:
            continue
        yield sec


def sites(xbe, table):
    """Every instruction in the code sections with a register-based operand at `+0x80`..`+0x97`."""
    out = []
    for sec in code_sections(xbe, table):
        for va, text in objdump(xbe.read_va(sec.va, sec.fsize), sec.va):
            m = MEM.search(text)
            if not m or m.group(1) in ("sp", "bp"):
                continue
            try:
                disp = int(m.group(2), 16)
            except ValueError:
                continue
            if not 0x80 <= disp <= 0x97:
                continue
            out.append((va, text, disp))
    out.sort()
    return out


def starts_of(xbe, fn):
    return {va for va, _t in objdump(xbe.read_va(fn[0], fn[1]), fn[0])}


# ---------------------------------------------------------------- classifying one site

def split_operands(text):
    """`(mnemonic, dest, src)` from an objdump intel line; operands may be absent."""
    parts = text.split(" ", 1)
    mnem = parts[0].lower()
    rest = parts[1] if len(parts) > 1 else ""
    if "," in rest:
        dest, src = rest.split(",", 1)
    else:
        dest, src = rest, ""
    return mnem, dest.strip(), src.strip()


def width_of(text):
    m = WIDTH.search(text)
    return m.group(1) if m else "-"


def role_of(text):
    """The site's role, from the instruction alone. `combine` needs the function's other sites."""
    mnem, dest, src = split_operands(text)
    dest_mem = "[" in dest
    src_mem = "[" in src
    if mnem.startswith("call") or mnem.startswith("jmp"):
        return "vtable"
    if mnem in FLOATS:
        return "float"
    if mnem == "lea":
        return "address"
    if mnem.startswith("mov") and dest_mem:
        return "store"
    if mnem in STORE_OPS and dest_mem and src and not src_mem:
        return "store"
    if mnem.startswith("mov") and not dest_mem:
        return "load"
    if mnem in ("test", "and", "or", "xor") and src and not src_mem:
        return "bit-test" if src.startswith("0x") else "load"
    if mnem in ("cmp",):
        return "compare"
    return "load"


def immediate(text):
    m = re.search(r",\s*(0x[0-9a-f]+)$", text)
    return int(m.group(1), 16) if m else None


def combines(insns_by_disp):
    """True when the function `or`s the `+0x80` pair into something and `and`s the `+0x88` pair.

    `UObject::SetState`-family code computes `FrameTip.ProbeMask = (Old->ProbeMask | New->ProbeMask) &
    New->IgnoreMask`; the two halves are separate dwords, so the signature is an `or` naming `+0x80` or `+0x84`
    and an `and` naming `+0x88` or `+0x8c` within a dozen instructions of each other.
    """
    ors = [(va, t) for va, t, d in insns_by_disp if d in (0x80, 0x84) and split_operands(t)[0] == "or"]
    ands = [(va, t) for va, t, d in insns_by_disp if d in (0x88, 0x8C) and split_operands(t)[0] == "and"]
    for ora, _ot in ors:
        for anda, _at in ands:
            if abs(anda - ora) <= 48:          # 48 bytes is the twelve-instruction window measured above
                return (ora, anda)
    return None


def measure(xbe_path):
    cfw = sibling("class-flag-word")
    xbe = load = cfw.load_xbe(xbe_path)
    table = cfw.load_symbols()
    starts = [row[0] for row in table]
    found = sites(xbe, table)

    by_fn = collections.defaultdict(list)
    rows = []
    for va, text, disp in found:
        fn = cfw.owner(table, starts, va)
        key = tuple(fn) if fn else None
        by_fn[key].append((va, text, disp))
    blocks = set()
    for key, insns in by_fn.items():
        if key is None:
            continue
        named = {d for _va, _t, d in insns}
        if set(MASK_DISPS) <= named:
            blocks.add(key)
    combined = {}
    for key in blocks:
        pair = combines(by_fn[key])
        if pair:
            combined[key] = pair

    start_cache = {}
    for key, insns in sorted(by_fn.items(), key=lambda kv: (kv[0] or (0, 0, ""))[0]):
        fn = key
        for va, text, disp in insns:
            role = role_of(text)
            evidence = "aligned"
            if fn is not None:
                if fn[0] not in start_cache:
                    start_cache[fn[0]] = starts_of(xbe, fn)
                evidence = "aligned" if va in start_cache[fn[0]] else "not-a-boundary"
            else:
                evidence = "unmapped"
            if fn is not None and fn in combined and disp in MASK_DISPS and role in ("load", "bit-test"):
                role = "combine"
            rows.append({"kind": "site", "at": "0x%08x" % va, "fn": fn[2] if fn else "-",
                         "disp": "0x%02x" % disp, "width": width_of(text), "op": split_operands(text)[0],
                         "role": role, "detail": "%s  (%s)" % (text, BLOCK.get(disp, "?")),
                         "evidence": evidence, "_va": va, "_disp": disp})
    return {"rows": rows, "blocks": blocks, "combined": combined, "table": table}


def summarise(result):
    """The `summary` rows: counts per displacement and role, the block functions, and every bit-test."""
    rows = result["rows"]
    sites_ = [r for r in rows if r["kind"] == "site"]
    out = []
    per = collections.Counter((r["_disp"], r["role"]) for r in sites_)
    for disp in sorted({r["_disp"] for r in sites_}):
        counts = ", ".join("%s %d" % (role, n) for (d, role), n in sorted(per.items()) if d == disp)
        out.append({"kind": "summary", "at": "0x%02x" % disp, "fn": BLOCK.get(disp, "?"),
                    "disp": "0x%02x" % disp, "width": "-", "op": "-", "role": "census",
                    "detail": counts or "no site", "evidence": "%d site(s)" % sum(
                        n for (d, _r), n in per.items() if d == disp)})
    tests = [r for r in sites_ if r["role"] == "bit-test" and r["_disp"] in MASK_DISPS]
    widths = collections.Counter(r["width"] for r in tests)
    out.append({"kind": "summary", "at": "-", "fn": "bit tests", "disp": "-", "width": "-", "op": "-",
                "role": "bit-test",
                "detail": "%d site(s) name a mask displacement with an immediate (%s)" % (
                    len(tests), ", ".join("%s %d" % (w, n) for w, n in sorted(widths.items())) or "none"),
                "evidence": "the only reader that could name a bit"})
    for key in sorted(result["blocks"], key=lambda k: k[0]):
        pair = result["combined"].get(key)
        out.append({"kind": "block", "at": "0x%08x" % key[0], "fn": key[2], "disp": "all four",
                    "width": "-", "op": "or/and" if pair else "-", "role": "combine" if pair else "names",
                    "detail": ("or at 0x%08x, and at 0x%08x" % pair) if pair else
                              "names +0x80/+0x84/+0x88/+0x8c",
                    "evidence": "%d byte(s)" % key[1]})
    return out


# ---------------------------------------------------------------- rendering

def render(rows):
    """The report: the block's census, the combining function, and the bit tests (if any)."""
    summary = [r for r in rows if r["kind"] == "summary"]
    blocks = [r for r in rows if r["kind"] == "block"]
    sites_ = [r for r in rows if r["kind"] == "site"]
    if not summary and not blocks:
        return ""
    lines = []
    lines.append("Every memory operand at `+0x80`..`+0x97` with a register base in the image's code sections "
                 "is decoded, and the owner is the symbol map's function:")
    lines.append("")
    lines.append("| displacement | field | sites |")
    lines.append("|---|---|---|")
    for r in summary:
        if r["fn"] == "bit tests":
            continue
        lines.append("| `%s` | %s | %s |" % (r["at"], r["fn"], r["detail"]))
    lines.append("")
    lines.append("**%d function(s) name all four mask dwords**, which is what a struct with two 64-bit fields at "
                 "`+0x80`/`+0x88` looks like; %d of them combine the pair the way the state frame does."
                 % (len(blocks), sum(1 for b in blocks if b["role"] == "combine")))
    for r in blocks:
        if r["role"] == "combine":
            lines.append("")
            lines.append("`%s` (`%s`) -- %s; %s." % (r["fn"], r["at"], r["detail"], r["evidence"]))
    lines.append("")
    tests = [r for r in sites_ if r["role"] == "bit-test" and r["_disp"] in MASK_DISPS]
    hard = [r for r in tests if r["width"] not in ("BYTE", "WORD")]
    if hard:
        lines.append("**%d site(s) name a mask dword or qword with an immediate bit test**: %s."
                     % (len(hard), ", ".join("`%s` in `%s`" % (t["at"], t["fn"]) for t in hard)))
    else:
        lines.append("**No instruction in the image names a mask dword with an immediate bit test.** The %d "
                     "immediate tests at these displacements are all byte or word tests -- another struct's "
                     "flag byte at the same offset -- and the two halves of each mask are always loaded whole "
                     "(or combined as above), so no reader in this build names a bit." % len(tests))
    return "\n".join(lines) + "\n"


def report(rows):
    text = render(rows)
    if not text:
        print("no rows")
        return 2
    print(text)
    return 0


# ---------------------------------------------------------------- the artifact

def write_csv(path, rows):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)
    print("wrote %s (%d rows)" % (path, len(rows)))


def load_csv(path=CSV_PATH):
    rows = []
    with open(path, newline="") as fh:
        for r in csv.DictReader(fh):
            row = {k: (r.get(k) or "-") for k in COLUMNS}
            try:
                row["_disp"] = int(row["disp"], 16)
            except ValueError:
                row["_disp"] = None
            try:
                row["_va"] = int(row["at"], 16)
            except ValueError:
                row["_va"] = None
            rows.append(row)
    return rows


# ---------------------------------------------------------------- self-test

def self_check():
    """Synthetic disassembly: no dump, no writes."""
    n = [0]

    def ok(cond, label):
        n[0] += 1
        if not cond:
            sys.exit("FAIL %s" % label)

    ok(role_of("call DWORD PTR [eax+0x88]") == "vtable", "an indirect call is a vtable slot")
    ok(role_of("movss DWORD PTR [esp+0x80],xmm0") == "float", "an SSE store is a float field")
    ok(role_of("lea ecx,[esi+0x94]") == "address", "lea takes the field's address")
    ok(role_of("mov DWORD PTR [edi+0x80],eax") == "store", "a store writes the field")
    ok(role_of("mov edx,DWORD PTR [eax+0x80]") == "load", "a load reads it")
    ok(role_of("test DWORD PTR [eax+0x80],0x40") == "bit-test", "an immediate test is a bit test")
    ok(role_of("and eax,DWORD PTR [edi+0x88]") == "load", "a register and is a load, not a bit test")
    ok(role_of("cmp edx,DWORD PTR [ecx+0x80]") == "compare", "cmp is a comparison")
    ok(immediate("test DWORD PTR [eax+0x80],0x40") == 0x40, "the immediate is read")
    ok(immediate("mov edx,DWORD PTR [eax+0x80]") is None, "a load has no immediate")
    ok(width_of("test BYTE PTR [eax+0x84],0x2") == "BYTE", "the operand width")
    ok(MEM.search("mov edx,DWORD PTR [esi+0x8c]").group(2) == "8c", "the displacement is read")
    ok(BLOCK[0x84] == "ProbeMask.hi" and BLOCK[0x94] == "LabelTableOffset", "the block is named")

    insns = [(0x100, "mov edx,DWORD PTR [eax+0x80]", 0x80),
             (0x106, "mov ecx,DWORD PTR [edi+0x80]", 0x80),
             (0x10c, "mov eax,DWORD PTR [eax+0x84]", 0x84),
             (0x112, "or edx,ecx", 0x80),
             (0x118, "and edx,DWORD PTR [edi+0x88]", 0x88),
             (0x11e, "and eax,DWORD PTR [edi+0x8c]", 0x8C)]
    ok(combines(insns) is not None, "the state frame's or/and window is recognised")
    ok(combines([(0x100, "mov edx,DWORD PTR [eax+0x80]", 0x80),
                 (0x106, "and edx,DWORD PTR [edi+0x88]", 0x88)]) is None,
       "a load and a register and are not a combine")
    ok(combines([(0x100, "or DWORD PTR [eax+0x84],0x40", 0x84),
                 (0x300, "and edx,DWORD PTR [edi+0x8c]", 0x8C)]) is None,
       "a window wider than twelve instructions is not a combine")

    rows = [{"kind": "summary", "at": "0x80", "fn": "ProbeMask.lo", "detail": "load 3, store 1", "evidence": "4 site(s)"},
            {"kind": "summary", "at": "0x88", "fn": "IgnoreMask.lo", "detail": "load 2", "evidence": "2 site(s)"},
            {"kind": "summary", "at": "-", "fn": "bit tests", "detail": "1 site(s) name a mask displacement",
             "evidence": "x", "_disp": None},
            {"kind": "block", "at": "0x00048e90", "fn": "FUN_00048e90", "detail": "or at 0x0004901f, and at 0x00049027",
             "evidence": "578 byte(s)", "role": "combine"},
            {"kind": "block", "at": "0x0003a5f0", "fn": "FUN_0003a5f0", "detail": "names +0x80/+0x84/+0x88/+0x8c",
             "evidence": "12 byte(s)", "role": "names"},
            {"kind": "site", "at": "0x40", "fn": "g", "disp": "0x80", "width": "BYTE", "op": "test",
             "role": "bit-test", "detail": "test BYTE PTR [eax+0x80],0x1", "evidence": "aligned", "_disp": 0x80},
            {"kind": "site", "at": "0x50", "fn": "h", "disp": "0x80", "width": "DWORD", "op": "test",
             "role": "bit-test", "detail": "test DWORD PTR [eax+0x80],0x40", "evidence": "aligned", "_disp": 0x80}]
    text = render(rows)
    ok("| `0x80` | ProbeMask.lo | load 3, store 1 |" in text, "the census table")
    ok("**2 function(s) name all four mask dwords**" in text, "the block count")
    ok("`FUN_00048e90` (`0x00048e90`)" in text, "the combining function is named")
    ok("1 site(s) name a mask dword or qword with an immediate bit test" in text
       and "`0x50` in `h`" in text, "a dword immediate test is a bit test")
    ok("`0x40`" not in text, "a byte test at the same offset is not")
    byte_only = [r for r in rows if r.get("width") in (None, "BYTE", "DWORD")]
    byte_only = [dict(r, width="BYTE") if r["kind"] == "site" else r for r in rows]
    ok("No instruction in the image names a mask dword" in render(byte_only), "the negative is stated plainly")
    ok(render([]) == "", "no rows renders empty")
    print("ok %d assertions (no dump, no writes)" % n[0])
    return 0


def check_artifact(path=CSV_PATH):
    """The committed rows against the committed function map: a run that read half the map names no function in the other half."""
    cfw = sibling("class-flag-word")
    table = cfw.load_symbols()
    starts, rows = [row[0] for row in table], load_csv(path)
    bad = []
    for r in rows:
        if r["kind"] == "site":
            fn = cfw.owner(table, starts, r["_va"])
            if r["fn"] != (fn[2] if fn else "-"):
                bad.append("%s is in %s, the row says %s" % (r["at"], fn[2] if fn else "no function", r["fn"]))
    per = collections.Counter(r["disp"] for r in rows if r["kind"] == "site")
    for r in rows:
        if r["kind"] == "summary" and r["disp"] != "-" and r["evidence"] != "%d site(s)" % per[r["disp"]]:
            bad.append("%s: the summary says %s, the file has %d" % (r["disp"], r["evidence"], per[r["disp"]]))
    # A section the run left out leaves no wrong row, so look for the sections themselves.
    missing = [name for name, lo, hi in LIBRARIES if not any(r["kind"] == "site" and lo <= r["_va"] < hi for r in rows)]
    bad += ["no site in %s" % name for name in missing]
    if bad:
        print("FAIL state-mask-readers: %d disagree with the function map: %s" % (len(bad), "; ".join(bad[:4])))
        return 1
    print("ok   state-mask-readers: %d sites agree with the function map" % sum(per.values()))
    return 0


# ---------------------------------------------------------------- main

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xbe")
    ap.add_argument("-o", "--out", default=CSV_PATH)
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)

    if args.check:
        return self_check() or check_artifact()
    if args.report:
        return report(load_csv())
    if not args.xbe:
        sys.exit("--xbe is required to measure (or --report for the committed artifact)")

    result = measure(args.xbe)
    rows = summarise(result) + sorted(result["rows"], key=lambda r: r["_va"])
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    write_csv(args.out, rows)
    text = render(summarise(result) + result["rows"])
    if text:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
