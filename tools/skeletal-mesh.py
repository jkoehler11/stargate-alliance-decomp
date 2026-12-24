#!/usr/bin/env python3
"""Export character models as glTF, and put edited ones back into their packages.

    python3 tools/skeletal-mesh.py --dump GAME_DIR --export DIR [--package NAME]
    python3 tools/skeletal-mesh.py --dump GAME_DIR --edited DIR --out NEW
    python3 tools/skeletal-mesh.py --dump GAME_DIR --round-trip     # every model exported and built again
    python3 tools/skeletal-mesh.py --check                          # no dump

`PACKAGE.ukx/NAME.gltf` holds the most detailed level with its skeleton. Points, normals, coordinates, weights and the number of
triangles may change; bones and materials (`slot0 ...`) may not. An unchanged model keeps its bytes.

**The lower levels of detail.** While the triangles and the order of the vertices stay, each lower level follows: its points are
points of the first level. With other triangles every level gets the new model, which takes more memory.

**How the game stores a vertex** (`skin` in `mesh_data.py`): one word per bone, then two floats for the coordinates. A word is bone * 6 in
bits 0-11, the weight * 65535 rounded down in bits 12-27, and in the first word the number of further bones in bits 28-30. Bit 31 says that the
moved point is kept, because a later vertex has it too; that one is a single word, 0xf0000000 + 6 * the number of the kept
point. A point without a bone is bone 0. When several vertices
share one, the game's exporter counted it as kept and left out bit 31 (`Jaffa_Captain`). A file has bone 0 there, so an edited model gets the bit. The stream ends with 0xffffffff.

**A model on whole bones** (only `veh_jeep`) has plain vertices instead, in one section for each material and bone.
"""
import argparse
import array
import collections
import importlib.util
import math
import os
import re
import struct
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gltf_read  # noqa: E402
import mesh_data  # noqa: E402


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, file))
    module = sys.modules[name] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


back = load("mesh_import", "mesh-import.py")
anim = load("animation_export", "animation-export.py")
ex, writer, tex, Refused = back.ex, back.writer, mesh_data.tex, mesh_data.Refused
KIND, SCALE, END = "SkeletalMesh", ex.SCALE, 0xFFFFFFFF
NEVER = 0xFFFF
Corner = collections.namedtuple("Corner", "place normal uv bones")     # 12 bytes, a packed normal, 8 bytes, ((weight, bone), ...)


# ---- the stored vertices

def skin_stream(corners, wedges):
    """(words, kept points) for `wedges`, a list of (point, uv), over `corners`, the bones of each point."""
    uses, kept, out = collections.Counter(p for p, _ in wedges), {}, bytearray()
    for point, uv in wedges:
        bones = corners[point]
        if point in kept:
            out += struct.pack("<I", 0xF0000000 | 6 * kept[point])
        else:
            keep = uses[point] > 1
            for i, (w, b) in enumerate(bones or ((1.0, 0),)):
                out += struct.pack("<I", int(w * 65535) << 12 | 6 * b | ((max(len(bones), 1) - 1) << 28 | (keep and bool(bones)) << 31 if not i else 0))
            if keep:
                kept[point] = len(kept)
        out += uv
    return bytes(out + struct.pack("<I", END)), len(kept)


def bones_of(influences):
    out = collections.defaultdict(tuple)
    for w, point, bone in struct.iter_unpack("<f2H", influences):
        out[point] += ((w, bone),)
    return out


def level_parts(level):
    """[(slot, corners, triangles)] of a stored level; a triangle counts within its part."""
    bones = bones_of(level["influences"])
    points = [(level["skin_points"][i:i + 12], struct.unpack_from("<I", level["skin_points"], i + 12)[0])
              for i in range(0, len(level["skin_points"]), 16)]
    corners = []
    for i in range(0, len(level["wedges"]), 10):
        p = struct.unpack_from("<H", level["wedges"], i)[0]
        corners.append(Corner(*points[p], level["wedges"][i + 2:i + 10], bones[p]))
    faces, out = list(struct.iter_unpack("<4H", level["faces"])), []
    for slot, _a, first, last, _n, _b, _c, face, count in struct.iter_unpack("<9H", level["smooth_sections"]):
        out.append((slot, corners[first:last + 1], [tuple(v - first for v in f[:3]) for f in faces[face:face + count]]))
    return out


