#!/usr/bin/env python3
"""Materials, fonts, palettes, physics shapes and brushes as JSON files, and edited ones back into their packages.

    python3 tools/material-files.py --dump GAME_DIR --export DIR [--package M02Tex]
    python3 tools/material-files.py --dump GAME_DIR --edited DIR --out NEW
    python3 tools/material-files.py --dump GAME_DIR --round-trip
    python3 tools/material-files.py --check                          # no dump

A material is a block of properties and nothing else. In the file each property has its name, its type and its value; a second
element of an array has an `index`. A reference is written `Texture'Package.Group.Name'`. A colour is red, green, blue, alpha.
Values may change, and properties may come and go. A name or an object the package does not know is refused.

A font is a list of characters, each with its place and size on one of the `textures` (`page`), and a kerning. The picture of a
character is changed with `texture-import.py`. Fonts of package versions before 119 keep their characters in pages of their own.

`Palette`, `KMeshProps` (physics shapes of a mesh), `Polys` and `Model` (a brush: its polygons, and the tree built from them) have their
layouts in `shape_data.py`. An edited `Polys` does not change the `Model`; the editor builds that. The smaller classes in `BLOCKS` are
properties and nothing else, like a material.
"""
import argparse
import collections
import importlib.util
import json
import os
import struct
import sys
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mesh_data  # noqa: E402
import shape_data  # noqa: E402

tex, Refused = mesh_data.tex, mesh_data.Refused


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, file))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ps, te, writer = load("prop_stream", "prop-stream.py"), load("tag_encode", "tag-encode.py"), load("pkg_write", "pkg-write.py")
MATERIALS = ("BumpShader", "BumpSpecularShader", "ColorModifier", "Combiner", "ConstantColor", "FadeColor", "FinalBlend",
             "MaterialSequence", "MaterialSwitch", "OpacityModifier", "PSDistortionMaterial", "PSModulatedDistortionMaterial",
             "PSShieldMaterial", "ParticleMaterial", "ScriptedTexture", "Shader", "TexEnvMap", "TexOscillator", "TexPanner", "TexRotator",
             "TexScaler", "VertexColor")
# Rosters, orders, notifies of animations, groups and what the editor left behind.
BLOCKS = ("ACTION_GotoAction", "ACTION_MoveToPoint", "ACTION_SpawnBot", "ACTION_WaitForTimer", "AnimNotify_Script",
          "AnimNotify_Sound", "BeamEmitter", "KarmaParamsSkel", "MeshEmitter", "Options2DShaperBezierDetail",
          "Options2DShaperExtrude", "Options2DShaperExtrudeToBevel", "Options2DShaperExtrudeToPoint", "Options2DShaperRevolve",
          "Options2DShaperSheet", "OptionsBrushScale", "OptionsDupTexture", "OptionsMapScale", "OptionsMatNewCameraPath",
          "OptionsMatNewStaticMesh", "OptionsNewClassFromSel", "OptionsNewTerrain", "OptionsNewTerrainLayer",
          "OptionsRotateActors", "OptionsSurfBevel", "OptionsTexAlignCylinder", "OptionsTexAlignPlanar", "Package",
          "RosterEntry", "Roster_Jaffa_Grunt", "Roster_Replicator", "SGOrderAttack", "SGOrderEngineer", "SGOrderFollow",
          "SGOrderGoto", "SpriteEmitter", "TexAlignerBox", "TexAlignerDefault", "TexAlignerFace", "TexAlignerPlanar")
FLAGGED = ("BackBufferTexture", "Cubemap")          # one byte behind the properties
CLASSES = MATERIALS + ("Font",) + shape_data.CLASSES + BLOCKS + FLAGGED
KINDS = {"Byte": (1, "<B"), "Int": (2, "<i"), "Float": (4, "<f")}
PLAIN = {"Color": "<4B", "Rotator": "<3i", "Vector": "<3f"}
OTHER = {"Bool": 3, "Object": 5, "Name": 6, "Array": 9, "Struct": 10, "Str": 13}
CHARACTER = "<4iB"
REFERENCES = ("Materials", "Sounds")         # arrays of objects; all others hold blocks of properties


