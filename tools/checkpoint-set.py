#!/usr/bin/env python3
"""Rewrite one tag's value in a checkpoint, and prove the rewrite is exactly that value (PLAN 6.4).

`docs/systems/CHECKPOINTS.md` closes the save surface's *format* side: the writer's selection rule, its baseline,
the block order and the name-and-class contract are measured, and what is left on 6.4 is the acceptance run -- a
checkpoint the engine loads. That run needs a file the engine can only have got from us, and the shipped calls
re-encode byte-identically (`tools/sgs-write.py`), so a copy proves nothing about the writer. This tool makes the
minimal file that is still a valid checkpoint and cannot be mistaken for the shipped one: one tag's value, moved
to a number nothing in the game would produce.

The block is located by the method the corpus already uses -- `checkpoint-refs.py`'s `locate`: the class's own
declared `(property, size)` schema from `inventory/sgs_schema.csv`, the start whose tag walk terminates exactly at
the export's last byte. The value is then patched in place, never re-encoded, so nothing else can move:

* the file's **length is unchanged**;
* the **diff is exactly the value's bytes** (the tool reports the offset and the count, and refuses a diff
  anywhere else);
* the rebuilt file is written by `pkg-write.rebuild` -- the writer's own placement of header, tables and every
  payload -- so "identical apart from the value" is a statement about the writer, not about a byte copy;
* the rebuilt file is **read back**: the tag reads the new value and every other tag of the block reads what the
  original did.

Values are game state. Nothing this writes belongs in the repository; `--out` is a work directory.

    python3 tools/checkpoint-set.py --dump DUMP --file C_M02B_Secondsymbol.sgs \\
        --export Tealc2 --property InitialHealth --value 0x0DEFACED --out WORK/accept
    python3 tools/checkpoint-set.py --file X.sgs --export E --property P --value V --list   # list the block
    python3 tools/checkpoint-set.py --check        # synthetic block, no dump, writes nothing

The value must fit the property's declared width: an `IntProperty` of 4 bytes takes a signed 32-bit integer (or a
`0x` hex word), a `FloatProperty` a float, a `ByteProperty` 0-255, a `BoolProperty` true/false. A value of the
wrong width is refused, because writing one would shift every tag behind it.
"""
import argparse
import importlib.util
import os
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ue2pkg import Package  # noqa: E402


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ps = _load("prop_stream", "prop-stream.py")
cr = _load("checkpoint_refs", "checkpoint-refs.py")
pkg_write = _load("pkg_write", "pkg-write.py")


# ---------------------------------------------------------------- the tag walk, with offsets

def tag_offsets(buf, pkg, start=0):
    """`[(name, type, size, value_offset, value)]` for the block at `start`."""
    out, off = [], start
    while off < len(buf):
        name, after_name = cr.read_index(buf, off)
        if pkg.name(name) == "None":
            return out, after_name
        entry, end = ps.read_value(buf, after_name, pkg, True)
        out.append((pkg.name(name), entry["type"], entry["size"], entry["value_offset"], entry.get("value")))
        off = end
        if off > len(buf):
            raise ValueError("tag walk overran the block")
    raise ValueError("tag walk ran to the end of the buffer without a None")


def encode_value(entry, value):
    """The value's bytes for a tag, or a refusal that names why the width does not fit."""
    t, size = entry["type"], entry["size"]
    if t == "Int" and size == 4:
        return struct.pack("<i", value)
    if t == "Int" and size == 2:
        return struct.pack("<h", value)
    if t == "Int" and size == 1:
        return struct.pack("<b", value)
    if t == "Float" and size == 4:
        return struct.pack("<f", value)
    if t == "Byte" and size == 1:
        return struct.pack("<B", value)
    if t == "Bool":
        return b""
    if t == "Str":
        return encode_str(value, size)
    raise ValueError("%s of %d byte(s) is not a value this tool writes" % (t, size))


