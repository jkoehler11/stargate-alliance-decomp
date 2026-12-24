#!/usr/bin/env python3
"""Export every `MeshAnimation`: one glTF per set, with its skeleton and all its sequences.

umodel does not write these, and stops at the sets of package versions 129 and 130. The payload:

    property block, int32 4
    bones      name, flags, parent
    moves      root speed (3 floats), length in frames, start bone, flags, bone index list, one track per bone,
               a root track, and an empty list
    sequences  position float, name, groups, start, length in frames, notifies (time, function, object), rate
    a track    flags, rotations (4 floats), positions (3 floats), times in frames; one position can serve all times
    behind it  from package version 129 a byte and a list of bones, from 130 also a name

A set is accepted only when it reads to its last byte. The last three fields are empty in all sets but one, and their meaning is
read off that one: `sg1_p90_anim_default` has the byte set, lists the pelvis, and names `sg1_crew_oneill`. It is also the only
set whose positions are placeholders of length one, except at the root and the pelvis. So the byte says that a set only
turns bones, and the mesh it plays on gives their positions. Such a set gets no position channels for the other bones.

`--onto MESH.gltf --set FILE.gltf` puts a set on a mesh umodel exported, by bone name, so that a viewer plays it.
Files are game data and go where the caller says. `--check` needs no dump.
"""
import argparse
import array
import collections
import csv
import importlib.util
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("texture_export", os.path.join(HERE, "texture-export.py"))
tex = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tex)
COLUMNS = ["package", "set", "export", "sequence", "frames", "rate", "bones", "keys", "notifies"]
SCALE = 0.01        # umodel's: an Unreal unit as a centimetre


class Refused(Exception):
    pass


class Reader:
    def __init__(self, data, name):
        self.b, self.o, self.name_of = data, 0, name

    def unpack(self, fmt):
        v = struct.unpack_from("<" + fmt, self.b, self.o)
        self.o += struct.calcsize("<" + fmt)
        return v

    def int(self):
        return self.unpack("i")[0]

    def index(self):
        v, self.o = tex.compact(self.b, self.o)
        return v

    def name(self):
        return self.name_of(self.index())

    def count(self, size=1):
        n = self.index()
        if n < 0 or self.o + n * size > len(self.b):
            raise Refused("a list of %d at %d" % (n, self.o))
        return n

    def list(self, read):
        return [read() for _ in range(self.count())]

    def array(self, kind, width):
        n = self.count(4 * width)
        v = array.array(kind, self.b[self.o:self.o + 4 * width * n])
        if sys.byteorder == "big":
            v.byteswap()
        self.o += 4 * width * n
        return v


