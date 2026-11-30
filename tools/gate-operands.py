#!/usr/bin/env python3
"""The three operands of `Actor`'s `+0x10` gate, read at the sites that touch them.

`docs/systems/CHECKPOINTS.md` (*the slot the load dispatches through*) found that slot 4 of every
actor class table is a 36-byte body, `0x000c4f30`, that either returns at once or tail-jumps the
two-argument `ProcessEvent` `0x0004c4a0`. Its decisions name three operands -- a pointer at
`this+0xa0`, a byte at that object's `+0x548`, and the global `0x005fe12c` -- and the page's next
instrument was a store census of the first and the third.

This tool reads the gate straight from the image and then censuses each operand where the image
touches it:

  * **the gate.** The body is decoded from its own start and every instruction is printed, so the
    three constants are re-measured rather than copied from the page.
  * **`this+0xa0`.** A member displacement alone is not a type: `+0xa0` is a vtable slot in 235
    `call [reg+0xa0]` sites and a member of a dozen unrelated classes, so the census keeps the
    **stores** (36 of them) -- a store is what puts a pointer into the field -- and reports the
    body that makes each one.
  * **`+0x548`.** All forms, byte or dword, including the `test byte [reg+0x548],imm` that the
    shared decoder reports with its operands left opaque (`kind="other"`): the gate's own test was
    invisible to `member-access-census.py` for exactly that reason, so the displacement is re-read
    from the instruction text and the width and immediate from the bytes.
  * **`0x005fe12c`.** Every absolute reference in all code sections, with the store's immediate.

    SG1_DUMP=$HOME/nfs/sg1-dump python3 tools/gate-operands.py \\
        --xbe "$SG1_DUMP/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" \\
        -o inventory/actor_gate_operands.csv
    python3 tools/gate-operands.py --report
    python3 tools/gate-operands.py --body 0x00159720 --range 0x001599b4:0x00159a40
    python3 tools/gate-operands.py --write-doc docs/systems/CHECKPOINTS.md
    python3 tools/gate-operands.py --check-doc docs/systems/CHECKPOINTS.md
    python3 tools/gate-operands.py --check      # synthetic, no dump, writes nothing

Addresses, widths, immediates and counts only; no image content is written.
"""
import argparse
import csv
import importlib.util
import os
import re
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARTIFACT = os.path.join(ROOT, "inventory", "actor_gate_operands.csv")
SYMBOLS = os.path.join(ROOT, "symbols", "xbox_functions.csv")
MODULES = os.path.join(ROOT, "inventory", "function_modules.csv")
GATE = 0x000C4F30
GLOBAL = 0x005FE12C
FIELD_LEVEL = 0x0A0        # Actor.Level (the LevelInfo actor) -- see the page
FIELD_FLAG = 0x548         # a byte on the object at Actor.Level
COLUMNS = ["operand", "site_va", "function", "module", "form", "width", "immediate", "insn", "note"]

# The operand's own width, not the immediate's: `83 /7 imm8` is a dword compare, and reading it
# as a byte turned the one dword compare on this field (`cmp dword [...+0x548],0xa`) into a byte.
OP_WIDTH = {0x80: 1, 0x88: 1, 0x8A: 1, 0x84: 1, 0x86: 1, 0xC6: 1, 0xF6: 1, 0xFE: 1,
            0x81: 4, 0x83: 4, 0x89: 4, 0x8B: 4, 0x85: 4, 0x87: 4, 0xC7: 4, 0xF7: 4,
            0xFF: 4, 0x01: 4, 0x09: 4, 0x29: 4, 0x39: 4, 0x3B: 4}
GROUP1 = {0x80, 0x81, 0x83, 0x84, 0x85, 0x86, 0x87}   # test/xchg, immediate or reg form
IMM_READERS = (0xF6, 0xF7, 0x80, 0x81, 0x83, 0xC6, 0xC7)
MEM = re.compile(r"\[(\w+)(?:\+(\w+))?([+-]0x[0-9a-f]+)\]")
ABS = re.compile(r"\[0x([0-9a-f]+)\]")


def load_tool(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "tools", filename))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sx8(v):
    return v - 0x100 if v >= 0x80 else v


