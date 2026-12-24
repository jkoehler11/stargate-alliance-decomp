#!/usr/bin/env python3
"""The part behind the properties of a `Palette`, `KMeshProps`, `Polys` or `Model`, as lists and back (used by material-files.py).

A layout is a list of (name, form). A form is a `struct` format, `INDEX` (a compact number), `OBJECT`, `NAME`, `BYTES` and a number
(shown as hex), a layout of its own, or a list with one form: an array with its count in front.

    python3 tools/shape_data.py --check
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mesh_data  # noqa: E402

Refused = mesh_data.Refused
INDEX, OBJECT, NAME = "index", "object", "name"
MATRIX, VECTOR, BOX = "<16f", "<3f", "<6fB"

PALETTE = [("colours", ["<4B"])]
# Unreal's `FKAggregateGeom`: solids of physics, each with its own matrix.
KMESH = [("inertia", "<6f"), ("centre_of_mass", VECTOR),
         ("spheres", [[("matrix", MATRIX), ("radius", "<f")]]),
         ("boxes", [[("matrix", MATRIX), ("size", VECTOR)]]),
         ("cylinders", [[("matrix", MATRIX), ("radius", "<f"), ("length", "<f")]]),
         ("convex", [[("matrix", MATRIX), ("points", [VECTOR])]])]
POLYGON = [("base", VECTOR), ("normal", VECTOR), ("texture_u", VECTOR), ("texture_v", VECTOR)]
POLYGON_END = [("flags", "<I"), ("actor", OBJECT), ("material", OBJECT), ("item", NAME), ("link", INDEX), ("brush_polygon", INDEX),
               ("light_map_scale", "<f")]
NODE = [("plane", "<4f"), ("zone_mask", "<Q"), ("flags", "<B"), ("first_vertex", INDEX), ("surface", INDEX), ("back", INDEX),
        ("front", INDEX), ("same_plane", INDEX), ("collision_bound", INDEX), ("render_bound", INDEX), ("sphere", "<4f"),
        ("unused", ("bytes", 16)), ("zones", "<2B"), ("vertices", "<B"), ("leaves", "<2i"), ("section", "<i"), ("section_vertex", "<i"),
        ("light_map", "<i")]
SURFACE = [("material", OBJECT), ("flags", "<I"), ("base", INDEX), ("normal", INDEX), ("texture_u", INDEX), ("texture_v", INDEX),
           ("brush_polygon", INDEX), ("actor", OBJECT), ("plane", "<4f"), ("light_map_scale", "<f")]
MODEL = [("box", BOX), ("sphere", "<4f"), ("vectors", [VECTOR]), ("points", [VECTOR]), ("nodes", [NODE]), ("surfaces", [SURFACE]),
         ("vertices", [[("point", INDEX), ("side", INDEX)]]), ("shared_sides", "<i"), ("zones", "<i"), ("polygons", OBJECT),
         ("bounds", [BOX]), ("leaf_hulls", ["<i"]),
         ("leaves", [[("zone", INDEX), ("permeating", INDEX), ("volumetric", INDEX), ("visible_zones", "<Q")]]),
         ("lights", [OBJECT]), ("root_outside", "<i"), ("linked", "<i"), ("empty", ("bytes", 3))]
LAYOUTS = {"Palette": PALETTE, "KMeshProps": KMESH, "Model": MODEL}
CLASSES = (*LAYOUTS, "Polys")


def read(form, b, o, names):
    """(value, where it ends)."""
    if isinstance(form, tuple):
        if o + form[1] > len(b):
            raise IndexError
        return b[o:o + form[1]].hex(), o + form[1]
    if isinstance(form, list) and isinstance(form[0], tuple) and len(form[0]) == 2 and form[0][0] != "bytes":
        out = {}
        for name, part in form:
            out[name], o = read(part, b, o, names)
        return out, o
    if isinstance(form, list):
        count, o = mesh_data.tex.compact(b, o)
        if not 0 <= count <= len(b) - o:
            raise Refused("an array of %d" % count)
        out = []
        for _ in range(count):
            value, o = read(form[0], b, o, names)
            out.append(value)
        return out, o
    if form in (INDEX, OBJECT, NAME):
        v, o = mesh_data.tex.compact(b, o)
        return (v if form == INDEX else names.text(v) if form == OBJECT else names.pkg.name(v)), o
    v = struct.unpack_from(form, b, o)
    return (list(v) if len(v) > 1 else v[0]), o + struct.calcsize(form)


def write(form, v, names):
    if isinstance(form, tuple):
        raw = bytes.fromhex(v)
        if len(raw) != form[1]:
            raise Refused("%d bytes instead of %d" % (len(raw), form[1]))
        return raw
    if isinstance(form, list) and isinstance(form[0], tuple) and len(form[0]) == 2 and form[0][0] != "bytes":
        if set(v) != {name for name, _ in form}:
            raise Refused("the fields %s" % ", ".join(sorted(set(v) ^ {name for name, _ in form})))
        return b"".join(write(part, v[name], names) for name, part in form)
    if isinstance(form, list):
        return mesh_data.index(len(v)) + b"".join(write(form[0], x, names) for x in v)
    if form in (INDEX, OBJECT, NAME):
        return mesh_data.index(v if form == INDEX else names.ref(v) if form == OBJECT else names.name(v))
    return struct.pack(form, *(v if isinstance(v, list) else [v]))


def polygons(b, o, names):
    """A polygon has the number of its points in front and the points themselves in the middle."""
    count, room = struct.unpack_from("<2i", b, o)
    if count != room:
        raise Refused("room for %d polygons, and %d of them" % (room, count))
    out, o = [], o + 8
    for _ in range(count):
        corners, o = mesh_data.tex.compact(b, o)
        first, o = read(POLYGON, b, o, names)
        points = []
        for _ in range(corners):
            point, o = read(VECTOR, b, o, names)
            points.append(point)
        last, o = read(POLYGON_END, b, o, names)
        out.append({**first, "points": points, **last})
    return out, o


def polygon_bytes(polys, names):
    out = struct.pack("<2i", len(polys), len(polys))
    first, last = [n for n, _ in POLYGON], [n for n, _ in POLYGON_END]
    for p in polys:
        if set(p) != {*first, *last, "points"}:
            raise Refused("the fields of a polygon")
        out += mesh_data.index(len(p["points"])) + write(POLYGON, {n: p[n] for n in first}, names)
        out += b"".join(write(VECTOR, x, names) for x in p["points"]) + write(POLYGON_END, {n: p[n] for n in last}, names)
    return out


def tail(kind, b, o, names):
    """What stands behind the properties, which end at `o`."""
    if kind == "Polys":
        found, end = polygons(b, o, names)
        out = {"polygons": found}
    else:
        out, end = read(LAYOUTS[kind], b, o, names)
    if end != len(b):
        raise Refused("%d bytes are left" % (len(b) - end))
    return out


def broken_link(m):
    """The first number of a model that points at nothing, or None. Vertices that no node uses are not looked at: in 24 shipped
    models they hold what was in the editor's memory."""
    size = {k: len(m[k]) for k in ("vectors", "points", "nodes", "surfaces", "vertices", "bounds", "leaf_hulls")}
    links = [("node", n, (("surface", "surfaces"), ("back", "nodes"), ("front", "nodes"), ("same_plane", "nodes"),
                          ("collision_bound", "leaf_hulls"), ("render_bound", "bounds"))) for n in m["nodes"]]
    links += [("surface", s, (("base", "points"), ("normal", "vectors"), ("texture_u", "vectors"), ("texture_v", "vectors")))
              for s in m["surfaces"]]
    for what, row, fields in links:
        for field, target in fields:
            if not -1 <= row[field] < size[target]:
                return "%s %s %d of %d" % (what, field, row[field], size[target])
    for n in m["nodes"]:
        used = m["vertices"][n["first_vertex"]:][:n["vertices"]] if n["first_vertex"] >= 0 else []
        if len(used) != n["vertices"] or any(not 0 <= v["point"] < size["points"] for v in used):
            return "node vertices from %d" % n["first_vertex"]
    return None


