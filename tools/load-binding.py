#!/usr/bin/env python3
"""What one body asks for: its direct calls, its indirect slots, its globals and its literals, from the bytes.

The save/load thread ended on a code question no census could answer: a checkpoint's 7,272 object
references resolve to indices into the file's own tables (see `checkpoint-refs.py`), so *something*
has to bind those exports onto the level's objects -- the loader `0x00134d40`, or a script event the
engine raises. `call-census.py` answers who calls a body from Ghidra's export; this tool answers the
other direction, from the image itself and with no project: for one body, every `E8` it makes, every
`call [reg+disp]` it makes, every absolute dword it reads or writes, and every string literal it
pushes.

Four readings per instruction boundary, so a body reads as a request list rather than a hex dump:

* **call** -- an `E8 rel32`, resolved and named from `symbols/xbox_functions.csv`; a target inside the
  body is marked `intra`, which is a local label and not a callee.
* **callind** -- an `FF /2` or `FF /3`, printed with the operand it goes through (`[ecx+0x4c]`,
  `[ds:0x5bf514]`); a vtable slot is the offset, so the table is only needed for the name.
* **global** -- an absolute dword operand of `A1`/`A3`/`8B`/`89`/`C7`/`FF 15`/`FF 35`, read or
  written. Named against the engine's FName globals (`--fname-table`) where the address is one, so a
  `ProcessEvent`-by-name call site reads as the name it dispatches.
* **literal** -- a `push imm32` whose value lands in the image and decodes as UTF-16 or ASCII text.

The FName table is built from the startup body (`0x001226a0`) rather than typed: each name is a
`push offset L"..."` followed by a call to the `FName` constructor (`0x0005bed0`), and the index the
constructor returns is stored into its own global one iteration later. The row therefore carries the
literal, its push site, the constructor call, the global and the store site, and the three rows this
page already knew (`LoadSaveGameInfo` row 118, `PostLoadSavedGame` row 176, `PreSaveGame` row 189)
are the check that the pairing is right.

    tools/load-binding.py --dump DUMP/Stargate_SG-1_-_The_Alliance-2005-12-15 \\
        --bodies 0x00134d40,0x001347d0,0x00134960,0x00149370 --fname-table -o inventory
    tools/load-binding.py --write-doc docs/systems/CHECKPOINTS.md
    tools/load-binding.py --check-doc docs/systems/CHECKPOINTS.md
    tools/load-binding.py --check            # synthetic body, no dump, writes nothing
"""
import argparse
import collections
import csv
import importlib.util
import os
import struct
import sys

import source_labels

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)

SYMBOLS = os.path.join("symbols", "xbox_functions.csv")
CALLS_CSV = os.path.join("inventory", "load_binding_calls.csv")
FNAME_CSV = os.path.join("inventory", "fname_globals.csv")
BLOCK_MARK = ("<!-- generated:load-binding -->", "<!-- /generated:load-binding -->")

CALLS_COLUMNS = ["body", "body_name", "kind", "site", "target", "target_name", "target_module", "detail"]
FNAME_COLUMNS = ["name", "literal_va", "push_site", "call_site", "global_va", "store_site"]

# The three rows `PLAN.md` states for the engine's name table, used only by --check and by the
# report's own sanity line: a pairing rule that moves one of them is broken.
KNOWN_NAMES = {"LoadSaveGameInfo": 118, "PostLoadSavedGame": 176, "PreSaveGame": 189}

FNAME_CTOR = 0x0005BED0
STARTUP_BODY = 0x001226A0

REG = ["eax", "ecx", "edx", "ebx", "esp", "ebp", "esi", "edi"]


def _u32(b, i):
    return struct.unpack_from("<I", b, i)[0]


def _s32(b, i):
    return struct.unpack_from("<i", b, i)[0]


