#!/usr/bin/env python3
"""Export meshes with one shape a frame (`VertMesh`) as glTF, and put edited ones back into their packages.

    python3 tools/vert-mesh.py --dump GAME_DIR --export DIR [--package NAME]
    python3 tools/vert-mesh.py --dump GAME_DIR --edited DIR --out NEW
    python3 tools/vert-mesh.py --dump GAME_DIR --round-trip     # every one exported and built again
    python3 tools/vert-mesh.py --check                          # no dump

The game has three, and no map uses one. `PACKAGE/NAME.gltf` holds the first frame, and each later frame as a morph target. Points,
coordinates and the number of triangles may change. The number of frames and the materials (`slot0 ...`) may not. An unchanged mesh keeps
its bytes.

**What a mesh stores.** A point is a whole number of steps in 11, 11 and 10 bits, so an edited one is rounded; the step is the mesh's
`scale`. The rest follows from the points and is built anew: normals (the sum of the faces' normals, 10 bits each), the corners of the first
frame, and a box and a sphere for each frame. The two lists for lower detail stay while the triangles do. With other triangles they are 0.
"""
import argparse
import array
import importlib.util
import math
import os
import re
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gltf_read  # noqa: E402
import mesh_data  # noqa: E402

_spec = importlib.util.spec_from_file_location("mesh_import", os.path.join(HERE, "mesh-import.py"))
back = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(back)
ex, tex, Refused, KIND = back.ex, back.tex, back.Refused, "VertMesh"
LIMITS = (1024, 1024, 512)


def unpacked(word):
    return tuple((v ^ half) - half for v, half in ((word & 2047, 1024), (word >> 11 & 2047, 1024), (word >> 22, 512)))


def packed(p):
    if any(not -limit <= v < limit for v, limit in zip(p, LIMITS)):
        raise Refused("a point at %s steps; a mesh reaches from -1024 to 1023, and from -512 to 511 upwards" % (tuple(p),))
    return p[0] & 2047 | (p[1] & 2047) << 11 | (p[2] & 1023) << 22