def tail_bytes(kind, doc, names):
    if kind == "Polys":
        return polygon_bytes(doc["polygons"], names)
    fields = {name: doc[name] for name, _ in LAYOUTS[kind]}
    if kind == "Model" and broken_link(fields):
        raise Refused(broken_link(fields))
    return write(LAYOUTS[kind], fields, names)


def check():
    class Names:
        class pkg:
            name = staticmethod(lambda i: "n%d" % i)

        text = staticmethod(lambda i: "o%d" % i if i else None)
        ref = name = staticmethod(lambda t: int(t[1:]) if t else 0)
    zero = {"plane": [0.0, 0.0, 1.0, 5.0], "zone_mask": 0, "flags": 0, "first_vertex": 0, "surface": 0, "back": -1, "front": -1,
            "same_plane": -1, "collision_bound": -1, "render_bound": 0, "sphere": [0.0] * 4, "unused": "ab" * 16, "zones": [0, 0],
            "vertices": 1, "leaves": [-1, -1], "section": -1, "section_vertex": 0, "light_map": -1}
    surface = {"material": "o3", "flags": 2, "base": 0, "normal": 0, "texture_u": 0, "texture_v": 0, "brush_polygon": 0, "actor": None,
               "plane": [0.0, 0.0, 1.0, 5.0], "light_map_scale": 32.0}
    docs = {"Palette": {"colours": [[1, 2, 3, 255], [4, 5, 6, 0]]},
            "KMeshProps": {"inertia": [1.0] * 6, "centre_of_mass": [0.5] * 3, "spheres": [], "boxes": [{"matrix": [0.0] * 16, "size": [2.0] * 3}],
                           "cylinders": [{"matrix": [1.0] * 16, "radius": 3.0, "length": 4.0}],
                           "convex": [{"matrix": [0.0] * 16, "points": [[1.0, 2.0, 3.0]] * 4}]},
            "Polys": {"polygons": [{"base": [0.0] * 3, "normal": [0.0, 0.0, 1.0], "texture_u": [1.0, 0.0, 0.0], "texture_v": [0.0, 1.0, 0.0],
                                    "points": [[1.0, 2.0, 3.0]] * 3, "flags": 8, "actor": None, "material": "o70", "item": "n2", "link": -1,
                                    "brush_polygon": 0, "light_map_scale": 32.0}]},
            "Model": {"box": [0.0] * 6 + [1], "sphere": [0.0] * 4, "vectors": [[0.0, 0.0, 1.0]], "points": [[1.0, 2.0, 3.0]], "nodes": [zero],
                      "surfaces": [surface], "vertices": [{"point": 0, "side": 0}], "shared_sides": 4, "zones": 0, "polygons": "o9",
                      "bounds": [[0.0] * 6 + [1]], "leaf_hulls": [0, -1], "leaves": [], "lights": [], "root_outside": 1, "linked": 0,
                      "empty": "000000"}}
    bad = [k for k, d in docs.items() if tail(k, b"x" + tail_bytes(k, d, Names), 1, Names) != d]
    for what, kind, change in (("a node on no surface", "Model", {"nodes": [{**zero, "surface": 4}]}),
                               ("a vertex on no point", "Model", {"vertices": [{"point": 7, "side": 0}]}),
                               ("a polygon without a normal", "Polys", {"polygons": [{"points": []}]}),
                               ("a sphere without a radius", "KMeshProps", {"spheres": [{"matrix": [0.0] * 16}]})):
        try:
            tail_bytes(kind, {**docs[kind], **change}, Names)
            bad.append(what)
        except Refused:
            pass
    print("FAIL shape-data: %s" % "; ".join(bad) if bad else
          "ok   shape-data: %s come back, a wrong link and a missing field are refused" % ", ".join(docs))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(check())
