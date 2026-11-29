#!/usr/bin/env python3
"""A minimal Unreal Engine 2 package reader: header, name table, and (best effort) the export table.

Every content question in this repository that is still open comes back to the same missing piece: a way to
read a `.u`/`.unr` without UELib. Maps (5.2), the ucpp function records (4.7), the SFX inside `.uax`, and
the `Packages.md5` digests all need it. This is the first honest slice of one: the two tables that can be
parsed and *checked* -- the header and the name table -- plus the import and export tables, which now parse
every shipped package including the `.sgs` checkpoints (whose export entries drop the serial offset when the
serial size is zero; see `read_exports`).

    python3 tools/ue2pkg.py DUMP/System/Core.u
    python3 tools/ue2pkg.py DUMP/System -o inventory     # every .u: inventory/package_names.csv

The name table is worth having on its own: it is every identifier in the package -- class names, property
names, function names -- so it answers "does this class declare a function called X" without a decompiler.
"""
import argparse
import csv
import os
import struct
import sys

TAG = 0x9E2A83C1


def read_compact(data, off):
    """`(value, next offset)` for one UE2 compact index in a **payload**: bit 7 ends the run.

    `Package.read_index` tests `b & 0x7f` for the continuation instead of bit 7, which is right for every index
    the import and export tables hold and wrong for the first multi-byte value this project reads out of a
    payload: the `ScriptText` length. Both codecs agree on a one-byte index, which is why the tables never
    showed the difference; the payload reader keeps its own function rather than "fixing" a table decoder that
    has parsed 425 packages (see `docs/PACKAGE_READER.md`).
    """
    b = data[off]
    off += 1
    sign, more, val, shift = b & 0x80, b & 0x40, b & 0x3F, 6
    while more and shift < 40:
        b = data[off]
        off += 1
        val |= (b & 0x7F) << shift
        shift += 7
        more = b & 0x80
    return (-val if sign else val), off


def text_buffer(raw, where=""):
    """A `TextBuffer.ScriptText` payload's text, cut by the export's own length field.

    The payload is `<9 zero bytes><compact index length><text><NUL>`, and the three parts account for the
    export's whole byte range on **2,319 of 2,319** `ScriptText` exports in the 18 `System/*.u` packages -- so
    the start of a class's text is a field to read, not a token to guess at (`tools/header-run.py` measured it
    against the compiler's own line/character words; `docs/PACKAGE_SCRIPT_TEXT.md`). The token search this
    replaces -- the first `class ` or `//` in 4 KiB, walked back over the blank lines it swallowed -- began the
    text of 101 classes after their `/* ... */` banner block and of five more after a leading space or tab, so
    every count taken over the text was taken over a buffer with its head cut off.

    A payload whose three parts do not add up **raises** instead of guessing a start: every number a caller
    takes from the text depends on this offset.
    """
    if len(raw) < 11:
        raise ValueError("%s: a %d-byte ScriptText is too short for the length field"
                         % (where or "?", len(raw)))
    if raw[:9] != b"\x00" * 9:
        raise ValueError("%s: the ScriptText prologue is %r, not nine zero bytes"
                         % (where or "?", raw[:9]))
    n, off = read_compact(raw, 9)
    if off + n != len(raw) or raw[-1:] != b"\x00":
        raise ValueError("%s: the ScriptText length %d from offset %d does not account for the %d-byte export "
                         "(prefix 9, index %d, text+NUL %d)"
                         % (where or "?", n, off, len(raw), off - 9, len(raw) - off))
    return raw[off:off + n - 1].decode("latin1", "replace")


