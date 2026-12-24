#!/usr/bin/env python3
"""What the guest's graphics memory holds: its blocks, and the textures of the game among them (docs/UNKNOWNS.md U83).

    python3 tools/xemu/graphics-blocks.py --dump GAME_DIR [--map M00] RAM.bin [RAM.bin ...]   # dumps of `drive.py --step=ram=FILE`
    python3 tools/xemu/graphics-blocks.py --check                                    # no dump

The game takes graphics memory in contiguous blocks from 0x80000000 up. The kernel marks the last page of each one in the page table
(0x200), so the blocks can be told apart; the write-combined ones (0x08) are the game's. A texture is named when the first mip in a package is
in the block to its last byte. Compressed ones are stored as they are, the others in the order of the graphics card (bits of x and y in turn). The game loads some textures without their largest mips, so the next three are tried too.

The other blocks are named in this order, each by the first rule that fits:

    mesh arrays     a whole array of a mesh in a package (vertices, coordinates, tangents), byte for byte
    colours         a colour a vertex, all opaque; "map light" when the list is in a `StaticMeshInstance` of the map, which stores red first
    commands        lists of commands for the graphics card, known by the pair that starts a batch of them
    posed models    coordinates of a character model at a steady distance; its points are moved by the game, so they are not those of the disc
"""
import argparse
import collections
import hashlib
import importlib.util
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import mesh_data  # noqa: E402

tex = mesh_data.tex
PAGE, BASE, DIRECTORY = 4096, 0x80000000, 0xF000
PRESENT, COMBINED, LARGE, LAST = 0x01, 0x08, 0x80, 0x200
SCREENS = (300, 600)        # pages of 640 x 480 with 32 bits, once and twice
START = 32                  # bytes a texture or an array is looked up by
MIPS = 4
COMMANDS = re.compile(rb"\x00\x00\xb4\x06\x41.\x07\x62", re.S)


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
    """{first bytes: [(name, mip, its bytes)]} for the mips that start like a block of `wanted`."""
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
            for mip, (w, h, data) in enumerate(chain[:MIPS]):
                if fmt not in tex.BLOCK:
                    size = tex.PIXEL[fmt]
                    near = [(x, y) for y in range(min(h, 8)) for x in range(min(w, 8))]
                    corner = b"".join(data[(y * w + x) * size:(y * w + x + 1) * size] for x, y in near)
                    if min(w, h) >= 8 and swizzled(corner, 8, 8, size)[:START] not in wanted:
                        continue
                    data = swizzled(data, w, h, size)
                if data[:START] in wanted and (mip == 0 or len(data) >= 512):
                    name = "%s %s %s %dx%d" % (os.path.basename(path), pkg.name(e["name"]), tex.NAMES[fmt], w, h)
                    found[data[:START]].append((name, mip, data))
    return found


def meshes(dump, wanted):
    """({first bytes: [arrays]}, {coordinates of the character models, as 8 bytes})."""
    arrays, places = collections.defaultdict(list), set()
    for path in sorted(os.path.join(d, f) for d, _, files in os.walk(dump) for f in files if f.lower().endswith((".usx", ".ukx"))):
        pkg = tex.opened(path)
        for e in pkg.exports:
            kind = pkg.class_name_of(e)
            if kind not in ("StaticMesh", "SkeletalMesh"):
                continue
            try:
                m = mesh_data.read(pkg, e)
            except mesh_data.Refused:
                continue
            if kind == "StaticMesh":
                for data in [m["vertices"], m["tangents"]] + [s["uv"] for s in m["coordinates"]]:
                    if len(data) >= START and bytes(data[:START]) in wanted:
                        arrays[bytes(data[:START])].append(bytes(data))
                continue
            for s in m["details"]:
                places.update(bytes(s["rigid_vertices"][o + 24:o + 32]) for o in range(0, len(s["rigid_vertices"]), 32))
                places.update(bytes(s["wedges"][o + 2:o + 10]) for o in range(0, len(s["wedges"]), 10))
    return arrays, {p for p in places if len(set(p)) > 4}


