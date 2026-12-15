#!/usr/bin/env python3
"""A UnrealScript bytecode disassembler built on the image's own operand table (PLAN 3.7).

`inventory/opcode_table.csv` (from `tools/opcode-table.py`) says, per opcode, which operand stream the engine's
script walker consumes: fixed bytes, nested expressions, a parameter list ending in `0x16`, a NUL-terminated string,
a label table, and so on. This tool applies that table to a byte string and prints the token tree. It is the
"disassembler" half of 3.7. The comparator half (`--compare`, PLAN 3.8) is built and its scoreboard is
`docs/MATCHING.md` (`--baseline`); what is still missing is the oracle, a compiler (`PLAN 3.6`).

    python3 tools/uscript-dis.py --hex 040b47
    python3 tools/uscript-dis.py --file script.bin
    python3 tools/uscript-dis.py --selftest            # dump-free; what `make ci` runs
    python3 tools/uscript-dis.py --opcode-pairs SYSTEM -o inventory   # the L2 control's reach, pair by pair
    python3 tools/uscript-dis.py --payloads DUMP/.../System/Engine.u
    python3 tools/uscript-dis.py --sizefield DUMP/.../System
    python3 tools/uscript-dis.py --baseline DUMP/.../System -o inventory

`--payloads` is the measurement behind `docs/UNKNOWNS.md` U13: it reports where a `Function` export's payload
stops looking like a header (the `FunctionFlags` dword at `payload_end-4`), where the script's own epilogue
(`04 0b 47` = Return, Nothing, EndOfScript) sits, and whether a size field can be found in front of it. Counts only
-- no payload bytes are printed, per `AGENTS.md`.
"""
import argparse
import collections
import csv
import os
import re
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TABLE = os.path.join(ROOT, "inventory", "opcode_table.csv")


class Refused(Exception):
    pass


RECORDS = os.path.join(ROOT, "inventory", "gnatives_records.csv")


def exec_name(symbol):
    """`intUObjectexecSwitch` -> `Switch`, `intAActorexecSleep` -> `Sleep`."""
    m = re.match(r"^int\w*?exec(\w+)$", symbol or "")
    return m.group(1) if m else ""


class Table:
    def __init__(self, path=TABLE):
        self.rows = {}
        for r in csv.DictReader(open(path)):
            self.rows[int(r["opcode"], 16)] = r
        self.records = {}
        if os.path.exists(RECORDS):
            for r in csv.DictReader(open(RECORDS)):
                nm = exec_name((r.get("record_name") or "").strip())
                if nm:
                    self.records[int(r["slot"])] = nm

    def high_native(self, op, byte):
        """The native a `HighNative` token names: `(op - 0x60) * 256 + operand byte` (0x61,b=0 -> 256)."""
        if byte is None or not 0x60 <= op <= 0x6F:
            return None
        return self.records.get((op - 0x60) * 256 + byte)

    def pattern(self, op):
        r = self.rows.get(op)
        if r is None:
            raise Refused("opcode %#04x is not in the table" % op)
        return r["pattern"], r["name"]

    def fixed(self, op):
        return int(self.rows[op]["fixed_bytes"])


def parse(data, table):
    """Split data into a token tree. Raises Refused with the offset when the stream does not fit the table."""
    path = []

    def token(pos, depth):
        if depth > 64:
            raise Refused("%#x: nesting deeper than 64" % pos)
        if pos >= len(data):
            raise Refused("%#x: ran off the end" % pos)
        op = data[pos]
        pattern, name = table.pattern(op)
        if pattern == "bad-token":
            raise Refused("%#x: opcode %#02x is the walker's bad-token case" % (pos, op))
        node = {"offset": pos, "opcode": op, "name": name, "operands": b"", "children": [],
                "native": None, "end": pos}
        q = pos + 1
        path.append((pos, op, name))
        items = pattern.split(",") if pattern else []
        for item in items:
            if item == "expr":
                child = token(q, depth + 1)
                node["children"].append(child)
                q = child["end"]
            elif item == "index":
                # A UE1/UE2 index: bit 7 is the sign, bit 6 means more bytes follow, six bits then
                # seven per byte. Five groups' handlers read an int and the table recorded that as four
                # fixed bytes; the corpus says the operand is this encoding (docs/BYTECODE.md).
                start = q
                if q >= len(data):
                    raise Refused("%#x: index of opcode %02x runs off the end" % (pos, op))
                b = data[q]
                q += 1
                cont = b & 0x40
                while cont and q < len(data):
                    b = data[q]
                    q += 1
                    cont = b & 0x80
                node["operands"] += data[start:q]
            elif item.startswith("bytes:"):
                n = int(item.split(":", 1)[1])
                if q + n > len(data):
                    raise Refused("%#x: opcode %02x wants %d operand bytes, %d left" % (pos, op, n, len(data) - q))
                node["operands"] += data[q:q + n]
                q += n
            elif item == "parms":
                while True:
                    if q >= len(data):
                        raise Refused("%#x: parameter list of %02x never reaches 0x16" % (pos, op))
                    child = token(q, depth + 1)
                    node["children"].append(child)
                    q = child["end"]
                    if child["opcode"] == 0x16:
                        break
            elif item == "str":
                end = data.find(b"\0", q)
                if end < 0:
                    raise Refused("%#x: string operand of %02x is not NUL-terminated" % (pos, op))
                node["operands"] += data[q:end + 1]
                q = end + 1
            elif item == "utf16":
                start = q
                while True:
                    if q + 2 > len(data):
                        raise Refused("%#x: UTF-16 string operand of %02x is not NUL-terminated" % (pos, op))
                    unit = struct.unpack_from("<H", data, q)[0]
                    q += 2
                    if unit == 0:
                        break
                node["operands"] += data[start:q]
            elif item == "labeltable":
                # An entry is an archive compact name index and a 4-byte code offset, and the table ends on
                # the None name (a zero index) -- not on a zero offset, which a label sitting at the code's
                # first byte also has, and not on a 2-byte name, which refused on 545 of the 552 State
                # payloads carrying the token (docs/BYTECODE.md, docs/systems/AI.md).
                while True:
                    if q + 6 > len(data):
                        raise Refused("%#x: label table of %02x is not zero-terminated" % (pos, op))
                    here = q
                    name_index, q = read_index(data, q)
                    entry_q = q
                    q += 4
                    if entry_q + 4 > len(data):
                        raise Refused("%#x: label table of %02x is not zero-terminated" % (pos, op))
                    node["operands"] += data[here:q]
                    if name_index == 0:
                        break
            elif item == "case":
                if q + 2 > len(data):
                    raise Refused("%#x: case operand of %02x runs off the end" % (pos, op))
                value = struct.unpack_from("<H", data, q)[0]
                node["operands"] += data[q:q + 2]
                q += 2
                if value != 0xFFFF:
                    child = token(q, depth + 1)
                    node["children"].append(child)
                    q = child["end"]
            else:
                raise Refused("%#x: unknown pattern item %r in the table" % (pos, item))
        node["end"] = q
        if 0x60 <= op <= 0x6F and node["operands"]:
            # The token is `HighNative<n>` and its operand byte is the low half of a native index >= 256, so the
            # image's own record table names the callee (docs/BYTECODE.md).
            node["native"] = table.high_native(op, node["operands"][0])
        path.pop()
        return node

    out = []
    pos = 0
    try:
        while pos < len(data):
            node = token(pos, 0)
            out.append(node)
            pos = node["end"]
    except Refused as exc:
        # A refusal already names the offset; carry the tokens it was inside and the top-level tokens it had
        # completed, so a reader can ask which row is wrong instead of guessing (`--context`).
        exc.stack = list(path)
        exc.parsed = list(out)
        raise
    return out


def render(nodes, out=None, depth=0):
    out = [] if out is None else out
    for n in nodes:
        operands = n["operands"].hex() if n["operands"] else ""
        name = n["name"] or "op%02x" % n["opcode"]
        if n.get("native"):
            name = "%s (%s)" % (name, n["native"])
        out.append("%s%04x  %-24s %-20s %s" % ("  " * depth, n["offset"], name, operands,
                                               "%d byte(s)" % (n["end"] - n["offset"])))
        if n["children"] and depth < 4:
            render(n["children"], out, depth + 1)
    return out


def selftest():
    """Dump-free: the table must load and split the streams 3.7 cares about."""
    table = Table()
    if len(table.rows) != 256:
        print("FAIL uscript-dis: %d rows in the table, expected 256" % len(table.rows))
        return 1
    checks = [
        # (name, bytes, expected token count, expected total length)
        ("return nothing, then end of script -- the epilogue every payload carries", bytes([0x04, 0x0B, 0x47]), 2, 3),
        ("int constant, 5 bytes", bytes([0x1D, 0x01, 0x00, 0x00, 0x00]), 1, 5),
        ("float constant, 5 bytes", bytes([0x1E, 0x00, 0x00, 0x80, 0x3F]), 1, 5),
        ("vector constant, 13 bytes", bytes([0x23] + [0] * 12), 1, 13),
        ("string constant, NUL-terminated", bytes([0x1F]) + b"ab\0" + bytes([0x47]), 2, 5),
        ("unicode string constant, one unit", bytes([0x34]) + bytes([0x61, 0x00, 0x00, 0x00]) + bytes([0x47]), 2, 6),
        ("final function with an empty parameter list", bytes([0x1C, 0x05, 0x16]), 1, 3),
        ("virtual function, two-byte index, one argument", bytes([0x1B, 0x41, 0x02, 0x27, 0x16]), 1, 5),
        ("return of an int one", bytes([0x04, 0x26]), 1, 2),
        ("jump over a byte", bytes([0x06, 0x02, 0x00, 0x47]), 2, 4),
        ("iterator pop, no operands", bytes([0x30, 0x31]), 2, 2),
        ("extended native (0x60): byte then parameter list", bytes([0x60, 0x01, 0x16]), 1, 3),
        # The Case row: a 2-byte value and one nested token -- not a second 2-byte operand in front of it.
        ("case 15 with a byte constant", bytes([0x0A, 0x0F, 0x00, 0x24, 0x07]), 1, 5),
        ("the 0xffff case terminator carries no token", bytes([0x0A, 0xFF, 0xFF, 0x47]), 2, 4),
        ("high native 1, byte 0: native 256, then a parameter list", bytes([0x61, 0x00, 0x16]), 1, 3),
    ]
    for label, data, want_tokens, want_len in checks:
        try:
            nodes = parse(data, table)
        except Refused as exc:
            print("FAIL uscript-dis: %s: %s" % (label, exc))
            return 1
        total = sum(n["end"] - n["offset"] for n in nodes)
        if len(nodes) != want_tokens or total != want_len:
            print("FAIL uscript-dis: %s: %d tokens / %d bytes, expected %d / %d"
                  % (label, len(nodes), total, want_tokens, want_len))
            return 1
    if table.records:
        nodes = parse(bytes([0x61, 0x00, 0x16]), table)
        got = nodes[0]["native"]
        want = table.records.get(256)
        if got != want:
            print("FAIL uscript-dis: 0x61 0x00 resolved to %r, the slot 256 record says %r" % (got, want))
            return 1
        hi = parse(bytes([0x70, 0x16]), table)[0]
        if hi["native"] is not None:
            print("FAIL uscript-dis: a direct-band token carries a high-native name")
            return 1
    refusals = [
        ("the bad-token opcode", bytes([0x03])),
        ("an unterminated string", bytes([0x1F]) + b"ab"),
        ("a parameter list with no 0x16", bytes([0x1C, 0x05, 0x47])),
        ("a truncated int constant", bytes([0x1D, 0x01])),
        ("a truncated case value", bytes([0x0A, 0xFF])),
    ]
    for label, data in refusals:
        try:
            parse(data, table)
        except Refused:
            continue
        print("FAIL uscript-dis: %s was accepted, expected a refusal" % label)
        return 1
    # `--shuffle` is a control, so it has to move every value and keep the pool it moves (a rotation that dropped
    # a type would make the control's collapse unreadable as evidence).
    decls = {"F": {"p": "pawn", "c": "controller"}, "G": {"a": "actor"}}
    rets = {"H": "sound"}
    loc_s, ret_s = shuffled_source(decls, rets)
    pool = sorted([v for d in loc_s.values() for v in d.values()] + list(ret_s.values()))
    if pool != sorted(["pawn", "controller", "actor", "sound"]):
        print("FAIL uscript-dis: the shuffle dropped or invented a declared type: %s" % pool)
        return 1
    if loc_s["F"]["p"] == "pawn" or ret_s["H"] == "sound":
        print("FAIL uscript-dis: the shuffle left a declared type on its own name")
        return 1
    # The class-level pass must not see a state's declarations: a state's `return true;` sits inside the class's
    # own ScriptText and would otherwise anchor the class-owned export of the same name (measured 2026-11-12:
    # 12 of the 13 unmatched payloads were exactly that).
    text = ("function bool IsFiring(){ return ((X != None)); }\r\n"
            "state NormalFire { function bool IsFiring(){ return true; } }\r\n")
    stripped = strip_states(text)
    if len(stripped) != len(text):
        print("FAIL uscript-dis: strip_states moved an offset (%d bytes out, %d in)" % (len(stripped), len(text)))
        return 1
    kinds = [first_statement_kind(stripped, m.end()) for m in FUNC_DECL.finditer(stripped)]
    if kinds != [None]:
        print("FAIL uscript-dis: the class-level pass read %r, expected only the class declaration" % (kinds,))
        return 1
    if [n for n, _b in state_blocks(text)] != ["normalfire"]:
        print("FAIL uscript-dis: state_blocks found %r" % (state_blocks(text),))
        return 1
    # A state that `extends` another names that state as its `Super` inside its functions; a state without a
    # clause must be absent from the map, not mapped to an empty parent (the emitter falls back to the class
    # parent only when the clause is missing).
    sp = state_parents("class P;\r\nstate PreparingToFire { function BeginState(){} }\r\n"
                       "state ClientPreparingToFire extends PreparingToFire { function BeginState(){} }\r\n"
                       "state Idle { function Tick(){} }\r\n")
    if sp != {"clientpreparingtofire": "preparingtofire"}:
        print("FAIL uscript-dis: state_parents answered %r" % (sp,))
        return 1
    # A `native` declaration has no body, so the next function's `{` is not its anchor (two of the ten "no rule for
    # that return type" rows were this).
    pair = ("simulated native function rotator GetErrorVec(optional out vector out_Error);\r\n"
            "function bool Other(){ return true; }\r\n")
    match = list(FUNC_DECL.finditer(pair))
    if len(match) != 2 or has_body(pair, match[0].end()) or not has_body(pair, match[1].end()):
        print("FAIL uscript-dis: has_body read %r for a native/real pair"
              % ([(m.group(2), has_body(pair, m.end())) for m in match],))
        return 1
    # A Function's Outer is a `State` as often as a `Class`, and a state's name is not in the super map, so the walk
    # to the nearest enclosing Class is what keeps such a native-call site countable (5,554 of 49,100 sites sit in one).
    exports = [{"outer": 0},     # 1 Class Bird
               {"outer": 0},     # 2 State Flying
               {"outer": 1},     # 3 State Gliding
               {"outer": 3}]     # 4 Function Wander, inside Gliding inside Flying
    kinds = {1: "Class", 2: "State", 3: "State", 4: "Function"}
    names = {1: "Bird", 2: "Flying", 3: "Gliding", 4: "Wander"}
    for args, want in [((exports, kinds, names, 4), "Bird"),        # two states deep reaches the class
                       ((exports, kinds, names, 3), "Bird"),        # a state's owner is its class
                       ((exports, kinds, names, 1), "Bird"),        # a class owns itself
                       (([{"outer": 0}, {"outer": 0}], {1: "State", 2: "Function"}, {1: "Orphan", 2: "F"}, 2), ""),
                       (([{"outer": 9}, {"outer": 9}], {1: "Class", 2: "Function"}, {1: "Loop", 2: "F"}, 2), "")]:
        got = owner_class(*args)
        if got != want:
            print("FAIL uscript-dis: owner_class from export %d answered %r, expected %r" % (args[3], got, want))
            return 1
    print("ok   uscript-dis: %d rows, %d streams split, %d refusals honoured, shuffle rotates %d types,"
          " state spans blanked" % (len(table.rows), len(checks), len(refusals), len(pool)))
    # The trailer's two forms and the two payload shapes `locate()` refuses (measured 2026-12-14): the
    # 7-byte trailer `[token u16][precedence u8][flags u32]`, the Net 9-byte one that keeps `RepOffset`
    # **after** the flags, a native relay body from the `Children` chain, and an operator front whose sixth
    # value is the operator symbol rather than the export's name.
    seven = bytes([0x04, 0x0B, 0x47]) + struct.pack("<HB", 0x1234, 0x19) + struct.pack("<I", 0x20400)
    if trailer_of(seven) != (3, 0x20400, 0x1234, 0x19, None, 7):
        print("FAIL uscript-dis: the 7-byte trailer read %r" % (trailer_of(seven),))
        return 1
    nine = bytes([0x0B, 0x47]) + struct.pack("<HBIH", 0, 0, 0x40CC0, 0x76)
    if trailer_of(nine) != (2, 0x40CC0, 0, 0, 0x76, 9):
        print("FAIL uscript-dis: the 9-byte Net trailer read %r" % (trailer_of(nine),))
        return 1
    if trailer_of(b"\x00" * 9) is not None:
        print("FAIL uscript-dis: bytes with no terminator read as a trailer")
        return 1

    class _Pkg:
        pass

    def _fn_payload(front5, flags, body, line=10, tpos=100):
        return (b"".join(write_index(v) for v in (0, 0, 0, 0, front5, 5))
                + struct.pack("<4I", 0, line, tpos, 7) + body
                + bytes([0, 0, 0]) + struct.pack("<I", flags))

    kid = b"".join(write_index(v) for v in (0, 0, 0)) + struct.pack("<iI", 1, 0x80)
    body = bytes([0x29]) + write_index(1) + b"\x0b\x47"
    fn = _fn_payload(1, 0x20400, body)
    data = kid + fn
    fake = _Pkg()
    fake.data = data
    fake.exports = [{"index": 0, "offset": 0, "size": len(kid), "name": 3},
                    {"index": 1, "offset": len(kid), "size": len(fn), "name": 5}]
    placed = place_payload(fake.exports[1], data)
    if (not placed or placed["body"] != body or placed["symbol_front"] or placed["name_end"] != 6
            or placed["end"] != placed["name_end"] + 16 + len(body) or placed["tail_len"] != 7):
        print("FAIL uscript-dis: the relay payload did not place (%r)" % (placed,))
        return 1
    # ...and a Net relay's trailer is 9 bytes: `RepOffset` (u16) sits after the flags, so the flags word
    # is at `end - 6` and the body starts two bytes earlier than a plain payload's.
    net = (b"".join(write_index(v) for v in (0, 0, 0, 0, 1, 5)) + struct.pack("<4I", 0, 10, 100, 7)
           + body + struct.pack("<HBIH", 0x1234, 0x19, 0x20D40, 0x76))
    nplaced = place_payload({"offset": 0, "size": len(net), "name": 5}, net)
    if (not nplaced or nplaced["body"] != body or nplaced["flags"] != 0x20D40
            or nplaced["token"] != 0x1234 or nplaced["rep_offset"] != 0x76 or nplaced["tail_len"] != 9):
        print("FAIL uscript-dis: the Net relay payload did not place (%r)" % (nplaced,))
        return 1
    if relay_body(fake, fake.exports[1]) != body:
        print("FAIL uscript-dis: the relay from the Children chain is %r, expected %s"
              % (relay_body(fake, fake.exports[1]), body.hex()))
        return 1
    op = _fn_payload(1, 0x23401, body)
    oplaced = place_payload({"offset": 0, "size": len(op), "name": 7}, op)
    if (not oplaced or not oplaced["symbol_front"] or oplaced["name_end"] != 6
            or oplaced["front"][5] != 5):
        print("FAIL uscript-dis: an operator payload with a symbol front did not place (%r)" % (oplaced,))
        return 1
    bad = _fn_payload(1, 0x20400, body)
    if place_payload({"offset": 0, "size": len(bad), "name": 99}, bad) is not None:
        print("FAIL uscript-dis: a payload whose front names another object placed")
        return 1
    return 0


def read_index(data, off):
    """The archive's compact index: bit 7 is the sign, bit 6 means "more bytes", six bits then seven per byte."""
    b = data[off]
    sign, cont, val = b & 0x80, b & 0x40, b & 0x3F
    off += 1
    shift = 6
    while cont and shift < 32:
        b = data[off]
        off += 1
        cont = b & 0x80
        val |= (b & 0x7F) << shift
        shift += 7
    return (-val if sign else val), off


def write_index(value):
    """The inverse of `read_index` (the same encoder `uscript-emit.py` and `pkg-write.py` carry)."""
    if value == 0:
        return bytes([0])
    sign = 0x80 if value < 0 else 0
    v = abs(value)
    first = sign | (v & 0x3F)
    v >>= 6
    if not v:
        return bytes([first])
    out = [first | 0x40]
    while v:
        b = v & 0x7F
        v >>= 7
        out.append(b | 0x80 if v else b)
    return bytes(out)


def payloads(path, natives=os.path.join(ROOT, "inventory", "natives.csv"), quiet=False):
    """Measure a package's `Function` payloads: the trailer, and how far locating the script gets.

    What the trailer *is* (measured, `docs/BYTECODE.md`), and what is still open:

      * `FunctionFlags` is the dword at `payload_end-4`;
      * in front of it sit **`NativeToken` (u16) and `OperPrecedence` (u8)** -- the two fields `UFunction` adds
        after `UStruct`'s script. The token agrees with the index the script declares (`native(1234)`) for the
        great majority of functions, and an empty script has no `04 0b 47` epilogue at all, which is why the
        native half of `natives.csv` is also the half with no epilogue;
      * a Net function (flag 0x40) serialises `RepOffset` (u16) **after** the flags -- the last two bytes --
        which is why its epilogue sits two bytes earlier: a 9-byte trailer instead of 7 (`trailer_of` reads
        both, including the five Net natives whose payload has no epilogue);
      * **still open**: where the 4-byte `ScriptStorageSize` sits. A dword immediately before a script the table
        walks exactly is found in a minority of payloads, so the object references in front of it are not pinned
        -- `docs/UNKNOWNS.md` U13.
    """
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    from ue2pkg import Package                                # noqa: PLC0415 - only for a real package

    if os.path.isdir(path):
        # A whole dump directory: one line per package, then the corpus totals, since a per-package number
        # invites a total retyped from one file.
        tot, per_pkg = {}, []
        for fname in sorted(f for f in os.listdir(path) if f.lower().endswith(".u")):
            stats = payloads(os.path.join(path, fname), natives, quiet=True)
            per_pkg.append(stats)
            for k, v in stats.items():
                if isinstance(v, int):
                    tot[k] = tot.get(k, 0) + v
        print("%-18s %6s %6s %6s %6s %5s %5s %5s %6s %6s %6s %6s" %
              ("package", "fn", "join", "flags", "token", "tr7", "tr9", "none", "hdr", "size16", "walk16", "sized"))
        for stats in per_pkg:
            print("%-18s %6d %6d %6d %6d %5d %5d %5d %6d %6d %6d %6d" %
                  (stats["package"], stats["seen"], stats["joined"], stats["matched"], stats["token_ok"],
                   stats["tail7"], stats["tail9"], stats["neither"], stats["header"], stats["header_sized"],
                   stats["header_walk"], stats["located"]))
        print("%-18s %6d %6d %6d %6d %5d %5d %5d %6d %6d %6d %6d" %
              ("TOTAL", tot.get("seen", 0), tot.get("joined", 0), tot.get("matched", 0), tot.get("token_ok", 0),
               tot.get("tail7", 0), tot.get("tail9", 0), tot.get("neither", 0), tot.get("header", 0),
               tot.get("header_sized", 0), tot.get("header_walk", 0), tot.get("located", 0)))
        print("token disagreements beyond a declared none: %d; they are listed only when one package is named"
              % tot.get("token_other", 0))
        return 0

    pkg = Package(path)
    pkg.read_names()
    pkg.read_imports()
    pkg.read_exports()
    exports = {e["index"]: e for e in pkg.exports}
    pkg_name = os.path.basename(path).rsplit(".", 1)[0]
    table = Table()

    def flags(text):
        total = 0
        for part in text.split(";"):
            if ":" in part:
                total |= int(part.split(":", 1)[0], 16)
        return total

    known = {}
    if os.path.isfile(natives):
        for r in csv.DictReader(open(natives)):
            if r["package"].lower() == pkg_name.lower():
                known[(r["class"].lower(), r["function"].lower())] = flags(r["function_flags"])

    declared_token = {}
    if os.path.isfile(natives):
        for r in csv.DictReader(open(natives)):
            if r["package"].lower() == pkg_name.lower():
                declared_token[(r["class"].lower(), r["function"].lower())] = int(r["native_token"])

    seen = joined = matched = 0
    tail = {"7": 0, "9": 0, "neither": 0}
    net = {"7": 0, "9": 0}
    located = 0
    header = header_sized = header_walk = 0
    token_ok = token_unset = token_declared_only = token_other = 0
    exceptions = []
    for e in pkg.exports:
        if pkg.class_name_of(e) != "Function":
            continue
        pay = pkg.data[e["offset"]:e["offset"] + e["size"]]
        n = len(pay)
        if n < 16:
            continue
        seen += 1
        owner = exports.get(e["outer"] - 1) if e["outer"] > 0 else None
        # The trailer comes from the payload's end, so a Net function's flags (at `end-6`, the last two
        # bytes its `RepOffset`) and token (at `end-9`) are read where they sit -- including the 5 Net
        # natives, which have no epilogue for the position test below.
        tr = trailer_of(pay)
        flags_here = tr[1] if tr is not None else struct.unpack_from("<I", pay, n - 4)[0]
        key = None
        if owner is not None:
            key = (pkg.name(owner["name"]).lower(), pkg.name(e["name"]).lower())
            if key in known:
                joined += 1
                if flags_here == known[key]:
                    matched += 1
                else:
                    exceptions.append("%s.%s: flags %#x in the payload, %#x in the script"
                                      % (key[0], key[1], flags_here, known[key]))
        # `NativeToken` (u16) then `OperPrecedence` (u8) sit at the trailer's own start. The count runs
        # over *every* payload, because the native functions -- the only ones `natives.csv` describes --
        # have no script and so no epilogue to find.
        token_at = tr[0] if tr is not None else n - 7
        if token_at >= 0 and key is not None and key in declared_token:
            token = struct.unpack_from("<H", pay, token_at)[0]
            want = declared_token[key]
            if token == want:
                token_ok += 1
            elif want == 0:
                token_unset += 1
            elif token == 0:
                token_declared_only += 1
            else:
                token_other += 1
                exceptions.append("%s.%s: native token %d in the payload, %d in the script"
                                  % (key[0], key[1], token, want))
        epilogue = bytes([0x04, 0x0B, 0x47])
        if n >= 10 and pay[n - 10:n - 7] == epilogue:
            tail["7"] += 1
            if struct.unpack_from("<I", pay, n - 4)[0] & 0x40:
                net["7"] += 1
            end, trailer = n - 7, 7
        elif n >= 12 and pay[n - 12:n - 9] == epilogue:
            tail["9"] += 1
            if struct.unpack_from("<I", pay, n - 6)[0] & 0x40:
                net["9"] += 1
            end, trailer = n - 9, 9
        else:
            tail["neither"] += 1
            continue
        # The header in front of the script is six archive-encoded values whose *last* is `FriendlyName`, so
        # the export's own name index is what says the decode is aligned. This is the measurement that
        # replaced the `Children`-chain model: the count is constant, it is the widths that vary.
        try:
            off, values = 0, []
            for _ in range(6):
                value, off = read_index(pay, off)
                values.append(value)
        except IndexError:
            continue
        if values[5] != e["name"]:
            continue
        header += 1
        start = off + 16
        if start + 4 > end or start <= off:
            continue
        if struct.unpack_from("<I", pay, off + 12)[0] == end - start:
            header_sized += 1
        try:
            nodes = parse(pay[start:end], table)
        except Refused:
            continue
        if sum(x["end"] - x["offset"] for x in nodes) == end - start:
            header_walk += 1

        for k in range(0, min(48, end - 6)):
            size = struct.unpack_from("<I", pay, k)[0]
            if size != end - (k + 4):
                continue
            try:
                nodes = parse(pay[k + 4:end], table)
            except Refused:
                continue
            if sum(x["end"] - x["offset"] for x in nodes) == size:
                located += 1
                break

    stats = {"package": pkg_name, "seen": seen, "joined": joined, "matched": matched, "token_ok": token_ok,
             "token_unset": token_unset, "token_declared_only": token_declared_only, "token_other": token_other,
             "tail7": tail["7"], "tail9": tail["9"], "neither": tail["neither"], "located": located,
             "header": header, "header_sized": header_sized, "header_walk": header_walk}
    if quiet:
        return stats
    print("%s: %d Function exports with a payload of 16 bytes or more" % (pkg_name, seen))
    print("  FunctionFlags at payload_end-4 equals inventory/natives.csv: %d of %d joinable"
          % (matched, joined))
    print("  trailer 7 bytes (epilogue at end-10..end-8): %d, of which Net flag set: %d"
          % (tail["7"], net["7"]))
    print("  trailer 9 bytes (epilogue at end-12..end-10, RepOffset after the flags): %d, "
          "of which Net flag set: %d" % (tail["9"], net["9"]))
    print("  neither: %d" % tail["neither"])
    print("  size dword immediately before a script the table walks exactly: %d of %d"
          % (located, seen))
    print("  header decode ends on FriendlyName: %d of %d; of those the size dword 16 bytes after it equals the "
          "script's length in %d, and the walk from there lands on the epilogue in %d"
          % (header, seen, header_sized, header_walk))
    print("  NativeToken at payload_end-7 (payload_end-9 when Net) equals the script's declared index: "
          "%d of %d joinable; %d carry a token where the script declares none, %d the other way"
          % (token_ok, joined, token_unset, token_declared_only))
    for line in exceptions:
        print("    %s" % line)
    return 0


def header_report(path, quiet=False):
    """What the header's encoded values are, for a package or a System directory, classes included.

    The decode is aligned by requiring a value to be the export's own name index -- `FriendlyName` -- and then
    every value in front of it is classified by what it points at: zero, an import, a function with this one's
    name in another outer (`Super` for a function), another object in the same outer (`Next`), or a child of
    this export (`Children`).

    Classes are the control: a class runs the same `UStruct::Serialize` and has no `UFunction` tail, so a count
    that is constant for both kinds, and unchanged by a class's child count, is a fixed header rather than one
    reference per child.
    """
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    from ue2pkg import Package                                # noqa: PLC0415 - only for a real package

    files = ([os.path.join(path, f) for f in sorted(os.listdir(path)) if f.lower().endswith(".u")]
             if os.path.isdir(path) else [path])
    counts = {"Class": collections.Counter(), "Function": collections.Counter()}
    kind = {"Class": [collections.Counter() for _ in range(6)],
            "Function": [collections.Counter() for _ in range(6)]}
    sized = {"Class": collections.Counter(), "Function": collections.Counter()}
    epilogue = bytes([0x04, 0x0B, 0x47])
    for one in files:
        pkg = Package(one)
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        children = collections.defaultdict(set)
        for k in pkg.exports:
            if k["outer"] > 0:
                children[k["outer"]].add(k["index"] + 1)
        for e in pkg.exports:
            what = pkg.class_name_of(e)
            if what not in counts:
                continue
            pay = pkg.data[e["offset"]:e["offset"] + e["size"]]
            name = pkg.name(e["name"])
            kids = children[e["index"] + 1]
            off, values = 0, []
            while len(values) < 400:
                try:
                    value, off = read_index(pay, off)
                except IndexError:
                    values = None
                    break
                if value == e["name"]:
                    break
                values.append(value)
            if values is None or len(values) >= 400 or not values:
                continue
            counts[what][len(values)] += 1
            for i, v in enumerate(values[:6]):
                c = kind[what][i]
                if v == 0:
                    c["zero"] += 1
                elif v > 0 and v <= len(pkg.exports):
                    target = pkg.exports[v - 1]
                    if v in kids:
                        c["child"] += 1
                    elif pkg.name(target["name"]) == name:
                        c["same-name"] += 1
                    elif pkg.class_name_of(target) == "Function":
                        c["other function"] += 1
                    else:
                        c["other export"] += 1
                elif v < 0 and -v <= len(pkg.imports):
                    c["import"] += 1
                else:
                    c["out of range"] += 1
            # The fixed run after the name: is there a dword that is exactly the distance to the script's
            # end? A size field in front of the script would be one, whatever the script's length.
            end = None
            n = len(pay)
            if n >= 10 and pay[n - 10:n - 7] == epilogue:
                end = n - 7
            elif n >= 12 and pay[n - 12:n - 9] == epilogue:
                end = n - 9
            if end is None:
                continue
            for k in (4, 8, 12, 16, 20):
                if off + k + 4 > end:
                    break
                if struct.unpack_from("<I", pay, off + k)[0] == end - (off + k + 4):
                    sized[what][k + 4] += 1

    for what in ("Function", "Class"):
        print("%s exports whose header ends on FriendlyName: %d" % (what, sum(counts[what].values())))
        print("  values in front of it: %s" % dict(sorted(counts[what].most_common(6))))
        print("  %-4s %8s %7s %10s %13s %7s %6s" %
              ("", "zero", "import", "same-name", "other function", "child", "other"))
        for i in range(6):
            c = kind[what][i]
            if not sum(c.values()):
                continue
            print("  v%-3d %8d %7d %10d %13d %7d %6d" %
                  (i, c["zero"], c["import"], c["same-name"], c["other function"], c["child"],
                   c["other export"] + c["out of range"]))
        print("  dword = the distance to the script's end at name_end+%s: %s" %
              ("k", dict(sorted(sized[what].items()))))
    return 0


def start_report(path):
    """Where the script starts: three independent readings of the same offset, for a package or a directory.

    1. the **smallest** payload after `FriendlyName` -- an empty body still costs the epilogue and the trailer, so the
       floor of that distribution is the fixed run's length plus 3 plus 7 (or 9 for a Net function);
    2. how **deep** the walk from `name_end + 16` gets before it refuses -- a wrong start desynchronises within a
       token or two, a right one decodes tens of bytes and then stops on an opcode the table does not name;
    3. the dword 16 bytes past the name against the physical script length, which is what a size field would carry.
    """
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    from ue2pkg import Package                                # noqa: PLC0415 - only for a real package

    files = ([os.path.join(path, f) for f in sorted(os.listdir(path)) if f.lower().endswith(".u")]
             if os.path.isdir(path) else [path])
    table = Table()
    epilogue = bytes([0x04, 0x0B, 0x47])
    tail = collections.Counter()
    depth = collections.Counter()
    word = collections.Counter()
    smallest = None
    for one in files:
        pkg = Package(one)
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        for e in pkg.exports:
            if pkg.class_name_of(e) != "Function":
                continue
            pay = pkg.data[e["offset"]:e["offset"] + e["size"]]
            n = len(pay)
            off, last = 0, None
            aligned = True
            for _ in range(6):
                try:
                    last, off = read_index(pay, off)
                except IndexError:
                    aligned = False
                    break
            if not aligned or last != e["name"]:
                continue
            rest = n - off
            tail[rest] += 1
            smallest = rest if smallest is None else min(smallest, rest)
            if n < 10 or pay[n - 10:n - 7] != epilogue:
                continue
            end = n - 7
            start = off + 16
            if start >= end:
                continue
            try:
                nodes = parse(pay[start:end], table)
            except Refused as exc:
                text = str(exc)
                m = re.match(r"0x([0-9a-f]+)", text)
                got = int(m.group(1), 16) if m else 0
                depth["under 4" if got < 4 else "4-15" if got < 16 else "16-63" if got < 64
                      else "64-255" if got < 256 else "256 or more"] += 1
            else:
                if sum(x["end"] - x["offset"] for x in nodes) == end - start:
                    depth["walked to the epilogue"] += 1
                else:
                    depth["stopped short"] += 1
            sized = struct.unpack_from("<I", pay, off + 12)[0]
            word["equal" if sized == end - start else ("larger" if sized > end - start else "smaller")] += 1
    if smallest is None:
        print("no Function export decoded")
        return 1
    print("smallest payload after FriendlyName: %d bytes" % smallest)
    print("  the ten smallest (bytes -> payloads): %s" % dict(sorted(tail.items())[:10]))
    print("walk from name_end + 16 got this far before refusing: %s" % dict(depth.most_common()))
    print("dword at name_end + 12 against the physical script length: %s" % dict(word.most_common()))
    return 0



dis_parse = parse


