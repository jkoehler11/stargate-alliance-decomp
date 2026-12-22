#!/usr/bin/env python3
"""The config cache's vtable: the 21 methods a config read goes through, and their arities.

PLAN 2.5aa found that the object at `[0x005fbed4]` runs on a 21-entry vtable at `0x004d0ec8`,
installed by its own constructors (`mov [esi],0x4d0ec8` at `0x27c63` and `0x2a1cf`), and that
slot 4 is the per-file query `FConfigCacheIni_GetString(section, out, ?, key, filename)` (`ret 0x14`). A
virtual call is `call [reg+slot*4]`, so an address census cannot list its callers -- but the
*interface* is readable from the image alone: how many arguments each slot's body pops, whether it
reaches the file reader, and whether anything outside the vtable calls it at all.

This tool reads each slot's body and writes one row per slot:

* **extent** -- the body's own end, taken from the first run of two or more `0xCC`, never from the
  symbol map's size: the map's row for `0x6a260` says 110 bytes for a 5,479-byte body (the map
  splits that body at `0x6a2ce`), so a size-bounded read stops in the middle of the code and then
  reads the *next* function's return as this one's.
* **arity** -- the last terminating return before the body ends, `ret imm16` (`c2 xx xx`) divided by
  four. The first return in a window is not the body's own: an early-exit path returns long before
  the epilogue, and a window that overruns the pad picks up the next body's `ret 4` as this one's.
* **reader** -- the body calls `FUN_000287d0` (`E8 rel32`), the name -> parsed-file record reader.
  A slot that reaches it is a method that *opens a file by name*; a slot that does not cannot.
* **calls** -- `E8 rel32` sites inside the body, a size-free measure of how much the slot delegates.
* **callers** -- `E8 rel32` sites that target the body from elsewhere in `.text`, so a slot reached
  only through the vtable is visibly unreached by direct call. Slot 4's single `E8` caller is the
  `cache.ini` reader (`0x14b574`).

    python3 tools/tweak-cache-slots.py --xbe $(SG1_DUMP)/default.xbe -o inventory
    python3 tools/tweak-cache-slots.py --report
    python3 tools/tweak-cache-slots.py --write-doc docs/systems/TUNING.md
    python3 tools/tweak-cache-slots.py --check      # artifact + doc block, no dump, writes nothing

Addresses, arities and flags only: no game data.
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

DOC = os.path.join(ROOT, "docs", "systems", "TUNING.md")
ARTIFACT = "tweak_cache_slots.csv"
FIELDS = ["slot", "offset", "target", "name", "map_size", "extent", "arity", "reader", "calls",
          "e8_callers", "dword_refs", "evidence"]

VTABLE = 0x004D0EC8
SLOTS = 21
CACHE = 0x005FBED4          # the singleton the vtable belongs to
READER = 0x000287D0         # name -> parsed file record
CAP = 0x2000                # no body in this block is longer than 8 KB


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
    lo, hi, best = 0, len(functions) - 1, None
    while lo <= hi:
        mid = (lo + hi) // 2
        if functions[mid][0] <= va:
            best = functions[mid]
            lo = mid + 1
        else:
            hi = mid - 1
    if best and best[0] <= va < best[0] + max(best[2], 1):
        return best
    return None


def text_section(xbe):
    for sec in xbe.sections:
        if sec.name == ".text":
            return sec
    raise SystemExit("FAIL tweak-cache-slots: no .text section")


def body_end(body):
    """The first run of two or more `0xCC` bounds the body; `None` when the cap ends it first."""
    for i in range(len(body) - 1):
        if body[i] == 0xCC and body[i + 1] == 0xCC:
            return i
    return None


def arity_of(body):
    """The last terminating return in the body, as an argument count.

    `c2 imm16` pops `imm` bytes, so `imm / 4` arguments; this block spells a no-argument return
    both `c3` and `c2 00 00`, and both are 0. `None` when the body holds no terminator at all,
    which the artifact keeps as `unread` rather than as "takes nothing".
    """
    end = body_end(body)
    window = body if end is None else body[:end]
    last = None
    for i in range(len(window)):
        if window[i] == 0xC3:
            last = 0
        elif window[i] == 0xC2 and i + 3 <= len(window):
            imm = struct.unpack_from("<H", window, i + 1)[0]
            last = imm // 4
    return last


def e8_sites(blob, base, target):
    """Direct `E8 rel32` sites that land on `target`, scanned over the whole code section."""
    hits = []
    for i in range(len(blob) - 5):
        if blob[i] != 0xE8:
            continue
        rel = struct.unpack_from("<i", blob, i + 1)[0]
        if base + i + 5 + rel == target:
            hits.append(base + i)
    return hits


def body_calls(body):
    """`E8` sites inside the body (count only: the addresses are another tool's question)."""
    n = 0
    for i in range(len(body) - 5):
        if body[i] == 0xE8:
            n += 1
    return n


def dword_refs(blob, base, target):
    packed = struct.pack("<I", target)
    hits, i = [], blob.find(packed)
    while i >= 0:
        hits.append(base + i)
        i = blob.find(packed, i + 1)
    return hits


def analyse(xbe):
    functions = read_functions()
    sec = text_section(xbe)
    blob = xbe.data[sec.foff:sec.foff + sec.fsize]
    rows = []
    for slot in range(SLOTS):
        raw = xbe.read_va(VTABLE + 4 * slot, 4)
        if len(raw) < 4:
            raise SystemExit("FAIL tweak-cache-slots: vtable truncated at slot %d" % slot)
        target = struct.unpack("<I", raw)[0]
        row = owner(functions, target)
        name = row[1] if row and row[0] == target else "FUN_%08x" % target
        size = row[2] if row and row[0] == target else 0
        body = xbe.read_va(target, CAP)
        end = body_end(body)
        # the map's size wins when it has one: two bodies can abut with no pad between them, and
        # then the first cc run belongs to the function after this one (0x27f20 ends at 0x27f7d,
        # 0x27f80 begins at once, and the next pad is at 0x27fa2).
        extent = size if size else (end if end is not None else len(body))
        if end is not None and end < extent:
            extent = end
        body = body[:extent]
        arity = arity_of(body)
        reader = False
        for i in range(len(body) - 5):
            if body[i] == 0xE8 and target + i + 5 + struct.unpack_from("<i", body, i + 1)[0] == READER:
                reader = True
                break
        rows.append({"slot": slot, "offset": "0x%02x" % (4 * slot), "target": "0x%08x" % target,
                     "name": name, "map_size": size, "extent": extent,
                     "arity": "" if arity is None else arity,
                     "reader": "yes" if reader else "no", "calls": body_calls(body),
                     "e8_callers": len(e8_sites(blob, sec.va, target)),
                     "dword_refs": len(dword_refs(blob, sec.va, target)),
                     "evidence": "cc-run" if end is not None else "cap"})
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
            raise SystemExit("FAIL tweak-cache-slots: %s header is %r" % (ARTIFACT, reader.fieldnames))
        return list(reader)


def totals(rows):
    t = collections.Counter()
    t["slots"] = len(rows)
    t["reader"] = sum(r["reader"] == "yes" for r in rows)
    t["named"] = sum(not r["name"].startswith("FUN_") for r in rows)
    t["direct"] = sum(int(r["e8_callers"]) > 0 for r in rows)
    t["vtable_only"] = sum(int(r["e8_callers"]) == 0 for r in rows)
    t["unread"] = sum(r["arity"] == "" for r in rows)
    t["five"] = sum(r["arity"] == "5" for r in rows)
    t["unmapped"] = sum(not int(r["map_size"]) for r in rows)
    t["zero"] = sum(r["arity"] == "0" for r in rows)
    return t


def report(rows=None):
    rows = rows if rows is not None else read_artifact()
    t = totals(rows)
    print("%d slots: %d reach the file reader, %d named in the map, %d unread arity"
          % (t["slots"], t["reader"], t["named"], t["unread"]))
    print("%d slots have a direct E8 caller, %d are dispatched only through the vtable"
          % (t["direct"], t["vtable_only"]))
    print("%d slots have no map row at all" % t["unmapped"])
    return t


def doc_table(rows):
    t = totals(rows)
    out = ["| slot | +disp | target | name | map size | body | args | opens a file | calls | E8 callers |",
           "|---:|---:|---|---|---:|---:|---:|:---:|---:|---:|"]
    for r in rows:
        out.append("| %s | `%s` | `%s` | `%s` | %s | %s | %s | %s | %s | %s |"
                   % (r["slot"], r["offset"], r["target"], r["name"], r["map_size"] or "-",
                      r["extent"], r["arity"] if r["arity"] != "" else "unread",
                      r["reader"], r["calls"], r["e8_callers"]))
    out += ["",
            "| | count | |",
            "|---|---:|---|",
            "| slots | %d | the vtable at `0x4d0ec8` |" % t["slots"],
            "| reach the name -> file reader | %d | `FUN_000287d0`, so these take a filename |" % t["reader"],
            "| five-argument bodies | %d | the query's arity (`ret 0x14`) |" % t["five"],
            "| no-argument bodies | %d | `ret` / `ret 0` |" % t["zero"],
            "| reached by a direct `E8` call | %d | %d are dispatched only through the vtable |"
            % (t["direct"], t["vtable_only"]),
            "| bodies the map has no row for | %d | the `cc cc` pad bounds those |" % t["unmapped"]]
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
    new = splice(text, "tweak-cache", doc_table(rows))
    if new is None:
        print("FAIL tweak-cache-slots: %s has no <!-- generated:tweak-cache --> markers"
              % os.path.relpath(target, ROOT))
        return 1
    if new != text:
        with open(target, "w", encoding="utf-8") as fh:
            fh.write(new)
        print("wrote %s" % os.path.relpath(target, ROOT))
    else:
        print("ok   tweak-cache-slots: %s is current" % os.path.relpath(target, ROOT))
    return 0


def check():
    """The decoder on synthetic bytes, then the committed artifact and the doc block. No dump."""
    assert arity_of(b"\x55\x8b\xec\xc2\x14\x00") == 5
    assert arity_of(b"\x55\xc3") == 0
    assert arity_of(b"\x55\x5d\xc2\x00\x00") == 0
    assert arity_of(b"\xcc\xcc") is None
    # an early return does not decide the arity; the epilogue does
    assert arity_of(b"\x74\x02\xc3\x5d\xc2\x0c\x00") == 3
    assert body_end(b"\x55\x5d\xc3\xcc\xcc\x00") == 3
    blob = b"\x00" * 10 + b"\xe8" + struct.pack("<i", 0x100 - 15) + b"\x00" * 8
    assert e8_sites(blob, 0, 0x100) == [10]
    assert dword_refs(struct.pack("<I", 0x1234), 0, 0x1234) == [0]
    rows = read_artifact()
    if len(rows) != SLOTS:
        print("FAIL tweak-cache-slots: %d rows, the vtable has %d slots" % (len(rows), SLOTS))
        return 1
    targets = [r["target"] for r in rows]
    if len(set(targets)) != len(targets):
        print("FAIL tweak-cache-slots: a target appears in two slots")
        return 1
    for r in rows:
        if r["arity"] not in ("", "0", "1", "2", "3", "4", "5", "6", "7"):
            print("FAIL tweak-cache-slots: slot %s arity %r" % (r["slot"], r["arity"]))
            return 1
        if int(r["extent"]) < 8:
            print("FAIL tweak-cache-slots: slot %s body is %s bytes" % (r["slot"], r["extent"]))
            return 1
        if int(r["map_size"]) and int(r["map_size"]) > int(r["extent"]) + 8:
            print("FAIL tweak-cache-slots: slot %s map row %s overruns a %s-byte body"
                  % (r["slot"], r["map_size"], r["extent"]))
            return 1
    four = [r for r in rows if r["slot"] == "4"][0]
    if four["arity"] != "5" or four["reader"] != "yes":
        print("FAIL tweak-cache-slots: slot 4 is not the 5-argument file query (%r, reader %r)"
              % (four["arity"], four["reader"]))
        return 1
    with open(DOC, encoding="utf-8") as fh:
        text = fh.read()
    if splice(text, "tweak-cache", doc_table(rows)) != text:
        print("FAIL tweak-cache-slots: docs/systems/TUNING.md block is stale")
        return 1
    t = totals(rows)
    print("ok   tweak-cache-slots: %d slots, %d open a file, %d vtable-only, %d unmapped; "
          "artifact and doc block agree" % (t["slots"], t["reader"], t["vtable_only"], t["unmapped"]))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--xbe")
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "inventory"))
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--write-doc", nargs="?", const=DOC, metavar="PATH")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check()
    if args.report:
        report()
        return 0
    if args.write_doc:
        return write_doc(read_artifact(), args.write_doc)
    if not args.xbe:
        ap.error("--xbe is required unless --check/--report/--write-doc")
    from xbe import Xbe
    rows = analyse(Xbe(args.xbe))
    target = write(rows, args.out)
    print("wrote %s (%d rows)" % (os.path.relpath(target, ROOT), len(rows)))
    report(rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
