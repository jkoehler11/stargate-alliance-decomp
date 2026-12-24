#!/usr/bin/env python3
"""Write static meshes as glTF, in a form that `mesh-import.py` can put back.

    python3 tools/mesh-export.py --dump GAME_DIR --out DIR [--package NAME]
    python3 tools/mesh-export.py --check             # no dump

One directory per package file and one `.gltf` with its `.bin` per mesh. Points are the game's own numbers with y and z
exchanged, and the node scales them by 0.01, so nothing is rounded. A material is called `slot0 Name`: the number is what counts
when the mesh goes back. A mesh whose name occurs twice in its package gets `~` and its export number.
"""
import argparse
import array
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mesh_data  # noqa: E402

tex, Refused = mesh_data.tex, mesh_data.Refused
SCALE = 0.01


def flat(data, kind):
    out = array.array(kind, data)
    if sys.byteorder == "big":
        out.byteswap()
    return out


def swapped(v):
    """y and z exchanged, and back again."""
    out = array.array("f", v)
    out[1::3], out[2::3] = v[2::3], v[1::3]
    return out


def primitives(m):
    """[(slot, {attribute: flat array}, indices)] of a static mesh, in glTF's axes and winding."""
    verts = flat(m["vertices"], "f")
    n = len(verts) // 6
    points, normals = array.array("f"), array.array("f")
    for i in range(0, len(verts), 6):
        points.extend(verts[i:i + 3])
        normals.extend(verts[i + 3:i + 6])
    streams = {"POSITION": (swapped(points), 3), "NORMAL": (swapped(normals), 3)}
    for k, s in enumerate(m["coordinates"]):
        streams["TEXCOORD_%d" % k] = flat(s["uv"], "f"), 2
    if set(m["colours"]) - {255}:
        c = bytearray(m["colours"])
        c[0::4], c[2::4] = m["colours"][2::4], m["colours"][0::4]
        streams["COLOR_0"] = array.array("B", c), 4
    for name, (v, w) in streams.items():
        if len(v) != n * w:
            raise Refused("%s has %d values for %d vertices" % (name, len(v), n))
    indices, out = flat(m["indices"], "H"), []
    for slot, (_strip, first, low, high, _made, count) in enumerate(struct.iter_unpack("<i5H", m["sections"])):
        if count:
            corners = indices[first:first + 3 * count]
            used = sorted(set(corners))
            if used[0] < low or used[-1] > high or len(corners) < 3 * count:
                raise Refused("a section outside its range")
            number = {v: i for i, v in enumerate(used)}
            whole = used[-1] - used[0] + 1 == len(used)
            out.append((slot, {a: v[used[0] * w:(used[-1] + 1) * w] if whole else
                               array.array(v.typecode, [x for i in used for x in v[i * w:i * w + w]]) for a, (v, w) in streams.items()},
                        array.array("H", [number[i] for i in corners])))
    return out


def reference(pkg, ref):
    if not isinstance(ref, int) or not ref:
        return "None"
    entry = pkg.exports[ref - 1] if ref > 0 else pkg.imports[-ref - 1]
    return pkg.name(entry["name"])


def tag_size(b, o):
    """The length of the property at `o`."""
    _, at = tex.compact(b, o)
    info = b[at]
    at += 1
    if info & 15 == 10:
        _, at = tex.compact(b, at)
    code = info >> 4 & 7
    if code in tex.SIZES:
        size = tex.SIZES[code]
    else:
        width = 1 << (code - 5)
        size = int.from_bytes(b[at:at + width], "little")
        at += width
    if info & 0x80 and info & 15 != 3:
        at += 1
    if info & 15 in (5, 6):
        return tex.compact(b, at)[1] - o
    return at + (0 if info & 15 == 3 else size) - o


def slot_names(pkg, m):
    """The materials' names. `Materials` is an array of structs, each a property block of its own."""
    b, o = m["front"], 0
    while True:
        name, at = tex.compact(b, o)
        if pkg.name(name) == "None":
            return []
        code = b[at] >> 4 & 7
        if pkg.name(name) == "Materials" and b[at] & 15 == 9 and code >= 5:
            at += 1 + (1 << (code - 5))
            count, at = tex.compact(b, at)
            out = []
            for _ in range(count):
                values, size = tex.tags(pkg, b[at:])
                out.append(reference(pkg, values.get("Material")))
                at += size
            return out
        o += tag_size(b, o)