class Names:
    """The names and objects of one package, by number and by text."""

    def __init__(self, pkg):
        self.pkg, self.number = pkg, {}
        for i in range(len(pkg.names)):
            self.number.setdefault(pkg.name(i).lower(), i)
        texts = {i: self._text(i) for i in [*range(-len(pkg.imports), 0), *range(1, len(pkg.exports) + 1)]}
        often = collections.Counter(t.lower() for t in texts.values())
        self.texts = {i: t + "#%d" % i if often[t.lower()] > 1 else t for i, t in texts.items()}
        self.refs = {t.lower(): i for i, t in self.texts.items()}

    def _text(self, ref):
        pkg, parts, at = self.pkg, [], ref
        kind = pkg.class_name_of(pkg.exports[ref - 1]) if ref > 0 else pkg.name(pkg.imports[-ref - 1]["class"])
        while at and len(parts) < 9:
            item = pkg.exports[at - 1] if at > 0 else pkg.imports[-at - 1]
            parts.append(pkg.name(item["name"]))
            at = item["outer"]
        return "%s'%s'" % (kind, ".".join(reversed(parts)))

    def text(self, ref):
        if ref and ref not in self.texts:
            raise Refused("reference %d" % ref)
        return self.texts[ref] if ref else None

    def ref(self, text):
        if text is None:
            return 0
        if str(text).lower() not in self.refs:
            raise Refused("the package has no object %s" % text)
        return self.refs[text.lower()]

    def name(self, text):
        if str(text).lower() not in self.number:
            raise Refused("the package has no name %r" % text)
        return self.number[text.lower()]


# ---- a block of properties

def value_of(b, kind, struct_name, names, prop=""):
    if kind in KINDS:
        return struct.unpack(KINDS[kind][1], b)[0]
    if kind in ("Object", "Name"):
        v, end = tex.compact(b, 0)
        if end != len(b):
            raise Refused("a reference of %d bytes" % len(b))
        return names.text(v) if kind == "Object" else names.pkg.name(v)
    if kind == "Str":
        n, o = tex.compact(b, 0)
        if n < 0 or o + n != len(b) or n and b[-1]:
            raise Refused("a string")
        return b[o:-1].decode("latin-1") if n else ""
    if kind == "Struct":
        return list(struct.unpack(PLAIN[struct_name], b)) if struct_name in PLAIN else block(b, names, whole=True)[0]
    if kind == "Array":
        count, o = tex.compact(b, 0)
        out = []
        for _ in range(count):
            if prop in REFERENCES:
                ref, o = tex.compact(b, o)
                out.append(names.text(ref))
                continue
            part, size = block(b[o:], names)
            out.append(part)
            o += size
        if o != len(b):
            raise Refused("an array")
        return out
    raise Refused("a property of type %s" % kind)


def block(b, names, whole=False):
    """([property], where the block ends)."""
    found, end, why = ps.read_block(b, names.pkg)
    if why != "None" or whole and end != len(b):
        raise Refused("the properties do not end with the object")
    out = []
    for p in found:
        entry = {"name": p["name"], "type": p["type"]}
        if p["array_index"]:
            entry["index"] = p["array_index"]
        if p["struct"]:
            entry["struct"] = p["struct"]
        at = p["value_offset"]
        entry["value"] = p["value"] if p["type"] == "Bool" else value_of(b[at:at + p["size"]], p["type"], p["struct"], names, p["name"])
        out.append(entry)
    return out, end