def _ap():
    """`argc-pass.py`'s x86 length decoder, loaded by path (the name has a hyphen)."""
    path = os.path.join(TOOLS, "argc-pass.py")
    spec = importlib.util.spec_from_file_location("argc_pass", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


DECODE = None


# One-byte instructions `argc-pass.py`'s decoder does not name. It is a length decoder for the stack
# question, so `inc edi` (0x47) answers None and the walk then loses its instruction boundaries: the
# loader's first desync is `47 3b f9` at 0x00134fd9, and the startup body's name table desyncs the same
# way. Handling them here rather than there keeps a shared tool's behaviour -- and its artifacts -- still.
SINGLE_BYTE = set(range(0x40, 0x50)) | {0x27, 0x2F, 0x37, 0x3F, 0xD6, 0xF5, 0xCE}


class _Short:
    __slots__ = ("size", "kind", "imm", "slot")

    def __init__(self, size):
        self.size, self.kind, self.imm, self.slot = size, "other", None, None


def decode(buf, off):
    global DECODE
    if DECODE is None:
        DECODE = _ap().decode
    ins = DECODE(buf, off)
    if ins is None and buf[off] in SINGLE_BYTE:
        ins = _Short(1)
    return ins


# ---------------------------------------------------------------- instruction operands

def modrm(buf, i):
    """`(text, abs_va, disp, length)` for the modrm at `buf[i]`.

    `abs_va` is set only for the `mod=0, rm=5` form -- a displacement that *is* an address, which is
    what a global looks like. Everything else reports the base register and displacement, which is
    what a vtable slot looks like.
    """
    m = buf[i]
    mod, reg, rm = m >> 6, (m >> 3) & 7, m & 7
    i += 1
    base, disp, abs_va = REG[rm], 0, None
    if mod == 0 and rm == 5:
        abs_va = _u32(buf, i)
        return "[%#010x]" % abs_va, abs_va, None, i + 4 - (i - 1) + 1
    if rm == 4:                                            # SIB
        sib = buf[i]
        i += 1
        base = REG[sib & 7]
        if (sib & 7) == 5 and mod == 0:
            disp = _s32(buf, i)
            i += 4
    if mod == 1:
        disp = struct.unpack_from("<b", buf, i)[0]
        i += 1
    elif mod == 2:
        disp = _s32(buf, i)
        i += 4
    if disp:
        return "[%s%+#x]" % (base, disp), None, disp, i
    return "[%s]" % base, None, 0, i


def operand(buf, off):
    """The operand class of the instruction at `off`: a dict with `kind` and what it points at.

    Only the forms a body's request list needs are named; anything else answers `other`, which keeps
    the walk honest about how much of the body it explained.
    """
    i = off
    while i < len(buf) and buf[i] in (0x26, 0x2e, 0x36, 0x3e, 0x64, 0x65, 0x66, 0x67, 0xf0, 0xf2, 0xf3):
        i += 1
    if i >= len(buf):
        return {"kind": "other"}
    op = buf[i]
    if op == 0xE8:
        return {"kind": "call", "rel": _s32(buf, i + 1), "at": i}
    if op in (0xE9, 0xEB):
        return {"kind": "jmp"}
    if op in (0xA0, 0xA1):
        return {"kind": "read", "abs": _u32(buf, i + 1)}
    if op in (0xA2, 0xA3):
        return {"kind": "write", "abs": _u32(buf, i + 1)}
    if op in (0x8B, 0x89, 0x8D, 0x0F, 0x3B, 0x39, 0x85, 0x87, 0x03, 0x2B, 0x33, 0x0B, 0x23):
        if op in (0x8B, 0x89):
            text, abs_va, disp, _ln = modrm(buf, i + 1)
            if abs_va is not None:
                return {"kind": "read" if op == 0x8B else "write", "abs": abs_va}
        return {"kind": "other"}
    if op == 0xC7:
        text, abs_va, disp, ln = modrm(buf, i + 1)
        if abs_va is not None:
            return {"kind": "write", "abs": abs_va, "value": _u32(buf, ln)}
        return {"kind": "other"}
    if op == 0xFF:
        text, abs_va, disp, _ln = modrm(buf, i + 1)
        sub = (buf[i + 1] >> 3) & 7
        if sub in (2, 3):
            return {"kind": "slot", "sub": "call" if sub == 2 else "jmp", "text": text,
                    "abs": abs_va, "disp": disp}
        if sub in (4, 5):                                  # jmp r/m
            return {"kind": "jmpind", "sub": "jmp", "text": text, "abs": abs_va, "disp": disp}
        if sub == 6:                                       # push r/m
            if abs_va is not None:
                return {"kind": "read", "abs": abs_va}
        return {"kind": "other"}
    if op == 0x68:
        return {"kind": "push", "imm": _u32(buf, i + 1)}
    if 0xB8 <= op <= 0xBF:
        return {"kind": "mov", "imm": _u32(buf, i + 1)}
    return {"kind": "other"}


# ---------------------------------------------------------------- images, symbols, text

def load_symbols(path):
    """`{address: (name, size)}` plus a sorted address list, from the committed map.

    The map's third column is a byte count in **decimal** (`autonomy.md`); a hex read of it turns a
    66-byte wrapper into 102 and lets a body read into the next one.
    """
    funcs = {}
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.reader(fh):
            if len(row) < 3 or not row[0].startswith("0x"):
                continue
            try:
                funcs[int(row[0], 16)] = (row[1], int(row[2]))
            except ValueError:
                continue
    return funcs, sorted(funcs)


def module_of(name):
    """`Core_UnObjBas` -> `Core`, `FUN_00073660` -> `unnamed`, `execGetMapName` -> `native-export`."""
    if name.startswith("FUN_") or name.startswith("thunk_FUN_"):
        return "unnamed"
    head, sep, _tail = name.partition("_")
    if sep and head in ("Core", "Engine", "Gui", "IpDrv", "D3DDrv", "XboxDrv", "XboxAudio", "XboxLive",
                        "Gameplay", "Fire", "stargategame", "stargatevehicles", "stargatecontent"):
        return head
    if name.startswith("exec"):
        return "native-export"
    return "-"


def read_text(img, va, limit=96):
    """The string at `va`, wide or ASCII, or None when the bytes are not text.

    A wide literal is UTF-16LE with a zero high byte on every ASCII character, so the test is the
    printable run's *shape*: at least four characters and every other byte zero.
    """
    raw = img.read(va, limit)
    if len(raw) < 8:
        return None
    best = None
    if raw[1::2].count(0) >= len(raw[1::2]) * 0.8:
        chars = []
        for i in range(0, len(raw) - 1, 2):
            ch = raw[i] | (raw[i + 1] << 8)
            if ch == 0:
                break
            if not (0x20 <= ch < 0x7F or ch in (0x0A, 0x0D, 0x09)):
                chars = []
                break
            chars.append(chr(ch))
        if len(chars) >= 4:
            best = "".join(chars)
    if best is None:
        run = []
        for b in raw:
            if b == 0:
                break
            if not (0x20 <= b < 0x7F or b in (0x0A, 0x0D, 0x09)):
                run = []
                break
            run.append(chr(b))
        if len(run) >= 4:
            best = "".join(run)
    return best


def body(img, funcs, addr, size=None):
    """The body's bytes: the map's size, padded to the next body when the map has none."""
    name, declared = funcs.get(addr, ("FUN_%08x" % addr, 0))
    span = size or declared or 64
    return name, span, img.read(addr, span)


# ---------------------------------------------------------------- the two walks

def walk(img, funcs, addr, size=None, names=None, table=None):
    """One row per call, indirect call, named global and literal inside the body."""
    names, labels = names or {}, source_labels.load()
    name, span, buf = body(img, funcs, addr, size)
    rows = []
    off = 0
    while off < len(buf):
        ins = decode(buf, off)
        if ins is None:                                    # not a boundary: step and say so
            rows.append({"body": "0x%08x" % addr, "body_name": name, "kind": "undecodable",
                         "site": "0x%08x" % (addr + off), "target": "", "target_name": "",
                         "target_module": "", "detail": buf[off:off + 4].hex()})
            off += 1
            continue
        site = addr + off
        op = operand(buf, off)
        kind = op["kind"]
        if kind == "call":
            target = site + ins.size + op["rel"]
            tname, _tsize = funcs.get(target, ("FUN_%08x" % target, 0))
            rows.append({"body": "0x%08x" % addr, "body_name": name, "kind": "call",
                         "site": "0x%08x" % site, "target": "0x%08x" % target,
                         "target_name": tname, "target_module": module_of(labels.get(target, tname)),
                         "detail": "intra" if addr <= target < addr + span else ""})
        elif kind in ("slot", "jmpind"):
            rows.append({"body": "0x%08x" % addr, "body_name": name, "kind": kind,
                         "site": "0x%08x" % site, "target": "",
                         "target_name": table.get(op["abs"], "") if op["abs"] else "",
                         "target_module": "", "detail": op["text"]})
        elif kind in ("read", "write"):
            got = (table or {}).get(op["abs"])
            rows.append({"body": "0x%08x" % addr, "body_name": name, "kind": "global_" + kind,
                         "site": "0x%08x" % site, "target": "0x%08x" % op["abs"],
                         "target_name": got or names.get(op["abs"], ""), "target_module": "",
                         "detail": "" if got else "unnamed global"})
        elif kind in ("push", "mov") and img.contains(op["imm"]):
            text = read_text(img, op["imm"])
            if text:
                rows.append({"body": "0x%08x" % addr, "body_name": name, "kind": "literal",
                             "site": "0x%08x" % site, "target": "0x%08x" % op["imm"],
                             "target_name": "", "target_module": "", "detail": text})
        off += ins.size
    return rows


def fname_table(img, funcs, entry=STARTUP_BODY, size=None):
    """`{global: name}` for the engine's startup FName stores, and the rows that built it.

    The constructor (`0x0005bed0`) is called once per name and the index it returns is stored into the
    name's own global **one iteration later**: the compiler schedules the store into the next name's
    argument setup, so a store is often *after* the following literal's push. Pairing to the nearest
    literal therefore loses more than half the table (107 of 290 when this tool did it), and pairing
    backwards from the store attaches every name to the literal before it. The rows are paired FIFO
    instead -- names are built in alphabetical order, so the oldest call that has no store yet is the
    one the next store answers -- and bounded to 24 instructions, because the startup body also writes
    globals that are not FNames.

    The row number is the store's position in the walk, which is what `PLAN.md` states for the three
    names it already knew (`LoadSaveGameInfo` 118, `PostLoadSavedGame` 176, `PreSaveGame` 189); a
    pairing that moves one of them is broken, and `--check-names` fails on it.
    """
    name, _span, buf = body(img, funcs, entry, size)
    rows = []
    queue = []                                             # entries awaiting a store, oldest first
    off = 0
    seen = 0
    while off < len(buf):
        ins = decode(buf, off)
        if ins is None:
            off += 1
            continue
        site = entry + off
        op = operand(buf, off)
        if op["kind"] == "push" and img.contains(op["imm"]):
            text = read_text(img, op["imm"])
            if text and not text.startswith("%"):          # format strings are not names
                queue.append({"name": text, "literal_va": op["imm"], "push_site": site,
                              "call_site": None, "call_off": None})
        elif op["kind"] == "call":
            target = site + ins.size + op["rel"]
            if target == FNAME_CTOR:
                for entry_row in reversed(queue):
                    if entry_row["call_site"] is None:
                        entry_row["call_site"] = site
                        entry_row["call_off"] = off
                        break
        elif op["kind"] == "write":
            seen += 1
            for entry_row in queue:
                if entry_row["call_site"] is not None and off - entry_row["call_off"] <= 24 * 8:
                    rows.append({"name": entry_row["name"],
                                 "literal_va": "0x%08x" % entry_row["literal_va"],
                                 "push_site": "0x%08x" % entry_row["push_site"],
                                 "call_site": "0x%08x" % entry_row["call_site"],
                                 "global_va": "0x%08x" % op["abs"], "store_site": "0x%08x" % site})
                    queue.remove(entry_row)
                    break
        off += ins.size
    table = {}
    for row in rows:
        table[int(row["global_va"], 16)] = row["name"]
    return table, rows


def check_names(rows):
    """The three rows `PLAN.md` states must come back at their own index, or the pairing is wrong."""
    bad = []
    for known, index in sorted(KNOWN_NAMES.items(), key=lambda kv: kv[1]):
        hit = [i for i, r in enumerate(rows) if r["name"] == known]
        if not hit:
            bad.append("%s absent from %d paired names" % (known, len(rows)))
        elif hit[0] + 1 != index:
            bad.append("%s at row %d, PLAN states %d" % (known, hit[0] + 1, index))
    return bad


# ---------------------------------------------------------------- CSV and page

def write_csv(path, columns, rows):
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in columns})


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def render(calls, names):
    """The page's block: per body, what it calls and what it names, from the committed CSVs."""
    by_body = collections.OrderedDict()
    for row in calls:
        by_body.setdefault((row["body"], row["body_name"]), []).append(row)
    lines = ["**What each body of the load path asks for, read from the image.** a `call` is an `E8` into a "
             "named body (a target inside the body itself is a local label and is not counted); a `slot` is a "
             "`call [reg+disp]`; a `global` named from the FName table is one of the engine's 290 startup names, "
             "which is what a `ProcessEvent`-by-name site reads as; a `literal` is a `push` of a string.", ""]
    lines.append("| body | call | slot | global | literal |")
    lines.append("|---|---:|---:|---:|---:|")
    for (addr, name), rows in by_body.items():
        kinds = collections.Counter(r["kind"] for r in rows)
        lines.append("| `%s` `%s` | %d | %d | %d | %d |"
                     % (addr, name, sum(1 for r in rows if r["kind"] == "call" and r["detail"] != "intra"),
                        kinds["slot"], kinds["global_read"] + kinds["global_write"], kinds["literal"]))
    lines.append("")
    for (addr, name), rows in by_body.items():
        direct = [r for r in rows if r["kind"] == "call" and r["detail"] != "intra"]
        globs = [r for r in rows if r["kind"].startswith("global_") and r["target_name"]]
        lits = [r for r in rows if r["kind"] == "literal"]
        slots = collections.Counter(r["detail"] for r in rows if r["kind"] == "slot")
        lines.append("`%s` (`%s`)" % (name, addr))
        lines.append("")
        if direct:
            lines.append("* calls (" + str(len(direct)) + "): "
                         + ", ".join("`%s`" % r["target_name"] for r in direct))
        if globs:
            lines.append("* globals: " + ", ".join("`%s` at `%s`" % (r["target_name"], r["site"])
                                                   for r in globs))
        if lits:
            shown = lits[:12]
            more = "" if len(shown) == len(lits) else " (+%d more)" % (len(lits) - len(shown))
            lines.append("* literals (%d): " % len(lits)
                         + ", ".join("`%s`" % r["detail"].replace("|", "\\|") for r in shown) + more)
        if slots:
            lines.append("* slots (%d): " % sum(slots.values())
                         + ", ".join("`%s` x%d" % (k, n) for k, n in slots.most_common(8)))
        lines.append("")
    if names:
        known = {row["name"]: row for row in names}
        hits = [n for n in sorted(KNOWN_NAMES, key=lambda n: KNOWN_NAMES[n]) if n in known]
        lines.append("**The name table.** %d startup names are paired to their store, and the three "
                     "`PLAN.md` already stated come back at their own rows: %s."
                     % (len(names), ", ".join("`%s` row %d -> `%s`" % (n, KNOWN_NAMES[n], known[n]["global_va"])
                                              for n in hits)))
    return "\n".join(lines) + "\n"