def opaque(data):
    """A list of colours: the fourth byte of nearly all of the first 200 is 255."""
    data = data.rstrip(b"\0")
    count = min(200, len(data) // 4)
    return count >= 4 and data[3:4 * count:4].count(255) >= 0.98 * count


def light(path):
    """The colours of the `StaticMeshInstance` objects of a map, without alpha, in the order of the graphics card."""
    pkg, out = tex.opened(path), []
    for e in pkg.exports:
        if pkg.class_name_of(e) == "StaticMeshInstance":
            b = pkg.data[e["offset"]:e["offset"] + e["size"]]
            out += [bgr(b[skip:]) for skip in range(4)]
    return b"\0\0\0\0".join(out)


def bgr(b):
    return bytes(x for i in range(0, len(b) - 3, 4) for x in (b[i + 2], b[i + 1], b[i]))


def steady(data, places):
    """Whether coordinates of `places` recur at one distance over at least two fifths of the block."""
    at = [o for o in range(0, len(data) - 7, 4) if data[o:o + 8] in places]
    gap, times = collections.Counter(b - a for a, b in zip(at, at[1:])).most_common(1)[0] if len(at) > 12 else (0, 0)
    return gap >= 16 and gap * times > 0.4 * len(data)


def kind_of(data, arrays, places, lights):
    if any(data.startswith(a) for a in arrays.get(data[:START], ()) if len(set(a)) > 1):
        return "mesh arrays"
    if opaque(data):
        colours = bytes(x for i in range(0, 400, 4) for x in data[i:i + 3])
        parts = [colours[o:o + 36] for o in range(0, 240, 12)]
        return "map light" if any(len(set(p)) > 4 and p in lights for p in parts) else "colours"
    if len(COMMANDS.findall(data)) > len(data) // PAGE:
        return "commands"
    return "posed models" if steady(data, places) else "other"


def report(path, ram, game, level):
    all_blocks, kinds, seen, twice = blocks(ram), collections.Counter(), {}, 0
    names, smaller = collections.defaultdict(list), 0
    wanted = {ram[a:a + START] for a, _ in all_blocks}
    found = textures(game, wanted) if game else {}
    arrays, places = meshes(game, wanted) if game else ({}, set())
    lights = light(os.path.join(game, "Maps", level)) if game and level else b""
    for at, pages in all_blocks:
        data = ram[at:at + pages * PAGE]
        digest = hashlib.sha256(data).digest()
        twice += pages if digest in seen and any(data) else 0
        seen[digest] = at
        hits = sorted((m, n) for n, m, mip in found.get(data[:START], ()) if len(set(mip)) > 2 and data.startswith(mip))
        kind = "screens" if pages in SCREENS else "textures" if hits else kind_of(data, arrays, places, lights)
        kinds[kind] += pages
        if hits:
            names[hits[0][1]].append(pages)
            smaller += pages if hits[0][0] else 0
    again = {n: p for n, p in names.items() if len(p) > 1}
    print("%s: %d blocks, %.1f MB: %s" % (os.path.basename(path), len(all_blocks), sum(p for _, p in all_blocks) / 256,
                                          ", ".join("%s %.1f" % (k, v / 256) for k, v in kinds.most_common())))
    print("  %d textures named, %.1f MB of them without their largest mips; %d in more than one block (%.2f MB); blocks with the content of "
          "another: %.2f MB" % (len(names), smaller / 256, len(again), sum(sum(p) - max(p) for p in again.values()) / 256, twice / 256))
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
    place = struct.pack("<2f", 0.3, 0.7)
    posed = b"".join(struct.pack("<4f", i, i, i, 1) + place for i in range(40))
    lights = bgr(bytes(range(200)))
    lit = b"".join(bytes((4 * i + 2, 4 * i + 1, 4 * i, 255)) for i in range(20)) + bytes(1000)
    batch = b"\0\0\xb4\x06\x41\x90\x07\x62"
    cases = (("mesh arrays", b"ab" * 40), ("map light", lit), ("colours", b"\0\0\0\xff" * 100), ("commands", batch * 3), ("posed models", posed),
             ("other", b"\1\2\3\4" * 100))
    bad += [want for want, data in cases if kind_of(data, {b"ab" * 16: [b"ab" * 30]}, {place}, lights) != want]
    print("FAIL graphics-blocks: %s" % ", ".join(bad) if bad else "ok   graphics-blocks: blocks end at their mark, and pictures are put in the card's order")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("ram", nargs="*", help="dumps of the guest's memory")
    ap.add_argument("--dump", help="the game directory")
    ap.add_argument("--map", help="the map that was played, to tell its light from other colours")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check()
    if not args.ram:
        ap.error("a dump of the guest's memory")
    for path in args.ram:
        with open(path, "rb") as fh:
            report(path, fh.read(), args.dump, args.map and args.map + ".unr")
    return 0


if __name__ == "__main__":
    sys.exit(main())
