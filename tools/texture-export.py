#!/usr/bin/env python3
"""Export every texture of the game, read from the mip chain its payload stores (PLAN 5.1).

    python3 tools/texture-export.py --dump GAME_DIR --out DIR [--inventory inventory/texture_export.csv] [--package NAME]
    python3 tools/texture-export.py --check        # a synthetic package layout and the committed table, no dump

A `Texture` is a property block, a count of mips, and for each mip a lazy array (the file position of its end, a size, the
bytes) followed by its width, height and their two logarithms. The chain is accepted only when each position is right, the
first mip is `USize` x `VSize`, every mip has the size its format needs (or, behind the first, no bytes), and nothing is left behind the last one.

The block is read by what is stored, not by the declared size: four older packages declare 4 bytes for an object reference
that takes 1 and 1 byte for a bool that takes none, which is where `umodel` stops. And `None` is a name, not name 0: in most
texture packages name 0 is a property.

Formats: DXT1, DXT3 and DXT5 go to `.dds` with all their mips and unchanged bytes; RGBA8, 8-bit palette and G16 go to `.png`
(first mip). The output is game data and stays out of the repository; the table holds names, sizes and formats.
"""
import argparse
import collections
import csv
import os
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ue2pkg import Package  # noqa: E402

CSV = os.path.join(os.path.dirname(HERE), "inventory", "texture_export.csv")
FIELDS = ["package", "texture", "export", "payload", "width", "height", "mips", "format", "file"]
P8, DXT1, RGBA8, DXT3, DXT5, G16 = 0, 3, 5, 7, 8, 10
NAMES = {P8: "P8", DXT1: "DXT1", RGBA8: "RGBA8", DXT3: "DXT3", DXT5: "DXT5", G16: "G16"}
BLOCK = {DXT1: 8, DXT3: 16, DXT5: 16}
PIXEL = {P8: 1, RGBA8: 4, G16: 2}
SIZES = {0: 1, 1: 2, 2: 4, 3: 12, 4: 16}


class Refused(Exception):
    pass


def compact(b, o):
    first = b[o]
    o += 1
    value, shift, more = first & 0x3F, 6, first & 0x40
    while more:
        value |= (b[o] & 0x7F) << shift
        more = b[o] & 0x80
        shift += 7
        o += 1
    return (-value if first & 0x80 else value), o


def tags(pkg, b):
    """The property block by its stored form: {name: value} for array element 0, and where it ends."""
    o, out = 0, {}
    while True:
        name, o = compact(b, o)
        name = pkg.name(name)
        if name == "None":
            return out, o
        info = b[o]
        o += 1
        kind, code = info & 15, (info >> 4) & 7
        if kind == 10:
            _, o = compact(b, o)
        if code in SIZES:
            size = SIZES[code]
        else:
            width = 1 << (code - 5)
            size = int.from_bytes(b[o:o + width], "little")
            o += width
        index = 0
        if info & 0x80 and kind != 3:
            index = b[o]
            o += 1
            if index > 127:
                raise Refused("an array index over 127")
        if kind == 3:
            value = bool(info & 0x80)
        elif kind in (5, 6):
            value, o = compact(b, o)
        else:
            value = int.from_bytes(b[o:o + size], "little") if kind in (1, 2) else None
            o += size
        if o > len(b):
            raise Refused("the property block runs over the payload")
        if index == 0:
            out[name] = value


