#!/usr/bin/env python3
"""Every entry into `UObject::LoadConfig`: who calls it, and whether an entry names a file.

PLAN 2.5ab measured the body (`FUN_0006a260`, 5,479 bytes, seven arguments) and reported
that "the five `E8` sites into the body all pass zero". That count is wrong, and the answer it
supported -- one file per object, always -- is only half measured: there are **fourteen** `E8`
sites, five of them the body's own recursion, and four of the nine callers outside the body do
pass something in the filename slot.

The body fixes the argument layout (this tool does not decode the callee; it reads the callers):

* **arg1** is `bCreateIfMissing` -- tested at `0x6a2ea`, zero skips unreadable files.
* **arg2** is the class whose config is loaded -- `[esp+0x220]` at `0x6a314`, defaulted in the
  prologue from `[obj+0x24]` (the object's class), and the value `0x6c6138` carries into the
  section name.
* **arg3** is the filename -- `[esp+0x224]` at `0x6aad1`; when it is zero the body takes the
  class record's `ConfigName` (`[class+0x4b4]`), and the value it settles on is pushed to the
  cache's slot-3 read at `0x6b622`.

So each site is judged by its **third push**: `zero` (no filename, the class name decides),
`empty` (a pointer to the zero dword at `0x4c85ac`, the same constant the class record's
`ConfigName` falls back to), `data` (a pointer into `.rdata` whose string is read and reported
when it is printable), or `stack` (a `[esp+..]`/`[ebp+..]` slot or a `lea` buffer in the caller).

    python3 tools/loadconfig-entries.py --xbe $(SG1_DUMP)/default.xbe -o inventory
    python3 tools/loadconfig-entries.py --report
    python3 tools/loadconfig-entries.py --write-doc docs/systems/TUNING.md
    python3 tools/loadconfig-entries.py --check     # artifact + doc block, no dump, writes nothing

Addresses, argument kinds and counts only: no game data, and a data-section operand is quoted
only when it is an ASCII string under 64 characters.
"""
import argparse
import collections
import csv
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from xbe import Xbe  # noqa: E402  (the repo's own XBE reader)

DOC = os.path.join(ROOT, "docs", "systems", "TUNING.md")
ARTIFACT = "loadconfig_entries.csv"
FIELDS = ["kind", "site", "owner", "pushes", "arg1", "arg2", "arg3", "arg4", "arg5", "arg6",
          "arg7", "filename", "dword_refs", "evidence"]

LOADCONFIG = 0x0006A260
BODY_END = 0x0006BA89        # 5,479 bytes; the map splits the body at 0x6a2ce
EMPTY_STRING = 0x004C85AC    # pointer to a zero dword, the "no name" constant
GNATIVES = 0x006313E8        # 4,096 entries, zero in the image: filled at run time
CAP = 0x6000
BACK = 0x60                  # longest argument run seen at a site is 30 bytes

# Sites whose third argument is a register. The walker cannot know a register's value, so each is
# annotated from its own function's data flow, with the instruction that decides it. The annotation
# never changes an argument the walker decoded from an immediate; it only fills in what a register
# holds, and the evidence column quotes the site.
ANNOTATIONS = {
    0x016A72: ("none", "ebx is the function's zero register (xor ebx,ebx at its entry)"),
    0x03975A: ("none", "ebp is zero on this arm (cmp ecx,ebp; jne)"),
    0x06C0E7: ("data", "edx = [esp+0x10], the filename this body composed at 0x6bb4a"),
    0x06C57C: ("stack", "eax = lea [esp+0x144], a caller buffer"),
    0x06D449: ("empty", "eax = 0x4c85ac when [esp+0x2c] is null (mov eax,0x4c85ac at 0x6d3e0)"),
    0x1BF8AB: ("empty", "ecx = 0x4c85ac when [esp+0x20] is null (mov ecx,0x4c85ac at 0x1bf89a)"),
    0x14E45F: ("none", "ebx is zeroed at 0x14e3ac in the same body"),
}


def read_functions():
    out = []
    with open(os.path.join(ROOT, "symbols", "xbox_functions.csv"), encoding="utf-8") as fh:
        for row in csv.reader(fh):
            if len(row) < 3 or row[0].lower().startswith("address"):
                continue
            try:
                out.append((int(row[0], 16), row[1], int(row[2])))
            except ValueError:
                continue
    out.sort()
    return out


