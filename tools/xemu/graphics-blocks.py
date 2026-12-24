#!/usr/bin/env python3
"""What the guest's graphics memory holds: its blocks, and the textures of the game among them (docs/UNKNOWNS.md U83).

    python3 tools/xemu/graphics-blocks.py --dump GAME_DIR RAM.bin [RAM.bin ...]      # dumps of `drive.py --step=ram=FILE`
    python3 tools/xemu/graphics-blocks.py --check                                    # no dump

The game takes graphics memory in contiguous blocks from 0x80000000 up. The kernel marks the last page of each one in the page table
(0x200), so the blocks can be told apart; the write-combined ones (0x08) are the game's. A texture is named when the first mip in a package is
in the block to its last byte. Compressed ones are stored as they are, the others in the order of the graphics card (bits of x and y in turn).
"""
import argparse
import collections
import hashlib
import importlib.util
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import mesh_data  # noqa: E402

tex = mesh_data.tex
PAGE, BASE, DIRECTORY = 4096, 0x80000000, 0xF000
PRESENT, COMBINED, LARGE, LAST = 0x01, 0x08, 0x80, 0x200
SCREENS = (300, 600)        # pages of 640 x 480 with 32 bits, once and twice
START = 64                  # bytes a texture is looked up by


def blocks(ram):
    """[(address, pages)] of the write-combined blocks. One ends at its mark or where the next page is not mapped."""
    out, first, size = [], None, 0
    for i in range(BASE >> 22, (BASE + len(ram)) >> 22):
        entry = struct.unpack_from("<I", ram, DIRECTORY + 4 * i)[0]
        if entry & PRESENT and not entry & LARGE and (entry & 0xFFFFF000) + PAGE <= len(ram):
            pages = struct.unpack_from("<1024I", ram, entry & 0xFFFFF000)
        else:
            pages = (0,) * 1024
        for j, page in enumerate(pages):
            mine = page & PRESENT and page & COMBINED
            if mine and first is None:
                first, size = (i << 22 | j << 12) - BASE, 0
            if first is not None:
                size += bool(mine)
                if not mine or page & LAST:
                    out.append((first, size))
                    first = None
    return out + ([(first, size)] if first is not None else [])


def swizzled(data, w, h, size):
    """The pixels in the order of the graphics card: bits of x and y in turn while both last."""
    def spread(n, mine, other, start):
        table, bits = [], []
        a, b, at = mine, other, 0
        while a > 1 or b > 1:
            for which in ((0, 1) if start == 0 else (1, 0)):
                if which == 0 and a > 1:
                    bits.append(at)
                    a >>= 1
                    at += 1
                elif which == 1 and b > 1:
                    b >>= 1
                    at += 1
        for v in range(n):
            table.append(sum((v >> k & 1) << at for k, at in enumerate(bits)))
        return table
    xs, ys = spread(w, w, h, 0), spread(h, h, w, 1)
    out = [b""] * (w * h)
    for y in range(h):
        for x in range(w):
            i = (y * w + x) * size
            out[xs[x] | ys[y]] = data[i:i + size]
    return b"".join(out)


def textures(dump, wanted):
    """{first bytes: [(name, bytes of the first mip)]} for the textures that start like a block of `wanted`."""
    found = collections.defaultdict(list)
    for path in tex.packages(dump):
        pkg = tex.opened(path)
        for e in pkg.exports:
            if pkg.class_name_of(e) != "Texture":
                continue
            try:
                _values, fmt, chain = tex.read(pkg, e)
            except tex.Refused:
                continue
            w, h, data = chain[0]
            if fmt not in tex.BLOCK:
                size = tex.PIXEL[fmt]
                near = [(x, y) for y in range(min(h, 8)) for x in range(min(w, 8))]
                corner = b"".join(data[(y * w + x) * size:(y * w + x + 1) * size] for x, y in near)
                if min(w, h) >= 8 and swizzled(corner, 8, 8, size)[:START] not in wanted:
                    continue
                data = swizzled(data, w, h, size)
            if data[:START] in wanted:
                found[data[:START]].append(("%s %s %s %dx%d" % (os.path.basename(path), pkg.name(e["name"]), tex.NAMES[fmt], w, h), data))
    return found


def report(path, ram, game):
    all_blocks, kinds, seen, twice = blocks(ram), collections.Counter(), {}, 0
    names = collections.defaultdict(list)
    found = textures(game, {ram[a:a + START] for a, _ in all_blocks}) if game else {}
    for at, pages in all_blocks:
        data = ram[at:at + pages * PAGE]
        digest = hashlib.sha256(data).digest()
        twice += pages if digest in seen and any(data) else 0
        seen[digest] = at
        hits = [n for n, mip in found.get(data[:START], ()) if len(set(mip)) > 1 and data.startswith(mip)]
        kind = "screens" if pages in SCREENS else "textures" if hits else "other"
        kinds[kind] += pages
        if hits:
            names[hits[0]].append(pages)
    again = {n: p for n, p in names.items() if len(p) > 1}
    print("%s: %d blocks, %.1f MB: %s" % (os.path.basename(path), len(all_blocks), sum(p for _, p in all_blocks) / 256,
                                          ", ".join("%s %.1f" % (k, v / 256) for k, v in kinds.most_common())))
    print("  %d textures named, %d of them in more than one block (%.2f MB); blocks with the content of another: %.2f MB"
          % (len(names), len(again), sum(sum(p) - max(p) for p in again.values()) / 256, twice / 256))
    for name, pages in sorted(names.items(), key=lambda x: -sum(x[1]))[:12]:
        print("  %7.1f KB  %s" % (sum(pages) * 4, name))


def check():
    ram, bad = bytearray(64 * PAGE), []
    # The page table of 0x80000000 is page 20: a block of two pages, one of one page beside it, and one that ends in a hole.
    struct.pack_into("<I", ram, DIRECTORY + 4 * (BASE >> 22), 20 * PAGE | 0x63)
    for page, flags in ((30, 0x6B), (31, 0x26B), (32, 0x26B), (40, 0x6B), (50, 0x63)):
        struct.pack_into("<I", ram, 20 * PAGE + 4 * page, page * PAGE | flags)
    ram = bytes(ram) + bytes((4 << 20) - len(ram))
    if blocks(ram) != [(30 * PAGE, 2), (32 * PAGE, 1), (40 * PAGE, 1)]:
        bad.append("the blocks")
    if swizzled(bytes(range(16)), 4, 4, 1) != bytes((0, 1, 4, 5, 2, 3, 6, 7, 8, 9, 12, 13, 10, 11, 14, 15)):
        bad.append("a square picture")
    if swizzled(bytes(range(8)), 4, 2, 1) != bytes((0, 1, 4, 5, 2, 3, 6, 7)):
        bad.append("a wide picture")
    print("FAIL graphics-blocks: %s" % ", ".join(bad) if bad else "ok   graphics-blocks: blocks end at their mark, and pictures are put in the card's order")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("ram", nargs="*", help="dumps of the guest's memory")
    ap.add_argument("--dump", help="the game directory")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check()
    if not args.ram:
        ap.error("a dump of the guest's memory")
    for path in args.ram:
        with open(path, "rb") as fh:
            report(path, fh.read(), args.dump)
    return 0


if __name__ == "__main__":
    sys.exit(main())