def packed(entry, names):
    kind, v = entry["type"], entry["value"]
    if kind in KINDS:
        return struct.pack(KINDS[kind][1], v)
    if kind == "Bool":
        if not isinstance(v, bool):
            raise Refused("%s is true or false" % entry["name"])
        return b""
    if kind in ("Object", "Name"):
        return mesh_data.index(names.ref(v) if kind == "Object" else names.name(v))
    if kind == "Str":
        raw = v.encode("latin-1") + b"\0" if v else b""
        return mesh_data.index(len(raw)) + raw
    if kind == "Struct":
        return struct.pack(PLAIN[entry["struct"]], *v) if entry["struct"] in PLAIN else written(v, names)
    if kind == "Array":
        parts = [mesh_data.index(names.ref(p)) if entry["name"] in REFERENCES else written(p, names) for p in v]
        return mesh_data.index(len(v)) + b"".join(parts)
    raise Refused("a property of type %s" % kind)


def written(entries, names):
    out = b""
    for e in entries:
        raw = packed(e, names)
        tag = {"name": names.name(e["name"]), "type": KINDS[e["type"]][0] if e["type"] in KINDS else OTHER[e["type"]], "size": len(raw),
               "index": e.get("index", 0), "struct": names.name(e["struct"]) if e["type"] == "Struct" else None}
        out += te.encode_tag(tag, e["value"] is True) + raw
    return out + mesh_data.index(names.name("None"))


# ---- a font

def characters(b, o):
    count, o = tex.compact(b, o)
    size = struct.calcsize(CHARACTER)
    return [list(struct.unpack_from(CHARACTER, b, o + i * size)) for i in range(count)], o + count * size


def font(b, o, names):
    """The part of a font behind its properties."""
    out, version = {}, names.pkg.data[4]
    if version < 119:
        pages, o = tex.compact(b, o)
        out["pages"] = []
        for _ in range(pages):
            ref, o = tex.compact(b, o)
            count, o = tex.compact(b, o)
            out["pages"].append({"texture": names.text(ref), "characters": [list(struct.unpack_from("<4i", b, o + 16 * i)) for i in range(count)]})
            o += 16 * count
        out["per_page"] = struct.unpack_from("<i", b, o)[0]
        o += 4
    else:
        out["characters"], o = characters(b, o)
        count, o = tex.compact(b, o)
        out["textures"] = []
        for _ in range(count):
            ref, o = tex.compact(b, o)
            out["textures"].append(names.text(ref))
    out["kerning"] = struct.unpack_from("<i", b, o)[0]
    out["rest"] = b[o + 4:].hex()
    return out


def font_bytes(f, names):
    if "pages" in f:
        out = mesh_data.index(len(f["pages"]))
        for p in f["pages"]:
            out += mesh_data.index(names.ref(p["texture"])) + mesh_data.index(len(p["characters"]))
            out += b"".join(struct.pack("<4i", *c) for c in p["characters"])
        out += struct.pack("<i", f["per_page"])
    else:
        if any(c[4] >= len(f["textures"]) and any(c) for c in f["characters"]):
            raise Refused("a character on a texture the font does not have")
        out = mesh_data.index(len(f["characters"])) + b"".join(struct.pack(CHARACTER, *c) for c in f["characters"])
        out += mesh_data.index(len(f["textures"])) + b"".join(mesh_data.index(names.ref(t)) for t in f["textures"])
    return out + struct.pack("<i", f["kerning"]) + bytes.fromhex(f["rest"])


def document(pkg, e, names):
    kind, b = pkg.class_name_of(e), pkg.data[e["offset"]:e["offset"] + e["size"]]
    try:
        found, end = block(b, names, whole=kind in MATERIALS + BLOCKS)
        doc = {"class": kind, "properties": found}
        if kind == "Font":
            doc.update(font(b, end, names))
        elif kind in shape_data.CLASSES:
            doc.update(shape_data.tail(kind, b, end, names))
        elif kind in FLAGGED:
            if len(b) != end + 1:
                raise Refused("%d bytes behind the properties" % (len(b) - end))
            doc["last"] = b[end]
        return doc
    except (IndexError, struct.error) as err:
        raise Refused("the object is too short") from err


