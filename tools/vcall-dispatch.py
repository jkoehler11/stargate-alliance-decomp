#!/usr/bin/env python3
"""Every `.text` site that dispatches through displacement `+0x4c`/`+0x50` -- slots 19 and 20 (U8).

`inventory/class_table_slot_pairs.csv` settled *what is installed* in the two slots: `0x00020f00` (a one-byte
`ret`) twice in 327 of the 492 tables, and `0x000c4f60`/`0x000c6d00` in the 165 under `Actor`. It did not
settle *who calls them*, and that is the question U8 still carries. A virtual call is `FF /2` through a
register plus a fixed displacement, which is a byte pattern rather than a resolved call, so the census of
those sites is a `.text` scan and needs no guest:

    slot 19 -> [reg+19*4] = [reg+0x4c]
    slot 20 -> [reg+20*4] = [reg+0x50]

The displacement is **not unique to this table** -- any object with fields at those offsets produces the same
bytes -- so a row here is a *candidate* dispatch of the pair, not a proof. What the census does establish is
the population and its shape: how many sites, through which registers, inside which functions. A site that
sits inside a named engine body names the caller's role even when the receiver is untyped, which is the
useful half of the answer; the runtime half is a breakpoint on the two bodies
(`tools/vcall-stops.py` reads a `tools/xemu/bp-args.py` record into caller/receiver rows).

    python3 tools/vcall-dispatch.py --xbe $SG1_DUMP/default.xbe
    python3 tools/vcall-dispatch.py --xbe ... -o /tmp/x.csv
    python3 tools/vcall-dispatch.py --check        # synthetic bytes, no dump, writes nothing
    python3 tools/vcall-dispatch.py --check-doc    # the page's census block reproduces from the artifact
    python3 tools/vcall-dispatch.py --write-doc    # ... and is regenerated when it does not

**`--disp` reads the same grammar for another table offset, and slot 1 is where a field's own dispatcher
lives.** `--disp 0x4` lists every `call [reg+0x4]` site, which is how a class that vtable-dispatches a
member is reached at all: `UStaticMeshInstance`'s palette record is such a class object (vtable
`0x5181a8`, its head dword behind slot 1 at `0x001f24b0`), so a census of that slot is the only static
route to its consumer. It answers 302 sites in `.text` and **no** site whose receiver is loaded from
`+0x34` of an object, which is what retires the displacement and chain routes for that field.

    python3 tools/vcall-dispatch.py --xbe $SG1_DUMP/default.xbe --disp 0x4 -o /tmp/slot1.csv

Addresses and counts only: nothing here carries game data.
"""
import argparse
import csv
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from xbe import Xbe  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INVENTORY = os.path.join(REPO, "inventory")
FUNCTIONS = os.path.join(REPO, "symbols", "xbox_functions.csv")
OUT = os.path.join(INVENTORY, "vcall_dispatch_sites.csv")

# `call [reg+disp8]` and `call [reg+disp32]`: the six general registers, in modrm order.
REGISTERS = {0: "eax", 1: "ecx", 2: "edx", 3: "ebx", 5: "ebp", 6: "esi", 7: "edi"}
DISP8 = 0x40
DISP32 = 0x80
SLOTS = {0x4C: 19, 0x50: 20}
HEADER = ["site_va", "section", "slot", "disp", "reg", "function_va", "function"]

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from docblock import emit  # noqa: E402

DOC = os.path.join(REPO, "docs", "NATIVE_CLASS_TREE.md")
DOC_START = "<!-- generated:vcall-dispatch -->"
DOC_END = "<!-- /generated:vcall-dispatch -->"

# The class-tree page splits the named bodies a hit lands in by who wrote them: the build's own UE2 code
# carries a module prefix (`Core_`, `Engine_`, `IpDrv_`, `Gameplay_`, `Fire_`, `Gui_`, `stargate*`) or is a
# destructor, while the statically linked Microsoft libraries are C++-mangled or `_cdecl` names.  The split
# matters because only the first kind is the object layer the pair is supposed to belong to.
GAME_PREFIXES = ("Core_", "Native_", "Engine_", "IpDrv_", "Gameplay_", "Fire_", "Gui_", "Stargate", "dtor_")
SECTION_ORDER = (".text", ".data", ".rdata")