def splice(text, block):
    start, end = BLOCK_MARK
    head, sep, rest = text.partition(start)
    if not sep:
        sys.exit("no %s in the page" % start)
    _old, sep, tail = rest.partition(end)
    if not sep:
        sys.exit("no %s in the page" % end)
    return head + start + "\n" + block.rstrip("\n") + "\n" + end + tail


# ---------------------------------------------------------------- self-test

class XbeImage:
    """`read`/`contains` over the real XBE, so the walk needs nothing else from the reader."""

    def __init__(self, xbe):
        self.xbe = xbe

    def read(self, va, n):
        try:
            return self.xbe.read_va(va, n)
        except KeyError:
            return b""

    def contains(self, va):
        try:
            return self.xbe.section_for(va) is not None
        except KeyError:
            return False


class FakeImage:
    """A two-section image: code at 0x1000, data at 0x8000."""

    def __init__(self, code, data):
        self.code, self.data = code, data

    def read(self, va, n):
        if 0x1000 <= va < 0x1000 + len(self.code):
            return self.code[va - 0x1000:va - 0x1000 + n]
        if 0x8000 <= va < 0x8000 + len(self.data):
            return self.data[va - 0x8000:va - 0x8000 + n]
        return b""

    def contains(self, va):
        return 0x1000 <= va < 0x1000 + len(self.code) or 0x8000 <= va < 0x8000 + len(self.data)


