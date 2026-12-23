#!/usr/bin/env python3
"""Put edited textures back into their packages: the way back from `texture-export.py` (PLAN 5.1, milestone F).

    python3 tools/texture-import.py --dump GAME_DIR --edited DIR --out DIR
    python3 tools/texture-import.py --dump GAME_DIR --round-trip      # export all, import all, compare the packages
    python3 tools/texture-import.py --check                            # no dump

`--edited` is laid out as `texture-export.py --out` writes it, `<package>/<texture>.<export number>.<dds|png>`, and needs only
the edited files. Each package they belong to is written to `--out`, in the directory it has in the game. The game's own
files are only read.

An edited picture has to keep the size and the format of the texture. Every payload then keeps its length, nothing in the package
moves, and only the pixels differ. A `.dds` brings its own mips, at least as many as the texture has; other tools write them.
A `.png` brings the first mip and the smaller ones are averaged from it. A picture that is still the exported one changes nothing.

An 8-bit texture keeps its palette, because other textures can share it: a changed pixel takes the nearest colour.
"""
import argparse
import importlib.util
import os
import struct
import sys
import tempfile
import zlib
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("texture_export", os.path.join(HERE, "texture-export.py"))
tex = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tex)
Refused = tex.Refused
CHANNELS = {0: 1, 2: 3, 4: 2, 6: 4}


def spans(pkg, export):
    """The place of every mip in the package file, the empty ones left out as in `tex.read`."""
    at, b = export["offset"], pkg.data[export["offset"]:export["offset"] + export["size"]]
    _, o = tex.tags(pkg, b)
    count, o = tex.compact(b, o)
    out = []
    for _ in range(count):
        size, o = tex.compact(b, o + 4)
        if size:
            out.append((at + o, size))
        o += size + 10
    return out


def read_dds(data, fmt, chain):
    """The mips of a `.dds`, as many as the texture has."""
    if data[:4] != b"DDS " or len(data) < 128:
        raise Refused("not a .dds")
    h, w = struct.unpack_from("<2I", data, 12)
    mips, code = max(1, struct.unpack_from("<I", data, 28)[0]), data[84:88]
    if code != tex.NAMES[fmt].encode():
        raise Refused("the picture is %r, the texture %s" % (code.decode("latin1"), tex.NAMES[fmt]))
    if (w, h) != chain[0][:2]:
        raise Refused("the picture is %dx%d, the texture %dx%d" % (w, h, *chain[0][:2]))
    if mips < len(chain):
        raise Refused("the picture has %d mips, the texture %d" % (mips, len(chain)))
    out, o = [], 128
    for mw, mh, old in chain:
        out.append(data[o:o + len(old)])
        o += len(old)
        if len(out[-1]) != len(old):
            raise Refused("the .dds ends inside the %dx%d mip" % (mw, mh))
    return out


