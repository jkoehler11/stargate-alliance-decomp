#!/usr/bin/env python3
"""Put edited static meshes back into their packages.

    python3 tools/mesh-import.py --dump GAME_DIR --edited DIR --out NEW
    python3 tools/mesh-import.py --dump GAME_DIR --round-trip    # every mesh exported, imported and rebuilt
    python3 tools/mesh-import.py --check                         # no dump

`--edited` has the edited files where `mesh-export.py` writes them: `PACKAGE.usx/NAME.gltf` (or `.glb`). The points may change,
and so may the number of vertices and triangles. A material is found by the number in its name, `slot0 ...`; a mesh gets no new
materials. All nodes of the scene with a mesh are taken together, each where it stands.

An unchanged mesh keeps its bytes. A changed one is built anew from its triangles: sections, boxes, sphere, edges, tangents, the
collision tree and the editor's triangles. A material whose triangles stopped nothing before stops nothing now. A separate
collision shape (`CollisionModel`, `KarmaProps`) stays as it is. The one mesh of package version 126 gets the older collision tree.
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


ex = load("mesh_export", "mesh-export.py")
writer = load("pkg_write", "pkg-write.py")
tex, Refused = mesh_data.tex, mesh_data.Refused
LEAF = 4
SPHERE = 1.001
NONE = 0xFFFF
NEAR = 0.01             # this far from a plane is still in it


# ---- the file

def times(a, b):
    return [sum(a[r + 4 * k] * b[4 * c + k] for k in range(4)) for c in range(4) for r in range(4)]


def matrix(node):
    if "matrix" in node:
        return list(node["matrix"])
    x, y, z, w = node.get("rotation", (0, 0, 0, 1))
    s, t = node.get("scale", (1, 1, 1)), node.get("translation", (0, 0, 0))
    turn = ((1 - 2 * (y * y + z * z), 2 * (x * y + z * w), 2 * (x * z - y * w)),
            (2 * (x * y - z * w), 1 - 2 * (x * x + z * z), 2 * (y * z + x * w)),
            (2 * (x * z + y * w), 2 * (y * z - x * w), 1 - 2 * (x * x + y * y)))
    return [v * s[c] for c in range(3) for v in (*turn[c], 0)][:12] + [*t, 1]


def placed(doc):
    """[(mesh, matrix)] of the scene."""
    nodes, out = doc.json.get("nodes", []), []
    scenes = doc.json.get("scenes")
    roots = scenes[doc.json.get("scene", 0)].get("nodes", []) if scenes else range(len(nodes))
    todo = [(i, [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1], 0) for i in roots]
    while todo:
        i, above, depth = todo.pop(0)
        if depth > 64:
            raise Refused("the nodes run in a circle")
        here = times(above, matrix(nodes[i]))
        if "mesh" in nodes[i]:
            out.append((doc.json["meshes"][nodes[i]["mesh"]], here))
        todo += [(c, here, depth + 1) for c in nodes[i].get("children", ())]
    return out


def moved(values, m):
    """Points in game units, y and z back in place."""
    m = [v / ex.SCALE for v in m]
    out = array.array("f", values)
    x, y, z = values[0::3], values[1::3], values[2::3]
    if not any(m[k] for k in (1, 2, 4, 6, 8, 9, 12, 13, 14)):
        rows = [[a * m[5 * k] for a in v] for k, v in enumerate((x, y, z))]
    else:
        rows = [[a * m[k] + b * m[k + 4] + c * m[k + 8] + m[k + 12] for a, b, c in zip(x, y, z)] for k in range(3)]
    out[0::3], out[1::3], out[2::3] = (array.array("f", rows[k]) for k in (0, 2, 1))
    return out


def turned(values, m):
    """Normals under the same matrix, or as they are when it only scales evenly."""
    even = m[0] > 0 and m[0] == m[5] == m[10] and not any(m[k] for k in (1, 2, 4, 6, 8, 9))
    if even:
        return ex.swapped(array.array("f", values))
    a, b, c = m[0:3], m[4:7], m[8:11]

    def cross(p, q):
        return p[1] * q[2] - p[2] * q[1], p[2] * q[0] - p[0] * q[2], p[0] * q[1] - p[1] * q[0]
    rows = cross(b, c), cross(c, a), cross(a, b)
    sign = 1 if sum(p * q for p, q in zip(a, rows[0])) > 0 else -1
    out = array.array("f")
    for i in range(0, len(values), 3):
        v = [sign * sum(values[i + k] * rows[k][r] for k in range(3)) for r in range(3)]
        size = math.sqrt(sum(p * p for p in v)) or 1
        out.extend((v[0] / size, v[2] / size, v[1] / size))
    return out


def parts_of(doc, m):
    """[(slot, {stream: array}, triangles)] of the file, in the game's units and axes."""
    slots, uvs, out = len(m["sections"]) // 14, len(m["coordinates"]), []
    try:
        for mesh, place in placed(doc):
            for p in mesh["primitives"]:
                if p.get("mode", 4) != 4:
                    raise Refused("a part that is not made of triangles")
                name = doc.json["materials"][p["material"]]["name"] if "material" in p else ""
                found = re.match(r"slot(\d+)", name)
                if not found or int(found[1]) >= slots:
                    raise Refused("the material %r is none of the mesh's %d; they are called slot0 and so on" % (name, slots))
                a = p["attributes"]
                need = ["POSITION", "NORMAL"] + ["TEXCOORD_%d" % k for k in range(uvs)]
                if any(n not in a for n in need):
                    raise Refused("%s has no %s" % (name, ", ".join(n for n in need if n not in a)))
                points = doc.values(a["POSITION"])
                n = len(points) // 3
                streams = {"points": moved(points, place), "normals": turned(doc.values(a["NORMAL"]), place)}
                for k in range(uvs):
                    streams["uv%d" % k] = array.array("f", doc.values(a["TEXCOORD_%d" % k]))
                streams["colours"] = colours(doc, a.get("COLOR_0"), n)
                tri = array.array("I", doc.values(p["indices"]) if "indices" in p else range(n))
                if len(tri) % 3 or tri and max(tri) >= n or any(len(v) != n * width(s) for s, v in streams.items()):
                    raise Refused("%s has a broken list" % name)
                if not all(map(math.isfinite, streams["points"])):
                    raise Refused("%s has a point that is no number" % name)
                if place[0] * (place[5] * place[10] - place[6] * place[9]) - place[4] * (place[1] * place[10] - place[2] * place[9]) \
                        + place[8] * (place[1] * place[6] - place[2] * place[5]) < 0:
                    tri[1::3], tri[2::3] = tri[2::3], tri[1::3]
                out.append((int(found[1]), streams, tri))
    except (KeyError, IndexError, TypeError, ValueError, gltf_read.Unreadable) as err:
        raise Refused("the file cannot be read: %s" % err) from err
    return out