def scan_report(path, lo=8, hi=40):
    """Where the script starts, measured instead of assumed: every candidate start is walked.

    `start_report` tests the one offset a fixed 16-byte run predicts. This pass drops that assumption: for every
    payload whose six-value header ends on its own name index and whose epilogue sits at the trailer position it
    walks from **every** `name_end + delta` in `[lo, hi]` and keeps the deltas whose token walk lands exactly on
    the epilogue. Three numbers come out of one sweep:

    * the delta histogram -- a sharp peak is the header's length measured by content, while a flat profile would
      say no fixed run exists and the bytes after the name are part of the script;
    * how many payloads have exactly one clean delta, i.e. whose start is pinned rather than chosen;
    * for the peak delta, whether the dword in front of it equals the script's length -- the size-field question
      U13 is open on, asked at the start the content chose rather than at the one the reader assumed.

    The ceiling is the opcode table: a script that stops on an opcode the table does not name cannot walk from
    anywhere, so a payload refused at every delta is counted as `none` and is not evidence about the start.
    """
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    from ue2pkg import Package                                # noqa: PLC0415 - only for a real package

    files = ([os.path.join(path, f) for f in sorted(os.listdir(path)) if f.lower().endswith(".u")]
             if os.path.isdir(path) else [path])
    table = Table()
    epilogue = bytes([0x04, 0x0B, 0x47])
    deltas = list(range(lo, hi + 1))
    clean = collections.Counter()
    tried = collections.Counter()
    sized = collections.defaultdict(collections.Counter)
    smallest = collections.Counter()
    unique = choices = none = 0
    for one in files:
        pkg = Package(one)
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        for e in pkg.exports:
            if pkg.class_name_of(e) != "Function":
                continue
            pay = pkg.data[e["offset"]:e["offset"] + e["size"]]
            n = len(pay)
            if n < 24:
                continue
            last, off = None, 0
            try:
                for _ in range(6):
                    last, off = read_index(pay, off)
            except IndexError:
                continue
            if last != e["name"]:
                continue
            if pay[n - 10:n - 7] == epilogue:
                end = n - 7
            elif pay[n - 12:n - 9] == epilogue:
                end = n - 9
            else:
                continue
            hits = []
            for delta in deltas:
                start = off + delta
                if start + 4 > end:
                    continue
                tried[delta] += 1
                try:
                    nodes = parse(pay[start:end], table)
                except (Refused, IndexError, struct.error):
                    continue
                if sum(x["end"] - x["offset"] for x in nodes) == end - start:
                    clean[delta] += 1
                    hits.append((delta, end - start))
            if not hits:
                none += 1
                continue
            if len(hits) == 1:
                unique += 1
            else:
                choices += 1
            smallest[min(d for d, _ in hits)] += 1
            for delta, length in hits:
                word = struct.unpack_from("<I", pay, off + delta - 4)[0]
                sized[delta]["equal" if word == length else ("larger" if word > length else "smaller")] += 1
    total = unique + choices + none
    if not total:
        print("no Function export decoded")
        return 1
    name = os.path.basename(path.rstrip(os.sep)) or path
    print("%s: %d Function payloads with a six-value header ending on their own name and a located epilogue"
          % (name, total))
    print("  a clean walk from name_end+delta to the epilogue, per delta (clean / tried):")
    for delta in deltas:
        if not tried[delta]:
            continue
        print("    +%-2d  %5d / %5d  %5.1f%%%s"
              % (delta, clean[delta], tried[delta], 100.0 * clean[delta] / tried[delta],
                 "   <- the fixed run start_report assumes" if delta == 16 else ""))
    if clean:
        peak, hits = clean.most_common(1)[0]
        print("  peak delta +%d with %d clean walks" % (peak, hits))
    print("  payloads whose start is pinned: %d exactly one clean delta, %d more than one, %d none"
          % (unique, choices, none))
    print("  smallest clean delta per payload: %s" % dict(sorted(smallest.items())))
    for delta, _ in clean.most_common(4):
        print("  +%-2d: the dword in front of that start against the script's length: %s"
              % (delta, dict(sized[delta].most_common())))
    return 0


# ==== new anchor block, spliced over FUNC_DECL .. argparser ====

# ==== anchor block v2: class- and state-owned declarations ====

FUNC_DECL = re.compile(r"^[ \t]*(?:(?:simulated|static|final|latent|native|protected|private|public)\s+)*"
                       r"(?:function|event)\s+(?:([\w<>\[\]]+)\s+)?(\w+)\s*\(",
                       re.IGNORECASE | re.MULTILINE)
# The state-block header this module carried before UNKNOWNS U24, kept as a control: it wanted `state` and a `{`
# in one run anywhere in the text, so it read 518 blocks -- nine of them no declaration at all -- against the one
# rule's 554, and it cannot see `state() Name` (every state in `Engine.Mover`), `state(0) Name` or a qualified
# `extends`. `state_spans` reads `class-text-bodies.state_declarations`; this pattern only counts the delta.
STATE_LOCAL = re.compile(r"\bstate\s*(?:\([^)]*\))?\s*(\w*)\s*\{", re.IGNORECASE)

_CTB = []