def built_level(level, parts):
    """`level` with the triangles of `parts`."""
    number, wedges, faces, sections = {}, [], [], []
    for slot in sorted({p[0] for p in parts}):
        first, face = len(wedges), len(faces)
        for s, corners, triangles in parts:
            if s == slot:
                base = len(wedges)
                for c in corners:
                    wedges.append((number.setdefault((c.place, c.normal, c.bones), len(number)), c.uv))
                faces += [(*(base + v for v in t), slot) for t in triangles]
        if len(faces) > face:
            sections.append((slot, 0, first, len(wedges) - 1, len(wedges) - first, 0, 0, face, len(faces) - face))
    if not faces:
        raise Refused("no triangles")
    if max(len(wedges), len(faces)) > 65535:
        raise Refused("more vertices or triangles than a model can hold (65,535)")
    points = list(number)
    stream, kept = skin_stream([p[2] for p in points], wedges)
    if 6 * kept > 0xFFFF:
        raise Refused("too many points that several vertices share")
    level = dict(level)
    level["skin"], level["dynamic"] = stream, (len(wedges),)
    level["skin_points"] = b"".join(p + struct.pack("<I", n) for p, n, _ in points)
    level["points"] = b"".join(p[0] for p in points)
    level["influences"] = b"".join(struct.pack("<f2H", w, i, b) for i, p in enumerate(points) for w, b in p[2])
    level["wedges"] = b"".join(struct.pack("<H", p) + uv for p, uv in wedges)
    level["faces"] = b"".join(struct.pack("<4H", *f) for f in faces)
    level["smooth_indices"] = b"".join(struct.pack("<3H", *f[:3]) for f in faces)
    level["smooth_sections"] = b"".join(struct.pack("<9H", *s) for s in sections)
    level["distance"] = (*level["distance"][:2], kept, *level["distance"][3:])
    return level


