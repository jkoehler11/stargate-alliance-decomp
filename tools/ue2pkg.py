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


def text_prologue(raw):
    """The four-byte word a `ScriptText` payload opens with, as an int.

    It is **zero in the fork's 130/4 packages and a per-package constant in stock 128/0 ones** -- UT2004's
    `GamePlay.u` opens all 210 of its `TextBuffer` exports with `7e 0e 00 00` (0x0e7e), its `Engine.u` with
    `5c 89 01 00` (0x1895c). The reader does not interpret it; it is reported so a caller can census it.
    """
    return struct.unpack_from("<I", raw, 0)[0] if len(raw) >= 4 else -1


def text_parts(raw):
    """(index offset, text offset, length) for a `TextBuffer` payload, or None.

    The payload is `<4-byte word><zero run><compact index length><text><NUL>`, and **the zero run is not the
    same length in every writer**: nine bytes in the fork (the word is zero, then five zeros) and in three
    stock v119-v121 packages, ten in 29 stock packages, eleven in the stock `Engine.u` (`docs/PACKAGE_SCRIPT_TEXT.md`).
    So the index is *found*, not assumed: a candidate offset counts only when the length it carries accounts
    for the whole export (`off + n == len(raw)`) and the last byte is the NUL. That test is strong enough that
    **exactly one** of offsets 9/10/11 passes on all 7,394 `TextBuffer` exports of the three trees measured
    (2,319 fork, 2,510 UT2004 3374, 2,565 UT2004 3339) -- no export is ambiguous and none is unread.
    """
    if len(raw) < 12:
        return None
    hits = []
    for start in (9, 10, 11):
        if raw[4:start] != b"\x00" * (start - 4):
            continue
        try:
            n, off = read_compact(raw, start)
        except (IndexError, struct.error):
            continue
        if n > 0 and off + n == len(raw) and raw[-1:] == b"\x00":
            hits.append((start, off, n))
    return hits[0] if len(hits) == 1 else (None if not hits else ("ambiguous", hits))


def text_layout(raw):
    """The index offset this payload needed (9, 10 or 11), or -1 when no offset accounts for it."""
    parts = text_parts(raw)
    if not parts or parts[0] == "ambiguous":
        return -1
    return parts[0]