def ctb_tool():
    """`tools/class-text-bodies.py`, loaded by path -- it owns the one state-header rule (UNKNOWNS U24)."""
    if not _CTB:
        import importlib.util                               # noqa: PLC0415 - loaded only when a text is read
        spec = importlib.util.spec_from_file_location("sg1_class_text_bodies",
                                                      os.path.join(ROOT, "tools", "class-text-bodies.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _CTB.append(module)
    return _CTB[0]

# The first statement's leading token where the source fixes it *and the emitter writes that token first*.
# `return <literal>;` qualifies: `EX_Return` is the statement's first byte. `if (...)` and `assert (...)` do not --
# this compiler evaluates the condition first and emits the conditional jump behind it, so an `if`-anchored payload
# would be searched for a `07` that is not its first byte at all (measured 2026-11-12: with the two patterns in the
# list, 597 of 716 anchored payloads whose expected byte was absent from the payload entirely were `07`-anchored).
FIRST_STATEMENT = [
    (re.compile(r"return\s*;"), "none"),
    (re.compile(r"return\s+true\s*;", re.IGNORECASE), "true"),
    (re.compile(r"return\s+false\s*;", re.IGNORECASE), "false"),
    (re.compile(r"return\s+0\s*;"), "zero"),
    (re.compile(r"return\s+1\s*;"), "one"),
]

# The literal's opcode is chosen by the *declared return type*, not by the source alone (measured 2026-11-12).
# A function declared with no return type writes `return <expr>;` as a bare `Return Nothing` -- the value is
# dropped, `04 0b` -- and that single rule accounts for 69 of the 104 payloads the type-blind anchor missed; a
# `float` function writes `04 1e` plus the float (11), a `byte` function `04 24` plus the byte (6), and only
# `bool`/`int` reach the `04 25`/`04 26`/`04 27`/`04 28` the first version assumed for every body. A return type
# with no measured rule is left unanchored rather than guessed, so the denominator stays honest.
RETURN_OPS = {
    ("", "none"): b"\x04\x0b", ("", "true"): b"\x04\x0b", ("", "false"): b"\x04\x0b",
    ("", "zero"): b"\x04\x0b", ("", "one"): b"\x04\x0b",
    ("bool", "none"): b"\x04\x0b", ("bool", "true"): b"\x04\x27", ("bool", "false"): b"\x04\x28",
    ("bool", "zero"): b"\x04\x25", ("bool", "one"): b"\x04\x26",
    ("int", "none"): b"\x04\x0b", ("int", "zero"): b"\x04\x25", ("int", "one"): b"\x04\x26",
    ("byte", "none"): b"\x04\x0b", ("byte", "zero"): b"\x04\x24\x00", ("byte", "one"): b"\x04\x24\x01",
    ("float", "none"): b"\x04\x0b", ("float", "zero"): b"\x04\x1e\x00\x00\x00\x00",
    ("float", "one"): b"\x04\x1e\x00\x00\x80\x3f",
}


def _body_start(text, at):
    """The first statement of the body whose `{` follows `at`, with whitespace and comments stripped."""
    i = text.find("{", at)
    if i < 0:
        return None
    i += 1
    while i < len(text):
        while i < len(text) and text[i] in " \t\r\n":
            i += 1
        if text.startswith("//", i):
            j = text.find("\n", i)
            i = len(text) if j < 0 else j + 1
        elif text.startswith("/*", i):
            j = text.find("*/", i)
            i = len(text) if j < 0 else j + 2
        else:
            break
    return text[i:]


def first_statement_kind(text, at):
    """Which `return` form the body that opens after `at` starts with, or None."""
    body = _body_start(text, at)
    if body is None:
        return None
    for pattern, kind in FIRST_STATEMENT:
        if pattern.match(body):
            return kind
    return None


def first_statement_ops(text, at, rettype=None):
    """The opcode bytes the shipped compiler writes first for the body that opens after `at`, or None.

    `rettype` is the declaration's own return type (`None` for a `function Foo()`), because the emitted literal
    depends on it: see `RETURN_OPS`.
    """
    kind = first_statement_kind(text, at)
    if kind is None:
        return None
    return RETURN_OPS.get(((rettype or "").strip().lower(), kind))


def has_body(text, at):
    """False when the declaration ends in `;` before any `{` — a `native` or forward declaration.

    `_body_start` takes the first `{` after the parameter list, and for a `native` declaration that is the *next*
    function's body. Measured 2026-11-12: `simulated native function rotator Weapon.GetErrorVec(...)` was paired
    with the following `return 0;`, so the payload was searched for a literal its body never had — two of the ten
    "no measured rule for that return type" rows were this, not a return-type question.
    """
    brace = text.find("{", at)
    semi = text.find(";", at)
    return brace >= 0 and (semi < 0 or brace < semi)


def state_blocks(text):
    """`(name, body)` for every `state <name> { ... }` block in a class's ScriptText, by brace matching.

    A `Function` export owned by a `State` export carries that state's body, and the class's own ScriptText is the
    only place the declaration exists -- but the offsets inside a returned `body` are already relative to it, so
    `first_statement_kind` must be handed `m.end()` and never `m.end() - offset` (an off-by-the-block-offset
    version read the wrong `{` and turned a 92-of-93 peak into a flat histogram over +16..+39).
    """
    return [(name, text[start:end]) for name, start, end in state_spans(text)]


def state_parents(text):
    """`{state: the state it extends}` for every `state X extends Y` header in a class's ScriptText.

    The clause is the state's own super: `Super.F()` inside `ClientPreparingToFire extends PreparingToFire` names
    `PreparingToFire.F`, not the class parent's. The name is returned as written (lower-cased, possibly
    qualified), and a state with no clause is absent rather than mapped to `""` -- the emitter's lookup falls back
    to the parent class only when the clause is missing.
    """
    return {d["name"].lower(): d["parent"].strip().lower()
            for d in ctb_tool().state_declarations(text) if (d["parent"] or "").strip()}


def state_spans(text):
    """`(name, body_start, body_end)` for every `state ... { ... }` block, from the one header rule.

    `class-text-bodies.state_declarations` reads every spelling the corpus uses -- `state Name`, `state() Name`,
    `state(0) Name`, a modifier word (`simulated state ZoomingIn`), a qualified `extends`, the capital `State` --
    and brace-matches on a comment- and literal-masked copy, so a `{` in a string cannot close a block early.
    """
    return [(d["name"].lower(), d["start"] + 1, d["end"] - 1)
            for d in ctb_tool().state_declarations(text)]


def strip_states(text):
    """The class text with every `state <name> { ... }` block blanked to spaces, offsets unchanged.

    A state's functions are declared *inside* the class text, so a class-level pass over the whole text matches
    them too -- and the class-level key is then searched for a literal only the state's body contains. Measured
    2026-11-12 on `Engine.u`'s `Weapon.IsFiring`, whose class body is `return ((Instigator != None) && ...)`
    (not an anchor, so it is skipped) while a state's `IsFiring` opens `return true;`: the class-level export was
    anchored on the state's bytes and became one of the 13 unmatched payloads. Blanking keeps every offset valid,
    so `first_statement_kind` can still be handed `m.end()` on the result.
    """
    out = list(text)
    for _name, start, end in state_spans(text):
        for k in range(start, min(end + 1, len(out))):
            if out[k] not in "\r\n":
                out[k] = " "
    return "".join(out)


def anchor_report(path, lo=8, hi=40, name_rows=0):
    """Where the script starts, anchored by the source rather than by a walk.

    The walk alone cannot answer it: `--start-scan` finds a clean walk from **every** delta between +11 and +16
    on 99% of payloads, because most bytes decode as one-byte opcodes and a garbage stream still consumes the
    payload exactly. So the anchor is content. Each `Function` export's class ships its `ScriptText`, and a body
    that opens with `return true;` (`return false;`, `return;`, `return 0/1;`) fixes its first opcode bytes -- but
    only together with the declaration's own return type, which chooses the literal (`RETURN_OPS`), and only for
    the class that *owns* the export: a name declared once in a package is not an anchor for the same name in
    another class. Both rules are load-bearing. Keying by name alone paired `Engine.u`'s one `Destroyed`
    declaration with every same-named export in the package, and left 658 anchored payloads of which 225 sat at
    +16.

    A `Function` export owned by a `State` export is keyed by (class, state, function) instead: a state's body is
    its own, so the class-level declaration is not evidence for it, but the class's ScriptText does carry the
    `state <name> { ... }` block and the declaration is there. Over the 18 packages that adds 93 anchored payloads
    of which **92** sit at +16 and all 92 walk; with the 441 class-owned ones the total is **534 anchored, 514 at
    +16**.

    A fixed header length is a peak at one delta against a flat control everywhere else, and the same bytes
    searched from offset 0 should never hit. A body a class declares twice is dropped rather than guessed; the
    anchored count is printed so the denominator is visible. `--lists N` names each residue row instead of only
    counting it -- the expected bytes, what the payload carries at +16 instead, and whether those bytes walk --
    because the residue is where the next question is and its names are only one read away. A declaration with **no
    body** (`native`, or a `function Foo();` that a state implements) is not an anchor either: the body finder would
    take the *next* function's `{`, and its own payload is the empty script, so those payloads are checked as a
    prediction (82 of 82 empty) rather than counted as misses.
    """
    import importlib.util                                  # noqa: PLC0415 - only for the shipped source

    spec = importlib.util.spec_from_file_location("pkg_script_text",
                                                  os.path.join(ROOT, "tools", "pkg-script-text.py"))
    pst = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pst)
    spec2 = importlib.util.spec_from_file_location("ue2pkg_scan", os.path.join(ROOT, "tools", "ue2pkg.py"))
    ue2 = importlib.util.module_from_spec(spec2)
    spec2.loader.exec_module(ue2)

    files = ([os.path.join(path, f) for f in sorted(os.listdir(path)) if f.lower().endswith(".u")]
             if os.path.isdir(path) else [path])
    table = Table()
    epilogue = bytes([0x04, 0x0B, 0x47])
    deltas = list(range(lo, hi + 1))
    hit = collections.Counter()
    walked = collections.Counter()
    hit_state = collections.Counter()
    walked_state = collections.Counter()
    opcodes = collections.Counter()
    unmatched_by_op = collections.Counter()
    unmatched_shape = collections.Counter()
    unrouted = collections.Counter()
    sized = collections.Counter()
    anchored = anchored_state = located = at_zero = unmatched = unmatched_state = twice = 0
    no_body = unrouted_empty = no_body_empty = 0
    blocks_rule = blocks_local = 0
    # Named residue: a count says a population exists, a name says what to read next. Each row is one payload the
    # anchor could not place, with the bytes its own source fixed and the bytes it actually carries at +16.
    residue_rows = []
    twice_rows = []
    unrouted_rows = []
    no_body_rows = []
    no_body_scripted = []
    unrouted_empty_rows = []
    unrouted_scripted_rows = []
    unroutable = {}
    no_body_keys = {}
    for one in files:
        pkg = ue2.Package(one)
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        names = [pkg.name(e["name"]).lower() for e in pkg.exports]
        # A Function export names its class only through its `Outer`, and a state-owned one names a State: a
        # class-scoped key is what keeps one class's `return false;` from anchoring every same-named payload.
        decls = collections.Counter()
        expected = {}
        decl_info = {}
        bodied_keys = set()
        for ci, cls in enumerate(pkg.exports):
            if pkg.class_name_of(cls) != "Class":
                continue
            text = pst.script_text(pkg, cls)
            if not text:
                continue
            cname = names[ci]
            spans = state_spans(text)
            blocks_rule += len(spans)
            blocks_local += len(STATE_LOCAL.findall(text))
            blocks = [(cname, None, strip_states(text))] + [(cname, sname, body)
                                                           for sname, body in state_blocks(text)]
            for owner_class, sname, body in blocks:
                for m in FUNC_DECL.finditer(body):
                    key = (owner_class, sname, (m.group(2) or "").lower())
                    rtype = (m.group(1) or "").strip().lower()
                    hb = has_body(body, m.end())
                    if hb:
                        bodied_keys.add(key)
                    kind = first_statement_kind(body, m.end())
                    if kind is None:
                        continue
                    if not hb:
                        no_body += 1
                        no_body_rows.append((os.path.basename(one), key, rtype, kind))
                        no_body_keys.setdefault(key, (rtype, kind))
                        continue
                    want = RETURN_OPS.get((rtype, kind))
                    if want is None:
                        unrouted["%s/%s" % (rtype or "void", kind)] += 1
                        unrouted_rows.append((os.path.basename(one), owner_class, sname,
                                              m.group(2), rtype, kind))
                        unroutable.setdefault(key, (rtype, kind))
                        continue
                    decls[key] += 1
                    expected.setdefault(key, want)
                    decl_info.setdefault(key, (rtype, kind))
        for key, count in list(decls.items()):
            if count != 1:
                expected.pop(key, None)
                twice += 1
                twice_rows.append((os.path.basename(one), key, count, decl_info.get(key, ("", ""))))
                unroutable.pop(key, None)
        # A key declared both as a stub and with a body is not ambiguous: only the bodied declaration could have
        # produced a script. Two functions do this -- `Weapon.GetErrorVec` and `Weapon.GetFireStart`, each declared
        # `native` and again with a body -- and calling them bodiless produced a "contradiction" that was the key's,
        # not the rule's.
        if bodied_keys & set(no_body_keys):
            no_body_keys = {k: v for k, v in no_body_keys.items() if k not in bodied_keys}
            no_body_rows = [r for r in no_body_rows if r[1] in no_body_keys]
            no_body = len(no_body_rows)
        for i, e in enumerate(pkg.exports):
            if pkg.class_name_of(e) != "Function":
                continue
            outer = e["outer"]
            if outer < 1 or outer > len(pkg.exports):
                continue
            owner = pkg.exports[outer - 1]
            ocls = pkg.class_name_of(owner)
            if ocls == "State":
                so = owner["outer"]
                if so < 1 or so > len(pkg.exports):
                    continue
                key = (names[so - 1], names[outer - 1], names[i])
                is_state = True
            else:
                key = (names[outer - 1], None, names[i])
                is_state = False
            want = expected.get(key)
            routable = want is not None
            if not routable and key not in unroutable and key not in no_body_keys:
                continue
            pay = pkg.data[e["offset"]:e["offset"] + e["size"]]
            n = len(pay)
            if n < 24:
                continue
            last, off = None, 0
            try:
                for _ in range(6):
                    last, off = read_index(pay, off)
            except IndexError:
                continue
            if last != e["name"]:
                continue
            if pay[n - 10:n - 7] == epilogue:
                end = n - 7
            elif pay[n - 12:n - 9] == epilogue:
                end = n - 9
            else:
                continue
            if key in no_body_keys:
                # A declaration with no body (`native`, or a `function Foo();` a state implements) must have been
                # compiled to an empty script. That is a prediction, so count both sides rather than excluding the
                # population: 84 of 84 hold it, which is what says the four former "empty body" residues were the
                # parser's own mispairing and not a compiler behaviour.
                if pay[off + 16:end] == epilogue:
                    no_body_empty += 1
                else:
                    no_body_scripted.append((os.path.basename(one), key, end - (off + 16),
                                             pay[off + 16:off + 22].hex(" ")))
                continue
            if not routable:
                # A declaration whose return type has no measured rule cannot be anchored, but its payload can still
                # answer one question: was the body compiled empty? Eight of the ten do exactly that, so no literal
                # encoding was ever exercised for them and the missing rule does not apply.
                if pay[off + 16:end] == epilogue:
                    unrouted_empty += 1
                    unrouted_empty_rows.append((os.path.basename(one), key, unroutable[key]))
                else:
                    # A rule is missing for this return type and the payload does carry a script, so its first
                    # bytes are the literal the compiler emitted: print them instead of leaving the rule to guess.
                    unrouted_scripted_rows.append((os.path.basename(one), key, unroutable[key],
                                                   end - (off + 16), pay[off + 16:off + 24].hex(" ")))
                continue
            located += 1
            anchored += 1
            opcodes[want.hex()] += 1
            if is_state:
                anchored_state += 1
            if pay[:len(want)] == want:
                at_zero += 1
            found = False
            for delta in deltas:
                pos = off + delta
                if pos + len(want) > end:
                    continue
                if pay[pos:pos + len(want)] != want:
                    continue
                found = True
                hit[delta] += 1
                if is_state:
                    hit_state[delta] += 1
                try:
                    nodes = parse(pay[pos:end], table)
                except (Refused, IndexError, struct.error):
                    continue
                if sum(x["end"] - x["offset"] for x in nodes) == end - pos:
                    walked[delta] += 1
                    if is_state:
                        walked_state[delta] += 1
            if not found:
                unmatched += 1
                unmatched_by_op[want.hex()] += 1
                unmatched_shape[pay[off + 16:end][:2].hex()] += 1
                at16 = pay[off + 16:end]
                walk16 = "no-script"
                if at16:
                    try:
                        nodes = parse(at16, table)
                        used = sum(x["end"] - x["offset"] for x in nodes)
                        walk16 = ("walks %d tok / %d bytes" % (len(nodes), used) if used == len(at16)
                                  else "stops after %d of %d bytes" % (used, len(at16)))
                    except (Refused, IndexError, struct.error) as exc:
                        walk16 = "refused: %s" % exc
                residue_rows.append((os.path.basename(one), key, want.hex(" "), at16[:6].hex(" "),
                                     walk16, struct.unpack_from("<I", pay, off + 12)[0], len(at16),
                                     decl_info.get(key, ("", ""))))
                if is_state:
                    unmatched_state += 1
            elif off + 16 + len(want) <= end and pay[off + 16:off + 16 + len(want)] == want:
                # Only the rows whose start is the claimed +16 say anything about the dword at +12: a match at
                # +18 or +21 is a second occurrence of the same bytes, not the start.
                word = struct.unpack_from("<I", pay, off + 12)[0]
                sized[word - (end - (off + 16))] += 1
    name = os.path.basename(path.rstrip(os.sep)) or path
    print("%s: %d anchored payloads (ScriptText fixes the first opcode) of %d with a located epilogue"
          % (name, anchored, located))
    print("  anchored opcodes: %s" % dict(opcodes.most_common()))
    print("  by owner: %d class function(s), %d owned by a State"
          % (anchored - anchored_state, anchored_state))
    print("  state blocks: %d read with the one header rule, %d matched by the local pattern it replaced"
          % (blocks_rule, blocks_local))
    print("  not anchored: %d declaration(s) made twice under one key, %d whose return type has no measured rule"
          " (%d of those payloads compile empty, so no literal was exercised; %s), %d with no body at all"
          % (twice, sum(unrouted.values()), unrouted_empty, dict(unrouted.most_common(4)), no_body))
    if no_body:
        print("  a declaration with no body must compile empty: %d such payloads, %d empty, %d carrying a script"
              % (no_body_empty + len(no_body_scripted), no_body_empty, len(no_body_scripted)))
    print("  a match at name_end+delta (match / at+distance, clean walk from there):")
    for delta in deltas:
        if not hit[delta]:
            continue
        print("    +%-2d  %4d / %4d  %4d walk%s"
              % (delta, hit[delta], anchored, walked[delta],
                 "   <- the fixed run start_report assumes" if delta == 16 else ""))
    if hit:
        peak, most = hit.most_common(1)[0]
        print("  peak delta +%d with %d of %d anchored payloads and %d clean walks"
              % (peak, most, anchored, walked[peak]))
    if anchored_state:
        print("  state-owned only: %d anchored, %d at +16 (%d walk), no match at any delta: %d"
              % (anchored_state, hit_state[16], walked_state[16], unmatched_state))
    print("  no delta matched: %d; by the script's own first two bytes at +16: %s;"
          " the same bytes at payload offset 0: %d"
          % (unmatched, dict(unmatched_shape.most_common()), at_zero))
    if unmatched_by_op:
        print("    of those, by anchored opcode: %s" % dict(unmatched_by_op.most_common()))
    # The dword at name_end+12 against the script's own length (name_end+16 .. the epilogue). Zero means the
    # field is that length; a positive residue is what the field counts beyond it.
    if sized:
        exact = sized.get(0, 0)
        print("  dword at name_end+12 minus the script's length, over the payloads whose start is +16: %s"
              % dict(sorted(sized.items())[:8]))
        print("    equal in %d of %d (%.1f%%), and never negative: %s"
              % (exact, sum(sized.values()), 100.0 * exact / sum(sized.values()),
                 "yes" if min(sorted(sized)) >= 0 else "no (min %d)" % min(sorted(sized))))
    # Named residue. A count of 13 is not actionable; these rows are, and each one reads as a question about that
    # single function: what its own source says the first byte is, what the payload carries instead, and whether
    # the bytes at +16 walk as a script at all.
    if name_rows and residue_rows:
        empties = sum(1 for r in residue_rows if r[5] == 3 and r[3] == "04 0b 47")
        print("  named residue (%d payload(s), up to %d named, %d an empty compiled body):"
              % (len(residue_rows), name_rows, empties))
        for pkgname, key, want, at16, walk16, word, slen, (rtype, kind) in residue_rows[:name_rows]:
            print("    %-12s %s%s.%s  declared %s/%s  want %s  at+16 %s  script %d bytes"
                  "  dword@+12 %+d  %s%s"
                  % (pkgname, key[0], ("[state %s]" % key[1]) if key[1] else "", key[2],
                     rtype or "void", kind, want, at16 or "-", slen, word - slen, walk16,
                     "  <- an empty body, not a start read late" if (slen == 3 and at16 == "04 0b 47") else ""))
    if name_rows and unrouted_empty_rows:
        print("  unanchored but compiled empty, so no literal was exercised (%d):" % len(unrouted_empty_rows))
        for pkgname, key, (rtype, kind) in unrouted_empty_rows[:name_rows]:
            print("    %-12s %s%s.%s  declared %s/%s"
                  % (pkgname, key[0], ("[state %s]" % key[1]) if key[1] else "", key[2],
                     rtype or "void", kind))
    if name_rows and no_body_rows:
        print("  no body to anchor on a `native`, a state-implemented or a forward declaration (%d):"
              % len(no_body_rows))
        for pkgname, key, rtype, kind in no_body_rows[:name_rows]:
            print("    %-12s %s%s.%s  %s/%s"
                  % (pkgname, key[0], ("[state %s]" % key[1]) if key[1] else "", key[2],
                     rtype or "void", kind))
    if no_body_scripted:
        print("  CONTRADICTION, a bodiless declaration with a script (%d):" % len(no_body_scripted))
        for pkgname, key, length, head in no_body_scripted[:max(name_rows, 10)]:
            print("    %-12s %s%s.%s  script %d bytes  at+16 %s"
                  % (pkgname, key[0], ("[state %s]" % key[1]) if key[1] else "", key[2], length, head))
    if name_rows and twice_rows:
        print("  dropped, declared twice under one key (%d):" % len(twice_rows))
        for pkgname, key, count, (rtype, kind) in twice_rows[:name_rows]:
            print("    %-12s %s%s.%s  x%d  %s/%s"
                  % (pkgname, key[0], ("[state %s]" % key[1]) if key[1] else "", key[2], count,
                     rtype or "void", kind))
    if name_rows and unrouted_rows:
        print("  unanchored, no measured rule for that return type (%d):" % len(unrouted_rows))
        for pkgname, cname, sname, fname, rtype, kind in unrouted_rows[:name_rows]:
            print("    %-12s %s%s.%s  %s/%s"
                  % (pkgname, cname, ("[state %s]" % sname) if sname else "", fname, rtype or "void", kind))
    print("  unanchored payloads carrying a script (each one is a literal rule to measure): %d"
          % len(unrouted_scripted_rows))
    if name_rows and unrouted_scripted_rows:
        for pkgname, key, (rtype, kind), slen, at16 in unrouted_scripted_rows[:name_rows]:
            print("    %-12s %s%s.%s  %s/%s  script %d bytes  at+16 %s"
                  % (pkgname, key[0], ("[state %s]" % key[1]) if key[1] else "", key[2],
                     rtype or "void", kind, slen, at16))
    return 0


def _spans_with_op(data, table):
    """`(start, end, kind, opcode)` for every token's own bytes, following the table's grammar.

    kind is `opcode`, `index` or `fixed`, and the fourth field is the opcode of the token that owns the span (for a
    token's own `opcode` span, itself). This is a position-aware copy of `parse`'s walk (that one builds a tree and
    drops operand offsets), and it exists for one reason: a compact index operand is the one thing the package loader
    rewrites on the way into memory, so a RAM search for a function's code has to leave those bytes open.
    Measured on a 128 MiB dump of a loaded `M00`: `StargateHUD.DrawOrderTarget`'s log call reads `b8 2a` in the
    package and `a0 1e 26 01` in the guest, an index widened to four bytes, while its `07 cd 00` jump is unchanged.
    """
    spans = []

    def token(pos):
        if pos >= len(data):
            raise Refused("%#x: ran off the end" % pos)
        op = data[pos]
        pattern, _name = table.pattern(op)
        if pattern == "bad-token":
            raise Refused("%#x: opcode %02x is the walker's bad-token case" % (pos, op))
        spans.append((pos, pos + 1, "opcode", op))
        q = pos + 1
        for item in (pattern.split(",") if pattern else []):
            if item == "expr":
                q, _op = token(q)
            elif item == "parms":
                while True:
                    q, child_op = token(q)
                    if child_op == 0x16:
                        break
            elif item == "case":
                value = struct.unpack_from("<H", data, q)[0]
                spans.append((q, q + 2, "case", op))
                q += 2
                if value != 0xFFFF:
                    q, _op = token(q)
            elif item == "index":
                start = q
                if q >= len(data):
                    raise Refused("%#x: index of opcode %02x runs off the end" % (pos, op))
                b = data[q]
                q += 1
                cont = b & 0x40
                while cont and q < len(data):
                    b = data[q]
                    q += 1
                    cont = b & 0x80
                spans.append((start, q, "index", op))
            elif item.startswith("bytes:"):
                n = int(item.split(":", 1)[1])
                if q + n > len(data):
                    raise Refused("%#x: opcode %02x wants %d operand bytes, %d left" % (pos, op, n, len(data) - q))
                spans.append((q, q + n, "fixed", op))
                q += n
            elif item == "str":
                end = data.find(b"\0", q)
                if end < 0:
                    raise Refused("%#x: string operand of %02x is not NUL-terminated" % (pos, op))
                spans.append((q, end + 1, "fixed", op))
                q = end + 1
            elif item == "utf16":
                start = q
                while True:
                    if q + 2 > len(data):
                        raise Refused("%#x: UTF-16 string operand of %02x is not NUL-terminated" % (pos, op))
                    unit = struct.unpack_from("<H", data, q)[0]
                    q += 2
                    if unit == 0:
                        break
                spans.append((start, q, "fixed", op))
            elif item == "labeltable":
                # A compact name index and a 4-byte code offset per entry, ending on the None name
                # (the same shape `parse` reads -- one pattern, two walkers).
                start = q
                while True:
                    # One byte, not six: a slice that ends exactly on the table (a `State` payload walked
                    # from its own start to the end marker) leaves the terminator five bytes -- a one-byte
                    # name and its four-byte offset -- and a six-byte guard refused all 166 state scripts.
                    if q >= len(data):
                        raise Refused("%#x: label table of %02x is not zero-terminated" % (pos, op))
                    name_index, q = read_index(data, q)
                    if q + 4 > len(data):
                        raise Refused("%#x: label table of %02x is not zero-terminated" % (pos, op))
                    q += 4
                    if name_index == 0:
                        break
                spans.append((start, q, "fixed", op))
            else:
                raise Refused("%#x: unknown pattern item %r in the table" % (pos, item))
        return q, op

    pos = 0
    while pos < len(data):
        pos, _op = token(pos)
    spans.sort()
    return spans


def operand_spans(data, table):
    """`(start, end, kind)` for every token's own bytes -- `_spans_with_op` without the owning opcode."""
    return [(a, b, k) for a, b, k, _op in _spans_with_op(data, table)]


# The compact-index operands that name an **export or import record** are the ones an export-table edit moves:
# a local/instance/default variable's property record, a cast's class record, a final call's function record, an
# object constant, a native parameter record, a struct comparison's struct, a struct member's property record, and
# the first operand of `DelegateFunction` (the delegate property record; the second is a name index). The other
# compact indices a body carries -- `VirtualFunction` (0x1b), `NameConst` (0x21), `GlobalFunction` (0x38),
# `DelegateProperty` (0x44) and `DelegateFunction`'s second operand -- index the **name** table, which an export
# edit never moves. Measured on the corpus: `1b 47`'s operand equals the called method's name index (`SetVisibility`
# 71 in StargateMenus), while `1c 05`'s names export 5 (`InitComponent`, a Function), and `38 50 06` (400) names
# name-table entry 400 (`VehicleCeaseFire`), not export 400 (an `IntProperty`). `GlobalFunction`'s operand is the
# same one a bare `F()` writes -- a name index for a virtual callee, which is every 0x38 in this corpus.
OBJECT_REF_OPS = {0x00, 0x01, 0x02, 0x13, 0x1C, 0x20, 0x29, 0x2E, 0x32, 0x33, 0x36}


def object_ref_spans(data, table):
    """`(start, end, value, opcode)` for every compact index a body carries that names an **object record**.

    `0x43 DelegateFunction` carries two indices and only the **first** is the delegate property's record; the
    second is the callee's name index. The spans come from the same grammar walk the parser uses, so an operand
    inside a nested call (`19 ...` context, `1b` parms) is found where the token's own bytes are.
    """
    out = []
    seen43 = 0
    for a, b, kind, op in _spans_with_op(data, table):
        if kind != "index":
            continue
        is_ref = op in OBJECT_REF_OPS
        if op == 0x43:
            is_ref = (seen43 % 2 == 0)
            seen43 += 1
        if not is_ref:
            continue
        v, _ = read_index(data, a)
        out.append((a, b, v, op))
    return out


def rewrite_refs(data, table, remap):
    """`(new_bytes, changed, problems)` after applying `remap(value) -> (new_value, problem|None)` to every
    object-record compact index in `data`. Bytes outside those operands are copied verbatim; a compact index that
    changes width is re-encoded, so the caller must re-read lengths (the script length and the payload survive in
    `locate`'s `start`/`end` bounds, and the size dword is the caller's to rewrite).
    """
    spans = object_ref_spans(data, table)
    if not spans:
        return data, 0, []
    out = bytearray()
    cursor, changed, problems = 0, 0, []
    for a, b, v, op in spans:
        out += data[cursor:a]
        nv, problem = remap(v)
        if problem:
            problems.append(problem)
        enc = write_index(nv)
        if enc != data[a:b]:
            changed += 1
        out += enc
        cursor = b
    out += data[cursor:]
    return bytes(out), changed, problems


def hex_pattern(data, spans, limit):
    """A search pattern for the guest's copy of a script: `??` marks each byte of a widened index operand.

    `limit` is in script bytes, so a pattern for "the first 48 bytes" covers whole operands and the caller cannot
    accidentally cut a four-byte index slot in half.
    """
    out, cursor, used = [], 0, 0
    for start, end, kind in spans:
        if start < cursor:
            continue
        if kind == "index" and used + (start - cursor) < limit:
            out.append(data[cursor:start].hex())
            out.append("??" * 4)
            used += (start - cursor) + 1
        elif used + (end - cursor) < limit:
            out.append(data[cursor:end].hex())
            used += end - cursor
        else:
            break
        cursor = end
    return "".join(out)


def function_script(path, want_class, want_function, table, hex_bytes=0):
    """One function's script, from the header to the epilogue, as a token tree.

    The start is `name_end + 16` (`--start` proves it), the end is the epilogue, so this is the first path that
    disassembles a shipped function end to end rather than from a guessed offset.
    """
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    from ue2pkg import Package                                # noqa: PLC0415 - only for a real package

    pkg = Package(path)
    pkg.read_names()
    pkg.read_imports()
    pkg.read_exports()
    epilogue = bytes([0x04, 0x0B, 0x47])
    for e in pkg.exports:
        if pkg.class_name_of(e) != "Function" or e["outer"] <= 0:
            continue
        owner = pkg.exports[e["outer"] - 1]
        if pkg.name(owner["name"]).lower() != want_class.lower():
            continue
        if pkg.name(e["name"]).lower() != want_function.lower():
            continue
        pay = pkg.data[e["offset"]:e["offset"] + e["size"]]
        n = len(pay)
        off, last = 0, None
        for _ in range(6):
            last, off = read_index(pay, off)
        if last != e["name"]:
            print("%s.%s: the header does not end on FriendlyName" % (want_class, want_function))
            return 1
        if n >= 10 and pay[n - 10:n - 7] == epilogue:
            end = n - 7
        elif n >= 12 and pay[n - 12:n - 9] == epilogue:
            end = n - 9
        else:
            print("%s.%s: no epilogue, so no script" % (want_class, want_function))
            return 1
        start = off + 16
        print("%s.%s: payload %d bytes, script %d..%d (%d bytes), header %d bytes"
              % (want_class, want_function, n, start, end, end - start, start))
        try:
            nodes = dis_parse(pay[start:end], table)
        except Refused as exc:
            print("  the walk refuses at script offset %s" % exc)
            return 1
        if hex_bytes:
            # The pattern form. **The loaded copy is not the package's bytes**: measured on a 128 MiB dump of a
            # loaded `M00` (2026-11-07), every compact index operand arrives as a **four-byte slot** -- the file's
            # `b8 2a` at DrawOrderTarget's log call is `a0 1e 26 01` in the guest -- while jump offsets and fixed
            # operands are unchanged. So the pattern is emitted on that model: opcodes and fixed operands exact,
            # each index operand four `??` bytes, which `drive.py --step=brk=` matches as "any byte".
            spans = operand_spans(pay[start:end], table)
            print(hex_pattern(pay[start:end], spans, hex_bytes))
            return 0
        for line in render(nodes):
            print("  " + line)
        return 0
    print("%s.%s: no such function" % (want_class, want_function))
    return 1


def _payload_trees(path, table, stats):
    """Yield the parsed token tree of every `Function` payload whose script walks clean end to end.

    `stats` is updated in place (`seen`, `walked`), because both censuses quote those two counts.
    """
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    from ue2pkg import Package                                # noqa: PLC0415 - only for a real package

    files = ([os.path.join(path, f) for f in sorted(os.listdir(path)) if f.lower().endswith(".u")]
             if os.path.isdir(path) else [path])
    epilogue = bytes([0x04, 0x0B, 0x47])
    for one in files:
        pkg = Package(one)
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        for e in pkg.exports:
            if pkg.class_name_of(e) != "Function":
                continue
            pay = pkg.data[e["offset"]:e["offset"] + e["size"]]
            n = len(pay)
            off, last, ok = 0, None, True
            for _ in range(6):
                try:
                    last, off = read_index(pay, off)
                except IndexError:
                    ok = False
                    break
            if not ok or last != e["name"]:
                continue
            if n >= 10 and pay[n - 10:n - 7] == epilogue:
                end = n - 7
            elif n >= 12 and pay[n - 12:n - 9] == epilogue:
                end = n - 9
            else:
                continue
            stats["seen"] += 1
            start = off + 16
            if start >= end:
                continue
            try:
                nodes = dis_parse(pay[start:end], table)
            except Refused:
                continue
            if sum(x["end"] - x["offset"] for x in nodes) != end - start:
                continue
            stats["walked"] += 1
            yield nodes


def highnative_report(path, table):
    """Which natives the `HighNative` band calls, over every script that walks clean end to end.

    A token in `0x60..0x6f` is `HighNative<n>` and carries one byte; the index it names is
    `(opcode - 0x60) * 256 + byte`, so `0x61 0x1c` is native 284 and the image's record table gives its name.
    Unresolved rows are counted, not dropped: a native index with no record is a finding.
    """
    declared = {}
    nat = os.path.join(ROOT, "inventory", "natives.csv")
    if os.path.exists(nat):
        for r in csv.DictReader(open(nat)):
            tok = (r.get("native_token") or "").strip()
            if tok:
                declared.setdefault(int(tok), []).append("%s.%s" % (r.get("class", "?"), r.get("function", "?")))
    stats = {"seen": 0, "walked": 0}
    counts = collections.Counter()
    payloads = collections.Counter()
    for nodes in _payload_trees(path, table, stats):
        here = set()

        def visit(items):
            for node in items:
                op = node["opcode"]
                if 0x60 <= op <= 0x6F and node["operands"]:
                    key = (op, node["operands"][0])
                    counts[key] += 1
                    here.add(key)
                visit(node["children"])
        visit(nodes)
        for key in here:
            payloads[key] += 1
    print("%d scripts with an epilogue, %d walk clean end to end" % (stats["seen"], stats["walked"]))
    print("%-6s %-7s %7s %-28s %-28s %10s %9s"
          % ("op", "byte", "native", "record name", "declared", "tokens", "payloads"))
    rows = []
    for (op, byte), _n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
        index = (op - 0x60) * 256 + byte
        rows.append((op, byte, index, table.records.get(index, ""), counts[(op, byte)], payloads[(op, byte)]))
    for op, byte, index, name, tok, pay in rows[:40]:
        print("0x%02x   0x%02x    %7d %-28s %-28s %10d %9d"
              % (op, byte, index, name or "-", ", ".join(declared.get(index, [])) or "-", tok, pay))
    named = sum(tok for _o, _b, _i, name, tok, _p in rows if name)
    total = sum(tok for _o, _b, _i, _n_, tok, _p in rows)
    unresolved = [(i, tok) for _o, _b, i, name, tok, _p in rows if not name]
    print("%d distinct (opcode, byte) pairs name %d natives; %d token(s) of %d resolve to a record name"
          % (len(rows), len({i for _o, _b, i, name, _t, _p in rows if name}), named, total))
    if unresolved:
        print("unresolved native indices: %s" % ", ".join("%d (%d token(s))" % u for u in unresolved[:8]))
    named_idx = {i for _o, _b, i, name, _t, _p in rows if name}
    confirmed = [i for i in sorted(named_idx)
                 if any(d.split(".", 1)[1] == table.records.get(i) for d in declared.get(i, []))]
    differ = [i for i in sorted(named_idx) if declared.get(i) and i not in confirmed]
    absent = [i for i in sorted(named_idx) if not declared.get(i)]
    print("%d of %d named indices carry a shipped `native(<index>)` declaration; %d name it identically, "
          "%d differ, %d have no declaration" % (len(confirmed) + len(differ), len(named_idx), len(confirmed),
                                                 len(differ), len(absent)))
    for i in differ[:6]:
        print("   native(%d): record `%s`, script declares `%s`"
              % (i, table.records.get(i), ", ".join(declared[i])))
    return 0


def usage_report(path, table, out=None):
    """Which opcodes the shipped scripts actually use, over every payload whose script walks clean.

    A census, not a guess: an opcode no script uses cannot be checked against anything, and one that appears in
    thousands of payloads is worth naming first.
    """
    counts = collections.Counter()
    payloads = collections.Counter()
    stats = {"seen": 0, "walked": 0}
    for nodes in _payload_trees(path, table, stats):
        here = set()

        def visit(items):
            for node in items:
                counts[node["opcode"]] += 1
                here.add(node["opcode"])
                visit(node["children"])
        visit(nodes)
        for op in here:
            payloads[op] += 1
    walked, seen = stats["walked"], stats["seen"]
    print("%d scripts with an epilogue, %d walk clean end to end" % (seen, walked))
    print("%-6s %-24s %10s %9s" % ("op", "name", "tokens", "payloads"))
    for op, _n in sorted(payloads.items(), key=lambda kv: -payloads[kv[0]]):
        print("0x%02x   %-24s %10d %9d" % (op, table.rows[op]["name"] or "-", counts[op], payloads[op]))
    if out:
        # Sorted by opcode, because this file is a table a reader looks things up in; the console listing is
        # sorted by use, which answers a different question.
        os.makedirs(out, exist_ok=True)
        with open(os.path.join(out, "opcode_usage.csv"), "w", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["opcode", "name", "tokens", "payloads", "scripts_walked", "scripts_with_epilogue"])
            for op in sorted(payloads):
                w.writerow(["0x%02x" % op, table.rows[op]["name"], counts[op], payloads[op], walked, seen])
        print("wrote %s/opcode_usage.csv (%d opcodes, %d scripts)"
              % (out, len(payloads), walked))
    return 0



def resolve_report(path, table):
    """What each reference operand points at, over every script that walks clean.

    An opcode whose operand is an index is only *read* correctly if the value names the kind of object the token
    implies: a final-function reference should name a `Function`, a variable reference a property. This resolves
    every such operand against the package's own export and import tables and reports the distribution -- a check
    on the operand rules that no walk can give, because a wrong width can still happen to tile.
    """
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    from ue2pkg import Package                                # noqa: PLC0415 - only for a real package

    files = ([os.path.join(path, f) for f in sorted(os.listdir(path)) if f.lower().endswith(".u")]
             if os.path.isdir(path) else [path])
    epilogue = bytes([0x04, 0x0B, 0x47])
    kinds = collections.defaultdict(collections.Counter)
    counts = collections.Counter()
    walked = 0
    for one in files:
        pkg = Package(one)
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        exports = [(pkg.name(e["name"]), pkg.class_name_of(e)) for e in pkg.exports]
        imports = [(pkg.name(i["name"]), pkg.name(i["class"])) for i in pkg.imports]
        # The same compact encoding indexes two different tables depending on the opcode: an object reference
        # names an export or an import, a name reference names a row of the name table. Both are in range most of
        # the time, so the discriminator has to be *what* the value lands on.
        function_names = {pkg.name(e["name"]) for e in pkg.exports if pkg.class_name_of(e) == "Function"}
        all_names = {n for n, _f in pkg.names}
        for e in pkg.exports:
            if pkg.class_name_of(e) != "Function":
                continue
            pay = pkg.data[e["offset"]:e["offset"] + e["size"]]
            n = len(pay)
            off, last, ok = 0, None, True
            for _ in range(6):
                try:
                    last, off = read_index(pay, off)
                except IndexError:
                    ok = False
                    break
            if not ok or last != e["name"]:
                continue
            if n >= 10 and pay[n - 10:n - 7] == epilogue:
                end = n - 7
            elif n >= 12 and pay[n - 12:n - 9] == epilogue:
                end = n - 9
            else:
                continue
            start = off + 16
            if start >= end:
                continue
            try:
                nodes = parse(pay[start:end], table)
            except Refused:
                continue
            if sum(x["end"] - x["offset"] for x in nodes) != end - start:
                continue
            walked += 1
            stack = list(nodes)
            while stack:
                node = stack.pop()
                stack.extend(node["children"])
                if not node["operands"] or not table.rows[node["opcode"]]["pattern"].startswith("index"):
                    continue
                name = table.rows[node["opcode"]]["name"] or "op%02x" % node["opcode"]
                value, _end = read_index(node["operands"], 0)
                counts[name] += 1
                if value == 0:
                    kinds[name]["none"] += 1
                    continue
                if value > 0 and value <= len(exports):
                    kinds[name][exports[value - 1][1]] += 1
                elif value < 0 and -value <= len(imports):
                    kinds[name][imports[-value - 1][1]] += 1
                else:
                    kinds[name]["out of range"] += 1
                # ... and the same value read as a name-table index, which is what a virtual call carries.
                if 0 < value < len(pkg.names):
                    nm = pkg.names[value][0]
                    kinds[name]["NAMES:" + ("a function in the package" if nm in function_names
                                            else "a name" if nm in all_names else "not a name")] += 1
    print("%d scripts walked clean; reference operands resolved against the package tables" % walked)
    for name, _n in counts.most_common():
        top = ", ".join("%s %d" % (k, v) for k, v in kinds[name].most_common(4))
        print("  %-18s %6d operands: %s" % (name, counts[name], top))
    return 0



CLASS_REF_TOKENS = ("ObjectConst", "DynamicCast", "MetaClassCast")


def class_refs_report(path, table, out=None):
    """Which classes the scripts name in code -- a class literal or a cast target -- resolved per package.

    A `ObjectConst`, `DynamicCast` or `MetaClassCast` operand is an object reference, so the value indexes the
    export table or (negated) the import table; when the object it names is itself a `Class`, the operand names
    that class. This is the code side of the question `tools/class-reach.py` asks from the content side: a class a
    script names is one a rebuild has to carry, whether or not a map places an instance of it. Naming is not
    instantiation -- `class'Foo'` passed to `Spawn` is, a `DynamicCast` target is only a test -- which is why the
    row records the token that named it.
    """
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    from ue2pkg import Package                                # noqa: PLC0415 - only for a real package

    files = ([os.path.join(path, f) for f in sorted(os.listdir(path)) if f.lower().endswith(".u")]
             if os.path.isdir(path) else [path])
    epilogue = bytes([0x04, 0x0B, 0x47])
    rows = []
    seen = walked = 0
    for one in files:
        pkg = Package(one)
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        pkg_name = os.path.basename(one).rsplit(".", 1)[0]
        exports = [(pkg.name(e["name"]), pkg.class_name_of(e)) for e in pkg.exports]
        imports = [(pkg.name(i["name"]), pkg.name(i["class"])) for i in pkg.imports]
        for e in pkg.exports:
            if pkg.class_name_of(e) != "Function":
                continue
            pay = pkg.data[e["offset"]:e["offset"] + e["size"]]
            n = len(pay)
            off, last, ok = 0, None, True
            for _ in range(6):
                try:
                    last, off = read_index(pay, off)
                except IndexError:
                    ok = False
                    break
            if not ok or last != e["name"]:
                continue
            if n >= 10 and pay[n - 10:n - 7] == epilogue:
                end = n - 7
            elif n >= 12 and pay[n - 12:n - 9] == epilogue:
                end = n - 9
            else:
                continue
            seen += 1
            start = off + 16
            if start >= end:
                continue
            try:
                nodes = parse(pay[start:end], table)
            except Refused:
                continue
            if sum(x["end"] - x["offset"] for x in nodes) != end - start:
                continue
            walked += 1
            owner = pkg.name(pkg.exports[e["outer"] - 1]["name"]) if e["outer"] > 0 else "?"
            stack = list(nodes)
            while stack:
                node = stack.pop()
                stack.extend(node["children"])
                token = table.rows[node["opcode"]]["name"]
                if token not in CLASS_REF_TOKENS or not node["operands"]:
                    continue
                value, _e = read_index(node["operands"], 0)
                if 0 < value <= len(exports):
                    target = exports[value - 1]
                elif value < 0 and -value <= len(imports):
                    target = imports[-value - 1]
                else:
                    continue
                rows.append((pkg_name, owner, pkg.name(e["name"]), token, target[0], target[1]))
    named = [r for r in rows if r[5] == "Class"]
    print("%d scripts walked; %d class-reference operands, %d of them name a Class (%d distinct)"
          % (walked, len(rows), len(named), len({r[4] for r in named})))
    print("  by token: %s"
          % ", ".join("%s %d" % kv for kv in collections.Counter(r[3] for r in named).most_common()))
    print("  top classes named: %s"
          % ", ".join("%s %d" % kv for kv in collections.Counter(r[4] for r in named).most_common(8)))
    if out:
        os.makedirs(out, exist_ok=True)
        with open(os.path.join(out, "script_class_refs.csv"), "w", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["package", "class", "function", "token", "target", "target_class"])
            for row in rows:
                w.writerow(list(row))
        print("wrote %s/script_class_refs.csv (%d rows)" % (out, len(rows)))
    return 0


CALL_TOKENS = {"FinalFunction": "static", "VirtualFunction": "by name", "GlobalFunction": "by name"}
# The tokens that leave an object on the evaluation stack, so one of them can be the expression a
# by-name call dispatches on. The receiver is not an operand: the emitter evaluates the object before
# the call token, so the site carries it as the expression in front (docs/BYTECODE.md).
OBJECT_TOKENS = {"InstanceVariable", "LocalVariable", "DefaultVariable", "ObjectConst", "Context",
                 "ClassContext", "DynamicCast", "MetaCast", "StructMember", "NativeParm", "NoObject",
                 # An array element is an object expression too: `A[i]` leaves the element.
                 "ArrayElement", "DynamicArrayElement",
                 # A call leaves its result, so a call in front of a call is a receiver as well: `GetOwner().Foo()`
                 # dispatches on the callee's declared return type (`source_returns`).
                 "FinalFunction", "VirtualFunction", "GlobalFunction"}


def owner_class(exports, kinds, names, outer, limit=8):
    """The nearest enclosing export whose own class is `Class`.

    A `Function`'s Outer is a class as often as a `State` (2,137 of this corpus's 12,472 `Function` exports sit inside
    one), and a state's name is not a class: a chain walked from it is the state's own name, which resolves nothing.
    `exports` is the package's export list, 1-based like the archive's own object indices; `kinds` and `names` map one
    of those indices to that export's class name and its own Object name.
    """
    seen, cur, hops = set(), outer, 0
    while cur and cur not in seen and hops <= limit:
        if kinds.get(cur) == "Class":
            return names.get(cur, "")
        if not 0 < cur <= len(exports):
            return ""
        seen.add(cur)
        cur = exports[cur - 1].get("outer")
        hops += 1
    return ""


def receiver_type(expr, self_class, var_name, decl_type, class_ref, depth=0, call_result=None, structs=None):
    """(the class a receiver expression's declared type names, why it names none).

    A native-call token carries the native's index, not its receiver: the emitter evaluates the object *before* the
    call token, so the expression in front of it in the same token list is the object the VM dispatches on. The 890
    sites the caller's chain cannot place are calls like `Canvas.DrawText` inside `Actor.DisplayDebug` -- the
    receiver is a parameter whose type is stated in the class's own text, not a class the caller inherits. So the
    expression is walked to a variable, a cast or `Self`, and its declared type is the answer.

    `var_name(index)` names the record an operand points at, `decl_type(name, outer)` answers a variable's declared
    type and `class_ref(index)` the class a literal or cast names. The three are callables so a synthetic expression
    can be driven without a package (`selftest`).

    Two shapes are the by-name call census's, not this walk's invention, and they arrive as two more callables:
    a call in front of a call is typed by the callee's *declared return type* (`call_result`, the read
    `source_returns` supplies) and a struct member by the `var` line inside its struct's block (`structs`,
    `source_structs`). Both are statements of the class text, which is why neither needs the image.
    """
    nm = expr["name"]
    if depth > 4:
        return "", "receiver nested deeper than 4"
    if nm in ("Context", "ClassContext") and expr["children"]:
        return receiver_type(expr["children"][-1], self_class, var_name, decl_type, class_ref, depth + 1,
                             call_result, structs)
    if nm in ("ArrayElement", "DynamicArrayElement") and expr["children"]:
        for child in expr["children"]:
            got, _why = receiver_type(child, self_class, var_name, decl_type, class_ref, depth + 1,
                                      call_result, structs)
            if got:
                return got, ""
        return "", "an array element whose array names no class"
    if nm in CALL_TOKENS and call_result is not None:
        # A call leaves its result on the stack, so `PlayerOwner().PlaySound(...)` dispatches on the class
        # `PlayerOwner` is declared to return -- a statement of the caller's or the callee's own text.
        return call_result(expr)
    if nm == "StructMember" and structs is not None:
        # A struct member's record names the member and its Outer names the struct (`FaceWidget` in
        # `SquadItemStruct`); the declared class is a `var` line in the struct's block, not a record field.
        value, _e = read_index(expr["operands"], 0)
        name, outer = var_name(value)
        if not name:
            return "", "a struct member whose operand names no record"
        members = structs(outer)
        if members is None:
            return "", "a struct member of a struct no class text declares (%s)" % (outer or "?")
        low = name.lower()
        if low not in members:
            return "", "a struct member its struct does not declare (%s)" % name
        t = members[low]
        if t is None:
            return "", "a struct member its struct declares with two types (%s)" % name
        cls = _class_of_type(t)
        if not cls:
            return "", "a struct member declared, but not as a class (%s)" % name
        return cls, ""
    if nm == "Self":
        return self_class, ""
    if nm in ("DynamicCast", "MetaCast", "ObjectConst"):
        value, _e = read_index(expr["operands"], 0)
        return class_ref(value)
    if nm in ("LocalVariable", "InstanceVariable", "DefaultVariable", "StateVariable"):
        value, _e = read_index(expr["operands"], 0)
        name, outer = var_name(value)
        if not name:
            return "", "a variable operand that names no export or import"
        got = decl_type(name, outer)
        if got:
            return got, ""
        return "", "a variable whose declaration names no class (%s)" % name
    return "", "a %s receiver" % (nm or "token")


def receiver_check():
    """The off-chain receiver read on synthetic expressions: no dump, writes nothing.

    It is a rule about a token's *declared type*, so the shapes it must answer are `Self` (the caller's own class),
    a variable (its declaration's type, looked up through the record the operand names), a `Context` (the same
    expression one child in) and an array element. `Canvas.DrawText` inside `Actor.DisplayDebug` is the first two
    together -- a parameter on the caller, a native on the parameter's class -- so a rule that answered only `Self`
    would leave every one of the 890 unplaced sites unplaced.
    """
    def node(name, **kw):
        return dict({"name": name, "opcode": 0, "operands": b"", "children": []}, **kw)

    decls = {"canvas": "Canvas"}
    cases = [("Self", node("Self"), "Actor"),
             ("a local", node("LocalVariable", operands=bytes([0x07])), "Canvas"),
             ("a Context", node("Context", children=[node("Self"),
                                                     node("LocalVariable", operands=bytes([0x07]))]), "Canvas"),
             ("an array element", node("ArrayElement",
                                       children=[node("IntConst"),
                                                 node("LocalVariable", operands=bytes([0x07]))]), "Canvas"),
             ("an int constant", node("IntConst"), "")]
    for label, expr, want in cases:
        got = receiver_type(expr, "Actor", lambda v: ("Canvas", "") if v == 7 else ("", ""),
                            lambda n, o: decls.get((n or "").lower(), ""), lambda v: ("", "no ref"))[0]
        if got != want:
            print("FAIL uscript-dis: the receiver read answered %r for %s, expected %r" % (got, label, want))
            return 1
    got, why = receiver_type(node("IntConst"), "Actor", lambda v: ("", ""), lambda n, o: "",
                             lambda v: ("", "no ref"))
    if got or not why:
        print("FAIL uscript-dis: an untyped receiver read %r / %r, expected no class and a reason" % (got, why))
        return 1
    # A cast is the other half: the operand names a class through the export or import table, and a cast that names
    # something else is a reason and not a class.
    if receiver_type(node("DynamicCast", operands=bytes([0x07])), "Actor", lambda v: ("", ""),
                     lambda n, o: "", lambda v: ("Actor", "") if v == 7 else ("", "nr"))[0] != "Actor":
        print("FAIL uscript-dis: a cast's receiver was not read from its operand")
        return 1
    # The two chained shapes: a call result (the callee's declared return type) and a struct member (the struct's
    # `var` line). Each carries its own refusal, because a reader that answered a class for either of them by
    # accident would place a site the text does not state.
    if receiver_type(node("FinalFunction", operands=bytes([0x07])), "Actor", lambda v: ("", ""),
                     lambda n, o: "", lambda v: ("", "nr"),
                     call_result=lambda e: ("Pawn", ""))[0] != "Pawn":
        print("FAIL uscript-dis: a call-result receiver was not read from the callee's return type")
        return 1
    if receiver_type(node("VirtualFunction", operands=bytes([0x07])), "Actor", lambda v: ("", ""),
                     lambda n, o: "", lambda v: ("", "nr"),
                     call_result=lambda e: ("", "a call result the class does not declare"))[1] != \
            "a call result the class does not declare":
        print("FAIL uscript-dis: an untyped call result did not carry its reason")
        return 1
    member = node("StructMember", operands=bytes([0x07]))
    structs = lambda owner: ({"facewidget": "UIWidget"} if (owner or "").lower() == "squaditemstruct"
                             else ({"other": None} if (owner or "").lower() == "ambiguousstruct" else None))
    if receiver_type(member, "SquadMenu", lambda v: ("FaceWidget", "SquadItemStruct") if v == 7 else ("", ""),
                     lambda n, o: "", lambda v: ("", "nr"), structs=structs)[0] != "UIWidget":
        print("FAIL uscript-dis: a struct member's receiver was not read from the struct block")
        return 1
    refusals = [("a struct no class text declares", lambda v: ("FaceWidget", "NopeStruct"),
                 "a struct member of a struct no class text declares (NopeStruct)"),
                ("a member the struct does not declare", lambda v: ("Missing", "SquadItemStruct"),
                 "a struct member its struct does not declare (Missing)"),
                ("a member declared with two types", lambda v: ("Other", "AmbiguousStruct"),
                 "a struct member its struct declares with two types (Other)"),
                ("an operand that names no record", lambda v: ("", ""),
                 "a struct member whose operand names no record")]
    for label, namer, want in refusals:
        got = receiver_type(member, "SquadMenu", namer, lambda a, b: "", lambda v: ("", "nr"),
                            structs=structs)[1]
        if got != want:
            print("FAIL uscript-dis: %s read %r, expected %r" % (label, got, want))
            return 1
    print("ok   uscript-dis: the receiver read answers %d shape(s), and names a reason when it cannot"
          % (len(cases) + 6))
    return 0


def native_calls_report(path, table, out=None):
    """What the opcodes above 0x5f call: the token is the native index, read against the owning class's super chain.

    The opcode table stops naming at `0x5f` and carries `0x60..0x6f` as "one byte then parms" and everything above
    it as "parms" -- the operand shape of a native call without saying which native. `GNatives` holds the bodies:
    slot `n` is native `n` for the declared band, and the image's own `.data` record for that slot spells the body's
    name (`{slot, intUObjectexec<Function>}`). Three candidate index rules are scored side by side -- `op`, `op-0x70`
    (this tool's first reading) and `op-0x60` -- because arithmetic on the token is what the earlier census guessed
    and the token needs no arithmetic at all.
    """
    from ue2pkg import Package                                # noqa: PLC0415 - only for a real package
    supers, pkg_of = {}, {}
    for r in csv.DictReader(open(os.path.join(ROOT, "inventory", "classes.csv"))):
        supers[r["class"]] = r["super"]
        pkg_of[r["class"]] = r["package"]
    declared = collections.defaultdict(dict)
    for r in csv.DictReader(open(os.path.join(ROOT, "inventory", "natives.csv"))):
        token = int(r["native_token"] or 0)
        if token:
            declared[r["class"]][token] = (r["class"], r["function"], int(r["parameter_count"] or 0))
    # The body each GNatives slot holds, named by the image's own record rather than by a script declaration --
    # this is the half of the question the declarations cannot answer on their own.
    bodies = {}
    records = os.path.join(ROOT, "inventory", "gnatives_records.csv")
    if os.path.exists(records):
        for r in csv.DictReader(open(records)):
            bodies[int(r["slot"])] = r["record_name"] or ""

    declaring = collections.defaultdict(set)          # index -> every class whose text declares it
    for name, m in declared.items():
        for ix in m:
            declaring[ix].add(name)
    # (class, property) -> (kind, declared type): the census's `friendly_type`, the same read `--calls` uses for a
    # bare property receiver (`var() Canvas Canvas` is a property on a few classes and a local on the rest).
    prop_type = {}
    for r in csv.DictReader(open(os.path.join(ROOT, "inventory", "class_properties.csv"))):
        prop_type[(r["class"], r["property"])] = (r["kind"], r["friendly_type"])

    # A class name's case is not its identity: the shipped text spells one `canvas` and the export table `Canvas`,
    # and a chain that stops at the unfolded spelling answers nothing for every receiver typed from the source.
    folded = {}
    for one_name in supers:
        folded.setdefault(one_name.lower(), one_name)

    def chain_of(cls):
        cls = folded.get((cls or "").lower(), cls)
        names, seen = [], set()
        while cls and cls not in seen:
            seen.add(cls)
            names.append(cls)
            cls = supers.get(cls, "")
        return names

    def lookup(cls, index):
        for name in chain_of(cls):
            got = declared.get(name, {}).get(index)
            if got:
                return got
        return None

    def body_names(index, hit=None):
        """The body at `index` is `exec<Function>` for the declaration the same index resolves to."""
        record = bodies.get(index, "")
        if not record or not hit:
            return False
        return record.endswith("exec" + hit[1])

    def arg_hist(hist):
        """`2:4100/5368` -- one native means one argument count; a per-class ordinal does not."""
        total = sum(hist.values()) or 1
        return ";".join("%d:%d/%d" % (n, c, total) for n, c in hist.most_common(3))

    files = ([os.path.join(path, f) for f in sorted(os.listdir(path)) if f.lower().endswith(".u")]
             if os.path.isdir(path) else [path])
    epilogue = bytes([0x04, 0x0B, 0x47])
    # A callee's return type and a struct's member list are statements of a class's own text, and the class that
    # states them may sit in another package -- so both reads are cached across the loop and the other package is
    # opened on first ask, once (the by-name call census's `class_source`).
    pkg_paths = {os.path.splitext(os.path.basename(f))[0]: f for f in files}
    sourced = {}
    struct_index, struct_built = {}, [False]
    # Every class text's function declarations, by name: `{name: {(package, class): declared return type}}`. A
    # by-name call result whose name is on no class of the caller's chain is still stated by the classes that
    # declare it, and when they agree on the return type the result's class is a fact of the corpus.
    returns_index = {}
    # sites, resolved, param-fit, (class, fn, params), argument-count histogram, off-chain sites
    rows = collections.defaultdict(lambda: [0, 0, 0, None, collections.Counter(), 0])
    # The off-chain sites' receiver, by index: the expression in front of the call token names the object's type,
    # and that class's own chain may declare the index whether or not the caller inherits it.
    receivers = collections.defaultdict(collections.Counter)
    on_receiver = collections.Counter()
    recv_gap = collections.Counter()
    recv_gap_by = collections.defaultdict(collections.Counter)
    scores = {"A": [0, 0, 0, 0], "B": [0, 0, 0, 0], "C": [0, 0, 0, 0]}   # sites, resolved, fit, body
    walked = seen_payloads = 0
    for one in files:
        pkg = Package(one)
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        names = {i + 1: pkg.name(x["name"]) for i, x in enumerate(pkg.exports)}
        kinds = {i + 1: pkg.class_name_of(x) for i, x in enumerate(pkg.exports)}
        # The tables the receiver read needs: an operand is an export index or a negative import index, and a
        # class's own text states the type of every local -- a parameter is a local the compiler makes.
        export_at = {i: (names[i], kinds[i],
                         pkg.name(pkg.exports[x["outer"] - 1]["name"]) if x.get("outer") else "")
                     for i, x in enumerate(pkg.exports, 1)}
        import_at = {i: (pkg.name(x["name"]), pkg.name(x["class"])) for i, x in enumerate(pkg.imports, 1)}
        class_export = {}
        for k, x in enumerate(pkg.exports, 1):
            if kinds[k] == "Class":
                class_export.setdefault(names[k], (k, x))
        pkg_name = os.path.splitext(os.path.basename(one))[0]
        # An import's own OuterIndex names the class (or struct) the imported object belongs to, which is the
        # declaration a call-result or struct-member read has to ask -- the export table cannot say it.
        import_owner = {}
        for i, x in enumerate(pkg.imports, 1):
            o = x.get("package") or 0
            k = -((1 << 32) - o) if o >= (1 << 31) else 0
            if k < 0 and -k <= len(pkg.imports):
                import_owner[i] = pkg.name(pkg.imports[-k - 1]["name"])

        def class_source(one_pkg, cls_name):
            """(locals by function, return types by function) for one class, from its own ScriptText."""
            key = (one_pkg, cls_name)
            if key not in sourced:
                text = None
                if one_pkg == pkg_name:
                    hit = class_export.get(cls_name)          # the package being walked is already open
                    text = _script_text(pkg, hit[1], hit[0] - 1) if hit else None
                else:
                    other = pkg_paths.get(one_pkg)
                    if other:
                        pkg2 = Package(other)
                        pkg2.read_names()
                        pkg2.read_imports()
                        pkg2.read_exports()
                        for k, x in enumerate(pkg2.exports, 1):
                            if pkg2.class_name_of(x) == "Class" and pkg2.name(x["name"]) == cls_name:
                                text = _script_text(pkg2, x, k - 1)
                                break
                sourced[key] = (source_declarations(text), source_returns(text))
            return sourced[key]

        def build_structs():
            """{struct: {member: declared type}} over every package's class texts, once."""
            if struct_built[0]:
                return
            struct_built[0] = True
            for pname in sorted(pkg_paths):
                if pname == pkg_name:
                    pobj, cexp = pkg, class_export
                else:
                    pobj = Package(pkg_paths[pname])
                    pobj.read_names()
                    pobj.read_imports()
                    pobj.read_exports()
                    cexp = {}
                    for k, x in enumerate(pobj.exports, 1):
                        if pobj.class_name_of(x) == "Class":
                            cexp.setdefault(pobj.name(x["name"]), (k, x))
                for cname, (k, x) in cexp.items():
                    text = _script_text(pobj, x, k - 1)
                    for sname, members in source_structs(text).items():
                        sink = struct_index.setdefault(sname.lower(), {})
                        for mname, t in members.items():
                            low = mname.lower()
                            if low not in sink:
                                sink[low] = t
                            elif sink[low] != t:
                                sink[low] = None
                    for fname, ret in source_returns(text).items():
                        returns_index.setdefault(fname.lower(), {})[(pname, cname)] = ret

        def structs_for(name):
            """{member: declared type} for one struct name, or None when no class text declares it."""
            build_structs()
            return struct_index.get((name or "").lower())
        for i, e in enumerate(pkg.exports):
            if kinds[i + 1] != "Function":
                continue
            # The caller is the class that owns the function, not the function's immediate Outer: a `State` is an
            # export too, and a chain walked from a state's name resolves nothing (it is not in the super map).
            cls = owner_class(pkg.exports, kinds, names, e.get("outer"))
            pay = pkg.data[e["offset"]:e["offset"] + e["size"]]
            n = len(pay)
            off, last, ok = 0, None, True
            for _ in range(6):
                try:
                    last, off = read_index(pay, off)
                except IndexError:
                    ok = False
                    break
            if not ok or last != e["name"]:
                continue
            if n >= 10 and pay[n - 10:n - 7] == epilogue:
                end = n - 7
            elif n >= 12 and pay[n - 12:n - 9] == epilogue:
                end = n - 9
            else:
                continue
            seen_payloads += 1
            start = off + 16
            if start >= end:
                continue
            try:
                nodes = parse(pay[start:end], table)
            except Refused:
                continue
            if sum(x["end"] - x["offset"] for x in nodes) != end - start:
                continue
            walked += 1
            fn_name = pkg.name(e["name"])
            cache = {}

            def locals_of():
                """{local: declared type} for this function, from its own class's ScriptText."""
                if "hit" not in cache:
                    got = {}
                    here = class_export.get(cls)
                    text = _script_text(pkg, here[1], here[0] - 1) if here else None
                    for fn, d in (source_declarations(text) or {}).items():
                        if fn.lower() == fn_name.lower():
                            got = d
                            break
                    cache["hit"] = got
                return cache["hit"]

            def var_name(value):
                """(name, the class or struct its record's Outer names) for a variable operand."""
                if 0 < value <= len(export_at):
                    return export_at[value][0], export_at[value][2]
                if value < 0 and -value in import_at:
                    return import_at[-value][0], import_owner.get(-value, "")
                return "", ""

            def call_result(expr):
                """The class a call's declared return type names: the receiver a chained call dispatches on.

                A `FinalFunction` names its Function export, so the callee's class is that export's outer (a
                `State`'s function belongs to the class that owns the state) and its text states the return type; an
                import names a function in another package, whose owner the import's own OuterIndex gives. A
                `VirtualFunction`/`GlobalFunction` names a name, resolved on the caller's chain the way a self-call
                is. The class of the declared return type is the answer -- what the callee does with its own
                receiver is the by-name census's question, not this one.
                """
                value, _e = read_index(expr["operands"], 0)
                callee = None
                if expr["name"] == "FinalFunction":
                    if 0 < value <= len(pkg.exports):
                        x = pkg.exports[value - 1]
                        if pkg.class_name_of(x) == "Function" and x.get("outer"):
                            outer = pkg.exports[x["outer"] - 1]
                            cname = pkg.name(outer["name"])
                            if pkg.class_name_of(outer) == "State" and outer.get("outer"):
                                cname = pkg.name(pkg.exports[outer["outer"] - 1]["name"])
                            callee = (pkg_name, cname, pkg.name(x["name"]))
                    elif value < 0 and -value in import_at:
                        iname, ikind = import_at[-value]
                        if _kind_key(ikind) != "Function":
                            return "", ("a call result whose import is a %s, not a function"
                                        % (ikind or "object"))
                        iowner = import_owner.get(-value) or ""
                        if iowner:
                            callee = (pkg_of.get(iowner, ""), iowner, iname)
                    if callee is None:
                        return "", "a call result whose operand names no function"
                else:
                    name = pkg.name(value) if 0 <= value < len(pkg.names) else ""
                    for anc in chain_of(cls):
                        rets = class_source(pkg_of.get(anc, ""), anc)[1]
                        got = _folded(rets, name)
                        if got is not None or name in rets:
                            callee = (pkg_of.get(anc, ""), anc, name)
                            break
                    if callee is None:
                        # Not on the caller's chain: the classes that declare the name still state its return
                        # type, and one answer for all of them is the type -- `GetInstigator` is declared by two
                        # classes and both return `pawn`, which is one class and not a guess.
                        build_structs()                       # the corpus pass, if this site is the first to need it
                        holders = returns_index.get((name or "").lower()) or {}
                        kinds = {ret for ret in holders.values()}
                        if len(kinds) == 1:
                            ret = next(iter(kinds))
                            if ret:
                                answer = _class_of_type(ret)
                                if answer:
                                    return answer, ""
                            return "", ("a call result (%s) whose declarers agree on a value that is not a class"
                                        % (name or "?"))
                        if not holders:
                            return "", ("a call result (%s) no class in the corpus declares" % (name or "?"))
                        return "", ("a call result (%s) declared by %d classes with %d return type(s)"
                                    % (name or "?", len(holders), len(kinds)))
                rets = class_source(callee[0], callee[1])[1]
                ret = _folded(rets, callee[2])
                if callee[2] not in rets and ret is None:
                    low = {k.lower(): v for k, v in rets.items()}
                    if callee[2].lower() not in low:
                        return "", ("a call result whose callee %s the class %s declares no return type for"
                                    % (callee[2], callee[1] or "?"))
                    ret = low[callee[2].lower()]
                if ret is None:
                    return "", "a call result whose callee is declared twice with different types"
                if not ret:
                    return "", "a call result whose callee returns nothing"
                answer = _class_of_type(ret)
                return (answer, "") if answer else ("", "a call result of a value that is not a class")

            def decl_type(name, outer):
                """A variable's declared class: a local from the class text, else a property of its own class."""
                got = locals_of().get(name)
                if got is None:
                    for k, v in locals_of().items():
                        if k.lower() == name.lower():
                            got = v
                            break
                if got:
                    return got
                for anc in ([outer] if outer else []) + chain_of(cls):
                    hit2 = prop_type.get((anc, name))
                    if hit2:
                        return hit2[1] or ""
                # A `ClassContext` names the class itself rather than an object of one (`Actor.Spawn(...)` from a
                # class that does not inherit `Actor`), so a variable whose record names a class is typed to it.
                if name.lower() in folded:
                    return folded[name.lower()]
                return ""

            def class_ref(value):
                """The class a `DynamicCast`/`ObjectConst` operand names, through the export or import table."""
                if 0 < value <= len(export_at):
                    if export_at[value][1] == "Class":
                        return export_at[value][0], ""
                    return "", "a cast whose export is a %s" % export_at[value][1]
                if value < 0 and -value in import_at:
                    if _kind_key(import_at[-value][1]) == "Class":
                        return import_at[-value][0], ""
                    return "", "a cast whose import is a %s" % import_at[-value][1]
                return "", "a literal or cast that names no class"

            # The walk is ordered, so a call token can read the expression in front of it: the emitter evaluates the
            # object before the call, which is what makes that sibling the receiver.
            todo = [(nodes, 0)]
            while todo:
                lst, i = todo.pop()
                if i >= len(lst):
                    continue
                node = lst[i]
                todo.append((lst, i + 1))
                if node["children"]:
                    todo.append((node["children"], 0))
                op = node["opcode"]
                if op < 0x60:
                    continue
                operand = node["operands"][0] if (0x60 <= op <= 0x6f and node["operands"]) else None
                args = len([c for c in node["children"]]) - 1       # the terminating 0x16 is a child too
                if op > 0x6f:
                    candidates = {"A": op - 0x70, "B": op - 0x60, "C": op}
                else:
                    candidates = {"A": ((op - 0x60) << 8) | (operand or 0), "B": operand or 0,
                                  "C": ((op - 0x60) << 8) | (operand or 0)}
                for rule, index in candidates.items():
                    scores[rule][0] += 1
                    hit = lookup(cls, index)
                    if hit:
                        scores[rule][1] += 1
                        if hit[2] == args:
                            scores[rule][2] += 1
                        if body_names(index, hit):
                            scores[rule][3] += 1
                index = candidates["C"]
                hit = lookup(cls, index)
                key = (op, operand, index)
                cell = rows[key]
                cell[0] += 1
                cell[4][args] += 1
                if hit:
                    cell[1] += 1
                    if hit[2] == args:
                        cell[2] += 1
                    cell[3] = hit
                else:
                    cell[5] += 1
                    # Off the caller's chain: read the receiver in front of the token and ask *its* chain for the
                    # index, because the declaration the site resolves against is the receiver type's, not the
                    # caller's ancestry.
                    recv, why = ("", "no expression in front of the call")
                    if i:
                        recv, why = receiver_type(lst[i - 1], cls, var_name, decl_type, class_ref,
                                                  call_result=call_result, structs=structs_for)
                    if recv:
                        receivers[index][recv] += 1
                        if lookup(recv, index):
                            on_receiver[index] += 1
                    else:
                        recv_gap[why] += 1
                        recv_gap_by[index][why] += 1
    print("%d payload(s) with an epilogue, %d walk clean" % (seen_payloads, walked))
    for rule, label in (("A", "op-0x70"), ("B", "op-0x60"), ("C", "the token itself")):
        sites, resolved, fit, named = scores[rule]
        print("rule %s (%s): %d native-call token(s), %d name a declaration on the caller's chain, %d also match "
              "its declared parameter count, %d name a body the image's own GNatives record spells"
              % (rule, label, sites, resolved, fit, named))
    print("%-6s %-7s %6s %7s %8s %8s  %-22s %-22s %s"
          % ("op", "operand", "index", "sites", "resolved", "params", "body (GNatives record)", "native",
             "args (top 3)"))
    for (op, operand, index), (sites, resolved, fit, hit, hist, _off) in \
            sorted(rows.items(), key=lambda kv: -kv[1][0])[:40]:
        record = bodies.get(index, "")
        print("0x%02x   %-7s %6d %7d %8d %8d  %-22s %-22s %s"
              % (op, "-" if operand is None else "0x%02x" % operand, index, sites, resolved, fit,
                 (record + (" *" if body_names(index, hit) else "")) if record else "-",
                 ("%s.%s" % (hit[0], hit[1])) if hit else "-", arg_hist(hist)))
    off = sum(v[5] for v in rows.values())
    off_single = sum(v[5] for k, v in rows.items() if len(declaring.get(k[2], ())) == 1)
    print("%d site(s) name no declaration on their own class's chain; %d of them write an index the image declares "
          "for exactly one class (%d distinct index(es))"
          % (off, off_single, len({k[2] for k, v in rows.items() if v[5]})))
    placed = sum(on_receiver.values())
    typed = sum(sum(h.values()) for h in receivers.values())
    print("%d of those %d site(s) name their index on the chain of the receiver expression's own class (%d index(es)"
          " placed); %d more have a receiver typed to a class whose own chain does not declare it, and %d name no"
          " class at all (%s)"
          % (placed, off, len(on_receiver), typed - placed, off - typed,
             "; ".join("%s %d" % (k, n) for k, n in recv_gap.most_common()) or "none"))
    for index, hist in sorted(receivers.items(), key=lambda kv: -sum(kv[1].values()))[:10]:
        print("  %4d %-26s %s" % (index, ",".join(sorted(declaring.get(index, ()))) or "-",
                                  "; ".join("%s:%d" % (k, n) for k, n in hist.most_common(4))))
    if out:
        os.makedirs(out, exist_ok=True)
        name = os.path.join(out, "native_opcodes.csv")
        with open(name, "w", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["opcode", "operand", "index", "sites", "resolved", "off_chain", "param_fit", "body_name",
                        "body_match", "native", "declared_in", "declared_by", "declared_params", "args",
                        "off_chain_receiver", "off_chain_resolved", "off_chain_untyped"])
            for (op, operand, index), (sites, resolved, fit, hit, hist, offn) in sorted(rows.items()):
                w.writerow(["0x%02x" % op, "" if operand is None else "0x%02x" % operand, index, sites, resolved,
                            offn, fit, bodies.get(index, ""), int(body_names(index, hit)),
                            hit[1] if hit else "", hit[0] if hit else "",
                            ";".join(sorted(declaring.get(index, ()))), hit[2] if hit else "",
                            arg_hist(hist),
                            ";".join("%s:%d" % (k, n) for k, n in (receivers.get(index) or collections.Counter()).most_common()),
                            on_receiver.get(index, 0), sum(recv_gap_by.get(index, {}).values())])
        print("wrote %s (%d row(s), %d sites)" % (name, len(rows), sum(v[0] for v in rows.values())))
    return 0


def _tree(nodes, parent=None, idx=None):
    """Every node, with its index in its own sibling list.

    A by-name call carries no receiver operand: the emitter evaluates the object *before* the call token, so the
    expression the VM would have on its stack at the call is the one in front of it in the same list. Keeping the
    sibling order is what makes that expression findable.
    """
    for i, n in enumerate(nodes):
        yield n, i, nodes, parent
        for sub in _tree(n["children"], n, i):
            yield sub


# A tagged type carries the declaration's modifiers *inside* the array's angle brackets:
# `array<export editinline ScriptEvent>`, `array<editconst editinline Stream>`, and a struct member's type carries
# them in front of the name (`export editinline Order`). They are the same words the `var` parse accepts, and reading
# them as part of the name rejected every one of those element types: 35 array-element call sites read "the array's
# type names no class" for a class that is named right there.
_TYPE_MODIFIERS = ("const", "config", "globalconfig", "private", "protected", "public", "transient", "native",
                   "editconst", "editconstarray", "editinline", "editinlinenotify", "export", "noexport", "init",
                   "travel", "input", "duplicatetransient", "deprecated", "atomic", "immutable")


def _class_of_type(friendly):
    """The class a property's declared type names, or "" when the type is not one."""
    if not friendly:
        return ""
    friendly = friendly.strip()
    while True:
        low = friendly.lower()
        for mod in _TYPE_MODIFIERS:
            if low.startswith(mod + " "):
                friendly = friendly[len(mod) + 1:].lstrip()
                break
        else:
            break
    # UnrealScript spells these lowercase in its own source (`local class<LocalMessage> M;`) and the tagged
    # property stream capitalises `Class<>`; a reader that knew only one spelling read the other as a class name.
    for prefix in ("class<", "array<"):
        if friendly.lower().startswith(prefix) and friendly.endswith(">"):
            return _class_of_type(friendly[6:-1].strip())
    if "." in friendly:
        return _class_of_type(friendly.rsplit(".", 1)[-1])
    if friendly in ("int", "float", "bool", "byte", "string", "name", "object", "pointer"):
        return ""
    # A property's declared type can carry a struct's inlining flags (`export editinline Order`,
    # `editinlinenotify GUIComponent`), which is not a class name at all: a class is one identifier, so a space or an
    # angle bracket left after the wrappers above says this is not one.
    if " " in friendly or "<" in friendly or ">" in friendly:
        return ""
    return friendly


def _typed(cls, structs, what, fallback):
    """(the class one declared type names, why it names none).

    A tag can name a struct as readily as a class -- `array<PlaylistParser>`, `array<export editinline direction>` --
    and after the modifiers are stripped the two are the same shape, one identifier. What separates them is the
    corpus: `source_structs` already holds every struct's member list, so a name that is a declared struct is
    reported as one instead of being handed on as a class no table has. `what` names the read and `fallback` is the
    reason the branch already had for a type that is neither; an empty fallback means "nothing to say", which lets a
    caller fall through to its next lookup exactly as before.
    """
    if not cls:
        return "", fallback
    if structs is not None and structs(cls) is not None:
        return "", "%s: declared as a struct (`%s`), not a class" % (what, cls)
    return cls, ""


_SCRIPT_TEXT = None

# `--calls --shuffle`: rotate each class's declared types before the walk, as a control on the placements.
_SHUFFLE = False


def _script_text(pkg, export, index):
    """The class's own `ScriptText` (the source it ships), or None. `pkg-script-text` is loaded lazily once."""
    global _SCRIPT_TEXT
    if _SCRIPT_TEXT is None:
        import importlib.util                                 # noqa: PLC0415 - a hyphenated sibling module
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pkg-script-text.py")
        spec = importlib.util.spec_from_file_location("pkg_script_text", path)
        _SCRIPT_TEXT = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_SCRIPT_TEXT)
    return _SCRIPT_TEXT.script_text(pkg, dict(export, index=index))


