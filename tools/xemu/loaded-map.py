#!/usr/bin/env python3
"""Name the map a running guest has loaded, read out of its memory.

A frame cannot say which map it shows, and the map page takes one pad press for two when the guest is slow, so "the 41st
entry" is not known to be `M15C` until something in the guest says so. The object array does: a loaded map is a `Level`
object, and the package it lies in has the name of the map file.

    drive.py ... --step=ram=ram.bin
    python3 tools/xemu/loaded-map.py --ram ram.bin      # MainMenu M15C

It reads a whole-RAM dump, because the same walk over the GDB stub takes two minutes. `Entry` is always loaded behind the
real map and is not printed. `MainMenu` can still be there after a map has replaced it, so the question to ask is whether
the wanted map is in the list. Exit 1 when no level but `Entry` is there. A dump is game data: delete it after the read.
"""
import argparse
import importlib.util
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LEVEL = 0x0050E8B0          # the class table of ULevel (inventory/xbe_class_table_names.csv)
OUTER_OFF, NAME_OFF = 0x18, 0x20
OBJECTS = 0x006C21B0
NAMES = 0x006BE0D8
CR3 = 0xF000                # measured, docs/XEMU.md
PAGE = 0x1000


def load(name):
    spec = importlib.util.spec_from_file_location("xemu_" + name, os.path.join(HERE, name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Dump:
    """A physical RAM dump read by linear address."""

    def __init__(self, blob, cr3=CR3):
        self.blob, self.cr3 = blob, cr3

    def physical(self, va):
        pde = struct.unpack_from("<I", self.blob, self.cr3 + (va >> 22) * 4)[0]
        if not pde & 1:
            raise IOError("%#x is not mapped" % va)
        if pde & 0x80:
            return (pde & 0xFFC00000) | (va & 0x3FFFFF)
        pte = struct.unpack_from("<I", self.blob, (pde & 0xFFFFF000) + ((va >> 12) & 0x3FF) * 4)[0]
        if not pte & 1:
            raise IOError("%#x is not mapped" % va)
        return (pte & 0xFFFFF000) | (va & 0xFFF)

    def read(self, va, size):
        out = b""
        while len(out) < size:
            at = va + len(out)
            pa, want = self.physical(at), min(size - len(out), PAGE - at % PAGE)
            if pa + want > len(self.blob):
                raise IOError("%#x lies outside the dump" % at)
            out += self.blob[pa:pa + want]
        return out

    def u32(self, va):
        return struct.unpack("<I", self.read(va, 4))[0]


def levels(guest, names):
    """The package name of every Level object, `Entry` left out."""
    ndata, nnum, _max = struct.unpack("<III", guest.read(NAMES, 12))
    data, num, _max = struct.unpack("<III", guest.read(OBJECTS, 12))
    if not (0 < nnum < names.GNAMES_MAX and 0 < num < names.GNAMES_MAX):
        raise IOError("no object and name arrays in this dump")
    out = []
    for ptr in struct.unpack("<%dI" % num, guest.read(data, num * 4)):
        if not names.plausible_object(ptr):
            continue
        try:
            if guest.u32(ptr) != LEVEL:
                continue
            index = guest.u32(guest.u32(ptr + OUTER_OFF) + NAME_OFF)
            got = names.entry(guest, guest.u32(ndata + index * 4)) if index < nnum else None
        except (IOError, struct.error):
            continue
        if got and got[3] != "Entry":
            out.append(got[3])
    return out


def loaded(path):
    with open(path, "rb") as fh:
        return levels(Dump(fh.read()), load("names"))


def unmapped(blob, cr3=CR3):
    """Bytes of physical memory that no page table of the guest maps. The 4 MB pages are left out: the kernel's window
    covers all of the memory, used or not."""
    used, pages = set(), len(blob) // PAGE
    for entry in struct.unpack_from("<1024I", blob, cr3):
        table = entry & 0xFFFFF000
        if not entry & 1 or entry & 0x80 or table == cr3 or table + PAGE > len(blob):
            continue
        used.add(table // PAGE)
        used.update(page >> 12 for page in struct.unpack_from("<1024I", blob, table) if page & 1 and page >> 12 < pages)
    return (pages - len(used)) * PAGE


def selftest():
    """A small dump with its own page tables: two levels, one of them Entry, at linear addresses that are not physical."""
    blob = bytearray(0x40000)
    put = lambda pa, *v: struct.pack_into("<%dI" % len(v), blob, pa, *v)

    def back(linear, physical):
        table = 0x10000 + (linear >> 22) * 0x1000
        put(CR3 + (linear >> 22) * 4, table | 1)
        put(table + ((linear >> 12) & 0x3FF) * 4, physical | 1)

    # Objects and names lie in one linear page of their own; the two arrays' headers in their measured places.
    page = 0x00980000
    back(page, 0x20000)
    back(NAMES & ~0xFFF, 0x21000)
    back(OBJECTS & ~0xFFF, 0x22000)
    put(0x21000 + (NAMES & 0xFFF), page + 0x000, 3, 3)
    put(0x22000 + (OBJECTS & 0xFFF), page + 0x040, 4, 4)
    put(0x20000, 0, page + 0x100, page + 0x200)
    for at, text in ((0x100, "Entry"), (0x200, "M99X")):
        blob[0x20000 + at + 12:0x20000 + at + 12 + 2 * len(text)] = text.encode("utf-16-le")
    put(0x20040, page + 0x400, page + 0x480, 0, page + 0x500)
    for at, outer, name in ((0x400, 0x600, 1), (0x480, 0x680, 2)):
        put(0x20000 + at, LEVEL)
        put(0x20000 + at + OUTER_OFF, page + outer)
        put(0x20000 + outer + NAME_OFF, name)
    put(0x20500, 0x12345678)
    got = levels(Dump(bytes(blob)), load("names"))
    ok = got == ["M99X"]
    print("%s loaded-map: a synthetic dump with Entry, one map and one other object reads %s" % ("ok  " if ok else "FAIL", got))
    # Two tables in a 4 MB dump, three pages in one and one of them again in the other: five pages are mapped.
    small = bytearray(4 << 20)
    struct.pack_into("<3I", small, CR3, 0x10001, 0x11001, 0x00000081)
    struct.pack_into("<3I", small, 0x10000, 0x20001, 0x21001, 0x22001)
    struct.pack_into("<2I", small, 0x11000, 0x20001, 0x23000)
    free = unmapped(bytes(small))
    good = free == (4 << 20) - 5 * PAGE
    print("%s loaded-map: two page tables map 5 pages of a 4 MB dump, %d bytes are left" % ("ok  " if good else "FAIL", free))
    return 0 if ok and good else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--ram", help="a dump of the guest's physical memory")
    ap.add_argument("--memory", action="store_true", help="also print how much physical memory nothing maps")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    if not args.ram:
        ap.error("give --ram or --selftest")
    found = loaded(args.ram)
    print(" ".join(found) or "no map")
    if args.memory:
        with open(args.ram, "rb") as fh:
            print("%.1f MB unmapped" % (unmapped(fh.read()) / (1 << 20)))
    return 0 if found else 1


if __name__ == "__main__":
    sys.exit(main())