def need(fmt, w, h):
    if fmt in BLOCK:
        return max(1, (w + 3) // 4) * max(1, (h + 3) // 4) * BLOCK[fmt]
    return w * h * PIXEL[fmt]


def read(pkg, export):
    """(properties, format, [(width, height, bytes)]) or Refused."""
    at = export["offset"]
    b = pkg.data[at:at + export["size"]]
    try:
        values, o = tags(pkg, b)
        fmt = values.get("Format", P8)
        if fmt not in NAMES:
            raise Refused("format %s" % fmt)
        count, o = compact(b, o)
        if not 0 < count <= 16:
            raise Refused("%d mips" % count)
        chain = []
        for _ in range(count):
            end = struct.unpack_from("<I", b, o)[0]
            size, o = compact(b, o + 4)
            if size < 0 or end != at + o + size:
                raise Refused("a mip does not end where it says")
            data = b[o:o + size]
            w, h = struct.unpack_from("<II", b, o + size)
            o += size + 10
            if size == 0 and chain:                       # a few textures store their last mips empty
                continue
            if size != need(fmt, w, h):
                raise Refused("%d bytes for a %dx%d %s mip" % (size, w, h, NAMES[fmt]))
            chain.append((w, h, data))
    except (IndexError, struct.error) as err:
        raise Refused("the payload is too short") from err
    if o != len(b):
        raise Refused("%d bytes behind the last mip" % (len(b) - o))
    if chain[0][:2] != (values.get("USize"), values.get("VSize")):
        raise Refused("the first mip is not USize x VSize")
    return values, fmt, chain


def imported(pkg, ref):
    """(package, export number) of an imported object, looked up by name in the game's own package of that name."""
    item = pkg.imports[-ref - 1]
    want, top = pkg.name(item["name"]), item
    while top["outer"] < 0:
        top = pkg.imports[-top["outer"] - 1]
    home = pkg.name(top["name"])
    for path in packages(os.path.dirname(os.path.dirname(os.path.abspath(pkg.path)))):
        if os.path.splitext(os.path.basename(path))[0].lower() == home.lower():
            other = opened(path)
            found = [i + 1 for i, e in enumerate(other.exports) if other.name(e["name"]) == want]
            if len(found) == 1:
                return other, found[0]
    raise Refused("no palette %s.%s" % (home, want))


def palette(pkg, ref):
    """256 RGBA colours. A colour object is stored red first, the pixels of a mip blue first. A palette can hold 1,024
    colours; an 8-bit index reaches the first 256."""
    if not ref:
        return bytes(x for i in range(256) for x in (i, i, i, 255))
    if ref < 0:
        pkg, ref = imported(pkg, ref)
    e = pkg.exports[ref - 1]
    if pkg.class_name_of(e) != "Palette":
        raise Refused("the palette is a %s" % pkg.class_name_of(e))
    b = pkg.data[e["offset"]:e["offset"] + e["size"]]
    _, o = tags(pkg, b)
    count, o = compact(b, o)
    if count < 256 or len(b) - o != 4 * count:
        raise Refused("a palette of %d colours" % count)
    return b[o:o + 1024]


def png(w, h, rows, depth, colour):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    raw = b"".join(b"\0" + r for r in rows)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, depth, colour, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def rgba(bgra):
    out = bytearray(bgra)
    out[0::4], out[2::4] = bgra[2::4], bgra[0::4]
    return bytes(out)


def dds(fmt, chain):
    w, h, first = chain[0]
    head = struct.pack("<7I44x", 124, 0x000A1007, h, w, len(first), 0, len(chain))
    head += struct.pack("<2I4s5I", 32, 4, NAMES[fmt].encode(), 0, 0, 0, 0, 0)
    head += struct.pack("<5I", 0x1000 if len(chain) == 1 else 0x401008, 0, 0, 0, 0)
    return b"DDS " + head + b"".join(m[2] for m in chain)


def encode(pkg, values, fmt, chain):
    """(extension, file bytes)"""
    w, h, data = chain[0]
    if fmt in BLOCK:
        return ".dds", dds(fmt, chain)
    if fmt == G16:
        big = bytearray(data)
        big[0::2], big[1::2] = data[1::2], data[0::2]
        return ".png", png(w, h, [bytes(big[y * w * 2:(y + 1) * w * 2]) for y in range(h)], 16, 0)
    if fmt == P8:
        colours = palette(pkg, values.get("Palette", 0))
        table = [colours[i * 4:i * 4 + 4] for i in range(256)]
        data = b"".join(table[i] for i in data)
    else:
        data = rgba(data)
    return ".png", png(w, h, [data[y * w * 4:(y + 1) * w * 4] for y in range(h)], 8, 6)


def opened(path):
    pkg = Package(path)
    pkg.path = path
    pkg.read_names()
    pkg.read_imports()
    pkg.read_exports()
    return pkg


def export_package(path, out):
    """One row per texture; with `out`, the files too. Raises Refused with the texture's name."""
    pkg, name, rows = opened(path), os.path.splitext(os.path.basename(path))[0], []
    for e in pkg.exports:
        if pkg.class_name_of(e) != "Texture":
            continue
        texture = pkg.name(e["name"])
        try:
            values, fmt, chain = read(pkg, e)
            ext, data = encode(pkg, values, fmt, chain) if out else (".dds" if fmt in BLOCK else ".png", b"")
            if fmt == P8 and not out:
                palette(pkg, values.get("Palette", 0))
        except Refused as err:
            raise Refused("%s.%s: %s" % (name, texture, err)) from err
        if out:
            os.makedirs(os.path.join(out, name), exist_ok=True)
            # The export number keeps two textures of one name in different groups apart.
            with open(os.path.join(out, name, "%s.%d%s" % (texture, e["index"], ext)), "wb") as fh:
                fh.write(data)
        rows.append([name, texture, e["index"], e["size"], chain[0][0], chain[0][1], len(chain), NAMES[fmt], ext[1:]])
    return rows


def packages(dump):
    return sorted(os.path.join(d, f) for d, _, files in os.walk(dump) for f in files
                  if f.lower().endswith((".utx", ".usx", ".ukx")))


def check():
    """A payload with name 0 as a property, a 4-byte size on a 1-byte reference and a sized bool, read back whole."""
    class Fake:
        names = ["USize", "None", "VSize", "Palette", "bAlphaTexture", "Format"]
        exports = []

        def name(self, i):
            return self.names[i]

    def payload(at, extra=b"", size=16):
        b = bytes([3, 0x25, 7, 4, 0xD3, 1, 5, 0x01, DXT5, 0, 0x22]) + struct.pack("<I", 4) + bytes([2, 0x22])
        b += struct.pack("<I", 4) + bytes([1, 1])
        b += struct.pack("<I", at + len(b) + 5 + size) + bytes([size]) + bytes(range(size)) + struct.pack("<IIBB", 4, 4, 2, 2)
        return b + extra

    pkg, bad = Fake(), []
    at = 1000
    pkg.data = bytes(at) + payload(at)
    values, fmt, chain = read(pkg, {"offset": at, "size": len(pkg.data) - at})
    if (values["Palette"], values["bAlphaTexture"], fmt, chain) != (7, True, DXT5, [(4, 4, bytes(range(16)))]):
        bad.append("the payload reads %s %s %s" % (values, fmt, chain))
    image = dds(fmt, chain)
    if len(image) != 128 + 16 or image[84:88] != b"DXT5":
        bad.append("the .dds header is %d bytes" % (len(image) - 16))
    for what, blob in (("a moved payload", payload(at + 1)), ("a tail", payload(at, b"\0")), ("a short mip", payload(at, size=15))):
        pkg.data = bytes(at) + blob
        try:
            read(pkg, {"offset": at, "size": len(blob)})
            bad.append("%s was read" % what)
        except Refused:
            pass
    if rgba(bytes((1, 2, 3, 4))) != bytes((3, 2, 1, 4)):
        bad.append("BGRA to RGBA")
    if os.path.exists(CSV):
        with open(CSV, encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        if not rows or list(rows[0]) != FIELDS or any(r["format"] not in NAMES.values() for r in rows):
            bad.append("the committed table")
    print("FAIL texture-export: %s" % "; ".join(bad) if bad else
          "ok   texture-export: the stored form is read, three damaged payloads are refused, %d rows in the table" % len(rows))
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dump", help="the game directory")
    ap.add_argument("--out", help="where the images go; without it only the table is made")
    ap.add_argument("--inventory", help="write the table here")
    ap.add_argument("--package", action="append", help="only this package, repeatable")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check()
    if not args.dump:
        ap.error("--dump is needed")
    rows, refused, only = [], [], {p.lower() for p in args.package or []}
    for path in packages(args.dump):
        if only and os.path.splitext(os.path.basename(path))[0].lower() not in only:
            continue
        try:
            rows += export_package(path, args.out)
        except Refused as err:
            refused.append(str(err))
    if args.inventory:
        with open(args.inventory, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(FIELDS)
            w.writerows(rows)
    for r in refused:
        print("refused  %s" % r)
    print("%s texture-export: %d textures (%s), %d packages refused" % (
        "FAIL" if refused or not rows else "ok  ", len(rows),
        ", ".join("%s %d" % x for x in sorted(collections.Counter(r[7] for r in rows).items())), len(refused)))
    return 1 if refused or not rows else 0


if __name__ == "__main__":
    sys.exit(main())