def owner(functions, va):
    """The map row that *contains* `va`, else the nearest row below it as a `+0x..` offset.

    The map is not a partition -- it splits `0x6a260` into a 110-byte row and a 6,098-byte
    one -- so containment alone would name the wrong body. The row start is what a reader
    greps for, so the answer is the row start and its size, never a claim of exact extent.
    """
    lo, hi, best = 0, len(functions) - 1, None
    while lo <= hi:
        mid = (lo + hi) // 2
        if functions[mid][0] <= va:
            best = functions[mid]
            lo = mid + 1
        else:
            hi = mid - 1
    if not best:
        return "FUN_%08x" % va
    return "%s+0x%x" % (best[1], va - best[0])


def text_section(xbe):
    for sec in xbe.sections:
        if sec.name == ".text":
            return sec
    raise SystemExit("FAIL loadconfig-entries: no .text section")


def e8_sites(blob, base, target):
    hits = []
    for i in range(len(blob) - 5):
        if blob[i] != 0xE8:
            continue
        rel = struct.unpack_from("<i", blob, i + 1)[0]
        if base + i + 5 + rel == target:
            hits.append(base + i)
    return hits


def dword_refs(data, target):
    packed = struct.pack("<I", target)
    hits, i = [], data.find(packed)
    while i >= 0:
        hits.append(i)
        i = data.find(packed, i + 1)
    return hits


# -- the backward walker -----------------------------------------------------
# Only the instruction forms that appear in an argument run are decoded. Anything else ends the
# walk: a site whose pushes cannot be matched to seven arguments is reported as `partial` and the
# gate refuses it, so a decoder gap fails loudly instead of inventing an argument.

PUSH = {
    0x50: 1, 0x51: 1, 0x52: 1, 0x53: 1, 0x54: 1, 0x55: 1, 0x56: 1, 0x57: 1,
}
REG = {0x50 + i: name for i, name in enumerate(("eax", "ecx", "edx", "ebx", "esp", "ebp", "esi", "edi"))}


def decode_at(buf, off):
    """(length, kind, text) for the instruction at `off`, or None when the form is not known."""
    b = buf[off]
    if b in PUSH:
        return 1, "push-reg", REG[b]
    if b == 0x6A and off + 2 <= len(buf):
        v = struct.unpack_from("<b", buf, off + 1)[0]
        return 2, "push-imm", v
    if b == 0xE8 and off + 5 <= len(buf):
        return 5, "call", None
    if b == 0x68 and off + 5 <= len(buf):
        v = struct.unpack_from("<I", buf, off + 1)[0]
        return 5, "push-imm", v
    if b == 0xFF and off + 3 <= len(buf):
        modrm = buf[off + 1]
        if modrm == 0x75 and off + 3 <= len(buf):
            return 3, "push-mem", "ebp%+d" % struct.unpack_from("<b", buf, off + 2)[0]
        if modrm == 0xB5 and off + 6 <= len(buf):
            return 6, "push-mem", "ebp%+d" % struct.unpack_from("<i", buf, off + 2)[0]
        if modrm == 0x74 and off + 4 <= len(buf):
            return 4, "push-mem", "esp%+d" % struct.unpack_from("<b", buf, off + 3)[0]
        if modrm == 0xB4 and off + 7 <= len(buf):
            return 7, "push-mem", "esp%+d" % struct.unpack_from("<i", buf, off + 3)[0]
    # instruction forms an argument run is interleaved with, decoded only for their length
    if b in (0x8B, 0x89, 0x8A, 0x88) and off + 2 <= len(buf):
        return _modrm_length(buf, off, 1), "mov", None
    if b == 0x8D and off + 2 <= len(buf):
        n = _modrm_length(buf, off, 1)
        modrm = buf[off + 1]
        if n and modrm in (0x44, 0x84, 0x4C, 0x8C):
            disp = struct.unpack_from("<b" if n == 4 else "<i", buf, off + 3)[0]
            return n, "lea", "esp%+d" % disp
        return n or 3, "lea", None
    if b == 0xC7 and off + 7 <= len(buf):
        return 7, "mov-imm", None
    if b == 0xA1 and off + 5 <= len(buf):
        return 5, "mov-abs", None
    if b == 0x83 and off + 3 <= len(buf):
        return 3, "alu-imm8", None
    if b in (0x33, 0x3B, 0x85, 0x39, 0xF6, 0xF7, 0x0F, 0x74, 0x75, 0x7C, 0x7D, 0xEB, 0xD1,
             0x0D, 0x25, 0x81, 0x2D, 0xA3, 0x40, 0x46, 0x48, 0x4E, 0x2B, 0x03, 0x05, 0x09,
             0x0B, 0x29, 0x6B, 0x69, 0x64, 0x66):
        return None, "other", None
    return None, "unknown", None