_SRC_COMMENT = re.compile(r"/\*.*?\*/|//[^\n]*", re.S)
_SRC_FUNC = re.compile(r"^[ \t]*(?:(?:exec|protected|private|public|simulated|static|final|latent|iterator|"
                       r"native|singular)\s+)*"
                       r"(?:function|event)\s+(?:([\w<>\[\].]+(?:\s*>)*)\s+)?(\w+)\s*\(([^)]*)\)",
                       re.I | re.M)
_SRC_LOCAL = re.compile(r"^\s*local\s+(?:const\s+)?([\w<>\[\].]+(?:\s*>)*)\s+(.+?);", re.I)
_SRC_PARAM = re.compile(r"^\s*(?:(?:out|optional|coerce|const)\s+)*([\w<>\[\].]+(?:\s*>)*)\s+(\w+)\s*(?:=.*)?$",
                        re.I)
# A struct's members are `var` lines, not `local` ones, and may carry a declaration category (`var() int X;`).
# `struct` is matched with spaces and tabs only: `\s` would let the modifier run swallow the line break into the
# opening brace and take the first member for the struct's own name.
# A struct member's type can sit behind as many modifiers as a property's (`var config UIWidget Face;`,
# `var() editconst array<Foo> List;`), and reading the first token as the type typed 23 members literally `config`.
_SRC_VAR = re.compile(r"^\s*var(?:\s*\([^)]*\))?\s+(?:(?:const|config|globalconfig|private|protected|public|"
                      r"transient|native|editconst|editinline|editinlineuse|editinlinenotify|export|noexport|init|"
                      r"travel|input|localized|duplicatetransient|deprecated)\s+)*"
                      r"([\w<>\[\].]+(?:\s*>)*)\s+(.+?);", re.I)
_SRC_STRUCT = re.compile(r"^[ \t]*(?:var[ \t]*(?:\([^)]*\))?[ \t]+)?(?:(?:const|config|private|protected|public|"
                         r"transient|native|atomic|immutable|export|noexport|init|travel|input|editconst|"
                         r"editinline|editinlineuse|duplicatetransient|localized)\s+)*"
                         r"struct[ \t]+(?:(?:native|transient|atomic|immutable|export|private|"
                         r"protected|public)[ \t]+)*(\w+)(?:[ \t]+extends[ \t]+(\w+))?", re.I | re.M)
# A struct member can declare its own enum, and then its `;` sits after the enum's brace block, not on the `var`
# line: `var() config enum ESheerAxis { SHEER_None, …, SHEER_ZY, } SheerAxis;`. Folded to
# `var() config ESheerAxis SheerAxis;` before the line-anchored `_SRC_VAR` read, which is how the class-scope
# parser already reads an enum-declaring `var`.
_SRC_VAR_ENUM = re.compile(
    r"(var(?:\s*\([^)]*\))?\s+(?:(?:const|config|globalconfig|private|protected|public|transient|native|"
    r"editconst|editinline|editinlineuse|editinlinenotify|export|noexport|init|travel|input|localized|"
    r"duplicatetransient|deprecated)\s+)*)enum[ \t]+(\w+)\s*\{[^{}]*\}[ \t]*([A-Za-z_]\w*(?:[ \t]*\[[^\]]*\])?)[ \t]*;",
    re.I | re.S)
# The shipped text carries preprocessor conditionals (`#ifdefXBOX ... #else ... #endif`), and the xbox build
# declares a function differently inside one. A directive *line* between a declaration and its `{` stopped the
# body scan: `Engine.InteractionMaster.AddInteraction` is declared in an `#ifdefXBOX` branch and in an
# `#ifndefXBOX` one, its body follows the `#endif`, and its two locals were the only untyped local left in the
# call census. Directives carry no braces, so dropping the lines leaves the spans intact.
_SRC_PREPROC = re.compile(r"^[ \t]*#[A-Za-z_]\w*[^\r\n]*", re.M)


def _src_text(text):
    """A ScriptText with comments and preprocessor directive lines removed (no offsets survive either)."""
    return _SRC_PREPROC.sub("", _SRC_COMMENT.sub("", text))


def _directive_gaps(text):
    """The declarations the parse would lose to a directive line in front of their `{`, by name.

    Counted on text with comments stripped and directives kept, i.e. exactly what the scan used to see, so the
    rows are the population the `_src_text` strip repairs -- not an estimate of it.
    """
    masked = _SRC_COMMENT.sub("", text or "")
    gaps = []
    for m in _SRC_FUNC.finditer(masked):
        j = m.end()
        while j < len(masked) and masked[j] in " \t\r\n":
            j += 1
        if j < len(masked) and masked[j] == "#":
            gaps.append(m.group(2))
    return gaps


def source_returns(text):
    """{function: declared return type} from a class's ScriptText, or {} when it ships none.

    `_SRC_FUNC`'s first group is the token between `function` and the name, i.e. the return type. A call in
    front of another call leaves that type on the stack, so `GetOwner().Foo()` dispatches on the class the
    callee is *declared* to return -- which the bytecode does not carry and the source states outright. A
    function the class declares twice with different types is dropped rather than guessed; a function that
    returns nothing is kept as "" so a caller can say why its result is not an object.
    """
    if not text:
        return {}
    text = _src_text(text)
    out = collections.defaultdict(set)
    for m in _SRC_FUNC.finditer(text):
        out[m.group(2)].add((m.group(1) or "").strip().lower())
    return {fn: (next(iter(t)) if len(t) == 1 else None) for fn, t in out.items()}


def _folded(table, name):
    """The value a declared name has, matched without case -- the compiler folds case and the source does not.

    UnrealScript matches identifiers case-insensitively while the source spells a class `pawn` and the export table
    `Pawn`, so a declaration read from the text has to be looked up the same way the class index is (the same
    defect that made `class<LocalMessage>` and `pawn` type nothing). `None` is a real value in these tables (a
    name declared twice with two types), so the caller separates "absent" from "present with no type" itself.
    """
    if not table or name in table:
        return table.get(name)
    low = name.lower()
    for k, v in table.items():
        if k.lower() == low:
            return v
    return None


def _operand_name(expr, export_at, import_at):
    """The export's or import's own name for a variable token's operand, or "" -- never the call's target."""
    if not expr or not expr.get("operands"):
        return ""
    value, _e = read_index(expr["operands"], 0)
    if value in export_at:
        return export_at[value][0]
    if value < 0 and -value in import_at:
        return import_at[-value][0]
    return ""


def source_declarations(text):
    """{function: {variable: declared type}} from a class's ScriptText, or {} when it ships none.

    A local *is* an export: the bytecode's `LocalVariable` operand points at a property record whose outer is the
    function that declares it, so the record's name is a fact of the export table. Its *type* is not a field the
    corpus can read -- no payload offset of the ObjectProperty records names the declared class for more than 30
    of 281 (measured), so the record is a handle and not a declaration. The class ships the source it was compiled
    from, and `local <Type> <Name>;` plus the parameter list bind exactly that name. A name the class declares
    with two different types is dropped rather than guessed; a bodyless (`native`) declaration contributes its
    parameters and no locals.
    """
    if not text:
        return {}
    text = _src_text(text)
    out = collections.defaultdict(lambda: collections.defaultdict(set))
    for m in _SRC_FUNC.finditer(text):
        fn, params = m.group(2), m.group(3)
        for p in params.split(","):
            pm = _SRC_PARAM.match(p.strip())
            if pm:
                out[fn][pm.group(2)].add(pm.group(1))
        j = m.end()
        while j < len(text) and text[j] in " \t\r\n":
            j += 1
        if j >= len(text) or text[j] != "{":
            continue
        depth, k = 0, j
        while k < len(text):
            if text[k] == "{":
                depth += 1
            elif text[k] == "}":
                depth -= 1
                if depth == 0:
                    break
            k += 1
        for line in text[j:k].splitlines():
            lm = _SRC_LOCAL.match(line)
            if lm:
                for nm in lm.group(2).split(","):
                    out[fn][nm.strip()].add(lm.group(1))
    return {fn: {n: (next(iter(t)) if len(t) == 1 else None) for n, t in decls.items()}
            for fn, decls in out.items()}


def source_structs(text):
    """{struct: {member: declared type}} from a class's ScriptText, or {} when it declares none.

    A struct's members are `var` lines inside the struct's own block in the class text, and no record carries
    their declared class: `SquadItemStruct.FaceWidget` is an export whose class is `ObjectProperty` and whose
    Outer is the struct -- exactly as a local's record names it and not its type. So the block is the same
    file-level parse the local pass already does, one brace span deeper, and a member declared inside a *nested*
    struct block belongs to that struct, not to the one around it. A member the text declares with two types is
    dropped rather than guessed (`None`), the same rule a local gets.

    A `var` statement can declare its own **enum**, and that member's `;` is not on the `var` line: `Object.uc`
    writes `var() config enum ESheerAxis { SHEER_None, .. } SheerAxis;` across a dozen lines, so a line-anchored
    `_SRC_VAR` match finds nothing and the member (`Scale.SheerAxis`) is silently absent from the census. Fold
    each such declaration to one `var ... <EnumName> <Member>;` line first, which is the same shape the class
    scope's parser reads.
    """
    if not text:
        return {}
    text = _src_text(text)
    out = collections.defaultdict(lambda: collections.defaultdict(set))
    for m in _SRC_STRUCT.finditer(text):
        j = text.find("{", m.end())
        if j < 0:
            continue
        depth, k = 0, j
        while k < len(text):
            if text[k] == "{":
                depth += 1
            elif text[k] == "}":
                depth -= 1
                if depth == 0:
                    break
            k += 1
        rel = 0
        body = _SRC_VAR_ENUM.sub(lambda m: "%s%s %s;" % (m.group(1), m.group(2), m.group(3)), text[j:k])
        for line in body.splitlines():
            vm = _SRC_VAR.match(line) if rel <= 1 else None
            rel += line.count("{") - line.count("}")
            if not vm:
                continue
            for nm in vm.group(2).split(","):
                nm = nm.strip()
                if nm:
                    out[m.group(1)][nm].add(vm.group(1))
    return {s: {n: (next(iter(t)) if len(t) == 1 else None) for n, t in ms.items()}
            for s, ms in out.items()}


def source_struct_bases(text):
    """{struct: base} for every struct block whose declaration spells `extends <Struct>`.

    A struct's members are the block's own `var` lines, and a struct that **extends** another inherits its members
    with no `var` line of its own: `Object.uc`'s `struct Plane extends Vector` declares only `W`, so `Plane.X` reads
    Vector's `X` record and the member census of the text alone has no row for it. The base is a word of the
    declaration, one link before the `{` the member pass already finds, so the same `_SRC_STRUCT` scan carries it.
    """
    if not text:
        return {}
    text = _src_text(text)
    out = {}
    for m in _SRC_STRUCT.finditer(text):
        if m.group(2):
            out.setdefault(m.group(1).lower(), m.group(2).lower())
    return out


def shuffled_source(decls, rets):
    """A control: the same class's declarations with every type rotated onto a neighbouring name.

    The receiver walk places a site when the expression in front of the call declares a type that names a class
    *and* that class's chain declares the call's name, so a placement is only evidence if the declaration is doing
    the work. Rotating the class's own declared types (its locals and its return types, one pool) onto the next
    name leaves the shape of the source intact -- the same functions, the same number of names, the same set of
    type spellings -- and breaks exactly the binding that placed the site. What survives the rotation is a name
    that lands on any chain, which is the number a `--calls --shuffle` run exists to report.

    A name whose declaration the parser dropped (two spellings, a type that is not a class) has no value in the
    pool, so it stays absent rather than gaining one: the rotation must not hand a site a declaration it never had.
    """
    slots = [("local", fn, name, t) for fn, d in decls.items() for name, t in d.items()]
    slots += [("return", fn, "", t) for fn, t in rets.items()]
    slots.sort()
    values = [s[3] for s in slots]
    if len(values) > 1:
        values = values[1:] + values[:1]
    loc, ret = {}, {}
    for (kind, fn, name, _was), value in zip(slots, values):
        if kind == "local":
            loc.setdefault(fn, {})[name] = value
        else:
            ret[fn] = value
    return loc, ret


def _kind_key(kind):
    """A property class's name without the C++ `U` prefix.

    The tagged property stream names the class `UObjectProperty` (its C++ name) and an import names the same class
    `ObjectProperty`, so comparing the two as strings rejects every property import in the corpus.
    """
    return kind[1:] if kind.startswith("U") and kind.endswith("Property") else kind


def _receiver_type(expr, export_at, import_at, prop_type, prop_type_by_name, local_types=None,
                   import_owner=None, owner_fixed=None, owner_conflict=None, owner_agree=None,
                   call_result=None, local_chain=None, ancestor_local=None, local_case=None, structs=None):
    """The class the receiver expression's declared type names, or "" when its token cannot say."""
    return _receiver_reading(expr, export_at, import_at, prop_type, prop_type_by_name, local_types,
                             import_owner, owner_fixed, owner_conflict, owner_agree,
                             call_result, local_chain, ancestor_local, local_case, structs)[0]


def _receiver_reading(expr, export_at, import_at, prop_type, prop_type_by_name, local_types=None,
                      import_owner=None, owner_fixed=None, owner_conflict=None, owner_agree=None,
                      call_result=None, local_chain=None, ancestor_local=None, local_case=None, structs=None):
    """(the class the expression's declared type names, why it names none).

    A property's type comes from its declaration in `inventory/class_properties.csv`; a *local* is a property
    record the function owns, so the export table gives its name and the class's own ScriptText the type
    (`source_declarations`); an imported property is looked up by name. A name several classes declare is not a
    tie to break by count: the import's own `OuterIndex` names the class the variable belongs to, and that is the
    declaration the compiler resolved against, so it wins over the corpus-wide vote (`import_owner`). The second
    half of the pair is what a residue site is counted by, so the split says whether the gap is a missing
    declaration, a disagreement between packages, or a type that is not a class at all.
    """
    nm = expr["name"]
    if nm in ("Context", "ClassContext") and expr["children"]:
        return _receiver_reading(expr["children"][-1], export_at, import_at, prop_type, prop_type_by_name,
                                 local_types, import_owner, owner_fixed, owner_conflict, owner_agree,
                                 call_result, local_chain, ancestor_local, local_case, structs)
    if nm in ("ArrayElement", "DynamicArrayElement") and expr["children"]:
        # An array element is the array's declared element type: `_class_of_type` unwraps `array<Pawn>` to `Pawn`.
        # The two children are the index and the array (in that order, measured), so the index names nothing and the
        # array is whichever child the declarations do type.
        kids = []
        for child in expr["children"]:
            cls, one = _receiver_reading(child, export_at, import_at, prop_type, prop_type_by_name, local_types,
                                         import_owner, owner_fixed, owner_conflict, owner_agree,
                                         call_result, local_chain, ancestor_local, local_case, structs)
            if cls:
                return cls, ""
            kids.append(one)
        # The array is the last child (index first, measured), and its reason is the one that answers the site: the
        # index is an int and never names a class. Carrying it through is what turns a blanket "names no class" into
        # the declaration's own words -- a class behind its inlining modifiers (placed), a declared struct (named),
        # or an element that really is neither.
        return "", "array element: " + (kids[-1] if kids and kids[-1]
                                        else "the array's type names no class")
    if nm in CALL_TOKENS and call_result is not None:
        # A call leaves its result on the stack, so a call in front of a call is a receiver too:
        # `GetOwner().Foo()` dispatches on whatever `GetOwner` is *declared* to return.
        return call_result(expr)
    if nm in ("DynamicCast", "MetaCast", "ObjectConst"):
        value, _e = read_index(expr["operands"], 0)
        target = export_at.get(value)
        if target and target[1] == "Class":
            return target[0], ""
        # A class the package *imports* is a class too. `DynamicCast Pawn` in `StargateContent` names
        # `Engine.Pawn` through the import table, and only the export table was consulted -- so every cast whose
        # class is declared in another package read as "names no class", which is 70 of the 181 residue sites.
        if value < 0 and -value in import_at:
            name, kind = import_at[-value]
            if _kind_key(kind) == "Class":
                return name, ""
            return "", "a cast whose import is a %s, not a class" % (kind or "object")
        return "", "a literal or cast that names no class"
    if nm == "StructMember":
        # A struct member's own record names the member and its Outer names the struct (`FaceWidget`'s outer is
        # `SquadItemStruct`, `Message`'s is `LocalizedMessage`), and its class says only that it is a property --
        # the declared class is a `var` line in the `struct` block of the class text (`source_structs`).
        if structs is None:
            return "", "struct member: the struct tables were not loaded"
        value, _e = read_index(expr["operands"], 0)
        name, owner = "", ""
        if value > 0 and value in export_at:
            name, _kind, owner = export_at[value]
        elif value < 0 and -value in import_at:
            # A class that uses a struct another class declares *imports* its members: the record is the import
            # and its own OuterIndex is the struct (`HUDLocalizedMessage`), not a class's property, so the export
            # table alone answers "names no record" for six of the twenty-five sites.
            name, _kind = import_at[-value]
            owner = (import_owner or {}).get(-value) or ""
        if not owner:
            return "", "struct member: the operand names no record"
        members = structs(owner)
        if members is None:
            return "", "struct member: no class text declares the struct"
        if (name or "").lower() not in members:
            return "", "struct member: the struct does not declare it"
        t = members[(name or "").lower()]
        if t is None:
            return "", "struct member: the struct declares it with two types"
        return _typed(_class_of_type(t), structs, "struct member",
                      "struct member: declared, but not as a class")
    if nm not in ("InstanceVariable", "LocalVariable", "DefaultVariable"):
        return "", "not an object expression"
    value, _e = read_index(expr["operands"], 0)
    if nm == "LocalVariable":
        if not (value > 0 and value in export_at):
            return "", "local: the operand names no record"
        name = export_at[value][0]
        if name not in (local_types or {}):
            folded = _folded(local_types, name)
            if folded is not None:
                cls, why = _typed(_class_of_type(folded), structs, "local", "")
                if cls:
                    if local_case is not None:
                        local_case[name] += 1
                    return cls, ""
                if why:
                    return "", why
            if local_chain is not None:
                # A function a class inherits is not in its own source, and neither are the locals its body
                # declares, so the declaration is looked for on the caller's chain -- in the ScriptText of the
                # ancestor that declares the same function.
                hit, where = local_chain(name)
                if hit is not None:
                    cls, why = _typed(_class_of_type(hit), structs, "local", "")
                    if cls:
                        if ancestor_local is not None:
                            ancestor_local[where] += 1
                        return cls, ""
                    return "", why or "local: the declaring ancestor does not type it as a class"
            return "", "local: the class source does not declare it"
        hit = local_types[name]
        if hit is None:
            return "", "local: the class declares it with two types"
        return _typed(_class_of_type(hit), structs, "local", "local: declared, but not as a class")
    if value in export_at:
        name, _kind, owner = export_at[value]
        hit = prop_type.get((owner, name))
        if not hit:
            return "", "property: not in the script's declarations"
        return _typed(_class_of_type(hit[1]), structs, "property", "property: declared, but not as a class")
    if value < 0 and -value in import_at:
        name, kind = import_at[-value]
        # An import's class names the *kind* of object it is, so only a property kind can carry a variable's type:
        # `Class`, `Function`, `Struct` and `Sound` imports sit in the same table and are not variables at all.
        if not kind.endswith("Property"):
            return "", "import: names a %s, not a property" % (kind or "object")
        decl = [c for c in prop_type_by_name.get(name, ()) if c[1] == _kind_key(kind)]
        if not decl:
            return "", "import: no package declares that property"
        types = {_class_of_type(c[2]) for c in decl}
        # The import's OuterIndex is the class the variable belongs to (`-outer` is a negative import index), so
        # the owner's own declaration is the one the compiler resolved against -- a vote between same-named
        # properties of unrelated classes is not a tie to break by count.
        iowner = (import_owner or {}).get(-value) or ""
        own = prop_type.get((iowner, name)) if iowner else None
        if own is not None and _kind_key(own[0]) == _kind_key(kind):
            cls = _class_of_type(own[1])
            if len(types) > 1:
                if cls and owner_fixed is not None:
                    owner_fixed[iowner] += 1
            elif cls and types:
                # The control on the rule: where every declarer agrees, the owner's own class should agree too --
                # a case where it does not is a real disagreement, counted rather than silently preferred.
                if cls in types:
                    if owner_agree is not None:
                        owner_agree[iowner] += 1
                elif owner_conflict is not None:
                    owner_conflict[name] += 1
            return _typed(cls, structs, "import", "import: the owner declares it, but not as a class")
        if len(types) > 1:
            return "", "import: the packages that declare it disagree"
        cls = types.pop()
        return _typed(cls, structs, "import", "import: declared, but not as a class")
    return "", "no record for the operand"