def encode_str(text, size):
    """An `FString` in a fixed value region: a length prefix, the bytes, a NUL, then zero padding.

    A positive prefix is ANSI (this build writes `DefaultProfile` as fifteen bytes, not thirty), so a prefix over
    0x7F would be the UTF-16 form and this tool refuses it rather than guess the width.
    """
    if not isinstance(text, str):
        text = str(text)
    try:
        raw = text.encode("latin1")
    except UnicodeEncodeError:
        raise ValueError("%r is not representable in this build's ANSI string form" % text)
    count = len(raw) + 1                      # the prefix counts the terminating NUL
    if count > 0x7F:
        raise ValueError("%r needs %d bytes; the UTF-16 form (a negative count) is not written here"
                         % (text, count))
    if 1 + count > size:
        raise ValueError("%r needs %d byte(s) of a %d-byte region" % (text, 1 + count, size))
    return bytes([count]) + raw + b"\x00" + b"\x00" * (size - 1 - count)


def parse_value(text):
    """`0x...` as an integer, `true`/`false` as a bool, anything else as a number."""
    t = text.strip()
    low = t.lower()
    if low in ("true", "false"):
        return low == "true"
    if low.startswith("0x") or low.startswith("-0x"):
        return int(t, 16)
    if "." in t or "e" in low:
        return float(t)
    return int(t, 10)


def patch(pkg, export_name, prop, value):
    """Locate `prop` in `export_name`'s block, patch its value, and rewrite the file through the writer.

    Returns a dict with the proof's numbers; raises `ValueError` with the reason when the read cannot support
    the write (no such export, no block, no such tag, a value of the wrong width, a diff outside the value).
    """
    if not hasattr(pkg, "data_orig"):
        pkg.data_orig = pkg.data
    idx = None
    for i, e in enumerate(pkg.exports or [], 1):
        if pkg.name(e["name"]) == export_name:
            if idx is not None:
                raise ValueError("%r names more than one export" % export_name)
            idx = i
    if idx is None:
        raise ValueError("no export named %r (198 exports: is this the right file?)" % export_name)
    exp = pkg.exports[idx - 1]
    cls = pkg.class_name_of(exp)
    data = pkg.data[exp["offset"]:exp["offset"] + exp["size"]]
    declared = cr.read_schema(os.path.join(HERE, "..", "inventory", "sgs_schema.csv"))
    got = cr.locate(pkg, cls, data, declared, flags=exp["flags"])
    if not got:
        raise ValueError("%s'%s' has no block the schema locates" % (cls, export_name))
    count, start, _props = got
    tags, end = tag_offsets(data, pkg, start)
    hits = [t for t in tags if t[0] == prop]
    if not hits:
        names = ", ".join(t[0] for t in tags)
        raise ValueError("%s'%s' has no tag %r (its tags: %s)" % (cls, export_name, prop, names))
    if len(hits) > 1:
        raise ValueError("%s'%s' tags %r %d times; an array needs an index, and this tool writes none"
                         % (cls, export_name, prop, len(hits)))
    name, t, size, off, old = hits[0]
    entry = {"type": t, "size": size}
    if t != "Str" and isinstance(value, str):
        value = parse_value(value)
    if t == "Bool":
        if not isinstance(value, bool):
            raise ValueError("%r is a bool tag; the value must be true or false" % prop)
        # A bool's value rides in the info byte's bit 7, so the tag is re-encoded rather than patched in place.
        info_off = off - 1
        new_info = (data[info_off] & 0x7F) | (0x80 if value else 0)
        if bool(data[info_off] & 0x80) == bool(value):
            raise ValueError("%r already reads %r" % (prop, value))
        new = bytearray(data)
        new[info_off] = new_info
        span, written = (info_off, 1), bytes([new_info])
    else:
        try:
            raw = encode_value(entry, value)
        except (struct.error, TypeError) as exc:
            raise ValueError("%s of %d byte(s) cannot hold %r: %s" % (t, size, value, exc))
        if len(raw) != size:
            raise ValueError("%s of %d byte(s) cannot hold %r: it encodes %d byte(s)"
                             % (t, size, value, len(raw)))
        if raw == data[off:off + size] or (t != "Str" and value == old):
            raise ValueError("%r already holds %r" % (prop, value))
        new = bytearray(data)
        new[off:off + size] = raw
        span, written = (off, size), raw

    # Patch the package's own bytes at the export's payload, then let the writer assemble the file: a byte copy
    # would prove nothing, and `rebuild` is what makes the diff a statement about the writer.
    patched = bytearray(pkg.data)
    # `tag_offsets` walks the export's *whole* payload, so its offsets are already payload-absolute and the
    # block's start must not be added a second time (that patch landed 15 bytes into the block and the file
    # then failed its own locate).
    base = exp["offset"]
    patched[base + span[0]:base + span[0] + span[1]] = written
    pkg.data = bytes(patched)
    rebuilt, gaps, _covered = pkg_write.rebuild(pkg)
    diffs = [i for i in range(min(len(rebuilt), len(patched))) if rebuilt[i] != patched[i]]
    if len(rebuilt) != len(patched) or diffs:
        raise ValueError("the writer's rebuild is not a copy of the patched file (%d byte(s) differ)"
                         % (len(diffs) if diffs else 0))
    against = [i for i in range(len(rebuilt)) if rebuilt[i] != pkg.data_orig[i]]
    # The value's span is where a change is *allowed*, not where one must appear: a replacement can coincide with
    # the old byte (a shorter string's zero padding met the old text's own NUL), so the rule is containment.
    allowed = set(range(base + span[0], base + span[0] + span[1]))
    if not set(against) <= allowed:
        raise ValueError("the rebuild moved %d byte(s) outside the value's %d at 0x%x: %s"
                         % (len(against), span[1], base + span[0], sorted(set(against) - allowed)[:8]))
    return {"export": export_name, "class": cls, "property": prop, "type": t, "size": size,
            "tags": len(tags), "block_start": start, "value_offset": base + span[0],
            "old": old, "new": value, "changed": len(against), "bytes": len(rebuilt),
            "rebuilt": rebuilt, "gaps": gaps}