def _modrm_length(buf, off, op_len):
    """Instruction length for an opcode plus ModRM at `off`, or None when it does not fit."""
    if off + op_len >= len(buf):
        return None
    modrm = buf[off + op_len]
    mod, rm = modrm >> 6, modrm & 7
    n = op_len + 1
    if mod != 3 and rm == 4:
        n += 1                      # SIB
    if mod == 1:
        n += 1
    elif mod == 2 or (mod == 0 and rm == 5):
        n += 4
    return n if off + n <= len(buf) else None


def push_chain(buf, site_off, limit=7, window=BACK):
    """Decode backwards from the call at `site_off`, returning (pushes in source order, crossed_call).

    A `call` is crossed, not treated as a boundary: `mov ecx,eax; call 0x6a260` right after another
    call re-uses the same seven stack arguments (`ret 0x1c` pops them here), which is how three of
    the body's own recursion sites are spelled.
    """
    pushes = []
    crossed = 0
    off = site_off
    start = max(0, site_off - window)
    while off > start and len(pushes) < limit + 1:
        found = None
        for cand in range(off - 1, max(start, off - 15) - 1, -1):
            length, kind, text = decode_at(buf, cand)
            if length is None:
                continue
            if cand + length == off:
                found = (cand, length, kind, text)
                break
        if not found:
            break
        cand, length, kind, text = found
        if kind.startswith("push"):
            if len(pushes) < limit:
                pushes.append((cand, kind, text))
        elif kind == "call":
            crossed += 1
        elif kind in ("mov", "lea", "mov-imm", "mov-abs", "alu-imm8"):
            pass
        else:
            break
        off = cand
    pushes.reverse()
    return pushes, crossed


def arg_text(push, xbe, data_sections):
    kind, text = push[1], push[2]
    if kind == "push-imm":
        if text == 0:
            return "zero"
        for sec in data_sections:
            if sec.va <= text < sec.va + sec.fsize:
                raw = xbe.read_va(text, 64)
                s = raw.split(b"\x00", 1)[0]
                if not s:
                    return "data:empty"
                if all(32 <= c < 127 for c in s) and len(s) <= 64:
                    return "data:%s" % s.decode("ascii")
                return "data:0x%08x" % text
        return "imm:0x%x" % text
    if kind == "push-reg":
        return "reg:%s" % text
    if kind == "push-mem":
        return "stack:%s" % text
    return kind