def calls_report(path, table, out=None, lists=0):
    """Every script-level call the corpus makes, and what each one's receiver can be read to be.

    A `FinalFunction` operand is an object reference, so the call is static and the target is known; a
    `VirtualFunction` or `GlobalFunction` operand is a name, so the target is a name the runtime resolves against the
    receiver. Three lookups place a by-name call: the caller's own class, its super chain in the package that
    declares each ancestor, and -- when the name is declared by exactly one class in the corpus -- that class
    whatever the receiver is.

    What is left is a real dispatch question, and the site *does* carry the receiver, just not as an operand: the
    emitter evaluates the object before the call token, so the expression in front of the call is it. When that
    expression is a variable, a cast, a `Context` or an object literal, its declared type names a class, and the
    and the call is placed on *that* class's chain. A base-typed receiver can hold any subclass, so a name the
    chain does not declare is looked for *below* it as the last step: one declaring descendant places the site
    (`descendant:Pkg.Class`), several are a dispatch the static type cannot decide. `--lists N` prints
    the residue with names -- package, class, function, call, the token in front, that token's
    operand name and the reason -- because a residue that is only counted is a residue the next
    session has to re-find. The typed residue is listed the same way: a receiver whose own chain declares no
    such name, the classes below the receiver that do declare it, and the token's own operand name -- because
    that set is what says whether the site is a dispatch or a reading that is still missing. Locals are the
    exception --
    their type is not a class property, so it is not in `inventory/class_properties.csv` -- which is why they are
    counted separately below.

    A function declared inside a `State` is a function of the class that owns the state (the state compiles into
    that class), so a site inside one is attributed to the class, not to the state.
    """
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    from ue2pkg import Package                                # noqa: PLC0415 - only for a real package

    files = ([os.path.join(path, f) for f in sorted(os.listdir(path)) if f.lower().endswith(".u")]
             if os.path.isdir(path) else [path])
    # The package each class's source is read from, by package name: an ancestor's declaration lives outside
    # the package being walked, and `class_source` opens it on first ask.
    pkg_paths = {os.path.basename(one).rsplit(".", 1)[0]: one for one in files}
    # A package's name is spelled two ways in the inventory: `classes.csv`'s own `package` column carries the
    # file's spelling (`GamePlay`) while `package_of_super` carries the import's (`Gameplay`) for 70 rows. The
    # chain is keyed by (package, class), so a step into a package spelled the other way lands on a key nothing
    # holds and the walk stops there -- which is how `SetPawnClass` and three other names came to read as
    # declared only outside the receiver's subtree. Fold every package to the file's spelling once, in the index.
    pkg_spelling = {k.lower(): k for k in pkg_paths}
    sourced = {}
    preproc = {"classes": 0, "gaps": 0, "names": []}   # texts with a directive line, and what it split
    # (package, class) -> (package the super is declared in, super): the chain a by-name call is resolved along.
    supers = {}
    raw_supers = {}
    for r in csv.DictReader(open(os.path.join(ROOT, "inventory", "classes.csv"))):
        raw_supers[(r["package"], r["class"])] = (r["package_of_super"] or r["package"], r["super"])
    # The fold's own audit: which rows it renames, and how many chain targets the index could not hold at all
    # before it -- an orphan count printed as a number is what says the walk now ends only where the tree does.
    respelled = collections.Counter()
    for (p, c), (ps, sup) in raw_supers.items():
        held = pkg_spelling.get(ps.lower(), ps)
        if held != ps:
            respelled[(ps, held)] += 1
        supers[(p, c)] = (held, sup)
    orphans = {v for v in raw_supers.values() if v[1] and v not in raw_supers}
    orphans_left = {v for v in orphans
                    if (pkg_spelling.get(v[0].lower(), v[0]), v[1]) not in raw_supers}
    pkg_of_class = collections.defaultdict(list)
    for (p, c) in supers:
        pkg_of_class[c].append(p)
    # UnrealScript matches a class name case-insensitively while the source spells one `pawn` and the export table
    # `Pawn`, so every class lookup folds the case and keeps the canonical (package, class) pair.
    canon = collections.defaultdict(list)
    for (p, c) in supers:
        canon[c.lower()].append((p, c))

    def class_pairs(one):
        """The canonical (package, class) pairs a type name can mean, exact case first."""
        return [(p, one) for p in pkg_of_class.get(one, ())] or canon.get(one.lower(), [])
    # (class, property) -> (kind, declared type): what a variable receiver's type names.
    prop_type = {}
    prop_type_by_name = collections.defaultdict(set)
    for r in csv.DictReader(open(os.path.join(ROOT, "inventory", "class_properties.csv"))):
        prop_type[(r["class"], r["property"])] = (r["kind"], r["friendly_type"])
        prop_type_by_name[r["property"]].add((r["class"], _kind_key(r["kind"]), r["friendly_type"]))
    # Every package's Function exports, by declaring class -- read from the export tables alone, no payload walk.
    funcs = collections.defaultdict(set)
    # name -> the classes that declare a function of that name, anywhere in the corpus. A virtual call dispatches
    # by name on the *receiver's* class, so a name only one class declares can reach exactly one implementation
    # whatever the receiver is, and a name several classes declare is where the receiver would have decided. A
    # declaration inside a State is owned by the class that owns the state: the state is compiled into that class.
    decls = collections.defaultdict(set)
    # The same declarations keyed by the *class* that owns them (a state's functions count for its class), which is
    # the index a subtree lookup needs: an ancestor's state function is reachable from the subclass that compiles it.
    cfuncs = collections.defaultdict(set)
    for one in files:
        pkg_name = os.path.basename(one).rsplit(".", 1)[0]
        pre = Package(one)
        pre.read_names()
        pre.read_imports()
        pre.read_exports()
        for e in pre.exports:
            outer = e.get("outer") or 0
            if pre.class_name_of(e) != "Function" or not outer:
                continue
            fn = pre.name(e["name"])
            oe = pre.exports[outer - 1]
            funcs[(pkg_name, pre.name(oe["name"]))].add(fn)
            owner = (pkg_name, pre.name(oe["name"]))
            if pre.class_name_of(oe) == "State" and oe.get("outer"):
                owner = (pkg_name, pre.name(pre.exports[oe["outer"] - 1]["name"]))
            decls[fn].add(owner)
            cfuncs[owner].add(fn)

    def on_chain(pkg_name, owner, name, state_hits=None):
        """The caller's own class, then its ancestors in the package that declares each: what a self-call needs.

        The index is keyed by the *class*, so a function a state declares is reachable from the class that owns the
        state and from its subclasses -- `funcs` alone keys it under the state's own name, which is not a class any
        chain walks. `state_hits` counts the placements that only that folding makes.
        """
        if name in cfuncs.get((pkg_name, owner), ()):
            if state_hits is not None and name not in funcs.get((pkg_name, owner), ()):
                state_hits[name] += 1
            return "package", ""
        here, seen = (pkg_name, owner), set()
        while here in supers and here not in seen:
            seen.add(here)
            here = supers[here]
            if name in cfuncs.get(here, ()):
                if state_hits is not None and name not in funcs.get(here, ()):
                    state_hits[name] += 1
                return "ancestor", "%s.%s" % here
        return "", ""

    def resolve_name(pkg_name, owner, name):
        """Where a by-name call's target is declared: the caller's chain, then the corpus.

        Returns (where, how_many_classes_declare_the_name, the_only_class). The corpus step is the last one that
        needs no receiver; `place_on_receiver` runs before it when the site's expression in front names a class.
        """
        where, decl = on_chain(pkg_name, owner, name, chain_state)
        if where:
            return (decl or where), len(decls.get(name, ())), ""
        owners = decls.get(name, set())
        if len(owners) == 1:
            (op, oc), = owners
            return "corpus:%s.%s" % (op, oc), 1, "%s.%s" % (op, oc)
        return "", len(owners), ""

    def place_on_receiver(rtype, name, state_hits=None):
        """Where a call on an object of class `rtype` is declared: the *receiver's* chain, not the caller's."""
        for p, cname in class_pairs(rtype):
            where, decl = on_chain(p, cname, name, state_hits)
            if where:
                if cname != rtype:
                    case_fixed[rtype] += 1
                return decl or "%s.%s" % (p, cname)
        return ""

    subs = collections.defaultdict(set)
    for (p, c), (pp, sup) in supers.items():
        if sup:
            subs[(pp, sup)].add((p, c))
    subtrees = {}

    def subtree(rtype):
        """Every (package, class) *below* `rtype` in the corpus, walked once per receiver class."""
        if rtype not in subtrees:
            seen, todo, out = set(), list(class_pairs(rtype)), []
            while todo:
                node = todo.pop()
                if node in seen:
                    continue
                seen.add(node)
                for kid in subs.get(node, ()):
                    if kid not in seen:
                        todo.append(kid)
                        out.append(kid)
            subtrees[rtype] = out
        return subtrees[rtype]

    def place_below(rtype, name):
        """The classes below `rtype` that declare `name`.

        A virtual call dispatches on the receiver's class, and a receiver whose static type is the base can hold any
        descendant, so a name that no class on the base's chain declares may still be declared by one below it. One
        answer can be reported as where the call lands; several are an ambiguity that the static type cannot decide,
        and they are named rather than guessed.
        """
        return {k for k in subtree(rtype) if name in cfuncs.get(k, ())}
    epilogue = bytes([0x04, 0x0B, 0x47])
    rows = []
    # Why a by-name site that stays unplaced still has an object expression in front of it.
    receiver_gap = collections.Counter()
    # Every site whose receiver expression names no class, by the reason the reading gives -- a residue that is
    # counted is not a residue that is named, and the name is what the next fix is written from (`--lists`).
    residue = []
    gap_names = collections.Counter()
    # The receiver typed to a class whose chain declares nothing of that name: what the corpus knows *below* it.
    gap_classes = collections.Counter()
    # The typed gap with names: a residue that is only counted is a residue the next session has to re-find,
    # and the token in front plus the classes below the receiver are what says whether the site is a dispatch.
    gap_rows = []
    chain_state = collections.Counter()
    recv_state = collections.Counter()
    case_fixed = collections.Counter()
    below_uniq = collections.defaultdict(set)
    below_multi = collections.Counter()
    below_outside = collections.Counter()
    below_none = collections.Counter()
    gap_class = []
    import_owners = collections.Counter()
    # Receivers that are an array element, typed from the array's declared element type.
    array_fixed = collections.Counter()
    # Receivers typed by the import's own owner class, where the packages disagree on the type.
    owner_fixed = collections.Counter()
    # The owner's own declaration differing from a unanimous vote: a real disagreement, counted.
    owner_conflict = collections.Counter()
    # The owner's own declaration agreeing with a unanimous vote: the rule's control.
    owner_agree = collections.Counter()
    # A receiver that is a call result, by the token and what the callee's declaration typed it to.
    call_sites = collections.Counter()
    # A local typed from an ancestor's declaration rather than the caller's own.
    ancestor_local = collections.Counter()
    # A local whose declaration the source spells in another case than the export table.
    local_case = collections.Counter()
    # The token that produced a value a later call sits in front of: what is left after the call results.
    value_tokens = collections.Counter()
    walked = seen = 0
    for one in files:
        pkg = Package(one)
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        pkg_name = os.path.basename(one).rsplit(".", 1)[0]
        export_at = {}
        for i, x in enumerate(pkg.exports, 1):
            outer_of = pkg.name(pkg.exports[x["outer"] - 1]["name"]) if x.get("outer") else ""
            export_at[i] = (pkg.name(x["name"]), pkg.class_name_of(x), outer_of)
        import_at = {i: (pkg.name(x["name"]), pkg.name(x["class"])) for i, x in enumerate(pkg.imports, 1)}
        # The import's `package` field is its OuterIndex: a u32 that is a negative import index for a nested object,
        # so -outer names the class (or package) the property belongs to -- which the packages never spell for a
        # property they do not declare.
        import_owner = {}
        for i, x in enumerate(pkg.imports, 1):
            o = x.get("package") or 0
            k = -((1 << 32) - o) if o >= (1 << 31) else 0
            if k < 0 and -k <= len(pkg.imports):
                import_owner[i] = pkg.name(pkg.imports[-k - 1]["name"])
        # A local's declared type is not in the package's records, so it comes from the class's own ScriptText;
        # parse each class once per package and answer per function from that.
        class_export = {}
        for k, x in enumerate(pkg.exports, 1):
            if pkg.class_name_of(x) == "Class":
                class_export.setdefault(pkg.name(x["name"]), (k, x))

        def class_source(one_pkg, cls_name):
            """(locals by function, return types by function) for one class, from its own ScriptText.

            A local's type and a function's return type are both statements of the source, not fields of the
            record, and an ancestor's answer lives in the package that declares it -- so the parse is cached by
            (package, class) and every other package is opened on first ask, once.
            """
            key = (one_pkg, cls_name)
            if key not in sourced:
                text = None
                if one_pkg == pkg_name:
                    hit = class_export.get(cls_name)          # the package being walked is already open
                    text = _script_text(pkg, hit[1], hit[0] - 1) if hit else None
                else:
                    other = pkg_paths.get(one_pkg)
                    if other:
                        pkg2 = Package(other)
                        pkg2.read_names()
                        pkg2.read_imports()
                        pkg2.read_exports()
                        for k, x in enumerate(pkg2.exports, 1):
                            if pkg2.class_name_of(x) == "Class" and pkg2.name(x["name"]) == cls_name:
                                text = _script_text(pkg2, x, k - 1)
                                break
                if text:
                    if _SRC_PREPROC.search(_SRC_COMMENT.sub("", text)):
                        preproc["classes"] += 1
                    for fn in _directive_gaps(text):
                        preproc["gaps"] += 1
                        preproc["names"].append("%s.%s" % (cls_name, fn))
                sourced[key] = (source_declarations(text), source_returns(text))
                if _SHUFFLE:
                    sourced[key] = shuffled_source(*sourced[key])
            return sourced[key]

        def local_decls(cls_name, fn_name):
            """{local name: declared type} for one function of `cls_name`, from its ScriptText."""
            locs = class_source(pkg_name, cls_name)[0]
            hit = locs.get(fn_name)
            if hit is None:
                for fn, d in locs.items():
                    if fn.lower() == fn_name.lower():
                        return d
            return hit or {}

        # A struct's members are `var` lines in the `struct` block of the class text that declares it, and a
        # struct may be declared in any package (`SquadItemStruct` in StargateGame, `LocalizedMessage` in
        # Engine), so the corpus is walked once, on the first site that asks, into {struct: {member: type}}.
        # Two classes that declare the same struct with different member types drop that member, not the struct.
        struct_index = {}
        struct_built = [False]

        def build_structs():
            """{struct: {member: declared type}} over every package's class texts, once."""
            if struct_built[0]:
                return
            struct_built[0] = True
            for pname in sorted(pkg_paths):
                if pname == pkg_name:
                    pobj, cexp = pkg, class_export
                else:
                    pobj = Package(pkg_paths[pname])
                    pobj.read_names()
                    pobj.read_imports()
                    pobj.read_exports()
                    cexp = {}
                    for k, x in enumerate(pobj.exports, 1):
                        if pobj.class_name_of(x) == "Class":
                            cexp.setdefault(pobj.name(x["name"]), (k, x))
                for _cname, (k, x) in cexp.items():
                    for sname, members in source_structs(_script_text(pobj, x, k - 1)).items():
                        sink = struct_index.setdefault(sname.lower(), {})
                        for mname, t in members.items():
                            low = mname.lower()
                            if low not in sink:
                                sink[low] = t
                            elif sink[low] != t:
                                sink[low] = None

        def structs_for(name):
            """{member: declared type} for one struct name, or None when no class text declares it."""
            build_structs()
            return struct_index.get((name or "").lower())

        # A by-name call carries a name-table index; whether it names a function is a question for the chain above.
        for e in pkg.exports:
            if pkg.class_name_of(e) != "Function":
                continue
            pay = pkg.data[e["offset"]:e["offset"] + e["size"]]
            n = len(pay)
            off, last, ok = 0, None, True
            for _ in range(6):
                try:
                    last, off = read_index(pay, off)
                except IndexError:
                    ok = False
                    break
            if not ok or last != e["name"]:
                continue
            if n >= 10 and pay[n - 10:n - 7] == epilogue:
                end = n - 7
            elif n >= 12 and pay[n - 12:n - 9] == epilogue:
                end = n - 9
            else:
                continue
            seen += 1
            start = off + 16
            if start >= end:
                continue
            try:
                nodes = parse(pay[start:end], table)
            except Refused:
                continue
            if sum(x["end"] - x["offset"] for x in nodes) != end - start:
                continue
            walked += 1
            oe = pkg.exports[e["outer"] - 1] if e["outer"] > 0 else None
            owner = pkg.name(oe["name"]) if oe is not None else "?"
            if oe is not None and oe.get("outer") and pkg.class_name_of(oe) == "State":
                owner = pkg.name(pkg.exports[oe["outer"] - 1]["name"])
            here_fn = pkg.name(e["name"])
            here_locals = local_decls(owner, here_fn)

            def call_result(expr):
                """The class a call's declared return type names: the receiver a chained call dispatches on.

                `GetOwner().Foo()` has no variable to type -- the receiver is the first call's *result*, and the
                only statement of its type is the callee's declaration (`function Actor GetOwner()`), which the
                class's own `ScriptText` carries. A `FinalFunction` names its Function export, so the callee's
                class is that export's outer (a State's function belongs to the class that owns the state); a
                `VirtualFunction` or `GlobalFunction` names a name, resolved on the caller's chain the way a
                self-call is, and then by the corpus when exactly one class declares it -- the same last lookup a
                by-name call site gets, because the chained call's receiver is that callee's own object and the
                corpus-only answer needs no receiver.
                """
                value, _e = read_index(expr["operands"], 0)
                if expr["name"] == "FinalFunction":
                    callee = None
                    if 0 < value <= len(pkg.exports):
                        x = pkg.exports[value - 1]
                        if pkg.class_name_of(x) == "Function" and x.get("outer"):
                            outer = pkg.exports[x["outer"] - 1]
                            cls = pkg.name(outer["name"])
                            if pkg.class_name_of(outer) == "State" and outer.get("outer"):
                                cls = pkg.name(pkg.exports[outer["outer"] - 1]["name"])
                            callee = (pkg_name, cls, pkg.name(x["name"]))
                    elif value < 0 and -value in import_at:
                        # A function another package declares is an *import*, and the import's own OuterIndex
                        # names the class that declares it -- so the return type is a statement in that class's
                        # text and not in this package at all. Twelve sites read "names no Function of this
                        # package" with a `PlayerOwner` import in front, which is a function, not a variable.
                        iname, ikind = import_at[-value]
                        iowner = (import_owner or {}).get(-value) or ""
                        pairs = class_pairs(iowner) if iowner else []
                        if _kind_key(ikind) != "Function":
                            return "", "call result: the import names a %s, not a function" % (ikind or "object")
                        if not pairs:
                            return "", "call result: the imported function's class is not in the corpus"
                        if len({p for p, _c in pairs}) > 1:
                            return "", "call result: the imported function's class is declared by two packages"
                        callee = (pairs[0][0], pairs[0][1], iname)
                    if callee is None:
                        return "", "call result: the operand names no Function of this package"
                else:
                    name = pkg.name(value) if 0 <= value < len(pkg.names) else ""
                    where, decl = on_chain(pkg_name, owner, name)
                    if where == "package":
                        callee = (pkg_name, owner, name)
                    elif where == "ancestor":
                        op, oc = decl.split(".", 1)
                        callee = (op, oc, name)
                    else:
                        # The chain is the caller's; the callee may still be declared by one class elsewhere in
                        # the corpus (`GetMoveTarget` and three others are), and a name exactly one class declares
                        # resolves there whatever the receiver is -- the rule the by-name call table already uses.
                        owners = decls.get(name, set())
                        if len(owners) != 1:
                            # Named, not counted: a residue row has to say which callee it could not place and
                            # how many classes claim it, or the next session re-finds it from the bytes.
                            if not owners:
                                return "", ("call result: the callee %s is declared by no class in the corpus"
                                            % (name or "?"))
                            return "", ("call result: the callee %s is declared by %d classes, none on the "
                                        "caller's chain" % (name, len(owners)))
                        (op, oc), = owners
                        callee = (op, oc, name)
                rets = class_source(callee[0], callee[1])[1]
                ret = _folded(rets, callee[2])
                if callee[2] not in rets and ret is None:
                    low = {k.lower(): v for k, v in rets.items()}
                    if callee[2].lower() not in low:
                        return "", "call result: the callee's class declares no return type for it"
                    ret = low[callee[2].lower()]
                if ret is None:
                    return "", "call result: the callee is declared twice with different types"
                if not ret:
                    return "", "call result: the callee returns nothing"
                cls = _class_of_type(ret)
                return (cls, "") if cls else ("", "call result: the callee returns a value that is not a class")

            def local_chain(name):
                """A local the caller's own source does not declare: the ancestor that declares the function.

                A function a class inherits is not in its own source, and neither are the locals its body
                declares, so the chain is walked the way a by-name self-call walks it, reading each ancestor's
                `ScriptText` for the same function name.
                """
                here, seen = (pkg_name, owner), set()
                while here in supers and here not in seen:
                    seen.add(here)
                    here = supers[here]
                    if not here[1]:
                        break
                    locs = class_source(here[0], here[1])[0]
                    decls = locs.get(here_fn)
                    if decls is None:
                        for fn, d in locs.items():
                            if fn.lower() == here_fn.lower():
                                decls = d
                                break
                    hit = _folded(decls, name) if decls else None
                    if hit is not None:
                        return hit, "%s.%s" % here
                return None, ""

            for node, i, sibs, parent in _tree(nodes):
                kind = CALL_TOKENS.get(table.rows[node["opcode"]]["name"])
                if kind is None or not node["operands"]:
                    continue
                value, _e = read_index(node["operands"], 0)
                token = table.rows[node["opcode"]]["name"]
                if kind == "by name":
                    name = pkg.name(value) if 0 <= value < len(pkg.names) else ""
                    prev = sibs[i - 1] if i > 0 else None
                    rtoken = "self" if prev is None else (prev["name"] or "op%02x" % prev["opcode"])
                    rtype, why = "", ""
                    if prev is not None:
                        if rtoken in OBJECT_TOKENS:
                            rtype, why = _receiver_reading(prev, export_at, import_at, prop_type,
                                                           prop_type_by_name, here_locals,
                                                           import_owner, owner_fixed,
                                                           owner_conflict, owner_agree,
                                                           call_result, local_chain, ancestor_local, local_case,
                                                           structs_for)
                            if rtoken in CALL_TOKENS:
                                call_sites[(rtoken, rtype or (why or "no reason"))] += 1
                        else:
                            value_tokens[rtoken] += 1
                            rtoken = "value"
                    where, nowners, uniq = resolve_name(pkg_name, owner, name) if name else ("", 0, "")
                    if rtype and rtoken in ("ArrayElement", "DynamicArrayElement"):
                        array_fixed[(rtoken, rtype)] += 1
                    if not where and rtype and name:
                        placed = place_on_receiver(rtype, name, recv_state)
                        if placed:
                            where = "receiver:%s" % placed
                        else:
                            gap_classes[rtype] += 1
                            hits = place_below(rtype, name)
                            gap_rows.append((pkg_name, owner, pkg.name(e["name"]), name, rtype,
                                             _operand_name(prev, export_at, import_at),
                                             (prev["name"] or "op%02x" % prev["opcode"]) if prev else "self",
                                             ",".join(sorted("%s.%s" % h for h in hits))))
                            if len(hits) == 1:
                                (hp, hc), = hits
                                where = "descendant:%s.%s" % (hp, hc)
                                below_uniq[name].add("%s.%s" % (hp, hc))
                            elif hits:
                                below_multi[name] += 1
                            elif name in decls:
                                below_outside[name] += 1
                            else:
                                below_none[name] += 1
                    if not where and name and rtoken in OBJECT_TOKENS and not rtype:
                        receiver_gap[why or rtoken] += 1
                        residue.append((pkg_name, owner, pkg.name(e["name"]), name, rtoken,
                                        _operand_name(prev, export_at, import_at), why or rtoken))
                        if why.startswith("import:"):
                            gap_names[_operand_name(prev, export_at, import_at)] += 1
                            iv, _ie = read_index(prev["operands"], 0)
                            if iv < 0 and -iv in import_owner:
                                import_owners[import_owner[-iv] or "?"] += 1
                        if why.startswith("import: names a") and len(gap_class) < 8:
                            gap_class.append("%s.%s -> %s on %s"
                                             % (pkg_name, pkg.name(e["name"]), name,
                                                _operand_name(prev, export_at, import_at)))
                    rows.append((pkg_name, owner, pkg.name(e["name"]), token, kind, name,
                                 "Function" if where else "name", where, nowners, uniq, rtoken, rtype))
                    continue
                if value == 0:
                    rows.append((pkg_name, owner, pkg.name(e["name"]), token, kind, "", ""))
                elif value > 0 and value in export_at:
                    rows.append((pkg_name, owner, pkg.name(e["name"]), token, kind, export_at[value][0],
                                 export_at[value][1]))
                elif value < 0 and -value in import_at:
                    rows.append((pkg_name, owner, pkg.name(e["name"]), token, kind, import_at[-value][0],
                                 import_at[-value][1]))
                else:
                    rows.append((pkg_name, owner, pkg.name(e["name"]), token, kind, "", "out of range"))
    static = [r for r in rows if r[4] == "static"]
    by_name = [r for r in rows if r[4] == "by name"]
    print("%d scripts with an epilogue, %d walked; %d call sites" % (seen, walked, len(rows)))
    print("  static (FinalFunction): %d, of which the target is a Function: %d"
          % (len(static), sum(1 for r in static if r[6] == "Function")))
    here = [r for r in by_name if r[7] == "package"]
    above = [r for r in by_name
             if r[7] and r[7] != "package" and not r[7].startswith(("corpus:", "receiver:", "descendant:"))]
    corpus = [r for r in by_name if r[7].startswith("corpus:")]
    recv = [r for r in by_name if r[7].startswith("receiver:")]
    below_rows = [r for r in by_name if r[7].startswith("descendant:")]
    wide = [r for r in by_name if not r[7] and r[5]]
    only = {r[5]: r[9] for r in corpus}
    wide_n = {r[5]: r[8] for r in wide}
    print("  by name (VirtualFunction, GlobalFunction): %d" % len(by_name))
    print("    naming a declaring class: %d of %d (%.1f%%)"
          % (len(by_name) - len(wide), len(by_name),
             100.0 * (len(by_name) - len(wide)) / max(1, len(by_name))))
    print("    on the caller's chain: %d -- %d in its own class, %d on an ancestor (top: %s)"
          % (len(here) + len(above), len(here), len(above),
             ", ".join("%s %d" % kv for kv in collections.Counter(r[7] for r in above).most_common(5))))
    print("      of those, %d name a function only a *state* of that class declares (the class owns the state)"
          % sum(chain_state.values()))
    print("      the chain's package names, folded from the file's spelling: %d row(s) over %d package(s) (%s), "
          "and %d of %d chain target(s) had no key before the fold"
          % (sum(respelled.values()), len(respelled),
             ", ".join("%s->%s %d" % (a, b, n) for (a, b), n in respelled.most_common(4)),
             len(orphans) - len(orphans_left), len(orphans)))
    print("    by the corpus alone: %d site(s) reach the one class that declares the name (%d names), top: %s"
          % (len(corpus), len(only),
             ", ".join("%s -> %s %d" % (n, only[n], c)
                       for n, c in collections.Counter(r[5] for r in corpus).most_common(5))))
    print("    on the receiver's chain: %d (%d names) -- the expression in front of the call types to a class "
          "(%d distinct, top: %s)"
          % (len(recv), len({r[5] for r in recv}),
             len({r[11] for r in recv}),
             ", ".join("%s %d" % kv for kv in collections.Counter(r[11] for r in recv).most_common(5))))
    print("      of those, %d place because the receiver's type names a class in another case, top: %s"
          % (sum(case_fixed.values()), ", ".join("%s %d" % kv for kv in case_fixed.most_common(6))))
    print("      and %d name a function only a *state* of the receiver's chain declares"
          % sum(recv_state.values()))
    open_ = [r for r in wide if not r[7]]
    untyped = [r for r in open_ if r[10] in OBJECT_TOKENS and not r[11]]
    typed_gap = [r for r in open_ if r[10] in OBJECT_TOKENS and r[11]]
    locals_ = [r for r in untyped if r[10] == "LocalVariable"]
    print("    decided by the receiver: %d site(s) across %d names, top: %s"
          % (len(wide), len(wide_n),
             ", ".join("%s %d over %d classes" % (n, c, wide_n[n])
                       for n, c in collections.Counter(r[5] for r in wide).most_common(5))))
    print("      an object expression with no recorded type: %d -- %d of them a local, %d not"
          % (len(untyped), len(locals_), len(untyped) - len(locals_)))
    print("      a directive line between a declaration and its body: %d declaration(s) over %d class text(s)%s"
          % (preproc["gaps"], preproc["classes"],
             (": " + ", ".join(sorted(preproc["names"]))) if preproc["names"] else ""))
    print("      of the receiver-typed sites, %d had a local in front (typed from the class's own ScriptText)"
          % len([r for r in recv if r[10] == "LocalVariable"]))
    if local_case:
        print("      a local whose declaration the source spells in another case: %d site(s), top: %s"
              % (sum(local_case.values()), ", ".join("%s %d" % kv for kv in local_case.most_common(6))))
    if ancestor_local:
        print("      of the locals the caller's own source does not declare, %d are typed from an ancestor's "
              "declaration (%d class(es), top: %s)"
              % (sum(ancestor_local.values()), len(ancestor_local),
                 ", ".join("%s %d" % kv for kv in ancestor_local.most_common(6))))
    print("      an expression that typed to a class whose chain declares no such name: %d, of which %d reach "
          "exactly one descendant that declares it (descendant:Pkg.Class, %d names), top: %s"
          % (len(typed_gap) + len(below_rows), len(below_rows), len({r[5] for r in below_rows}),
             ", ".join("%s -> %s %d" % (n, "/".join(sorted(below_uniq[n])), c)
                       for n, c in collections.Counter(r[5] for r in below_rows).most_common(5))))
    print("        the rest stay a dispatch: %d over several descendants (%d names, top: %s), %d a name only classes "
          "outside the subtree declare, %d a name no class in the corpus declares"
          % (sum(below_multi.values()), len(below_multi),
             ", ".join("%s %d" % kv for kv in below_multi.most_common(4)),
             sum(below_outside.values()), sum(below_none.values())))
    print("        those %d receivers by class: %s"
          % (len(typed_gap) + len(below_rows),
             ", ".join("%s %d" % kv for kv in gap_classes.most_common(6))))
    if gap_rows:
        # A residue counted by site overstates it: these rows are one *declaration* asked 38 times, and the
        # grouping is what separates a typing gap from 38 of them.
        shapes = collections.Counter((r[6], r[5], r[4]) for r in gap_rows)
        print("        the residue's receiver shapes (%d over %d site(s), by kind, operand and declared type): %s"
              % (len(shapes), len(gap_rows),
                 ", ".join("%s %s %s %d" % (k[0], k[1], k[2], c) for k, c in shapes.most_common(6))))
    print("        names only outside the subtree declare: %s"
          % ", ".join("%s %d" % kv for kv in below_outside.most_common(6)))
    print("        names no class declares: %s"
          % ", ".join("%s %d" % kv for kv in below_none.most_common(6)))
    if lists and gap_rows:
        print("      the typed residue with names: %d site(s); the first %d"
              % (len(gap_rows), min(lists, len(gap_rows))))
        for r in sorted(gap_rows, key=lambda r: (r[4], r[3], r[0], r[1], r[2]))[:lists]:
            print("        %-6s %-26s %-28s %-24s receiver %-6s %-16s %-18s below: %s"
                  % (r[0], r[1][:26], r[2][:28], r[3][:24], r[4][:6], r[6][:16], r[5][:18],
                     r[7] or "-"))
    print("      a completed value in front (a self-call, or a receiver the walk did not reach): %d"
          % (len(open_) - len(untyped) - len(typed_gap)))
    if value_tokens:
        print("        the token that produced that value: %s"
              % ", ".join("%s %d" % kv for kv in value_tokens.most_common(8)))
    if call_sites:
        typed_c, rest_c = collections.Counter(), collections.Counter()
        for (tok, what), n in call_sites.items():
            if what and not what.startswith("call result"):
                typed_c[what] += n
            else:
                rest_c[what or "no reason"] += n
        print("      a receiver that is a call result: %d site(s), %d typed from the callee's declared return "
              "type (top: %s)"
              % (sum(call_sites.values()), sum(typed_c.values()),
                 ", ".join("%s %d" % kv for kv in typed_c.most_common(6))))
        if rest_c:
            print("        the rest by what the callee's own statement says: %s"
                  % ", ".join("%s %d" % kv for kv in rest_c.most_common(6)))
    print("      why an expression in front names no class: %s"
          % ", ".join("%s %d" % kv for kv in receiver_gap.most_common(7)))
    if lists and residue:
        print("      the residue with names: %d site(s) over %d reason(s); the first %d, by reason"
              % (len(residue), len(receiver_gap), min(lists, len(residue))))
        for r in sorted(residue, key=lambda r: (r[6], r[0], r[1], r[2], r[3]))[:lists]:
            print("        %-6s %-28s %-30s %-24s %-10s %-16s %s"
                  % (r[0], r[1][:28], r[2][:30], r[3][:24], r[4], r[5][:16], r[6]))
    if array_fixed:
        print("      a receiver that is an array element: %d site(s) over %d (token, class) "
              "pairs, top: %s"
              % (sum(array_fixed.values()), len(array_fixed),
                 ", ".join("%s/%s %d" % (k[0], k[1], v) for k, v in array_fixed.most_common(6))))
    if gap_names:
        print("      the imported properties, by name: %s"
              % ", ".join("%s %d" % kv for kv in gap_names.most_common(8)))
    if import_owners:
        print("      the class those imports belong to: %s"
              % ", ".join("%s %d" % kv for kv in import_owners.most_common(8)))
    if owner_fixed:
        print("      typed by the import's own owner class: %d site(s) over %d class(es), top: %s"
              % (sum(owner_fixed.values()), len(owner_fixed),
                 ", ".join("%s %d" % kv for kv in owner_fixed.most_common(6))))
    if owner_agree or owner_conflict:
        print("      where every declarer agrees, the owner's own class agrees in %d site(s) "
              "and differs in %d" % (sum(owner_agree.values()), len(owner_conflict)))
    if owner_conflict:
        print("      where the owner declares a type the other declarers do not: %d name(s), top: %s"
              % (len(owner_conflict),
                 ", ".join("%s %d" % kv for kv in owner_conflict.most_common(6))))
    if gap_class:
        print("      a receiver import that names a class rather than a variable: %s" % "; ".join(gap_class[:6]))
    callees = collections.Counter([r[5] for r in static if r[6] == "Function" and r[5]]
                                  + [r[5] for r in by_name if r[5] and r[7]])
    print("  most-called resolved targets: %s" % ", ".join("%s %d" % kv for kv in callees.most_common(8)))
    # The page quotes one set of numbers, so the run writes them into a `key,value` artifact the doc block renders
    # from. Every figure below is one the report above printed, so the block, the report and the gate are one read.
    census = [
        ("packages", len(files)),
        ("epilogue_scripts", seen),
        ("walked_scripts", walked),
        ("call_sites", len(rows)),
        ("static_sites", len(static)),
        ("static_function_targets", sum(1 for r in static if r[6] == "Function")),
        ("by_name_sites", len(by_name)),
        ("by_name_naming_class", len(by_name) - len(wide)),
        ("chain_own", len(here)),
        ("chain_ancestor", len(above)),
        ("chain_state_only", sum(chain_state.values())),
        ("chain_renamed_packages", sum(respelled.values())),
        ("corpus_only", len(corpus)),
        ("corpus_names", len(only)),
        ("receiver_chain", len(recv)),
        ("receiver_names", len({r[5] for r in recv})),
        ("receiver_types", len({r[11] for r in recv})),
        ("receiver_case", sum(case_fixed.values())),
        ("receiver_state_only", sum(recv_state.values())),
        ("decided_by_receiver", len(wide)),
        ("decided_names", len(wide_n)),
        ("untyped_object", len(untyped)),
        ("untyped_local", len(locals_)),
        ("directive_gaps", preproc["gaps"]),
        ("directive_classes", preproc["classes"]),
        ("local_case_sites", sum(local_case.values())),
        ("ancestor_local_sites", sum(ancestor_local.values())),
        ("typed_gap", len(typed_gap)),
        ("typed_gap_shapes", len({(r[6], r[5], r[4]) for r in gap_rows})),
        ("descendant_placed", len(below_rows)),
        ("below_several", sum(below_multi.values())),
        ("below_outside", sum(below_outside.values())),
        ("below_none", sum(below_none.values())),
        ("completed_value", len(open_) - len(untyped) - len(typed_gap)),
        ("import_owner_typed", sum(owner_fixed.values())),
        ("owner_conflict_names", len(owner_conflict)),
        ("residue_named", len(residue)),
        ("typed_residue_named", len(gap_rows)),
    ]
    if out:
        os.makedirs(out, exist_ok=True)
        # A control run is not a census: the shuffle writes its own artifact so the two cannot overwrite each
        # other, and the page quotes both.
        dest = "script_call_shuffle.csv" if _SHUFFLE else "script_call_census.csv"
        with open(os.path.join(out, dest), "w", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["key", "value"])
            for key, value in census:
                w.writerow((key, value))
        print("wrote %s/%s (%d row(s))" % (out, dest, len(census)))
        if _SHUFFLE:
            # The control writes no call table: a shuffled placement is not a census row, and overwriting the
            # census with one would make the page quote a reading nobody measured.
            print("the control writes no call table (a shuffled placement is not a census row)")
            return 0
        with open(os.path.join(out, "script_calls.csv"), "w", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["package", "class", "function", "token", "dispatch", "target", "target_class",
                        "resolved_in", "declaring_classes", "only_class", "receiver", "receiver_type"])
            for row in rows:
                w.writerow(list(row) + [""] * (12 - len(row)))
        print("wrote %s/script_calls.csv (%d rows)" % (out, len(rows)))
    return 0