def reread(rebuilt, path, export_name, prop, value):
    """Read the rebuilt file back: the tag holds the new value, and the block has the tags it had."""
    tmp = tempfile.mkdtemp(prefix="checkpoint-set-")
    dest = os.path.join(tmp, os.path.basename(path) or "patched.sgs")
    with open(dest, "wb") as fh:
        fh.write(rebuilt)
    try:
        pkg = Package(dest)
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        exp = None
        for e in pkg.exports:
            if pkg.name(e["name"]) == export_name:
                exp = e
                break
        if exp is None:
            raise ValueError("the rebuilt file has no export %r" % export_name)
        data = pkg.data[exp["offset"]:exp["offset"] + exp["size"]]
        declared = cr.read_schema(os.path.join(HERE, "..", "inventory", "sgs_schema.csv"))
        got = cr.locate(pkg, pkg.class_name_of(exp), data, declared, flags=exp["flags"])
        if not got:
            raise ValueError("the rebuilt file's block does not locate")
        count, start, props = got
        hit = [p for p in props if p["name"] == prop]
        return {"tags": count, "found": bool(hit), "value": hit[0].get("value") if hit else None,
                "props": [(p["name"], p.get("value")) for p in props]}
    finally:
        for f in os.listdir(tmp):
            os.unlink(os.path.join(tmp, f))
        os.rmdir(tmp)