def words(b):
    return struct.unpack("<%dI" % (len(b) // 4), b)


def shape(m):
    """(corners, triangles): a corner is its place in every frame and its coordinates, a triangle three corners and a material."""
    count, frames = m["counts"]
    points = [unpacked(w) for w in words(m["vertices"])]
    corners = [(tuple(points[f * count + p] for f in range(frames)), uv)
               for p, uv in ((struct.unpack_from("<H", m["old_wedges"], i)[0], m["old_wedges"][i + 2:i + 10]) for i in range(0, len(m["old_wedges"]), 10))]
    return corners, list(struct.iter_unpack("<4H", m["old_faces"]))


def document(m, name, slots=()):
    corners, faces = shape(m)
    frames, scale = m["counts"][1], m["scale"][:3]
    blob, views, accessors, prims, materials = bytearray(), [], [], [], []

    def accessor(values, kind, component, width, target):
        raw = back.raw(values)
        blob.extend(bytes(-len(blob) % 4))
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(raw), "target": target})
        accessors.append({"bufferView": len(views) - 1, "componentType": component, "type": kind, "count": len(values) // width})
        if width == 3:
            accessors[-1].update(min=[min(values[k::3]) for k in range(3)], max=[max(values[k::3]) for k in range(3)])
        blob.extend(raw)
        return len(accessors) - 1
    slots_used = sorted({f[3] for f in faces})
    for slot in slots_used:
        triangles = [f[:3] for f in faces if f[3] == slot]
        # some corners are in no triangle; with one material they are written too, so that the numbers stay
        used = sorted({v for t in triangles for v in t}) if len(slots_used) > 1 else range(len(corners))
        number = {v: i for i, v in enumerate(used)}

        def place(f, base=None):
            """Of all used corners in frame `f`, or how far they are from frame `base`."""
            return array.array("f", [(corners[v][0][f][k] - (corners[v][0][base][k] if base is not None else 0)) * scale[k] for v in used for k in (0, 2, 1)])
        uv = array.array("f")
        uv.frombytes(b"".join(corners[v][1] for v in used))
        if sys.byteorder == "big":
            uv.byteswap()
        prims.append({"attributes": {"POSITION": accessor(place(0), "VEC3", 5126, 3, 34962), "TEXCOORD_0": accessor(uv, "VEC2", 5126, 2, 34962)},
                      "indices": accessor(array.array("H", [number[v] for t in triangles for v in t]), "SCALAR", 5123, 1, 34963),
                      "targets": [{"POSITION": accessor(place(f, 0), "VEC3", 5126, 3, 34962)} for f in range(1, frames)], "material": len(materials)})
        materials.append({"name": "slot%d %s" % (slot, slots[slot] if slot < len(slots) else "None")})
    doc = {"asset": {"version": "2.0", "generator": "vert-mesh.py"}, "scene": 0, "scenes": [{"nodes": [0]}],
           "nodes": [{"name": name, "scale": [ex.SCALE] * 3, "mesh": 0}],
           "meshes": [{"name": name, "primitives": prims, "weights": [0] * (frames - 1), "extras": {"targetNames": ["frame%d" % f for f in range(1, frames)]}}],
           "materials": materials, "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(blob), "uri": name + ".bin"}]}
    return doc, bytes(blob)


def shape_of(doc, m):
    """The file's corners and triangles, as `shape` gives them."""
    frames, scale, slots = m["counts"][1], m["scale"][:3], max(len(m["materials"]), 1)
    corners, faces = [], []
    try:
        for mesh, place in back.placed(doc):
            for p in mesh["primitives"]:
                name = doc.json["materials"][p["material"]]["name"] if "material" in p else ""
                slot = re.match(r"slot(\d+)", name)
                if not slot or int(slot[1]) >= slots:
                    raise Refused("the material %r is none of the mesh's %d; they are called slot0 and so on" % (name, slots))
                a, targets = p["attributes"], p.get("targets", [])
                if p.get("mode", 4) != 4 or "TEXCOORD_0" not in a:
                    raise Refused("%s has no triangles or no coordinates" % name)
                if len(targets) != frames - 1:
                    raise Refused("%s has %d frames and the mesh %d" % (name, len(targets) + 1, frames))
                first, uv = doc.values(a["POSITION"]), back.raw(array.array("f", doc.values(a["TEXCOORD_0"])))
                n, moves = len(first) // 3, [doc.values(t["POSITION"]) if "POSITION" in t else [0.0] * len(first) for t in targets]
                if any(len(v) != 3 * n for v in moves) or len(uv) != 8 * n:
                    raise Refused("%s has a broken list" % name)
                each = []
                for move in [None] + moves:
                    q = back.moved(first if move is None else array.array("f", map(float.__add__, first, move)), place)
                    if not all(map(math.isfinite, q)):
                        raise Refused("%s has a point that is no number" % name)
                    each.append([tuple(round(q[i + k] / scale[k]) for k in range(3)) for i in range(0, 3 * n, 3)])
                tri = list(doc.values(p["indices"]) if "indices" in p else range(n))
                if len(tri) % 3 or max(tri, default=0) >= n:
                    raise Refused("%s has a broken list" % name)
                x, y, z = place[0:3], place[4:7], place[8:11]
                if sum(x[k] * (y[(k + 1) % 3] * z[(k + 2) % 3] - y[(k + 2) % 3] * z[(k + 1) % 3]) for k in range(3)) < 0:
                    tri[1::3], tri[2::3] = tri[2::3], tri[1::3]
                faces += [(*(len(corners) + v for v in tri[i:i + 3]), int(slot[1])) for i in range(0, len(tri), 3)]
                corners += [(tuple(e[i] for e in each), uv[8 * i:8 * i + 8]) for i in range(n)]
    except (KeyError, IndexError, TypeError, ValueError, gltf_read.Unreadable) as err:
        raise Refused("the file cannot be read: %s" % err) from err
    return corners, faces


def normals(points, faces):
    """For each point the sum of its faces' unit normals, as three whole numbers around 512."""
    total = [[0.0] * 3 for _ in points]
    for t in faces:
        face = back.plane([points[i] for i in t])
        for i in t if face else ():
            for k in range(3):
                total[i][k] += face[0][k]
    out = []
    for v in total:
        size = math.sqrt(sum(x * x for x in v))
        out.append(tuple(min(1023, max(0, math.floor(x / size * 511 + 512))) if size else 512 for x in v))
    return out


def built(m, corners, faces):
    """The mesh `m` with this shape."""
    if not faces:
        raise Refused("no triangles")
    if max(len(corners), len(faces)) > 65535:
        raise Refused("more corners or triangles than a mesh can hold (65,535)")
    old, old_faces = shape(m)
    points = [struct.unpack_from("<H", m["old_wedges"], i)[0] for i in range(0, len(m["old_wedges"]), 10)]
    if len(old) != len(corners) or any(len({a[0] for a, q in zip(corners, points) if q == p}) > 1 for p in set(points)):
        number = {}                                 # other corners: a point is a place in all frames
        points = [number.setdefault(c[0], len(number)) for c in corners]
    count, frames = max(points) + 1, m["counts"][1]
    where = dict(zip(points, (c[0] for c in corners)))
    if len(where) != count:
        raise Refused("a point without a corner")
    m, words_out, turns, boxes, spheres = dict(m), [], [], [], []
    for f in range(frames):
        here = [where[i][f] for i in range(count)]
        words_out += [packed(p) for p in here]
        turns.append(normals(here, [tuple(points[v] for v in t[:3]) for t in faces]))
        box, middle, far = around(here)
        boxes.append(struct.pack("<6fB", *box, 1))
        spheres.append(struct.pack("<4f", *middle, far))
    box, middle, far = around([p for f in range(frames) for p in (where[i][f] for i in range(count))])
    m["bounds"] = (*box, 1, *middle, far)
    m["vertices"] = struct.pack("<%dI" % len(words_out), *words_out)
    m["normals"] = b"".join(struct.pack("<I", a | b << 10 | c << 20) for t in turns for a, b, c in t)
    m["boxes"], m["spheres"] = b"".join(boxes), b"".join(spheres)
    m["counts"], m["version"] = (count, frames), (m["version"][0], count)
    m["old_wedges"] = b"".join(struct.pack("<H", p) + uv for p, (_, uv) in zip(points, corners))
    m["corners"] = b"".join(struct.pack("<6f", *where[p][0], *(v - 512 for v in turns[0][p])) + uv for p, (_, uv) in zip(points, corners))
    m["old_faces"] = b"".join(struct.pack("<4H", *t) for t in faces)
    if faces != old_faces or len(corners) != len(old):
        m["face_level"], m["collapse"] = bytes(2 * len(faces)), bytes(2 * len(corners))
    return m


def around(points):
    box = [f(p[k] for p in points) for f in (min, max) for k in range(3)]
    middle = [(box[k] + box[k + 3]) / 2 for k in range(3)]
    return box, middle, max(math.dist(middle, p) for p in points) * back.SPHERE


def exported(pkg, e, folder):
    m = mesh_data.read(pkg, e)
    ex.write(*document(m, "mesh", ex.slot_names(pkg, m)), folder, "mesh")
    return m, gltf_read.Document(os.path.join(folder, "mesh.gltf"))


def changed(pkg, e, doc):
    with tempfile.TemporaryDirectory() as folder:
        m, before = exported(pkg, e, folder)
    new = shape_of(doc, m)
    return None if new == shape_of(before, m) else built(m, *new)


def drawn(corners, faces):
    return sorted((slot, *(corners[v] for v in t)) for *t, slot in faces)


def round_trip(dump):
    done, bad = 0, []
    for path in tex.packages(dump):
        pkg = tex.opened(path)
        for name, e in ex.names(pkg, KIND).items():
            with tempfile.TemporaryDirectory() as folder:
                m, doc = exported(pkg, e, folder)
            corners, faces = shape_of(doc, m)
            new = built(m, corners, faces)
            other = [k for k in m if k not in ("properties", "front") and m[k] != new[k]]
            near = sum(max(abs((a >> s & 1023) - (b >> s & 1023)) for s in (0, 10, 20)) <= 1 for a, b in zip(words(m["normals"]), words(new["normals"])))
            print("  %s %s: %d points, %d frames; other than stored: %s; normals within one step: %d of %d"
                  % (os.path.basename(path), name, *m["counts"], ", ".join(other) or "nothing", near, len(m["normals"]) // 4))
            if drawn(corners, faces) != drawn(*shape(m)):
                bad.append(name + ": other triangles")
            for want in (new, built(m, corners, faces[:-1])):
                b = mesh_data.write(KIND, want)
                if mesh_data.write(KIND, mesh_data.parse(pkg, KIND, b, 0)[0]) != b:
                    bad.append(name + ": does not read back")
            done += 1
    print("%s vert-mesh: %d built again from their files, %d faults%s" % ("FAIL" if bad or not done else "ok  ", done, len(bad), "".join("; " + b for b in bad)))
    return 1 if bad or not done else 0


def export(dump, folder, package):
    done = 0
    for path in tex.packages(dump):
        base = os.path.basename(path)
        if package and os.path.splitext(base)[0].lower() != package.lower():
            continue
        pkg = tex.opened(path)
        for name, e in ex.names(pkg, KIND).items():
            m = mesh_data.read(pkg, e)
            ex.write(*document(m, name, ex.slot_names(pkg, m)), os.path.join(folder, base), name)
            done += 1
    print("%s vert-mesh: %d written" % ("ok  " if done else "FAIL", done))
    return 0 if done else 1


def check():
    bad = []
    places = [((0, 0, 0), (0, 0, 5)), ((10, 0, 0), (10, 0, 5)), ((0, -10, 0), (0, -10, 9))]
    corners, faces = [(p, struct.pack("<2f", i, 0.5)) for i, p in enumerate(places)], [(0, 1, 2, 0)]
    m = {"counts": (3, 2), "scale": (0.1, 0.1, 0.2), "materials": [{"ref": 0}], "version": (4, 3), "collapse": b"\1\0" * 3, "face_level": b"\7\0",
         "vertices": struct.pack("<6I", *(packed(p[f]) for f in (0, 1) for p in places)),
         "old_wedges": b"".join(struct.pack("<H", i) + c[1] for i, c in enumerate(corners)), "old_faces": struct.pack("<4H", *faces[0])}
    if shape(m) != (corners, faces) or any(unpacked(packed(p)) != p for p in ((-1024, 1023, -512), (5, -6, 511))):
        bad.append("the packed points")
    with tempfile.TemporaryDirectory() as folder:
        doc, blob = document(m, "mesh")
        path = os.path.join(folder, "mesh.gltf")
        ex.write(doc, blob, folder, "mesh")
        if shape_of(gltf_read.Document(path), m) != (corners, faces):
            bad.append("the way through a file")
        doc["nodes"][0]["scale"] = [0.02, 0.01, 0.01]
        ex.write(doc, blob, folder, "mesh")
        wide = built(m, *shape_of(gltf_read.Document(path), m))
        if wide["bounds"][:6] != (0, -10, 0, 20, 0, 9) or wide["face_level"] != b"\7\0" or struct.unpack_from("<3f", wide["corners"], 12) != (0, 0, -511):
            bad.append("a wider mesh")
        for why, change in (("a frame less", lambda: doc["meshes"][0]["primitives"][0]["targets"].pop()),
                            ("another material", lambda: doc["materials"][0].update(name="slot5"))):
            doc, blob = document(m, "mesh")
            change()
            ex.write(doc, blob, folder, "mesh")
            try:
                shape_of(gltf_read.Document(path), m)
                bad.append(why + " was taken")
            except Refused:
                pass
    try:
        packed((0, 0, 512))
        bad.append("a point too far up was taken")
    except Refused:
        pass
    print("FAIL vert-mesh: %s" % "; ".join(bad) if bad else "ok   vert-mesh: a mesh with two frames comes back, a wider one is built, faults are refused")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dump", help="the game directory")
    ap.add_argument("--export", metavar="DIR")
    ap.add_argument("--package", help="export only this package, without its extension")
    ap.add_argument("--edited", help="the edited meshes")
    ap.add_argument("--out", help="write the changed packages here")
    ap.add_argument("--round-trip", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check()
    if not args.dump or not (args.export or args.round_trip or args.edited and args.out):
        ap.error("--dump with --export, --round-trip, or --edited and --out")
    if args.export:
        return export(args.dump, args.export, args.package)
    if args.round_trip:
        return round_trip(args.dump)
    if os.path.realpath(args.out).startswith(os.path.realpath(args.dump)):
        ap.error("--out is inside the game directory")
    try:
        work = back.edited(args.edited, args.dump, KIND, changed)
    except Refused as err:
        print("FAIL vert-mesh: %s" % err)
        return 1
    return back.write_packages(work, args.dump, args.out)


if __name__ == "__main__":
    sys.exit(main())