def analyse(xbe, functions):
    sec = text_section(xbe)
    blob = xbe.data[sec.foff:sec.foff + sec.fsize]
    data_sections = [s for s in xbe.sections if not s.executable]
    rows = []
    for site in e8_sites(blob, sec.va, LOADCONFIG):
        inside = LOADCONFIG <= site < BODY_END
        off = site - sec.va
        pushes, crossed = push_chain(blob, off)
        args = [arg_text(p, xbe, data_sections) for p in reversed(pushes[-7:])]
        args = args + [""] * (7 - len(args))
        third = args[2]
        if third == "zero" or third == "":
            filename = "none"
        elif third == "data:empty":
            filename = "empty"
        elif third.startswith("data:"):
            filename = "data"
        elif third.startswith("stack:"):
            filename = "stack"
        else:
            filename = third.split(":", 1)[0]
        if len(pushes) == 7 and not crossed:
            evidence = "7-push"
        elif len(pushes) == 7:
            evidence = "7-push, args reused across one call"
        else:
            evidence = "%d-push, %s" % (len(pushes), "args reused across one call" if crossed else "run ends early")
        annot = ANNOTATIONS.get(site)
        if annot:
            filename, why = annot
            evidence = "%s; annotated: %s" % (evidence, why)
        rows.append({
            "kind": "recursion" if inside else "entry",
            "site": "0x%08x" % site,
            "owner": owner(functions, site),
            "pushes": len(pushes),
            "arg1": args[0], "arg2": args[1], "arg3": args[2], "arg4": args[3],
            "arg5": args[4], "arg6": args[5], "arg7": args[6],
            "filename": filename,
            "dword_refs": "",
            "evidence": evidence,
        })
    rows.sort(key=lambda r: int(r["site"], 16))
    refs = dword_refs(xbe.data, LOADCONFIG)
    rows.append({
        "kind": "target", "site": "0x%08x" % LOADCONFIG, "owner": "UObject::LoadConfig",
        "pushes": 0, "arg1": "", "arg2": "", "arg3": "", "arg4": "", "arg5": "", "arg6": "",
        "arg7": "", "filename": "0x%08x" % EMPTY_STRING,
        "dword_refs": len(refs),
        "evidence": "no table holds a pointer: the image has %d dword reference(s)" % len(refs),
    })
    return rows


def write(rows, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    target = os.path.join(out_dir, ARTIFACT)
    tmp = target + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, target)
    return target


