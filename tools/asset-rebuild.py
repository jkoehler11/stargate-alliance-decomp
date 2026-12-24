#!/usr/bin/env python3
"""Build every asset package of the game from its exported files (PLAN 5.1, milestone F).

    python3 tools/asset-rebuild.py --dump GAME_DIR --out DIR [-o inventory]    # 399 packages, about a minute
    python3 tools/asset-rebuild.py --check                                      # the committed counts, no dump

For each package the textures, sounds, animations, meshes, character models, materials, fonts, palettes,
physics shapes, brushes and small objects are written as files, those files are read, and
the objects are built from them. A mesh or model is always built anew, also when its file says what the package says: that is the
difference to the importers, which leave an unedited object alone. What no importer handles is kept as it is and counted as `kept`.

Every package is then read again. Textures, sounds, animations and everything that is kept have to have their old content, and
meshes and models the same triangles in the same materials. `rebuild-boot.py --assets DIR` puts the result on a disc.
"""
import argparse
import collections
import csv
import importlib.util
import json
import os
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


tex, Refused = mesh_data.tex, mesh_data.Refused
pictures = load("texture_import", "texture-import.py")
sounds = load("sound_import", "sound-import.py")
animations = load("animation_import", "animation-import.py")
meshes = load("mesh_import", "mesh-import.py")
models = load("skeletal_mesh", "skeletal-mesh.py")
move = load("asset_move", "asset-move.py")
texts = load("material_files", "material-files.py")
shapes = load("vert_mesh", "vert-mesh.py")
writer = meshes.writer
CSV = os.path.join(os.path.dirname(HERE), "inventory", "asset_rebuild.csv")
FIELDS = ["class", "objects", "from_files", "same_bytes", "kept"]
SHAPES = texts.shape_data.CLASSES
EXACT = ("Texture", "Sound", "MeshAnimation", "Font", "materials", *SHAPES, "small objects")      # come back with the shipped content
BUILT = ("Texture", "Sound", "MeshAnimation", "StaticMesh", "SkeletalMesh", "VertMesh", "Font", "materials", *SHAPES,
         "small objects")


def filed(folder, name, data):
    """`data` after its way through a file."""
    path = os.path.join(folder, name)
    with open(path, "wb") as fh:
        fh.write(data)
    with open(path, "rb") as fh:
        return fh.read()


def reread(data, path):
    """The new package. A palette in another package is looked for beside `path`, so the copy keeps its place in the game."""
    new = sounds.reread(data)
    new.path = path
    return new


def static_mesh(pkg, e, folder):
    m, doc = meshes.exported(pkg, e, folder)
    if not m["indices"]:
        raise Refused("an empty mesh")
    return mesh_data.write("StaticMesh", meshes.built(m, meshes.parts_of(doc, m)))


def skeletal_mesh(pkg, e, folder):
    """The first level comes from the file. The lower ones are not in it, and are built from their own triangles."""
    m = mesh_data.read(pkg, e)
    models.ex.write(*models.document(pkg, m, "model"), folder, "model")
    new = models.parts_of(gltf_read.Document(os.path.join(folder, "model.gltf")), m, models.bone_names(pkg, m))
    return mesh_data.write("SkeletalMesh", models.built(m, new, afresh=True))


def vert_mesh(pkg, e, folder):
    m, doc = shapes.exported(pkg, e, folder)
    return mesh_data.write("VertMesh", shapes.built(m, *shapes.shape_of(doc, m)))


def animation(pkg, e, folder):
    for other, data, a in animations.sets_of(pkg):
        if other["index"] == e["index"]:
            animations.anim.write(*animations.anim.gltf(a, "set"), folder, "set")
            moves = animations.changed_moves(a, gltf_read.Document(os.path.join(folder, "set.gltf")))
            return animations.rebuilt(data, a, {**dict(enumerate(a["moves"])), **moves})
    raise Refused("no such set")


def sound(pkg, e, folder):
    front, wav = sounds.stored(pkg, e)
    return sounds.payload(front, sounds.fitted(filed(folder, "sound.wav", wav), wav))


def text(pkg, e, folder):
    names = texts.Names(pkg)
    return texts.payload(json.loads(filed(folder, "text.json", texts.as_text(texts.document(pkg, e, names)).encode())), names)


BUILDERS = {"StaticMesh": static_mesh, "VertMesh": vert_mesh, "SkeletalMesh": skeletal_mesh,
            "MeshAnimation": animation, "Sound": sound,
            **dict.fromkeys(texts.CLASSES, text)}


def same(kind, old_pkg, old, new_pkg, new, from_file):
    if kind == "StaticMesh" and from_file:
        a, b = mesh_data.read(old_pkg, old), mesh_data.read(new_pkg, new)
        return meshes.corners(a) == meshes.corners(b) and not meshes.solids(b)[1]
    if kind == "SkeletalMesh" and from_file:
        a, b = mesh_data.read(old_pkg, old), mesh_data.read(new_pkg, new)
        return [models.drawn(models.as_filed(models.all_parts(x))) for x in a["details"]] == \
               [models.drawn(models.as_filed(models.all_parts(x))) for x in b["details"]]
    if kind == "VertMesh" and from_file:
        return shapes.shape(mesh_data.read(old_pkg, old)) == shapes.shape(mesh_data.read(new_pkg, new))
    return move.content(old_pkg, old) == move.content(new_pkg, new)