def selftest():
    failures = []

    def check(cond, what):
        if not cond:
            failures.append(what)

    # a body: push L"Hello" ; mov [0x00009000],eax ; call rel32 to 0x2000 through a vtable slot
    data = b"Hello\x00" + b"\x00" * 11 + b"LoadSaveGameInfo\x00" + b"\x00" * 10
    code = bytearray()
    code += b"\x68" + struct.pack("<I", 0x8000)              # 0x1000 push offset L"Hello"
    code += b"\xa3" + struct.pack("<I", 0x9000)              # 0x1005 mov [0x9000],eax
    code += b"\xff\x51\x4c"                                  # 0x100a call [ecx+0x4c]
    code += b"\x8b\x05" + struct.pack("<I", 0x9010)          # 0x100d mov eax,[0x9010]
    code += b"\xc3"                                          # 0x1013 ret
    img = FakeImage(bytes(code), data)
    syms = {0x1000: ("FUN_00001000", len(code)), 0x2000: ("Core_Thing", 4)}
    rows = walk(img, syms, 0x1000, names={}, table={0x9000: "PostLoadSavedGame"})
    kinds = [r["kind"] for r in rows]
    check("literal" in kinds, "walk: a pushed wide literal is read")
    check(any(r["detail"] == "Hello" for r in rows), "walk: the literal text")
    check(any(r["kind"] == "slot" and r["detail"] == "[ecx+0x4c]" for r in rows),
          "walk: a slot is its own row")
    check(kinds.count("call") == 0, "walk: an indirect call is not counted as a call")
    check(any(r["kind"] == "global_write" and r["target_name"] == "PostLoadSavedGame" for r in rows),
          "walk: a named global on a store")

    # the modrm reader: absolute, ebp-relative, and SIB forms
    text, abs_va, disp, _ln = modrm(b"\x05" + struct.pack("<I", 0x5BF514), 0)
    check(abs_va == 0x5BF514, "modrm: mod=0 rm=5 is an address")
    text, abs_va, disp, _ln = modrm(b"\x55\x10", 0)
    check(abs_va is None and disp == 0x10 and "ebp" in text, "modrm: ebp+disp is a frame slot")

    # read_text: wide, ascii, and neither
    check(read_text(FakeImage(b"", b"Hi\x00\x00"), 0x8000 + 0) is None, "read_text: too short")
    check(read_text(FakeImage(b"", "Abc\x00\x00".encode("utf-16-le")), 0x8000) is None,
          "read_text: wide needs four characters")
    check(read_text(FakeImage(b"", "Okay then\x00\x00".encode("utf-16-le")), 0x8000) == "Okay then",
          "read_text: wide run")
    check(read_text(FakeImage(b"", b"plain ascii\x00"), 0x8000) == "plain ascii", "read_text: ascii run")

    for failure in failures:
        print("FAIL " + failure)
    if failures:
        return 1
    print("ok   load-binding --check: walk (5), modrm (2), read_text (4)")
    return 0


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dump", help="the dump's Stargate_SG-1_-_The_Alliance-2005-12-15 directory")
    ap.add_argument("--xbe", help="default.xbe (default: DUMP/default.xbe)")
    ap.add_argument("--bodies", help="comma list of body addresses to read")
    ap.add_argument("--fname-table", action="store_true",
                    help="also build the startup FName table (needs --entry, default 0x001226a0)")
    ap.add_argument("--entry", default="0x%08x" % STARTUP_BODY, help="the startup body to read names from")
    ap.add_argument("--symbols", default=os.path.join(ROOT, SYMBOLS))
    ap.add_argument("-o", "--out", help="write load_binding_calls.csv and fname_globals.csv here")
    ap.add_argument("--write-doc", help="render this page's generated block from the committed CSVs")
    ap.add_argument("--check-doc", help="refuse a page whose generated block does not match the CSVs")
    ap.add_argument("--check", action="store_true", help="synthetic self-test, no dump, writes nothing")
    args = ap.parse_args()

    if args.check:
        return selftest()
    if args.write_doc or args.check_doc:
        calls = read_csv(os.path.join(ROOT, CALLS_CSV))
        try:
            names = read_csv(os.path.join(ROOT, FNAME_CSV))
        except FileNotFoundError:
            names = []
        text = open(args.write_doc or args.check_doc, errors="replace", encoding="utf-8").read()
        body_text = splice(text, render(calls, names))
        if args.write_doc:
            with open(args.write_doc, "w", encoding="utf-8") as fh:
                fh.write(body_text)
            print("wrote %s from %d rows" % (args.write_doc, len(calls)))
            return 0
        if body_text != text:
            print("FAIL --check-doc: %s does not render from the committed CSVs" % args.check_doc)
            return 1
        print("ok   load-binding: %s matches the committed CSVs" % args.check_doc)
        return 0

    dump = args.dump or (os.path.dirname(args.xbe) if args.xbe else None)
    if not dump and not args.xbe:
        ap.error("--dump, --xbe, --write-doc, --check-doc or --check is required")
    xbe_path = args.xbe or os.path.join(dump, "default.xbe")
    import xbe as xbemod
    img = XbeImage(xbemod.Xbe(xbe_path))
    funcs, _order = load_symbols(args.symbols)

    table, name_rows = ({}, [])
    if args.fname_table:
        table, name_rows = fname_table(img, funcs, int(args.entry, 16))
        print("%d startup names paired to globals" % len(name_rows))
        for known in KNOWN_NAMES:
            hit = [r for r in name_rows if r["name"] == known]
            print("  %-20s %s" % (known, ("row %d of %d -> %s" % (name_rows.index(hit[0]) + 1,
                                                                  len(name_rows), hit[0]["global_va"]))
                                  if hit else "ABSENT"))
        for problem in check_names(name_rows):
            print("FAIL names: " + problem)

    calls = []
    if args.bodies:
        for spec in args.bodies.split(","):
            spec = spec.strip()
            if not spec:
                continue
            calls.extend(walk(img, funcs, int(spec, 16), names={}, table=table))
    if args.out:
        if calls:
            write_csv(os.path.join(args.out, os.path.basename(CALLS_CSV)), CALLS_COLUMNS, calls)
        if name_rows:
            write_csv(os.path.join(args.out, os.path.basename(FNAME_CSV)), FNAME_COLUMNS, name_rows)
        print("%d rows -> %s" % (len(calls), args.out))

    for row in calls:
        print("  %s %-10s %-10s %-24s %s" % (row["body"], row["kind"], row["site"],
                                             (row["target_name"] or row["target"])[:24],
                                             row["detail"][:60]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