def document(m, name, slots=()):
    blob, views, accessors = bytearray(), [], []

    def accessor(values, kind, width, target):
        raw = values.tobytes()
        blob.extend(bytes(-len(blob) % 4))
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(raw), "target": target})
        a = {"bufferView": len(views) - 1, "componentType": {"f": 5126, "H": 5123, "B": 5121}[values.typecode], "type": kind,
             "count": len(values) // width}
        if values.typecode == "B":
            a["normalized"] = True
        if width == 3 and kind == "VEC3":
            a["min"], a["max"] = [min(values[i::3]) for i in range(3)], [max(values[i::3]) for i in range(3)]
        blob.extend(raw)
        accessors.append(a)
        return len(accessors) - 1
    parts, materials = [], []
    for slot, streams, indices in primitives(m):
        materials.append({"name": "slot%d %s" % (slot, slots[slot] if slot < len(slots) else "None")})
        parts.append({"attributes": {a: accessor(v, *{"P": ("VEC3", 3), "N": ("VEC3", 3), "T": ("VEC2", 2), "C": ("VEC4", 4)}[a[0]], 34962)
                                     for a, v in streams.items()},
                      "indices": accessor(indices, "SCALAR", 1, 34963), "material": len(materials) - 1})
    doc = {"asset": {"version": "2.0", "generator": "mesh-export.py"}, "scene": 0, "scenes": [{"nodes": [0]}],
           "nodes": [{"name": name, "scale": [SCALE] * 3}], "buffers": [{"byteLength": len(blob), "uri": name + ".bin"}]}
    if parts:
        doc["nodes"][0]["mesh"] = 0
        doc.update(meshes=[{"name": name, "primitives": parts}], materials=materials, accessors=accessors, bufferViews=views)
    return doc, bytes(blob)


def names(pkg, kind="StaticMesh"):
    """{file name: export} of one package."""
    found = [e for e in pkg.exports if pkg.class_name_of(e) == kind]
    low = [pkg.name(e["name"]).lower() for e in found]
    return {pkg.name(e["name"]) + ("~%d" % e["index"] if low.count(n) > 1 else ""): e for e, n in zip(found, low)}


def write(doc, blob, folder, name):
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, name + ".bin"), "wb") as fh:
        fh.write(blob)
    with open(os.path.join(folder, name + ".gltf"), "w", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"))


def check():
    v = struct.pack("<18f", 1, 2, 3, 0, 0, 1, 4, 5, 6, 0, 0, 1, 7, 8, 10, 0, 0, 1)
    m = {"vertices": v, "coordinates": [{"uv": bytes(24)}], "colours": b"\1\2\3\4" * 3, "indices": struct.pack("<3H", 0, 1, 2),
         "sections": struct.pack("<i5H", 0, 0, 65535, 65535, 0, 0) + struct.pack("<i5H", 0, 0, 0, 2, 1, 1)}
    doc, blob = document(m, "x", ("a", "b"))
    p = doc["meshes"][0]["primitives"]
    good = (len(p) == 1 and doc["materials"][0]["name"] == "slot1 b" and blob[:12] == struct.pack("<3f", 1, 3, 2)
            and doc["accessors"][0]["max"] == [7, 10, 8] and b"\3\2\1\4" in blob)
    print("ok   mesh-export: axes, colours and slot numbers" if good else "FAIL mesh-export")
    return 0 if good else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dump", help="the game directory")
    ap.add_argument("--out", help="write the glTF files here, one directory per package")
    ap.add_argument("--package", help="only this package, without its extension")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check()
    if not args.dump or not args.out:
        ap.error("--dump and --out, or --check")
    done = refused = 0
    for path in tex.packages(args.dump):
        base = os.path.basename(path)
        if args.package and os.path.splitext(base)[0].lower() != args.package.lower():
            continue
        pkg = tex.opened(path)
        for name, e in names(pkg).items():
            try:
                m = mesh_data.read(pkg, e)
                write(*document(m, name, slot_names(pkg, m)), os.path.join(args.out, base), name)
                done += 1
            except Refused as err:
                refused += 1
                print("  refused %s %s: %s" % (base, name, err))
    print("%s mesh-export: %d static meshes written, %d refused" % ("ok  " if done else "FAIL", done, refused))
    return 0 if done else 1


if __name__ == "__main__":
    sys.exit(main())