def payload(doc, names):
    try:
        out = written(doc["properties"], names)
        if doc["class"] in shape_data.CLASSES:
            return out + shape_data.tail_bytes(doc["class"], doc, names)
        if doc["class"] in FLAGGED:
            return out + bytes([doc["last"]])
        return out + (font_bytes(doc, names) if doc["class"] == "Font" else b"")
    except (KeyError, TypeError, ValueError, struct.error, AttributeError) as err:
        raise Refused("the file cannot be used: %s %s" % (type(err).__name__, err)) from err


def as_text(doc):
    """JSON with one line for each property, character, polygon or node."""
    lines = []
    for key, value in doc.items():
        text = json.dumps(value, ensure_ascii=False)
        if isinstance(value, list) and value and isinstance(value[0], (list, dict)):
            text = "[\n  %s\n ]" % ",\n  ".join(json.dumps(v, ensure_ascii=False) for v in value)
        lines.append(" %s: %s" % (json.dumps(key), text))
    return "{\n%s\n}\n" % ",\n".join(lines)


def objects(pkg):
    return [e for e in pkg.exports if pkg.class_name_of(e) in CLASSES and e["size"]]


# ---- the game

def one_package(path):
    pkg, count, wrong = tex.opened(path), collections.Counter(), []
    names = Names(pkg)
    for e in objects(pkg):
        name = "%s %s" % (os.path.basename(path), pkg.name(e["name"]))
        try:
            if payload(json.loads(as_text(document(pkg, e, names))), names) != pkg.data[e["offset"]:e["offset"] + e["size"]]:
                wrong.append(name + ": other bytes")
            count[pkg.class_name_of(e)] += 1
        except Refused as err:
            wrong.append("%s: %s" % (name, err))
    return count, wrong


def round_trip(dump):
    total, bad = collections.Counter(), []
    with ProcessPoolExecutor(min(6, os.cpu_count() or 1)) as pool:
        for count, wrong in pool.map(one_package, tex.packages(dump), chunksize=4):
            total.update(count)
            bad += wrong
    for line in bad[:30]:
        print("  " + line)
    fonts, shapes = total["Font"], {k: total[k] for k in shape_data.CLASSES}
    print("%s material-files: %d materials, %d fonts, %s and %d smaller objects written as files and back, %d faults"
          % ("FAIL" if bad or not fonts else "ok  ", sum(total[k] for k in MATERIALS), fonts, ", ".join("%d %s" % (n, k) for k, n in shapes.items()),
             sum(total[k] for k in BLOCKS + FLAGGED), len(bad)))
    return 1 if bad or not fonts else 0


def export(dump, folder, package):
    done = 0
    for path in tex.packages(dump):
        base = os.path.basename(path)
        if package and os.path.splitext(base)[0].lower() != package.lower():
            continue
        pkg = tex.opened(path)
        names = Names(pkg)
        for e in objects(pkg):
            os.makedirs(os.path.join(folder, base), exist_ok=True)
            with open(os.path.join(folder, base, "%s.%d.json" % (pkg.name(e["name"]), e["index"])), "w", encoding="utf-8") as fh:
                fh.write(as_text(document(pkg, e, names)))
            done += 1
    print("%s material-files: %d files written" % ("ok  " if done else "FAIL", done))
    return 0 if done else 1


def edited(folder, dump):
    """{package path: {export index: payload}} of the files that differ from their object."""
    paths, work = {os.path.basename(p).lower(): p for p in tex.packages(dump)}, {}
    for base in sorted(os.listdir(folder)):
        if base.lower() not in paths:
            raise Refused("the game has no package %s; the directory has its full file name" % base)
        pkg = tex.opened(paths[base.lower()])
        names, found = Names(pkg), {"%s.%d.json" % (pkg.name(e["name"]), e["index"]): e for e in objects(pkg)}
        for f in sorted(os.listdir(os.path.join(folder, base))):
            if f not in found:
                raise Refused("%s has no such object %s" % (base, f))
            e = found[f]
            try:
                with open(os.path.join(folder, base, f), encoding="utf-8") as fh:
                    doc = json.load(fh)
                if doc.get("class") != pkg.class_name_of(e):
                    raise Refused("the class cannot change")
                new = payload(doc, names)
            except (Refused, ValueError) as err:
                raise Refused("%s/%s: %s" % (base, f, err)) from err
            if new != pkg.data[e["offset"]:e["offset"] + e["size"]]:
                work.setdefault(paths[base.lower()], {})[e["index"]] = new
    return work


