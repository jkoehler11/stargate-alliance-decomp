#!/usr/bin/env python3
"""Move every object of every asset package, and read them all again.

    python3 tools/asset-move.py --dump GAME_DIR

An edit that changes one object's length moves all objects behind it, and textures, sounds and meshes keep file positions
inside. This adds one unused name to each package, so that everything moves, and lays it out with `pkg-write.py`. Then every
texture, sound and mesh has to read at its new place with the same content, and every other object has to have the same bytes.
"""
import argparse
import collections
import importlib.util
import os
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mesh_data  # noqa: E402

tex = mesh_data.tex
_spec = importlib.util.spec_from_file_location("pkg_write", os.path.join(HERE, "pkg-write.py"))
writer = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(writer)
ENDS = (".utx", ".usx", ".ukx", ".uax")


def content(pkg, e):
    """What an object holds, without the file positions."""
    kind, b = pkg.class_name_of(e), pkg.data[e["offset"]:e["offset"] + e["size"]]
    if kind == "Texture":
        return tex.read(pkg, e)
    if kind in mesh_data.CLASSES and pkg.data[4] > 126:
        return mesh_data.read(pkg, e)
    if kind in writer.LAZY_ARRAYS:
        fields = writer.lazy_fields(b, e["offset"], writer.LAZY_ARRAYS[kind])
        if not fields:
            raise tex.Refused("its positions were not found")
        for i in fields:
            b = b[:i] + (int.from_bytes(b[i:i + 4], "little") - e["offset"]).to_bytes(4, "little") + b[i + 4:]
    return b


def moved(path):
    """(classes moved, what is wrong)"""
    pkg, count = tex.opened(path), collections.Counter()
    if not pkg.exports or not pkg.names:
        return count, ""
    pkg.names.append(("AssetMoveTest", pkg.names[-1][1]))
    blobs = {e["index"]: pkg.data[e["offset"]:e["offset"] + e["size"]] for e in pkg.exports}
    try:
        data = writer.relayout_blobs(pkg, blobs, counts={"names": len(pkg.names)})[0]
        with tempfile.NamedTemporaryFile() as fh:
            fh.write(data)
            fh.flush()
            new = tex.opened(fh.name)
        for a, b in zip(pkg.exports, new.exports, strict=True):
            if a["size"] and a["offset"] == b["offset"]:
                return count, "%s did not move" % pkg.name(a["name"])
            if content(pkg, a) != content(new, b):
                return count, "%s changed" % pkg.name(a["name"])
            count[pkg.class_name_of(a)] += 1
    except (tex.Refused, SystemExit, ValueError) as why:
        return count, str(why)
    return count, ""


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dump", required=True, help="the game directory")
    args = ap.parse_args()
    paths = sorted(os.path.join(d, f) for d, _, files in os.walk(args.dump) for f in files if f.lower().endswith(ENDS))
    total, bad = collections.Counter(), 0
    with ProcessPoolExecutor(min(6, os.cpu_count() or 1)) as pool:
        for path, (count, wrong) in zip(paths, pool.map(moved, paths, chunksize=4)):
            total.update(count)
            if wrong:
                bad += 1
                print("  %s: %s" % (os.path.basename(path), wrong))
    kinds = ("Texture", "StaticMesh", "SkeletalMesh", "Sound", "MeshAnimation")
    print("%s asset-move: %d of %d packages read the same after every object moved (%s, %d other objects)"
          % ("FAIL" if bad or not paths else "ok  ", len(paths) - bad, len(paths), ", ".join("%d %s" % (total[k], k) for k in kinds),
             sum(total.values()) - sum(total[k] for k in kinds)))
    return 1 if bad or not paths else 0


if __name__ == "__main__":
    sys.exit(main())