def built_rigid(level, parts):
    """`level` of a model whose parts hang on one bone each, with the triangles of `parts`: one section for each material and bone."""
    groups = collections.defaultdict(list)
    for slot, corners, triangles in parts:
        for t in triangles:
            bones = {b for v in t for _, b in corners[v].bones}
            if len(bones) != 1:
                raise Refused("a triangle on several bones; each part of this model hangs on one")
            groups[slot, bones.pop()].append([corners[v] for v in t])
    vertices, indices, sections, points = [], [], [], {}
    for (slot, bone), triangles in groups.items():
        number, first = {}, len(indices)
        for c in (c for t in triangles for c in t):
            if c not in number:
                number[c] = len(vertices)
                vertices.append(c.place + struct.pack("<3f", *c.normal) + c.uv)
                points.setdefault(c.place)
            indices.append(number[c])
        sections.append((slot, first, len(vertices) - len(number), len(vertices) - 1, len(indices) - first, bone, 0, first // 3, len(triangles)))
    if not indices:
        raise Refused("no triangles")
    if max(len(vertices), len(indices)) > 65535:
        raise Refused("more vertices or indices than a model can hold (65,535)")
    return dict(level, rigid_vertices=b"".join(vertices), rigid_indices=struct.pack("<%dH" % len(indices), *indices),
                rigid_sections=b"".join(struct.pack("<9H", *s) for s in sections), points=b"".join(points))


# ---- the file

def unpacked(n):
    return [(n >> s & 1023) / 511.5 - 1 for s in (0, 10, 20)]


def packed(v):
    return sum(min(1023, max(0, round((x + 1) * 511.5))) << s for x, s in zip(v, (0, 10, 20)))


def bone_names(pkg, m):
    return [pkg.name(b["name"]) for b in m["bones"]]


def inverse(m):
    """Of a turn and a shift, as bones have."""
    r = [m[0], m[4], m[8], 0, m[1], m[5], m[9], 0, m[2], m[6], m[10], 0]
    return r + [-sum(r[4 * c + k] * m[12 + c] for c in range(3)) for k in range(3)] + [1]


def skeleton(m, names):
    """(nodes, each bone's matrix in the model)"""
    nodes, worlds = [], []
    for i, (name, b) in enumerate(zip(names, m["bones"])):
        v, parent = b["bone"], b["bone"][13]
        node = {"name": name, "rotation": list(anim.rotation(array.array("f", v[1:5]), i == 0)),
                "translation": list(anim.position(array.array("f", v[5:8])))}
        nodes.append(node)
        here = back.matrix(node)
        worlds.append(back.times(worlds[parent], here) if i else here)
        if i:
            if parent >= i:
                raise Refused("a bone before its parent")
            nodes[parent].setdefault("children", []).append(i)
    return nodes, worlds


def scaled(place):
    x, y, z = struct.unpack("<3f", place)
    return struct.pack("<3f", x * SCALE, z * SCALE, y * SCALE)


def document(pkg, m, name):
    """(document, binary). A model whose parts hang on one bone each (the jeep) has another vertex list."""
    level, slots, names = m["details"][0], [ex.reference(pkg, s["ref"]) for s in m["materials"]], bone_names(pkg, m)
    nodes, worlds = skeleton(m, names)
    blob, views, accessors, materials, prims = bytearray(), [], [], [], []

    def accessor(raw, component, kind, count, target=None, box=False):
        blob.extend(bytes(-len(blob) % 4))
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(raw), **({"target": target} if target else {})})
        a = {"bufferView": len(views) - 1, "componentType": component, "type": kind, "count": count}
        if box:
            v = ex.flat(raw, "f")
            a["min"], a["max"] = [min(v[k::3]) for k in range(3)], [max(v[k::3]) for k in range(3)]
        blob.extend(raw)
        accessors.append(a)
        return len(accessors) - 1
    parts = all_parts(level)
    for slot, corners, triangles in parts:
        n = len(corners)
        normals = b"".join(struct.pack("<3f", x, z, y) for x, y, z in (c.normal if isinstance(c.normal, tuple) else unpacked(c.normal) for c in corners))
        bones = [(c.bones or ((1.0, 0),)) + ((0.0, 0),) * (4 - max(1, len(c.bones))) for c in corners]
        prims.append({"attributes": {
            "POSITION": accessor(b"".join(scaled(c.place) for c in corners), 5126, "VEC3", n, 34962, True),
            "NORMAL": accessor(normals, 5126, "VEC3", n, 34962),
            "TEXCOORD_0": accessor(b"".join(c.uv for c in corners), 5126, "VEC2", n, 34962),
            "JOINTS_0": accessor(b"".join(struct.pack("<4H", *(b for _, b in c)) for c in bones), 5123, "VEC4", n, 34962),
            "WEIGHTS_0": accessor(b"".join(struct.pack("<4f", *(w for w, _ in c)) for c in bones), 5126, "VEC4", n, 34962)},
            "indices": accessor(b"".join(struct.pack("<3H", *t) for t in triangles), 5123, "SCALAR", 3 * len(triangles), 34963),
            "material": len(materials)})
        materials.append({"name": "slot%d %s" % (slot, slots[slot] if slot < len(slots) else "None")})
    binds = accessor(b"".join(struct.pack("<16f", *inverse(w)) for w in worlds), 5126, "MAT4", len(worlds))
    count = len(nodes)
    nodes.append({"name": name, "mesh": 0, "skin": 0})
    doc = {"asset": {"version": "2.0", "generator": "skeletal-mesh.py"}, "scene": 0, "scenes": [{"nodes": [0, count]}], "nodes": nodes,
           "meshes": [{"name": name, "primitives": prims}], "materials": materials,
           "skins": [{"joints": list(range(count)), "skeleton": 0, "inverseBindMatrices": binds}],
           "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(blob), "uri": name + ".bin"}]}
    return doc, bytes(blob)


def rigid_parts(level):
    """Sections of vertices that hang on one bone, given in the space of the model."""
    idx, out = struct.unpack("<%dH" % (len(level["rigid_indices"]) // 2), level["rigid_indices"]), []
    for slot, first, low, high, count, bone, *_ in struct.iter_unpack("<9H", level["rigid_sections"]):
        corners = []
        for i in range(low, high + 1):
            v = level["rigid_vertices"][32 * i:32 * i + 32]
            corners.append(Corner(v[:12], struct.unpack("<3f", v[12:24]), v[24:], ((1.0, bone),)))
        out.append((slot, corners, [tuple(v - low for v in idx[i:i + 3]) for i in range(first, first + count, 3)]))
    return out


def all_parts(level):
    return level_parts(level) + (rigid_parts(level) if level["rigid_vertices"] else [])


def is_rigid(m):
    return not m["details"][0]["skin"]


def skinned(doc):
    found = [n for n in doc.json.get("nodes", []) if "mesh" in n and "skin" in n]
    if len({n["skin"] for n in found}) != 1 or any("mesh" in n and "skin" not in n for n in doc.json["nodes"]):
        raise Refused("the file needs one skeleton, and every mesh in it has to be bound to it")
    return [doc.json["meshes"][n["mesh"]] for n in found], doc.json["skins"][found[0]["skin"]]


def shift(doc, skin, names, worlds):
    """(bone of each joint, the matrix that brings the file's points into the model, or None when they are there)."""
    free, bones = collections.defaultdict(collections.deque), []
    for i, n in enumerate(names):
        free[n.lower()].append(i)
    for j in skin["joints"]:
        name = doc.json["nodes"][j].get("name", "").lower()
        if not free[name]:
            raise Refused("the bone %r is not in the model" % name)
        bones.append(free[name].popleft())
    v = doc.values(skin["inverseBindMatrices"])
    ways = [back.times(worlds[b], list(v[16 * i:16 * i + 16])) for i, b in enumerate(bones)]
    first = ways[0]
    if any(abs(a - b) > (2e-3 if k < 12 else 2e-2) for w in ways for k, (a, b) in enumerate(zip(w, first))):
        raise Refused("the skeleton of the file does not stand like the model's; bones may not move")
    unit = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
    return bones, None if all(abs(a - b) < 1e-4 for a, b in zip(first, unit)) else first


def parts_of(doc, m, names):
    """The file's triangles as `level_parts` gives them."""
    known, sums, out = {}, set(), []
    for k, (_s, corners, _t) in enumerate(all_parts(m["details"][0])):
        for i, c in enumerate(corners):
            at = scaled(c.place)
            known[k, i, at] = c.place                # two points can be the same in the file
            known.setdefault(at, c.place)
            known.setdefault((at, c.uv), c.place)
            sums.add(tuple(sorted((w for w, _ in c.bones), reverse=True)))
    slots = max([len(m["materials"])] + [s[0] + 1 for d in m["details"] for s in struct.iter_unpack("<9H", d["smooth_sections"] + d["rigid_sections"])])
    try:
        meshes, skin = skinned(doc)
        bones, way = shift(doc, skin, names, skeleton(m, names)[1])
        for p in (p for mesh in meshes for p in mesh["primitives"]):
            name = doc.json["materials"][p["material"]]["name"] if "material" in p else ""
            slot = re.match(r"slot(\d+)", name)
            if not slot or int(slot[1]) >= slots:
                raise Refused("the material %r is none of the model's; they are called slot0 and so on" % name)
            a = p["attributes"]
            lost = [n for n in ("POSITION", "NORMAL", "TEXCOORD_0", "JOINTS_0", "WEIGHTS_0") if n not in a]
            if lost or p.get("mode", 4) != 4:
                raise Refused("%s has no %s" % (name, ", ".join(lost) or "triangles"))
            points, normals, uv = (doc.values(a[n]) for n in ("POSITION", "NORMAL", "TEXCOORD_0"))
            joints, weights = ([doc.values(a[n + str(k)]) for k in range(4) if n + str(k) in a] for n in ("JOINTS_", "WEIGHTS_"))
            n = len(points) // 3
            tri = doc.values(p["indices"]) if "indices" in p else range(n)
            if len(tri) % 3 or max(tri, default=0) >= n or not all(map(math.isfinite, points)):
                raise Refused("%s has a broken list" % name)
            corners = []
            for i in range(n):
                q, v = points[3 * i:3 * i + 3], normals[3 * i:3 * i + 3]
                if way:
                    q = [sum(way[4 * c + k] * q[c] for c in range(3)) + way[12 + k] for k in range(3)]
                    v = [sum(way[4 * c + k] * v[c] for c in range(3)) for k in range(3)]
                    size = math.sqrt(sum(x * x for x in v)) or 1
                    v = [x / size for x in v]
                raw, at = struct.pack("<3f", *q), struct.pack("<2f", *uv[2 * i:2 * i + 2])
                place = known.get((len(out), i, raw)) or known.get((raw, at)) or known.get(raw) or struct.pack("<3f", q[0] / SCALE, q[2] / SCALE, q[1] / SCALE)
                normal = (v[0], v[2], v[1])
                corners.append(Corner(place, normal if is_rigid(m) else packed(normal), at, held(joints, weights, bones, i, sums)))
            out.append((int(slot[1]), corners, [tuple(tri[i:i + 3]) for i in range(0, len(tri), 3)]))
    except (KeyError, IndexError, TypeError, ValueError, gltf_read.Unreadable) as err:
        raise Refused("the file cannot be read: %s" % err) from err
    return out


def held(joints, weights, bones, i, sums=()):
    """The up to four strongest bones of a vertex. Weights that add up to about 1, or are in `sums`, stay as they are."""
    found = [(w[4 * i + k], bones[j[4 * i + k]]) for j, w in zip(joints, weights) for k in range(4) if w[4 * i + k] > 0]
    found = sorted(found, key=lambda x: -x[0])[:4]
    total = sum(w for w, _ in found)
    if not found:
        raise Refused("a vertex without a bone")
    if abs(total - 1) > 0.02 and tuple(w for w, _ in found) not in sums:
        found = [(struct.unpack("<f", struct.pack("<f", w / total))[0], b) for w, b in found]
    return tuple((min(w, 1.0), b) for w, b in found)


# ---- the new model

def as_filed(parts):
    """What a stored level looks like after its way through a file."""
    return [(s, [c._replace(normal=c.normal if isinstance(c.normal, tuple) else c.normal & 0x3FFFFFFF, bones=tuple(sorted(c.bones, key=lambda x: -x[0])) or ((1.0, 0),)) for c in corners], t)
            for s, corners, t in parts]


def follow(old, new):
    """What became of each corner of the first level: by place and coordinates, and by place alone."""
    exact, near = {}, {}
    for (_s, a, _t), (_s2, b, _t2) in zip(old, new):
        for was, now in zip(a, b):
            exact.setdefault((was.place, was.uv), (was, now))
            near.setdefault(was.place, (was, now))
    return exact, near


def followed(c, exact, near):
    pair = exact.get((c.place, c.uv))
    was, now = pair or near.get(c.place) or (c, c)
    return Corner(now.place, now.normal if now.normal != was.normal else c.normal, now.uv if pair else c.uv,
                  now.bones if now.bones != was.bones else c.bones)


def built(m, new, afresh=False):
    """The model `m` with the triangles `new` as its first level. `afresh`: every level is laid out anew, also when nothing
    changed, and the lower ones from their own triangles."""
    m = dict(m, details=list(m["details"]))
    if is_rigid(m):
        m["details"] = [built_rigid(level, new) for level in m["details"]]
        first = m["details"][0]["points"]
        if sorted(first[i:i + 12] for i in range(0, len(first), 12)) != sorted(m["points"][i:i + 12] for i in range(0, len(m["points"]), 12)):
            m["points"] = first
        count = len(m["details"][0]["rigid_indices"]) // 6
        if len(m["face_level"]) != 2 * count:       # what the numbers mean here is not known
            m["face_level"] = bytes(2 * count)
        m["version"] = m["version"][0], len(m["points"]) // 12
        grow(m)
        return m
    old = as_filed(level_parts(m["details"][0]))
    if not afresh and [(s, len(c), t) for s, c, t in old] == [(s, len(c), t) for s, c, t in new]:
        exact, near = follow(old, new)
        for i, level in enumerate(m["details"]):
            parts = level_parts(level)
            there = [(s, [followed(c, exact, near) for c in corners], t) for s, corners, t in parts]
            if there != parts:
                m["details"][i] = built_level(level, there)
        base(m, exact, near)
    else:
        m["details"] = [built_level(level, level_parts(level) if afresh and i else new) for i, level in enumerate(m["details"])]
        first = m["details"][0]
        m["points"], m["influences"], m["wedges"] = first["points"], first["influences"], first["wedges"]
        m["faces"] = b"".join(struct.pack("<4HI", *f, 1) for f in struct.iter_unpack("<4H", first["faces"]))
        m["collapse_wedges"] = struct.pack("<H", NEVER) * (len(m["wedges"]) // 10)
        m["face_level"] = m["face_levels"] = bytes(len(m["faces"]) // 6)
    m["version"] = m["version"][0], len(m["points"]) // 12
    grow(m)
    return m


def base(m, exact, near):
    """The editor's copy of the first level keeps its wedges and faces, and follows in place."""
    points = [m["points"][i:i + 12] for i in range(0, len(m["points"]), 12)]
    bones, wedges, moved = bones_of(m["influences"]), bytearray(m["wedges"]), {}
    for i in range(0, len(wedges), 10):
        p = struct.unpack_from("<H", wedges, i)[0]
        c = followed(Corner(points[p], 0, bytes(wedges[i + 2:i + 10]), bones[p]), exact, near)
        wedges[i + 2:i + 10] = c.uv
        moved.setdefault(p, c)
    m["wedges"] = bytes(wedges)
    m["points"] = b"".join(moved[i].place if i in moved else p for i, p in enumerate(points))
    if any(c.bones != bones[p] for p, c in moved.items()):
        m["influences"] = b"".join(struct.pack("<f2H", w, i, b) for i in range(len(points)) for w, b in (moved[i].bones if i in moved else bones[i]))


def grow(m):
    """The box and sphere are stored larger than the model, for its movements. They only grow."""
    p = ex.flat(m["details"][0]["points"], "f")
    b = m["bounds"]
    box = [min(b[k], min(p[k::3])) for k in range(3)] + [max(b[3 + k], max(p[k::3])) for k in range(3)]
    far = max(math.dist(b[7:10], p[i:i + 3]) for i in range(0, len(p), 3))
    m["bounds"] = (*box, *b[6:10], max(b[10], far))


def changed(pkg, e, doc):
    m = mesh_data.read(pkg, e)
    names = bone_names(pkg, m)
    new = parts_of(doc, m, names)
    with tempfile.TemporaryDirectory() as folder:
        ex.write(*document(pkg, m, "mesh"), folder, "mesh")
        if new == parts_of(gltf_read.Document(os.path.join(folder, "mesh.gltf")), m, names):
            return None
    return built(m, new)


# ---- all models of the game

def drawn(parts):
    out = collections.Counter()
    for slot, corners, triangles in parts:
        for t in triangles:
            out[(slot, *(corners[v] for v in t))] += 1
    return out


def one_package(path):
    pkg, count, wrong = tex.opened(path), collections.Counter(), []
    with tempfile.TemporaryDirectory() as folder:
        for name, e in ex.names(pkg, KIND).items():
            try:
                m = mesh_data.read(pkg, e)
                ex.write(*document(pkg, m, "mesh"), folder, "mesh")
                doc = gltf_read.Document(os.path.join(folder, "mesh.gltf"))
                count["models"] += 1
                if is_rigid(m):
                    count["on whole bones"] += 1
                    new = parts_of(doc, m, bone_names(pkg, m))
                    for want in (new, [(s, c, t[:-1] if j == len(new) - 1 else t) for j, (s, c, t) in enumerate(new)]):
                        whole = mesh_data.write(KIND, built(m, want))
                        back_again = mesh_data.parse(pkg, KIND, whole, 0)[0]
                        if drawn(all_parts(back_again["details"][0])) != drawn(want) or mesh_data.write(KIND, back_again) != whole:
                            wrong.append(name + ": does not read back")
                    if drawn(new) != drawn(all_parts(m["details"][0])):
                        wrong.append(name + ": other triangles after the file")
                    continue
                new = parts_of(doc, m, bone_names(pkg, m))
                if drawn(new) != drawn(as_filed(level_parts(m["details"][0]))):
                    wrong.append(name + ": other triangles after the file")
                if mesh_data.write(KIND, built(m, new)) != mesh_data.write(KIND, dict(m, bounds=built(m, new)["bounds"])):
                    wrong.append(name + ": an unchanged model changes")
                for i, level in enumerate(m["details"]):
                    count["levels"] += 1
                    wedges = [(struct.unpack_from("<H", level["wedges"], o)[0], level["wedges"][o + 2:o + 10]) for o in range(0, len(level["wedges"]), 10)]
                    stream, kept = skin_stream(bones_of(level["influences"]), wedges)
                    if stream != level["skin"] or kept != level["distance"][2]:
                        wrong.append("%s: level %d has another stream of vertices" % (name, i))
                    parts = level_parts(level)
                    if drawn(level_parts(built_level(level, parts))) != drawn(parts):
                        wrong.append("%s: level %d has other triangles" % (name, i))
                # other triangles: the last one is left out
                fewer = [(s, c, t[:-1] if j == len(new) - 1 and len(t) > 1 else t) for j, (s, c, t) in enumerate(new)]
                if fewer != new:
                    count["with a triangle less"] += 1
                    whole = built(m, fewer)
                    if mesh_data.write(KIND, mesh_data.parse(pkg, KIND, mesh_data.write(KIND, whole), 0)[0]) != mesh_data.write(KIND, whole):
                        wrong.append(name + ": does not read back")
                    if any(drawn(as_filed(level_parts(x))) != drawn(fewer) for x in whole["details"]):
                        wrong.append(name + ": other triangles with one less")
            except Refused as err:
                wrong.append("%s: %s" % (name, err))
    return count, ["%s %s" % (os.path.basename(path), w) for w in wrong]


def round_trip(dump):
    paths, total, bad = sorted(tex.packages(dump), key=os.path.getsize, reverse=True), collections.Counter(), []
    with ProcessPoolExecutor(min(8, os.cpu_count() or 1)) as pool:
        for count, wrong in pool.map(one_package, paths):
            total.update(count)
            bad += wrong
    for line in bad[:30]:
        print("  " + line)
    print("%s skeletal-mesh: %d models with %d levels built again, every stream of vertices the same, %d with a triangle less, %d on whole bones, %d faults"
          % ("FAIL" if bad or not total["models"] else "ok  ", total["models"], total["levels"], total["with a triangle less"],
             total["on whole bones"], len(bad)))
    return 1 if bad or not total["models"] else 0


def export(dump, folder, package):
    done = 0
    for path in tex.packages(dump):
        base_name = os.path.basename(path)
        if package and os.path.splitext(base_name)[0].lower() != package.lower():
            continue
        pkg = tex.opened(path)
        for name, e in ex.names(pkg, KIND).items():
            ex.write(*document(pkg, mesh_data.read(pkg, e), name), os.path.join(folder, base_name), name)
            done += 1
    print("%s skeletal-mesh: %d models written" % ("ok  " if done else "FAIL", done))
    return 0 if done else 1


def edited(folder, dump):
    paths, work = {os.path.basename(p).lower(): p for p in tex.packages(dump)}, {}
    for directory, _, files in sorted(os.walk(folder)):
        for f in sorted(files):
            stem, end = os.path.splitext(f)
            if end.lower() not in (".gltf", ".glb"):
                continue
            name = os.path.basename(directory)
            if name.lower() not in paths:
                raise Refused("no package %s; the directory has its full file name" % name)
            pkg = tex.opened(paths[name.lower()])
            e = {n.lower(): x for n, x in ex.names(pkg, KIND).items()}.get(stem.lower())
            if not e:
                raise Refused("%s has no model %s" % (name, stem))
            try:
                new = changed(pkg, e, gltf_read.Document(os.path.join(directory, f)))
            except (Refused, gltf_read.Unreadable) as err:
                raise Refused("%s/%s: %s" % (name, f, err)) from err
            if new:
                work.setdefault(paths[name.lower()], {})[e["index"]] = mesh_data.write(KIND, new)
    return work


def level_blank():
    return dict.fromkeys(("skin", "skin_points", "influences", "wedges", "faces", "smooth_sections"), b"")


def check():
    bad = []
    uv = bytes(8)
    stream, kept = skin_stream([((0.75, 2), (0.25, 3)), ((1.0, 1),), ()], [(0, uv), (1, uv), (0, uv), (2, uv), (2, uv)])
    words = struct.unpack("<%dI" % (len(stream) // 4), stream)
    if kept != 2 or words[0] != 0x90000000 | int(0.75 * 65535) << 12 | 12 or words[7] != 0xF0000000 or words[10] != 0x0FFFF000 or words[13] != 0xF0000006 or words[-1] != END:
        bad.append("the stream of vertices")
    if any(packed(unpacked(n)) != n for n in (0, 1023, 512 << 10 | 3, 0x3FFFFFFF)):
        bad.append("a packed normal")
    blank = {"distance": (1.0, 0.02, 0, 4, 0, 0)}

    def corner(x, y, w=1.0):
        return Corner(struct.pack("<3f", x, y, 0), 5, struct.pack("<2f", x, y), ((w, 0),))
    square = [(0, [corner(0, 0), corner(1, 0), corner(1, 1), corner(0, 1)], [(0, 1, 2), (0, 2, 3)])]
    level = built_level(blank, square)
    if level_parts(level) != square or level["distance"][2] or level["dynamic"] != (4,):
        bad.append("a level")
    small = built_level(blank, [(0, square[0][1][:3], [(0, 1, 2)])])
    m = {"details": [level, small], "points": level["points"], "wedges": level["wedges"], "influences": level["influences"], "faces": bytes(24),
         "version": (4, 4), "bounds": (0, 0, 0, 1, 1, 0, 1, 0, 0, 0, 2)}
    wide = [(0, [c._replace(place=struct.pack("<3f", 9, 0, 0)) if i == 1 else c for i, c in enumerate(square[0][1])], square[0][2])]
    new = built(m, wide)
    if level_parts(new["details"][1])[0][1][1].place != wide[0][1][1].place or new["bounds"][3] != 9 or new["points"][12:24] != wide[0][1][1].place:
        bad.append("the lower levels do not follow")
    new = built(m, [(0, square[0][1], [(0, 1, 2)])])
    if level_parts(new["details"][1]) != level_parts(new["details"][0]) or len(new["faces"]) != 12:
        bad.append("other triangles")
    hard = [(0, [Corner(c.place, (0.0, 0.0, 1.0), c.uv, ((1.0, k),)) for c in square[0][1]], square[0][2]) for k in (0, 1)]
    level = built_rigid({}, hard)
    if all_parts(dict(level_blank(), **level)) != hard or len(level["points"]) != 48:
        bad.append("a model on whole bones")
    try:
        built_rigid({}, [(0, [hard[0][1][0], hard[0][1][1], hard[1][1][2]], [(0, 1, 2)])])
        bad.append("a triangle on two bones was taken")
    except Refused:
        pass
    print("FAIL skeletal-mesh: %s" % "; ".join(bad) if bad else
          "ok   skeletal-mesh: the stream of vertices, a level, and lower levels that follow an edit")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dump", help="the game directory")
    ap.add_argument("--export", metavar="DIR")
    ap.add_argument("--package", help="export only this package, without its extension")
    ap.add_argument("--edited", help="the edited models")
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
        work = edited(args.edited, args.dump)
    except Refused as err:
        print("FAIL skeletal-mesh: %s" % err)
        return 1
    return back.write_packages(work, args.dump, args.out)


if __name__ == "__main__":
    sys.exit(main())