def one_package(job):
    """({class: counts}, what is wrong) of one package, written to `target`."""
    path, target = job
    pkg, count, wrong = tex.opened(path), collections.defaultdict(collections.Counter), []
    blobs = {e["index"]: pkg.data[e["offset"]:e["offset"] + e["size"]] for e in pkg.exports}
    shipped, files, from_file = dict(blobs), {}, set()
    with tempfile.TemporaryDirectory() as folder:
        for e in pkg.exports:
            kind = pkg.class_name_of(e)
            count[kind]["objects"] += 1
            try:
                if kind == "Texture":
                    ext, data = tex.encode(pkg, *tex.read(pkg, e))
                    files[e["index"]] = filed(folder, "picture" + ext, data)
                elif kind in BUILDERS:
                    blobs[e["index"]] = BUILDERS[kind](pkg, e, folder)
                else:
                    raise Refused("no importer")
                from_file.add(e["index"])
            except Refused:
                count[kind]["kept"] += 1
    try:
        data = pkg.data if blobs == shipped else writer.relayout_blobs(pkg, blobs)[0]
        new = reread(data, path)
        if files:
            data = pictures.patch(new, files)[0]
            new = reread(data, path)
        for old, e in zip(pkg.exports, new.exports, strict=True):
            kind, i = pkg.class_name_of(old), old["index"]
            if not same(kind, pkg, old, new, e, i in from_file):
                wrong.append("%s %s reads differently" % (kind, pkg.name(old["name"])))
            if i in from_file:
                count[kind]["from_files"] += 1
                count[kind]["same_bytes"] += move.content(pkg, old) == move.content(new, e)
    except (Refused, SystemExit, ValueError) as why:
        return dict(count), ["%s: %s" % (os.path.basename(path), why)]
    if not wrong:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "wb") as fh:
            fh.write(data)
    return dict(count), ["%s: %s" % (os.path.basename(path), w) for w in wrong]


def rebuild(dump, out, inventory, workers):
    paths = sorted((os.path.join(d, f) for d, _, files in os.walk(dump) for f in files if f.lower().endswith(move.ENDS)),
                   key=os.path.getsize, reverse=True)
    jobs = [(p, os.path.join(out, os.path.relpath(p, dump))) for p in paths]
    total, bad, moved = collections.defaultdict(collections.Counter), [], 0
    with ProcessPoolExecutor(workers) as pool:
        for (path, target), (count, wrong) in zip(jobs, pool.map(one_package, jobs)):
            for kind, c in count.items():
                total[kind].update(c)
            bad += wrong
            if not wrong:
                with open(path, "rb") as a, open(target, "rb") as b:
                    moved += a.read() != b.read()
    for line in bad[:30]:
        print("  " + line)
    for kind in [k for k in total if k not in BUILT]:
        total["materials" if kind in texts.MATERIALS else "small objects" if kind in texts.BLOCKS + texts.FLAGGED else "other classes"].update(total.pop(kind))
    rows = [dict({"class": k}, **{f: total[k][f] for f in FIELDS[1:]}) for k in BUILT + ("other classes",)]
    if inventory and not bad:
        with open(os.path.join(inventory, os.path.basename(CSV)), "w", newline="", encoding="utf-8") as fh:
            table = csv.DictWriter(fh, FIELDS, lineterminator="\n")
            table.writeheader()
            table.writerows(rows)
    print("%s asset-rebuild: %d packages built, %d faults, %d of them differ from the shipped ones; %d objects from files, %d of these with "
          "the shipped bytes" % ("FAIL" if bad or not paths else "ok  ", len(paths), len(bad), moved,
                                 sum(c["from_files"] for c in total.values()), sum(c["same_bytes"] for c in total.values())))
    return 1 if bad or not paths else 0


def check():
    with open(CSV, newline="", encoding="utf-8") as fh:
        rows = {r["class"]: {f: int(r[f]) for f in FIELDS[1:]} for r in csv.DictReader(fh)}
    bad = [k for k, r in rows.items() if r["from_files"] + r["kept"] != r["objects"] or r["same_bytes"] > r["from_files"]]
    bad += [k for k in BUILT if not rows.get(k, {}).get("from_files")]
    bad += [k for k in EXACT if k in rows and rows[k]["same_bytes"] != rows[k]["objects"]]
    with open(os.path.join(os.path.dirname(CSV), "asset_boot.csv"), newline="", encoding="utf-8") as fh:
        boots = [r["result"] for r in csv.DictReader(fh)]
    if not boots or set(boots) != {"PASS"}:
        bad.append("asset_boot.csv")
    if bad:
        print("FAIL asset-rebuild: the rows of %s do not add up" % ", ".join(sorted(set(bad))))
        return 1
    print("ok   asset-rebuild: %s" % ", ".join("%d of %d %s" % (rows[k]["from_files"], rows[k]["objects"], k) for k in BUILT))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dump", help="the game directory")
    ap.add_argument("--out", help="write the packages here, laid out like the game")
    ap.add_argument("-o", "--inventory", help="directory for asset_rebuild.csv")
    ap.add_argument("--jobs", type=int, default=min(6, os.cpu_count() or 1), help="packages at once; a large one takes 700 MB")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check()
    if not (args.dump and args.out):
        ap.error("--dump and --out")
    if os.path.realpath(args.out).startswith(os.path.realpath(args.dump)):
        ap.error("--out is inside the game directory")
    return rebuild(args.dump, args.out, args.inventory, args.jobs)


if __name__ == "__main__":
    sys.exit(main())
