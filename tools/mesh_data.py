#!/usr/bin/env python3
"""The stored form of `StaticMesh`, `SkeletalMesh` and `VertMesh`, read to the last byte and written back.

    python3 tools/mesh_data.py --dump GAME_DIR     # every mesh of the game, read and written, compared
    python3 tools/mesh_data.py --check             # no dump

One description per class (`static_mesh`, `skeletal_mesh`) serves reading and writing, so the two cannot differ. A mesh is a
dict: numbers as tuples, arrays as bytes (their element size stands in the description), groups as lists of dicts.

A lazy array starts with the file position of its own end. Reading checks it, writing sets it for the place the payload gets.
A skeletal mesh has 10 of them with one level of detail and 22 with four.

Package version 126 (one mesh, `teltak`) has another collision tree. Its mesh has a `step`; the triangles are kept in the newer form.
"""
import argparse
import collections
import importlib.util
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("texture_export", os.path.join(HERE, "texture-export.py"))
tex = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tex)
Refused = tex.Refused


def index(value):
    v, out = abs(value), bytearray()
    first, v = v & 0x3F | (0x80 if value < 0 else 0), v >> 6
    out.append(first | (0x40 if v else 0))
    while v:
        out.append(v & 0x7F | (0x80 if v >> 7 else 0))
        v >>= 7
    return bytes(out)


class Reading:
    def __init__(self, data, at, base):
        self.b, self.o, self.base, self.lazies = data, at, base, []

    def numbers(self, m, name, fmt):
        m[name] = struct.unpack_from("<" + fmt, self.b, self.o)
        self.o += struct.calcsize("<" + fmt)

    def index(self, m, name):
        m[name], self.o = tex.compact(self.b, self.o)

    def _count(self, size):
        n, self.o = tex.compact(self.b, self.o)
        if n < 0 or self.o + n * size > len(self.b):
            raise Refused("a list of %d at %d" % (n, self.o))
        return n

    def array(self, m, name, size):
        n = self._count(size)
        m[name] = self.b[self.o:self.o + n * size]
        self.o += n * size

    def _lazy_end(self):
        self.lazies.append(self.o)
        end = struct.unpack_from("<I", self.b, self.o)[0] - self.base
        self.o += 4
        return end

    def lazy(self, m, name, size):
        end = self._lazy_end()
        self.array(m, name, size)
        if self.o != end:
            raise Refused("%s ends at %d and not at %d" % (name, self.o, end))

    def triangles(self, m, name):
        """Lazy, and each triangle says how many sets of texture coordinates it has. Kept as (count, bytes)."""
        end = self._lazy_end()
        n = self._count(1)
        start = self.o
        for _ in range(n):
            sets = struct.unpack_from("<i", self.b, self.o + 36)[0]
            if not 0 < sets <= 8:
                raise Refused("a triangle with %d sets of coordinates" % sets)
            self.o += 60 + 24 * sets
        if self.o != end:
            raise Refused("%s ends at %d and not at %d" % (name, self.o, end))
        m[name] = n, self.b[start:self.o]

    def old_triangles(self, m, name):
        """The material is one byte in the file, and 16 bits in the mesh."""
        self.array(m, name, 7)
        m[name] = b"".join(m[name][i:i + 7] + b"\0" for i in range(0, len(m[name]), 7))

    def group(self, m, name, describe):
        m[name] = []
        for _ in range(self._count(1)):
            item = {}
            describe(self, item)
            m[name].append(item)