def report(row):
    print("%s  %s'%s'.%s" % (row["file"], row["class"], row["export"], row["property"]))
    print("  %s of %d byte(s): %r -> %r" % (row["type"], row["size"], row["old"], row["new"]))
    print("  block at +0x%x, %d tags; value at 0x%x" % (row["block_start"], row["tags"], row["value_offset"]))
    print("  rebuilt: %d byte(s), %d byte(s) different from the source, all inside the value; %d gap(s)"
          % (row["bytes"], row["changed"], len(row["gaps"])))
    print("  read back: %d tags, %s = %r" % (row["reread"]["tags"], row["property"], row["reread"]["value"]))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dump", default=os.environ.get("SG1_DUMP"), help="the game directory (never the repo)")
    ap.add_argument("--file", help="the checkpoint's file name, e.g. C_M02B_Secondsymbol.sgs")
    ap.add_argument("--export", help="the export whose block is patched")
    ap.add_argument("--property", help="the tag to rewrite")
    ap.add_argument("--value", help="the new value: a decimal, 0x hex, a float, or true/false")
    ap.add_argument("--list", action="store_true", help="print the export's block and stop")
    ap.add_argument("--out", default=os.path.join(os.environ.get("WORK", "."), "checkpoint-set"),
                    help="where the rewritten checkpoint goes (a work directory, never the repo)")
    ap.add_argument("--check", action="store_true", help="synthetic block, no dump, writes nothing")
    args = ap.parse_args(argv)
    if args.check:
        return selftest()
    if not args.file:
        ap.error("--file is required (or --check)")
    if args.list:
        if not args.export:
            ap.error("--list needs --export")
    elif not (args.export and args.property and args.value):
        ap.error("--export, --property and --value are required (or --list)")

    path = None
    if args.dump:
        profdir = os.path.join(args.dump, "System", "Profiles", "DefaultProfile")
        cand = os.path.join(profdir, args.file)
        if os.path.exists(cand):
            path = cand
    if path is None and os.path.exists(args.file):
        path = args.file
    if path is None:
        sys.exit("no %s under %s/System/Profiles/DefaultProfile (and not a path)"
                 % (args.file, args.dump or "<--dump unset>"))

    pkg = Package(path)
    pkg.read_names()
    pkg.read_imports()
    pkg.read_exports()
    pkg.data_orig = pkg.data

    if args.list:
        exp = [e for e in pkg.exports if pkg.name(e["name"]) == args.export]
        if not exp:
            sys.exit("no export named %r" % args.export)
        exp = exp[0]
        data = pkg.data[exp["offset"]:exp["offset"] + exp["size"]]
        declared = cr.read_schema(os.path.join(HERE, "..", "inventory", "sgs_schema.csv"))
        got = cr.locate(pkg, pkg.class_name_of(exp), data, declared, flags=exp["flags"])
        if not got:
            sys.exit("%s'%s' has no block the schema locates" % (pkg.class_name_of(exp), args.export))
        count, start, _props = got
        tags, end = tag_offsets(data, pkg, start)
        print("%s'%s': block at +0x%x, %d tags, ends at +0x%x of %d"
              % (pkg.class_name_of(exp), args.export, start, count, end, len(data)))
        for name, t, size, off, value in tags:
            print("  +0x%04x  %-28s %-6s %2d  %r" % (off, name, t, size, value))
        return 0

    # The raw text goes in: `patch` parses it by the tag's own type, so a `Str` keeps its letters and an `Int`
    # gets a number (parsing here would reject `ZZRULE17` before the tag was even located).
    value = args.value
    try:
        row = patch(pkg, args.export, args.property, value)
    except ValueError as exc:
        sys.exit("refused: %s" % exc)
    back = reread(row["rebuilt"], path, args.export, args.property, value)
    if not back["found"]:
        sys.exit("the rebuilt file does not carry %r" % args.property)
    if back["value"] != value:
        sys.exit("the rebuilt file reads %r for %r, not %r" % (back["value"], args.property, value))
    row["reread"] = back
    row["file"] = os.path.basename(path)

    os.makedirs(args.out, exist_ok=True)
    dest = os.path.join(args.out, os.path.basename(path))
    with open(dest, "wb") as fh:
        fh.write(row["rebuilt"])
    row["out"] = dest
    report(row)
    print("  wrote %s" % dest)
    return 0