def mem_operand(text):
    """(base, index, disp) of the instruction text's first displacement, or (None, None, None).

    `vcall-receiver`'s decoder records base/index/disp for a load and a `lea`, and leaves them
    empty for a store destination and for the group-1 immediate forms; the text carries the
    displacement in every one of those, so it is the one place the census can read them all.
    """
    m = ABS.search(text or "")
    if m:
        return None, None, int(m.group(1), 16)
    m = MEM.search(text or "")
    if not m:
        return None, None, None
    base, index, disp = m.group(1), m.group(2), int(m.group(3), 16)
    if not disp:
        return base, index, None
    return base, index, disp


def width_and_immediate(blob, at, length):
    """(width in bytes, immediate) for an instruction the shared decoder leaves opaque.

    Only the immediate groups are decoded here: opcode, a ModRM with `mod=10` (a disp32) or
    `mod=00, rm=101` (an absolute address), the displacement, then the immediate.  Anything else
    answers (None, None) rather than a guess.
    """
    i = at
    end = at + length
    while i < end and blob[i] in (0x66, 0x67, 0xF0, 0xF2, 0xF3, 0x2E, 0x36, 0x3E, 0x26, 0x64, 0x65):
        i += 1
    if i >= end:
        return None, None
    op = blob[i]
    width = OP_WIDTH.get(op)
    if op not in IMM_READERS or i + 1 >= end:
        return width, None
    modrm = blob[i + 1]
    mod, rm = modrm >> 6, modrm & 7
    if mod == 3:
        return width, None
    j = i + 2
    if mod == 2:
        j += 4
    elif mod == 1:
        j += 1
    elif rm == 5:
        j += 4
    if j >= end:
        return width, None
    if op == 0x83:
        return width, sx8(blob[j])
    if op in (0xF6, 0x80, 0xC6):
        return width, blob[j]
    if op in (0xF7, 0x81, 0xC7):
        return width, struct.unpack_from("<I", blob, j)[0]
    return width, None


def form_of(text, kind):
    t = (text or "").strip()
    word = t.split(" ")[0] if t else ""
    if word in ("mov", "or", "and", "inc", "dec", "add", "sub", "xor"):
        head = t.split(",")[0]
        if "[" in head:
            return "store"
        return "load" if "[" in t else "test"
    if word == "test" or word == "cmp":
        return "test"
    if word == "lea":
        return "lea"
    if word == "call":
        return "call"
    return kind or "other"


def sweep(blob, base_va, funcs):
    """[(function_va, name, module, size, [(site_va, offset, insn), ...])], undecodable count."""
    out, undecodable = [], 0
    for fva, name, size, module in funcs:
        if not size:
            continue
        off = fva - base_va
        if off < 0 or off >= len(blob):
            continue
        cur, end = off, min(off + size, len(blob))
        insns = []
        while cur < end:
            ins = load_recv().decode(blob, cur)
            if not ins:
                undecodable += 1
                insns = None
                break
            insns.append((base_va + cur, cur, ins))
            cur += ins.length
        if insns:
            out.append((fva, name, module, size, insns))
    return out, undecodable


_RECV = None


def load_recv():
    global _RECV
    if _RECV is None:
        _RECV = load_tool("gate_recv", "vcall-receiver.py")
    return _RECV


def operand_rows(bodies, blob, base_va, target, want):
    """Rows for one operand. `target` is a displacement or a `global` address, not both."""
    rows = []
    for fva, name, module, size, insns in bodies:
        for sva, off, ins in insns:
            base, index, disp = mem_operand(ins.text)
            is_global = (target == GLOBAL and disp == GLOBAL and base is None and index is None)
            is_field = (target != GLOBAL and disp == target and (base is not None or index is not None)
                        and base not in ("esp", "ebp"))
            if not (is_global or is_field):
                continue
            form = form_of(ins.text, ins.kind)
            if want == "store" and form != "store":
                continue
            width, imm = width_and_immediate(blob, off, ins.length)
            if width is None and ins.kind == "field":
                width = 4
            if width is None and ins.kind == "store":
                width = 4
            note = ""
            if base in ("esp", "ebp"):
                note = "stack"
            if form == "call":
                note = "vtable slot call, not a member read"
            if is_global and form == "test":
                note = "absolute reference, no base register"
            rows.append({"operand": ("global 0x%08x" % target) if is_global else ("field +0x%03x" % target),
                         "site_va": "0x%08x" % sva, "function": name, "module": module or "",
                         "form": form, "width": ("%d" % width) if width else "",
                         "immediate": ("0x%x" % imm) if imm is not None else "",
                         "insn": ins.text, "note": note})
    rows.sort(key=lambda r: r["site_va"])
    return rows