def read_png(data):
    """(width, height, depth, channels, samples) of a PNG that is not interlaced and has no palette."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise Refused("not a .png")
    o, raw, head = 8, b"", None
    while o + 8 <= len(data):
        size, tag = struct.unpack_from(">I4s", data, o)
        body = data[o + 8:o + 8 + size]
        if tag == b"IHDR":
            head = struct.unpack(">IIBBBBB", body)
        elif tag == b"IDAT":
            raw += body
        o += 12 + size
    if not head or head[2] not in (8, 16) or head[3] not in CHANNELS or head[6]:
        raise Refused("save the .png with 8 or 16 bits a channel, without a palette and not interlaced")
    w, h, depth, colour = head[:4]
    step = CHANNELS[colour] * depth // 8
    try:
        raw = zlib.decompress(raw)
    except zlib.error as err:
        raise Refused("the .png is damaged") from err
    if len(raw) != h * (w * step + 1):
        raise Refused("the .png is damaged")
    out, above = bytearray(), bytes(w * step)
    for y in range(h):
        start = y * (w * step + 1)
        kind, row = raw[start], bytearray(raw[start + 1:start + 1 + w * step])
        if kind > 4:
            raise Refused("the .png is damaged")
        if kind == 2:
            row = bytearray((a + b) & 255 for a, b in zip(row, above))
        elif kind:
            for i, value in enumerate(row):
                left, up = row[i - step] if i >= step else 0, above[i]
                corner = above[i - step] if i >= step else 0
                if kind == 1:
                    guess = left
                elif kind == 3:
                    guess = (left + up) // 2
                else:
                    p = left + up - corner
                    guess = min((abs(p - left), 0, left), (abs(p - up), 1, up), (abs(p - corner), 2, corner))[2]
                row[i] = (value + guess) & 255
        out += row
        above = bytes(row)
    return w, h, depth, CHANNELS[colour], bytes(out)


def as_rgba(depth, channels, data):
    if depth == 16:
        data = data[0::2]
    if channels == 4:
        return data
    n = len(data) // channels
    out = bytearray(b"\xff" * 4 * n)
    for i in range(3):
        out[i::4] = data[min(i, channels - 1) if channels == 3 else 0::channels]
    if channels == 2:
        out[3::4] = data[1::2]
    return bytes(out)


def halved(w, h, data, nw, nh):
    """Averages of the pixels each smaller one covers; four bytes a pixel."""
    out = bytearray()
    for y in range(nh):
        ys = sorted({min(h - 1, y * h // nh), min(h - 1, ((y + 1) * h - 1) // nh)})
        for x in range(nw):
            xs = sorted({min(w - 1, x * w // nw), min(w - 1, ((x + 1) * w - 1) // nw)})
            at = [(j * w + i) * 4 for j in ys for i in xs]
            out += bytes((sum(data[a + c] for a in at) + len(at) // 2) // len(at) for c in range(4))
    return bytes(out)


def pictures(pkg, values, fmt, chain, data):
    """The new bytes of every mip."""
    if fmt in tex.BLOCK:
        return read_dds(data, fmt, chain)
    w, h, depth, channels, samples = read_png(data)
    if (w, h) != chain[0][:2]:
        raise Refused("the picture is %dx%d, the texture %dx%d" % (w, h, *chain[0][:2]))
    if fmt == tex.G16:
        if (depth, channels) != (16, 1) or len(chain) > 1:
            raise Refused("a height map is one 16-bit grey picture")
        flipped = bytearray(samples)
        flipped[0::2], flipped[1::2] = samples[1::2], samples[0::2]
        return [bytes(flipped)]
    levels = [as_rgba(depth, channels, samples)]
    untouched = levels[0] == read_png(tex.encode(pkg, values, fmt, chain)[1])[4]
    if untouched:                       # the smaller mips are the artist's own, not averages of ours
        chain, rest = chain[:1], [m[2] for m in chain[1:]]
    else:
        rest = []
    for (pw, ph, _), (mw, mh, _) in zip(chain, chain[1:]):
        levels.append(halved(pw, ph, levels[-1], mw, mh))
    if fmt == tex.RGBA8:
        return [tex.rgba(level) for level in levels] + rest
    colours = tex.palette(pkg, values.get("Palette", 0))
    table, known = [colours[i * 4:i * 4 + 4] for i in range(256)], {}

    def nearest(pixel):
        if pixel not in known:
            known[pixel] = min(range(256), key=lambda i: sum((a - b) ** 2 for a, b in zip(table[i], pixel)))
        return known[pixel]

    out = []
    for level, (_, _, before) in zip(levels, chain):
        # A pixel that still has its colour keeps its index: a palette can hold one colour twice.
        pixels = [level[i:i + 4] for i in range(0, len(level), 4)]
        out.append(bytes(i if table[i] == p else nearest(p) for i, p in zip(before, pixels)))
    return out + rest


def put(pkg, export, data):
    """[(file position, bytes)] for one texture."""
    values, fmt, chain = tex.read(pkg, export)
    return [(at, new) for (at, _size), new in zip(spans(pkg, export), pictures(pkg, values, fmt, chain, data))]


def patch(pkg, files):
    """The package with `files` ({export number: picture}) in it, and how many textures differ."""
    out, changed = bytearray(pkg.data), 0
    for number, data in sorted(files.items()):
        export = next((e for e in pkg.exports if e["index"] == number), None)
        if export is None or pkg.class_name_of(export) != "Texture":
            raise Refused("object %d is not a texture" % number)
        try:
            pieces = put(pkg, export, data)
        except Refused as err:
            raise Refused("%s: %s" % (pkg.name(export["name"]), err)) from err
        before = bytes(out)
        for at, new in pieces:
            out[at:at + len(new)] = new
        changed += bytes(out) != before
    if len(out) != len(pkg.data):
        raise Refused("the package changed its length")
    return bytes(out), changed


def edited(folder, names):
    """{package path: {export number: picture}}. A file that fits no texture is an error, not a file to pass over."""
    found = {}
    for package in sorted(os.listdir(folder)):
        paths = [p for p in names if os.path.splitext(os.path.basename(p))[0].lower() == package.lower()]
        if not paths:
            raise Refused("the game has no package %s" % package)
        for f in sorted(os.listdir(os.path.join(folder, package))):
            stem, ext = os.path.splitext(f)
            name, _, number = stem.rpartition(".")
            if ext not in (".dds", ".png") or not number.isdigit():
                raise Refused("%s/%s is not named like an exported texture" % (package, f))
            hits = [p for p in paths for e in [tex.opened(p)] if int(number) < len(e.exports) + 1
                    and any(x["index"] == int(number) and e.name(x["name"]) == name for x in e.exports)]
            if len(hits) != 1:
                raise Refused("%s/%s fits %d packages" % (package, f, len(hits)))
            with open(os.path.join(folder, package, f), "rb") as fh:
                found.setdefault(hits[0], {})[int(number)] = fh.read()
    return found


def out_and_in(path):
    """(textures, whether the package comes back byte for byte)"""
    pkg = tex.opened(path)
    pics = {e["index"]: tex.encode(pkg, *tex.read(pkg, e))[1] for e in pkg.exports if pkg.class_name_of(e) == "Texture"}
    return len(pics), patch(pkg, pics)[0] == pkg.data


def round_trip(dump):
    """Every texture out and in again, through the same conversions an edited picture takes."""
    textures = different = files = 0
    paths = tex.packages(dump)
    with ProcessPoolExecutor(min(6, os.cpu_count() or 1)) as pool:
        for path, (count, same) in zip(paths, pool.map(out_and_in, paths, chunksize=2)):
            files += bool(count)
            textures += count
            if not same:
                different += 1
                print("  %s comes back different" % os.path.basename(path))
    print("%s texture-import: %d textures out and in again, %d of %d packages identical"
          % ("FAIL" if different or not files else "ok  ", textures, files - different, files))
    return 1 if different or not files else 0


def check():
    bad = []
    grid = bytes(range(64))                                     # 4x4 RGBA
    shot = tex.png(4, 4, [grid[i:i + 16] for i in range(0, 64, 16)], 8, 6)
    if read_png(shot) != (4, 4, 8, 4, grid):
        bad.append("a plain .png")

    def filtered(kind):
        rows, above = b"", bytes(16)
        for y in range(4):
            row, line = grid[y * 16:y * 16 + 16], bytearray()
            for i, v in enumerate(row):
                a, b, c = row[i - 4] if i > 3 else 0, above[i], above[i - 4] if i > 3 else 0
                p = a + b - c
                near = min((a, b, c), key=lambda q: abs(p - q))
                line.append((v - (0, a, b, (a + b) // 2, near)[kind]) & 255)
            rows += bytes([kind]) + line
            above = row
        at = shot.index(b"IDAT") - 4
        body = zlib.compress(rows)
        return shot[:at] + struct.pack(">I", len(body)) + b"IDAT" + body + bytes(4)
    bad += ["png filter %d" % k for k in range(5) if read_png(filtered(k))[4] != grid]
    chain = [(8, 8, bytes(32)), (4, 4, bytes(8))]
    good = tex.dds(tex.DXT1, [(8, 8, b"\1" * 32), (4, 4, b"\2" * 8)])
    if read_dds(good, tex.DXT1, chain) != [b"\1" * 32, b"\2" * 8]:
        bad.append("a .dds")
    for name, data, fmt in (("another format", good, tex.DXT5), ("too few mips", tex.dds(tex.DXT1, chain[:1]), tex.DXT1),
                            ("another size", tex.dds(tex.DXT1, [(4, 4, bytes(8))] * 2), tex.DXT1), ("a cut file", good[:-1], tex.DXT1)):
        try:
            read_dds(data, fmt, chain)
            bad.append("%s was taken" % name)
        except Refused:
            pass
    if halved(2, 2, bytes([0] * 8 + [100] * 8), 1, 1) != bytes([50] * 4) or halved(4, 1, bytes(range(16)), 2, 1)[:1] != b"\2":
        bad.append("a smaller mip")
    print("FAIL texture-import: %s" % "; ".join(bad) if bad else
          "ok   texture-import: pictures read back, another size or format is refused, small mips are averages")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dump", help="the game directory")
    ap.add_argument("--edited", help="the edited pictures")
    ap.add_argument("--out", help="write the changed packages here")
    ap.add_argument("--round-trip", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check()
    if not args.dump or not (args.round_trip or args.edited and args.out):
        ap.error("--dump with --round-trip, or with --edited and --out")
    if args.round_trip:
        return round_trip(args.dump)
    if os.path.realpath(args.out).startswith(os.path.realpath(args.dump)):
        ap.error("--out is inside the game directory")
    try:
        done = [(path, *patch(tex.opened(path), files))
                for path, files in edited(args.edited, tex.packages(args.dump)).items()]
    except Refused as err:
        print("FAIL texture-import: %s" % err)
        return 1
    for path, data, changed in done:
        target = os.path.join(args.out, os.path.relpath(path, args.dump))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=os.path.dirname(target), delete=False) as fh:
            fh.write(data)
        os.replace(fh.name, target)
        print("%s: %d texture(s) changed" % (os.path.relpath(target, args.out), changed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