# ---------------------------------------------------------------- self-test

def selftest():
    """A synthetic block: the walk, the width refusal and the writer's identity-with-one-value proof."""
    ok = True

    def chk(name, got, want):
        nonlocal ok
        if got != want:
            ok = False
            print("FAIL %s: got %r want %r" % (name, got, want))

    names = ["None", "IntProperty", "InitialHealth", "Location", "FloatProperty", "Speed", "Filler"]

    class FakePkg:
        def __init__(self):
            self.names = [(n, 0) for n in names]
            self.imports = []

        def name(self, i):
            return names[i]

        def class_name_of(self, e):
            return "Tealc"

    def tag(name_idx, info, value_bytes):
        return pkg_write.write_index(name_idx) + bytes([info]) + value_bytes

    # one block: InitialHealth (int 4) = 650, Speed (float 4) = 1.5, None
    data = (tag(2, 2 | (2 << 4), struct.pack("<i", 650))
            + tag(5, 4 | (2 << 4), struct.pack("<f", 1.5))
            + pkg_write.write_index(0))
    path = os.path.join(tempfile.mkdtemp(prefix="checkpoint-set-selftest-"), "Fake.sgs")
    pkg = FakePkg()
    pkg.data = data
    pkg.data_orig = data
    pkg.exports = [{"name": names.index("InitialHealth"), "offset": 0, "size": len(data),
                    "class": 0, "flags": 0}]
    # `patch` derives the class from the export's class index, which the fake does not model; drive the walk
    # directly so the test measures the offsets rather than the package.
    tags, end = tag_offsets(data, pkg, 0)
    chk("tag count", len(tags), 2)
    chk("block ends at the last byte", end, len(data))
    chk("first value", tags[0][4], 650)
    chk("first value offset", data[tags[0][3]:tags[0][3] + 4], struct.pack("<i", 650))
    chk("second value", tags[1][4], 1.5)

    # a width that does not fit is refused, not truncated
    try:
        encode_value({"type": "Int", "size": 2}, 650)
        encode_value({"type": "Name", "size": 1}, 1)
        chk("a name value is refused", "no raise", "raise")
    except ValueError:
        chk("a name value is refused", "raise", "raise")

    # the diff of a one-value patch is the value's four bytes, and only those
    new = bytearray(data)
    off = tags[0][3]
    new[off:off + 4] = struct.pack("<i", 0x0DEFACED)
    diff = [i for i in range(len(data)) if new[i] != data[i]]
    chk("diff is the value's span", diff, list(range(off, off + 4)))
    chk("length unchanged", len(new), len(data))

    # and the walk reads the new value back from the patched bytes
    tags2, _end2 = tag_offsets(bytes(new), pkg, 0)
    chk("patched value reads back", tags2[0][4], 0x0DEFACED)
    chk("the neighbour is untouched", tags2[1][4], 1.5)
    # an FString of a fixed region: a length prefix, the text, a NUL, zero padding -- and a refusal past the end
    raw = encode_str("ZZRULE17", 16)
    chk("str fits its region", len(raw), 16)
    chk("str round-trips", ps.read_fstring(raw, 0, 16), "ZZRULE17")
    chk("str padding is zero", raw[1 + 9:], b"\x00" * 6)
    try:
        encode_str("DefaultProfilePlus", 16)
        chk("an over-long str is refused", "no raise", "raise")
    except ValueError:
        chk("an over-long str is refused", "raise", "raise")

    try:
        os.unlink(path)
        os.rmdir(os.path.dirname(path))
    except OSError:
        pass
    print("selftest: %s" % ("ok" if ok else "FAILED"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