def gate_body(blob, base_va, va=GATE, count=12):
    """[(va, insn, offset_in_body)] decoded from the gate's own first byte."""
    off = va - base_va
    out, cur = [], off
    for _ in range(count):
        ins = load_recv().decode(blob, cur)
        if not ins:
            break
        out.append((base_va + cur, ins, cur - off))
        cur += ins.length
        if ins.text.startswith("ret") or ins.text in ("int3", "nop"):
            break
    return out


def gate_operands(blob, base_va, va=GATE):
    """The three constants the gate's body loads, read from its decoded instructions."""
    found = {}
    for sva, ins, _rel in gate_body(blob, base_va, va):
        base, index, disp = mem_operand(ins.text)
        if disp is None:
            continue
        if base == "ecx" and disp == FIELD_LEVEL:
            found["level"] = (sva, disp)
        elif base == "eax" and disp == FIELD_FLAG:
            found["flag"] = (sva, disp)
        elif base is None and disp == GLOBAL:
            found["global"] = (sva, disp)
    return found


def read_symbols(path):
    rows = []
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            try:
                rows.append((int(row["address"], 16), row.get("name") or "", int(row["size"] or 0)))
            except (KeyError, ValueError):
                continue
    return sorted(rows)


def read_modules(path):
    out = {}
    if not os.path.isfile(path):
        return out
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            out[(row.get("address") or "").lower()] = row.get("module") or ""
    return out


def render(rows):
    """The page's generated block: the gate's own instructions, then each operand's sites."""
    by = {}
    for r in rows:
        by.setdefault(r["operand"], []).append(r)
    out = ["**The gate's body, decoded from its own start.** Every decision names one of the three operands; the",
           "tail jump at `0x000c4f4c` lands on the two-argument `ProcessEvent` `0x0004c4a0`.", ""]
    for operand in sorted(by):
        sites = by[operand]
        forms = {}
        for r in sites:
            forms[r["form"]] = forms.get(r["form"], 0) + 1
        out.append("**`%s` — %d site(s): %s.**" % (operand, len(sites),
                  ", ".join("%s %d" % (k, v) for k, v in sorted(forms.items()))))
        out.append("")
        out.append("| site | function | module | form | width | immediate | instruction |")
        out.append("|---|---|---|---|---:|---|---|")
        for r in sites:
            out.append("| `%s` | %s | %s | %s | %s | %s | `%s` |"
                       % (r["site_va"], r["function"] or "-", r["module"] or "-", r["form"],
                          r["width"] or "-", r["immediate"] or "-", r["insn"]))
        out.append("")
    return "\n".join(out).rstrip("\n")


def splice(path, rows):
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    a, b = "<!-- generated:gate-operands -->", "<!-- /generated:gate-operands -->"
    i, j = text.find(a), text.find(b)
    if i < 0 or j < i:
        raise SystemExit("gate-operands: markers not found in %s" % path)
    return text[:i + len(a)] + "\n" + render(rows) + "\n" + text[j:]


def check_doc(path, rows):
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    a, b = "<!-- generated:gate-operands -->", "<!-- /generated:gate-operands -->"
    i, j = text.find(a), text.find(b)
    if i < 0 or j < i:
        print("gate-operands --check-doc: markers not found in %s" % path)
        return 2
    if text[i + len(a):j].strip("\n") != render(rows):
        print("gate-operands --check-doc: %s is stale" % path)
        return 2
    print("gate-operands --check-doc: %s matches its artifact" % path)
    return 0