def width(stream):
    return {"p": 3, "n": 3, "u": 2, "c": 4}[stream[0]]


def colours(doc, index, n):
    """Bytes in the game's order, blue first."""
    if index is None:
        return array.array("B", b"\xff" * 4 * n)
    a = doc.json["accessors"][index]
    v, w = doc.values(index), 4 if a["type"] == "VEC4" else 3
    out = array.array("B", b"\xff" * 4 * n)
    for k, to in enumerate((2, 1, 0, 3)[:w]):
        out[to::4] = array.array("B", [min(255, max(0, round(x * 255))) for x in v[k::w]])
    return out


# ---- the parts that follow from the triangles

def edges(indices):
    seen = {}
    for i in range(0, len(indices), 3):
        a, b, c = indices[i:i + 3]
        for p, q in ((a, b), (b, c), (c, a)):
            seen.setdefault((min(p, q), max(p, q)), (p, q))
    return array.array("H", [v for e in seen.values() for v in e])


def tree(points, triangles):
    """(nodes, triangles in the order of the leaves). A node is a box, then 0 and its two children or 1, a count and a first."""
    boxes = []
    for a, b, c, _m in triangles:
        p = points[3 * a:3 * a + 3], points[3 * b:3 * b + 3], points[3 * c:3 * c + 3]
        boxes.append([min(q[k] for q in p) for k in range(3)] + [max(q[k] for q in p) for k in range(3)])
    nodes, order, todo, given = [], [], collections.deque([list(range(len(triangles)))]), 1
    while todo:
        part = todo.popleft()
        box = [min(boxes[i][k] for i in part) for k in range(3)] + [max(boxes[i][k] for i in part) for k in range(3, 6)]
        if len(part) <= LEAF:
            nodes.append(struct.pack("<6fi2H", *box, 1, len(part), len(order)))
            order += part
            continue
        axis = max(range(3), key=lambda k: box[k + 3] - box[k])
        part.sort(key=lambda i: boxes[i][axis] + boxes[i][axis + 3])
        nodes.append(struct.pack("<6fi2H", *box, 0, given, given + 1))
        given += 2
        todo += [part[:len(part) // 2], part[len(part) // 2:]]
    return b"".join(nodes), b"".join(struct.pack("<4H", *triangles[i]) for i in order)


def plane(p):
    """(normal, distance) of a triangle, or None when its corners stand in a line."""
    u, w = [p[1][k] - p[0][k] for k in range(3)], [p[2][k] - p[0][k] for k in range(3)]
    n = u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]
    size = math.sqrt(sum(x * x for x in n))
    return ([x / size for x in n], sum(n[k] * p[0][k] for k in range(3)) / size) if size > 1e-6 else None


def side(face, p):
    """(in front of the plane, behind it) for a triangle; neither when it lies in the plane."""
    far = [sum(face[0][k] * q[k] for k in range(3)) - face[1] for q in p]
    return max(far) > NEAR, min(far) < -NEAR


def old_tree(points, triangles):
    """(nodes, step) of package version 126: planes of triangles part the rest, and a triangle on both sides stands in both trees."""
    place = [[points[3 * v:3 * v + 3] for v in t[:3]] for t in triangles]
    faces = [plane(p) for p in place]
    step = [max(abs(x) for x in points[k::3]) / 32766.5 or 1.0 for k in range(3)]
    boxes = [[min(q[k] for q in p) for k in range(3)] + [max(q[k] for q in p) for k in range(3)] for p in place]
    nodes, todo = [], [(list(range(len(triangles))), None, 0)]
    while todo:
        part, parent, field = todo.pop()
        if parent is not None:
            nodes[parent][field] = len(nodes)
        flat = [i for i in part if faces[i]]
        best = None
        for i in flat[::max(1, len(flat) // 12)]:
            sides = [side(faces[i], place[j]) for j in part]
            front, behind = sum(f for f, _ in sides), sum(b for _, b in sides)
            cost = 4 * sum(f and b for f, b in sides) + abs(front - behind)
            if best is None or cost < best[0]:
                best = cost, i, sides
        i, sides = best[1:] if best else (part[0], [(False, False)] * len(part))
        here, chain = len(nodes), [i] + [j for j, s in zip(part, sides) if s == (False, False) and j != i]
        for n, j in enumerate(chain):               # the triangle, and the others of its plane
            below = chain[n:] if n else part
            box = [f(boxes[x][k] for x in below) for k, f in enumerate((min,) * 3 + (max,) * 3)]
            nodes.append([j, len(nodes) + 1 if n + 1 < len(chain) else NONE, NONE, NONE,
                          *(round(v / step[k % 3]) & 0xFFFF for k, v in enumerate(box))])
        for field, k in ((3, 1), (2, 0)):
            half = [j for j, s in zip(part, sides) if s[k] and j != i]
            if half:
                todo.append((half, here, field))
        if len(nodes) > NONE:
            raise Refused("more nodes than the old collision tree can count")
    return b"".join(struct.pack("<10H", *n) for n in nodes), tuple(step)


def old_fault(p, tri, nodes, step):
    """What is wrong with a tree of version 126: every triangle in it, each node once, and what is below a node in its box and on its side."""
    nodes, order, todo = list(struct.iter_unpack("<4H6h", nodes)), [], [0]
    while todo:
        order.append(todo.pop())
        todo += [c for c in nodes[order[-1]][1:4] if c != NONE]
        if len(order) > len(nodes):
            return "a node with two parents"
    if len(order) != len(nodes) or {n[0] for n in nodes} != set(range(len(tri))):
        return "a triangle or a node is not in the tree"
    place, head = [[p[v] for v in t[:3]] for t in tri], {}
    for i in order:
        n = nodes[i]
        head[n[1]] = head.get(i, i)                 # all triangles of a plane are measured from the first
        for c in [None] + [c for c in n[1:4] if c != NONE]:
            box = [f(q[k % 3] for q in place[n[0]]) / step[k % 3] for k, f in enumerate((min,) * 3 + (max,) * 3)] if c is None else nodes[c][4:]
            if any(n[4 + k] > box[k] + 1 or n[7 + k] < box[3 + k] - 1 for k in range(3)):
                return "a triangle outside its box"
        face = plane(place[nodes[head.get(i, i)][0]])
        for field, k in ((1, None), (2, 0), (3, 1)):
            if n[field] != NONE and face:
                sides = side(face, place[nodes[n[field]][0]])
                if sides != (False, False) if k is None else not sides[k]:
                    return "a triangle on the wrong side"
    return ""


def vertex(points, normals, uv, i):
    return tuple(points[3 * i:3 * i + 3]) + tuple(normals[3 * i:3 * i + 3]) + tuple(uv[2 * i:2 * i + 2])


def old_tangents(m):
    v, t, uv = (ex.flat(b, "f") for b in (m["vertices"], m["tangents"], m["coordinates"][0]["uv"]))
    return {tuple(v[6 * i:6 * i + 6]) + tuple(uv[2 * i:2 * i + 2]): t[3 * i:3 * i + 3] for i in range(len(t) // 3)}


def tangents(points, normals, uv, indices, stored):
    """Per vertex, the direction in which the first texture coordinate grows, across the normal.

    How the game's exporter averaged it is not known, so a vertex of `stored` that is still there keeps its own.
    """
    total = [0.0] * len(points)
    for i in range(0, len(indices), 3):
        a, b, c = indices[i:i + 3]
        s1, t1 = uv[2 * b] - uv[2 * a], uv[2 * b + 1] - uv[2 * a + 1]
        s2, t2 = uv[2 * c] - uv[2 * a], uv[2 * c + 1] - uv[2 * a + 1]
        det = s1 * t2 - s2 * t1
        if not det:
            continue
        way = [((points[3 * b + k] - points[3 * a + k]) * t2 - (points[3 * c + k] - points[3 * a + k]) * t1) / det for k in range(3)]
        size = math.sqrt(sum(v * v for v in way)) or 1
        for v in (a, b, c):
            for k in range(3):
                total[3 * v + k] += way[k] / size
    out = array.array("f")
    for i in range(0, len(total), 3):
        n = normals[i:i + 3]
        old = stored.get(vertex(points, normals, uv, i // 3))
        if old:
            out.extend(old)
            continue
        along = sum(a * b for a, b in zip(total[i:i + 3], n))
        way = [a - along * b for a, b in zip(total[i:i + 3], n)]
        size = math.sqrt(sum(v * v for v in way))
        if size < 1e-6:                             # any direction across the normal
            k = min(range(3), key=lambda k: abs(n[k]))
            way = [(j == k) - n[k] * n[j] for j in range(3)]
            size = math.sqrt(sum(v * v for v in way)) or 1
        out.extend([v / size for v in way])
    return out


def raw(values):
    values = array.array(values.typecode, values)
    if sys.byteorder == "big":
        values.byteswap()
    return values.tobytes()


def smoothing(m):
    """{three points: smoothing groups} of the stored triangles."""
    out, o, b = {}, 0, m["triangles"][1]
    for _ in range(m["triangles"][0]):
        sets = struct.unpack_from("<i", b, o + 36)[0]
        out[b[o:o + 36]] = b[o + 56 + 24 * sets:o + 60 + 24 * sets]
        o += 60 + 24 * sets
    return out


def built(m, parts, afresh=False):
    """The mesh `m` with the triangles of `parts`. `afresh`: no stored tangent is used, to measure the computed ones."""
    m, slots, uvs = dict(m), len(m["sections"]) // 14, len(m["coordinates"])
    stops = {t[3] for t in struct.iter_unpack("<4H", m["collision_triangles"])}
    groups, streams = smoothing(m), collections.defaultdict(lambda: array.array("f"))
    streams["colours"] = array.array("B")
    indices, sections, corner = [], [], []
    for slot in range(slots):
        first, low = len(indices), len(streams["points"]) // 3
        for s, given, tri in parts:
            if s == slot:
                base = len(streams["points"]) // 3
                for name, values in given.items():
                    streams[name].extend(values)
                indices += [base + i for i in tri]
        n = (len(indices) - first) // 3
        corner += [slot] * n
        if max(first, n, len(streams["points"]) // 3 - 1) > 65535:
            raise Refused("more vertices or triangles than a mesh can hold (65,535)")
        sections.append(struct.pack("<i5H", 0, first, low, len(streams["points"]) // 3 - 1, n, n) if n else
                        struct.pack("<i5H", 0, 0, 65535, 65535, 0, 0))
    if not indices:
        raise Refused("no triangles")
    points, normals = streams["points"], streams["normals"]
    n = len(points) // 3
    both = array.array("f", bytes(24 * n))
    for k in range(3):
        both[k::6], both[k + 3::6] = points[k::3], normals[k::3]
    m["sections"], m["vertices"], m["indices"] = b"".join(sections), raw(both), raw(array.array("H", indices))
    m["edges"] = raw(edges(indices))
    m["coordinates"] = [dict(s, uv=raw(streams["uv%d" % k])) for k, s in enumerate(m["coordinates"])]
    m["colours"] = m["alphas"] = raw(streams["colours"])
    if m["tangents"]:
        m["tangents"] = raw(tangents(points, normals, streams["uv0"], indices, {} if afresh else old_tangents(m)))
    box = [min(points[k::3]) for k in range(3)] + [max(points[k::3]) for k in range(3)]
    middle = [(box[k] + box[k + 3]) / 2 for k in range(3)]
    far = math.sqrt(max(sum((points[i + k] - middle[k]) ** 2 for k in range(3)) for i in range(0, 3 * n, 3)))
    m["bounds"], m["render_box"] = (*box, 1, *middle, far * SPHERE), (*box, 1)
    solid = [(*indices[3 * i:3 * i + 3], corner[i]) for i in range(len(corner)) if corner[i] in stops]
    if solid:
        if "step" in m:
            m["nodes"], m["step"] = old_tree(points, solid)
            m["collision_triangles"] = b"".join(struct.pack("<4H", *t) for t in solid)
        else:
            m["nodes"], m["collision_triangles"] = tree(points, solid)
        if len(solid) > 65535:
            raise Refused("more solid triangles than the collision tree can count")
    elif stops:
        raise Refused("no triangle is left in a material that stops things")
    at, uv, col, out = [m["vertices"][24 * i:24 * i + 12] for i in range(n)], [s["uv"] for s in m["coordinates"]], m["colours"], []
    for i, slot in enumerate(corner):
        t = indices[3 * i:3 * i + 3]
        place = at[t[0]] + at[t[1]] + at[t[2]]
        out.append(place + struct.pack("<i", uvs) + b"".join(u[8 * v:8 * v + 8] for u in uv for v in t)
                   + b"".join(col[4 * v:4 * v + 4] for v in t) + struct.pack("<i", slot) + groups.get(place, b"\1\0\0\0"))
    m["triangles"] = len(out), b"".join(out)
    return m


def shape(parts):
    return [(slot, {k: raw(v) for k, v in s.items()}, list(t)) for slot, s, t in parts]


def exported(pkg, e, folder):
    m = mesh_data.read(pkg, e)
    ex.write(*ex.document(m, "mesh", ex.slot_names(pkg, m)), folder, "mesh")
    return m, gltf_read.Document(os.path.join(folder, "mesh.gltf"))


def changed(pkg, e, doc):
    """The new mesh, or None when the file is as exported."""
    with tempfile.TemporaryDirectory() as folder:
        m, before = exported(pkg, e, folder)
        parts = parts_of(doc, m)
        if shape(parts) == shape(parts_of(before, m)):
            return None
    return built(m, parts)


# ---- all meshes of the game

def corners(m):
    """What is drawn: per material, how often each triangle occurs, by its corners' data."""
    v, idx = m["vertices"], struct.unpack("<%dH" % (len(m["indices"]) // 2), m["indices"])
    data = [v[24 * i:24 * i + 24] + b"".join(s["uv"][8 * i:8 * i + 8] for s in m["coordinates"]) + m["colours"][4 * i:4 * i + 4]
            for i in range(len(v) // 24)]
    out = collections.Counter()
    for slot, (_s, first, _l, _h, _c, n) in enumerate(struct.iter_unpack("<i5H", m["sections"])):
        for i in range(first, first + 3 * n, 3):
            out[slot, data[idx[i]], data[idx[i + 1]], data[idx[i + 2]]] += 1
    return out


def solids(m):
    """The collision triangles by their points, and what is wrong with the tree above them."""
    p = [struct.unpack_from("<3f", m["vertices"], i) for i in range(0, len(m["vertices"]), 24)]
    tri = list(struct.iter_unpack("<4H", m["collision_triangles"]))
    found = collections.Counter((p[t[0]], p[t[1]], p[t[2]], t[3]) for t in tri)
    if "step" in m:
        return found, old_fault(p, tri, m["nodes"], m["step"])
    nodes, seen, todo, wrong = list(struct.iter_unpack("<6fi2H", m["nodes"])), [0] * len(tri), [0], ""
    while todo and tri:
        *box, leaf, a, b = nodes[todo.pop()]
        for i in range(b, b + a) if leaf else ():
            seen[i] += 1
            if any(not box[k] <= p[v][k] <= box[k + 3] for v in tri[i][:3] for k in range(3)):
                wrong = "a triangle outside its box"
        todo += [] if leaf else [a, b]
    if tri and set(seen) != {1}:
        wrong = "a triangle not in exactly one leaf"
    return found, wrong


def one_package(path):
    pkg, count, wrong = tex.opened(path), collections.Counter(), []
    with tempfile.TemporaryDirectory() as folder:
        for name, e in ex.names(pkg).items():
            try:
                m, doc = exported(pkg, e, folder)
                if not m["indices"]:
                    count["empty"] += 1
                    continue
                parts = parts_of(doc, m)
                new = built(m, parts)
                b = mesh_data.write("StaticMesh", new)
                if mesh_data.write("StaticMesh", mesh_data.parse(pkg, "StaticMesh", b, 0)[0]) != b:
                    wrong.append(name + ": does not read back")
                count["meshes"] += 1
                if corners(new) != corners(m):
                    wrong.append(name + ": other triangles")
                for key in ("bounds", "render_box"):
                    if new[key][:6] != m[key][:6]:
                        wrong.append(name + ": another box")
                (a, fault), (old, _) = solids(new), solids(m)
                if fault:
                    wrong.append(name + ": " + fault)
                count["same collision"] += a == old
                count["same vertices"] += new["vertices"] == m["vertices"]
                same = len(new["edges"]) == len(m["edges"])
                count["same edges"] += same
                if m["tangents"]:
                    t, u = old_tangents(built(m, parts, True)), old_tangents(m)
                    count["tangents"] += len(u)
                    count["tangents computed within 10 degrees"] += sum(k in t and sum(a * b for a, b in zip(t[k], v)) > 0.985 for k, v in u.items())
            except Refused as err:
                wrong.append("%s: %s" % (name, err))
    return count, ["%s %s" % (os.path.basename(path), w) for w in wrong]


def round_trip(dump):
    paths, total, bad = tex.packages(dump), collections.Counter(), []
    paths.sort(key=os.path.getsize, reverse=True)
    with ProcessPoolExecutor(min(8, os.cpu_count() or 1)) as pool:
        for count, wrong in pool.map(one_package, paths):
            total.update(count)
            bad += wrong
    for line in bad[:30]:
        print("  " + line)
    print("%s mesh-import: %d meshes built again from their files, %d faults; %s"
          % ("FAIL" if bad or not total["meshes"] else "ok  ", total["meshes"], len(bad),
             ", ".join("%s %d" % (k, v) for k, v in sorted(total.items()) if k != "meshes")))
    return 1 if bad or not total["meshes"] else 0


def edited(folder, dump, kind="StaticMesh", change=None):
    """{package path: {export index: payload}}. `change(pkg, export, document)` gives the new mesh, or None for no change."""
    paths = {os.path.basename(p).lower(): p for p in tex.packages(dump)}
    work = {}
    for directory, _, files in sorted(os.walk(folder)):
        for f in sorted(files):
            stem, end = os.path.splitext(f)
            if end.lower() not in (".gltf", ".glb"):
                continue
            base = os.path.basename(directory)
            path = paths.get(base.lower())
            if not path:
                raise Refused("no package %s; the directory has its full file name" % base)
            pkg = tex.opened(path)
            e = {n.lower(): x for n, x in ex.names(pkg, kind).items()}.get(stem.lower())
            if not e:
                raise Refused("%s has no %s %s" % (base, kind, stem))
            try:
                new = (change or changed)(pkg, e, gltf_read.Document(os.path.join(directory, f)))
            except (Refused, gltf_read.Unreadable) as err:
                raise Refused("%s/%s: %s" % (base, f, err)) from err
            if new:
                work.setdefault(path, {})[e["index"]] = mesh_data.write(kind, new)
    return work


def write_packages(work, dump, out):
    """`work` is {package path: {export index: payload for position 0}}."""
    for path, new in work.items():
        pkg = tex.opened(path)
        blobs = {e["index"]: pkg.data[e["offset"]:e["offset"] + e["size"]] for e in pkg.exports}
        data = writer.relayout_blobs(pkg, {**blobs, **new})[0]
        target = os.path.join(out, os.path.relpath(path, dump))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "wb") as fh:
            fh.write(data)
        print("%s: %d mesh(es) changed, %+d bytes" % (os.path.relpath(target, out), len(new), len(data) - len(pkg.data)))
    return 0


def check():
    bad = []
    v = struct.pack("<24f", 0, 0, 0, 0, 0, 1, 10, 0, 0, 0, 0, 1, 10, 10, 0, 0, 0, 1, 0, 10, 3, 0, 0, 1)
    m = {"front": b"\0", "vertices": v, "coordinates": [{"uv": struct.pack("<8f", 0, 0, 1, 0, 1, 1, 0, 1), "stream": (0, 1)}], "colours": b"\xff" * 16,
         "indices": struct.pack("<6H", 0, 1, 2, 0, 2, 3), "sections": struct.pack("<i5H", 0, 0, 0, 3, 2, 2), "triangles": (0, b""),
         "collision_triangles": struct.pack("<4H", 0, 1, 2, 0), "tangents": bytes(48)}
    with tempfile.TemporaryDirectory() as folder:
        doc, blob = ex.document(m, "mesh", ["a"])
        ex.write(doc, blob, folder, "mesh")
        path = os.path.join(folder, "mesh.gltf")
        new = built(m, parts_of(gltf_read.Document(path), m), True)
        if new["vertices"] != v or new["indices"] != m["indices"] or new["bounds"][:6] != (0, 0, 0, 10, 10, 3):
            bad.append("an unchanged mesh")
        if struct.unpack("<3f", new["tangents"][12:24]) != (1, 0, 0) or len(new["edges"]) != 20 or solids(new)[1]:
            bad.append("the parts that follow from the triangles")
        doc["nodes"] = [{"mesh": 0, "scale": [0.02, 0.01, -0.01]}]
        ex.write(doc, blob, folder, "mesh")
        new = built(m, parts_of(gltf_read.Document(path), m))
        if [round(x, 3) for x in new["bounds"][:6]] != [0, -10, 0, 20, 0, 3] or new["indices"] != struct.pack("<6H", 0, 2, 1, 0, 3, 2):
            bad.append("a mesh that was scaled and mirrored")
        doc["materials"][0]["name"] = "slot7 a"
        ex.write(doc, blob, folder, "mesh")
        try:
            parts_of(gltf_read.Document(path), m)
            bad.append("an unknown material was taken")
        except Refused:
            pass
    many = array.array("f", [float(i % 7 * k) for i in range(60) for k in (1, 2, 3)])
    nodes, tri = tree(many, [(i, i + 1, i + 2, 0) for i in range(0, 57)])
    if len(tri) != 57 * 8 or solids({"vertices": b"".join(struct.pack("<6f", *many[i:i + 3], 0, 0, 0) for i in range(0, 180, 3)),
                                     "nodes": nodes, "collision_triangles": tri})[1]:
        bad.append("the collision tree")
    old = [(i, i + 1, i + 2, 0) for i in range(0, 57)]
    nodes, step = old_tree(many, old)
    if old_fault([tuple(many[i:i + 3]) for i in range(0, 180, 3)], old, nodes, step):
        bad.append("the old collision tree")
    fault = bytearray(nodes)
    struct.pack_into("<H", fault, 0, struct.unpack_from("<H", nodes, 20)[0])
    if not old_fault([tuple(many[i:i + 3]) for i in range(0, 180, 3)], old, bytes(fault), step):
        bad.append("a fault in the old collision tree")
    print("FAIL mesh-import: %s" % "; ".join(bad) if bad else
          "ok   mesh-import: an unchanged, a scaled and a mirrored mesh come out right, an unknown material is refused")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dump", help="the game directory")
    ap.add_argument("--edited", help="the edited meshes")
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
        print("FAIL mesh-import: %s" % err)
        return 1
    return write_packages(work, args.dump, args.out)


if __name__ == "__main__":
    sys.exit(main())
