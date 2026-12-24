#!/usr/bin/env python3
"""Put edited sounds back into their packages (PLAN 5.1, milestone F).

    python3 tools/sound-import.py --dump GAME_DIR --export PACKAGE --out DIR     # DIR/PACKAGE/<sound>.<export number>.wav
    python3 tools/sound-import.py --dump GAME_DIR --edited DIR --out NEW
    python3 tools/sound-import.py --dump GAME_DIR --round-trip                   # every package, rebuilt and compared
    python3 tools/sound-import.py --check                                        # no dump

`--edited` needs only the edited files, under the names `--export` gave them. Each package they belong to is written to `--out`,
in the directory it has in the game. The game's own files are only read.

A `Sound` is a property block, the name of the file type, a float 1.0 (not in package version 126), and a lazy array with a whole
WAV file: the file position of its end, its length, its bytes. An edited sound may have any length; everything behind it moves,
and `pkg-write.py` corrects the positions.

Most sounds are Xbox ADPCM (format tag 105): blocks of 36 bytes for 64 samples, a start value and a step index, then 4 bits a
sample. A plain 16-bit WAV put in the place of one is packed the same way, because it would take four times the memory.
"""
import argparse
import array
import importlib.util
import os
import struct
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), os.path.join(HERE, name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tex, snd, writer = load("texture-export"), load("sound-export"), load("pkg-write")
Refused = tex.Refused
PCM, ADPCM = 1, 105
BLOCK, SAMPLES = 36, 64
STEPS = [7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88, 97, 107, 118,
         130, 143, 157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724, 796, 876, 963, 1060,
         1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327, 3660, 4026, 4428, 4871, 5358, 5894, 6484,
         7132, 7845, 8630, 9493, 10442, 11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794, 32767]
TURN = [-1, -1, -1, -1, 2, 4, 6, 8]


def stored(pkg, export):
    """(bytes in front of the lazy array, WAV file) of a sound."""
    b = pkg.data[export["offset"]:export["offset"] + export["size"]]
    try:
        _, o = tex.tags(pkg, b)
        _, o = tex.compact(b, o)
        o += 4 if struct.unpack_from("<H", pkg.data, 4)[0] > 126 else 0
        end = struct.unpack_from("<I", b, o)[0]
        size, at = tex.compact(b, o + 4)
    except (IndexError, struct.error) as err:
        raise Refused("the payload is too short") from err
    if end != export["offset"] + at + size or at + size != len(b) or b[at:at + 4] != b"RIFF":
        raise Refused("the sound does not end where it says")
    return b[:o], b[at:]


def payload(front, wav):
    """The end position is written when the package is laid out."""
    return front + bytes(4) + writer.write_index(len(wav)) + wav


def chunks(wav):
    if wav[:4] != b"RIFF" or wav[8:12] != b"WAVE":
        raise Refused("not a WAV file")
    o, out = 12, {}
    while o + 8 <= len(wav):
        tag, size = struct.unpack_from("<4sI", wav, o)
        out.setdefault(tag, wav[o + 8:o + 8 + size])
        o += 8 + size + (size & 1)
    if len(out.get(b"fmt ", b"")) < 16 or not out.get(b"data"):
        raise Refused("the WAV file has no sound in it")
    return out


def wave(fmt, data):
    body = b"WAVEfmt " + struct.pack("<I", len(fmt)) + fmt + b"data" + struct.pack("<I", len(data)) + data + bytes(len(data) & 1)
    return b"RIFF" + struct.pack("<I", len(body)) + body


def step(value, index, nibble):
    size = STEPS[index]
    change = size >> 3
    if nibble & 1:
        change += size >> 2
    if nibble & 2:
        change += size >> 1
    if nibble & 4:
        change += size
    value = max(-32768, value - change) if nibble & 8 else min(32767, value + change)
    return value, max(0, min(88, index + TURN[nibble & 7]))


def unpack(data):
    """Samples of mono ADPCM. The last 4 bits of a block belong to no sample."""
    out = array.array("h")
    for at in range(0, len(data) - BLOCK + 1, BLOCK):
        value, index = struct.unpack_from("<hB", data, at)
        out.append(value)
        nibbles = [n for byte in data[at + 4:at + BLOCK] for n in (byte & 15, byte >> 4)]
        for nibble in nibbles[:SAMPLES - 1]:
            value, index = step(value, index, nibble)
            out.append(value)
    return out


def pack(samples):
    """Mono ADPCM of 16-bit samples; the last block is filled with its last sample."""
    samples = list(samples) + [samples[-1]] * (-len(samples) % SAMPLES)
    out, carried = bytearray(), 0
    for at in range(0, len(samples), SAMPLES):
        block = samples[at:at + SAMPLES]
        near = abs(block[1] - block[0])
        guess = min(range(89), key=lambda i: abs(STEPS[i] - near))
        best = None
        for start in {carried, guess, min(88, guess + 8)}:
            value, index, error, nibbles = block[0], start, 0, []
            for want in block[1:]:
                size, gap = STEPS[index], abs(want - value)
                nibble = min(7, gap * 4 // size) | (8 if want < value else 0)
                value, index = step(value, index, nibble)
                error += (want - value) ** 2
                nibbles.append(nibble)
            if best is None or error < best[0]:
                best = error, start, index, nibbles + [0]
        _, start, carried, nibbles = best
        out += struct.pack("<hBB", block[0], start, 0)
        out += bytes(a | b << 4 for a, b in zip(nibbles[::2], nibbles[1::2]))
    return bytes(out)


def fitted(new, old):
    """The WAV file to store for the edited file `new` in the place of `old`."""
    if new == old:
        return old
    have, want = chunks(new), chunks(old)
    tag, channels, rate, _, align, bits = struct.unpack_from("<HHIIHH", have[b"fmt "])
    old_tag, old_channels = struct.unpack_from("<HH", want[b"fmt "])
    if channels != old_channels:
        raise Refused("the file has %d channel(s), the game's sound %d" % (channels, old_channels))
    if not 8000 <= rate <= 48000:
        raise Refused("%d Hz; use 8000 to 48000" % rate)
    data = have[b"data"]
    if tag == PCM and bits == 16:
        data = data[:len(data) - len(data) % align]
        if old_tag != ADPCM:
            return wave(have[b"fmt "][:16], data)
        if channels != 1:
            raise Refused("only mono can be packed")
        samples = array.array("h", data)
        if sys.byteorder == "big":
            samples.byteswap()
        if not samples:
            raise Refused("the WAV file has no sound in it")
        return wave(struct.pack("<HHIIHHHH", ADPCM, 1, rate, rate * BLOCK // SAMPLES, BLOCK, 4, 2, SAMPLES), pack(samples))
    if tag == ADPCM and align == BLOCK * channels and have[b"fmt "][16:20] == struct.pack("<HH", 2, SAMPLES):
        return wave(have[b"fmt "], data)
    raise Refused("format %d with %d bits; save a 16-bit PCM WAV" % (tag, bits))


def sounds_of(pkg):
    return [e for e in pkg.exports if pkg.class_name_of(e) == "Sound"]


def rebuilt(pkg, wavs):
    """The package with every sound in `wavs` ({export number: WAV file}) laid out again."""
    blobs = {e["index"]: pkg.data[e["offset"]:e["offset"] + e["size"]] for e in pkg.exports}
    for e in sounds_of(pkg):
        if e["index"] in wavs:
            front, _ = stored(pkg, e)
            blobs[e["index"]] = payload(front, wavs[e["index"]])
    return writer.relayout_blobs(pkg, blobs)[0]


def reread(data):
    """The package read again from its bytes."""
    with tempfile.NamedTemporaryFile(suffix=".uax") as fh:
        fh.write(data)
        fh.flush()
        return tex.opened(fh.name)


def verified(pkg, wavs):
    """`rebuilt`, read back: every object is where the table says, sounds hold what they should, the rest is as it was."""
    data = rebuilt(pkg, wavs)
    new = reread(data)
    if len(new.exports) != len(pkg.exports):
        raise Refused("the package lost objects")
    for old, e in zip(pkg.exports, new.exports):
        if pkg.class_name_of(old) == "Sound":
            if stored(new, e)[1] != wavs.get(old["index"], stored(pkg, old)[1]):
                raise Refused("%s does not read back" % pkg.name(old["name"]))
        elif pkg.class_name_of(old) not in writer.LAZY_ARRAYS and (
                new.data[e["offset"]:e["offset"] + e["size"]] != pkg.data[old["offset"]:old["offset"] + old["size"]]):
            raise Refused("%s changed" % pkg.name(old["name"]))
    return data


def packages(dump):
    return sorted(os.path.join(d, f) for d, _, files in os.walk(dump) for f in files
                  if f.lower().endswith((".uax", ".utx")))


def one_round(path):
    """(sounds, same bytes when rebuilt, everything readable after the first sound grew)"""
    pkg = tex.opened(path)
    wavs = {e["index"]: stored(pkg, e)[1] for e in sounds_of(pkg)}
    if not wavs:
        return 0, True, True
    same = rebuilt(pkg, wavs) == pkg.data
    first = min(wavs)
    parts = chunks(wavs[first])
    grown = {first: wave(parts[b"fmt "], parts[b"data"] + parts[b"data"][:BLOCK * 1000])}
    try:
        verified(pkg, grown)
        return len(wavs), same, True
    except Refused:
        return len(wavs), same, False


def round_trip(dump):
    paths, bad, files, sounds = packages(dump), 0, 0, 0
    with ProcessPoolExecutor(min(6, os.cpu_count() or 1)) as pool:
        for path, (count, same, moved) in zip(paths, pool.map(one_round, paths)):
            files += bool(count)
            sounds += count
            if not (same and moved):
                bad += 1
                print("  %s: %s" % (os.path.basename(path), "comes back different" if not same else "does not read after a move"))
    print("%s sound-import: %d sounds, %d of %d packages identical when rebuilt and readable when a sound grows"
          % ("FAIL" if bad or not files else "ok  ", sounds, files - bad, files))
    return 1 if bad or not files else 0


def named(folder, dump):
    """{package path: {export number: WAV file}}; a file that fits no sound is an error."""
    found = {}
    for package in sorted(os.listdir(folder)):
        paths = [p for p in packages(dump) if os.path.splitext(os.path.basename(p))[0].lower() == package.lower()]
        for f in sorted(os.listdir(os.path.join(folder, package))):
            stem, ext = os.path.splitext(f)
            name, _, number = stem.rpartition(".")
            hits = [p for p in paths if ext == ".wav" and number.isdigit()
                    for k in [tex.opened(p)] if any(e["index"] == int(number) and snd.safe(k.name(e["name"])) == name
                                                    for e in sounds_of(k))]
            if len(hits) != 1:
                raise Refused("%s/%s fits %d sounds of the game" % (package, f, len(hits)))
            with open(os.path.join(folder, package, f), "rb") as fh:
                found.setdefault(hits[0], {})[int(number)] = fh.read()
    return found


def check():
    bad = []
    tone = [int(9000 * ((i * 7 % 100) / 50 - 1)) if i % 640 < 320 else i % 50 for i in range(1000)]
    back = unpack(pack(tone))
    noise = sum((a - b) ** 2 for a, b in zip(tone, back))
    smooth = [round(8000 * (1 - abs((i % 80) / 20 - 2))) for i in range(6400)]
    loss = sum((a - b) ** 2 for a, b in zip(smooth, unpack(pack(smooth)))) / sum(a * a for a in smooth)
    if len(back) != 1024 or not noise or loss > 0.002:
        bad.append("packing loses %.4f" % loss)
    if unpack(struct.pack("<hBB", 100, 0, 0) + b"\x7f" + bytes(31))[:3].tolist() != [100, 89, 119]:
        bad.append("the order of the samples")
    pcm = wave(struct.pack("<HHIIHH", PCM, 1, 22050, 44100, 2, 16), array.array("h", smooth).tobytes())
    old = wave(struct.pack("<HHIIHHHH", ADPCM, 1, 22050, 12403, 36, 4, 2, 64), bytes(36))
    new = fitted(pcm, old)
    if chunks(new)[b"fmt "][:2] != b"\x69\0" or len(chunks(new)[b"data"]) != 3600 or fitted(old, old) is not old:
        bad.append("a PCM file in the place of an ADPCM one")
    for name, file in (("stereo", wave(struct.pack("<HHIIHH", PCM, 2, 22050, 88200, 4, 16), bytes(8))),
                       ("float", wave(struct.pack("<HHIIHH", 3, 1, 22050, 88200, 4, 32), bytes(8))), ("no WAV", b"abc")):
        try:
            fitted(file, old)
            bad.append("%s was taken" % name)
        except Refused:
            pass
    print("FAIL sound-import: %s" % "; ".join(bad) if bad else
          "ok   sound-import: a 16-bit file is packed to ADPCM and back, stereo and float are refused")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dump", help="the game directory")
    ap.add_argument("--export", metavar="PACKAGE", help="write the sounds of a package to --out")
    ap.add_argument("--edited", help="the edited sounds")
    ap.add_argument("--out")
    ap.add_argument("--round-trip", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check()
    if not args.dump or not (args.round_trip or args.out and (args.edited or args.export)):
        ap.error("--dump with --round-trip, or --out with --export or --edited")
    if args.round_trip:
        return round_trip(args.dump)
    if os.path.realpath(args.out).startswith(os.path.realpath(args.dump)):
        ap.error("--out is inside the game directory")
    if args.export:
        paths = [p for p in packages(args.dump) if os.path.splitext(os.path.basename(p))[0].lower() == args.export.lower()]
        total = 0
        for path in paths:
            pkg = tex.opened(path)
            for e in sounds_of(pkg):
                folder = os.path.join(args.out, os.path.splitext(os.path.basename(path))[0])
                os.makedirs(folder, exist_ok=True)
                with open(os.path.join(folder, "%s.%d.wav" % (snd.safe(pkg.name(e["name"])), e["index"])), "wb") as fh:
                    fh.write(stored(pkg, e)[1])
                total += 1
        print("%d sounds" % total)
        return 0 if total else 1
    try:
        done = []
        for path, files in named(args.edited, args.dump).items():
            pkg, wavs = tex.opened(path), {}
            for e in sounds_of(pkg):
                if e["index"] in files:
                    try:
                        wavs[e["index"]] = fitted(files[e["index"]], stored(pkg, e)[1])
                    except Refused as err:
                        raise Refused("%s: %s" % (pkg.name(e["name"]), err)) from err
            done.append((path, verified(pkg, wavs), len(wavs)))
    except Refused as err:
        print("FAIL sound-import: %s" % err)
        return 1
    for path, data, count in done:
        target = os.path.join(args.out, os.path.relpath(path, args.dump))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "wb") as fh:
            fh.write(data)
        print("%s: %d sound(s) put in, %+d bytes" % (os.path.relpath(target, args.out), count, len(data) - os.path.getsize(path)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