def load_functions(path):
    out = {}
    with open(path, newline="") as fh:
        for row in csv.DictReader(fh):
            try:
                va = int(row["address"], 0)
            except (KeyError, ValueError):
                continue
            try:
                size = int(row.get("size") or 0, 0)
            except ValueError:
                size = 0
            out[va] = (row.get("name") or "", size)
    return out


def resolve(va, functions):
    """(function_va, symbol): exact start, then containment in a sized body, then nearest below."""
    if va in functions:
        return va, functions[va][0]
    best = None
    for start, (name, size) in functions.items():
        if start <= va and size and va < start + size:
            if best is None or start > best[0]:
                best = (start, name)
    if best:
        return best
    below = None
    for start in functions:
        if start <= va and (below is None or start > below):
            below = start
    if below is None:
        return None, ""
    return below, functions[below][0] + "+0x%x" % (va - below)


def scan(blob, base, slots=SLOTS):
    """[(site_va, slot, disp, reg)] for every `FF /2` with a displacement in `slots`."""
    sites = []
    for i in range(len(blob) - 6):
        if blob[i] != 0xFF:
            continue
        modrm = blob[i + 1]
        # FF /2 is `call r/m32`: reg field 2, and only the [reg+disp] (no SIB) forms are a vtable index.
        if (modrm >> 3) & 7 != 2:
            continue
        top = modrm & 0xC0
        rm = modrm & 7
        if rm == 4 or rm not in REGISTERS:      # SIB / esp base: a stack frame, not an object
            continue
        if top == DISP8:
            disp = blob[i + 2]
        elif top == DISP32:
            disp = struct.unpack_from("<I", blob, i + 2)[0]
        else:
            continue
        if disp not in slots:
            continue
        sites.append((base + i, slots[disp], disp, REGISTERS[rm]))
    return sites


def layer(name):
    """`game` for the build's own code, `library` for a statically linked one, `unnamed` for `FUN_*`."""
    if not name or name.startswith("FUN_"):
        return "unnamed"
    return "game" if name.startswith(GAME_PREFIXES) else "library"


def load_sites(path):
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def render(rows):
    """The page's census block, from the committed `inventory/vcall_dispatch_sites.csv` alone."""
    def slot_counts(subset):
        return {s: sum(1 for r in subset if r["slot"] == s) for s in ("19", "20")}

    def named(subset):
        return [r for r in subset if layer(r["function"]) != "unnamed"]

    def bodies(subset):
        return len({r["function"] for r in subset})

    text_rows = [r for r in rows if r["section"] == ".text"]
    regs = {}
    for r in text_rows:
        regs[r["reg"]] = regs.get(r["reg"], 0) + 1
    order = [k for k in ("edx", "eax", "ecx", "edi", "ebx", "esi", "ebp") if regs.get(k)]
    order += sorted(k for k in regs if k not in order)
    by_reg = ", ".join("%s %d" % (k, regs[k]) for k in order)
    if not regs.get("ebp"):
        by_reg += " (never `ebp`)"
    ts = slot_counts(text_rows)
    game = named([r for r in text_rows if layer(r["function"]) == "game"])
    library = named([r for r in text_rows if layer(r["function"]) == "library"])
    all_text_named = named(text_rows)
    lines = ["| measurement | value |",
             "|---|---|",
             "| candidate sites, all sections | %d |" % len(rows),
             "| **`.text`, the game's own code** | **%d** |" % len(text_rows),
             "| … slot 19 (`+0x4c`) / slot 20 (`+0x50`) | %d / %d |" % (ts["19"], ts["20"]),
             "| … by register | %s |" % by_reg,
             "| … inside a named function | **%d, in %d bodies** |" % (len(all_text_named), bodies(all_text_named)),
             "| … of those, an object-layer body | %d, in %d bodies |" % (len(game), bodies(game)),
             "| … of those, a statically linked library body | **%d, in %d bodies** |"
             % (len(library), bodies(library)),
             "",
             "| section | sites | slot 19 | slot 20 |",
             "|---|---:|---:|---:|"]
    per = {}
    for r in rows:
        per.setdefault(r["section"], []).append(r)
    names = [s for s in SECTION_ORDER if s in per] + sorted(s for s in per if s not in SECTION_ORDER)
    for name in names:
        sc = slot_counts(per[name])
        lines.append("| `%s` | %d | %d | %d |" % (name, len(per[name]), sc["19"], sc["20"]))
    return "\n".join(lines)


