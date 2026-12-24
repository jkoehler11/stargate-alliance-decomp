#!/usr/bin/env python3
"""Read a glTF 2.0 file as an editor writes it: `.gltf` with a `.bin` or embedded data, or `.glb`.

    python3 tools/gltf_read.py --check

`Document(path)` has the JSON in `.json` and `values(accessor)` as a flat array in the accessor's own type. Sparse accessors
and compressed meshes are refused, because nothing here could read them right.
"""
import array
import base64
import json
import os
import struct
import sys
import tempfile
import urllib.parse

KINDS = {5120: "b", 5121: "B", 5122: "h", 5123: "H", 5125: "I", 5126: "f"}
WIDTHS = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


class Unreadable(Exception):
    pass


class Document:
    def __init__(self, path):
        with open(path, "rb") as fh:
            data = fh.read()
        inside = None
        try:
            if data[:4] == b"glTF":
                o = 12
                while o + 8 <= len(data):
                    size, tag = struct.unpack_from("<I4s", data, o)
                    if tag == b"JSON":
                        self.json = json.loads(data[o + 8:o + 8 + size])
                    elif tag == b"BIN\0" and inside is None:
                        inside = data[o + 8:o + 8 + size]
                    o += 8 + size
            else:
                self.json = json.loads(data)
            if not self.json["asset"]["version"].startswith("2"):
                raise Unreadable("glTF 2.0 is needed")
        except (ValueError, KeyError, AttributeError, TypeError, struct.error) as err:
            raise Unreadable("%s is not a glTF file" % os.path.basename(path)) from err
        needs = self.json.get("extensionsRequired", [])
        if any("compression" in n for n in needs):
            raise Unreadable("the file is compressed (%s); export it without" % ", ".join(needs))
        self.blobs = []
        for b in self.json.get("buffers", []):
            uri = b.get("uri")
            if uri is None:
                self.blobs.append(inside or b"")
            elif uri.startswith("data:"):
                self.blobs.append(base64.b64decode(uri.partition(",")[2]))
            else:
                name = urllib.parse.unquote(uri)
                if os.path.isabs(name) or ".." in name.replace("\\", "/").split("/"):
                    raise Unreadable("a buffer outside the file's directory: %s" % name)
                with open(os.path.join(os.path.dirname(os.path.abspath(path)), name), "rb") as fh:
                    self.blobs.append(fh.read())

    def values(self, index):
        """A flat array; whole numbers marked `normalized` come as floats."""
        a = self.json["accessors"][index]
        if "sparse" in a or "bufferView" not in a:
            raise Unreadable("a sparse accessor")
        view = self.json["bufferViews"][a["bufferView"]]
        kind, width = KINDS[a["componentType"]], WIDTHS[a["type"]]
        size = struct.calcsize(kind) * width
        step = view.get("byteStride", size)
        start = view.get("byteOffset", 0) + a.get("byteOffset", 0)
        blob, n = self.blobs[view["buffer"]], a["count"]
        if n and start + (n - 1) * step + size > len(blob):
            raise Unreadable("an accessor runs over its buffer")
        raw = blob[start:start + n * size] if step == size else b"".join(blob[start + i * step:start + i * step + size] for i in range(n))
        out = array.array(kind, raw)
        if sys.byteorder == "big":
            out.byteswap()
        if a.get("normalized") and kind != "f":
            top = (1 << (8 * struct.calcsize(kind) - (kind in "bhi"))) - 1
            out = array.array("f", [max(-1.0, v / top) for v in out])
        return out


def check():
    bad = []
    blob = struct.pack("<3f4xH3f4xH", 1, 2, 3, 7, 4, 5, 6, 8)
    doc = {"asset": {"version": "2.0"}, "buffers": [{"byteLength": len(blob)}],
           "bufferViews": [{"buffer": 0, "byteStride": 18}],
           "accessors": [{"bufferView": 0, "componentType": 5126, "count": 2, "type": "VEC3"},
                         {"bufferView": 0, "byteOffset": 16, "componentType": 5123, "count": 2, "type": "SCALAR"},
                         {"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"}]}
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "a.gltf")
        for form in ("glb", "data", "file"):
            if form == "glb":
                text = json.dumps(doc).encode()
                text += b" " * (-len(text) % 4)
                body = struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(blob), b"BIN\0") + blob
                out = b"glTF" + struct.pack("<II", 2, 12 + len(body)) + body
            else:
                uri = "data:x;base64," + base64.b64encode(blob).decode() if form == "data" else "a%20b.bin"
                out = json.dumps(dict(doc, buffers=[{"byteLength": len(blob), "uri": uri}])).encode()
                with open(os.path.join(tmp, "a b.bin"), "wb") as fh:
                    fh.write(blob)
            with open(path, "wb") as fh:
                fh.write(out)
            d = Document(path)
            if list(d.values(0)) != [1, 2, 3, 4, 5, 6] or list(d.values(1)) != [7, 8]:
                bad.append(form)
        for why, action in (("over the buffer", lambda: d.values(2)),):
            try:
                action()
                bad.append(why)
            except Unreadable:
                pass
    print("FAIL gltf_read: %s" % ", ".join(bad) if bad else "ok   gltf_read: .glb, embedded and separate data read the same")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(check())