def track(r):
    flags = r.int()
    rot, pos, times = r.array("f", 4), r.array("f", 3), r.array("f", 1)
    n = len(times)
    if flags or len(rot) // 4 != n or len(pos) // 3 not in (n, 1 if n else 0) or any(a >= b for a, b in zip(times, times[1:])):
        raise Refused("a track of %d rotations, %d positions and %d times, flags %d" % (len(rot) // 4, len(pos) // 3, n, flags))
    return rot, pos, times


def move(r):
    start = r.o
    m = {"speed": r.unpack("3f"), "frames": r.unpack("f")[0], "start": r.int(), "flags": r.int(), "bones": r.array("i", 1)}
    m["tracks"] = r.list(lambda: track(r))
    m["root"] = track(r)
    if r.index():
        raise Refused("a list behind the root track")
    m["span"] = start, r.o
    return m


def sequence(r):
    s = {"position": r.unpack("f")[0], "name": r.name(), "groups": r.list(r.name), "start": r.int()}
    s["frames_at"], s["frames"] = r.o, r.int()
    s["notifies"] = r.list(lambda: (r.unpack("f")[0], r.name(), r.index()))
    s["rate"] = r.unpack("f")[0]
    return s


def read(data, name, version, at=0):
    """One payload from behind its property block."""
    r = Reader(data, name)
    r.o = at
    try:
        if r.int() != 4:
            raise Refused("another version of the class")
        bones = r.list(lambda: (r.name(), r.int(), r.int()))
        moves, seqs = r.list(lambda: move(r)), r.list(lambda: sequence(r))
        turns_only = r.unpack("B")[0] if version >= 129 else 0
        placed = r.list(r.int) if version >= 129 else []
        mesh = r.name() if version >= 130 else "None"
    except (struct.error, IndexError) as err:
        raise Refused("cut short at %d (%s)" % (r.o, err)) from err
    if r.o != len(data):
        raise Refused("%d bytes behind the set" % (len(data) - r.o))
    if turns_only > 1 or any(not 0 <= b < len(bones) for b in placed):
        raise Refused("the flag %d and the bones %s" % (turns_only, placed))
    if len(moves) != len(seqs) or any(len(m["tracks"]) != len(bones) for m in moves):
        raise Refused("moves, sequences and bones do not match")
    if any(p and not 0 <= p < i for i, (_n, _f, p) in enumerate(bones)):
        raise Refused("a bone in front of its parent")
    return {"bones": bones, "moves": moves, "sequences": seqs, "turns_only": bool(turns_only), "placed": placed, "mesh": mesh}


def rotation(values, root):
    """Unreal's axes to glTF's: y and z change places. The root is stored the other way round from all other bones."""
    out = array.array("f", values)
    out[1::4], out[2::4] = values[2::4], values[1::4]
    if root:
        out[3::4] = array.array("f", [-w for w in values[3::4]])
    return out


def position(values):
    out = array.array("f", [v * SCALE for v in values])
    out[1::3], out[2::3] = out[2::3], out[1::3]
    return out


def gltf(anim, name):
    """(document, binary) of one set. The rest pose is the first key of the first sequence that moves the bone."""
    blob, views, accessors, seen = bytearray(), [], [], {}

    def accessor(values, kind, bounds=False):
        raw = values.tobytes()
        if (kind, raw) in seen:
            return seen[kind, raw]
        width = {"SCALAR": 1, "VEC3": 3, "VEC4": 4}[kind]
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(raw)})
        a = {"bufferView": len(views) - 1, "componentType": 5126, "count": len(values) // width, "type": kind}
        if bounds:
            a["min"], a["max"] = [min(values)], [max(values)]
        blob.extend(raw)
        accessors.append(a)
        seen[kind, raw] = len(accessors) - 1
        return len(accessors) - 1

    nodes = [{"name": b[0]} for b in anim["bones"]]
    for i, (_n, _f, parent) in enumerate(anim["bones"]):
        if i:
            nodes[parent].setdefault("children", []).append(i)
    animations = []
    for m, s in zip(anim["moves"], anim["sequences"]):
        channels, samplers = [], []
        rate = s["rate"] or 30.0
        for i, (rot, pos, times) in enumerate(m["tracks"]):
            if not times:
                continue
            rot, pos = rotation(rot, i == 0), position(pos)
            nodes[i].setdefault("rotation", list(rot[:4]))
            nodes[i].setdefault("translation", list(pos[:3]))
            seconds = array.array("f", [t / rate for t in times])
            for path, kind, values in (("rotation", "VEC4", rot), ("translation", "VEC3", pos)):
                if path == "translation" and anim["turns_only"] and i and i not in anim["placed"]:
                    continue
                keys = seconds if len(values) // (3 if kind == "VEC3" else 4) == len(times) else seconds[:1]
                samplers.append({"input": accessor(keys, "SCALAR", True), "output": accessor(values, kind)})
                channels.append({"sampler": len(samplers) - 1, "target": {"node": i, "path": path}})
        if channels:
            animations.append({"name": s["name"], "channels": channels, "samplers": samplers, "extras": {
                "frames": s["frames"], "rate": s["rate"], "groups": s["groups"], "notifies": [n[:2] for n in s["notifies"]]}})
    doc = {"asset": {"version": "2.0", "generator": "animation-export.py"}, "scene": 0, "scenes": [{"nodes": [0]}],
           "nodes": nodes, "animations": animations, "accessors": accessors, "bufferViews": views,
           "buffers": [{"byteLength": len(blob), "uri": name + ".bin"}]}
    if anim["turns_only"]:
        doc["extras"] = {"positions": "from the mesh", "mesh": anim["mesh"]}
    return doc, bytes(blob)


def write(doc, blob, folder, name):
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, name + ".bin"), "wb") as fh:
        fh.write(blob)
    with open(os.path.join(folder, name + ".gltf"), "w", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"))


def onto(mesh_path, set_path, out):
    """The mesh document with every sequence of the set, joined by bone name. Returns (channels kept, dropped)."""
    with open(mesh_path, encoding="utf-8") as fh:
        mesh = json.load(fh)
    with open(set_path, encoding="utf-8") as fh:
        anim = json.load(fh)
    blobs = []
    for doc, path in ((mesh, mesh_path), (anim, set_path)):
        with open(os.path.join(os.path.dirname(path), doc["buffers"][0]["uri"]), "rb") as fh:
            blobs.append(fh.read())
    blobs[0] += bytes(-len(blobs[0]) % 4)
    views, accessors = len(mesh["bufferViews"]), len(mesh["accessors"])
    mesh["bufferViews"] += [dict(v, byteOffset=v["byteOffset"] + len(blobs[0])) for v in anim["bufferViews"]]
    mesh["accessors"] += [dict(a, bufferView=a["bufferView"] + views) for a in anim["accessors"]]
    joints = {mesh["nodes"][j]["name"].strip().lower(): j for j in mesh["skins"][0]["joints"]}
    kept = dropped = 0
    mesh["animations"] = []
    for a in anim["animations"]:
        channels = []
        for c in a["channels"]:
            node = joints.get(anim["nodes"][c["target"]["node"]]["name"].strip().lower())
            if node is None:
                dropped += 1
                continue
            channels.append(dict(c, target=dict(c["target"], node=node)))
            kept += 1
        samplers = [{k: v + accessors for k, v in s.items()} for s in a["samplers"]]
        mesh["animations"].append(dict(a, channels=channels, samplers=samplers))
    name = os.path.splitext(os.path.basename(out))[0]
    mesh["buffers"] = [{"byteLength": len(blobs[0]) + len(blobs[1]), "uri": name + ".bin"}]
    write(mesh, blobs[0] + blobs[1], os.path.dirname(os.path.abspath(out)), name)
    return kept, dropped


def export_package(path, folder):
    """Rows of every sequence in a package; the files go to `folder` when it is given."""
    pkg, rows = tex.opened(path), []
    version = struct.unpack_from("<H", pkg.data, 4)[0]
    for e in pkg.exports:
        if pkg.class_name_of(e) != "MeshAnimation":
            continue
        name, data = pkg.name(e["name"]), pkg.data[e["offset"]:e["offset"] + e["size"]]
        try:
            anim = read(data, pkg.name, version, tex.tags(pkg, data)[1])
        except Refused as err:
            raise Refused("%s: %s" % (name, err)) from err
        if anim["turns_only"]:
            print("  %s only turns bones; positions come from the mesh (%s)" % (name, anim["mesh"]))
        if folder:
            write(*gltf(anim, name), folder, name)
        for m, s in zip(anim["moves"], anim["sequences"]):
            rows.append([os.path.splitext(os.path.basename(path))[0], name, e["index"], s["name"], s["frames"], "%g" % s["rate"],
                         len(anim["bones"]), sum(len(t[2]) for t in m["tracks"]), len(s["notifies"])])
    return rows


def check():
    names = ["None", "root", "arm", "wave"]
    one = struct.pack("<iB8fB6fB2f", 0, 2, *([0, 0, 0, 1, 0, 0, .6, .8]), 2, 1, 2, 3, 4, 5, 6, 2, 0, 1)
    still = struct.pack("<iB4fB3fBf", 0, 1, 0, 1, 0, 0, 1, 1, 2, 3, 1, 0)
    empty = struct.pack("<iBBB", 0, 0, 0, 0)
    data = (struct.pack("<iB", 4, 2) + struct.pack("<Bii", 1, 0, 0) + struct.pack("<Bii", 2, 0, 0) + b"\1"
            + struct.pack("<4fii", 0, 0, 0, 2, 0, 4) + b"\0" + b"\2" + one + still + empty + b"\0"
            + b"\1" + struct.pack("<fBBiiBf", 0, 3, 0, 0, 2, 0, 30))
    bad = []
    for blob, version, good in ((data, 128, True), (data + bytes(2), 129, True), (data + bytes(3), 130, True),
                                (data + b"\0", 128, False), (data[:-1], 128, False), (data, 129, False)):
        try:
            read(blob, names.__getitem__, version)
            ok = True
        except Refused:
            ok = False
        if ok != good:
            bad.append("%d bytes of version %d: %s" % (len(blob), version, ok))
    doc, blob = gltf(read(data, names.__getitem__, 128), "x")
    if doc["nodes"][0]["rotation"] != [0, 0, 0, -1] or doc["nodes"][1]["rotation"] != [0, 0, 1, 0]:
        bad.append("rotations %s" % [n["rotation"] for n in doc["nodes"]])
    if [round(v, 6) for v in doc["nodes"][0]["translation"]] != [.01, .03, .02] or doc["nodes"][0]["children"] != [1]:
        bad.append("the root node %s" % doc["nodes"][0])
    turn = read(data + struct.pack("<BBiB", 1, 1, 0, 1), names.__getitem__, 130)
    if turn["mesh"] != "root" or turn["placed"] != [0] or len(gltf(turn, "x")[0]["animations"][0]["channels"]) != 3:
        bad.append("a set that only turns bones")
    if len(doc["animations"][0]["channels"]) != 4 or doc["buffers"][0]["byteLength"] != len(blob):
        bad.append("the animation")
    print("FAIL animation-export: %s" % "; ".join(bad) if bad else
          "ok   animation-export: a set reads to its last byte or not at all, axes and bones as in umodel's meshes")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dump", help="the game directory")
    ap.add_argument("--out", help="write the glTF files here, one directory per package")
    ap.add_argument("--inventory", help="write one row per sequence")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--onto", metavar="MESH.gltf")
    ap.add_argument("--set", metavar="FILE.gltf")
    args = ap.parse_args()
    if args.check:
        return check()
    if args.onto:
        print("%d channels on the mesh, %d for bones it does not have" % onto(args.onto, args.set, args.out))
        return 0
    if not args.dump:
        ap.error("--dump, --onto or --check")
    rows, refused = [], 0
    for path in tex.packages(args.dump):
        name = os.path.splitext(os.path.basename(path))[0]
        try:
            rows += export_package(path, args.out and os.path.join(args.out, name))
        except Refused as err:
            refused += 1
            print("  refused %s %s" % (name, err))
    if args.inventory:
        with open(args.inventory, "w", newline="", encoding="utf-8") as fh:
            out = csv.writer(fh, lineterminator="\n")
            out.writerow(COLUMNS)
            out.writerows(rows)
    sets = collections.Counter((r[0], r[1], r[2]) for r in rows)
    print("%s animation-export: %d sets, %d sequences, %d packages refused" % ("FAIL" if refused else "ok  ", len(sets), len(rows), refused))
    return 1 if refused else 0


if __name__ == "__main__":
    sys.exit(main())