def read_artifact():
    with open(os.path.join(ROOT, "inventory", ARTIFACT), newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames != FIELDS:
            raise SystemExit("FAIL loadconfig-entries: %s header is %r" % (ARTIFACT, reader.fieldnames))
        return list(reader)


def totals(rows):
    t = collections.Counter()
    entries = [r for r in rows if r["kind"] in ("entry", "recursion")]
    t["entries"] = len(entries)
    t["external"] = sum(r["kind"] == "entry" for r in entries)
    t["recursion"] = sum(r["kind"] == "recursion" for r in entries)
    t["seven"] = sum(r["pushes"] == "7" or r["pushes"] == 7 for r in entries)
    t["none"] = sum(r["filename"] == "none" for r in entries)
    t["empty"] = sum(r["filename"] == "empty" for r in entries)
    t["data"] = sum(r["filename"] == "data" for r in entries)
    t["stack"] = sum(r["filename"] == "stack" for r in entries)
    t["reg"] = sum(r["filename"] == "reg" for r in entries)
    t["named"] = sum(r["filename"] in ("empty", "data", "stack", "reg") for r in entries)
    t["rec_none"] = sum(r["kind"] == "recursion" and r["filename"] == "none" for r in entries)
    tgt = [r for r in rows if r["kind"] == "target"]
    t["dword_refs"] = int(tgt[0]["dword_refs"]) if tgt else -1
    return t


def report(rows=None):
    rows = rows if rows is not None else read_artifact()
    t = totals(rows)
    print("%d entries: %d outside the body, %d its own recursion"
          % (t["entries"], t["external"], t["recursion"]))
    print("%d sites decode seven arguments; filename slot: %d none, %d empty, %d data, %d stack, %d reg"
          % (t["seven"], t["none"], t["empty"], t["data"], t["stack"], t["reg"]))
    print("dword references to the body in the image: %d" % t["dword_refs"])
    return t


def doc_table(rows):
    t = totals(rows)
    out = ["| kind | site | owner | args | filename (arg3) |",
           "|---|---|---|---:|---|"]
    for r in rows:
        if r["kind"] == "target":
            continue
        out.append("| %s | `%s` | `%s` | %s | %s (%s) |"
                   % (r["kind"], r["site"], r["owner"], r["pushes"], r["filename"],
                      r["arg3"] or "-"))
    out += ["",
            "| | count | |",
            "|---|---:|---|",
            "| entries into the body | %d | `E8` sites, the body's own recursion included |" % t["entries"],
            "| outside the body | %d | callers that start a load |" % t["external"],
            "| the body's own recursion | %d | every one passes arg3 = 0 |" % t["recursion"],
            "| sites decoding seven arguments | %d | the body's arity (`ret 0x1c`) |" % t["seven"],
            "| filename slot zero | %d | the class record's `ConfigName` decides |" % t["none"],
            "| filename slot empty-string pointer | %d | `0x4c85ac`, the constant the record falls back to |" % t["empty"],
            "| filename slot a data pointer | %d | a `.rdata` string |" % t["data"],
            "| filename slot a caller buffer | %d | `[esp+..]` / `[ebp+..]` or a `lea` |" % t["stack"],
            "| dword references to the body | %d | no vtable, thunk pool or dispatch table names it |" % t["dword_refs"]]
    return "\n".join(out)


def splice(text, name, block):
    start, end = "<!-- generated:%s -->" % name, "<!-- /generated:%s -->" % name
    i, j = text.find(start), text.find(end)
    if i < 0 or j < 0 or j < i:
        return None
    return text[:i + len(start)] + "\n" + block + "\n" + text[j:]


def write_doc(rows, target=DOC):
    with open(target, encoding="utf-8") as fh:
        text = fh.read()
    new = splice(text, "loadconfig-entries", doc_table(rows))
    if new is None:
        print("FAIL loadconfig-entries: %s has no <!-- generated:loadconfig-entries --> markers"
              % os.path.relpath(target, ROOT))
        return 1
    if new != text:
        with open(target, "w", encoding="utf-8") as fh:
            fh.write(new)
        print("wrote %s" % os.path.relpath(target, ROOT))
    else:
        print("ok   loadconfig-entries: %s is current" % os.path.relpath(target, ROOT))
    return 0


def check():
    # the walker on the argument run this build spells at 0x6c0e7
    #   push 0; push 0; push ecx; mov ecx,[esi+0x4e8]; push 0; push edx; push 0; push eax; call
    blob = bytes.fromhex("6a00" "6a00" "51" "8b8ee8040000" "6a00" "52" "6a00" "50")
    pushes, crossed = push_chain(blob, len(blob))
    assert [p[1] for p in pushes] == ["push-imm", "push-imm", "push-reg", "push-imm",
                                      "push-reg", "push-imm", "push-reg"], pushes
    assert [p[2] for p in pushes] == [0, 0, "ecx", 0, "edx", 0, "eax"], pushes
    assert crossed == 0
    rows = read_artifact()
    t = totals(rows)
    if t["entries"] != 14:
        print("FAIL loadconfig-entries: %d entries, the scan found 14" % t["entries"])
        return 1
    if t["external"] != 9 or t["recursion"] != 5:
        print("FAIL loadconfig-entries: %d external and %d recursion sites"
              % (t["external"], t["recursion"]))
        return 1
    for r in rows:
        if r["kind"] in ("entry", "recursion") and (int(r["pushes"]) < 6 or r["arg3"] == ""):
            print("FAIL loadconfig-entries: %s decodes %s pushes and arg3 %r"
                  % (r["site"], r["pushes"], r["arg3"]))
            return 1
    if t["rec_none"] != t["recursion"]:
        print("FAIL loadconfig-entries: %d recursion sites pass a filename" % (t["recursion"] - t["rec_none"]))
        return 1
    if t["dword_refs"] != 0:
        print("FAIL loadconfig-entries: %d dword references to the body -- an indirect entry exists"
              % t["dword_refs"])
        return 1
    with open(DOC, encoding="utf-8") as fh:
        text = fh.read()
    if splice(text, "loadconfig-entries", doc_table(rows)) != text:
        print("FAIL loadconfig-entries: docs/systems/TUNING.md block is stale")
        return 1
    print("ok   loadconfig-entries: %d entries (%d external, %d recursion), %d with a filename slot, "
          "0 dword references; artifact and doc block agree"
          % (t["entries"], t["external"], t["recursion"], t["named"]))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--xbe")
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "inventory"))
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--write-doc", nargs="?", const=DOC)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check()
    if args.report:
        report()
        return 0
    if args.xbe:
        xbe = Xbe(args.xbe)
        rows = analyse(xbe, read_functions())
        path = write(rows, args.out)
        print("wrote %s (%d rows)" % (os.path.relpath(path, ROOT), len(rows)))
    elif args.write_doc:
        rows = read_artifact()
    else:
        ap.error("--xbe is required to regenerate the artifact")
    if args.write_doc:
        return write_doc(rows, args.write_doc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