class Package:
    def __init__(self, path):
        self.path = path
        with open(path, "rb") as f:
            self.data = f.read()
        d = self.data
        if len(d) < 0x2C or struct.unpack_from("<I", d, 0)[0] != TAG:
            raise ValueError("%s: not a UE2 package (bad tag)" % path)
        (self.version, self.licensee,
         self.flags, self.name_count, self.name_offset,
         self.export_count, self.export_offset,
         self.import_count, self.import_offset) = struct.unpack_from("<HHIIIIIII", d, 4)
        self.names = None
        self.name_error = None

    def read_names(self):
        """Length-prefixed strings with four flag bytes each. Refuses rather than inventing names.

        The length is an **index**, not a single byte: below 0x40 the two readings agree, which is why a
        byte rule parsed every name in all 18 `System/*.u` packages (no name there is 63 characters long)
        and refused two of the 73 maps, whose tables hold a 63-character name whose length `0x40` is the
        index codec's "another byte follows" flag (`0x40 0x01` = 64) -- `docs/PACKAGE_READER.md`.
        """
        d, off, out = self.data, self.name_offset, []
        try:
            for _ in range(self.name_count):
                n, off = self.read_index(off)
                if n <= 0 or n > 0x7F:
                    raise ValueError("length %d at 0x%x is not a name length" % (n, off))
                raw = d[off:off + n]
                # the stored length counts the terminating NUL
                if raw.endswith(b"\0"):
                    raw = raw[:-1]
                if not raw:
                    raise ValueError("empty name at 0x%x" % off)
                if not all(32 <= c < 127 for c in raw):
                    raise ValueError("non-printable name at 0x%x" % off)
                off += n
                flags = struct.unpack_from("<I", d, off)[0]
                off += 4
                out.append((raw.decode("latin1"), flags))
        except (ValueError, struct.error) as exc:
            self.name_error = str(exc)
            self.names = out
            return out
        self.names = out
        return out



    # -- compact index and tables (format confirmed against SurrealEngine's PackageFormat.md) -----
    def read_index(self, off):
        """UE1/UE2 index: bit 7 is the sign, bit 6 means "more bytes", 6 bits then 7 per byte."""
        b = self.data[off]
        sign, cont, val = b & 0x80, b & 0x40, b & 0x3F
        off += 1
        shift = 6
        while cont and shift < 32:
            b = self.data[off]
            off += 1
            cont = b & 0x80
            val |= (b & 0x7F) << shift
            shift += 7
        return (-val if sign else val), off

    def read_imports(self):
        """Import entry: ClassPackage(index), ClassName(index), Package(uint32), ObjectName(index)."""
        out, off = [], self.import_offset
        for i in range(self.import_count):
            cls_pkg, off = self.read_index(off)
            cls, off = self.read_index(off)
            pkg = struct.unpack_from("<I", self.data, off)[0]
            off += 4
            name, off = self.read_index(off)
            out.append({"class_package": cls_pkg, "class": cls, "package": pkg, "name": name})
        self.imports = out
        return out

    def read_exports(self):
        """Export entry, in this order, with Outer and Flags as plain 32-bit ints:

            Class(index), Super(index), Outer(int32), ObjectName(index), Flags(int32),
            SerialSize(index), SerialOffset(index)

        That Outer/Flags are not index-encoded is what broke six earlier attempts: every field looked
        compact, so the parse stayed plausible while the values were nonsense. The check that settled it is
        semantic -- the class histogram -- not the byte count.

        **A zero serial size carries no serial offset.** A save package exports actors that hold no
        serialised data, and the writer ends such an entry after the size with a single `0x00`; assuming an
        offset anyway loses one byte per zero-size export, which is what made the checkpoint tables look
        unreadable (they desynced part-way and ran off the end of the file). With the rule, all nine `.sgs`
        files walk to exactly EOF: 1,776 exports, 316 of them zero-size, every class resolving to a
        `Class`/`State` import. The dump's other 407 packages are unaffected (`M01A_sounds.uax` is the only
        one whose entries read as zero-size, and its 20-entry table does not parse under either rule) --
        see docs/formats/sgs-checkpoint.md.
        """
        out, off = [], self.export_offset
        for i in range(self.export_count):
            cls, off = self.read_index(off)
            sup, off = self.read_index(off)
            outer = struct.unpack_from("<i", self.data, off)[0]
            off += 4
            name, off = self.read_index(off)
            flags = struct.unpack_from("<i", self.data, off)[0]
            off += 4
            size, off = self.read_index(off)
            if size == 0:
                offset = 0            # no offset field follows a zero size: see the docstring
            else:
                offset, off = self.read_index(off)
            out.append({"index": i, "class": cls, "super": sup, "outer": outer, "name": name,
                        "flags": flags, "size": size, "offset": offset})
        self.exports = out
        self.export_table_end = off
        return out

    def child(self, export, cls, name=None):
        """The first child of `export` whose class is `cls` (and whose own name is `name`), or `None`.

        A class's `ScriptText` is a `TextBuffer` child of the `Class` export, and the engine keeps other
        `TextBuffer` children in some objects, so the name is part of the match when the caller gives one.
        """
        idx = export["index"] + 1
        for kid in self.exports:
            if kid["outer"] != idx or self.class_name_of(kid) != cls:
                continue
            if name is not None and self.name(kid["name"]) != name:
                continue
            return kid
        return None

    def script_text(self, export, name="ScriptText"):
        """The class's shipped source text, or `None` when it carries no `ScriptText` child.

        The bytes are read by `text_buffer`, so the text starts where the export's own length field says it
        does; a payload that does not add up raises rather than answering a shortened text.
        """
        kid = self.child(export, "TextBuffer", name)
        if kid is None:
            return None
        raw = self.data[kid["offset"]:kid["offset"] + kid["size"]]
        return text_buffer(raw, "%s.%s" % (os.path.basename(self.path), self.name(export["name"])))

    def class_name_of(self, export):
        idx = export["class"]
        if idx < 0:
            i = -idx - 1
            return self.name(self.imports[i]["name"]) if 0 <= i < len(self.imports) else "?"
        if idx > 0:
            return self.name(self.exports[idx - 1]["name"]) if idx - 1 < len(self.exports) else "?"
        return "Class"

    def name(self, i):
        return self.names[i][0] if self.names and 0 <= i < len(self.names) else "?"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path", help="a package file, or a directory of them")
    ap.add_argument("-o", "--out")
    ap.add_argument("--grep", help="only print names containing this substring")
    ap.add_argument("--tables", action="store_true",
                    help="print the raw import/export table bytes (no interpretation)")
    args = ap.parse_args()

    paths = ([os.path.join(args.path, f) for f in sorted(os.listdir(args.path))
              if f.lower().endswith((".u", ".unr", ".uax", ".usx", ".utx", ".ukx"))]
             if os.path.isdir(args.path) else [args.path])

    rows = []
    for path in paths:
        try:
            pkg = Package(path)
        except ValueError as exc:
            print("%-26s %s" % (os.path.basename(path), exc))
            continue
        pkg.read_names()
        got = len(pkg.names or [])
        status = "ok" if got == pkg.name_count and not pkg.name_error else \
                 ("partial: %s" % pkg.name_error if pkg.name_error else "count mismatch")
        print("%-26s v%-4d names %5d/%-5d exports %5d imports %4d  %s"
              % (os.path.basename(path), pkg.version, got, pkg.name_count,
                 pkg.export_count, pkg.import_count, status))
        pkg.read_imports()
        pkg.read_exports()
        hist = {}
        for exp in pkg.exports:
            c = pkg.class_name_of(exp)
            hist[c] = hist.get(c, 0) + 1
        print("      classes=%d  top=%s  table_end=0x%x  in-file=%s"
              % (hist.get("Class", 0),
                 sorted(hist.items(), key=lambda kv: -kv[1])[:3],
                 pkg.export_table_end, pkg.export_table_end <= len(pkg.data)))
        if args.tables:
            # Raw evidence, no interpretation: the two table regions verbatim, so the next attempt at
            # decoding starts from bytes instead of another guess (docs/PACKAGE_READER.md).
            for label, start, size in (("imports", pkg.import_offset, 48),
                                       ("exports", pkg.export_offset, 48)):
                chunk = pkg.data[start:start + size]
                print("      %-8s @0x%06x %s" % (label, start, " ".join("%02x" % b for b in chunk)))
        if args.grep:
            hits = [n for n, _ in (pkg.names or []) if args.grep.lower() in n.lower()]
            for h in hits[:40]:
                print("      %s" % h)
        for i, (name, flags) in enumerate(pkg.names or []):
            rows.append({"package": os.path.splitext(os.path.basename(path))[0],
                         "index": i, "name": name, "flags": "0x%08x" % flags})

    if args.out:
        os.makedirs(args.out, exist_ok=True)
        path = os.path.join(args.out, "package_names.csv")
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["package", "index", "name", "flags"])
            w.writeheader()
            w.writerows(rows)
        print("wrote %s (%d names)" % (path, len(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