def selftest():
    base = 0x1000
    blob = bytearray(b"\x90" * 64)
    # call [ecx+0x4c]   -> slot 19, displacement form
    blob[8:11] = b"\xff\x51\x4c"
    # call [esi+0x50] (disp32) -> slot 20
    blob[16:22] = b"\xff\x96\x50\x00\x00\x00"
    # call [eax+0x2c] -> not a slot, and `call [esp+0x4c]` (SIB) must not count either
    blob[24:27] = b"\xff\x50\x2c"
    blob[32:35] = b"\xff\x54\x24\x4c"
    sites = scan(bytes(blob), base)
    assert [(s[0], s[1], s[3]) for s in sites] == [(base + 8, 19, "ecx"), (base + 16, 20, "esi")], sites
    # `--disp 4` reads the same grammar for another table offset: `call [edx+0x4]` is slot 1, and the
    # slot-19 site in the same bytes must not come back under it.
    blob[48:50] = b"\xff\x52\x04"
    one = scan(bytes(blob), base, {0x4: 1})
    assert [(s[0], s[1], s[2], s[3]) for s in one] == [(base + 48, 1, 0x4, "edx")], one
    functions = {base + 4: ("FUN_00001004", 0x40)}
    assert resolve(base + 8, functions) == (base + 4, "FUN_00001004")
    assert resolve(base + 100, functions)[1].startswith("FUN_00001004+0x")
    # The page's block is built from rows, not from the image: three rows -- one dropped call in the engine,
    # one library body, one unnamed -- assert the register line, the object-layer/library split and the
    # per-section table at once.
    rows = [
        {"site_va": "0x1000", "section": ".text", "slot": "19", "disp": "0x4c", "reg": "ecx",
         "function_va": "0x0ff0", "function": "Core_UnObjBas"},
        {"site_va": "0x2000", "section": ".text", "slot": "20", "disp": "0x50", "reg": "edx",
         "function_va": "0x1ff0", "function": "_prvExEBlockHypProcess"},
        {"site_va": "0x3000", "section": ".text", "slot": "20", "disp": "0x50", "reg": "edx",
         "function_va": "0x2ff0", "function": "FUN_00002ff0"},
        {"site_va": "0x4000", "section": "D3DX", "slot": "20", "disp": "0x50", "reg": "ecx",
         "function_va": "0x3ff0", "function": "?LoadJPG@CD3DXImage@@AAEJPBXK@Z"},
        {"site_va": "0x5000", "section": ".rdata", "slot": "19", "disp": "0x4c", "reg": "eax",
         "function_va": "0x4ff0", "function": "Core_UnObj"},
    ]
    block = render(rows)
    assert "| candidate sites, all sections | 5 |" in block, block
    assert "| **`.text`, the game's own code** | **3** |" in block, block
    assert "| … inside a named function | **2, in 2 bodies** |" in block, block
    assert "| … of those, an object-layer body | 1, in 1 bodies |" in block, block
    assert "| … of those, a statically linked library body | **1, in 1 bodies** |" in block, block
    assert "edx 2, ecx 1 (never `ebp`)" in block, block
    assert "| `D3DX` | 1 | 0 | 1 |" in block, block
    assert "| `FUN_00002ff0`" not in block, block
    print("selftest ok: two sites, displacement and SIB forms both classified; the block split")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xbe")
    ap.add_argument("-o", "--out", default=OUT)
    ap.add_argument("--functions", default=FUNCTIONS)
    ap.add_argument("--check", action="store_true", help="synthetic self-test; no dump, writes nothing")
    ap.add_argument("--disp", help="read another table offset instead of slots 19/20, as 0x4; "
                                   "the value is the slot number (disp / 4)")
    ap.add_argument("--write-doc", nargs="?", const=DOC, default=None,
                    help="render the generated census block into this page (%s)" % DOC)
    ap.add_argument("--check-doc", nargs="?", const=DOC, default=None,
                    help="recompute the census block from the committed artifact and fail if the page disagrees")
    args = ap.parse_args()
    if args.check:
        selftest()
        return 0
    if args.write_doc or args.check_doc:
        page = args.write_doc or args.check_doc
        rows = load_sites(args.out)
        return emit(page, render(rows), DOC_START, DOC_END, bool(args.write_doc), "vcall-dispatch")
    if not args.xbe:
        ap.error("--xbe is required unless --check")
    slots = SLOTS
    if args.disp:
        disp = int(args.disp, 0)
        if disp <= 0 or disp % 4:
            ap.error("--disp is a slot's byte offset, a multiple of four")
        slots = {disp: disp // 4}
    xbe = Xbe(args.xbe)
    functions = load_functions(args.functions) if os.path.exists(args.functions) else {}
    rows = []
    for section in xbe.sections:
        if not section.executable:
            continue
        try:
            blob = xbe.read_va(section.va, section.vsize)
        except (KeyError, IndexError):
            continue
        for site, slot, disp, reg in scan(blob, section.va, slots):
            fva, name = resolve(site, functions)
            rows.append({"site_va": "0x%08x" % site, "section": section.name, "slot": slot,
                         "disp": "0x%02x" % disp, "reg": reg,
                         "function_va": "0x%08x" % fva if fva is not None else "", "function": name})
    rows.sort(key=lambda r: (r["slot"], r["site_va"]))
    with open(args.out, "w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=HEADER, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    def summarise(label, subset):
        by_slot = {}
        by_reg = {}
        named = {}
        for row in subset:
            by_slot[row["slot"]] = by_slot.get(row["slot"], 0) + 1
            by_reg[row["reg"]] = by_reg.get(row["reg"], 0) + 1
            if not row["function"].startswith("FUN_"):
                named[row["function"]] = named.get(row["function"], 0) + 1
        print("%s: %d site(s) -- %s" % (label, len(subset),
                                        ", ".join("slot %s %d" % (k, v) for k, v in sorted(by_slot.items()))))
        print("  by register: " + ", ".join("%s %d" % (k, v) for k, v in sorted(by_reg.items())))
        print("  %d inside a named function, %d distinct" % (sum(named.values()), len(named)))
        for name, n in sorted(named.items(), key=lambda kv: (-kv[1], kv[0])):
            print("    %-40s %d" % (name, n))

    sections = {}
    for row in rows:
        sections[row["section"]] = sections.get(row["section"], 0) + 1
    print("%d site(s) in %d executable section(s)" % (len(rows), len(sections)))
    print("  per section: " + ", ".join("%s %d" % (k, v) for k, v in sorted(sections.items())))
    # The engine's own code is `.text`; the six library sections (D3DX, XONLINE, XNET, XGRPH, XPP, D3D) are
    # statically linked Microsoft code whose `+0x50` is a field of some library struct, never slot 20 of a
    # `UClass` table.  `.data` and `.rdata` carry a few hits of their own and are counted apart --
    # "everything that is not `.text`" is not "the libraries", and the page read it that way once.
    summarise("game code (.text)", [r for r in rows if r["section"] == ".text"])
    summarise("statically linked libraries",
              [r for r in rows if r["section"] not in (".text", ".data", ".rdata")])
    summarise(".data / .rdata (flagged executable)",
              [r for r in rows if r["section"] in (".data", ".rdata")])
    print("wrote %s" % args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
