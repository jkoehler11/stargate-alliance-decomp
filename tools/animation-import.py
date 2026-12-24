#!/usr/bin/env python3
"""Put edited animations back into their packages: the way back from `animation-export.py` (PLAN 5.1, milestone F).

    python3 tools/animation-import.py --dump GAME_DIR --edited DIR --out NEW
    python3 tools/animation-import.py --dump GAME_DIR --round-trip     # every set out, in again, and compared
    python3 tools/animation-import.py --check                           # no dump

`--edited` holds `<package>/<set>.gltf` (or `.glb`), as `animation-export.py --out` writes it, and needs only the edited sets. A file made
with `--onto` works too: bones are found by name. Each changed package is written to `--out`, in the directory it has in the game.

A sequence is found by its name. It may get longer or shorter: its length is its last key plus one, as in the game's own.
Sequences that are not in the file stay, and a name the set does not have is refused, because no script would play it. A bone
without a channel stands in the pose of its node. A sequence that is still the exported one keeps its bytes.

In a set that only turns bones, positions come from the mesh, so positions in the file are passed over except at the root and
the bones the set lists.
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
import gltf_read  # noqa: E402


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), os.path.join(HERE, name + ".py"))
    module = sys.modules[spec.name] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


anim, writer = load("animation-export"), load("pkg-write")
tex, Refused = anim.tex, anim.Refused


def pack_array(values, width):
    if sys.byteorder == "big":
        values = array.array(values.typecode, values)
        values.byteswap()
    return writer.write_index(len(values) // width) + values.tobytes()


def pack_track(t):
    return struct.pack("<i", 0) + pack_array(t[0], 4) + pack_array(t[1], 3) + pack_array(t[2], 1)


def pack_move(m):
    return (struct.pack("<4fii", *m["speed"], m["frames"], m["start"], m["flags"]) + pack_array(m["bones"], 1)
            + writer.write_index(len(m["tracks"])) + b"".join(pack_track(t) for t in m["tracks"]) + pack_track(m["root"]) + b"\0")


def rebuilt(data, a, changed):
    """The payload with the moves in `changed` ({index: move}) written new."""
    out, at = bytearray(), 0
    for i, m in enumerate(a["moves"]):
        out += data[at:m["span"][0]]
        out += pack_move(changed[i]) if i in changed else data[m["span"][0]:m["span"][1]]
        at = m["span"][1]
    grown = len(out) - at
    out += data[at:]
    for i, m in changed.items():
        struct.pack_into("<i", out, a["sequences"][i]["frames_at"] + grown, int(m["frames"]))
    return bytes(out)


def unposition(values):
    out = array.array("f", [v / anim.SCALE for v in values])
    out[1::3], out[2::3] = out[2::3], out[1::3]
    return out


def between(times, values, width, at):
    """`values` at the times `at`, on straight lines."""
    out, i = array.array("f"), 0
    for t in at:
        while i + 1 < len(times) and times[i + 1] <= t:
            i += 1
        low = values[i * width:i * width + width]
        if i + 1 < len(times) and t > times[i]:
            part = (t - times[i]) / (times[i + 1] - times[i])
            high = values[(i + 1) * width:(i + 2) * width]
            if width == 4 and sum(x * y for x, y in zip(low, high)) < 0:
                high = [-v for v in high]
            low = [x + (y - x) * part for x, y in zip(low, high)]
        if width == 4:
            size = sum(v * v for v in low) ** 0.5
            if size < 1e-6:
                raise Refused("a rotation of length zero")
            if abs(size - 1) > 1e-3:
                low = [v / size for v in low]
        out.extend(low)
    return out


def curves(doc, a):
    """{node: {path: (seconds, values)}} of one animation of the file."""
    out = {}
    for c in a["channels"]:
        path, node = c["target"]["path"], c["target"].get("node")
        if path not in ("rotation", "translation") or node is None:
            continue                # the game stores no scales
        s = a["samplers"][c["sampler"]]
        if s.get("interpolation", "LINEAR") == "CUBICSPLINE":
            raise Refused("curves with tangents; export with sampled keys")
        times, values = doc.values(s["input"]), doc.values(s["output"])
        width = 4 if path == "rotation" else 3
        if not times or len(values) != width * len(times) or any(x >= y for x, y in zip(times, times[1:])):
            raise Refused("a channel with damaged keys")
        out.setdefault(node, {})[path] = times, values
    return out


def changed_moves(a, doc):
    """{index: move} of the sequences that differ from the set `a`."""
    names = {}
    for i, s in enumerate(a["sequences"]):
        names.setdefault(s["name"].lower(), []).append(i)
    nodes = {}
    for i, n in enumerate(doc.json.get("nodes", [])):
        nodes.setdefault(n.get("name", "").strip().lower(), []).append(i)
    joints = {j for skin in doc.json.get("skins", []) for j in skin["joints"]}
    home, turn = [], {}
    keys = [name.strip().lower() for name, _, _ in a["bones"]]
    for name in keys:                   # a few skeletons use a name twice; then the order decides
        found = nodes.get(name, [])
        found = [f for f in found if f in joints] or found
        if len(found) != keys.count(name):
            raise Refused("the bone %s is in the file %d times, in the set %d" % (name, len(found), keys.count(name)))
        turn[name] = turn.get(name, -1) + 1
        home.append(found[turn[name]])
    seen, out = {}, {}
    for number, entry in enumerate(doc.json.get("animations", [])):
        name = entry.get("name", "").lower()
        turn = seen[name] = seen.get(name, -1) + 1
        if turn >= len(names.get(name, [])):
            raise Refused("the set has no sequence %s" % (entry.get("name") or "number %d" % number))
        i = names[name][turn]
        old, rate = a["moves"][i], a["sequences"][i]["rate"] or 30.0
        have = curves(doc, entry)
        same, tracks = True, []
        first = min((c[0][0] for paths in have.values() for c in paths.values()), default=0.0)
        for b, (rot, pos, times) in enumerate(old["tracks"]):
            fixed = a["turns_only"] and b and b not in a["placed"]
            if not times:
                tracks.append((rot, pos, times))
                continue
            node, given = doc.json["nodes"][home[b]], have.get(home[b], {})
            seconds = array.array("f", [t / rate for t in times])
            was = {"rotation": (seconds, anim.rotation(rot, b == 0)),
                   "translation": (seconds if len(pos) == 3 * len(times) else seconds[:1], anim.position(pos))}
            # As bytes: four sequences of `soldier_anims` hold a NaN, which is not equal to itself.
            if all(p in given and [v.tobytes() for v in given[p]] == [v.tobytes() for v in was[p]]
                   for p in was if not (fixed and p == "translation")):
                tracks.append((rot, pos, times))
                continue
            same = False
            for path, rest in (("rotation", [0, 0, 0, 1]), ("translation", [0, 0, 0])):
                if path not in given:
                    given = dict(given, **{path: (array.array("f", [first]), array.array("f", node.get(path, rest)))})
            turns, places = given["rotation"], given["translation"]
            moves = len(places[0]) > 1 and not fixed
            keys = sorted(set(turns[0]) | set(places[0])) if moves else list(turns[0])
            new_rot = anim.rotation(between(*turns, 4, keys), b == 0)
            new_pos = pos[:3] if fixed else unposition(between(*places, 3, keys) if moves else places[1][:3])
            frames = [(k - first) * rate for k in keys]
            frames = [float(round(f)) if abs(f - round(f)) < 0.01 else f for f in frames]
            if any(x >= y for x, y in zip(frames, frames[1:])):
                raise Refused("%s has two keys at one time" % entry["name"])
            tracks.append((new_rot, new_pos, array.array("f", frames)))
        if not same:
            last = max((t[2][-1] for t in tracks if t[2]), default=0)
            out[i] = dict(old, tracks=tracks, frames=float(int(-(-last // 1)) + 1))
    return out


def sets_of(pkg):
    """(export, payload, set) of every animation set."""
    version = struct.unpack_from("<H", pkg.data, 4)[0]
    for e in pkg.exports:
        if pkg.class_name_of(e) == "MeshAnimation":
            data = pkg.data[e["offset"]:e["offset"] + e["size"]]
            yield e, data, anim.read(data, pkg.name, version, tex.tags(pkg, data)[1])


def blobs_of(pkg):
    return {e["index"]: pkg.data[e["offset"]:e["offset"] + e["size"]] for e in pkg.exports}


def one_round(path):
    """(sets, sequences, every payload the same when all its moves are written new, the glTF file changes nothing)"""
    pkg, sets, sequences, same, still = tex.opened(path), 0, 0, True, True
    with tempfile.TemporaryDirectory() as tmp:
        for e, data, a in sets_of(pkg):
            sets += 1
            sequences += len(a["moves"])
            same = same and rebuilt(data, a, dict(enumerate(a["moves"]))) == data
            anim.write(*anim.gltf(a, "x"), tmp, "x")
            still = still and changed_moves(a, gltf_read.Document(os.path.join(tmp, "x.gltf"))) == {}
    return sets, sequences, same, still


def round_trip(dump):
    paths = tex.packages(dump)
    sets = sequences = bad = 0
    with ProcessPoolExecutor(min(6, os.cpu_count() or 1)) as pool:
        for path, (n, s, same, still) in zip(paths, pool.map(one_round, paths, chunksize=2)):
            sets, sequences = sets + n, sequences + s
            if not (same and still):
                bad += 1
                print("  %s: %s" % (os.path.basename(path), "the exported file reads as an edit" if same else "written different"))
    print("%s animation-import: %d sets with %d sequences written again, %d packages differ"
          % ("FAIL" if bad or not sets else "ok  ", sets, sequences, bad))
    return 1 if bad or not sets else 0


def edited(folder, dump):
    """{package path: {export number: (payload, sequences changed)}}"""
    out = {}
    for package in sorted(os.listdir(folder)):
        paths = [p for p in tex.packages(dump) if os.path.splitext(os.path.basename(p))[0].lower() == package.lower()]
        found = [(p, e, data, a, pkg.name(e["name"])) for p in paths for pkg in [tex.opened(p)] for e, data, a in sets_of(pkg)]
        for f in sorted(os.listdir(os.path.join(folder, package))):
            stem, ext = os.path.splitext(f)
            if ext == ".bin":
                continue
            hits = [x for x in found if x[4] == stem] if ext in (".gltf", ".glb") else []
            if len(hits) != 1:
                raise Refused("%s/%s fits %d sets of the game" % (package, f, len(hits)))
            path, e, data, a, _ = hits[0]
            try:
                moves = changed_moves(a, gltf_read.Document(os.path.join(folder, package, f)))
            except (Refused, gltf_read.Unreadable) as err:
                raise Refused("%s: %s" % (stem, err)) from err
            out.setdefault(path, {})[e["index"]] = rebuilt(data, a, moves), len(moves)
    return out


def check():
    bone = [("root", 0, 0), ("arm", 0, 0)]
    f = lambda *v: array.array("f", v)
    m = {"speed": (0, 0, 0), "frames": 2.0, "start": 0, "flags": 4, "bones": array.array("i", [0, 1]), "root": (f(), f(), f()),
         "tracks": [(f(0, 0, 0, 1, 0, 0, .6, .8), f(1, 2, 3, 4, 5, 6), f(0, 1)), (f(0, 1, 0, 0), f(1, 2, 3), f(0))]}
    names = ["None", "root", "arm", "wave"]
    data = (struct.pack("<iB", 4, 2) + b"\1" + bytes(8) + b"\2" + bytes(8) + b"\1" + pack_move(m)
            + b"\1" + struct.pack("<fBBiiBf", 0, 3, 0, 0, 2, 0, 30))
    a, bad = anim.read(data, names.__getitem__, 128), []
    if [tuple(b) for b in a["bones"]] != bone or rebuilt(data, a, {0: a["moves"][0]}) != data:
        bad.append("written different")
    with tempfile.TemporaryDirectory() as tmp:
        doc, blob = anim.gltf(a, "x")
        anim.write(doc, blob, tmp, "x")
        read = gltf_read.Document(os.path.join(tmp, "x.gltf"))
        if changed_moves(a, read):
            bad.append("the exported file reads as an edit")
        # The root's rotation keys go to 0, 1/30 and 3/30 seconds: the sequence is then four frames long.
        entry, extra = read.json["animations"][0], len(read.blobs[0])
        turns = f(0, 0, 0, -1, 0, 0, 1, 0, 0, 0, 0, -1)
        read.blobs[0] += f(0, 1 / 30, 3 / 30).tobytes() + turns.tobytes()
        for at, size, kind, n in ((extra, 12, "SCALAR", 3), (extra + 12, 48, "VEC4", 3)):
            read.json["bufferViews"].append({"buffer": 0, "byteOffset": at, "byteLength": size})
            read.json["accessors"].append({"bufferView": len(read.json["bufferViews"]) - 1, "componentType": 5126, "count": n, "type": kind})
        entry["samplers"][0] = {"input": len(read.json["accessors"]) - 2, "output": len(read.json["accessors"]) - 1}
        again = anim.read(rebuilt(data, a, changed_moves(a, read)), names.__getitem__, 128)
        rot, pos, times = again["moves"][0]["tracks"][0]
        if (list(times), again["sequences"][0]["frames"], again["moves"][0]["frames"]) != ([0, 1, 3], 4, 4) or list(rot[4:8]) != [0, 1, 0, 0]:
            bad.append("an edit: %s %s" % (list(times), list(rot)))
        if [round(v, 3) for v in pos] != [1, 2, 3, 4, 5, 6, 4, 5, 6] or again["moves"][0]["tracks"][1] != a["moves"][0]["tracks"][1]:
            bad.append("the positions of an edit: %s" % list(pos))
        entry["name"] = "dance"
        try:
            changed_moves(a, read)
            bad.append("an unknown sequence was taken")
        except Refused:
            pass
    print("FAIL animation-import: %s" % "; ".join(bad) if bad else
          "ok   animation-import: a set is written back the same, an edited sequence gets its keys and its length")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dump", help="the game directory")
    ap.add_argument("--edited", help="the edited sets")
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
        work = edited(args.edited, args.dump)
    except Refused as err:
        print("FAIL animation-import: %s" % err)
        return 1
    for path, sets in work.items():
        pkg = tex.opened(path)
        data = writer.relayout_blobs(pkg, {**blobs_of(pkg), **{i: s[0] for i, s in sets.items()}})[0]
        target = os.path.join(args.out, os.path.relpath(path, args.dump))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "wb") as fh:
            fh.write(data)
        print("%s: %d sequence(s) changed, %+d bytes" % (os.path.relpath(target, args.out), sum(s[1] for s in sets.values()),
                                                         len(data) - len(pkg.data)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