def write_packages(work, dump, out):
    for path, new in work.items():
        pkg = tex.opened(path)
        blobs = {e["index"]: pkg.data[e["offset"]:e["offset"] + e["size"]] for e in pkg.exports}
        data = writer.relayout_blobs(pkg, {**blobs, **new})[0]
        target = os.path.join(out, os.path.relpath(path, dump))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "wb") as fh:
            fh.write(data)
        print("%s: %d object(s) changed, %+d bytes" % (os.path.relpath(target, out), len(new), len(data) - len(pkg.data)))
    return 0


def check():
    class Tiny:
        names = [(n, 0) for n in ("Diffuse", "None", "Matrix", "M", "X", "Glow", "Items", "Shader", "Texture", "Rock", "Tint", "Color", "Materials")]
        exports, imports, data = [{"name": 9, "outer": 0}], [], bytes([0, 0, 0, 0, 128])

        def name(self, i):
            return self.names[i][0] if 0 <= i < len(self.names) else "?"

        def class_name_of(self, _e):
            return "Texture"
    names, bad = Names(Tiny()), []
    doc = {"class": "Font", "kerning": 1, "rest": "0000000000", "characters": [[0, 0, 8, 9, 0], [0, 0, 0, 0, 0]], "textures": ["Texture'Rock'"], "properties": [
        {"name": "Diffuse", "type": "Object", "value": "Texture'Rock'"}, {"name": "Glow", "type": "Bool", "value": True},
        {"name": "X", "type": "Float", "index": 2, "value": 0.5}, {"name": "Tint", "type": "Struct", "struct": "Color", "value": [1, 2, 3, 4]},
        {"name": "M", "type": "Struct", "struct": "Matrix", "value": [{"name": "X", "type": "Int", "value": -7}]},
        {"name": "Items", "type": "Array", "value": [[{"name": "X", "type": "Byte", "value": 9}], []]},
        {"name": "Materials", "type": "Array", "value": [None, "Texture'Rock'"]}]}
    raw = payload(doc, names)
    found, end = block(raw, names)
    if dict({"class": "Font", "properties": found}, **font(raw, end, names)) != doc:
        bad.append("a font with every kind of property")
    for what, entry in (("name", {"name": "Nobody", "type": "Int", "value": 1}), ("object", {"name": "X", "type": "Object", "value": "Texture'Sand'"}),
                        ("value", {"name": "X", "type": "Byte", "value": 300})):
        try:
            payload({"class": "Shader", "properties": [entry]}, names)
            bad.append("an unknown %s was taken" % what)
        except Refused:
            pass
    print("FAIL material-files: %s" % "; ".join(bad) if bad else
          "ok   material-files: a font with every kind of property comes back, unknown names, objects and values are refused")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dump", help="the game directory")
    ap.add_argument("--export", metavar="DIR")
    ap.add_argument("--package", help="export only this package, without its extension")
    ap.add_argument("--edited", help="the edited files")
    ap.add_argument("--out", help="write the changed packages here")
    ap.add_argument("--round-trip", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check()
    if not args.dump or not (args.export or args.round_trip or args.edited and args.out):
        ap.error("--dump with --export, --round-trip, or --edited and --out")
    if args.round_trip:
        return round_trip(args.dump)
    if os.path.realpath(args.export or args.out).startswith(os.path.realpath(args.dump)):
        ap.error("the output is inside the game directory")
    try:
        if args.export:
            return export(args.dump, args.export, args.package)
        work = edited(args.edited, args.dump)
    except Refused as err:
        print("FAIL material-files: %s" % err)
        return 1
    return write_packages(work, args.dump, args.out)


if __name__ == "__main__":
    sys.exit(main())
