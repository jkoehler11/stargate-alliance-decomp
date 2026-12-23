#!/usr/bin/env python3
"""Export the packages umodel refuses. `asset-export.py` calls this for every package that failed there.

    sounds     a `Sound` holds a whole WAV file: `sound-export.py`
    textures   four packages declare sizes umodel stops at: `texture-export.py`
    meshes     two mesh packages fail only because they name such a texture. umodel gets a directory of links to the game
               without the refused texture packages and exports the meshes; their materials miss those textures.
    a vehicle  `goa_warhawk` is the only mesh whose collision shapes have spheres, and umodel reads those in another layout.
               (It reads the boxes of eleven other meshes.) It gets a copy of the package in which that mesh ends in front of
               its shapes.

The shapes are read here, not dropped blind: `collision` accepts a block only when it runs to the payload's last byte.
Files are game data and go where the caller says. `--check` needs no dump.
"""
import argparse
import collections
import importlib.util
import json
import os
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), os.path.join(HERE, name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tex, snd, anim = load("texture-export"), load("sound-export"), load("animation-export")
EMPTY = 9           # a mesh without shapes ends in an int, four empty counts or references and one more: nine zero bytes


def sounds(path, out):
    """(sounds, written)"""
    pkg, total, written = tex.opened(path), 0, 0
    os.makedirs(out, exist_ok=True)
    for e in pkg.exports:
        if pkg.class_name_of(e) != "Sound":
            continue
        total += 1
        found = snd.riff_of(pkg.data[e["offset"]:e["offset"] + e["size"]])
        if found:
            with open(os.path.join(out, "%s.%d.wav" % (snd.safe(pkg.name(e["name"])), e["index"])), "wb") as fh:
                fh.write(found[1])
            written += 1
    return total, written


def leftovers(path, out):
    """What umodel passes over without a word: 16-bit height maps, sounds in packages that are not sound packages, and
    textures of one name in two groups, which overwrite each other. Returns {class: written}."""
    pkg, done = tex.opened(path), {}
    names = collections.Counter(pkg.name(e["name"]).lower() for e in pkg.exports if pkg.class_name_of(e) == "Texture")
    os.makedirs(out, exist_ok=True)
    for e in pkg.exports:
        kind, name = pkg.class_name_of(e), snd.safe(pkg.name(e["name"]).strip())
        if kind == "Texture":
            values, fmt, chain = tex.read(pkg, e)
            if fmt != tex.G16 and names[pkg.name(e["name"]).lower()] == 1:
                continue
            ext, data = tex.encode(pkg, values, fmt, chain)
        elif kind == "Sound":
            found = snd.riff_of(pkg.data[e["offset"]:e["offset"] + e["size"]])
            if not found:
                continue
            ext, data = ".wav", found[1]
        else:
            continue
        os.makedirs(os.path.join(out, kind), exist_ok=True)
        with open(os.path.join(out, kind, "%s.%d%s" % (name, e["index"], ext)), "wb") as fh:
            fh.write(data)
        done[kind] = done.get(kind, 0) + 1
    return done


def animations(path, out):
    """The package's animation sets as glTF. Returns how many."""
    return len({row[2] for row in anim.export_package(path, os.path.join(out, "MeshAnimation"))})


# The classes an export has to account for.
HELD = ("Texture", "StaticMesh", "SkeletalMesh", "VertMesh", "Sound", "MeshAnimation")
WRITTEN = (".png", ".dds", ".gltf", ".wav", ".3d")
GROUPS = "by-group"      # umodel's output with group names, for a package that repeats a mesh name


def has_content(path):
    """A mesh with a vertex, or a set with an animation."""
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if "meshes" not in data:
        return bool(data.get("animations"))
    return any(data["accessors"][p["attributes"]["POSITION"]]["count"]
               for mesh in data.get("meshes", []) for p in mesh["primitives"])


def repeats_mesh(path):
    pkg = tex.opened(path)
    names = [pkg.name(e["name"]).lower() for e in pkg.exports if pkg.class_name_of(e) == "StaticMesh"]
    return len(set(names)) < len(names)


def census(path, out):
    """{class: (held, written)} of one package: its objects against the files in `out`, by name and class.

    umodel numbers a repeated name (`name_1`), `VertMesh` files end in `_a` and `_d`, and this project's own files carry
    the export number (`name.12`). An object counts as written when a file is left for it. A `.gltf` without
    a vertex is no mesh: umodel writes one for `veh_jeep`, which it cannot convert."""
    pkg = tex.opened(path)
    files = collections.defaultdict(list)
    for root, _dirs, names in os.walk(out):
        grouped = GROUPS in os.path.relpath(root, out).split(os.sep)
        for f in names:
            stem, ext = os.path.splitext(f)
            if ext in WRITTEN and (ext != ".gltf" or has_content(os.path.join(root, f))):
                files[GROUPS if grouped else os.path.basename(root)].append(stem.lower())
    result = {}
    for kind in HELD:
        # The project's own files of a whole package lie in its directory, not in one per class.
        pool = files[kind] + files[os.path.basename(out)]
        if kind == "StaticMesh" and files[GROUPS]:
            pool = files[GROUPS]
        held = written = 0
        for e in pkg.exports:
            if pkg.class_name_of(e) != kind:
                continue
            held += 1
            raw = pkg.name(e["name"]).strip().lower()
            for stem in {raw, snd.safe(raw)}:
                match = ["%s.%d" % (stem, e["index"]), stem, stem + "_a"] + ["%s_%d" % (stem, i) for i in range(1, 9)]
                hit = next((m for m in match if m in pool), None)
                if hit:
                    pool.remove(hit)
                    written += 1
                    break
        if held:
            result[kind] = (held, written)
    return result


def collision(pkg, export):
    """The shapes at the end of a skeletal mesh as a dict with `at`, or None when there is no single reading.

    Zero int, the `KMeshProps`, spheres (bone, centre, radius, three flags), boxes (bone, centre, size, three flags),
    `Model`s, and a static mesh."""
    b = pkg.data[export["offset"]:export["offset"] + export["size"]]
    props = [i + 1 for i, e in enumerate(pkg.exports) if pkg.class_name_of(e) == "KMeshProps"]
    models = {i + 1 for i, e in enumerate(pkg.exports) if pkg.class_name_of(e) == "Model"}
    found = []
    for at in range(max(0, len(b) - 4096), len(b) - EMPTY):
        if b[at:at + 4] != bytes(4):
            continue
        try:
            ref, o = tex.compact(b, at + 4)
            if ref not in props:
                continue
            shapes = []
            for floats in (4, 6):
                count, o = tex.compact(b, o)
                part = []
                for _ in range(count):
                    bone, o = tex.compact(b, o)
                    part.append((pkg.name(bone),) + struct.unpack_from("<%df3i" % floats, b, o))
                    o += 4 * floats + 12
                shapes.append(part)
            count, o = tex.compact(b, o)
            solid = []
            for _ in range(count):
                ref, o = tex.compact(b, o)
                solid.append(ref)
            mesh, o = tex.compact(b, o)
            if o == len(b) and set(solid) <= models:
                found.append({"at": at, "spheres": shapes[0], "boxes": shapes[1], "models": solid, "mesh": mesh})
        except (IndexError, struct.error):
            continue
    return found[0] if len(found) == 1 else None


def sized(value, width):
    """`value` as a compact index of exactly `width` bytes."""
    out = [value & 0x3F | (0x40 if width > 1 else 0)]
    value >>= 6
    for i in range(1, width):
        out.append(value & 0x7F | (0x80 if i < width - 1 else 0))
        value >>= 7
    if value:
        raise ValueError("the value needs more bytes")
    return bytes(out)


def without_collision(path):
    """(package bytes, meshes changed): a mesh with collision spheres ends in front of its shapes, and its size says so."""
    pkg = tex.opened(path)
    data, changed = bytearray(pkg.data), 0
    for e in pkg.exports:
        shapes = collision(pkg, e) if pkg.class_name_of(e) == "SkeletalMesh" else None
        if not shapes or not shapes["spheres"]:
            continue
        size = shapes["at"] + EMPTY
        # The export's size and offset stand side by side in the table; the pair is written nowhere else.
        for width in range(1, 6):
            try:
                old = sized(e["size"], width)
            except ValueError:
                continue
            at = [i for i in range(pkg.export_offset, len(data) - width)
                  if data[i:i + width] == old and tex.compact(data, i + width)[0] == e["offset"]]
            break
        if len(at) != 1:
            raise SystemExit("asset-fallback: the size of %s was found %d times" % (pkg.name(e["name"]), len(at)))
        data[at[0]:at[0] + width] = sized(size, width)
        data[e["offset"] + shapes["at"]:e["offset"] + size] = bytes(EMPTY)
        changed += 1
    return bytes(data), changed


def view(game, hidden, replaced):
    """A temporary directory that looks like the game: links to its packages, without `hidden`, with `replaced` contents."""
    root = tempfile.TemporaryDirectory(prefix="asset-view-")
    for part in ("System", "Textures", "StaticMeshes", "Animations"):
        os.mkdir(os.path.join(root.name, part))
        for name in os.listdir(os.path.join(game, part)):
            source, target = os.path.join(os.path.abspath(game), part, name), os.path.join(root.name, part, name)
            if source in replaced:
                with open(target, "wb") as fh:
                    fh.write(replaced[source])
            elif source not in hidden:
                os.symlink(source, target)
    return root


def check():
    class Fake:
        names = ["None", "bone_a", "bone_b"]
        kinds = ["KMeshProps", "Model", "SkeletalMesh"]
        exports = [{"kind": k} for k in kinds]

        def name(self, i):
            return self.names[i]

        def class_name_of(self, e):
            return e["kind"]

    shapes = (bytes(4) + bytes([1, 1, 1]) + struct.pack("<4f3i", 1, 2, 3, 4, 1, 0, 0)
              + bytes([1, 2]) + struct.pack("<6f3i", 0, 20, 0, 60, 200, 100, 0, 1, 1) + bytes([1, 2, 0]))
    pkg, bad = Fake(), []
    front = bytes(range(1, 200))
    for blob, want in ((front + shapes, len(front)), (front + shapes + b"\1", None), (front + bytes(EMPTY), None)):
        pkg.data = blob
        got = collision(pkg, {"offset": 0, "size": len(blob)})
        if (got and got["at"]) != want:
            bad.append("%s instead of %s" % (got, want))
    pkg.data = front + shapes
    got = collision(pkg, {"offset": 0, "size": len(pkg.data)})
    if not got or got["boxes"] != [("bone_b", 0, 20, 0, 60, 200, 100, 0, 1, 1)] or got["models"] != [2]:
        bad.append("the shapes read %s" % got)
    if any(tex.compact(sized(v, w), 0) != (v, w) for v, w in ((5, 1), (854771, 3), (854771, 4), (100, 3))):
        bad.append("a size at a fixed width does not read back")
    print("FAIL asset-fallback: %s" % "; ".join(bad) if bad else
          "ok   asset-fallback: collision shapes are read only when they fill the payload, a size keeps its width")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--collision", metavar="PACKAGE", help="print the collision shapes of a package's skeletal meshes")
    args = ap.parse_args()
    if args.collision:
        pkg = tex.opened(args.collision)
        for e in pkg.exports:
            if pkg.class_name_of(e) == "SkeletalMesh":
                print(pkg.name(e["name"]), collision(pkg, e))
        return 0
    return check()


if __name__ == "__main__":
    sys.exit(main())