def text_buffer(raw, where=""):
    """A `TextBuffer.ScriptText` payload's text, cut by the export's own length field.

    The payload is `<4-byte word><zero run><compact index length><text><NUL>`, and the parts account for the
    export's whole byte range on **2,319 of 2,319** `ScriptText` exports in the 18 `System/*.u` packages --
    so the start of a class's text is a field to read, not a token to guess at (`tools/header-run.py`
    measured it against the compiler's own line/character words; `docs/PACKAGE_SCRIPT_TEXT.md`). The token
    search this replaces -- the first `class ` or `//` in 4 KiB, walked back over the blank lines it swallowed
    -- began the text of 101 classes after their `/* ... */` banner block and of five more after a leading
    space or tab, so every count taken over the text was taken over a buffer with its head cut off.

    **A nine-zero prologue is the fork's alone.** A strict nine-zero test reads all 2,319 fork texts and
    refuses every stock one, whose word is a non-zero per-package constant and whose zero run is a byte or two
    longer. `text_parts()` finds the index by the whole-payload arithmetic instead, and the census over the
    three trees shows the rule is exact rather than permissive: 7,394 of 7,394 texts read, none at two offsets.

    A payload whose parts do not add up **raises** instead of guessing a start: every number a caller
    takes from the text depends on this offset.
    """
    if len(raw) < 12:
        raise ValueError("%s: a %d-byte ScriptText is too short for the length field"
                         % (where or "?", len(raw)))
    parts = text_parts(raw)
    if parts is None or parts[0] == "ambiguous":
        raise ValueError("%s: no single length field accounts for the %d-byte export (prologue %r, word 0x%x)"
                         % (where or "?", len(raw), raw[:12], text_prologue(raw)))
    _start, off, n = parts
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
        # A map's own name is `.unr`; the package an import names is bare (`StargateGame`). Normalise so a
        # histogram column reads the same on both sides.
        self.package_name = os.path.splitext(os.path.basename(path))[0]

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
        """Import entry: ClassPackage(index), ClassName(index), OuterIndex(int32), ObjectName(index).

        **The OuterIndex is signed**, and it is the only field of the entry a package resolver needs: a
        class import's outer is the **package** that declares it, so `ACTION_ChangeVehicleStatus` — a name
        two packages declare — reads as one or the other from the map's own table (U49). It was read as
        unsigned here until that question was asked, which turned every outer into `4294967xxx`; nothing
        dereferenced it, so no artifact moved. `package` keeps the raw word for a reader that wants it.
        """
        out, off = [], self.import_offset
        for i in range(self.import_count):
            cls_pkg, off = self.read_index(off)
            cls, off = self.read_index(off)
            raw = struct.unpack_from("<I", self.data, off)[0]
            outer = struct.unpack_from("<i", self.data, off)[0]
            off += 4
            name, off = self.read_index(off)
            out.append({"class_package": cls_pkg, "class": cls, "package": raw, "outer": outer, "name": name})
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

    # -- what an index is *held by*: the object's Outer chain, walked to a top-level object ----------------
    def ref_outer(self, idx):
        """The OuterIndex of one reference (export `idx > 0`, import `idx < 0`), or `None` if it is not one.

        An index of 0 is the class `Class` and has no entry of its own; anything past its table is a broken
        reference and answers `None` rather than a guess.
        """
        if idx < 0:
            i = -idx - 1
            return self.imports[i]["outer"] if 0 <= i < len(self.imports) else None
        if idx > 0:
            e = idx - 1
            return self.exports[e]["outer"] if 0 <= e < len(self.exports) else None
        return None

    def ref_name(self, idx):
        if idx < 0:
            i = -idx - 1
            return self.name(self.imports[i]["name"]) if 0 <= i < len(self.imports) else None
        if idx > 0:
            e = idx - 1
            return self.name(self.exports[e]["name"]) if 0 <= e < len(self.exports) else None
        return "Class"

    def owner_of(self, idx, depth=0):
        """The name of the top-level object a reference sits inside — for a class, the **package**.

        A class reference is an import (`ClassPackage=Core`, `ClassName=Class`) whose outer is the package
        import; a class a package declares itself is an export whose outer is 0. So the walk is: step out
        until the entry's outer is 0, and the entry's own name is the owner. `None` means no answer, and a
        caller must record that as a refusal instead of filing the row under the map's own name (U49).
        """
        seen = set()
        while idx not in (0, None) and idx not in seen and depth < 32:
            seen.add(idx)
            depth += 1
            outer = self.ref_outer(idx)
            if outer is None:
                return None
            if outer == 0:
                return self.ref_name(idx)
            idx = outer
        return None

    def class_owner_of(self, export):
        """The package that declares the export's class, or `None`.

        A class index of 0 means the export *is* a `Class`, and a class whose chain leaves the table has no
        readable owner; both are refused, and `map-actors.py` counts the refusals as rows rather than
        inventing a package for them.
        """
        return self.owner_of(export["class"]) if export["class"] != 0 else None


def canonical_packages(maps_dir):
    """`{casefolded name: name-as-the-file-is}`, for the packages that sit beside a maps directory.

    **A map's import table and the file system do not have to agree on case.** `GamePlay.u` is imported as
    `Gameplay` in every map (2,077 census rows), and UE2 matches an object name case-insensitively, so both
    spellings address the same package. A census column carries the *file's* spelling -- the one
    `inventory/classes.csv` and `class_reach.csv` use -- so a join on it is exact, and the difference is
    counted by each reader rather than silently joined away.
    """
    out = {}
    system = os.path.join(os.path.dirname(os.path.abspath(maps_dir.rstrip(os.sep))), "System")
    for d in (system, maps_dir):
        if not os.path.isdir(d):
            continue
        for f in sorted(os.listdir(d)):
            stem, ext = os.path.splitext(f)
            if ext.lower() in (".u", ".unr", ".uax", ".usx", ".utx", ".ukx"):
                out.setdefault(stem.casefold(), stem)
    return out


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