class Writing:
    def __init__(self, front, base):
        self.b, self.base = bytearray(front), base

    def numbers(self, m, name, fmt):
        self.b += struct.pack("<" + fmt, *m[name])

    def index(self, m, name):
        self.b += index(m[name])

    def array(self, m, name, size):
        if len(m[name]) % size:
            raise Refused("%s is cut" % name)
        self.b += index(len(m[name]) // size) + m[name]

    def _close(self, at):
        struct.pack_into("<I", self.b, at, self.base + len(self.b))

    def lazy(self, m, name, size):
        at = len(self.b)
        self.b += bytes(4)
        self.array(m, name, size)
        self._close(at)

    def triangles(self, m, name):
        at = len(self.b)
        self.b += bytes(4) + index(m[name][0]) + m[name][1]
        self._close(at)

    def old_triangles(self, m, name):
        t = m[name]
        if any(t[7::8]):
            raise Refused("a material above 255")
        self.b += index(len(t) // 8) + b"".join(t[i:i + 7] for i in range(0, len(t), 8))

    def group(self, m, name, describe):
        self.b += index(len(m[name]))
        for item in m[name]:
            describe(self, item)


def static_mesh(io, m):
    io.numbers(m, "bounds", "6fB4f")                # box, valid, sphere
    io.array(m, "sections", 14)                     # strips int; first index, first vertex, last vertex, a count that can be larger, triangles
    io.numbers(m, "render_box", "6fB")
    io.array(m, "vertices", 24)                     # position, normal
    io.numbers(m, "vertices_revision", "i")
    io.array(m, "colours", 4)
    io.numbers(m, "colours_revision", "i")
    io.array(m, "alphas", 4)
    io.numbers(m, "alphas_revision", "i")

    def coordinates(io, s):
        io.array(s, "uv", 8)
        io.numbers(s, "stream", "2i")               # number of the set, revision
    io.group(m, "coordinates", coordinates)
    io.array(m, "indices", 2)
    io.numbers(m, "indices_revision", "i")
    io.array(m, "edges", 2)                         # for the wire frame, a strip
    io.numbers(m, "edges_revision", "i")
    io.index(m, "collision_model")
    if "step" in m:                                 # version 126
        io.old_triangles(m, "collision_triangles")
        io.array(m, "nodes", 20)                    # triangle; next in its plane, tree before it, tree behind it, or 65535; box in steps
        io.numbers(m, "step", "3f")
    else:
        io.array(m, "nodes", 32)                    # collision tree: box; leaf int; triangles and first, or two children
        io.array(m, "collision_triangles", 8)       # three vertices, material
    io.array(m, "tangents", 12)                     # none, or one a vertex
    io.numbers(m, "revision", "i")
    io.triangles(m, "triangles")
    io.numbers(m, "version", "i")
    io.index(m, "karma")
    io.numbers(m, "last", "i")


def detail(io, m):
    io.array(m, "skin", 4)                          # per vertex: words of bone and weight, two floats; then -1
    io.array(m, "skin_points", 16)                  # position, packed normal
    io.numbers(m, "dynamic", "i")                   # vertices
    io.array(m, "smooth_sections", 18)
    io.array(m, "rigid_sections", 18)
    io.array(m, "smooth_indices", 2)
    io.numbers(m, "smooth_revision", "i")
    io.array(m, "rigid_indices", 2)
    io.numbers(m, "rigid_revision", "4i")
    io.array(m, "rigid_vertices", 32)               # position, normal, coordinates
    io.lazy(m, "influences", 8)                     # weight, point, bone
    io.lazy(m, "wedges", 10)                        # point, coordinates
    io.lazy(m, "faces", 8)                          # three wedges, material
    io.lazy(m, "points", 12)
    io.numbers(m, "distance", "2f4i")


def mesh(io, m):
    """What `SkeletalMesh` and `VertMesh` have in common."""
    io.numbers(m, "bounds", "6fB4f")
    io.numbers(m, "version", "2i")                  # 4, vertices
    io.array(m, "vertices", 4)                      # of a `VertMesh`: 11, 11 and 10 bits, for each frame all points
    io.group(m, "materials", lambda io, s: io.index(s, "ref"))
    io.numbers(m, "scale", "6f3i")                  # scale, origin, rotation
    io.array(m, "face_level", 2)
    io.array(m, "old_faces", 8)
    io.array(m, "collapse", 2)
    io.array(m, "old_wedges", 10)
    io.array(m, "material_flags", 8)
    io.numbers(m, "levels", "3fi2f")
    io.numbers(m, "impostor", "i")
    io.index(m, "impostor_material")
    io.numbers(m, "impostor_place", "3f3i3f4B3i")
    io.numbers(m, "tessellation", "f")


def vert_mesh(io, m):
    mesh(io, m)
    io.array(m, "corners", 32)                      # of the first frame: position, normal, coordinates
    io.numbers(m, "corners_revision", "i")
    io.numbers(m, "unknown", "2B")                  # 0 in all three meshes: two empty lists or references

    def sequence(io, s):
        io.numbers(s, "zero", "i")
        io.index(s, "name")
        io.numbers(s, "groups", "B")                # 0 in all of them
        io.numbers(s, "range", "2i")                # first frame, frames
        io.numbers(s, "notifies", "B")              # 0 in all of them
        io.numbers(s, "rate", "f")
    io.group(m, "sequences", sequence)
    io.array(m, "normals", 4)                       # 10 bits each, for each frame all points
    io.numbers(m, "counts", "2i")                   # points, frames
    io.array(m, "boxes", 25)                        # one a frame
    io.array(m, "spheres", 16)


def skeletal_mesh(io, m):
    mesh(io, m)
    io.array(m, "points_2", 12)

    def bone(io, s):
        io.index(s, "name")
        io.numbers(s, "bone", "i4f3ff3f2i")         # flags, rotation, position, length, size, children, parent
    io.group(m, "bones", bone)
    io.index(m, "animation")
    io.numbers(m, "depth", "i")

    def weights(io, s):
        io.array(s, "indices", 2)
        io.numbers(s, "first", "i")
    io.group(m, "weights", weights)
    io.array(m, "bone_influences", 4)
    io.group(m, "aliases", lambda io, s: io.index(s, "name"))
    io.group(m, "attached", lambda io, s: io.index(s, "name"))
    io.array(m, "attached_places", 48)
    io.group(m, "details", detail)
    io.index(m, "unknown_ref")
    io.lazy(m, "points", 12)
    io.lazy(m, "wedges", 10)
    io.lazy(m, "faces", 12)                         # three wedges, two material bytes, smoothing groups
    io.lazy(m, "influences", 8)
    io.lazy(m, "collapse_wedges", 2)
    io.lazy(m, "face_levels", 2)
    io.numbers(m, "zero", "i")
    io.index(m, "karma")

    def sphere(io, s):
        io.index(s, "bone")
        io.numbers(s, "shape", "4f3i")

    def box(io, s):
        io.index(s, "bone")
        io.numbers(s, "shape", "6f3i")
    io.group(m, "spheres", sphere)
    io.group(m, "boxes", box)
    io.group(m, "models", lambda io, s: io.index(s, "ref"))
    io.index(m, "collision_mesh")


CLASSES = {"StaticMesh": static_mesh, "SkeletalMesh": skeletal_mesh, "VertMesh": vert_mesh}


def parse(pkg, kind, b, base):
    """(mesh, where `b` keeps the file positions of its lazy arrays), for the payload `b` at the file position `base`."""
    old = struct.unpack_from("<H", pkg.data, 4)[0] < 127
    if old and kind == "SkeletalMesh":
        raise Refused("package version 126 may store a model in another way, and has none")
    m = {"step": None} if old and kind == "StaticMesh" else {}
    try:
        m["properties"], at = tex.tags(pkg, b)
        m["front"] = b[:at]
        io = Reading(b, at, base)
        CLASSES[kind](io, m)
    except (struct.error, IndexError) as err:
        raise Refused("the payload is too short") from err
    if io.o != len(b):
        raise Refused("%d bytes behind the mesh" % (len(b) - io.o))
    if kind == "VertMesh" and any(s["groups"] != (0,) or s["notifies"] != (0,) for s in m["sequences"]):
        raise Refused("a sequence with groups or notifies")
    return m, io.lazies


def read(pkg, export):
    at = export["offset"]
    return parse(pkg, pkg.class_name_of(export), pkg.data[at:at + export["size"]], at)[0]


def write(kind, m, base=0):
    io = Writing(m["front"], base)
    CLASSES[kind](io, m)
    return bytes(io.b)


def compare(dump):
    count, bad = collections.Counter(), 0
    for path in tex.packages(dump):
        pkg = tex.opened(path)
        for e in pkg.exports:
            kind = pkg.class_name_of(e)
            if kind not in CLASSES:
                continue
            try:
                same = write(kind, read(pkg, e), e["offset"]) == pkg.data[e["offset"]:e["offset"] + e["size"]]
            except Refused as err:
                same = False
                print("  %s: %s" % (pkg.name(e["name"]), err))
            count[kind] += 1
            bad += not same
    print("%s mesh_data: %s read to the last byte and written the same, %d differ"
          % ("FAIL" if bad or not count else "ok  ", ", ".join("%d %s" % (n, k) for k, n in sorted(count.items(), reverse=True)), bad))
    return 1 if bad or not count else 0


def check():
    bad = []

    class Package:
        data = struct.pack("<IHH", 0, 128, 4)
        name = staticmethod(["None"].__getitem__)

        def __init__(self, kind, payload, base):
            self.kind, self.data = kind, self.data + bytes(base - 8) + payload

        def class_name_of(self, e):
            return self.kind
    if [tex.compact(index(v), 0) for v in (0, 63, 64, -64, 70000)] != [(v, len(index(v))) for v in (0, 63, 64, -64, 70000)]:
        bad.append("an index")
    zero = {"front": b"\0"}

    class Blank(Writing):
        """Fills a mesh with small values of the right shape."""
        def numbers(self, m, name, fmt):
            m[name] = struct.unpack("<" + fmt, bytes(struct.calcsize("<" + fmt)))

        def index(self, m, name):
            m[name] = 0

        def array(self, m, name, size):
            m[name] = bytes(range(size)) * 3

        lazy = array

        def old_triangles(self, m, name):
            m[name] = bytes(range(7)) + bytes(9)

        def triangles(self, m, name):
            m[name] = 2, (bytes(36) + struct.pack("<i", 1) + bytes(44)) + (bytes(36) + struct.pack("<i", 2) + bytes(68))

        def group(self, m, name, describe):
            m[name] = [{}, {}]
            for item in m[name]:
                describe(self, item)
    for kind, lazies, version in (("StaticMesh", 1, 128), ("StaticMesh", 1, 126), ("SkeletalMesh", 14, 128), ("VertMesh", 0, 128)):
        Package.data = struct.pack("<IHH", 0, version, 4)
        m = dict(zero, **({"step": None} if version == 126 else {}))
        CLASSES[kind](Blank(b"", 0), m)
        blob = write(kind, m, 100)
        e = {"offset": 100, "size": len(blob)}
        pkg = Package(kind, blob, 100)
        got = read(pkg, e)
        got.pop("properties")
        if got != m or len(parse(pkg, kind, blob, 100)[1]) != lazies:
            bad.append("%s does not come back" % kind)
        for other, at, size in ((Package(kind, blob, 101), 101, len(blob)), (Package(kind, blob + b"\0", 100), 100, len(blob) + 1))[not lazies:]:
            try:
                read(other, {"offset": at, "size": size})
                bad.append("%s at a wrong place or with a rest was taken" % kind)
            except Refused:
                pass
    print("FAIL mesh_data: %s" % "; ".join(bad) if bad else
          "ok   mesh_data: the classes and the old form come back as written, a moved or longer payload is refused")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dump", help="the game directory")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    return compare(args.dump) if args.dump else check()


if __name__ == "__main__":
    sys.exit(main())
