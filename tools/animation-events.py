#!/usr/bin/env python3
"""The animation completion pair: where the image dispatches `AnimEnd` and `LIPSincAnimEnd`.

`docs/systems/ANIMATION.md` could not answer which body fires a channel's completion. The earlier
bundle measured that no instruction loads either name *literal* (`0x004dbcc4`, `0x004db840`); this
one shows what does happen: the startup body builds both `FName`s once (`tools/load-binding.py`,
`inventory/fname_globals.csv`), and the events are reached two ways.

* **A class-table slot.** The `AActor` table stores a dispatch thunk at slot 58 (`+0xe8`, `AnimEnd`)
  and slot 59 (`+0xec`, `LIPSincAnimEnd`), and the `Actor`-derived tables inherit them. `APawn`
  overrides slot 59. A thunk is the whole dispatch: read the `FName` global, resolve it with
  `FindFunctionChecked` (`0x00062ff0`, failure text `Failed to find function %s in %s`), and
  `ProcessEvent` through the receiver's vtable `+0x10`.
* **A direct helper.** `0x000c3c80` does the same three steps for `AnimEnd` without owning a slot;
  `FUN_001951e0` calls it at `0x00195270`.

So the artifact carries two kinds of row: one per `(event, slot, target)` a class table stores, with
how many tables store it, and one per instruction that reads or writes either `FName` global.
`--check` validates it without the dump: the globals against `inventory/fname_globals.csv`, every
slot target against `symbols/xbox_functions.csv`, every reader site against the body that contains
it, and -- the rule that makes the two halves one measurement -- every slot target must also appear
as a reader of that same event's global.

    python3 tools/animation-events.py --xbe DUMP/.../default.xbe -o inventory
    python3 tools/animation-events.py --report
    python3 tools/animation-events.py --check        # dump-free (`tool-check-contract`, `make ci`)

Body bytes are never committed; the artifact carries addresses, slot numbers and access kinds only.
"""
import argparse
import csv
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

ARTIFACT = os.path.join(ROOT, "inventory", "animation_event_sites.csv")
FNAME_CSV = os.path.join(ROOT, "inventory", "fname_globals.csv")
TABLES_CSV = os.path.join(ROOT, "inventory", "xbe_class_tables.csv")
NAMES_CSV = os.path.join(ROOT, "inventory", "xbe_class_table_names.csv")
SYMBOLS_CSV = os.path.join(ROOT, "symbols", "xbox_functions.csv")
FIELDS = ["name", "kind", "class", "table_va", "slot", "offset", "site", "function",
          "target", "target_size", "detail"]

EVENTS = ("AnimEnd", "LIPSincAnimEnd")

# Every instruction form that names an absolute dword. A read is what a dispatcher does; the write is
# the startup body caching the FName, and it is reported so the census cannot drop the one site that
# would make a reader look like a writer.
ACCESS = {b"\xa1": "read-eax", b"\x8b\x05": "read-eax", b"\x8b\x0d": "read-ecx",
          b"\x8b\x15": "read-edx", b"\x8b\x1d": "read-ebx", b"\x8b\x35": "read-esi",
          b"\x8b\x3d": "read-edi", b"\xff\x35": "push", b"\xff\x15": "call-indirect",
          b"\x89\x05": "store-eax", b"\xa3": "store-eax"}
LENGTHS = {b"\xa1": 1, b"\x8b\x05": 2, b"\x8b\x0d": 2, b"\x8b\x15": 2, b"\x8b\x1d": 2,
           b"\x8b\x35": 2, b"\x8b\x3d": 2, b"\xff\x35": 2, b"\xff\x15": 2, b"\x89\x05": 2,
           b"\xa3": 1}