def switches_report(path, table, out=None):
    """What a `0x05` switch's operand byte is: the width, in bytes, of the value it compares.

    `execSwitch` is the body `GNatives` slot 5 holds (`0x0004ca20`, 348 bytes) and it reads the operand itself:
    one byte, then the switch expression evaluated into a 12-byte result buffer, then per case a 16-bit offset, a
    case value expression into a second buffer, and a comparison. `FUN_00036bd0` is that comparison -- `repz cmpsb`
    over the count in its third argument, no locals, `ret` -- and when the byte is zero the body calls `__wcsicmp`
    (`0x00036d00`) on the two buffers instead. So the byte is the number of bytes compared, i.e. the width of the
    value the switch compares, and zero says the value is a wide string.

    This mode is the corpus side of that reading: the byte each switch carries, the opcodes the expression and the
    case values are built from, and how many cases follow. The width reading has to survive three pairs -- 1 with
    one-byte constants, 4 with `IntConst`, 0 with `StringConst` -- and any other byte is a finding.
    """
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    from ue2pkg import Package                                # noqa: PLC0415 - only for a real package

    def nm(op):
        return (table.rows[op]["name"] or "op%02x" % op) if op in table.rows else "?"

    files = ([os.path.join(path, f) for f in sorted(os.listdir(path)) if f.lower().endswith(".u")]
             if os.path.isdir(path) else [path])
    rows = []
    sites = collections.Counter()          # (byte, expression opcode) -> sites
    values = collections.Counter()         # (byte, case-value opcode) -> case values
    span = {}                              # byte -> [min cases, max cases]
    ended = collections.Counter()          # (byte, how the case list ended) -> sites
    walked = 0
    for one in files:
        pkg = Package(one)
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        name = os.path.basename(one).rsplit(".", 1)[0]
        for e in pkg.exports:
            if pkg.class_name_of(e) != "Function":
                continue
            found = top_level(pkg, e, table)
            if found is None:
                continue
            nodes, data = found
            walked += 1
            cls = pkg.name(pkg.exports[e["outer"] - 1]["name"]) if e.get("outer") else "-"
            func = pkg.name(e["name"])
            # The join key with `inventory/jump_branches.csv` is this export's qualified path, not the pair above:
            # `class` is the *immediate* outer, so a state-owned body is keyed to its state's name and two classes'
            # same-named states collide on one key (U20).
            key = export_path(pkg, e)
            for i, node in enumerate(nodes):
                if node["opcode"] != 0x05:
                    continue
                byte = node["operands"][0] if node["operands"] else -1
                expr = node["children"][0]["opcode"] if node["children"] else -1
                sites[(byte, expr)] += 1
                seen, vals, why = 0, [], "end"
                for nxt in nodes[i + 1:]:
                    if nxt["opcode"] == 0x05:
                        why = "nested-switch"
                        break
                    if nxt["opcode"] != 0x0A:
                        continue
                    if nxt["operands"][:2] == b"\xff\xff":
                        why = "terminator"
                        break
                    seen += 1
                    # The case is `<2-byte offset><value expression>`; the byte after the offset names the
                    # token the value is built from, which is the check this census exists for.
                    pos = nxt["offset"] + 3
                    if pos < len(data):
                        vals.append(data[pos])
                        values[(byte, data[pos])] += 1
                ended[(byte, why)] += 1
                lo, hi = span.get(byte, (None, None))
                span[byte] = (seen if lo is None else min(lo, seen), seen if hi is None else max(hi, seen))
                rows.append([name, cls, func, "0x%04x" % node["offset"], byte, nm(expr), seen,
                             ";".join(nm(v) for v in sorted(set(vals))) or "-", why, key])
    total = sum(sites.values())

    print("%d scripts walk clean; %d switch sites" % (walked, total))
    print("%-4s %6s %-30s %-30s %s" % ("byte", "sites", "expression built from", "case values built from", "cases"))
    for byte in sorted(span):
        exprs = [(nm(op), n) for (b, op), n in sites.items() if b == byte]
        vals = [(nm(op), n) for (b, op), n in values.items() if b == byte]
        print("%-4d %6d %-30s %-30s %d..%d" % (
            byte, sum(n for _t, n in exprs),
            ", ".join("%s %d" % kv for kv in sorted(exprs, key=lambda kv: -kv[1])[:3]),
            ", ".join("%s %d" % kv for kv in sorted(vals, key=lambda kv: -kv[1])[:3]),
            span[byte][0], span[byte][1]))
    print("how each case list ended: %s" % ", ".join(
        "byte %d %s %d" % (b, why, n) for (b, why), n in sorted(ended.items(), key=lambda kv: -kv[1])))
    lost = sum(n for (_b, why), n in ended.items() if why == "end")
    if lost:
        # A switch's case list is a chain of `Case` tokens ending on `0xffff`, so a site whose stream ends with no
        # list is the walk losing its place, not a switch with no cases (`--switches` measured seven of those on
        # 2026-11-11, all of them a `Case` row that read its own value twice). Refuse the artifact rather than
        # write a row the page would have to explain away.
        print("FAIL %d switch site(s) reach no case list before the stream ends: a list is a chain, so that is the"
              " walk losing its place, not a switch without cases" % lost)
        return 1
    if out:
        os.makedirs(out, exist_ok=True)
        path_out = os.path.join(out, "switch_operands.csv")
        with open(path_out, "w", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(SWITCH_COLUMNS)
            for row in sorted(rows):
                w.writerow(row)
        print("wrote %s (%d switch sites, widths %s)"
              % (path_out, total, ", ".join(str(b) for b in sorted(span))))
    return 0


# ==== The switch census's page block: `inventory/switch_operands.csv` is the only input ====
SWITCH_CSV = os.path.join(ROOT, "inventory", "switch_operands.csv")
SWITCH_COLUMNS = ("package", "class", "function", "offset", "width", "expression", "cases", "case_values", "ended",
                   "path")
SWITCH_MARK = ("<!-- generated:switch-widths -->", "<!-- /generated:switch-widths -->")
# How a case list can stop. `terminator` is the chain's own end (`Case` carrying `0xffff`); `nested-switch` is a
# `Switch` inside a case body, which this forward scan meets before its own terminator (the chain walk in
# `inventory/jump_branches.csv` is what counts those lists' arms). `end` is neither: the stream ran out with no
# terminator, i.e. the walk lost its place, which is what every one of this artifact's seven `end` rows turned out
# to be -- so `--switches` refuses to write one and `switches_check` fails on it.
SWITCH_ENDINGS = ("terminator", "nested-switch")
# The case tokens that carry a value rather than name one. A case value built from anything else (`InstanceVariable`,
# `NameConst`, `PrimitiveCast`) is the compiler emitting the comparison's other side as an expression.
SWITCH_LITERALS = ("StringConst", "ByteConst", "IntConstByte", "IntConst", "IntZero", "IntOne")


def read_switches(path=SWITCH_CSV):
    """The census rows, or a stop when the artifact is missing."""
    if not os.path.exists(path):
        sys.exit("switch-doc: %s does not exist" % path)
    rows = list(csv.DictReader(open(path, newline="")))
    if not rows:
        sys.exit("switch-doc: %s holds no rows" % path)
    return rows


def switch_census(rows):
    """What the page's block quotes, every figure counted from the rows: the artifact is its own source.

    Nothing here comes from the measuring run, so `--switches-doc --check-doc` rebuilds the block from the
    committed CSV alone and `make ci` needs no dump (`tools/ci.py`'s `check_switch_doc`).
    """
    per = {}
    for r in rows:
        width = int(r["width"])
        entry = per.setdefault(width, {"sites": 0, "values": collections.Counter(), "lo": None, "hi": 0,
                                       "expr": collections.Counter()})
        entry["sites"] += 1
        cases = int(r["cases"])
        entry["lo"] = cases if entry["lo"] is None else min(entry["lo"], cases)
        entry["hi"] = max(entry["hi"], cases)
        entry["cases"] = entry.get("cases", 0) + cases
        entry["expr"][r["expression"]] += 1
        for value in (r["case_values"] or "").split(";"):
            if value and value != "-":
                entry["values"][value] += 1
    ended = collections.Counter(r["ended"] for r in rows)
    named = [(r["path"], r["offset"], int(r["width"])) for r in rows if r["ended"] == "nested-switch"]
    return {"rows": len(rows),
            "functions": len({(r["package"], r["path"]) for r in rows}),
            "per": per, "ended": ended, "nested": named}


def switches_doc_block(rows):
    """Render `inventory/switch_operands.csv` as the page's table and the sentences that read it.

    The artifact records, per site, **which tokens build that site's case values** (a set, not a tally), so every
    figure here counts sites. The case *values* a width holds come from the `cases` column's total, which is a count
    of tokens -- the two are quoted separately and neither is derived from the other.
    """
    c = switch_census(rows)
    per, ended = c["per"], c["ended"]
    words = {0: "zero", 1: "one", 2: "two", 3: "three", 4: "four"}
    lines = ["**Every `Switch` token a clean walk reaches** -- **%s** sites over **%s** functions, and the operand"
             " byte carries %s widths:"
             % (format(c["rows"], ",d"), format(c["functions"], ",d"),
                words.get(len(per), str(len(per))))]
    lines += ["", "| width | sites | case values are built from (sites) | cases in total | per switch |",
              "|---:|---:|---|---:|---|"]
    for width in sorted(per):
        e = per[width]
        values = ", ".join("`%s` %d" % kv for kv in sorted(e["values"].items(), key=lambda kv: (-kv[1], kv[0])))
        lines.append("| %d | %d | %s | %s | %d..%d |"
                     % (width, e["sites"], values or "-", format(e.get("cases", 0), ",d"), e["lo"], e["hi"]))

    expr_sites = [r for r in rows
                  if any(v not in SWITCH_LITERALS for v in (r["case_values"] or "").split(";") if v and v != "-")]
    if expr_sites:
        by_name = collections.Counter()
        for r in expr_sites:
            for v in (r["case_values"] or "").split(";"):
                if v and v != "-" and v not in SWITCH_LITERALS:
                    by_name[v] += 1
        lines += ["", "**A case value is not always a literal.** %s of the %s sites build at least one case value"
                  " from an expression rather than a constant -- %s -- so the comparison's other side is code the"
                  " compiler emitted, not a value folded into the token stream."
                  % (format(len(expr_sites), ",d"), format(c["rows"], ",d"),
                     ", ".join("%s on %s site(s)" % ("`%s`" % v, format(n, ",d"))
                               for v, n in sorted(by_name.items(), key=lambda kv: (-kv[1], kv[0]))))]

    lines += ["", "**How each list ended:** **%s** on the `0xffff` terminator, and **%s** at a `Switch` that belongs"
              " to a case body, so this forward scan meets it before the list's own terminator -- %s."
              % (format(ended.get("terminator", 0), ",d"), format(len(c["nested"]), ",d"),
                 ", ".join("`%s`" % path for path, _off, _w in c["nested"]) if c["nested"] else "none")]
    if c["nested"]:
        lines += ["Those %d rows count the arms they reach before the nested switch, so their `cases` is a lower"
                  " bound; `inventory/switch_join.csv` (`tools/switch-join.py`) pairs each one with the chain its"
                  " `Case` operands link -- the handler's own reading -- and fills or confirms it in the next"
                  " section." % len(c["nested"])]

    lines += ["", "The numbers are `inventory/switch_operands.csv` (`tools/uscript-dis.py --switches`), the"
              " artifact this block is rendered from; `make switch-operands` re-runs the walk against the dump and"
              " `--switches-doc --write-doc docs/BYTECODE.md` re-renders the block from the artifact alone, so"
              " `make ci` needs no dump to prove the page still matches its census."]
    return "\n".join(lines)


def switches_emit_doc(write_doc=None, check_doc=None):
    """Write or check the switch-widths block. `--check-doc` reads the artifact only, so the gate is dump-free."""
    path = write_doc or check_doc
    block = switches_doc_block(read_switches())
    with open(path, encoding="utf-8") as fh:
        current = fh.read()
    begin, end = SWITCH_MARK
    i, j = current.find(begin), current.find(end)
    if i < 0 or j <= i:
        sys.exit("document has no %s ... %s block" % SWITCH_MARK)
    fresh = current[: i + len(begin)] + "\n" + block + "\n" + current[j:]
    if check_doc:
        if fresh != current:
            print("FAIL %s: the generated switch-widths block is stale" % path)
            return 1
        print("ok   switch-widths: %s matches its rows" % path)
    else:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(fresh)
        print("ok   switch-widths: wrote %s" % path)
    return 0


def switches_check(path=SWITCH_CSV):
    """`inventory/switch_operands.csv` against its own claims, plus the `Case` row's operand length -- no dump.

    Three claims, and each is one a stale or corrupt artifact fails. Every width is one the interpreter's
    comparison can read (`0`, `1` or `4`: `repz cmpsb` over a byte count, `__wcsicmp` at zero). A one-byte
    switch's cases are one-byte tokens and a wide-string switch's are `StringConst`, so a row whose values came
    from another width is a desynchronised walk, not a switch. And no list ends at `end`: a list is a chain, so
    running out of stream means the walk lost its place -- which is what all seven of the rows this artifact
    carried until 2026-11-17 were, every one of them a `Case` row that read its own value twice.

    The synthetic stream is the regression that residue was: a switch with two cases must parse into two `Case`
    tokens with a value each, and the value token must sit three bytes past the `Case` (two bytes of link, then
    the token) -- which a pattern that consumes the value twice, or twice the link, cannot produce.
    """
    fails = []
    if not os.path.exists(path):
        print("FAIL switch-census: %s does not exist" % path)
        return 1
    with open(path, newline="") as fh:
        head = next(csv.reader(fh))
        fh.seek(0)
        rows = list(csv.DictReader(fh))
    if tuple(head) != SWITCH_COLUMNS:
        fails.append("%s: header %s" % (path, head))
    for r in rows:
        where = "`%s` at %s" % (r.get("path") or "%s.%s" % (r["class"], r["function"]), r["offset"])
        try:
            width, cases = int(r["width"]), int(r["cases"])
        except ValueError:
            fails.append("a row with a non-numeric width or case count: %s" % where)
            continue
        if width not in (0, 1, 4):
            fails.append("%s carries width %d: the interpreter compares 0, 1 or 4 bytes" % (where, width))
        if r["ended"] not in SWITCH_ENDINGS:
            fails.append("%s ends at %r: a switch's list is a chain, so that is the walk losing its place"
                         % (where, r["ended"]))
        values = [v for v in (r["case_values"] or "").split(";") if v and v != "-"]
        if width == 0 and any(v != "StringConst" for v in values):
            fails.append("%s is a wide-string switch with a case value that is not `StringConst`: %s"
                         % (where, ",".join(values)))
        if width == 1 and any(v in ("IntConstByte", "IntZero", "IntOne", "IntConst", "StringConst") for v in values):
            fails.append("%s is a one-byte switch with a wider case value: %s" % (where, ",".join(values)))
        if width == 4 and any(v in ("ByteConst", "StringConst") for v in values):
            fails.append("%s is a four-byte switch with a narrower case value: %s" % (where, ",".join(values)))
        if cases < 0:
            fails.append("%s counts %d cases" % (where, cases))

    table = Table()
    by_name = {}
    for code, row in table.rows.items():
        if row["name"]:
            by_name.setdefault(row["name"], code)

    def op(name):
        if name not in by_name:
            fails.append("the table has no opcode named %s" % name)
            return 0
        return by_name[name]

    stream = bytes([op("Switch"), 1, op("LocalVariable"), 2,
                    op("Case"), 0x10, 0x00, op("ByteConst"), 2,
                    op("Case"), 0x20, 0x00, op("ByteConst"), 3,
                    op("Case"), 0xFF, 0xFF])
    try:
        nodes = parse(stream, table)
    except Refused as exc:
        fails.append("a switch with two one-byte cases does not parse: %s" % exc)
        nodes = []
    if nodes:
        if len(nodes) != 4:
            fails.append("the synthetic switch parses into %d top-level token(s), wanted 4" % len(nodes))
        else:
            switch, first, second, last = nodes
            if switch["opcode"] != op("Switch") or switch["operands"] != b"\x01":
                fails.append("the synthetic switch is not a `Switch` carrying width 1")
            for case in (first, second):
                if case["opcode"] != op("Case"):
                    fails.append("%#x is not a `Case`" % case["offset"])
                    continue
                if not case["children"] or case["children"][0]["opcode"] != op("ByteConst"):
                    fails.append("the case at %#x carries no one-byte value" % case["offset"])
                    continue
                if stream[case["offset"] + 3] != op("ByteConst"):
                    fails.append("the case at %#x does not hold its value token three bytes in, so the"
                                 " `case_values` column reads the wrong byte" % case["offset"])
            if last["opcode"] != op("Case") or last["operands"] != b"\xff\xff" or last["children"]:
                fails.append("the last `Case` is not the bare `0xffff` terminator")
            if sum(n["end"] - n["offset"] for n in nodes) != len(stream):
                fails.append("the synthetic switch does not cover its own bytes")
            else:
                counted = sum(1 for n in nodes
                              if n["opcode"] == op("Case") and n["operands"][:2] != b"\xff\xff")
                if counted != 2:
                    fails.append("a two-case switch is counted as %d case(s)" % counted)
    for f in fails:
        print("FAIL switch-census: %s" % f)
    if not fails:
        print("ok   switch-census: %d rows, widths %s, no list ends at `end`"
              % (len(rows), ", ".join(str(w) for w in sorted({int(r["width"]) for r in rows}))))
    return 1 if fails else 0


EPILOGUE = bytes([0x04, 0x0B, 0x47])


def locate(export, data):
    """Where a function's script sits in its payload: `(status, body, start, end, name_end, front)`.

    One answer for both halves of the tool. The header is six archive-compact values ending on the export's own
    name, the script starts at `name_end + 16`, and the epilogue sits 7 bytes before the payload's end (9 for a Net
    function, whose `RepOffset` comes first). The `status` keeps the negatives apart, because they are different
    facts: `scriptless` is a native with no epilogue at all (the bulk of them), `unaligned` is a header that does
    not end on the export's name, `short` is a payload too small to hold a header, and `empty` is an epilogue with
    no room for a script in front of it.

    `name_end` and the six `front` values are returned for the readers that ask about the header itself
    (`--sizefield`, which reads the dword at `name_end + 12`). A caller that decodes the front for itself is how
    `--sizefield` came to read that field two bytes early: four payloads carry the export's name as their **fifth
    and sixth** front value, so a loop that stops at the first match stops one value short of the name end that
    this six-value read requires. One locator, read by every caller.
    """
    pay = data[export["offset"]:export["offset"] + export["size"]]
    n = len(pay)
    off, last, front = 0, None, []
    for _ in range(6):
        try:
            last, off = read_index(pay, off)
        except IndexError:
            return "short", b"", 0, 0, 0, front
        front.append(last)
    if last != export["name"]:
        return "unaligned", b"", 0, 0, off, front
    if n >= 10 and pay[n - 10:n - 7] == EPILOGUE:
        end = n - 7
    elif n >= 12 and pay[n - 12:n - 9] == EPILOGUE:
        end = n - 9
    else:
        return "scriptless", b"", 0, 0, off, front
    start = off + 16
    if start >= end:
        return "empty", b"", start, end, off, front
    return "ok", pay[start:end], start, end, off, front


def trailer_of(pay):
    """`(body_end, flags, token, precedence, rep_offset, length)` for a `Function` payload's tail, or None.

    The 7-byte trailer is `[NativeToken u16][OperPrecedence u8][FunctionFlags u32]` and the 9-byte Net
    form keeps `RepOffset` (u16) **after** the flags -- the last two bytes -- so the flags word sits at
    `payload_end - 6`, not `payload_end - 4` (`docs/BYTECODE.md`, corrected 2026-12-14 on the five Net
    natives that are the only scriptless payloads with that trailer). A body ends on `0b 47` either way:
    a scripted one puts `04` (`Return`) in front of it, a native relay has no `Return`. The function
    reads the trailer from the payload's end instead of from an epilogue position, so it also answers
    for the 785 payloads `locate()` refuses (no `04 0b 47` at the 7/9-byte offset).
    """
    n = len(pay)
    if n >= 11 and pay[n - 11:n - 9] == b"\x0b\x47":
        flags = struct.unpack_from("<I", pay, n - 6)[0]
        if flags & 0x40:
            token = struct.unpack_from("<H", pay, n - 9)[0]
            rep = struct.unpack_from("<H", pay, n - 2)[0]
            return n - 9, flags, token, pay[n - 7], rep, 9
    if n >= 9 and pay[n - 9:n - 7] == b"\x0b\x47":
        flags = struct.unpack_from("<I", pay, n - 4)[0]
        if not (flags & 0x40):
            token = struct.unpack_from("<H", pay, n - 7)[0]
            return n - 7, flags, token, pay[n - 5], None, 7
    return None


def place_payload(export, data):
    """Where a payload `locate()` refuses has its body: a dict, or None.

    Two shapes are left after the epilogue locator: a native's **relay** body (no `04` return, 673
    payloads, 5 of them Net) and an **operator declaration** (112), whose six-value front's last value
    is the operator's own symbol rather than the export's name -- the export's name is the composed
    `Add_IntInt`, the front names `+`. Both keep the same 16-byte run after the front
    (`0, line, textpos, size`) and the same trailer (`trailer_of`). Returns `body`, `start`, `end`
    (where the trailer begins), `name_end`, `front`, `flags`, `token`, `precedence`, `rep_offset`,
    `symbol_front` (True when the sixth value is not the export's name) and the run's four words.
    """
    pay = data[export["offset"]:export["offset"] + export["size"]]
    n = len(pay)
    tr = trailer_of(pay)
    if tr is None:
        return None
    body_end, flags, token, prec, rep, tail_len = tr
    try:
        off, vals = 0, []
        for _ in range(6):
            v, off = read_index(pay, off)
            vals.append(v)
    except IndexError:
        return None
    name_ok = vals[5] == export["name"]
    if not name_ok and (flags & OPERATOR_FLAGS) != OPERATOR_FLAGS:
        return None
    start = off + 16
    if start >= body_end:
        return None
    body = pay[start:body_end]
    if not body.endswith(b"\x0b\x47"):
        return None
    if off + 16 > n:
        return None
    run = struct.unpack_from("<4I", pay, off)
    return {"status": "placed", "body": body, "start": start, "end": body_end, "name_end": off,
            "front": vals, "flags": flags, "token": token, "precedence": prec, "rep_offset": rep,
            "tail_len": tail_len, "symbol_front": not name_ok, "run": run,
            "size_field": run[3]}


def relay_body(pkg, export, data=None):
    """The body a native declaration compiles to: one `NativeParm` per parameter, then `EndOfScript`.

    `Children` head is the function payload front's fifth value; each child property's own payload
    starts `[0][0][Next]`, so the chain walks to the end. A parameter is a child whose
    `PropertyFlags & 0x80` (Parm) is set and `& 0x400` (ReturnParm) is not; the operand is the child's
    own **one-based export index** (`Object.VSize(vector A)` ships `29 62 04 0b 47`). The order is the
    chain's and matched the shipped body on 783 of the 785 payloads (`docs/COMPILE.md`). None when the
    chain does not read, which refuses rather than relaying a guessed index.
    """
    pay = data if data is not None else pkg.data[export["offset"]:export["offset"] + export["size"]]
    try:
        off, vals = 0, []
        for _ in range(6):
            v, off = read_index(pay, off)
            vals.append(v)
    except IndexError:
        return None
    ref = vals[4]
    parms, seen = [], set()
    while ref:
        if ref in seen or ref <= 0 or ref > len(pkg.exports):
            return None
        seen.add(ref)
        kid = pkg.exports[ref - 1]
        kpay = pkg.data[kid["offset"]:kid["offset"] + kid["size"]]
        try:
            _a, o1 = read_index(kpay, 0)
            _b, o2 = read_index(kpay, o1)
            nxt, o3 = read_index(kpay, o2)
            _dim, kflags = struct.unpack_from("<iI", kpay, o3)
        except (IndexError, struct.error):
            return None
        if kflags & 0x80 and not kflags & 0x400:
            parms.append(ref)
        ref = nxt
    return b"".join(bytes([0x29]) + write_index(r) for r in parms) + b"\x0b\x47"


def parsed(export, data, table):
    """A function's top-level token nodes and the bytes they cover, or None when the payload does not walk."""
    status, body, _start, _end, _name_end, _front = locate(export, data)
    if status != "ok":
        return None
    try:
        nodes = parse(body, table)
    except Refused:
        return None
    if sum(x["end"] - x["offset"] for x in nodes) != len(body):
        return None
    return nodes, body


def top_level(pkg, export, table):
    """A function's top-level token list and the bytes it was parsed from, or None when it does not disassemble."""
    return parsed(export, pkg.data, table)


def parse_prefix(data, table):
    """The top-level nodes of `data` that parse, and how many bytes they cover: `(nodes, covered)`.

    `parse` answers all-or-nothing, and its refusal offset is not a token boundary when the refusal is inside
    a nested operand -- re-parsing the prefix at that offset refuses again, so a caller looking for the last
    complete token before a refusal cannot use it. This walk keeps every top-level token that parses and stops
    at the first that does not, shrinking the cut until a prefix parses: what a payload with a record after its
    code needs, because the code's tokens are complete and the record's are not.
    """
    out, pos = [], 0

    def where(exc):
        head = str(exc).split(":", 1)[0]
        try:
            return int(head, 16)
        except ValueError:
            return None

    while pos < len(data):
        rest = data[pos:]
        try:
            return out + parse(rest, table), len(data)
        except Refused as exc:
            cut = where(exc)
        if cut is None or cut <= 0:
            return out, pos
        while cut > 0:
            try:
                nodes = parse(rest[:cut], table)
            except Refused as exc2:
                nxt = where(exc2)
                cut = cut - 1 if nxt is None or nxt >= cut else nxt
                continue
            out.extend(nodes)
            pos += cut
            break
        else:
            return out, pos
    return out, pos


def flatten(nodes):
    """Tokens in stream order, as (opcode, operands) -- the unit a match percentage is computed over."""
    out = []
    for n in nodes:
        out.append((n["opcode"], n["operands"]))
        out.extend(flatten(n["children"]))
    return out


def compare_tokens(a, b):
    """How two token streams differ: bytes, opcode sequence, or halfway.

    The three tiers this project grades with are `L2` (opcode sequence matches) and `L3` (bytes match), so a
    comparison has to report them separately -- an operand that changed is not an opcode that changed.
    """
    import difflib
    same_bytes = a == b
    same_opcodes = [op for op, _ in a] == [op for op, _ in b]
    ratio = difflib.SequenceMatcher(None, [op for op, _ in a], [op for op, _ in b]).ratio()
    return {"bytes": same_bytes, "opcodes": same_opcodes, "similarity": ratio, "tokens": (len(a), len(b))}


def script_of(pkg, export, table):
    """One function's token stream, or None when the payload does not disassemble."""
    got = parsed(export, pkg.data, table)
    return None if got is None else flatten(got[0])


def export_path(pkg, e):
    """A function export's name qualified by every outer above it, class first: `Class.Function`, `Class.State.Function`.

    The immediate outer of a function a *state* declares is the state, not the class, so a key built from it alone is
    two things at once. Inside one package, two classes that both have a `Dead` state write one `Dead.BeginState` slot
    and the second export overwrites the first; between two packages, a state name that means a different class in
    each (`Dead`, `Flying`, `NormalFire`) reads as one shared function. Walking to the outermost export separates
    them, and the state stays in the key because `Actor.Dying.BeginState` and `Actor.BeginState` are different bodies.
    """
    parts, cur, guard = [], e, 0
    while cur["outer"] > 0 and guard < 16:
        parts.append(pkg.name(cur["name"]))
        cur = pkg.exports[cur["outer"] - 1]
        guard += 1
    parts.append(pkg.name(cur["name"]))
    return ".".join(reversed(parts))


def function_index(path):
    """Every `Function` export a package owns, keyed by `export_path` -- the comparator's unit of comparison."""
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    from ue2pkg import Package                                # noqa: PLC0415 - only for a real package

    pkg = Package(path)
    pkg.read_names()
    pkg.read_imports()
    pkg.read_exports()
    out = {}
    for e in pkg.exports:
        if pkg.class_name_of(e) != "Function" or e["outer"] <= 0:
            continue
        out[export_path(pkg, e)] = e
    return pkg, out


def pairs_report(path):
    """What two packages declare in common, over every pair in a directory -- the comparator's cross-package face.

    `--compare` answers this for one pair; a rebuild is graded package by package, so the question that matters is
    whether the unit of comparison survives being read across packages at all. It does not, and the point of the
    census is to show how much the old key invented: the qualified path finds the classes two packages genuinely
    declare twice, while the immediate-outer key also counts every state whose *name* recurs, in a different class,
    in the other package. Both are counted here in one walk so the two answers are comparable.
    """
    files = [os.path.join(path, f) for f in sorted(os.listdir(path)) if f.lower().endswith(".u")] \
        if os.path.isdir(path) else [path]
    qual, naive = {}, {}
    for one in files:
        pkg, funcs = function_index(one)
        qual[os.path.basename(one)] = set(funcs)
        naive[os.path.basename(one)] = {"%s.%s" % (pkg.name(pkg.exports[e["outer"] - 1]["name"]),
                                                  pkg.name(e["name"]))
                                        for e in pkg.exports
                                        if pkg.class_name_of(e) == "Function" and e["outer"] > 0}
    names = sorted(qual)
    pairs = q_shared = n_shared = q_pairs = n_pairs = 0
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            pairs += 1
            qs, ns = qual[a] & qual[b], naive[a] & naive[b]
            q_shared += len(qs)
            n_shared += len(ns)
            q_pairs += 1 if qs else 0
            n_pairs += 1 if ns else 0
            if qs or ns:
                print("%-24s %-24s qualified %3d  naive %3d  %s"
                      % (a, b, len(qs), len(ns), ", ".join(sorted(qs)) or "-"))
    print("%d pair(s) of %d: the qualified path shares %d function(s) in %d pair(s); the immediate outer shares %d "
          "in %d" % (pairs, len(names), q_shared, q_pairs, n_shared, n_pairs))
    return 0


def compare_report(path_a, path_b, table, out=None):
    """Compare two packages function by function: is a rebuild the same bytes, the same opcodes, or neither?

    This is the comparator half of PLAN 3.8. It needs no compiler -- it compares two packages -- so it can be built and
    validated now, and pointed at a recompiled package the day one exists. Comparing a package with itself is the
    integration test that it is wired correctly.
    """
    pkg_a, funcs_a = function_index(path_a)
    pkg_b, funcs_b = function_index(path_b)
    shared = sorted(set(funcs_a) & set(funcs_b))
    rows = []
    only_a = sorted(set(funcs_a) - set(funcs_b))
    only_b = sorted(set(funcs_b) - set(funcs_a))
    skipped = 0
    for key in shared:
        ga = parsed(funcs_a[key], pkg_a.data, table)
        gb = parsed(funcs_b[key], pkg_b.data, table)
        if ga is None or gb is None:
            skipped += 1
            continue
        ta, tb = flatten(ga[0]), flatten(gb[0])
        c = compare_tokens(ta, tb)
        cc = compare_casts(ga[0], gb[0])
        owner, _dot, name = key.rpartition(".")
        rows.append((owner, name, c["tokens"][0], c["bytes"], c["opcodes"], round(c["similarity"], 4),
                     cc["casts"][0], cc["slots"], cc["exprs"], cc["first"]))
    byte_identical = sum(1 for r in rows if r[3])
    opcode_identical = sum(1 for r in rows if r[4])
    mean = sum(r[5] for r in rows) / len(rows) if rows else 0.0
    casted = sum(1 for r in rows if r[6])
    cast_slots = sum(1 for r in rows if r[6] and r[7])
    cast_exprs = sum(1 for r in rows if r[6] and r[8])
    print("%s vs %s" % (os.path.basename(path_a), os.path.basename(path_b)))
    print("  %d functions in both, %d only in the first, %d only in the second, %d not disassembled"
          % (len(shared), len(only_a), len(only_b), skipped))
    if not shared:
        print("  nothing is declared under the same class path in both packages -- the index holds declarations, so a "
              "function one package inherits from another is not comparable here")
    print("  byte-identical (L3): %d; opcode-identical (L2): %d; mean opcode similarity: %.2f%%"
          % (byte_identical, opcode_identical, 100.0 * mean))
    print("  casts: %d function(s) hold one in the first package; %d agree on every slot, %d on every nested "
          "expression" % (casted, cast_slots, cast_exprs))
    diff = sorted([r for r in rows if not r[4]], key=lambda r: r[5])
    for r in diff[:5]:
        print("  differs: %s.%s  %d vs %d tokens, %.0f%% of the opcode sequence"
              % (r[0], r[1], r[2], r[2], 100.0 * r[5]))
    for r in [r for r in rows if r[6] and not (r[7] and r[8])][:5]:
        print("  cast differs: %s.%s  %s" % (r[0], r[1], r[9]))
    if out:
        os.makedirs(out, exist_ok=True)
        with open(os.path.join(out, "script_match.csv"), "w", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["class", "function", "tokens", "bytes_identical", "opcodes_identical", "similarity",
                        "casts", "cast_slots_identical", "cast_exprs_identical", "first_cast_diff"])
            for row in rows:
                w.writerow(row)
        print("wrote %s/script_match.csv (%d rows)" % (out, len(rows)))
    return 0


DOC_MARK = ("<!-- generated:matching-baseline -->", "<!-- /generated:matching-baseline -->")
# The call census has its own block and its own artifact. `inventory/script_call_census.csv` is the numbers the
# page quotes, so `--calls-doc --check-doc` re-renders the block from the committed artifact with no dump -- the
# walk itself needs one, and `make ci` deliberately has none.
CALLS_DOC_MARK = ("<!-- generated:calls-census -->", "<!-- /generated:calls-census -->")
CALLS_CENSUS = os.path.join(ROOT, "inventory", "script_call_census.csv")
CALLS_SHUFFLE = os.path.join(ROOT, "inventory", "script_call_shuffle.csv")
BASELINE_CSV = os.path.join(ROOT, "inventory", "matching_baseline.csv")
COLUMNS = ("package", "functions", "scripted", "scriptless", "refused", "operator", "unaligned", "other",
           "l3", "l2", "control_l3", "control_l2", "control_site")
# `EFunctionFlags` bits an operator declaration carries: it is serialised with its `PreOperator`, `Operator` and
# `PostOperator` names in front of the header, which is why the header model cannot place its payload.
OPERATOR_FLAGS = 0x1000 | 0x2000


class _Bytes:
    """A package whose bytes are a mutation of the original's; the control run below reads only `.data`."""

    def __init__(self, data):
        self.data = data


def operator_decl(pkg, export):
    """An operator declaration, read from its own tail: `Operator|PreOperator` in the `FunctionFlags` dword.

    The test is applied only to a payload the header refused. A payload that walks is a script whatever its flags
    say, so this explains a negative instead of reclassifying a positive.
    """
    pay = pkg.data[export["offset"]:export["offset"] + export["size"]]
    if len(pay) < 4:
        return False
    return (struct.unpack_from("<I", pay, len(pay) - 4)[0] & OPERATOR_FLAGS) == OPERATOR_FLAGS


def grade(pkg, export, table):
    """One function's script, in the categories the scoreboard counts: scripted, refused, or why there is none."""
    status, body, _start, _end, _name_end, _front = locate(export, pkg.data)
    if status != "ok":
        return "operator" if status == "unaligned" and operator_decl(pkg, export) else status
    try:
        nodes = parse(body, table)
    except Refused:
        return "refused"
    if sum(x["end"] - x["offset"] for x in nodes) != len(body):
        return "refused"
    return "scripted"


def operand_sites(nodes):
    """Byte positions of a script that no token starts at -- an operand byte, so flipping it keeps the opcodes.

    A node's span covers its children, so the naive `offset + 1` lands on a nested opcode for any token that
    carries an expression (`Return` is followed by its operand's own token). Collect every token start first and
    keep only the positions in between.
    """
    starts, spans = set(), []

    def walk(ns):
        for n in ns:
            starts.add(n["offset"])
            spans.append((n["offset"], n["end"]))
            walk(n["children"])

    walk(nodes)
    return sorted({p for a, b in spans for p in range(a + 1, b) if p not in starts})


def mutation_control(pkg, funcs, table, per_function=4):
    """Flip one bit in one operand of one function's script: L3 must lose that function and L2 must not move.

    The control is what turns the scoreboard's two columns into two claims on *this* package's bytes instead of
    one tautology. A package where no candidate site survives is reported as a blank, not as a pass.
    """
    for key in sorted(funcs):
        got = parsed(funcs[key], pkg.data, table)
        if got is None:
            continue
        nodes, _body = got
        base = funcs[key]["offset"] + locate(funcs[key], pkg.data)[2]
        sites = operand_sites(nodes)
        for pos in sites[:per_function]:
            mut = bytearray(pkg.data)
            mut[base + pos] ^= 0x01
            after = script_of(_Bytes(bytes(mut)), funcs[key], table)
            if after is None:
                continue
            c = compare_tokens(flatten(nodes), after)
            if c["opcodes"] and not c["bytes"]:
                return "%s+%d" % (key, pos)
    return ""


CAST_OPCODE = 0x39
CAST_CSV = os.path.join(ROOT, "inventory", "cast_compare.csv")
CAST_COLUMNS = ("package", "function", "offset", "slot", "to_slot", "tokens", "l3", "l2", "moved",
                "expr_l3", "expr_l2", "expr_offset", "payloads_with_cast", "walked", "seen")


def cast_sites(nodes):
    """Every `PrimitiveCast` in a token tree, in stream order: `(offset, slot, expression offset, tokens)`.

    `0x39`'s row in the opcode table is `bytes:1,expr`: the conversion's slot is a byte *operand* and the value it
    converts is a child. That is the asymmetry a rebuild has to be graded on -- a wrong conversion moves an operand
    (L3 only), a wrong expression moves opcodes (L2 as well) -- and it is also why `execPrimitiveCast` reads its
    index out of the bytecode stream rather than from a table of its own (`docs/NATIVE_VM.md`).
    """
    out = []
    for n in nodes:
        if n["opcode"] == CAST_OPCODE and n["operands"]:
            child = n["children"][0]["offset"] if n["children"] else -1
            out.append((n["offset"], n["operands"][0], child, flatten(n["children"])))
        out.extend(cast_sites(n["children"]))
    return out


def compare_casts(a, b):
    """How two functions' conversions differ: the slot sequence, the nested expressions, and where they first part."""
    ca, cb = cast_sites(a), cast_sites(b)
    first = ""
    for i, (x, y) in enumerate(zip(ca, cb)):
        if x[1] != y[1]:
            first = "site %d slot %d->%d" % (i, x[1], y[1])
            break
        if x[3] != y[3]:
            first = "site %d expression" % i
            break
    if not first and len(ca) != len(cb):
        first = "count %d->%d" % (len(ca), len(cb))
    return {"casts": (len(ca), len(cb)),
            "slots": [x[1] for x in ca] == [y[1] for y in cb],
            "exprs": [x[3] for x in ca] == [y[3] for y in cb],
            "first": first}


def flat_index(nodes, offsets):
    """The `flatten()` position of every node whose offset is in `offsets` (`flatten` rebuilds tuples, not nodes)."""
    out, count = {}, [0]

    def walk(ns):
        for n in ns:
            if n["offset"] in offsets:
                out[n["offset"]] = count[0]
            count[0] += 1
            walk(n["children"])

    walk(nodes)
    return out


def _other_slot(slot, installed):
    """A filled slot to move a conversion to: the low bit flipped, else the next candidate an installer fills."""
    for step in (0x01, 0x02, 0x03):
        if (slot ^ step) in installed:
            return slot ^ step
    return None


def cast_control(pkg, funcs, table, installed, expr_bytes=(0x01, 0x00, 0x0B, 0x0F)):
    """Move one conversion's slot, then the expression it converts, and grade each on this package's own bytes.

    The slot is an operand: a rebuild that picks the wrong conversion must cost L3 and leave the opcode sequence
    alone, and the token that moved must be the cast's own -- a mutation that shifted a length instead would move
    the tokens behind it too, which is why the diff is required to be exactly one index. The expression is
    structure: changing its first byte must cost L2 as well, or stop the walk, which is the other honest answer.
    """
    for key in sorted(funcs):
        got = parsed(funcs[key], pkg.data, table)
        if got is None:
            continue
        nodes, _body = got
        sites = cast_sites(nodes)
        if not sites:
            continue
        base = funcs[key]["offset"] + locate(funcs[key], pkg.data)[2]
        flat = flatten(nodes)
        index = flat_index(nodes, {o for o, _s, _c, _e in sites})
        for off, slot, child, _expr in sites:
            to = _other_slot(slot, installed)
            if to is None:
                continue
            mut = bytearray(pkg.data)
            mut[base + off + 1] = to                      # the slot byte, one past the opcode
            after = parsed(funcs[key], bytes(mut), table)
            if after is None:
                continue
            flat2 = flatten(after[0])
            c = compare_tokens(flat, flat2)
            moved = [i for i, (x, y) in enumerate(zip(flat, flat2)) if x != y]
            if not c["opcodes"] or c["bytes"] or len(flat) != len(flat2):
                continue
            if len(moved) != 1 or moved[0] != index[off] or flat[moved[0]][0] != CAST_OPCODE:
                continue
            e_l3 = e_l2 = ""
            for cand in expr_bytes:
                if child < 0 or cand == pkg.data[base + child]:
                    continue
                mut2 = bytearray(pkg.data)
                mut2[base + child] = cand
                after2 = parsed(funcs[key], bytes(mut2), table)
                if after2 is None:
                    continue
                c2 = compare_tokens(flat, flatten(after2[0]))
                e_l3, e_l2 = int(c2["bytes"]), int(c2["opcodes"])
                break
            else:
                e_l3 = e_l2 = "refused"
            return (key, off, slot, to, len(flat), int(c["bytes"]), int(c["opcodes"]),
                    len(moved), e_l3, e_l2, child)
    return None


OPCODE_CSV = os.path.join(ROOT, "inventory", "opcode_compare.csv")
OPCODE_COLUMNS = ("package", "function", "offset", "from", "to", "tokens", "l3", "l2", "similarity", "moved",
                  "refused")


def opcode_partners(table):
    """Opcode pairs the table gives the same operand shape: `{op: partner}` -- the swap a rebuild could make.

    Two rows with one `pattern` differ only in what they do, so swapping one for the other keeps the stream's length
    and every following token's offset. That is the mutation that can test **L2**: the scoreboard's other control
    flips an operand bit, which the opcode sequence cannot see by construction, so L2 has never had a mutation that
    could fail it.

    This is the rule the package control shipped with -- map rows with a non-empty pattern -- and it **stays** as
    shipped so its artifact is comparable across runs. It is also **not** the population a rebuild is graded against:
    `opcode_shapes(table, wide=True)` and `--opcode-pairs` are, and they measure what this narrow rule cannot reach.
    """
    out = {}
    for ops in opcode_shapes(table).values():
        for i, op in enumerate(ops):
            if len(ops) > 1:
                out[op] = ops[(i + 1) % len(ops)]
    return out


def opcode_sites(nodes):
    """Every token's own byte offset and opcode, in stream order (the node's span already covers its children)."""
    out = []

    def walk(ns):
        for n in ns:
            out.append((n["offset"], n["opcode"]))
            walk(n["children"])

    walk(nodes)
    return out


def opcode_control(pkg, funcs, table, partners):
    """Swap one token's opcode for one the table gives the same operand shape, and grade the result.

    L2 must lose the function and L3 must lose it too, the token count must not move, and the similarity ratio must be
    exactly `(n-1)/n` -- one token of n, which is what makes the ratio a measurement rather than a number. A swap the
    walker refuses is not a pass: it is the honest "this stream does not fit the new opcode" answer, counted apart and
    only reported when no site in the package survives.
    """
    fallback = None
    for key in sorted(funcs):
        got = parsed(funcs[key], pkg.data, table)
        if got is None:
            continue
        nodes, _body = got
        flat = flatten(nodes)
        base = funcs[key]["offset"] + locate(funcs[key], pkg.data)[2]
        for off, op in opcode_sites(nodes):
            to = partners.get(op)
            if to is None or to == op:
                continue
            mut = bytearray(pkg.data)
            mut[base + off] = to
            after = script_of(_Bytes(bytes(mut)), funcs[key], table)
            if after is None:
                if fallback is None:
                    fallback = (key, off, "%#04x" % op, "%#04x" % to, len(flat), "", "", "", "", "refused")
                continue
            c = compare_tokens(flat, after)
            moved = sum(1 for x, y in zip(flat, after) if x != y)
            if c["bytes"] or c["opcodes"] or moved != 1 or len(flat) != len(after):
                continue
            return (key, off, "%#04x" % op, "%#04x" % to, len(flat), int(c["bytes"]), int(c["opcodes"]),
                    round(c["similarity"], 6), moved, "")
    return fallback


def opcode_control_report(path, table, out=None):
    """The comparator's L2 column, measured on the shipped packages: an opcode swap must cost L2 and L3, one token.

    The operand control that already exists says L3 is sensitive and L2 is not -- but a column with no mutation that
    can fail it is a label, not a claim. This is the other mutation: same operand shape, different opcode, so the tree
    parses to the same number of tokens and only one of them moved.
    """
    files = ([os.path.join(path, f) for f in sorted(os.listdir(path)) if f.lower().endswith(".u")]
             if os.path.isdir(path) else [path])
    partners = opcode_partners(table)
    rows = []
    for one in files:
        name = os.path.basename(one)
        pkg, funcs = function_index(one)
        got = opcode_control(pkg, funcs, table, partners)
        if got is None:
            print("  %-22s no site: no function holds an opcode with a same-shape partner" % name)
            continue
        row = (name,) + (got[0],) + got[1:]
        rows.append(row)
        print("  %-22s %s+%d %s -> %s: %s token(s), L3 %s, L2 %s, similarity %s, %s"
              % (name, got[0], got[1], got[2], got[3], got[4], got[5], got[6], got[7], got[9] or "moved 1"))
    refused = sum(1 for r in rows if r[10] == "refused")
    print("%d package(s) controlled, %d of them by a refused swap; %d package(s) with no site"
          % (len(rows) - refused, refused, len(files) - len(rows)))
    if out:
        os.makedirs(out, exist_ok=True)
        dest = os.path.join(out, "opcode_compare.csv")
        with open(dest, "w", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(OPCODE_COLUMNS)
            for r in rows:
                w.writerow(r)
            w.writerow(("census", "", "", "", "", "", "", "", "", "%d/%d" % (len(rows) - refused, len(files)), ""))
        print("wrote %s (%d package row(s) + census)" % (dest, len(rows)))
    return 0


def opcode_check(path=OPCODE_CSV):
    """`inventory/opcode_compare.csv` against its own claims -- no dump, writes nothing.

    Every controlled package must read L3 0, L2 0 and exactly one token moved, and its similarity must be
    `(n-1)/n` to six places: that is the assertion that the ratio counts the one token the swap moved and nothing
    else. A refused row must be the whole row's answer (it carries no numbers), and the census must agree with the
    rows beside it.
    """
    fails = []
    if not os.path.exists(path):
        print("FAIL opcode-compare: %s does not exist" % path)
        return 1
    with open(path, newline="") as fh:
        head = next(csv.reader(fh))
        fh.seek(0)
        rows = list(csv.DictReader(fh))
    if tuple(head) != OPCODE_COLUMNS:
        fails.append("%s: header %s" % (path, head))
    packages = [r for r in rows if r["package"] != "census"]
    census = [r for r in rows if r["package"] == "census"]
    if len(census) != 1:
        fails.append("%s: %d census row(s), wanted 1" % (path, len(census)))
    if not packages:
        fails.append("%s: no package row" % path)
    for r in packages:
        where = "%s %s" % (r["package"], r["function"])
        if r["refused"]:
            if any(r[c] for c in ("tokens", "l3", "l2", "similarity", "moved")):
                fails.append("%s: a refused swap carries numbers" % where)
            continue
        if (r["l3"], r["l2"], r["moved"]) != ("0", "0", "1"):
            fails.append("%s: swap graded L3 %s, L2 %s, %s token(s) moved" % (where, r["l3"], r["l2"], r["moved"]))
        if r["from"] == r["to"]:
            fails.append("%s: the opcode did not move" % where)
        n = int(r["tokens"])
        if n < 2:
            fails.append("%s: %d token(s)" % (where, n))
        elif abs(float(r["similarity"]) - (n - 1) / n) > 1e-6:
            fails.append("%s: similarity %s is not (%d-1)/%d" % (where, r["similarity"], n, n))
    if census:
        controlled = len([r for r in packages if not r["refused"]])
        want = census[0]["moved"] or ""
        if want and not want.startswith("%d/" % controlled):
            fails.append("%s: census says %s, the rows say %d" % (path, want, controlled))
    for f in fails:
        print("FAIL opcode-compare: %s" % f)
    if not fails:
        print("ok   opcode-compare: %d package row(s), %d controlled, similarity is (n-1)/n on every one"
              % (len(packages), len([r for r in packages if not r["refused"]]))
              + _same_function_as_operand_control(packages))
    return 1 if fails else 0


def _same_function_as_operand_control(packages):
    """How many opcode swaps landed on the function the *operand* control flipped a bit in, read from its artifact.

    Reported, not asserted: both controls take the first function with a candidate site, so agreement is a property
    of this build and not of the method -- and when they agree the pair is one body graded two ways, which is the
    cheapest 2x2 the scoreboard has.
    """
    if not os.path.exists(BASELINE_CSV):
        return ""
    sites = {r["package"]: r["control_site"].rsplit("+", 1)[0] for r in csv.DictReader(open(BASELINE_CSV))}
    same = [r for r in packages if not r["refused"] and sites.get(r["package"], "\0") == r["function"]]
    return "; %d of %d land on the operand control's own function" % (len(same), len(packages))


# ==== PLAN 3.8's L2 reach: every shape the walker can read, pair by pair (inventory/opcode_pairs.csv) ====
OPCODE_PAIRS_CSV = os.path.join(ROOT, "inventory", "opcode_pairs.csv")
PAIR_COLUMNS = ("from", "to", "name_from", "name_to", "pattern", "tokens", "verdict", "package", "function",
                "offset", "function_tokens", "l3", "l2", "similarity")
PAIRS_MARK = ("<!-- generated:opcode-pairs -->", "<!-- /generated:opcode-pairs -->")
PAIR_VERDICTS = ("graded", "refused", "extends", "unused", "unpaired", "census")


def opcode_shapes(table, wide=False):
    """`{shape: [opcodes]}` -- the swaps the table permits, grouped by the operand shape the walker reads.

    **The empty pattern is a shape.** `EndFunctionParms` (`0x16`), `Nothing` (`0x0b`), `EndOfScript` (`0x47`),
    `True`/`False`/`IntZero`/`NoObject`/`BoolVariable` take no operand at all, and those 13 rows carry 128,171 of the
    corpus's 484,332 opcode tokens -- the largest single shape class in the build. `--opcode-control`'s rule tests
    `row.get("pattern")` for truthiness and `source == "map"`, so it cannot see them, nor the 151 `record`/`record-high`
    rows (`0x70..0xff` and the `HighNative` band, pattern `parms`) -- 49,100 more tokens. A `bad-token` row is not an
    opcode the walker reads, so neither rule groups one.
    """
    groups = collections.defaultdict(list)
    for op, row in sorted(table.rows.items()):
        pat = row.get("pattern") or ""
        if pat == "bad-token":
            continue
        if not wide and (row.get("source") != "map" or not pat):
            continue
        groups[pat].append(op)
    return groups


def _grade_pair(pkg, funcs, table, frm, to, cands, limit):
    """Swap `frm` for `to` at the cheapest site in this package: `(verdict, site)`; the site is empty unless graded.

    A swap either grades (the walk keeps its token count and exactly one token differs), is **refused** (the stream no
    longer fits the new opcode) or **extends** (the walk is a different length, e.g. `0x16` `EndFunctionParms` no
    longer terminates its parameter list). The last two are answers about the opcode, not about the tool: an opcode
    that terminates a variable-length walk cannot be swapped for a non-terminator at all.
    """
    why = collections.Counter()
    name = os.path.basename(pkg.path)
    for _n, key in cands[:limit]:
        got = parsed(funcs[key], pkg.data, table)
        if got is None:
            continue
        nodes, _body = got
        flat = flatten(nodes)
        base = funcs[key]["offset"] + locate(funcs[key], pkg.data)[2]
        for off, op in opcode_sites(nodes):
            if op != frm:
                continue
            mut = bytearray(pkg.data)
            mut[base + off] = to
            after = script_of(_Bytes(bytes(mut)), funcs[key], table)
            if after is None:
                why["refused"] += 1
                continue
            if len(after) != len(flat):
                why["extends"] += 1
                continue
            moved = sum(1 for x, y in zip(flat, after) if x != y)
            if moved != 1:
                why["moves %d" % moved] += 1
                continue
            c = compare_tokens(flat, after)
            return "graded", {"package": name, "function": key, "offset": off, "tokens": len(flat),
                              "l3": int(c["bytes"]), "l2": int(c["opcodes"]),
                              "similarity": "%.6f" % c["similarity"]}
    return (why.most_common(1)[0][0] if why else "refused"), None


def opcode_pairs_rows(path, table, limit=40):
    """One row per opcode the table permits a swap for, plus the opcodes it leaves without a partner.

    The census reads every payload once, then grades each pair on the cheapest function that carries it, cheapest
    first -- so the row is the *first* site that works, not the only one, and `tokens` is the whole corpus's count for
    that opcode. Every used opcode appears exactly once as `from`, so the rows' `tokens` sum to the corpus total (the
    check compares that against `inventory/opcode_usage.csv`'s own count).
    """
    files = ([os.path.join(path, f) for f in sorted(os.listdir(path)) if f.lower().endswith(".u")]
             if os.path.isdir(path) else [path])
    tokens = collections.Counter()
    where = collections.defaultdict(list)
    for one in files:
        pkg, funcs = function_index(one)
        for key in sorted(funcs):
            got = parsed(funcs[key], pkg.data, table)
            if got is None:
                continue
            nodes, _body = got
            sites = opcode_sites(nodes)
            n = len(sites)
            for _off, op in sites:
                tokens[op] += 1
            for op in sorted({o for _o, o in sites}):
                where[op].append((n, one, key))
    for op in where:
        where[op].sort()

    partner = {}
    for ops in opcode_shapes(table, wide=True).values():
        for i, op in enumerate(ops):
            if len(ops) > 1:
                partner[op] = ops[(i + 1) % len(ops)]

    rows, pending, failed = {}, {}, {}
    for op in sorted(table.rows):
        row = table.rows[op]
        pat = row.get("pattern") or ""
        if pat == "bad-token":
            continue
        to = partner.get(op)
        if to is None:
            rows[op] = ("%#04x" % op, "", row["name"], "", pat, tokens.get(op, 0), "unpaired", "", "", "", "", "",
                        "", "")
        elif not where.get(op):
            rows[op] = ("%#04x" % op, "%#04x" % to, row["name"], table.rows[to]["name"], pat, 0, "unused", "", "",
                        "", "", "", "", "")
        else:
            pending[op] = where[op]
    for one in files:
        here = [op for op, cs in pending.items() if any(c[1] == one for c in cs)]
        if not here:
            continue
        pkg, funcs = function_index(one)
        for op in here:
            cands = [(n, key) for n, p, key in pending[op] if p == one][:limit]
            verdict, site = _grade_pair(pkg, funcs, table, op, partner[op], cands, limit)
            if site is None:
                failed[op] = verdict
                continue
            rows[op] = ("%#04x" % op, "%#04x" % partner[op], table.rows[op]["name"],
                        table.rows[partner[op]]["name"], table.rows[op].get("pattern") or "", tokens.get(op, 0),
                        "graded", site["package"], site["function"], site["offset"], site["tokens"], site["l3"],
                        site["l2"], site["similarity"])
            del pending[op]
    for op in pending:
        to = partner[op]
        rows[op] = ("%#04x" % op, "%#04x" % to, table.rows[op]["name"], table.rows[to]["name"],
                    table.rows[op].get("pattern") or "", tokens.get(op, 0), failed.get(op, "refused"), "", "", "",
                    "", "", "", "")
    return [rows[op] for op in sorted(rows)]


def pair_census(rows):
    """The one census row: the pair counts in `l3`/`l2`, the token population in `tokens`/`function_tokens`."""
    total = sum(int(r[5]) for r in rows)
    reach = sum(int(r[5]) for r in rows if r[6] == "graded")
    graded = sum(1 for r in rows if r[6] == "graded")
    return ("census", "", "", "", "", total, "census", "", "", "", reach, graded, len(rows) - graded,
            "%.6f" % (reach / total if total else 0.0))


def opcode_pairs_report(path, table, out=None, write_doc=None, check_doc=None):
    """How much of the build the L2 control can reach, pair by pair, and what each swap does to the walk.

    `--opcode-control` answers "does L2 lose a function when one opcode becomes another" on the packages it reaches;
    this asks the reach question -- which swaps the table permits at all, which of them the corpus exercises, and
    which opcodes have no same-shape partner in this build -- because a rebuilt body is graded against *these*, and a
    column's coverage is a claim of its own.
    """
    rows = opcode_pairs_rows(path, table)
    census = pair_census(rows)
    for r in rows:
        if r[6] == "graded":
            print("  %s %-22s -> %s %-22s %6s tok  %s+%s %s token(s), L3 %s, L2 %s, similarity %s"
                  % (r[0], r[2], r[1], r[3], r[5], r[7], r[9], r[10], r[11], r[12], r[13]))
        else:
            print("  %s %-22s -> %-6s %-22s %6s tok  %s" % (r[0], r[2], r[1], r[3], r[5], r[6]))
    graded = [r for r in rows if r[6] == "graded"]
    print("%d opcode(s) censused: %d graded, %d without a site, %d never written, %d without a partner; "
          "%s of %s token(s) under a graded swap (%.2f%%)"
          % (len(rows), len(graded), sum(1 for r in rows if r[6] in ("refused", "extends")),
             sum(1 for r in rows if r[6] == "unused"), sum(1 for r in rows if r[6] == "unpaired"),
             census[10], census[5], 100.0 * int(census[10]) / int(census[5])))
    if out:
        os.makedirs(out, exist_ok=True)
        dest = os.path.join(out, "opcode_pairs.csv")
        with open(dest, "w", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(PAIR_COLUMNS)
            for r in rows + [census]:
                w.writerow(r)
        print("wrote %s (%d row(s) + census)" % (dest, len(rows)))
    if write_doc or check_doc:
        return pairs_emit_doc(rows, census, write_doc, check_doc)
    return 0


def pairs_doc_block(rows, census, narrow):
    """The page's reach table, from the artifact's own rows (strings, as `csv` reads them).

    `narrow` is the opcode set the *package* control's rule pairs (`opcode_partners`), so the page can say what the
    rule it shipped with could reach -- from the same rows, not from a second measurement of the dump.
    """
    rows = [r for r in rows if r[6] != "census"]
    shapes = collections.OrderedDict()
    for r in rows:
        s = shapes.setdefault(r[4], {"ops": 0, "paired": 0, "graded": 0, "tokens": 0, "reach": 0})
        s["ops"] += 1
        s["tokens"] += int(r[5])
        s["paired"] += 0 if r[6] == "unpaired" else 1
        s["graded"] += 1 if r[6] == "graded" else 0
        s["reach"] += int(r[5]) if r[6] == "graded" else 0
    stuck = [r for r in rows if r[6] != "graded"]
    lines = ["",
             "**The L2 control reaches %s of the build's %s opcode tokens (%s%%): %s of its %s row(s) grade, and %s "
             "do not.**"
             % (census[10], census[5], "%.2f" % (100.0 * int(census[10]) / int(census[5])), census[11],
                int(census[11]) + int(census[12]), census[12]),
             "**%d of these rows are outside the rule `--opcode-control` shipped with** -- that rule pairs a `map` row "
             "with a non-empty pattern, so the operand-free opcodes (`0x16` `EndFunctionParms` alone is 68,548 tokens) "
             "and the `record` natives above `0x6f` were invisible to it, and it reached only %s of the %s tokens "
             "(%s%%). The shape is the same measurement in both cases; only the rule's reach differed."
             % (sum(1 for r in rows if r[0] not in narrow),
                sum(int(r[5]) for r in rows if r[6] == "graded" and r[0] in narrow), census[5],
                "%.2f" % (100.0 * sum(int(r[5]) for r in rows if r[6] == "graded" and r[0] in narrow)
                          / int(census[5]))),
             "",
             "| operand shape | opcodes | with a partner | graded | tokens | under a graded swap |",
             "|---|---:|---:|---:|---:|---:|"]
    for shape, s in sorted(shapes.items(), key=lambda kv: (-kv[1]["tokens"], kv[0])):
        lines.append("| %s | %d | %d | %d | %d | %d |"
                     % ("(operand-free)" if shape == "" else "`%s`" % shape, s["ops"], s["paired"], s["graded"],
                        s["tokens"], s["reach"]))
    lines.append("| **total** | **%d** | **%d** | **%d** | **%s** | **%s** |"
                 % (len(rows), sum(1 for r in rows if r[6] != "unpaired"), int(census[11]), census[5], census[10]))
    named = ["`%s %s` (%s)" % (r[0], r[2], r[6]) for r in stuck if r[5] != "0"]
    silent = sum(1 for r in stuck if r[5] == "0")
    if named:
        lines += ["", "The rows that keep no grade, in the order of their population: %s -- and %d more the corpus "
                      "never writes, so they can be neither graded nor missed." % (", ".join(named), silent)]
    elif silent:
        lines += ["", "Every row the corpus uses grades; the other %d are opcodes it never writes." % silent]
    return "\n".join(lines)


def pairs_emit_doc(rows, census, write_doc=None, check_doc=None):
    path = write_doc or check_doc
    block = pairs_doc_block(rows, census, {"%#04x" % op for op in opcode_partners(Table())})
    with open(path, encoding="utf-8") as fh:
        current = fh.read()
    begin, end = PAIRS_MARK
    i, j = current.find(begin), current.find(end)
    if i < 0 or j <= i:
        sys.exit("document has no %s ... %s block" % PAIRS_MARK)
    fresh = current[: i + len(begin)] + block + "\n" + current[j:]
    if check_doc:
        if fresh != current:
            print("FAIL %s: the generated opcode-pairs block is stale" % path)
            return 1
        print("ok   opcode-pairs: %s matches its rows" % path)
    else:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(fresh)
        print("ok   opcode-pairs: wrote %s" % path)
    return 0


def read_pairs(path=OPCODE_PAIRS_CSV):
    if not os.path.exists(path):
        sys.exit("opcode-pairs: %s does not exist" % path)
    rows = [tuple(r[c] for c in PAIR_COLUMNS) for r in csv.DictReader(open(path))]
    if not rows:
        sys.exit("opcode-pairs: %s holds no rows" % path)
    return rows


def opcode_pairs_check(path=OPCODE_PAIRS_CSV, usage=os.path.join(ROOT, "inventory", "opcode_usage.csv")):
    """`inventory/opcode_pairs.csv` against its own claims and against the usage census -- no dump, writes nothing.

    Three claims, each against a different source: every graded row is one token of n (L3 0, L2 0, similarity
    `(n-1)/n`); every `from`/`to` pair sits in one operand-shape group per the committed table, so a row cannot claim a
    swap the walker could not read; and the rows' `tokens` sum to the total `inventory/opcode_usage.csv` counts over
    the same walk, which is the independent claim that this census saw the whole corpus and not a subset of it.
    """
    fails = []
    if not os.path.exists(path):
        print("FAIL opcode-pairs: %s does not exist" % path)
        return 1
    with open(path, newline="") as fh:
        head = next(csv.reader(fh))
        fh.seek(0)
        rows = list(csv.DictReader(fh))
    if tuple(head) != PAIR_COLUMNS:
        fails.append("%s: header %s" % (path, head))
    census = [r for r in rows if r["from"] == "census"]
    body = [r for r in rows if r["from"] != "census"]
    if len(census) != 1:
        fails.append("%s: %d census row(s), wanted 1" % (path, len(census)))
    shapes = {}
    for ops in opcode_shapes(Table(), wide=True).values():
        for op in ops:
            shapes["%#04x" % op] = tuple("%#04x" % o for o in ops)
    seen = collections.Counter(r["from"] for r in body)
    for r in body:
        where = "%s -> %s" % (r["from"], r["to"] or "-")
        if r["verdict"] not in PAIR_VERDICTS:
            fails.append("%s: verdict %r" % (where, r["verdict"]))
        if seen[r["from"]] != 1:
            fails.append("%s: %d row(s) for one opcode" % (where, seen[r["from"]]))
        if r["verdict"] == "graded":
            if (r["l3"], r["l2"]) != ("0", "0"):
                fails.append("%s: graded L3 %s, L2 %s" % (where, r["l3"], r["l2"]))
            n = int(r["function_tokens"])
            if n < 2 or abs(float(r["similarity"]) - (n - 1) / n) > 1e-6:
                fails.append("%s: similarity %s is not (%d-1)/%d" % (where, r["similarity"], n, n))
            if r["from"] == r["to"]:
                fails.append("%s: the opcode did not move" % where)
            if r["to"] not in shapes.get(r["from"], ()):
                fails.append("%s: the table does not put these two in one shape" % where)
        elif any(r[c] for c in ("package", "function", "offset", "l3", "l2", "similarity")):
            fails.append("%s: a %s row carries a site or a grade" % (where, r["verdict"]))
    if census:
        c = census[0]
        total = sum(int(r["tokens"]) for r in body)
        reach = sum(int(r["tokens"]) for r in body if r["verdict"] == "graded")
        graded = sum(1 for r in body if r["verdict"] == "graded")
        if int(c["tokens"]) != total:
            fails.append("%s: census says %s token(s), the rows say %d" % (path, c["tokens"], total))
        if int(c["function_tokens"]) != reach:
            fails.append("%s: census says %s reachable, the rows say %d" % (path, c["function_tokens"], reach))
        if int(c["l3"]) != graded or int(c["l2"]) != len(body) - graded:
            fails.append("%s: census pair counts %s/%s against %d/%d rows"
                         % (path, c["l3"], c["l2"], graded, len(body) - graded))
        if os.path.exists(usage):
            want = sum(int(r["tokens"]) for r in csv.DictReader(open(usage)))
            if total != want:
                fails.append("%s: the rows total %d token(s), opcode_usage.csv totals %d" % (path, total, want))
    for f in fails:
        print("FAIL opcode-pairs: %s" % f)
    if not fails:
        print("ok   opcode-pairs: %d row(s), %s graded, %s of %s token(s) under a graded swap"
              % (len(body), census[0]["l3"], census[0]["function_tokens"], census[0]["tokens"]))
    return 1 if fails else 0


def cast_installed(path=os.path.join(ROOT, "inventory", "cast_operands.csv")):
    """The slots an installer fills, from the cast census (`tools/cast-dispatch.py`)."""
    if not os.path.exists(path):
        sys.exit("cast-control: %s does not exist" % path)
    return {int(r["slot"]) for r in csv.DictReader(open(path))
            if r.get("installed", "1") == "1" and r["slot"].strip().isdigit()}


def cast_control_report(path, table, out=None):
    """The comparator's cast axis, measured on the shipped packages rather than on a rebuild that does not exist.

    Two gradings per package, on the first function that holds a `PrimitiveCast`: moving the conversion's slot
    (must cost L3, must keep L2, must move exactly one token -- the cast's own) and moving the first byte of the
    expression it converts (must cost L2 as well, or stop the walk). One `census` row carries the totals, so the
    page and `--check` read one row rather than two hand-typed numbers.
    """
    files = ([os.path.join(path, f) for f in sorted(os.listdir(path)) if f.lower().endswith(".u")]
             if os.path.isdir(path) else [path])
    installed = cast_installed()
    rows = []
    payloads_with = tokens_total = walked_total = seen_total = 0
    for one in files:
        name = os.path.basename(one)
        stats = {"seen": 0, "walked": 0}
        p_tok = p_pay = 0
        for nodes in _payload_trees(one, table, stats):
            here = set()
            for _off, slot, _child, _expr in cast_sites(nodes):
                p_tok += 1
                here.add(slot)
            p_pay += 1 if here else 0
        tokens_total += p_tok
        payloads_with += p_pay
        walked_total += stats["walked"]
        seen_total += stats["seen"]
        pkg, funcs = function_index(one)
        got = cast_control(pkg, funcs, table, installed)
        if got is None:
            print("  %-22s %5d walkable of %5d seen, %5d cast token(s) in %5d payload(s); no site survived"
                  % (name, stats["walked"], stats["seen"], p_tok, p_pay))
            continue
        rows.append((name,) + got + (p_pay, stats["walked"], stats["seen"]))
        print("  %-22s %5d walkable of %5d seen, %5d cast token(s) in %5d payload(s); %s+%d slot %d->%d: "
              "L3 %d, L2 %d, %d token moved; expression L3 %s, L2 %s"
              % (name, stats["walked"], stats["seen"], p_tok, p_pay, got[0], got[1], got[2], got[3], got[5],
                 got[6], got[7], got[8], got[9]))
    print("%d package(s) controlled; %d cast token(s) in %d of %d walkable payload(s)"
          % (len(rows), tokens_total, payloads_with, walked_total))
    if out:
        os.makedirs(out, exist_ok=True)
        dest = os.path.join(out, "cast_compare.csv")
        with open(dest, "w", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(CAST_COLUMNS)
            for r in rows:
                w.writerow(r)
            w.writerow(("census", "", "", "", "", tokens_total, "", "", "", "", "", "", payloads_with,
                        walked_total, seen_total))
        print("wrote %s (%d package row(s) + census)" % (dest, len(rows)))
    return 0


def cast_selftest():
    """Synthetic token trees: a cast found under a parent, a slot that moved, an expression that moved."""
    def node(op, operands=b"", children=(), offset=0):
        return {"offset": offset, "opcode": op, "name": "?", "operands": operands, "children": list(children),
                "native": None, "end": offset + 2}

    fails = []
    const = node(0x1F, b"\x00\x00\x00\x00", offset=2)
    top = [node(0x0B, b"\x00", [node(CAST_OPCODE, b"\x3a", [const], offset=1)], offset=0)]
    sites = cast_sites(top)
    if len(sites) != 1 or sites[0][1] != 0x3A or sites[0][2] != 2:
        fails.append("cast under a parent: %r" % (sites,))
    moved = [node(0x0B, b"\x00", [node(CAST_OPCODE, b"\x3b", [const], offset=1)], offset=0)]
    c = compare_casts(top, moved)
    if c["casts"] != (1, 1) or c["slots"] or not c["exprs"] or c["first"] != "site 0 slot 58->59":
        fails.append("a moved slot: %r" % (c,))
    swapped = [node(0x0B, b"\x00", [node(CAST_OPCODE, b"\x3a", [node(0x20, b"\x00\x00\x00\x00", offset=2)],
                                    offset=1)], offset=0)]
    c = compare_casts(top, swapped)
    if not c["slots"] or c["exprs"] or c["first"] != "site 0 expression":
        fails.append("a moved expression: %r" % (c,))
    c = compare_casts(top, [])
    if c["casts"] != (1, 0) or c["first"] != "count 1->0":
        fails.append("a lost cast: %r" % (c,))
    idx = flat_index(top, {1})
    if idx != {1: 1}:
        fails.append("flat index of the cast: %r" % (idx,))
    for one in fails:
        print("FAIL cast-selftest: " + one)
    print("ok   cast-selftest: %d case(s)" % (5 - len(fails)))
    return 1 if fails else 0


def cast_check(path=CAST_CSV):
    """`inventory/cast_compare.csv` against its own claims and against the cast census -- no dump, writes nothing.

    The second half is what keeps the first from being self-referential: every package row must read L3 lost, L2
    kept and exactly one token moved, and the census row's token count must be the sum the cast census
    (`inventory/cast_operands.csv`) already records for the slots the installers fill.
    """
    fails = []
    if cast_selftest():
        fails.append("the synthetic cases above")
    if not os.path.exists(path):
        print("FAIL cast-compare: %s does not exist" % path)
        return 1
    with open(path, newline="") as fh:
        head = next(csv.reader(fh))
        fh.seek(0)
        rows = list(csv.DictReader(fh))
    if tuple(head) != CAST_COLUMNS:
        fails.append("%s: header %s" % (path, head))
    packages = [r for r in rows if r["package"] != "census"]
    census = [r for r in rows if r["package"] == "census"]
    if len(census) != 1:
        fails.append("%s: %d census row(s), wanted 1" % (path, len(census)))
    if not packages:
        fails.append("%s: no package row" % path)
    installed = cast_installed()
    for r in packages:
        where = "%s %s" % (r["package"], r["function"])
        if (r["l3"], r["l2"], r["moved"]) != ("0", "1", "1"):
            fails.append("%s: slot mutation graded L3 %s, L2 %s, %s token(s) moved"
                         % (where, r["l3"], r["l2"], r["moved"]))
        if r["slot"] == r["to_slot"]:
            fails.append("%s: the slot did not move" % where)
        elif not r["to_slot"].isdigit() or int(r["to_slot"]) not in installed:
            fails.append("%s: moved the slot to %s, which no installer fills" % (where, r["to_slot"]))
        if r["expr_l2"] != "refused" and (r["expr_l3"], r["expr_l2"]) != ("0", "0"):
            fails.append("%s: expression mutation graded L3 %s, L2 %s" % (where, r["expr_l3"], r["expr_l2"]))
    if census:
        want = sum(int(r["tokens"]) for r in csv.DictReader(open(os.path.join(ROOT, "inventory", "cast_operands.csv")))
                   if r["tokens"].strip().isdigit())
        if int(census[0]["tokens"]) != want:
            fails.append("census: %s cast token(s) walked, the cast census records %d" % (census[0]["tokens"], want))
        if int(census[0]["payloads_with_cast"]) > int(census[0]["walked"]):
            fails.append("census: more payloads carry a cast than walk")
        if int(census[0]["walked"]) > int(census[0]["seen"]):
            fails.append("census: more payloads walk than were seen")
    for one in fails:
        print("FAIL cast-compare: " + one)
    if fails:
        return 1
    print("ok   cast-compare: %d package row(s) on %s, census %s token(s)" % (len(packages), path, census[0]["tokens"]))
    return 0


def baseline_rows(path, table):
    """One row per package: the denominator, the ceiling, the negatives, and the mutation control."""
    files = ([os.path.join(path, f) for f in sorted(os.listdir(path)) if f.lower().endswith(".u")]
             if os.path.isdir(path) else [path])
    rows = []
    for one in files:
        pkg, funcs = function_index(one)
        keys = sorted(funcs)
        counts = collections.Counter(grade(pkg, funcs[k], table) for k in keys)
        l3 = l2 = 0
        for key in keys:
            tokens = script_of(pkg, funcs[key], table)
            if tokens is None:
                continue
            c = compare_tokens(tokens, tokens)
            l3 += 1 if c["bytes"] else 0
            l2 += 1 if c["opcodes"] else 0
        site = mutation_control(pkg, funcs, table)
        other = counts["short"] + counts["empty"]
        named = sum(counts[k] for k in ("scripted", "scriptless", "refused", "operator", "unaligned")) + other
        if named != len(keys):
            sys.exit("FAIL %s: a grade outside the scoreboard's categories" % os.path.basename(one))
        rows.append((os.path.basename(one), len(keys), counts["scripted"], counts["scriptless"],
                     counts["refused"], counts["operator"], counts["unaligned"], other, l3, l2,
                     l3 - 1 if site else "", l2 if site else "", site))
    return rows


def doc_block(rows):
    """The page's table, from rows in the artifact's own column order (strings, as `csv` reads them)."""

    def n(i):
        return sum(int(r[i]) for r in rows if r[i] != "")

    def cells(r):
        return "| `%s` | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[8],
            ("`%s` L3 %s, L2 %s" % (r[12], r[10], r[11])) if r[12] else "—")

    lines = ["",
             "**%d package(s), %s `Function` export(s): %s with a script, %s scriptless, %s refused, "
             "%s operator, %s unaligned%s.**"
             % (len(rows), n(1), n(2), n(3), n(4), n(5), n(6), (", %s other" % n(7)) if n(7) else ""),
             "",
             "| package | functions | scripted | scriptless | refused | operator | unaligned | L3 ceiling | control |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---|"]
    for r in rows:
        lines.append(cells(r))
    lines.append("| **total** | **%s** | **%s** | **%s** | **%s** | **%s** | **%s** | **%s** | %d of %d package(s) |"
                 % (n(1), n(2), n(3), n(4), n(5), n(6), n(8),
                    sum(1 for r in rows if r[12]), len(rows)))
    return "\n".join(lines)


def replace_block(text, block, mark=None):
    begin, end = mark or DOC_MARK
    i, j = text.find(begin), text.find(end)
    if i < 0 or j <= i:
        sys.exit("document has no %s ... %s block" % DOC_MARK)
    return text[: i + len(begin)] + block + "\n" + text[j:]


def emit_doc(rows, write_doc=None, check_doc=None):
    path = write_doc or check_doc
    block = doc_block(rows)
    with open(path, encoding="utf-8") as fh:
        current = fh.read()
    fresh = replace_block(current, block)
    if check_doc:
        if fresh != current:
            print("FAIL %s: the generated block is stale" % path)
            return 1
        print("ok   matching-baseline: %s matches its rows" % path)
    else:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(fresh)
        print("ok   matching-baseline: wrote %s" % path)
    return 0


def read_calls_census(path=None):
    """The call census artifact `--calls` writes: `key,value` rows in the run's own order."""
    path = path or CALLS_CENSUS
    if not os.path.exists(path):
        sys.exit("calls-doc: %s does not exist" % path)
    return [(r["key"], r["value"]) for r in csv.DictReader(open(path))]


# The block's order and its labels. A key the artifact carries and this table does not know is appended raw rather
# than dropped, so a figure added to the run cannot go quietly missing from the page.
CALLS_ROWS = (
    ("packages", "packages walked"),
    ("epilogue_scripts", "scripts with an epilogue"),
    ("walked_scripts", "scripts the walk read to the epilogue"),
    ("call_sites", "call sites"),
    ("static_sites", "static sites (`FinalFunction`)"),
    ("static_function_targets", "static sites whose target is a `Function` export"),
    ("by_name_sites", "by-name sites (`VirtualFunction`, `GlobalFunction`)"),
    ("by_name_naming_class", "by-name sites that name a declaring class"),
    ("chain_own", "on the caller's own class"),
    ("chain_ancestor", "on an ancestor"),
    ("chain_state_only", "of those, declared only by a state the class owns"),
    ("chain_renamed_packages", "chain rows whose package spelling the index had to fold"),
    ("corpus_only", "by the corpus alone (one declaring class)"),
    ("corpus_names", "names the corpus-alone group places"),
    ("receiver_chain", "on the receiver's chain"),
    ("receiver_names", "distinct names placed on a receiver"),
    ("receiver_types", "distinct receiver types"),
    ("receiver_case", "placed because the type is spelled in another case"),
    ("receiver_state_only", "of those, declared only by a state the receiver class owns"),
    ("decided_by_receiver", "decided by the receiver (several declaring descendants)"),
    ("decided_names", "names the receiver decides"),
    ("untyped_object", "an object expression with no recorded type"),
    ("untyped_local", "of those, a local"),
    ("directive_gaps", "declarations a preprocessor directive line split from its body"),
    ("directive_classes", "class texts carrying such a directive"),
    ("local_case_sites", "a local the source declares in another case"),
    ("ancestor_local_sites", "a local typed from an ancestor's declaration"),
    ("typed_gap", "a receiver typed to a class whose chain declares no such name"),
    ("typed_gap_shapes", "distinct receiver shapes in that residue (kind, operand, type)"),
    ("descendant_placed", "of those, placed on one declaring descendant"),
    ("below_several", "of those, a dispatch across several descendants"),
    ("below_outside", "of those, a name only classes outside the subtree declare"),
    ("below_none", "of those, a name no class in the corpus declares"),
    ("completed_value", "a completed value in front (a self-call or a walk that stopped)"),
    ("import_owner_typed", "typed by the import's own owner class"),
    ("owner_conflict_names", "names a disagreeing import owns"),
    ("residue_named", "residue rows `--lists` names"),
    ("typed_residue_named", "typed residue rows `--lists` names"),
)


def calls_doc_block(census, shuffle=None):
    """The page's census block, from the artifact's own rows -- the same read `--calls` printed.

    `shuffle` is the control artifact (`--calls --shuffle`), which rotates each class's declared types onto a
    neighbouring name: the difference between the two columns is what the declarations decided, so the block
    quotes both rather than the shipped figure alone.
    """
    got = dict(census)

    def n(key):
        return int(got.get(key, 0) or 0)

    by_name, named = n("by_name_sites"), n("by_name_naming_class")
    share = (100.0 * named / by_name) if by_name else 0.0
    lines = ["",
             "| %s | %s |" % ("measure", "count"),
             "|---|---:|"]
    for key, label in CALLS_ROWS:
        lines.append("| %s | %s |" % (label, format(n(key), ",d")))
    known = {k for k, _l in CALLS_ROWS}
    for key, value in census:
        if key not in known:
            lines.append("| `%s` | %s |" % (key, value))
    if shuffle:
        ctl = dict(shuffle)

        def s(key):
            return int(ctl.get(key, 0) or 0)

        lines += ["",
                  "| control (`--calls --shuffle`) | shipped | shuffled |",
                  "|---|---:|---:|"]
        for key, label in (("by_name_naming_class", "by-name sites naming a declaring class"),
                           ("chain_own", "on the caller's own class"),
                           ("chain_ancestor", "on an ancestor"),
                           ("receiver_chain", "on the receiver's chain"),
                           ("decided_by_receiver", "decided by the receiver"),
                           ("untyped_object", "an object expression with no recorded type")):
            lines.append("| %s | %s | %s |" % (label, format(n(key), ",d"), format(s(key), ",d")))
        lines += ["",
                  "**The declarations decide %s of the %s placements the shuffle keeps**: rotating every declared"
                  " type onto a neighbouring name takes the by-name reading from %s to %s, and no group the"
                  " rotation cannot reach (a property import, an array element, a class literal) moves, because"
                  " the shuffle never rewrites those."
                  % (format(n("by_name_naming_class") - s("by_name_naming_class"), ",d"),
                     format(s("by_name_naming_class"), ",d"),
                     format(n("by_name_naming_class"), ",d"), format(s("by_name_naming_class"), ",d"))]
    lines += ["",
              "**%s of the %s by-name sites (%0.1f%%) name a declaring class**: %s on the caller's chain -- %s in its"
              " own class, %s an ancestor -- %s by the corpus alone, %s on the receiver's chain, and %s a dispatch the"
              " receiver's static type cannot decide. The rest of the reading is in the table: %s object expressions"
              " with no recorded type (%s of them a local), %s a completed value in front, and %s receivers whose own"
              " chain declares no such name."
              % (format(named, ",d"), format(by_name, ",d"), share,
                 format(n("chain_own") + n("chain_ancestor"), ",d"), format(n("chain_own"), ",d"),
                 format(n("chain_ancestor"), ",d"), format(n("corpus_only"), ",d"),
                 format(n("receiver_chain"), ",d"), format(n("decided_by_receiver"), ",d"),
                 format(n("untyped_object"), ",d"), format(n("untyped_local"), ",d"),
                 format(n("completed_value"), ",d"), format(n("typed_gap"), ",d")),
              "",
              "The numbers are `inventory/script_call_census.csv` (`tools/uscript-dis.py --calls`), the artifact this"
              " block is rendered from; `make script-calls` re-runs the walk against the dump and"
              " `--calls-doc --write-doc docs/BYTECODE.md` re-renders the block from the artifact alone, so `make ci`"
              " needs no dump to prove the page still matches its census."]
    return "\n".join(lines)


def calls_emit_doc(census, write_doc=None, check_doc=None, shuffle=None):
    """Write or check the calls-census block. `--check-doc` reads the artifact only, so the gate is dump-free.

    The control artifact is optional -- a checkout without it renders the block without the control table --
    but when it is present its claim is gated: a shuffle that placed as much as the shipped reading would mean
    the declarations decided nothing, which is exactly what `make ci` should refuse.
    """
    path = write_doc or check_doc
    block = calls_doc_block(census, shuffle)
    if shuffle:
        shipped = int(dict(census).get("by_name_naming_class", 0) or 0)
        rotated = int(dict(shuffle).get("by_name_naming_class", 0) or 0)
        if rotated >= shipped:
            print("FAIL calls-census: the shuffle places %d of %d, no fewer than the shipped reading (%d)"
                  % (rotated, shipped, shipped))
            return 1
    with open(path, encoding="utf-8") as fh:
        current = fh.read()
    fresh = replace_block(current, block, CALLS_DOC_MARK)
    if check_doc:
        if fresh != current:
            print("FAIL %s: the generated calls block is stale" % path)
            return 1
        print("ok   calls-census: %s matches its artifact" % path)
    else:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(fresh)
        print("ok   calls-census: wrote %s" % path)
    return 0


def read_baseline(path):
    if not os.path.exists(path):
        sys.exit("matching-baseline: %s does not exist" % path)
    rows = [(r["package"], r["functions"], r["scripted"], r["scriptless"], r["refused"], r["operator"],
             r["unaligned"], r["other"], r["l3"], r["l2"], r["control_l3"], r["control_l2"], r["control_site"])
            for r in csv.DictReader(open(path))]
    if not rows:
        sys.exit("matching-baseline: %s holds no rows" % path)
    return rows


def baseline_report(path, table, out=None, write_doc=None, check_doc=None, from_csv=BASELINE_CSV):
    """PLAN 3.8's scoreboard: per package, what a rebuild must match and what the comparator can grade today.

    Three facts stay in three columns. `functions` is the denominator -- every `Function` export the package owns.
    `scripted` is the ceiling -- the most a rebuild could ever be graded on, because a payload the walker does not
    read cannot be compared. The negatives split the rest: `scriptless` natives, `refused` walks and `unaligned`
    headers. `l3`/`l2` are a package compared with itself, so they equal `scripted` by construction: they are the
    column labels a rebuild fills in, not a match rate, and the mutation control (one bit flipped inside one
    operand: L3 loses exactly that function, L2 does not move) is what makes them two claims rather than one.
    """
    if not path:
        return emit_doc(read_baseline(from_csv), write_doc, check_doc)
    rows = baseline_rows(path, table)
    print("%-20s %6s %9s %10s %8s %8s %9s %5s %6s  %s"
          % ("package", "fns", "scripted", "scriptless", "refused", "operator", "unaligned", "other", "L3",
             "control"))
    for r in rows:
        print("%-20s %6s %9s %10s %8s %8s %9s %5s %6s  %s"
              % (r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[12] or "-"))
    total = [sum(int(r[i]) for r in rows) for i in (1, 2, 3, 4, 5, 6, 7, 8)]
    print("%-20s %6d %9d %10d %8d %8d %9d %5d %6d  %d/%d controlled"
          % (("total",) + tuple(total) + (sum(1 for r in rows if r[12]), len(rows))))
    if out:
        os.makedirs(out, exist_ok=True)
        dest = os.path.join(out, "matching_baseline.csv")
        with open(dest, "w", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(COLUMNS)
            for r in rows:
                w.writerow(r)
        print("wrote %s (%d package(s))" % (dest, len(rows)))
    if write_doc or check_doc:
        return emit_doc(rows, write_doc, check_doc)
    return 0


def sizefield_report(path, rows=0, residue_csv=None):
    """What the dword 16 bytes before a script is: the script's size with every compact index widened to four.

    `operand_spans` carries the fact this reads: the loader widens a compact index operand to four bytes on the way
    into memory (measured on `StargateHUD.DrawOrderTarget`'s log call, `b8 2a` in the package and `a0 1e 26 01` in
    the guest). A size the compiler wrote *before* that widening is therefore

        len(script) + sum(4 - width)  over the script's index operands

    and that is the field, exactly, in **11,687 of 11,687 walked payloads (100.00%)** -- while only 2,141 payloads
    carry the *stored* length there. So the dword is not a length a reader can locate an end with (the loader uses
    `SerialSize`), it is the size the script has **in memory**, and it is a usable check on an extent instead: any
    end a walk reports must satisfy it. The residue is **empty** over that walk (`--residue-csv` writes a header and
    no rows): the 117 this docstring used to quote was the 2026-11-12 count, cut to 43 by the `0x43` row and closed
    by the payload locators the front end gained since. Re-read the count from a run, never from this paragraph.
    """
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    from ue2pkg import Package                                # noqa: PLC0415 - only for a real package

    files = ([os.path.join(path, f) for f in sorted(os.listdir(path)) if f.lower().endswith(".u")]
             if os.path.isdir(path) else [path])
    table = Table()
    total = walked = exact = stored = duplicated = 0
    sign = collections.Counter()
    height = collections.Counter()
    per_pkg = []
    residue = []
    for one in files:
        pkg = Package(one)
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        n_pkg = n_walk = n_exact = 0
        for e in pkg.exports:
            if pkg.class_name_of(e) != "Function":
                continue
            pay = pkg.data[e["offset"]:e["offset"] + e["size"]]
            status, body, start, end, name_end, front = locate(e, pkg.data)
            if status not in ("ok", "empty"):
                continue
            if len(front) == 6 and front[4] == front[5]:
                # The export's name as both the fifth and sixth front value: the name end is the second one, and a
                # loop that stops on the first match reads the size field two bytes early. Four payloads in this
                # corpus are that shape, and each one's dword is exact once the second value is the name end.
                duplicated += 1
            want = struct.unpack_from("<I", pay, name_end + 12)[0]
            total += 1
            n_pkg += 1
            if want == len(body):
                stored += 1
            try:
                spans = operand_spans(body, table)
            except (Refused, IndexError, struct.error):
                continue
            walked += 1
            n_walk += 1
            widths = [b - a for a, b, k in spans if k == "index"]
            predicted = len(body) + sum(4 - w for w in widths)
            if predicted == want:
                exact += 1
                n_exact += 1
            else:
                sign["dword larger" if want > predicted else "dword smaller"] += 1
                height[want - predicted] += 1
                if len(residue) < 4000:
                    owner = pkg.exports[e["outer"] - 1] if e["outer"] > 0 else None
                    # The owner's *name* is the class (or the state) that declares the function; its `class_name_of`
                    # is the metaclass, which answers `Class` for every row and made the listing unusable for
                    # picking one to read (`--sizefield --lists` named 400 rows all `Class`).
                    residue.append((os.path.basename(one),
                                    pkg.name(owner["name"]) if owner is not None else "?",
                                    pkg.name(e["name"]), len(body), want, predicted, want - predicted,
                                    len(widths), dict(sorted(collections.Counter(widths).items()))))
        per_pkg.append((os.path.basename(one), n_pkg, n_walk, n_exact))

    name = os.path.basename(path.rstrip(os.sep)) or path
    print("%s: %d payload(s) with a located epilogue, %d walked" % (name, total, walked))
    if not walked:
        return 1
    print("  dword@name_end+12 == the script with every index widened to 4 bytes: %d of %d (%.2f%%)"
          % (exact, walked, 100.0 * exact / walked))
    print("  dword@name_end+12 == the stored script length: %d of %d (%.2f%%)"
          % (stored, walked, 100.0 * stored / walked))
    if os.path.isdir(path):
        print("  per package (payloads / walked / widened match):")
        for pkgname, t, w, x in per_pkg:
            if t:
                print("    %-22s %5d %5d %5d%s" % (pkgname, t, w, x, "" if x == w else "   <- residue"))
    if residue_csv:
        # The rows a guest read has to explain, in the one shape `script-ram.py --residue` reads. Nothing here is game
        # data: a package, two names the inventories already carry, and three numbers.
        with open(residue_csv, "w", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["package", "class", "function", "script", "field", "predicted", "diff",
                             "index_slots", "widths"])
            for row in residue:
                writer.writerow([row[0], row[1], row[2], row[3], row[4], row[5], row[6], row[7],
                                 ";".join("%d:%d" % kv for kv in sorted(row[8].items()))])
        print("  residue rows written to %s" % residue_csv)
    print("  the front's sixth value repeats the export name, so the name end is the second one: %d payload(s)"
          % duplicated)
    print("  residue by sign: %s; by the difference (dword - widened length): %s"
          % (dict(sign.most_common()), dict(sorted(height.items()))))
    if rows and residue:
        print("  named residue (%d row(s), up to %d named):" % (len(residue), min(rows, len(residue))))
        for pkgname, cls, fn, slen, want, predicted, diff, count, widths in residue[:rows]:
            print("    %-16s %-26s %-30s script %-5d dword %-7d predicted %-6d %+d"
                  "  %d index operand(s) by width %s"
                  % (pkgname, cls, fn, slen, want, predicted, diff, count, widths))
    return 0


def _payload_scripts(one):
    """`(export, body, want)` for every Function export in one package whose script this walk can locate."""
    from ue2pkg import Package                                # noqa: PLC0415 - only for a real package

    pkg = Package(one)
    pkg.read_names()
    pkg.read_imports()
    pkg.read_exports()
    for e in pkg.exports:
        if pkg.class_name_of(e) != "Function":
            continue
        pay = pkg.data[e["offset"]:e["offset"] + e["size"]]
        status, body, start, end, name_end, _front = locate(e, pkg.data)
        if status not in ("ok", "empty"):
            continue
        yield (pkg, e, body, struct.unpack_from("<I", pay, name_end + 12)[0],
               pay[name_end:name_end + 44])


def _index_width(data, start, end):
    """Width of the compact index occupying `[start, end)`, or None if those bytes do not decode as one."""
    if start >= len(data):
        return None
    q = start + 1
    cont = data[start] & 0x40
    while cont:
        if q >= len(data):
            return None
        cont = data[q] & 0x80
        q += 1
    return q - start


def _row_features(spans):
    """What a row is *made of*, counted for the rule test: one key per opcode, operand width and pattern item."""
    counts = collections.Counter()
    for start, end, kind, op in spans:
        counts["op:%02x" % op] += 1
        if kind == "index":
            counts["index:w%d" % (end - start)] += 1
        elif kind == "case":
            counts["case:%d" % (end - start)] += 1
        elif kind == "fixed":
            counts["fixed:%d" % (end - start)] += 1
    return counts


def diverge_report(path, rows=0):
    """Where a `--sizefield` residue row's difference could come from, asked one operand at a time.

    `--sizefield` says the dword at `name_end+12` is the script with every compact index operand widened to four
    bytes, and is exact for 11,687 of 11,687 walked payloads, so today it has no residue rows to ask. It is kept
    because it is how the 117 that used to exist were read: point it at a `--sizefield --residue-csv` file. Two
    questions the counts cannot answer:

    * **is one operand responsible?** A single operand explains the row when its class, changed, moves the prediction
      onto the dword without moving the walk -- an `index` operand the compiler did **not** widen (moving it by
      `-(4 - width)`) or a `fixed` operand whose bytes decode as a compact index of exactly its own width (moving it
      by `+(4 - width)`, so the bytes consumed do not change). Every span of every residue row is tried.
    * **is one *class* of feature responsible?** For each feature a row is made of (an opcode, an operand width, a
      pattern item) the rule `dword - widened_length == k * count(feature)` is tested over the whole walked corpus
      for k in 1..8, so a rule that explains a residue row while any exact row contains that feature is visible as a
      violation rather than a fit.

    Neither answers yes for most of the set, which is the result: the residue is individual token encodings, not a
    second rule and not one mis-widthed table row.
    """
    files = ([os.path.join(path, f) for f in sorted(os.listdir(path)) if f.lower().endswith(".u")]
             if os.path.isdir(path) else [path])
    table = Table()
    walked = exact = 0
    residue = []
    features = []
    for one in files:
        for pkg, e, body, want, header in _payload_scripts(one):
            try:
                spans = _spans_with_op(body, table)
            except (Refused, IndexError, struct.error):
                continue
            walked += 1
            widths = [b - a for a, b, k, _op in spans if k == "index"]
            predicted = len(body) + sum(4 - w for w in widths)
            counts = _row_features(spans)
            features.append((want - predicted, counts))
            if predicted == want:
                exact += 1
                continue
            delta = want - predicted
            cands = []
            for a, b, kind, op in spans:
                if kind == "index":
                    if -(4 - (b - a)) == delta:
                        cands.append(("index-not-widened", op, b - a, a))
                elif kind == "fixed":
                    w = _index_width(body, a, b)
                    if w is not None and w == b - a and (4 - w) == delta:
                        cands.append(("fixed-is-index", op, w, a))
            owner = pkg.exports[e["outer"] - 1] if e["outer"] > 0 else None
            # A dword in the millions is a header decode that aligned on the wrong value: say whether the payload
            # carries the prediction at some *other* offset in the 44 bytes the header occupies, and where.
            elsewhere = ""
            if abs(delta) > (1 << 20):
                hits = [k for k in range(0, len(header) - 3, 1)
                        if struct.unpack_from("<I", header, k)[0] == predicted]
                elsewhere = ",".join("%+d" % (k - 12) for k in hits) or "-"
            residue.append((os.path.basename(one),
                            pkg.name(owner["name"]) if owner is not None else "?",
                            pkg.name(e["name"]), len(body), want, predicted, delta, want - len(body),
                            len(widths), cands, elsewhere))

    if not walked:
        print("%s: no walked payloads" % path)
        return 1
    print("%s: %d walked, %d exact, %d residue" % (path, walked, exact, len(residue)))
    print("  rows with exactly one explaining operand: %d (dword larger %d, smaller %d); with none: %d"
          % (sum(1 for r in residue if len(r[9]) == 1),
             sum(1 for r in residue if len(r[9]) == 1 and r[6] > 0),
             sum(1 for r in residue if len(r[9]) == 1 and r[6] < 0),
             sum(1 for r in residue if not r[9])))
    by_kind = collections.Counter((c[0], "op %02x" % c[1], "w%d" % c[2]) for r in residue for c in r[9])
    if by_kind:
        print("  explaining operands: %s"
              % ", ".join("%s %s/%s=%d" % (k[0], k[1], k[2], n) for k, n in by_kind.most_common()))
    groups = collections.Counter((r[0], r[1], r[6]) for r in residue)
    print("  residue groups (package, class, difference), largest first: %s"
          % ", ".join("%s/%s %+d=%d" % (k[0], k[1], k[2], n) for k, n in groups.most_common(8)))
    alone = [r[6] for r in residue if not r[9]]
    if alone:
        print("  the %d rows no single operand explains, by difference: %s"
              % (len(alone), dict(sorted(collections.Counter(alone).items()))))

    best = None
    tried = 0
    rules_feasible = []
    names = set()
    for _d, c in features:
        names.update(c)
    for name in sorted(names):
        for k in range(1, 9):
            tried += 1
            bad = sum(1 for d, c in features if d != k * c.get(name, 0))
            if bad == 0:
                rules_feasible.append("%s*%d" % (name, k))
            if best is None or bad < best[0]:
                best = (bad, name, k)
    print("  feature rules tried: %d over %d features (dword - widened == k * count(feature), k 1..8)"
          % (tried, len(names)))
    print("  rules exact over all %d walked rows: %s" % (walked, rules_feasible or "none"))
    if best:
        print("  closest single-feature rule: %s*%d leaves %d row(s) unexplained" % (best[1], best[2], best[0]))
    wild = [r for r in residue if abs(r[6]) > (1 << 20)]
    if wild:
        print("  dword in the millions: %d row(s), and the prediction sits elsewhere in the header at: %s"
              % (len(wild), ", ".join("%s %s@%s" % (r[0], r[2], r[10]) for r in wild)))
    if rows:
        print("  named rows (up to %d):" % min(rows, len(residue)))
        for pkgname, cls, fn, slen, want, predicted, delta, vs_len, nix, cands, elsewhere in residue[:rows]:
            print("    %-15s %-22s %-26s script %-5d dword %-7d predicted %-6d %+d (dword - script %+d)"
                  " %d index  %s"
                  % (pkgname, cls[:22], fn[:26], slen, want, predicted, delta, vs_len, nix,
                     " ".join("%s@op%02x/w%d@%#x" % (c[0], c[1], c[2], c[3]) for c in cands)
                     or "no single operand")
                  + ("  header-aligned dword at %s" % elsewhere if elsewhere else ""))
    return 0


class _StubPackage:
    """Just enough of a package for `export_path`: a name table and an export table that carries outers."""

    def __init__(self, names, exports):
        self._names = names
        self.exports = exports

    def name(self, i):
        return self._names[i]


def key_check():
    """`export_path` separates two classes' same-named states, which a key built from the immediate outer cannot.

    The synthetic tree is two classes that both declare a `Dead` state with a `BeginState` in it -- the shape this
    build's `Engine.u` has 365 of -- plus a function the class declares directly, so the state is in the key only
    where the export sits inside one. The final assertion is that the *old* key collides on the same tree: a test
    the previous shape would also pass proves nothing.
    """
    fails = []
    exports = [{"name": 0, "outer": 0},          # 1 the package itself
               {"name": 1, "outer": 0},          # 2 class Actor
               {"name": 2, "outer": 2},          # 3 state Actor.Dead
               {"name": 3, "outer": 3},          # 4 function Actor.Dead.BeginState
               {"name": 4, "outer": 0},          # 5 class Pawn
               {"name": 5, "outer": 5},          # 6 state Pawn.Dead
               {"name": 6, "outer": 6},          # 7 function Pawn.Dead.BeginState
               {"name": 7, "outer": 2}]          # 8 function Actor.BeginState
    names = ["Package", "Actor", "Dead", "BeginState", "Pawn", "Dead", "BeginState", "BeginState"]
    stub = _StubPackage(names, exports)
    want = {4: "Actor.Dead.BeginState", 7: "Pawn.Dead.BeginState", 8: "Actor.BeginState"}
    for index, expected in want.items():
        got = export_path(stub, exports[index - 1])
        if got != expected:
            fails.append("export %d: path %r, wanted %r" % (index, got, expected))
    old = {(names[exports[i - 1]["outer"] - 1], names[exports[i - 1]["name"]]) for i in (4, 7)}
    if len(old) != 1:
        fails.append("the synthetic tree does not reproduce the collision this test exists for")
    for f in fails:
        print("FAIL export-path: %s" % f)
    if not fails:
        print("ok   export-path: two classes' `Dead.BeginState` are two keys, and a class function keeps its class")
    return 1 if fails else 0


def struct_check():
    """A control on the struct and declaration readings: the parse, the directive strip, the ways a member
    names nothing, the one that names a class.

    No dump: every case is a synthetic `struct` block or a hand-built expression, so `tool-check-contract` can
    drive it (`make ci`) and a site the reading places is attributable to the declaration that placed it.
    """
    fails, ran = [], [0]

    def want(label, got, expected):
        ran[0] += 1
        if got != expected:
            fails.append("%s: got %r, want %r" % (label, got, expected))

    want("a struct and its members",
         source_structs("class X extends Y;\n\nstruct A\n{\n\tvar int Count;\n\tvar UIWidget Face;\n}\n"),
         {"A": {"Count": "int", "Face": "UIWidget"}})
    want("a commented-out member is not a member",
         source_structs("struct A\n{\n\tvar int Count;\n\t/* var UIWidget Face; */\n}\n"),
         {"A": {"Count": "int"}})
    want("a nested struct's member belongs to the nested struct",
         source_structs("struct A\n{\n\tvar int Count;\n\tstruct B\n\t{\n\t\tvar UIWidget Face;\n\t};\n"
                        "\tvar B Inner;\n}\n"),
         {"A": {"Count": "int", "Inner": "B"}, "B": {"Face": "UIWidget"}})
    want("a member declared twice with two types is dropped",
         source_structs("struct A\n{\n\tvar int X;\n\tvar float X;\n\tvar name Y;\n}\n"),
         {"A": {"X": None, "Y": "name"}})
    # An **inline** struct block is declared in a `var` statement and named by the property after its closing
    # brace: `ClientBeaconReceiver`'s `var struct BeaconInfo { var IpAddr Addr; ... } Beacons[32];`. A scan that
    # required the line to *begin* with `struct` missed both of the corpus's two (`TestInfo.STest` is the other),
    # so `Beacons[i].Addr` had no declared type and the struct compare over it refused.
    want("a struct declared in a `var` statement is a struct",
         source_structs("var struct BeaconInfo\n{\n\tvar IpAddr Addr;\n\tvar float Time;\n} Beacons[32];\n"),
         {"BeaconInfo": {"Addr": "IpAddr", "Time": "float"}})
    want("an inline struct's modifier list is stepped over",
         source_structs("var() transient struct Rec\n{\n\tvar int N;\n} R;\n"),
         {"Rec": {"N": "int"}})
    want("a class with no struct block declares none", source_structs("function Touch(Actor A) {}\n"), {})
    want("a directive line between a declaration and its body keeps the body",
         source_structs("struct A\n{\n\tvar int Count;\n#ifdefXBOX\n\tvar UIWidget Face;\n#endif\n}\n"),
         {"A": {"Count": "int", "Face": "UIWidget"}})
    want("a body after an #endif is read",
         source_declarations("#ifdefXBOX\nfinal event Interaction Add(string N, optional bool bInFront)\n"
                            "#endif\n#ifndefXBOX\nfinal event Interaction Add(string N)\n#endif\n"
                            "{\n\tlocal Interaction Inner;\n\tlocal class<Interaction> Kind;\n}\n"),
         {"Add": {"N": "string", "bInFront": "bool", "Inner": "Interaction", "Kind": "class<Interaction>"}})
    want("a declaration split by a directive is named",
         _directive_gaps("final event Interaction Add(string N)\n#endif\n{\n}\n"), ["Add"])
    want("a modifier in front of the type is not the type",
         source_structs("struct A\n{\n\tvar config UIWidget Face;\n\tvar() editconst array<Foo> List;\n}\n"),
         {"A": {"Face": "UIWidget", "List": "array<Foo>"}})
    # `editinlineuse` and `localized` are property modifiers, and reading one as the type typed every
    # `MultiPassMaterial` member `editinlineuse` with the type word glued to its name (`Material\tMaterial`), which
    # took the struct out of the type table and refused `MaterialPasses[i].FinalBlend`.
    want("editinlineuse and localized are modifiers, not the member's type",
         source_structs("struct A\n{\n\tvar() editinlineuse Material Material;\n"
                        "\tvar() editinlineuse Material\tOpacity;\n\tvar localized string Title;\n}\n"),
         {"A": {"Material": "Material", "Opacity": "Material", "Title": "string"}})
    want("a struct that extends another names its base",
         source_struct_bases("struct A\n{\n\tvar int X;\n}\n\nstruct B extends A\n{\n\tvar float W;\n}\n"),
         {"b": "a"})
    want("a struct that extends nothing names no base",
         source_struct_bases("struct A\n{\n\tvar int X;\n}\n"), {})

    want("a type's inlining modifiers are not its name",
         [_class_of_type("array<export editinline ScriptEvent>"),
          _class_of_type("array<editconst editinline Stream>"),
          _class_of_type("export editinline Order")], ["ScriptEvent", "Stream", "Order"])
    want("a type nested in an array with a space before its bracket",
         _class_of_type("array<class<Info> >"), "Info")
    want("a declaration whose type has a space before its bracket",
         source_declarations("final function bool Init(array<class<Info> > Classes, optional bool bStrict)\n"
                             "{\n\tlocal int i;\n}\n"),
         {"Init": {"Classes": "array<class<Info> >", "bStrict": "bool", "i": "int"}})
    want("a declared struct is named as a struct, not handed on as a class",
         _typed("PlaylistParser", lambda _n: {"name": "string"}, "property", "property: no"),
         ("", "property: declared as a struct (`PlaylistParser`), not a class"))
    want("a type no struct block declares stays a class",
         _typed("ScriptEvent", lambda _n: None, "property", "x"), ("ScriptEvent", ""))
    want("no type at all keeps the branch's own reason",
         _typed("", lambda _n: {"name": "string"}, "property", "property: declared, but not as a class"),
         ("", "property: declared, but not as a class"))

    elem = {"name": "DynamicArrayElement", "operands": b"", "children": [
        {"name": "LocalVariable", "operands": b"\x02", "children": []},
        {"name": "InstanceVariable", "operands": b"\x03", "children": []}]}
    want("an array element whose type is a class behind its modifiers places",
         _receiver_reading(elem, {2: ("i", "IntProperty", "C"), 3: ("Songs", "ArrayProperty", "C")}, {},
                           {("C", "Songs"): ("ArrayProperty", "array<editconst editinline Stream>")},
                           {}, {}, None, None, None, None, None, None, None, None, lambda _n: None),
         ("Stream", ""))
    want("an array element whose type is a struct says so",
         _receiver_reading(elem, {2: ("i", "IntProperty", "C"), 3: ("ParserType", "ArrayProperty", "C")}, {},
                           {("C", "ParserType"): ("ArrayProperty", "array<PlaylistParser>")},
                           {}, {}, None, None, None, None, None, None, None, None,
                           lambda n: {"name": "string"} if n == "PlaylistParser" else None),
         ("", "array element: property: declared as a struct (`PlaylistParser`), not a class"))

    expr = {"name": "StructMember", "operands": b"\x01", "children": [{"name": "LocalVariable",
                                                                     "operands": b"\x01", "children": []}]}

    def read(export_at, members):
        # The struct table is keyed by name: a fixture that answered every name would make the member's own class
        # (`UIWidget`) look like a struct, which is exactly the distinction `_typed` now draws.
        owners = {(o or "").lower() for _n, _k, o in export_at.values()}

        def structs(name):
            return members if members is not None and (name or "").lower() in owners else None

        return _receiver_reading(expr, export_at, {}, {}, {}, None, None, None, None, None, None, None, None, None,
                                 structs)

    want("a member declared as a class names it",
         read({1: ("Face", "ObjectProperty", "SquadItemStruct")}, {"face": "UIWidget"}), ("UIWidget", ""))
    want("a member declared as a class<> names the inner class",
         read({1: ("Message", "ClassProperty", "LocalizedMessage")}, {"message": "class<LocalMessage>"}),
         ("LocalMessage", ""))
    want("a member declared as a scalar names no class",
         read({1: ("X", "IntProperty", "A")}, {"x": "int"}),
         ("", "struct member: declared, but not as a class"))
    want("a struct that declares the member twice names no class",
         read({1: ("X", "IntProperty", "A")}, {"x": None}),
         ("", "struct member: the struct declares it with two types"))
    want("a member the struct does not declare",
         read({1: ("X", "IntProperty", "A")}, {"y": "int"}),
         ("", "struct member: the struct does not declare it"))
    want("a struct no class text declares", read({1: ("X", "IntProperty", "A")}, None),
         ("", "struct member: no class text declares the struct"))
    want("a member that arrives as an import names its struct through the import's own outer",
         _receiver_reading({"name": "StructMember", "operands": b"\x81", "children": []},
                           {}, {1: ("Message", "ClassProperty")}, {}, {}, None, {1: "HUDLocalizedMessage"},
                           None, None, None, None, None, None, None,
                           lambda n: ({"message": "class<LocalMessage>"}
                                      if (n or "").lower() == "hudlocalizedmessage" else None)),
         ("LocalMessage", ""))
    want("a member whose record is absent from the package",
         _receiver_reading({"name": "StructMember", "operands": b"\x09", "children": []},
                           {1: ("X", "IntProperty", "A")}, {}, {}, {}, None, None, None, None, None, None, None,
                           None, None, lambda _name: {"x": "int"}),
         ("", "struct member: the operand names no record"))

    for one in fails:
        print("FAIL " + one)
    print("%d of %d struct assertions pass" % (ran[0] - len(fails), ran[0]))
    return 1 if fails else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--hex", help="a script as hex")
    ap.add_argument("--file", help="a script as a binary file")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--check", action="store_true",
                    help="self-test the struct reading on synthetic texts (no dump, writes nothing)")
    ap.add_argument("--header", metavar="PATH",
                    help="classify the five values in front of FriendlyName, for a package or a System directory")
    ap.add_argument("--script", nargs=3, metavar=("PACKAGE", "CLASS", "FUNCTION"),
                    help="disassemble one function's script from the header to the epilogue")
    ap.add_argument("--hex-bytes", type=int, default=0, metavar="N",
                    help="with --script, print the first N script bytes as hex and stop: that string is the pattern "
                         "`drive.py --step=brk=` searches a RAM dump for (docs/XEMU.md)")
    ap.add_argument("--compare", nargs=2, metavar=("PACKAGE_A", "PACKAGE_B"),
                    help="compare two packages function by function: bytes, opcode sequence, or neither")
    ap.add_argument("--pairs", metavar="PATH",
                    help="what every pair of packages in a System directory declares in common, under both keys")
    ap.add_argument("--cast-control", metavar="PACKAGE_OR_SYSTEM",
                    help="the comparator's cast axis, measured on the shipped bytes: moving a conversion's slot "
                         "costs L3 and keeps L2, moving what it converts costs both (inventory/cast_compare.csv)")
    ap.add_argument("--opcode-control", metavar="PACKAGE_OR_SYSTEM",
                    help="the comparator's L2 column, measured on the shipped bytes: swapping one opcode for a "
                         "same-shape opcode costs L2 and L3 and moves exactly one token "
                         "(inventory/opcode_compare.csv)")
    ap.add_argument("--baseline", metavar="PACKAGE_OR_SYSTEM", help="PLAN 3.8's scoreboard: per package, how many "
                    "functions a rebuild must match and how many the comparator can grade (docs/MATCHING.md)")
    ap.add_argument("--opcode-pairs", metavar="PACKAGE_OR_SYSTEM",
                    help="how much of the build the L2 control can reach, pair by pair: every swap the table permits, "
                         "what it does to the walk, and the opcodes with no same-shape partner "
                         "(inventory/opcode_pairs.csv)")
    ap.add_argument("--calls-doc", action="store_true",
                    help="with --write-doc/--check-doc: re-render docs/BYTECODE.md's call census block from "
                         "inventory/script_call_census.csv and its `--shuffle` control, no dump")
    ap.add_argument("--pairs-doc", action="store_true",
                    help="with --write-doc/--check-doc: re-render the opcode-pairs block from its artifact, no dump")
    ap.add_argument("--write-doc", metavar="PATH", help="regenerate docs/MATCHING.md's block from the artifact")
    ap.add_argument("--check-doc", metavar="PATH", help="fail if docs/MATCHING.md's block is stale (in `make ci`)")
    ap.add_argument("--from-csv", metavar="PATH", default=BASELINE_CSV,
                    help="with --write-doc/--check-doc and no --baseline: read this artifact instead")
    ap.add_argument("--native-calls", metavar="PATH",
                    help="what the opcodes above 0x5f call: each index read against the caller's native chain")
    ap.add_argument("--calls", metavar="PATH",
                    help="every script-level call site, static or by name, for a package or a System directory")
    ap.add_argument("--shuffle", action="store_true",
                    help="with --calls: a control, each class's declared types rotated onto a neighbouring name")
    ap.add_argument("--class-refs", metavar="PATH",
                    help="which classes the scripts name in code: class literals and cast targets")
    ap.add_argument("--resolve", metavar="PATH",
                    help="for each index operand, what the value points at (a check on the operand rules)")
    ap.add_argument("--switches", metavar="PATH",
                    help="what a 0x05 switch's operand byte is: the width of the value it compares")
    ap.add_argument("--switches-doc", action="store_true",
                    help="with --write-doc/--check-doc: re-render docs/BYTECODE.md's switch-widths block from "
                         "inventory/switch_operands.csv, no dump")
    ap.add_argument("--highnative", metavar="PATH",
                    help="census the HighNative band (0x60..0x6f): which native each token calls "
                         "(console report; inventory/native_opcodes.csv is the full row set)")
    ap.add_argument("--usage", metavar="PATH",
                    help="which opcodes the shipped scripts that walk clean actually use")
    ap.add_argument("-o", "--out", help="write inventory/opcode_usage.csv into this directory (with --usage)")
    ap.add_argument("--start", metavar="PATH",
                    help="three readings of where a script starts: payload floor, walk depth, the dword's meaning")
    ap.add_argument("--start-scan", metavar="PATH",
                    help="walk every start in name_end+8..+40 and report which deltas reach the epilogue")
    ap.add_argument("--start-anchor", metavar="PATH",
                    help="anchor the start on the opcode the shipped ScriptText fixes for the first statement")
    ap.add_argument("--scan-lo", type=int, default=8, help="first delta --start-scan tries (default 8)")
    ap.add_argument("--scan-hi", type=int, default=40, help="last delta --start-scan tries (default 40)")
    ap.add_argument("--lists", type=int, default=0, metavar="N",
                    help="with --calls, --start-anchor or --sizefield: name up to N rows of each residue instead of counting them")
    ap.add_argument("--payloads", metavar="PACKAGE", help="measure the payload trailer of a package's Function exports")
    ap.add_argument("--sizefield", metavar="PATH",
                    help="what the dword 16 bytes before a script counts: the script with every "
                         "compact index widened to four bytes")
    ap.add_argument("--diverge", metavar="PATH",
                    help="which operand, if any, accounts for a --sizefield residue row (one round of every "
                         "operand tried, plus a rule test over the whole corpus)")
    ap.add_argument("--residue-csv", metavar="PATH",
                    help="with --sizefield: write the residue rows in the shape script-ram.py --residue reads")
    args = ap.parse_args()
    if args.shuffle and not args.calls:
        ap.error("--shuffle is a control on --calls: give it a package or a System directory")

    if args.check:
        rc = struct_check()
        return (rc or cast_check() or key_check() or opcode_check() or opcode_pairs_check()
                or switches_check() or receiver_check())
    if args.header:
        return header_report(args.header)
    if args.start:
        return start_report(args.start)
    if args.start_scan:
        return scan_report(args.start_scan, args.scan_lo, args.scan_hi)
    if args.start_anchor:
        return anchor_report(args.start_anchor, args.scan_lo, args.scan_hi, args.lists)
    if args.script:
        return function_script(args.script[0], args.script[1], args.script[2], Table(), hex_bytes=args.hex_bytes)
    if args.switches:
        return switches_report(args.switches, Table(), args.out)
    if args.switches_doc:
        return switches_emit_doc(args.write_doc, args.check_doc)
    if args.usage:
        return usage_report(args.usage, Table(), args.out)
    if args.highnative:
        return highnative_report(args.highnative, Table())
    if args.resolve:
        return resolve_report(args.resolve, Table())
    if args.native_calls:
        return native_calls_report(args.native_calls, Table(), args.out)
    if args.calls:
        global _SHUFFLE  # noqa: PLW0603 - the control is a mode of the one walk
        _SHUFFLE = args.shuffle
        if _SHUFFLE:
            print("CONTROL RUN: each class's declared local and return types are rotated onto a neighbouring "
                  "name, so no placement below can be attributed to a declaration")
        return calls_report(args.calls, Table(), args.out, args.lists)
    if args.class_refs:
        return class_refs_report(args.class_refs, Table(), args.out)
    if args.pairs:
        return pairs_report(args.pairs)
    if args.compare:
        return compare_report(args.compare[0], args.compare[1], Table(), args.out)
    if args.cast_control:
        return cast_control_report(args.cast_control, Table(), args.out)
    if args.opcode_control:
        return opcode_control_report(args.opcode_control, Table(), args.out)
    if args.opcode_pairs:
        return opcode_pairs_report(args.opcode_pairs, Table(), args.out, args.write_doc, args.check_doc)
    if args.calls_doc:
        return calls_emit_doc(read_calls_census(), args.write_doc, args.check_doc,
                              read_calls_census(CALLS_SHUFFLE) if os.path.exists(CALLS_SHUFFLE) else None)
    if args.pairs_doc:
        rows = [r for r in read_pairs() if r[0] != "census"]
        return pairs_emit_doc(rows, pair_census(rows), args.write_doc, args.check_doc)
    if args.baseline or args.write_doc or args.check_doc:
        rc = baseline_report(args.baseline, Table(), args.out, args.write_doc, args.check_doc, args.from_csv)
        if args.write_doc or args.check_doc:
            rows = [r for r in read_pairs() if r[0] != "census"]
            rc |= pairs_emit_doc(rows, pair_census(rows), args.write_doc, args.check_doc)
        return rc
    if args.sizefield:
        return sizefield_report(args.sizefield, args.lists, args.residue_csv)
    if args.diverge:
        return diverge_report(args.diverge, args.lists)
    if args.selftest:
        return selftest()
    if args.payloads:
        return payloads(args.payloads)
    if args.hex is not None:
        data = bytes.fromhex(args.hex.replace(" ", "").replace("0x", ""))
    elif args.file:
        data = open(args.file, "rb").read()
    else:
        ap.error("one of --hex, --file, --selftest or --payloads is required")
    table = Table()
    try:
        nodes = parse(data, table)
    except Refused as exc:
        print("refused: %s" % exc)
        return 1
    for line in render(nodes):
        print(line)
    total = sum(n["end"] - n["offset"] for n in nodes)
    print("%d token(s), %d byte(s)" % (len(nodes), total))
    return 0


if __name__ == "__main__":
    sys.exit(main())