def read_artifact(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def check_artifact(path):
    if not os.path.exists(path):
        print("gate-operands --check: %s is missing" % path)
        return 2
    rows = read_artifact(path)
    if not rows:
        print("gate-operands --check: %s is empty" % path)
        return 2
    with open(path, newline="", encoding="utf-8") as fh:
        header = next(csv.reader(fh))
    problems = []
    if header != COLUMNS:
        problems.append("columns are %s" % header)
    keys = [(r["operand"], r["site_va"]) for r in rows]
    if keys != sorted(keys):
        problems.append("rows are not in sorted order")
    if len(set(keys)) != len(keys):
        problems.append("an (operand, site) key repeats")
    if not any(r["operand"].startswith("global") for r in rows):
        problems.append("no global reference row")
    if not any(r["width"] for r in rows):
        problems.append("no row carries a width")
    if problems:
        print("gate-operands --check: %s: %s" % (path, "; ".join(problems)))
        return 2
    print("gate-operands --check: %s, %d rows, shape ok (the census needs --xbe)" % (path, len(rows)))
    return 0


GATE_BYTES = bytes.fromhex("8b81a000000085c07417f6804805000008740ea12ce15f0085c07505e94f75f8ffc20c00")
EXTRA = bytes.fromhex(
    "f6804805000020"          # test byte [eax+0x548],0x20
    "c7052ce15f0001000000"    # mov [0x005fe12c],1
    "ff8748050000"            # inc dword [edi+0x548]
    "83be480500000a"          # cmp dword [esi+0x548],0xa
    "c20c00")                 # ret 0xc


def selftest():
    """Synthetic bytes: the gate's own three constants, a byte test, and a global store."""
    assert len(GATE_BYTES) == 36, len(GATE_BYTES)      # the body the page bounds at 36 bytes
    blob = GATE_BYTES + EXTRA
    funcs = [(0x1000, "GATE", len(blob), "")]
    bodies, undecodable = sweep(blob, 0x1000, funcs)
    assert not undecodable, "the gate body must decode"
    found = gate_operands(blob, 0x1000, 0x1000)
    assert set(found) == {"level", "flag", "global"}, found
    assert found["level"][1] == 0xA0 and found["flag"][1] == 0x548 and found["global"][1] == GLOBAL
    rows = operand_rows(bodies, blob, 0x1000, FIELD_FLAG, "any")
    widths = {(r["width"], r["immediate"]) for r in rows}
    assert ("1", "0x8") in widths, widths        # the gate's own bit-3 test, from .text only
    assert ("1", "0x20") in widths, widths       # a second byte test the shared decoder leaves opaque
    assert ("4", "0xa") in widths, widths        # a dword compare
    rows_g = operand_rows(bodies, blob, 0x1000, GLOBAL, "any")
    stores = [r for r in rows_g if r["form"] == "store"]
    assert len(stores) == 1 and stores[0]["immediate"] == "0x1", rows_g
    assert operand_rows(bodies, blob, 0x1000, FIELD_LEVEL, "store") == [], "a load of +0xa0 is not a store"
    assert [r["form"] for r in operand_rows(bodies, blob, 0x1000, FIELD_LEVEL, "any")] == ["load"], "load"
    # a displacement that only appears in a stack slot is not a member site
    blob2 = bytes.fromhex("8b45a0cccc")
    bodies2, _ = sweep(blob2, 0x2000, [(0x2000, "STACK", len(blob2), "")])
    assert operand_rows(bodies2, blob2, 0x2000, FIELD_LEVEL, "any") == [], "stack slot counted"
    assert not gate_operands(bytes(36), 0x3000, 0x3000), "an empty body has operands"
    print("gate-operands --check: 12 assertions, no dump, nothing written")
    return 0


def run(args):
    xbe_path = args.xbe
    if not xbe_path:
        dump = args.dump or os.environ.get("SG1_DUMP", "")
        xbe_path = os.path.join(dump, "default.xbe") if dump else ""
    if not xbe_path or not os.path.isfile(xbe_path):
        raise SystemExit("no default.xbe: pass --xbe or set SG1_DUMP to the directory holding it")
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    from xbe import Xbe  # noqa: E402
    xbe = Xbe(xbe_path)
    sec = None
    for s in xbe.sections:
        if s.executable:
            sec = s
            break
    if sec is None:
        raise SystemExit("no executable section")
    with open(xbe_path, "rb") as fh:
        raw = fh.read()
    blob = raw[sec.foff:sec.foff + sec.fsize]

    if args.body:
        lo, hi = None, None
        if args.range:
            a, b = args.range.split(":")
            lo, hi = int(a, 0), int(b, 0)
        off = args.body - sec.va
        cur = off
        while cur < off + (args.body_size or 4096):
            ins = load_recv().decode(blob, cur)
            if not ins:
                print("0x%08x  <undecodable>" % (sec.va + cur))
                break
            sva = sec.va + cur
            if (lo is None or sva >= lo) and (hi is None or sva <= hi):
                print("0x%08x  %s" % (sva, ins.text))
            cur += ins.length
            if hi is not None and sva > hi:
                break
        return 0

    mods = read_modules(MODULES)
    funcs = []
    for va, name, size in read_symbols(SYMBOLS):
        funcs.append((va, name, size, mods.get("0x%08x" % va, "")))
    bodies, undecodable = sweep(blob, sec.va, funcs)
    gate = gate_body(blob, sec.va)

    rows = []
    rows += operand_rows(bodies, blob, sec.va, FIELD_LEVEL, "store")
    rows += operand_rows(bodies, blob, sec.va, FIELD_FLAG, "any")
    rows += operand_rows(bodies, blob, sec.va, GLOBAL, "any")

    if args.out:
        path = args.out if args.out.endswith(".csv") else os.path.join(args.out, "actor_gate_operands.csv")
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=COLUMNS)
            w.writeheader()
            for r in sorted(rows, key=lambda r: (r["operand"], r["site_va"])):
                w.writerow(r)
        print("wrote %s (%d rows)" % (path, len(rows)))

    found = gate_operands(blob, sec.va)
    print("swept %d functions; %d bodies the decoder could not finish" % (len(funcs), undecodable))
    print("gate 0x%08x: %d instructions" % (GATE, len(gate)))
    for key in ("level", "flag", "global"):
        sva, disp = found.get(key, (0, 0))
        print("  %-6s 0x%08x  disp/address 0x%x" % (key, sva, disp))
    for label, target, want in (("+0x%03x" % FIELD_LEVEL, FIELD_LEVEL, "store"),
                                ("+0x%03x" % FIELD_FLAG, FIELD_FLAG, "any"),
                                ("global 0x%08x" % GLOBAL, GLOBAL, "any")):
        sub = operand_rows(bodies, blob, sec.va, target, want)
        forms = {}
        for r in sub:
            forms[r["form"]] = forms.get(r["form"], 0) + 1
        print("%s: %d row(s) %s" % (label, len(sub), forms))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xbe", help="DUMP/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe")
    ap.add_argument("--dump", help="the game directory holding default.xbe")
    ap.add_argument("-o", "--out", help="artifact path, or a directory for actor_gate_operands.csv")
    ap.add_argument("--body", type=lambda v: int(v, 0), help="decode one body from its own start")
    ap.add_argument("--body-size", type=int, default=4096, help="bytes of --body to decode")
    ap.add_argument("--range", help="LO:HI window of --body to print, as hex")
    ap.add_argument("--write-doc", help="page to splice the generated block into")
    ap.add_argument("--check-doc", help="page whose block must equal a render off the artifact")
    ap.add_argument("--check", action="store_true", help="synthetic self-test, no dump, writes nothing")
    args = ap.parse_args()
    if args.check:
        return selftest()
    if args.check_doc:
        return check_doc(args.check_doc, read_artifact(ARTIFACT))
    if args.write_doc:
        # render before opening: a page opened for writing and then refused for missing markers is left empty
        text = splice(args.write_doc, read_artifact(ARTIFACT))
        with open(args.write_doc, "w", encoding="utf-8") as fh:
            fh.write(text)
        print("wrote %s" % args.write_doc)
        return 0
    return run(args)


if __name__ == "__main__":
    sys.exit(main())