def rows(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def symbols():
    return {int(r["address"], 16): (int(r["size"]), r["name"]) for r in rows(SYMBOLS_CSV)}


def function_of(syms, va):
    """`(start, size, name)` of the body holding `va`, or None.

    A scan produces offsets, and an offset alone is not evidence: a site outside every body is an
    operand byte inside another instruction. Only a site the map can place is reported.
    """
    for start, (size, name) in syms.items():
        if start <= va < start + size:
            return start, size, name
    return None


def code_sections(xbe):
    return [s for s in xbe.sections if s.executable]


def read_global_sites(xbe, glob):
    """Every `(site, kind)` that names `glob` as an absolute operand, in an executable section."""
    out = []
    for sec in code_sections(xbe):
        blob = xbe.data[sec.foff:sec.foff + sec.fsize]
        for i in range(len(blob) - 5):
            for pat, kind in ACCESS.items():
                n = LENGTHS[pat]
                if blob[i:i + n] != pat:
                    continue
                if struct.unpack_from("<I", blob, i + n)[0] == glob:
                    out.append((sec.va + i, kind))
    return out


def globals_of(name):
    for r in rows(FNAME_CSV):
        if r["name"] == name:
            return int(r["global_va"], 16), int(r["literal_va"], 16)
    sys.exit("inventory/fname_globals.csv has no %s" % name)


def tables():
    return [(int(r["table_va"], 16), int(r["slots"])) for r in rows(TABLES_CSV)]


def table_names():
    return {int(r["table_va"], 16): r["class"] for r in rows(NAMES_CSV)}


def measure(xbe_path):
    from xbe import Xbe
    xbe = Xbe(xbe_path)
    syms = symbols()
    tabs = tables()
    cls = table_names()
    out = []
    for name in EVENTS:
        glob, _literal = globals_of(name)
        readers = []
        for site, kind in read_global_sites(xbe, glob):
            fn = function_of(syms, site)
            if fn is not None:
                readers.append((site, fn, kind))
        # Slot rows: one per class table, so the class each body is stored for is the row's own
        # name. A table entry that stores a body the census only saw *writing* the FName is the
        # startup body itself, not a dispatcher, and is not a slot row.
        dispatchers = sorted({fn[0] for _s, fn, k in readers if k.startswith("read")})
        for table_va, count in tabs:
            for index in range(count):
                va = struct.unpack("<I", xbe.read_va(table_va + 4 * index, 4))[0]
                if va not in dispatchers:
                    continue
                size = syms[va][0] if va in syms else 0
                out.append({"name": name, "kind": "slot", "class": cls.get(table_va, "?"),
                            "table_va": "0x%08x" % table_va, "slot": str(index),
                            "offset": "0x%02x" % (index * 4), "site": "", "function": "",
                            "target": "0x%08x" % va, "target_size": str(size),
                            "detail": "class table at 0x%08x" % table_va})
        for site, fn, kind in sorted(readers):
            out.append({"name": name, "kind": kind, "class": "", "table_va": "", "slot": "",
                        "offset": "", "site": "0x%08x" % site, "function": fn[2], "target": "",
                        "target_size": "", "detail": "%s of the %s global" % (kind, name)})
    return out


def check(path=ARTIFACT):
    syms = symbols()
    have = rows(path)
    if not have:
        sys.exit("FAIL animation-events: %s is empty" % os.path.relpath(path, ROOT))
    if list(have[0].keys()) != FIELDS:
        sys.exit("FAIL animation-events: columns are %s" % (list(have[0].keys()),))
    named = {r["name"] for r in rows(FNAME_CSV)}
    for event in EVENTS:
        if event not in named:
            sys.exit("FAIL animation-events: fname_globals.csv has no %s" % event)
    slot_rows = {e: 0 for e in EVENTS}
    read_rows = {e: 0 for e in EVENTS}
    for r in have:
        if r["name"] not in EVENTS:
            sys.exit("FAIL animation-events: unknown event %s" % r["name"])
        if r["kind"] == "slot":
            slot_rows[r["name"]] += 1
            target = int(r["target"], 16)
            if target not in syms:
                sys.exit("FAIL animation-events: %s slot target %s is not a body in the symbol map"
                         % (r["name"], r["target"]))
            if str(syms[target][0]) != r["target_size"]:
                sys.exit("FAIL animation-events: %s records %s B for %s, the map says %d"
                         % (r["name"], r["target_size"], r["target"], syms[target][0]))
            slot = int(r["slot"])
            if r["offset"] != "0x%02x" % (slot * 4):
                sys.exit("FAIL animation-events: %s slot %d records offset %s" % (r["name"], slot, r["offset"]))
            if int(r["table_va"], 16) not in {t for t, _n in tables()}:
                sys.exit("FAIL animation-events: %s slot %s names table %s, not in xbe_class_tables.csv"
                         % (r["name"], r["slot"], r["table_va"]))
        elif r["kind"] in set(ACCESS.values()):
            read_rows[r["name"]] += 1
            fn = function_of(syms, int(r["site"], 16))
            if fn is None or fn[2] != r["function"]:
                sys.exit("FAIL animation-events: %s site %s is not inside %s by the symbol map"
                         % (r["name"], r["site"], r["function"]))
        else:
            sys.exit("FAIL animation-events: unknown kind %s" % r["kind"])
    for event in EVENTS:
        if not slot_rows[event]:
            sys.exit("FAIL animation-events: no class-table slot stores a %s dispatcher" % event)
        if not read_rows[event]:
            sys.exit("FAIL animation-events: no site reads the %s FName global" % event)
    # The two halves are one measurement: a slot target must itself read that event's global.
    readers = {r["function"] for r in have if r["kind"] != "slot"}
    for r in have:
        if r["kind"] != "slot":
            continue
        name = syms[int(r["target"], 16)][1]
        if name not in readers:
            sys.exit("FAIL animation-events: %s slot target %s (%s) has no reader row"
                     % (r["name"], r["target"], name))
    print("animation-events: %d rows; AnimEnd %d slot target(s), LIPSincAnimEnd %d; both have readers"
          % (len(have), slot_rows["AnimEnd"], slot_rows["LIPSincAnimEnd"]))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--xbe")
    ap.add_argument("-o", "--out-dir")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check()
    if args.report:
        check(ARTIFACT)
        for r in rows(ARTIFACT):
            print("%-14s %-5s %-4s %-6s %-10s %-12s %-34s %s"
                  % (r["name"], r["kind"], r["slot"] or "-", r["offset"] or "-",
                     r["site"] or "-", r["target"] or "-", r["function"] or "-", r["detail"]))
        return 0
    if not args.xbe:
        ap.error("--xbe is required to measure (or --check / --report)")
    out = measure(args.xbe)
    target = os.path.join(args.out_dir, "animation_event_sites.csv") if args.out_dir else ARTIFACT
    with open(target, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(out)
    print("wrote %s: %d rows" % (os.path.relpath(target, ROOT), len(out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
