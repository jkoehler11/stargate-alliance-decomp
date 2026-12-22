#!/usr/bin/env python3
"""Regenerate a whole package from the emitter's bodies: PLAN 6.1's compile stage, joined to the writer.

`tools/uscript-emit.py` compiles every body it walks and proves the bytes equal the shipped ones;
`tools/pkg-write.py` re-lays a container; `tools/l1-change.py` splices **one** body. The join that was missing is
in this file: every `Function` payload in a package is written from the emitter's own output, the header dword at
`name_end + 12` (the script's in-memory size, `docs/L1_READINESS.md`) is recomputed from the new body, and the file
is laid out again with every payload's new length -- the three tables move, the size words move, and the 673 native
relays the emitter does not walk are written from their `Children` chain (one `NativeParm` per parameter, 0x29).
The 112 **operator declarations** are written too: their front's sixth value names the operator **symbol**
(`==`) rather than the export's composed name (`EqualEqual_IntInt`), so `place_payload()` places them and the
same relay rule writes the 110 native ones, while the two scripted `==` bodies (`Engine.MaplistRecord`) are the
emitter's own -- every one of the 12,472 `Function` payloads in the 18 packages is generated, none carried.

The no-op case is what makes the rest checkable: on shipped source the emitter's body *is* the shipped body, so a
package regenerated this way must equal the shipped file byte for byte. Run it on a tree with one class edited and
the same command writes a package whose only differences are that class's -- which is what a compile loop is.

The class-text position pair (a `Function` payload's `w1`/`w2`, UNKNOWNS U46) is a declaration's position inside
the class's `ScriptText`, so it moves when the text does. `--refresh-pairs` re-derives it; `--shift CLASS=TEXT`
prepends text to a class (the cheap stand-in for an edit) and reports, per function, whether the pair moved by
exactly the inserted length -- the measurement that says the rule is a position and not a distance.

`--defaults-dir STREAMS` writes each class's **defaults property stream** -- the binary block at the end of its
`Class` export -- from the streams `tools/uscript-defaults.py` compiled out of the source tree's
`defaultproperties`. The writer splices the stream over the block it locates in the shipped payload, and the
manifest's `length`/`shipped_length` pair is checked against that block before the splice: a stream that does not
describe this payload is refused, not written. On the shipped tree every stream the compiler proved is the shipped
bytes, so the package stays byte-identical; an edited default is the one case where it moves.

`--text-dir TREE` writes each class's `ScriptText` payload from the extracted source tree as well, which is the
last thing a package needs: a compile loop that edits a class changes its *text*, its *body* and its *pairs*, and
the payload is `<9 zero bytes><compact index length><text><NUL>` (`ue2pkg.text_parts`), so a text of a new length
is a payload of a new length. The tree is the payload text as **UTF-8 of every byte** (`pkg-script-text.py
--tree` writes it that way and `uscript-emit.py` reads that convention), so decoding it and encoding latin-1 is
the inverse -- exact on 2,319 of 2,319 classes, and the writer counts any class whose text it changes.

`--drop PACKAGE/CLASS.FUNCTION` is one half of a compile loop's declaration edit: one that removes a declaration
rather than changing a body. The class text loses the declaration block (derived from the shipped text, or taken from
`--text-dir` when the tree is given, and the two must agree), the text payload is written from the shorter text,
and the `Function` export and its payload go away -- so the export table, its count in the header, the class text
and every pair after the cut move together. The member chain that named the record is rewritten to name its
successor: the front is a payload too, and a class left linking to a removed export is not a package a loader can
follow. The cut **cascades**: a `Function`'s parameters and its return value are exports of their own whose `outer`
is the function (9,335 of the 12,472 `Function` exports own one, `inventory/function_children.csv`), so they are
removed with it in one pass -- `SGPageBase.InitComponent` is export 5 and its two parameters are 762 and 765. A drop
whose records are **not** the table's tail renumbers every record after them: the export table's
`class`/`super`/`outer` fields and every payload front that names an export move with the cut
(`renumber_after_removal`, which shifts a set in one pass), so a declaration can be removed from anywhere in a
table -- and the read-back compares the two tables at name level (`verify_identity`), with the removed records
deleted.

`--add PACKAGE/CLASS.FUNCTION[=DECL]` is the other half, and the harder one, because nothing here can be copied:
the class text gains the declaration in front of an anchor, the `ScriptText` payload is written from the longer
text, a `Function` export record is appended, and its payload is **built** -- the front's `Super` from the
same-named ancestor in this package, its `Next` from the declaration's position in the text (the chain runs in
descending text position), its `Children` head and one child export per parameter, return value and `local`
built from the declaration (so a declaration that takes arguments adds its own records back), the name index
the table carries (or one **appended** to it when the table does not carry the name: a name entry is a position
like every other index, so the last one is free),
the `FunctionFlags` word from the declaration's modifiers, and the class's `Children` head moved only when the new
declaration is the highest in the text. The body is the emitter's too: the emitter walks a package's `Function`
exports, so a declaration the package does not export yet has none in its output -- and the declaration's parameter
and local records are exports whose compact indices a body names, so the body cannot be compiled before the record
exists. `--compile-tree TREE` (default `--text-dir`) is the two-pass loop that closes it: `--add` first writes the
record carrying the bare trailer, the emitter is run over that one package against the tree, and the bytes it
compiles (the `ours` of the row that differs from the placeholder, or of the identical row when the declaration's
body is the stub) are written in the real pass. `--body HEX` still supplies a body explicitly when the text is not
the compiler's input.

`--roundtrip-new PACKAGE/CLASS.FUNCTION=DECL` is the round trip for a declaration the corpus does not carry: add it
(with `--compile-tree` so the emitter compiles its body, or with `--body`, and with a name the table gains), drop it
again, and the file must come back byte for byte -- which is only true if the drop takes the name entry back too.

`--roundtrip PACKAGE/CLASS.FUNCTION` runs the two edits against each other in both orders and compares whole files:
drop then add must give back the shipped package byte for byte, and add then drop must give back the dropped one.
That is the test of the record's every field (`inventory/package_add.csv`).

    python3 tools/uscript-package.py --package "$SG1_DUMP/System/StargateMenus.u" --emit-dir "$WORK/emit" \
        -o "$WORK/drop/StargateMenus.u" --drop SinglePlayerNewGame.DoNo

    python3 tools/uscript-package.py --package "$SG1_DUMP/System/StargateMenus.u" --emit-dir "$WORK/emit" -o /tmp/M.u
    python3 tools/uscript-package.py --dump "$SG1_DUMP/System" --emit-dir "$WORK/emit" --write "$WORK/rebuilt" \\
        --text-dir "$WORK/scripts-dedup" --csv /tmp/package_emit.csv
    python3 tools/uscript-package.py --dump "$SG1_DUMP/System" --write "$WORK/rebuilt" \\
        --text-dir "$WORK/scripts-dedup" --defaults-dir "$WORK/defaults-streams"
    python3 tools/uscript-package.py --dump "$SG1_DUMP/System" --write /tmp/paired --refresh-pairs \\
        --shift MainMenu="// padding\\n"

Nothing here boots anything and nothing writes into the dump: `-o`/`--write` are the only outputs besides `--csv`.
"""

import argparse
import collections
import csv
import hashlib
import importlib.util
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = os.environ.get("SG1_ROOT") or (os.getcwd() if os.path.exists(os.path.join(os.getcwd(), "tools", "ue2pkg.py"))
                                      else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from ue2pkg import Package                                        # noqa: E402
import ue2pkg                                                     # noqa: E402

MARKERS = ("<!-- generated:package-emit -->", "<!-- /generated -->")
COLUMNS = ["package", "functions", "emitted", "relays", "operator_bodies", "carried", "missing", "pairs_exact", "pairs_differ",
           "pairs_absent", "state_pairs_exact", "state_pairs_differ", "state_pairs_absent", "resized", "texts",
           "texts_changed", "texts_resized", "bytes_shipped", "bytes_rebuilt",
           "identical", "sha256", "note", "dropped"]


def _module(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "tools", filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


pw = _module("pkgwrite", "pkg-write.py")
ffr = _module("function_flags_rule", "function-flags-rule.py")
sd = _module("uscript_dis", "uscript-dis.py")
hr = _module("header_run", "header-run.py")
ps = _module("prop_stream", "prop-stream.py")
cc = _module("class_chain", "class-chain.py")
sp = _module("uscript_pad", "uscript-pad.py")
uv = _module("uscript_vars", "uscript-vars.py")
ue = _module("uscript_enums", "uscript-enums.py")
uc = _module("uscript_consts", "uscript-consts.py")
ust = _module("uscript_structs", "uscript-structs.py")
urep = _module("uscript_replication", "uscript-replication.py")
ulx = _module("uscript_lex", "uscript-lex.py")

TRAILER = getattr(sd, "TRAILER", b"\x0b\x47")


def emit_bodies(emit_dir):
    """{(package, class, state, function): body} from an emitter run's two artifacts, plus its conflicts.

    A body the emitter reproduced sits in `uscript_emit.csv`; one that differs from the shipped bytes -- an edited
    source -- is filed in `res/residue.csv` instead (a filing convention, not a refusal), so both are read. A key
    with two different bodies is a conflict and is refused rather than resolved: the same (class, state, function)
    can name a state function and a class function, and picking one silently rewrites the other.
    """
    bodies, conflicts, counts = {}, set(), collections.Counter()
    for parts in (("uscript_emit.csv",), ("res", "residue.csv")):
        path = os.path.join(emit_dir, *parts)
        if not os.path.exists(path):
            counts["no-file:" + os.path.join(*parts)] += 1
            continue
        with open(path, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                ours = (row.get("ours") or "").strip()
                if not row.get("function") or not ours:
                    continue
                key = (row["package"].strip().lower(), row["class"].strip().lower(),
                       (row.get("state") or "").strip().lower(), row["function"].strip().lower())
                try:
                    blob = bytes.fromhex(ours)
                except ValueError:
                    counts["bad-hex"] += 1
                    continue
                if key in bodies and bodies[key] != blob:
                    conflicts.add(key)
                bodies.setdefault(key, blob)
                counts["rows"] += 1
    return bodies, conflicts, counts


_RESIDUE_REASONS = {}


def emit_residue_reasons(emit_dir):
    """`{(package, class, state, function): reason}` for the bodies the emitter refused.

    `emit_bodies` reads the same `res/residue.csv` for the bodies its rows *carry*; a refused body has no
    `ours`, and its `reason`/`why` columns are the emitter's own statement of why it has none. The writer's
    refusal names the symptom (`no emitted body for UdpGamespyUplink.ParseQuery (class)`) and the reason lived
    only in that CSV, so a stage 6 failure over a base change read as a missing body (measured 2026-12-21).
    """
    out = {}
    path = os.path.join(emit_dir, "res", "residue.csv")
    if not os.path.exists(path):
        return out
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            if not (row.get("function") or "").strip() or (row.get("ours") or "").strip():
                continue
            key = (row["package"].strip().lower(), row["class"].strip().lower(),
                   (row.get("state") or "").strip().lower(), row["function"].strip().lower())
            why = (row.get("reason") or "").strip()
            extra = (row.get("why") or "").strip()
            if extra:
                why = "%s -- %s" % (why, extra) if why else extra
            if why:
                out.setdefault(key, why)
    return out


def emit_state_codes(emit_dir):
    """`{(package, class, state): (script bytes, wide size, label-table offset or None)}` from `state_code_emit.csv`.

    The emitter's State-code artifact carries one row per State export with the script bytes it compiled from the
    class text (marker included), the header's widened size dword, and the record's `LabelTableOffset` (0xffff
    when the state has no labels). A package the emitter was not run over has no rows here and its states are
    carried from the shipped payloads.
    """
    path = os.path.join(emit_dir, "state_code_emit.csv")
    out = {}
    if not os.path.exists(path):
        return out
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            if not (row.get("class") or "").strip() or not (row.get("ours") or "").strip():
                continue
            if row.get("verdict") not in ("identical", "differ"):
                continue
            try:
                blob = bytes.fromhex(row["ours"].strip())
                size = int(row["size_ours"])
            except ValueError:
                continue
            lbl = (row.get("label_offset_ours") or "").strip()
            pkg_key = row["package"].strip().lower()
            if pkg_key.endswith(".u"):
                pkg_key = pkg_key[:-2]
            out[(pkg_key, row["class"].strip().lower(),
                 row["state"].strip().lower())] = (blob, size, (None if lbl in ("", "65535") else int(lbl)))
    return out


def emit_class_scripts(emit_dir):
    """`{(package, class): (stream bytes, wide size, starts)}` from the emitter's `class_script_emit.csv`.

    A class's own `Script` is the concatenation of one compiled expression per `if` entry of its
    `replication { }` block plus the `0x47` marker (`docs/UNKNOWNS.md` U67); `starts` are the expanded offsets
    the Net functions' `RepOffset` and the `0x20` property records carry. A row whose verdict is neither
    `identical` nor `differ` (an unlocated class Script, a refused condition) contributes nothing here.
    """
    path = os.path.join(emit_dir, "class_script_emit.csv")
    out = {}
    if not os.path.exists(path):
        return out
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            if row.get("package") == "(census)" or (row.get("verdict") or "") not in ("identical", "differ"):
                continue
            if not (row.get("ours") or "").strip():
                continue
            try:
                blob = bytes.fromhex(row["ours"].strip())
                size = int(row["size_ours"])
                starts = [int(v) for v in (row.get("starts") or "").split("+") if v != ""]
            except ValueError:
                continue
            key_pkg = row["package"].strip().lower()
            if key_pkg.endswith(".u"):
                key_pkg = key_pkg[:-2]
            out[(key_pkg, row["class"].strip().lower())] = (blob, size, starts)
    return out


PLACEHOLDER = bytes([0x04, 0x0B, 0x47])     # the bare trailer: the body a new Function record carries until compiled


def emitted_new_bodies(tree, placeholder, pname, added):
    """Compile the bodies of the declarations `--add` created: `(bodies, reasons, problem)`.

    `placeholder` is the package `--add` wrote with each new record carrying `PLACEHOLDER`; `added` is that
    package's `added_records`. The emitter is run over that one package (in a temp directory -- the dump is never
    touched) against `tree`, and what it compiled for a new declaration is the `ours` of the row that differs from
    the placeholder (or of the identical row when the declaration's body is the bare stub). A refusal comes back
    keyed as `(class, state, function)` with the emitter's own reason.
    """
    with tempfile.TemporaryDirectory() as tmp:
        dump = os.path.join(tmp, "System")
        os.makedirs(dump)
        with open(os.path.join(dump, pname), "wb") as fh:
            fh.write(placeholder)
        out = os.path.join(tmp, "emit")
        cmd = [sys.executable, os.path.join(ROOT, "tools", "uscript-emit.py"), "--tree", tree, "--dump", dump,
               "--only", pname, "-o", out, "--residue-out", os.path.join(out, "res")]
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if proc.returncode != 0:
            tail = " / ".join(proc.stdout.strip().splitlines()[-2:])
            return {}, {}, "the emitter exited %d (%s)" % (proc.returncode, tail)
        bodies, _conflicts, counts = emit_bodies(out)
        if counts.get("bad-hex"):
            return {}, {}, "the emitter wrote a body that is not hex"
        reasons = {}
        rpath = os.path.join(out, "res", "residue.csv")
        if os.path.exists(rpath):
            with open(rpath, newline="", encoding="utf-8") as fh:
                for row in csv.DictReader(fh):
                    if row.get("function") and not (row.get("ours") or "").strip():
                        reasons[(row["class"].lower(), (row.get("state") or "").lower(),
                                 row["function"].lower())] = row.get("reason", "")
        return bodies, reasons, ""


def wide_size(body, table=None):
    """The loader-facing size of a script: its length plus each compact index widened to four bytes.

    `tools/l1-change.py` carries the same rule; it is re-derived here because this tool writes the dword for every
    payload it touches and must refuse a payload whose shipped dword does not follow it.
    """
    spans = sd.operand_spans(body, table if table is not None else sd.Table())
    return len(body) + sum(4 - (b - a) for a, b, kind in spans if kind == "index")


def pair_at(payload, name_end):
    return struct.unpack_from("<I", payload, name_end + 4)[0], struct.unpack_from("<I", payload, name_end + 8)[0]


def set_pair(payload, name_end, line, offset):
    out = bytearray(payload)
    struct.pack_into("<I", out, name_end + 4, line)
    struct.pack_into("<I", out, name_end + 8, offset)
    return bytes(out)


EPILOGUE = b"\x04\x0b\x47"

# The flags word a **new** name entry gets. A name entry is `length, text, flags dword`, and the shipped packages
# write one of three words: 0x70010 on 35,612 of 37,094 names, the same word with bit 26 set on 1,229, and that with
# bit 10 set too on 253 -- the last two on names this build does not own (`None`, `Class`, `Vector`, the type and
# package names the engine seeds, `inventory/name_flags.csv`). Every word shares the low bits, so a name appended for
# a declaration takes the modal one; `--name-flags` is the input when a caller needs another.
NAME_FLAGS = 0x70010
# A `Const` export record's `Flags` field: 0x70000 on all 368 of them, while every `Enum`/`Struct`/
# `Function`/`State` record carries 0x70004 (`export_flags` reads the Function word).
CONST_EXPORT_FLAGS = 0x70000


FRONT_LEN = {"Class": 5, "Function": 6, "State": 6, "Struct": 6}

# The safety guard a default subobject's payload is scored under (`renumber_after_removal`,
# `verify_ref_identity`, `tools/uscript-subobj-refs.py`). The subobject locator (`subobject_block` below) prefilters
# its candidate starts on a compact index that names a declared property, which costs 0.09 s on the largest payload
# in the corpus (`UPreview.iMapListBk`, 349,734 bytes, 15 candidate starts) instead of the minutes a block parse at
# every offset took. The 8,192-byte bound that used to sit here is retired: the 30 exports it withheld were walked
# on 2026-12-15 (29 admit no candidate at all, one a two-tag parse the locator does not vouch for) and the census
# reads 0 over the bound.
SUBOBJECT_BLOCK_LIMIT = 1 << 20


def front_len(pkg, record):
    """How many compact values the export's front carries, by the record's own kind -- None when it has none."""
    kind_of = getattr(pkg, "class_name_of", None)
    kind = kind_of(record) if kind_of else None
    return FRONT_LEN.get(kind)


def front_at(payload, name_index, nfront=None, limit=8):
    """`(values, end)`: the compact values through the export's own name, and where they stop.

    A `Function` front is six values and a `Class` front five -- `[Super][0][ScriptText][Children][Name]` -- so
    the length is the record's kind (`FRONT_LEN`), not the first value that happens to equal the name index: a
    middle removal rewrites the values, and a `Super` that lands on the export's own name index then stopped the
    read one value in (`GUIListBox` super 376 against name index 376 after a cascade renumber), leaving the rest
    of its front stale. Measured over the shipped 15,522 named fronts: 8 carry an earlier value equal to the name
    index, the shape a stop-on-first-match read misreads. `nfront` is the kind's length; the loop is the fallback
    for a caller without a kind.
    """
    if nfront:
        vals, off = [], 0
        try:
            for _ in range(nfront):
                v, off = sd.read_index(payload, off)
                vals.append(v)
        except IndexError:
            raise ValueError("the payload is shorter than a %d-value front" % nfront)
        if vals[-1] != name_index:
            raise ValueError("the payload's %d-value front does not end on the export's name" % nfront)
        return vals, off
    vals, off = [], 0
    try:
        for _ in range(limit):
            v, off = sd.read_index(payload, off)
            vals.append(v)
            if v == name_index:
                return vals, off
    except IndexError:
        pass
    raise ValueError("the payload's front does not end on the export's name")


def set_front(payload, name_index, changes, nfront=None):
    """The payload with front values replaced: the values before the name are re-encoded, the rest is carried.

    A compact value's width is not fixed, so replacing one re-encodes every value in front of the name; the run,
    the script and the trailer follow the name and are untouched, which is what keeps this a front edit rather
    than a payload rewrite.
    """
    vals, end = front_at(payload, name_index, nfront)
    for i, v in changes.items():
        vals[i] = v
    return b"".join(pw.write_index(v) for v in vals) + payload[end:]


def set_front_raw(payload, changes, nfront):
    """`payload` with its first `nfront` compact front values replaced, with no name check.

    An operator `Function`'s sixth front value is its **symbol**'s name index rather than the record's own
    (`member_next` reads such a front raw for the same reason), so a chain link written into its slot 2 has to
    re-encode the values without requiring the last one to equal the export's name.
    """
    vals, off = [], 0
    for _ in range(nfront):
        v, off = sd.read_index(payload, off)
        vals.append(v)
    for i, v in changes.items():
        vals[i] = v
    return b"".join(pw.write_index(v) for v in vals) + payload[off:]


PROPERTY_WORDS = {}
PROPERTY_KINDS = {"ArrayProperty", "BoolProperty", "ByteProperty", "ClassProperty", "DelegateProperty",
                  "FloatProperty", "IntProperty", "NameProperty", "ObjectProperty", "StrProperty",
                  "StructProperty"}
PRIM_KIND = {"byte": "ByteProperty", "int": "IntProperty", "bool": "BoolProperty", "float": "FloatProperty",
             "string": "StrProperty", "name": "NameProperty"}
PROP_FRONT = 3          # `[0][0][Next]`: a property payload's front carries no name (tools/property-record.py)
PARM_BITS = 0x80 | 0x100 | 0x10 | 0x20 | 0x400 | 0x1 | 0x800


def prop_front(payload, values=PROP_FRONT):
    """`(values, end)` for a property payload's front: three compact values and no name.

    `front_at` stops at the export's own name index, which a property payload does not carry -- the name is in the
    export record and the record's class says how the payload is read. So `renumber_after_removal` could not move a
    property's `Next` link (it counted them in `fronts_unread` and left them), and an added declaration's children
    could not be chained. The count is measured: **22,086 of 22,086** parameter and local records in the corpus read
    as `[0][0][Next]` + `ArrayDim` + `PropertyFlags` + a compact Category name index (`0` on every function-owned
    record) + the kind's type reference(s) (`inventory/property_record.csv`; `property_tail`).
    """
    vals, off = [], 0
    for _ in range(values):
        v, off = sd.read_index(payload, off)
        vals.append(v)
    return vals, off


def property_tail(payload, end):
    """`(category, flags, refs)` for a property payload's tail, `refs` as `(offset, value)`; `None` if not that shape.

    Measured over all **11,496 class-level property records** in the 18 packages (the 11,462 of the property
    kinds plus 34 `PointerProperty` records, one per `var ... pointer` declaration) -- the function-owned ones
    `inventory/property_record.csv` covers are the same shape with a zero category. After the front, `ArrayDim` and
    `PropertyFlags` come a compact **Category** name index (the name a `var(X)` declaration spells, 0 when it spells
    none), then -- only when `PropertyFlags & 0x20` (the Net flag) -- a two-byte field, then the **type reference(s)**
    the kind predicts: `ArrayProperty`'s `Inner`, `StructProperty`'s struct, `ByteProperty`'s enum, `ObjectProperty`'s
    class, `ClassProperty`'s metaclass then class, `DelegateProperty`'s function, and none for the primitive kinds
    (0/1/2, exact on every record).

    The old reader took `pay[end + 8]` for a `0x00` separator and refused any tail that was not zero there, so every
    class-level property whose `var(X)` names a category (163 of StargateMenus's 252) was counted unread and its
    type reference left stale by a middle removal (`docs/UNKNOWNS.md` U53).
    """
    if end + 8 > len(payload):
        return None
    flags = struct.unpack_from("<I", payload, end + 4)[0]
    cursor = end + 8
    try:
        cat, cursor = sd.read_index(payload, cursor)
    except IndexError:
        return None
    if flags & 0x20:                                  # CPF_Net: a two-byte field sits between the category and the refs
        if cursor + 2 > len(payload):
            return None
        cursor += 2
    refs = []
    while cursor < len(payload):
        start = cursor
        try:
            v, cursor = sd.read_index(payload, cursor)
        except IndexError:
            return None
        refs.append((start, v))
    return cat, flags, refs


def property_payload(next_export, flags, ref=0, dim=1, meta=0, kind=None):
    """The payload a parameter, return-value or local record carries.

    `ArrayDim` is the `[n]` the declaration spells on that name (1 when it spells none; `--add` carries a fixed
    array's count here), `PropertyFlags` is the declaration's Parm bits OR the type's own word (measured per
    `(kind, type)`, `inventory/property_record.csv`), and the trailing compact reference is the *type*: the class
    an `ObjectProperty` holds, the struct a `StructProperty` names, the enum a `ByteProperty` carries, the `Inner`
    property of an `ArrayProperty`. A reference of 0 writes no bytes -- the primitive kinds carry an empty front
    plus the `0x00` Category byte and nothing else (a parameter's Category is 0; a class-level `var(X)` property
    carries its name there).

    A `ClassProperty` carries **two** references and `meta` is the first: the metaclass, which is the `Class`
    import on all 423 function-owned ClassProperty records in the corpus, and then the class the declaration
    names. Writing one reference made a parameter record one byte short and the round trip of
    `BotEnemy.Ranged.NotifyTakeHit` differ at `DamageType` alone.
    """
    out = b"".join(pw.write_index(v) for v in (0, 0, next_export))
    out += struct.pack("<i", dim) + struct.pack("<I", flags & 0xFFFFFFFF) + b"\x00"
    if meta:
        out += pw.write_index(meta)
    # A `ByteProperty` writes its type reference even when it is 0 (no enum): 308 parameter, return and local
    # records in the corpus carry that trailing `0x00` and a payload without it is one byte short
    # (`inventory/signature_records.csv`).
    if ref or kind == "ByteProperty":
        out += pw.write_index(ref)
    return out


def active_arms(text):
    """The declaration as the compiler read it: an `#ifdefPS2`/`#ifdefPC` arm is text, not code, in this build.

    `Weapon.RenderOverlays` opens with a `local vector NewScale3D;` inside `#ifdefPS2`, and that local is not a
    record -- the arm was not compiled. The build compiled the XBox arms, so `#ifdefXBox`, `#ifndefPS2` and
    `#ifndefPC` are read and `#ifdefPS2`, `#ifdefPC` and `#ifndefXBox` are not. The inactive text is **blanked**
    rather than deleted: every character keeps its position, so the pair a payload carries still names the right
    one. `#else` is not modelled and a directive whose name this rule does not know is read as active.
    """
    out, stack = [], []

    def blank(line):
        return "".join(c if c in "\r\n" else " " for c in line)

    for line in text.splitlines(True):
        head = line.lstrip()
        if head.startswith("#if"):
            word = head.split()[0].lstrip("#").lower()
            if word.startswith("ifndef"):
                negated, target = True, word[6:]
            elif word.startswith("ifdef"):
                negated, target = False, word[5:]
            else:
                negated, target = False, word
            if target == "xbox":
                active = not negated
            elif target in ("ps2", "pc"):
                active = negated
            else:
                active = True
            stack.append(active)
            out.append(blank(line))
            continue
        if head.startswith("#endif"):
            if stack:
                stack.pop()
            out.append(blank(line))
            continue
        out.append(blank(line) if (stack and not all(stack)) else line)
    return "".join(out)


def resolve_dim(value, text, extra=()):
    """An `ArrayDim` from what a declaration spells: the number itself, or a `const` in scope.

    `float filter[MaxFilterEntries]` is a dimension of 4 in the shipped record, so the bracket is an *expression*:
    the class's own `const MaxFilterEntries = 4;` is the value. The scope is the class and its **ancestors**
    (`extra`, nearest first): `StaffWeaponProjectile.NormalSpawnSound` is `[MAX_SPAWN_SOUNDS]` and that const is
    `Engine.Projectile`'s (`= 3`), so a read of the class text alone left one of 11,416 rows `unresolved`. A
    bracket that is neither a number nor a const the class or an ancestor declares is `None`, which the writer
    refuses rather than writes as 1.
    """
    if value is None or isinstance(value, int):
        return value
    if str(value).strip() == "":
        return 1                      # a `var byte Name[];` dynamic array: the record's ArrayDim is 1
    if str(value).isdigit():
        return int(value)
    pat = r"(?i)\bconst\s+%s\s*=\s*(-?\d+)\s*;" % re.escape(str(value).strip())
    for t in (text or "",) + tuple(extra or ()):
        m = re.search(pat, t or "")
        if m:
            return int(m.group(1))
    return None


_ANCESTOR_TEXTS = {}


def ancestor_texts(pkg, cls_export, directory):
    """The texts of `cls_export`'s ancestor classes, nearest first, across package boundaries.

    A declaration's `[n]` resolves through the scope the compiler saw, and that scope includes the ancestor
    classes -- across a package boundary when an ancestor's `super` is an import (`Engine.Projectile`'s
    `const MAX_SPAWN_SOUNDS = 3;` is the value `StargateContent.StaffWeaponProjectile.NormalSpawnSound`'s
    ArrayDim takes). The walk is `function-flags-rule.py`'s `_parent` / `_load` (an export in this file or an
    import's class in the package beside it, read beside this one), cached per class so the 18-package census
    pays each chain once. A directory with no other package answers the in-package ancestors only.
    """
    key = (getattr(pkg, "path", id(pkg)), cls_export.get("index"))
    if key in _ANCESTOR_TEXTS:
        return _ANCESTOR_TEXTS[key]
    out, seen = [], set()
    cur, curpkg = cls_export, pkg
    while True:
        k = (getattr(curpkg, "path", id(curpkg)), cur.get("index"))
        if k in seen:
            break
        seen.add(k)
        parent_pkg, parent = ffr._parent(curpkg, cur, directory or "")
        if parent is None:
            break
        try:
            txt = parent_pkg.script_text(parent) or ""
        except (ValueError, KeyError, IndexError):
            txt = ""
        if txt:
            out.append(txt)
        cur, curpkg = parent, parent_pkg
    _ANCESTOR_TEXTS[key] = out
    return out


def signature_of(decl):
    """`(return type, [(mods, type, name)], [(type, name, dim)])` for one declaration block.

    The declaration a `--drop` cuts is the compiler's own unit, so it carries the whole signature: the return type
    between the keyword and the name, the parameter list with each modifier (`out`, `optional`, `coerce`, `const`)
    and type, and the `local` statements the body opens with. Locals are records too -- the writer builds them from
    this same list (`inventory/local_records.csv`, `tools/uscript-locals.py`: the chain is parameters, then
    `ReturnValue`, then locals in declaration order, and a local's word is its type's) -- so the `[n]` a declared
    name can carry is returned with it: `ArrayDim` is that count, 1 when the name carries none.
    """
    decl = active_arms(decl)
    head = re.search(r"(?is)\b(?:function|event)\b\s*(?:(?:[\w.]+)\s+)?(?:[\w.]+)\s*\(", decl)
    if head is None:
        raise ValueError("the declaration does not open on function/event")
    prefix = decl[:head.end() - 1].split()
    # `function bool Foo(` -> words after the keyword are `bool`, `Foo`; `function Foo(` -> `Foo`
    words = [w for w in prefix if w.lower() not in ("function", "event")]
    mods = [w.lower() for w in words if w.lower() in ("static", "final", "native", "exec", "latent", "iterator",
                                                     "singular", "simulated", "noexport", "private", "protected",
                                                     "public", "const", "coerce", "abstract")]
    rest = [w for w in words if w.lower() not in mods]
    ret = rest[0] if len(rest) > 1 else ""
    depth, i, start = 0, head.end() - 1, head.end()
    body = []
    for i in range(head.end() - 1, len(decl)):
        c = decl[i]
        if c == "(":
            depth += 1
            if depth == 1:
                start = i + 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                body = [decl[start:i]]
                break
    params = []
    if body and body[0].strip():
        for seg in _split_top(body[0]):
            words = seg.replace("\t", " ").split()
            pmods = []
            while words and words[0].lower() in ("out", "optional", "coerce", "const"):
                pmods.append(words.pop(0).lower())
            eq = " ".join(words)
            if "=" in eq:
                eq = eq.split("=", 1)[0].strip()
                words = eq.split()
            if len(words) < 2:
                raise ValueError("the parameter %r does not read as a type and a name" % seg.strip())
            pname, pdim = words[-1], 1
            bracket = re.search(r"\[([^\]]*)\]\s*$", pname)
            if bracket:
                pdim, pname = bracket.group(1).strip(), pname[:bracket.start()]
            params.append((pmods, "".join(words[:-1]), pname, pdim))
    locals_ = []
    for m in re.finditer(r"(?im)^[ \t]*local\s+((?:(?:const|static|transient|config)\s+)*)([\w.<>]+)\s+([^;]+);",
                         decl):
        for item in m.group(3).split(","):
            item = item.strip()
            dim = 1
            bracket = re.search(r"\[([^\]]*)\]\s*$", item)
            if bracket:
                dim = bracket.group(1).strip()
                item = item[:bracket.start()].strip()
            if not re.match(r"^[A-Za-z_]\w*$", item):
                raise ValueError("the local %r does not read as a name" % item)
            locals_.append((m.group(2), item, dim))
    return ret, params, locals_


SIG_PARM_BITS = {"out": 0x100, "optional": 0x10, "const": 0x1, "coerce": 0x800}


def param_flags(word, pmods):
    """A parameter record's `PropertyFlags`: the type's word OR `Parm` 0x80 OR one bit per modifier word.

    `coerce` is **0x800**, not 0x20: 0x20 is `CPF_Net`, which no shipped parameter record carries for a `coerce`
    modifier (`inventory/signature_records.csv`, `tools/uscript-signature-records.py`; 97 of the 107 records the
    old `--add` rule missed were this bit). An unknown modifier word is not silently dropped: it sets no bit here
    and the caller's comparison against the shipped record refuses.
    """
    bits = (word or 0) | 0x80
    for w in pmods:
        bits |= SIG_PARM_BITS.get(str(w).lower(), 0)
    return bits & 0xFFFFFFFF


def return_flags(word):
    """A `ReturnValue` record's `PropertyFlags`: the type's word OR `Parm` | `OutParm` | `ReturnParm` (0x580)."""
    return ((word or 0) | 0x580) & 0xFFFFFFFF


def sig_child_specs(pkg, kinds, text, ret_type, params, locals_, words, extra=()):
    """`[(name, kind, ref_type, flags, dim), ...]` for one declaration's `Children` chain.

    The chain a `--add` writes and an `--edit` rewrites: parameters in declaration order, then `ReturnValue`
    when the declaration spells a return type, then the locals in declaration order. The kind and the type word
    are the writer's own rules (`property_kind`, `type_word`), the flag bits are `param_flags`/`return_flags`
    (a local takes the word with no Parm bit), and the dimension is `resolve_dim` against the class text and
    its ancestors' `const`s. Raises `ValueError` when a type's word is unsettled or a dimension does not resolve
    rather than writing a guess (`inventory/signature_records.csv`).
    """
    out = []
    for pmods, ptype, pname, pdim in params:
        kind_k, ref_type = property_kind(ptype, pkg, kinds)
        word = type_word(kind_k, ref_type, words)
        if word is None:
            raise ValueError("%s: the census carries two flag words for %r" % (pname, ref_type))
        dim = resolve_dim(pdim, text, extra)
        if dim is None:
            raise ValueError("%s: the dimension [%s] is not a number and the class declares no const"
                             % (pname, pdim))
        out.append((pname, kind_k, ref_type, param_flags(word, pmods), dim))
    if ret_type:
        kind_k, ref_type = property_kind(ret_type, pkg, kinds)
        word = type_word(kind_k, ref_type, words)
        if word is None:
            raise ValueError("ReturnValue: the census carries two flag words for %r" % ref_type)
        out.append(("ReturnValue", kind_k, ref_type, return_flags(word), 1))
    for ltype, lname, ldim in locals_:
        kind_k, ref_type = property_kind(ltype, pkg, kinds)
        word = type_word(kind_k, ref_type, words)
        if word is None:
            raise ValueError("%s: the census carries two flag words for %r" % (lname, ref_type))
        dim = resolve_dim(ldim, text, extra)
        if dim is None:
            raise ValueError("%s: the dimension [%s] is not a number and the class declares no const"
                             % (lname, ldim))
        out.append((lname, kind_k, ref_type, word, dim))
    return out


def _child_chain(pkg, func, blobs):
    """`[export index, ...]` of a Function's `Children` chain (payload front slot 4), or `None` if it does not read."""
    pay = blobs[func["index"]]
    try:
        vals, _end = front_at(pay, func["name"], front_len(pkg, func) or 6)
    except ValueError:
        return None
    out, seen, link = [], set(), vals[4]
    while link:
        idx = link - 1
        if idx < 0 or idx >= len(pkg.exports) or idx in seen:
            return None
        seen.add(idx)
        out.append(idx)
        try:
            cv, _o = prop_front(blobs[idx])
        except (IndexError, sd.Refused):
            return None
        link = cv[2]
    return out


def _split_top(text):
    """Split a parameter list on its own commas: `array<class<A>> A` and `optional int B` survive."""
    out, depth, cur = [], 0, ""
    for c in text:
        if c in "<([":
            depth += 1
        elif c in ">)]":
            depth = max(0, depth - 1)
        if c == "," and depth == 0:
            out.append(cur)
            cur = ""
            continue
        cur += c
    if cur.strip():
        out.append(cur)
    return out


def property_kind(typ, pkg, kinds):
    """`(kind, reference type name)` for a declared type, from the class text and this package's tables.

    A primitive is its own kind, `array<...>` an `ArrayProperty`, `class<...>` a `ClassProperty`, a bare
    `pointer` a `PointerProperty`, an **enum name** a `ByteProperty` (an enum is an export or import whose
    class is `Enum`, and the record's reference is it), and a bare name is a `StructProperty` when the
    package holds a struct of that name and an `ObjectProperty` otherwise.

    The declaration may spell its type's keyword in front of the name (`var enum EPhysics Physics;`,
    `var struct Pair P;`, 58 class-level declarations); the keyword is dropped before the lookup. The kind
    rule reads **11,415 of 11,416** class-level property records (`inventory/class_var_records.csv`,
    `kind_ok`): the exception is `Engine.LevelInfo.EventCache`, declared `array<Name> EventCache[64]` but
    written as a `NameProperty`, which the writer refuses rather than guessing.

    Two readings this took from the local census (`inventory/local_records.csv`, `tools/uscript-locals.py`):

    * **only a type record answers.** `Engine` declares a `FloatProperty` named `Volume` beside the `Volume` class
      and an `ArrayProperty` named `TeamInfo` beside the class, so matching any export of the name typed a `Volume`
      local by whichever record came first. A declared type is a `Class`, `ScriptStruct`/`Struct`, `Enum` or
      `State` record, and nothing else is asked;
    * **a dotted name is that package's type** (`GameInfo.KeyValuePair`, `MaplistRecord.MapItem`), so the lookup runs
      on the part after the last dot.
    """
    t = typ.strip()
    while True:
        m_te = re.match(r"(?i)^(?:enum|struct)\s+(.*)$", t)
        if not m_te:
            break
        t = m_te.group(1).strip()
    if "." in t and not t.lower().startswith(("array", "class", "delegate")):
        t = t.rsplit(".", 1)[1].strip()
    low = t.lower()
    if low == "pointer":
        return "PointerProperty", ""
    if low.startswith("array"):
        return "ArrayProperty", _angle(t)
    if low.startswith("class"):
        # a bare `class` parameter is `class<Object>`: the shipped reference pair is the `Class` metaclass and
        # the `Object` class on all 11 of them (`Core` 3, `Engine` -3, `UWindow` -9; `inventory/signature_records.csv`)
        return "ClassProperty", _angle(t) or "Object"
    if low.startswith("delegate"):
        return "DelegateProperty", _angle(t)
    if low in PRIM_KIND:
        return PRIM_KIND[low], ""
    # A struct type is an object whose class is `ScriptStruct` -- and in this build also `StructProperty`, which is
    # how a package imports a struct it takes from another one (`AmbientCreatures` imports `Vector` as
    # `StructProperty`, so a `vector`-returning function's record is a `StructProperty` and its reference is that
    # import). Reading only `ScriptStruct` made `PickDestination`'s return an `ObjectProperty`.
    found = set()
    for e in pkg.exports:
        # A property record's class is *its* kind, not a type declaration: `Engine` carries a `StructProperty`
        # record named `Volume` (a member of that struct type), which read as a type made every `Volume` local a
        # struct. Only the declarations answer -- and an *import* spells a struct `StructProperty`, which is the
        # one place that word means a type.
        if pkg.name(e["name"]).lower() == low:
            cls = kinds.get(e["index"] + 1)
            if cls in ("Class", "ScriptStruct", "Struct", "Enum"):
                found.add(cls)
    for imp in pkg.imports:
        if pkg.name(imp["name"]).lower() == low:
            found.add(pkg.name(imp["class"]))
    if "Enum" in found:
        return "ByteProperty", t
    if found & {"ScriptStruct", "StructProperty", "Struct"}:
        return "StructProperty", t
    if not (found & {"Class", "Enum"}) and low in struct_owners():
        return "StructProperty", t
    return "ObjectProperty", t


def _angle(text):
    """The name inside `array<X>`, `class<X>` or `delegate<X>`; `<X>` alone gives `X`."""
    a = text.find("<")
    b = text.rfind(">")
    return text[a + 1:b].strip() if a >= 0 and b > a else ""


def type_reference(pkg, kinds, name):
    """The export/import index a type name resolves to, or 0: a class declared here, or an import of it.

    A record's reference is a position in the same tables its own `class` field uses, so the answer is the export
    when the package declares the type and the import when it takes it from another package -- measured on 5,928
    rows whose reference resolves to the declared type (`inventory/property_record.csv`, `ref_match=yes`). A *type*
    record answers (`Class`, `ScriptStruct`/`Struct`, `Enum`, `State`): the first export of the name can be a
    property that carries it (`Engine` has a `FloatProperty` named `Volume` before the class).
    """
    if not name:
        return 0
    low = name.rsplit(".", 1)[-1].strip().lower()
    type_classes = {"Class", "ScriptStruct", "Struct", "Enum", "State"}
    for e in pkg.exports:
        if pkg.name(e["name"]).lower() == low and kinds.get(e["index"] + 1) in type_classes:
            return e["index"] + 1
    # An import carries the same name for a *property* as for a class: `StargateGame` imports `Font` twice, once
    # as `Class` (-108) and once as an `ObjectProperty` (-94), and taking the first import of the name answered the
    # property for every `font` declaration (31 records, `inventory/signature_records.csv`). Only an import whose
    # own class is a type answers -- the same filter the export loop above applies.
    imp = next((i for i, row in enumerate(pkg.imports)
                if pkg.name(row["name"]).lower() == low and pkg.name(row["class"]) in type_classes), None)
    return -(imp + 1) if imp is not None else 0


def type_word(kind, typ, table=None):
    """The `PropertyFlags` bits a type adds above its declaration's: the per-`(kind, type)` word, measured.

    The bits are the *type's*, not the declaration's: `0x400000` on every `StrProperty` and `ArrayProperty` and on
    the struct types a package declares, `0x4000008` on the GUI object types, 0 on the primitives. The census reads
    them per `(kind, type)` and the word is constant over the corpus (371 keys, 0 with two values among the rows
    whose declaration parses), so the writer **reads** the word rather than inventing a meaning for a bit that no
    reading here decodes: `inventory/property_record.csv` is the table, and `inventory/local_words.csv` adds the
    keys that appear only as a `local` (`tools/uscript-locals.py`).

    A local's word is the same word with no Parm bit: `--add` writes it for a `local` exactly as it writes a
    parameter's type bits.
    """
    table = PROPERTY_WORDS if table is None else table
    if kind == "DelegateProperty":
        return 0x400000
    return table.get((kind, (typ or "").lower()), 0)


TYPE_WORDS = None


def load_type_words(path=None):
    """`{(kind, type): bits}` from the census, and its own count, so the writer can refuse an unmeasured type."""
    global TYPE_WORDS
    if path is None and TYPE_WORDS is not None:
        return TYPE_WORDS
    # `path` is reassigned below, so the supplement is gated on the *caller's* None, not on the rebound path: the
    # old `if path is None:` after the reassignment was never true, so `inventory/local_words.csv` (179 keys that
    # appear only as a local, like `GUButton`'s 0x4000008 word) was never read by the writer at all.
    supplement = path is None
    path = path or os.path.join(ROOT, "inventory", "property_record.csv")
    out, counts = {}, {}
    if not os.path.exists(path):
        return out
    with open(path, "r", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            if not row.get("flags") or row["kind"] not in PROPERTY_KINDS:
                continue
            bits = int(row["flags"], 16) & ~PARM_BITS
            key = (row["kind"], (row.get("type_ref") or "").lower())
            counts.setdefault(key, collections.Counter())[bits] += 1
    for key, seen in counts.items():
        top = seen.most_common(2)
        # The word is the type's, and a key with two of them takes the modal one: `BoolProperty` carries 0 on
        # 3,236 of its 3,238 rows and 0x200 on two (a `bool` returned through a `struct`-shaped declaration whose
        # type this census reads as empty). A tie is not a rule, and the caller refuses it by name.
        out[key] = top[0][0] if len(top) == 1 or top[0][1] > top[1][1] else None
    if supplement:
        # The supplement is for the writer only: `tools/uscript-locals.py` asks for the census by path so that it
        # measures which keys are local-only, which it cannot see if it is handed the file it writes.
        extra = os.path.join(ROOT, "inventory", "local_words.csv")
        if os.path.exists(extra):
            with open(extra, "r", encoding="utf-8", newline="") as fh:
                for row in csv.DictReader(fh):
                    key = (row["kind"], (row["type"] or "").lower())
                    if row.get("word") and key not in out:
                        out[key] = int(row["word"], 16)
        TYPE_WORDS = out
    return out


def owner_map(exports, name_of):
    """{export number: the name that record carries}, taken **before** a cascade leaves the list.

    A list index is not an export number once records are gone, and the relink that rewrites a removed member's
    predecessor reads the *owner* through this map: `CoopPlayerPanel.Timer`'s predecessor is export 1367, its class
    is export 394, and five of the eight records that cascade removes sit below the class -- so `exports[394 - 1]`
    named export 399, a `StatusLB` property of another class, the add's lookup missed, and three member-chain
    `Next` links rotated instead of the round trip closing.
    """
    return {e["index"] + 1: name_of(e) for e in exports}


_CLASS_DEFAULTS = None


def class_defaults_ctx():
    """`(de, supers, declared_all, props_meta, classes, structs)` from the committed tables, loaded once.

    The class-defaults locator is `tools/defaults-emit.py`'s `block_of`: it requires every tag the block names to be
    a property the class or an ancestor declares, and it searches the whole payload. The old walk here called
    `prop-stream.find_block` (the map-actor locator, 64-byte window, no declared-name test) on a class payload: on
    the 98 StargateMenus classes it agreed with the located defaults start on **none** (63 other starts, 33 none, 2
    with no located block), so the tag references "rewritten" there mostly were not defaults tags at all. Only the
    five classes whose guess happened to overlap the real stream changed a byte inside it.
    """
    global _CLASS_DEFAULTS
    if _CLASS_DEFAULTS is None:
        de = _module("defaults_emit", "defaults-emit.py")
        cd = _module("class_defaults", "class-defaults.py")
        structs = set()
        path = os.path.join(ROOT, "inventory", "struct_members.csv")
        if os.path.exists(path):
            with open(path, newline="") as fh:
                for row in csv.DictReader(fh):
                    if row.get("struct"):
                        structs.add(row["struct"].lower())
        classes = set(c.lower() for c in de.class_set())
        _CLASS_DEFAULTS = (de, cd.super_map(), cd.declared_properties(), de.property_meta(), classes, structs)
    return _CLASS_DEFAULTS


def subobject_block(pkg, exp, kind, de, supers, declared, floor=2):
    """`((props, start, clean), reason)` for a default subobject export's property block.

    The rule is `defaults-emit.block_for_export`'s -- every tag names a property the class closure declares, no
    tag's type contradicts the declaration (`class-defaults.contradictions`), and the block ends within 64 trailer
    bytes of the payload's last byte, the best candidate winning on `(declared fraction, bad == 0, count, own
    names, -trailer)` -- with two changes a measurement forced:

    * The candidate starts are **prefiltered**: a start survives only when its first compact index names a
      declared property, because a clean block names only declared properties, so no clean candidate can start on
      an undeclared index. A scan of the whole corpus (2,468 subobjects under the old 8,192-byte bound) returns the
      same clean set and the same start on every one of them as the unfiltered scan, and it costs 0.09 s on the
      largest payload in the corpus (`UPreview.iMapListBk`, 349,734 bytes, 15 candidate starts) against minutes.
    * A **one-tag block that is the whole payload** (starts at 0 and ends on the last byte) is a block. The
      two-property floor `class-defaults.candidates()` applies withheld **180** of them -- the `VoiceSet.VDesc`
      structs, the `Roster_*` exports' `PlayerName` strings, `SGInteraction.DisplayText`, the
      `MultiLayerSound.layeredSounds` arrays, a panel's `__OnActivate__Delegate` -- which are clean under this same
      test and carry **0** object references (`inventory/subobject_refs.csv`, `docs/COMPILE.md`).

    Returns the same shape as `block_for_export`: `((props, start, clean), None)` or `(None, reason)`.
    """
    cd = de.cd
    ps = de.ps
    data = pkg.data[exp["offset"]:exp["offset"] + exp["size"]]
    if not data:
        return None, "no-block"
    decl = de.class_declared(kind, supers, declared)
    kinds = cd.kinds_for_class(kind)
    cands = []
    for start in range(len(data)):
        try:
            nm, _off = ps.read_index(data, start)
        except Exception:                                      # noqa: BLE001 - an offset that is not an index
            continue
        if nm == 0:
            continue
        try:
            nname = pkg.name(nm)
        except Exception:                                      # noqa: BLE001
            continue
        if nname not in decl:
            continue
        try:
            props, end, reason = ps.read_block(data[start:], pkg, False)
        except Exception:                                      # noqa: BLE001
            continue
        if reason != "None" or len(props) < floor:
            continue
        if any(p["name"] == "?" for p in props):
            continue
        if start + end > len(data):
            continue
        trailer = len(data) - (start + end)
        if trailer > 64:
            continue
        cands.append((len(props), start, [p["name"] for p in props], trailer,
                      cd.contradictions(props, kinds)))
    best, reason = de.choose_scored(cands, decl, declared.get(kind, set()))
    if best is not None:
        _score, _count, start, _names, bad = best
        clean = best[0][0] == 1.0 and bad == 0
        try:
            props, _end, why = ps.read_block(data[start:], pkg, True)
        except Exception:                                      # noqa: BLE001
            return None, "unparsed"
        if why != "None":
            return None, "unparsed"
        return (props, start, clean), None
    # The whole payload as one tag -- the shape `class-defaults.single_declared_block` names for classes.
    try:
        props, end, why = ps.read_block(data, pkg, True)
    except Exception:                                          # noqa: BLE001
        return None, "unparsed"
    if (why == "None" and len(props) == 1 and end == len(data) and props[0]["name"] != "?"
            and props[0]["name"] in decl and cd.contradictions(props, kinds) == 0):
        return (props, 0, True), None
    return None, reason or why


_ARRAY_PRIM = {"float": 4, "int": 4, "byte": 1, "bool": 1}
_ARRAY_ATOMIC = {"vector": 12, "rotator": 12, "color": 4}

_STRUCT_MEMBERS = None


def struct_member_types():
    """`{struct lower: {member lower: declared type}}` from `inventory/struct_members.csv`.

    A defaults tag names only the property it sets: an `Array` tag inside a struct carries its `size` and its
    elements, and the **element type is the declared member's**, which lives in the struct's declaration, not in
    the tag. The census is the same artifact `uscript-defaults.py` compiles a struct by (`tools/struct-members.py`)
    -- `interpcurve.points` is `array<interpcurvepoint>` -- so a nested array is walked by the member's own type
    rather than counted unread.
    """
    global _STRUCT_MEMBERS
    if _STRUCT_MEMBERS is None:
        out = {}
        path = os.path.join(ROOT, "inventory", "struct_members.csv")
        if os.path.exists(path):
            with open(path, newline="", encoding="utf-8") as fh:
                for row in csv.DictReader(fh):
                    if row.get("struct") and row.get("member") and row.get("type"):
                        out.setdefault(row["struct"].lower(), {})[row["member"].lower()] = row["type"]
        _STRUCT_MEMBERS = out
    return _STRUCT_MEMBERS


def walk_array_refs(pay, pkg, off, size, inner, hits, ctx, st):
    """Collect the compact object references an `Array`/`FixedArray` defaults tag carries, if its element type is known.

    An array's value region is a compact **count** then that many *untagged* elements, each element's width coming
    from the property's declared inner type (`inventory/class_properties.csv`'s `friendly_type` -- `render_element`
    in `defaults-emit` carries the same dispatch). Rewriting a reference needs its exact offset, so this walks the
    elements the same way for the kinds that are unambiguous: an **object** or **class reference** element is a
    compact index (the reference to shift), a `name` one is a compact index that does not move, a primitive or
    atomic struct has a fixed width, an FString's compact length says how many bytes follow, and a tagged struct
    element is a property block of its own (`ps.read_block`). The walk must tile the value region exactly; anything
    else -- an enum name, an array inside a struct with no declared type, a non-tiling element -- is counted in
    `defaults_arrays_unread` and left alone rather than guessed at.

    `Array` of `localized string` (27 tags in the located blocks), `name` (103), object (301), `Class<X>` (10) and
    the atomic structs (27) are the shapes 1,986 located blocks carry.
    """
    de, _supers, _declared, _meta, classes, structs = ctx
    if not isinstance(inner, str):
        inner = None
    end = off + size
    if inner is None:
        st["defaults_arrays_unread"] += 1
        return
    low = inner.lower()
    try:
        count, cur = ps.read_index(pay, off)
    except IndexError:
        st["defaults_arrays_unread"] += 1
        return
    if count < 0 or count > 65536:
        st["defaults_arrays_unread"] += 1
        return
    if low.startswith("class<") and low.endswith(">"):
        kind = "ref"
    elif low in classes:
        kind = "ref"
    elif low == "name":
        kind = "name"
    elif low in _ARRAY_PRIM:
        kind = "prim"
    elif low in ("string", "str"):
        kind = "string"
    elif low in _ARRAY_ATOMIC:
        kind = "atomic"
    elif low in structs:
        kind = "struct"
    else:
        st["defaults_arrays_unread"] += 1
        return
    mine = []
    for _ in range(count):
        try:
            if kind == "ref":
                start = cur
                v, cur = ps.read_index(pay, cur)
                if v > 0:
                    mine.append((start, v))
            elif kind == "prim":
                cur += _ARRAY_PRIM[low]
            elif kind == "name":
                _v, cur = ps.read_index(pay, cur)
            elif kind == "string":
                n, cur = ps.read_index(pay, cur)
                cur += n
            elif kind == "atomic":
                cur += _ARRAY_ATOMIC[low]
            else:                                        # a tagged struct element ends at its own `None`
                fields, rel_end, why = ps.read_block(pay[cur:end], pkg, True)
                if why != "None":
                    raise IndexError(why)
                # The element's struct is this array's declared inner type, so an array *inside* the element
                # resolves its own inner type from that struct's declaration too.
                _walk_defaults_refs(pay, pkg, fields, cur, mine, ctx, st, None, False, low)
                cur += rel_end
        except (IndexError, ValueError):
            st["defaults_arrays_unread"] += 1
            return
        if cur > end:
            st["defaults_arrays_unread"] += 1
            return
    if cur != end:
        st["defaults_arrays_unread"] += 1
        return
    hits.extend(mine)


def _walk_defaults_refs(pay, pkg, plist, at, hits, ctx, st, meta_of=None, top=True, struct=None):
    """Collect `(offset, value)` for every compact object reference a defaults block's tags carry.

    `struct` is the struct type the fields in `plist` were declared by: the tag names a `Struct`'s own type, so
    the recursion carries `pr["struct"]` (or the array's inner element type) and a nested `Array` tag reads the
    member's declared type out of `struct_member_types()` instead of counting itself unread.
    """
    de, _supers, _declared, _meta, classes, structs = ctx
    for pr in plist:
        off = at + pr.get("value_offset", 0)
        t = pr.get("type")
        if t in ("Object", "Class"):
            try:
                v, _ = ps.read_index(pay, off)
            except Exception:                              # noqa: BLE001 - an unreadable tag is not a guess
                continue
            if v > 0:
                hits.append((off, v))
        elif t == "Struct":
            _walk_defaults_refs(pay, pkg, pr.get("fields") or [], off, hits, ctx, st, None, False,
                                (pr.get("struct") or "").lower() or struct)
        elif t in ("Array", "FixedArray"):
            meta = meta_of(pr.get("name")) if (top and meta_of) else None
            inner = de.inner_type(meta) if meta else None
            if inner is None and struct:
                declared = struct_member_types().get(struct, {}).get((pr.get("name") or "").lower())
                if declared:
                    inner = de.inner_type((None, declared))
            walk_array_refs(pay, pkg, off, pr.get("size", 0), inner, hits, ctx, st)


def renumber_after_removal(pkg, blobs, gone, st, remap_fronts=None):
    """Remove one export from **anywhere** in the table: renumber every later record and every reference to it.

    A table's indices are positions, so a record dropped from the middle moves every record after it down one --
    and each field that names an export has to move with it. Three places carry one and each states it differently
    (measured across the 18 packages, `inventory/export_front.csv` + `inventory/package_midremove.csv`): an export
    record's `class`/`super` are signed compact indices -- **positive is an export number, negative an import** (a
    `Function`'s class is the imported `Function` class, which is why nearly every non-`Class` record reads
    negative) -- its `outer` is a plain int32 holding the 1-based export number, and every payload front slot that
    names an export (parent, text child, `Next`, `Children`) holds the same positive number. `blobs` is keyed by the old index and comes back re-keyed.

    `remap_fronts` is `{old export number: new super value}` for the records whose super the caller repointed
    instead of refusing (an override of the dropped declaration now overrides what it overrode): the record table
    and the front are two copies of that field, so the front has to be told, not left to the `gone` check.

    Returns `(blobs, problems)`. A front that still names the removed record is a problem, not a guess: the caller
    refuses rather than writing a package whose front points at a record that is gone.
    """
    problems = []
    rekeyed = {}
    moved = 0
    old_of = {}
    remap_fronts = remap_fronts or {}
    # `gone` is one export number or a set of them: a cascade (a `Function` with its parameter records) removes
    # several at once, and a table's positions all move together, so the set is shifted in one pass rather than
    # one record at a time against a table that is itself moving.
    gones = {gone} if isinstance(gone, int) else set(gone)
    st["gone_set"] = sorted(gones)

    def shift(v):
        # A positive value is a 1-based export number and moves down by the number of removed records below it.
        return v - sum(1 for g in gones if g < v)

    for e in pkg.exports:
        old = e["index"]
        if old + 1 in gones:
            # The caller removes the records before it renumbers; a record still here is a caller bug, not a guess.
            problems.append("%s: export %d is in the removed set and still in the table"
                            % (os.path.basename(pkg.path), old + 1))
            return blobs, problems
        e["index"] = shift(old + 1) - 1
        old_of[e["index"]] = old
        for field in ("class", "super"):
            v = e[field]
            if v in gones:
                problems.append("%s: export %d's %s still names the removed record"
                                % (os.path.basename(pkg.path), old + 1, field))
                return blobs, problems
            if v > 0:
                moved_v = shift(v)
                if moved_v != v:
                    e[field] = moved_v
                    moved += 1
        if e["outer"] > 0:
            moved_v = shift(e["outer"])
            if moved_v != e["outer"]:
                e["outer"] = moved_v
                moved += 1
        rekeyed[e["index"]] = blobs[old]
    for e in pkg.exports:
        pay = rekeyed[e["index"]]
        # The selftest's package is a stub of the fields a renumber needs, so the kind is read where it exists.
        # An `Enum`/`Const`/`PointerProperty` front is the same three-value `[0][0][Next]` front a property
        # carries (no name in it): leaving those out of the prop test left their `Next` links stale by one
        # per record removed below them, and an `--at` relocate then shifted them again.
        knd_f = pkg.class_name_of(e) if getattr(pkg, "class_name_of", None) else None
        prop = bool(knd_f and (knd_f in PROPERTY_KINDS or knd_f in ("PointerProperty", "Enum", "Const")))
        try:
            if prop:
                # A property's front is `[0][0][Next]` and carries no name, so the name-anchored reader cannot
                # find its end -- which is why a property's link used to be counted in `fronts_unread` and left
                # stale by a middle removal. `prop_front` reads the three values the census measured.
                vals, _end = prop_front(pay)
            else:
                vals, _end = front_at(pay, e["name"], front_len(pkg, e))
        except (ValueError, IndexError):
            # A `TextBuffer` front is nine zero bytes and no name at all: nothing in it names an export.
            st["fronts_unread"] += 1
            continue
        changes = {}
        for i, v in enumerate(vals if prop else vals[:-1]):
            if not prop and i > 4:
                break
            if i == 1 and old_of.get(e["index"]) in remap_fronts:
                changes[i] = remap_fronts[old_of[e["index"]]]
            elif v in gones:
                problems.append("%s: export %d's front still names the removed record (slot %d)"
                                % (os.path.basename(pkg.path), e["index"] + 1, i))
            elif v > 0 and shift(v) != v:
                changes[i] = shift(v)
        if changes:
            if prop:
                rekeyed[e["index"]] = (b"".join(pw.write_index(changes.get(i, v)) for i, v in enumerate(vals))
                                       + pay[_end:])
            else:
                rekeyed[e["index"]] = set_front(pay, e["name"], changes, front_len(pkg, e))
            st["fronts_moved"] += 1
            st.setdefault("fronts_touched", set()).add(e["index"])
            moved += len(changes)

    # A record's payload carries an object reference past its front in two more places, and neither was moved by
    # the front pass:
    #
    #   * a **property** record's type reference sits after `ArrayDim`, `PropertyFlags` and the `0x00` separator
    #     (`property_payload`): an `ArrayProperty`'s `Inner`, a `StructProperty`'s struct record, an
    #     `ObjectProperty`'s class -- `StargateMenus.shiftButtons` (export 4) names export 1596, and a drop at
    #     export 95 left it naming a different record;
    #   * a **`Class`** record's defaults stream is a tagged property stream whose object/class tags are compact
    #     record indices too (`docs/COMPILE.md`, `tools/uscript-defaults.py`).
    #
    # Both are rewritten against the same `shift()`. A defaults reference whose compact width would change is
    # refused rather than patched in place: the tag's own size field would have to be re-encoded with it, which is
    # a recompile of the block, not a renumber. Array-valued defaults tags are not decoded here (their element
    # widths depend on the declared inner type); `st["defaults_arrays_unread"]` is counted so the residue is named.
    prop_tail = 0
    defaults_refs = 0
    arrays_unread = 0
    has_kind = bool(getattr(pkg, "class_name_of", None))
    # A round trip (`relax_gone`, used by `--roundtrip`/`--roundtrip-new`) drops and re-adds one declaration to
    # test the *table* edit, and the intermediate file is not a shippable package: its add step writes the
    # shipped bodies and restores the numbering, so the payload rewrites here would be undone asymmetrically.
    for e in ([] if st.get("relax_gone") else pkg.exports):
        if not has_kind or pkg.class_name_of(e) not in PROPERTY_KINDS:
            continue
        pay = rekeyed[e["index"]]
        try:
            _vals, end = prop_front(pay)
        except (ValueError, IndexError):
            st["prop_tail_unread"] += 1
            continue
        tail = property_tail(pay, end)
        if tail is None:
            st["prop_tail_unread"] += 1
            continue
        _cat, _flags, refs = tail
        if not any(v > 0 for _s, v in refs):
            continue
        # The bytes before the first reference (the tile through `ArrayDim`, `PropertyFlags`, the Category and the
        # net field) are copied as they are: a Category is a name index and does not move. Only the references are
        # re-encoded, so a compact index that crosses a width boundary grows or shrinks the payload.
        first = refs[0][0]
        out = bytearray(pay[:first])
        changed = False
        hit_gone = False
        for _start, v in refs:
            if v in gones:
                problems.append("%s: export %d's payload still names the removed record %d"
                                % (os.path.basename(pkg.path), e["index"] + 1, v))
                hit_gone = True
                break
            nv = shift(v) if v > 0 else v
            if nv != v:
                changed = True
            out += sd.write_index(nv)
        if hit_gone or not changed:
            continue
        rekeyed[e["index"]] = bytes(out)
        prop_tail += 1
    st["prop_tail_refs"] = prop_tail

    ctx = class_defaults_ctx()
    de, _supers, _declared, props_meta, _classes, _structs = ctx
    for e in ([] if st.get("relax_gone") else pkg.exports):
        if not has_kind or pkg.class_name_of(e) != "Class":
            continue
        pay = rekeyed[e["index"]]
        if not pay:
            continue
        cls = pkg.name(e["name"])
        # The class-defaults locator (`defaults-emit.block_of`), not the map-actor `find_block`: it requires every
        # tag's name to be declared by the class or an ancestor and it searches the whole payload.
        try:
            res = de.block_of(pkg, cls, _supers, _declared)
        except Exception:                                      # noqa: BLE001 - an unlocated block is a residue
            res = None
        if not res or res[0] is None:
            st["defaults_refs_unread"] += 1
            continue
        props, start, _trailer = res[0]
        orig = pkg.data[e["offset"]:e["offset"] + e["size"]]
        # The front pass may have changed the payload's length (a compact index crossing a width boundary); the
        # defaults stream sits at the payload's tail, so its start moves with that length.
        start = len(pay) - (len(orig) - start)
        if start < 0 or start >= len(pay):
            st["defaults_refs_unread"] += 1
            continue
        meta_of = de.prop_meta_for(cls, _supers, props_meta)
        hits = []
        _walk_defaults_refs(pay, pkg, props, start, hits, ctx, st, meta_of, True)
        buf = bytearray(pay)
        moved_here = 0
        for off, v in hits:
            if v in gones:
                problems.append("%s: %s's defaults stream still names the removed record %d"
                                % (os.path.basename(pkg.path), pkg.name(e["name"]), v))
                continue
            nv = shift(v)
            if nv == v:
                continue
            enc = sd.write_index(nv)
            if len(enc) != len(sd.write_index(v)):
                problems.append("%s: %s's defaults reference %d -> %d changes the tag's width; recompile the "
                                "defaults stream with the new table rather than renumbering it"
                                % (os.path.basename(pkg.path), pkg.name(e["name"]), v, nv))
                continue
            buf[off:off + len(enc)] = enc
            moved_here += 1
        if moved_here:
            rekeyed[e["index"]] = bytes(buf)
            defaults_refs += moved_here
    st["defaults_refs_moved"] = defaults_refs

    # A **subobject's** payload is a property block too -- a `GUIButton` default subobject's `cPanel`, a
    # `RosterEntry`'s `Members`, a `VoiceSet`'s arrays -- and the `Object`/`Class` tags and object-reference array
    # elements it carries are compact record indices exactly as a class's defaults tags are. The loop above walks
    # only `Class` exports, so a middle removal used to leave every one of these blocks naming the record that
    # used to sit at its number: on `StargateMenus/XBoxLiveFindGameMenu.Timer` six `cPanel` blocks (26 references)
    # named a neighbouring export after the cut while the tool reported success and `verify_ref_identity` passed
    # (`docs/COMPILE.md`, `docs/UNKNOWNS.md` U55). The block is located by the same scored subobject path
    # (`subobject_block`: the scored path with a prefiltered start list and a whole-payload one-tag rule), walked by
    # the same `_walk_defaults_refs` against the subobject's own class, and rewritten against the same `shift()`.
    # `clean` is the locator's own guarantee -- every tag names a declared property and contradicts none -- so a
    # block it does not vouch for is counted, never rewritten.
    sub_blocks = sub_refs = sub_unread = sub_large = 0
    for e in ([] if st.get("relax_gone") else pkg.exports):
        if not has_kind:
            continue
        kind = pkg.class_name_of(e)
        if kind in ("Class", "Function", "TextBuffer", "State", "Struct") or kind in PROPERTY_KINDS:
            continue
        pay = rekeyed[e["index"]]
        if not pay:
            continue
        if e["size"] > SUBOBJECT_BLOCK_LIMIT:
            sub_large += 1
            continue
        try:
            got, _why = subobject_block(pkg, e, kind, de, _supers, _declared)
        except Exception:                                      # noqa: BLE001 - an unlocated block is a residue
            got = None
        if got is None or not got[2]:
            sub_unread += 1
            continue
        props, start, _clean = got
        orig = pkg.data[e["offset"]:e["offset"] + e["size"]]
        # A payload the front pass resized moves the block with its length, the same way a defaults stream does.
        start = len(pay) - (len(orig) - start)
        if start < 0 or start >= len(pay):
            sub_unread += 1
            continue
        meta_of = de.prop_meta_for(kind, _supers, props_meta)
        hits = []
        _walk_defaults_refs(pay, pkg, props, start, hits, ctx, st, meta_of, True)
        buf = bytearray(pay)
        moved_here = 0
        for off, v in hits:
            if v in gones:
                problems.append("%s: %s.%s's payload still names the removed record %d"
                                % (os.path.basename(pkg.path), kind, pkg.name(e["name"]), v))
                continue
            nv = shift(v)
            if nv == v:
                continue
            enc = sd.write_index(nv)
            if len(enc) != len(sd.write_index(v)):
                problems.append("%s: %s.%s's reference %d -> %d changes the tag's width; recompile the block "
                                "with the new table rather than renumbering it"
                                % (os.path.basename(pkg.path), kind, pkg.name(e["name"]), v, nv))
                continue
            buf[off:off + len(enc)] = enc
            moved_here += 1
        if moved_here:
            rekeyed[e["index"]] = bytes(buf)
            sub_refs += moved_here
        sub_blocks += 1
    st["subobject_blocks"] = sub_blocks
    st["subobject_refs_moved"] = sub_refs
    st["subobject_unread"] = sub_unread
    st["subobject_large"] = sub_large
    st["defaults_arrays_unread"] = st.get("defaults_arrays_unread", 0)
    st["renumbered"] = moved
    return rekeyed, problems


def locate_property(pkg, e):
    """`True` when the record's payload is a property front rather than a named export front."""
    kind_of = getattr(pkg, "class_name_of", None)
    return bool(kind_of and kind_of(e) in PROPERTY_KINDS)


def relocate_records(pkg, blobs, positions, st):
    """Move the records appended at the table's end to `positions`, filling the slots they leave.

    A compile loop's `--add` appends, because where a record *sits* in the table is the retail compiler's choice and
    this project does not model it (PLAN 6.3). `--at` is the caller saying where that compiler put it: one position
    per appended record, in the order the records were appended (which is the order the writer builds them --
    `Function` first, then its parameters in declaration order, then `ReturnValue`). A position does not have to be
    ascending: the shipped table can put a declaration's second parameter before its first (it does, `SGPageBase
    .InitComponent`'s are at 762 and 765). The records already in the table keep their order and take the slots that
    are left, and every reference to them -- record `class`/`super`/`outer`, and every payload front, the property
    fronts included -- moves with them.
    """
    k = len(positions)
    if k == 0:
        return
    if k > len(pkg.exports):
        raise ValueError("%d positions for %d records" % (k, len(pkg.exports)))
    top = len(pkg.exports)
    if min(positions) < 1 or max(positions) > top or len(set(positions)) != k:
        raise ValueError("--at %r is not %d distinct positions in 1..%d" % (positions, k, top))
    tail = pkg.exports[-k:]
    taken = set(positions)
    appended = {e["index"] + 1 for e in tail}
    mapping = {old: pos for old, pos in zip((e["index"] + 1 for e in tail), positions)}
    slot = 1
    for e in pkg.exports:
        o = e["index"] + 1
        if o in appended:
            continue
        while slot in taken:
            slot += 1
        mapping[o] = slot
        slot += 1
    if len(set(mapping.values())) != len(mapping) or max(mapping.values()) != top:
        raise ValueError("--at %r does not fill the table" % (positions,))
    moved = 0
    for old, e in [(e["index"] + 1, e) for e in pkg.exports]:
        e["index"] = mapping[old] - 1
    for e in pkg.exports:
        for field in ("class", "super", "outer"):
            v = e[field]
            if v > 0 and mapping.get(v, v) != v:
                e[field] = mapping[v]
                moved += 1
    pkg.exports.sort(key=lambda x: x["index"])
    rekeyed = {}
    for old, new_i in mapping.items():
        if old - 1 in blobs:
            rekeyed[new_i - 1] = blobs.pop(old - 1)
    blobs.update(rekeyed)
    for e in pkg.exports:
        pay = blobs[e["index"]]
        knd = pkg.class_name_of(e)
        # An `Enum`/`Const` front is the same three-value `[0][0][Next]` property front (no name in it), so
        # `locate_property`'s named-kind test left their `Next` links stale when `--at` moved a record.
        prop = (locate_property(pkg, e) or knd in ("PointerProperty", "Enum", "Const")
                or knd in PROPERTY_KINDS)
        try:
            vals, end = prop_front(pay) if prop else front_at(pay, e["name"], front_len(pkg, e))
        except (ValueError, IndexError):
            st["fronts_unread"] += 1
            continue
        span = list(range(len(vals))) if prop else list(range(max(0, len(vals) - 1)))
        changes = {}
        for i in span:
            v = vals[i]
            if v > 0 and mapping.get(v, v) != v:
                changes[i] = mapping[v]
        if changes:
            if prop:
                blobs[e["index"]] = (b"".join(pw.write_index(changes.get(i, v)) for i, v in enumerate(vals))
                                     + pay[end:])
            else:
                blobs[e["index"]] = set_front(pay, e["name"], changes, front_len(pkg, e))
            st["fronts_moved"] += 1
            moved += len(changes)
    # A property record's type references live in its payload **tail** (its front carries only `[0][0][Next]`), so a
    # record `--at` moved has to have those re-encoded too: an `array<X>`'s reference is its `Inner` record's
    # export number, and the two are appended and relocated together (`docs/COMPILE.md`).
    for e in pkg.exports:
        # A relaxed round trip's intermediate (`relax_gone`) skips the reference rewrites, so its tails still hold
        # the shipped numbering -- and `--at` restores the shipped numbering, where those values are already
        # right. Only the records this pass appended carry a reference in the table's current numbering.
        if st.get("relax_gone") and (e["index"] + 1) not in taken:
            continue
        pay = blobs.get(e["index"])
        if not pay or not locate_property(pkg, e):
            continue
        try:
            _vals, end = prop_front(pay)
            tail = property_tail(pay, end)
        except (IndexError, ValueError, sd.Refused, struct.error):
            continue
        if not tail or not tail[2]:
            continue
        refs = tail[2]
        if not any(v > 0 and mapping.get(v, v) != v for _s, v in refs):
            continue
        out = bytearray(pay[:refs[0][0]])
        for _s, v in refs:
            out += pw.write_index(mapping.get(v, v) if v > 0 else v)
        blobs[e["index"]] = bytes(out)
        st["locate_tail_refs"] = st.get("locate_tail_refs", 0) + 1
    st["relocated"] = k
    st["renumbered"] += moved


def _resolve_ref(pkg, v):
    """An export/import reference at *name* level: `E:<export name>`, `I:<import name>`, or `-` for no reference.

    One spelling for both the read-back and the drop's own record of a remapped `super`, so the two cannot disagree
    about what a value points at while both look right.
    """
    if v == 0:
        return "-"
    if v < 0:
        k = -v
        if 1 <= k <= len(pkg.imports):
            return "I:" + pkg.name(pkg.imports[k - 1]["name"])
        return "I?:%d" % k
    if 1 <= v <= len(pkg.exports):
        return "E:" + pkg.name(pkg.exports[v - 1]["name"])
    return "?%d" % v


def function_payload(front, line, textpos, size, body, flags):
    """A `Function` payload as this build writes one: front, the 16-byte run, the body, the epilogue, flags.

    `body` is the script **including** its `04 0b 47` trailer -- the emitter's own unit -- so the five parts are
    the front, `(0, Line, TextPos, ScriptStorageSize)`, the script, three zero bytes and the `FunctionFlags` dword
    at `payload_end - 4` (`docs/UNKNOWNS.md` U13). `--add` rebuilds three shipped payloads from their own parts
    before it writes one, so the formula is checked on the package it edits rather than trusted.
    """
    return (b"".join(pw.write_index(v) for v in front) + struct.pack("<4I", 0, line, textpos, size)
            + body + b"\x00\x00\x00" + struct.pack("<I", flags))


def insert_declaration(text, decl, before):
    """The class text with `decl` inserted immediately before the declaration named `before`.

    `before` is a declaration name or `@OFFSET`, the character offset a drop cut the declaration from. The name
    anchor is what a compiler sees when a source file gains a function; the offset is the inverse of
    `drop_declaration`'s cut, and it is the only anchor that restores the shipped text when anything but whitespace
    sits between the declaration and the next one -- a comment banner or a state block moves the name anchor by its
    own length (`InGameMenu.ButtonClick` 84 characters, `InGameInfoPanel.Update` 209).
    """
    if before is None:
        return text + decl, len(text)
    if before.startswith("@"):
        try:
            pos = int(before[1:])
        except ValueError:
            raise ValueError("the anchor %r is not @OFFSET" % before)
        if not 0 <= pos <= len(text):
            raise ValueError("the anchor @%d is outside the class text (%d characters)" % (pos, len(text)))
        return text[:pos] + decl + text[pos:], pos
    hits = [m for m in sd._SRC_FUNC.finditer(text) if m.group(2).lower() == before.lower()]
    if not hits:
        # A `var` anchor: a new declaration inserted before an existing `var` line lands at the line's start,
        # which is where the shipped `var` lines sit (the parser's own leading indent included).
        vdecls, _vprob = uv.parse_class_vars(text, masked=uv.active_arms(text))
        vhits = [d for d in vdecls if d["name"].lower() == before.lower()]
        if len(vhits) == 1:
            pos = vhits[0]["span"][0]
            return text[:pos] + decl + text[pos:], pos
        if len(vhits) > 1:
            raise ValueError("the text declares `var %r` %d times; the anchor is ambiguous" % (before, len(vhits)))
        raise ValueError("the text declares no %r to insert before" % before)
    if len(hits) > 1:
        raise ValueError("the text declares %r %d times; the anchor is ambiguous" % (before, len(hits)))
    pos = hits[0].start()
    return text[:pos] + decl + text[pos:], pos


def state_anchor(text, state):
    """`@OFFSET` at the end of the `state` body the class text spells: where a new state declaration goes.

    A state body is a `{ .. }` block or a run of declarations up to the next state header (`header-run.py`'s
    `state_spans`), so the end of the span is the closing brace (or the next header) and an insertion **there**
    lands inside the state's own body. Without it `insert_declaration`'s class-level anchor appends the
    declaration after every state, and the record's `Outer` would name a state its declaration is not in.
    """
    for name, start, end in hr.state_spans(text):
        if name.lower() == state.lower():
            return "@%d" % end
    raise ValueError("the class text declares no state %r" % state)


MOD_BITS = {"final": 0x1, "iterator": 0x4, "latent": 0x8, "singular": 0x20, "simulated": 0x100, "exec": 0x200,
            "native": 0x400, "static": 0x2000, "noexport": 0x4000, "const": 0x8000}
EVENT_BIT = 0x800
MOD_RE = re.compile(r"^[ \t]*((?:(?:exec|protected|private|public|simulated|static|final|latent|iterator|singular|"
                    r"native|noexport|const|abstract|deprecated|editinlinenotify|coerce|operator|preoperator|"
                    r"postoperator|cross)\s+)*)(function|event)\b", re.I)


def declaration_flags(pkg, kinds, decl, base=None, given=None, cls_export=None, fname=None, directory=None):
    """The `FunctionFlags` word a declaration writes: `(word, how)`.

    The word is a rule, not a residue (`tools/function-flags-rule.py`, `inventory/function_flags_rule.csv`): the
    access bit (`private` 0x40000, `protected` 0x80000, otherwise Public 0x20000), one bit per modifier the
    declaration spells, `Defined` 0x2 when it has a body, and the `Net`/`NetReliable` pair its `replication { }`
    entry carries -- read from the class or the nearest ancestor **in this package** that names it. Measured over
    the corpus: **9,659 of 9,683** declarations the class text spells reproduce the shipped dword exactly, and the
    24 that differ are an entry that sits in a base class in another package. What the word does *not* do is
    inherit itself: an override that spells `function` over an `event` base has no `Event` bit. `given` is the
    caller's word when it has a reason of its own.
    """
    if given is not None:
        return given & 0xFFFFFFFF, "given"
    m = MOD_RE.match(decl)
    if not m:
        raise ValueError("the declaration does not open on function/event")
    words = [w.lower() for w in m.group(1).split()]
    unknown = set(words) - set(MOD_BITS) - {"public", "private", "protected"}
    if unknown:
        raise ValueError("the declaration's modifier %r is not in the measured set" % sorted(unknown)[0])
    has_body = "{" in decl.split(";")[0]
    reps, basis = 0, ""
    if cls_export is not None and fname:
        reps, basis = ffr.replication_bits(pkg, cls_export, fname, directory or "")
    word = ffr.declaration_word(words, m.group(2), has_body, reps)
    return word, "modifiers" + ("+" + basis if basis else "")


def check_payload_shape(pkg, kinds, names, table, sample=3):
    """Rebuild shipped `Function` payloads from their own parts; raise unless the formula is exact.

    A synthesized record is only as good as the layout it follows, and the layout is the one thing the dump can
    check without a compiler: take a payload apart (front, run, body, tail) and put it back together. Any
    disagreement is a refusal rather than a package that reads back with one field in the wrong place.
    """
    seen = 0
    for e in pkg.exports:
        if seen >= sample:
            break
        if kinds.get(e["index"] + 1) != "Function" or e["outer"] <= 0:
            continue
        status, body, start, end, name_end, front = sd.locate(e, pkg.data)
        if status != "ok":
            continue
        pay = pkg.data[e["offset"]:e["offset"] + e["size"]]
        run = struct.unpack_from("<4I", pay, name_end)
        flags = struct.unpack_from("<I", pay, len(pay) - 4)[0]
        again = function_payload(front, run[1], run[2], run[3], body, flags)
        if again != pay:
            raise ValueError("%s.%s does not rebuild from its own parts (%d vs %d bytes)"
                             % (sd.owner_class(pkg.exports, kinds, names, e["outer"]), pkg.name(e["name"]),
                                len(again), len(pay)))
        seen += 1
    if not seen:
        raise ValueError("the package has no scripted Function payload to check the layout against")


def property_class_import(pkg, kind):
    """The class reference a property record of `kind` carries: read from the package's own records.

    A package can import the same class name twice (`AmbientCreatures` imports `StructProperty` at -11 and -12, and
    its 2,929-record cousins use the second), so "the import whose name is the kind" is not unique. The records
    already in the table are the measurement: every existing record of that kind carries one value, and a new one
    takes the same. Falls back to the name lookup only for a kind this package has no record of.
    """
    seen = collections.Counter(e["class"] for e in pkg.exports if pkg.class_name_of(e) == kind)
    if seen:
        return seen.most_common(1)[0][0]
    return next((-(j + 1) for j, imp in enumerate(pkg.imports) if pkg.name(imp["name"]) == kind), None)


STRUCT_OWNERS = None


def struct_owners():
    """`{struct_lower: (package, owner_class, canonical_name)}` from `inventory/struct_exports.csv`.

    A `Struct` export belongs to the class whose member chain carries it (`Core.Object.Range`), and another package
    reaches it through an import row `{class_package: <package>, class: Struct, outer: <the owner class
    import>, name: <struct>}` -- measured on the packages that import `Range`: `Engine.u` -28 -> outer -3
    (`Object`), `GUI.u` -25 -> -9 (`Object`), `StargateContent.u` -312 -> -6 (`Object`). The census is the
    committed struct artifact, so a writer can add the row without the dump.
    """
    global STRUCT_OWNERS
    if STRUCT_OWNERS is None:
        out = {}
        path = os.path.join(ROOT, "inventory", "struct_exports.csv")
        if os.path.exists(path):
            with open(path, newline="", encoding="utf-8") as fh:
                for r in csv.DictReader(fh):
                    pn = r.get("package") or ""
                    if pn.lower().endswith(".u"):
                        pn = pn[:-2]
                    out.setdefault((r.get("struct") or "").lower(),
                                   (pn, r.get("class") or "", r.get("struct") or ""))
        STRUCT_OWNERS = out
    return STRUCT_OWNERS


def ensure_name(pkg, text, name_flags=None):
    """The name-table index `text` resolves to (case-insensitive), appended at the table's end when absent."""
    low = (text or "").lower()
    for i in range(len(pkg.names or [])):
        if pkg.name(i).lower() == low:
            return i
    flags = NAME_FLAGS if name_flags is None else name_flags
    idx = len(pkg.names)
    pkg.names.append((text, flags))
    return idx


def ensure_import(pkg, name, class_name, package, owner_class=None, name_flags=None):
    """The negative import index for `name`, appending one import row when the package lacks it.

    Appending at the table's end leaves every existing negative index untouched, so a new reference costs a row and
    no renumber. The row shape is measured: a property record class (`ArrayProperty`, ...) is
    `{class_package: Core, class: Class, outer: <the Core Package import>, name: <kind>}`, and a struct the package
    does not declare is `{class_package: <owner package>, class: Struct, outer: <the owner class import>,
    name: <struct>}` (`docs/COMPILE.md`).
    """
    low = (name or "").lower()
    for j, imp in enumerate(pkg.imports or []):
        if (pkg.name(imp["name"]).lower() == low
                and pkg.name(imp["class"]) == class_name
                and pkg.name(imp["class_package"]).lower() == (package or "").lower()):
            return -(j + 1)
    cp = ensure_name(pkg, package, name_flags)
    cl = ensure_name(pkg, class_name, name_flags)
    ni = ensure_name(pkg, name, name_flags)
    outer = 0
    wanted = owner_class or package
    want_class = "Class" if owner_class else "Package"
    for j, imp in enumerate(pkg.imports or []):
        if pkg.name(imp["name"]).lower() == wanted.lower() and pkg.name(imp["class"]) == want_class:
            outer = -(j + 1)
            break
    if not outer and owner_class:
        outer = ensure_import(pkg, owner_class, "Class", "Core", None, name_flags)
    pkg.imports.append({"class_package": cp, "class": cl, "package": outer & 0xFFFFFFFF,
                        "outer": outer, "name": ni})
    return -len(pkg.imports)


def record_class(pkg, kind, name_flags=None):
    """`property_class_import`, appending the import row when the package carries no record of that kind."""
    got = property_class_import(pkg, kind)
    if got is not None:
        return got
    return ensure_import(pkg, kind, "Class", "Core", None, name_flags)


def resolve_or_import(pkg, kinds, name, name_flags=None):
    """`type_reference`, appending a struct import row when the type is a corpus struct the package never named."""
    ref = type_reference(pkg, kinds, name)
    if ref:
        return ref
    ow = struct_owners().get((name or "").rsplit(".", 1)[-1].strip().lower())
    if ow is not None:
        pkgname, owner, canon = ow
        return ensure_import(pkg, canon, "Struct", pkgname, owner or None, name_flags)
    return 0


def export_flags(pkg, kinds):
    """The `Flags` field a `Function` **export record** carries: one value per package, measured.

    It is not the `FunctionFlags` word at the payload's end: every `Function` record in these packages carries
    `0x70004` while the payload's own word varies with the declaration's modifiers. Writing one for the other
    puts a plausible number in the wrong field, which is what the round trip caught.
    """
    seen = set()
    for e in pkg.exports:
        if kinds.get(e["index"] + 1) == "Function":
            seen.add(e["flags"] & 0xFFFFFFFF)
    if len(seen) != 1:
        raise ValueError("the package's Function exports carry %d different Flags fields" % len(seen))
    return seen.pop()


_CHAINS = {}
CHAIN = None


def chain_for(system_dir):
    """The `class-chain` reader for a System directory, cached: the walk loads ancestor packages lazily."""
    if not system_dir or not os.path.isdir(system_dir):
        return None
    key = os.path.abspath(system_dir)
    if key not in _CHAINS:
        _CHAINS[key] = cc.Chain(system_dir)
    return _CHAINS[key]


def super_reference(pkg, kinds, names, class_export, fname, chain=None, textpos=None):
    """What a declaration that overrides something writes as its `Super`: an export here, or the import elsewhere.

    `super_function` answers the in-package case and refuses the other one, which left every declaration whose
    base is in another package with `Super` 0 -- and the shipped record carries an **import** there instead
    (`SGPageBase.InitComponent`'s is -86: an import whose object name is the function and whose `Outer` is the
    ancestor class, which is how a UE2 import names a member of another package's class).

    The walk is `class-chain.py`'s `resolve_super`, which crosses the package boundary: the class's ancestry is
    read from the ancestor's own file when the parent is an import, so a declaration that overrides a base more
    than one level up resolves too (`SGPageBase extends GUIPage`, `GUIPage extends GUIPanel`, and
    `ChangeHint` overrides `GUIPanel.ChangeHint` -- `GUI.u` carries that link, not this file). That rule
    reproduces all **3,633** class-level `Super` values the corpus writes (`inventory/super_rule.csv`). Without a
    chain (a caller with no dump beside the package) the in-package answer stands and the cross-package case
    refuses, which is what this function did before the chain existed.
    """
    v = super_function(pkg, kinds, names, class_export, fname)
    if v:
        return v
    if chain is not None:
        # The same walk the census scores (`class-chain.py`): a `Class` owner walks its ancestry across packages
        # (3,633 of 3,633), a `State` owner walks its state chain and then the class it sits in (1,999 of 1,999).
        # Calling it for a state is what answers a declaration inside a state whose own `Super` is 0 but whose class
        # declares the name at class level -- `super_function` stops at the first zero `Super`. `textpos` is the
        # declaration's character position in the class text: the state walk skips a same-class declaration later in
        # the text (the compiler resolves `Super` from what it has parsed) and a state `ignores` stub.
        value, _kind = cc.resolve_super(pkg, class_export, fname, chain, textpos=textpos)
        if value:
            return value
    sup = class_export.get("super") or 0
    if sup < 0 and -sup <= len(pkg.imports):
        # The base class is in another package: the only place its members can be named is the import table, and
        # the entry the shipped record carries has the ancestor *class* as its `Outer` (`SGPageBase.InitComponent`
        # is -86, `Function.InitComponent` whose outer is the `GUIPage` import).
        hit = next((-(i + 1) for i, imp in enumerate(pkg.imports)
                    if imp["outer"] == sup and pkg.name(imp["name"]).lower() == fname.lower()
                    and pkg.name(imp["class"]) == "Function"), None)
        if hit is not None:
            return hit
    others = [-(i + 1) for i, imp in enumerate(pkg.imports)
              if pkg.name(imp["class"]) == "Function" and pkg.name(imp["name"]).lower() == fname.lower()]
    if others:
        # The name is imported, but not by any class the ancestry reaches: which import applies is not answerable
        # here, so the add refuses by name rather than writing `Super` 0 over an override.
        raise ValueError("the base is in another package and %d import(s) name %r, none of them a class this "
                         "one's ancestry reaches" % (len(others), fname))
    return 0


def function_chain(pkg, kinds, names, owner):
    """`{export index: (next value, textpos)}` for `owner`'s own functions, and `owner`'s head value.

    `textpos` is the run's third word -- the declaration's character position in the class text -- and `next` is
    the front's `[0][Super][Next][0][Children]` third value. The chain visits a class's members in **descending**
    text position (measured: 10,512 links to another function, none to a higher position), so a declaration
    inserted before an anchor sits between the functions whose positions bracket it.

    A `State` export's own children are chained the same way, with the head in the same front slot a `Function`'s
    `Children` sits in: a `Class` front is five values `[Super][0][ScriptText][Children][Name]` (slot 3), while a
    `State` front is six `[0][Super][Next][0][Children][Name]` (slot 4) -- measured over all 553 states, whose
    slot-4 walk covers every `Function` and `State` whose `Outer` is the state, 553 of 553.
    """
    out, head = {}, 0
    idx = owner["index"] + 1
    pay = pkg.data[owner["offset"]:owner["offset"] + owner["size"]]
    try:
        vals, _end = front_at(pay, owner["name"], front_len(pkg, owner))
        slot = 3 if pkg.class_name_of(owner) == "Class" else 4
        head = vals[slot] if len(vals) > slot else 0
    except ValueError:
        head = 0
    for e in pkg.exports:
        if kinds.get(e["index"] + 1) != "Function" or e["outer"] != idx:
            continue
        pay = pkg.data[e["offset"]:e["offset"] + e["size"]]
        try:
            vals, end = front_at(pay, e["name"], front_len(pkg, e))
        except ValueError:
            continue
        run = struct.unpack_from("<4I", pay, end) if len(pay) >= end + 16 else (0, 0, 0, 0)
        out[e["index"] + 1] = (vals[2] if len(vals) > 2 else 0, run[2])
    return out, head


def member_next(pkg, blobs, record, kind=None):
    """The `Next` link a member export's front carries, for every kind a class's `Children` chain holds.

    A property record, an `Enum` and a `Const` carry a three-value `[0][0][Next]` front with no name in it
    (`prop_front`; `inventory/export_front.csv` counts the named kinds, so this is measured from the chain
    itself: 96 `Const` and 167 `Enum` members over the 18 packages). A `Function`, `State`, `Struct` and `Class`
    carry the named front whose slot 2 is the same link (`front_at`). An operator `Function`'s sixth front value
    is its **symbol**'s name index rather than the record's, which the named read refuses -- so the traversal
    falls back to reading the values without the name check.
    """
    pay = blobs.get(record["index"])
    if not pay:
        return None
    kind = kind if kind is not None else (pkg.class_name_of(record) if getattr(pkg, "class_name_of", None) else None)
    try:
        if kind in PROPERTY_KINDS or kind in ("PointerProperty", "Enum", "Const"):
            vals, _end = prop_front(pay)
        else:
            try:
                vals, _end = front_at(pay, record["name"], front_len(pkg, record))
            except ValueError:
                n = front_len(pkg, record) or 0
                if not n:
                    return None
                vals, off = [], 0
                for _ in range(n):
                    v, off = sd.read_index(pay, off)
                    vals.append(v)
    except (ValueError, IndexError, sd.Refused, struct.error):
        return None
    return vals[2] if len(vals) > 2 else None


def member_chain(pkg, kinds, blobs, owner):
    """`[(record, kind, next)]` walking `owner`'s `Children` chain from its head (empty when it has none)."""
    slot = 3 if pkg.class_name_of(owner) == "Class" else 4
    try:
        vals, _end = front_at(blobs[owner["index"]], owner["name"], front_len(pkg, owner))
    except (ValueError, IndexError, sd.Refused, struct.error):
        raise ValueError("%s's front does not read" % pkg.name(owner["name"]))
    cur = vals[slot] if len(vals) > slot else 0
    out, seen = [], set()
    while cur and cur not in seen and 0 < cur <= len(pkg.exports):
        seen.add(cur)
        node = pkg.exports[cur - 1]
        k = kinds.get(cur)
        nxt = member_next(pkg, blobs, node, k)
        out.append((node, k, nxt or 0))
        cur = nxt or 0
    return out


def link_member(pkg, blobs, owner, pred, new_export, st, new_next=None):
    """Point the chain link so `new_export` follows `pred` (None = `owner`'s `Children` head).

    Returns the `Next` value the new member carries: `new_next` when given, else the link the predecessor
    already held (which the drop set to the removed record's successor). A property/`Enum`/`Const`
    predecessor carries the link in its `[0][0][Next]` front, another named member in front slot 2, and the
    owner's own `Children` slot (3 for a `Class`, 4 for a `State`) is used when the new member is the head.
    """
    if pred is None:
        slot = 3 if pkg.class_name_of(owner) == "Class" else 4
        vals, _end = front_at(blobs[owner["index"]], owner["name"], front_len(pkg, owner))
        head_now = vals[slot] if len(vals) > slot else 0
        blobs[owner["index"]] = set_front(blobs[owner["index"]], owner["name"], {slot: new_export},
                                          front_len(pkg, owner))
        st.setdefault("fronts_touched", set()).add(owner["index"])
        return head_now if new_next is None else new_next
    pk = pkg.class_name_of(pred)
    pay = blobs[pred["index"]]
    if new_next is None:
        new_next = member_next(pkg, blobs, pred, pk) or 0
    if pk in PROPERTY_KINDS or pk in ("PointerProperty", "Enum", "Const"):
        blobs[pred["index"]] = set_prop_next(pay, new_export)
    else:
        blobs[pred["index"]] = set_front(pay, pred["name"], {2: new_export}, front_len(pkg, pred))
    st.setdefault("fronts_touched", set()).add(pred["index"])
    return new_next


def chain_successors(pkg, kinds, blobs, cascade):
    """`{removed export: its Next link}` read before the cascade leaves `pkg.exports`/`blobs`.

    A relink reads the removed record's own `Next` to carry the chain past it; once the filter popped the
    record and its payload, `removed_next` was empty and `survivor()` answered 0 for every removal -- which
    truncated a class's member chain at the removed record's predecessor (the chain walk `member_chain` and
    `--roundtrip`'s byte comparison both see it).
    """
    out = {}
    for x in pkg.exports:
        if x["index"] + 1 in cascade:
            try:
                out[x["index"] + 1] = member_next(pkg, blobs, x, kinds.get(x["index"] + 1)) or 0
            except (ValueError, IndexError, sd.Refused, struct.error):
                out[x["index"] + 1] = 0
    return out


def _next_of(pkg, blobs, record):
    """The `Next` a payload's front carries: slot 2 for a member, 0 when the payload has no front that reads."""
    pay = blobs.get(record["index"])
    if not pay:
        return None
    try:
        is_prop = getattr(pkg, "class_name_of", None) and pkg.class_name_of(record) in PROPERTY_KINDS
        vals, _end = prop_front(pay) if is_prop else front_at(pay,
                                                                                                 record["name"],
                                                                                                 front_len(pkg, record))
    except (ValueError, IndexError):
        return None
    return vals[2] if len(vals) > 2 else None


def derives_from(pkg, kinds, class_export, target):
    """`True` when the class's `Super` chain reaches `target` inside this package.

    The chain is read through the record's `Super` field, and an ancestor in another package ends it: an import's
    class table is not in this file, which is the same rule `super_function` states for the declaration it looks
    for.
    """
    seen = set()
    cur = class_export
    while cur is not None and cur["index"] not in seen:
        if cur["index"] == target["index"]:
            return True
        seen.add(cur["index"])
        sup = cur.get("super") or 0
        cur = pkg.exports[sup - 1] if 0 < sup <= len(pkg.exports) and kinds.get(sup) == "Class" else None
    return False


def super_function(pkg, kinds, names, class_export, fname):
    """The export a declaration overrides: the same-named function of the nearest ancestor class in this package.

    The class record's `Super` field is the parent, and a parent outside this package is no answer rather than a
    guess: an import's function table is not in this file, so the value stays zero unless an in-package ancestor
    declares the name.
    """
    want = fname.lower()
    seen = set()
    cur = class_export
    while True:
        sup = cur.get("super") or 0
        if sup <= 0 or sup > len(pkg.exports) or sup in seen:
            return 0
        seen.add(sup)
        parent = pkg.exports[sup - 1]
        if kinds.get(sup) not in ("Class", "State"):
            return 0
        for e in pkg.exports:
            if kinds.get(e["index"] + 1) == "Function" and e["outer"] == sup \
                    and pkg.name(e["name"]).lower() == want:
                return e["index"] + 1
        cur = parent


def class_texts(pkg):
    """{class: (text, blanks)} -- the tool's own wrapper, so a reader change is one place not two."""
    return hr.class_texts(pkg)


def _pkg_class_texts(pkg):
    """`class_texts(pkg)` cached on the loaded Package: the planner reads it once per target otherwise."""
    cached = getattr(pkg, "_class_texts_cache", None)
    if cached is None:
        cached = class_texts(pkg)
        pkg._class_texts_cache = cached
    return cached


def name_unreferenced(pkg, name_index, texts):
    """True when nothing in the package would still name `name_index` once its export has gone.

    A name entry is a *position* like every other index, so a drop can only take the table's **last** one -- and only
    when nothing still names it. Two kinds of thing can: a record (an export's `name`, an import's three name fields)
    and a class **text** -- a property name or a call site lives there, not in a table. The text check is what makes
    the rule safe: it is only satisfied when the declaration the cutter removed was the name's last mention. A payload
    *front* is not on the list: its values before the name are object references into the export/import tables, not
    name indices, and reading them as names is what made the first version of this rule refuse every drop.
    """
    word = pkg.name(name_index)
    for e in pkg.exports:
        if e["name"] == name_index:
            return False
    for im in pkg.imports or []:
        if name_index in (im["name"], im["class"], im["class_package"]):
            return False
    pattern = re.compile(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(word), re.I)
    for value in (texts or {}).values():
        text = value[0] if isinstance(value, tuple) else value
        if text and pattern.search(text):
            return False
    return True


# The modifier words `_SRC_FUNC` admits (tools/uscript-dis.py) -- the words `_decl_info` walks to the keyword.
# A declaration spelled with a modifier outside this list (`abstract function`, `const function`, ...) is not
# matched by the cutter at all and stays refused as text outside a body; --check asserts every word here is in
# the measured FunctionFlags table (`function-flags-rule.py`).
_MOD_TOKENS = frozenset(("exec", "protected", "private", "public", "simulated", "static", "final", "latent",
                         "iterator", "singular", "native"))


# The `ClassFlags` dword bits a class declaration's modelled modifier words set, measured over the **2,204**
# located class records by `tools/uscript-classflags.py --census` (`inventory/class_decl_words.csv`,
# `inventory/class_flags_rule.csv`): `ClassFlags & 0xCE07F5B` equals the rule on 2,204 of 2,204 rows. An
# **own** bit is set exactly when the class's own declaration spells the word; an **inherited** bit follows
# the nearest declaration in the class chain (`inventory/classes.csv`), own first then ancestors -- a positive
# word sets it, its negating word (`noteditinlinenew`, `notplaceable`, `dontsavegame`,
# `dontcollapsecategories`) clears it, and a class that spells neither keeps its parent's answer -- which is
# why `native` is on every class (Core.Object declares it) and `abstract` is not inherited. `safereplace`
# (0x40) and `instanced` (0x200000) are inherited: the two classes declaring them, Engine.Texture and
# GUI.GUI, carry their bit on their whole subtree (12 of 12 and 236 of 236, 0 elsewhere in the 2,204 located
# records; UELib's ClassFlags enum names 0x40 SafeReplace and 0x200000 Instanced). `dontcollapsecategories`
# has no bit of its own: the one class declaring it (Engine.Texture) also declares `safereplace`, so the
# 0x40 attribution is ambiguous by measurement and the word is modelled as the negation of
# `collapsecategories` (clears 0x2000) only.
CLASS_OWN_BITS = {"abstract": 0x1, "noexport": 0x100, "nativereplication": 0x800, "exportstructs": 0x4000,
                  "cacheexempt": 0x800000, "hidedropdown": 0x400000}
CLASS_INHERITED_BITS = {"native": (0x12, None), "transient": (0x8, None),
                        "safereplace": (0x40, None), "placeable": (0x200, "notplaceable"),
                        "perobjectconfig": (0x400, None), "editinlinenew": (0x1000, "noteditinlinenew"),
                        "instanced": (0x200000, None),
                        "collapsecategories": (0x2000, "dontcollapsecategories"),
                        "allowsavegame": (0x4000000, "dontsavegame"), "forcecleanup": (0x8000000, None)}
CLASS_FLAG_MASK = 0xCC07F5B | 0x200000
CLASS_FLAG_WORDS = (frozenset(CLASS_OWN_BITS) | frozenset(CLASS_INHERITED_BITS)
                    | frozenset(n for _m, n in CLASS_INHERITED_BITS.values() if n))


# The class declaration words that compile into the class record's **closing group** (`UClass::Serialize`
# after the record array: a names array, a reference, the `ConfigName` name and a second names array,
# `inventory/class_tail_run.csv`): `config(NAME)` is the group's name field and `hidecategories(...)` /
# `showcategories(...)` the second array (`inventory/class_group_rule.csv`, `tools/uscript-classgroup.py`).
CLASS_GROUP_WORDS = frozenset(("config", "hidecategories", "showcategories"))


def class_group_words(mods):
    """`(config or None, hide list, show list)` a class declaration's modifier tokens spell.

    The tokens are `class_declaration`'s normalised lowercase forms (`config(tweak_pawns_jaffabase)`,
    `hidecategories(object,lighting)`), so the argument list splits on commas as spelled there.
    """
    cfg, hide, show = None, [], []
    for m in mods or ():
        low = str(m).strip().lower()
        if low.startswith("config(") and low.endswith(")"):
            cfg = low[7:-1].strip() or None
        elif low.startswith("hidecategories(") and low.endswith(")"):
            hide = [x.strip() for x in low[15:-1].split(",") if x.strip()]
        elif low.startswith("showcategories(") and low.endswith(")"):
            show = [x.strip() for x in low[15:-1].split(",") if x.strip()]
    return cfg, hide, show


def class_categories(own_mods, ancestors):
    """The class record's categories list: ancestors root-first, own `showcategories` removes, own `hidecategories` appends.

    `ancestors` is `class_ancestor_words`' list (nearest first). Measured against the record's second names
    array on **984 of 984** located classes (`inventory/class_group_rule.csv`, `tools/uscript-classgroup.py`):
    an ancestor's hidden category is inherited by every descendant, a descendant's `showcategories(...)`
    removes the name again, and a duplicate stays duplicated. The writer and the census call this function.
    """
    base = []
    for amods in list(ancestors or ())[::-1]:
        _c, ah, ash = class_group_words(amods)
        if ash:
            low = {x.lower() for x in ash}
            base = [x for x in base if x.lower() not in low]
        base = base + ah
    _c, h, sh = class_group_words(own_mods)
    if sh:
        low = {x.lower() for x in sh}
        base = [x for x in base if x.lower() not in low]
    return base + h


DEFAULT_CONFIG_NAME = "System"


def class_config_expected(own_mods, ancestors):
    """The class record's `ConfigName`: the nearest `config(NAME)` in the class chain, else `System`.

    Measured on the 984 located class records (`inventory/class_group_rule.csv`, `tools/uscript-classgroup.py`):
    the 164 declaring `config(NAME)` carry their own name; the other 820 carry the nearest ancestor's
    declaration (58 `UCMenu`, 20 `User`, 6 `Tweak_*`) or `System` where no ancestor declares one (736),
    0 disagreeing on all 984. The writer and the census call this function.
    """
    for mods in [own_mods] + list(ancestors or ()):
        cfg, _h, _sh = class_group_words(mods)
        if cfg:
            return cfg
    return DEFAULT_CONFIG_NAME


CLASS_DEPENDS_WORDS = frozenset(("dependson",))


def class_depends_words(mods):
    """The class names a declaration's `dependsOn(...)` tokens name, lowercased, sorted (a set of tokens).

    `dependsOn(Class)` is a compile-time package hint; the class record's own dependency names array is the
    ancestor package chain (`class_dependencies`), not this list.
    """
    out = set()
    for m in mods or ():
        low = str(m).strip().lower()
        if low.startswith("dependson(") and low.endswith(")"):
            for x in low[10:-1].split(","):
                x = x.strip()
                if x:
                    out.add(x)
    return sorted(out)


def class_dependencies(pkg_name, cls_name, sup=None, cap=64):
    """The class record's dependency package names: the ancestor package chain, own package first.

    Measured on the 1,657 located class records (`inventory/class_group_rule.csv`, `deps_ok`): the closing
    group's first names array equals the deduplicated packages of the class's own package and its `Super`
    chain (`inventory/classes.csv`, `package_of_super`/`super`) in that order on 1,657 of 1,657.
    """
    sup = class_super_map() if sup is None else sup
    out, cur, seen = [], (pkg_name.lower(), cls_name.lower()), set()
    while len(out) < cap and cur not in seen:
        seen.add(cur)
        if cur[0] and cur[0] not in out:
            out.append(cur[0])
        nxt = sup.get(cur)
        if not nxt or not nxt[1]:
            break
        cur = nxt
    return out


_PKG_CANON = None


def package_canon(name):
    """The package's own spelling in `inventory/classes.csv` (`gameplay` -> `GamePlay`), else the name given."""
    global _PKG_CANON
    if _PKG_CANON is None:
        _PKG_CANON = {}
        cpath = os.path.join(ROOT, "inventory", "classes.csv")
        if os.path.exists(cpath):
            with open(cpath, newline="", encoding="utf-8") as fh:
                for row in csv.DictReader(fh):
                    p = (row.get("package") or "").strip()
                    if p:
                        _PKG_CANON.setdefault(p.lower(), p)
    return _PKG_CANON.get((name or "").strip().lower(), name)


_CLASS_WITHINS = None


def class_withins():
    """`{(package_lower, class_lower): own within}` from `inventory/class_group_rule.csv` (`within_decl`)."""
    global _CLASS_WITHINS
    if _CLASS_WITHINS is None:
        _CLASS_WITHINS = {}
        cpath = os.path.join(ROOT, "inventory", "class_group_rule.csv")
        if os.path.exists(cpath):
            with open(cpath, newline="", encoding="utf-8") as fh:
                for row in csv.DictReader(fh):
                    _CLASS_WITHINS[(row["package"].lower(), row["class"].lower())] = \
                        (row.get("within_decl") or "").strip()
    return _CLASS_WITHINS


def class_base_key(pkg_name, base_name, sup=None, pkgs_map=None):
    """`(package_lower, base_lower)` for a base class named in an edited declaration, or None.

    The edited package's own class wins (the reference is its export), then the one package
    `inventory/classes.csv` declares the name in; a name two other packages carry is refused.
    """
    low = (base_name or "").strip().rsplit(".", 1)[-1].lower()
    if not low:
        return None
    sup = class_super_map() if sup is None else sup
    if (pkg_name.lower(), low) in sup:
        return (pkg_name.lower(), low)
    pkgs_map = class_name_packages() if pkgs_map is None else pkgs_map
    cands = pkgs_map.get(low) or []
    if len(cands) == 1:
        return (cands[0].lower(), low)
    return None


def ancestor_keys_v(key, sup, over=None):
    """Ancestor keys nearest-first; `over` maps an edited class to its new super key."""
    out, cur, seen = [], key, {key}
    while len(out) < 64:
        nxt = over[cur] if (over and cur in over) else sup.get(cur)
        if not nxt or not nxt[1] or nxt in seen:
            break
        out.append(nxt)
        seen.add(nxt)
        cur = nxt
    return out


def class_group_expect_v(key, words=None, withins=None, sup=None, over=None):
    """`{cfg, cats, within, deps}` the class chain expects, with `over` replacing edited supers.

    The four fields of the class record's closing group plus its dependency array (`class_dependencies_v`);
    one function read by the plan that names what a declaration edit moves and by the writer that checks
    and writes it, so the two cannot drift.
    """
    words = class_flag_tables()[0] if words is None else words
    withins = class_withins() if withins is None else withins
    sup = class_super_map() if sup is None else sup
    anc = ancestor_keys_v(key, sup, over)
    anc_words = [words.get(a, ()) for a in anc]
    own = words.get(key, ())
    cfg = class_config_expected(own, anc_words)
    cats = class_categories(own, anc_words)
    w = (withins.get(key) or "").strip()
    if not w:
        w = "Object"
        for a in anc:
            wa = (withins.get(a) or "").strip()
            if wa:
                w = wa
                break
    deps = []
    for k in [key] + anc:
        if k[0] and k[0] not in deps:
            deps.append(k[0])
    return {"cfg": cfg, "cats": list(cats), "within": w, "deps": deps}


def class_dependencies_v(key, sup, over=None):
    """The class record's dependency package names: own package then the ancestor chain's, with `over`."""
    return class_group_expect_v(key, sup=sup, over=over)["deps"]


_GROUP_CASCADE = None                # {(pkg_lower, class_lower): {field: value}} from --group-cascade CSV


def load_group_cascade(path):
    """`{(package, class): {field: value}}` from a group-cascade CSV (`package,class,field,value`), or `{}`."""
    rows = {}
    if not path:
        return rows
    with open(path, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            c = (r.get("class") or "").strip()
            if not c:
                continue
            key = (r["package"].lower(), c.lower())
            d = rows.setdefault(key, {})
            f = (r.get("field") or "").strip()
            v = r.get("value") or ""
            if f in ("cats", "deps"):
                d[f] = [x for x in v.split("|") if x]
            elif f:
                d[f] = v
    return rows



_CLASS_PKGS = None


def class_name_packages():
    """`{class_lower: [package_lower, ...]}` from `inventory/classes.csv` (a name may be declared twice)."""
    global _CLASS_PKGS
    if _CLASS_PKGS is None:
        _CLASS_PKGS = collections.defaultdict(list)
        cpath = os.path.join(ROOT, "inventory", "classes.csv")
        if os.path.exists(cpath):
            with open(cpath, newline="", encoding="utf-8") as fh:
                for row in csv.DictReader(fh):
                    p = (row.get("package") or "").lower()
                    c = (row.get("class") or "").lower()
                    if p and c and p not in _CLASS_PKGS[c]:
                        _CLASS_PKGS[c].append(p)
    return _CLASS_PKGS


def _base_name_packages(state):
    """`{class_lower: [package_lower, ...]}` of the base System's own class texts (its state keys)."""
    out = collections.defaultdict(list)
    for (p, c) in ((state[0] if state else {}) or {}):
        if p not in out[c]:
            out[c].append(p)
    return out


_GROUP_ROWS = None


def class_group_rows():
    """`{(package_lower, class_lower): row}` of `inventory/class_group_rule.csv` (the located groups)."""
    global _GROUP_ROWS
    if _GROUP_ROWS is None:
        _GROUP_ROWS = {}
        cpath = os.path.join(ROOT, "inventory", "class_group_rule.csv")
        if os.path.exists(cpath):
            with open(cpath, newline="", encoding="utf-8") as fh:
                for row in csv.DictReader(fh):
                    _GROUP_ROWS[(row["package"].lower(), row["class"].lower())] = row
    return _GROUP_ROWS


def ensure_class_import(pkg, cls_name, cls_pkg, name_flags=None):
    """The negative import index for a `Class` reference to `cls_name` declared in `cls_pkg`, appending rows.

    The measured row shape (`Engine`, `StargateGame`, `StargateMenus`, `Fire` imports): a class import is
    `{class_package: Core, class: Class, outer: -<package import>, name: <class>}` and the package import is
    `{class_package: Core, class: Package, outer: 0, name: <package>}`. A missing package import is appended
    first, so every existing negative index is unchanged.
    """
    low = (cls_name or "").lower()
    flags = NAME_FLAGS if name_flags is None else name_flags
    for j, imp in enumerate(pkg.imports or ()):
        if pkg.name(imp["name"]).lower() == low and pkg.name(imp["class"]) == "Class":
            return -(j + 1)
    pj = None
    for j, imp in enumerate(pkg.imports or ()):
        if (pkg.name(imp["name"]).lower() == (cls_pkg or "").lower()
                and pkg.name(imp["class"]) == "Package"):
            pj = -(j + 1)
            break
    if pj is None:
        cp_core = ensure_name(pkg, "Core", flags)
        cl_pkg = ensure_name(pkg, "Package", flags)
        nm_pkg = ensure_name(pkg, cls_pkg, flags)
        pkg.imports.append({"class_package": cp_core, "class": cl_pkg, "package": 0, "outer": 0,
                            "name": nm_pkg})
        pj = -len(pkg.imports)
    cp_core = ensure_name(pkg, "Core", flags)
    cl_cls = ensure_name(pkg, "Class", flags)
    nm_cls = ensure_name(pkg, cls_name, flags)
    pkg.imports.append({"class_package": cp_core, "class": cl_cls, "package": pj & 0xFFFFFFFF,
                        "outer": pj, "name": nm_cls})
    return -len(pkg.imports)


def resolve_class_ref(pkg, kinds, name, name_flags=None):
    """The signed class reference a class name resolves to: this package's `Class` export or a `Class` import.

    Same shape as `type_reference`: a same-package `Class` export is a positive export number and an import
    whose own class is `Class` is a negative import index. A name the package carries nowhere gets a package
    import and class import row appended (`ensure_class_import`), its declaring package read from
    `inventory/classes.csv`; a name declared by two packages is refused rather than guessed.
    """
    if not name:
        return 0
    low = name.rsplit(".", 1)[-1].strip().lower()
    for e in pkg.exports or ():
        if kinds.get(e["index"] + 1) == "Class" and pkg.name(e["name"]).lower() == low:
            return e["index"] + 1
    for j, imp in enumerate(pkg.imports or ()):
        if pkg.name(imp["name"]).lower() == low and pkg.name(imp["class"]) == "Class":
            return -(j + 1)
    pkgs = class_name_packages().get(low, [])
    if len(pkgs) != 1:
        raise ValueError("the class %r resolves to no Class export or import here and %d declaring "
                         "package(s) in inventory/classes.csv; cannot write the class reference"
                         % (name, len(pkgs)))
    return ensure_class_import(pkg, name, pkgs[0], name_flags)


def class_group_ref_name(pkg, ref):
    """The object name a closing group's `Within` reference resolves to (import negative, export positive)."""
    if ref < 0 and -ref <= len(pkg.imports or ()):
        return pkg.name(pkg.imports[-ref - 1]["name"])
    if ref > 0 and ref <= len(pkg.exports or ()):
        return pkg.name(pkg.exports[ref - 1]["name"])
    return ""


def parse_class_group(pay, start, stop, nnames):
    """The class record's closing group at `[start, stop)`: names array, ref, ConfigName, list array, or None.

    `UClass::Serialize`'s group on this build (`tools/class-tail-run.py`, `inventory/class_tail_run.csv`): a
    compact count then one compact index per element (the package-import names), one compact reference
    (`Within`), one compact name index (`ConfigName`), then a second compact-counted index array (the
    categories list). Every name index must be inside the package's name table and the list must end exactly
    on `stop`, the boundary the census measured from the payload's other side.
    """
    def names_at(p):
        try:
            count, p = ue2pkg.read_compact(pay, p)
        except IndexError:
            return None
        if count < 0 or count > 65536:
            return None
        vals = []
        for _ in range(count):
            if p >= stop:
                return None
            try:
                v, p = ue2pkg.read_compact(pay, p)
            except IndexError:
                return None
            vals.append(v)
        return vals, p

    first = names_at(start)
    if first is None:
        return None
    vals, p = first
    try:
        ref, p = ue2pkg.read_compact(pay, p)
        cfg, p = ue2pkg.read_compact(pay, p)
    except IndexError:
        return None
    if p > stop:
        return None
    second = names_at(p)
    if second is None:
        return None
    lst, end = second
    if end != stop:
        return None
    if any(not (0 <= v < nnames) for v in vals + lst + [cfg]):
        return None
    return {"names": vals, "ref": ref, "cfg": cfg, "list": lst}


def class_group_bytes(names_vals, ref, cfg, list_vals):
    """The closing group's bytes for the parsed fields (the inverse of `parse_class_group`)."""
    out = bytearray()
    out += sd.write_index(len(names_vals))
    for v in names_vals:
        out += sd.write_index(v)
    out += sd.write_index(ref)
    out += sd.write_index(cfg)
    out += sd.write_index(len(list_vals))
    for v in list_vals:
        out += sd.write_index(v)
    return bytes(out)


_GROUP_POS = None

def class_group_at(pay, start, nnames):
    """The class record's closing group parsed forward from `start`: `{names, ref, cfg, list, end}` or None.

    The group is self-delimiting -- a counted names array, one reference, one name index, a counted list --
    so a parse from a start yields its own end; `parse_class_group` is this parse plus the requirement that
    the end lands on the stop the census measured. Every name index must be inside the package's name table.
    """
    p = start

    def names_at(p):
        try:
            count, p = ue2pkg.read_compact(pay, p)
        except IndexError:
            return None
        if count < 0 or count > 65536:
            return None
        vals = []
        for _ in range(count):
            if p >= len(pay):
                return None
            try:
                v, p = ue2pkg.read_compact(pay, p)
            except IndexError:
                return None
            vals.append(v)
        return vals, p

    first = names_at(p)
    if first is None:
        return None
    vals, p = first
    try:
        ref, p = ue2pkg.read_compact(pay, p)
        cfg, p = ue2pkg.read_compact(pay, p)
    except IndexError:
        return None
    if p > len(pay):
        return None
    second = names_at(p)
    if second is None:
        return None
    lst, end = second
    if end > len(pay):
        return None
    if any(not (0 <= v < nnames) for v in vals + lst + [cfg]):
        return None
    return {"names": vals, "ref": ref, "cfg": cfg, "list": lst, "end": end}


def locate_class_group_decl(pay, pkg, exp, out=None):
    """`(start, stop)` of a class record's closing group on a payload, from the declaration rule alone, or None.

    Scans every start in `pay` for a group (`class_group_at`) whose dependency packages, `ConfigName`,
    categories and `Within` reference equal the declaration rule (`exp`: `class_group_expect_v`'s `deps`,
    `cfg`, `cats`, `within`), returning the unique span. Two matches are ambiguous and refused (`None`,
    counted in `out["ambiguous"]` when given). This is the census's `declaration-rule` locator without a
    stop from `inventory/class_tail_run.csv`: a rebuilt base's class record has moving boundaries and a
    class the census does not name (`Engine/PathNodeX`) has no recorded span. Measured over the 18 shipped
    packages: all **2,319** Class exports have exactly one matching start, its span equals
    `inventory/class_group_rule.csv` on **2,319 of 2,319** (0 ambiguous, 0 unlocated), and the tail after
    it is a defaults stream on 1,981 and the payload's `00` terminator on 338; the 2026-12-20 rebuilt base
    places the same 2,319 with the same split.
    """
    nnames = len(pkg.names or ())
    want_deps = [str(x).lower() for x in (exp.get("deps") or ())]
    want_cfg = str(exp.get("cfg") or "").lower()
    want_cats = [str(x).lower() for x in (exp.get("cats") or ())]
    want_within = str(exp.get("within") or "").lower()
    hit = None
    for s in range(len(pay)):
        g = class_group_at(pay, s, nnames)
        if g is None:
            continue
        if [pkg.name(v).lower() for v in g["names"]] != want_deps:
            continue
        if pkg.name(g["cfg"]).lower() != want_cfg:
            continue
        if [pkg.name(v).lower() for v in g["list"]] != want_cats:
            continue
        if class_group_ref_name(pkg, g["ref"]).lower() != want_within:
            continue
        if hit is not None:
            if out is not None:
                out["ambiguous"] += 1
            return None
        hit = (s, g["end"])
    return hit


def group_fields_match(pkg, g, exp):
    """Whether a parsed closing group `g` carries `exp`'s dependency packages, `ConfigName`, categories
    and `Within` reference (`class_group_expect_v`'s four fields), compared case-insensitively."""
    return ([pkg.name(v).lower() for v in g["names"]] == [str(x).lower() for x in (exp.get("deps") or ())]
            and pkg.name(g["cfg"]).lower() == str(exp.get("cfg") or "").lower()
            and [pkg.name(v).lower() for v in g["list"]] == [str(x).lower() for x in (exp.get("cats") or ())]
            and class_group_ref_name(pkg, g["ref"]).lower() == str(exp.get("within") or "").lower())


def class_group_pos(pkg, key, pay, exp, delta=0, out=None):
    """`((start, stop), located_by)` of the class record's closing group on `pay`, or `(None, why)`.

    The recorded census span (`inventory/class_group_rule.csv` + `delta`) is tried first and accepted only
    when the group parses there and its record fields equal `exp` (the base System's own declaration rule,
    `class_group_expect_v`). A rebuilt base can have moved the group -- a previous round's closing-group edit,
    an ancestor's front resize, a drop's renumber -- and a class the census does not name has no row at all,
    so a stale or absent span falls through to `locate_class_group_decl` (the declaration-rule scan). On the
    shipped dump the two agree on 2,319 of 2,319 classes (`--base-groups`), so the fast path always answers.
    """
    nnames = len(pkg.names or ())
    pos = class_group_tables().get(key)
    if pos is not None:
        start, stop = pos[0] + delta, pos[1] + delta
        g = parse_class_group(pay, start, stop, nnames)
        if g is not None and group_fields_match(pkg, g, exp):
            return (start, stop), "census"
    hit = locate_class_group_decl(pay, pkg, exp, out=out)
    if hit is None:
        return None, ("ambiguous" if out is not None and out.get("ambiguous") else "unlocated")
    return hit, "declaration-rule"


def class_group_tables():
    """`(package_lower, class_lower) -> (start, stop)` of the class record's closing group.

    Every row of `inventory/class_group_rule.csv` carries its span: 984 from `inventory/class_tail_run.csv`'s
    located rows (`last_unit + 8` .. `block_start`), 673 ones `tools/uscript-classgroup.py` located by the
    class's own `ConfigName`/categories/dependency/`Within` declaration rules at the run's stop, 324 at the
    defaults block start (`defaults-start`) and 338 ending before the payload's `00` terminator
    (`payload-terminator`) -- 2,319 of 2,319 classes (`located_by` column).
    """
    global _GROUP_POS
    if _GROUP_POS is None:
        _GROUP_POS = {}
        cpath = os.path.join(ROOT, "inventory", "class_group_rule.csv")
        if os.path.exists(cpath):
            with open(cpath, newline="", encoding="utf-8") as fh:
                for row in csv.DictReader(fh):
                    try:
                        start = int(row["start"])
                        stop = int(row["stop"])
                    except (TypeError, ValueError):
                        continue
                    if start < stop:
                        _GROUP_POS[(row["package"].lower(), row["class"].lower())] = (start, stop)
    return _GROUP_POS


def class_group_name_index(pkg, st, name):
    """The package's name index for `name`, matched case-insensitively, else appended as `name` spells it.

    The shipped record spells the category and config names in the name table's own case (`hidecategories
    (object)` -> `Object`, `config(tweak_pawns_jaffabase)` -> `Tweak_Pawns_JaffaBase`), so the lookup is
    case-insensitive; a name the table lacks is appended with `NAME_FLAGS` (`st["add_names"]`).
    """
    low = str(name).strip().lower()
    for i, ent in enumerate(pkg.names or ()):
        nm = ent[0] if isinstance(ent, tuple) else ent
        if nm.lower() == low:
            return i
    pkg.names.append((low, NAME_FLAGS if NAME_FLAGS is not None else 0x70010))
    st["add_names"] = st.get("add_names", 0) + 1
    return len(pkg.names) - 1


def class_flag_mod_bases(mods):
    """The base words of a class declaration's modifier tokens (`config(user)` -> `config`), lowercased."""
    return frozenset(str(m).split("(", 1)[0].strip().lower() for m in (mods or ()) if str(m).strip())


def class_flag_expected(mods, ancestors=()):
    """The masked `ClassFlags` bits a declaration's `mods` and its `ancestors` (nearest-first word tuples) give.

    `tools/uscript-classflags.py --census` scores this rule over the corpus (`inventory/class_flags_rule.csv`);
    the writer and the census both call this function, so the rule and its measurement cannot drift.
    """
    own = class_flag_mod_bases(mods)
    out = 0
    for word, bit in CLASS_OWN_BITS.items():
        if word in own:
            out |= bit
    pending = dict(CLASS_INHERITED_BITS)
    for word, (bit, neg) in list(pending.items()):
        if word in own:
            out |= bit
            del pending[word]
        elif neg and neg in own:
            del pending[word]
    for amods in ancestors:
        if not pending:
            break
        aw = class_flag_mod_bases(amods)
        for word, (bit, neg) in list(pending.items()):
            if word in aw:
                out |= bit
                del pending[word]
            elif neg and neg in aw:
                del pending[word]
    return out



def changed_flag_descendants(key, old_mods, new_mods, words=None, sup=None, old_anc=None, new_anc=None,
                             words_new=None, over=None):
    """`{(pkg_lower, class_lower): (old_bits, new_bits)}` for every descendant whose expectation moves.

    An **inherited** word's change on `key` moves every class whose `Super` chain reaches `key` and does not
    spell the word itself -- `class_flag_expected` walks nearest-first, so the two declarations give two
    expectations per descendant. `old_anc`/`new_anc` are the edited class's ancestor word tuples, nearest
    first, when the edit also changes its `extends` base (default: the shipped chain for both); `words_new`
    and `over` are the run's edited declarations and bases (`decl_edit_tables`), so a descendant the same run
    also edits is scored on its new own words and a base change is walked in the new chain. Measured on the
    2,319 classes (`inventory/classes.csv`, `inventory/class_decl_words.csv`): `Engine.Texture`'s
    `safereplace` reaches 11 descendants (4 Engine, 7 Fire), `Engine.TexModifier`'s `noteditinlinenew` one
    (`TexMatrix`) and `GUI.GUI`'s `instanced` 235 (138 GUI, 97 StargateMenus). `plan_class_edits` turns the
    moved rows into the `--flag-cascade` CSV and the packages `tools/build.sh` adds to `--only`;
    `rebuild_package` rewrites each descendant's dword (`docs/COMPILE.md`).
    """
    words = class_flag_tables()[0] if words is None else words
    sup = class_super_map() if sup is None else sup
    wn = words if words_new is None else words_new
    old_m, new_m = tuple(old_mods or ()), tuple(new_mods or ())
    old_tail = list(old_anc) if old_anc is not None else class_ancestor_words(
        key[0], key[1], words=words, sup=sup)
    new_tail = list(new_anc) if new_anc is not None else old_tail
    out = {}
    for other in sorted(set(sup) | set(words) | set(wn)):
        if other == key:
            continue
        old_b = new_b = None
        chain, cur, seen = [], other, {other}
        while len(chain) < 64:
            nxt = sup.get(cur)
            if not nxt or not nxt[1] or nxt in seen:
                break
            seen.add(nxt)
            if nxt == key:
                chain.append(old_m)
                chain.extend(old_tail)
                old_b = class_flag_expected(words.get(other, ()), chain) & CLASS_FLAG_MASK
                break
            chain.append(words.get(nxt, ()))
            cur = nxt
        chain, cur, seen = [], other, {other}
        while len(chain) < 64:
            nxt = over.get(cur) if (over and cur in over) else sup.get(cur)
            if not nxt or not nxt[1] or nxt in seen:
                break
            seen.add(nxt)
            if nxt == key:
                chain.append(new_m)
                chain.extend(new_tail)
                new_b = class_flag_expected(wn.get(other, ()), chain) & CLASS_FLAG_MASK
                break
            chain.append(wn.get(nxt, ()))
            cur = nxt
        if old_b is None and new_b is None:
            continue
        if old_b is None:
            old_b = class_flag_expected(words.get(other, ()), class_ancestor_words(
                other[0], other[1], words=words, sup=sup)) & CLASS_FLAG_MASK
        if new_b is None:
            new_b = class_flag_expected(
                wn.get(other, ()),
                [wn.get(a, ()) for a in ancestor_keys_v(other, sup, over)]) & CLASS_FLAG_MASK
        if old_b != new_b:
            out[other] = (old_b, new_b)
    return out


_CLASS_FLAG_WORDS = None
_CLASS_FLAG_POS = None
_CLASS_SUPER = None


def class_flag_tables():
    """`(words, positions)` from `inventory/class_decl_words.csv`: mods per class and its flags dword offset."""
    global _CLASS_FLAG_WORDS, _CLASS_FLAG_POS
    if _CLASS_FLAG_WORDS is None:
        _CLASS_FLAG_WORDS, _CLASS_FLAG_POS = {}, {}
        cpath = os.path.join(ROOT, "inventory", "class_decl_words.csv")
        if os.path.exists(cpath):
            with open(cpath, newline="", encoding="utf-8") as fh:
                for row in csv.DictReader(fh):
                    key = (row["package"].lower(), row["class"].lower())
                    _CLASS_FLAG_WORDS[key] = tuple(w for w in (row.get("mods") or "").split() if w)
                    if row.get("flags_pos") not in ("", None):
                        _CLASS_FLAG_POS[key] = int(row["flags_pos"])
    return _CLASS_FLAG_WORDS, _CLASS_FLAG_POS


def class_super_map():
    """`(package, class) -> (super_package, super_class)` lowercased, from `inventory/classes.csv`."""
    global _CLASS_SUPER
    if _CLASS_SUPER is None:
        _CLASS_SUPER = {}
        cpath = os.path.join(ROOT, "inventory", "classes.csv")
        if os.path.exists(cpath):
            with open(cpath, newline="", encoding="utf-8") as fh:
                for row in csv.DictReader(fh):
                    _CLASS_SUPER[(row["package"].lower(), row["class"].lower())] = (
                        (row.get("package_of_super") or "").lower(), (row.get("super") or "").lower())
    return _CLASS_SUPER


def class_ancestor_words(pkg_name, cls_name, words=None, sup=None, cap=64):
    """The ancestor classes' modifier tuples, nearest first, walking `classes.csv`'s super up to its end."""
    words = class_flag_tables()[0] if words is None else words
    sup = class_super_map() if sup is None else sup
    out, cur = [], (pkg_name.lower(), cls_name.lower())
    seen = {cur}
    while len(out) < cap:
        nxt = sup.get(cur)
        if not nxt or not nxt[1] or nxt in seen:
            break
        seen.add(nxt)
        out.append(words.get(nxt, ()))
        cur = nxt
    return out


def class_declaration(text):
    """`(name, base, within, mods, span)` for a class text's `class ...;` declaration, or None.

    `mods` is the set of normalised modifier tokens between `extends`/`within` and the `;` (a word with its
    parenthesised argument kept, e.g. `config(engine)`), read from the active text with comments and strings
    blanked (`ffr.live_text` + the lexer), so a commented `// abstract` is not a modifier. `span` is the
    declaration's `(start, end)` char span, excluded from the edit canon when a modifier word compiles.
    """
    live = ffr.live_text(text)
    lx = _module("uscript_lex", "uscript-lex.py")
    toks, bad = lx.lex(live)
    if bad is not None:
        raise ValueError("the lexer could not classify the byte at %d" % bad)
    code = [(k, s, e) for k, s, e in toks if k not in ("space", "comment", "string")]
    for i, (k, s, e) in enumerate(code):
        if k != "keyword" or live[s:e].lower() != "class":
            continue
        if i + 1 >= len(code) or code[i + 1][0] != "ident":
            continue
        name = live[code[i + 1][1]:code[i + 1][2]]
        base = within = ""
        mods, j, end = set(), i + 2, None
        while j < len(code):
            kk, ss, ee = code[j]
            tok = live[ss:ee]
            low = tok.lower()
            if kk == "op" and tok == ";":
                end = ee
                break
            if kk == "keyword" and low == "extends" and j + 1 < len(code):
                base = live[code[j + 1][1]:code[j + 1][2]]
                j += 2
                continue
            if kk == "keyword" and low == "within" and j + 1 < len(code):
                within = live[code[j + 1][1]:code[j + 1][2]]
                j += 2
                continue
            if kk in ("keyword", "ident"):
                if j + 1 < len(code) and live[code[j + 1][1]:code[j + 1][2]] == "(":
                    depth, stop = 0, j + 1
                    while stop < len(code):
                        t = live[code[stop][1]:code[stop][2]]
                        if t == "(":
                            depth += 1
                        elif t == ")":
                            depth -= 1
                            if depth == 0:
                                stop += 1
                                break
                        stop += 1
                    endtok = code[stop - 1][2] if stop - 1 >= j else ee
                    mods.add(re.sub(r"\s+", "", live[ss:endtok]).lower())
                    j = max(stop, j + 1)
                    continue
                mods.add(low)
                j += 1
                continue
            j += 1
        if end is None:
            continue
        return name, base, within, mods, (s, end)
    return None


_FLAG_CASCADE = None                 # {(pkg_lower, class_lower): (old_bits, new_bits)} from --flag-cascade CSV
_RENAME_CASCADE = None               # {pkg_lower: [(old, new), ...]} from --rename-cascade CSV
_CONST_CASCADE = None                # {(pkg_lower, class_lower, const_lower, kind): (old, new)} from
                                     # --const-cascade CSV: a changed const's descendant mentions


def load_flag_cascade(path):
    """`{(pkg_lower, class_lower): (old_bits, new_bits)}` from a `--flag-cascade-plan` CSV, or `{}`."""
    rows = {}
    if not path:
        return rows
    with open(path, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if not r.get("class"):
                continue
            rows[(r["package"].lower(), r["class"].lower())] = (int(r["old_bits"], 0), int(r["new_bits"], 0))
    return rows


_DECL_EDITS = None                   # {(pkg_lower, class_lower): (words, within, base, own_path)} from
                                     # --decl-edits CSV: every --edit spec's new declaration fields


def load_decl_edits(path):
    """`{(pkg_lower, class_lower): (words_tuple, within, (base_pkg, base_cls), own_path)}`, or `{}`."""
    rows = {}
    if not path:
        return rows
    with open(path, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if not r.get("class"):
                continue
            key = (r["package"].lower(), r["class"].lower())
            base = ((r.get("base_package") or "").lower(), (r.get("base_class") or "").lower())
            rows[key] = (tuple((r.get("words") or "").split()), (r.get("within") or "").strip(),
                         base, (r.get("own_path") or "").strip().lower() == "yes")
    return rows


def decl_edit_tables(words, withins, sup):
    """`(words_full, withins_full, over)` with the run's edited declarations (`_DECL_EDITS`) substituted.

    `over` maps every edited class to its new base key; `words_full`/`withins_full` carry every edited
    class's new declaration, so a writer computing an edited class's expectation reads the ancestor chain
    as the run leaves it (`apply_class_flag_edits`, `apply_class_group_edits`).
    """
    if not _DECL_EDITS:
        return words, dict(withins or {}), {}
    wf = dict(words)
    wif = dict(withins or {})
    over = {}
    for k, (w, wi, base, _own) in _DECL_EDITS.items():
        wf[k] = w
        wif[k] = wi
        over[k] = base
    return wf, wif, over


def load_rename_cascade(path):
    """`{package_lower: [(old, new, role, owner, mode), ...]}` from a `--rename-cascade-plan` CSV, or `{}`."""

    rows = {}
    if not path:
        return rows
    with open(path, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if not r.get("old"):
                continue
            role = "owner" if (r.get("owner") or "").lower() == r["package"].lower() else "importer"
            mode = (r.get("mode") or "inplace").lower()
            rows.setdefault(r["package"].lower(), []).append(
                (r["old"], r["new"], role, r.get("owner") or "", mode))
    return rows


def _write_rename_rows(path, rows):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["package", "owner", "old", "new", "texts", "mode"])
        for row in rows:
            w.writerow(list(row))


def split_import_name_sites(pk, owner_low, k, class_rows, psites, tsites, groups):
    """`(class_refs, unrelated)`: the sites naming name index `k` in one importer package.

    A site that names the imported **class** is either a class import row's `name` (the row that
    imports the class itself, or a duplicate class import) or another import row's `class` field whose
    `class_package` is the owner package -- an imported object whose class is the renamed class. Every
    other site is an unrelated identifier that happens to share the spelling: another import row's
    `name` (a property or object named the same), an export's name, a property Category, a closing-group
    package/category/config, a defaults tag or a stored-script name operand. `collect_name_sites` keys
    sites from tables, payloads and groups; this split is the rule a class rename needs.
    """
    class_refs = 0
    unrelated = collections.Counter()
    class_rows = set(class_rows)
    for j, im in enumerate(pk.imports or ()):
        for fld in ("name", "class", "class_package"):
            if im.get(fld) != k:
                continue
            if fld == "name":
                if j in class_rows:
                    class_refs += 1
                else:
                    unrelated["import.name(%s)" % pk.name(im["class"])] += 1
            elif fld == "class":
                if pk.name(im["class_package"]).lower() == owner_low:
                    class_refs += 1
                else:
                    unrelated["import.class(%s)" % pk.name(im["class_package"]).lower()] += 1
            else:
                unrelated["import.class_package"] += 1
    for lst in psites.values():
        for _o, v, kind in lst:
            if v == k:
                unrelated["payload:" + kind] += 1
    for (_s, _e, g) in groups.values():
        if k in list(g.get("names") or ()) + list(g.get("list") or ()) + [g.get("cfg")]:
            unrelated["class-group"] += 1
    for rec, fld in tsites:
        if rec[fld] != k:
            continue
        if "offset" in rec:
            unrelated["export." + fld] += 1
        elif "class" in rec and "class_package" in rec:
            pass                                   # an import row, counted above
        else:
            unrelated["table." + fld] += 1
    return class_refs, unrelated


def _pkg_name_sites(pkg):
    """`collect_name_sites(pkg, ...)` with its export kinds and blobs, computed once per loaded Package.

    `collect_name_sites` is read-only over the package, so the planner reuses it across every rename
    target that imports from the same package instead of building 17,980 payload blobs per target.
    """
    cached = getattr(pkg, "_name_sites_cache", None)
    if cached is None:
        kinds = {i + 1: pkg.class_name_of(e) for i, e in enumerate(pkg.exports)}
        blobs = {e["index"]: pkg.data[e["offset"]:e["offset"] + e["size"]] for e in pkg.exports}
        cached = collect_name_sites(pkg, kinds, blobs)
        pkg._name_sites_cache = cached
    return cached


def load_const_cascade(path):
    """`{(package_lower, class_lower, const_lower, kind): (old_value, new_value)}` from a const-cascade CSV."""
    out = {}
    if not path:
        return out
    with open(path, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            key = ((r.get("package") or "").strip().lower(), (r.get("class") or "").strip().lower(),
                   (r.get("const") or "").strip().lower(), (r.get("kind") or "").strip().lower())
            if key[0] and key[1] and key[2]:
                out[key] = (r.get("old_value") or "", r.get("new_value") or "")
    return out


def _const_mention_spans(text):
    """`(var_spans, sig_spans, mem_spans, const_spans)` of a mentioner class text's declarations."""
    try:
        v = [d.get("span") for d in uv.parse_class_vars(text, masked=uv.active_arms(text))[0] if d.get("span")]
    except (ValueError, IndexError):
        v = []
    s_ = _const_sig_spans(text)
    try:
        m = [mm["span"] for sd_ in ust.parse_struct_decls(text)
             for mm in sd_.get("members", ()) if mm.get("span")]
    except (ValueError, IndexError, AttributeError):
        m = []
    c = uc.const_spans(hr.compiler_text(text))
    return v, s_, m, c


def _const_mention_kinds(text, nm_lower):
    """`Counter` of each mention site of `nm_lower` in `text`: `body`, `var_dim`, `sig_dim`, `struct_dim`."""
    v, s_, m, c = _const_mention_spans(text)
    pat = _const_word_re(nm_lower)
    kinds = collections.Counter()
    for mt in pat.finditer(text):
        a, b = mt.start(), mt.end()
        if any(s0 <= a and b <= e0 for s0, e0 in v):
            kinds["var_dim"] += 1
        elif any(s0 <= a and b <= e0 for s0, e0 in s_):
            kinds["sig_dim"] += 1
        elif any(s0 <= a and b <= e0 for s0, e0 in m):
            kinds["struct_dim"] += 1
        elif any(s0 <= a and b <= e0 for s0, e0 in c):
            kinds["const_value"] += 1
        else:
            kinds["body"] += 1
    return kinds


CONST_CASCADE_COLUMNS = ["package", "class", "const", "kind", "old_value", "new_value"]


def plan_const_cascade(specs, system=None, out=None):
    """`(packages, rows)` for `PACKAGE/CLASS=FILE` edits that change a class's `const` value.

    The edited package's own bodies are recompiled from the tree, so its own uses follow the new value (its
    class-level `var` and parameter/local dimensions are rewritten by `apply_const_edits`). A **descendant**
    class -- in the edited package or another -- whose chain resolves the const to the edited class
    (`_const_nearest_declarer`) still spells the old value in its own body: the packages those classes sit
    in are the cascade, and `tools/build.sh` adds them to `--only` so stage 5 recompiles their bodies against
    the edited tree and stage 6 writes them from the emitter's output (`--const-cascade` admits the mention in
    `_const_admissible`). Each row is `(package, class, const, kind, old_value, new_value)` with `kind`
    `body` (the emitter compiles it) or `var_dim` (a class-level `var`'s `[CONST]` dimension, rewritten by the
    writer's `--const-cascade` pass); a `sig_dim`/`struct_dim`/`const_value` mention is `refused` and stays
    refused by name. An edit that keeps the const's value, or gives it a non-literal, has no cascade.
    """
    rows, pkgs = [], []
    edits = []
    for spec in specs:
        if "=" not in spec or "/" not in spec.split("=", 1)[0]:
            continue
        dest, fname = spec.split("=", 1)
        pkg, cls = dest.split("/", 1)
        edits.append((pkg, cls, fname))
    if not edits:
        if out:
            os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
            with open(out, "w", newline="", encoding="utf-8") as fh:
                csv.writer(fh, lineterminator="\n").writerow(CONST_CASCADE_COLUMNS)
        return [], []
    if not system or not os.path.isdir(system):
        raise ValueError("a const cascade needs the System directory (--dump)")
    idx = _const_sys_index(system)
    for pkg, cls, fname in edits:
        try:
            ownf = next((f for f in sorted(idx["pkg"]) if f[:-2].lower() == pkg.lower()), None)
            if ownf is None:
                continue
            with open(fname, "r", encoding="latin-1", newline="") as fh:
                new_text = hr.compiler_text(fh.read())
        except OSError:
            continue
        old_text = idx["texts"].get((ownf, cls.lower()))
        if old_text is None:
            continue
        o_map = {d["name"].lower(): d for d in uc.parse_const_decls(old_text)}
        n_map = {d["name"].lower(): d for d in uc.parse_const_decls(new_text)}
        for nm in sorted(set(o_map) & set(n_map)):
            a, b = o_map[nm], n_map[nm]
            if a["value"] == b["value"] or uc.literal_kind(b["value"]) is None:
                continue
            cands = [(f0, c0.lower(), c0)
                     for f0, c0 in _const_other_mentions(system, nm, os.path.join(system, ownf))]
            for (f2, c2) in sorted(idx["texts"]):
                if f2 == ownf and c2 != cls.lower() \
                        and _const_word_re(nm).search(idx["texts"][(f2, c2)]) \
                        and nm not in idx["decls"].get((f2, c2), ()):
                    cands.append((f2, c2, idx["cnames"][(f2, c2)]))
            for f0, cl, c0 in cands:
                nd = _const_nearest_declarer(system, f0, cl, nm)
                if nd is None or nd[0] != ownf or nd[1] != cls.lower():
                    continue
                kk = _const_mention_kinds(idx["texts"][(f0, cl)], nm)
                if kk.get("struct_dim") or kk.get("sig_dim") or kk.get("const_value"):
                    kind = "refused"
                elif kk.get("var_dim"):
                    kind = "var_dim"
                else:
                    kind = "body"
                rows.append((f0, c0, nm, kind, a["value"], b["value"]))
                stem = f0[:-2] if f0.lower().endswith(".u") else f0
                if kind != "refused" and f0 != ownf and stem not in pkgs:
                    pkgs.append(stem)
    if out:
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        with open(out, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(CONST_CASCADE_COLUMNS)
            for r in rows:
                w.writerow(list(r))
    return pkgs, rows


def plan_rename_cascade(specs, system=None, out=None):
    """`(packages, rows)` for `PACKAGE/CLASS=FILE` edits that rename a class another package imports.

    A class rename is the declaration's own name (`class Old` -> `class New`). Another package that
    imports the class names the old spelling in its own name table through an import row (`Class` whose
    owner package is the class's). When every site naming that table entry is a **class reference**
    (`split_import_name_sites`: the class import row and other import rows whose `class` is the renamed
    class), the rename is written into the importer **in place**: `apply_import_renames` replaces the
    entry's string and every index stands, so a rename back is the shipped file byte for byte. When the
    table also names an unrelated identifier with the same spelling (`import.name` of an object of another
    class, an export's name, a Category, a closing-group value, a defaults tag, a script operand) and the
    importer's class texts do not spell the old identifier (`named` is empty), the rename is **appended**:
    a new entry is written (or the one already holding the new spelling reused) and only the class
    references move to it, leaving the old entry for the unrelated sites. A double-quoted string literal
    naming the class is left untouched, never a blocker: a compiler leaves strings alone and the shipped
    strings live in the script bytes (a `str` operand), not in the name table. The **owner's** own other
    class texts are rewritten at stage 6 when they spell the identifier; the owner row is
    `(package == owner)` and its `texts` column is the count of texts rewritten. Rows are
    `(package, owner, old, new, texts, mode)` with `mode` `owner`, `inplace` or `append`; `packages` are
    the importers and any owner whose own texts are rewritten.
    """
    rows, pkgs = [], []
    renames = []
    for spec in specs:
        if "=" not in spec or "/" not in spec.split("=", 1)[0]:
            raise ValueError("--rename-cascade-plan takes PACKAGE/CLASS=FILE, got %r" % (spec,))
        dest, fname = spec.split("=", 1)
        pkg, cls = dest.split("/", 1)
        cd = _edit_declaration(fname)
        if not cd[0] or (cd[0] or "").lower() == cls.lower():
            continue
        renames.append((pkg, cls, cd[0]))
    if not renames:
        if out:
            _write_rename_rows(out, rows)
        return [], []
    if not system or not os.path.isdir(system):
        raise ValueError("a class rename cascade needs the System directory (--dump)")
    loaded = {}
    for pkgname, cls, newname in renames:
        probs = []
        low_owner = pkgname.lower()
        ownf = next((f for f in sorted(os.listdir(system))
                     if f.lower().endswith(".u") and f[:-2].lower() == low_owner), None)
        if ownf is None:
            probs.append("%s: the System directory carries no %s.u" % (pkgname, pkgname))
        else:
            opk = loaded.get(ownf[:-2])
            if opk is None:
                opk = Package(os.path.join(system, ownf))
                opk.read_names()
                opk.read_imports()
                opk.read_exports()
                loaded[ownf[:-2]] = opk
            pat_o = re.compile(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(cls), re.I)
            named_own = []
            for c, v in _pkg_class_texts(opk).items():
                if c.lower() == cls.lower():
                    continue
                tx = v[0] if isinstance(v, (tuple, list)) else v
                if not tx or not pat_o.search(tx):
                    continue
                try:
                    _nn, rep = rewrite_rename_text(tx, [(cls, newname)])
                except ValueError as exc:
                    probs.append("%s: %s's text %s" % (pkgname, c, exc))
                    continue
                if rep:
                    named_own.append(c)
            if named_own:
                # The owner's own other class texts are rewritten at stage 6 (`apply_import_text_rewrites`
                # with the owner role); row package == owner marks it.
                rows.append((pkgname, pkgname, cls, newname, len(named_own), "owner"))
                if pkgname not in pkgs:
                    pkgs.append(pkgname)
        for f in sorted(os.listdir(system)):
            if not f.lower().endswith(".u"):
                continue
            pn = f[:-2]
            if pn.lower() == low_owner:
                continue
            pk = loaded.get(pn)
            if pk is None:
                pk = Package(os.path.join(system, f))
                pk.read_names()
                pk.read_imports()
                pk.read_exports()
                loaded[pn] = pk
            hits = []
            for i, im in enumerate(pk.imports or ()):
                if pk.name(im["class"]) != "Class":
                    continue
                if (pk.owner_of(-(i + 1)) or "").lower() != low_owner:
                    continue
                if pk.name(im["name"]).lower() == cls.lower():
                    hits.append(i)
            if not hits:
                continue
            if len(hits) != 1:
                probs.append("%s imports %s in %d rows" % (pn, cls, len(hits)))
                continue
            named = []
            for c, v in _pkg_class_texts(pk).items():
                tx = v[0] if isinstance(v, (tuple, list)) else v
                if not tx or not pat_o.search(tx):
                    continue
                try:
                    _new, rep = rewrite_rename_text(tx, [(cls, newname)])
                except ValueError as exc:
                    probs.append("%s: %s's text %s" % (pn, c, exc))
                    continue
                if rep:
                    named.append(c)
            psites, tsites, groups, unread = _pkg_name_sites(pk)
            k = pk.imports[hits[0]]["name"]
            if unread:
                probs.append("%s: the name-site walk left %d region(s) unread" % (pn, sum(unread.values())))
                continue
            class_refs, unrelated = split_import_name_sites(pk, low_owner, k, hits, psites, tsites, groups)
            if class_refs == 0:
                probs.append("%s: name index %d (%r) is named by no class reference" % (pn, k, cls))
                continue
            new_held = any(pk.name(i).lower() == newname.lower() for i in range(len(pk.names or [])))
            mode = "append" if (unrelated or new_held) else "inplace"
            rows.append((pn, pkgname, pk.name(k), newname, len(named), mode))
            if pn not in pkgs:
                pkgs.append(pn)
        if probs:
            raise ValueError("the rename cascade is refused: " + "; ".join(probs))
    if out:
        _write_rename_rows(out, rows)
    return pkgs, rows


def _edit_declaration(fname):
    with open(fname, "rb") as fh:
        raw = fh.read()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    cd = class_declaration(text)
    if cd is None:
        raise ValueError("%s: no class declaration in the edit file" % fname)
    return cd


def base_class_words(pk, cls):
    """`(mods, within, base)` for the class's own text in a loaded package, or None.

    The shipped census (`inventory/class_decl_words.csv`) is keyed by the shipped class names, so a
    class a rebuilt System carries under another name -- a class the last edit renamed
    (`Engine.PathNode` -> `PathNodeX`) -- has no census row. Its old declaration is in the base
    package's own `ScriptText`, and reading it there is the same `class_declaration` rule the census
    applies to the shipped packages.
    """
    for c, v in _pkg_class_texts(pk).items():
        if c.lower() != cls.lower():
            continue
        tx = v[0] if isinstance(v, (tuple, list)) else v
        cd = class_declaration(tx) if tx else None
        if cd is None:
            return None
        return tuple(sorted(cd[3])), (cd[2] or "").strip(), (cd[1] or "").strip()
    return None


def _system_class_words(system, pkg, cls):
    """`base_class_words` for the base System directory's own `pkg.u`, or None when it is absent."""
    try:
        own = next((f for f in sorted(os.listdir(system))
                    if f.lower().endswith(".u") and f[:-2].lower() == pkg.lower()), None)
    except OSError:
        return None
    if own is None:
        return None
    pk = Package(os.path.join(system, own))
    pk.read_names()
    pk.read_imports()
    pk.read_exports()
    return base_class_words(pk, cls)


def _resolve_base_sup(index, bases, by_name):
    """`{key: (pkg_lower, base_lower)}` for every base class, from the base System's own declarations.

    The base package wins when it declares the base class itself; otherwise the one package of the base
    System that declares it (two packages carrying the name is refused as an empty base, the same rule
    `class_base_key` applies over `inventory/classes.csv`).
    """
    sup = {}
    for key, base in bases.items():
        low = (base or "").strip().rsplit(".", 1)[-1].lower()
        if not low:
            sup[key] = ("", "")
        elif (key[0], low) in index:
            sup[key] = (key[0], low)
        else:
            cands = by_name.get(low) or []
            sup[key] = (cands[0], low) if len(cands) == 1 else ("", "")
    return sup


_BASE_STATE = None


def _system_class_state(system):
    """`(words, withins, sup, canon)` read from the base System's own class texts, or None.

    The planning diff's old state is the tree being edited, not the shipped census: on the shipped dump
    the two agree on all 2,319 classes (words, within and super), but a rebuilt base carries classes the
    census does not name -- a class a previous edit renamed, `Engine.PathNodeX` -- and its descendants'
    `Super` names that class. The census chain then walks the shipped spelling instead of the class being
    edited, so a modifier-word change on the renamed class plans no descendant cascade and the writer
    refuses its own `ClassFlags` dword as unlocated.
    """
    global _BASE_STATE
    if not system or not os.path.isdir(system):
        return None
    apath = os.path.abspath(system)
    if _BASE_STATE is not None and _BASE_STATE[0] == apath:
        return _BASE_STATE[1]
    words, withins, bases, canon = {}, {}, {}, {}
    index, by_name = set(), collections.defaultdict(list)
    for f in sorted(os.listdir(system)):
        if not f.lower().endswith(".u"):
            continue
        pn = f[:-2]
        try:
            pk = Package(os.path.join(system, f))
            pk.read_names()
            pk.read_imports()
            pk.read_exports()
            texts = _pkg_class_texts(pk)
        except (OSError, ValueError, IndexError, struct.error):
            return None
        canon[pn.lower()] = pn
        for c, v in texts.items():
            tx = v[0] if isinstance(v, (tuple, list)) else v
            key = (pn.lower(), c.lower())
            index.add(key)
            by_name[c.lower()].append(pn.lower())
            try:
                cd = class_declaration(tx) if tx else None
            except ValueError:
                cd = None
            if cd is None:
                continue
            words[key] = tuple(sorted(cd[3]))
            withins[key] = (cd[2] or "").strip()
            bases[key] = (cd[1] or "").strip()
    if not words:
        return None
    state = (words, withins, _resolve_base_sup(index, bases, by_name), canon)
    _BASE_STATE = (apath, state)
    return state


_SYS_MEMBERS = None
_SYS_TEXTS = None


def _system_class_members(system):
    """`{(pkg_lower, cls_lower): frozenset(member names lowercased)}` from the base System's own exports.

    A class's own members are the `Function` and `*Property` exports `sd.owner_class` places inside its
    `Class` export (a state's functions belong to the class they sit in). Read for the base-drop check: a
    base change (`class UdpLink extends InternetLink` -> `extends Actor`) leaves the ancestors the new chain
    no longer reaches behind, and their members are then declared by no ancestor of the class or its
    descendants.
    """
    global _SYS_MEMBERS
    if not system or not os.path.isdir(system):
        return {}
    apath = os.path.abspath(system)
    if _SYS_MEMBERS is not None and _SYS_MEMBERS[0] == apath:
        return _SYS_MEMBERS[1]
    out = {}
    for f in sorted(os.listdir(system)):
        if not f.lower().endswith(".u"):
            continue
        pn = f[:-2].lower()
        try:
            pk = Package(os.path.join(system, f))
            pk.read_names()
            pk.read_imports()
            pk.read_exports()
            kinds = {i + 1: pk.class_name_of(e) for i, e in enumerate(pk.exports)}
            names = {i + 1: pk.name(e["name"]) for i, e in enumerate(pk.exports)}
            for i, e in enumerate(pk.exports):
                kind = kinds.get(i + 1) or ""
                if kind != "Function" and not kind.endswith("Property"):
                    continue
                if e["outer"] <= 0:
                    continue
                cls = sd.owner_class(pk.exports, kinds, names, e["outer"])
                out.setdefault((pn, cls.lower()), set()).add(pk.name(e["name"]).lower())
        except (OSError, ValueError, IndexError, struct.error):
            continue
    out = {k: frozenset(v) for k, v in out.items()}
    _SYS_MEMBERS = (apath, out)
    return out


def _system_class_texts(system):
    """`{(pkg_lower, cls_lower): text}` from the base System's own class `ScriptText` payloads."""
    global _SYS_TEXTS
    if not system or not os.path.isdir(system):
        return {}
    apath = os.path.abspath(system)
    if _SYS_TEXTS is not None and _SYS_TEXTS[0] == apath:
        return _SYS_TEXTS[1]
    out = {}
    for f in sorted(os.listdir(system)):
        if not f.lower().endswith(".u"):
            continue
        pn = f[:-2].lower()
        try:
            pk = Package(os.path.join(system, f))
            pk.read_names()
            pk.read_imports()
            pk.read_exports()
            texts = _pkg_class_texts(pk)
        except (OSError, ValueError, IndexError, struct.error):
            continue
        for c, v in texts.items():
            tx = v[0] if isinstance(v, (tuple, list)) else v
            if tx:
                out[(pn, c.lower())] = tx
    _SYS_TEXTS = (apath, out)
    return out


def _names_spelled(lexer, text, wanted):
    """The names of `wanted` (lowercased) the class text spells as an identifier or keyword."""
    masked = active_arms(text)
    toks, bad = lexer.lex(masked)
    if bad is not None:
        return set()
    hit = set()
    for kind, s, e in toks:
        if kind not in ("ident", "keyword"):
            continue
        nm = masked[s:e].lower()
        if nm in wanted:
            hit.add(nm)
    return hit


def base_drop_dependents(over, sup, members, texts, edited=None):
    """`[(pkg, class, name, lost_pkg, lost_class)]` for a base change that drops a declaration it is spelled by.

    A base change (`class UdpLink extends InternetLink` -> `extends Actor`) leaves behind the ancestors the
    new chain no longer reaches (`InternetLink`), whose members then belong to no ancestor of the class or of
    its descendants. A descendant body that spells one stops compiling -- `UdpGamespyUplink.ParseQuery` calls
    `ParseNextQuery` -- and the emitter refuses it, which stage 6 reports as `no emitted body for ...`. This
    scores the drop from the packages' own exports and the class texts, and keeps a name only when **no**
    ancestor of the dependent's new chain declares it (so a name another base re-declares is not a drop).
    """
    lexer = _module("uscript-lex", "uscript-lex.py")
    over = over or {}
    edited = set(edited or over)
    rows = []
    for ek in sorted(edited):
        old_chain = [ek] + ancestor_keys_v(ek, sup)
        new_chain = [ek] + ancestor_keys_v(ek, sup, over)
        lost = [k for k in old_chain if k not in new_chain]
        if not lost:
            continue
        lost_names = {}
        for lk in lost:
            for nm in members.get(lk, ()):
                lost_names.setdefault(nm, lk)
        if not lost_names:
            continue
        for dkey in sorted(sup):
            if ek not in ([dkey] + ancestor_keys_v(dkey, sup, over)):
                continue
            new_names = set()
            for a in [dkey] + ancestor_keys_v(dkey, sup, over):
                new_names |= members.get(a, frozenset())
            cands = set(lost_names) - new_names
            if not cands:
                continue
            tx = texts.get(dkey)
            if not tx:
                continue
            for nm in sorted(_names_spelled(lexer, tx, cands)):
                lp, lc = lost_names[nm]
                rows.append((dkey[0], dkey[1], nm, lp, lc))
    return sorted(set(rows))


def base_state_report(system):
    """Compare `_system_class_state` with the shipped census tables; exit 0 when the shared classes agree.

    On the shipped dump the two are the same measurement (2,319 shared classes, 0 differing words, within or
    super), which is why the base-derived old state changes no plan there; on a rebuilt base the census-only
    and base-only rows name what a previous edit renamed.
    """
    st = _system_class_state(system)
    if st is None:
        print("FAIL uscript-package: --base-state could not read %s" % system)
        return 1
    words, withins, sup, _canon = st
    cw, _cp = class_flag_tables()
    cwi = class_withins()
    cs = class_super_map()
    shared = sorted(set(words) & set(cw))
    dw = [k for k in shared if tuple(sorted(words.get(k) or ())) != tuple(sorted(cw.get(k) or ()))]
    dwithin = [k for k in sorted(set(withins) & set(cwi))
               if (withins.get(k) or "").strip().lower() != (cwi.get(k) or "").strip().lower()]
    dsup = [k for k in sorted(set(sup) & set(cs))
            if (sup[k][0] or "").lower() != (cs[k][0] or "").lower()
            or (sup[k][1] or "").lower() != (cs[k][1] or "").lower()]
    base_only = sorted(set(words) - set(cw))
    census_only = sorted(set(cw) - set(words))
    print("base-state: %d classes, %d shared with inventory/class_decl_words.csv, %d base-only, %d census-only"
          % (len(words), len(shared), len(base_only), len(census_only)))
    print("  words differ %d, within differ %d, super differ %d" % (len(dw), len(dwithin), len(dsup)))
    for k in base_only[:8]:
        print("  base-only %s.%s" % k)
    for k in census_only[:8]:
        print("  census-only %s.%s" % k)
    for lbl, rows in (("words", dw), ("within", dwithin), ("super", dsup)):
        for k in rows[:8]:
            print("  %s differ %s.%s" % (lbl, k[0], k[1]))
    return 0 if not (dw or dwithin or dsup) else 1


def base_groups_report(system):
    """Locate every Class export's closing group on `system` by the declaration rule (`--base-groups SYSTEM`).

    For each package's `Class` exports this runs `locate_class_group_decl` against the base System's own
    declaration state (`_system_class_state`) and reports the located/ambiguous/unlocated counts, the tail
    after each located group (a defaults stream or the payload's `00` terminator), and -- for a class the
    shipped `inventory/class_group_rule.csv` also carries -- whether the span equals the census row. On the
    shipped dump every class agrees (the scan reproduces the census locator without its recorded stops); on
    a rebuilt base the census rows that moved or were renamed are reported instead of failing.
    """
    state = _system_class_state(system)
    if state is None:
        print("FAIL uscript-package: --base-groups could not read %s" % system)
        return 1
    words, withins, sup, _canon = state
    census = class_group_tables()
    stats = collections.Counter()
    rows = []
    try:
        files = sorted(f for f in os.listdir(system) if f.lower().endswith(".u"))
    except OSError:
        print("FAIL uscript-package: --base-groups could not list %s" % system)
        return 1
    for fn in files:
        pk = Package(os.path.join(system, fn))
        pk.read_names()
        pk.read_imports()
        pk.read_exports()
        for e in pk.exports:
            if pk.class_name_of(e) != "Class":
                continue
            cls = pk.name(e["name"])
            key = (fn[:-2].lower(), cls.lower())
            pay = pk.data[e["offset"]:e["offset"] + e["size"]]
            exp = class_group_expect_v(key, words=words, withins=withins, sup=sup)
            _out = collections.Counter()
            pos = locate_class_group_decl(pay, pk, exp, out=_out)
            stats["classes"] += 1
            if pos is None:
                stats["ambiguous" if _out["ambiguous"] else "unlocated"] += 1
                if len(rows) < 12:
                    rows.append("unlocated %s.%s" % (fn[:-2], cls))
                continue
            stats["located"] += 1
            tail = pay[pos[1]:]
            stats["tail-term" if tail in (b"", b"\x00") else "tail-block"] += 1
            cp = census.get(key)
            if cp is None:
                stats["census-absent"] += 1
            elif cp == pos:
                stats["census-agree"] += 1
            else:
                stats["census-differ"] += 1
                if len(rows) < 12:
                    rows.append("differ %s.%s %r vs census %r" % (fn[:-2], cls, pos, cp))
    print("base-groups: %(classes)d classes: %(located)d located, %(unlocated)d unlocated, "
          "%(ambiguous)d ambiguous; tail %(tail-block)d defaults-stream + %(tail-term)d terminator; "
          "census %(census-agree)d agree, %(census-differ)d differ, %(census-absent)d not in census"
          % {"classes": stats["classes"], "located": stats["located"], "unlocated": stats["unlocated"],
             "ambiguous": stats["ambiguous"], "tail-block": stats["tail-block"],
             "tail-term": stats["tail-term"], "census-agree": stats["census-agree"],
             "census-differ": stats["census-differ"], "census-absent": stats["census-absent"]})
    for r in rows:
        print("  " + r)
    return 0 if stats["unlocated"] == 0 and stats["ambiguous"] == 0 else 1


def _edited_chain(specs, words=None, withins=None, sup=None, pkgs_map=None, system=None, base_words=None):
    """`(over_sup, words_v, withins_v, keys, super_rows)` for `[PACKAGE/CLASS=FILE]` edit specs.

    An edited class the shipped census does not name (`inventory/class_decl_words.csv`) is read from
    the base System's own package text (`base_class_words`) when `system` is given, so a rename back
    on a rebuilt tree plans like a rename of a shipped class; `base_words` injects the same tuple for
    `--check`. When the plan is given a `--dump` System the old state is that System's own class
    texts (`_system_class_state`), so a rebuilt base's renamed classes are in the descendant chain;
    on the shipped dump it equals the census.
    """
    words = class_flag_tables()[0] if words is None else words
    withins = class_withins() if withins is None else withins
    sup = class_super_map() if sup is None else sup
    pkgs_map = class_name_packages() if pkgs_map is None else pkgs_map
    over_sup, words_v, withins_v, super_rows, keys = {}, {}, {}, [], {}
    for spec in specs:
        if "=" not in spec or "/" not in spec.split("=", 1)[0]:
            raise ValueError("--flag-cascade-plan takes PACKAGE/CLASS=FILE, got %r" % (spec,))
        dest, fname = spec.split("=", 1)
        pkg, cls = dest.split("/", 1)
        key = (pkg.lower(), cls.lower())
        if key not in words:
            derived = (base_words or {}).get(key)
            if derived is None and system:
                derived = _system_class_words(system, pkg, cls)
            if derived is None:
                raise ValueError("%s names no shipped class in inventory/class_decl_words.csv" % dest)
            words = dict(words)
            words[key] = tuple(sorted(derived[0] or ()))
            withins = dict(withins)
            withins[key] = (derived[1] or "").strip()
            sup = dict(sup)
            base_old = (derived[2] or "").strip()
            if base_old:
                bk0 = class_base_key(pkg, base_old, sup=sup, pkgs_map=pkgs_map)
                if bk0 is None:
                    raise ValueError("%s: the base class %r of the class the census does not name "
                                     "resolves to no class package" % (dest, base_old))
                sup[key] = bk0
            else:
                sup[key] = ("", "")
        cd = _edit_declaration(fname)
        keys[key] = cd
        words_v[key] = tuple(sorted(cd[3]))
        withins_v[key] = (cd[2] or "").strip()
        base_new = (cd[1] or "").strip()
        shipped_base = (sup.get(key) or ("", ""))[1]
        if base_new.lower() != (shipped_base or "").lower():
            bk = class_base_key(pkg, base_new, sup=sup, pkgs_map=pkgs_map)
            if bk is None:
                raise ValueError("%s: the base %r resolves to no class package" % (dest, base_new))
            over_sup[key] = bk
            super_rows.append((pkg.lower(), cls.lower(), bk[0], bk[1]))
    return over_sup, words_v, withins_v, keys, super_rows


def plan_class_edits(specs, words=None, sup=None, withins=None, pkgs_map=None,
                     system=None, base_words=None):
    """`{pkgs, flag_rows, group_rows, super_rows}` for a declaration edit set.

    One diff of `class_group_expect_v` and `class_flag_expected` between the shipped chain and the chain with
    every edited declaration substituted: every descendant whose inherited `ClassFlags`, `ConfigName`,
    categories, `Within` or dependency array moves is a cascade row (the edited class itself is the writer's
    own edit), and a base change is one more override in the same walk. `pkgs` names every package to emit
    and write -- the flag cascade's, the closing-group cascade's, unioned once.
    """
    base_canon = None
    if system and words is None and withins is None and sup is None:
        base_state = _system_class_state(system)
        if base_state is not None:
            words, withins, sup, base_canon = base_state
    words = class_flag_tables()[0] if words is None else words
    withins = class_withins() if withins is None else withins
    sup = class_super_map() if sup is None else sup
    pkgs_map = class_name_packages() if pkgs_map is None else pkgs_map
    over_sup, words_v, withins_v, keys, super_rows = _edited_chain(
        specs, words=words, withins=withins, sup=sup, pkgs_map=pkgs_map,
        system=system, base_words=base_words)
    edited = set(keys)
    canon = {}
    cpath = os.path.join(ROOT, "inventory", "classes.csv")
    if os.path.exists(cpath):
        with open(cpath, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                canon[(r["package"].lower(), r["class"].lower())] = r["package"]
    words_full = dict(words)
    words_full.update(words_v)
    withins_full = dict(withins)
    withins_full.update(withins_v)
    flag_rows, group_rows, pkgs = [], [], []
    for k in sorted(set(sup) | set(words)):
        fr, grs = cascade_rows_for(k, edited, over_sup, words, words_v, withins, withins_v, sup)
        if fr:
            flag_rows.append(fr)
            p = (canon.get(k) or (base_canon.get(k[0]) if base_canon else None)
                 or package_canon(k[0]))
            if p not in pkgs:
                pkgs.append(p)
        for field, val in grs:
            group_rows.append((k[0], k[1], field, val))
            p = (canon.get(k) or (base_canon.get(k[0]) if base_canon else None)
                 or package_canon(k[0]))
            if p not in pkgs:
                pkgs.append(p)
    decl_rows = []
    for key in sorted(keys):
        own_w = words_v.get(key, words.get(key, ())) or ()
        own_wi = (withins_v.get(key, withins.get(key)) or "").strip()
        bp, bc = over_sup.get(key) or sup.get(key) or ("", "")
        decl_rows.append((key[0], key[1], " ".join(sorted(own_w)), own_wi, bp, bc,
                          "yes" if class_edit_own_path(key, edited, over_sup, words, words_v,
                                                       withins, withins_v) else ""))
    return {"pkgs": pkgs, "flag_rows": flag_rows, "group_rows": group_rows,
            "super_rows": super_rows, "over_sup": over_sup, "sup": sup, "edited": sorted(edited),
            "decl_rows": decl_rows}



def class_edit_own_path(k, edited, over_sup, words, words_v, withins, withins_v):
    """Whether an edited class `k` is the writer's own path (its own words, `Within` or base move).

    Such a class gets no cascade row: its own edit writes its `ClassFlags` and closing group against the
    run's edited declarations (`--decl-edits-out`), so the two cannot apply twice.
    """
    if k not in (edited or set()):
        return False
    own_w = words_v[k] if k in words_v else words.get(k, ())
    own_wi = withins_v[k] if k in withins_v else withins.get(k)
    return (tuple(own_w or ()) != tuple(words.get(k, ()))
            or (own_wi or "").strip().lower() != (withins.get(k) or "").strip().lower()
            or k in over_sup)


def cascade_rows_for(k, edited, over_sup, words, words_v, withins, withins_v, sup):
    """`(flag_row, [(field, value), ...])` for one class key `k` in `plan_class_edits`.

    A class the run also edits is not the writer's own edit only when its declaration's words, `Within`
    and base are unchanged (a rename or a body edit): its own edit leaves the payload as shipped, so the
    ancestor edits' delta is a cascade row like any descendant's. A class whose own declaration fields
    move is left to its own edit (`class_edit_own_path`) and gets no row, so the two cannot apply twice.
    """
    edited = edited or set()
    if class_edit_own_path(k, edited, over_sup, words, words_v, withins, withins_v):
        return None, []
    words_full = dict(words)
    words_full.update(words_v)
    withins_full = dict(withins)
    withins_full.update(withins_v)
    old_w = class_ancestor_words(k[0], k[1], words=words, sup=sup)
    ob = class_flag_expected(words.get(k, ()), old_w) & CLASS_FLAG_MASK
    new_w = [words_full.get(a, ()) for a in ancestor_keys_v(k, sup, over_sup)]
    nb = class_flag_expected(words_full.get(k, ()), new_w) & CLASS_FLAG_MASK
    flag_row = (k[0], k[1], ob, nb) if ob != nb else None
    old_g = class_group_expect_v(k, words=words, withins=withins, sup=sup)
    new_g = class_group_expect_v(k, words=words_full, withins=withins_full, sup=sup, over=over_sup)
    group_rows = []
    for field in ("cfg", "cats", "within", "deps"):
        if old_g[field] != new_g[field]:
            val = "|".join(new_g[field]) if isinstance(new_g[field], list) else new_g[field]
            group_rows.append((field, val))
    return flag_row, group_rows


def plan_flag_cascade(specs, words=None, sup=None, withins=None, pkgs_map=None):
    """`(packages, rows)` for `PACKAGE/CLASS=FILE` edits whose declaration change moves a descendant's ClassFlags.

    An **inherited** class-modifier word (`safereplace`, `instanced`, `native`, `placeable`, ...) is read
    nearest-first down the class chain, so changing it on one class moves `class_flag_expected` for every
    descendant that does not spell the word itself and can move descendants in other packages
    (`Engine.Texture` reaches 11: 4 Engine, 7 Fire; `GUI.GUI` reaches 235: 138 GUI, 97 StargateMenus;
    `Engine.TexModifier` one: `TexMatrix`). The old declaration is the shipped mods tuple
    (`inventory/class_decl_words.csv`); the new one is the edit file's `class ...;` declaration. The same walk
    also reports the closing-group and base cascades (`plan_class_edits`).
    """
    plan = plan_class_edits(specs, words=words, sup=sup, withins=withins, pkgs_map=pkgs_map)
    return plan["pkgs"], plan["flag_rows"]


def run_flag_cascade_plan(specs, out, group_out=None, super_out=None, rename_out=None, system=None,
                          const_out=None, decl_out=None):
    """Print the cascade's packages and write its rows to the CSVs; 0 on success."""
    try:
        plan = plan_class_edits(specs, system=system)
    except (ValueError, OSError) as exc:
        print("FAIL uscript-package: %s" % exc)
        return 2
    if plan.get("super_rows") and system:
        # A base change that drops an ancestor leaves every descendant body spelling that ancestor's members
        # with no declaration behind them; the emitter then refuses them and stage 6 says `no emitted body`.
        # Opaque at the plan, so name the declarations and the descendants the change strands here.
        try:
            dep = base_drop_dependents(plan.get("over_sup") or {}, plan.get("sup") or {},
                                       _system_class_members(system), _system_class_texts(system),
                                       plan.get("edited"))
        except (ValueError, OSError) as exc:
            print("FAIL uscript-package: base-drop check: %s" % exc)
            return 2
        if dep:
            names = sorted({r[2] for r in dep})
            shown = "; ".join("%s.%s spells %s (%s.%s)" % r for r in dep[:10])
            print("FAIL uscript-package: the base change drops %d declaration(s) that %d descendant row(s) "
                  "spell -- %s%s" % (len(names), len(dep), shown,
                                     ("; +%d more" % (len(dep) - 10)) if len(dep) > 10 else ""))
            return 2
    if out:
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        with open(out, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["package", "class", "old_bits", "new_bits"])
            for mp, mc, ob, nb in plan["flag_rows"]:
                w.writerow([mp, mc, "0x%X" % ob, "0x%X" % nb])
    if group_out:
        os.makedirs(os.path.dirname(group_out) or ".", exist_ok=True)
        with open(group_out, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["package", "class", "field", "value"])
            for mp, mc, field, val in plan["group_rows"]:
                w.writerow([mp, mc, field, val])
    if super_out:
        os.makedirs(os.path.dirname(super_out) or ".", exist_ok=True)
        with open(super_out, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["package", "class", "base_package", "base_class"])
            for mp, mc, bp, bc in plan["super_rows"]:
                w.writerow([mp, mc, bp, bc])
    if rename_out is not None:
        try:
            rpkgs, _rrows = plan_rename_cascade(specs, system, rename_out)
        except (ValueError, OSError) as exc:
            print("FAIL uscript-package: %s" % exc)
            return 2
        for rp in rpkgs:
            if rp not in plan["pkgs"]:
                plan["pkgs"].append(rp)
    if const_out is not None:
        try:
            cpkgs, _crows = plan_const_cascade(specs, system, const_out)
        except (ValueError, OSError) as exc:
            print("FAIL uscript-package: %s" % exc)
            return 2
        for cp in cpkgs:
            if cp not in plan["pkgs"]:
                plan["pkgs"].append(cp)
    if decl_out:
        os.makedirs(os.path.dirname(decl_out) or ".", exist_ok=True)
        with open(decl_out, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["package", "class", "words", "within", "base_package", "base_class", "own_path"])
            for row in plan.get("decl_rows") or ():
                w.writerow(row)
    if plan["pkgs"]:
        print(" ".join(plan["pkgs"]))
    return 0



def _decl_info(text):
    """`(spans, headers, masked, code)` for every active function/event declaration in a class text.

    `spans` are `(start, end)` from the declaration's first token (its first modifier word when it has one, else
    the keyword) through the closing brace (or the `;` of a bodyless declaration); `headers` are
    `(name, tokens, mods, has_body)` where `tokens` runs from the `function`/`event` keyword through the
    parameter list, `mods` are the leading modifier words in text order, and `has_body` is whether the
    declaration opens a `{` block; `masked` is the text with this build's inactive `#ifdef` arms blanked in
    place (so offsets match `text`) and `code` is its non-space, non-comment token list.

    A declaration that carries modifier words (`simulated function`, `final event`, `native function`, ...) is
    read too: `_SRC_FUNC`'s match opens on the modifier run, so the keyword is found by walking the match's
    leading words instead of requiring the first token to be `function`/`event`. Skipping those declarations
    left **3,679 of 12,062** declarations over **502 classes** outside every span, so a body edit inside one
    was refused as text outside any body and the gate could not see the declaration at all -- and a modifier
    word is a `FunctionFlags` input the gate has to compare (`docs/UNKNOWNS.md` U65).
    """
    lx = _module("uscript_lex", "uscript-lex.py")
    masked = active_arms(text)
    toks, bad = lx.lex(masked)
    if bad is not None:
        raise ValueError("the lexer could not classify the byte at %d" % bad)
    code = [(k, s, e) for k, s, e in toks if k not in ("space", "comment")]
    spans, headers = [], []
    for m in sd._SRC_FUNC.finditer(text):
        i = next((j for j, (_k, s, _e) in enumerate(code) if s >= m.start()), None)
        if i is None:
            continue
        kw = i
        while kw < len(code) and kw - i <= 12:
            kk, ss, ee = code[kw]
            tok = masked[ss:ee].lower()
            if kk == "keyword" and tok in ("function", "event"):
                break
            if tok not in _MOD_TOKENS:
                kw = -1
                break
            kw += 1
        if kw < 0 or kw >= len(code):
            continue
        k, s, e = code[kw]
        if k != "keyword" or masked[s:e].lower() not in ("function", "event"):
            continue
        j = next((x for x in range(kw, len(code)) if code[x][1] >= m.end() and code[x][0] == "op"
                  and masked[code[x][1]:code[x][2]] in ("{", ";")), None)
        if j is None:
            continue
        if masked[code[j][1]:code[j][2]] == ";":
            end = code[j][2]
            has_body = False
        else:
            depth, end = 0, None
            for x in range(j, len(code)):
                kk, ss, ee = code[x]
                if kk != "op":
                    continue
                tok = masked[ss:ee]
                if tok == "{":
                    depth += 1
                elif tok == "}":
                    depth -= 1
                    if depth == 0:
                        end = ee
                        break
            if end is None:
                continue
            has_body = True
        spans.append((code[i][1], end))
        hdr = tuple(masked[ss:ee] for _k, ss, ee in code[kw:j])
        mods = tuple(masked[code[x][1]:code[x][2]].lower() for x in range(i, kw))
        headers.append(((m.group(2) or "").lower(), hdr, mods, has_body))
    return spans, headers, masked, code


def decl_modifier_map(text):
    """`{(state, name): (kind, modifier words, has_body)}` for every declaration `text` spells (names lowercased).

    The writer's input for a modifier-word edit: a declaration's leading modifier words are a rule over its
    `FunctionFlags` dword (`tools/function-flags-rule.py`: `declaration_word(mods, kind, has_body, shipped & 0xC0)`
    reproduces the shipped word on **9,683 of 9,683** declarations the class text spells, `inventory/
    function_flags.csv`), and `state` is the innermost `state` block the declaration sits in (`""` at class
    level) so a name the class spells at class level and again in a state is two entries.
    """
    out = {}
    if not text:
        return out
    spans, hdrs, _masked, _code = _decl_info(text)
    sts = hr.state_spans(text)
    for (name, hdr, mods, has), (start, _end) in zip(hdrs, spans):
        inside = [(b - a, n) for n, a, b in sts if a <= start < b]
        st = min(inside)[1].lower() if inside else ""
        out.setdefault((st, name), (hdr[0].lower() if hdr else "function", mods, has))
    return out


def _edit_canon(masked, code, spans, extra=()):
    """The text's tokens outside every declaration span: class header, `var`/`struct`/`enum`/`const` lines,
    state headers and a state's own label code. `extra` names state-code token spans the emitter compiles."""
    out = []
    for _k, s, e in code:
        if any(a <= s and e <= b for a, b in spans):
            continue
        if extra and any(a <= s and e <= b for a, b in extra):
            continue
        out.append(masked[s:e])
    return out


def _replication_regions(masked):
    """`(start, end)` char spans of a class text's `replication { ... }` block and `persistent ...;` statement.

    Both are class-level statements, not function bodies, so the gate read their tokens as text outside any
    body and refused every edit to them (`docs/UNKNOWNS.md` U65). A `replication` word followed by a brace
    block, and a `persistent` word through its `;`, are the regions the writer compiles (`apply_replication_edits`
    for the property bits; the `FunctionFlags` word for a function's NetReliable bit). Comments and strings are
    lexer kinds here, so a word inside one is not a region.
    """
    lx = _module("uscript_lex", "uscript-lex.py")
    toks, bad = lx.lex(masked)
    if bad is not None:
        raise ValueError("the lexer could not classify the byte at %d" % bad)
    code = [(k, s, e) for k, s, e in toks if k not in ("space", "comment", "string")]
    out = []
    for i, (k, s, e) in enumerate(code):
        if k not in ("keyword", "ident"):
            continue
        w = masked[s:e].lower()
        if w == "persistent":
            j = i + 1
            while j < len(code) and masked[code[j][1]:code[j][2]] != ";":
                j += 1
            end = code[j][2] if j < len(code) else code[-1][2]
            out.append((s, end))
        elif w == "replication":
            j = i + 1
            if j >= len(code) or masked[code[j][1]:code[j][2]] != "{":
                continue
            depth = 0
            while j < len(code):
                if code[j][0] == "op":
                    t = masked[code[j][1]:code[j][2]]
                    if t == "{":
                        depth += 1
                    elif t == "}":
                        depth -= 1
                        if depth == 0:
                            break
                j += 1
            if j < len(code):
                out.append((s, code[j][2]))
    return out


def _state_code_spans(masked):
    """`(start, end)` token spans of the code a `state` block runs at its own scope (labels and statements)."""
    lx = _module("uscript_lex", "uscript-lex.py")
    toks, bad = lx.lex(masked)
    if bad is not None:
        raise ValueError("the lexer could not classify the byte at %d" % bad)
    code = [(k, s, e) for k, s, e in toks if k not in ("space", "comment")]
    depth, dd = [], 0
    for _k, s, e in code:
        depth.append(dd)
        v = masked[s:e]
        if _k == "op" and v == "{":
            dd += 1
        elif _k == "op" and v == "}":
            dd -= 1
    paren, pd = [], 0
    for _k, s, e in code:
        paren.append(pd)
        v = masked[s:e]
        if _k == "op" and v in ("(", "["):
            pd += 1
        elif _k == "op" and v in (")", "]"):
            pd -= 1
    ATTR = {"simulated", "singular", "latent", "exec", "final", "static", "native", "reliable", "unreliable",
            "private", "protected", "public", "travel", "transient", "abstract", "auto", "config"}
    DECLKW = {"function", "event", "delegate", "operator", "preoperator", "postoperator"}
    spans = []
    i = 0
    while i < len(code):
        k, st, en = code[i]
        v = masked[st:en]
        if k == "keyword" and v.lower() == "state" and paren[i] == 0:
            j = i + 1
            if j < len(code) and code[j][0] == "op" and masked[code[j][1]:code[j][2]] == "(":
                c, d = j, 0
                while c < len(code):
                    t = masked[code[c][1]:code[c][2]]
                    if code[c][0] == "op":
                        if t == "(":
                            d += 1
                        elif t == ")":
                            d -= 1
                            if d == 0:
                                break
                    c += 1
                j = c + 1
            while j < len(code) and not (code[j][0] == "op" and masked[code[j][1]:code[j][2]] in ("{", ";")):
                j += 1
            if j < len(code) and masked[code[j][1]:code[j][2]] == "{":
                sd_d = depth[i] + 1
                c, d = j + 1, 0
                body_end = None
                while c < len(code):
                    t = masked[code[c][1]:code[c][2]]
                    if code[c][0] == "op" and t == "{":
                        d += 1
                    elif code[c][0] == "op" and t == "}":
                        if d == 0:
                            body_end = c
                            break
                        d -= 1
                    c += 1
                if body_end is None:
                    break
                q = j + 1
                while q < body_end:
                    qk, qs, qe = code[q]
                    qv = masked[qs:qe]
                    qlow = qv.lower() if qk in ("keyword", "ident") else None
                    if qk == "keyword" and qlow == "ignores" and depth[q] == sd_d and paren[q] == 0:
                        q += 1
                        while q < body_end and masked[code[q][1]:code[q][2]] != ";":
                            q += 1
                        q += 1
                        continue
                    if qk == "keyword" and (qlow in ATTR or qlow in DECLKW) and depth[q] == sd_d and paren[q] == 0:
                        r = q
                        while r < body_end and code[r][0] == "keyword" \
                                and masked[code[r][1]:code[r][2]].lower() in ATTR:
                            r += 1
                        if r < body_end and code[r][0] == "keyword" \
                                and masked[code[r][1]:code[r][2]].lower() in DECLKW:
                            while r < body_end and depth[r] == sd_d \
                                    and masked[code[r][1]:code[r][2]] not in ("{", ";"):
                                r += 1
                            if r < body_end and masked[code[r][1]:code[r][2]] == "{":
                                e2, dd2 = r, 0
                                while e2 < body_end:
                                    t2 = masked[code[e2][1]:code[e2][2]]
                                    if code[e2][0] == "op" and t2 == "{":
                                        dd2 += 1
                                    elif code[e2][0] == "op" and t2 == "}":
                                        dd2 -= 1
                                        if dd2 == 0:
                                            break
                                    e2 += 1
                                q = e2 + 1
                                continue
                            q = r + 1
                            continue
                        spans.append((qs, qe))
                        q += 1
                        continue
                    if qk == "keyword" and qlow in ("var", "struct", "enum", "const") and depth[q] == sd_d \
                            and paren[q] == 0:
                        q += 1
                        while q < body_end and masked[code[q][1]:code[q][2]] != ";":
                            q += 1
                        q += 1
                        continue
                    spans.append((qs, qe))
                    q += 1
                i = body_end + 1
                continue
            i = j + 1
            continue
        i += 1
    return spans


def prim_word(kind):
    """The `PropertyFlags` type word of a primitive property kind: `0x400000` on `StrProperty`, else 0."""
    return 0x400000 if kind == "StrProperty" else 0


def apply_prim_type_record(pkg, kinds, rec, pay, fe, flags, old_kind, new_kind):
    """`((new_flags, new_ref_bytes, new_class), None)` or `(None, problem)` for one primitive type change.

    Validates the shipped record against the old primitive type's rule (`kind`, the word bit, and the type
    reference list) before writing the new word and reference list; a change of kind also moves the record's
    export class (`property_class_import`). The record's residual bits are carried.
    """
    if kinds.get(rec["index"] + 1) != old_kind:
        return None, "the record is a %s, not the %s the old declaration spells" % (
            kinds.get(rec["index"] + 1), old_kind)
    old_word, new_word = prim_word(old_kind), prim_word(new_kind)
    if old_word:
        if (flags & old_word) != old_word:
            return None, "the shipped flags 0x%08X do not carry the %s type word 0x%X" % (
                flags, old_kind, old_word)
    elif flags & 0x400000:
        return None, "the shipped flags 0x%08X carry the ctor word a %s does not have" % (flags, old_kind)
    tail = property_tail(pay, fe)
    got = [v for _o, v in (tail[2] if tail else [])]
    want = [0] if old_kind == "ByteProperty" else []
    if got != want:
        return None, "the shipped type references read %r, the %s rule gives %r" % (got, old_kind, want)
    new_cls = None
    if new_kind != old_kind:
        new_cls = record_class(pkg, new_kind)
        if new_cls is None:
            return None, "the imports name no %s record class" % new_kind
    new_flags = (flags & ~old_word) | new_word
    new_refs = pw.write_index(0) if new_kind == "ByteProperty" else b""
    return (new_flags & 0xFFFFFFFF, new_refs, new_cls), None


REF_TYPE_KINDS = {"ObjectProperty", "ClassProperty", "StructProperty", "ByteProperty"}
SIMPLE_TYPE_KINDS = REF_TYPE_KINDS | {"IntProperty", "BoolProperty", "FloatProperty", "StrProperty",
                                     "NameProperty", "PointerProperty"}


def type_word_checked(kind, ref_type):
    """The measured type word for `(kind, type)`, or None when the census has two words for that key.

    A primitive kind's word is `prim_word` (`0x400000` on `StrProperty`, 0 on the other five), a
    `PointerProperty`'s is `0x2000` (`class_var_records.csv`'s residual on all 34 pointer records not also
    `transient`, which sets the same bit), and a struct type with no census row takes `struct_type_word`'s
    rule (1,006 of 1,006 class-level `StructProperty` records). Any other key the census lacks takes the
    kind's modal word (`(kind, "")`), the same fallback `--add` uses.
    """
    if kind in ("ByteProperty", "IntProperty", "BoolProperty", "FloatProperty", "StrProperty", "NameProperty"):
        return prim_word(kind)
    if kind == "PointerProperty":
        return 0x2000
    if kind == "DelegateProperty":
        return 0x400000
    words = PROPERTY_WORDS or load_type_words()
    key = (kind, (ref_type or "").lower())
    if key in words:
        return words[key]
    if kind == "StructProperty" and ref_type:
        return struct_type_word(ref_type)
    if (kind, "") in words:
        return words[(kind, "")]
    return 0


def owning_class(pkg, rec):
    """The `Class` export that owns `rec` (walking `outer` links), or None."""
    cur, seen = rec, set()
    while cur is not None and id(cur) not in seen:
        seen.add(id(cur))
        if getattr(pkg, "class_name_of", None) and pkg.class_name_of(cur) == "Class":
            return cur
        o = cur.get("outer") or 0
        cur = pkg.exports[o - 1] if 0 < o <= len(pkg.exports) else None
    return None


def delegate_function_ref(pkg, kinds, name, owner=None):
    """The `Function` export a `DelegateProperty`'s type reference names, or 0.

    Measured on the **80 of 80** shipped `DelegateProperty` records (`docs/COMPILE.md`): each one is a
    `__<Name>__Delegate` holder whose single reference is the `Function` export named `Name` in its owning
    class. `owner` (the class export) disambiguates a package that spells the same delegate name in two
    classes: the owning class's own record, then its `Super` chain (`ffr._parent`, which crosses packages).
    """
    low = (name or "").strip().rsplit(".", 1)[-1].lower()
    if not low:
        return 0
    hits = [e for e in pkg.exports if kinds.get(e["index"] + 1) == "Function"
            and pkg.name(e["name"]).lower() == low]
    if len(hits) == 1:
        return hits[0]["index"] + 1
    if not hits or owner is None:
        return 0
    directory = os.path.dirname(getattr(pkg, "path", "") or "")
    curpkg, cur, seen = pkg, owner, set()
    while cur is not None:
        key = (getattr(curpkg, "path", id(curpkg)), cur.get("index"))
        if key in seen:
            break
        seen.add(key)
        own = [e for e in curpkg.exports if curpkg.class_name_of(e) == "Function"
               and curpkg.name(e["name"]).lower() == low
               and e.get("outer") == (cur.get("index") or -1) + 1]
        if own:
            return own[0]["index"] + 1 if curpkg is pkg else 0
        try:
            curpkg, cur = ffr._parent(curpkg, cur, directory)
        except Exception:                                      # noqa: BLE001 - no chain, no reference
            break
    return 0


def kind_ref_list(pkg, kinds, kind, ref_type, create=False, owner=None):
    """The compact reference values a property record's tail carries for `kind` and its declared type name.

    The measured tail order (`property_tail`): `ByteProperty` always writes its enum reference (index 0 when
    the type names no enum), `ClassProperty` writes its metaclass import then the class, `ObjectProperty` and
    `StructProperty` write the class/struct reference when resolved, `DelegateProperty` writes the delegate's
    `Function` export (`delegate_function_ref`, 80 of 80 holders), and the primitive kinds carry none.
    `create` lets a writer's new record append a struct import row the package lacks (`resolve_or_import`); a
    validation read leaves the tables alone. `owner` is the owning class export, for a `Super`-chain delegate
    lookup when a package spells one delegate name twice.
    """
    ref_of = (lambda n: resolve_or_import(pkg, kinds, n)) if create else (lambda n: type_reference(pkg, kinds, n))
    if kind == "ByteProperty":
        return [ref_of(ref_type)] if ref_type else [0]
    if kind == "ClassProperty":
        meta = type_reference(pkg, kinds, "Class")
        ref = ref_of(ref_type) if ref_type else 0
        out = [meta] if meta else []
        if ref:
            out.append(ref)
        return out
    if kind in ("ObjectProperty", "StructProperty"):
        ref = ref_of(ref_type) if ref_type else 0
        return [ref] if ref else []
    if kind == "DelegateProperty":
        ref = delegate_function_ref(pkg, kinds, ref_type, owner=owner)
        return [ref] if ref else []
    return []


def type_flags(flags, bits_old, bits_new, old_word, new_word):
    """The `PropertyFlags` word after a type change: keep every bit outside the old modifiers/type word."""

    return ((flags & ~(bits_old | old_word)) | bits_new | new_word) & 0xFFFFFFFF


def rewrite_simple_type(pkg, kinds, rec, pay, fe, old_kind, old_ref_type, new_kind, new_ref_type,
                        flags, bits_old, bits_new):
    """`((new_flags, refs_bytes, new_cls, old_word, new_word), None)` or `(None, problem)`.

    One scalar property record's type change: the record's kind, type word and reference list are validated
    against the old declaration's rule before the new kind, type word and references are written. A kind
    change moves the record's export class (`property_class_import`); a reference an enum/object/class/struct
    type names is resolved through this package's tables. `bits_old`/`bits_new` are the declaration's own
    modifier bits (`uscript-vars.rule_bits`), which a type word may overlap (`pointer` and `transient` are
    both `0x2000`), so the new flags keep every bit outside those two masks and OR in the new ones.
    """
    if kinds.get(rec["index"] + 1) != old_kind:
        return None, "the record is a %s, not the %s the old declaration spells" % (
            kinds.get(rec["index"] + 1), old_kind)
    scalar_kinds = SIMPLE_TYPE_KINDS | {"DelegateProperty"}
    if old_kind not in scalar_kinds or new_kind not in scalar_kinds:
        return None, "a %s -> %s change is not a scalar property type" % (old_kind, new_kind)
    old_word = type_word_checked(old_kind, old_ref_type)
    new_word = type_word_checked(new_kind, new_ref_type)
    if old_word is None:
        return None, "the census carries two type words for the old %s %r" % (old_kind, old_ref_type)
    if new_word is None:
        return None, "the census carries two type words for the new %s %r" % (new_kind, new_ref_type)
    if (flags & old_word) != old_word:
        return None, ("the shipped flags 0x%08X do not carry the old type %s %r word 0x%X"
                      % (flags, old_kind, old_ref_type, old_word))
    extra = flags & ~(bits_old | old_word | 0x1 | 0x20 | 0x80000)
    if extra:
        return None, ("the shipped flags 0x%08X carry bits 0x%X the old type %s %r does not explain"
                      % (flags, extra, old_kind, old_ref_type))
    tail = property_tail(pay, fe)
    got = [v for _s, v in (tail[2] if tail else [])]
    owner = owning_class(pkg, rec) if "DelegateProperty" in (old_kind, new_kind) else None
    want_old = kind_ref_list(pkg, kinds, old_kind, old_ref_type, owner=owner)
    if got != want_old:
        return None, "the shipped type references read %r, the old type %s %r resolves to %r" % (
            got, old_kind, old_ref_type, want_old)
    want_new = kind_ref_list(pkg, kinds, new_kind, new_ref_type, create=True, owner=owner)
    if new_kind in ("ObjectProperty", "StructProperty") and new_ref_type and not want_new:
        return None, "the package declares or imports no type named %r" % new_ref_type
    if new_kind == "DelegateProperty" and new_ref_type and not want_new:
        return None, "the package declares no delegate Function named %r" % new_ref_type
    if new_kind == "ByteProperty" and new_ref_type and (not want_new or want_new[0] == 0):
        return None, "the package declares or imports no enum named %r" % new_ref_type
    if new_kind == "ClassProperty" and new_ref_type and (not want_new or want_new[-1] == 0):
        return None, "the package declares or imports no class named %r" % new_ref_type
    new_cls = None
    if new_kind != old_kind:
        new_cls = record_class(pkg, new_kind)
        if new_cls is None:
            return None, "the imports name no %s record class" % new_kind
    refs_bytes = b"".join(pw.write_index(v) for v in want_new)
    new_flags = type_flags(flags, bits_old, bits_new, old_word, new_word)
    return (new_flags, refs_bytes, new_cls, old_word, new_word), None


def array_inner_rewrite(pkg, kinds, blobs, rec, name, old_elem, new_elem, resid, st):
    """Validate and build the `Inner` record rewrite for an `array<X>` element-type change.

    Returns `(old_word, new_word, inner_index, new_inner_payload, new_inner_class, None)` or `(..., problem)`.
    The array record's kind, type word and `Inner` reference are checked against the old element type; the
    `Inner` record is validated against `element_spec(old_elem)` (kind, type word, `ArrayDim` 1 and reference
    list) before its class, word and references are moved to the new element's rule.
    """
    if kinds.get(rec["index"] + 1) != "ArrayProperty":
        return None, None, None, None, None, "the record is a %s, not the ArrayProperty the declaration spells" % (
            kinds.get(rec["index"] + 1))
    old_word = type_word_checked("ArrayProperty", old_elem)
    new_word = type_word_checked("ArrayProperty", new_elem)
    if old_word is None or new_word is None:
        return None, None, None, None, None, "the census carries two type words for an array element (%r -> %r)" % (
            old_elem, new_elem)
    if resid != old_word:
        return None, None, None, None, None, (
            "the shipped ArrayProperty type word 0x%X does not follow its old element %r (the rule gives 0x%X)"
            % (resid, old_elem, old_word))
    tail = property_tail(blobs[rec["index"]], prop_front(blobs[rec["index"]])[1])
    refs = [v for _s, v in (tail[2] if tail else [])]
    if len(refs) != 1 or refs[0] <= 0 or refs[0] > len(pkg.exports):
        return None, None, None, None, None, "the ArrayProperty's tail carries %r, not its Inner record" % (refs,)
    try:
        owner = owning_class(pkg, rec)
        old_spec = element_spec(pkg, kinds, PROPERTY_WORDS or load_type_words(), old_elem, owner=owner)
        new_spec = element_spec(pkg, kinds, PROPERTY_WORDS or load_type_words(), new_elem, owner=owner)
    except ValueError as exc:
        return None, None, None, None, None, str(exc)
    o_ek, o_ert, o_word, _o_meta, _o_refnum = old_spec
    n_ek, n_ert, n_word, _n_meta, _n_refnum = new_spec
    if o_word is None or n_word is None:
        return None, None, None, None, None, "the census carries two flag words for an array element type"
    ii = refs[0] - 1
    inner = pkg.exports[ii]
    if inner.get("outer") != rec["index"] + 1 or pkg.name(inner["name"]).lower() != name.lower():
        return None, None, None, None, None, "export %d is not the array's Inner record" % (refs[0],)
    if kinds.get(ii + 1) != o_ek:
        return None, None, None, None, None, "the Inner record is a %s, not the %s the old element %r spells" % (
            kinds.get(ii + 1), o_ek, old_elem)
    ipay = blobs.get(ii)
    if not ipay:
        return None, None, None, None, None, "the Inner record carries no payload"
    ifv, ife = prop_front(ipay)
    itail = property_tail(ipay, ife)
    if itail is None:
        return None, None, None, None, None, "the Inner record's tail does not read"
    _cat, iflags, irefs = itail
    if struct.unpack_from("<i", ipay, ife)[0] != 1:
        return None, None, None, None, None, "the Inner record's ArrayDim is not 1"
    if (iflags & 0xFFFFFFFF) != o_word:
        return None, None, None, None, None, (
            "the Inner record's flags 0x%08X do not follow the old element %r (the rule gives 0x%X)"
            % (iflags, old_elem, o_word))
    want_old = kind_ref_list(pkg, kinds, o_ek, o_ert, owner=owner)
    got_old = [v for _s, v in irefs]
    if got_old != want_old:
        return None, None, None, None, None, (
            "the Inner record's references read %r, the old element %s %r resolves to %r"
            % (got_old, o_ek, o_ert, want_old))
    want_new = kind_ref_list(pkg, kinds, n_ek, n_ert, create=True, owner=owner)
    if n_ek in ("ObjectProperty", "StructProperty") and n_ert and not want_new:
        return None, None, None, None, None, "the package declares or imports no type named %r" % n_ert
    if n_ek == "DelegateProperty" and n_ert and not want_new:
        return None, None, None, None, None, "the package declares no delegate Function named %r" % n_ert
    if n_ek == "ByteProperty" and n_ert and (not want_new or want_new[0] == 0):
        return None, None, None, None, None, "the package declares or imports no enum named %r" % n_ert
    new_cls = None
    if n_ek != o_ek:
        new_cls = record_class(pkg, n_ek)
        if new_cls is None:
            return None, None, None, None, None, "the imports name no %s record class" % n_ek
    tail_start = irefs[0][0] if irefs else len(ipay)
    new_iflags = (iflags & ~o_word) | n_word
    new_ipay = ipay[:ife] + struct.pack("<i", 1) + struct.pack("<I", new_iflags & 0xFFFFFFFF) + \
        ipay[ife + 8:tail_start] + b"".join(pw.write_index(v) for v in want_new)
    st["array_inner_changed"] = st.get("array_inner_changed", 0) + 1
    return old_word, new_word, ii, new_ipay, new_cls, None


def var_edit_problem(o_vars, n_vars, renames=None, allowed=()):
    """`None` when the class text's depth-0 `var` declarations differ in fields an edit compiles; else why.

    The change loop compiles a `var` line into its property record (flags word, category and dim), so an edit
    may change a declaration's modifiers or its `var(X)` category -- including a declaration that spells its
    own type inline (`var(Display) enum EShape { ... } Shape;`, 56 inline enums and 2 inline structs over the
    corpus). An inline block's *members* are not that record: the enum/struct is an export of its own, so an
    edit that changes its name or kind is refused by name. An inline enum's member list is compiled into its
    `Enum` export payload (`apply_enum_edits`); an inline struct's by the struct rule (`apply_struct_edits`).
    A **primitive type change** (`int` -> `float`, `string` -> `name`, `byte` -> `int`, ...) compiles: the
    record's kind, type word and reference list are the measured rule (`prim_type_edit`), and a change to
    any other type is refused by name. Adding or removing a declaration, or changing its dimension, is a
    record-set edit and belongs to `--add`/`--drop`; a modifier whose bit the measured table does not carry
    is refused by name rather than written with a guessed word. `allowed` is the set of names the run's
    `--add`/`--drop` own -- a `var` named there is the edit, not a change to compile.
    """
    o_map, n_map = uv.decl_map(o_vars), uv.decl_map(n_vars)
    allow = {str(a).lower() for a in (allowed or ())}
    if allow:
        o_map = {k: v for k, v in o_map.items() if k not in allow}
        n_map = {k: v for k, v in n_map.items() if k not in allow}
    tr = renames or {}
    if set(o_map) != set(n_map):
        add = sorted(set(n_map) - set(o_map))
        gone = sorted(set(o_map) - set(n_map))
        return ("the edit adds or removes a class `var` declaration (%s); a declaration's set is written by "
                "--add/--drop, not by editing its text (docs/COMPILE.md)"
                % (", ".join(["+" + x for x in add] + ["-" + x for x in gone])[:160]))
    for nm in sorted(o_map):
        a, b = o_map[nm], n_map[nm]
        ia, ib = a.get("inline"), b.get("inline")
        if ia or ib:
            named = ia and ib and ia["kind"] == ib["kind"]
            renamed_inline = named and ia["name"].lower() != ib["name"].lower() \
                and tr.get(ia["name"].lower(), "").lower() == ib["name"].lower()
            if not named or (ia["name"].lower() != ib["name"].lower() and not renamed_inline):
                return ("the edit adds or removes an inline `enum`/`struct` declaration on the class `var` %r; "
                        "an inline type is an `Enum` (or `Struct`) export of its own and is written only by "
                        "--add/--drop (docs/COMPILE.md)" % a["name"])
            # a renamed inline type is the declaration rename the enum/struct rule compiles; its member list is
            # compiled into its payload (`apply_enum_edits` / `struct_edit_problem`), so neither is refused here.
        ta = uv.norm_type_text(a.get("type"))
        tb = uv.norm_type_text(b.get("type"))
        if ta != tb and not uv.type_renamed(a.get("type"), b.get("type"), tr) \
                and not uv.type_edit(a, b) and not uv.array_type_edit(a, b) \
                and not uv.scalar_array_edit(a, b) and not uv.delegate_type_edit(a, b):
            return ("the edit changes the class `var` %r to a type this writer does not compile (%s -> %s); "
                    "a scalar type change (primitive, named, pointer), a delegate-type change, an `array<>` "
                    "element change and a scalar <-> `array<>` change compile, any other type change is "
                    "refused by name (docs/COMPILE.md)"
                    % (a["name"], "/".join(uv.var_signature(a)), "/".join(uv.var_signature(b))))
        if set(a["modifiers"]) != set(b["modifiers"]) or (a.get("category") is None) != (b.get("category") is None):
            bad = uv.unfitted(a["modifiers"]) + uv.unfitted(b["modifiers"])
            if bad:
                return ("the class `var` %r carries a modifier whose bit is not measured (%s); the writer "
                        "refuses it rather than guessing a PropertyFlags word (docs/COMPILE.md)"
                        % (a["name"], ", ".join(sorted(set(bad)))))
    return None


def note_drop_cascade(st, book, cascade):
    """Record one drop's gone records in **shipped** numbering and fold them out of `cur_to_shipped`.

    A drop pass runs on the table as it stands, so a cut, a prior drop or a previous edit shifts the numbers:
    `st["dropped_set"]` is what `verify_identity` compares against the shipped table, and the signature-cut
    path reads `book["cur_to_shipped"]` after the drop. One mapping covers both (docs/COMPILE.md).
    """
    cut = set(cascade)
    cmap = (book or {}).get("cur_to_shipped")
    if cmap is not None:
        shipped = {cmap[g - 1] + 1 for g in cut if 0 < g <= len(cmap)}
    else:
        shipped = set(cut)
    st["dropped_set"] = sorted(set(st.get("dropped_set") or ()) | shipped)
    if cmap is not None:
        cmap[:] = [cmap[i] for i in range(len(cmap)) if (i + 1) not in cut]
    return shipped


def cut_export_records(pkg, kinds, blobs, st, book, names, cut, edited_cur):
    """Remove the 1-based current export numbers in `cut` (with their `outer` descendants), renumbering.

    A removal pass, and several may run in one package (`book["cuts"]` counts them): each pass renumbers the
    table as it stands, so a second cut's numbers are the post-first-cut ones -- every reference to a later
    record moves down, the surviving rows keep their shipped names, and `edited_cur` (0-based current record
    indices whose own row this edit rewrote) is mapped to shipped numbers for `verify_identity`'s skip set.
    A cut composes with `--drop`/`--add` in the same package: both passes map their removals to shipped
    numbers through `book["cur_to_shipped"]` (`note_drop_cascade`). Returns `problems` (empty on
    success).
    """
    if book is None or not book.get("allow_cut"):
        return ["a record-set removal beside --drop/--add (or without the rewrite context) is not compiled "
                "here (docs/COMPILE.md)"]
    cmap = book["cur_to_shipped"]
    cut = set(cut)
    frontier = list(cut)
    while frontier:
        head = frontier.pop()
        for x in pkg.exports:
            if x["index"] + 1 in cut:
                continue
            if x["outer"] == head:
                cut.add(x["index"] + 1)
                frontier.append(x["index"] + 1)
    edited_shipped = {cmap[i] + 1 for i in edited_cur if 0 <= i < len(cmap)}
    survivor_old = [i for i in range(len(cmap)) if (i + 1) not in cut]
    shipped_gones = {cmap[g - 1] + 1 for g in cut if 0 < g <= len(cmap)}
    cut_names = sorted(pkg.name(e["name"]) for e in pkg.exports if e["index"] + 1 in cut)
    pre_ft = set(st.get("fronts_touched") or ())
    st.setdefault("exports_before", len(pkg.exports))
    _note_cut_names(pkg, cut, st)
    pkg.exports = [e for e in pkg.exports if e["index"] + 1 not in cut]
    for g in cut:
        blobs.pop(g - 1, None)
    rekeyed, ren_problems = renumber_after_removal(pkg, blobs, cut, st)
    if ren_problems:
        return ren_problems
    blobs.clear()
    blobs.update(rekeyed)
    cmap[:] = [cmap[i] for i in survivor_old]
    kinds.clear()
    kinds.update({e["index"] + 1: pkg.class_name_of(e) for e in pkg.exports})
    if names is not None:
        names.clear()
        names.update({e["index"] + 1: pkg.name(e["name"]) for e in pkg.exports})

    def _moved(k):
        if (k + 1) in cut:
            return None
        return k - sum(1 for g in cut if g <= k + 1)

    tw = book.get("text_written")
    if tw is not None:
        new_tw = {}
        for kk_, vv in tw.items():
            mk = _moved(kk_)
            if mk is not None:
                new_tw[mk] = vv
        tw.clear()
        tw.update(new_tw)
    post_ft = set(st.get("fronts_touched") or ())
    moved_pre = {_moved(kk_) for kk_ in pre_ft if _moved(kk_) is not None}
    st["fronts_touched"] = (post_ft - pre_ft) | moved_pre
    prev = set(st.get("dropped_set") or ())
    prev.update(shipped_gones)
    st["dropped_set"] = sorted(prev)
    st["sig_cut"] = st.get("sig_cut", 0) + len(cut)
    st.setdefault("sig_cut_names", []).extend(cut_names)
    st["exports_after"] = len(pkg.exports)
    st.setdefault("sig_edited_exports", set()).update(edited_shipped)
    book["cuts"] = book.get("cuts", 0) + 1
    return []


def rewrite_record_type(pkg, kinds, blobs, st, names, rec, pay, fe, flags, bits_old, bits_new, catbit,
                        rest_tail, old_type, new_type):
    """`(new_flags, rest_bytes, new_cls, new_kind, cut_inner, problem)` for one record's type change.

    Handles the three scalar/array shapes the change loop compiles: a scalar type change (primitive, named,
    pointer, any mix -- `rewrite_simple_type`), an `array<X>` element-type change (`array_inner_rewrite`) and
    a scalar <-> `array<X>` change. A scalar -> array change appends the element's `Inner` record and returns
    the reference to it; an array -> scalar change validates and returns the `Inner` record's 0-based index
    as `cut_inner` for the caller to cut after writing the rewritten record.
    """
    se = uv.scalar_array_edit({"type": old_type}, {"type": new_type})
    if se is not None:
        direction, _scalar_t, elem = se
        if direction == "to_array":
            old_kind, old_rt = property_kind(old_type, pkg, kinds)
            if old_kind not in SIMPLE_TYPE_KINDS:
                return None, None, None, None, None, "a %s -> array change is not a scalar type" % old_kind
            if kinds.get(rec["index"] + 1) != old_kind:
                return None, None, None, None, None, (
                    "the record is a %s, not the %s the old declaration spells"
                    % (kinds.get(rec["index"] + 1), old_kind))
            old_word = type_word_checked(old_kind, old_rt)
            if old_word is None:
                return None, None, None, None, None, (
                    "the census carries two type words for the old %s %r" % (old_kind, old_rt))
            if (flags & old_word) != old_word:
                return None, None, None, None, None, (
                    "the shipped flags 0x%08X do not carry the old type %s %r word 0x%X"
                    % (flags, old_kind, old_rt, old_word))
            extra = flags & ~(bits_old | old_word | 0x1 | 0x20 | 0x80000)
            if extra:
                return None, None, None, None, None, (
                    "the shipped flags 0x%08X carry bits 0x%X the old type %s %r does not explain"
                    % (flags, extra, old_kind, old_rt))
            tail = property_tail(pay, fe)
            got = [v for _s, v in (tail[2] if tail else [])]
            want_old = kind_ref_list(pkg, kinds, old_kind, old_rt)
            if got != want_old:
                return None, None, None, None, None, (
                    "the shipped type references read %r, the old type %s %r resolves to %r"
                    % (got, old_kind, old_rt, want_old))
            words = PROPERTY_WORDS or load_type_words()
            try:
                ek, eref, eword, emeta, erefnum = element_spec(pkg, kinds, words, elem)
            except ValueError as exc:
                return None, None, None, None, None, str(exc)
            icls = record_class(pkg, ek)
            if icls is None:
                return None, None, None, None, None, "the imports name no %s record class" % ek
            acls = record_class(pkg, "ArrayProperty")
            if acls is None:
                return None, None, None, None, None, "the imports name no ArrayProperty record class"
            new_word = type_word_checked("ArrayProperty", elem)
            if new_word is None:
                return None, None, None, None, None, (
                    "the census carries two type words for an ArrayProperty over %r" % elem)
            inner_new = len(pkg.exports)
            ipay = property_payload(0, eword, erefnum, 1, emeta, ek)
            base_off = max((e["offset"] + e["size"] for e in pkg.exports), default=0)
            pkg.exports.append({"index": inner_new, "class": icls, "super": 0, "outer": rec["index"] + 1,
                                "name": rec["name"], "flags": export_flags(pkg, kinds),
                                "size": len(ipay), "offset": base_off})
            blobs[inner_new] = ipay
            kinds[inner_new + 1] = ek
            if names is not None:
                names[inner_new + 1] = pkg.name(rec["name"])
            st["inner_records"] = st.get("inner_records", 0) + 1
            st["add_rows"] = st.get("add_rows", 0) + 1
            new_flags = type_flags(flags, bits_old, bits_new, old_word, new_word)
            return new_flags, pw.write_index(inner_new + 1), acls, "ArrayProperty", None, None
        # array -> scalar
        if kinds.get(rec["index"] + 1) != "ArrayProperty":
            return None, None, None, None, None, (
                "the record is a %s, not the ArrayProperty the old declaration spells"
                % kinds.get(rec["index"] + 1))
        old_word = type_word_checked("ArrayProperty", elem)
        if old_word is None:
            return None, None, None, None, None, (
                "the census carries two type words for an ArrayProperty over %r" % elem)
        if (flags & old_word) != old_word:
            return None, None, None, None, None, (
                "the shipped ArrayProperty type word 0x%X does not follow its old element %r "
                "(the rule gives 0x%X)" % (flags & 0x400000, elem, old_word))
        extra = flags & ~(bits_old | old_word | 0x1 | 0x20 | 0x80000)
        if extra:
            return None, None, None, None, None, (
                "the shipped flags 0x%08X carry bits 0x%X the old ArrayProperty over %r does not explain"
                % (flags, extra, elem))
        tail = property_tail(pay, fe)
        refs = [v for _s, v in (tail[2] if tail else [])]
        if len(refs) != 1 or refs[0] <= 0 or refs[0] > len(pkg.exports):
            return None, None, None, None, None, (
                "the ArrayProperty's tail carries %r, not its Inner record" % (refs,))
        inner_idx = refs[0] - 1
        inner = pkg.exports[inner_idx]
        if inner.get("outer") != rec["index"] + 1 or \
                pkg.name(inner["name"]).lower() != pkg.name(rec["name"]).lower():
            return None, None, None, None, None, "export %d is not the array's Inner record" % refs[0]
        words = PROPERTY_WORDS or load_type_words()
        try:
            ek, eref, eword, emeta, erefnum = element_spec(pkg, kinds, words, elem)
        except ValueError as exc:
            return None, None, None, None, None, str(exc)
        ipay = blobs.get(inner_idx)
        if not ipay:
            return None, None, None, None, None, "the Inner record carries no payload"
        try:
            _ivals, ife = prop_front(ipay)
            idim = struct.unpack_from("<i", ipay, ife)[0]
            iflags = struct.unpack_from("<I", ipay, ife + 4)[0]
            itail = property_tail(ipay, ife)
            igot = [v for _s, v in (itail[2] if itail else [])]
        except (IndexError, ValueError, sd.Refused, struct.error) as exc:
            return None, None, None, None, None, "the Inner record's payload does not read (%s)" % exc
        iwant = kind_ref_list(pkg, kinds, ek, eref, create=True)
        if kinds.get(inner_idx + 1) != ek or iflags != eword or idim != 1 or igot != iwant:
            return None, None, None, None, None, (
                "the Inner record (class %s flags 0x%X dim %d refs %r) does not follow the element's rule "
                "(%s 0x%X dim 1 refs %r)" % (kinds.get(inner_idx + 1), iflags, idim, igot, ek, eword, iwant))
        new_kind, new_rt = property_kind(new_type, pkg, kinds)
        if new_kind not in SIMPLE_TYPE_KINDS or new_kind == "ArrayProperty":
            return None, None, None, None, None, "a %s element -> %s change is not a scalar type" % (
                elem, new_kind)
        new_word = type_word_checked(new_kind, new_rt)
        if new_word is None:
            return None, None, None, None, None, (
                "the census carries two type words for the new %s %r" % (new_kind, new_rt))
        new_refs = kind_ref_list(pkg, kinds, new_kind, new_rt, create=True)
        if new_kind in ("ObjectProperty", "StructProperty") and new_rt and not new_refs:
            return None, None, None, None, None, "the package declares or imports no type named %r" % new_rt
        if new_kind == "ByteProperty" and new_rt and (not new_refs or new_refs[0] == 0):
            return None, None, None, None, None, "the package declares or imports no enum named %r" % new_rt
        if new_kind == "ClassProperty" and new_rt and (not new_refs or new_refs[-1] == 0):
            return None, None, None, None, None, "the package declares or imports no class named %r" % new_rt
        new_cls = record_class(pkg, new_kind)
        if new_cls is None:
            return None, None, None, None, None, "the imports name no %s record class" % new_kind
        new_flags = type_flags(flags, bits_old, bits_new, old_word, new_word)
        refs_bytes = b"".join(pw.write_index(v) for v in new_refs)
        return new_flags, refs_bytes, new_cls, new_kind, inner_idx, None
    te = uv.type_edit({"type": old_type}, {"type": new_type})
    if te is None:
        te = uv.delegate_type_edit({"type": old_type}, {"type": new_type})
    if te is not None:
        old_kind, old_rt = property_kind(old_type, pkg, kinds)
        new_kind, new_rt = property_kind(new_type, pkg, kinds)
        info, why = rewrite_simple_type(pkg, kinds, rec, pay, fe, old_kind, old_rt, new_kind, new_rt,
                                        flags, bits_old, bits_new)
        if why:
            return None, None, None, None, None, why
        new_flags, refs_bytes, new_cls, _ow, _nw = info
        return new_flags, refs_bytes, new_cls, new_kind, None, None
    ae = uv.array_type_edit({"type": old_type}, {"type": new_type})
    if ae is not None:
        resid = flags & ~(bits_old | catbit | 0x20 | 0x80000)
        ow, nw, ii, new_ipay, new_icl, why = array_inner_rewrite(
            pkg, kinds, blobs, rec, pkg.name(rec["name"]), ae[0], ae[1], resid, st)
        if why:
            return None, None, None, None, None, why
        blobs[ii] = new_ipay
        if new_icl is not None:
            pkg.exports[ii]["class"] = new_icl
        new_flags = (((flags & ~bits_old) | bits_new) & ~ow) | nw
        return new_flags & 0xFFFFFFFF, rest_tail, None, "ArrayProperty", None, None
    return flags, rest_tail, None, None, None, None


def apply_var_edits(pkg, kinds, hit, old, new, blobs, st, keep_sizes=False, book=None, names=None):
    """`problems`: rewrite the property record of every `var` declaration whose modifiers/category/type changed.

    The class text's own `var` lines are the input (`var_edit_problem` already accepted the change): the
    record's `PropertyFlags` word is the old word with the old modifiers' bits cleared and the new ones set,
    plus `0x1` exactly when the declaration carries a Category, and the Category index is re-encoded (the
    category name is appended to the name table when the table does not spell it). The four bytes a property
    record carries after its three-value front are its `ArrayDim`, so a `[n]` the edit changes is written
    there from the declaration (`resolve_dim`, a number or the class's own `const`) -- the shipped dword
    follows the declaration on **11,414 of 11,414** class-level records the text resolves
    (`inventory/class_var_records.csv`). Bits the declaration does not own -- a `replication` statement's
    `0x20`/`0x80000` -- are left as shipped. A scalar type change (primitive, named, pointer, any mix) is
    written through `rewrite_simple_type`; an `array<X>` element change through `array_inner_rewrite`; a
    scalar <-> `array<X>` change through `rewrite_record_type` (which appends or cuts the element's `Inner`
    record).
    """
    problems = []
    cls = pkg.name(hit["name"])
    anc = ancestor_texts(pkg, hit, os.path.dirname(getattr(pkg, "path", "") or ""))
    o_map = uv.decl_map(uv.parse_class_vars(old, masked=active_arms(old))[0])
    n_map = uv.decl_map(uv.parse_class_vars(new, masked=active_arms(new))[0])
    for nm in sorted(set(o_map) & set(n_map)):
        a, b = o_map[nm], n_map[nm]
        want_cat = uv.category_name(b, cls)
        old_cat = uv.category_name(a, cls)
        dim_old = (a.get("dim") or "").strip()
        dim_new = (b.get("dim") or "").strip()
        se_ = uv.scalar_array_edit(a, b)
        te_ = None if se_ else uv.type_edit(a, b)
        de_ = None if (se_ or te_) else uv.delegate_type_edit(a, b)
        ae_ = None if (se_ or te_ or de_) else uv.array_type_edit(a, b)
        old_dim_val = resolve_dim(a.get("dim"), old, anc) if a.get("dim") is not None else 1
        new_dim_val = resolve_dim(b.get("dim"), new, anc) if b.get("dim") is not None else 1
        if a["modifiers"] == b["modifiers"] and (old_cat or "").lower() == (want_cat or "").lower() \
                and (old_cat is None) == (want_cat is None) and dim_old == dim_new \
                and old_dim_val == new_dim_val \
                and not se_ and not te_ and not de_ and not ae_:
            continue
        rec = next((e for e in pkg.exports if kinds.get(e["index"] + 1) in (PROPERTY_KINDS | {"PointerProperty"})
                    and e["outer"] == hit["index"] + 1 and pkg.name(e["name"]).lower() == nm), None)
        if rec is None:
            problems.append("%s.%s: the text declares `var %s` but the package carries no property record for it"
                            % (cls, a["name"], a["name"]))
            continue
        pay = blobs[rec["index"]]
        fv, fe = prop_front(pay)
        off = fe + 8
        try:
            cat_val, off2 = sd.read_index(pay, off)
        except (IndexError, ValueError) as exc:
            problems.append("%s.%s: the property record's category does not read (%s)" % (cls, a["name"], exc))
            continue
        flags = struct.unpack_from("<I", pay, fe + 4)[0]
        bits_old = uv.rule_bits(a["modifiers"])
        bits_new = uv.rule_bits(b["modifiers"])
        new_flags = (flags & ~bits_old) | bits_new
        if (flags & 0x1) != (1 if (cat_val or 0) else 0):
            problems.append("%s.%s: the record's 0x1 bit does not follow its category; not rewriting it"
                            % (cls, a["name"]))
            continue
        if want_cat is None:
            new_cat = 0
            new_flags &= ~0x1
        else:
            new_cat = next((i for i in range(len(pkg.names or [])) if pkg.name(i).lower() == want_cat.lower()), None)
            if new_cat is None:
                new_cat = len(pkg.names)
                pkg.names.append((want_cat, NAME_FLAGS if globals().get("NAME_FLAGS") is not None else 0x70010))
                st["add_names"] = st.get("add_names", 0) + 1
            new_flags |= 0x1
        net = pay[off2:off2 + 2] if (flags & 0x20) else b""
        rest = pay[off2 + (2 if (flags & 0x20) else 0):]
        cut_inner = None
        new_kind_used = None
        if se_ or te_ or de_ or ae_:
            new_flags, rest, new_cls, new_kind_used, cut_inner, why = rewrite_record_type(
                pkg, kinds, blobs, st, names, rec, pay, fe, flags, bits_old, bits_new,
                0x1 if (cat_val or 0) else 0, rest, a.get("type"), b.get("type"))
            if why:
                problems.append("%s.%s: %s" % (cls, a["name"], why))
                continue
            if new_cls is not None:
                rec["class"] = new_cls
            if new_kind_used is not None:
                kinds[rec["index"] + 1] = new_kind_used
            st["var_type_changed"] = st.get("var_type_changed", 0) + 1
        old_dim = struct.unpack_from("<i", pay, fe)[0]
        want_old_dim = resolve_dim(a.get("dim"), old, anc) if a.get("dim") is not None else 1
        if want_old_dim is not None and old_dim != want_old_dim:
            problems.append("%s.%s: the shipped ArrayDim %d does not follow the declaration's [%s]; not "
                            "rewriting the record" % (cls, a["name"], old_dim, a.get("dim")))
            continue
        new_dim = resolve_dim(b.get("dim"), new, anc) if b.get("dim") is not None else 1
        if new_dim is None:
            problems.append("%s.%s: the declared dimension [%s] is neither a number nor a const the class "
                            "declares; not writing it" % (cls, b["name"], b.get("dim")))
            continue
        new_pay = pay[:fe] + struct.pack("<i", new_dim) + struct.pack("<I", new_flags & 0xFFFFFFFF) + \
            pw.write_index(new_cat) + net + rest
        if keep_sizes and len(new_pay) != len(pay):
            problems.append("%s.%s: the edited `var` record changes its payload %d -> %d bytes; "
                            "--keep-payload-sizes holds every payload's size (docs/L1_READINESS.md)"
                            % (cls, a["name"], len(pay), len(new_pay)))
            continue
        blobs[rec["index"]] = new_pay
        st["var_records"] = st.get("var_records", 0) + 1
        if len(new_pay) != len(pay):
            st["resized"] += 1
        if cut_inner is not None:
            cprobs = cut_export_records(pkg, kinds, blobs, st, book, names, {cut_inner + 1}, [rec["index"]])
            if cprobs:
                problems.extend("%s.%s: %s" % (cls, a["name"], x) for x in cprobs)
                continue
    return problems
def apply_enum_edits(pkg, kinds, hit, old, new, blobs, st, keep_sizes=False, name_flags=None, allowed=()):
    """`problems`: rewrite the `Enum` export payload of every enum whose member list changed, and its record
    name when an enum declaration was renamed.

    The declaration is the class text's (`enum_edit_problem` already accepted the change). A rename keeps the
    export's slot and moves the record's `name` to the new spelling, which the name table gets (appended when
    absent) -- the same rule a member list's entries follow case-insensitively. A name the rename leaves behind
    is popped when it is the table's tail and nothing names it any more, so the rename is reversible. The
    payload is `[0][0][Next][count]` then one compact name index per entry (`docs/COMPILE.md`, 222 of 222
    enums): `Next` is carried from the shipped payload, the count is recomputed.
    """
    problems = []
    allow = {str(a).lower() for a in (allowed or ())}
    flags_word = NAME_FLAGS if name_flags is None else name_flags
    o_map = {d["name"].lower(): d for d in ue.parse_enum_decls(old)}
    n_map = {d["name"].lower(): d for d in ue.parse_enum_decls(new)}
    renames = ue.enum_renames(old, new)
    cls = pkg.name(hit["name"])
    for nm in sorted(n_map):
        b = n_map[nm]
        old_key = nm
        renamed = False
        if nm not in o_map:
            hit_old = next((k for k, nd in renames.items() if nd["name"].lower() == nm), None)
            if hit_old is None:
                if nm in allow:
                    # the `--add ...enum:NAME` this run writes: its `Enum` record is appended by the add loop
                    continue
                problems.append("%s.%s: the edit adds an enum declaration; not written by a text edit"
                                % (cls, b["name"]))
                continue
            old_key, renamed = hit_old, True
        a = o_map[old_key]
        if a["entries"] == b["entries"] and not renamed:
            continue
        ename = b["name"]
        rec = None
        for e in pkg.exports:
            if kinds.get(e["index"] + 1) != "Enum" or pkg.name(e["name"]).lower() != old_key:
                continue
            owner = ue.class_owner(pkg, e)
            if owner is not None and owner["index"] == hit["index"]:
                rec = e
                break
        if rec is None:
            problems.append("%s.%s: the text declares enum %s but the package carries no Enum export for it"
                            % (cls, ename, ename))
            continue
        if renamed:
            new_idx = next((i for i in range(len(pkg.names or []))
                            if pkg.name(i).lower() == ename.lower()), None)
            if new_idx is None:
                new_idx = len(pkg.names)
                pkg.names.append((ename, flags_word))
                st["add_names"] = st.get("add_names", 0) + 1
            old_idx = rec["name"]
            rec["name"] = new_idx
            st["enum_renamed"] = st.get("enum_renamed", 0) + 1
            after = {}
            for k, v in class_texts(pkg).items():
                after[k.lower()] = v[0] if isinstance(v, tuple) else v
            after[cls.lower()] = new
            pop_name_tail(pkg, after, old_idx, None, st)
        if a["entries"] == b["entries"]:
            continue
        pay = blobs[rec["index"]]
        vals, off = [], 0
        try:
            while off < len(pay):
                v, off = ue2pkg.read_compact(pay, off)
                vals.append(v)
        except (IndexError, ValueError) as exc:
            problems.append("%s.%s: the Enum payload does not read (%s)" % (cls, ename, exc))
            continue
        if len(vals) < 4 or vals[0] != 0 or vals[1] != 0:
            problems.append("%s.%s: the Enum payload is not [0][0][Next][count] (%s)" % (cls, ename, vals[:4]))
            continue
        idxs = []
        for entry in b["entries"]:
            found = next((i for i in range(len(pkg.names or []))
                          if pkg.name(i).lower() == entry.lower()), None)
            if found is None:
                found = len(pkg.names)
                pkg.names.append((entry, flags_word))
                st["add_names"] = st.get("add_names", 0) + 1
                st["enum_names_added"] = st.get("enum_names_added", 0) + 1
            idxs.append(found)
        new_pay = ue.enum_payload(vals[2], idxs)
        if keep_sizes and len(new_pay) != len(pay):
            problems.append("%s.%s: the edited Enum payload changes %d -> %d bytes; --keep-payload-sizes "
                            "holds every payload's size (docs/L1_READINESS.md)"
                            % (cls, ename, len(pay), len(new_pay)))
            continue
        blobs[rec["index"]] = new_pay
        st["enum_records"] = st.get("enum_records", 0) + 1
        if len(new_pay) != len(pay):
            st["resized"] += 1
    return problems


_CONST_OTHER_CACHE = {}


def _const_sig_spans(text):
    """`[(start, end)]` for every declaration's parameter list and every `local ...;` statement.

    A `[n]` that sits inside one of these is a parameter's or a local's `ArrayDim`, which
    `apply_const_dim_edits` rewrites when a const changes value; the declaration text itself does not move.
    """
    spans = []
    for m in re.finditer(r"(?is)\b(?:function|event)\b[^;{]*?\(", text):
        i = m.end() - 1
        depth = 0
        for j in range(i, len(text)):
            c = text[j]
            if c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
                if depth == 0:
                    spans.append((m.start(), j + 1))
                    break
    for m in re.finditer(r"(?im)^[ \t]*local\s+[^;]*;", text):
        spans.append((m.start(), m.end()))
    return spans


def _const_nearest_index(nm_lower, declared_sets):
    """Index of the nearest class in a mentioner's chain that declares `const nm_lower`, or None.

    The compiler resolves a bare name through the class and its ancestors, nearest declaration first
    (`uscript-emit.py`'s scope builds `cst` with `setdefault` along the chain), so a mention resolves to
    the first declarer and only a mentioner whose nearest declarer is the edited class depends on it.
    """
    for i, ds in enumerate(declared_sets):
        if nm_lower in ds:
            return i
    return None


def _const_specs_dim_only(o_specs, n_specs):
    """True when two `sig_child_specs` lists agree on every field but `ArrayDim` (and it moved)."""
    if len(o_specs) != len(n_specs):
        return False
    moved = False
    for a, b in zip(o_specs, n_specs):
        if tuple(a[:4]) != tuple(b[:4]):
            return False
        if a[4] != b[4]:
            moved = True
    return moved


_CONST_SYS_CACHE = {}


def _const_sys_index(system_dir):
    """`{pkg, texts, decls}` for every `.u` beside the edited package: class texts and their const names."""
    key = os.path.abspath(system_dir)
    if key in _CONST_SYS_CACHE:
        return _CONST_SYS_CACHE[key]
    from ue2pkg import Package
    idx = {"pkg": {}, "texts": {}, "decls": {}, "cnames": {}}
    try:
        fns = sorted(f for f in os.listdir(system_dir) if f.endswith(".u"))
    except OSError:
        fns = []
    for fn in fns:
        path = os.path.join(system_dir, fn)
        try:
            pk = Package(path)
            pk.read_names()
            pk.read_imports()
            pk.read_exports()
        except (OSError, ValueError):
            continue
        idx["pkg"][fn] = pk
        try:
            texts = class_texts(pk)
        except (ValueError, KeyError, IndexError):
            texts = {}
        for cname, tv in texts.items():
            t = tv[0] if isinstance(tv, tuple) else tv
            ct = hr.compiler_text(t or "")
            idx["texts"][(fn, cname.lower())] = ct
            idx["cnames"][(fn, cname.lower())] = cname
            idx["decls"][(fn, cname.lower())] = {d["name"].lower() for d in uc.parse_const_decls(ct)}
    _CONST_SYS_CACHE[key] = idx
    return idx


def _const_nearest_declarer(system_dir, fn, cls_lower, nm_lower):
    """`(file, class)` of the nearest class in a mentioner's chain that declares `const nm_lower`."""
    idx = _const_sys_index(system_dir)
    cur = (fn, cls_lower)
    seen = set()
    for _ in range(64):
        if cur in seen or cur not in idx["texts"]:
            return None
        seen.add(cur)
        if nm_lower in idx["decls"].get(cur, ()):
            return cur
        pk = idx["pkg"].get(cur[0])
        if pk is None:
            return None
        exp = next((e for e in pk.exports if pk.class_name_of(e) == "Class"
                    and pk.name(e["name"]).lower() == cur[1]), None)
        if exp is None:
            return None
        try:
            pp, pe = ffr._parent(pk, exp, system_dir)
        except (ValueError, KeyError, IndexError, OSError):
            return None
        if pe is None:
            return None
        pf = os.path.basename(getattr(pp, "path", "") or "")
        if pf not in idx["pkg"]:
            ap = os.path.abspath(getattr(pp, "path", "") or "")
            pf = next((f for f, q in idx["pkg"].items()
                       if os.path.abspath(getattr(q, "path", "") or "") == ap), None)
        if pf is None:
            return None
        cur = (pf, pp.name(pe["name"]).lower())
    return None


def _const_word_re(name):
    return re.compile(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(name), re.I)


def _const_other_mentions(system_dir, name, skip_path):
    """`[(file, class)]` for the other packages' class texts that spell `name`.

    A class that declares its own `const <name>` is skipped: its references resolve to its own value, not
    the edited one. The scan is the class's compiler text (inactive `#ifdef` arms and comments blanked) and
    is textual; whether a mention actually resolves to the edited class is `_const_nearest_declarer`'s
    question, so this is the candidate list and not the verdict.
    """
    key = (os.path.abspath(system_dir), name.lower())
    if key in _CONST_OTHER_CACHE:
        return _CONST_OTHER_CACHE[key]
    idx = _const_sys_index(system_dir)
    skip_fn = os.path.basename(skip_path) if skip_path else ""
    pat = _const_word_re(name)
    low = name.lower()
    out = []
    for (fn, cl) in sorted(idx["texts"]):
        if skip_fn and fn == skip_fn:
            continue
        ct = idx["texts"][(fn, cl)]
        if not pat.search(ct):
            continue
        if low in idx["decls"].get((fn, cl), ()):
            continue
        out.append((fn, idx["cnames"].get((fn, cl), cl)))
    _CONST_OTHER_CACHE[key] = out
    return out


def _const_admissible(pkg, hit, old, new, names, system_dir):
    """`problems` when a changed const is referenced where this edit would leave a stale byte.

    The edited package's bodies are recompiled from the tree, so a body use (an expression or an array
    subscript) follows the new value, and two record kinds are rewritten in the same pass: a class-level
    `var`'s `ArrayDim` (`apply_var_edits`) and a parameter's or a local's (`apply_const_dim_edits`). What
    stays refused by name: a `[...]` in a struct-member declaration (no record rewrite here) and a mention
    in a class whose chain resolves the name to this class unless a `--const-cascade` plan row covers it
    (`plan_const_cascade`: the cascade package's bodies are recompiled from the edited tree and a `var_dim`
    row's `ArrayDim` is rewritten). A mention that resolves to another class's same-named
    const, or to no const at all (an enum constant or a property of the same name), is not a dependency of
    this edit and no longer refuses it.
    """
    problems = []
    cls = pkg.name(hit["name"])
    pkg_file = os.path.basename(getattr(pkg, "path", "") or "")
    others = class_texts(pkg)
    ct_new = hr.compiler_text(new)
    try:
        n_vars = uv.parse_class_vars(new, masked=active_arms(new))[0]
    except (ValueError, IndexError):
        n_vars = []
    var_spans = [d.get("span") for d in n_vars if d.get("span")]
    sig_spans = _const_sig_spans(ct_new)
    try:
        mem_spans = [mm["span"] for sd_ in ust.parse_struct_decls(new)
                     for mm in sd_.get("members", ()) if mm.get("span")]
    except (ValueError, IndexError, AttributeError):
        mem_spans = []
    n_decl = {d["name"].lower() for d in uc.parse_const_decls(new)}
    for nm in names:
        pat = _const_word_re(nm)
        low = nm.lower()
        hits = []
        for c2, tv in sorted(others.items()):
            if c2.lower() == cls.lower():
                continue
            t2 = tv[0] if isinstance(tv, tuple) else tv
            ct2 = hr.compiler_text(t2 or "")
            if not pat.search(ct2):
                continue
            if low in {d["name"].lower() for d in uc.parse_const_decls(ct2)}:
                continue
            hits.append((pkg_file, c2.lower(), c2))
        if system_dir:
            for f0, c0 in _const_other_mentions(system_dir, nm, getattr(pkg, "path", "")):
                hits.append((f0, c0.lower(), c0))
        for f0, cl, c0 in hits:
            if not system_dir:
                continue
            nd = _const_nearest_declarer(system_dir, f0, cl, low)
            if nd is not None and nd[0] == pkg_file and nd[1] == cls.lower():
                if _CONST_CASCADE and ((f0.lower(), cl, low, "body") in _CONST_CASCADE
                                       or (f0.lower(), cl, low, "var_dim") in _CONST_CASCADE):
                    # The cascade plan names this mentioner: its package is recompiled from the edited
                    # tree (`tools/build.sh --only`) and a `var_dim` row is rewritten below.
                    continue
                problems.append("%s.%s: const %s is also spelled in %s:%s, whose chain resolves it to this "
                                "class; a change would move that class's bodies and records, and no "
                                "--const-cascade plan covers it" % (cls, nm, nm, f0, c0))
                break
        if low in n_decl:
            for bm in re.finditer(r"\[([^\[\]]*)\]", ct_new):
                if not pat.search(bm.group(1)):
                    continue
                if any(s0 <= bm.start() and bm.end() <= e0 for s0, e0 in var_spans):
                    continue
                if any(s0 <= bm.start() and bm.end() <= e0 for s0, e0 in sig_spans):
                    continue
                if any(s0 <= bm.start() and bm.end() <= e0 for s0, e0 in mem_spans):
                    problems.append("%s.%s: the edit changes a const used as a struct member dimension "
                                    "(%s); no record rewrite is written here"
                                    % (cls, nm, bm.group(0)[:40]))
                    break
    return problems


def apply_const_edits(pkg, kinds, hit, old, new, blobs, st, keep_sizes=False):
    """`problems`: rewrite the `Const` export payload of every const whose declared value changed.

    The payload is `[0][0][Next][compact length][raw right-hand side][NUL]` (`tools/uscript-consts.py`:
    368 of 368 exports agree with the declaration's right-hand side). `Next` and the old value are checked
    against the payload before rewriting; a value at a new length resizes the payload and re-lays the file
    like any other edit, and `--keep-payload-sizes` refuses it instead. The edit is admitted only when the
    const is self-contained (`_const_admissible`), because the edited package's bodies are recompiled from
    the tree but no other package's are; a class-level `var` whose dimension names the const has its
    `ArrayDim` rewritten by `apply_var_edits` in the same pass.
    """
    problems = []
    cls = pkg.name(hit["name"])
    o_map = {d["name"].lower(): d for d in uc.parse_const_decls(old)}
    n_map = {d["name"].lower(): d for d in uc.parse_const_decls(new)}
    changed = [nm for nm in sorted(set(o_map) & set(n_map))
               if o_map[nm]["value"] != n_map[nm]["value"]]
    if not changed:
        return problems
    system_dir = os.path.dirname(getattr(pkg, "path", "") or "")
    refprobs = _const_admissible(pkg, hit, old, new, changed, system_dir)
    if refprobs:
        return refprobs
    for nm in changed:
        a, b = o_map[nm], n_map[nm]
        rec = None
        for e in pkg.exports:
            if kinds.get(e["index"] + 1) != "Const" or pkg.name(e["name"]).lower() != nm:
                continue
            owner = ue.class_owner(pkg, e)
            if owner is not None and owner["index"] == hit["index"]:
                rec = e
                break
        if rec is None:
            problems.append("%s.%s: the text declares `const %s` but the package carries no Const export "
                            "for it" % (cls, b["name"], b["name"]))
            continue
        pay = blobs[rec["index"]]
        nxt = None
        try:
            if len(pay) < 5 or pay[0] != 0 or pay[1] != 0:
                raise ValueError("the front is not [0][0]")
            nxt, off = ue2pkg.read_compact(pay, 2)
            ln, off2 = ue2pkg.read_compact(pay, off)
            if ln < 1 or off2 + ln != len(pay) or pay[-1] != 0:
                raise ValueError("the string does not end on the payload's last byte")
            got = pay[off2:off2 + ln - 1].decode("latin1")
            if got != a["value"]:
                raise ValueError("the payload text does not follow the declaration's old value")
        except (IndexError, ValueError) as exc:
            problems.append("%s.%s: the Const export payload does not read (%s)" % (cls, b["name"], exc))
            continue
        new_pay = uc.const_payload(nxt, b["value"])
        if keep_sizes and len(new_pay) != len(pay):
            problems.append("%s.%s: the edited Const payload changes %d -> %d bytes; --keep-payload-sizes "
                            "holds every payload's size (docs/L1_READINESS.md)"
                            % (cls, b["name"], len(pay), len(new_pay)))
            continue
        blobs[rec["index"]] = new_pay
        st["const_records"] = st.get("const_records", 0) + 1
        if len(new_pay) != len(pay):
            st["resized"] += 1
    problems.extend(apply_const_dim_edits(pkg, kinds, hit, old, new, blobs, st, keep_sizes))
    return problems


def apply_const_dim_edits(pkg, kinds, hit, old, new, blobs, st, keep_sizes=False, extra=None):
    """`problems`: rewrite a parameter's or a local's `ArrayDim` when a changed const resolves it anew.

    A declaration's text does not change when a `const NAME = N;` value changes, so `apply_signature_edits`
    (which triggers on the declaration's text) does not see it, while the record's `ArrayDim` is that
    declaration's `[...]` resolved through the class's and its ancestors' consts (`resolve_dim`). The two
    texts disagree on exactly the records whose dim moved; only those are rewritten
    (`_const_specs_dim_only`), and each shipped dword must equal the old text's resolution or the edit
    refuses by name. A body use is the emitter's: the body is recompiled from the new text.
    """
    problems = []
    cls = pkg.name(hit["name"])
    if PROPERTY_WORDS:
        words = PROPERTY_WORDS
    else:
        words = load_type_words()
    if extra is None:
        extra = (ancestor_texts(pkg, hit, os.path.dirname(getattr(pkg, "path", "") or ""))
                 if getattr(pkg, "path", "") else [])
    try:
        o_spans, o_hdr, _om, _oc = _decl_info(old)
        n_spans, n_hdr, _nm, _nc = _decl_info(new)
    except (ValueError, IndexError, AttributeError):
        return problems
    if [h[0] for h in o_hdr] != [h[0] for h in n_hdr]:
        return problems
    for k, (oh, nh) in enumerate(zip(o_hdr, n_hdr)):
        o_txt = old[o_spans[k][0]:o_spans[k][1]]
        n_txt = new[n_spans[k][0]:n_spans[k][1]]
        if o_txt != n_txt:
            continue                    # a declaration whose own text moved is `apply_signature_edits`'s job
        try:
            o_ret, o_params, o_locals = signature_of(o_txt)
            n_ret, n_params, n_locals = signature_of(n_txt)
            o_specs = sig_child_specs(pkg, kinds, old, o_ret, o_params, o_locals, words, extra)
            n_specs = sig_child_specs(pkg, kinds, new, n_ret, n_params, n_locals, words, extra)
        except ValueError:
            continue
        if o_specs == n_specs:
            continue
        if not _const_specs_dim_only(o_specs, n_specs):
            problems.append("%s.%s: a const value changed the declaration's signature beyond its ArrayDim; "
                            "not rewriting the records" % (cls, nh[0]))
            continue
        name = nh[0]
        decl_state = hr.state_of(hr.state_spans(new), n_spans[k][0])
        cands = [e for e, _s in declaration_export(pkg, kinds, hit, name, state=decl_state)]
        if len(cands) != 1:
            problems.append("%s.%s: the package carries %d Function records of that name; not rewriting an "
                            "ArrayDim" % (cls, name, len(cands)))
            continue
        func = cands[0]
        chain = _child_chain(pkg, func, blobs)
        if chain is None:
            problems.append("%s.%s: the Function's Children chain does not read" % (cls, name))
            continue
        if [pkg.name(pkg.exports[i]["name"]).lower() for i in chain] != [sp[0].lower() for sp in o_specs]:
            problems.append("%s.%s: the shipped Children chain does not spell the declaration's signature; "
                            "not rewriting it" % (cls, name))
            continue
        for oi, (os_, ns_) in enumerate(zip(o_specs, n_specs)):
            if os_[4] == ns_[4]:
                continue
            idx = chain[oi]
            pay = blobs[idx]
            try:
                vals, off = prop_front(pay)
                sdim = struct.unpack_from("<i", pay, off)[0]
                sflags = struct.unpack_from("<I", pay, off + 4)[0]
            except (IndexError, sd.Refused, struct.error) as exc:
                problems.append("%s.%s.%s: the record payload does not read (%s)" % (cls, name, ns_[0], exc))
                continue
            if kinds.get(idx + 1) != os_[1] or sflags != os_[3] or sdim != os_[4]:
                problems.append("%s.%s.%s: the shipped record (%s flags 0x%X dim %d) does not follow the "
                                "declaration's rule (%s flags 0x%X dim %d); not rewriting it"
                                % (cls, name, ns_[0], kinds.get(idx + 1), sflags, sdim, os_[1], os_[3],
                                   os_[4]))
                continue
            blobs[idx] = pay[:off] + struct.pack("<i", ns_[4]) + pay[off + 4:]
            st["const_dims"] = st.get("const_dims", 0) + 1
    return problems


def _struct_decl_in_span(text, iname, span):
    """`(sd, None)` for the inline `struct` declaration named `iname` inside `span`, else `(None, why)`."""
    nsd = [x for x in ust.parse_struct_decls(text)
           if x["name"].lower() == iname.lower() and span[0] <= x["start"] <= span[1]]
    if len(nsd) != 1 or nsd[0]["problems"]:
        return None, ("inline struct %s does not read (%s)"
                      % (iname, "; ".join(nsd[0]["problems"]) if nsd else "not in the member's span"))
    if not nsd[0]["members"]:
        return None, "inline struct %s declares no members" % iname
    return nsd[0], None


def _inline_struct_specs(pkg, kinds, sd, text, sname, cls_name, b_name, anc, words, mname, st, problems,
                         owner, depth=0):
    """Member specs for an inline `struct` declaration `sd` (nested `struct`/`delegate` members included).

    Returns a list of `{d, kind, ref, dim, word, kcls, name_index, cat, num, inner, nested}` or None after a
    refusal named in `problems`. A member that declares its own inline `struct` gets a `nested` sub-struct
    with its own specs (recursive); a `delegate<X>` member's reference is the delegate's `Function` export
    (`delegate_function_ref`), written at emission.
    """
    specs = []
    dmap = None
    for im in sd["members"]:
        badi = uv.unfitted(im["modifiers"])
        if badi:
            problems.append("%s.%s: inline struct %s member %s: modifier(s) %s have no measured bit"
                            % (cls_name, b_name, sname, im["name"], ", ".join(sorted(set(badi)))))
            return None
        nested = None
        if im.get("inline"):
            if im["inline"].get("kind") != "struct":
                problems.append("%s.%s: inline struct %s member %s declares an inline `%s`; not built here"
                                % (cls_name, b_name, sname, im["name"], im["inline"].get("kind")))
                return None
            iname = im["inline"]["name"]
            nsd, why = _struct_decl_in_span(text, iname, im["span"])
            if why:
                problems.append("%s.%s: member %s: %s" % (cls_name, b_name, im["name"], why))
                return None
            try:
                nbase = resolve_struct_base(pkg, kinds, iname, nsd.get("base"))
            except ValueError as exc:
                problems.append("%s.%s: inline struct %s: %s" % (cls_name, b_name, iname, exc))
                return None
            nname_idx = mname(iname)
            sub = _inline_struct_specs(pkg, kinds, nsd, text, iname, cls_name, b_name, anc, words, mname, st,
                                       problems, owner, depth + 1)
            if sub is None:
                return None
            nested = {"name": iname, "name_index": nname_idx, "base": nbase, "mods": nsd["mods"], "specs": sub}
            ik, iref = "StructProperty", iname
        else:
            try:
                ik, iref = property_kind(im["type"], pkg, kinds)
            except ValueError as exc:
                problems.append("%s.%s: inline struct %s member %s: %s"
                                % (cls_name, b_name, sname, im["name"], exc))
                return None
        inner_spec = None
        try:
            if ik == "ArrayProperty":
                if uv.simple_type_text(iref) is None and uv.delegate_type_name(iref) is None:
                    raise ValueError("an `array<%s>` member inside an inline struct is not built here" % iref)
                ek, eref, eword, emeta, erefnum = element_spec(pkg, kinds, words, iref, owner=owner)
                if (ek, (iref or "").lower()) not in words and ek not in ("StructProperty", "DelegateProperty"):
                    modal = words.get((ek, ""))
                    if modal:
                        eword = modal
                    else:
                        raise ValueError("the census carries no flag word for the element type %r (%s)"
                                         % (iref, ek))
                ekls = record_class(pkg, ek)
                if ekls is None:
                    raise ValueError("the imports name no %s record class" % ek)
                inner_spec = {"kind": ek, "class": ekls, "name_index": None,
                              "payload": property_payload(0, eword, erefnum, 1, emeta, ek)}
            idim = resolve_dim(im.get("dim"), text, anc) if im.get("dim") is not None else 1
            if idim is None:
                raise ValueError("the declared dimension [%s] does not resolve" % im.get("dim"))
            iword = type_word(ik, iref, words)
            if (ik, (iref or "").lower()) not in words:
                modal = words.get((ik, ""))
                if modal:
                    iword = modal
                elif ik == "DelegateProperty":
                    iword = 0x400000
                elif ik == "StructProperty" and iref:
                    if dmap is None:
                        dmap = {x["name"].lower(): [mm["type"] for mm in x["members"]]
                                for x in ust.parse_struct_decls(text)}
                    iword = struct_type_word(iref, dmap)
                elif ik == "ArrayProperty" and iref:
                    raise ValueError("the census carries no flag word for the ArrayProperty over %r" % iref)
        except ValueError as exc:
            problems.append("%s.%s: inline struct %s member %s: %s"
                            % (cls_name, b_name, sname, im["name"], exc))
            return None
        ikls = record_class(pkg, ik)
        if ikls is None:
            problems.append("%s.%s: the imports name no %s record class" % (cls_name, b_name, ik))
            return None
        nidx = mname(im["name"])
        if inner_spec is not None:
            inner_spec["name_index"] = nidx
        specs.append({"d": im, "kind": ik, "ref": iref, "dim": idim, "word": iword, "kcls": ikls,
                      "name_index": nidx, "cat": uv.category_name(im, sname), "num": None,
                      "inner": inner_spec, "nested": nested})
    return specs


def _assign_inline_numbers(specs, cursor):
    """Pre-assign export numbers in emission order: a nested struct, its children, then the member record."""
    for sp in specs:
        if sp.get("nested") is not None:
            sp["nested"]["num"] = cursor
            cursor = _assign_inline_numbers(sp["nested"]["specs"], cursor + 1)
            sp["num"] = cursor
            cursor += 1
        else:
            sp["num"] = cursor
            cursor += 1
            if sp.get("inner") is not None:
                sp["inner"]["num"] = cursor
                cursor += 1
    return cursor


def _inline_chain_heads(specs):
    """The export number each member contributes to its enclosing struct's `Children` chain."""
    return [(sp["nested"]["num"] if sp.get("nested") is not None else sp["num"]) for sp in specs]


def _emit_inline_specs(pkg, kinds, blobs, st, names, specs, parent_num, text, words, sname, mname, owner,
                       cls_name, b_name, problems):
    """Append the export records for one inline struct's member list; returns its first child number (0 if none)."""
    heads = _inline_chain_heads(specs)
    rec_flags = export_flags(pkg, kinds)

    def append_export(num, ecls, outer, name_index, payload, kind):
        pkg.exports.append({"index": num - 1, "class": ecls, "super": 0, "outer": outer,
                            "name": name_index, "flags": rec_flags, "size": len(payload),
                            "offset": max(e["offset"] + e["size"] for e in pkg.exports)})
        blobs[num - 1] = payload
        kinds[num] = kind
        if names is not None:
            names[num] = pkg.name(name_index)
        st["add_rows"] = st.get("add_rows", 0) + 1

    for i, sp in enumerate(specs):
        nxt = heads[i + 1] if i + 1 < len(heads) else 0
        if sp.get("nested") is not None:
            ns = sp["nested"]
            sub_heads = _inline_chain_heads(ns["specs"])
            spay = (b"".join(pw.write_index(v) for v in (0, ns["base"], sp["num"], 0,
                                                         sub_heads[0] if sub_heads else 0, ns["name_index"]))
                    + struct.pack("<I", ust.struct_flags_word(ns["mods"])) + b"\x00" * 12)
            append_export(ns["num"], record_class(pkg, "Struct"), parent_num, ns["name_index"], spay, "Struct")
            st["struct_member_structs"] = st.get("struct_member_structs", 0) + 1
            nfirst = _emit_inline_specs(pkg, kinds, blobs, st, names, ns["specs"], ns["num"], text, words,
                                        ns["name"], mname, owner, cls_name, b_name, problems)
            if (sub_heads[0] if sub_heads else 0) != nfirst:
                problems.append("%s.%s: inline struct %s children do not line up (%r vs %r)"
                                % (cls_name, b_name, ns["name"], sub_heads[0] if sub_heads else 0, nfirst))
            irefn = ns["num"]
        elif sp.get("inner") is not None:
            irefn = sp["inner"]["num"]
        elif sp["kind"] == "DelegateProperty":
            irefn = delegate_function_ref(pkg, kinds, sp["ref"], owner=owner) if sp["ref"] else 0
            if sp["ref"] and not irefn:
                problems.append("%s.%s: inline struct %s member %s: the package declares no delegate "
                                "Function named %r" % (cls_name, b_name, sname, sp["d"]["name"], sp["ref"]))
                continue
        else:
            irefn = resolve_or_import(pkg, kinds, sp["ref"]) if sp["ref"] else 0
        icat = mname(sp["cat"]) if sp["cat"] is not None else 0
        imeta = type_reference(pkg, kinds, "Class") if sp["kind"] == "ClassProperty" else 0
        iflg = (sp["word"] | uv.rule_bits(sp["d"]["modifiers"]) | 0x80000) & 0xFFFFFFFF
        if sp["cat"] is not None:
            iflg |= 0x1
        ipay = (pw.write_index(0) + pw.write_index(0) + pw.write_index(nxt)
                + struct.pack("<i", sp["dim"]) + struct.pack("<I", iflg) + pw.write_index(icat)
                + ((pw.write_index(imeta) if imeta else b"")
                   + (pw.write_index(irefn) if (irefn or sp["kind"] == "ByteProperty") else b"")))
        append_export(sp["num"], sp["kcls"], parent_num, sp["name_index"], ipay, sp["kind"])
        if sp.get("nested") is None and sp.get("inner") is not None:
            isp = sp["inner"]
            append_export(isp["num"], isp["class"], sp["num"], sp["name_index"], isp["payload"], isp["kind"])
    return heads[0] if heads else 0


def apply_struct_edits(pkg, kinds, hit, old, new, blobs, st, keep_sizes=False, allowed=(), book=None, names=None):
    """`problems`: write a `Struct` export's `Super`, `StructFlags` word and its members' property records.

    The declaration is the class text's (`struct_edit_problem` already accepted the change): a struct's
    `extends` base is its record's `super` and the payload front's slot 1 (the same signed compact reference,
    resolved by name to an export or import), its modifier words are the little-endian `StructFlags` dword
    after the six-value front (`native` 0x1, `export` 0x2, `init` 0x8; `inventory/struct_exports.csv`, 178 of
    178), and a member's modifiers / `var(X)` category are its own property record's `PropertyFlags` word and
    Category index -- the same rule `apply_var_edits` applies to a class-level `var`, with the **struct's** own
    name as the `var()` category. A member's record is found by its `outer` (the Struct export) and its name;
    the record kinds are `PROPERTY_KINDS` plus `PointerProperty`, which is what a `var pointer` member is.
    A member's **primitive type change** rewrites that record's class, type word and reference list
    (`apply_prim_type_record`) beside its modifiers/category/dimension; other type changes are refused by
    `struct_edit_problem`. A member the edit **adds** is appended to the export table as a property record
    (the `add_struct_export` rule: the type word, the modifier bits and the `0x80000` member bit) and linked
    into the `Struct` export's `Children` chain at its declaration position; a member it **removes** is cut
    after the surviving chain is relinked, through the middle-drop renumber (`cut_export_records`).
    """
    problems = []
    cls = pkg.name(hit["name"])
    anc = ancestor_texts(pkg, hit, os.path.dirname(getattr(pkg, "path", "") or ""))
    o_map = {d["name"].lower(): d for d in ust._drop_inline_structs(ust.parse_struct_decls(old))}
    n_map = {d["name"].lower(): d for d in ust._drop_inline_structs(ust.parse_struct_decls(new))}
    sren = ust.struct_renames(old, new)
    allow_s = {str(a).lower() for a in (allowed or ())}
    pairs = []
    for nm in sorted(n_map):
        d = n_map[nm]
        old_key = nm
        if nm not in o_map:
            hit_old = next((k for k, nd in sren.items() if nd["name"].lower() == nm), None)
            if hit_old is None:
                if nm in allow_s:
                    continue
                problems.append("%s.%s: the edit adds a struct declaration; not written by a text edit"
                                % (cls, d["name"]))
                continue
            old_key = hit_old
        pairs.append((old_key, o_map[old_key], d))
    for old_key, a, b in pairs:
        renamed = a["name"].lower() != b["name"].lower()
        am = {d["name"].lower(): d for d in a["members"]}
        bm = {d["name"].lower(): d for d in b["members"]}
        gone_m = [x for x in am if x not in bm]
        new_m = [x for x in bm if x not in am]
        changed = [m for m in sorted(set(am) & set(bm))
                   if am[m]["modifiers"] != bm[m]["modifiers"]
                   or (am[m].get("dim") or "").strip() != (bm[m].get("dim") or "").strip()
                   or (uv.category_name(am[m], a["name"]) or "").lower()
                   != (uv.category_name(bm[m], b["name"]) or "").lower()
                   or (uv.category_name(am[m], a["name"]) is None)
                   != (uv.category_name(bm[m], b["name"]) is None)
                   or bool(uv.type_edit(am[m], bm[m]))
                   or bool(uv.delegate_type_edit(am[m], bm[m]))
                   or bool(uv.array_type_edit(am[m], bm[m]))
                   or bool(uv.scalar_array_edit(am[m], bm[m]))]
        if not renamed and a["mods"] == b["mods"] and not changed and not gone_m and not new_m \
                and (a["base"] or "").lower() == (b["base"] or "").lower():
            continue
        rec = None
        for e in pkg.exports:
            want_name = old_key if renamed else b["name"].lower()
            if kinds.get(e["index"] + 1) != "Struct" or pkg.name(e["name"]).lower() != want_name:
                continue
            owner = ue.class_owner(pkg, e)
            if owner is not None and owner["index"] == hit["index"]:
                rec = e
                break
        if rec is None:
            problems.append("%s.%s: the text declares struct %s but the package carries no Struct export for it"
                            % (cls, b["name"], b["name"]))
            continue
        if renamed:
            # `FriendlyName` is the Struct front's slot 5 and equals the export record's name, so the payload
            # front moves with the record; the members' `var()` Category is the struct's own name too, so the
            # member pass below rewrites every such record to the new name index (`changed` sees the old/new
            # category names differ).
            new_idx = next((i for i in range(len(pkg.names or []))
                            if pkg.name(i).lower() == b["name"].lower()), None)
            if new_idx is None:
                new_idx = len(pkg.names)
                pkg.names.append((b["name"], NAME_FLAGS if NAME_FLAGS is not None else 0x70010))
                st["add_names"] = st.get("add_names", 0) + 1
            old_rec_name = rec["name"]
            pay = blobs[rec["index"]]
            try:
                blobs[rec["index"]] = set_front(pay, old_rec_name, {5: new_idx}, nfront=6)
            except ValueError as exc:
                problems.append("%s.%s: the Struct front does not end on its record name (%s)"
                                % (cls, b["name"], exc))
                continue
            rec["name"] = new_idx
            st["struct_renamed"] = st.get("struct_renamed", 0) + 1
            after = {}
            for k, v in class_texts(pkg).items():
                after[k.lower()] = v[0] if isinstance(v, tuple) else v
            after[cls.lower()] = new
            pop_name_tail(pkg, after, old_rec_name, None, st)
        if (a["base"] or "").lower() != (b["base"] or "").lower():
            # A struct's `Super` is its record's `super` and the payload front's slot 1, both carrying the same
            # signed compact reference: positive is an export of this package, negative an import (the only
            # shape a base in another package can take). The declared base resolves by name against this
            # package's `Struct` exports (a same-owner match breaks a duplicate) and its `Struct` imports.
            pay = blobs[rec["index"]]
            old_ref = rec.get("super") or 0
            old_res = _resolve_ref(pkg, old_ref)
            want_old = (("E:" if old_ref > 0 else "I:") + a["base"]) if a["base"] else None
            if (want_old is None and old_res != "-") or \
                    (want_old is not None and old_res.lower() != want_old.lower()):
                problems.append("%s.%s: the shipped Super %r names %r, not the declared base %r; not rewriting it"
                                % (cls, b["name"], old_ref, old_res, a["base"] or "none"))
                continue
            try:
                vals, _name_end = front_at(pay, rec["name"], nfront=6)
            except ValueError as exc:
                problems.append("%s.%s: the Struct payload's front does not read (%s)" % (cls, b["name"], exc))
                continue
            if vals[1] != old_ref:
                problems.append("%s.%s: the Struct front's Super %r disagrees with the record's %r; not rewriting it"
                                % (cls, b["name"], vals[1], old_ref))
                continue
            new_ref = 0
            if b["base"]:
                want = b["base"].lower()
                cands = [e["index"] + 1 for e in pkg.exports
                         if e is not rec and kinds.get(e["index"] + 1) == "Struct"
                         and pkg.name(e["name"]).lower() == want]
                if len(cands) > 1:
                    owner = ue.class_owner(pkg, rec)
                    if owner is not None:
                        same = [c for c in cands
                                if (pkg.exports[c - 1].get("outer") or 0) == owner["index"] + 1]
                        if len(same) == 1:
                            cands = same
                imps = [-(i + 1) for i, imp in enumerate(pkg.imports)
                        if pkg.name(imp["class"]) == "Struct" and pkg.name(imp["name"]).lower() == want]
                if len(cands) == 1 and not imps:
                    new_ref = cands[0]
                elif len(imps) == 1 and not cands:
                    new_ref = imps[0]
                else:
                    problems.append("%s.%s: the base %r resolves to %d Struct export(s) and %d import(s); "
                                    "cannot write Super" % (cls, b["name"], b["base"], len(cands), len(imps)))
                    continue
            try:
                new_pay = set_front(pay, rec["name"], {1: new_ref}, nfront=6)
            except ValueError as exc:
                problems.append("%s.%s: the Struct front cannot be rewritten (%s)" % (cls, b["name"], exc))
                continue
            if keep_sizes and len(new_pay) != len(pay):
                problems.append("%s.%s: the base change resizes the Struct payload %d -> %d bytes under "
                                "--keep-payload-sizes" % (cls, b["name"], len(pay), len(new_pay)))
                continue
            blobs[rec["index"]] = new_pay
            rec["super"] = new_ref
            if len(new_pay) != len(pay):
                st["resized"] += 1
            st["struct_base"] = st.get("struct_base", 0) + 1
        if a["mods"] != b["mods"]:
            pay = blobs[rec["index"]]
            off = 0
            try:
                for _ in range(6):
                    _v, off = sd.read_index(pay, off)
            except (IndexError, ValueError) as exc:
                problems.append("%s.%s: the Struct payload's front does not read (%s)" % (cls, b["name"], exc))
                continue
            if off + 4 > len(pay):
                problems.append("%s.%s: the Struct payload carries no StructFlags tail" % (cls, b["name"]))
                continue
            have = struct.unpack_from("<I", pay, off)[0]
            want_old = ust.struct_flags_word(a["mods"])
            if have != want_old:
                problems.append("%s.%s: the shipped StructFlags word %d does not follow the declaration (%d); "
                                "not rewriting it" % (cls, b["name"], have, want_old))
                continue
            blobs[rec["index"]] = pay[:off] + struct.pack("<I", ust.struct_flags_word(b["mods"])) + pay[off + 4:]
            st["struct_flags"] = st.get("struct_flags", 0) + 1
        for m in changed:
            da, db = am[m], bm[m]
            mrec = None
            for e in pkg.exports:
                if e.get("outer") != rec["index"] + 1 or pkg.name(e["name"]).lower() != m:
                    continue
                if kinds.get(e["index"] + 1) in (PROPERTY_KINDS | {"PointerProperty"}):
                    mrec = e
                    break
            if mrec is None:
                problems.append("%s.%s.%s: the text declares the member but the package carries no property "
                                "record for it" % (cls, b["name"], da["name"]))
                continue
            pay = blobs[mrec["index"]]
            fv, fe = prop_front(pay)
            off = fe + 8
            try:
                cat_val, off2 = sd.read_index(pay, off)
            except (IndexError, ValueError) as exc:
                problems.append("%s.%s.%s: the member's category does not read (%s)"
                                % (cls, b["name"], da["name"], exc))
                continue
            flags = struct.unpack_from("<I", pay, fe + 4)[0]
            bits_old = uv.rule_bits(da["modifiers"])
            bits_new = uv.rule_bits(db["modifiers"])
            new_flags = (flags & ~bits_old) | bits_new
            if (flags & 0x1) != (1 if (cat_val or 0) else 0):
                problems.append("%s.%s.%s: the record's 0x1 bit does not follow its category; not rewriting it"
                                % (cls, b["name"], da["name"]))
                continue
            want_cat = uv.category_name(db, b["name"])
            if want_cat is None:
                new_cat = 0
                new_flags &= ~0x1
            else:
                new_cat = next((i for i in range(len(pkg.names or []))
                                if pkg.name(i).lower() == want_cat.lower()), None)
                if new_cat is None:
                    new_cat = len(pkg.names)
                    pkg.names.append((want_cat, NAME_FLAGS))
                    st["add_names"] = st.get("add_names", 0) + 1
                new_flags |= 0x1
            net = pay[off2:off2 + 2] if (flags & 0x20) else b""
            rest = pay[off2 + (2 if (flags & 0x20) else 0):]
            mse = uv.scalar_array_edit(da, db)
            mte = None if mse else uv.type_edit(da, db)
            mde = None if (mse or mte) else uv.delegate_type_edit(da, db)
            mae = None if (mse or mte or mde) else uv.array_type_edit(da, db)
            cut_inner = None
            new_kind_used = None
            if mse or mte or mde or mae:
                new_flags, rest, new_cls, new_kind_used, cut_inner, why = rewrite_record_type(
                    pkg, kinds, blobs, st, names, mrec, pay, fe, flags, bits_old, bits_new,
                    0x1 if (cat_val or 0) else 0, rest, da.get("type"), db.get("type"))
                if why:
                    problems.append("%s.%s.%s: %s" % (cls, b["name"], da["name"], why))
                    continue
                if new_cls is not None:
                    mrec["class"] = new_cls
                if new_kind_used is not None:
                    kinds[mrec["index"] + 1] = new_kind_used
                st["struct_type_changed"] = st.get("struct_type_changed", 0) + 1
            # A member's `[n]` dimension is its record's `ArrayDim`, the four bytes after the three-value front
            # (the class `var` rule): resolved through the class's own `const`s and its ancestors', the shipped
            # dword must follow the old declaration and the new one is written from the new text.
            have_dim = struct.unpack_from("<i", pay, fe)[0]
            want_old_dim = resolve_dim(da.get("dim"), old, anc) if da.get("dim") is not None else 1
            if want_old_dim is not None and have_dim != want_old_dim:
                problems.append("%s.%s.%s: the shipped ArrayDim %d does not follow the declaration's [%s]; not "
                                "rewriting the record" % (cls, b["name"], da["name"], have_dim, da.get("dim")))
                continue
            new_dim = resolve_dim(db.get("dim"), new, anc) if db.get("dim") is not None else 1
            if new_dim is None:
                problems.append("%s.%s.%s: the declared dimension [%s] is neither a number nor a const the class "
                                "or an ancestor declares; not writing it"
                                % (cls, b["name"], db["name"], db.get("dim")))
                continue
            new_pay = pay[:fe] + struct.pack("<i", new_dim) + struct.pack("<I", new_flags & 0xFFFFFFFF) + \
                pw.write_index(new_cat) + net + rest
            if keep_sizes and len(new_pay) != len(pay):
                problems.append("%s.%s.%s: the edited member record changes its payload %d -> %d bytes; "
                                "--keep-payload-sizes holds every payload's size (docs/L1_READINESS.md)"
                                % (cls, b["name"], da["name"], len(pay), len(new_pay)))
                continue
            blobs[mrec["index"]] = new_pay
            if new_dim != have_dim:
                st["struct_dims"] = st.get("struct_dims", 0) + 1
            st["struct_members"] = st.get("struct_members", 0) + 1
            if len(new_pay) != len(pay):
                st["resized"] += 1
            if cut_inner is not None:
                cprobs = cut_export_records(pkg, kinds, blobs, st, book, names,
                                            {cut_inner + 1}, [mrec["index"]])
                if cprobs:
                    problems.extend("%s.%s.%s: %s" % (cls, b["name"], da["name"], x) for x in cprobs)
                    continue
        # A member the edit adds or removes: the member set is a record set (the `Struct` export's `Children`
        # chain), so it is written like a class `var` add/drop -- one property record appended and linked at
        # its declaration position, or the chain relinked past it and the record cut through the middle-drop
        # renumber (`docs/UNKNOWNS.md` U63).
        if gone_m:
            chain = member_chain(pkg, kinds, blobs, rec)
            removed_nums = {node["index"] + 1 for node, _k, _n in chain
                            if pkg.name(node["name"]).lower() in gone_m}
            # A removed member's inline `enum` is an `Enum` export of its own in the Struct's chain; it goes
            # with the member that declares it.
            gone_inline_enums = {am[x]["inline"]["name"].lower() for x in gone_m
                                 if (am[x].get("inline") or {}).get("kind") == "enum"}
            if gone_inline_enums:
                removed_nums |= {node["index"] + 1 for node, kk, _n in chain
                                 if kk == "Enum" and pkg.name(node["name"]).lower() in gone_inline_enums}
            # A removed member's inline `struct` is a `Struct` export of its own in the Struct's chain, with
            # its own member records under it: all of them go with the member that declares it.
            gone_inline_structs = {am[x]["inline"]["name"].lower() for x in gone_m
                                   if (am[x].get("inline") or {}).get("kind") == "struct"}
            if gone_inline_structs:
                st_nums = {node["index"] + 1 for node, kk, _n in chain
                           if kk == "Struct" and pkg.name(node["name"]).lower() in gone_inline_structs}
                for sn in st_nums:
                    sub = member_chain(pkg, kinds, blobs, pkg.exports[sn - 1])
                    removed_nums |= {node["index"] + 1 for node, _kk, _n in sub}
                removed_nums |= st_nums
            member_removed = len([g for g in removed_nums
                                  if pkg.name(pkg.exports[g - 1]["name"]).lower() in gone_m])
            found = {pkg.name(pkg.exports[g - 1]["name"]).lower() for g in removed_nums}
            miss = [x for x in gone_m if x not in found]
            if miss:
                problems.append("%s.%s: the text drops member(s) %s and the package carries no record for %s"
                                % (cls, b["name"], ", ".join(gone_m), ", ".join(miss)))
            else:
                survivors = [node for node, _k, _n in chain if (node["index"] + 1) not in removed_nums]
                try:
                    blobs[rec["index"]] = set_front(blobs[rec["index"]], rec["name"],
                                                    {4: (survivors[0]["index"] + 1) if survivors else 0},
                                                    front_len(pkg, rec))
                except ValueError as exc:
                    problems.append("%s.%s: the Struct front does not read (%s)" % (cls, b["name"], exc))
                else:
                    for i, node in enumerate(survivors):
                        want = (survivors[i + 1]["index"] + 1) if i + 1 < len(survivors) else 0
                        kk = kinds.get(node["index"] + 1)
                        try:
                            if kk in PROPERTY_KINDS or kk in ("PointerProperty", "Enum", "Const"):
                                blobs[node["index"]] = set_prop_next(blobs[node["index"]], want)
                            else:
                                blobs[node["index"]] = set_front(blobs[node["index"]], node["name"],
                                                                 {2: want}, front_len(pkg, node))
                        except ValueError as exc:
                            problems.append("%s.%s.%s: the member's Next does not read (%s)"
                                            % (cls, b["name"], pkg.name(node["name"]), exc))
                            continue
                        st.setdefault("fronts_touched", set()).add(node["index"])
                    edited_cur = [rec["index"]] + [node["index"] for node in survivors]
                    cprobs = cut_export_records(pkg, kinds, blobs, st, book, names, removed_nums, edited_cur)
                    if cprobs:
                        problems.extend("%s.%s: %s" % (cls, b["name"], x) for x in cprobs)
                    else:
                        st["struct_members_removed"] = st.get("struct_members_removed", 0) + member_removed
        for md in [x for x in b["members"] if x["name"].lower() not in am]:
            def _mname(tok):
                idx = next((i for i in range(len(pkg.names or [])) if pkg.name(i).lower() == tok.lower()), None)
                if idx is None:
                    idx = len(pkg.names)
                    pkg.names.append((tok, NAME_FLAGS))
                    st["add_names"] = st.get("add_names", 0) + 1
                return idx
            inline_enum_num = None
            inline_enum_name = None
            inline_struct_num = None
            inline_struct_name_index = None
            if md.get("inline") and md["inline"].get("kind") not in ("enum", "struct"):
                problems.append("%s.%s: the added member %s declares an inline `%s`; not built here"
                                % (cls, b["name"], md["name"], md["inline"].get("kind")))
                continue
            if md.get("inline") and md["inline"].get("kind") == "struct":
                # A member's inline `struct N { ... } M;` is a `Struct` export of its own (outer = the
                # enclosing Struct export, a member of its `Children` chain like an inline enum) whose own
                # member records are property records under it; the member's `StructProperty` record refers to
                # that export. Build it (and its records) before the member record so the reference resolves
                # to its export number; the chain link is predecessor -> struct -> member.
                iname = md["inline"]["name"]
                nsd = [x for x in ust.parse_struct_decls(new)
                       if x["name"].lower() == iname.lower()
                       and md["span"][0] <= x["start"] <= md["span"][1]]
                if len(nsd) != 1 or nsd[0]["problems"] or not nsd[0]["members"]:
                    problems.append("%s.%s: the added member %s declares an inline struct %s this reader "
                                    "cannot match (%s)" % (cls, b["name"], md["name"], iname,
                                                           "; ".join(nsd[0]["problems"]) if nsd
                                                           else "not found in the member's span"))
                    continue
                sd = nsd[0]
                scls = record_class(pkg, "Struct")
                if scls is None:
                    problems.append("%s: the imports name no Struct record class" % pname)
                    continue
                try:
                    sbase = resolve_struct_base(pkg, kinds, iname, sd.get("base"))
                except ValueError as exc:
                    problems.append("%s.%s: inline struct %s: %s" % (cls, b["name"], iname, exc))
                    continue
                words = PROPERTY_WORDS or load_type_words()
                ispecs = _inline_struct_specs(pkg, kinds, sd, new, iname, cls, b["name"], anc, words, _mname,
                                              st, problems, hit)
                if ispecs is None:
                    continue
                inline_struct_name_index = _mname(iname)
                inline_struct_num = len(pkg.exports) + 1
                _assign_inline_numbers(ispecs, inline_struct_num + 1)
                rec_flags = export_flags(pkg, kinds)
                sub_heads = _inline_chain_heads(ispecs)
                spay = (b"".join(pw.write_index(v) for v in (0, sbase, 0, 0,
                                                             sub_heads[0] if sub_heads else 0,
                                                             inline_struct_name_index))
                        + struct.pack("<I", ust.struct_flags_word(sd["mods"])) + b"\x00" * 12)
                pkg.exports.append({"index": inline_struct_num - 1, "class": scls, "super": sbase,
                                    "outer": rec["index"] + 1, "name": inline_struct_name_index,
                                    "flags": rec_flags, "size": len(spay),
                                    "offset": max(e["offset"] + e["size"] for e in pkg.exports)})
                blobs[inline_struct_num - 1] = spay
                kinds[inline_struct_num] = "Struct"
                if names is not None:
                    names[inline_struct_num] = pkg.name(inline_struct_name_index)
                st["add_rows"] = st.get("add_rows", 0) + 1
                st["struct_member_structs"] = st.get("struct_member_structs", 0) + 1
                _emit_inline_specs(pkg, kinds, blobs, st, names, ispecs, inline_struct_num, new, words,
                                   iname, _mname, hit, cls, b["name"], problems)
            if md.get("inline") and md["inline"].get("kind") == "enum":
                # A member's inline `enum` is an `Enum` export of its own (outer = the Struct export, and a
                # member of the Struct's `Children` chain -- `Core.Object`'s `Scale.SheerAxis` is the shipped
                # shape). Create it before the member's property record so the record's type reference resolves
                # to the enum's export number; the chain link is the member's predecessor -> enum -> member.
                iname = md["inline"]["name"]
                nde = [x for x in ue.parse_enum_decls(new)
                       if x["name"].lower() == iname.lower()
                       and md["span"][0] <= x["start"] <= md["span"][1]]
                if len(nde) != 1 or nde[0]["problems"] or not nde[0]["entries"]:
                    problems.append("%s.%s: the added member %s declares an inline enum %s this reader cannot "
                                    "match (%s)" % (cls, b["name"], md["name"], iname, "; ".join(nde[0]["problems"])
                                                    if nde else "not found in the member's span"))
                    continue
                if any(not re.match(r"^[A-Za-z_]\w*$", tok) for tok in nde[0]["entries"]):
                    problems.append("%s.%s: inline enum %s has an entry that is not an identifier"
                                    % (cls, b["name"], iname))
                    continue
                ent_idx = [_mname(tok) for tok in nde[0]["entries"]]
                ename_idx = _mname(iname)
                ecls = record_class(pkg, "Enum")
                if ecls is None:
                    problems.append("%s: the imports name no Enum record class" % pname)
                    continue
                inline_enum_num = len(pkg.exports) + 1
                member_num = inline_enum_num + 1
                epay = ue.enum_payload(member_num, ent_idx)
                eflags = export_flags(pkg, kinds)
                pkg.exports.append({"index": inline_enum_num - 1, "class": ecls, "super": 0,
                                    "outer": rec["index"] + 1, "name": ename_idx, "flags": eflags,
                                    "size": len(epay),
                                    "offset": max(e["offset"] + e["size"] for e in pkg.exports)})
                blobs[inline_enum_num - 1] = epay
                kinds[inline_enum_num] = "Enum"
                if names is not None:
                    names[inline_enum_num] = pkg.name(ename_idx)
                st["add_rows"] = st.get("add_rows", 0) + 1
                st["struct_member_enums"] = st.get("struct_member_enums", 0) + 1
                inline_enum_name = iname
            badm = uv.unfitted(md["modifiers"])
            if badm:
                problems.append("%s.%s member %s: modifier(s) %s have no measured bit"
                                % (cls, b["name"], md["name"], ", ".join(sorted(set(badm)))))
                continue
            words = PROPERTY_WORDS or load_type_words()
            try:
                if inline_struct_num is not None:
                    kind_k, ref_type = "StructProperty", md["inline"]["name"]
                else:
                    kind_k, ref_type = property_kind(md["type"], pkg, kinds)
                dim = resolve_dim(md.get("dim"), new, anc) if md.get("dim") is not None else 1
                if dim is None:
                    raise ValueError("the declared dimension [%s] does not resolve" % md.get("dim"))
                word = type_word(kind_k, ref_type, words)
                if word is None:
                    raise ValueError("the type-word census carries two words for %r" % ref_type)
                if (kind_k, (ref_type or "").lower()) not in words:
                    modal = words.get((kind_k, ""))
                    if modal:
                        word = modal
                    elif kind_k == "StructProperty" and ref_type:
                        dmap = {x["name"].lower(): [mm["type"] for mm in x["members"]]
                                for x in ust.parse_struct_decls(new)}
                        word = struct_type_word(ref_type, dmap)
                    elif kind_k == "ArrayProperty" and ref_type:
                        raise ValueError("the census carries no flag word for the %s type %r"
                                         % (kind_k, ref_type))
            except ValueError as exc:
                problems.append("%s.%s member %s: %s" % (cls, b["name"], md["name"], exc))
                continue
            inner = None
            if kind_k == "ArrayProperty":
                try:
                    ek, _eref, eword, emeta, erefnum = element_spec(pkg, kinds, words, ref_type, owner=hit)
                except ValueError as exc:
                    problems.append("%s.%s member %s: %s" % (cls, b["name"], md["name"], exc))
                    continue
                if (ek, (ref_type or "").lower()) not in words and ek != "StructProperty":
                    modal = words.get((ek, ""))
                    if modal:
                        eword = modal
                    else:
                        problems.append("%s.%s member %s: the census carries no flag word for the element "
                                        "type %r (%s)" % (cls, b["name"], md["name"], ref_type, ek))
                        continue
                inner_cls = record_class(pkg, ek)
                if inner_cls is None:
                    problems.append("%s.%s member %s: the imports name no %s record class"
                                    % (cls, b["name"], md["name"], ek))
                    continue
                inner = {"kind": ek, "class": inner_cls,
                         "payload": property_payload(0, eword, erefnum, 1, emeta, ek)}
            delegate_ref_num = None
            if kind_k == "DelegateProperty" and ref_type and inline_struct_num is None:
                delegate_ref_num = delegate_function_ref(pkg, kinds, ref_type, owner=hit)
                if not delegate_ref_num:
                    problems.append("%s.%s member %s: the package declares no delegate Function named %r"
                                    % (cls, b["name"], md["name"], ref_type))
                    continue
            kcls = record_class(pkg, kind_k)
            if kcls is None:
                problems.append("%s.%s member %s: the imports name no %s record class"
                                % (cls, b["name"], md["name"], kind_k))
                continue

            name_index = _mname(md["name"])
            cat = uv.category_name(md, b["name"])
            cat_index = _mname(cat) if cat is not None else 0
            new_num = len(pkg.exports) + 1
            inner_num = new_num + 1 if inner is not None else None
            order = [x["name"].lower() for x in b["members"]]
            pos = order.index(md["name"].lower())
            pred = None
            for prev in reversed(order[:pos]):
                cand = next((e for e in pkg.exports if e.get("outer") == rec["index"] + 1
                             and pkg.name(e["name"]).lower() == prev
                             and kinds.get(e["index"] + 1) in (PROPERTY_KINDS | {"PointerProperty"})), None)
                if cand is not None:
                    pred = cand
                    break
            try:
                if inline_enum_num is not None:
                    # The enum is already appended and carries `Next = new_num` (the member's export number);
                    # link the member's predecessor to the enum and give the member the predecessor's old
                    # successor. `link_member` returns that successor when `new_next` is omitted.
                    link_next = link_member(pkg, blobs, rec, pred, inline_enum_num, st)
                elif inline_struct_num is not None:
                    # The struct export is already appended (its member records under it): link the
                    # predecessor to the struct, then point the struct's front `Next` at the member.
                    link_next = link_member(pkg, blobs, rec, pred, inline_struct_num, st)
                    blobs[inline_struct_num - 1] = set_front(blobs[inline_struct_num - 1],
                                                             inline_struct_name_index, {2: new_num}, 6)
                else:
                    link_next = link_member(pkg, blobs, rec, pred, new_num, st)
            except (ValueError, IndexError, sd.Refused, struct.error) as exc:
                problems.append("%s.%s member %s: the chain does not link (%s)"
                                % (cls, b["name"], md["name"], exc))
                continue
            flags = (word | uv.rule_bits(md["modifiers"]) | 0x80000) & 0xFFFFFFFF
            if cat is not None:
                flags |= 0x1
            ref = (inner_num if inner is not None else
                   inline_struct_num if inline_struct_num is not None else
                   delegate_ref_num if delegate_ref_num is not None else
                   (resolve_or_import(pkg, kinds, ref_type) if ref_type else 0))
            meta = type_reference(pkg, kinds, "Class") if kind_k == "ClassProperty" else 0
            mpay = (pw.write_index(0) + pw.write_index(0) + pw.write_index(link_next)
                    + struct.pack("<i", dim) + struct.pack("<I", flags)
                    + pw.write_index(cat_index)
                    + ((pw.write_index(meta) if meta else b"")
                       + (pw.write_index(ref) if (ref or kind_k == "ByteProperty") else b"")))
            rec_flags = export_flags(pkg, kinds)
            pkg.exports.append({"index": new_num - 1, "class": kcls, "super": 0,
                                "outer": rec["index"] + 1, "name": name_index, "flags": rec_flags,
                                "size": len(mpay),
                                "offset": max(e["offset"] + e["size"] for e in pkg.exports)})
            blobs[new_num - 1] = mpay
            kinds[new_num] = kind_k
            if names is not None:
                names[new_num] = pkg.name(name_index)
            st["add_rows"] = st.get("add_rows", 0) + 1
            if inner is not None:
                pkg.exports.append({"index": inner_num - 1, "class": inner["class"], "super": 0,
                                    "outer": new_num, "name": name_index, "flags": rec_flags,
                                    "size": len(inner["payload"]),
                                    "offset": max(e["offset"] + e["size"] for e in pkg.exports)})
                blobs[inner_num - 1] = inner["payload"]
                kinds[inner_num] = inner["kind"]
                if names is not None:
                    names[inner_num] = pkg.name(name_index)
                st["add_rows"] = st.get("add_rows", 0) + 1
            st["struct_members_added"] = st.get("struct_members_added", 0) + 1
    return problems


def apply_replication_edits(pkg, kinds, hit, old, new, blobs, st, keep_sizes=False):
    """`problems`: rewrite the `0x20`/`0x80000` property bits and condition fields a `replication { }` /
    `persistent` edit moves.

    A class's `replication { }` entries set `0x20` on the `PropertyFlags` word of every property they name and
    its `persistent` statement sets `0x80000`; the rule agrees with the shipped word on **11,416 of 11,416**
    class-level property records (`tools/uscript-replication.py`, `inventory/replication_blocks.csv`). A
    `0x20` record also carries a two-byte condition field between its Category and its type references, whose
    value is its entry's expanded condition start (`net_property_offset`; `inventory/rep_conditions.csv`). An
    edit to either statement is compiled here: the shipped bits and field must follow the old text (refused
    otherwise) and the record is rewritten with the new text's bits and its field inserted, dropped or moved
    to its entry's compiled start -- the rest of the word (the declaration's modifier bits, the type's word)
    is kept as it stands, the same residual `apply_var_edits` carries.
    """
    problems = []
    cls = pkg.name(hit["name"])
    lo, ln = ffr.live_text(old), ffr.live_text(new)
    eo, en = urep.entry_names(lo), urep.entry_names(ln)
    po, pn = urep.persistent_names(lo), urep.persistent_names(ln)
    if eo == en and po == pn:
        return problems
    ifs_old = [e for e in urep.block_entries(lo) if e["has_if"]]
    ifs_new = [e for e in urep.block_entries(ln) if e["has_if"]]
    old_starts = class_script_starts(pkg, hit, cls)
    new_starts = compiled_class_starts(pkg, cls)
    if new_starts is None and urep.conditions(lo) == urep.conditions(ln):
        new_starts = old_starts
    for e in pkg.exports:
        if kinds.get(e["index"] + 1) not in (PROPERTY_KINDS | {"PointerProperty"}):
            continue
        if e["outer"] != hit["index"] + 1:
            continue
        nm = pkg.name(e["name"]).lower()
        pay = blobs[e["index"]]
        fv, fe = prop_front(pay)
        flags = struct.unpack_from("<I", pay, fe + 4)[0]
        old20, old80 = nm in eo, nm in po
        if bool(flags & 0x20) != old20 or bool(flags & 0x80000) != old80:
            problems.append("%s.%s: the shipped PropertyFlags 0x%08x does not follow the class's replication "
                            "block (entry %s, persistent %s); not rewriting the record"
                            % (cls, pkg.name(e["name"]), flags, old20, old80))
            continue
        new20, new80 = nm in en, nm in pn
        try:
            _cat, off2 = sd.read_index(pay, fe + 8)
        except (IndexError, ValueError) as exc:
            problems.append("%s.%s: the property record's category does not read (%s)"
                            % (cls, pkg.name(e["name"]), exc))
            continue
        net_old = pay[off2:off2 + 2] if old20 else b""
        rest = pay[off2 + (2 if old20 else 0):]
        if old20 and old_starts is not None:
            wold = net_property_offset(old_starts, ifs_old, nm)
            if wold is None or struct.unpack_from("<H", net_old, 0)[0] != wold:
                problems.append("%s.%s: the shipped 0x20 condition field does not follow its entry's start "
                                "(the rule gives %r); not rewriting the record"
                                % (cls, pkg.name(e["name"]), wold))
                continue
        new_net = b""
        if new20:
            if new_starts is not None:
                wnew = net_property_offset(new_starts, ifs_new, nm)
                if wnew is None:
                    problems.append("%s.%s: the new `replication { }` entry naming it does not resolve to one "
                                    "condition start; refused" % (cls, pkg.name(e["name"])))
                    continue
                new_net = struct.pack("<H", wnew & 0xFFFF)
            elif old20:
                new_net = net_old
            else:
                problems.append("%s.%s: the class's Script is not located, so its new 0x20 condition field "
                                "has no value; refused" % (cls, pkg.name(e["name"])))
                continue
        if new20 == old20 and new80 == old80 and new_net == net_old:
            continue
        new_flags = (flags & ~0x20 & ~0x80000) | (0x20 if new20 else 0) | (0x80000 if new80 else 0)
        new_pay = (pay[:fe + 4] + struct.pack("<I", new_flags & 0xFFFFFFFF)
                   + pay[fe + 8:off2] + new_net + rest)
        if keep_sizes and len(new_pay) != len(pay):
            problems.append("%s.%s: the property record changed its payload size under --keep-payload-sizes"
                            % (cls, pkg.name(e["name"])))
            continue
        blobs[e["index"]] = new_pay
        st["rep_props"] = st.get("rep_props", 0) + 1
    return problems


def set_prop_next(payload, value):
    """A property payload with its `Next` link replaced: the `[0][0][Next]` front re-encoded, the tail carried."""
    vals, off = prop_front(payload)
    vals[2] = value
    return b"".join(pw.write_index(v) for v in vals) + payload[off:]


def inner_record(pkg, blobs, array_index, name):
    """The 0-based index of the `Inner` record an `ArrayProperty`'s first reference points at, or `None`.

    An `array<X>` record's tail reference is the compiler's `Inner` record: same name, `Outer` = the array record,
    class = X's property class, `ArrayDim` 1, `PropertyFlags` = X's type word, reference = X's type reference
    (`element_spec`). `inventory/signature_records.csv` scores that rule on every array the corpus declares from
    text; a reference that is not such a record answers `None` and the writer refuses rather than inventing one.
    """
    try:
        _vals, off = prop_front(blobs[array_index])
        tail = property_tail(blobs[array_index], off)
    except (IndexError, struct.error, sd.Refused):
        return None
    if not tail or not tail[2]:
        return None
    ref = tail[2][0][1]
    if ref <= 0 or ref > len(pkg.exports):
        return None
    tgt = pkg.exports[ref - 1]
    if tgt["outer"] != array_index + 1 or pkg.name(tgt["name"]).lower() != name.lower():
        return None
    return ref - 1


def element_spec(pkg, kinds, words, elem, owner=None):
    """`(kind, ref, flags, meta, refnum)` for an `array<X>` element type X, by the parameter record's rule."""
    kind, ref = property_kind(elem, pkg, kinds)
    key = (kind, (ref or "").lower())
    if kind == "DelegateProperty":
        word = 0x400000
    elif key in words:
        word = words[key]
    elif kind == "StructProperty" and ref:
        word = struct_type_word(ref)
    elif kind == "PointerProperty":
        word = 0x2000
    else:
        word = words.get(key, 0)
    if word is None:
        raise ValueError("the census carries two flag words for %r" % ref)
    meta = type_reference(pkg, kinds, "Class") if kind == "ClassProperty" else 0
    if kind == "DelegateProperty":
        refnum = delegate_function_ref(pkg, kinds, ref, owner=owner) if ref else 0
        if ref and not refnum:
            raise ValueError("the package declares no delegate Function named %r" % ref)
    else:
        refnum = type_reference(pkg, kinds, ref) if ref else 0
    return kind, ref, word, meta, refnum


def align_specs(o_specs, n_specs):
    """`(pairs, removed, added)` for one declaration's old and new `Children` specs.

    `pairs` is `[(old_index, new_index)]`; `removed`/`added` are the unmatched indices. Equal counts pair
    every position (a rename at the same arity rewrites that record). A different count aligns by name
    (identical spec 3, same name 2) so a record added beside a renamed or reordered sibling pairs what
    survived instead of refusing -- `docs/COMPILE.md`'s signature section.
    """
    if len(o_specs) == len(n_specs):
        return [(i, i) for i in range(len(o_specs))], [], []
    on = [str(sp[0]).lower() for sp in o_specs]
    nn = [str(sp[0]).lower() for sp in n_specs]
    m, n = len(on), len(nn)
    dp = [[0] * (n + 1) for _ in range(m + 1)]

    def score(i, j):
        if on[i] != nn[j]:
            return 0
        return 3 if o_specs[i] == n_specs[j] else 2

    for i in range(1, m + 1):
        for j in range(1, n + 1):
            best = max(dp[i - 1][j], dp[i][j - 1])
            sc = score(i - 1, j - 1)
            if sc:
                best = max(best, dp[i - 1][j - 1] + sc)
            dp[i][j] = best
    pairs, i, j = [], m, n
    while i > 0 and j > 0:
        sc = score(i - 1, j - 1)
        if sc and dp[i][j] == dp[i - 1][j - 1] + sc:
            pairs.append((i - 1, j - 1))
            i -= 1
            j -= 1
        elif dp[i - 1][j] >= dp[i][j - 1]:
            i -= 1
        else:
            j -= 1
    pairs.reverse()
    po = {a for a, _ in pairs}
    pn = {b for _, b in pairs}
    return pairs, [k for k in range(m) if k not in po], [k for k in range(n) if k not in pn]


def apply_signature_edits(pkg, kinds, hit, old, new, blobs, st, keep_sizes=False, book=None, names=None):
    """`problems`: write a declaration's parameter, return-value and local records from its new signature.

    The class text's own declarations are the input (`uncompiled_edit_problem` already admitted the edit):
    for every declaration both texts spell whose signature changed -- a parameter's type, modifier word,
    dimension or name, a return type, a local's type/dimension/name, or a record added -- the `Children` chain
    is walked (`_child_chain`) and each changed record rebuilt from `sig_child_specs`' rule. The export's name
    moves to the new parameter name (appended to the name table when the table does not spell it), `ArrayDim`
    and `PropertyFlags` are written from the rule, and the **type reference** is carried from the shipped
    record when the property kind and the reference type name are unchanged (the residue: an `array<X>`
    record's reference is the compiler's `Inner` record and a bare `class` parameter's is the `Class`
    record), and built by `type_reference` when the type changed. Three shapes this now compiles beside the
    same-arity rewrite:

    * a **state-nested declaration**: its `Function` record is owned by the `State` export, so the lookup is
      `declaration_export` with the declaration's own state rather than the class's direct `outer`;
    * a **parameter added or a return value gained**: the new child record is appended at the export table's
      end (a name the table lacks is appended too) and the whole chain relinked -- the `Function`'s front slot
      4 is its `Children` head, each record's front `Next` is the next record's export number;
    * an **`array<X>` -> `array<Y>` element type**: the array record keeps its reference, which names the
      `Inner` record beside it (`inner_record`), and that record is rewritten from the new element type after
      the shipped one is validated against the old element's rule;
    * a **record-set removal**: a parameter, return value, local or the `Inner` record an `array<X>` owns is
      cut from the export table with `renumber_after_removal`'s pass (`book` carries the shipped-index map and
      the text-written map the cut re-keys), after the chain is relinked so no surviving front names the
      record; a `{scalar} -> array<X>` change appends its `Inner` record, and an `array<X> -> {scalar}` change
      drops the old one;
    * a record added beside a renamed or reordered sibling: `align_specs` pairs the survivors by name.

    A shipped record whose own flags/dimension/kind do not follow the old declaration is not rewritten.
    """
    problems = []
    cls = pkg.name(hit["name"])
    if PROPERTY_WORDS:
        words = PROPERTY_WORDS
    else:
        words = load_type_words()
    o_spans, o_hdr, _om, _oc = _decl_info(old)
    n_spans, n_hdr, _nm, _nc = _decl_info(new)
    if [h[0] for h in o_hdr] != [h[0] for h in n_hdr]:
        return problems          # a declaration added or removed is --add/--drop's job
    extra = ancestor_texts(pkg, hit, os.path.dirname(getattr(pkg, "path", "") or ""))
    for k, (oh, nh) in enumerate(zip(o_hdr, n_hdr)):
        o_txt = old[o_spans[k][0]:o_spans[k][1]]
        n_txt = new[n_spans[k][0]:n_spans[k][1]]
        if o_txt == n_txt:
            continue
        try:
            o_ret, o_params, o_locals = signature_of(o_txt)
            n_ret, n_params, n_locals = signature_of(n_txt)
        except ValueError:
            continue             # a header the gate already names; a body edit is nothing this writer reads
        if o_ret == n_ret and o_params == n_params and o_locals == n_locals:
            continue
        name = nh[0]
        decl_state = hr.state_of(hr.state_spans(new), n_spans[k][0])
        cands = [e for e, _s in declaration_export(pkg, kinds, hit, name, state=decl_state)]
        if len(cands) != 1:
            problems.append("%s.%s%s: the package carries %d Function records of that name; "
                            "not rewriting a signature"
                            % (cls, name, " in state %r" % decl_state if decl_state else "", len(cands)))
            continue
        func = cands[0]
        chain = _child_chain(pkg, func, blobs)
        if chain is None:
            problems.append("%s.%s: the Function's Children chain does not read" % (cls, name))
            continue
        try:
            o_specs = sig_child_specs(pkg, kinds, old, o_ret, o_params, o_locals, words, extra)
            n_specs = sig_child_specs(pkg, kinds, new, n_ret, n_params, n_locals, words, extra)
        except ValueError as exc:
            problems.append("%s.%s: %s" % (cls, name, exc))
            continue
        o_names = [sp[0].lower() for sp in o_specs]
        n_names = [sp[0].lower() for sp in n_specs]
        if [pkg.name(pkg.exports[i]["name"]).lower() for i in chain] != o_names:
            problems.append("%s.%s: the shipped Children chain does not spell the declaration's signature "
                            "(%s); not rewriting it"
                            % (cls, name, ", ".join(pkg.name(pkg.exports[i]["name"]) for i in chain)))
            continue
        pairs, removed_pos, added_pos = align_specs(o_specs, n_specs)
        st.setdefault("sig_edited_funcs", set()).add(
            (cls.lower(), (decl_state or "").lower(), name.lower()))
        final = [None] * len(n_specs)
        for oi, ni in pairs:
            final[ni] = chain[oi]
        edited_cur = []
        extra_removals = []
        for oi, ni in pairs:
            os_, ns_ = o_specs[oi], n_specs[ni]
            if os_ == ns_:
                continue
            idx = chain[oi]
            child = pkg.exports[idx]
            pay = blobs[idx]
            try:
                vals, off = prop_front(pay)
                sdim = struct.unpack_from("<i", pay, off)[0]
                sflags = struct.unpack_from("<I", pay, off + 4)[0]
            except (IndexError, sd.Refused, struct.error) as exc:
                problems.append("%s.%s.%s: the record payload does not read (%s)" % (cls, name, ns_[0], exc))
                continue
            if kinds.get(idx + 1) != os_[1] or sflags != os_[3] or sdim != os_[4]:
                problems.append("%s.%s.%s: the shipped record (%s flags 0x%X dim %d) does not follow the "
                                "declaration's rule (%s flags 0x%X dim %d); not rewriting it"
                                % (cls, name, ns_[0], kinds.get(idx + 1), sflags, sdim, os_[1], os_[3], os_[4]))
                continue
            cur = off + 8
            try:
                _cat, cur = sd.read_index(pay, cur)
            except (IndexError, ValueError) as exc:
                problems.append("%s.%s.%s: the record's Category does not read (%s)" % (cls, name, ns_[0], exc))
                continue
            if sflags & 0x20:
                cur += 2
            ref_bytes = pay[cur:]
            nk, nref, nflags, ndim, nm = ns_[1], ns_[2], ns_[3], ns_[4], ns_[0]
            new_name_idx = child["name"]
            if nm.lower() != pkg.name(child["name"]).lower():
                new_name_idx = next((j for j in range(len(pkg.names or []))
                                     if pkg.name(j).lower() == nm.lower()), None)
                if new_name_idx is None:
                    new_name_idx = len(pkg.names)
                    pkg.names.append((nm, NAME_FLAGS))
                    st["add_names"] = st.get("add_names", 0) + 1
            inner = None
            if nk == os_[1] and nref == os_[2]:
                new_refs = ref_bytes
            elif nk == "ArrayProperty" and os_[1] == "ArrayProperty":
                # `array<X>` -> `array<Y>`: the array record's reference is the `Inner` record beside it and
                # does not move; the Inner record is rewritten from the new element type further down.
                inner = inner_record(pkg, blobs, idx, pkg.name(child["name"]))
                if inner is None:
                    problems.append("%s.%s.%s: the array's reference is not an `Inner` record beside it; an "
                                    "`array<>` element type change is not compiled here" % (cls, name, nm))
                    continue
                new_refs = ref_bytes
            elif nk == "ArrayProperty":
                # `{scalar} -> array<X>`: the compiler's `Inner` record is an export of its own beside the
                # array (`element_spec`); it is appended at the table's end and the array record's tail names it.
                try:
                    ek, _eref, eword, emeta, erefnum = element_spec(pkg, kinds, words, nref)
                except ValueError as exc:
                    problems.append("%s.%s.%s: %s" % (cls, name, nm, exc))
                    continue
                icls = record_class(pkg, ek)
                if icls is None:
                    problems.append("%s.%s.%s: the imports name no %s record class" % (cls, name, nm, ek))
                    continue
                inner_new = len(pkg.exports)
                ipay = property_payload(0, eword, erefnum, 1, emeta, ek)
                pkg.exports.append({"index": inner_new, "class": icls, "super": 0, "outer": idx + 1,
                                    "name": new_name_idx, "flags": export_flags(pkg, kinds),
                                    "size": len(ipay),
                                    "offset": max(e["offset"] + e["size"] for e in pkg.exports)})
                blobs[inner_new] = ipay
                kinds[inner_new + 1] = ek
                if names is not None:
                    names[inner_new + 1] = pkg.name(new_name_idx)
                st["inner_records"] = st.get("inner_records", 0) + 1
                st["add_rows"] = st.get("add_rows", 0) + 1
                st["add_children"] = st.get("add_children", 0) + 1
                new_refs = pw.write_index(inner_new + 1)
            else:
                if os_[1] == "ArrayProperty":
                    # `array<X> -> {scalar}`: the array's `Inner` record is a record of its own and leaves with
                    # the array (`inner_record`); it is dropped in the cut below once the old rule validates it,
                    # so no orphan record stays in the table.
                    old_inner = inner_record(pkg, blobs, idx, pkg.name(child["name"]))
                    if old_inner is None:
                        problems.append("%s.%s.%s: the array's reference is not an `Inner` record beside it; "
                                        "an `array<>` -> %s change is not compiled here" % (cls, name, nm, nk))
                        continue
                    ipay = blobs[old_inner]
                    try:
                        _ivals, ioff = prop_front(ipay)
                        idim = struct.unpack_from("<i", ipay, ioff)[0]
                        iflags = struct.unpack_from("<I", ipay, ioff + 4)[0]
                        itail = property_tail(ipay, ioff)
                        igot = [v for _o, v in (itail[2] if itail else [])]
                    except (IndexError, sd.Refused, struct.error) as exc:
                        problems.append("%s.%s.%s: the Inner record's payload does not read (%s)"
                                        % (cls, name, nm, exc))
                        continue
                    try:
                        ok, _oref, oword, ometa, orefnum = element_spec(pkg, kinds, words, os_[2])
                    except ValueError as exc:
                        problems.append("%s.%s.%s: %s" % (cls, name, nm, exc))
                        continue
                    owant = ([ometa, orefnum] if ok == "ClassProperty"
                             else ([orefnum] if (orefnum or ok == "ByteProperty") else []))
                    if kinds.get(old_inner + 1) != ok or iflags != oword or idim != 1 or igot != owant:
                        problems.append("%s.%s.%s: the Inner record (class %s flags 0x%X dim %d refs %r) does "
                                        "not follow the element's old rule (%s 0x%X dim 1 refs %r); not dropping it"
                                        % (cls, name, nm, kinds.get(old_inner + 1), iflags, idim, igot,
                                           ok, oword, owant))
                        continue
                    extra_removals.append(old_inner + 1)
                meta = type_reference(pkg, kinds, "Class") if nk == "ClassProperty" else 0
                ref = resolve_or_import(pkg, kinds, nref) if nref else 0
                new_refs = ((pw.write_index(meta) if meta else b"")
                            + (pw.write_index(ref) if (ref or nk == "ByteProperty") else b""))
            new_pay = (b"".join(pw.write_index(v) for v in (vals[0], vals[1], vals[2]))
                       + struct.pack("<i", ndim) + struct.pack("<I", nflags & 0xFFFFFFFF) + b"\x00" + new_refs)
            if keep_sizes and len(new_pay) != len(pay):
                problems.append("%s.%s.%s: the edited signature record changes its payload %d -> %d bytes; "
                                "--keep-payload-sizes holds every payload's size (docs/L1_READINESS.md)"
                                % (cls, name, nm, len(pay), len(new_pay)))
                continue
            if nk != os_[1]:
                new_cls = record_class(pkg, nk)
                if new_cls is None:
                    problems.append("%s.%s.%s: the imports name no %s record class" % (cls, name, nm, nk))
                    continue
                child["class"] = new_cls
            child["name"] = new_name_idx
            blobs[idx] = new_pay
            st["sig_records"] = st.get("sig_records", 0) + 1
            edited_cur.append(idx)
            if len(new_pay) != len(pay):
                st["resized"] += 1
            if inner is None:
                continue
            ipay = blobs[inner]
            itgt = pkg.exports[inner]
            try:
                ivals, ioff = prop_front(ipay)
                idim = struct.unpack_from("<i", ipay, ioff)[0]
                iflags = struct.unpack_from("<I", ipay, ioff + 4)[0]
                itail = property_tail(ipay, ioff)
                igot = [v for _o, v in (itail[2] if itail else [])]
            except (IndexError, sd.Refused, struct.error) as exc:
                problems.append("%s.%s.%s: the Inner record's payload does not read (%s)" % (cls, name, nm, exc))
                continue
            try:
                ok, oref, oword, ometa, orefnum = element_spec(pkg, kinds, words, os_[2])
                ek, eref, eword, emeta, erefnum = element_spec(pkg, kinds, words, nref)
            except ValueError as exc:
                problems.append("%s.%s.%s: %s" % (cls, name, nm, exc))
                continue
            owant = ([ometa, orefnum] if ok == "ClassProperty"
                     else ([orefnum] if (orefnum or ok == "ByteProperty") else []))
            if kinds.get(inner + 1) != ok or iflags != oword or idim != 1 or igot != owant:
                problems.append("%s.%s.%s: the Inner record (class %s flags 0x%X dim %d refs %r) does not "
                                "follow the element's old rule (%s 0x%X dim 1 refs %r); not rewriting it"
                                % (cls, name, nm, kinds.get(inner + 1), iflags, idim, igot, ok, oword, owant))
                continue
            new_ipay = property_payload(ivals[2], eword, erefnum, 1, emeta, ek)
            if keep_sizes and len(new_ipay) != len(ipay):
                problems.append("%s.%s.%s: the Inner record changes its payload %d -> %d bytes; "
                                "--keep-payload-sizes holds every payload's size (docs/L1_READINESS.md)"
                                % (cls, name, nm, len(ipay), len(new_ipay)))
                continue
            if ek != ok:
                icls = record_class(pkg, ek)
                if icls is None:
                    problems.append("%s.%s.%s: the imports name no %s record class" % (cls, name, nm, ek))
                    continue
                itgt["class"] = icls
            blobs[inner] = new_ipay
            st["inner_records"] = st.get("inner_records", 0) + 1
            if len(new_ipay) != len(ipay):
                st["resized"] += 1
        if not added_pos and not removed_pos and not extra_removals:
            continue
        rec_flags = export_flags(pkg, kinds)
        for ni in added_pos:
            ns_ = n_specs[ni]
            kcls = record_class(pkg, ns_[1])
            if kcls is None:
                problems.append("%s.%s.%s: the imports name no %s record class" % (cls, name, ns_[0], ns_[1]))
                continue
            kname_index = next((j for j in range(len(pkg.names or []))
                                if pkg.name(j).lower() == ns_[0].lower()), None)
            if kname_index is None:
                kname_index = len(pkg.names)
                pkg.names.append((ns_[0], NAME_FLAGS))
                st["add_names"] = st.get("add_names", 0) + 1
            kref = resolve_or_import(pkg, kinds, ns_[2]) if ns_[2] else 0
            kmeta = type_reference(pkg, kinds, "Class") if ns_[1] == "ClassProperty" else 0
            kpayload = property_payload(0, ns_[3], kref, ns_[4], kmeta, ns_[1])
            new_idx = len(pkg.exports)
            pkg.exports.append({"index": new_idx, "class": kcls, "super": 0, "outer": func["index"] + 1,
                                "name": kname_index, "flags": rec_flags, "size": len(kpayload),
                                "offset": max(e["offset"] + e["size"] for e in pkg.exports)})
            blobs[new_idx] = kpayload
            final[ni] = new_idx
            kinds[new_idx + 1] = ns_[1]
            if names is not None:
                names[new_idx + 1] = pkg.name(kname_index)
            st["sig_records"] = st.get("sig_records", 0) + 1
            st["add_rows"] = st.get("add_rows", 0) + 1
            st["add_children"] = st.get("add_children", 0) + 1
        # Relink the whole chain: the `Function`'s `Children` head is front slot 4, and each record's `Next`
        # (the property payload's front value 2) is the export number of the record after it. The relink runs
        # before any cut so no surviving front names a removed record when `renumber_after_removal` checks.
        try:
            blobs[func["index"]] = set_front(blobs[func["index"]], func["name"],
                                             {4: (final[0] + 1) if final and final[0] is not None else 0},
                                             front_len(pkg, func))
            # A front rewrite re-encodes a compact value, so the name offset -- and the size dword twelve
            # bytes past it -- can move; the body pass has to re-locate this payload before it reads it.
            st.setdefault("fronts_touched", set()).add(func["index"])
        except ValueError as exc:
            problems.append("%s.%s: the Function's front does not read (%s)" % (cls, name, exc))
            continue
        for i, idx in enumerate(final):
            if idx is None:
                continue
            want = (final[i + 1] + 1) if i + 1 < len(final) and final[i + 1] is not None else 0
            try:
                blobs[idx] = set_prop_next(blobs[idx], want)
            except (IndexError, sd.Refused, struct.error) as exc:
                problems.append("%s.%s: record %d's Next does not read (%s)" % (cls, name, idx, exc))
        if not removed_pos and not extra_removals:
            continue
        if book is None or not book.get("allow_cut"):
            problems.append("%s.%s: the edit removes a signature record (a parameter, a return value, a local "
                            "or an array Inner); a record-set removal beside --drop/--add (or without the "
                            "rewrite context) is not compiled here (docs/COMPILE.md)" % (cls, name))
            continue
        cmap = book["cur_to_shipped"]
        cut = {chain[oi] + 1 for oi in removed_pos} | set(extra_removals)
        frontier = list(cut)
        while frontier:
            head = frontier.pop()
            for x in pkg.exports:
                if x["index"] + 1 in cut:
                    continue
                if x["outer"] == head:
                    cut.add(x["index"] + 1)
                    frontier.append(x["index"] + 1)
        edited_shipped = {cmap[i] + 1 for i in edited_cur if i < len(cmap)}
        survivor_old = [i for i in range(len(cmap)) if (i + 1) not in cut]
        shipped_gones = {cmap[g - 1] + 1 for g in cut}
        cut_names = sorted(pkg.name(e["name"]) for e in pkg.exports if e["index"] + 1 in cut)
        pre_ft = set(st.get("fronts_touched") or ())
        st.setdefault("exports_before", len(pkg.exports))
        _note_cut_names(pkg, cut, st)
        pkg.exports = [e for e in pkg.exports if e["index"] + 1 not in cut]
        for g in cut:
            blobs.pop(g - 1, None)
        rekeyed, ren_problems = renumber_after_removal(pkg, blobs, cut, st)
        if ren_problems:
            problems.extend(ren_problems)
            continue
        blobs.clear()
        blobs.update(rekeyed)
        cmap[:] = [cmap[i] for i in survivor_old]
        kinds.clear()
        kinds.update({e["index"] + 1: pkg.class_name_of(e) for e in pkg.exports})
        if names is not None:
            names.clear()
            names.update({e["index"] + 1: pkg.name(e["name"]) for e in pkg.exports})

        def _moved(k):
            if (k + 1) in cut:
                return None
            return k - sum(1 for g in cut if g <= k + 1)

        tw = book.get("text_written")
        if tw is not None:
            new_tw = {}
            for kk_, vv in tw.items():
                mk = _moved(kk_)
                if mk is not None:
                    new_tw[mk] = vv
            tw.clear()
            tw.update(new_tw)
        post_ft = set(st.get("fronts_touched") or ())
        moved_pre = {_moved(kk_) for kk_ in pre_ft if _moved(kk_) is not None}
        st["fronts_touched"] = (post_ft - pre_ft) | moved_pre
        prev = set(st.get("dropped_set") or ())
        prev.update(shipped_gones)
        st["dropped_set"] = sorted(prev)
        st["sig_cut"] = st.get("sig_cut", 0) + len(cut)
        st.setdefault("sig_cut_names", []).extend(cut_names)
        st["exports_after"] = len(pkg.exports)
        st.setdefault("sig_edited_exports", set()).update(edited_shipped)
        book["cuts"] = book.get("cuts", 0) + 1
    return problems


def uncompiled_edit_problem(old, new, allowed=(), state_ok=False, script_ok=False):
    """`None` when `new` edits function/event bodies, a var's modifiers, an enum's members or `allowed`; else why.

    The change loop compiles function/event bodies into their `Function` payloads, a declaration's **modifier
    words** into its `FunctionFlags` dword (`decl_modifier_map`; a word the measured table does not name is
    refused by name), a `var` line's modifiers/category/dimension into its property record, an enum block's
    members into its `Enum` export payload, a `struct` block's modifiers/base/member fields into its `Struct`
    export and records, and a `State` export's own code block into its `State` payload; it writes a
    declaration only through `--drop`/`--add`. A function declaration's **signature** compiles: a parameter's
    type, modifier word, dimension or name, a return type, a parameter **added** or a return value **gained**
    (an appended child record), a **removal** (a parameter or a return value dropped -- the child record is
    cut and renumbered like a middle declaration drop), and an `array<>` element-type change or an `array<>`
    <-> scalar change (the `Inner` record beside it). A **class declaration's name** compiles into its export
    record and the Class payload front's Name slot (`apply_class_name_edits`). A declaration added or removed
    is still refused here and written by `--drop`/`--add` (a declaration's name is a rename, compiled by the
    enum/struct rules). An edit that changes any of that would leave the package's records and the class text
    disagreeing, so it is refused by name instead of written green. `allowed` is the set of declaration names
    this run's `--drop`/`--add` specs own.
    """
    try:
        o_spans, o_hdr, o_mask, o_code = _decl_info(old)
        n_spans, n_hdr, n_mask, n_code = _decl_info(new)
        c_old = class_declaration(old)
        c_new = class_declaration(new)
    except (ValueError, IndexError, AttributeError) as exc:
        return "the text cannot be read for the edit check (%s)" % exc
    c_extra = []
    if c_old is not None and c_new is not None:
        changed_cls = {w for w in (c_old[3] ^ c_new[3])
                       if w.split("(", 1)[0] not in CLASS_DEPENDS_WORDS}
        bad_cls = [w for w in sorted(changed_cls)
                   if w.split("(", 1)[0] not in CLASS_FLAG_WORDS and w.split("(", 1)[0] not in CLASS_GROUP_WORDS]
        if bad_cls:
            return ("the edit changes class modifier word(s) %s that have no measured ClassFlags or closing-group "
                    "rule (the rule covers %s); refused by name (docs/COMPILE.md)"
                    % (", ".join(bad_cls),
                       ", ".join(sorted(set(CLASS_FLAG_WORDS) | set(CLASS_GROUP_WORDS)))))
        c_extra = [c_old[4], c_new[4]]
    allow = {str(a).lower() for a in (allowed or ())}
    enum_allow = {d["inline"]["name"].lower() for d in uv.parse_class_vars(old, masked=o_mask)[0]
                  if d.get("inline") and ("var:" + d["name"].lower()) in allow}
    enum_allow |= {d["inline"]["name"].lower() for d in uv.parse_class_vars(new, masked=n_mask)[0]
                   if d.get("inline") and d["inline"]["kind"] == "enum"
                   and ("var:" + d["name"].lower()) in allow}
    enum_allow |= {enum_spec(a).lower() for a in allow if enum_spec(a)}
    # An inline `enum` on a struct member is an `Enum` export the member add/remove writes or cuts with its
    # member (`apply_struct_edits`); allow the enum names whose struct-member declaration the edit adds or
    # removes, and leave a standalone enum declaration refused.
    def _struct_inline_enums(txt):
        out = set()
        for sd_ in ust.parse_struct_decls(txt):
            for mm_ in sd_["members"]:
                il_ = mm_.get("inline") or {}
                if il_.get("kind") == "enum":
                    out.add(il_["name"].lower())
        return out
    try:
        enum_allow |= _struct_inline_enums(old) ^ _struct_inline_enums(new)
    except (ValueError, IndexError, AttributeError):
        pass
    ewhy = ue.enum_edit_problem(old, new, allowed=enum_allow)
    if ewhy:
        return ewhy
    cwhy = uc.const_edit_problem(old, new, allowed=allow)
    if cwhy:
        return cwhy
    rwhy = urep.condition_problem(ffr.live_text(old), ffr.live_text(new))
    if rwhy and not (script_ok and ("changes replication condition" in rwhy
                                    or "adds or removes a replication condition" in rwhy)):
        return rwhy
    try:
        tr = {k: v["name"] for k, v in ue.enum_renames(old, new).items()}
        tr.update({k: v["name"] for k, v in ust.struct_renames(old, new).items()})
    except (ValueError, IndexError, AttributeError):
        tr = {}
    o_vars, o_vprob = uv.parse_class_vars(old, masked=o_mask)
    n_vars, n_vprob = uv.parse_class_vars(new, masked=n_mask)
    # A `var` declaration this run's `--drop`/`--add` names (`var:NAME`) is the edit, not an uncompiled one: every
    # `var` statement is masked out of the text comparison (its fields are checked by `var_edit_problem`), and
    # `allow_vars` leaves the named one out of the `var` set comparison.
    allow_vars = {v for v in (var_spec(a) for a in allow) if v}
    allow_del = {delegate_spec(a).lower() for a in allow if delegate_spec(a)}
    o_del = [(s, e) for n_d, s, e in _delegate_spans(old) if n_d.lower() in allow_del]
    n_del = [(s, e) for n_d, s, e in _delegate_spans(new) if n_d.lower() in allow_del]
    o_extra = (list(_state_code_spans(o_mask) if state_ok else ())
               + [d["span"] for d in o_vars]
               + ue.enum_spans(old) + uc.const_spans(old) + ust.struct_spans(old)
               + _replication_regions(o_mask) + o_del
               + ([c_old[4]] if c_extra else []))
    n_extra = (list(_state_code_spans(n_mask) if state_ok else ())
               + [d["span"] for d in n_vars]
               + ue.enum_spans(new) + uc.const_spans(new) + ust.struct_spans(new)
               + _replication_regions(n_mask) + n_del
               + ([c_new[4]] if c_extra else []))
    o_bodyless = _edit_canon(o_mask, o_code, o_spans, o_extra)
    n_bodyless = _edit_canon(n_mask, n_code, n_spans, n_extra)
    if o_bodyless != n_bodyless:
        i = 0
        while i < min(len(o_bodyless), len(n_bodyless)) and o_bodyless[i] == n_bodyless[i]:
            i += 1
        a = o_bodyless[i] if i < len(o_bodyless) else "<end>"
        b = n_bodyless[i] if i < len(n_bodyless) else "<end>"
        return ("the edit changes text outside any function/event body (%r -> %r at token %d); the change loop "
                "compiles bodies, and a State's own code block or a class declaration is written only by "
                "--add/--drop (docs/COMPILE.md)" % (a, b, i))
    vwhy = var_edit_problem(o_vars, n_vars, tr, allowed=allow_vars)
    if vwhy:
        return vwhy
    allow_structs = {d["inline"]["name"].lower() for d in n_vars
                     if d.get("inline") and d["inline"]["kind"] == "struct"
                     and ("var:" + d["name"].lower()) in allow}
    allow_structs |= {d["inline"]["name"].lower() for d in o_vars
                      if d.get("inline") and d["inline"]["kind"] == "struct"
                      and ("var:" + d["name"].lower()) in allow}
    allow_structs |= {struct_spec(a).lower() for a in allow if struct_spec(a)}
    swhy = ust.struct_edit_problem(old, new, tr, allowed=allow_structs)
    if swhy:
        return swhy
    o_all = [(h, o_spans[k]) for k, h in enumerate(o_hdr) if h[0] not in allow]
    n_all = [(h, n_spans[k]) for k, h in enumerate(n_hdr) if h[0] not in allow]
    o_hdr = [h for h in o_hdr if h[0] not in allow]
    n_hdr = [h for h in n_hdr if h[0] not in allow]
    o_rest = [(name, hdr, has) for name, hdr, _mods, has in o_hdr]
    n_rest = [(name, hdr, has) for name, hdr, _mods, has in n_hdr]
    if o_rest != n_rest:
        # A header the writer compiles: the same declaration set, and only a signature changed -- a parameter's
        # type, modifier word, dimension or name, a return type, a parameter added, removed or a return value
        # gained or dropped, or an `array<>` element type / array<->scalar change -- which
        # `apply_signature_edits` writes into the child records (a removal cuts the record with the middle
        # drop's renumber).
        same_set = (len(o_all) == len(n_all)
                    and all(a[0][0] == b[0][0] and a[0][3] == b[0][3] for a, b in zip(o_all, n_all)))
        if not same_set:
            i = 0
            while i < min(len(o_rest), len(n_rest)) and o_rest[i] == n_rest[i]:
                i += 1
            a = " ".join(o_hdr[i][1][:8]) if i < len(o_hdr) else "<none>"
            b = " ".join(n_hdr[i][1][:8]) if i < len(n_hdr) else "<none>"
            return ("the edit changes a function/event declaration's header (%s -> %s); a declaration is "
                    "written by --drop/--add, not by editing its signature (docs/COMPILE.md)" % (a, b))
    for (name, _hdr, omods, _ohas), (_n, _nh, nmods, _nhas) in zip(o_hdr, n_hdr):
        if tuple(sorted(omods)) == tuple(sorted(nmods)):
            continue
        bad = sorted(set(nmods) - set(ffr.MOD_BITS) - set(ffr.ACCESS))
        if bad:
            return ("the declaration %r carries a modifier word the measured FunctionFlags table does not name "
                    "(%s); refused rather than guessing a dword (docs/COMPILE.md)" % (name, ", ".join(bad)))
    return None


def fit_body_size(body, shipped_len):
    """`(body, padded_bytes, problem)` for `--keep-payload-sizes`: pad a shorter body with `Nothing`, refuse a longer.

    `--keep-payload-sizes` keeps every payload at its shipped serialised size -- the conservative shape every
    boot on `docs/L1_READINESS.md` accepted (a payload may in fact change size once the header's size dword is
    rewritten with it, which is the writer's default path). A body compiled from edited source has to land at
    the shipped length, and `tools/uscript-pad.py` fills a gap of any size with `Nothing` statements inserted
    before the top-level `Return`. A body that comes out *longer* cannot be fitted here and is refused by name
    rather than resized.
    """
    if len(body) == shipped_len:
        return body, 0, None
    if len(body) > shipped_len:
        return body, 0, ("the new body is %d bytes, longer than the shipped %d; --keep-payload-sizes cannot "
                         "fit a longer body (docs/L1_READINESS.md)" % (len(body), shipped_len))
    padded, why = sp.pad(body, shipped_len)
    if padded is None:
        return body, 0, "the shorter body cannot be padded to %d bytes: %s" % (shipped_len, why)
    return padded, shipped_len - len(body), None


def fit_text_size(new, shipped):
    """`(new_text, padded_bytes, problem)`: pad a shorter class text with trailing spaces to its shipped byte length.

    The `ScriptText` payload is the text plus a length index and a NUL, so its size is its text's; trailing
    whitespace is ignored by a parser and lands after the last comment, so a shorter edit is padded back rather
    than resizing the payload. A longer edit has no such fix and is refused.
    """
    try:
        nb, sb = len(new.encode("latin1")), len(shipped.encode("latin1"))
    except UnicodeEncodeError:
        return new, 0, "the class text is not latin-1 encodable"
    if nb == sb:
        return new, 0, None
    if nb > sb:
        return new, 0, ("the edited class text is %d bytes, longer than the shipped %d; --keep-payload-sizes "
                        "cannot shorten a class text (docs/L1_READINESS.md)" % (nb, sb))
    pad = sb - nb
    return new + " " * pad, pad, None


def keep_size_message(pname, export_index, name, shipped, got, defaults=False):
    """The `--keep-payload-sizes` refusal for one payload whose serialised size moved.

    A body and a class text are padded back to their shipped length (`fit_body_size`, `fit_text_size`); a
    compiled defaults stream cannot be -- a property block has no padding form, it ends on the payload's last
    byte -- so the message for one says the edit has to keep its block's shipped length rather than offering a
    pad. `defaults_written` in `rebuild_package` marks the payloads a defaults splice touched.
    """
    if defaults:
        return ("%s: payload %d (%s) changes size %d -> %d: a compiled defaults stream cannot be padded, so the "
                "edit has to keep its block's shipped %d bytes (a same-length value builds)"
                % (pname, export_index, name, shipped, got, shipped))
    return ("%s: payload %d (%s) changes size %d -> %d; --keep-payload-sizes cannot pad it"
            % (pname, export_index, name, shipped, got))


def text_payload(raw, text):
    """A `TextBuffer` payload carrying `text`: the prologue and zero run are the payload's own, the length is new.

    `<4-byte word><zero run><compact index length><text><NUL>` (`ue2pkg.text_parts`), and the length counts the NUL.
    The prologue is a per-package constant on stock builds and zero here, so it is copied rather than written.
    """
    parts = ue2pkg.text_parts(raw)
    if not parts or parts[0] == "ambiguous":
        raise ValueError("the text payload's length field does not account for its %d bytes" % len(raw))
    start, off, n = parts
    body = text.encode("latin1")
    return raw[:start] + pw.write_index(len(body) + 1) + body + b"\x00"


def child_text_export(pkg, cls_export):
    for kid in pkg.exports:
        if kid.get("outer") == cls_export["index"] + 1 and pkg.class_name_of(kid) == "TextBuffer" \
                and pkg.name(kid["name"]).lower() == "scripttext":
            return kid
    return None


def _decl_hits(text, fname, state=None):
    """`sd._SRC_FUNC` matches for `fname`, narrowed to one `state` body when a state is named.

    A class text can spell one function name twice -- at class level and again inside a `state` body (a state
    override) -- and the export table holds one record for each (`inventory/header_run_ties.csv` lists 1,984 tied
    rows). The state the edit names separates them the same way `header-run.py`'s pair rule does: `state` `""` is
    class level, a name is that state's body, and `None` leaves the text's own count to decide.
    """
    hits = [m for m in sd._SRC_FUNC.finditer(text) if m.group(2).lower() == fname.lower()]
    if state is not None:
        spans = hr.state_spans(text)
        want = state.lower()
        hits = [m for m in hits if hr.state_of(spans, m.start()).lower() == want]
    return hits


def declaration_export(pkg, kinds, hit, fname, state=None):
    """`[(record, state)]`: the `Function` exports `fname` names under class `hit`, at class level or in a state.

    A `Function`'s owner is its `Outer`, and a state declaration's owner is the `State` export (`Engine.Weapon`
    holds `Spectating.Timer` under the state export, not under the class). The class text carries both the class's
    own declaration and each state's, so an edit names which one by the state -- `STATE.CLASS` order is
    `PACKAGE/CLASS.STATE.FUNCTION`, and `state=None` means "any".
    """
    cls_idx = hit["index"] + 1
    out = []
    for e in pkg.exports:
        if kinds.get(e["index"] + 1) != "Function" or pkg.name(e["name"]).lower() != fname.lower():
            continue
        if e["outer"] == cls_idx:
            out.append((e, ""))
        elif 0 < e["outer"] <= len(pkg.exports):
            o = pkg.exports[e["outer"] - 1]
            if kinds.get(o["index"] + 1) == "State" and o["outer"] == cls_idx:
                out.append((e, pkg.name(o["name"])))
    if state is not None:
        out = [(e, s) for e, s in out if s.lower() == state.lower()]
    return out


def var_spec(fname):
    """`NAME` when a declaration spec names a class-level `var` (`PACKAGE/CLASS.var:NAME`), else None.

    A `var` is a property record of the class's member chain, not a `Function` export: it has no body, no
    signature records and no state owner, and its record's fields are the `var` rule `tools/uscript-vars.py`
    scores. The `var:` prefix keeps the two shapes apart in one spec syntax (a class can spell a `var Foo` and a
    `function Foo()` at once), so `--drop`/`--add`/`--roundtrip` take `PACKAGE/CLASS.var:NAME` beside
    `PACKAGE/CLASS.FUNCTION`.
    """
    if fname and fname.lower().startswith("var:"):
        return fname.split(":", 1)[1]
    return None


def delegate_spec(fname):
    """`NAME` when a declaration spec names a `delegate` (`PACKAGE/CLASS.delegate:NAME`), else None.

    A `delegate` declaration makes the compiler synthesise a `DelegateProperty` export named
    `__<Name>__Delegate`, a member of the class's chain the text does not spell by that name
    (`tools/uscript-vars.py`'s `delegate_holder` bucket). The prefix keeps it apart from a `var` (`var:`) and
    a `function` of the same name in one spec syntax.
    """
    if fname and fname.lower().startswith("delegate:"):
        return fname.split(":", 1)[1]
    return None


def enum_spec(fname):
    """`NAME` when a declaration spec names a class-level `enum` (`PACKAGE/CLASS.enum:NAME`), else None.

    The prefix keeps a standalone `enum NAME { ... };` apart from a `var` (`var:`) and a `delegate`
    (`delegate:`): an `enum` declaration is an `Enum` export of the class's member chain, so its removal is a
    record-set edit the change loop's drop carries (`docs/COMPILE.md`). An `enum` declared inline on a `var`
    line is that record's (`--drop ... var:NAME`).
    """
    if fname and fname.lower().startswith("enum:"):
        return fname.split(":", 1)[1]
    return None


def struct_spec(fname):
    """`NAME` when a declaration spec names a standalone `struct` (`PACKAGE/CLASS.struct:NAME`), else None.

    The prefix keeps a standalone `struct NAME { ... };` declaration apart from a `var` (`var:`), an `enum`
    (`enum:`) and a `delegate` (`delegate:`): a `struct` declaration is a `Struct` export of the class's member
    chain whose members are property records of its own, so its removal is a record-set edit the drop carries
    (`docs/COMPILE.md`). A `struct` declared inline on a `var` line is that record's (`--drop ... var:NAME`).
    """
    if fname and fname.lower().startswith("struct:"):
        return fname.split(":", 1)[1]
    return None


def const_spec(fname):
    """`NAME` when a declaration spec names a class-level `const` (`PACKAGE/CLASS.const:NAME`), else None.

    A `const NAME = VALUE;` declaration is a `Const` export of the class's member chain whose payload is
    `[0][0][Next][length][raw right-hand side][NUL]` (`tools/uscript-consts.py`). The prefix keeps it apart
    from a `var` (`var:`), an `enum` (`enum:`), a `struct` (`struct:`) and a `delegate` (`delegate:`): its
    removal and re-addition are record-set edits the change loop's `--drop`/`--add` carry (`docs/COMPILE.md`).
    """
    if fname and fname.lower().startswith("const:"):
        return fname.split(":", 1)[1]
    return None


def _delegate_spans(text):
    """`[(name, start, end)]` for every active `delegate` declaration in `text` (offsets in `text`'s chars)."""
    masked = hr.compiler_text(text or "")
    out = []
    for m in re.finditer(r"(?mi)^[ \t]*(delegate)\b", masked):
        i = masked.find("(", m.end())
        if i < 0:
            continue
        nm = re.search(r"([A-Za-z_]\w*)\s*$", masked[m.end():i])
        if not nm:
            continue
        d, j = 0, i
        while j < len(masked):
            if masked[j] == "(":
                d += 1
            elif masked[j] == ")":
                d -= 1
                if d == 0:
                    break
            j += 1
        if j >= len(masked) or d:
            continue
        k = j + 1
        while k < len(masked) and masked[k] in " \t\r\n":
            k += 1
        if k < len(masked) and masked[k] == ";":
            end = k + 1
        elif k < len(masked) and masked[k] == "{":
            depth = 0
            while k < len(masked):
                if masked[k] == "{":
                    depth += 1
                elif masked[k] == "}":
                    depth -= 1
                    if depth == 0:
                        break
                k += 1
            if depth:
                continue
            end = k + 1
        else:
            continue
        out.append((nm.group(1), m.start(), end))
    return out


def drop_delegate_declaration(text, dname):
    """`(new_text, (chars, lines))` with the `delegate` declaration `dname` cut out.

    Cuts from the declaration's line through its `;` (or its body's closing brace) and the line ending plus
    one blank line after it, the shape `_var_cut` cuts a `var` statement with. A name with no declaration, or
    with two, is refused rather than guessed.
    """
    hits = [(n, s, e) for n, s, e in _delegate_spans(text) if n.lower() == dname.lower()]
    if not hits:
        raise ValueError("the text declares no `delegate %s`" % dname)
    if len(hits) > 1:
        raise ValueError("the text declares `delegate %s` %d times" % (dname, len(hits)))
    _n, start, end = hits[0]
    cut = end
    for _ in range(2):
        if text.startswith("\r\n", cut):
            cut += 2
        elif text.startswith("\n", cut):
            cut += 1
        else:
            break
    new_text = text[:start] + text[cut:]
    return new_text, (len(text) - len(new_text), text[start:cut].count("\n"))


def drop_enum_declaration(text, ename):
    """`(new_text, (chars, lines))` with the standalone `enum NAME { ... };` declaration cut out.

    The block is the `enum` keyword through its `}` (the span `tools/uscript-enums.py` reads), its
    terminating `;`, and the line ending plus one blank line after it -- the shape `drop_delegate_declaration`
    cuts. An `enum` declared inline on a `var` line belongs to that record (`--drop ... var:NAME`) and is
    refused here; a name the text declares zero or twice is refused rather than guessed.
    """
    decls = [d for d in ue.parse_enum_decls(text) if d["name"].lower() == ename.lower()]
    if not decls:
        raise ValueError("the text declares no `enum %s`" % ename)
    if len(decls) > 1:
        raise ValueError("the text declares `enum %s` %d times" % (ename, len(decls)))
    d = decls[0]
    for v in uv.parse_class_vars(text, masked=uv.active_arms(text))[0]:
        if v["span"][0] <= d["start"] < v["span"][1]:
            raise ValueError("`enum %s` is declared inline on `var %s`; drop the `var` instead"
                             % (ename, v["name"]))
    start, cut = d["start"], d["end"]
    if text.startswith(";", cut):
        cut += 1
    for _ in range(2):
        if text.startswith("\r\n", cut):
            cut += 2
        elif text.startswith("\n", cut):
            cut += 1
        else:
            break
    line_start = text.rfind("\n", 0, start) + 1
    if text[line_start:start].strip() == "":
        start = line_start
    new_text = text[:start] + text[cut:]
    return new_text, (len(text) - len(new_text), text[start:cut].count("\n"))


def enum_declaration_text(text, ename):
    """`(decl_text, next_name, start)` for the standalone `enum` declaration `drop_enum_declaration` cuts.

    The inverse of the drop: the slice is the block from its line through the terminating `;` and the line
    ending(s) the drop consumes, and `start` is its character offset in `text`, so inserting it back at
    `@start` restores the text character for character. A name the text declares zero or twice is refused.
    """
    decls = [d for d in ue.parse_enum_decls(text) if d["name"].lower() == ename.lower()]
    if not decls:
        raise ValueError("the text declares no `enum %s`" % ename)
    if len(decls) > 1:
        raise ValueError("the text declares `enum %s` %d times" % (ename, len(decls)))
    d = decls[0]
    for v in uv.parse_class_vars(text, masked=uv.active_arms(text))[0]:
        if v["span"][0] <= d["start"] < v["span"][1]:
            raise ValueError("`enum %s` is declared inline on `var %s`; drop the `var` instead"
                             % (ename, v["name"]))
    start, cut = d["start"], d["end"]
    if text.startswith(";", cut):
        cut += 1
    for _ in range(2):
        if text.startswith("\r\n", cut):
            cut += 2
        elif text.startswith("\n", cut):
            cut += 1
        else:
            break
    line_start = text.rfind("\n", 0, start) + 1
    if text[line_start:start].strip() == "":
        start = line_start
    after = next((x for x in ue.parse_enum_decls(text) if x["start"] >= cut), None)
    return text[start:cut], (after["name"] if after else None), start


def drop_const_declaration(text, cname):
    """`(new_text, (chars, lines))` with the `const NAME = VALUE;` declaration line cut out.

    `tools/uscript-consts.py`'s declaration spans cover the line from its start through the `;`; the cut
    takes that and the line ending(s) plus one blank line after it -- the shape `drop_delegate_declaration`
    cuts. A name the text declares zero or twice is refused rather than guessed.
    """
    decls = [d for d in uc.parse_const_decls(text) if d["name"].lower() == cname.lower()]
    if not decls:
        raise ValueError("the text declares no `const %s`" % cname)
    if len(decls) > 1:
        raise ValueError("the text declares `const %s` %d times" % (cname, len(decls)))
    d = decls[0]
    start, cut = d["start"], d["end"]
    for _ in range(2):
        if text.startswith("\r\n", cut):
            cut += 2
        elif text.startswith("\n", cut):
            cut += 1
        else:
            break
    new_text = text[:start] + text[cut:]
    return new_text, (len(text) - len(new_text), text[start:cut].count("\n"))


def const_declaration_text(text, cname):
    """`(decl_text, next_name, start)` for the `const` declaration `drop_const_declaration` cuts.

    The inverse of the drop: the slice is the line from its start through the line ending(s) the drop
    consumes, and `start` is its offset, so inserting it back at `@start` restores the text character for
    character. A name the text declares zero or twice is refused.
    """
    decls = [d for d in uc.parse_const_decls(text) if d["name"].lower() == cname.lower()]
    if not decls:
        raise ValueError("the text declares no `const %s`" % cname)
    if len(decls) > 1:
        raise ValueError("the text declares `const %s` %d times" % (cname, len(decls)))
    d = decls[0]
    start, cut = d["start"], d["end"]
    for _ in range(2):
        if text.startswith("\r\n", cut):
            cut += 2
        elif text.startswith("\n", cut):
            cut += 1
        else:
            break
    after = next((x for x in uc.parse_const_decls(text) if x["start"] >= cut), None)
    return text[start:cut], (after["name"] if after else None), start


def drop_struct_declaration(text, sname):
    """`(new_text, (chars, lines))` with the standalone `struct NAME { ... };` declaration cut out.

    The block is the `struct` keyword through its `}` (the span `tools/uscript-structs.py` reads), its
    terminating `;`, and the line ending plus one blank line after it -- the shape `drop_enum_declaration`
    cuts. A `struct` declared inline on a `var` line belongs to that record (`--drop ... var:NAME`) and is
    refused here; a name the text declares zero or twice is refused rather than guessed.
    """
    decls = [d for d in ust.parse_struct_decls(text) if d["name"].lower() == sname.lower()]
    if not decls:
        raise ValueError("the text declares no `struct %s`" % sname)
    if len(decls) > 1:
        raise ValueError("the text declares `struct %s` %d times" % (sname, len(decls)))
    d = decls[0]
    for v in uv.parse_class_vars(text, masked=uv.active_arms(text))[0]:
        if v["span"][0] <= d["start"] < v["span"][1]:
            raise ValueError("`struct %s` is declared inline on `var %s`; drop the `var` instead"
                             % (sname, v["name"]))
    start, cut = d["start"], d["end"]
    if text.startswith(";", cut):
        cut += 1
    for _ in range(2):
        if text.startswith("\r\n", cut):
            cut += 2
        elif text.startswith("\n", cut):
            cut += 1
        else:
            break
    line_start = text.rfind("\n", 0, start) + 1
    if text[line_start:start].strip() == "":
        start = line_start
    new_text = text[:start] + text[cut:]
    return new_text, (len(text) - len(new_text), text[start:cut].count("\n"))


def struct_declaration_text(text, sname):
    """`(decl_text, next_name, start)` for the standalone `struct` declaration `drop_struct_declaration` cuts."""
    decls = [d for d in ust.parse_struct_decls(text) if d["name"].lower() == sname.lower()]
    if not decls:
        raise ValueError("the text declares no `struct %s`" % sname)
    if len(decls) > 1:
        raise ValueError("the text declares `struct %s` %d times" % (sname, len(decls)))
    d = decls[0]
    for v in uv.parse_class_vars(text, masked=uv.active_arms(text))[0]:
        if v["span"][0] <= d["start"] < v["span"][1]:
            raise ValueError("`struct %s` is declared inline on `var %s`; drop the `var` instead"
                             % (sname, v["name"]))
    start, cut = d["start"], d["end"]
    if text.startswith(";", cut):
        cut += 1
    for _ in range(2):
        if text.startswith("\r\n", cut):
            cut += 2
        elif text.startswith("\n", cut):
            cut += 1
        else:
            break
    line_start = text.rfind("\n", 0, start) + 1
    if text[line_start:start].strip() == "":
        start = line_start
    after = next((x for x in ust.parse_struct_decls(text) if x["start"] >= cut), None)
    return text[start:cut], (after["name"] if after else None), start


def delegate_declaration_text(text, dname):
    """`(decl_text, next_name, start)` for the `delegate` declaration `drop_delegate_declaration` cuts."""
    hits = [(n, s, e) for n, s, e in _delegate_spans(text) if n.lower() == dname.lower()]
    if not hits:
        raise ValueError("the text declares no `delegate %s`" % dname)
    if len(hits) > 1:
        raise ValueError("the text declares `delegate %s` %d times" % (dname, len(hits)))
    _n, start, cut = hits[0]
    for _ in range(2):
        if text.startswith("\r\n", cut):
            cut += 2
        elif text.startswith("\n", cut):
            cut += 1
        else:
            break
    after = next((n for n, s, _e in _delegate_spans(text) if s >= cut), None)
    return text[start:cut], after, start


def delegate_signature(decl):
    """`(return type, params, locals)` for a bodyless `delegate` declaration, via `signature_of`'s reader.

    The declaration shapes in the corpus are `delegate Name(...);`, `delegate Type Name(...);` and
    `delegate function Name(...);` (80 declarations, 65 bodyless with `0x120000` and body `04 0b 47`, 15 with
    a body whose script this writer does not compile). The `delegate` (and an optional `function`/`event`
    keyword) is rewritten to `function` and the same signature reader the `--add` path uses reads it; a
    body-bearing declaration is refused by name rather than written with an empty body.
    """
    text = decl.strip()
    m = re.match(r"(?is)^delegate\s+(?:(?:function|event)\s+)?", text)
    if not m:
        raise ValueError("the declaration does not open on delegate")
    rest = text[m.end():]
    # A declaration with a body (`delegate bool OnKeyType(...) { return false; }`) parses the same signature:
    # the body is the emitter's bytes (`--add` reads them by the same key a Function uses). A `local` inside the
    # body is not a delegate's local record, so the signature reader sees the declaration only up to its `{`.
    head = rest.split("{", 1)[0] if "{" in rest else rest
    ret, params, locals_ = signature_of("function " + head)
    if locals_:
        raise ValueError("a delegate declaration declares no locals")
    return ret, params, locals_


def delegate_record_positions(pkg, kinds, cls_export, decl, dname):
    """`--at` positions for a `--roundtrip` delegate add, in the writer's append order.

    Append order is the `Function`, its parameters in declaration order, its `ReturnValue`, then the
    `__<Name>__Delegate` `DelegateProperty`; the positions are the shipped export numbers of the same records.
    `None` when the declaration does not parse or a record is absent (the round trip then compares at the tail).
    """
    if cls_export is None:
        return None
    fes = delegate_function_export(pkg, kinds, cls_export, dname)
    hds = delegate_declaration_export(pkg, kinds, cls_export, dname)
    if len(fes) != 1 or len(hds) != 1:
        return None
    try:
        ret, params, _l = delegate_signature(decl)
    except ValueError:
        return None
    fe = fes[0]
    kids = {pkg.name(x["name"]).lower(): x["index"] + 1 for x in pkg.exports if x["outer"] == fe["index"] + 1}
    want = [p[2].lower() for p in params] + (["returnvalue"] if ret else [])
    if any(w not in kids for w in want):
        return None
    return [fe["index"] + 1] + [kids[w] for w in want] + [hds[0]["index"] + 1]


def struct_declaration_export(pkg, kinds, hit, sname):
    """The class's `Struct` export named `sname` (a struct declaration's export is a member of the class)."""
    return [e for e in pkg.exports if kinds.get(e["index"] + 1) == "Struct"
            and e["outer"] == hit["index"] + 1 and pkg.name(e["name"]).lower() == sname.lower()]


def resolve_struct_base(pkg, kinds, sname, base):
    """The signed reference a struct's `extends <base>` carries: this package's Struct export or its import."""
    if not base:
        return 0
    want = base.lower()
    cands = [e["index"] + 1 for e in pkg.exports if kinds.get(e["index"] + 1) == "Struct"
             and pkg.name(e["name"]).lower() == want]
    imps = [-(i + 1) for i, imp in enumerate(pkg.imports)
            if pkg.name(imp["class"]) == "Struct" and pkg.name(imp["name"]).lower() == want]
    if len(cands) == 1 and not imps:
        return cands[0]
    if len(imps) == 1 and not cands:
        return imps[0]
    raise ValueError("the base %r resolves to %d Struct export(s) and %d import(s); cannot write Super"
                     % (base, len(cands), len(imps)))


_STRUCT_MEMBER_TYPES = None


def _struct_member_types_csv():
    """`{struct (lower): [declared member type]}` from the committed struct-member census."""
    global _STRUCT_MEMBER_TYPES
    if _STRUCT_MEMBER_TYPES is None:
        out = collections.defaultdict(list)
        path = os.path.join(ROOT, "inventory", "struct_members.csv")
        if os.path.exists(path):
            with open(path, newline="", encoding="utf-8") as fh:
                for row in csv.DictReader(fh):
                    if row.get("struct"):
                        out[row["struct"].lower()].append(row.get("type") or "")
        _STRUCT_MEMBER_TYPES = out
    return _STRUCT_MEMBER_TYPES


def struct_type_word(name, decl_map=None, seen=None):
    """The `StructProperty` type word: `0x400000` when the struct's closure holds a `string` or `array<...>`.

    Measured on **1,006 of 1,006** class-level `StructProperty` records in `inventory/class_var_records.csv`:
    the bit is set exactly for a struct whose own or nested members include a `string` (or `name`? no -- a
    `name`/class/object/pointer member does not set it: `HitFxData`, `AnimRep`, `Orientation` stay 0) or an
    `array<...>` member. `decl_map` is the edited text's own struct declarations when the struct is not in the
    census yet (an inline one a run is adding); otherwise the committed `inventory/struct_members.csv` is read.
    The scored census is `inventory/struct_type_words.csv` (`tools/uscript-structs.py --type-words`, 1,006 of
    1,006 class-level records), and `type_word_checked` / `element_spec` / the add paths all consult this
    rule when the function-owned census has no row for the struct type.
    """
    key = re.sub(r"^(?:struct|enum)\s+", "", (name or "").strip(), flags=re.I)
    key = key.split(".")[-1].strip().lower()
    seen = set() if seen is None else seen
    if not key or key in seen:
        return 0
    seen.add(key)
    members = (decl_map or {}).get(key)
    if members is None:
        members = _struct_member_types_csv().get(key)
    for typ in members or ():
        t = re.sub(r"\s+", " ", (typ or "").strip()).lower()
        t = re.sub(r"^(?:struct|enum)\s+", "", t)
        if t.startswith("string") or re.match(r"^array\s*<", t):
            return 0x400000
        base = t.split()[-1] if t else ""
        if base in ("int", "bool", "byte", "float", "name", "pointer", "string") or not base:
            continue
        if base.startswith(("class<", "object", "actor")) or base in ("object", "class"):
            continue
        if struct_type_word(base, decl_map, seen):
            return 0x400000
    return 0


def add_struct_export(pkg, kinds, blobs, hit, cls_name, sname, sdecl, new_text, pname, st, problems,
                      link=None, name_flags=None):
    """Append the `Struct` export an inline `struct NAME { ... } Var;` declaration compiles to, with its members.

    Shared by `--add PACKAGE/CLASS.var:NAME=FILE` for a `var` that declares its `struct` inline
    (`var struct BeaconInfo { ... } Beacons[32];`, 2 over the corpus): the `Struct` export is a member of the
    class chain whose front is `[0][Super][Next][0][Children][FriendlyName]` followed by the `StructFlags` dword
    and 12 zero bytes (`inventory/struct_exports.csv`), each declared member is a property record whose `outer`
    is the `Struct` export and whose `Next` chains in declaration order, and the `var` record's type reference
    names the new export. `sdecl` is the parsed declaration (`uscript-structs.py`), `new_text` the class text
    with it in place. Returns `(new_index, link_next)` or `(None, None)` with the reason appended to `problems`.
    """
    if sdecl.get("problems"):
        problems.append("%s.struct %s: %s" % (cls_name, sname, "; ".join(sdecl["problems"])))
        return None, None
    try:
        base_ref = resolve_struct_base(pkg, kinds, sname, sdecl.get("base"))
    except ValueError as exc:
        problems.append("%s.struct %s: %s" % (cls_name, sname, exc))
        return None, None
    words = PROPERTY_WORDS or load_type_words()
    anc = ancestor_texts(pkg, hit, os.path.dirname(getattr(pkg, "path", "") or ""))
    specs = []
    for m in sdecl["members"]:
        if m.get("inline"):
            problems.append("%s.struct %s: member %s declares an inline `%s`; not built here"
                            % (cls_name, sname, m["name"], m["inline"].get("kind")))
            return None, None
        bad = uv.unfitted(m["modifiers"])
        if bad:
            problems.append("%s.struct %s member %s: modifier(s) %s have no measured bit"
                            % (cls_name, sname, m["name"], ", ".join(bad)))
            return None, None
        try:
            kind_k, ref_type = property_kind(m["type"], pkg, kinds)
            dim = resolve_dim(m.get("dim"), new_text, anc) if m.get("dim") is not None else 1
            if dim is None:
                raise ValueError("the declared dimension [%s] does not resolve" % m.get("dim"))
            word = type_word(kind_k, ref_type, words)
            if word is None:
                raise ValueError("the type-word census carries two words for %r" % ref_type)
            if (kind_k, (ref_type or "").lower()) not in words:
                modal = words.get((kind_k, ""))
                if modal:
                    word = modal
                elif kind_k == "StructProperty" and ref_type:
                    dmap = {x["name"].lower(): [mm["type"] for mm in x["members"]]
                            for x in ust.parse_struct_decls(new_text)}
                    word = struct_type_word(ref_type, dmap)
                elif kind_k == "ArrayProperty" and ref_type:
                    raise ValueError("the census carries no flag word for the %s type %r" % (kind_k, ref_type))
        except ValueError as exc:
            problems.append("%s.struct %s member %s: %s" % (cls_name, sname, m["name"], exc))
            return None, None
        inner = None
        if kind_k == "ArrayProperty":
            try:
                ek, _eref, eword, emeta, erefnum = element_spec(pkg, kinds, words, ref_type)
            except ValueError as exc:
                problems.append("%s.struct %s member %s: %s" % (cls_name, sname, m["name"], exc))
                return None, None
            if (ek, (ref_type or "").lower()) not in words and ek != "StructProperty":
                modal = words.get((ek, ""))
                if modal:
                    eword = modal
                else:
                    problems.append("%s.struct %s member %s: the census carries no flag word for the element "
                                    "type %r (%s)" % (cls_name, sname, m["name"], ref_type, ek))
                    return None, None
            inner_cls = record_class(pkg, ek)
            if inner_cls is None:
                problems.append("%s.struct %s member %s: the imports name no %s record class"
                                % (cls_name, sname, m["name"], ek))
                return None, None
            inner = {"kind": ek, "class": inner_cls, "num": None,
                     "payload": property_payload(0, eword, erefnum, 1, emeta, ek)}
        kcls = record_class(pkg, kind_k)
        if kcls is None:
            problems.append("%s.struct %s member %s: the imports name no %s record class"
                            % (cls_name, sname, m["name"], kind_k))
            return None, None
        specs.append({"d": m, "kind": kind_k, "ref_type": ref_type, "dim": dim, "word": word,
                      "inner": inner, "kcls": kcls, "cat": uv.category_name(m, sname),
                      "cat_index": 0, "name_index": None, "num": None})
    scls = record_class(pkg, "Struct")
    if scls is None:
        problems.append("%s.struct %s: the imports name no Struct record class" % (cls_name, sname))
        return None, None
    # Names: the struct's own, every member's name, and every Category it writes.
    def _name_index(token):
        idx = next((i for i in range(len(pkg.names or [])) if pkg.name(i).lower() == token.lower()), None)
        if idx is None:
            idx = len(pkg.names)
            pkg.names.append((token, NAME_FLAGS if name_flags is None else name_flags))
            st["add_names"] = st.get("add_names", 0) + 1
        return idx
    name_index = _name_index(sname)
    for sp in specs:
        sp["name_index"] = _name_index(sp["d"]["name"])
        if sp["cat"] is not None:
            sp["cat_index"] = _name_index(sp["cat"])
    struct_num = len(pkg.exports) + 1
    cursor = struct_num + 1
    for sp in specs:
        sp["num"] = cursor
        cursor += 1
        if sp["inner"] is not None:
            sp["inner"]["num"] = cursor
            cursor += 1
    # Link the Struct export into the class's Children chain by declaration position (the chain visits
    # members in descending text position, as `add_enum_export` does for an Enum).
    pred, forced_next = None, None
    link_rec = None
    tagged = [l for l in list(link or []) if len(l) > 4
              and l[4].split(":", 1)[-1].lower() == sname.lower()]
    for lrec in (tagged or list(link or [])):
        owner_name, own_name, kind_want, slot_want = lrec[:4]
        cand = next((c for c in pkg.exports
                     if pkg.name(c["name"]).lower() == own_name.lower()
                     and kinds.get(c["index"] + 1) == kind_want
                     and (not owner_name or (0 < c["outer"] <= len(pkg.exports)
                                             and pkg.name(pkg.exports[c["outer"] - 1]["name"]).lower()
                                             == owner_name.lower()))), None)
        if cand is not None:
            link_rec = (cand, slot_want)
            break
    if link_rec is not None:
        pred = None if link_rec[1] == 3 else link_rec[0]
    else:
        chain = member_chain(pkg, kinds, blobs, hit)
        starts = {d["name"].lower(): d["start"] for d in ust.parse_struct_decls(new_text)}
        s_pos = [i for i, (_n, k, _x) in enumerate(chain) if k == "Struct"]
        if s_pos:
            target = None
            for i in s_pos:
                st_start = starts.get(pkg.name(chain[i][0]["name"]).lower(), 0)
                if st_start < sdecl["start"]:
                    target = i
                    break
            if target is not None:
                forced_next = chain[target][0]["index"] + 1
                pred = chain[target - 1][0] if target > 0 else None
            else:
                last_i = s_pos[-1]
                pred = chain[last_i][0]
                forced_next = chain[last_i][2]
        elif chain:
            pred = chain[-1][0]
            forced_next = chain[-1][2]
    try:
        link_next = link_member(pkg, blobs, hit, pred, struct_num, st, new_next=forced_next)
    except (ValueError, IndexError, sd.Refused, struct.error) as exc:
        problems.append("%s.struct %s: the chain does not link (%s)" % (cls_name, sname, exc))
        return None, None
    rec_flags = export_flags(pkg, kinds)
    first_member = specs[0]["num"] if specs else 0
    payload = (b"".join(pw.write_index(v) for v in (0, base_ref, link_next, 0, first_member, name_index))
               + struct.pack("<I", ust.struct_flags_word(sdecl["mods"])) + b"\x00" * 12)
    pkg.exports.append({"index": struct_num - 1, "class": scls, "super": base_ref,
                        "outer": hit["index"] + 1, "name": name_index, "flags": rec_flags,
                        "size": len(payload), "offset": max(e["offset"] + e["size"] for e in pkg.exports)})
    blobs[struct_num - 1] = payload
    kinds[struct_num] = "Struct"
    st["add_rows"] = st.get("add_rows", 0) + 1
    for i, sp in enumerate(specs):
        m_num = sp["num"]
        mnext = specs[i + 1]["num"] if i + 1 < len(specs) else 0
        kind_k = sp["kind"]
        ref = sp["inner"]["num"] if sp["inner"] is not None else (
            resolve_or_import(pkg, kinds, sp["ref_type"]) if sp["ref_type"] else 0)
        meta = type_reference(pkg, kinds, "Class") if kind_k == "ClassProperty" else 0
        # Every struct member record the corpus ships carries 0x80000 (854 of 854; a class-level `var` does
        # not): the member-record baseline bit, measured over `inventory/struct_exports.csv`'s members.
        flags = (sp["word"] | uv.rule_bits(sp["d"]["modifiers"]) | 0x80000) & 0xFFFFFFFF
        if sp["cat"] is not None:
            flags |= 0x1
        mpay = (pw.write_index(0) + pw.write_index(0) + pw.write_index(mnext)
                + struct.pack("<i", sp["dim"]) + struct.pack("<I", flags)
                + pw.write_index(sp["cat_index"])
                + ((pw.write_index(meta) if meta else b"")
                   + (pw.write_index(ref) if (ref or kind_k == "ByteProperty") else b"")))
        pkg.exports.append({"index": m_num - 1, "class": sp["kcls"], "super": 0,
                            "outer": struct_num, "name": sp["name_index"], "flags": rec_flags,
                            "size": len(mpay),
                            "offset": max(e["offset"] + e["size"] for e in pkg.exports)})
        blobs[m_num - 1] = mpay
        kinds[m_num] = kind_k
        st["add_rows"] = st.get("add_rows", 0) + 1
        if sp["inner"] is not None:
            inum = sp["inner"]["num"]
            pkg.exports.append({"index": inum - 1, "class": sp["inner"]["class"], "super": 0,
                                "outer": m_num, "name": sp["name_index"], "flags": rec_flags,
                                "size": len(sp["inner"]["payload"]),
                                "offset": max(e["offset"] + e["size"] for e in pkg.exports)})
            blobs[inum - 1] = sp["inner"]["payload"]
            kinds[inum] = sp["inner"]["kind"]
            st["add_rows"] = st.get("add_rows", 0) + 1
    return struct_num - 1, link_next


def add_enum_export(pkg, kinds, blobs, hit, cls_name, ename, de, new_text, pname, st, problems,
                    link=None, name_flags=None):
    """Append the `Enum` export an enum declaration compiles to and link it into the class member chain.

    Returns `(new_index, link_next)` or `(None, None)` with the reason appended to `problems`. Shared by
    `--add PACKAGE/CLASS.enum:NAME=FILE` and `--add PACKAGE/CLASS.var:NAME=FILE` for a `var` that declares its
    `enum` inline (`var() enum E { ... } X;`): the `Enum` export is a member of the class chain and the
    `ByteProperty` record's type reference names it. `de` is the parsed declaration (`uscript-enums.py`),
    `new_text` the class text with it in place.
    """
    if any(not re.match(r"^[A-Za-z_]\w*$", tok) for tok in de["entries"]):
        problems.append("%s.enum %s: an entry is not an identifier" % (cls_name, ename))
        return None, None
    ent_idx = []
    for tok in de["entries"]:
        idx = next((i for i in range(len(pkg.names or [])) if pkg.name(i).lower() == tok.lower()), None)
        if idx is None:
            idx = len(pkg.names)
            pkg.names.append((tok, NAME_FLAGS if name_flags is None else name_flags))
            st["add_names"] += 1
        ent_idx.append(idx)
    name_index = next((i for i in range(len(pkg.names or []))
                       if pkg.name(i).lower() == ename.lower()), None)
    if name_index is None:
        name_index = len(pkg.names)
        pkg.names.append((ename, NAME_FLAGS if name_flags is None else name_flags))
        st["add_names"] += 1
    ecls = record_class(pkg, "Enum")
    if ecls is None:
        problems.append("%s: the imports name no Enum record class" % pname)
        return None, None
    new_index = len(pkg.exports)
    # The predecessor: a round trip's drop recorded the member that relinked across the removed export
    # (`link`); otherwise by declaration position among the class's enums -- the corpus chains them in
    # descending declaration order, so the new one goes in front of the first enum declared before it,
    # after the last enum when it is earliest, or at the chain's tail when the class has none yet.
    pred, forced_next = None, None
    link_rec = None
    lrecs = list(link or [])
    tagged = [l for l in lrecs if len(l) > 4 and l[4].split(":", 1)[-1].lower() == ename.lower()]
    if tagged:
        lrecs = tagged
    for lrec in lrecs:
        owner_name, own_name, kind_want, slot_want = lrec[:4]
        cand = next((c for c in pkg.exports
                     if pkg.name(c["name"]).lower() == own_name.lower()
                     and kinds.get(c["index"] + 1) == kind_want
                     and (not owner_name or (0 < c["outer"] <= len(pkg.exports)
                                             and pkg.name(pkg.exports[c["outer"] - 1]["name"]).lower()
                                             == owner_name.lower()))), None)
        if cand is not None:
            link_rec = (cand, slot_want)
            break
    if link_rec is not None:
        if link_rec[1] == 3:
            pred = None
        else:
            pred = link_rec[0]
    else:
        chain = member_chain(pkg, kinds, blobs, hit)
        enum_starts = {d["name"].lower(): d["start"] for d in ue.parse_enum_decls(new_text)}
        enum_pos = [i for i, (_n, k, _x) in enumerate(chain) if k == "Enum"]
        if enum_pos:
            target = None
            for i in enum_pos:
                en_start = enum_starts.get(pkg.name(chain[i][0]["name"]).lower(), 0)
                if en_start < de["start"]:
                    target = i
                    break
            if target is not None:
                forced_next = chain[target][0]["index"] + 1
                pred = chain[target - 1][0] if target > 0 else None
            else:
                last_i = enum_pos[-1]
                pred = chain[last_i][0]
                forced_next = chain[last_i][2]
        elif chain:
            pred = chain[-1][0]
            forced_next = chain[-1][2]
    try:
        link_next = link_member(pkg, blobs, hit, pred, new_index + 1, st, new_next=forced_next)
    except (ValueError, IndexError, sd.Refused, struct.error) as exc:
        problems.append("%s.enum %s: the chain does not link (%s)" % (cls_name, ename, exc))
        return None, None
    payload = ue.enum_payload(link_next, ent_idx)
    rec_flags = export_flags(pkg, kinds)
    pkg.exports.append({"index": new_index, "class": ecls, "super": 0, "outer": hit["index"] + 1,
                        "name": name_index, "flags": rec_flags, "size": len(payload),
                        "offset": max(e["offset"] + e["size"] for e in pkg.exports)})
    blobs[new_index] = payload
    kinds[new_index + 1] = "Enum"
    st["add_rows"] = st.get("add_rows", 0) + 1
    return new_index, link_next


def add_const_export(pkg, kinds, blobs, hit, cls_name, cname, cdecl, new_text, pname, st, problems,
                     link=None, name_flags=None):
    """Append the `Const` export a `const NAME = VALUE;` declaration compiles to and link it into the chain.

    The payload is `[0][0][Next][length][raw right-hand side][NUL]` (`tools/uscript-consts.py`), the raw
    right-hand side verbatim from the declaration; only a literal value (`literal_kind`) is written, because
    the emitter substitutes only a literal at a const's sites (`docs/COMPILE.md`). The chain order is the
    declaration's: the corpus chains a class's `Const`s in descending declaration order (62 of 62 classes
    with two or more), so the new record goes in front of the first one declared before it. `link` is a
    round trip's recorded drop link. Returns `(new_index, link_next)` or `(None, None)`.
    """
    if uc.literal_kind(cdecl["value"]) is None:
        problems.append("%s.const %s: the value `%s` is not a literal the emitter substitutes"
                        % (cls_name, cname, cdecl["value"].strip()[:40]))
        return None, None
    name_index = next((i for i in range(len(pkg.names or []))
                       if pkg.name(i).lower() == cname.lower()), None)
    if name_index is None:
        name_index = len(pkg.names)
        pkg.names.append((cname, NAME_FLAGS if name_flags is None else name_flags))
        st["add_names"] += 1
    ecls = record_class(pkg, "Const")
    if ecls is None:
        problems.append("%s: the imports name no Const record class" % pname)
        return None, None
    new_index = len(pkg.exports)
    pred, forced_next = None, None
    link_rec = None
    lrecs = list(link or [])
    tagged = [l for l in lrecs if len(l) > 4 and l[4].split(":", 1)[-1].lower() == cname.lower()]
    if tagged:
        lrecs = tagged
    for lrec in lrecs:
        owner_name, own_name, kind_want, slot_want = lrec[:4]
        cand = next((c for c in pkg.exports
                     if pkg.name(c["name"]).lower() == own_name.lower()
                     and kinds.get(c["index"] + 1) == kind_want
                     and (not owner_name or (0 < c["outer"] <= len(pkg.exports)
                                             and pkg.name(pkg.exports[c["outer"] - 1]["name"]).lower()
                                             == owner_name.lower()))), None)
        if cand is not None:
            link_rec = (cand, slot_want)
            break
    if link_rec is not None:
        pred = None if link_rec[1] == 3 else link_rec[0]
    else:
        chain = member_chain(pkg, kinds, blobs, hit)
        decl_starts = {d["name"].lower(): d["start"] for d in uc.parse_const_decls(new_text)}
        const_pos = [i for i, (_n, k, _x) in enumerate(chain) if k == "Const"]
        if const_pos:
            target = None
            for i in const_pos:
                cn_start = decl_starts.get(pkg.name(chain[i][0]["name"]).lower(), 0)
                if cn_start < cdecl["start"]:
                    target = i
                    break
            if target is not None:
                forced_next = chain[target][0]["index"] + 1
                pred = chain[target - 1][0] if target > 0 else None
            else:
                last_i = const_pos[-1]
                pred = chain[last_i][0]
                forced_next = chain[last_i][2]
        elif chain:
            pred = chain[-1][0]
            forced_next = chain[-1][2]
    try:
        link_next = link_member(pkg, blobs, hit, pred, new_index + 1, st, new_next=forced_next)
    except (ValueError, IndexError, sd.Refused, struct.error) as exc:
        problems.append("%s.const %s: the chain does not link (%s)" % (cls_name, cname, exc))
        return None, None
    payload = uc.const_payload(link_next, cdecl["value"])
    rec_flags = CONST_EXPORT_FLAGS
    pkg.exports.append({"index": new_index, "class": ecls, "super": 0, "outer": hit["index"] + 1,
                        "name": name_index, "flags": rec_flags, "size": len(payload),
                        "offset": max(e["offset"] + e["size"] for e in pkg.exports)})
    blobs[new_index] = payload
    kinds[new_index + 1] = "Const"
    st["add_rows"] = st.get("add_rows", 0) + 1
    return new_index, link_next


def enum_declaration_export(pkg, kinds, hit, ename):
    """The class's `Enum` export named `ename` (a standalone declaration's `Enum` is a member of the class)."""
    return [e for e in pkg.exports if kinds.get(e["index"] + 1) == "Enum"
            and e["outer"] == hit["index"] + 1 and pkg.name(e["name"]).lower() == ename.lower()]


def const_declaration_export(pkg, kinds, hit, cname):
    """The class's `Const` export named `cname` (a `const` declaration is a member of the class's chain)."""
    return [e for e in pkg.exports if kinds.get(e["index"] + 1) == "Const"
            and e["outer"] == hit["index"] + 1 and pkg.name(e["name"]).lower() == cname.lower()]


def delegate_declaration_export(pkg, kinds, hit, dname):
    """The class's `DelegateProperty` record named `__<dname>__Delegate` under `hit`."""
    want = ("__%s__delegate" % dname).lower()
    return [e for e in pkg.exports if kinds.get(e["index"] + 1) == "DelegateProperty"
            and e["outer"] == hit["index"] + 1 and pkg.name(e["name"]).lower() == want]


def delegate_function_export(pkg, kinds, hit, dname):
    """The `Function` record a `delegate` declaration makes: the class's own function of that name.

    The compiler writes both a `Function` (the callable signature, with its parameter and return records) and
    the `__<Name>__Delegate` `DelegateProperty`; both are members of the class's chain and both go with the
    declaration.
    """
    return [e for e in pkg.exports if kinds.get(e["index"] + 1) == "Function"
            and e["outer"] == hit["index"] + 1 and pkg.name(e["name"]).lower() == dname.lower()]


def var_declaration_export(pkg, kinds, hit, vname):
    """The class-level property record exports that carry `vname` under the class `hit`."""
    cls_idx = hit["index"] + 1
    return [e for e in pkg.exports
            if (kinds.get(e["index"] + 1) in PROPERTY_KINDS or kinds.get(e["index"] + 1) == "PointerProperty")
            and e["outer"] == cls_idx and pkg.name(e["name"]).lower() == vname.lower()]


def _var_decl_hit(text, vname, masked=None):
    """`(decls, decl)` for the one depth-0 `var` declaration named `vname`, refusing a missing or double one."""
    decls, _prob = uv.parse_class_vars(text, masked=uv.active_arms(text) if masked is None else masked)
    hits = [d for d in decls if d["name"].lower() == vname.lower()]
    if not hits:
        raise ValueError("the text declares no `var %s`" % vname)
    if len(hits) > 1:
        raise ValueError("the text declares `var %s` %d times" % (vname, len(hits)))
    return decls, hits[0]


def _var_cut(text, d, vname, decls):
    """`(start, cut)` for one `var` statement: the statement's line ending and one blank line after it."""
    same = [x for x in decls if x["span"] == d["span"]]
    if len(same) > 1:
        raise ValueError("the `var` statement that declares %s also declares %s; a cut would take them all"
                         % (vname, ", ".join(x["name"] for x in same if x["name"].lower() != vname.lower())))
    start, cut = d["span"]
    for _ in range(2):
        if text.startswith("\r\n", cut):
            cut += 2
        elif text.startswith("\n", cut):
            cut += 1
        else:
            break
    return start, cut


def _var_statement_declarators(raw, same):
    """`(body_start, [(start, end), ...])` for the comma-separated declarators of one `var` statement."""
    if not raw.endswith(";"):
        raise ValueError("the `var` statement does not end on its `;`")
    semi = len(raw) - 1
    m = re.match(r"\s*var\s*(?:\([^)]*\))?\s*", raw, re.I)
    i = m.end() if m else 0
    while True:
        m2 = re.match(r"([A-Za-z_]\w*)\s+", raw[i:semi])
        if m2 and m2.group(1).lower() in uv.MOD_WORDS:
            i += m2.end()
        else:
            break
    body = raw[i:semi]
    segs, depth, cur = [], 0, 0
    for k, c in enumerate(body):
        if c in "<([{":
            depth += 1
        elif c in ">)]}":
            depth = max(0, depth - 1)
        elif c == "," and depth == 0:
            segs.append((i + cur, i + k))
            cur = k + 1
    segs.append((i + cur, i + len(body)))
    if len(segs) != len(same):
        raise ValueError("the `var` statement splits into %d declarator(s), not %d"
                         % (len(segs), len(same)))
    for idx, (a, b) in enumerate(segs):
        seg = raw[a:b].strip()
        d = same[idx]
        if idx == 0:
            if not re.search(r"(?<![A-Za-z0-9_])%s(?:\s*\[[^\]]*\])?$" % re.escape(d["name"]), seg):
                raise ValueError("the first `var` declarator does not name %r" % d["name"])
        elif not re.match(r"(?i)^%s(?:\s*\[[^\]]*\])?$" % re.escape(d["name"]), seg):
            raise ValueError("the `var` declarator %r does not read as %r" % (seg[:40], d["name"]))
    return i, segs


def _drop_var_declarator(raw, same, vname):
    """The one `var` statement `raw` with the declarator named `vname` removed, the rest kept."""
    idx = next((k for k, x in enumerate(same) if x["name"].lower() == vname.lower()), None)
    if idx is None:
        raise ValueError("the `var` statement does not declare %r" % vname)
    _bs, segs = _var_statement_declarators(raw, same)
    if len(segs) < 2:
        raise ValueError("the `var` statement declares only %r" % vname)
    if idx == 0:
        seg0 = raw[segs[0][0]:segs[0][1]]
        m = re.search(r"(?<![A-Za-z0-9_])%s(?:\s*\[[^\]]*\])?\s*$" % re.escape(same[0]["name"]), seg0)
        if not m or not seg0[:m.start()].strip():
            raise ValueError("the first `var` declarator does not read as a type and %r" % same[0]["name"])
        nxt = raw[segs[1][0]:segs[1][1]].strip()
        new_seg0 = seg0[:m.start()] + nxt
        new_raw = raw[:segs[0][0]] + new_seg0 + raw[segs[1][1]:]
    else:
        new_raw = raw[:segs[idx - 1][1]] + raw[segs[idx][1]:]
    decls2, probs2 = uv.parse_class_vars(new_raw)
    names2 = [x["name"].lower() for x in decls2]
    want = [x["name"].lower() for k, x in enumerate(same) if k != idx]
    if probs2 or names2 != want:
        raise ValueError("the edited `var` statement does not read back as its remaining declarations")
    return new_raw


def drop_replication_name(text, vname):
    """`(new_text, (chars, lines))`: cut `vname` from the class's `replication { }` entries and `persistent` list.

    A `replication` entry naming a property sets `0x20` on its record and the `persistent` statement `0x80000`
    (`docs/UNKNOWNS.md` U70), so a declaration a `--drop` removes leaves its name in the class text; that name is
    cut from the entry's comma list, or from the `persistent` list, here. An entry naming only the dropped
    property **and carrying an `if` condition** is refused by name (ValueError): cutting the entry would drop a
    condition from the class's own `Script`, which this writer does not compile (`docs/UNKNOWNS.md` U67). An
    unconditional entry or a `persistent` statement that loses its last name is cut whole (its line included).
    The text comes back unchanged when neither list names it. The scan reads the arm-filtered, comment-blanked
    text (`ffr.live_text` -> `urep.masked_text`, both length-preserving), so every offset lands in `text`.
    """
    low = vname.lower()
    s = urep.masked_text(ffr.live_text(text))
    cuts = []
    refuses = None

    def spans_for(names_seg, base):
        """`[(name_lower, start, end)]` for a comma list `names_seg` at absolute offset `base`."""
        out, pos = [], base
        for part in names_seg.split(","):
            if re.match(r"^\s*[A-Za-z_]\w*\s*$", part):
                m = re.search(r"[A-Za-z_]\w*", part)
                out.append((m.group(0).lower(), pos + m.start(), pos + m.end()))
            pos += len(part) + 1
        return out

    def list_cut(names, idx):
        if len(names) == 1:
            return None
        if idx > 0:
            a, b = names[idx - 1][2], names[idx][2]
            ok = re.match(r"^[\s,]*$", s[a:names[idx][1]]) and re.match(r"^[\s,]*$", s[names[idx][2]:b])
        else:
            a, b = names[0][1], names[1][1]
            ok = re.match(r"^[\s,]*$", s[names[0][2]:b])
        return (a, b) if ok else None

    def whole_clause(a, b, floor):
        """Extend `[a, b)` to the surrounding lines when they hold nothing else."""
        ls = s.rfind("\n", floor, a) + 1
        if ls < floor:
            ls = a
        if s[ls:a].strip():
            return a, b
        le = s.find("\n", b)
        if le < 0:
            return ls, b
        return (ls, le + 1) if not s[b:le].strip("\r").strip() else (ls, b)

    for mblk in re.finditer(r"\breplication\s*\{", s, re.I):
        i, depth = mblk.end(), 1
        while i < len(s) and depth:
            if s[i] == "{":
                depth += 1
            elif s[i] == "}":
                depth -= 1
            i += 1
        body0, body1 = mblk.end(), i - 1
        pos = body0
        while pos < body1:
            me = re.compile(r"\b(reliable|unreliable)\b", re.I).search(s, pos, body1)
            if not me:
                break
            k = me.end()
            while k < body1 and s[k] in " \t\r\n":
                k += 1
            has_if = False
            if s[k:k + 2].lower() == "if" and (k + 2 >= body1 or not (s[k + 2].isalnum() or s[k + 2] == "_")):
                k += 2
                while k < body1 and s[k] in " \t\r\n":
                    k += 1
                if k < body1 and s[k] == "(":
                    depth, j = 1, k + 1
                    while j < body1 and depth:
                        if s[j] == "(":
                            depth += 1
                        elif s[j] == ")":
                            depth -= 1
                        j += 1
                    has_if, k = True, j
            semi = s.find(";", k, body1)
            if semi < 0:
                break
            names = spans_for(s[k:semi], k)
            hit = [n for n in range(len(names)) if names[n][0] == low]
            if hit:
                if len(names) == 1:
                    if has_if:
                        refuses = ("the `replication { }` entry naming %r carries an `if` condition and no other "
                                   "name; dropping it would recompile the class's Script (docs/UNKNOWNS.md U67)"
                                   % vname)
                    else:
                        cuts.append(whole_clause(me.start(), semi + 1, body0))
                else:
                    c = list_cut(names, hit[0])
                    if c is None:
                        refuses = ("the `replication { }` name list around %r does not parse as a plain comma "
                                   "list" % vname)
                    else:
                        cuts.append(c)
            pos = semi + 1

    for mp in re.finditer(r"\bpersistent\b", s, re.I):
        semi = s.find(";", mp.end())
        if semi < 0:
            continue
        k = mp.end()
        seg = s[k:semi]
        mm = re.match(r"\s*if\s*\(", seg, re.I)
        if mm:
            d, j = 0, mm.end() - 1
            while j < len(seg):
                if seg[j] == "(":
                    d += 1
                elif seg[j] == ")":
                    d -= 1
                    if d == 0:
                        break
                j += 1
            k += j + 1
        names = spans_for(s[k:semi], k)
        hit = [n for n in range(len(names)) if names[n][0] == low]
        if not hit:
            continue
        if len(names) == 1:
            cuts.append(whole_clause(mp.start(), semi + 1, 0))
        else:
            c = list_cut(names, hit[0])
            if c is None:
                refuses = ("the `persistent` name list around %r does not parse as a plain comma list" % vname)
            else:
                cuts.append(c)
    if refuses:
        raise ValueError(refuses)
    if not cuts:
        return text, (0, 0), []
    new_text = text
    for a, b in sorted(cuts, reverse=True):
        new_text = new_text[:a] + new_text[b:]
    # The repair each cut needs to put the name back (`--roundtrip` passes them to the add): the exact slice cut
    # and its offset in the new text, in ascending order.
    repairs, shift = [], 0
    for a, b in sorted(cuts):
        repairs.append((a - shift, text[a:b], a))
        shift += b - a
    return new_text, (len(text) - len(new_text), text.count("\n") - new_text.count("\n")), repairs


def drop_var_declaration(text, vname, masked=None, repairs=None):
    """The class text with the declaration named `vname` cut out: `(new_text, (chars, lines))`.

    A statement that declares one name is cut whole (its line, its indent, the line ending and one blank line
    if the source had one) -- the shape `drop_declaration` cuts a function with. A statement that declares
    several names (`var int A, B;`, 280 statements over the corpus) keeps the other names: the dropped
    declarator is cut from the comma list, and when it is the first one its type prefix is carried onto the
    next declarator (`var int A, B;` dropping A gives `var int B;`). The statement's line ending stays, so
    the cut's line count is 0 and `chars` is the character difference. The name is also cut from the class's
    `replication { }` entries and `persistent` list (`drop_replication_name`), because those name the
    property a dropped record no longer is; a `replication` entry left empty beside its `if` condition is
    refused by name there.
    """
    decls, d = _var_decl_hit(text, vname, masked)
    same = [x for x in decls if x["span"] == d["span"]]
    start, end = d["span"]
    if len(same) > 1:
        new_raw = _drop_var_declarator(text[start:end], same, vname)
        new_text = text[:start] + new_raw + text[end:]
        info = (len(text) - len(new_text), 0)
    else:
        start, cut = _var_cut(text, d, vname, decls)
        gone = text[start:cut]
        new_text = text[:start] + text[cut:]
        info = (len(gone), gone.count("\n"))
    new_text, rep, rlist = drop_replication_name(new_text, vname)
    if repairs is not None:
        repairs.extend(rlist)
    return new_text, (len(text) - len(new_text), info[1] + rep[1])


def var_declaration_text(text, vname):
    """`(decl_text, next_name, start)` for the `var` statement `drop_var_declaration` cuts: its own inverse."""
    decls, d = _var_decl_hit(text, vname)
    start, cut = _var_cut(text, d, vname, decls)
    after = next((x for x in decls if x["span"][0] >= cut), None)
    return text[start:cut], (after["name"] if after else None), start


def class_body_anchor(text):
    """`@OFFSET` at the start of the line that closes the class body: where a `var` added last goes.

    Not `insert_declaration`'s end-of-text anchor: appending after the class's closing brace puts the declaration
    outside the class body a compiler parses. The brace scan blanks inactive arms first and skips strings and
    line comments the way `_block_end` does.
    """
    masked = uv.active_arms(text)
    depth, last, i = 0, None, 0
    while i < len(masked):
        c = masked[i]
        if c == '"':
            i += 1
            while i < len(masked) and masked[i] != '"':
                i += 2 if masked[i] == "\\" else 1
            i += 1
            continue
        if masked.startswith("//", i):
            j = masked.find("\n", i)
            i = len(masked) if j < 0 else j
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            if depth == 0:
                # the class body's own closing brace: the text has no opening `{` for it, so the one `}` that
                # closes at depth 0 is the last one in the file
                last = i
            depth -= 1
        i += 1
    if last is None:
        # many class texts carry no closing brace for the class body at all (the text just ends after the last
        # declaration), so the anchor is the end of the text
        if masked and masked[-1] not in "\r\n":
            raise ValueError("the class text ends mid-line and has no closing brace at depth 0")
        return "@%d" % len(text)
    return "@%d" % (text.rfind("\n", 0, last) + 1)


def split_decl_spec(spec, default_pkg=None):
    """`PACKAGE/CLASS[.STATE].FUNCTION` -> `(package, class, state, function)`; state is None when not spelled."""
    if "." not in spec:
        raise ValueError("a declaration spec is PACKAGE/CLASS[.STATE].FUNCTION")
    where, fname = spec.rsplit(".", 1)
    state = None
    if "/" in where:
        pkgname, cls = where.split("/", 1)
    else:
        pkgname, cls = default_pkg, where
    if "." in cls:
        cls, state = cls.rsplit(".", 1)
    return pkgname, cls, state, fname


def drop_declaration(text, fname, state=None):
    """The class text with `fname`'s declaration cut out, and how much was cut: `(new_text, (chars, lines))`.

    A dropped declaration is a *text* edit as well as a table one -- the compiler's buffer no longer names the
    function -- so this cuts from the `function`/`event` keyword through the body's closing brace and the blank
    line that separated the declaration from the next. Braces inside a string literal or a `//` comment do not
    count, which is the only parsing a cut needs. A name with no declaration, or with two, is refused rather than
    guessed: cutting the wrong one of two states' bodies would write a package no compiler would produce.
    """
    hits = _decl_hits(text, fname, state)
    if not hits:
        raise ValueError("the text declares no %r%s" % (fname, " in state %r" % state if state is not None else ""))
    if len(hits) > 1:
        raise ValueError("the text declares %r %d times" % (fname, len(hits)))
    m = hits[0]
    cut = _block_end(text, m.end())
    if cut is None:
        raise ValueError("%r's declaration has no closing brace" % fname)
    # consume the line ending after the brace and, if present, the blank line that separated the declarations
    for _ in range(2):
        if text.startswith("\r\n", cut):
            cut += 2
        elif text.startswith("\n", cut):
            cut += 1
        else:
            break
    gone = text[m.start():cut]
    return text[:m.start()] + text[cut:], (len(gone), gone.count("\n"))


def declaration_text(text, fname, state=None):
    """The text `drop_declaration` cuts for `fname`, the declaration that follows it, and where the cut starts:
    `(decl, next_name, start)`.

    The cut is from the keyword through the closing brace and the blank line that separated it from the next
    declaration, so its own bytes are the inverse of the same function: inserting them back at `start` restores the
    text character for character. That is what makes "a drop and an add are inverses" a test rather than a claim,
    and `start` is why the insert takes an offset as well as a name: the declaration that follows can sit past a
    comment banner, which a name anchor would put the cut text after.
    """
    hits = _decl_hits(text, fname, state)
    if len(hits) != 1:
        raise ValueError("the text declares %r %d times" % (fname, len(hits)))
    m = hits[0]
    cut = _block_end(text, m.end())
    if cut is None:
        raise ValueError("%r's declaration has no closing brace" % fname)
    for _ in range(2):
        if text.startswith("\r\n", cut):
            cut += 2
        elif text.startswith("\n", cut):
            cut += 1
        else:
            break
    after = next((x for x in sd._SRC_FUNC.finditer(text, cut)), None)
    return text[m.start():cut], (after.group(2) if after else None), m.start()


def _block_end(text, pos):
    """The offset just past the `{...}` block starting at or after `pos`, or None if there is none.

    Strings and line comments are skipped so a brace in a literal cannot close a body early -- the same two forms
    the emitter's lexer has to get right, kept here as the four lines a cut needs rather than a second parser.
    """
    i, depth, seen = pos, 0, False
    while i < len(text):
        c = text[i]
        if c == '"':
            i += 1
            while i < len(text) and text[i] != '"':
                i += 2 if text[i] == "\\" else 1
            i += 1
            continue
        if text.startswith("//", i):
            j = text.find("\n", i)
            i = len(text) if j < 0 else j
            continue
        if c == "{":
            depth += 1
            seen = True
        elif c == "}":
            depth -= 1
            if seen and depth == 0:
                return i + 1
        elif c == ";" and not seen:
            # a bodyless declaration (`function int Foo();`, native prototypes) ends here, cut no further
            return i + 1
        i += 1
    return None


def tree_texts(text_dir, pname):
    """{class (lower): text} from the extracted tree's `<Package>/<Class>.uc`, or None if the directory is absent.

    The tree writes the payload text as **UTF-8 of every byte** -- `pkg-script-text.py --tree` decodes the payload
    as latin-1 and lets Python encode it, and `uscript-emit.py`'s `_string_bytes` reads that same convention. So
    the file is not the payload's bytes: 41 classes carry a `©` (0xA9) that the file spells `C2 A9`, and 2,278 of
    2,319 files are byte-identical while all 2,319 decode back to the payload's text. This reader is the inverse
    transform and nothing else: decode UTF-8, and the writer encodes latin-1.
    """
    d = os.path.join(text_dir, pname[:-2])
    if not os.path.isdir(d):
        return None
    out = {}
    for f in sorted(os.listdir(d)):
        if not f.endswith(".uc"):
            continue
        with open(os.path.join(d, f), "rb") as fh:
            raw = fh.read()
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            # An edit file saved from the classes' own latin-1 convention (`0xA9` as one byte, not `C2 A9`):
            # the same text either way, so a raw latin-1 `--edit` file reads instead of failing `tree_texts`.
            text = raw.decode("latin-1")
        out[os.path.splitext(f)[0].lower()] = text
    return out


def pending_names(dirpath, pname):
    """`[(class_lower, name, index)]` from a defaults run's `pending.csv`.

    A tag or value whose name the shipped table lacks was compiled with a **pending** index, the writer's
    append position at stage 6 (`docs/L1_READINESS.md`). Returns rows for `pname` only; an older run's
    directory without the file has none.
    """
    path = os.path.join(dirpath, "pending.csv")
    if not os.path.isfile(path):
        return []
    out = []
    with open(path, newline="") as fh:
        for r in csv.DictReader(fh):
            if r["package"].lower() != pname.lower():
                continue
            out.append((r["class"].lower(), r["name"], int(r["index"])))
    return out


def append_pending_names(pkg, pending, st, pname):
    """Append the names `pending.csv` places at the table's end, in their recorded index order, or refuse.

    `pending` is `[(class, name, index)]` from a defaults run. The compiled tag already carries the index the
    defaults compiler predicted (`len(shipped names) + k`), so the writer has to make its own table match that
    sequence before any other edit can append a name ahead of it; the add path then finds the name already in
    the table at the predicted slot. Returns the problem strings (empty on success).
    """
    problems = []
    for _pcl, _pnm, _pidx in sorted(pending or (), key=lambda row: row[2]):
        names = pkg.names or []
        if not 0 <= _pidx <= len(names):
            problems.append("%s: pending name %r names index %d, the table has %d entries"
                            % (pname, _pnm, _pidx, len(names)))
            break
        if _pidx < len(names):
            if pkg.name(_pidx) != _pnm:
                problems.append("%s: pending name %r names index %d, the table carries %r there"
                                % (pname, _pnm, _pidx, pkg.name(_pidx)))
                break
            continue
        pkg.names.append((_pnm, NAME_FLAGS if NAME_FLAGS is not None else 0x70010))
        st["add_names"] = st.get("add_names", 0) + 1
    return problems


def pending_problem(pkg, pending):
    """None when every pending defaults index names its property in the written table, else the first miss.

    `pending` is `tools/uscript-defaults.py`'s `pending.csv` rows (`[(class, name, index)]`): a tag for a
    property the shipped table lacks was compiled with the writer's append position and the writer's own
    append is the authority on whether it landed there (`docs/L1_READINESS.md`).
    """
    for _cl, nm, nidx in pending or ():
        got = pkg.name(nidx) if 0 <= nidx < len(pkg.names or []) else None
        if got != nm:
            return ("%s: the compiled defaults stream names %r at name index %d, "
                    "the written table carries %r there (docs/L1_READINESS.md)" % (nm, nm, nidx, got))
    return None


def defaults_streams(dirpath, pname):
    """`({class: (start, shipped_length, stream)}, {(class, subobject): (...)})` from the writer's manifest.

    The class rows are `manifest.csv` (`uscript-defaults.py`); a class's default subobjects are a second table,
    `subobjects.csv`, keyed by the container class and the subobject export's own name.
    """
    man = os.path.join(dirpath, "manifest.csv")
    if not os.path.isfile(man):
        raise SystemExit("FAIL uscript-package: %s has no manifest.csv" % dirpath)
    out = {}
    with open(man, newline="") as fh:
        for r in csv.DictReader(fh):
            if r["package"].lower() != pname.lower():
                continue
            with open(os.path.join(dirpath, r["stream"]), "rb") as sh:
                out[r["class"].lower()] = (int(r["start"]), int(r["shipped_length"]), sh.read())
    subs = {}
    subman = os.path.join(dirpath, "subobjects.csv")
    if os.path.isfile(subman):
        with open(subman, newline="") as fh:
            for r in csv.DictReader(fh):
                if r["package"].lower() != pname.lower():
                    continue
                with open(os.path.join(dirpath, r["stream"]), "rb") as sh:
                    subs[(r["class"].lower(), r["subobject"].lower())] = (
                        int(r["start"]), int(r["shipped_length"]), sh.read())
    return out, subs


class Stats(collections.Counter):
    """The per-package tallies, plus the drop's records -- which are data, not a count, so they are an attribute."""

    dropped_records = {}


_STATE_CODE = None
_STATE_TABLE = None


def _state_code_mod():
    global _STATE_CODE
    if _STATE_CODE is None:
        _STATE_CODE = _module("state_code", "state-code.py")
    return _STATE_CODE


def _state_table():
    global _STATE_TABLE
    if _STATE_TABLE is None:
        _STATE_TABLE = sd.Table()
    return _STATE_TABLE


def _walk_array_names(pay, pkg, off, size, inner, out, meta_of, ctx, st, struct, depth=0):
    """Name-table index sites inside an `Array`/`FixedArray` value: `(offset, value, kind)` triples.

    Mirrors `walk_array_refs`'s element dispatch: a `name` element is a compact name index and a struct
    element is a tagged block of its own, walked by `_walk_block_names`. Every other element shape carries
    no name index; a shape the dispatch does not know is counted in `st["name_unread"]`."""
    de, _supers, _declared, _props_meta, classes, structs = ctx
    if not isinstance(inner, str):
        st["name_unread"] += 1
        return
    end = off + size
    low = inner.lower()
    try:
        count, cur = ps.read_index(pay, off)
    except IndexError:
        st["name_unread"] += 1
        return
    if count < 0 or count > 65536:
        st["name_unread"] += 1
        return
    if low.startswith("class<") and low.endswith(">"):
        kind = "ref"
    elif low in classes:
        kind = "ref"
    elif low == "name":
        kind = "name"
    elif low in _ARRAY_PRIM:
        kind = "prim"
    elif low in ("string", "str"):
        kind = "string"
    elif low in _ARRAY_ATOMIC:
        kind = "atomic"
    elif low in structs:
        kind = "struct"
    else:
        st["name_unread"] += 1
        return
    for _ in range(count):
        try:
            if kind == "ref":
                _v, cur = ps.read_index(pay, cur)
            elif kind == "prim":
                cur += _ARRAY_PRIM[low]
            elif kind == "name":
                at = cur
                v, cur = ps.read_index(pay, cur)
                out.append((at, v, "defaults-array-name"))
            elif kind == "string":
                n, cur = ps.read_index(pay, cur)
                cur += n
            elif kind == "atomic":
                cur += _ARRAY_ATOMIC[low]
            else:
                fields, rel_end, why = ps.read_block(pay[cur:end], pkg, True)
                if why != "None":
                    raise IndexError(why)
                _walk_block_names(pay, pkg, fields, cur, out, meta_of, ctx, st, low, depth + 1)
                cur += rel_end
        except (IndexError, ValueError):
            st["name_unread"] += 1
            return
        if cur > end:
            st["name_unread"] += 1
            return
    if cur != end:
        st["name_unread"] += 1


def _walk_block_names(pay, pkg, props, base, out, meta_of, ctx, st, struct=None, depth=0):
    """`out` gains `(offset, value, kind)` for every name index a property block's tags carry.

    `props` is `prop_stream.read_block`'s parse of the block starting at payload offset `base`; a tag's name
    and a struct tag's type name are compact name indices, and the walk recurses into a tagged struct value
    and into an array whose declared element type carries a name index."""
    if depth > 6:
        st["name_unread"] += 1
        return
    de = ctx[0]
    cursor = 0
    for pr in props:
        try:
            nm, after = sd.read_index(pay, base + cursor)
        except IndexError:
            st["name_unread"] += 1
            return
        if pkg.name(nm) != pr.get("name"):
            st["name_unread"] += 1
            return
        out.append((base + cursor, nm, "defaults-tag"))
        t = pr.get("type_byte", 0) & 0x0F
        if t == 10:
            try:
                sidx, _send = sd.read_index(pay, after + 1)
            except IndexError:
                st["name_unread"] += 1
                return
            out.append((after + 1, sidx, "defaults-struct"))
            if pr.get("fields") is not None:
                _walk_block_names(pay, pkg, pr["fields"], base + pr.get("value_offset", 0), out,
                                  meta_of, ctx, st, (pr.get("struct") or "").lower() or struct, depth + 1)
        elif pr.get("type") in ("Array", "FixedArray"):
            inner = None
            if meta_of is not None:
                inner = de.inner_type(meta_of(pr.get("name")))
            if inner is None and struct:
                declared = struct_member_types().get(struct, {}).get((pr.get("name") or "").lower())
                if declared:
                    inner = de.inner_type((None, declared))
            _walk_array_names(pay, pkg, base + pr.get("value_offset", 0), pr.get("size", 0), inner,
                              out, meta_of, ctx, st, struct, depth + 1)
        cursor = pr.get("value_offset", 0) + pr.get("size", 0)


_SCRIPT_OPAQUE_KINDS = frozenset(("Texture", "Palette", "VertMesh", "StaticMesh", "Sound", "Font"))


def _script_name_sites(pay, off, start, end, pkg, out, st, label):
    """Collect name-index operands of a stored script `pay[start:end]` (bytecode compact operands)."""
    script = pay[start:end]
    try:
        spans = sd._spans_with_op(script, _state_table())
    except Exception:                                      # noqa: BLE001
        st["name_unread"] += 1
        return
    seen43 = 0
    for a, b, kind, op in spans:
        if kind == "index":
            is_ref = op in sd.OBJECT_REF_OPS
            if op == 0x43:
                is_ref = (seen43 % 2 == 0)
                seen43 += 1
            if is_ref:
                continue
            try:
                v, _q = sd.read_index(script, a)
            except IndexError:
                st["name_unread"] += 1
                continue
            out.append((start + a, v, label))
        elif op == 0x0C and kind == "fixed":
            p = a
            while p < b:
                try:
                    v, q = sd.read_index(script, p)
                except IndexError:
                    st["name_unread"] += 1
                    break
                if v == 0:
                    break
                out.append((start + p, v, "state-label"))
                p = q + 4


def collect_name_sites(pkg, kinds, blobs, st=None):
    """Every name-table index site a package carries: `(payload_sites, table_sites, groups, unread)`.

    `payload_sites` maps an export index to `[(payload_offset, value, kind)]` (`offset` None for a class
    closing-group value, which `prune_names` re-encodes whole); `table_sites` lists `(record, field)` on
    `pkg.exports` / `pkg.imports`; `groups` maps a class export index to `(start, stop, parsed_group)`;
    `unread` is a Counter of regions the walk could not account for. `st` supplies the front-width delta an
    edit may have left (`_front_delta`), read only for the class group position.
    """
    payload_sites = collections.defaultdict(list)
    table_sites = []
    groups = {}
    unread = collections.Counter()
    walkst = collections.Counter()
    for e in pkg.exports:
        table_sites.append((e, "name"))
    for im in pkg.imports or ():
        for f in ("name", "class", "class_package"):
            table_sites.append((im, f))
    stem = os.path.splitext(os.path.basename(getattr(pkg, "path", "") or ""))[0].lower()
    ctx = None
    for e in pkg.exports:
        idx = e["index"]
        pay = blobs.get(idx)
        if pay is None:
            continue
        k = kinds.get(idx + 1)
        if k in FRONT_LEN:
            nf = FRONT_LEN[k]
            off, last_off, last = 0, 0, None
            ok = True
            try:
                for _ in range(nf):
                    last_off = off
                    last, off = sd.read_index(pay, off)
            except IndexError:
                ok = False
            if not ok:
                unread["front"] += 1
            elif last is not None:
                payload_sites[idx].append((last_off, last, "front"))
        if k in PROPERTY_KINDS or k == "PointerProperty":
            try:
                _vals, end = prop_front(pay)
                tail = property_tail(pay, end)
            except Exception:                              # noqa: BLE001
                tail = None
            if tail is None:
                unread["property"] += 1
            elif tail[0]:
                payload_sites[idx].append((end + 8, tail[0], "property-category"))
        elif k == "Enum":
            vals, offs, off = [], [], 0
            ok = True
            try:
                while off < len(pay):
                    offs.append(off)
                    v, off = sd.read_index(pay, off)
                    vals.append(v)
            except IndexError:
                ok = False
            if not ok or len(vals) < 4 or vals[0] != 0 or vals[1] != 0 or vals[3] != len(vals) - 4:
                unread["enum"] += 1
            else:
                for i in range(4, len(vals)):
                    payload_sites[idx].append((offs[i], vals[i], "enum-entry"))
        if k == "Class":
            key = (stem, pkg.name(e["name"]).lower())
            pos = class_group_tables().get(key)
            if pos is None and st is not None:
                alias = (st.get("class_group_alias") or {}).get(key)
                if alias is not None:
                    pos = class_group_tables().get((stem, alias))
            g = None
            if pos is not None and 0 <= pos[0] < pos[1] <= len(pay):
                g = parse_class_group(pay, pos[0], pos[1], len(pkg.names or ()))
            if g is None and pos is not None and st is not None and st.get("_front_delta"):
                d = st.get("_front_delta")
                s2, t2 = pos[0] + d, pos[1] + d
                if 0 <= s2 < t2 <= len(pay):
                    g2 = parse_class_group(pay, s2, t2, len(pkg.names or ()))
                    if g2 is not None:
                        pos, g = (s2, t2), g2
            if (pos is None or g is None) and st is not None:
                # A class the census does not name (`Engine/PathNodeX` on a rebuilt base) has no row for
                # this lookup: the writer records the span it located on the payload (`class_group_spans`,
                # front-shifted), and an unedited one is located by the base System's own declaration rule.
                _sp = (st.get("class_group_spans") or {}).get(idx)
                if _sp is not None:
                    d = st.get("_front_delta", 0)
                    s2, t2 = _sp[0] + d, _sp[1] + d
                    if 0 <= s2 < t2 <= len(pay):
                        g2 = parse_class_group(pay, s2, t2, len(pkg.names or ()))
                        if g2 is not None:
                            pos, g = (s2, t2), g2
                            st["class_group_recorded"] = st.get("class_group_recorded", 0) + 1
            if (pos is None or g is None) and st is not None:
                _bs = _system_class_state(os.path.dirname(getattr(pkg, "path", "") or ""))
                if _bs is not None and key in _bs[0]:
                    _hitp = locate_class_group_decl(
                        pay, pkg, class_group_expect_v(key, words=_bs[0], withins=_bs[1], sup=_bs[2]))
                    if _hitp is not None:
                        g2 = parse_class_group(pay, _hitp[0], _hitp[1], len(pkg.names or ()))
                        if g2 is not None:
                            pos, g = _hitp, g2
                            st["class_group_base_located"] = st.get("class_group_base_located", 0) + 1
            if pos is None or g is None:
                unread["class-group"] += 1
            else:
                groups[idx] = (pos[0], pos[1], g)
                for v in list(g["names"]) + list(g["list"]) + [g["cfg"]]:
                    payload_sites[idx].append((None, v, "class-group"))
    for e in pkg.exports:
        idx = e["index"]
        pay = blobs.get(idx)
        if not pay:
            continue
        k = kinds.get(idx + 1)
        if k == "Class":
            if ctx is None:
                ctx = class_defaults_ctx()
            de, supers, declared, props_meta, _classes, _structs = ctx
            cls = pkg.name(e["name"])
            try:
                res = de.block_of(pkg, cls, supers, declared)
            except Exception:                              # noqa: BLE001
                res = None
            if res and res[0] is not None:
                props, start, _trailer = res[0]
                orig = pkg.data[e["offset"]:e["offset"] + e["size"]]
                start = len(pay) - (len(orig) - start)
                if 0 <= start < len(pay):
                    meta_of = de.prop_meta_for(cls, supers, props_meta)
                    out = []
                    before = walkst["name_unread"]
                    _walk_block_names(pay, pkg, props, start, out, meta_of, ctx, walkst)
                    if walkst["name_unread"] > before:
                        unread["defaults"] += walkst["name_unread"] - before
                    else:
                        payload_sites[idx].extend(out)
        elif k == "Function":
            n = len(pay)
            off = 0
            try:
                for _ in range(FRONT_LEN["Function"]):
                    _v, off = sd.read_index(pay, off)
            except IndexError:
                unread["function-front"] += 1
                continue
            if n >= 10 and pay[n - 10:n - 7] == b"\x04\x0b\x47":
                end = n - 7
            elif n >= 12 and pay[n - 12:n - 9] == b"\x04\x0b\x47":
                end = n - 9
            else:
                continue                                   # a native relay carries no script
            start = off + 16
            if start < end:
                out = []
                before = walkst["name_unread"]
                _script_name_sites(pay, off, start, end, pkg, out, walkst, "name-const" if False else "script-name")
                if walkst["name_unread"] > before:
                    unread["script"] += walkst["name_unread"] - before
                else:
                    payload_sites[idx].extend(out)
        elif k == "State":
            n = len(pay)
            off = 0
            try:
                for _ in range(FRONT_LEN["State"]):
                    _v, off = sd.read_index(pay, off)
            except IndexError:
                unread["state-front"] += 1
                continue
            if n < off + 16 + 23 or pay[n - 23] != 0x47:
                unread["state-shape"] += 1
                continue
            start = off + 16
            end = n - 22
            out = []
            before = walkst["name_unread"]
            _script_name_sites(pay, off, start, end, pkg, out, walkst, "script-name")
            if walkst["name_unread"] > before:
                unread["state-script"] += walkst["name_unread"] - before
            else:
                payload_sites[idx].extend(out)
        elif (k in ("TextBuffer", "Struct", "Enum", "Const") or k in PROPERTY_KINDS
              or k == "PointerProperty" or k in _SCRIPT_OPAQUE_KINDS):
            continue
        else:
            if e.get("size", len(pay)) > SUBOBJECT_BLOCK_LIMIT:
                unread["subobject-large"] += 1
                continue
            if pay in (b"", b"\x00"):
                continue
            if ctx is None:
                ctx = class_defaults_ctx()
            de, supers, declared, props_meta, _classes, _structs = ctx
            try:
                got, _why = subobject_block(pkg, e, k, de, supers, declared)
            except Exception:                              # noqa: BLE001
                got = None
            if got is None or not got[2]:
                unread["subobject"] += 1
                continue
            props, bstart, _clean = got
            orig = pkg.data[e["offset"]:e["offset"] + e["size"]]
            bstart = len(pay) - (len(orig) - bstart)
            if not (0 <= bstart < len(pay)):
                unread["subobject"] += 1
                continue
            meta_of = de.prop_meta_for(k, supers, props_meta)
            out = []
            before = walkst["name_unread"]
            _walk_block_names(pay, pkg, props, bstart, out, meta_of, ctx, walkst)
            if walkst["name_unread"] > before:
                unread["subobject"] += walkst["name_unread"] - before
            else:
                payload_sites[idx].extend(out)
    return payload_sites, table_sites, groups, unread


def prune_names(pkg, kinds, blobs, st, protected=(), keep_widths=False):
    """Remove the name-table entries this run released, wherever they sit, renumbering every name index.

    The name table is a position like every other index, so a removed entry moves every later name index:
    every table field (`export.name`, an import's three names), a `Class`/`Function`/`State`/`Struct` front's
    last value, a property record's Category, an `Enum`'s entries, the class closing group's dependency /
    `ConfigName` / category names, a defaults block's tag and struct names and `Name` array elements, a
    state's `GotoLabel` operand and label-table entries, and the name operands of any stored script. The
    candidates are the names this run cut or removed from a class text; an entry any surviving site still
    names stays. A candidate whose removal would narrow a site's compact index across a 6-bit boundary
    (64, 8192, ...) drops the entry and re-encodes that site one byte shorter, so the payload carrying it
    shrinks and the whole file is re-laid (`name_prune_width_shrunk` counts the sites); with `keep_widths`
    (the `--keep-payload-sizes` mode) such a candidate is **kept** instead (the entry stays unreferenced,
    `name_prune_kept_width`) so no payload's size moves. When the walk cannot account for a payload the
    prune is skipped and the reason is recorded (`name_unread`)."""
    problems = []
    names = pkg.names or []
    if not names:
        return problems
    cand = set(st.get("name_cand_idx") or ())
    toks = st.get("name_tokens_removed") or set()
    n0 = st.get("name_count0", len(names))
    floor = st.get("name_floor")
    protected = set(protected or ())
    for i in range(1, len(names)):
        if i in cand or i in protected:
            continue
        if i >= n0 and pkg.name(i).lower() in toks:
            if floor is None or i >= floor:
                cand.add(i)
    cand = {i for i in cand if 0 < i < len(names) and i not in protected}
    if not cand:
        return problems
    k2 = {}
    for e in pkg.exports:
        k2[e["index"] + 1] = (pkg.class_name_of(e) if getattr(pkg, "class_name_of", None) else kinds.get(e["index"] + 1))
    sites, table_sites, groups, unread = collect_name_sites(pkg, k2, blobs, st)
    if unread:
        st["name_prune_unread"] = dict(unread)
        return problems
    referenced = {rec[field] for rec, field in table_sites if rec[field]}
    for lst in sites.values():
        for _o, v, _k in lst:
            if v:
                referenced.add(v)
    removable = sorted(i for i in cand if i not in referenced)
    if not removable:
        return problems
    # A removal shifts every later name index down by one, and a compact index's encoding changes width at
    # its 6-bit boundaries (64, 8192, ...): a site that crosses one is re-encoded one byte shorter, the
    # payload carrying it shrinks with it, and `relayout_blobs` re-lays the file. Only narrowing can happen
    # on a removal. With `keep_widths` (`--keep-payload-sizes`) a candidate that would cross a boundary is
    # kept in the table unreferenced instead, so no payload's size moves.
    _sv = [rec[field] for rec, field in table_sites if rec and rec[field]]
    for _lst in sites.values():
        _sv.extend(v for _o, v, _k in _lst if v)
    for _s, _e, g in groups.values():
        _sv.extend(v for v in list(g.get("names") or ()) + list(g.get("list") or ()) + [g.get("cfg")] if v)
    _accepted, _kept = [], []
    for _c in removable:
        _trial = _accepted + [_c]
        if keep_widths and any(len(sd.write_index(_v - sum(1 for _r in _trial if _r < _v))) != len(sd.write_index(_v))
                               for _v in _sv):
            _kept.append(_c)
            continue
        _accepted.append(_c)
    if _kept:
        st["name_prune_kept_width"] = st.get("name_prune_kept_width", 0) + len(_kept)
    removable = _accepted
    if not removable:
        return problems
    removed = set(removable)

    def nv(v):
        if v <= 0:
            return v
        return v - sum(1 for r in removed if r < v)

    new_payloads = {}
    delta_at = {}                                  # export index -> [(pre-prune offset, byte delta)]
    width_shrunk = 0
    for idx, lst in sites.items():
        pay = blobs.get(idx)
        if pay is None:
            continue
        edits = sorted(((o, v, k) for (o, v, k) in lst if o is not None and o >= 0),
                       key=lambda t: t[0], reverse=True)
        buf = bytearray(pay)
        last = len(buf) + 1
        deltas = []
        for o, v, k in edits:
            if o >= last:
                problems.append("%s: overlapping name-index sites at %d (%s)"
                                % (os.path.basename(getattr(pkg, "path", "") or "?"), o, k))
                return problems
            nval = nv(v)
            last = o
            if nval == v:
                continue
            old = sd.write_index(v)
            enc = sd.write_index(nval)
            if len(enc) > len(old):
                problems.append("%s: name index %d -> %d at %s widens a compact index"
                                % (os.path.basename(getattr(pkg, "path", "") or "?"), v, nval, k))
                return problems
            if len(enc) != len(old):
                width_shrunk += 1
                deltas.append((o, len(enc) - len(old)))
            buf[o:o + len(old)] = enc
        new_payloads[idx] = bytes(buf)
        delta_at[idx] = deltas
    if width_shrunk:
        st["name_prune_width_shrunk"] = st.get("name_prune_width_shrunk", 0) + width_shrunk
    for idx, (start, stop, g) in groups.items():
        pay = new_payloads.get(idx, blobs.get(idx))
        if pay is None:
            continue
        if not any(nv(v) != v for v in list(g["names"]) + list(g["list"]) + [g["cfg"]]):
            continue
        deltas = delta_at.get(idx) or []
        if any(start <= o < stop for o, _d in deltas):
            problems.append("%s: a name-index site lies inside the class closing group"
                            % os.path.basename(getattr(pkg, "path", "") or "?"))
            return problems
        shift = sum(d for o, d in deltas if o < start)
        s, t = start + shift, stop + shift
        if not (0 <= s <= t <= len(pay)):
            problems.append("%s: the class closing group is outside the payload after a shift"
                            % os.path.basename(getattr(pkg, "path", "") or "?"))
            return problems
        ng = class_group_bytes([nv(v) for v in g["names"]], g["ref"], nv(g["cfg"]),
                               [nv(v) for v in g["list"]])
        new_payloads[idx] = pay[:s] + ng + pay[t:]
        delta_at.setdefault(idx, []).append((start, len(ng) - (stop - start)))
    for rec, field in table_sites:
        v = rec[field]
        if v in removed:
            problems.append("%s: a table record still names the removed name index %d"
                            % (os.path.basename(getattr(pkg, "path", "") or "?"), v))
            return problems
        nval = nv(v)
        if nval != v:
            rec[field] = nval
    for idx, pay in new_payloads.items():
        blobs[idx] = pay
    # A prune renumbers name indices inside scripts and defaults streams the writer recorded for the
    # read-back: refresh the recorded bytes from the shifted payloads, or `verify` compares the written
    # body against itself before the shift and reports a mismatch the prune introduced.
    ws = st.get("written")
    dws = st.get("defaults_written")
    if ws is not None or dws is not None:
        recs = {e["index"]: e for e in pkg.exports}
        for idx, pay in new_payloads.items():
            rec = recs.get(idx)
            if rec is None:
                continue
            if ws is not None and idx in ws:
                stub = {"offset": 0, "size": len(pay), "name": rec["name"]}
                status, script, *_rest = sd.locate(stub, pay)
                if status != "ok" or script is None:
                    placed = sd.place_payload(stub, pay)
                    script = placed["body"] if placed is not None else script
                if script is not None:
                    ws[idx] = script
            if dws is not None and idx in dws:
                start, stream = dws[idx]
                deltas = delta_at.get(idx) or []
                shift = sum(d for o, d in deltas if o < start)
                inside = sum(d for o, d in deltas if start <= o < start + len(stream))
                s = start + shift
                dws[idx] = (s, pay[s:s + len(stream) + inside])
    pkg.names[:] = [n for i, n in enumerate(names) if i not in removed]
    st["names_removed"] = st.get("names_removed", 0) + len(removed)
    return problems


def _note_cut_names(pkg, cut, st):
    """Remember the name indices of the export records about to be cut, so `prune_names` considers them."""
    cut = set(cut)
    add = {e["name"] for e in pkg.exports if e["index"] + 1 in cut}
    if add:
        st.setdefault("name_cand_idx", set()).update(add)


def pop_name_tail(pkg, after, gone_name, name_floor, st):
    """Record a released name entry as a removal candidate; `prune_names` removes it at the end of the build.

    The table is a position like every other index, so the pop cannot happen in the middle of a rebuild
    without rewriting every later name index; it is deferred to `prune_names`, which removes every
    unreferenced candidate wherever it sits. `name_floor` bounds the candidates an add appended -- a shipped
    table's own unused tail is never swept up."""
    if gone_name is not None:
        st.setdefault("name_cand_idx", set()).add(gone_name)
    if name_floor is not None:
        prev = st.get("name_floor")
        st["name_floor"] = name_floor if prev is None else min(prev, name_floor)


_NAME_TOKEN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def removed_name_tokens(old, new):
    """Identifiers present in `old` and absent from `new`, lowercased -- the edit's removed text tokens."""
    a = {m.group(0).lower() for m in _NAME_TOKEN.finditer(old or "")}
    if not a:
        return set()
    b = {m.group(0).lower() for m in _NAME_TOKEN.finditer(new or "")}
    return a - b


def pop_names_removed(pkg, texts, names_low, st):
    """Record the name tokens an `--edit` removed from the class text as removal candidates.

    The removal itself is deferred to `prune_names` (the table is a position like every other index);
    `texts` is kept in the signature for the callers and the name floor keeps a shipped tail name safe."""
    if names_low:
        st.setdefault("name_tokens_removed", set()).update(names_low)




def shift_defaults_refs(payload, start, props, gones, meta_of, ctx, pkg=None):
    """Rewrite the references a *compiled* defaults stream carries from the shipped table to the one with
    `gones` removed: `(payload, moved, problems)`.

    `--defaults-dir` hands the writer a stream compiled against the shipped export numbering, and a drop above a
    reference moves it. The splice runs after `renumber_after_removal`, so that pass does not walk this stream;
    this shifts it with the same rule (`v - count(gone < v)`), and refuses a width change or a reference to a
    removed record rather than patching one in place.
    """
    hits = []
    _walk_defaults_refs(payload, pkg, props, start, hits, ctx, collections.Counter(), meta_of, True)
    buf = bytearray(payload)
    moved = 0
    problems = []
    gone = set(gones)
    for off, v in hits:
        if v in gone:
            problems.append("the compiled defaults stream still names the removed record %d" % v)
            continue
        nv = v - sum(1 for g in gones if g < v)
        if nv == v:
            continue
        enc = sd.write_index(nv)
        if len(enc) != len(sd.write_index(v)):
            problems.append("compiled defaults reference %d -> %d changes the tag's width; the stream has to be "
                            "compiled against the new table" % (v, nv))
            continue
        buf[off:off + len(enc)] = enc
        moved += 1
    return bytes(buf), moved, problems


_CHAIN_ROWS = None


def _chain_rows():
    """`(package, class) -> row` of `inventory/class_record_chain.csv` where a class Script was located."""
    global _CHAIN_ROWS
    if _CHAIN_ROWS is None:
        _CHAIN_ROWS = {}
        cpath = os.path.join(ROOT, "inventory", "class_record_chain.csv")
        if os.path.exists(cpath):
            with open(cpath, newline="", encoding="utf-8") as fh:
                for row in csv.DictReader(fh):
                    if row.get("script_store") not in ("", "0") and row.get("script_len") not in ("", "0"):
                        _CHAIN_ROWS[(row["package"].lower(), row["class"].lower())] = row
    return _CHAIN_ROWS


_CHAIN_ALL = None


def _chain_all_rows():
    """`(package, class) -> row` of every located row in `inventory/class_record_chain.csv`."""
    global _CHAIN_ALL
    if _CHAIN_ALL is None:
        _CHAIN_ALL = {}
        cpath = os.path.join(ROOT, "inventory", "class_record_chain.csv")
        if os.path.exists(cpath):
            with open(cpath, newline="", encoding="utf-8") as fh:
                for row in csv.DictReader(fh):
                    _CHAIN_ALL[(row["package"].lower(), row["class"].lower())] = row
    return _CHAIN_ALL


def rewrite_class_flags(pay, pos, old_bits, new_bits, mask=None):
    """`(new_pay, None)` or `(None, problem)`: replace the `ClassFlags` dword at payload offset `pos`.

    `inventory/class_decl_words.csv` records each class record's `flags_pos` relative to its class export
    payload: the class record's tail is 22 state bytes, `ClassFlags`, then sixteen zero bytes, so the dword
    is at `tail_end - 20` and the sixteen zeros are its witness. `old_bits`/`new_bits` are the masked
    expectation `class_flag_expected()` gives; the shipped dword must already agree with `old_bits`. The
    bits outside `mask` (unmodelled engine flags) are preserved.
    """
    mask = CLASS_FLAG_MASK if mask is None else mask
    if pos is None or pos < 0 or pos + 20 > len(pay):
        return None, "the class record's flags position %r is outside the payload" % (pos,)
    if pay[pos + 4:pos + 20] != b"\x00" * 16:
        return None, "the sixteen zero bytes after ClassFlags do not read at %d" % (pos + 4)
    have = struct.unpack_from("<I", pay, pos)[0]
    if (have & mask) != (old_bits & mask):
        return None, ("the shipped ClassFlags 0x%08X do not follow the declaration (the rule gives 0x%X)"
                      % (have, old_bits & mask))
    new_flags = (have & ~mask) | (new_bits & mask)
    return pay[:pos] + struct.pack("<I", new_flags & 0xFFFFFFFF) + pay[pos + 4:], None


_CLASS_TYPE_MODS = frozenset((
    "optional", "out", "coerce", "const", "input", "init", "private", "protected", "public", "config",
    "native", "editinline", "export", "deprecated", "localized", "transient", "abstract", "static", "final",
    "simulated", "singular", "reliable", "unreliable", "exec", "latent", "iterator", "global", "repnotify"))
_CLASS_DECL_WORDS = ("function", "event", "delegate", "operator")


def _class_ref_marks(code, words, segs, want, one_param=()):
    """`{token index: rule}` for the tokens in one class text that name class `want`.

    A class rename edits a shared name-table entry only where the text means the **class**: a type
    (`var`/`local`/parameter/return, `extends`/`within`, `array<X>`/`class<X>`), a cast (`X(x)` with one
    argument, the compiler's own shape rule), a class literal (`class'X'`), an object literal (`X'Name'`)
    or a bare class default/static reference (`X.default.p`, `X.static.f()`). Member/member-name uses
    (`x.X`), a same-spelled variable or function, a quoted name/state string and an inline enum/struct's
    own name are **not** class references and stay untouched. UnrealScript is case-insensitive throughout.
    """
    n = len(code)
    mark = {}
    declared = {}                                 # name -> set of parameter counts in this text

    def mark_type(j, reason):
        while j < n and words[j] in _CLASS_TYPE_MODS:
            j += 1
        if j >= n or words[j] in ("enum", "struct"):
            return
        _mark_generic(j, reason)

    def _mark_generic(j, reason):
        if j >= n:
            return
        if words[j] in ("class", "array") and j + 1 < n and segs[j + 1] == "<":
            k = j + 2
            while k < n and segs[k] != ">":
                if want is None or words[k] == want:
                    mark.setdefault(k, reason)
                k += 1
            return
        if code[j][0] in ("ident", "keyword") and (want is None or words[j] == want):
            mark.setdefault(j, reason)

    # declared functions in this text and their parameter counts
    for i, w in enumerate(words):
        if w not in _CLASS_DECL_WORDS:
            continue
        j = i + 1
        if w == "operator" and j < n and segs[j] == "(":
            d = 0
            while j < n:
                if segs[j] == "(":
                    d += 1
                elif segs[j] == ")":
                    d -= 1
                    if d == 0:
                        j += 1
                        break
                j += 1
        while j < n and segs[j] not in ("(", ";", "{", "}"):
            j += 1
        if j < n and segs[j] == "(" and j - 1 > i and code[j - 1][0] in ("ident", "keyword"):
            fname = words[j - 1]
            d = 0
            k = j
            close = None
            while k < n:
                if segs[k] == "(":
                    d += 1
                elif segs[k] == ")":
                    d -= 1
                    if d == 0:
                        close = k
                        break
                k += 1
            cnt = 0
            if close is not None and close > j + 1:
                cnt = 1
                d = 0
                for t in range(j + 1, close):
                    if segs[t] == "(":
                        d += 1
                    elif segs[t] == ")":
                        d -= 1
                    elif segs[t] == "," and d == 0:
                        cnt += 1
            declared.setdefault(fname, set()).add(cnt)

    # array<X> / class<X> anywhere
    for i in range(n - 2):
        if words[i] in ("class", "array") and segs[i + 1] == "<":
            k = i + 2
            while k < n and segs[k] != ">":
                if want is None or words[k] == want:
                    mark.setdefault(k, "generic")
                k += 1

    for i in range(n):
        w = words[i]
        if w == "within":
            mark_type(i + 1, "within")
        elif w == "extends":
            k = i - 1
            kind = "class"
            while k >= 0 and segs[k] not in (";", "{", "}"):
                if words[k] in ("class", "state"):
                    kind = words[k]
                    break
                k -= 1
            if kind == "class":
                mark_type(i + 1, "extends")
        elif w in ("var", "local"):
            j = i + 1
            if j < n and segs[j] == "(":
                d = 0
                while j < n:
                    if segs[j] == "(":
                        d += 1
                    elif segs[j] == ")":
                        d -= 1
                        if d == 0:
                            j += 1
                            break
                    j += 1
            mark_type(j, w)
        elif w in _CLASS_DECL_WORDS:
            j = i + 1
            if w == "operator" and j < n and segs[j] == "(":
                d = 0
                while j < n:
                    if segs[j] == "(":
                        d += 1
                    elif segs[j] == ")":
                        d -= 1
                        if d == 0:
                            j += 1
                            break
                    j += 1
            while j < n and segs[j] not in ("(", ";", "{", "}"):
                j += 1
            if j < n and segs[j] == "(":
                end = j - 2
                if end >= i + 1 and words[j - 1] != "":
                    if segs[end] == ">":
                        d = 0
                        t = end
                        while t >= i + 1:
                            if segs[t] == ">":
                                d += 1
                            elif segs[t] == "<":
                                d -= 1
                                if d == 0:
                                    _mark_generic(t - 1, "ret")
                                    break
                            t -= 1
                    elif code[end][0] in ("ident", "keyword") and words[end] not in _CLASS_TYPE_MODS:
                        mark_type(end, "ret")
                d = 0
                k = j
                close = None
                while k < n:
                    if segs[k] == "(":
                        d += 1
                    elif segs[k] == ")":
                        d -= 1
                        if d == 0:
                            close = k
                            break
                    k += 1
                if close is not None:
                    s = j + 1
                    d = 0
                    k = s
                    while k <= close:
                        t = segs[k] if k < close else ","
                        if t == "(":
                            d += 1
                        elif t == ")":
                            d -= 1
                        if t == "," and d == 0:
                            p = s
                            while p < k and words[p] in _CLASS_TYPE_MODS:
                                p += 1
                            if p < k:
                                mark_type(p, "param")
                            s = k + 1
                        k += 1
        elif code[i][0] == "quoted":
            seg = segs[i]
            prev = words[i - 1] if i > 0 else ""
            if (prev == "class" and len(seg) >= 3 and seg[0] == "'" and seg[-1] == "'"
                    and (want is None or seg[1:-1].lower() == want)):
                mark.setdefault(i, "class-literal")
        elif code[i][0] in ("ident", "keyword") and (want is None or w == want):
            if i + 1 < n and code[i + 1][0] == "quoted":
                mark.setdefault(i, "objlit")
            if i + 2 < n and segs[i + 1] == "." and words[i + 2] in ("default", "static", "defaultproperties"):
                mark.setdefault(i, "bare-class")
            if (i + 1 < n and segs[i + 1] == "(" and not (i > 0 and segs[i - 1] == ".")
                    and 1 not in declared.get(w, ()) and w not in one_param):
                d = 0
                k = i + 1
                close = None
                commas = 0
                inner = 0
                while k < n:
                    if segs[k] == "(":
                        d += 1
                    elif segs[k] == ")":
                        d -= 1
                        if d == 0:
                            close = k
                            break
                    elif d == 1:
                        inner += 1
                        if segs[k] == ",":
                            commas += 1
                    k += 1
                if close is not None and commas == 0 and inner > 0:
                    mark.setdefault(i, "cast")
    return mark


def rewrite_rename_text(text, pairs, one_param=()):
    """`(new_text, replaced)`: rename a class identifier inside one class's text at class references only.

    `_class_ref_marks` decides which tokens mean the class (types, extends/within, one-argument casts,
    `class'X'` literals, `X'Name'` object literals, `X.default`/`X.static`); a member access, variable,
    function call, inline type name or quoted state/name string sharing the spelling is left alone, so a
    **shared** name-table entry can be appended and only its class references moved (`docs/COMPILE.md`).
    Comments and double-quoted strings are left as is, which is what a compiler does. `one_param` names
    functions declared with one parameter outside this text (a call, not a cast, in the emitter's rule).
    """
    if not pairs:
        return text, 0
    tokenized = {}
    parts, last, rep = [], 0, 0
    for old, new in pairs:
        low = old.lower()
        if low not in tokenized:
            toks, bad = ulx.lex(text)
            if bad is not None:
                raise ValueError("the text lexes no further than byte %d" % bad)
            code = [(k, a, b) for k, a, b in toks if k not in ("space", "comment")]
            words = [text[a:b].lower() for k, a, b in code]
            segs = [text[a:b] for k, a, b in code]
            tokenized[low] = (code, words, segs)
        code, words, segs = tokenized[low]
        mark = _class_ref_marks(code, words, segs, low, one_param=one_param)
        for i in sorted(mark):
            kind, a, b = code[i]
            seg = segs[i]
            if kind in ("ident", "keyword"):
                if words[i] != low:
                    continue
                repl = new
            elif kind == "quoted" and len(seg) >= 3 and seg[0] == "'" and seg[-1] == "'":
                if seg[1:-1].lower() != low:
                    continue
                repl = "'" + new + "'"
            else:
                continue
            if repl != seg and a >= last:
                parts.append(text[last:a])
                parts.append(repl)
                last = b
                rep += 1
    if not rep:
        return text, 0
    parts.append(text[last:])
    return "".join(parts), rep


def rename_stray_strings(text, pairs):
    """The old spellings a double-quoted string literal in `text` still names (a compiler leaves strings)."""
    toks, bad = ulx.lex(text)
    if bad is not None:
        raise ValueError("the text lexes no further than byte %d" % bad)
    out = set()
    for kind, a, b in toks:
        if kind != "string":
            continue
        seg = text[a:b]
        for old, _new in pairs:
            if re.search(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(old), seg, re.I):
                out.add(old.lower())
    return out


def apply_import_text_rewrites(pkg, kinds, rows, blobs, st, text_written, new_texts, texts, pname):
    """`(problems, new_texts)`: rewrite the class texts an import rename's spelling appears in.

    Runs after the tree's own text pass: the current text (the tree's when one was given, else the
    shipped text) is rewritten token by token (`rewrite_rename_text`) and written into the class's
    `ScriptText` payload. `new_texts` is the map the Function/State pair loop reads, so a rewritten text
    moves its declarations' `(line, character)` pairs exactly as an `--edit` would. A row's package may be
    the **owner** of the renamed class (a `--rename-cascade-plan` row whose package equals its owner): the
    owner's own other class texts that spell the identifier are rewritten here, and the renamed class's own
    edited text (`st["renamed_exports"]`) is skipped but must not still spell the old name.
    """
    problems = []
    if not rows:
        return problems, new_texts
    if new_texts is None:
        new_texts = {}
    pairs = [(old, new) for old, new in rows]
    low_texts = {k.lower(): v for k, v in (texts or {}).items()} if texts else None
    for e in pkg.exports:
        if kinds.get(e["index"] + 1) != "Class":
            continue
        cls_name = pkg.name(e["name"])
        kid = child_text_export(pkg, e)
        if kid is None:
            continue
        raw = blobs[kid["index"]]
        if e["index"] in (st.get("renamed_exports") or ()):
            # The renamed class's own text is the --edit's own (written from the tree before this pass):
            # rewriting it from the shipped text would undo the edit, so it is left as edited. An identifier
            # it still spells (a `var(Old)` category, a quoted name) is the edit's own text, and any
            # name-index site it compiles to (`collect_name_sites`) keeps the old entry the prune would drop.
            continue
        try:
            old = ue2pkg.text_buffer(raw, "%s.%s" % (pname, cls_name))
        except ValueError as exc:
            problems.append("%s: %s" % (cls_name, exc))
            continue
        cur = new_texts.get(cls_name.lower(), old)
        try:
            new, rep = rewrite_rename_text(cur, pairs)
        except ValueError as exc:
            problems.append("%s: %s" % (cls_name, exc))
            continue
        if not rep:
            continue
        try:
            blobs[kid["index"]] = text_payload(raw, new)
        except (ValueError, UnicodeEncodeError) as exc:
            problems.append("%s: %s" % (cls_name, exc))
            continue
        counted = kid["index"] in text_written
        new_texts[cls_name.lower()] = new
        text_written[kid["index"]] = new
        st["rename_text_tokens"] = st.get("rename_text_tokens", 0) + rep
        st["rename_texts"] = st.get("rename_texts", 0) + 1
        if not counted:
            st["texts"] += 1
            st["texts_changed"] += 1
            if len(blobs[kid["index"]]) != len(raw):
                st["texts_resized"] += 1
        else:
            ship = low_texts.get(cls_name.lower()) if low_texts is not None else None
            ship_t = ship[0] if isinstance(ship, (tuple, list)) else ship
            if ship_t is not None and new != ship_t:
                st["texts_changed"] += 1
                if len(blobs[kid["index"]]) != len(pkg.data[kid["offset"]:kid["offset"] + kid["size"]]):
                    st["texts_resized"] += 1
    return problems, new_texts


def apply_import_renames(pkg, rows, st):
    """`problems`: rewrite an importer's name table for a class rename (`--rename-cascade-plan`).

    Two modes from `split_import_name_sites`:
    * `inplace` -- every site naming the class's table entry `k` is a class reference (the class import
      row's `name`, a duplicate class import, or another import row's `class` field whose `class_package`
      is the owner). The entry's string is replaced where it sits, so every index and the flags word
      stand and a rename back is the shipped file byte for byte.
    * `append` -- the table also names an unrelated identifier with the same spelling (an export's name,
      a category, a defaults tag, a script operand, another class's property). A new entry is written
      (or the index already holding the new spelling reused) and only the class references move to it;
      the old entry stays for the unrelated sites and is recorded as a prune candidate (kept while any
      site still names it, popped at the tail when a rename back releases it).

    A row is `(old, new, role, owner, mode)` as `load_rename_cascade` returns it. A legacy two-field row
    `(old, new)` is an owner-unknown in-place rename (the `--check` fixtures) with the old single-row
    rule.
    """
    probs = []
    ins = pkg.imports or []
    for row in rows or ():
        old, new = row[0], row[1]
        owner = (row[3] if len(row) > 3 else "") or ""
        mode = ((row[4] if len(row) > 4 else "") or "inplace").lower()
        if owner:
            row_idx = []
            for i, im in enumerate(ins):
                if pkg.name(im["class"]) != "Class":
                    continue
                if hasattr(pkg, "owner_of"):
                    own = pkg.owner_of(-(i + 1))
                else:
                    own = pkg.name(im["class_package"])
                if (own or "").lower() != owner.lower():
                    continue
                if (pkg.name(im["name"]) or "").lower() != old.lower():
                    continue
                row_idx.append(i)
        else:
            row_idx = [i for i, im in enumerate(ins)
                       if (pkg.name(im["name"]) or "").lower() == old.lower()]
        if not row_idx:
            probs.append("no Class import of %r from %r" % (old, owner or "?"))
            continue
        if len({ins[i]["name"] for i in row_idx}) != 1:
            probs.append("the %r import rows name %d different name indices"
                         % (old, len({ins[i]["name"] for i in row_idx})))
            continue
        k = ins[row_idx[0]]["name"]
        if not (0 <= k < len(pkg.names or [])):
            probs.append("the import's name index %d is outside the name table" % k)
            continue
        if (pkg.name(k) or "").lower() != old.lower():
            probs.append("name index %d reads %r, not %r" % (k, pkg.name(k), old))
            continue
        if mode == "append":
            new_idx = next((i for i in range(len(pkg.names or []))
                            if (pkg.name(i) or "").lower() == new.lower()), None)
            if new_idx is None:
                old_entry = pkg.names[k]
                flags = old_entry[1] if isinstance(old_entry, (tuple, list)) and len(old_entry) > 1 else NAME_FLAGS
                new_idx = len(pkg.names)
                pkg.names.append((new, flags))
                st["names_appended"] = st.get("names_appended", 0) + 1
            for i in row_idx:
                ins[i]["name"] = new_idx
            for im in ins:
                if im["class"] == k and (pkg.name(im["class_package"]) or "").lower() == owner.lower():
                    im["class"] = new_idx
            st.setdefault("name_cand_idx", set()).add(k)
            st["names_renamed"] = st.get("names_renamed", 0) + 1
            continue
        if owner:
            bad = []
            for j, im in enumerate(ins):
                for fld in ("name", "class", "class_package"):
                    if im.get(fld) != k:
                        continue
                    if fld == "name" and j in row_idx:
                        continue
                    if fld == "class" and (pkg.name(im["class_package"]) or "").lower() == owner.lower():
                        continue
                    bad.append("import %d %s" % (j + 1, fld))
            if bad:
                probs.append("name index %d (%r) is also named by %s"
                             % (k, old, ", ".join(bad[:3])))
                continue
        elif any(im is not ins[row_idx[0]] and k in (im["name"], im["class"], im["class_package"])
                 for im in ins):
            probs.append("name index %d (%r) is also named by another import row" % (k, old))
            continue
        if any((pkg.name(i) or "").lower() == new.lower() for i in range(len(pkg.names or []))):
            probs.append("the name table already holds %r; the in-place rename would duplicate it" % new)
            continue
        entry = pkg.names[k]
        flags = entry[1] if isinstance(entry, (tuple, list)) and len(entry) > 1 else NAME_FLAGS
        pkg.names[k] = (new, flags)
        st["names_renamed"] = st.get("names_renamed", 0) + 1
    for row in rows or ():
        if len(row) > 1 and row[0] and row[1]:
            st.setdefault("renamed_classes", {})[row[0]] = row[1]
    return probs


def _old_name_unshared(pkg, hit, old_idx, blobs, kinds, st):
    """True when the class export's own record name and Class-front Name are the only sites naming `old_idx`.

    Walks the same `collect_name_sites` predicate `prune_names` uses, so a rename can edit the entry in
    place (same index, no renumber, no width change) only when nothing else -- another export/import name,
    a property Category, a defaults tag, a script name operand or a class closing-group value -- names it.
    An unread payload or an unreadable class front answers False (caller appends and lets the prune decide).
    """
    try:
        k2 = {}
        for e in pkg.exports:
            k2[e["index"] + 1] = (pkg.class_name_of(e) if getattr(pkg, "class_name_of", None)
                                  else kinds.get(e["index"] + 1))
        sites, table_sites, groups, unread = collect_name_sites(pkg, k2, blobs, st)
    except Exception:                                  # noqa: BLE001
        return False
    # A renamed class's closing-group row is keyed by the shipped class name, so on a rename back the
    # row is missing and the walk reports one unread class group; resolve the group by position below.
    group_unread = 1 if unread == {"class-group": 1} else 0
    if unread and not group_unread:
        return False
    pay = blobs.get(hit["index"])
    if pay is None:
        return False
    last_off, off = None, 0
    try:
        for _ in range(FRONT_LEN["Class"]):
            last_off = off
            _v, off = sd.read_index(pay, off)
    except Exception:                                  # noqa: BLE001
        return False
    for rec, field in table_sites:
        if rec.get(field) == old_idx and not (rec is hit and field == "name"):
            return False
    for idx, lst in sites.items():
        for o, v, k in lst:
            if v != old_idx:
                continue
            if idx == hit["index"] and k == "front" and o == last_off:
                continue
            return False
    for _idx, (_s, _e, g) in groups.items():
        if old_idx in list(g.get("names") or []) + list(g.get("list") or []) + [g.get("cfg")]:
            return False
    if group_unread:
        stem = os.path.splitext(os.path.basename(getattr(pkg, "path", "") or ""))[0].lower()
        positions = sorted({(int(r["start"]), int(r["stop"]))
                            for (rp, _rc), r in class_group_rows().items()
                            if rp == stem and str(r.get("start", "")).lstrip("-").isdigit()
                            and str(r.get("stop", "")).lstrip("-").isdigit()})
        found = False
        for s0, t0 in positions:
            if not (0 <= s0 < t0 <= len(pay)):
                continue
            g = parse_class_group(pay, s0, t0, len(pkg.names or ()))
            if g is None:
                continue
            found = True
            if old_idx in list(g.get("names") or []) + list(g.get("list") or []) + [g.get("cfg")]:
                return False
        if not found:
            return False
    return True


def apply_class_name_edits(pkg, kinds, hit, old, new, blobs, st, names=None, allow_text_rewrite=False):
    """`problems`: write a class declaration's new name into its export record and the Class payload front.

    The name is two places beside the text: the export record's `name` index and the fifth (last) value of the
    Class payload's front `[Super][0][ScriptText][Children][Name]` (measured: the Class front ends on the
    record's own name on every located Class). A spelling the package's name table already holds reuses its
    index; otherwise one entry is appended carrying the old name entry's flags word (package-owned names set
    bits the modal `0x70010` does not -- `Fire`'s seven class names read `0x4070010`). The old entry is popped
    when it is the table's tail and nothing names it any more (`pop_name_tail`), so a rename back is a round
    trip. Another class's text or an import row that still names the old spelling refuses the rename by name:
    a class rename is one class's text and record, as an enum/struct rename is (`docs/COMPILE.md`), unless
    `allow_text_rewrite` is set (the owner package's own other texts are rewritten by
    `apply_import_text_rewrites`): then each naming text must rewrite cleanly (a double-quoted string
    literal is left alone, as a compiler leaves it). The renamed export is recorded in
    `st["renamed_exports"]` so the text rewrite leaves its edited text alone. When the old entry is named by
    nothing else in the package (`_old_name_unshared`) and the new spelling is not already in the table, the
    entry is renamed **in place**: same index, same front, no renumber and no width change, so a rename back
    returns the shipped bytes; a shared or already-present entry appends/reuses one and releases the old via
    `prune_names`.
    """
    co, cn = class_declaration(old), class_declaration(new)
    if co is None or cn is None or co[0] == cn[0]:
        return []
    cls = co[0]
    old_idx = hit["name"]
    if pkg.name(old_idx).lower() != cls.lower():
        return ["%s: the class export's name %r is not the declaration's %r; not renaming it"
                % (cls, pkg.name(old_idx), cls)]
    texts = {}
    for k, v in class_texts(pkg).items():
        texts[k.lower()] = v[0] if isinstance(v, (tuple, list)) else v
    texts[cls.lower()] = new
    low = cls.lower()
    pat_old = re.compile(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(cls), re.I)
    for k, txt in texts.items():
        if k == low or not txt or not pat_old.search(txt):
            continue
        try:
            _rw, rep = rewrite_rename_text(txt, [(cls, cn[0])])
        except ValueError as exc:
            return ["%s: %s's text cannot be rewritten (%s)" % (cls, k, exc)]
        if not rep:
            continue                                # only a comment, a string or a non-class identifier spelled it
        if not allow_text_rewrite:
            return ["%s: the edit renames the class but %s's text still names it; a class rename is one "
                    "class's text (docs/COMPILE.md)" % (cls, k)]
    shared_old = any(e["index"] != hit["index"] and e["name"] == old_idx for e in pkg.exports)
    shared_old = shared_old or any(old_idx in (im["name"], im["class"], im["class_package"])
                                    for im in pkg.imports or [])
    new_idx = next((i for i in range(len(pkg.names or [])) if pkg.name(i).lower() == cn[0].lower()), None)
    old_entry = pkg.names[old_idx]
    old_name = pkg.name(old_idx)
    flags = old_entry[1] if isinstance(old_entry, (tuple, list)) and len(old_entry) > 1 else NAME_FLAGS
    pay = blobs[hit["index"]]
    try:
        vals, old_off = front_at(pay, old_idx, nfront=5)
    except (ValueError, IndexError, struct.error) as exc:
        return ["%s: the Class payload's front does not read (%s)" % (cls, exc)]
    if vals[4] != old_idx:
        return ["%s: the Class front's Name %r is not the record's %r; not renaming it"
                % (cls, vals[4], old_idx)]
    inplace = (new_idx is None and not shared_old
               and _old_name_unshared(pkg, hit, old_idx, blobs, kinds, st))
    if inplace:
        pkg.names[old_idx] = (cn[0], flags)
        st["names_renamed"] = st.get("names_renamed", 0) + 1
    else:
        if new_idx is None:
            new_idx = len(pkg.names)
            pkg.names.append((cn[0], flags))
            st["add_names"] = st.get("add_names", 0) + 1
        try:
            new_pay = set_front(pay, old_idx, {4: new_idx}, nfront=5)
        except ValueError as exc:
            return ["%s: the Class front cannot be rewritten (%s)" % (cls, exc)]
        blobs[hit["index"]] = new_pay
        hit["name"] = new_idx
        if len(new_pay) != len(pay):
            st["resized"] += 1
            st["_front_delta"] = st.get("_front_delta", 0) + (len(new_pay) - len(pay))
    names = names if names is not None else {}
    names[hit["index"] + 1] = cn[0]
    st["class_renamed"] = st.get("class_renamed", 0) + 1
    pkey = os.path.splitext(os.path.basename(getattr(pkg, "path", "") or ""))[0].lower()
    st.setdefault("class_group_alias", {})[(pkey, cn[0].lower())] = cls.lower()
    # The emitter's output is keyed by the record's shipped class name (it walks the shipped export
    # records), and the tree texts are keyed that way too: body and text lookups use the shipped name.
    st.setdefault("class_name_alias", {})[cn[0].lower()] = cls
    st.setdefault("renamed_exports", set()).add(hit["index"])
    st.setdefault("renamed_classes", {})[old_name] = cn[0]
    if not inplace:
        if shared_old:
            # Another export/import in the owner package shares the class's old name entry: the class takes
            # the new entry and the unrelated sites keep the old one (recorded as a prune candidate so a
            # later drop may release it, and `prune_names` keeps it while any site still names it).
            st.setdefault("name_cand_idx", set()).add(old_idx)
        else:
            pop_name_tail(pkg, texts, old_idx, None, st)
    return []


def apply_class_base_edits(pkg, kinds, hit, old, new, blobs, st, keep_sizes=False):
    """`problems`: write a class declaration's `extends X` into the record `super` and the payload front slot 0.

    A class's base is two copies of the same signed compact reference: the export record's `super` and the
    payload front's first value (`[Super][0][ScriptText][Children][Name]`, front length 5; measured on all
    2,310 non-root classes, 0 mismatches between record and front). A base in another package is a `Class`
    import, appended with its `Package` import when the package names neither (`resolve_class_ref`). The
    inherited fields the change also moves -- `ClassFlags` and the closing group -- are written by their own
    rules (`apply_class_flag_edits`, `apply_class_group_edits`) and, for descendants, by the cascade rows.
    """
    co, cn = class_declaration(old), class_declaration(new)
    if co is None or cn is None:
        return []
    old_base, new_base = (co[1] or "").strip(), (cn[1] or "").strip()
    if old_base.lower() == new_base.lower():
        return []
    cls = pkg.name(hit["name"])
    old_ref = hit.get("super") or 0
    old_name = class_group_ref_name(pkg, old_ref) if old_ref else ""
    if old_ref == 0 or old_name.lower() != old_base.lower():
        return ["%s: the shipped Super %r names %r, not the declared base %r; not rewriting it"
                % (cls, old_ref, old_name, old_base or "(none)")]
    pay = blobs[hit["index"]]
    try:
        vals, old_off = front_at(pay, hit["name"], nfront=5)
    except ValueError as exc:
        return ["%s: the Class payload's front does not read (%s)" % (cls, exc)]
    if vals[0] != old_ref:
        return ["%s: the Class front's Super %r disagrees with the record's %r; not rewriting it"
                % (cls, vals[0], old_ref)]
    try:
        new_ref = resolve_class_ref(pkg, kinds, new_base)
    except ValueError as exc:
        return ["%s: %s" % (cls, exc)]
    if not new_ref:
        return ["%s: the base %r resolves to no Class reference" % (cls, new_base)]
    try:
        new_pay = set_front(pay, hit["name"], {0: new_ref}, nfront=5)
    except ValueError as exc:
        return ["%s: the Class front cannot be rewritten (%s)" % (cls, exc)]
    if keep_sizes and len(new_pay) != len(pay):
        return ["%s: the base change resizes the Class payload %d -> %d bytes under --keep-payload-sizes"
                % (cls, len(pay), len(new_pay))]
    try:
        _nv, new_off = front_at(new_pay, hit["name"], nfront=5)
    except ValueError:
        new_off = old_off
    blobs[hit["index"]] = new_pay
    hit["super"] = new_ref
    st["_front_delta"] = st.get("_front_delta", 0) + (new_off - old_off)
    if len(new_pay) != len(pay):
        st["resized"] += 1
    st["class_base"] = st.get("class_base", 0) + 1
    return []



def apply_class_flag_edits(pkg, kinds, hit, old, new, blobs, st):
    """`problems`: write a class declaration's modifier-word or `extends` edit into its `ClassFlags` dword.

    A class the plan left to this path (`own_path` in the `--decl-edits` CSV: its own words, `Within` or base
    moved) computes its new expectation against the run's edited declarations (`decl_edit_tables`), so an
    ancestor whose own edit moves an inherited word reaches it here. A class whose own declaration fields
    did not move is the `--flag-cascade` row's and returns early.
    """
    co, cn = class_declaration(old), class_declaration(new)
    if co is None or cn is None:
        return []
    base_changed = (co[1] or "").strip().lower() != (cn[1] or "").strip().lower()
    cls = pkg.name(hit["name"])
    pname = os.path.splitext(os.path.basename(getattr(pkg, "path", "") or ""))[0].lower()
    key = (pname, cls.lower())
    entry = (_DECL_EDITS or {}).get(key)
    own_path = bool(entry[3]) if entry else (
        base_changed or co[3] != cn[3]
        or (co[2] or "").strip().lower() != (cn[2] or "").strip().lower())
    if not own_path and not base_changed and co[3] == cn[3]:
        return []
    kinds_changed = {w.split("(", 1)[0] for w in (co[3] ^ cn[3])}
    bad = sorted(kinds_changed - CLASS_FLAG_WORDS - CLASS_GROUP_WORDS - CLASS_DEPENDS_WORDS)
    if bad:
        return ["%s: class modifier(s) %s have no measured ClassFlags rule" % (cls, ", ".join(bad))]
    if not base_changed and not (kinds_changed & CLASS_FLAG_WORDS) and not own_path:
        return []                       # a closing-group word only: `apply_class_group_edits` writes it
    words, posmap = class_flag_tables()
    sup = class_super_map()
    if key not in words:
        # A class the shipped census does not name -- a rebuilt base's renamed class: its own and its
        # ancestors' words are the base System's own texts (`_system_class_state`), so the chain the
        # declaration edit is scored against is the base's, not the shipped spelling's.
        base_state = _system_class_state(os.path.dirname(getattr(pkg, "path", "") or ""))
        if base_state is not None and key in base_state[0]:
            words, sup = base_state[0], base_state[2]
    words_full, _, over_edits = decl_edit_tables(words, None, sup)
    pos = posmap.get(key)
    if pos is not None:
        pos += st.get("_front_delta", 0)
    anc = class_ancestor_words(key[0], key[1], words=words, sup=sup)
    over = dict(over_edits or {})
    if base_changed:
        bk = class_base_key(pname, cn[1], sup=sup)
        if bk is None:
            return ["%s: the base %r resolves to no class package" % (cls, cn[1])]
        over[key] = bk
    anc_new = ([words_full.get(a, ()) for a in ancestor_keys_v(key, sup, over)]
               if (base_changed or (own_path and _DECL_EDITS)) else anc)
    old_bits = class_flag_expected(co[3], anc) & CLASS_FLAG_MASK
    new_bits = class_flag_expected(cn[3], anc_new) & CLASS_FLAG_MASK
    moved = changed_flag_descendants(key, co[3], cn[3], words=words, sup=sup,
                                     old_anc=anc, new_anc=anc_new,
                                     words_new=words_full, over=over)
    if moved:
        casc = _FLAG_CASCADE or {}
        own_keys = {k for k, v in (_DECL_EDITS or {}).items() if v[3]}
        missing = sorted(k for k, bits in moved.items()
                         if k not in own_keys and casc.get(k) != bits)
        if missing:
            names = ["%s.%s" % (p, c) for (p, c) in missing]
            pkgs_ = sorted({p for (p, _c) in missing})
            why = ("the inherited-word cascade is not written" if _FLAG_CASCADE is None
                   else "no --flag-cascade plan covers these descendants")
            return ["%s: the edit moves the ClassFlags of %d descendant class(es) (%s%s) in %s; %s"
                    % (cls, len(names), ", ".join(names[:4]), ", ..." if len(names) > 4 else "",
                       ", ".join(pkgs_), why)]
    if old_bits == new_bits:
        return []
    if pos is None:
        # The same sixteen-zero witness the census uses for the 115 unlocated classes.
        pay0 = blobs.get(hit["index"]) or b""
        cands = [p for p in range(0, max(0, len(pay0) - 19))
                 if pay0[p + 4:p + 20] == b"\x00" * 16
                 and (struct.unpack_from("<I", pay0, p)[0] & CLASS_FLAG_MASK) == old_bits]
        if len(cands) == 1:
            pos = cands[0]
        else:
            return ["%s: the class record carries no located ClassFlags dword "
                    "(inventory/class_decl_words.csv; the sixteen-zero witness found %d candidate(s))"
                    % (cls, len(cands))]
    pay = blobs[hit["index"]]
    new_pay, why = rewrite_class_flags(pay, pos, old_bits, new_bits)
    if why:
        return ["%s: %s" % (cls, why)]
    blobs[hit["index"]] = new_pay
    st["class_flags"] = st.get("class_flags", 0) + 1
    return []


def _release_group_names(st, old_group, cfg_idx, list_idx, names_idx):
    """Record the name entries a closing-group rewrite stops naming as `prune_names` candidates.

    A `config(NAME)` or a category the group drops leaves its name entry unreferenced after the edit. On the
    round trip that removes the words, the entry was appended by the previous build, so it sits below this
    run's `name_count0` and `pop_names_removed`'s token rule cannot reach it (`probecfg`/`probecat` stayed in
    the table, +28/+29 bytes). `prune_names` drops a candidate only when no surviving site names it, so a
    spelling another class, record or payload still uses stays.
    """
    old = {v for v in [old_group["cfg"]] + list(old_group["list"]) + list(old_group["names"]) if v}
    new = {v for v in [cfg_idx] + list(list_idx) + list(names_idx) if v}
    gone = old - new
    if gone:
        st.setdefault("name_cand_idx", set()).update(gone)
    return gone



def apply_class_group_edits(pkg, kinds, hit, old, new, blobs, st):
    """`problems`: write a class declaration's closing-group edit -- `extends`, `config`, categories, `Within`, `dependsOn`.

    The record's closing group (`class_group_tables`, `parse_class_group`) carries four fields this rule
    scores (`inventory/class_group_rule.csv`): the class's dependency package names (`class_dependencies`,
    the deduplicated ancestor package chain, own package first -- 2,319 of 2,319 located records, order
    included), `Within` (`within_expected`: own `within X`, else the nearest ancestor's, else `Object`),
    `ConfigName` (`class_config_expected`) and the categories list (`class_categories`). The writer checks
    each shipped field against the old declaration's rule before rewriting: an `extends` change moves the
    ancestor chain, so every inherited field is computed against the new chain (`ancestor_keys_v`, and for
    a class the plan left to its own path the run's edited declarations from `--decl-edits`); an unsigned
    `within` resolves a class name to this package's `Class` export or a `Class` import (`resolve_class_ref`,
    appending imports when the package carries none); a `config(NAME)` word moves the record name (a name the
    table lacks is appended case-insensitively matched, else as spelled); `hidecategories`/`showcategories`
    re-lay the list; and `dependsOn(...)` appends a target's package to the dependency array when the chain
    does not already carry it (a writer's rule: no shipped instance names a `dependsOn` target outside its
    chain, `docs/COMPILE.md`). Descendants whose inherited fields move are rewritten from the
    `--group-cascade` rows the plan writes. The `ClassFlags` dword is left to `apply_class_flag_edits`: the
    407 classes declaring `config(...)` split 406/1 on bit 0x4 while 1,155 classes declaring no `config`
    also carry it, so no bit is attributed to these words.
    """
    co, cn = class_declaration(old), class_declaration(new)
    if co is None or cn is None:
        return []
    oc, oh, osh = class_group_words(co[3])
    nc, nh, nsh = class_group_words(cn[3])
    dep_old, dep_new = class_depends_words(co[3]), class_depends_words(cn[3])
    ow, nw = (co[2] or "").strip(), (cn[2] or "").strip()
    base_old = (co[1] or "").strip().lower()
    base_new = (cn[1] or "").strip().lower()
    base_changed = base_old != base_new
    cls = pkg.name(hit["name"])
    pname = os.path.splitext(os.path.basename(getattr(pkg, "path", "") or ""))[0].lower()
    key = (pname, cls.lower())
    entry = (_DECL_EDITS or {}).get(key)
    own_path = bool(entry[3]) if entry else (
        base_changed or (oc, oh, osh) != (nc, nh, nsh) or ow.lower() != nw.lower() or dep_old != dep_new)
    if (not own_path and not base_changed and (oc, oh, osh) == (nc, nh, nsh) and ow.lower() == nw.lower()
            and dep_old == dep_new):
        return []
    words, withins, sup = class_flag_tables()[0], class_withins(), class_super_map()
    # The old state is the base System's own class texts (`_system_class_state`), the same state the plan
    # reads under --dump: on the shipped dump it equals the census on all 2,319 classes, and on a rebuilt
    # base it carries the classes the census does not name (`Engine/PathNodeX`) and the fields a previous
    # round moved. A class the census does not name has no census row either way.
    base_state = _system_class_state(os.path.dirname(getattr(pkg, "path", "") or ""))
    if base_state is not None and key in base_state[0]:
        words, withins, sup = base_state[0], base_state[1], base_state[2]
    words_full, withins_full, over_edits = decl_edit_tables(words, withins, sup)
    deps = class_dependencies(key[0], key[1], sup=sup)
    anc = class_ancestor_words(key[0], key[1], words=words, sup=sup)
    bk = None
    if base_changed:
        bk = class_base_key(pname, cn[1], sup=sup)
        if bk is None:
            return ["%s: the base %r resolves to no class package" % (cls, cn[1])]
    over = dict(over_edits or {})
    if bk is not None:
        over[key] = bk
    deps_new = class_dependencies_v(key, sup, over) if over else list(deps)
    # A `dependsOn(Target)` adds the target's package to the record's dependency array on top of the chain;
    # the old declaration's targets are what the record carries before this edit, so the old array is the
    # chain plus those packages (`old_deps`). Dropping the word drops the package again.
    pkgs_map = None

    def _dep_packages(tgts, chain):
        nonlocal pkgs_map
        if pkgs_map is None:
            pkgs_map = dict(class_name_packages())
            if base_state is not None:
                for _c, _ps in _base_name_packages(base_state).items():
                    pkgs_map.setdefault(_c, [])
                    for _p in _ps:
                        if _p not in pkgs_map[_c]:
                            pkgs_map[_c].append(_p)
        out = []
        for tgt in tgts:
            tp = list(pkgs_map.get(tgt.lower()) or [])
            if not tp:
                raise ValueError("dependsOn(%s) names no class inventory/classes.csv declares" % tgt)
            pick = None
            if len(tp) == 1:
                pick = tp[0]
            else:
                in_chain = [p for p in tp if p.lower() in [x.lower() for x in chain]]
                if len(in_chain) == 1:
                    pick = in_chain[0]
            if pick is None:
                raise ValueError("dependsOn(%s) names package(s) %s; cannot tell which package the target is in"
                                 % (tgt, ", ".join(tp)))
            if pick.lower() not in [x.lower() for x in chain] and pick.lower() not in [x.lower() for x in out]:
                out.append(package_canon(pick))
        return out

    try:
        old_extra = _dep_packages(dep_old, deps) if dep_old else []
        deps_new.extend(_dep_packages(dep_new, deps_new) if dep_new else [])
    except ValueError as exc:
        return ["%s: %s" % (cls, exc)]
    old_deps = list(deps) + old_extra
    if (not own_path and not base_changed and (oc, oh, osh) == (nc, nh, nsh) and ow.lower() == nw.lower()
            and dep_new == dep_old and [x.lower() for x in deps_new] == [x.lower() for x in old_deps]):
        st["class_groups"] = st.get("class_groups", 0) + 1
        return []
    pay = blobs[hit["index"]]
    _cout = collections.Counter()
    _exp_old = dict(class_group_expect_v(key, words=words, withins=withins, sup=sup))
    _exp_old["deps"] = list(old_deps)
    pos, _by = class_group_pos(pkg, key, pay, _exp_old,
                               delta=st.get("_front_delta", 0), out=_cout)
    if pos is None:
        return ["%s: the class record's closing group is not located (%s; %d ambiguous declaration-rule "
                "match(es)); a config/hidecategories/showcategories/within edit compiles only where the "
                "group parses" % (cls, _by, _cout["ambiguous"])]
    if _by == "declaration-rule":
        st["base_groups"] = st.get("base_groups", 0) + 1
    start, stop = pos
    g = parse_class_group(pay, start, stop, len(pkg.names or ()))
    if g is None:
        return ["%s: the class record's closing group at %d..%d does not parse" % (cls, start, stop)]
    rec_names = [pkg.name(v).lower() for v in g["names"]]
    if rec_names != [x.lower() for x in old_deps]:
        return ["%s: the record's dependency packages %s do not match the class chain rule (%s)"
                % (cls, [pkg.name(v) for v in g["names"]], old_deps)]
    exp_old_cfg = class_config_expected(co[3], anc)
    if pkg.name(g["cfg"]).lower() != exp_old_cfg.lower():
        return ["%s: the record's ConfigName %r does not match the declaration rule (%s)"
                % (cls, pkg.name(g["cfg"]), exp_old_cfg)]
    rec_list = [pkg.name(v) for v in g["list"]]
    exp_old = class_categories(co[3], anc)
    if [x.lower() for x in rec_list] != [x.lower() for x in exp_old]:
        return ["%s: the record's categories %s do not follow the declaration rule (%s)"
                % (cls, rec_list, exp_old)]
    row = class_group_rows().get(key) or {}
    exp_old_within = (row.get("within_expected")
                      or class_group_expect_v(key, words=words, withins=withins, sup=sup)["within"]
                      or (ow or "Object"))
    if class_group_ref_name(pkg, g["ref"]).lower() != exp_old_within.lower():
        return ["%s: the record's Within %r does not match the declaration rule (%s)"
                % (cls, class_group_ref_name(pkg, g["ref"]), exp_old_within)]
    anc_new = ([words_full.get(a, ()) for a in ancestor_keys_v(key, sup, over)]
               if (base_changed or (own_path and _DECL_EDITS)) else anc)
    exp_new_cfg = class_config_expected(cn[3], anc_new)
    cfg_idx = g["cfg"]
    if exp_new_cfg.lower() != pkg.name(g["cfg"]).lower():
        cfg_idx = class_group_name_index(pkg, st, exp_new_cfg)
    exp_new_cats = class_categories(cn[3], anc_new)
    list_idx = list(g["list"])
    if ([x.lower() for x in exp_new_cats] != [x.lower() for x in exp_old]
            or base_changed):
        list_idx = [class_group_name_index(pkg, st, x) for x in exp_new_cats]
    names_idx = list(g["names"])
    if dep_new != dep_old or [x.lower() for x in deps_new] != [x.lower() for x in old_deps]:
        by_name = {}
        for v in g["names"]:
            by_name.setdefault(pkg.name(v).lower(), v)
        names_idx = []
        for d in deps_new:
            idx = by_name.get(d.lower())
            if idx is None:
                idx = class_group_name_index(pkg, st, package_canon(d))
            names_idx.append(idx)
    ref_idx = g["ref"]
    if nw:
        exp_new_within = nw
    elif base_changed or (own_path and _DECL_EDITS):
        exp_new_within = (class_group_expect_v(key, words=words_full, withins=withins_full,
                                               sup=sup, over=over)["within"] or "Object")
    else:
        exp_new_within = (row.get("within_inherited") or "").strip()
        if not exp_new_within:
            exp_new_within = "Object"
            for _a in ancestor_keys_v(key, sup):
                _wa = (withins.get(_a) or "").strip()
                if _wa:
                    exp_new_within = _wa
                    break
    if exp_new_within.lower() != class_group_ref_name(pkg, g["ref"]).lower():
        try:
            ref_idx = resolve_class_ref(pkg, kinds, exp_new_within)
        except ValueError as exc:
            return ["%s: %s" % (cls, exc)]
        if ref_idx == 0:
            return ["%s: within %r resolves to no Class in the package" % (cls, exp_new_within)]
    _release_group_names(st, g, cfg_idx, list_idx, names_idx)
    group = class_group_bytes(names_idx, ref_idx, cfg_idx, list_idx)
    if group == pay[start:stop]:
        return []
    blobs[hit["index"]] = pay[:start] + group + pay[stop:]
    _fd = st.get("_front_delta", 0)
    st.setdefault("class_group_spans", {})[hit["index"]] = (start - _fd, start + len(group) - _fd)
    if len(group) != stop - start:
        st["resized"] = st.get("resized", 0) + 1
    st["class_groups"] = st.get("class_groups", 0) + 1
    return []


def apply_group_cascade(pkg, kinds, blobs, st):
    """`problems`: rewrite the closing group of a descendant whose inherited declaration fields moved.

    Rows come from the same plan that writes `--flag-cascade` (`--group-cascade-out`): each is a class whose
    shipped `ConfigName`, categories list, `Within` reference or dependency array no longer follows the class
    chain once an edited declaration is substituted. The shipped fields are validated against the shipped
    rule before any is rewritten; a field the plan does not name is left as it is.
    """
    if not _GROUP_CASCADE:
        return []
    pname = os.path.splitext(os.path.basename(getattr(pkg, "path", "") or ""))[0].lower()
    problems = []
    words, withins, sup = class_flag_tables()[0], class_withins(), class_super_map()
    # The record's current fields are the base System's own chain rule (`_system_class_state`), not the
    # shipped census: a base a previous round rebuilt can carry a different ConfigName or categories list
    # on the descendant (the round trip that removes the words the round trip that added them wrote).
    base_state = _system_class_state(os.path.dirname(getattr(pkg, "path", "") or ""))
    if base_state is not None:
        words, withins, sup = base_state[0], base_state[1], base_state[2]
    for (cp, cc), fields in sorted(_GROUP_CASCADE.items()):
        if cp != pname:
            continue
        ce = cascade_class_export(pkg, cc, st)
        if ce is None:
            problems.append("%s: the group cascade names class %s, the package declares none" % (pname, cc))
            continue
        key = (cp, cc)
        pay = blobs[ce["index"]]
        old = class_group_expect_v(key, words=words, withins=withins, sup=sup)
        _fd = (st.get("class_front_delta") or {}).get(ce["index"], 0)
        pos, _by = class_group_pos(pkg, key, pay, old, delta=_fd)
        if pos is None:
            problems.append("%s: %s: the class record's closing group is not located on the base payload "
                            "(%s)" % (pname, cc, _by))
            continue
        start, stop = pos
        g = parse_class_group(pay, start, stop, len(pkg.names or ()))
        if g is None or not group_fields_match(pkg, g, old):
            problems.append("%s: %s: cascade: the record at %d..%d does not match the base's declaration "
                            "rule (%r)" % (pname, cc, start, stop, g))
            continue
        if _by == "declaration-rule":
            st["base_groups"] = st.get("base_groups", 0) + 1
        cfg_idx = g["cfg"]
        if "cfg" in fields and fields["cfg"].lower() != pkg.name(g["cfg"]).lower():
            cfg_idx = class_group_name_index(pkg, st, fields["cfg"])
        list_idx = list(g["list"])
        if "cats" in fields:
            list_idx = [class_group_name_index(pkg, st, x) for x in fields["cats"]]
        names_idx = list(g["names"])
        if "deps" in fields:
            by_name = {}
            for v in g["names"]:
                by_name.setdefault(pkg.name(v).lower(), v)
            names_idx = []
            for d in fields["deps"]:
                idx = by_name.get(d.lower())
                if idx is None:
                    idx = class_group_name_index(pkg, st, package_canon(d))
                names_idx.append(idx)
        ref_idx = g["ref"]
        if "within" in fields and fields["within"].lower() != class_group_ref_name(pkg, g["ref"]).lower():
            try:
                ref_idx = resolve_class_ref(pkg, kinds, fields["within"])
            except ValueError as exc:
                problems.append("%s: %s: cascade: %s" % (pname, cc, exc))
                continue
            if not ref_idx:
                problems.append("%s: %s: cascade: within %r resolves to no Class"
                                % (pname, cc, fields["within"]))
                continue
        _release_group_names(st, g, cfg_idx, list_idx, names_idx)
        group = class_group_bytes(names_idx, ref_idx, cfg_idx, list_idx)
        if group == pay[start:stop]:
            continue
        blobs[ce["index"]] = pay[:start] + group + pay[stop:]
        st.setdefault("class_group_spans", {})[ce["index"]] = (start - _fd, start + len(group) - _fd)
        if len(group) != stop - start:
            st["resized"] = st.get("resized", 0) + 1
        st["class_groups_cascade"] = st.get("class_groups_cascade", 0) + 1
    return problems



def class_script_starts(pkg, ce, cls):
    """Expanded offsets of a class `Script`'s condition expressions, or `None` when the class has no located one.

    The class's serialized `Script` is the concatenation of its `replication { }` conditions, one per `if`
    entry in source order plus the `0x47` marker (`tools/uscript-repconditions.py`,
    `inventory/rep_conditions.csv`). Its expanded offset -- each compact index operand widening to a four-byte
    slot -- is what `RepOffset` carries for the base declaration of a replicated function (U67).
    """
    hit = _COMPILED_SCRIPTS.get((getattr(pkg, "package_name", "").lower(), cls.lower()))
    if hit is not None:
        return hit[2]
    row = _chain_rows().get((getattr(pkg, "package_name", "").lower(), cls.lower()))
    if row is None:
        return None
    payload = pkg.data[ce["offset"]:ce["offset"] + ce["size"]]
    stream = urep.script_slice(payload, row)
    if stream is None:
        return None
    try:
        starts, total, _n = urep.class_condition_starts(stream)
    except Exception:                                             # noqa: BLE001 - an unreadable script is a refusal
        return None
    if total != int(row["script_len"]):
        return None
    return starts


def compiled_class_starts(pkg, cls):
    """The emitter's expanded condition starts for `cls` when its class Script was compiled this run.

    `None` when the package has no `class_script_emit.csv` row for the class (a `--check` fixture or a run
    without `--emit`), so a caller falls back to the shipped Script's starts only when the condition list did
    not change (`docs/COMPILE.md`).
    """
    pk = os.path.splitext(os.path.basename(getattr(pkg, "path", "") or ""))[0].lower()
    val = _COMPILED_SCRIPTS.get((pk, cls.lower()))
    if val is None:
        val = _COMPILED_SCRIPTS.get((getattr(pkg, "package_name", "").lower(), cls.lower()))
    return None if val is None else val[2]


def net_property_offset(starts, ifs, name):
    """The `u16` a `0x20` property record carries after its Category: its entry's condition start, expanded.

    `property_tail` skips those two bytes when `PropertyFlags & 0x20`; measured over the 18 packages
    (`tools/uscript-repconditions.py`, `inventory/rep_conditions.csv`, the `net_prop_*` columns) every
    class-level property record with that bit is named by an `if` entry of the class's `replication { }`
    block and its two bytes equal `starts[k]` -- the expanded offset of the entry's condition in the class's
    own `Script`: 315 of 318, the other three `Engine.Powerups` (class record unlocated). `None` when the
    name resolves to no single condition or the class's Script is not located.
    """
    if starts is None:
        return None
    hits = [k for k, e in enumerate(ifs or ()) if name.lower() in e.get("names", ())]
    if len(hits) != 1 or hits[0] >= len(starts):
        return None
    return starts[hits[0]] & 0xFFFF


_COMPILED_SCRIPTS = {}


def apply_class_script_edits(pkg, kinds, ce, old, new, blobs, st, keep_sizes=False):
    """`problems`: write the class's own `Script` from the emitter's compiled condition stream.

    The class's serialised `Script` sits between the record front and the front's 42-byte tail
    (`inventory/class_record_chain.csv`: `start = prefix_end + store_head - 42 - script_store`; the declared
    expanded size is the dword at `start - 4`). `_COMPILED_SCRIPTS` carries the emitter's `(stream, wide size,
    starts)` for the class's new text (`class_script_emit.csv`): the stream replaces the stored bytes and the
    dword is rewritten. A Net `Function`'s `RepOffset` and a `0x20` property record's two-byte condition field
    that equals an entry's old expanded start moves to the compiled start of the same entry (index order).
    Entries are paired by `urep.align_conditions` (shared names), so an entry added or removed shifts the
    surviving entries' starts and a removed entry's `RepOffset`/field is left to the Net-flip and property
    passes (docs/COMPILE.md).
    """
    cls = pkg.name(ce["name"])
    compiled = _COMPILED_SCRIPTS.get((getattr(pkg, "package_name", "").lower(), cls.lower()))
    if compiled is None:
        return []
    a = urep.conditions(ffr.live_text(old))
    b = urep.conditions(ffr.live_text(new))
    if a == b:
        return []
    try:
        pairs, removed, _added = urep.align_conditions(ffr.live_text(old), ffr.live_text(new))
    except ValueError as exc:
        return ["%s: %s" % (cls, exc)]
    gone_k = set(removed)
    row = _chain_rows().get((getattr(pkg, "package_name", "").lower(), cls.lower()))
    if row is None:
        return ["%s: the class Script is not located (inventory/class_record_chain.csv)" % cls]
    payload = blobs[ce["index"]]
    pe = int(row["prefix_end"])
    head = pe + int(row["store_head"])
    stored = int(row["script_store"])
    declared = int(row["script_len"])
    start = head - 42 - stored
    if start < 4 or start + stored + 42 != head:
        return ["%s: the recorded class Script does not fit the payload (%d, %d)" % (cls, start, stored)]
    if struct.unpack_from("<I", payload, start - 4)[0] != declared:
        return ["%s: the front's script length dword does not read the recorded %d" % (cls, declared)]
    stream, size, starts = compiled
    if len(starts) != len(b):
        return ["%s: the emitter's compiled condition starts (%d) do not match the %d conditions"
                % (cls, len(starts), len(b))]
    try:
        old_starts, total, _roots = urep.class_condition_starts(payload[start:start + stored])
    except Exception as exc:                                      # noqa: BLE001 - a refusal, named
        return ["%s: the shipped class Script does not read (%s)" % (cls, exc)]
    if total != declared or len(old_starts) != len(a):
        return ["%s: the shipped Script reads %d starts of %d bytes for %d conditions; the front declares %d"
                % (cls, len(old_starts), total, len(a), declared)]
    ifs_old = [e for e in urep.block_entries(ffr.live_text(old)) if e["has_if"]]
    old_entries = urep.entry_names(ffr.live_text(old))
    out = bytearray(payload[:start - 4] + struct.pack("<I", size) + stream + payload[start + stored:])
    if keep_sizes and len(out) != len(payload):
        return ["%s: the compiled class Script changes the payload size %d -> %d under --keep-payload-sizes"
                % (cls, len(payload), len(out))]
    moved = []
    for e in pkg.exports:
        if kinds.get(e["index"] + 1) != "Function" or e["outer"] != ce["index"] + 1:
            continue
        pay = blobs[e["index"]]
        foff = urep.flags_offset_from_end(pay)
        if len(pay) < foff or not (struct.unpack_from("<I", pay, len(pay) - foff)[0] & 0x40):
            continue
        voff = len(pay) - 2
        if voff < 0:
            continue
        val = struct.unpack_from("<H", pay, voff)[0]
        if val == 0xFFFF:
            continue
        fn_low = pkg.name(e["name"]).lower()
        fhits = [i for i, en_ in enumerate(ifs_old) if fn_low in en_["names"]]
        if len(fhits) == 1:
            k = fhits[0]
        else:
            k = next((i for i, s0 in enumerate(old_starts) if s0 == val), None)
        if k is None:
            if any(starts[jj] == val for _kk, jj in pairs):
                continue                       # already moved to its entry's compiled start
            return ["%s.%s: the RepOffset %d is no condition start of the shipped Script"
                    % (cls, pkg.name(e["name"]), val)]
        if k in gone_k:
            continue
        j = next((jj for kk, jj in pairs if kk == k), None)
        if j is None:
            continue
        if starts[j] != val:
            blobs[e["index"]] = pay[:voff] + struct.pack("<H", starts[j] & 0xFFFF) + pay[voff + 2:]
            moved.append("%s.RepOffset %d->%d" % (pkg.name(e["name"]), val, starts[j]))
    for e in pkg.exports:
        if kinds.get(e["index"] + 1) not in (PROPERTY_KINDS | {"PointerProperty"}):
            continue
        if e["outer"] != ce["index"] + 1:
            continue
        pay = blobs[e["index"]]
        try:
            _fv, fe = prop_front(pay)
        except Exception:                                          # noqa: BLE001 - not a property front
            continue
        if fe + 8 > len(pay):
            continue
        if not (struct.unpack_from("<I", pay, fe + 4)[0] & 0x20):
            continue
        try:
            _cat, off = sd.read_index(pay, fe + 8)
        except Exception:                                          # noqa: BLE001 - refused by the reader
            continue
        if off + 2 > len(pay):
            continue
        val = struct.unpack_from("<H", pay, off)[0]
        pm_low = pkg.name(e["name"]).lower()
        if pm_low not in old_entries:
            continue                           # newly Net: apply_replication_edits wrote its field
        phits = [i for i, en_ in enumerate(ifs_old) if pm_low in en_["names"]]
        if len(phits) == 1:
            k = phits[0]
        else:
            k = next((i for i, s0 in enumerate(old_starts) if s0 == val), None)
        if k is None:
            if any(starts[jj] == val for _kk, jj in pairs):
                continue                       # already moved to its entry's compiled start
            return ["%s.%s: the property's condition field %d is no condition start of the shipped Script"
                    % (cls, pkg.name(e["name"]), val)]
        if k in gone_k:
            continue
        j = next((jj for kk, jj in pairs if kk == k), None)
        if j is None:
            continue
        if starts[j] != val:
            blobs[e["index"]] = pay[:off] + struct.pack("<H", starts[j] & 0xFFFF) + pay[off + 2:]
            moved.append("%s.%d %d->%d" % (pkg.name(e["name"]), 0x20, val, starts[j]))
    blobs[ce["index"]] = bytes(out)
    st["class_scripts"] = st.get("class_scripts", 0) + 1
    st["_front_delta"] = st.get("_front_delta", 0) + (len(out) - len(payload))
    if len(out) != len(payload):
        st["resized"] = st.get("resized", 0) + 1
    if moved:
        st["rep_offsets_moved"] = st.get("rep_offsets_moved", 0) + len(moved)
    return []


def ancestor_declares(pkg, ce, fname, directory):
    """True when a class above `ce` declares a function named `fname` (so `ce`'s declaration overrides it)."""
    curpkg, cur, seen = pkg, ce, set()
    while True:
        key = (getattr(curpkg, "path", id(curpkg)), cur.get("index"))
        if key in seen:
            return False
        seen.add(key)
        parent_pkg, parent = ffr._parent(curpkg, cur, directory)
        if parent is None:
            return False
        cname = parent_pkg.name(parent["name"])
        text = ffr.class_texts(parent_pkg).get(cname.lower(), "")
        if any(m.group(3).lower() == fname.lower() for m in ffr.DECL.finditer(text)):
            return True
        curpkg, cur = parent_pkg, parent


def cascade_flags_pos(pos, st, export_index):
    """`pos` from the shipped census advanced by the same run's front delta on that export.

    `inventory/class_decl_words.csv` records each class record's `flags_pos` on the shipped payload. A
    rename the same run writes can append a name entry (a shared old name) whose compact index is wider
    than the old one, growing the Class payload front by a byte and moving `ClassFlags` with it; this is
    the offset the `--flag-cascade` loop has to write at.
    """
    if pos is None:
        return None
    return pos + (st.get("class_front_delta") or {}).get(export_index, 0)


def cascade_class_export(pkg, cc, st):
    """The `Class` export a cascade CSV row names, matched through a rename the same run wrote.

    `--flag-cascade`, `--group-cascade` and `--const-cascade` are planned from the shipped texts, so their
    `class` column is the shipped spelling. A run that also renames the class has already rewritten the export
    record's name index, and `apply_class_name_edits` records `st["class_name_alias"][new.lower()] = old`, so
    either spelling names the record. `cc` is compared lower-cased (the CSV keys are folded).
    """
    alias = st.get("class_name_alias") or {}
    cc = (cc or "").lower()
    for x in pkg.exports:
        if pkg.class_name_of(x) != "Class":
            continue
        cur = pkg.name(x["name"]).lower()
        if cur == cc or (alias.get(cur) or "").lower() == cc:
            return x
    return None


def tree_derived(old_text, tree_text, derive):
    """`(edited, extra, error)`: apply a declaration edit to the class text the source tree carries.

    A change loop that names one class in `--edit` *and* in `--drop` skips the tree half (`tools/build.sh`
    leaves the tree as the edit file wrote it), so the declaration edit cuts the **edited** text. A drop-only
    run's `--tree-drop` has already cut the tree, so its tree text equals the derivation from the shipped text
    and is taken as it stands -- and a second drop on the same class cuts the text the first one left.
    `derive(text)` returns `(edited, extra)` and raises `ValueError` for a text that does not carry the
    declaration; the returned `error` is that message (None on success).
    """
    if tree_text is None or tree_text == old_text:
        try:
            edited, extra = derive(old_text)
        except ValueError as exc:
            return None, None, str(exc)
        return edited, extra, None
    try:
        derived_old, extra_old = derive(old_text)
    except ValueError:
        derived_old, extra_old = None, None
    if derived_old == tree_text:
        return tree_text, extra_old, None
    try:
        edited, extra = derive(tree_text)
    except ValueError as exc:
        if derived_old is not None:
            # The tree already carries this cut: a drop-only run's `--tree-drop` applies every drop spec on
            # the class in one pass, so the second spec's declaration is gone from the tree, and an `--edit`
            # that cut it itself leaves the same text. The tree is the final text; the cut the shipped text
            # derives is the declaration's own span.
            return tree_text, extra_old, None
        return None, None, str(exc)
    return edited, extra, None


def rebuild_package(path, bodies, conflicts, shifts=None, refresh_pairs=False, text_dir=None, defaults=None,
                    drops=None, adds=None, flags_given=None, body_given=None, name_flags=None, at=None,
                    repare=None, link=None, name_floor=None, relax_gone=False, sub_defaults=None,
                    keep_sizes=False, state_code=None, repl=None, pending=None, class_scripts=None,
                    rename_rows=None):
    """Write every modelled `Function` payload from `bodies` and re-lay the file.

    A `class_scripts` map (`emit_class_scripts`) sets `_COMPILED_SCRIPTS` for this package, so an edited
    `replication { }` condition compiles into the class's own `Script` and the offsets computed from it.
    Returns `(bytes or None, stats)`. A walked body that is missing from the emitter's output, a key with two
    bodies, or a shipped size dword that does not follow the widening rule makes the package **refusable** -- a
    partial package is a package that would read back with one class's payload describing another's body.
    """
    pkg = Package(path)
    _COMPILED_SCRIPTS.clear()
    if class_scripts:
        pk = os.path.splitext(os.path.basename(path))[0].lower()
        for (kp, kc), val in class_scripts.items():
            if kp == pk:
                _COMPILED_SCRIPTS[(kp, kc)] = val
    pkg.read_names()
    pkg.read_imports()
    pkg.read_exports()
    pname = os.path.basename(path)
    name_count0 = len(pkg.names or [])
    export_count0 = len(pkg.exports)
    st = Stats()
    st["package"] = pname
    st["name_count0"] = name_count0
    if relax_gone:
        st["relax_gone"] = 1
    kinds = {i + 1: pkg.class_name_of(e) for i, e in enumerate(pkg.exports)}
    names = {i + 1: pkg.name(e["name"]) for i, e in enumerate(pkg.exports)}
    blobs = {e["index"]: pkg.data[e["offset"]:e["offset"] + e["size"]] for e in pkg.exports}
    table = sd.Table()
    problems = []
    written, shipped = {}, {}
    shifted = {}
    texts = None
    new_texts = None
    text_written = {}
    edited_texts = {}
    # The shipped-index map a signature record cut needs: `cur_to_shipped[i]` is the 0-based shipped export
    # index of `pkg.exports[i]` as the table stands now, so the cut can report its gone set in the shipped
    # numbering `verify_identity`/`verify_ref_identity` compare against. Several cuts may run in one package
    # (`book["cuts"]` counts them, each against the table as it stands), and a cut composes with a `--drop`/
    # `--add` pass through the same shipped-number map.
    book = {"allow_cut": True, "text_written": text_written,
            "cur_to_shipped": list(range(len(pkg.exports)))}
    # A pending defaults tag names a property the shipped table lacks at the index the defaults compiler
    # predicted (`pending.csv`). Append those names first, in their recorded order, so no other edit that
    # appends a name can push the add path past the predicted slot; the add path then finds the name there.
    problems.extend(append_pending_names(pkg, pending, st, pname))
    _ren_rows = list(rename_rows or ())
    _rename_owner = [(r[0], r[1]) for r in _ren_rows if len(r) > 2 and r[2] == "owner"]
    _rename_import = [r for r in _ren_rows if not (len(r) > 2 and r[2] == "owner")]
    _rename_pairs = [(r[0], r[1]) for r in _ren_rows]
    if _rename_import:
        rproblems = apply_import_renames(pkg, _rename_import, st)
        if rproblems:
            st["problems"] = ["%s: %s" % (pname, x) for x in rproblems][:6]
            return None, st
    drops = drops or []
    if shifts or refresh_pairs or text_dir or drops or adds or rename_rows:
        texts = class_texts(pkg)
    shifts = shifts or {}

    for cls_name, extra in shifts.items():
        hit = next((e for e in pkg.exports if kinds.get(e["index"] + 1) == "Class"
                    and pkg.name(e["name"]).lower() == cls_name.lower()), None)
        if hit is None:
            problems.append("no class named %r to shift" % cls_name)
            continue
        kid = child_text_export(pkg, hit)
        if kid is None:
            problems.append("%s carries no ScriptText to shift" % cls_name)
            continue
        raw = blobs[kid["index"]]
        old = ue2pkg.text_buffer(raw, "%s.%s" % (pname, cls_name))
        new = extra + old
        try:
            blobs[kid["index"]] = text_payload(raw, new)
        except ValueError as exc:
            problems.append("%s: %s" % (cls_name, exc))
            continue
        shifted[pkg.name(hit["name"])] = (old, new)
        st["text_payloads"] += 1

    if text_dir:
        new_texts = tree_texts(text_dir, pname)
        if new_texts is None:
            problems.append("no source tree for %s at %s" % (pname, os.path.join(text_dir, pname[:-2])))
        else:
            # Every class the package declares must have a file and every file a class: a tree that adds or drops
            # a class changes the export table, which is a different job than writing a payload.
            declared = {pkg.name(e["name"]).lower(): e for e in pkg.exports
                        if kinds.get(e["index"] + 1) == "Class"}
            for cls_name in sorted(set(declared) - set(new_texts)):
                problems.append("%s: the tree has no %s.uc" % (pname, pkg.name(declared[cls_name]["name"])))
            for cls_name in sorted(set(new_texts) - set(declared)):
                problems.append("%s: the tree's %s.uc names no class in the package" % (pname, cls_name))
            for cls_name in sorted(set(declared) & set(new_texts)):
                hit = declared[cls_name]
                kid = child_text_export(pkg, hit)
                if kid is None:
                    problems.append("%s: %s carries no ScriptText" % (pname, pkg.name(hit["name"])))
                    continue
                raw = blobs[kid["index"]]
                try:
                    old = ue2pkg.text_buffer(raw, "%s.%s" % (pname, cls_name))
                except ValueError as exc:
                    problems.append("%s: %s" % (pname, exc))
                    continue
                new = new_texts[cls_name]
                if keep_sizes and new != old:
                    fitted_text, pad_bytes, why = fit_text_size(new, old)
                    if why:
                        problems.append("%s.%s: %s" % (pname, cls_name, why))
                        continue
                    if pad_bytes:
                        st["texts_padded"] += 1
                        st["texts_padded_bytes"] += pad_bytes
                    new = fitted_text
                if new != old:
                    allowed = {spec[2] for spec in drops if spec[0].lower() == cls_name.lower()}
                    allowed |= {spec[2] for spec in (adds or []) if spec[0].lower() == cls_name.lower()}
                    script_ok = (getattr(pkg, "package_name", "").lower(), cls_name.lower()) in _COMPILED_SCRIPTS
                    why_edit = uncompiled_edit_problem(old, new, allowed, state_ok=bool(state_code),
                                                       script_ok=script_ok)
                    if why_edit:
                        problems.append("%s.%s: %s" % (pname, pkg.name(hit["name"]), why_edit))
                        continue
                try:
                    blobs[kid["index"]] = text_payload(raw, new)
                except (ValueError, UnicodeEncodeError) as exc:
                    problems.append("%s.%s: %s" % (pname, cls_name, exc))
                    continue
                if new != old:
                    st["texts_changed"] += 1
                    vprobs = apply_var_edits(pkg, kinds, hit, old, new, blobs, st, keep_sizes, book=book, names=names)
                    if vprobs:
                        problems.extend("%s: %s" % (pname, x) for x in vprobs)
                        continue
                    ckprobs = apply_const_edits(pkg, kinds, hit, old, new, blobs, st, keep_sizes)
                    if ckprobs:
                        problems.extend("%s: %s" % (pname, x) for x in ckprobs)
                        continue
                    allowed_enums = {enum_spec(spec[2]).lower() for spec in (adds or [])
                                     if spec[0].lower() == cls_name.lower() and enum_spec(spec[2])}
                    var_adds = {var_spec(spec[2]).lower() for spec in (adds or [])
                                if spec[0].lower() == cls_name.lower() and var_spec(spec[2])}
                    if var_adds:
                        # A `var` added with its `enum` inline declares an `Enum` export of its own: the add
                        # writes it, so the enum edit rule admits the name.
                        for _d in uv.parse_class_vars(new, masked=uv.active_arms(new))[0]:
                            if _d["name"].lower() in var_adds and _d.get("inline") \
                                    and _d["inline"]["kind"] == "enum":
                                allowed_enums.add(_d["inline"]["name"].lower())
                    # A struct member added or removed with an inline `enum`: `apply_struct_edits` writes or
                    # cuts that `Enum` export with the member (`_struct_inline_enums`).
                    try:
                        def _sie(txt):
                            o = set()
                            for _sd in ust.parse_struct_decls(txt):
                                for _mm in _sd["members"]:
                                    _il = _mm.get("inline") or {}
                                    if _il.get("kind") == "enum":
                                        o.add(_il["name"].lower())
                            return o
                        allowed_enums |= _sie(old) ^ _sie(new)
                    except (ValueError, IndexError, AttributeError):
                        pass
                    eprobs = apply_enum_edits(pkg, kinds, hit, old, new, blobs, st, keep_sizes, name_flags,
                                              allowed=allowed_enums)
                    if eprobs:
                        problems.extend("%s: %s" % (pname, x) for x in eprobs)
                        continue
                    allowed_structs = {_d["inline"]["name"].lower()
                                       for _d in uv.parse_class_vars(new, masked=uv.active_arms(new))[0]
                                       if _d.get("inline") and _d["inline"]["kind"] == "struct"
                                       and _d["name"].lower() in var_adds}
                    allowed_structs |= {struct_spec(spec[2]).lower() for spec in (adds or [])
                                        if spec[0].lower() == cls_name.lower() and struct_spec(spec[2])}
                    sprobs = apply_struct_edits(pkg, kinds, hit, old, new, blobs, st, keep_sizes,
                                                allowed=allowed_structs, book=book, names=names)
                    if sprobs:
                        problems.extend("%s: %s" % (pname, x) for x in sprobs)
                        continue
                    rprobs = apply_replication_edits(pkg, kinds, hit, old, new, blobs, st, keep_sizes)
                    if rprobs:
                        problems.extend("%s: %s" % (pname, x) for x in rprobs)
                        continue
                    cprobs = apply_class_script_edits(pkg, kinds, hit, old, new, blobs, st, keep_sizes)
                    if cprobs:
                        problems.extend("%s: %s" % (pname, x) for x in cprobs)
                        continue
                    st["_front_delta"] = 0
                    bprobs = apply_class_base_edits(pkg, kinds, hit, old, new, blobs, st, keep_sizes)
                    if bprobs:
                        problems.extend("%s: %s" % (pname, x) for x in bprobs)
                        continue
                    flprobs = apply_class_flag_edits(pkg, kinds, hit, old, new, blobs, st)
                    if flprobs:
                        problems.extend("%s: %s" % (pname, x) for x in flprobs)
                        continue
                    grprobs = apply_class_group_edits(pkg, kinds, hit, old, new, blobs, st)
                    if grprobs:
                        problems.extend("%s: %s" % (pname, x) for x in grprobs)
                        continue
                    gprobs = apply_signature_edits(pkg, kinds, hit, old, new, blobs, st, keep_sizes,
                                                   book=book, names=names)
                    if gprobs:
                        problems.extend("%s: %s" % (pname, x) for x in gprobs)
                        continue
                    nprobs = apply_class_name_edits(pkg, kinds, hit, old, new, blobs, st, names=names,
                                                    allow_text_rewrite=bool(_rename_owner))
                    if nprobs:
                        problems.extend("%s: %s" % (pname, x) for x in nprobs)
                        continue
                    st.setdefault("class_front_delta", {})[hit["index"]] = st.get("_front_delta", 0)
                    edited_texts[cls_name.lower()] = new
                    after_e = {}
                    for k, v in (texts or {}).items():
                        after_e[k.lower()] = v[0] if isinstance(v, tuple) else v
                    after_e.update(edited_texts)
                    pop_names_removed(pkg, after_e, removed_name_tokens(old, new), st)
                if len(blobs[kid["index"]]) != len(raw):
                    st["texts_resized"] += 1
                text_written[kid["index"]] = new
                st["texts"] += 1
                if cls_name in {k.lower() for k in shifted}:
                    problems.append("%s: %s is both shifted and written from the tree" % (pname, cls_name))

    if _rename_pairs:
        tprobs, new_texts = apply_import_text_rewrites(pkg, kinds, _rename_pairs, blobs, st, text_written,
                                                       new_texts, texts, pname)
        if tprobs:
            problems.extend("%s: %s" % (pname, x) for x in tprobs)
            st["problems"] = problems[:6]
            return None, st

    # A text edit that adds or removes a *declaration* changes the export table, not only a payload. The drop is
    # the removal half: the class's text loses the declaration (derived here, or taken from the tree when one is
    # given), the class's text payload is written from it, and the `Function` export and payload go away. A record
    # that is not the table's **last** renumbers the records after it -- every index is a position -- which is
    # `renumber_after_removal`'s job.
    dropped = {}
    if drops and texts is None:
        texts = {}
    for spec in drops:
        cls_name, state, fname = spec
        # A previous drop in this package renumbered the table, so the class/kind maps the next spec reads are
        # rebuilt from the table as it stands (a second drop, or a signature cut before it, is one package).
        kinds.clear()
        kinds.update({e["index"] + 1: pkg.class_name_of(e) for e in pkg.exports})
        if names is not None:
            names.clear()
            names.update({e["index"] + 1: pkg.name(e["name"]) for e in pkg.exports})
        hit = next((e for e in pkg.exports if kinds.get(e["index"] + 1) == "Class"
                    and pkg.name(e["name"]).lower() == cls_name.lower()), None)
        if hit is None:
            problems.append("no class named %r to drop from" % cls_name)
            continue
        vname = var_spec(fname)
        if vname is not None:
            # A class-level `var` is a property record in the class's member chain: removing the declaration
            # removes that record (and an `array<X>`'s `Inner` record with it), cuts the text, relinks the chain
            # and renumbers -- the same three edits a function drop makes.
            if state is not None:
                problems.append("%s: a `var` is declared at class level, not in state %r" % (cls_name, state))
                continue
            cands_p = var_declaration_export(pkg, kinds, hit, vname)
            if not cands_p:
                problems.append("%s declares no class-level `var %s`" % (cls_name, vname))
                continue
            if len(cands_p) > 1:
                problems.append("%s declares `var %s` %d times" % (cls_name, vname, len(cands_p)))
                continue
            exp = cands_p[0]
            decl_owner = hit
            cascade = {exp["index"] + 1}
            frontier = [exp["index"] + 1]
            while frontier:
                head = frontier.pop()
                for x in pkg.exports:
                    if x["index"] + 1 in cascade or x["outer"] != head:
                        continue
                    cascade.add(x["index"] + 1)
                    frontier.append(x["index"] + 1)
            refs = []
            for x in pkg.exports:
                if x["index"] + 1 in cascade:
                    continue
                if x["class"] in cascade:
                    refs.append("export %d's class" % (x["index"] + 1))
                if x["outer"] in cascade:
                    refs.append("export %d's outer" % (x["index"] + 1))
                if x["super"] in cascade:
                    refs.append("export %d's super" % (x["index"] + 1))
            if refs:
                problems.append("%s.var %s is referenced by %s" % (cls_name, vname, ", ".join(refs[:3])))
                continue
            # A default the class's block sets names the property by its name index, which no record removal
            # moves: a compiler would have written no tag for a declaration that is gone, and dropping the tag is
            # a defaults stream edit this writer does not compile.
            try:
                de_d, d_supers, d_declared, _dpm, _dcl, _dst = class_defaults_ctx()
                got_d = de_d.block_of(pkg, pkg.name(hit["name"]), d_supers, d_declared)
            except (ValueError, IndexError, KeyError, OSError, TypeError):
                got_d = None
            block_sets = bool(got_d and got_d[0] and got_d[0][0]
                              and any((p.get("name") or "").lower() == vname.lower() for p in got_d[0][0]))
            if block_sets and not (defaults and pkg.name(hit["name"]).lower() in defaults):
                problems.append(
                    "%s: the class's defaults block sets `%s`; a compiler writes no tag for a declaration that "
                    "is gone, so the drop needs a defaults stream compiled with the line cut (`--default-edit "
                    "%s/%s.%s=@DROP` through stage 4b, `--defaults-dir`) (docs/COMPILE.md)"
                    % (cls_name, vname, pname[:-2], cls_name, vname))
                continue
            if block_sets:
                st.setdefault("dropped_default_names", []).append((cls_name.lower(), vname.lower()))
            middle = any(g != len(pkg.exports) for g in cascade)
            key = next((k for k in texts if k.lower() == cls_name.lower()), None)
            old_text = texts[key][0] if key else ""

            def _drop_var_text(t, _vname=vname):
                _rep = []
                _ed, _cut = drop_var_declaration(t, _vname, repairs=_rep)
                return _ed, (_cut, _rep)

            edited, _extra, _derr = tree_derived(old_text, (new_texts or {}).get(cls_name.lower()),
                                                _drop_var_text)
            if _derr:
                problems.append("%s.%s: %s" % (pname, cls_name, _derr))
                continue
            cut, drepairs = _extra
            if drepairs:
                st["repl_repairs"] = dict(st.get("repl_repairs") or {}, **{cls_name.lower(): drepairs})
            if new_texts is None:
                new_texts = {}
            new_texts[cls_name.lower()] = edited
            # An inline `enum` a dropped `var` declares is an `Enum` export in the class's member chain, and the
            # record's `ByteProperty` type reference names it: a compiler that no longer reads the declaration
            # writes no `Enum`, so the export goes with the record. `var enum X { .. } A, B;` leaves a second
            # declaration that still names the export -- any other reference keeps the enum, refused by name.
            decl_now = next((x for x in uv.parse_class_vars(old_text, masked=uv.active_arms(old_text))[0]
                             if x["name"].lower() == vname.lower()), None)
            if decl_now and decl_now.get("inline") and decl_now["inline"]["kind"] == "enum":
                _tw = property_tail(blobs[exp["index"]], prop_front(blobs[exp["index"]])[1])
                eref = ([v for _o, v in _tw[2]] or [0])[-1] if _tw else 0
                if eref <= 0 or kinds.get(eref) != "Enum" or pkg.name(pkg.exports[eref - 1]["name"]).lower() \
                        != decl_now["inline"]["name"].lower():
                    problems.append("%s.var %s: the inline `enum %s` is not the `Enum` export its record "
                                    "references (%s); refused"
                                    % (cls_name, vname, decl_now["inline"]["name"],
                                       "export %d is a %s" % (eref, kinds.get(eref)) if eref > 0
                                       else "reference 0"))
                    continue
                others = []
                for x in pkg.exports:
                    if x["index"] + 1 in cascade or x["index"] + 1 == eref:
                        continue
                    if kinds.get(x["index"] + 1) in (PROPERTY_KINDS | {"PointerProperty"}):
                        px = blobs.get(x["index"])
                        if not px:
                            continue
                        tx = property_tail(px, prop_front(px)[1])
                        if tx and any(v == eref for _o, v in tx[2]):
                            others.append("%s %s" % (kinds.get(x["index"] + 1), pkg.name(x["name"])))
                    if x["class"] == eref:
                        others.append("export %d's class" % (x["index"] + 1))
                if others:
                    problems.append("%s.var %s: its inline `enum %s` (export %d) is still named by %s; a record "
                                    "that names the enum keeps it"
                                    % (cls_name, vname, decl_now["inline"]["name"], eref, ", ".join(others[:3])))
                    continue
                cascade.add(eref)
                st["dropped_enum"] = eref
            if decl_now and decl_now.get("inline") and decl_now["inline"]["kind"] == "struct":
                sname = decl_now["inline"]["name"]
                sexps = struct_declaration_export(pkg, kinds, hit, sname)
                if len(sexps) != 1:
                    problems.append("%s.var %s: its inline `struct %s` reads %d Struct export(s)"
                                    % (cls_name, vname, sname, len(sexps)))
                    continue
                sref = sexps[0]["index"] + 1
                _tw = property_tail(blobs[exp["index"]], prop_front(blobs[exp["index"]])[1])
                srefs = [v for _o, v in _tw[2]] if _tw else []
                if sref not in srefs:
                    problems.append("%s.var %s: the inline `struct %s` is not the Struct export its record "
                                    "references (export %d)" % (cls_name, vname, sname, sref))
                    continue
                newset = {sref}
                fr = [sref]
                while fr:
                    h = fr.pop()
                    for x in pkg.exports:
                        if x["index"] + 1 in newset or x["index"] + 1 in cascade:
                            continue
                        if x["outer"] == h:
                            newset.add(x["index"] + 1)
                            fr.append(x["index"] + 1)
                others = []
                for x in pkg.exports:
                    if x["index"] + 1 in cascade or x["index"] + 1 in newset:
                        continue
                    if x["class"] in newset or x["outer"] in newset or x["super"] in newset:
                        others.append("export %d's class/outer/super" % (x["index"] + 1))
                    if kinds.get(x["index"] + 1) in (PROPERTY_KINDS | {"PointerProperty"}):
                        px = blobs.get(x["index"])
                        if not px:
                            continue
                        tx = property_tail(px, prop_front(px)[1])
                        if tx and any(v in newset for _o, v in tx[2]):
                            others.append("%s %s" % (kinds.get(x["index"] + 1), pkg.name(x["name"])))
                if others:
                    problems.append("%s.var %s: its inline `struct %s` (export %d) is still named by %s; a "
                                    "record that names the struct keeps it"
                                    % (cls_name, vname, sname, sref, ", ".join(others[:3])))
                    continue
                cascade |= newset
                st["dropped_struct"] = sref
            kid = child_text_export(pkg, hit)
            if kid is None:
                problems.append("%s: %s carries no ScriptText to edit" % (pname, cls_name))
                continue
            raw = pkg.data[kid["offset"]:kid["offset"] + kid["size"]]
            counted = kid["index"] in text_written
            blobs[kid["index"]] = text_payload(raw, edited)
            text_written[kid["index"]] = edited
            if not counted:
                st["texts"] += 1
                st["texts_changed"] += 1
                if len(blobs[kid["index"]]) != len(raw):
                    st["texts_resized"] += 1
            try:
                dvals, _dend = prop_front(blobs[exp["index"]])
                dropped_next = dvals[2] if len(dvals) > 2 else 0
            except (ValueError, IndexError, struct.error):
                dropped_next = 0
            gone = exp["index"] + 1
            st["dropped_at"] = gone
            note_drop_cascade(st, book, cascade)
            st["cascade_children"] = len(cascade) - 1
            st["cascade_names"] = sorted(pkg.name(e["name"]) for e in pkg.exports
                                         if e["index"] + 1 in cascade and e["index"] + 1 != gone)
            st["super_remaps"] = {}
            st["override_keys"] = []
            owner_names = owner_map(pkg.exports, lambda e: pkg.name(e["name"]))
            removed_next = chain_successors(pkg, kinds, blobs, cascade)
            # The member each relinked predecessor used to point at, by its kind and name: an inline enum's `var`
            # removes two records in one chain, and the round trip's add needs to know which predecessor link
            # belongs to the `Enum` and which to the property.
            cascade_tag = {e["index"] + 1: (kinds.get(e["index"] + 1) or "") + ":" + pkg.name(e["name"])
                           for e in pkg.exports if e["index"] + 1 in cascade}
            _note_cut_names(pkg, cascade, st)
            pkg.exports = [e for e in pkg.exports if e["index"] + 1 not in cascade]
            for g in cascade:
                blobs.pop(g - 1, None)
            # The member chain that named the record: the `Class` front's slot 3 is its `Children` head and every
            # member's `Next` (a property's, `Enum`'s or `Const`'s front value 2; a named front's slot 2) is the
            # link -- one of them is the removed record's predecessor and takes its successor.
            members = [decl_owner] + [x for x in pkg.exports
                                      if x is not decl_owner and x["outer"] == decl_owner["index"] + 1
                                      and kinds.get(x["index"] + 1) != "TextBuffer"]
            # A member whose `Next` link names a record the cascade removed takes the next *surviving*
            # member: a `var` drop removes the class chain's own node and, for an inline `enum`, the `Enum`
            # export beside it -- two links in one chain, not necessarily adjacent.
            def survivor(v):
                seen2 = set()
                while v in cascade and v not in seen2:
                    seen2.add(v)
                    v = removed_next.get(v) or 0
                return v if v not in cascade else 0

            for target in members:
                pay = blobs.get(target["index"])
                if not pay:
                    continue
                tk = kinds.get(target["index"] + 1)
                if target is decl_owner:
                    try:
                        tvals, _tend = front_at(pay, target["name"], front_len(pkg, target))
                    except (ValueError, IndexError, sd.Refused, struct.error):
                        continue
                    if len(tvals) <= 3 or tvals[3] not in cascade:
                        continue
                    blobs[target["index"]] = set_front(pay, target["name"], {3: survivor(tvals[3])},
                                                       front_len(pkg, target))
                    slot = 3
                    removed_num = tvals[3]
                else:
                    nxt = member_next(pkg, blobs, target, tk)
                    if nxt not in cascade:
                        continue
                    new_next = survivor(nxt)
                    if tk in PROPERTY_KINDS or tk in ("PointerProperty", "Enum", "Const"):
                        blobs[target["index"]] = set_prop_next(pay, new_next)
                    else:
                        blobs[target["index"]] = set_front(pay, target["name"], {2: new_next},
                                                           front_len(pkg, target))
                    slot = 2
                    removed_num = nxt
                st.setdefault("fronts_touched", set()).add(target["index"])
                st.setdefault("fronts_touched_pre", set()).add(target["index"])
                st["relinked"] += 1
                st.setdefault("link_keys", []).append((owner_names.get(target["outer"], ""),
                                                       pkg.name(target["name"]), tk, slot,
                                                       cascade_tag.get(removed_num, "")))
            if middle:
                blobs, ren_problems = renumber_after_removal(pkg, blobs, cascade, st)
                if st.get("fronts_touched_pre"):
                    moved_touched = {(k + 1) - sum(1 for g in cascade if g < k + 1) - 1
                                     for k in st["fronts_touched_pre"]}
                    st["fronts_touched"] = set(st.get("fronts_touched") or ()) | moved_touched
                    st["fronts_touched_pre"] = set()
                text_written = {(k - sum(1 for g in cascade if g <= k + 1)): v for k, v in text_written.items()}
                if ren_problems:
                    problems.extend(ren_problems)
                    continue
            dropped[exp["index"]] = (cls_name, "var:" + vname, cut, len(old_text), len(edited))
            st["dropped"] += 1
            st["relax_gone"] = 1 if relax_gone else 0
            after_v = {}
            for k, v in (texts or {}).items():
                after_v[k.lower()] = v[0] if isinstance(v, tuple) else v
            if new_texts:
                after_v.update({k.lower(): v for k, v in new_texts.items()})
            pop_name_tail(pkg, after_v, exp["name"], name_floor, st)
            continue
        dname = delegate_spec(fname)
        if dname is not None:
            # A `delegate` declaration's export is the synthesised `__<Name>__Delegate` `DelegateProperty`
            # record: removing the declaration removes the record, cuts the text and relinks the class chain
            # like a `var` drop. A `var delegate<X>` record whose type reference names the holder keeps it.
            if state is not None:
                problems.append("%s.delegate %s: a `delegate` is declared at class level, not in state %r"
                                % (cls_name, dname, state))
                continue
            hitd = delegate_declaration_export(pkg, kinds, hit, dname)
            hitf = delegate_function_export(pkg, kinds, hit, dname)
            if not (hitd or hitf):
                problems.append("%s carries no record for `delegate %s`" % (cls_name, dname))
                continue
            if len(hitd) > 1 or len(hitf) > 1:
                problems.append("%s carries %d `__%s__Delegate` record(s) and %d `Function` record(s)"
                                % (cls_name, len(hitd), dname, len(hitf)))
                continue
            exp = (hitf or hitd)[0]
            decl_owner = hit
            cascade = {e["index"] + 1 for e in (hitd + hitf)}
            frontier = [exp["index"] + 1] + [e["index"] + 1 for e in (hitd + hitf) if e is not exp]
            while frontier:
                head = frontier.pop()
                for x in pkg.exports:
                    if x["index"] + 1 in cascade or x["outer"] != head:
                        continue
                    cascade.add(x["index"] + 1)
                    frontier.append(x["index"] + 1)
            refs = []
            for x in pkg.exports:
                if x["index"] + 1 in cascade:
                    continue
                if x["class"] in cascade:
                    refs.append("export %d's class" % (x["index"] + 1))
                if x["outer"] in cascade:
                    refs.append("export %d's outer" % (x["index"] + 1))
                if x["super"] in cascade:
                    refs.append("export %d's super" % (x["index"] + 1))
            if refs:
                problems.append("%s.delegate %s is referenced by %s" % (cls_name, dname, ", ".join(refs[:3])))
                continue
            holders = []
            for x in pkg.exports:
                if x["index"] + 1 in cascade:
                    continue
                if kinds.get(x["index"] + 1) in (PROPERTY_KINDS | {"PointerProperty"}):
                    px = blobs.get(x["index"])
                    if not px:
                        continue
                    tx = property_tail(px, prop_front(px)[1])
                    if tx and any(v == exp["index"] + 1 for _o, v in tx[2]):
                        holders.append("%s %s" % (kinds.get(x["index"] + 1), pkg.name(x["name"])))
            if holders:
                problems.append("%s.delegate %s: its `__%s__Delegate` record is the type reference of %s"
                                % (cls_name, dname, dname, ", ".join(holders[:3])))
                continue
            middle = any(g != len(pkg.exports) for g in cascade)
            key = next((k for k in texts if k.lower() == cls_name.lower()), None)
            old_text = texts[key][0] if key else ""
            edited, cut, _derr = tree_derived(old_text, (new_texts or {}).get(cls_name.lower()),
                                              lambda t: drop_delegate_declaration(t, dname))
            if _derr:
                problems.append("%s.%s: %s" % (pname, cls_name, _derr))
                continue
            if new_texts is None:
                new_texts = {}
            new_texts[cls_name.lower()] = edited
            kid = child_text_export(pkg, hit)
            if kid is None:
                problems.append("%s: %s carries no ScriptText to edit" % (pname, cls_name))
                continue
            raw = pkg.data[kid["offset"]:kid["offset"] + kid["size"]]
            counted = kid["index"] in text_written
            blobs[kid["index"]] = text_payload(raw, edited)
            text_written[kid["index"]] = edited
            if not counted:
                st["texts"] += 1
                st["texts_changed"] += 1
                if len(blobs[kid["index"]]) != len(raw):
                    st["texts_resized"] += 1
            gone = exp["index"] + 1
            st["dropped_at"] = gone
            note_drop_cascade(st, book, cascade)
            st["cascade_children"] = len(cascade) - 1
            st["cascade_names"] = sorted(pkg.name(e["name"]) for e in pkg.exports
                                         if e["index"] + 1 in cascade and e["index"] + 1 != gone)
            st["super_remaps"] = {}
            st["override_keys"] = []
            owner_names = owner_map(pkg.exports, lambda e: pkg.name(e["name"]))
            removed_next = chain_successors(pkg, kinds, blobs, cascade)
            _note_cut_names(pkg, cascade, st)
            pkg.exports = [e for e in pkg.exports if e["index"] + 1 not in cascade]
            for g in cascade:
                blobs.pop(g - 1, None)
            members = [decl_owner] + [x for x in pkg.exports
                                      if x is not decl_owner and x["outer"] == decl_owner["index"] + 1
                                      and kinds.get(x["index"] + 1) != "TextBuffer"]
            def survivor(v):
                seen2 = set()
                while v in cascade and v not in seen2:
                    seen2.add(v)
                    v = removed_next.get(v) or 0
                return v if v not in cascade else 0

            for target in members:
                pay = blobs.get(target["index"])
                if not pay:
                    continue
                tk = kinds.get(target["index"] + 1)
                if target is decl_owner:
                    try:
                        tvals, _tend = front_at(pay, target["name"], front_len(pkg, target))
                    except (ValueError, IndexError, sd.Refused, struct.error):
                        continue
                    if len(tvals) <= 3 or tvals[3] not in cascade:
                        continue
                    blobs[target["index"]] = set_front(pay, target["name"], {3: survivor(tvals[3])},
                                                       front_len(pkg, target))
                    slot = 3
                else:
                    nxt = member_next(pkg, blobs, target, tk)
                    if nxt not in cascade:
                        continue
                    new_next = survivor(nxt)
                    if tk in PROPERTY_KINDS or tk in ("PointerProperty", "Enum", "Const"):
                        blobs[target["index"]] = set_prop_next(pay, new_next)
                    else:
                        blobs[target["index"]] = set_front(pay, target["name"], {2: new_next},
                                                           front_len(pkg, target))
                    slot = 2
                st.setdefault("fronts_touched", set()).add(target["index"])
                st.setdefault("fronts_touched_pre", set()).add(target["index"])
                st["relinked"] += 1
                st.setdefault("link_keys", []).append((owner_names.get(target["outer"], ""),
                                                       pkg.name(target["name"]), tk, slot))
            if middle:
                blobs, ren_problems = renumber_after_removal(pkg, blobs, cascade, st)
                if st.get("fronts_touched_pre"):
                    moved_touched = {(k + 1) - sum(1 for g in cascade if g < k + 1) - 1
                                     for k in st["fronts_touched_pre"]}
                    st["fronts_touched"] = set(st.get("fronts_touched") or ()) | moved_touched
                    st["fronts_touched_pre"] = set()
                text_written = {(k - sum(1 for g in cascade if g <= k + 1)): v for k, v in text_written.items()}
                if ren_problems:
                    problems.extend(ren_problems)
                    continue
            dropped[exp["index"]] = (cls_name, "delegate:" + dname, cut, len(old_text), len(edited))
            st["dropped"] += 1
            st["relax_gone"] = 1 if relax_gone else 0
            after_d = {}
            for k, v in (texts or {}).items():
                after_d[k.lower()] = v[0] if isinstance(v, tuple) else v
            if new_texts:
                after_d.update({k.lower(): v for k, v in new_texts.items()})
            pop_name_tail(pkg, after_d, exp["name"], name_floor, st)
            continue
        ename = enum_spec(fname)
        if ename is not None:
            # A class text's standalone `enum NAME { ... };` declaration is an `Enum` export of the class's
            # member chain: removing the declaration removes that export, cuts the block and relinks the chain
            # like a `var` drop. A record that still names the export keeps it, refused by name (the
            # inline-enum rule); an inline `enum` on a `var` line is that record's (`var:NAME`).
            if state is not None:
                problems.append("%s.enum %s: an `enum` is declared at class level, not in state %r"
                                % (cls_name, ename, state))
                continue
            hite = enum_declaration_export(pkg, kinds, hit, ename)
            if not hite:
                problems.append("%s carries no `Enum` export for `enum %s`" % (cls_name, ename))
                continue
            if len(hite) > 1:
                problems.append("%s carries %d `Enum` exports named %s" % (cls_name, len(hite), ename))
                continue
            exp = hite[0]
            decl_owner = hit
            cascade = {exp["index"] + 1}
            frontier = [exp["index"] + 1]
            while frontier:
                head = frontier.pop()
                for x in pkg.exports:
                    if x["index"] + 1 in cascade or x["outer"] != head:
                        continue
                    cascade.add(x["index"] + 1)
                    frontier.append(x["index"] + 1)
            refs = []
            for x in pkg.exports:
                if x["index"] + 1 in cascade:
                    continue
                if x["class"] in cascade:
                    refs.append("export %d's class" % (x["index"] + 1))
                if x["outer"] in cascade:
                    refs.append("export %d's outer" % (x["index"] + 1))
                if x["super"] in cascade:
                    refs.append("export %d's super" % (x["index"] + 1))
                if kinds.get(x["index"] + 1) in (PROPERTY_KINDS | {"PointerProperty"}):
                    px = blobs.get(x["index"])
                    if not px:
                        continue
                    tx = property_tail(px, prop_front(px)[1])
                    if tx and any(v == exp["index"] + 1 for _o, v in tx[2]):
                        refs.append("%s %s names it as its type" % (kinds.get(x["index"] + 1),
                                                                    pkg.name(x["name"])))
            if refs:
                problems.append("%s.enum %s is named by %s; a record that names the enum keeps it"
                                % (cls_name, ename, ", ".join(refs[:3])))
                continue
            middle = any(g != len(pkg.exports) for g in cascade)
            key = next((k for k in texts if k.lower() == cls_name.lower()), None)
            old_text = texts[key][0] if key else ""
            edited, cut, _derr = tree_derived(old_text, (new_texts or {}).get(cls_name.lower()),
                                              lambda t: drop_enum_declaration(t, ename))
            if _derr:
                problems.append("%s.%s: %s" % (pname, cls_name, _derr))
                continue
            if new_texts is None:
                new_texts = {}
            new_texts[cls_name.lower()] = edited
            kid = child_text_export(pkg, hit)
            if kid is None:
                problems.append("%s: %s carries no ScriptText to edit" % (pname, cls_name))
                continue
            raw = pkg.data[kid["offset"]:kid["offset"] + kid["size"]]
            counted = kid["index"] in text_written
            blobs[kid["index"]] = text_payload(raw, edited)
            text_written[kid["index"]] = edited
            if not counted:
                st["texts"] += 1
                st["texts_changed"] += 1
                if len(blobs[kid["index"]]) != len(raw):
                    st["texts_resized"] += 1
            gone = exp["index"] + 1
            st["dropped_at"] = gone
            note_drop_cascade(st, book, cascade)
            st["cascade_children"] = len(cascade) - 1
            st["cascade_names"] = sorted(pkg.name(e["name"]) for e in pkg.exports
                                         if e["index"] + 1 in cascade and e["index"] + 1 != gone)
            st["super_remaps"] = {}
            st["override_keys"] = []
            owner_names = owner_map(pkg.exports, lambda e: pkg.name(e["name"]))
            removed_next = chain_successors(pkg, kinds, blobs, cascade)
            _note_cut_names(pkg, cascade, st)
            pkg.exports = [e for e in pkg.exports if e["index"] + 1 not in cascade]
            for g in cascade:
                blobs.pop(g - 1, None)
            members = [decl_owner] + [x for x in pkg.exports
                                      if x is not decl_owner and x["outer"] == decl_owner["index"] + 1
                                      and kinds.get(x["index"] + 1) != "TextBuffer"]
            def survivor(v):
                seen2 = set()
                while v in cascade and v not in seen2:
                    seen2.add(v)
                    v = removed_next.get(v) or 0
                return v if v not in cascade else 0

            for target in members:
                pay = blobs.get(target["index"])
                if not pay:
                    continue
                tk = kinds.get(target["index"] + 1)
                if target is decl_owner:
                    try:
                        tvals, _tend = front_at(pay, target["name"], front_len(pkg, target))
                    except (ValueError, IndexError, sd.Refused, struct.error):
                        continue
                    if len(tvals) <= 3 or tvals[3] not in cascade:
                        continue
                    blobs[target["index"]] = set_front(pay, target["name"], {3: survivor(tvals[3])},
                                                       front_len(pkg, target))
                    slot = 3
                else:
                    nxt = member_next(pkg, blobs, target, tk)
                    if nxt not in cascade:
                        continue
                    new_next = survivor(nxt)
                    if tk in PROPERTY_KINDS or tk in ("PointerProperty", "Enum", "Const"):
                        blobs[target["index"]] = set_prop_next(pay, new_next)
                    else:
                        blobs[target["index"]] = set_front(pay, target["name"], {2: new_next},
                                                           front_len(pkg, target))
                    slot = 2
                st.setdefault("fronts_touched", set()).add(target["index"])
                st.setdefault("fronts_touched_pre", set()).add(target["index"])
                st["relinked"] += 1
                st.setdefault("link_keys", []).append((owner_names.get(target["outer"], ""),
                                                       pkg.name(target["name"]), tk, slot))
            if middle:
                blobs, ren_problems = renumber_after_removal(pkg, blobs, cascade, st)
                if st.get("fronts_touched_pre"):
                    moved_touched = {(k + 1) - sum(1 for g in cascade if g < k + 1) - 1
                                     for k in st["fronts_touched_pre"]}
                    st["fronts_touched"] = set(st.get("fronts_touched") or ()) | moved_touched
                    st["fronts_touched_pre"] = set()
                text_written = {(k - sum(1 for g in cascade if g <= k + 1)): v
                                for k, v in text_written.items()}
                if ren_problems:
                    problems.extend(ren_problems)
                    continue
            dropped[exp["index"]] = (cls_name, "enum:" + ename, cut, len(old_text), len(edited))
            st["dropped"] += 1
            st["relax_gone"] = 1 if relax_gone else 0
            after_e = {}
            for k, v in (texts or {}).items():
                after_e[k.lower()] = v[0] if isinstance(v, tuple) else v
            if new_texts:
                after_e.update({k.lower(): v for k, v in new_texts.items()})
            pop_name_tail(pkg, after_e, exp["name"], name_floor, st)
            continue
        sname = struct_spec(fname)
        if sname is not None:
            # A class text's standalone `struct NAME { ... };` declaration is a `Struct` export of the class's
            # member chain whose members are property records of its own (`outer` the `Struct` export):
            # removing the declaration removes the export and its member records, cuts the block and relinks
            # the chain like an `enum` drop. A record that still names it keeps it, refused by name.
            if state is not None:
                problems.append("%s.struct %s: a `struct` is declared at class level, not in state %r"
                                % (cls_name, sname, state))
                continue
            hits = struct_declaration_export(pkg, kinds, hit, sname)
            if not hits:
                problems.append("%s carries no `Struct` export for `struct %s`" % (cls_name, sname))
                continue
            if len(hits) > 1:
                problems.append("%s carries %d `Struct` exports named %s" % (cls_name, len(hits), sname))
                continue
            exp = hits[0]
            decl_owner = hit
            cascade = {exp["index"] + 1}
            frontier = [exp["index"] + 1]
            while frontier:
                head = frontier.pop()
                for x in pkg.exports:
                    if x["index"] + 1 in cascade or x["outer"] != head:
                        continue
                    cascade.add(x["index"] + 1)
                    frontier.append(x["index"] + 1)
            refs = []
            for x in pkg.exports:
                if x["index"] + 1 in cascade:
                    continue
                if x["class"] in cascade:
                    refs.append("export %d's class" % (x["index"] + 1))
                if x["outer"] in cascade:
                    refs.append("export %d's outer" % (x["index"] + 1))
                if x["super"] in cascade:
                    refs.append("export %d's super" % (x["index"] + 1))
                if kinds.get(x["index"] + 1) in (PROPERTY_KINDS | {"PointerProperty"}):
                    px = blobs.get(x["index"])
                    if not px:
                        continue
                    tx = property_tail(px, prop_front(px)[1])
                    if tx and any(v in cascade for _o, v in tx[2]):
                        refs.append("%s %s names it as its type" % (kinds.get(x["index"] + 1),
                                                                    pkg.name(x["name"])))
            if refs:
                problems.append("%s.struct %s is named by %s; a record that names the struct keeps it"
                                % (cls_name, sname, ", ".join(refs[:3])))
                continue
            middle = any(g != len(pkg.exports) for g in cascade)
            key = next((k for k in texts if k.lower() == cls_name.lower()), None)
            old_text = texts[key][0] if key else ""
            edited, cut, _derr = tree_derived(old_text, (new_texts or {}).get(cls_name.lower()),
                                              lambda t: drop_struct_declaration(t, sname))
            if _derr:
                problems.append("%s.%s: %s" % (pname, cls_name, _derr))
                continue
            if new_texts is None:
                new_texts = {}
            new_texts[cls_name.lower()] = edited
            kid = child_text_export(pkg, hit)
            if kid is None:
                problems.append("%s: %s carries no ScriptText to edit" % (pname, cls_name))
                continue
            raw = pkg.data[kid["offset"]:kid["offset"] + kid["size"]]
            counted = kid["index"] in text_written
            blobs[kid["index"]] = text_payload(raw, edited)
            text_written[kid["index"]] = edited
            if not counted:
                st["texts"] += 1
                st["texts_changed"] += 1
                if len(blobs[kid["index"]]) != len(raw):
                    st["texts_resized"] += 1
            gone = exp["index"] + 1
            st["dropped_at"] = gone
            note_drop_cascade(st, book, cascade)
            st["cascade_children"] = len(cascade) - 1
            st["cascade_names"] = sorted(pkg.name(e["name"]) for e in pkg.exports
                                         if e["index"] + 1 in cascade and e["index"] + 1 != gone)
            st["super_remaps"] = {}
            st["override_keys"] = []
            owner_names = owner_map(pkg.exports, lambda e: pkg.name(e["name"]))
            removed_next = chain_successors(pkg, kinds, blobs, cascade)
            _note_cut_names(pkg, cascade, st)
            pkg.exports = [e for e in pkg.exports if e["index"] + 1 not in cascade]
            for g in cascade:
                blobs.pop(g - 1, None)
            members = [decl_owner] + [x for x in pkg.exports
                                      if x is not decl_owner and x["outer"] == decl_owner["index"] + 1
                                      and kinds.get(x["index"] + 1) != "TextBuffer"]
            def survivor(v):
                seen2 = set()
                while v in cascade and v not in seen2:
                    seen2.add(v)
                    v = removed_next.get(v) or 0
                return v if v not in cascade else 0

            for target in members:
                pay = blobs.get(target["index"])
                if not pay:
                    continue
                tk = kinds.get(target["index"] + 1)
                if target is decl_owner:
                    try:
                        tvals, _tend = front_at(pay, target["name"], front_len(pkg, target))
                    except (ValueError, IndexError, sd.Refused, struct.error):
                        continue
                    if len(tvals) <= 3 or tvals[3] not in cascade:
                        continue
                    blobs[target["index"]] = set_front(pay, target["name"], {3: survivor(tvals[3])},
                                                       front_len(pkg, target))
                    slot = 3
                else:
                    nxt = member_next(pkg, blobs, target, tk)
                    if nxt not in cascade:
                        continue
                    new_next = survivor(nxt)
                    if tk in PROPERTY_KINDS or tk in ("PointerProperty", "Enum", "Const"):
                        blobs[target["index"]] = set_prop_next(pay, new_next)
                    else:
                        blobs[target["index"]] = set_front(pay, target["name"], {2: new_next},
                                                           front_len(pkg, target))
                    slot = 2
                st.setdefault("fronts_touched", set()).add(target["index"])
                st.setdefault("fronts_touched_pre", set()).add(target["index"])
                st["relinked"] += 1
                st.setdefault("link_keys", []).append((owner_names.get(target["outer"], ""),
                                                       pkg.name(target["name"]), tk, slot))
            if middle:
                blobs, ren_problems = renumber_after_removal(pkg, blobs, cascade, st)
                if st.get("fronts_touched_pre"):
                    moved_touched = {(k + 1) - sum(1 for g in cascade if g < k + 1) - 1
                                     for k in st["fronts_touched_pre"]}
                    st["fronts_touched"] = set(st.get("fronts_touched") or ()) | moved_touched
                    st["fronts_touched_pre"] = set()
                text_written = {(k - sum(1 for g in cascade if g <= k + 1)): v
                                for k, v in text_written.items()}
                if ren_problems:
                    problems.extend(ren_problems)
                    continue
            dropped[exp["index"]] = (cls_name, "struct:" + sname, cut, len(old_text), len(edited))
            st["dropped"] += 1
            st["relax_gone"] = 1 if relax_gone else 0
            after_s = {}
            for k, v in (texts or {}).items():
                after_s[k.lower()] = v[0] if isinstance(v, tuple) else v
            if new_texts:
                after_s.update({k.lower(): v for k, v in new_texts.items()})
            pop_name_tail(pkg, after_s, exp["name"], name_floor, st)
            continue
        cname_c = const_spec(fname)
        if cname_c is not None:
            # A class text's `const NAME = VALUE;` declaration is a `Const` export of the class's member
            # chain whose payload is `[0][0][Next][length][raw right-hand side][NUL]`: removing the
            # declaration removes that record, cuts the line and relinks the chain like a `var` drop
            # (`docs/COMPILE.md`).
            if state is not None:
                problems.append("%s.const %s: a `const` is declared at class level, not in state %r"
                                % (cls_name, cname_c, state))
                continue
            hite = const_declaration_export(pkg, kinds, hit, cname_c)
            if not hite:
                problems.append("%s carries no `Const` export for `const %s`" % (cls_name, cname_c))
                continue
            if len(hite) > 1:
                problems.append("%s carries %d `Const` exports named %s" % (cls_name, len(hite), cname_c))
                continue
            exp = hite[0]
            decl_owner = hit
            cascade = {exp["index"] + 1}
            frontier = [exp["index"] + 1]
            while frontier:
                head = frontier.pop()
                for x in pkg.exports:
                    if x["index"] + 1 in cascade or x["outer"] != head:
                        continue
                    cascade.add(x["index"] + 1)
                    frontier.append(x["index"] + 1)
            refs = []
            for x in pkg.exports:
                if x["index"] + 1 in cascade:
                    continue
                if x["class"] in cascade:
                    refs.append("export %d's class" % (x["index"] + 1))
                if x["outer"] in cascade:
                    refs.append("export %d's outer" % (x["index"] + 1))
                if x["super"] in cascade:
                    refs.append("export %d's super" % (x["index"] + 1))
            if refs:
                problems.append("%s.const %s is named by %s; a record that names the const keeps it"
                                % (cls_name, cname_c, ", ".join(refs[:3])))
                continue
            middle = any(g != len(pkg.exports) for g in cascade)
            key = next((k for k in texts if k.lower() == cls_name.lower()), None)
            old_text = texts[key][0] if key else ""
            edited, cut, _derr = tree_derived(old_text, (new_texts or {}).get(cls_name.lower()),
                                              lambda t: drop_const_declaration(t, cname_c))
            if _derr:
                problems.append("%s.%s: %s" % (pname, cls_name, _derr))
                continue
            if new_texts is None:
                new_texts = {}
            new_texts[cls_name.lower()] = edited
            kid = child_text_export(pkg, hit)
            if kid is None:
                problems.append("%s: %s carries no ScriptText to edit" % (pname, cls_name))
                continue
            raw = pkg.data[kid["offset"]:kid["offset"] + kid["size"]]
            counted = kid["index"] in text_written
            blobs[kid["index"]] = text_payload(raw, edited)
            text_written[kid["index"]] = edited
            if not counted:
                st["texts"] += 1
                st["texts_changed"] += 1
                if len(blobs[kid["index"]]) != len(raw):
                    st["texts_resized"] += 1
            gone = exp["index"] + 1
            st["dropped_at"] = gone
            note_drop_cascade(st, book, cascade)
            st["cascade_children"] = len(cascade) - 1
            st["cascade_names"] = sorted(pkg.name(e["name"]) for e in pkg.exports
                                         if e["index"] + 1 in cascade and e["index"] + 1 != gone)
            st["super_remaps"] = {}
            st["override_keys"] = []
            owner_names = owner_map(pkg.exports, lambda e: pkg.name(e["name"]))
            removed_next = chain_successors(pkg, kinds, blobs, cascade)
            _note_cut_names(pkg, cascade, st)
            pkg.exports = [e for e in pkg.exports if e["index"] + 1 not in cascade]
            for g in cascade:
                blobs.pop(g - 1, None)
            members = [decl_owner] + [x for x in pkg.exports
                                      if x is not decl_owner and x["outer"] == decl_owner["index"] + 1
                                      and kinds.get(x["index"] + 1) != "TextBuffer"]

            def survivor(v):
                seen2 = set()
                while v in cascade and v not in seen2:
                    seen2.add(v)
                    v = removed_next.get(v) or 0
                return v if v not in cascade else 0

            for target in members:
                pay = blobs.get(target["index"])
                if not pay:
                    continue
                tk = kinds.get(target["index"] + 1)
                if target is decl_owner:
                    try:
                        tvals, _tend = front_at(pay, target["name"], front_len(pkg, target))
                    except (ValueError, IndexError, sd.Refused, struct.error):
                        continue
                    if len(tvals) <= 3 or tvals[3] not in cascade:
                        continue
                    blobs[target["index"]] = set_front(pay, target["name"], {3: survivor(tvals[3])},
                                                       front_len(pkg, target))
                    slot = 3
                else:
                    nxt = member_next(pkg, blobs, target, tk)
                    if nxt not in cascade:
                        continue
                    new_next = survivor(nxt)
                    if tk in PROPERTY_KINDS or tk in ("PointerProperty", "Enum", "Const"):
                        blobs[target["index"]] = set_prop_next(pay, new_next)
                    else:
                        blobs[target["index"]] = set_front(pay, target["name"], {2: new_next},
                                                           front_len(pkg, target))
                    slot = 2
                st.setdefault("fronts_touched", set()).add(target["index"])
                st.setdefault("fronts_touched_pre", set()).add(target["index"])
                st["relinked"] += 1
                st.setdefault("link_keys", []).append((owner_names.get(target["outer"], ""),
                                                       pkg.name(target["name"]), tk, slot))
            if middle:
                blobs, ren_problems = renumber_after_removal(pkg, blobs, cascade, st)
                if st.get("fronts_touched_pre"):
                    moved_touched = {(k + 1) - sum(1 for g in cascade if g < k + 1) - 1
                                     for k in st["fronts_touched_pre"]}
                    st["fronts_touched"] = set(st.get("fronts_touched") or ()) | moved_touched
                    st["fronts_touched_pre"] = set()
                text_written = {(k - sum(1 for g in cascade if g <= k + 1)): v
                                for k, v in text_written.items()}
                if ren_problems:
                    problems.extend(ren_problems)
                    continue
            dropped[exp["index"]] = (cls_name, "const:" + cname_c, cut, len(old_text), len(edited))
            st["dropped"] += 1
            st["relax_gone"] = 1 if relax_gone else 0
            after_c = {}
            for k, v in (texts or {}).items():
                after_c[k.lower()] = v[0] if isinstance(v, tuple) else v
            if new_texts:
                after_c.update({k.lower(): v for k, v in new_texts.items()})
            pop_name_tail(pkg, after_c, exp["name"], name_floor, st)
            continue
        cands = declaration_export(pkg, kinds, hit, fname, state)
        if state is None and len(cands) > 1:
            # A name the text spells at class level and in a state has one record for each; without a state the
            # class-level declaration is the one `--drop CLASS.FUNC` has always meant when it exists.
            cls_only = [(e, s) for e, s in cands if not s]
            if len(cls_only) == 1:
                cands = cls_only
        if not cands:
            problems.append("%s declares no Function %r%s"
                            % (cls_name, fname, " in state %r" % state if state is not None else ""))
            continue
        if len(cands) > 1:
            problems.append("%s declares %r %d times (%s); name the state as CLASS.STATE.FUNCTION"
                            % (cls_name, fname, len(cands), ", ".join(repr(s) for _e, s in cands)))
            continue
        exp, exp_state = cands[0]
        decl_owner = pkg.exports[exp["outer"] - 1] if 0 < exp["outer"] <= len(pkg.exports) else hit
        head_slot = 3 if pkg.class_name_of(decl_owner) == "Class" else 4
        refs = []
        overrides = []
        # A record's descendants go with it. In this build a `Function`'s parameters and its return value are
        # exports of their own whose `outer` is the function -- 9,335 of the 12,472 `Function` exports own one,
        # most of them two to six records placed far from the function in the table (`SGPageBase.InitComponent`
        # is export 5 and its two parameters are 762 and 765). They are removed **in one pass** with the
        # declaration, because a table's indices are positions: a cascade removed one record at a time would
        # renumber against a table that is still moving.
        cascade = {exp["index"] + 1}
        frontier = [exp["index"] + 1]
        while frontier:
            head = frontier.pop()
            for x in pkg.exports:
                if x["index"] + 1 in cascade:
                    continue
                if x["outer"] == head:
                    cascade.add(x["index"] + 1)
                    frontier.append(x["index"] + 1)
        for x in pkg.exports:
            if x["index"] + 1 in cascade:
                continue
            # An override is not a reference that blocks the cut: the record's `super` names the declaration it
            # overrides, so with that declaration gone it overrides *its* parent -- the compiler writes the same
            # link a two-level override would have (`SGPageBase.InitComponent` is export 5 and the super of exports
            # 148, 260 and 505, and dropping a function its subclasses override is a real source edit).
            if x["super"] == exp["index"] + 1:
                overrides.append(x)
                continue
            if x["class"] in cascade:
                refs.append("export %d's class" % (x["index"] + 1))
            if x["outer"] in cascade:
                refs.append("export %d's outer" % (x["index"] + 1))
        if refs:
            problems.append("%s.%s is referenced by %s" % (cls_name, fname, ", ".join(refs[:3])))
            continue
        middle = any(g != len(pkg.exports) for g in cascade)
        key = next((k for k in texts if k.lower() == cls_name.lower()), None)
        old_text = texts[key][0] if key else ""
        edited, cut, _derr = tree_derived(old_text, (new_texts or {}).get(cls_name.lower()),
                                          lambda t: drop_declaration(t, fname, state=exp_state))
        if _derr:
            problems.append("%s.%s: %s" % (pname, cls_name, _derr))
            continue
        if new_texts is None:
            new_texts = {}
        new_texts[cls_name.lower()] = edited
        kid = child_text_export(pkg, hit)
        if kid is None:
            problems.append("%s: %s carries no ScriptText to edit" % (pname, cls_name))
            continue
        raw = pkg.data[kid["offset"]:kid["offset"] + kid["size"]]
        counted = kid["index"] in text_written
        blobs[kid["index"]] = text_payload(raw, edited)
        text_written[kid["index"]] = edited
        if not counted:
            st["texts"] += 1
            st["texts_changed"] += 1
            if len(blobs[kid["index"]]) != len(raw):
                st["texts_resized"] += 1
        try:
            dvals, _dend = front_at(blobs[exp["index"]], exp["name"], front_len(pkg, exp))
            dropped_next = dvals[2] if len(dvals) > 2 else 0
        except ValueError:
            dropped_next = 0
        gone = exp["index"] + 1
        st["dropped_at"] = gone
        note_drop_cascade(st, book, cascade)
        st["cascade_children"] = len(cascade) - 1
        st["cascade_names"] = sorted(pkg.name(e["name"]) for e in pkg.exports
                                     if e["index"] + 1 in cascade and e["index"] + 1 != gone)
        # A record that overrode the dropped declaration now overrides what it overrode: its `super` takes the
        # dropped record's own value, and `renumber_after_removal` moves that value with the cut like every other
        # export reference. The name each overridden record pointed at before is kept for the read-back, which
        # compares the two tables at name level.
        parent_super = exp.get("super") or 0
        st["super_remaps"] = {}
        remap_fronts = {}
        # The value the front has to carry is in **new** space: a super above the cut moves down with it. The record
        # table keeps the old value and `renumber_after_removal` moves it; the front is written after the renumber and
        # so takes the moved one directly.
        new_parent = parent_super if parent_super <= 0 else parent_super - sum(1 for g in cascade if g < parent_super)
        st.setdefault("super_remap_values", {})[gone] = new_parent
        st["override_keys"] = []
        for x in overrides:
            st["super_remaps"][x["index"] + 1] = _resolve_ref(pkg, parent_super)
            owner = pkg.exports[x["outer"] - 1] if 0 < x["outer"] <= len(pkg.exports) else None
            if owner is not None:
                st["override_keys"].append((pkg.name(owner["name"]), pkg.name(x["name"])))
            x["super"] = parent_super
            # `renumber_after_removal` keys both maps by the export's own 0-based `index`, so the front map is
            # 0-based while the read-back's record map is a 1-based export number.
            remap_fronts[x["index"]] = new_parent
        st["super_remapped"] = len(overrides)
        # The name each record carries, by export number, taken **before** the cascade leaves `pkg.exports`: a list
        # index is not an export number once records are gone. Reading the owner of the relinked member through the
        # shortened list named the wrong export -- `CoopPlayerPanel.Timer`'s predecessor is export 1367 and the
        # list index 393 held export 399, a `StatusLB` property, because five of the eight records the cascade removes
        # sit below the class -- so the add's lookup missed, the chain was rebuilt from text position instead, and
        # three `Next` links rotated.
        owner_names = owner_map(pkg.exports, lambda e: pkg.name(e["name"]))
        _note_cut_names(pkg, cascade, st)
        pkg.exports = [e for e in pkg.exports if e["index"] + 1 not in cascade]
        for g in cascade:
            blobs.pop(g - 1, None)
        # The front is a *payload*, so the member chain that named the removed record has to name its successor
        # instead: otherwise the class carries a link to an export that no longer exists, which is a package the
        # loader would follow into the wrong record or off the table. The class's own `Children` head and any
        # function whose `Next` is the dropped index are the two places the link can be.
        targets = [(decl_owner, head_slot)] + [(x, 2) for x in pkg.exports
                                               if kinds.get(x["index"] + 1) == "Function"
                                               and x["outer"] == decl_owner["index"] + 1]
        for target, slot in targets:
            pay = blobs.get(target["index"])
            if not pay:
                continue
            try:
                tvals, _tend = front_at(pay, target["name"], front_len(pkg, target))
            except ValueError:
                continue
            if len(tvals) > slot and tvals[slot] == gone:
                blobs[target["index"]] = set_front(pay, target["name"], {slot: dropped_next},
                                                    front_len(pkg, target))
                st.setdefault("fronts_touched", set()).add(target["index"])
                st.setdefault("fronts_touched_pre", set()).add(target["index"])
                st["relinked"] += 1
                st.setdefault("link_keys", []).append((owner_names.get(target["outer"], ""),
                                                       pkg.name(target["name"]), pkg.class_name_of(target),
                                                       slot))
        if middle:
            blobs, ren_problems = renumber_after_removal(pkg, blobs, cascade, st, remap_fronts)
            # A relink wrote a front *before* the renumber moved the record it belongs to, so the index it
            # recorded is the old one: the payload loop's `fronts_touched` check is keyed by the new one, and a
            # relinked predecessor above the cut (`BotEnemy.Ranged`'s `EnemyNotVisible`, old 8272 -> 8266) was
            # re-read at the shipped name offset and refused as `the shipped size dword is 117440512`.
            if st.get("fronts_touched_pre"):
                moved_touched = {(k + 1) - sum(1 for g in cascade if g < k + 1) - 1
                                 for k in st["fronts_touched_pre"]}
                st["fronts_touched"] = set(st.get("fronts_touched") or ()) | moved_touched
                st["fronts_touched_pre"] = set()
            # The payload maps are keyed by export index, so they move with the records -- a text the drop wrote
            # for a class whose record is after the cut would otherwise be looked up at its old number.
            text_written = {(k - sum(1 for g in cascade if g <= k + 1)): v for k, v in text_written.items()}
            if ren_problems:
                problems.extend(ren_problems)
                continue
        dropped[exp["index"]] = (pkg.name(hit["name"]), fname, cut, len(old_text), len(edited))
        st["dropped"] += 1
        st["relax_gone"] = 1 if relax_gone else 0
        # The name table is a position table too, so the drop can take its **last** entry back -- the name the cutter
        # just removed from the text -- when nothing else in the package still names it. That is the other half of an
        # added declaration's round trip: the name was appended at the end, so removing it moves nothing. A new
        # declaration that *takes arguments* appends one name per parameter and per local after its own, so the
        # function's name is not the last entry: `name_floor` (the table length before the add, which only a round
        # trip knows) lets the pop run down the tail while each trailing entry is unreferenced since the cut.
        gone_name = exp["name"]
        after = {}
        for k, v in (texts or {}).items():
            after[k.lower()] = v[0] if isinstance(v, tuple) else v
        if new_texts:
            after.update({k.lower(): v for k, v in new_texts.items()})
        pop_name_tail(pkg, after, gone_name, name_floor, st)
    if dropped:
        st["exports_before"] = pkg.export_count
        st["exports_after"] = len(pkg.exports)
        # A middle removal moves every later record, so the two index-keyed maps the body walk reads are rebuilt
        # from the table as it now stands -- the last-record case rebuilds to the same values it had.
        kinds = {i + 1: pkg.class_name_of(e) for i, e in enumerate(pkg.exports)}
        names = {i + 1: pkg.name(e["name"]) for i, e in enumerate(pkg.exports)}

    # The other half of a compile loop's declaration edit: a *new* declaration. Everything the record needs is a
    # rule this project measured (`inventory/export_front.csv`, `tools/uscript-front.py`): the name index and the
    # `FunctionFlags` word it already carries, the `Super` a same-named ancestor declares, the `Next` its position
    # in the class text implies -- the chain runs in descending text position -- and the pair and size the text and
    # the body give. The body itself is the emitter's, so a declaration the corpus does not carry has no body here:
    # that refusal is named, not guessed at.
    added = {}
    for spec in adds or []:
        cls_name, state, fname, decl, before = spec
        hit = next((e for e in pkg.exports if kinds.get(e["index"] + 1) == "Class"
                    and pkg.name(e["name"]).lower() == cls_name.lower()), None)
        if hit is None:
            problems.append("no class named %r to add to" % cls_name)
            continue
        vname = var_spec(fname)
        if vname is not None:
            # A new class-level `var`: the record is built from the declaration's own rule (`tools/uscript-vars.py`
            # -- kind, type reference, `ArrayDim`, `PropertyFlags`, Category), appended to the export table, put in
            # the member chain's property tail at its declaration's text position, and its `Inner` record built
            # beside it when it is an `array<X>`.
            if state is not None:
                problems.append("%s.var %s: a `var` is declared at class level, not in state %r"
                                % (cls_name, vname, state))
                continue
            kid = child_text_export(pkg, hit)
            if kid is None:
                problems.append("%s carries no ScriptText to edit" % cls_name)
                continue
            raw = blobs[kid["index"]]
            old = ue2pkg.text_buffer(raw, "%s.%s" % (pname, cls_name))
            src = (new_texts or {}).get(cls_name.lower()) if new_texts else None
            try:
                if src is not None:
                    new_text = src
                elif decl is None:
                    raise ValueError("--add needs the declaration (var:NAME=FILE) or a tree that carries it "
                                     "(--text-dir)")
                elif before is None:
                    new_text, _at = insert_declaration(old, decl, class_body_anchor(old))
                else:
                    new_text, _at = insert_declaration(old, decl, before)
            except ValueError as exc:
                problems.append("%s.%s: %s" % (pname, cls_name, exc))
                continue
            if src is None and isinstance(repl, dict):
                # A round trip's add puts back the `replication { }`/`persistent` name the drop cut: the exact
                # slice cut from the dropped text, at its dropped offset, shifted by the inserted declaration.
                rlist = repl.get(cls_name.lower())
                if rlist:
                    delta = len(new_text) - len(old)
                    for roff, rtext, _orig in sorted(rlist, reverse=True):
                        at_off = roff + (delta if roff >= _at else 0)
                        new_text = new_text[:at_off] + rtext + new_text[at_off:]
            if new_texts is not None and cls_name.lower() in new_texts and new_texts[cls_name.lower()] != new_text:
                problems.append("%s: the tree's text and the derived text differ; an add inserts exactly one "
                                "declaration" % cls_name)
                continue
            new_decls, _nprob = uv.parse_class_vars(new_text, masked=uv.active_arms(new_text))
            hitd = [d for d in new_decls if d["name"].lower() == vname.lower()]
            if len(hitd) != 1:
                problems.append("%s.var %s: the text declares %d class-level `var`s of that name"
                                % (cls_name, vname, len(hitd)))
                continue
            d = hitd[0]
            if var_declaration_export(pkg, kinds, hit, vname):
                problems.append("%s already exports a property %r" % (cls_name, vname))
                continue
            if d.get("inline"):
                if d["inline"]["kind"] == "struct":
                    sname2 = d["inline"]["name"]
                    if struct_declaration_export(pkg, kinds, hit, sname2):
                        problems.append("%s already exports a struct %r" % (cls_name, sname2))
                        continue
                    sdecls = [x for x in ust.parse_struct_decls(new_text)
                              if x["name"].lower() == sname2.lower()
                              and d["span"][0] <= x["start"] and x["end"] <= d["span"][1]]
                    if len(sdecls) != 1:
                        problems.append("%s.var %s: the inline `struct %s` reads %d declarations"
                                        % (cls_name, vname, sname2, len(sdecls)))
                        continue
                    sidx, _slink = add_struct_export(pkg, kinds, blobs, hit, cls_name, sname2, sdecls[0],
                                                     new_text, pname, st, problems, link=link,
                                                     name_flags=name_flags)
                    if sidx is None:
                        continue
                elif d["inline"]["kind"] == "enum":
                    iename = d["inline"]["name"]
                    if enum_declaration_export(pkg, kinds, hit, iename):
                        problems.append("%s already exports an enum %r" % (cls_name, iename))
                        continue
                    nde = [x for x in ue.parse_enum_decls(new_text)
                           if x["name"].lower() == iename.lower()
                           and d["span"][0] <= x["start"] < d["span"][1]]
                    if len(nde) != 1:
                        problems.append("%s.var %s: the inline `enum %s` reads %d declarations"
                                        % (cls_name, vname, iename, len(nde)))
                        continue
                    if nde[0]["problems"] or not nde[0]["entries"]:
                        problems.append("%s.var %s: the inline `enum %s` %s"
                                        % (cls_name, vname, iename,
                                           "; ".join(nde[0]["problems"]) or "declares no entries"))
                        continue
                    eidx, _elink = add_enum_export(pkg, kinds, blobs, hit, cls_name, iename, nde[0], new_text,
                                                   pname, st, problems, link=link, name_flags=name_flags)
                    if eidx is None:
                        continue
                else:
                    problems.append("%s.var %s: an inline `%s` is an export of its own; not built here"
                                    % (cls_name, vname, d["inline"]["kind"]))
                    continue
            mods = tuple(sorted(set(d["modifiers"])))
            bad_mods = uv.unfitted(mods)
            if bad_mods:
                problems.append("%s.var %s: a modifier whose bit the measured table does not carry (%s)"
                                % (cls_name, vname, ", ".join(bad_mods)))
                continue
            try:
                kind_k, ref_type = property_kind(d["type"], pkg, kinds)
            except ValueError as exc:
                problems.append("%s.var %s: %s" % (cls_name, vname, exc))
                continue
            words = PROPERTY_WORDS or load_type_words()
            word = type_word(kind_k, ref_type, words)
            if word is None:
                problems.append("%s.var %s: the census carries two flag words for %r"
                                % (cls_name, vname, ref_type))
                continue
            if (kind_k, (ref_type or "").lower()) not in words:
                # the census keys a type word per `(kind, type)`; an `array<X>` element the census holds no row for
                # (`array<byte>`) still takes the kind's own word -- every `ArrayProperty` and `StrProperty` row in
                # `inventory/property_record.csv` reads `0x400000`. A struct type the census has no row for takes
                # the measured struct rule (`struct_type_word`: 0x400000 iff the struct's closure holds a string
                # or array, 1,006 of 1,006 class-level records); an array of a struct with no row is refused.
                modal = words.get((kind_k, ""))
                if modal:
                    word = modal
                elif kind_k == "StructProperty" and ref_type:
                    dmap = {x["name"].lower(): [mm["type"] for mm in x["members"]]
                            for x in ust.parse_struct_decls(new_text)}
                    word = struct_type_word(ref_type, dmap)
                elif kind_k == "ArrayProperty" and ref_type:
                    problems.append("%s.var %s: the census carries no flag word for the %s type %r"
                                    % (cls_name, vname, kind_k, ref_type))
                    continue
            # A `replication { }` entry sets a bit on the record (`0x20` for an entry, `0x80000` for `persistent`);
            # a `0x20` record also carries a two-byte field between its Category and its type reference, which
            # is the expanded start of the entry's `if` condition in the class's own `Script` (measured,
            # `net_property_offset`). A name no single `if` condition resolves is refused by name.
            live_new = ffr.live_text(new_text)
            rep_bits = urep.property_bits(live_new).get(vname.lower(), 0)
            net_val = None
            if vname.lower() in urep.entry_names(live_new):
                starts = class_script_starts(pkg, hit, cls_name)
                ifs_new = [e for e in urep.block_entries(live_new) if e["has_if"]]
                net_val = net_property_offset(starts, ifs_new, vname)
                if net_val is None:
                    problems.append("%s.var %s: a `replication { }` entry names it and its `if` condition offset "
                                    "does not resolve (%s); refused (docs/UNKNOWNS.md U71)"
                                    % (cls_name, vname,
                                       "the class's Script is not located" if starts is None
                                       else "no single entry names it"))
                    continue
            anc = ancestor_texts(pkg, hit, os.path.dirname(getattr(pkg, "path", "") or ""))
            dim = resolve_dim(d.get("dim"), new_text, anc) if d.get("dim") is not None else 1
            if dim is None:
                problems.append("%s.var %s: the declared dimension [%s] is neither a number nor a const the class "
                                "or an ancestor declares" % (cls_name, vname, d.get("dim")))
                continue
            flags = (word | uv.rule_bits(mods) | rep_bits) & 0xFFFFFFFF
            cat = uv.category_name(d, cls_name)
            cat_index = 0
            if cat is not None:
                flags |= 0x1
                cat_index = next((i for i in range(len(pkg.names or []))
                                  if pkg.name(i).lower() == cat.lower()), None)
                if cat_index is None:
                    cat_index = len(pkg.names)
                    pkg.names.append((cat, NAME_FLAGS if name_flags is None else name_flags))
                    st["add_names"] += 1
            name_index = next((i for i in range(len(pkg.names or [])) if pkg.name(i).lower() == vname.lower()),
                              None)
            if name_index is None:
                name_index = len(pkg.names)
                pkg.names.append((vname, NAME_FLAGS if name_flags is None else name_flags))
                st["add_names"] += 1
            new_index = len(pkg.exports)
            inner_spec = None
            if kind_k == "ArrayProperty":
                try:
                    ek, _eref, eword, emeta, erefnum = element_spec(pkg, kinds, words, ref_type)
                except ValueError as exc:
                    problems.append("%s.var %s: %s" % (cls_name, vname, exc))
                    continue
                if (ek, (ref_type or "").lower()) not in words and ek != "StructProperty":
                    modal = words.get((ek, ""))
                    if modal:
                        eword = modal
                    else:
                        problems.append("%s.var %s: the census carries no flag word for the element type %r (%s)"
                                        % (cls_name, vname, ref_type, ek))
                        continue
                inner_cls = record_class(pkg, ek)
                if inner_cls is None:
                    problems.append("%s.var %s: the imports name no %s record class" % (cls_name, vname, ek))
                    continue
                inner_spec = (ek, property_payload(0, eword, erefnum, 1, emeta, ek), inner_cls)
            kcls = record_class(pkg, kind_k)
            if kcls is None:
                problems.append("%s.var %s: the imports name no %s record class" % (cls_name, vname, kind_k))
                continue
            if kind_k == "DelegateProperty":
                ref = delegate_function_ref(pkg, kinds, ref_type, owner=hit) if ref_type else 0
                if ref_type and not ref:
                    problems.append("%s.var %s: the package declares no delegate Function named %r"
                                    % (cls_name, vname, ref_type))
                    continue
            else:
                ref = resolve_or_import(pkg, kinds, ref_type) if ref_type else 0
            meta = type_reference(pkg, kinds, "Class") if kind_k == "ClassProperty" else 0
            if inner_spec is not None:
                ref = new_index + 2                  # the `Inner` record appended right after this one
            # The chain: properties sit in the member chain's tail in declaration order (ascending text position),
            # after the states and the functions. The new record goes just before the first property whose text
            # position is past its own, and the node in front of it takes the new record as its `Next`.
            try:
                cvals, _cend = front_at(blobs[hit["index"]], hit["name"], front_len(pkg, hit))
            except (ValueError, IndexError, sd.Refused):
                problems.append("%s: the class front does not read" % cls_name)
                continue
            head = cvals[3] if len(cvals) > 3 else 0
            d_starts = {x["name"].lower(): x["span"][0] for x in new_decls}
            new_start = d_starts.get(vname.lower(), 0)
            # A round trip's drop records the predecessor that linked to this `var` (`link` with the removed
            # member's `kind:name` as its fifth field): a class chain is not ordered by text alone, so the exact
            # relinked predecessor wins over the text walk. Its current `Next` is the successor the drop gave it.
            vlink = None
            for _lrec in (link or []):
                if len(_lrec) <= 4 or ":" not in _lrec[4]:
                    continue
                rkind, rname = _lrec[4].split(":", 1)
                if rname.lower() != vname.lower() or rkind == "Enum":
                    continue
                cand = next((c for c in pkg.exports
                             if pkg.name(c["name"]).lower() == _lrec[1].lower()
                             and kinds.get(c["index"] + 1) == _lrec[2]
                             and (not _lrec[0] or (0 < c["outer"] <= len(pkg.exports)
                                                   and pkg.name(pkg.exports[c["outer"] - 1]["name"]).lower()
                                                   == _lrec[0].lower()))), None)
                if cand is not None:
                    vlink = (cand, _lrec[3])
                    break
            pred, succ, cur, walked, seen_prop = None, 0, head, set(), False
            vlink_pred = None
            if vlink is not None:
                vlink_pred, vslot = vlink
                if vslot == 3:
                    vlink_pred = None
                    try:
                        hvals, _he = front_at(blobs[hit["index"]], hit["name"], front_len(pkg, hit))
                        succ = hvals[3] if len(hvals) > 3 else 0
                    except (ValueError, IndexError, sd.Refused):
                        succ = 0
                else:
                    succ = member_next(pkg, blobs, vlink_pred, kinds.get(vlink_pred["index"] + 1)) or 0
                pred = vlink_pred
            while vlink is None and cur and cur not in walked and 0 < cur <= len(pkg.exports):
                walked.add(cur)
                node = pkg.exports[cur - 1]
                nk = kinds.get(cur)
                nxt = member_next(pkg, blobs, node, nk)
                if nk in PROPERTY_KINDS or nk == "PointerProperty":
                    seen_prop = True
                    here = d_starts.get(pkg.name(node["name"]).lower())
                    if here is None or here > new_start:
                        # a `delegate` holder (a property record the class text does not declare) closes the
                        # var run, so a new `var` goes in front of it; a `var` declared later in the text is
                        # the successor too (the run is in declaration order)
                        succ = cur
                        break
                elif seen_prop:
                    # the property run ends at a member that is not a property (`Enum`, `Const`, `Struct`):
                    # a `var` declared past every property goes in front of it, keeping the run contiguous
                    succ = cur
                    break
                pred = node
                cur = nxt or 0
            payload = (b"".join(pw.write_index(v) for v in (0, 0, succ))
                       + struct.pack("<i", dim) + struct.pack("<I", flags)
                       + pw.write_index(cat_index)
                       + (struct.pack("<H", net_val) if net_val is not None else b"")
                       + ((pw.write_index(meta) if meta else b"")
                          + (pw.write_index(ref) if (ref or kind_k == "ByteProperty") else b"")))
            if pred is None:
                blobs[hit["index"]] = set_front(blobs[hit["index"]], hit["name"], {3: new_index + 1},
                                                front_len(pkg, hit))
                st.setdefault("fronts_touched", set()).add(hit["index"])
            else:
                pk = kinds.get(pred["index"] + 1)
                if pk in PROPERTY_KINDS or pk in ("PointerProperty", "Enum", "Const"):
                    blobs[pred["index"]] = set_prop_next(blobs[pred["index"]], new_index + 1)
                else:
                    try:
                        blobs[pred["index"]] = set_front(blobs[pred["index"]], pred["name"],
                                                         {2: new_index + 1}, front_len(pkg, pred))
                    except ValueError:
                        blobs[pred["index"]] = set_front_raw(blobs[pred["index"]], {2: new_index + 1},
                                                             front_len(pkg, pred))
                st.setdefault("fronts_touched", set()).add(pred["index"])
            rec_flags = export_flags(pkg, kinds)
            pkg.exports.append({"index": new_index, "class": kcls, "super": 0, "outer": hit["index"] + 1,
                                "name": name_index, "flags": rec_flags, "size": len(payload),
                                "offset": max(e["offset"] + e["size"] for e in pkg.exports)})
            blobs[new_index] = payload
            kinds[new_index + 1] = kind_k
            st["add_rows"] = st.get("add_rows", 0) + 1
            if inner_spec is not None:
                i_index = new_index + 1
                pkg.exports.append({"index": i_index, "class": inner_spec[2], "super": 0,
                                    "outer": new_index + 1, "name": name_index, "flags": rec_flags,
                                    "size": len(inner_spec[1]),
                                    "offset": max(e["offset"] + e["size"] for e in pkg.exports)})
                blobs[i_index] = inner_spec[1]
                kinds[i_index + 1] = inner_spec[0]
                st["add_rows"] = st.get("add_rows", 0) + 1
            if names is not None:
                names[new_index + 1] = pkg.name(name_index)
                if inner_spec is not None:
                    names[new_index + 2] = pkg.name(name_index)
            if new_texts is None:
                new_texts = {}
            new_texts[cls_name.lower()] = new_text
            if kid["index"] not in text_written:
                st["texts"] += 1
                if new_text != old:
                    st["texts_changed"] += 1
                    if len(text_payload(raw, new_text)) != len(raw):
                        st["texts_resized"] += 1
            blobs[kid["index"]] = text_payload(raw, new_text)
            text_written[kid["index"]] = new_text
            st["var_added"] = st.get("var_added", 0) + 1
            st.setdefault("var_added_keys", []).append((cls_name, vname, new_index + 1))
            st["added"] += 1
            continue
        ename = enum_spec(fname)
        if ename is not None:
            # A standalone `enum NAME { ... };` declaration is an `Enum` export of the class's member chain:
            # adding one inserts the declaration into the class text, appends the `Enum` record and its
            # `[0][0][Next][count][entry indices]` payload, and links it into the chain by declaration position
            # among the class's enums -- the inverse of `--drop ...enum:NAME` (docs/COMPILE.md).
            if state is not None:
                problems.append("%s.enum %s: an `enum` is declared at class level, not in state %r"
                                % (cls_name, ename, state))
                continue
            if enum_declaration_export(pkg, kinds, hit, ename):
                problems.append("%s already exports an enum %r" % (cls_name, ename))
                continue
            kid = child_text_export(pkg, hit)
            if kid is None:
                problems.append("%s carries no ScriptText to edit" % cls_name)
                continue
            raw = blobs[kid["index"]]
            old = ue2pkg.text_buffer(raw, "%s.%s" % (pname, cls_name))
            src = (new_texts or {}).get(cls_name.lower()) if new_texts else None
            try:
                if src is not None:
                    new_text = src
                elif decl is None:
                    raise ValueError("--add needs the declaration (enum:NAME=FILE) or a tree that carries it "
                                     "(--text-dir)")
                else:
                    anchor = class_body_anchor(old) if before is None else before
                    new_text, _at = insert_declaration(old, decl, anchor)
            except ValueError as exc:
                problems.append("%s.%s: %s" % (pname, cls_name, exc))
                continue
            if new_texts is not None and cls_name.lower() in new_texts \
                    and new_texts[cls_name.lower()] != new_text:
                problems.append("%s: the tree's text and the derived text differ; an add inserts exactly one "
                                "declaration" % cls_name)
                continue
            new_decls = [d for d in ue.parse_enum_decls(new_text) if d["name"].lower() == ename.lower()]
            if len(new_decls) != 1:
                problems.append("%s.enum %s: the text declares %d such enums" % (cls_name, ename, len(new_decls)))
                continue
            de = new_decls[0]
            if de["problems"] or not de["entries"]:
                problems.append("%s.enum %s: %s" % (cls_name, ename,
                                                     "; ".join(de["problems"]) or "declares no entries"))
                continue
            new_index, link_next = add_enum_export(pkg, kinds, blobs, hit, cls_name, ename, de, new_text,
                                                   pname, st, problems, link=link, name_flags=name_flags)
            if new_index is None:
                continue
            rec_flags = export_flags(pkg, kinds)
            name_index = pkg.exports[new_index]["name"]
            st["enum_added"] = st.get("enum_added", 0) + 1
            if new_texts is None:
                new_texts = {}
            new_texts[cls_name.lower()] = new_text
            if kid["index"] not in text_written:
                st["texts"] += 1
                if new_text != old:
                    st["texts_changed"] += 1
                    if len(text_payload(raw, new_text)) != len(raw):
                        st["texts_resized"] += 1
            blobs[kid["index"]] = text_payload(raw, new_text)
            text_written[kid["index"]] = new_text
            added[new_index] = (cls_name, "enum:" + ename, len(old), len(new_text), 0, de["start"], 0,
                                link_next, rec_flags, "enum", name_index, 0, "")
            st["added"] += 1
            continue
        sname = struct_spec(fname)
        if sname is not None:
            # A standalone `struct NAME { ... };` declaration is a `Struct` export of the class's member
            # chain whose members are property records of its own: adding one inserts the declaration into
            # the class text and appends the `Struct` record and its member records (and any array `Inner`),
            # linked into the class chain by declaration position -- the inverse of `--drop ...struct:NAME`.
            if state is not None:
                problems.append("%s.struct %s: a `struct` is declared at class level, not in state %r"
                                % (cls_name, sname, state))
                continue
            if struct_declaration_export(pkg, kinds, hit, sname):
                problems.append("%s already exports a struct %r" % (cls_name, sname))
                continue
            kid = child_text_export(pkg, hit)
            if kid is None:
                problems.append("%s carries no ScriptText to edit" % cls_name)
                continue
            raw = blobs[kid["index"]]
            old = ue2pkg.text_buffer(raw, "%s.%s" % (pname, cls_name))
            src = (new_texts or {}).get(cls_name.lower()) if new_texts else None
            try:
                if src is not None:
                    new_text = src
                elif decl is None:
                    raise ValueError("--add needs the declaration (struct:NAME=FILE) or a tree that carries it "
                                     "(--text-dir)")
                else:
                    anchor = class_body_anchor(old) if before is None else before
                    new_text, _at = insert_declaration(old, decl, anchor)
            except ValueError as exc:
                problems.append("%s.%s: %s" % (pname, cls_name, exc))
                continue
            if new_texts is not None and cls_name.lower() in new_texts \
                    and new_texts[cls_name.lower()] != new_text:
                problems.append("%s: the tree's text and the derived text differ; an add inserts exactly one "
                                "declaration" % cls_name)
                continue
            new_decls = [d for d in ust.parse_struct_decls(new_text) if d["name"].lower() == sname.lower()]
            if len(new_decls) != 1:
                problems.append("%s.struct %s: the text declares %d such structs"
                                % (cls_name, sname, len(new_decls)))
                continue
            sdecl_add = new_decls[0]
            inline_hit = next((v["name"] for v in
                               uv.parse_class_vars(new_text, masked=uv.active_arms(new_text))[0]
                               if v["span"][0] <= sdecl_add["start"] < v["span"][1]), None)
            if inline_hit is not None:
                problems.append("%s.struct %s is declared inline on `var %s`; add the `var` instead"
                                % (cls_name, sname, inline_hit))
                continue
            new_index, link_next = add_struct_export(pkg, kinds, blobs, hit, cls_name, sname, sdecl_add, new_text,
                                                     pname, st, problems, link=link, name_flags=name_flags)
            if new_index is None:
                continue
            rec_flags = export_flags(pkg, kinds)
            name_index = pkg.exports[new_index]["name"]
            st["struct_added"] = st.get("struct_added", 0) + 1
            if new_texts is None:
                new_texts = {}
            new_texts[cls_name.lower()] = new_text
            if kid["index"] not in text_written:
                st["texts"] += 1
                if new_text != old:
                    st["texts_changed"] += 1
                    if len(text_payload(raw, new_text)) != len(raw):
                        st["texts_resized"] += 1
            blobs[kid["index"]] = text_payload(raw, new_text)
            text_written[kid["index"]] = new_text
            added[new_index] = (cls_name, "struct:" + sname, len(old), len(new_text), 0, sdecl_add["start"], 0,
                                link_next, rec_flags, "struct", name_index, 0, "")
            st["added"] += 1
            continue
        cname_c = const_spec(fname)
        if cname_c is not None:
            # A `const NAME = VALUE;` declaration is a `Const` export of the class's member chain: adding one
            # inserts the declaration into the class text, appends the `Const` record and its
            # `[0][0][Next][length][raw right-hand side][NUL]` payload, and links it into the chain by
            # declaration position -- the inverse of `--drop ...const:NAME` (docs/COMPILE.md).
            if state is not None:
                problems.append("%s.const %s: a `const` is declared at class level, not in state %r"
                                % (cls_name, cname_c, state))
                continue
            if const_declaration_export(pkg, kinds, hit, cname_c):
                problems.append("%s already exports a const %r" % (cls_name, cname_c))
                continue
            kid = child_text_export(pkg, hit)
            if kid is None:
                problems.append("%s carries no ScriptText to edit" % cls_name)
                continue
            raw = blobs[kid["index"]]
            old = ue2pkg.text_buffer(raw, "%s.%s" % (pname, cls_name))
            src = (new_texts or {}).get(cls_name.lower()) if new_texts else None
            try:
                if src is not None:
                    new_text = src
                elif decl is None:
                    raise ValueError("--add needs the declaration (const:NAME=FILE) or a tree that carries it "
                                     "(--text-dir)")
                else:
                    anchor = class_body_anchor(old) if before is None else before
                    new_text, _at = insert_declaration(old, decl, anchor)
            except ValueError as exc:
                problems.append("%s.%s: %s" % (pname, cls_name, exc))
                continue
            if new_texts is not None and cls_name.lower() in new_texts \
                    and new_texts[cls_name.lower()] != new_text:
                problems.append("%s: the tree's text and the derived text differ; an add inserts exactly one "
                                "declaration" % cls_name)
                continue
            new_decls = [d for d in uc.parse_const_decls(new_text) if d["name"].lower() == cname_c.lower()]
            if len(new_decls) != 1:
                problems.append("%s.const %s: the text declares %d such consts"
                                % (cls_name, cname_c, len(new_decls)))
                continue
            cdecl_add = new_decls[0]
            new_index, link_next = add_const_export(pkg, kinds, blobs, hit, cls_name, cname_c, cdecl_add,
                                                    new_text, pname, st, problems, link=link,
                                                    name_flags=name_flags)
            if new_index is None:
                continue
            rec_flags = CONST_EXPORT_FLAGS
            name_index = pkg.exports[new_index]["name"]
            st["const_added"] = st.get("const_added", 0) + 1
            if new_texts is None:
                new_texts = {}
            new_texts[cls_name.lower()] = new_text
            if kid["index"] not in text_written:
                st["texts"] += 1
                if new_text != old:
                    st["texts_changed"] += 1
                    if len(text_payload(raw, new_text)) != len(raw):
                        st["texts_resized"] += 1
            blobs[kid["index"]] = text_payload(raw, new_text)
            text_written[kid["index"]] = new_text
            added[new_index] = (cls_name, "const:" + cname_c, len(old), len(new_text), 0, cdecl_add["start"], 0,
                                link_next, rec_flags, "const", name_index, 0, "")
            st["added"] += 1
            continue
        dname = delegate_spec(fname)
        if dname is not None:
            # A `delegate NAME(...);` declaration is two class-chain records: a callable `Function` (with its
            # parameter and return records) and a `__<Name>__Delegate` `DelegateProperty` whose type reference
            # is that Function. Adding one inserts the declaration into the class text and appends the records
            # -- the inverse of `--drop ...delegate:NAME` (docs/COMPILE.md). A body-bearing declaration is
            # refused by name: its script is not compiled here.
            if state is not None:
                problems.append("%s.delegate %s: a `delegate` is declared at class level, not in state %r"
                                % (cls_name, dname, state))
                continue
            if delegate_function_export(pkg, kinds, hit, dname) \
                    or delegate_declaration_export(pkg, kinds, hit, dname):
                problems.append("%s already carries a delegate %r" % (cls_name, dname))
                continue
            kid = child_text_export(pkg, hit)
            if kid is None:
                problems.append("%s carries no ScriptText to edit" % cls_name)
                continue
            raw = blobs[kid["index"]]
            old = ue2pkg.text_buffer(raw, "%s.%s" % (pname, cls_name))
            src = (new_texts or {}).get(cls_name.lower()) if new_texts else None
            try:
                if src is not None:
                    new_text = src
                elif decl is None:
                    raise ValueError("--add needs the declaration (delegate:NAME=FILE) or a tree that carries it "
                                     "(--text-dir)")
                else:
                    anchor = class_body_anchor(old) if before is None else before
                    new_text, _at = insert_declaration(old, decl, anchor)
            except ValueError as exc:
                problems.append("%s.%s: %s" % (pname, cls_name, exc))
                continue
            if new_texts is not None and cls_name.lower() in new_texts \
                    and new_texts[cls_name.lower()] != new_text:
                problems.append("%s: the tree's text and the derived text differ; an add inserts exactly one "
                                "declaration" % cls_name)
                continue
            dspans = [(n, s, e) for n, s, e in _delegate_spans(new_text) if n.lower() == dname.lower()]
            if len(dspans) != 1:
                problems.append("%s.delegate %s: the text declares %d such delegates"
                                % (cls_name, dname, len(dspans)))
                continue
            dname_text, ds, de_ = dspans[0]
            dtext = new_text[ds:de_]
            has_body = "{" in dtext
            body = b"\x04\x0b\x47"
            if has_body:
                body = bodies.get((pname.lower(), cls_name.lower(), "", dname.lower()))
                if body is None:
                    if body_given is None:
                        problems.append("%s.delegate %s: the declaration carries a body and the emitter's output "
                                        "carries no body for it" % (cls_name, dname))
                        continue
                    body = body_given
            if has_body:
                textpos = ds + dtext.find("{") + 1
                while textpos < ds + len(dtext) and new_text[textpos] in " \t\r\n":
                    textpos += 1
            else:
                semi = dtext.rfind(";")
                if semi < 0:
                    problems.append("%s.delegate %s: the declaration has no `;`" % (cls_name, dname))
                    continue
                textpos = ds + semi
            try:
                ret, params, _locals = delegate_signature(dtext)
            except ValueError as exc:
                problems.append("%s.delegate %s: %s" % (cls_name, dname, exc))
                continue
            words = PROPERTY_WORDS or load_type_words()
            anc = ancestor_texts(pkg, hit, os.path.dirname(getattr(pkg, "path", "") or ""))
            kids_specs = []
            bad = None
            for pmods, ptype, arg_name, pdim in params:
                try:
                    kind_k, ref_type = property_kind(ptype, pkg, kinds)
                except ValueError as exc:
                    bad = "%s.delegate %s: %s" % (cls_name, dname, exc)
                    break
                word = type_word(kind_k, ref_type, words)
                if word is None:
                    bad = "%s.delegate %s: the census carries two flag words for %r" % (cls_name, dname, ref_type)
                    break
                dim = resolve_dim(pdim, new_text, anc)
                if dim is None:
                    bad = "%s.delegate %s: the dimension [%s] is not resolved" % (cls_name, dname, pdim)
                    break
                kids_specs.append((arg_name, kind_k, ref_type, param_flags(word, pmods), dim))
            if bad is None and ret:
                try:
                    kind_k, ref_type = property_kind(ret, pkg, kinds)
                except ValueError as exc:
                    bad = "%s.delegate %s: %s" % (cls_name, dname, exc)
                else:
                    word = type_word(kind_k, ref_type, words)
                    if word is None:
                        bad = ("%s.delegate %s: the census carries two flag words for %r"
                               % (cls_name, dname, ref_type))
                    else:
                        kids_specs.append(("ReturnValue", kind_k, ref_type, return_flags(word), 1))
            if bad:
                problems.append(bad)
                continue
            hcls = record_class(pkg, "DelegateProperty")
            if hcls is None:
                problems.append("%s: the imports name no DelegateProperty record class" % pname)
                continue
            func_class = next((-(i + 1) for i, imp in enumerate(pkg.imports)
                               if pkg.name(imp["name"]) == "Function"), None)
            if func_class is None:
                problems.append("%s: the imports name no Function class" % pname)
                continue
            new_index = len(pkg.exports)
            fnum = new_index + 1
            holder_num = new_index + 2 + len(kids_specs)

            def _deleg_name(nm_):
                idx = next((i for i in range(len(pkg.names or [])) if pkg.name(i).lower() == nm_.lower()), None)
                if idx is None:
                    idx = len(pkg.names)
                    pkg.names.append((nm_, NAME_FLAGS if name_flags is None else name_flags))
                    st["add_names"] += 1
                return idx

            fname_idx = _deleg_name(dname_text)
            holder_idx = _deleg_name("__%s__Delegate" % dname_text)
            try:
                chain = member_chain(pkg, kinds, blobs, hit)
            except ValueError as exc:
                problems.append("%s.delegate %s: %s" % (cls_name, dname, exc))
                continue
            entries = [{"node": node, "kind": k, "next": nxt} for node, k, nxt in chain]
            flink, hlink = None, None
            for _lrec in (link or []):
                owner_name, own_name, kind_want, slot_want = _lrec[:4]
                if slot_want == 3 and kind_want == "Class":
                    flink = (None, 3)
                    continue
                cand = next((c for c in pkg.exports
                             if pkg.name(c["name"]).lower() == own_name.lower()
                             and kinds.get(c["index"] + 1) == kind_want
                             and (not owner_name or (0 < c["outer"] <= len(pkg.exports)
                                                     and pkg.name(pkg.exports[c["outer"] - 1]["name"]).lower()
                                                     == owner_name.lower()))), None)
                if cand is None:
                    continue
                if kind_want == "Function":
                    flink = (cand, slot_want)
                else:
                    hlink = (cand, slot_want)

            def _ent_idx(rec):
                return next((i for i, ent in enumerate(entries) if ent.get("node") is rec), None)

            if flink is not None:
                if flink[0] is None:
                    fi = 0
                else:
                    j = _ent_idx(flink[0])
                    fi = (j + 1) if j is not None else 0
            else:
                fi = None
                for idx0, ent in enumerate(entries):
                    if ent["kind"] != "Function":
                        continue
                    node = ent["node"]
                    pay = blobs[node["index"]]
                    try:
                        _vals, end = front_at(pay, node["name"], front_len(pkg, node) or 6)
                        _ln, ftp = pair_at(pay, end)
                    except (ValueError, IndexError, sd.Refused, struct.error):
                        continue
                    if ftp < textpos:
                        fi = idx0
                        break
                if fi is None:
                    fi = 0
            entries.insert(fi, {"node": None, "kind": "Function", "new": "func"})
            prop_pos = {}
            for d in uv.parse_class_vars(new_text, masked=uv.active_arms(new_text))[0]:
                prop_pos[("Prop", d["name"].lower())] = d["span"][0]
            for n_, s_, _e_ in _delegate_spans(new_text):
                prop_pos[("Del", n_.lower())] = s_

            def _member_pos(nd, kd):
                nm_ = pkg.name(nd["name"]).lower()
                if kd == "DelegateProperty" and nm_.startswith("__") and nm_.endswith("__delegate"):
                    return prop_pos.get(("Del", nm_[2:-len("__delegate")]))
                if kd in PROPERTY_KINDS or kd == "PointerProperty":
                    return prop_pos.get(("Prop", nm_))
                return None

            if hlink is not None:
                if hlink[0] is None:
                    hi = 0
                else:
                    j = _ent_idx(hlink[0])
                    hi = (j + 1) if j is not None else len(entries)
            else:
                hi = None
                seen_prop = False
                for idx0, ent in enumerate(entries):
                    if ent.get("new"):
                        if seen_prop:
                            hi = idx0
                            break
                        continue
                    kd = ent["kind"]
                    if kd in PROPERTY_KINDS or kd in ("PointerProperty", "DelegateProperty"):
                        seen_prop = True
                        here = _member_pos(ent["node"], kd)
                        if here is None or here > ds:
                            hi = idx0
                            break
                    elif seen_prop:
                        hi = idx0
                        break
                if hi is None:
                    hi = len(entries)
            entries.insert(hi, {"node": None, "kind": "DelegateProperty", "new": "holder"})

            def _ent_num(ent_):
                if ent_.get("new") == "func":
                    return fnum
                if ent_.get("new") == "holder":
                    return holder_num
                return ent_["node"]["index"] + 1

            for i0, ent in enumerate(entries):
                if not ent.get("new"):
                    continue
                num = _ent_num(ent)
                ent["next"] = _ent_num(entries[i0 + 1]) if i0 + 1 < len(entries) else 0
                if i0 == 0:
                    blobs[hit["index"]] = set_front(blobs[hit["index"]], hit["name"], {3: num},
                                                    front_len(pkg, hit))
                    st.setdefault("fronts_touched", set()).add(hit["index"])
                else:
                    pv = entries[i0 - 1]
                    if pv.get("new"):
                        continue
                    pn, pk = pv["node"], pv["kind"]
                    if pk in PROPERTY_KINDS or pk in ("PointerProperty", "Enum", "Const"):
                        blobs[pn["index"]] = set_prop_next(blobs[pn["index"]], num)
                    else:
                        blobs[pn["index"]] = set_front(blobs[pn["index"]], pn["name"], {2: num},
                                                       front_len(pkg, pn))
                    st.setdefault("fronts_touched", set()).add(pn["index"])
            fnext = next(ent["next"] for ent in entries if ent.get("new") == "func")
            holder_next = next(ent["next"] for ent in entries if ent.get("new") == "holder")
            kid_index = [new_index + 2 + i for i in range(len(kids_specs))]
            wide = wide_size(body, table)
            # A bodyless delegate carries `0x120000`; a declaration with a body sets the Defined bit `0x2`
            # (`0x120002`, `docs/COMPILE.md`).
            flags_word = 0x120002 if has_body else 0x120000
            line = hr.line_of(new_text, textpos)
            rec_flags = export_flags(pkg, kinds)
            fp = function_payload([0, 0, fnext, 0, kid_index[0] if kid_index else 0, fname_idx],
                                  line, textpos, wide, body, flags_word)
            pkg.exports.append({"index": new_index, "class": func_class, "super": 0,
                                "outer": hit["index"] + 1, "name": fname_idx, "flags": rec_flags,
                                "size": len(fp), "offset": max(e["offset"] + e["size"] for e in pkg.exports)})
            blobs[new_index] = fp
            st["add_rows"] = st.get("add_rows", 0) + 1
            for i0, (kname, kkind, ktype, kflags, kdim) in enumerate(kids_specs):
                kname_idx = _deleg_name(kname)
                kcls = record_class(pkg, kkind)
                if kcls is None:
                    problems.append("%s: the imports name no %s record class" % (pname, kkind))
                    break
                kref = resolve_or_import(pkg, kinds, ktype) if ktype else 0
                kmeta = type_reference(pkg, kinds, "Class") if kkind == "ClassProperty" else 0
                knext = kid_index[i0 + 1] if i0 + 1 < len(kid_index) else 0
                kpayload = property_payload(knext, kflags, kref, kdim, kmeta, kkind)
                kidx = kid_index[i0] - 1
                pkg.exports.append({"index": kidx, "class": kcls, "super": 0, "outer": new_index + 1,
                                    "name": kname_idx, "flags": rec_flags, "size": len(kpayload),
                                    "offset": max(e["offset"] + e["size"] for e in pkg.exports)})
                blobs[kidx] = kpayload
                st["add_rows"] = st.get("add_rows", 0) + 1
                st["add_children"] = st.get("add_children", 0) + 1
            hpayload = property_payload(holder_next, 0x400000, fnum, 1, 0, "DelegateProperty")
            h_index = holder_num - 1
            pkg.exports.append({"index": h_index, "class": hcls, "super": 0, "outer": hit["index"] + 1,
                                "name": holder_idx, "flags": rec_flags, "size": len(hpayload),
                                "offset": max(e["offset"] + e["size"] for e in pkg.exports)})
            blobs[h_index] = hpayload
            st["add_rows"] = st.get("add_rows", 0) + 1
            st["delegate_added"] = st.get("delegate_added", 0) + 1
            added[new_index] = (cls_name, "delegate:" + dname, len(old), len(new_text), line, textpos, 0, fnext,
                                flags_word, "delegate", fname_idx, 0, "")
            st["added"] += 1
            if new_texts is None:
                new_texts = {}
            new_texts[cls_name.lower()] = new_text
            if kid["index"] not in text_written:
                st["texts"] += 1
                if new_text != old:
                    st["texts_changed"] += 1
                    if len(text_payload(raw, new_text)) != len(raw):
                        st["texts_resized"] += 1
            blobs[kid["index"]] = text_payload(raw, new_text)
            text_written[kid["index"]] = new_text
            continue
        kid = child_text_export(pkg, hit)
        if kid is None:
            problems.append("%s carries no ScriptText to edit" % cls_name)
            continue
        raw = blobs[kid["index"]]
        old = ue2pkg.text_buffer(raw, "%s.%s" % (pname, cls_name))
        # Where the text comes from decides what the add does. With a tree (`--text-dir`, the compile loop's case)
        # the class's text **is** an input and already carries the new declaration -- inserting it again would
        # spell it twice -- so the tree's text is used as it stands and the record is built from it. Without a
        # tree the declaration is inserted into the shipped text: from `FUNCTION=FILE`, or (a declaration file
        # names a whole declaration, so this is the round trip's own inverse) cut out of a text that carries it.
        src = (new_texts or {}).get(cls_name.lower()) if new_texts else None
        try:
            if src is not None:
                # A class-level declaration and a state's can share a name, so the state the add spec names is
                # the separator here as it is for the clip check below (`declaration_text` refuses a plain
                # double match; passing None for a class-level spec keeps the old one-position rule there).
                decl, _before, _start = declaration_text(src, fname, state=state)
                new_text = src
            elif decl is None:
                raise ValueError("--add needs the declaration (FUNCTION=FILE) or a tree that carries it (--text-dir)")
            else:
                new_text, _at = insert_declaration(old, decl, before)
        except ValueError as exc:
            problems.append("%s.%s: %s" % (pname, cls_name, exc))
            continue
        if new_texts is not None and cls_name.lower() in new_texts and new_texts[cls_name.lower()] != new_text:
            # A package written from a tree (`--text-dir`) takes the class's text **from the tree**, so the derived
            # text and the tree's have to agree here exactly as they do for a drop: an added declaration that the
            # tree does not spell would be a record whose class text does not carry it.
            problems.append("%s: the tree's text and the derived text differ; an add inserts exactly one declaration"
                            % cls_name)
            continue
        # `candidates` reports both declaration shapes (`strict` and `loose`) for one declaration, so the
        # question is how many *positions* the text names, not how many rows: a name declared twice is refused
        # and a name declared once is one position whatever shape spelled it.
        cands = hr.candidates(hr.compiler_text(new_text), fname)
        spots = sorted({pos for _kind, pos in cands})
        spans = hr.state_spans(new_text)
        if len(spots) == 1:
            textpos = spots[0]
        elif state is None:
            problems.append("%s.%s: the text names %d positions for the new declaration; name its state as "
                            "CLASS.STATE.FUNCTION" % (pname, cls_name, len(spots)))
            continue
        else:
            here = [p for p in spots if hr.state_of(spans, p).lower() == state.lower()]
            if len(here) != 1:
                problems.append("%s.%s: the text names %d position(s) in state %r for the new declaration"
                                % (pname, cls_name, len(here), state))
                continue
            textpos = here[0]
        decl_state = state if state is not None else hr.state_of(spans, textpos)
        if state is not None and hr.state_of(spans, textpos).lower() != state.lower():
            problems.append("%s.%s: the declaration at %d is not inside state %r"
                            % (pname, cls_name, textpos, state))
            continue
        # The owner is the export the new record's `Outer` names: the class, or the `State` export the declaration
        # sits in. A state declaration's record has `Outer` = the state, and its `Super`, member chain and pair are
        # the state's (a state front is `[0][Super][Next][0][Children][Name]`, slot 4 its children's head).
        if decl_state:
            owner = next((e for e in pkg.exports if kinds.get(e["index"] + 1) == "State"
                          and e["outer"] == hit["index"] + 1
                          and pkg.name(e["name"]).lower() == decl_state.lower()), None)
            if owner is None:
                problems.append("%s: the text declares state %r but the package carries no State export of it"
                                % (cls_name, decl_state))
                continue
        else:
            owner = hit
        if any(kinds.get(e["index"] + 1) == "Function" and e["outer"] == owner["index"] + 1
               and pkg.name(e["name"]).lower() == fname.lower() for e in pkg.exports):
            problems.append("%s already exports a Function %r%s"
                            % (cls_name, fname, " in state %r" % decl_state if decl_state else ""))
            continue
        line = hr.line_of(new_text, textpos)
        body = bodies.get((pname.lower(), cls_name.lower(), decl_state.lower(), fname.lower()))
        if body is None:
            if body_given is None:
                problems.append("%s.%s: the emitter's output carries no body for a declaration the corpus does not "
                                "have" % (cls_name, fname))
                st["add_no_body"] += 1
                continue
            body = body_given
            st["add_given_body"] += 1
        name_index = next((i for i in range(len(pkg.names or [])) if pkg.name(i).lower() == fname.lower()), None)
        name_added = 0
        if name_index is None:
            # A name the table does not carry is one entry **appended** at its end: name indices are positions, so
            # nothing after the new one moves and the entry costs only its own bytes. The flags word is the package's
            # own modal word (measured over 37,094 names, `inventory/name_flags.csv`).
            name_index = len(pkg.names)
            pkg.names.append((fname, NAME_FLAGS if name_flags is None else name_flags))
            st["add_names"] += 1
            name_added = 1
        try:
            sup = super_reference(pkg, kinds, names, owner, fname, chain=CHAIN, textpos=textpos)
        except ValueError as exc:
            problems.append("%s.%s: %s" % (cls_name, fname, exc))
            continue
        base = pkg.exports[sup - 1] if 0 < sup <= len(pkg.exports) else None
        try:
            flags, flags_how = declaration_flags(pkg, kinds, decl, base, flags_given, owner, fname,
                                                 os.path.dirname(path))
            rec_flags = export_flags(pkg, kinds)
            check_payload_shape(pkg, kinds, names, table)
            wide = wide_size(body, table)
        except (ValueError, sd.Refused, IndexError) as exc:
            problems.append("%s.%s: %s" % (cls_name, fname, exc))
            continue
        chain, head = function_chain(pkg, kinds, names, owner)
        above = [i for i, (_n, tp) in chain.items() if tp > textpos]
        m = min(above, key=lambda i: chain[i][1]) if above else 0
        # The member that linked to this declaration before a drop is known to the drop and passed back (`link`):
        # the chain order is *not* recoverable from text position alone, because a member can be a variable (whose
        # payload carries no text position) -- `PickDestination`'s predecessor is record 162, a property, and the
        # class's head is 162 rather than the declaration.
        link_rec = None
        for _lrec in (link or []):
            owner_name, own_name, kind_want, slot_want = _lrec[:4]
            cand = next((c for c in pkg.exports
                         if pkg.name(c["name"]).lower() == own_name.lower()
                         and pkg.class_name_of(c) == kind_want
                         and (not owner_name or (0 < c["outer"] <= len(pkg.exports)
                                                 and pkg.name(pkg.exports[c["outer"] - 1]["name"]).lower()
                                                 == owner_name.lower()))), None)
            if cand is not None:
                link_rec = (cand, slot_want)
                break
        # The member chain is every member, not only the functions: the record a declaration links to can be one of
        # the class's `var`s (`SGPageBase.InitComponent` links to `TitleBar`, an `ObjectProperty`), so the link the
        # new record takes is the one the member above it carries -- which, after a drop relinked that member to the
        # cut record's own successor, is exactly the successor the shipped table has. Deriving it from text position
        # instead refuses every declaration whose successor is a variable, which is most of a class's last function.
        want_next = (_next_of(pkg, blobs, link_rec[0]) if link_rec is not None and link_rec[1] == 2
                     else (head if link_rec is not None and link_rec[1] != 2 else (chain[m][0] if m else head)))
        if want_next is None:
            problems.append("%s.%s: the link the drop recorded is not a front this reader can read"
                            % (cls_name, fname))
            continue
        # A declaration's parameters and its return value are records of their own (`outer` is the function), so
        # the record the add writes needs its children too -- otherwise the package declares a function whose
        # arguments no record declares, which is the shape `--drop`'s cascade removes and nothing wrote back.
        try:
            ret_type, params, locals_ = signature_of(decl)
        except ValueError as exc:
            problems.append("%s.%s: %s" % (cls_name, fname, exc))
            continue
        if locals_:
            # A `local` is a record of its own and the writer now builds it (2026-12-01): the chain is the
            # parameters, then `ReturnValue`, then the locals in declaration order, its word is the type's own with
            # no Parm bit, and `ArrayDim` is the `[n]` the name carries -- `inventory/local_records.csv` scores all
            # four rules over the corpus (`tools/uscript-locals.py`). The refusal this replaces wrote a function
            # whose body had a variable no record declared, which is why a declaration with a local could not be
            # added at all.
            st["add_locals"] += len(locals_)
        kids = []
        bad = None
        for pmods, ptype, arg_name, pdim in params:
            kind_k, ref_type = property_kind(ptype, pkg, kinds)
            word = type_word(kind_k, ref_type)
            if word is None:
                bad = "%s.%s: the census carries two flag words for %r" % (cls_name, arg_name, ref_type)
                break
            dim = resolve_dim(pdim, new_text)
            if dim is None:
                bad = "%s.%s: the dimension [%s] is not a number and the class declares no const for it" \
                      % (cls_name, arg_name, pdim)
                break
            kflags = param_flags(word, pmods)
            kids.append((arg_name, kind_k, ref_type, kflags, dim))
        if bad is None and ret_type:
            kind_k, ref_type = property_kind(ret_type, pkg, kinds)
            word = type_word(kind_k, ref_type)
            if word is None:
                bad = "%s.ReturnValue: the census carries two flag words for %r" % (cls_name, ref_type)
            else:
                kids.append(("ReturnValue", kind_k, ref_type, return_flags(word), 1))
        for ltype, lname, ldim in (locals_ if bad is None else ()):
            kind_k, ref_type = property_kind(ltype, pkg, kinds)
            word = type_word(kind_k, ref_type)
            if word is None:
                bad = "%s.%s: the census carries two flag words for %r" % (cls_name, lname, ref_type)
                break
            dim = resolve_dim(ldim, new_text)
            if dim is None:
                bad = "%s.%s: the dimension [%s] is not a number and the class declares no const for it" \
                      % (cls_name, lname, ldim)
                break
            kids.append((lname, kind_k, ref_type, word, dim))
        if bad:
            problems.append(bad)
            continue
        new_index = len(pkg.exports)
        kid_index = [new_index + 2 + i for i in range(len(kids))]
        payload = function_payload([0, sup, want_next, 0, kid_index[0] if kid_index else 0, name_index],
                                   line, textpos, wide, body, flags)
        func_class = next((-(i + 1) for i, imp in enumerate(pkg.imports)
                           if pkg.name(imp["name"]) == "Function"), None)
        if func_class is None:
            problems.append("%s: the imports name no Function class" % pname)
            continue
        # The link the new record takes is the one the *member before it* carries, and a member chain names each
        # node once -- so the record whose `Next` is the new record's successor is that member. Reading it off the
        # text position instead finds the wrong one whenever the predecessor is not a function (`PickDestination`'s
        # is record 162, a property), and a class head is not a predecessor either.
        if link_rec is not None:
            link_owner, slot = link_rec
        else:
            link_owner = next((c for c in pkg.exports if c is not owner and _next_of(pkg, blobs, c) == want_next),
                              None)
        if link_owner is not None:
            slot = link_rec[1] if link_rec is not None else 2
        else:
            link_owner = owner
            # The owner's own `Children` slot: a `Class` front is `[Super][0][ScriptText][Children][Name]` (3), a
            # `State` front is `[0][Super][Next][0][Children][Name]` (4). Reading slot 3 on a state would write the
            # new record's number over the state's zero slot and leave its real children head pointing elsewhere.
            slot = 3 if pkg.class_name_of(owner) == "Class" else 4
        if _next_of(pkg, blobs, link_owner) != want_next and slot in (2,):
            problems.append("%s.%s: no member links to %r, the successor the text implies" % (cls_name, fname,
                                                                                             want_next))
            continue
        blobs[link_owner["index"]] = set_front(blobs[link_owner["index"]], link_owner["name"],
                                               {slot: new_index + 1}, front_len(pkg, link_owner))
        # A front's width follows the value it holds, so the body walk has to re-locate this payload before it reads
        # the size dword -- the same rule the dict's own remap path states.
        st.setdefault("fronts_touched", set()).add(link_owner["index"])
        st["add_rows"] = st.get("add_rows", 0) + 1
        pkg.exports.append({"index": new_index, "class": func_class, "super": sup,
                            "outer": owner["index"] + 1, "name": name_index, "flags": rec_flags,
                            "size": len(payload), "offset": max(e["offset"] + e["size"] for e in pkg.exports)})
        blobs[new_index] = payload
        written[new_index] = body
        if new_texts is None:
            new_texts = {}
        new_texts[cls_name.lower()] = new_text
        # A class the text-dir pass already wrote was counted there against the *shipped* text; counting it
        # again here reported two changed texts for a one-class add (`texts_changed` 2 on the `DoStateThing`
        # build, measured 2026-12-15). Only an add whose text the tree did not carry counts here.
        if kid["index"] not in text_written:
            st["texts"] += 1
            if new_text != old:
                st["texts_changed"] += 1
                if len(text_payload(raw, new_text)) != len(raw):
                    st["texts_resized"] += 1
        blobs[kid["index"]] = text_payload(raw, new_text)
        text_written[kid["index"]] = new_text
        for i, (kname, kkind, ktype, kflags, kdim) in enumerate(kids):
            kcls = record_class(pkg, kkind)
            if kcls is None:
                problems.append("%s: the imports name no %s" % (pname, kkind))
                break
            kname_index = next((j for j in range(len(pkg.names)) if pkg.name(j).lower() == kname.lower()), None)
            if kname_index is None:
                kname_index = len(pkg.names)
                pkg.names.append((kname, NAME_FLAGS if name_flags is None else name_flags))
                st["add_names"] += 1
            kref = resolve_or_import(pkg, kinds, ktype) if ktype else 0
            kmeta = type_reference(pkg, kinds, "Class") if kkind == "ClassProperty" else 0
            knext = kid_index[i + 1] if i + 1 < len(kid_index) else 0
            kpayload = property_payload(knext, kflags, kref, kdim, kmeta, kkind)
            kidx = kid_index[i] - 1
            st["add_rows"] = st.get("add_rows", 0) + 1
            pkg.exports.append({"index": kidx, "class": kcls, "super": 0, "outer": new_index + 1,
                                "name": kname_index, "flags": rec_flags, "size": len(kpayload),
                                "offset": max(e["offset"] + e["size"] for e in pkg.exports)})
            blobs[kidx] = kpayload
            st["add_children"] += 1
        # A record that overrode this declaration when the drop took it now overrides the *ancestor* (the drop's
        # remap), so the add has to put those links back: a `Function` of the same name whose `super` is the same
        # ancestor and whose class derives from the class being added to is an override of this declaration.
        # A record that overrode this declaration before a drop now overrides the *ancestor* (the drop's remap), and
        # only the drop knows which records those were: this build does not link every same-named declaration to its
        # base (`FishSchool.PickDestination` carries `Super` 0 while `Bird.PickDestination` carries 70), so reading
        # the override set off the table would repoint a declaration that never pointed here. `repare` is that set,
        # as export numbers in the table the add is editing.
        want_over = {(c.lower(), f.lower()) for c, f in (repare or [])}
        if want_over:
            for x in pkg.exports:
                if x["index"] + 1 == new_index + 1 or kinds.get(x["index"] + 1) != "Function":
                    continue
                outer = pkg.exports[x["outer"] - 1] if 0 < x["outer"] <= len(pkg.exports) else None
                # An override can live in a `State` (the class's `Wandering`/`Circling` states override the
                # class's declaration), so the owner the drop recorded is the state's export, not the class's.
                if outer is None or kinds.get(outer["index"] + 1) not in ("Class", "State"):
                    continue
                if (pkg.name(outer["name"]).lower(), pkg.name(x["name"]).lower()) not in want_over:
                    continue
                x["super"] = new_index + 1
                blobs[x["index"]] = set_front(blobs[x["index"]], x["name"], {1: new_index + 1},
                                              front_len(pkg, x))
                # The front's width can change with the value it now holds, so the body walk has to re-locate this
                # payload before it reads the size dword twelve bytes past the name.
                st.setdefault("fronts_touched", set()).add(x["index"])
                st["overrides_repointed"] += 1
        added[new_index] = (cls_name, fname, len(old), len(new_text), line, textpos, sup, want_next, flags,
                            flags_how, name_index, name_added, decl_state or "")
        st["added"] += 1
    if added:
        st["exports_after"] = len(pkg.exports)
    if problems:
        # A table edit that refused *after* it had already touched the table -- a cut that could not relink a front,
        # an add with no anchor -- leaves `pkg.exports` moved. Walking the payloads over the surviving records with
        # the pre-edit `kinds`/`names` maps then reads every later record as someone else's, which surfaced as a
        # dozen `no emitted body for .Foo (class)` lines naming the symptom and not the refusal.
        st["problems"] = problems[:6]
        return None, st

    mod_cache = {}
    for e in pkg.exports:
        idx = e["index"]
        kind = kinds.get(idx + 1)
        if kind != "Function" or e["outer"] <= 0:
            continue
        if idx in added:
            # A declaration this run wrote has no emitted body: its payload is the one built above (`written`).
            st["functions"] += 1
            st["given"] += 1
            continue
        st["functions"] += 1
        status, old_body, start, end, name_end, _front = sd.locate(e, pkg.data)
        is_relay = False
        is_symbol = False
        if status != "ok" or old_body is None or name_end is None:
            # `locate()` answers the 673 scriptless natives and the 112 operator declarations by their own
            # shape: a native's body is the relay (one `NativeParm` per parameter), and an operator declaration's
            # six-value front's sixth value names the **symbol** (`==`) rather than the export's composed record
            # name (`EqualEqual_IntInt`). `place_payload()` places both; the relay rule below writes the 110
            # native operator bodies, and the class-text pair rule places the composed name through
            # `header-run.py`'s operator shape, while the two scripted `==` bodies are the emitter's
            # (`uscript-emit.py` composes the same name through `native-operators.py`).
            placed = None
            if status != "ok" and not (st.get("dropped_set") or added):
                placed = sd.place_payload(e, pkg.data)
            if placed is not None:
                old_body, start, end, name_end = placed["body"], placed["start"], placed["end"], placed["name_end"]
                status = "placed"
                is_symbol = bool(placed.get("symbol_front"))
            else:
                # A carried payload keeps its body, but its class-text pair still moves with an edit or a table
                # cut that shifted the text: `--drop` disables `place_payload`, so the 28 scriptless `Function`
                # payloads of a package were carried with the old text position (`IpDrv`'s `Stop` /
                # `LaunchAutoUpdate` after an add/remove round trip, docs/COMPILE.md). Read the front off the
                # current blob (a renumber may have rewritten it) and write the pair derived from the new text.
                if texts and e["index"] in blobs:
                    c2 = sd.owner_class(pkg.exports, kinds, names, e["outer"])
                    c2k = (st.get("class_name_alias") or {}).get(c2.lower(), c2)
                    o2 = pkg.exports[e["outer"] - 1]
                    s2 = pkg.name(o2["name"]) if pkg.class_name_of(o2) == "State" else ""
                    f2 = pkg.name(e["name"])
                    ot = texts.get(c2k, ("", 0))[0]
                    nt = (new_texts.get(c2k.lower(), ot) if new_texts is not None
                          else shifted.get(c2k, (ot, ot))[1])
                    if nt != ot:
                        pay = blobs[e["index"]]
                        _lc, _b2, _s2, _e3, ne, fr = sd.locate(
                            {"offset": 0, "size": len(pay), "name": e["name"]}, pay)
                        if len(fr) == 6 and ne:
                            cnw = hr.candidates(hr.compiler_text(nt), f2)
                            pos2, _rule2 = (hr.derive(nt, f2, s2, None, None, scripted=True, cands=cnw)
                                            if cnw else (None, "none"))
                            if pos2 is not None:
                                nw1, nw2 = hr.line_of(nt, pos2), pos2
                                if (nw1, nw2) != pair_at(pay, ne):
                                    blobs[e["index"]] = set_pair(pay, ne, nw1, nw2)
                                    st["carried_pairs_moved"] = st.get("carried_pairs_moved", 0) + 1
                st["carried:" + str(status)] += 1
                st["carried"] += 1
                continue
        cls = sd.owner_class(pkg.exports, kinds, names, e["outer"])
        alias_cls = (st.get("class_name_alias") or {}).get(cls.lower(), cls)
        outer = pkg.exports[e["outer"] - 1]
        state = pkg.name(outer["name"]) if pkg.class_name_of(outer) == "State" else ""
        fname = pkg.name(e["name"])
        key = (pname.lower(), alias_cls.lower(), state.lower(), fname.lower())
        if key in conflicts:
            problems.append("two bodies for %s.%s (%s)" % (cls, fname, state or "class"))
            continue
        body = bodies.get(key)
        if body is None and status == "placed":
            # A native relay is a compiler rule, not a body the emitter walks: one NativeParm per
            # parameter, read off the export's own Children chain (`relay_body`). A placed payload whose body is
            # not that relay (the two scripted `==` operator bodies of `Engine.MaplistRecord`) is the emitter's
            # and answers `carried:operator-script` only when the emit run did not supply it.
            relay = sd.relay_body(pkg, e)
            if relay is not None and relay == old_body:
                body, is_relay = relay, True
                st["relays"] += 1
            else:
                st["carried:operator-script"] += 1
                st["carried"] += 1
                continue
        if body is None:
            # The emitter's own reason for having no body here (`res/residue.csv`): a base change that
            # drops an ancestor leaves a descendant body comparing/concatenating an unknown type, and the
            # bare symptom read as a missing body (measured 2026-12-21).
            why = _RESIDUE_REASONS.get((pname.lower(), cls.lower(), state.lower(), fname.lower()), "")
            problems.append("no emitted body for %s.%s (%s)%s"
                            % (cls, fname, state or "class", (" -- " + why) if why else ""))
            st["missing"] += 1
            continue
        if st.get("dropped_set") and not st.get("relax_gone"):
            # A drop moves every record after the cut down by one, and a body names a record through the compact
            # indices of its object-reference operands: `1c 05` is export 5, `01 6a` is a property record. The
            # front of the payload was rewritten by `renumber_after_removal`; the script it carries has to be
            # rewritten too, or every surviving body still names the record that used to sit at that number
            # (`docs/COMPILE.md`). A reference to the removed record itself is refused -- except a `Super.F()`
            # call in a body that overrode the dropped declaration: that override's `super` now names the
            # removed record's own parent (`super_remap_values`), so its call moves to the same record instead of
            # dangling (SGPageBase.InitComponent's 23 overrides each call `Super.InitComponent()`).
            gones = set(st["dropped_set"])
            overrides = {(c.lower(), f.lower()) for c, f in (st.get("override_keys") or [])}
            replacements = st.get("super_remap_values") or {}
            _is_override = (cls.lower(), fname.lower()) in overrides

            def _shift_body_ref(v, gones=gones, _is_override=_is_override, replacements=replacements):
                if v in gones:
                    if _is_override and v in replacements and replacements[v]:
                        return replacements[v], None
                    if relax_gone:
                        # A round trip re-adds the declaration it cut, so the intermediate dropped file keeps a
                        # caller reference for the add step to restore; the intermediate is not a shippable
                        # package and `verify_ref_identity` skips these operands under the same flag.
                        return v, None
                    return v, "a body operand still names the removed export %d" % v
                if v > 0:
                    return v - sum(1 for g in gones if g < v), None
                return v, None

            body, _moved_refs, _ref_problems = sd.rewrite_refs(body, table, _shift_body_ref)
            if _ref_problems:
                problems.extend("%s.%s: %s" % (cls, fname, p) for p in _ref_problems[:2])
                continue
            st["body_refs_moved"] += _moved_refs
            st["body_refs_scan"] += 1
        if keep_sizes and not is_relay:
            fitted, pad_bytes, why = fit_body_size(body, len(old_body))
            if why:
                problems.append("%s.%s: %s" % (cls, fname, why))
                continue
            if pad_bytes:
                st["bodies_padded"] += 1
                st["bodies_padded_bytes"] += pad_bytes
            body = fitted
        payload = blobs[idx]
        if idx in (st.get("fronts_touched") or ()):
            # This payload's front was rewritten by the table edit (a relinked `Next`, a remapped `Super`), and a
            # compact index changes width: the name's offset -- and the size dword twelve bytes past it -- moves
            # with the front. Reading the shipped payload's `name_end` here is what made two remapped bodies report
            # `the shipped size dword is 452984832, the rule says 10`, a header read four bytes off.
            status, old_body, start, end, name_end, _front = sd.locate(
                {"offset": 0, "size": len(payload), "name": e["name"]}, payload)
            if status != "ok":
                problems.append("%s.%s: the rewritten payload's front reads %s" % (cls, fname, status))
                continue
        try:
            shipped_field = struct.unpack_from("<I", payload, name_end + 12)[0]
            predicted = wide_size(old_body, table)
            want = wide_size(body, table)
        except (sd.Refused, IndexError, struct.error) as exc:
            problems.append("%s.%s: the script does not walk (%s)" % (cls, fname, exc))
            continue
        if shipped_field != predicted:
            # Nothing to write that would be a rule rather than a guess: carry the payment's own payload.
            problems.append("%s.%s: the shipped size dword is %d, the rule says %d"
                            % (cls, fname, shipped_field, predicted))
            st["field_refused"] += 1
            continue
        new_payload = bytearray(payload[:start] + body + payload[end:])
        struct.pack_into("<I", new_payload, name_end + 12, want)
        if texts and (shifted or refresh_pairs or new_texts is not None):
            old_text = texts.get(alias_cls, ("", 0))[0]
            if new_texts is not None:
                # The tree's text is the class's source whether or not it changed; `shifted` is the stand-in and
                # the two never apply to one class (the text-dir block refuses that).
                new_text = new_texts.get(alias_cls.lower(), old_text)
            else:
                new_text = shifted.get(alias_cls, (old_text, old_text))[1]
            text_moved = new_text != old_text
            if text_moved and new_text:
                mk = ("mods", cls)
                if mk not in mod_cache:
                    mod_cache[mk] = (decl_modifier_map(old_text), decl_modifier_map(new_text))
                om, nm = mod_cache[mk]
                dk = (state.lower(), fname.lower())
                mods_changed = dk in om and dk in nm and tuple(sorted(om[dk][1])) != tuple(sorted(nm[dk][1]))
                # A declaration's modifier words are a `FunctionFlags` rule and so is its Net/NetReliable
                # pair (0x40/0x80): the class's `replication { }` entry naming the function, read from the
                # text (own class, else the nearest ancestor, across a package boundary; the pair alone is
                # scored on every function of the 152 classes with a block in `inventory/replication_blocks.csv`,
                # 5,247 of 5,247). A word the rule does not reproduce refuses the edit rather than writing on
                # top of it. The word sits at `end-4` (7-byte tail) or `end-6` (a Net function's 9-byte tail,
                # `RepOffset` after it): reading `end-4` for a Net function read the wrong half (247 rows).
                rk = ("rep", cls)
                if rk not in mod_cache:
                    mod_cache[rk] = (urep.entry_names(ffr.live_text(old_text)),
                                     urep.entry_names(ffr.live_text(new_text)))
                eo, en = mod_cache[rk]
                rep_changed = dk in om and dk in nm and eo.get(fname.lower()) != en.get(fname.lower())
                if dk in om and dk in nm and (mods_changed or rep_changed):
                    foff = urep.flags_offset_from_end(payload)
                    ship = struct.unpack_from("<I", new_payload, len(new_payload) - foff)[0]
                    net_flip = False
                    rep_val = None
                    if rep_changed:
                        ce = next((x for x in pkg.exports if kinds.get(x["index"] + 1) == "Class"
                                   and pkg.name(x["name"]).lower() == cls.lower()), None)
                        directory = os.path.dirname(getattr(pkg, "path", "") or path or "")
                        rep_old = ffr.replication_bits(pkg, ce, fname, directory, text=old_text)[0]
                        rep_new = ffr.replication_bits(pkg, ce, fname, directory, text=new_text)[0]
                        if (rep_old ^ rep_new) & 0x40:
                            # A Net function carries a `RepOffset` u16 after its FunctionFlags word and a
                            # non-Net one does not: the flip changes the tail by two bytes. The value is the
                            # expanded offset of the condition expression that `replication { }` entry names,
                            # in the class's own Script (`docs/UNKNOWNS.md` U67); the class Script is written
                            # from the emitter's stream when the edit changed a condition or the entry list
                            # (`apply_class_script_edits`), so the offset is the compiled one when present.
                            net_flip = True
                            if keep_sizes:
                                problems.append("%s.%s: the edit %s the function's Net bit, which %s the "
                                                "`RepOffset` word and changes the payload by two bytes; "
                                                "--keep-payload-sizes holds every payload's size "
                                                "(docs/L1_READINESS.md)"
                                                % (cls, fname, "sets" if rep_new & 0x40 else "clears",
                                                   "adds" if rep_new & 0x40 else "drops"))
                                continue
                            cstarts = compiled_class_starts(pkg, cls)
                            cprob = urep.condition_problem(ffr.live_text(old_text), ffr.live_text(new_text))
                            if cprob and cstarts is None:
                                problems.append("%s.%s: %s" % (cls, fname, cprob))
                                continue
                            if ce is None:
                                problems.append("%s.%s: the class's Class export does not read; the RepOffset "
                                                "is refused" % (cls, fname))
                                continue
                            if rep_new & 0x40 and ancestor_declares(pkg, ce, fname, directory):
                                # An override carries 0xffff: the consumer walks `Super` to the base declaration,
                                # which carries the condition offset (26 of the 26 shipped overrides,
                                # `inventory/rep_conditions.csv` `ffff_override`), so a Net flip on an override
                                # writes the sentinel rather than a condition start of its own class.
                                rep_val = 0xFFFF
                            elif rep_new & 0x40:
                                starts = cstarts if cstarts is not None else class_script_starts(pkg, ce, cls)
                                ifs = [en_ for en_ in urep.block_entries(ffr.live_text(new_text)) if en_["has_if"]]
                                hits = [k for k, en_ in enumerate(ifs) if fname.lower() in en_["names"]]
                                if starts is None:
                                    problems.append("%s.%s: the class's Script is not located "
                                                    "(inventory/class_record_chain.csv), so the RepOffset of "
                                                    "its new replication entry has no value; refused"
                                                    % (cls, fname))
                                    continue
                                if len(hits) != 1 or hits[0] >= len(starts):
                                    problems.append("%s.%s: the new `replication { }` entry naming it does not "
                                                    "resolve to one condition offset (%d hit(s), %d condition(s)); "
                                                    "refused" % (cls, fname, len(hits), len(starts)))
                                    continue
                                rep_val = starts[hits[0]]
                    else:
                        rep_old = rep_new = ship & 0xC0
                    want_old = ffr.declaration_word(list(om[dk][1]), om[dk][0], om[dk][2], rep_old)
                    want_new = ffr.declaration_word(list(nm[dk][1]), nm[dk][0], nm[dk][2], rep_new)
                    if want_old != ship:
                        problems.append("%s.%s: the shipped FunctionFlags word 0x%08x does not follow its "
                                        "declaration (the rule reads 0x%08x); the flags edit is refused "
                                        "rather than written on top of it"
                                        % (cls, fname, ship, want_old))
                        continue
                    if want_new != ship:
                        if net_flip:
                            if want_new & 0x40:
                                new_payload = new_payload + struct.pack("<H", rep_val & 0xFFFF)
                                struct.pack_into("<I", new_payload, len(new_payload) - 6,
                                                 want_new & 0xFFFFFFFF)
                            else:
                                struct.pack_into("<I", new_payload, len(new_payload) - 6,
                                                 want_new & 0xFFFFFFFF)
                                new_payload = new_payload[:-2]
                            st["net_flips"] = st.get("net_flips", 0) + 1
                            st["resized"] = st.get("resized", 0) + 1
                        else:
                            struct.pack_into("<I", new_payload, len(new_payload) - foff,
                                             want_new & 0xFFFFFFFF)
                        st["flags_words"] = st.get("flags_words", 0) + 1
            w1, w2 = pair_at(payload, name_end)
            cands_old = hr.candidates(hr.compiler_text(old_text), fname) if old_text else []
            if not cands_old:
                st["pairs_absent"] += 1
            else:
                # The pair is a position in the class text, so an edit asks the **text** where the declaration now
                # sits rather than carrying an index through the old candidate list: `hr.derive` names the position
                # from the declaration's own state and the shape that offered it, with no shipped value at all --
                # the corpus derives 11,687 of 11,687 anchored rows from the text the compiler parsed (and the
                # 112 operator declarations by their composed record name, `header-run.py`'s operator shape)
                # (`docs/L1_READINESS.md`), so a text the rule cannot place is refused instead of read off the old
                # payload. That is what makes an edit which adds a second declaration of the name -- a state
                # override -- a position instead of a refusal, and it leaves `pairs_refused` meaning the text no
                # longer declares the name once or names it ambiguously.
                cands_new = hr.candidates(hr.compiler_text(new_text), fname) if new_text else []
                pos, rule = (hr.derive(new_text, fname, state, None, None, scripted=True, cands=cands_new)
                             if cands_new else (None, "none"))
                if pos is None:
                    st["pairs_refused"] += 1
                else:
                    st.setdefault("pairs_rules", collections.Counter())[rule] += 1
                    new_w1, new_w2 = hr.line_of(new_text, pos), pos
                    if text_moved:
                        st["pairs_shifted"] += 1
                        delta = (new_w1 - w1, new_w2 - w2)
                        whole = (new_text.count("\n") - old_text.count("\n"), len(new_text) - len(old_text))
                        if delta == (0, 0):
                            # An edit after this declaration leaves its position alone -- most pairs in a class
                            # whose text changed, since an edit touches one function's body.
                            st["pairs_unmoved"] += 1
                        elif delta == whole:
                            st["pairs_moved_exactly"] += 1
                        else:
                            st["pairs_moved_oddly"] += 1
                    elif (new_w1, new_w2) == (w1, w2):
                        st["pairs_exact"] += 1
                    else:
                        # The rule disagrees with the shipped pair on this row (UNKNOWNS U46's residue). The text
                        # did not change, so the shipped pair is the truth and is left alone rather than "fixed".
                        st["pairs_differ"] += 1
                    if text_moved or (new_w1, new_w2) == (w1, w2):
                        new_payload = set_pair(new_payload, name_end, new_w1, new_w2)
        if old_body is not None and body != old_body:
            # A text edit whose compiled body differs from the shipped bytes (a call site moved with a
            # signature change, a statement rewritten) legitimately changes its reference operands; the
            # drop's ref-identity check compares surviving bodies against the shipped ones and has to skip it.
            st.setdefault("body_edited_funcs", set()).add(
                (cls.lower(), (state or "").lower(), fname.lower()))
        blobs[idx] = bytes(new_payload)
        written[idx] = body
        shipped[idx] = payload
        if not is_relay:
            st["emitted"] += 1
            if is_symbol:
                # An operator declaration whose body the emitter compiled (the front names its symbol, so the
                # relay rule is not what it needs): a subset of `emitted`, counted so `package-carried.py` can
                # split the census's `operator` status into relayed and scripted bodies.
                st["operator_bodies"] += 1

    # A `State` export's payload carries its own class-text pair too: `(0, Line, TextPos, ScriptStorageSize)` after
    # its six-value front, the same layout a `Function` payload has (`pair_at` reads `name_end + 4` and `+ 8`). The
    # position is where the state's own label code begins (the first label or statement after the declarations at
    # the state's own scope, or its closing brace when there are none), so a class-text edit moves it exactly as a
    # Function's pair moves; before this the writer left every State pair at its shipped value (`docs/UNKNOWNS.md`
    # U59: 553 of 553 derive from the text).
    if texts and (shifted or refresh_pairs or new_texts is not None):
        for e in pkg.exports:
            idx = e["index"]
            if kinds.get(idx + 1) != "State":
                continue
            outer = pkg.exports[e["outer"] - 1] if 0 < e["outer"] <= len(pkg.exports) else None
            if outer is None or kinds.get(outer["index"] + 1) != "Class":
                continue
            cls = pkg.name(outer["name"])
            cls_k = (st.get("class_name_alias") or {}).get(cls.lower(), cls)
            state = pkg.name(e["name"])
            payload = blobs[idx]
            try:
                _vals, name_end = front_at(payload, e["name"], nfront=6)
                w1, w2 = pair_at(payload, name_end)
            except (ValueError, IndexError, struct.error) as exc:
                problems.append("%s.%s: the State payload's front reads %s" % (cls, state, exc))
                continue
            old_text = texts.get(cls_k, ("", 0))[0]
            if new_texts is not None:
                new_text = new_texts.get(cls_k.lower(), old_text)
            else:
                new_text = shifted.get(cls_k, (old_text, old_text))[1]
            text_moved = new_text != old_text
            pos, rule = hr.state_derive(new_text, state) if new_text else (None, "none")
            if pos is None:
                st["state_pairs_absent"] += 1
                continue
            st.setdefault("state_pairs_rules", collections.Counter())[rule] += 1
            new_w1, new_w2 = hr.line_of(new_text, pos), pos
            if text_moved:
                st["state_pairs_shifted"] += 1
                delta = (new_w1 - w1, new_w2 - w2)
                whole = (new_text.count("\n") - old_text.count("\n"), len(new_text) - len(old_text))
                if delta == (0, 0):
                    st["state_pairs_unmoved"] += 1
                elif delta == whole:
                    st["state_pairs_moved_exactly"] += 1
                else:
                    st["state_pairs_moved_oddly"] += 1
            elif (new_w1, new_w2) == (w1, w2):
                st["state_pairs_exact"] += 1
            else:
                st["state_pairs_differ"] += 1
            if text_moved or (new_w1, new_w2) == (w1, w2):
                blobs[idx] = set_pair(payload, name_end, new_w1, new_w2)

    # A `State` export's own code (its label code) is written from the emitter's bytes beside its pair: the
    # payload's (0, Line, TextPos, ScriptStorageSize) header dword is the widened script size, the script is
    # replaced whole (marker included) and the 22-byte UState record's LabelTableOffset is set from the same
    # emission. On the shipped tree the emitted script is the shipped one, so the splice is a no-op byte for byte.
    if state_code:
        for e in pkg.exports:
            idx = e["index"]
            if kinds.get(idx + 1) != "State":
                continue
            outer_e = pkg.exports[e["outer"] - 1] if 0 < e["outer"] <= len(pkg.exports) else None
            if outer_e is None or kinds.get(outer_e["index"] + 1) != "Class":
                continue
            cls = pkg.name(outer_e["name"])
            state = pkg.name(e["name"])
            hit = state_code.get((pname[:-2].lower(), cls.lower(), state.lower()))
            if hit is None:
                continue
            script, size, lbl = hit
            payload = blobs[idx]
            try:
                _vals, name_end = front_at(payload, e["name"], nfront=6)
            except (ValueError, IndexError, struct.error) as exc:
                problems.append("%s.%s.%s: the State payload's front reads %s" % (pname, cls, state, exc))
                continue
            if len(payload) < name_end + 16 + 23:
                problems.append("%s.%s.%s: the State payload is shorter than its header" % (pname, cls, state))
                continue
            rec = bytearray(payload[-22:])
            struct.pack_into("<H", rec, 16, lbl if lbl is not None else 0xFFFF)
            new_payload = payload[:name_end + 12] + struct.pack("<I", size) + script + bytes(rec)
            if st.get("dropped_set") and not st.get("relax_gone"):
                gones = set(st["dropped_set"])

                def _shift_state_ref(v, gones=gones):
                    if v in gones:
                        return v, "a State script operand still names the removed export %d" % v
                    if v > 0:
                        return v - sum(1 for g in gones if g < v), None
                    return v, None

                script2, moved_refs, ref_problems = sd.rewrite_refs(script, table, _shift_state_ref)
                if ref_problems:
                    problems.extend("%s.%s.%s: %s" % (pname, cls, state, x) for x in ref_problems[:2])
                    continue
                if moved_refs:
                    st["state_refs_moved"] = st.get("state_refs_moved", 0) + moved_refs
                    new_payload = payload[:name_end + 12] + struct.pack("<I", size) + script2 + bytes(rec)
            if keep_sizes and len(new_payload) != len(payload):
                problems.append("%s.%s.%s: the compiled State script changes the payload size %d -> %d under "
                                "--keep-payload-sizes" % (pname, cls, state, len(payload), len(new_payload)))
                continue
            if len(new_payload) != len(payload):
                st["state_resized"] = st.get("state_resized", 0) + 1
            blobs[idx] = new_payload
            st["state_code"] = st.get("state_code", 0) + 1

    # The closing-group cascade runs before the defaults streams are spliced: a descendant's group whose
    # re-encoded categories or ConfigName change its byte length moves the class payload's tail, and the
    # splice below derives the stream's start from the payload's own tail (`len(payload) - slen`). After
    # the splice this rewrite would shift the stream under the recorded start and the read-back would
    # refuse (`export N does not carry the defaults stream at N`).
    gproblems = apply_group_cascade(pkg, kinds, blobs, st)
    if gproblems:
        problems.extend(gproblems)

    defaults_written = {}
    for e in pkg.exports:
        if kinds.get(e["index"] + 1) != "Class":
            continue
        key = pkg.name(e["name"]).lower()
        if not defaults or key not in defaults:
            continue
        start, slen, stream = defaults[key]
        payload = blobs[e["index"]]
        if slen == 0:
            # A class the locator places no block for carries no defaults stream: its payload is the record
            # only, and the manifest row names `start` at the payload's own end with `shipped_length` 0, so the
            # block the edit compiled is **appended** (`docs/UNKNOWNS.md` U58).
            if start != len(payload) or not stream:
                problems.append("%s: the manifest names a new %d-byte block at %d, the payload is %d"
                                % (pkg.name(e["name"]), len(stream), start, len(payload)))
                continue
        else:
            # A drop above this class's records may have rewritten the class record's own front (its
            # `Children` head and the links the cascade moved), which can change the record's length and so
            # the block's offset: the defaults block is the payload's **tail**, so its current start is the
            # payload length minus the block's length. The manifest's `start` is the shipped offset and is
            # used when the tail does not read as the block (a payload the drop did not move).
            tail = len(payload) - slen
            props, end, why = (ps.read_block(payload[tail:], pkg, False) if tail >= 0
                               else (None, -1, "short"))
            if why == "None" and end == slen:
                start = tail
            else:
                props, end, why = ps.read_block(payload[start:], pkg, False)
            if why != "None" or end != slen:
                problems.append("%s: the manifest names a %d-byte block at %d, the payload reads %s at %d"
                                % (pkg.name(e["name"]), slen, start, why, end))
                continue
        payload = payload[:start] + stream + payload[start + slen:]
        st["defaults"] += 1
        if len(stream) != slen:
            st["defaults_resized"] += 1
        # A drop above this class's references moved their numbers: the compiled stream was produced against the
        # shipped table, so its object references sit in the old numbering exactly like the shipped stream
        # `renumber_after_removal` walked. Shift them here with the same rule, after the splice and before the
        # stream is recorded, so the read-back's name-level comparison sees the new values.
        gones = st.get("gone_set") or []
        if gones:
            props2, _end2, why2 = ps.read_block(payload[start:], pkg, False)
            if why2 != "None":
                problems.append("%s: the compiled defaults stream does not parse (%s)"
                                % (pkg.name(e["name"]), why2))
                continue
            ctx2 = class_defaults_ctx()
            de2, supers2, _decl2, props_meta2, _classes2, _structs2 = ctx2
            meta_of = de2.prop_meta_for(pkg.name(e["name"]), supers2, props_meta2)
            payload, moved, ref_problems = shift_defaults_refs(payload, start, props2, gones, meta_of, ctx2, pkg)
            if ref_problems:
                problems.extend("%s: %s" % (pkg.name(e["name"]), m) for m in ref_problems)
                continue
            if moved:
                st["defaults_renumbered_refs"] = st.get("defaults_renumbered_refs", 0) + moved
        blobs[e["index"]] = payload
        defaults_written[e["index"]] = (start, payload[start:start + len(stream)])

    # A default tag for a property name the shipped table lacks used a pending index -- the writer's
    # append position at the add path above (`tools/uscript-defaults.py`'s `pending.csv`). The append is
    # the writer's own, so check it landed at the index the tag names instead of trusting two tools agree.
    pending_bad = pending_problem(pkg, pending)
    if pending_bad:
        problems.append(pending_bad)

    # A dropped `var` whose class block set it: the spliced stream must no longer carry a tag naming it. The
    # defaults text is compiled from the merged tree with the line cut (`@DROP`), so a stream that still sets
    # the property is a splice of the wrong block, not a package to write green.
    for cl, nm in (st.get("dropped_default_names") or []):
        ce2 = next((x for x in pkg.exports if kinds.get(x["index"] + 1) == "Class"
                    and pkg.name(x["name"]).lower() == cl), None)
        if ce2 is None or not defaults or cl not in defaults:
            problems.append("%s: the dropped `%s` has no defaults stream to verify against" % (pname, nm))
            continue
        dw = defaults_written.get(ce2["index"])
        start2 = dw[0] if dw else defaults[cl][0]
        props3, _end3, why3 = ps.read_block(blobs[ce2["index"]][start2:], pkg, False)
        if why3 != "None":
            problems.append("%s.%s: the spliced defaults stream does not parse after the drop (%s)"
                            % (pname, pkg.name(ce2["name"]), why3))
            continue
        if any((pp.get("name") or "").lower() == nm for pp in props3):
            problems.append("%s.%s: the spliced defaults stream still sets the dropped `%s`"
                            % (pname, pkg.name(ce2["name"]), nm))

    if sub_defaults:
        by_index = {x["index"]: x for x in pkg.exports}

        def container_of(exp):
            cur, seen = exp, set()
            while cur is not None:
                idx = cur["index"]
                if idx in seen:
                    return None
                seen.add(idx)
                if pkg.class_name_of(cur) == "Class":
                    return pkg.name(cur["name"])
                outer = cur.get("outer") or 0
                if outer <= 0:
                    return None
                cur = by_index.get(outer - 1)
            return None

        for e in pkg.exports:
            kind = pkg.class_name_of(e)
            if kind in ("Class", "Function", "State") or kind in PROPERTY_KINDS:
                # A `Class`/`Function`/`State` export is not a subobject, and neither is a property record:
                # a class can carry both a `var` and a default subobject of one name (`GUI.moImageListMap`
                # has the `StrProperty` `MapName` and the `GUILabel` subobject `MapName`), and the manifest
                # key is the pair, so the property record would be read as the subobject and its payload
                # refused ("the payload reads None at 1").
                continue
            owner_cls = container_of(e)
            if owner_cls is None:
                continue
            key = (owner_cls.lower(), pkg.name(e["name"]).lower())
            if key not in sub_defaults:
                continue
            start, slen, stream = sub_defaults[key]
            payload = blobs[e["index"]]
            props, end, why = ps.read_block(payload[start:], pkg, False)
            if why != "None" or end != slen:
                problems.append("%s.%s: the manifest names a %d-byte subobject block at %d, the payload reads "
                                "%s at %d" % (owner_cls, pkg.name(e["name"]), slen, start, why, end))
                continue
            payload = payload[:start] + stream + payload[start + slen:]
            st["sub_defaults"] += 1
            if len(stream) != slen:
                st["sub_defaults_resized"] += 1
            gones = st.get("gone_set") or []
            if gones:
                props2, _end2, why2 = ps.read_block(payload[start:], pkg, False)
                if why2 != "None":
                    problems.append("%s.%s: the compiled subobject stream does not parse (%s)"
                                    % (owner_cls, pkg.name(e["name"]), why2))
                    continue
                ctx2 = class_defaults_ctx()
                de2, supers2, _decl2, props_meta2, _classes2, _structs2 = ctx2
                meta_of = de2.prop_meta_for(kind, supers2, props_meta2)
                payload, moved, ref_problems = shift_defaults_refs(payload, start, props2, gones, meta_of, ctx2, pkg)
                if ref_problems:
                    problems.extend("%s.%s: %s" % (owner_cls, pkg.name(e["name"]), m) for m in ref_problems)
                    continue
                if moved:
                    st["sub_defaults_renumbered_refs"] = st.get("sub_defaults_renumbered_refs", 0) + moved
            blobs[e["index"]] = payload
            defaults_written[e["index"]] = (start, payload[start:start + len(stream)])

    # An inherited class-modifier word's change moves every descendant's ClassFlags expectation across
    # packages (`--flag-cascade-plan`, produced from the same rule). Each row is a class whose shipped dword
    # must still equal the old expectation before it is rewritten to the new one; the row's package is
    # written this run because `tools/build.sh` adds the plan's packages to `--only`.
    if _FLAG_CASCADE:
        cascade_words, cascade_pos = class_flag_tables()
        pkey = os.path.splitext(pname)[0].lower()
        for (cp, cc), (ob, nb) in sorted(_FLAG_CASCADE.items()):
            if cp != pkey:
                continue
            ce = cascade_class_export(pkg, cc, st)
            if ce is None:
                problems.append("%s: the flag cascade names class %s, the package declares none" % (pname, cc))
                continue
            pos = cascade_flags_pos(cascade_pos.get((cp, cc)), st, ce["index"])
            pay = blobs[ce["index"]]
            new_pay, why_c = rewrite_class_flags(pay, pos, ob, nb)
            if why_c:
                problems.append("%s.%s: flag cascade: %s" % (pname, pkg.name(ce["name"]), why_c))
                continue
            if new_pay != pay:
                blobs[ce["index"]] = new_pay
            st["class_flags_cascade"] = st.get("class_flags_cascade", 0) + 1

    # A changed const's descendant mention that is a class-level `var ...[CONST]` dimension (`--const-cascade`
    # `var_dim` row): the mentioner's own text does not change, so its property record is rewritten here from
    # the old resolution to the new one. The ancestor text declaring the const is patched to the new value for
    # the second resolution; a `sig_dim`/`struct_dim` mention never reaches this pass (the plan marks it
    # refused and `_const_admissible` keeps refusing it).
    if _CONST_CASCADE:
        pkey = os.path.splitext(pname)[0].lower()
        for (cp, cc, cn, kind), (_oval, nval) in sorted(_CONST_CASCADE.items()):
            if cp not in (pkey, pkey + ".u") or kind != "var_dim":
                continue
            ce = cascade_class_export(pkg, cc, st)
            if ce is None:
                problems.append("%s: the const cascade names class %s, the package declares none" % (pname, cc))
                continue
            ctext = hr.compiler_text(pkg.script_text(ce) or "")
            anc = ancestor_texts(pkg, ce, os.path.dirname(getattr(pkg, "path", "") or ""))
            patched = [re.sub(r"(?i)\bconst\s+%s\s*=\s*[^;]*;" % re.escape(cn),
                              "const %s = %s;" % (cn, nval), t or "", count=1) for t in anc]
            for d in uv.parse_class_vars(ctext, masked=active_arms(ctext))[0]:
                if not d.get("dim") or not _const_word_re(cn).search(str(d["dim"])):
                    continue
                od = resolve_dim(d["dim"], ctext, anc)
                nd = resolve_dim(d["dim"], ctext, patched)
                if od is None or nd is None or od == nd:
                    problems.append("%s.%s.%s: the const cascade's dimension [%s] resolves %r -> %r"
                                    % (pname, cc, d["name"], d["dim"], od, nd))
                    continue
                rec = next((e for e in pkg.exports
                            if kinds.get(e["index"] + 1) in (PROPERTY_KINDS | {"PointerProperty"})
                            and e["outer"] == ce["index"] + 1
                            and pkg.name(e["name"]).lower() == d["name"].lower()), None)
                if rec is None:
                    problems.append("%s.%s: the text declares `var %s` but the package carries no property "
                                    "record" % (pname, d["name"]))
                    continue
                pay = blobs.get(rec["index"])
                fe = prop_front(pay)[1]
                cur = struct.unpack_from("<i", pay, fe)[0]
                if cur != od:
                    problems.append("%s.%s.%s: the shipped ArrayDim %d does not follow the old resolution %d"
                                    % (pname, cc, d["name"], cur, od))
                    continue
                blobs[rec["index"]] = pay[:fe] + struct.pack("<i", nd) + pay[fe + 4:]
                st["const_cascade_dims"] = st.get("const_cascade_dims", 0) + 1

    if keep_sizes:
        for e in pkg.exports:
            idx = e["index"]
            if idx in added:
                continue
            pay = blobs.get(idx)
            if pay is not None and len(pay) != e["size"]:
                problems.append(keep_size_message(pname, idx + 1, pkg.name(e["name"]), e["size"], len(pay),
                                                  defaults=idx in defaults_written))
    if at:
        try:
            relocate_records(pkg, blobs, at, st)
        except ValueError as exc:
            problems.append("%s: %s" % (pname, exc))
        # A relocated table is not at the shipped offsets any more, so every payload is a payload the read-back
        # must expect: the whole-file comparison is the round trip's, not this map's. The seeds the layout solve
        # starts from still have to be in **record order** and after the tables, because `region_order` reads which
        # region comes first off them -- zeroing them puts the payloads in front of the name table.
        base = min((e["offset"] for e in pkg.exports if e["size"]), default=0)
        pos = base
        for e in pkg.exports:
            e["offset"] = pos if e["size"] else 0
            pos += e["size"]
        expect_all = True
    else:
        expect_all = False
    if not problems:
        # The prune shifts name indices inside scripts and defaults streams: hand it the writer's
        # recorded bodies so it can refresh them after the shift (`verify` compares read-back to them).
        st["written"] = written
        st["defaults_written"] = defaults_written
        problems.extend(prune_names(pkg, {e["index"] + 1: kinds.get(e["index"] + 1) for e in pkg.exports},
                                     blobs, st, protected=[r[2] for r in (pending or ())],
                                     keep_widths=keep_sizes))
    if problems:
        st["problems"] = problems[:6]
        return None, st
    # What a *table* edit moved: every payload that is not the shipped bytes at its own offset. A middle removal
    # rewrites the fronts of records that were only carried, so the read-back compares against this map rather
    # than against the shipped payload (`verify`'s carried-payload rule would otherwise call a shifted link a
    # change the rebuild was not asked to make).
    expected = {}
    for e in pkg.exports:
        pay = blobs[e["index"]]
        if expect_all or pay != pkg.data[e["offset"]:e["offset"] + e["size"]]:
            expected[e["index"]] = pay
    st["expected"] = expected
    # A drop and an add in one run leave the count where it shipped: the drop recorded the interim count and
    # this test then skipped the update, so the read-back compared the file (net unchanged) to the interim
    # number. Any table edit has to re-record it.
    if st.get("sig_cut") or dropped or added or len(pkg.exports) != export_count0:
        st["exports_after"] = len(pkg.exports)
    built, info = pw.relayout_blobs(pkg, blobs,
                                   counts=({"exports": len(pkg.exports)}
                                           if (dropped or added or st.get("sig_cut")
                                               or len(pkg.exports) != export_count0
                                               or len(pkg.names or []) != name_count0)
                                           else None))
    st["bytes_shipped"] = len(pkg.data)
    st["bytes_rebuilt"] = len(built)
    st["resized"] = info["resized"]
    st["identical"] = 1 if built == pkg.data else 0
    st["sha256"] = hashlib.sha256(built).hexdigest()[:16]
    st["written"] = written
    st["shipped"] = shipped
    st["texts_written"] = text_written
    st["defaults_written"] = defaults_written
    st.dropped_records = dropped
    st.added_records = added
    return built, st


def verify(path, written, shipped, text_written=None, defaults_written=None, expect_exports=None, absent=None,
           expected=None):
    """Re-read the rebuilt file: every written script exact, every other payload the shipped bytes.

    The read-back is the writer's own reader, and the two halves are one test each: a script that does not come
    back means the layout put the payload somewhere the table does not name, and a payload that moved means the
    rebuild changed something it was not asked to change. A `ScriptText` written from the tree is read back the
    same way, through the payload's own length field. `expect_exports`/`absent` are the drop's own two facts: the
    table holds one fewer record, and the name the text no longer declares is no longer an export of its class.
    `expected` is the map a *table* edit moves -- a middle removal rewrites the front of records it only carried,
    so those are compared against what was written rather than against the shipped payload.
    """
    back = Package(path)
    back.read_names()
    back.read_imports()
    back.read_exports()
    problems = []
    text_written = text_written or {}
    defaults_written = defaults_written or {}
    expected = expected or {}
    if expect_exports is not None and len(back.exports) != expect_exports:
        problems.append("%d exports after the rebuild, wrote %d" % (len(back.exports), expect_exports))
    for item in absent or []:
        cls_name, fname = item[0], item[1]
        state = item[2] if len(item) > 2 else None
        b_kinds = {i + 1: back.class_name_of(e) for i, e in enumerate(back.exports)}
        b_names = {i + 1: back.name(e["name"]) for i, e in enumerate(back.exports)}
        cls = next((e for e in back.exports if b_kinds.get(e["index"] + 1) == "Class"
                    and b_names.get(e["index"] + 1, "").lower() == cls_name.lower()), None)
        # The owner the declaration was under: the class itself, or the `State` export of that name (a state
        # declaration's `Outer` is the state, so a by-class-level lookup would never see it as still present).
        owner = cls
        if state and cls is not None:
            owner = next((e for e in back.exports if b_kinds.get(e["index"] + 1) == "State"
                          and e["outer"] == cls["index"] + 1
                          and b_names.get(e["index"] + 1, "").lower() == state.lower()), None)
        vname = var_spec(fname)
        sname = struct_spec(fname)
        ename = enum_spec(fname)
        cname_v = const_spec(fname)
        if cname_v is not None:
            still = [e for e in back.exports if b_kinds.get(e["index"] + 1) == "Const"
                     and cls is not None and e["outer"] == cls["index"] + 1
                     and b_names.get(e["index"] + 1, "").lower() == cname_v.lower()]
        elif vname is not None:
            still = [e for e in back.exports
                     if (b_kinds.get(e["index"] + 1) in PROPERTY_KINDS
                         or b_kinds.get(e["index"] + 1) == "PointerProperty")
                     and cls is not None and e["outer"] == cls["index"] + 1
                     and b_names.get(e["index"] + 1, "").lower() == vname.lower()]
        elif sname is not None:
            still = [e for e in back.exports if b_kinds.get(e["index"] + 1) == "Struct"
                     and cls is not None and e["outer"] == cls["index"] + 1
                     and b_names.get(e["index"] + 1, "").lower() == sname.lower()]
        elif ename is not None:
            still = [e for e in back.exports if b_kinds.get(e["index"] + 1) == "Enum"
                     and cls is not None and e["outer"] == cls["index"] + 1
                     and b_names.get(e["index"] + 1, "").lower() == ename.lower()]
        else:
            still = [e for e in back.exports if b_kinds.get(e["index"] + 1) == "Function"
                     and owner is not None and e["outer"] == owner["index"] + 1
                     and b_names.get(e["index"] + 1, "").lower() == fname.lower()]
        if still:
            problems.append("%s.%s is still an export after the drop" % (cls_name, fname))
    for e in back.exports:
        pay = back.data[e["offset"]:e["offset"] + e["size"]]
        if e["index"] in defaults_written:
            start, stream = defaults_written[e["index"]]
            if pay[start:start + len(stream)] != stream:
                problems.append("export %d does not carry the defaults stream at %d" % (e["index"], start))
                continue
            props, end, why = ps.read_block(pay[start:], back, False)
            if why != "None":
                problems.append("export %d's defaults no longer terminate (%s)" % (e["index"], why))
        elif e["index"] in text_written:
            try:
                got = ue2pkg.text_buffer(pay, "export %d" % e["index"])
            except ValueError as exc:
                problems.append("export %d does not read back as a TextBuffer (%s)" % (e["index"], exc))
            else:
                if got != text_written[e["index"]]:
                    problems.append("export %d reads back %d characters of text, wrote %d"
                                    % (e["index"], len(got), len(text_written[e["index"]])))
        elif e["index"] in written:
            status, script, *_rest = sd.locate(e, back.data)
            if status != "ok":
                placed = sd.place_payload(e, back.data)
                if placed is not None and placed["body"] == written[e["index"]]:
                    status, script = "ok", placed["body"]
            if status != "ok":
                problems.append("export %d does not locate after the rebuild (%s)" % (e["index"], status))
            elif script != written[e["index"]]:
                problems.append("export %d reads back %d bytes, wrote %d"
                                % (e["index"], len(script or b""), len(written[e["index"]])))
        elif e["index"] in expected:
            if pay != expected[e["index"]]:
                problems.append("export %d reads back %d bytes, wrote %d"
                                % (e["index"], len(pay), len(expected[e["index"]])))
        elif e["index"] in shipped and pay != shipped[e["index"]]:
            problems.append("export %d changed but was carried" % e["index"])
    return problems


def _undo_renames(names, renames):
    """Rewrite a written name table back to the shipped spelling for a name-level identity check.

    A class rename is part of the same run as a declaration drop, so the written table carries the new
    spelling while the shipped one carries the old. Both identity checks compare what every record names,
    and a name is the only handle they compare on, so the written table is read back through the run's own
    `{old: new}` map in reverse; a spelling the map does not name stays as the file wrote it, so a wrong
    name is still a mismatch.
    """
    back = {}
    for old_n, new_n in (renames or {}).items():
        back.setdefault(new_n, old_n)
    if not back or not names:
        return
    for i, ent in enumerate(names):
        nm = ent[0] if isinstance(ent, (tuple, list)) else ent
        if nm in back:
            if isinstance(ent, (tuple, list)):
                names[i] = (back[nm],) + tuple(ent[1:])
            else:
                names[i] = back[nm]


def verify_identity(written_path, shipped_path, gone, remaps=None, added=0, changed=None,
                    renames=None):
    """The middle drop's own test: every surviving record names the same object it named before.

    Compares the two tables at *name* level -- each record's own name, its class, its super and its outer,
    resolved through the tables they point into -- with the removed record deleted from the shipped list. An
    index-level comparison would pass on a table that shifted a link into a neighbouring record, which is the one
    way this edit can be wrong while the file still reads. `remaps` is `{old export number: name-level super}` for
    the records that overrode the dropped declaration: their `super` is *expected* to name a different object, and
    the caller's own record of what it should be is what the comparison holds them to.

    `added` is how many records the same run appended (`st["add_rows"]`): an `--add` writes its record and its
    children past the table's end, so a `--drop` and an `--add` in one invocation leaves `added` rows at the tail
    and the surviving prefix must match the shipped list minus `gone` exactly. Reading the two lengths without
    it refused every combined run (`1808 records read back, 1806 survived the drop`, measured 2026-12-15).

    `renames` is `{old: new}` for a class rename in the same run: the written table is read through
    `_undo_renames` first, so a row the rename touched still has to name the same object it named before.
    """
    def resolve(pkg, v):
        return _resolve_ref(pkg, v)

    def rows(path, renames=None):
        pkg = Package(path)
        pkg.read_names()
        if renames:
            _undo_renames(pkg.names, renames)
        pkg.read_imports()
        pkg.read_exports()
        out = []
        for e in pkg.exports:
            outer = "-" if not e["outer"] else "E:" + pkg.name(pkg.exports[e["outer"] - 1]["name"])
            out.append((pkg.name(e["name"]), resolve(pkg, e["class"]), resolve(pkg, e["super"]), outer))
        return out

    before = rows(shipped_path)
    after = rows(written_path, renames)
    return identity_mismatch(before, after, gone, remaps, added, changed)


def identity_mismatch(before, after, gone, remaps=None, added=0, changed=None):
    """`verify_identity`'s comparison over row lists already read: empty when the surviving table is exact.

    Split out so `--check` can drive it with no dump: the added rows sit at the tail (`added` of them), the
    surviving prefix is the shipped list minus `gone` at name level. `changed` is the set of shipped export
    numbers whose row this run rewrote on purpose (a renamed or retyped signature record): its row is not
    compared, but it still occupies its place in the surviving order.
    """
    gones = {gone} if isinstance(gone, int) else set(gone)
    changed = set(changed or ())
    expect = [(i + 1, r) for i, r in enumerate(before) if i + 1 not in gones]
    for k, (old_i, row) in enumerate(expect):
        if remaps and old_i in remaps:
            expect[k] = (old_i, (row[0], row[1], remaps[old_i], row[3]))
    if len(after) != len(expect) + added:
        return ["%d records read back, %d survived the drop%s"
                % (len(after), len(expect), ", %d added" % added if added else "")]
    problems = []
    for i, ((old_i, want), got) in enumerate(zip(expect, after)):
        if old_i in changed:
            continue
        if want != got:
            problems.append("record %d is %s, was %s" % (i + 1, got, want))
    return problems[:4]


def verify_ref_identity(written_path, shipped_path, gone, remaps=None, relax=False, edited_funcs=None,
                        changed_exports=None, renames=None):
    """The middle drop's payload half: every surviving body's object-reference operand names the same object.

    `verify_identity` checks the two *tables* at name level; this checks the `ObjectConst`/`InstanceVariable`/
    `FinalFunction`/... compact indices inside every surviving `Function` script (and the type references after a
    property record's front). Both are resolved through the package's own tables on each side, so a reference
    that moved with the cut but now lands on a neighbouring record is a named failure rather than a silent stale
    index -- the defect this check was written for: a body's bytes were untouched while the table shifted, and the
    written package read back cleanly naming the wrong property at every later record. `renames` is the
    same `{old: new}` map a class rename in the run hands `verify_identity`; the written table is read back
    through `_undo_renames` at load, so every name-level target compares against the shipped spelling.
    """
    def load(path, renames=None):
        pkg = Package(path)
        pkg.read_names()
        if renames:
            _undo_renames(pkg.names, renames)
        pkg.read_imports()
        pkg.read_exports()
        kinds = {i + 1: pkg.class_name_of(e) for i, e in enumerate(pkg.exports)}
        names = {i + 1: pkg.name(e["name"]) for i, e in enumerate(pkg.exports)}
        return pkg, kinds, names

    def funcs(pkg, kinds, names):
        out = {}
        for e in pkg.exports:
            if pkg.class_name_of(e) != "Function" or e["outer"] <= 0:
                continue
            st_, body, *_rest = sd.locate(e, pkg.data)
            if st_ != "ok" or body is None:
                continue
            outer = pkg.exports[e["outer"] - 1]
            state = pkg.name(outer["name"]) if pkg.class_name_of(outer) == "State" else ""
            cls = sd.owner_class(pkg.exports, kinds, names, e["outer"])
            out[(cls.lower(), state.lower(), pkg.name(e["name"]).lower())] = (e, body)
        return out

    table = sd.Table()
    p0, k0, n0 = load(shipped_path)
    p1, k1, n1 = load(written_path, renames)
    gones = {gone} if isinstance(gone, int) else set(gone)
    problems = []

    def target(pkg, kinds, names, v):
        """Name-level identity of a compact record reference: `E:<kind>:<name>` or `I:<class>:<name>`.

        `prop-stream.resolve_ref` prints an import as `class'class_package.name'` (Core'Function.InitComponent'),
        which is the class's package, not the owner, so a reference that legitimately moved from an in-package
        export to an import of the same name (`Super.InitComponent()` after the base declaration was dropped)
        compared unequal. Identity here is the object's own name and its record kind, which an export edit must
        preserve; the owner chain is not compared (a same-named function in another class is what `super` itself
        remaps to, and the body was checked against the same value).
        """
        if v == 0:
            return "None"
        if v > 0:
            return "%s:%s" % (kinds.get(v, "?"), names.get(v, "?"))
        try:
            imp = pkg.imports[-v - 1]
            return "%s:%s" % (pkg.name(imp["class"]), pkg.name(imp["name"]))
        except Exception:                                      # noqa: BLE001
            return "ref:%d" % v

    f0 = funcs(p0, k0, n0)
    f1 = funcs(p1, k1, n1)
    edited_funcs = {tuple(x.lower() for x in k) for k in (edited_funcs or ())}
    changed_exports = set(changed_exports or ())
    checked, operands = 0, 0
    for key, (e0, body0) in sorted(f0.items()):
        if e0["index"] + 1 in gones or key in edited_funcs:
            continue
        if key not in f1:
            problems.append("body %s.%s.%s did not survive the drop" % (key[0], key[1] or "class", key[2]))
            continue
        _e1, body1 = f1[key]
        try:
            sp0 = sd.object_ref_spans(body0, table)
            sp1 = sd.object_ref_spans(body1, table)
        except sd.Refused as exc:
            problems.append("%s.%s: a body no longer walks (%s)" % (key[0], key[2], exc))
            continue
        if len(sp0) != len(sp1):
            problems.append("%s.%s: %d reference operand(s), was %d" % (key[0], key[2], len(sp1), len(sp0)))
            continue
        checked += 1
        for (_a0, _b0, v0, op0), (_a1, _b1, v1, op1) in zip(sp0, sp1):
            if relax and v0 in gones:
                continue
            operands += 1
            if op0 != op1:
                problems.append("%s.%s: operand opcode %02x, was %02x" % (key[0], key[2], op1, op0))
                continue
            t0 = target(p0, k0, n0, v0)
            t1 = target(p1, k1, n1, v1)
            if t0 != t1:
                problems.append("%s.%s: %s operand %d names %s, was %d -> %s"
                                % (key[0], key[2], "ref", v1, t1, v0, t0))
    # Property records: the type reference(s) after `ArrayDim`/`PropertyFlags`/Category (+ the net field), matched
    # by the record's own surviving position (the table's surviving rows are in order on both sides).
    def prop_refs(pkg, kinds, names, e, idx):
        pay = pkg.data[e["offset"]:e["offset"] + e["size"]]
        if not pay:
            return None
        try:
            _v, end = prop_front(pay)
        except Exception:                                      # noqa: BLE001
            return None
        tail = property_tail(pay, end)
        if tail is None:
            return None
        return [target(pkg, kinds, names, v) for _s, v in tail[2]]

    surviving0 = [(i + 1, e) for i, e in enumerate(p0.exports) if i + 1 not in gones]
    for k, (old_i, e0) in enumerate(surviving0):
        kk0 = p0.class_name_of(e0)
        if kk0 not in PROPERTY_KINDS or e0["index"] + 1 >= len(p1.exports) + 1:
            continue
        if old_i in changed_exports:
            continue
        e1 = p1.exports[k]
        r0 = prop_refs(p0, k0, n0, e0, old_i)
        if r0 is None:
            continue
        r1 = prop_refs(p1, k1, n1, e1, k + 1)
        if r0 != r1:
            problems.append("property %s (export %d) type references %s, was %s"
                            % (p0.name(e0["name"]), k + 1, r1, r0))
    # Class defaults streams: every `Object`/`Class` tag and every object-reference array element, located with the
    # same declared-property locator the rewrite uses, must name the same object on both sides.
    ctx = class_defaults_ctx()
    de, _supers, _declared, props_meta, _classes, _structs = ctx

    def defaults_targets(pkg, kinds, names, cls, meta_of):
        exp = None
        for e in pkg.exports:
            if pkg.class_name_of(e) == "Class" and pkg.name(e["name"]) == cls:
                exp = e
                break
        if exp is None:
            return None
        try:
            res = de.block_of(pkg, cls, _supers, _declared)
        except Exception:                                      # noqa: BLE001
            return None
        if not res or res[0] is None:
            return None
        props, start, _trailer = res[0]
        pay = pkg.data[exp["offset"]:exp["offset"] + exp["size"]]
        hits = []
        _walk_defaults_refs(pay, pkg, props, start, hits, ctx, {"defaults_arrays_unread": 0}, meta_of, True)
        return [target(pkg, kinds, names, v) for _off, v in hits]

    defs = 0
    for e0 in p0.exports:
        if p0.class_name_of(e0) != "Class":
            continue
        cls = p0.name(e0["name"])
        if cls not in _supers and cls not in props_meta:
            continue
        try:
            t0 = defaults_targets(p0, k0, n0, cls, de.prop_meta_for(cls, _supers, props_meta))
        except Exception:                                      # noqa: BLE001
            continue
        if not t0:
            continue
        try:
            t1 = defaults_targets(p1, k1, n1, cls, de.prop_meta_for(cls, _supers, props_meta))
        except Exception:                                      # noqa: BLE001
            t1 = None
        if t1 != t0:
            problems.append("%s's defaults stream references %s, was %s" % (cls, t1, t0))
            continue
        defs += len(t0)

    # Subobject payload blocks: the same `Object`/`Class` tags a class's defaults stream carries, in the blocks
    # the loop above never walks (a `GUIButton` default subobject's `cPanel`). Keyed by `export_path` -- the
    # subobject's name under its outer chain, which a drop does not change -- so a block that moved with the
    # table is compared against the same object on both sides. A block the locator does not vouch for is skipped
    # on both sides rather than compared.
    def sub_targets(pkg, kinds, names, e):
        kind = pkg.class_name_of(e)
        if e["size"] > SUBOBJECT_BLOCK_LIMIT:
            return None
        try:
            got, _why = subobject_block(pkg, e, kind, de, _supers, _declared)
        except Exception:                                      # noqa: BLE001
            return None
        if got is None or not got[2]:
            return None
        props, start, _clean = got
        pay = pkg.data[e["offset"]:e["offset"] + e["size"]]
        hits = []
        _walk_defaults_refs(pay, pkg, props, start, hits, ctx, {"defaults_arrays_unread": 0},
                            de.prop_meta_for(kind, _supers, props_meta), True)
        return [target(pkg, kinds, names, v) for _off, v in hits]

    def sub_map(pkg, kinds, names):
        out = {}
        for e in pkg.exports:
            kk = pkg.class_name_of(e)
            if kk in ("Class", "Function", "TextBuffer", "State", "Struct") or kk in PROPERTY_KINDS:
                continue
            t = sub_targets(pkg, kinds, names, e)
            if t is None:
                continue
            out.setdefault(sd.export_path(pkg, e), []).append(t)
        return out

    m0 = sub_map(p0, k0, n0)
    m1 = sub_map(p1, k1, n1)
    subs = subrefs = 0
    for key, lists0 in sorted(m0.items()):
        if key not in m1:
            problems.append("subobject block %s did not survive the drop" % key)
            continue
        if m1[key] != lists0:
            problems.append("subobject %s's payload references %s, was %s" % (key, m1[key], lists0))
            continue
        subs += len(lists0)
        subrefs += sum(len(x) for x in lists0)
    return problems[:4], {"bodies": checked, "operands": operands, "defaults": defs,
                          "subobjects": subs, "sub_refs": subrefs}


def package_paths(args):
    if args.package:
        return [args.package]
    if args.dump:
        paths = [os.path.join(args.dump, f) for f in sorted(os.listdir(args.dump)) if f.lower().endswith(".u")]
        # `--only PKG[,PKG]` is the change loop's half of the walk: an `--edit` touches one package, the emitter
        # was run with `--only` over that package, and the other seventeen are placed from the shipped payloads.
        # A package named here that is absent from the dump is refused rather than skipped, because a filter that
        # matches nothing writes zero packages and exits 0 -- a complete report of an empty corpus.
        if getattr(args, "only", None):
            want = {p.strip().lower() for p in args.only.split(",") if p.strip()}
            want = {p if p.endswith(".u") else p + ".u" for p in want}
            got = {os.path.basename(p).lower() for p in paths}
            missing = want - got
            if missing:
                print("FAIL uscript-package: --only names no package present in the dump: %s"
                      % ", ".join(sorted(missing)))
                return []
            paths = [p for p in paths if os.path.basename(p).lower() in want]
        return paths
    return []


def run(args):
    bodies, conflicts, counts = emit_bodies(args.emit_dir)
    global _RESIDUE_REASONS
    _RESIDUE_REASONS = emit_residue_reasons(args.emit_dir)
    state_codes = emit_state_codes(args.emit_dir)
    class_scripts = emit_class_scripts(args.emit_dir)
    global _FLAG_CASCADE, _GROUP_CASCADE, _RENAME_CASCADE, _CONST_CASCADE, _DECL_EDITS
    _FLAG_CASCADE = load_flag_cascade(getattr(args, "flag_cascade", None)) or None
    _DECL_EDITS = load_decl_edits(getattr(args, "decl_edits", None)) or None
    _GROUP_CASCADE = load_group_cascade(getattr(args, "group_cascade", None)) or None
    _RENAME_CASCADE = load_rename_cascade(getattr(args, "rename_cascade", None)) or None
    _CONST_CASCADE = load_const_cascade(getattr(args, "const_cascade", None)) or None
    if counts.get("bad-hex"):
        print("FAIL uscript-package: %d row(s) in the emitter's output are not hex" % counts["bad-hex"])
        return 1
    paths = package_paths(args)
    if not paths:
        if getattr(args, "only", None) and args.dump:
            return 2  # package_paths already named the missing package(s)
        print("FAIL uscript-package: --package or --dump is required")
        return 2
    global PROPERTY_WORDS
    PROPERTY_WORDS = load_type_words(args.type_words)
    link = None
    if getattr(args, "link", None):
        cls_l, fn_l = args.link.rsplit(".", 1)
        link = [(cls_l, fn_l, "Function", 2)]
    repare = None
    if getattr(args, "repare", None):
        repare = []
        for spec in args.repare.replace(" ", "").split(","):
            if spec:
                cls_r, fn_r = spec.rsplit(".", 1)
                repare.append((cls_r, fn_r))
    at = None
    if getattr(args, "at", None):
        try:
            at = [int(x) for x in args.at.replace(" ", "").split(",") if x]
        except ValueError:
            print("FAIL uscript-package: --at takes comma-separated 1-based positions")
            return 2
    shifts = {}
    for spec in args.shift or []:
        if "=" not in spec:
            print("FAIL uscript-package: --shift takes CLASS=TEXT")
            return 2
        cls, text = spec.split("=", 1)
        shifts[cls] = text.replace("\\n", "\n").replace("\\t", "\t")
    rows, bad = [], 0
    wrote = None
    if args.write:
        os.makedirs(args.write, exist_ok=True)
    adds = collections.defaultdict(list)
    flags_given = None
    if getattr(args, "flags", None):
        flags_given = int(args.flags, 0)
    for spec in args.add or []:
        # `--add PACKAGE/CLASS.FUNCTION[=DECLFILE]`; without a file the declaration is the one the shipped text
        # carries, which is the inverse of a drop and the shape the round trip measures.
        decl = None
        if "=" in spec:
            spec, decl = spec.split("=", 1)
            with open(decl, "r", encoding="latin-1", newline="") as fh:
                decl = fh.read()
        if "." not in spec:
            print("FAIL uscript-package: --add takes PACKAGE/CLASS[.STATE].FUNCTION")
            return 2
        pkgname, cls, state, fname = split_decl_spec(spec, os.path.basename(args.package)[:-2]
                                                     if args.package else None)
        if not pkgname:
            print("FAIL uscript-package: --add needs the package: PACKAGE/CLASS.FUNCTION")
            return 2
        adds[pkgname.lower()].append((cls, state, fname, decl, args.before))
    drops = collections.defaultdict(list)
    for spec in args.drop or []:
        # `--drop PACKAGE/CLASS[.STATE].FUNCTION`; the package may be omitted when `--package` names it
        if "." not in spec:
            print("FAIL uscript-package: --drop takes PACKAGE/CLASS[.STATE].FUNCTION")
            return 2
        pkgname, cls, state, fname = split_decl_spec(spec, os.path.basename(args.package)[:-2]
                                                     if args.package else None)
        if not pkgname:
            print("FAIL uscript-package: --drop needs the package: PACKAGE/CLASS.FUNCTION")
            return 2
        drops[pkgname.lower()].append((cls, state, fname))
    seen_packages = set()
    for path in paths:
        pname = os.path.basename(path)
        seen_packages.add(pname[:-2].lower())
        defaults, sub_defaults = (defaults_streams(args.defaults_dir, os.path.basename(path)[:-2])
                                  if args.defaults_dir else (None, None))
        pending = (pending_names(args.defaults_dir, os.path.basename(path)[:-2])
                   if args.defaults_dir else None)
        add_specs = adds.get(pname[:-2].lower()) if adds else None
        use_bodies = bodies
        compiled = {}
        if add_specs and args.body is None and args.compile_tree:
            # A declaration the emitter's own run could not walk: no export record existed when it read the
            # package. Write the record with the bare trailer first, run the emitter over that one package
            # against the tree, and carry the body it compiled into the real pass.
            missing = [sp for sp in add_specs
                       if var_spec(sp[2]) is None and enum_spec(sp[2]) is None
                       and delegate_spec(sp[2]) is None and struct_spec(sp[2]) is None
                       and const_spec(sp[2]) is None
                       and (pname.lower(), sp[0].lower(), (sp[1] or "").lower(), sp[2].lower()) not in bodies]
            if missing:
                placeholder, st_ph = rebuild_package(
                    path, bodies, conflicts, shifts, args.refresh_pairs, args.text_dir, defaults,
                    drops.get(pname[:-2].lower()) if drops else None, add_specs, flags_given, PLACEHOLDER,
                    int(args.name_flags, 0) if args.name_flags else None, at, repare, link,
                    sub_defaults=sub_defaults, pending=pending)
                if placeholder is None:
                    row = {c: "" for c in COLUMNS}
                    row["package"] = pname
                    row["identical"] = 0
                    row["note"] = ("the record could not be built before its body: "
                                   + "; ".join(st_ph.get("problems") or ["refused"]))[:200]
                    rows.append(row)
                    bad += 1
                    print("FAIL uscript-package: %s -- %s" % (pname, row["note"]))
                    continue
                found, reasons, why = emitted_new_bodies(
                    args.compile_tree, placeholder, pname, getattr(st_ph, "added_records", {}) or {})
                use_bodies = dict(bodies)
                failed = []
                for rec in (getattr(st_ph, "added_records", {}) or {}).values():
                    cls_n, fn_n = rec[0], rec[1]
                    st_n = rec[12] if len(rec) > 12 else ""
                    key = (pname.lower(), cls_n.lower(), st_n.lower(), fn_n.lower())
                    body = found.get(key)
                    if body is None:
                        cands = [b for k, b in found.items()
                                 if k[0] == pname.lower() and k[1] == cls_n.lower() and k[3] == fn_n.lower()
                                 and (not st_n or not k[2] or k[2] == st_n.lower())]
                        if len(cands) == 1:
                            body = cands[0]
                    if body is None:
                        why_n = reasons.get((cls_n.lower(), st_n.lower(), fn_n.lower()), "")
                        if not why_n:
                            why_n = next((v for (c_r, _s, f_r), v in reasons.items()
                                          if c_r == cls_n.lower() and f_r == fn_n.lower()), "")
                        failed.append("%s.%s%s: %s" % (cls_n, fn_n, " (state %s)" % st_n if st_n else "",
                                                      why_n or why or "the emitter's output carries no body for it"))
                        continue
                    use_bodies[key] = body
                    compiled[key] = body
                if failed:
                    row = {c: "" for c in COLUMNS}
                    row["package"] = pname
                    row["identical"] = 0
                    row["note"] = ("; ".join(failed))[:200]
                    rows.append(row)
                    bad += 1
                    print("FAIL uscript-package: %s -- %s" % (pname, row["note"]))
                    continue
        built, st = rebuild_package(path, use_bodies, conflicts, shifts, args.refresh_pairs, args.text_dir,
                                    defaults, drops.get(pname[:-2].lower()) if drops else None,
                                    add_specs, flags_given,
                                    bytes.fromhex(args.body.replace(" ", "")) if args.body else None,
                                    int(args.name_flags, 0) if args.name_flags else None, at, repare, link,
                                    sub_defaults=sub_defaults, keep_sizes=args.keep_payload_sizes,
                                    state_code=state_codes, pending=pending,
                                    class_scripts=class_scripts,
                                    rename_rows=(_RENAME_CASCADE or {}).get(pname[:-2].lower()))
        if compiled:
            st["add_emitted"] = len(compiled)
            st["add_emitted_stubs"] = sum(1 for b in compiled.values() if b == PLACEHOLDER)
        row = {c: "" for c in COLUMNS}
        for c in ("functions", "emitted", "relays", "operator_bodies", "carried", "missing", "resized", "texts",
                  "texts_changed", "texts_resized", "bytes_shipped", "bytes_rebuilt", "identical", "sha256",
                  "pairs_exact", "pairs_differ", "pairs_absent", "state_pairs_exact", "state_pairs_differ",
                  "state_pairs_absent", "dropped"):
            row[c] = st.get(c, 0)
        row["package"] = st.get("package", os.path.basename(path))
        if built is None:
            bad += 1
            row["identical"] = 0
            row["note"] = "; ".join(st.get("problems") or ["refused"])[:400]
            rows.append(row)
            print("FAIL uscript-package: %s -- %s" % (os.path.basename(path), row["note"]))
            continue
        target = os.path.join(args.write, os.path.basename(path)) if args.write else args.out
        with open(target, "wb") as fh:
            fh.write(built)
        problems = verify(target, st.get("written") or {}, st.get("shipped") or {}, st.get("texts_written"),
                          st.get("defaults_written"),
                          expect_exports=st.get("exports_after"),
                          absent=[(c, f, s) for (c, s, f) in (drops.get(pname[:-2].lower()) or [])]
                          if st.get("dropped") else None,
                          expected=st.get("expected") if st.get("renumbered") else None)
        if st.get("dropped_set"):
            problems = problems + verify_identity(target, path, st["dropped_set"], st.get("super_remaps"),
                                                 added=st.get("add_rows", 0),
                                                 changed=st.get("sig_edited_exports"),
                                                 renames=st.get("renamed_classes"))
            if not st.get("relax_gone"):
                ref_problems, ref_counts = verify_ref_identity(
                    target, path, st["dropped_set"],
                    edited_funcs=(st.get("sig_edited_funcs") or set()) | (st.get("body_edited_funcs") or set()),
                    changed_exports=st.get("sig_edited_exports"),
                    renames=st.get("renamed_classes"))
                problems = problems + ref_problems
                st["ref_identity"] = ref_counts
        if problems:
            bad += 1
            row["note"] = "; ".join(problems[:3])[:400]
            print("FAIL uscript-package: %s -- %s" % (os.path.basename(path), row["note"]))
        rows.append(row)
        if st.get("dropped"):
            for idx, (cls, fname, cut, before, after) in sorted(getattr(st, "dropped_records", {}).items()):
                print("   dropped %s.%s: export %d, text %d -> %d characters (-%d characters, -%d line(s))"
                      % (cls, fname, idx + 1, before, after, cut[0], cut[1]))
            if st.get("cascade_children"):
                print("   cascade: %d record(s) removed with it -- %s"
                      % (st["cascade_children"], ",".join(st["cascade_names"])))
            print("   exports %d -> %d, file %d -> %d bytes"
                  % (st.get("exports_before", 0), st.get("exports_after", 0), st.get("bytes_shipped", 0),
                     st.get("bytes_rebuilt", 0)))
            if st.get("renumbered"):
                print("   renumbered: %d record field(s) moved, %d payload front(s) rewritten"
                      % (st.get("renumbered", 0), st.get("fronts_moved", 0)))
                rc = st.get("ref_identity") or {}
                print("   references renumbered: %d body operand(s) in %d body(ies), %d property record(s), "
                      "%d defaults ref(s), %d subobject ref(s) in %d block(s); verified %d body(ies) / %d "
                      "operand(s) / %d defaults ref(s) / %d subobject ref(s) name the same object"
                      % (st.get("body_refs_moved", 0), st.get("body_refs_scan", 0), st.get("prop_tail_refs", 0),
                         st.get("defaults_refs_moved", 0), st.get("subobject_refs_moved", 0),
                         st.get("subobject_blocks", 0), rc.get("bodies", 0), rc.get("operands", 0),
                         rc.get("defaults", 0), rc.get("sub_refs", 0)))
                if (st.get("defaults_arrays_unread") or st.get("defaults_refs_unread") or st.get("prop_tail_unread")
                        or st.get("subobject_unread") or st.get("subobject_large")):
                    print("   refs not decoded: defaults array tag(s) %d, defaults block(s) unread %d, "
                          "property payload(s) unread %d, subobject block(s) unread %d, over the %d-byte bound %d"
                          % (st.get("defaults_arrays_unread", 0), st.get("defaults_refs_unread", 0),
                             st.get("prop_tail_unread", 0), st.get("subobject_unread", 0),
                             SUBOBJECT_BLOCK_LIMIT, st.get("subobject_large", 0)))
            if st.get("super_remapped"):
                print("   overrides remapped: %d record(s) now override %s"
                      % (st["super_remapped"], next(iter(st["super_remaps"].values()))))
        notes = []
        if st.get("sig_cut"):
            notes.append("cut %d record(s): %s"
                         % (st["sig_cut"], ",".join(st.get("sig_cut_names") or [])))
        if st.get("cascade_children"):
            # A row that removed records the command did not name has to say so: `dropped 1` beside an export
            # count that fell by three reads as a renumbering bug unless the cascade is in the row.
            notes.append("cascade %d record(s): %s" % (st["cascade_children"], ",".join(st["cascade_names"])))
        if st.get("pairs_shifted") and not problems:
            notes.append("pairs shifted %d (exact %d)" % (st["pairs_shifted"], st["pairs_moved_exactly"]))
        if st.get("add_emitted"):
            notes.append("%d new declaration body(ies) compiled by the emitter (%d bare stub)"
                         % (st["add_emitted"], st.get("add_emitted_stubs", 0)))
        if st.get("super_remapped"):
            # A row that carries a remap has to say so: the read-back holds those records to a *different* super
            # than the shipped table names, and a note that reads "identical" without it reads as no edit there.
            notes.append("%d super(s) remapped -> %s" % (st["super_remapped"],
                                                         next(iter(st["super_remaps"].values()))))
        if notes:
            row["note"] = "; ".join(notes)
        print("%-18s functions %5d emitted %5d relays %4d carried %4d resized %4d texts %4d file %8d -> %8d %s%s"
              % (os.path.basename(path), st.get("functions", 0), st.get("emitted", 0), st.get("relays", 0),
                 st.get("carried", 0),
                 st.get("resized", 0), st.get("texts", 0), st.get("bytes_shipped", 0), st.get("bytes_rebuilt", 0),
                 "identical" if st.get("identical") else "differs",
                 ("  pairs %d exact / %d differ / %d absent" % (st.get("pairs_exact", 0), st.get("pairs_differ", 0),
                                                                st.get("pairs_absent", 0)))
                 if st.get("pairs_exact") or st.get("pairs_differ") else "")
                 + ("  state pairs %d exact / %d differ" % (st.get("state_pairs_exact", 0),
                                                            st.get("state_pairs_differ", 0))
                    if st.get("state_pairs_exact") or st.get("state_pairs_differ") else ""))
        if st.get("pairs_shifted"):
            print("   pairs shifted: %d (unmoved %d, moved by exactly the text's length %d, otherwise %d)"
                  % (st.get("pairs_shifted", 0), st.get("pairs_unmoved", 0), st.get("pairs_moved_exactly", 0),
                     st.get("pairs_moved_oddly", 0)))
        if st.get("pairs_rules"):
            # How the text named each position: `only`/`state`/`scripted` are the text's own separations, `hint` is
            # the shipped pair settling what the text could not, and each is a different claim about the edit.
            print("   pairs derived: %s" % ", ".join("%s %d" % (k, v) for k, v in sorted(st["pairs_rules"].items())))
        if st.get("state_pairs_shifted"):
            print("   state pairs shifted: %d (unmoved %d, moved by exactly the text's length %d, otherwise %d)"
                  % (st.get("state_pairs_shifted", 0), st.get("state_pairs_unmoved", 0),
                     st.get("state_pairs_moved_exactly", 0), st.get("state_pairs_moved_oddly", 0)))
        if st.get("defaults") or st.get("sub_defaults"):
            print("   defaults streams: %d class written, %d resized; %d subobject written, %d resized"
                  % (st.get("defaults", 0), st.get("defaults_resized", 0),
                     st.get("sub_defaults", 0), st.get("sub_defaults_resized", 0)))
        if st.get("defaults_renumbered_refs") or st.get("sub_defaults_renumbered_refs"):
            # A compiled stream is in the shipped export numbering, so a drop above a reference moved it;
            # the count is separate from `defaults` because a stream can be written unchanged and moved.
            print("   compiled defaults references shifted: %d class, %d subobject"
                  % (st.get("defaults_renumbered_refs", 0), st.get("sub_defaults_renumbered_refs", 0)))
        if st.get("texts_changed"):
            print("   text payloads: %d written, %d changed, %d resized"
                  % (st.get("texts", 0), st.get("texts_changed", 0), st.get("texts_resized", 0)))
        if st.get("bodies_padded") or st.get("texts_padded"):
            print("   fitted to shipped size: %d body(ies) padded (%d byte(s)), %d text(s) padded (%d byte(s))"
                  % (st.get("bodies_padded", 0), st.get("bodies_padded_bytes", 0),
                     st.get("texts_padded", 0), st.get("texts_padded_bytes", 0)))
    for want in sorted(set(drops or {}) | set(adds or {})) if not args.package else []:
        # `--package` names one file, and a spec may name its class by the package's own name rather than the
        # file's; the check is for a `--dump` run, where a spec can name a package the run does not carry.
        if want not in seen_packages:
            # A `--drop PACKAGE/...` whose package this run does not carry was silently ignored, which reads as
            # "the edit was applied" on a run that never touched it.
            print("FAIL uscript-package: %s is not a package in this run" % want)
            bad += 1
    if args.csv:
        write_csv(args.csv, rows)
    total = {c: sum(int(r[c] or 0) for r in rows if str(r[c]).isdigit()) for c in
             ("functions", "emitted", "relays", "operator_bodies", "carried", "missing", "resized", "texts",
              "texts_changed", "texts_resized", "pairs_exact", "pairs_differ", "pairs_absent",
              "state_pairs_exact", "state_pairs_differ", "state_pairs_absent")}
    print("total: %d package(s), %d Function payload(s), %d written from the emitter (%d operator bodies), "
          "%d relay(s), %d carried, %d payload(s) changed length, %d ScriptText payload(s) written (%d changed); "
          "%d identical, %d refused%s"
          % (len(rows), total["functions"], total["emitted"], total["operator_bodies"], total["relays"],
             total["carried"], total["resized"],
             total["texts"], total["texts_changed"], sum(1 for r in rows if str(r["identical"]) == "1"), bad,
             (", %d declaration(s) dropped" % sum(int(r.get("dropped") or 0) for r in rows))
             if any(str(r.get("dropped") or "") not in ("", "0") for r in rows) else ""))
    return 1 if bad else 0


ROUND_COLUMNS = ["package", "class", "function", "exports", "shipped_bytes", "dropped_bytes", "added_bytes",
                 "add_identical", "drop_identical", "sha_shipped", "sha_dropped", "sha_added", "before", "cut_at",
                 "line", "textpos", "super", "next", "flags", "relinked", "note"]

STATE_COLUMNS = ["package", "class", "state", "function", "exports", "shipped_bytes", "dropped_bytes",
                 "added_bytes", "add_identical", "drop_identical", "sha_shipped", "sha_dropped", "sha_added",
                 "before", "cut_at", "line", "textpos", "super", "next", "flags", "relinked", "note"]

NEW_COLUMNS = ["package", "class", "state", "function", "decl_chars", "body", "body_from", "name_index",
               "names", "exports", "shipped_bytes", "added_bytes", "dropped_bytes", "add_identical",
               "drop_identical", "sha_added", "sha_dropped", "flags", "note"]


def run_roundtrip_new(args, bodies, conflicts):
    """Add a declaration the corpus does not carry, then drop it again: the file must come back.

    The two refusals an `--add` used to make are what this closes. A declaration the corpus does not carry has no
    emitted body in the emitter's own run, so `--compile-tree TREE` has it compile one for the record `--add`
    creates (the two-pass loop in `emitted_new_bodies`), or `--body` supplies one (the emitter's unit, trailer
    included) -- an input, like `--flags`. And a
    name the package's table does not carry becomes one entry **appended** to it, because a name index is a position
    and the last one costs nothing. The drop then takes both back: the export is the table's last record, and the
    name is its last entry with nothing left naming it, so the round trip is a whole-file comparison of a declaration
    that exists only in this run.

    A spec may name a state (`PACKAGE/CLASS.STATE.FUNCTION`). The new declaration then goes at the end of that
    state's body (`state_anchor`), its record is owned by the `State` export, and a name the class also spells at
    class level is separated by the state the same way `--drop` and `--add` already separate an existing one --
    the row's `state` column says which body the round trip edited.
    """
    body = None
    if args.body:
        try:
            body = bytes.fromhex(args.body.replace(" ", ""))
        except ValueError:
            print("FAIL uscript-package: --body is not hex")
            return 2
    if body is None and not args.compile_tree:
        print("FAIL uscript-package: --roundtrip-new needs --compile-tree TREE (the emitter compiles the new "
              "declaration's body) or --body HEX")
        return 2
    paths = package_paths(args)
    if not paths:
        print("FAIL uscript-package: --roundtrip-new needs --package or --dump")
        return 2
    name_flags = int(args.name_flags, 0) if args.name_flags else NAME_FLAGS
    given_body = body
    rows, bad = [], 0
    for path in paths:
        pname = os.path.basename(path)
        with open(path, "rb") as fh:
            shipped = fh.read()
        pkg0 = Package(path)
        pkg0.read_names()
        pkg0.read_imports()
        pkg0.read_exports()
        for spec in args.roundtrip_new or []:
            body = given_body
            if "=" in spec:
                spec, declfile = spec.split("=", 1)
            else:
                print("FAIL uscript-package: --roundtrip-new takes PACKAGE/CLASS.FUNCTION=DECLFILE")
                return 2
            pkgname, cls, state, fname = split_decl_spec(spec, pname[:-2])
            if pkgname.lower() != pname[:-2].lower():
                continue
            with open(declfile, "r", encoding="latin-1", newline="") as fh:
                decl = fh.read()
            entry = "%s.%s" % (cls, fname) + (" in state %s" % state if state else "")
            anchor = args.before
            if anchor is None and state is not None:
                texts = class_texts(pkg0)
                old = next((v[0] if isinstance(v, tuple) else v for k, v in texts.items()
                            if k.lower() == cls.lower()), None)
                if old is None:
                    print("FAIL %s %s: the package carries no ScriptText for the class" % (pname, entry))
                    return 2
                try:
                    anchor = state_anchor(old, state)
                except ValueError as exc:
                    row = {c: "" for c in NEW_COLUMNS}
                    row.update({"package": pname, "class": cls, "state": state, "function": fname,
                                "note": "add refused: %s" % exc})
                    rows.append(row)
                    bad += 1
                    print("FAIL %s %s: %s" % (pname, entry, row["note"]))
                    continue
            if decl and not decl.endswith("\n"):
                decl += "\r\n"
            row = {c: "" for c in NEW_COLUMNS}
            row.update({"package": pname, "class": cls, "state": state or "", "function": fname,
                        "decl_chars": len(decl), "body_from": "given" if given_body is not None else "emitted",
                        "exports": len(pkg0.exports)})
            with tempfile.TemporaryDirectory() as tmp:
                use_bodies = bodies
                add_body = body
                if body is None:
                    # The emitter walks a package's exports, so the declaration has to exist as a record first;
                    # its parameter and local records carry the compact indices a body names, so the body
                    # cannot be compiled before them. Build the record with the bare trailer, put the class's
                    # text -- declaration inserted -- into a copy of the tree, run the emitter over that one
                    # package, and write the bytes it compiled in the real pass.
                    texts0 = class_texts(pkg0)
                    old0 = next((v[0] if isinstance(v, tuple) else v for k, v in texts0.items()
                                 if k.lower() == cls.lower()), None)
                    if old0 is None:
                        row["note"] = "add refused: the package carries no ScriptText for the class"
                        rows.append(row)
                        bad += 1
                        print("FAIL %s %s: %s" % (pname, entry, row["note"]))
                        continue
                    new_text, _at = insert_declaration(old0, decl, anchor)
                    added, st1 = rebuild_package(path, bodies, conflicts, adds=[(cls, state, fname, decl, anchor)],
                                                 body_given=PLACEHOLDER, name_flags=name_flags)
                    if added is None:
                        row["note"] = "add refused: " + "; ".join(st1.get("problems") or [])
                        rows.append(row)
                        bad += 1
                        print("FAIL %s %s: %s" % (pname, entry, row["note"]))
                        continue
                    tdir = os.path.join(tmp, "tree")
                    shutil.copytree(args.compile_tree, tdir)
                    root = next((d for d in os.listdir(tdir) if d.lower() == pname[:-2].lower()), None)
                    if root is None:
                        row["note"] = "the tree has no package directory for %s" % pname
                        rows.append(row)
                        bad += 1
                        print("FAIL %s %s: %s" % (pname, entry, row["note"]))
                        continue
                    fname_uc = next((n for n in os.listdir(os.path.join(tdir, root))
                                     if n.endswith(".uc") and os.path.splitext(n)[0].lower() == cls.lower()),
                                    cls + ".uc")
                    with open(os.path.join(tdir, root, fname_uc), "w", encoding="latin-1", newline="") as fh:
                        fh.write(new_text)
                    found, reasons, why = emitted_new_bodies(
                        tdir, added, pname, getattr(st1, "added_records", {}) or {})
                    rec1 = next(iter((getattr(st1, "added_records", {}) or {}).values()), None)
                    st1d = (rec1[12] if rec1 is not None and len(rec1) > 12 else (state or ""))
                    key = (pname.lower(), cls.lower(), st1d.lower(), fname.lower())
                    add_body = found.get(key)
                    if add_body is None:
                        cands = [b for k, b in found.items()
                                 if k[0] == pname.lower() and k[1] == cls.lower() and k[3] == fname.lower()
                                 and (not st1d or not k[2] or k[2] == st1d.lower())]
                        if len(cands) == 1:
                            add_body = cands[0]
                    if add_body is None:
                        why_n = reasons.get((cls.lower(), st1d.lower(), fname.lower()), "")
                        if not why_n:
                            why_n = next((v for (c_r, _s, f_r), v in reasons.items()
                                          if c_r == cls.lower() and f_r == fname.lower()), "")
                        row["note"] = "the emitter refused the body: " + (why_n or why or "no body in its output")
                        rows.append(row)
                        bad += 1
                        print("FAIL %s %s: %s" % (pname, entry, row["note"]))
                        continue
                    use_bodies = dict(bodies)
                    use_bodies[key] = add_body
                    body = add_body
                row["body"] = body.hex()
                added, st1 = rebuild_package(path, use_bodies, conflicts, adds=[(cls, state, fname, decl, anchor)],
                                             body_given=None if given_body is None else body,
                                             name_flags=name_flags)
                if added is None:
                    row["note"] = "add refused: " + "; ".join(st1.get("problems") or [])
                    rows.append(row)
                    bad += 1
                    print("FAIL %s %s: %s" % (pname, entry, row["note"]))
                    continue
                p1 = os.path.join(tmp, pname)
                with open(p1, "wb") as fh:
                    fh.write(added)
                dropped, st2 = rebuild_package(p1, use_bodies, conflicts, drops=[(cls, state, fname)],
                                               name_floor=len(pkg0.names), relax_gone=True)
            rec = next(iter((getattr(st1, "added_records", {}) or {}).values()), None)
            if rec:
                row.update({"name_index": rec[10], "flags": "0x%x (%s)" % (rec[8], rec[9])})
            row.update({
                "names": "%d -> %d -> %d" % (len(pkg0.names),
                                             len(pkg0.names) + st1.get("add_names", 0),
                                             len(pkg0.names) + st1.get("add_names", 0)
                                             - st2.get("names_removed", 0)),
                "exports": "%d -> %d -> %d" % (len(pkg0.exports), st1.get("exports_after", 0),
                                               st2.get("exports_after", 0)),
                "shipped_bytes": len(shipped), "added_bytes": len(added),
                "dropped_bytes": len(dropped) if dropped else 0,
                "add_identical": "n/a (a new record)",
                "sha_added": hashlib.sha256(added).hexdigest()[:16],
                "sha_dropped": hashlib.sha256(dropped).hexdigest()[:16] if dropped else ""})
            if dropped is None:
                row["note"] = "drop refused: " + "; ".join(st2.get("problems") or [])
                rows.append(row)
                bad += 1
                continue
            closed = dropped == shipped
            row["drop_identical"] = "yes" if closed else "**no**"
            if not closed:
                row["note"] = "add then drop does not return the shipped file"
                bad += 1
            rows.append(row)
            print("%s %s: +%d bytes, name %s, exports %d -> %d -> %d; add->drop %s"
                  % (pname, entry, len(added) - len(shipped),
                     "appended" if st1.get("add_names") else "carried",
                     len(pkg0.exports), st1.get("exports_after", 0), st2.get("exports_after", 0),
                     "identical" if closed else "DIFFERS"))
    if args.csv:
        write_csv(args.csv, rows, NEW_COLUMNS)
    return 1 if bad else 0


def run_roundtrip(args, bodies, conflicts):
    """Drop one declaration, add it back, drop it again: two identities, each a whole-file comparison.

    `drop -> add == shipped` is the claim that the cutter's text, the synthesized record, the front, the chain and
    the pair rule all restore what the retail compiler wrote; `add -> drop == dropped` is the claim that the two
    table edits are inverses in the other order too, which only holds when a drop *unlinks* the record it removes.
    """
    paths = package_paths(args)
    if not paths:
        print("FAIL uscript-package: --roundtrip needs --package or --dump")
        return 2
    global PROPERTY_WORDS
    PROPERTY_WORDS = load_type_words(getattr(args, "type_words", None))
    rows, bad = [], 0
    for path in paths:
        pname = os.path.basename(path)
        with open(path, "rb") as fh:
            shipped = fh.read()
        pkg0 = Package(path)
        pkg0.read_names()
        pkg0.read_imports()
        pkg0.read_exports()
        kinds = {e["index"] + 1: pkg0.class_name_of(e) for e in pkg0.exports}
        texts = class_texts(pkg0)
        for spec in args.roundtrip or []:
            pkgname, cls, state, fname = split_decl_spec(spec, pname[:-2])
            if pkgname.lower() != pname[:-2].lower():
                continue
            row = {c: "" for c in ROUND_COLUMNS + ["state"]}
            row.update({"package": pname, "class": cls, "function": fname, "exports": len(pkg0.exports)})
            key = next((k for k in texts if k.lower() == cls.lower()), None)
            # A state declaration's record hangs under a `State` export, not the class: read the record first so
            # the text cut, the drop and the add all name the same state as the export table does.
            cls_export = next((e for e in pkg0.exports if pkg0.class_name_of(e) == "Class"
                               and pkg0.name(e["name"]).lower() == cls.lower()), None)
            fexp, exp_state = None, None
            if cls_export is not None:
                cands = declaration_export(pkg0, kinds, cls_export, fname, state)
                if state is None and len(cands) > 1:
                    cls_only = [(e, s) for e, s in cands if not s]
                    if len(cls_only) == 1:
                        cands = cls_only
                if len(cands) == 1:
                    fexp, exp_state = cands[0]
            row["state"] = exp_state if exp_state is not None else (state or "")
            vname = var_spec(fname)
            ename = enum_spec(fname)
            dname = delegate_spec(fname)
            sname = struct_spec(fname)
            cname_r = const_spec(fname)
            pexp = None
            if vname is not None and cls_export is not None:
                vc = var_declaration_export(pkg0, kinds, cls_export, vname)
                if len(vc) == 1:
                    pexp = vc[0]
            elif ename is not None and cls_export is not None:
                ec = enum_declaration_export(pkg0, kinds, cls_export, ename)
                if len(ec) == 1:
                    pexp = ec[0]
            elif sname is not None and cls_export is not None:
                sc = struct_declaration_export(pkg0, kinds, cls_export, sname)
                if len(sc) == 1:
                    pexp = sc[0]
            elif cname_r is not None and cls_export is not None:
                cc = const_declaration_export(pkg0, kinds, cls_export, cname_r)
                if len(cc) == 1:
                    pexp = cc[0]
            try:
                if vname is not None:
                    decl, nxt, cut_at = var_declaration_text(texts[key][0] if key else "", vname)
                elif ename is not None:
                    decl, nxt, cut_at = enum_declaration_text(texts[key][0] if key else "", ename)
                elif dname is not None:
                    decl, nxt, cut_at = delegate_declaration_text(texts[key][0] if key else "", dname)
                elif sname is not None:
                    decl, nxt, cut_at = struct_declaration_text(texts[key][0] if key else "", sname)
                elif cname_r is not None:
                    decl, nxt, cut_at = const_declaration_text(texts[key][0] if key else "", cname_r)
                else:
                    decl, nxt, cut_at = declaration_text(texts[key][0] if key else "", fname, state=exp_state)
            except ValueError as exc:
                row["note"] = str(exc)
                rows.append(row)
                bad += 1
                continue
            # The insertion anchor is the offset the cut started at, not the following declaration's name: anything
            # that is not whitespace between the two (a comment banner, a state block) moves a name anchor by its
            # own length, which is what put `InGameMenu.ButtonClick` 84 characters and `InGameInfoPanel.Update` 209
            # past where the shipped text had them (`docs/COMPILE.md`).
            before = args.before or "@%d" % cut_at
            row["before"] = before if args.before else (nxt or "(end of text)")
            row["cut_at"] = cut_at
            # Where the retail compiler put the records: the round trip restores the shipped positions because the
            # *order* is the compiler's choice (PLAN 6.3) and the claim being tested is the record's content, not
            # its place. The positions are read from the shipped table, in the order the writer appends: the
            # `Function` first, then its parameters in declaration order, then `ReturnValue`, then its
            # `local`s (the order `--add` appends them).
            at = None
            if vname is not None:
                if pexp is not None:
                    at = [pexp["index"] + 1]
                    at += [k["index"] + 1 for k in pkg0.exports if k["outer"] == pexp["index"] + 1]
                    # A `var` that declares its `enum` inline writes the `Enum` export first, then the record:
                    # `--at` takes one position per appended record in that order.
                    vd = next((x for x in uv.parse_class_vars(texts[key][0] if key else "",
                                                              masked=uv.active_arms(texts[key][0] if key else ""))[0]
                               if x["name"].lower() == vname.lower()), None)
                    inline = (vd or {}).get("inline") or {}
                    if inline.get("kind") == "enum" and cls_export is not None:
                        eexp = enum_declaration_export(pkg0, kinds, cls_export, inline["name"])
                        if len(eexp) == 1:
                            at = [eexp[0]["index"] + 1] + at
                        else:
                            at = None
                    elif inline.get("kind") == "struct" and cls_export is not None:
                        sexp = struct_declaration_export(pkg0, kinds, cls_export, inline["name"])
                        sdecl = next((x for x in ust.parse_struct_decls(texts[key][0] if key else "")
                                      if x["name"].lower() == inline["name"].lower()
                                      and vd["span"][0] <= x["start"] and x["end"] <= vd["span"][1]), None)
                        if len(sexp) == 1 and sdecl is not None:
                            seq = [sexp[0]["index"] + 1]
                            snum = seq[0]
                            for md in sdecl["members"]:
                                mrec = next((k for k in pkg0.exports
                                             if k["outer"] == snum
                                             and kinds.get(k["index"] + 1) in (PROPERTY_KINDS | {"PointerProperty"})
                                             and pkg0.name(k["name"]).lower() == md["name"].lower()), None)
                                if mrec is None:
                                    seq = None
                                    break
                                seq.append(mrec["index"] + 1)
                                seq += [k["index"] + 1 for k in pkg0.exports if k["outer"] == mrec["index"] + 1]
                            at = (seq + at) if seq is not None else None
                        else:
                            at = None
                else:
                    at = None
            elif ename is not None:
                at = [pexp["index"] + 1] if pexp is not None else None
            elif cname_r is not None:
                at = [pexp["index"] + 1] if pexp is not None else None
            elif sname is not None:
                at = None
                if pexp is not None:
                    sd0 = next((x for x in ust.parse_struct_decls(texts[key][0] if key else "")
                                if x["name"].lower() == sname.lower()), None)
                    if sd0 is not None:
                        seq = [pexp["index"] + 1]
                        snum = seq[0]
                        for md in sd0["members"]:
                            mrec = next((k for k in pkg0.exports
                                         if k["outer"] == snum
                                         and kinds.get(k["index"] + 1) in (PROPERTY_KINDS | {"PointerProperty"})
                                         and pkg0.name(k["name"]).lower() == md["name"].lower()), None)
                            if mrec is None:
                                seq = None
                                break
                            seq.append(mrec["index"] + 1)
                            seq += [k["index"] + 1 for k in pkg0.exports if k["outer"] == mrec["index"] + 1]
                        at = seq if seq is not None else None
            elif dname is not None:
                at = delegate_record_positions(pkg0, kinds, cls_export, decl, dname)
            else:
                try:
                    ret_type, params, lcls = signature_of(decl)
                    if fexp is None:
                        raise ValueError("no single record names the declaration")
                    at = [fexp["index"] + 1]
                    want = ([p[2].lower() for p in params] + (["returnvalue"] if ret_type else [])
                            + [l[1].lower() for l in lcls])
                    kids = {pkg0.name(k["name"]).lower(): k["index"] + 1 for k in pkg0.exports
                            if k["outer"] == fexp["index"] + 1}
                    at += [kids[n] for n in want if n in kids]
                    if len(at) != 1 + len([n for n in want if n in kids]):
                        at = None
                except (StopIteration, KeyError, ValueError):
                    at = None
            with tempfile.TemporaryDirectory() as tmp:
                dropped, st1 = rebuild_package(path, bodies, conflicts, drops=[(cls, state, fname)],
                                               relax_gone=True)
                if dropped is None:
                    row["note"] = "drop refused: " + "; ".join(st1.get("problems") or [])
                    rows.append(row)
                    bad += 1
                    continue
                p1 = os.path.join(tmp, pname)
                with open(p1, "wb") as fh:
                    fh.write(dropped)
                # A replication name the drop cut above the declaration shifts the insertion offset the round
                # trip derived from the shipped text; the repair also carries its original offset.
                rrepl = (st1.get("repl_repairs") or {}).get(cls.lower()) or []
                rbefore = sum(len(sl) for _no, sl, oo in rrepl if oo < cut_at)
                if rbefore and not args.before:
                    before = "@%d" % (cut_at - rbefore)
                added, st2 = rebuild_package(p1, bodies, conflicts, adds=[(cls, state, fname, decl, before)],
                                             flags_given=(int(args.flags, 0) if args.flags else None), at=at,
                                             repare=(st1.get("override_keys") or None),
                                             link=(st1.get("link_keys") or None), relax_gone=True,
                                             repl=(st1.get("repl_repairs") or None))
                if added is None:
                    row["note"] = "add refused: " + "; ".join(st2.get("problems") or [])
                    rows.append(row)
                    bad += 1
                    continue
                p2 = os.path.join(tmp, pname)
                with open(p2, "wb") as fh:
                    fh.write(added)
                again, st3 = rebuild_package(p2, bodies, conflicts, drops=[(cls, state, fname)],
                                             relax_gone=True)
            rec = (getattr(st2, "added_records", {}) or {})
            rec = next(iter(rec.values()), None)
            if rec:
                row.update({"line": rec[4], "textpos": rec[5], "super": rec[6], "next": rec[7],
                            "relinked": st1.get("relinked", 0), "flags": "0x%x (%s)" % (rec[8], rec[9])})
            row.update({
                "shipped_bytes": len(shipped), "dropped_bytes": len(dropped), "added_bytes": len(added),
                "add_identical": "yes" if added == shipped else "**no**",
                "drop_identical": "yes" if again == dropped else "**no**",
                "sha_shipped": hashlib.sha256(shipped).hexdigest()[:16],
                "sha_dropped": hashlib.sha256(dropped).hexdigest()[:16],
                "sha_added": hashlib.sha256(added).hexdigest()[:16] if added else ""})
            row["exports"] = "%d -> %d -> %d" % (len(pkg0.exports), st1.get("exports_after", 0),
                                                 st2.get("exports_after", 0))
            if added != shipped or again != dropped:
                row["note"] = "round trip does not close"
                bad += 1
            rows.append(row)
            print("%s %s%s.%s: %d -> %d -> %d bytes; drop->add %s, add->drop %s"
                  % (pname, cls, "." + exp_state if exp_state else "", fname, len(shipped), len(dropped),
                     len(added), "identical" if added == shipped else "DIFFERS",
                     "identical" if again == dropped else "DIFFERS"))
    if args.csv:
        cols = STATE_COLUMNS if getattr(args, "roundtrip_state", False) else ROUND_COLUMNS
        write_csv(args.csv, rows, cols)
    return 1 if bad else 0


def write_csv(path, rows, columns=None):
    columns = columns or COLUMNS
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=columns, lineterminator="\n")
        w.writeheader()
        for row in rows:
            w.writerow({c: row.get(c, "") for c in columns})


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def block(rows):
    def total(col):
        return sum(int(r[col]) for r in rows if str(r.get(col, "")).strip().isdigit())

    def num(value):
        return "{:,}".format(int(value)) if str(value).strip().isdigit() else str(value)
    lines = ["**%d of %d packages regenerated from emitted bodies are the shipped file, byte for byte.**"
             % (sum(1 for r in rows if str(r.get("identical")) == "1"), len(rows)),
             "",
             "%s `Function` payloads, **%s written from the emitter's output** (**%s** of them scripted operator "
             "bodies), **%s native relays** from the export's `Children` chain, %s carried; the class-text pair the"
             " writer re-derives agrees with the shipped pair on **%s of %s** rows, and a `State` payload's own"
             " pair on **%s of %s**. With `--text-dir` it also writes"
             " **%s `ScriptText` payloads** from the tree, **%s of them changed** and %s resized."
             % (num(total("functions")), num(total("emitted")), num(total("operator_bodies")), num(total("relays")),
                num(total("carried")),
                num(total("pairs_exact")),
                num(total("pairs_exact") + total("pairs_differ")),
                num(total("state_pairs_exact")),
                num(total("state_pairs_exact") + total("state_pairs_differ")),
                num(total("texts")), num(total("texts_changed")),
                num(total("texts_resized"))),
             ""]
    lines.append("| package | functions | from the emitter | native relays | carried | pair exact | pair differs "
                 "| state pair exact | state pair differs | payloads resized | texts written | texts changed "
                 "| file bytes | identical |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in sorted(rows, key=lambda r: r["package"]):
        lines.append("| `%s` | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |"
                     % (r["package"], num(r.get("functions", "")), num(r.get("emitted", "")),
                        num(r.get("relays", "0")), num(r.get("carried", "")),
                        num(r.get("pairs_exact", "")), num(r.get("pairs_differ", "")),
                        num(r.get("state_pairs_exact", "")), num(r.get("state_pairs_differ", "")),
                        num(r.get("resized", "")), num(r.get("texts", "")), num(r.get("texts_changed", "")),
                        num(r.get("bytes_shipped", "")),
                        "yes" if str(r.get("identical")) == "1" else "**no**"))
    lines.append("")
    return "\n".join(lines)


def splice(text, new_block):
    # The end marker is searched for *after* this block's own start: the page carries more than one generated
    # block, and `find` from zero would splice over the first block's tail.
    a = text.find(MARKERS[0])
    if a < 0:
        return None
    b = text.find(MARKERS[1], a + len(MARKERS[0]))
    if b < 0:
        return None
    return text[:a + len(MARKERS[0])] + "\n\n" + new_block + text[b:]


def write_doc(path, rows):
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    new = splice(text, block(rows))
    if new is None:
        print("FAIL uscript-package: %s has no %s / %s markers" % (path, MARKERS[0], MARKERS[1]))
        return 1
    if new != text:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(new)
        print("wrote %s" % path)
    else:
        print("ok   uscript-package: %s already current" % path)
    return 0


def check_doc(path, rows):
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    new = splice(text, block(rows))
    if new is None:
        print("FAIL uscript-package: %s has no %s / %s markers" % (path, MARKERS[0], MARKERS[1]))
        return 1
    if new != text:
        print("FAIL uscript-package: %s is stale against inventory/package_emit.csv (re-run --write-doc)" % path)
        return 1
    print("ok   uscript-package: %s matches inventory/package_emit.csv" % path)
    return 0


def check(_args):
    """No dump: the artifact's own premise, then the multi-payload layout, then the doc block."""
    emit = os.path.join(ROOT, "inventory", "uscript_emit.csv")
    if not os.path.exists(emit):
        print("FAIL uscript-package: inventory/uscript_emit.csv is missing")
        return 1
    seen = differ = 0
    with open(emit, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            ours, theirs = row.get("ours") or "", row.get("theirs") or ""
            if not (ours and theirs):
                continue
            seen += 1
            if ours != theirs:
                differ += 1
    if seen < 11000 or differ:
        print("FAIL uscript-package: the emitter's body differs from the shipped one on %d of %d rows"
              % (differ, seen))
        return 1
    print("ok   uscript-package: every artifact row's emitted body equals the shipped body (%d rows)" % seen)

    # The join's other half: no `Function` payload in any of the 18 packages is carried any more -- every one is
    # an emitter body or a relay from the export's `Children` chain. A writer that silently went back to copying
    # an operator declaration (or any other shape) would leave `carried` non-zero while the emit artifact above
    # still passed, which is the gap this gate closes.
    pemit = os.path.join(ROOT, "inventory", "package_emit.csv")
    if os.path.exists(pemit):
        with open(pemit, newline="", encoding="utf-8") as fh:
            tot = collections.Counter()
            for r in csv.DictReader(fh):
                for col in ("functions", "emitted", "relays", "carried"):
                    tot[col] += int(r[col] or 0)
        if tot["carried"] or tot["functions"] != tot["emitted"] + tot["relays"]:
            print("FAIL uscript-package: %d of %d Function payloads are still carried"
                  % (tot["carried"], tot["functions"]))
            return 1
        print("ok   uscript-package: every Function payload is written (%d emitter + %d relay, 0 carried)"
              % (tot["emitted"], tot["relays"]))
        stot = collections.Counter()
        with open(pemit, newline="", encoding="utf-8") as fh:
            rd = csv.DictReader(fh)
            if "state_pairs_exact" not in (rd.fieldnames or []):
                print("FAIL uscript-package: inventory/package_emit.csv has no state_pairs_exact column "
                      "(regenerate it)")
                return 1
            for r in rd:
                for col in ("state_pairs_exact", "state_pairs_differ", "state_pairs_absent"):
                    stot[col] += int(r.get(col) or 0)
        if stot["state_pairs_differ"] or stot["state_pairs_absent"] or not stot["state_pairs_exact"]:
            print("FAIL uscript-package: %d State payload pair(s) differ and %d absent against %d exact"
                  % (stot["state_pairs_differ"], stot["state_pairs_absent"], stot["state_pairs_exact"]))
            return 1
        print("ok   uscript-package: every State payload's own pair is derived from the class text (%d exact)"
              % stot["state_pairs_exact"])

    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "synth.u")
        pw.synthesize(path, [63, 40, 200])
        pkg = Package(path)
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        want = {}
        for e in pkg.exports:
            blob = pkg.data[e["offset"]:e["offset"] + e["size"]]
            want[e["index"]] = blob + (b"\x5a" * 2 if e["index"] == 0 else b"")
            if e["index"] == 2:
                want[e["index"]] = blob[:-5]
        built, info = pw.relayout_blobs(pkg, want)
        out = os.path.join(tmp, "synth-out.u")
        with open(out, "wb") as fh:
            fh.write(built)
        back = Package(out)
        back.read_names()
        back.read_imports()
        back.read_exports()
        for e in back.exports:
            got = back.data[e["offset"]:e["offset"] + e["size"]]
            if got != want[e["index"]]:
                print("FAIL uscript-package: the multi-payload layout lost export %d" % e["index"])
                return 1
        if info["resized"] != 2:
            print("FAIL uscript-package: %d payloads resized, two were given new lengths" % info["resized"])
            return 1
        print("ok   uscript-package: two of three payloads resized at once, every payload reads back")

        # A drop and an add in one run: the added rows (a function record and its children) sit past the table's
        # end, so the name-level identity check has to count them -- without it the read-back refused every
        # combined run (`1808 records read back, 1806 survived the drop`, measured 2026-12-15).
        rows0 = [("A", "Class:X", "Class:Y", "-"), ("B", "Function:X", "None", "E:A"),
                 ("C", "Function:X", "None", "E:A")]
        rows1 = [rows0[0], rows0[2], ("New", "Function:X", "None", "E:A"),
                 ("NewChild", "IntProperty:X", "None", "E:New")]
        if identity_mismatch(rows0, rows1, {2}, added=2):
            print("FAIL uscript-package: a dropped row plus two added rows was refused: %r"
                  % identity_mismatch(rows0, rows1, {2}, added=2))
            return 1
        if not identity_mismatch(rows0, rows1, {2}):
            print("FAIL uscript-package: two extra tail rows were accepted without the added count")
            return 1
        if not identity_mismatch(rows0, [("WRONG",) + rows1[0][1:]] + rows1[1:], {2}, added=2):
            print("FAIL uscript-package: a renamed surviving record was accepted")
            return 1
        # the run's own rewritten row is named in `changed`: its name is not compared, its place is.
        if identity_mismatch(rows0, [("WRONG",) + rows1[0][1:]] + rows1[1:], {2}, added=2, changed={1}):
            print("FAIL uscript-package: a changed record named by the run was still refused: %r"
                  % identity_mismatch(rows0, [("WRONG",) + rows1[0][1:]] + rows1[1:], {2}, added=2, changed={1}))
            return 1
        # a class rename in the same run: the written name table is read back through the run's own
        # {old: new} map so a row the rename touched still names what it named; a spelling the map does
        # not name stays as the file wrote it (flags carried).
        tnames = [("New", 0x70010), ("Kid", 0x70010)]
        _undo_renames(tnames, {"Old": "New"})
        if tnames != [("Old", 0x70010), ("Kid", 0x70010)]:
            print("FAIL uscript-package: the rename undo did not restore the shipped spelling: %r" % (tnames,))
            return 1
        tnames = [("Other", 0x70010)]
        _undo_renames(tnames, {"Old": "New"})
        if tnames != [("Other", 0x70010)]:
            print("FAIL uscript-package: the rename undo touched a spelling its map does not name")
            return 1
        rrows = [("Old", "-", "E:Base", "-"), ("Kid", "-", "E:Old", "-")]
        if identity_mismatch(rrows, [("Old", "-", "E:Base", "-"), ("Kid", "-", "E:Old", "-")], set()):
            print("FAIL uscript-package: a table that names the shipped spelling was refused")
            return 1
        if not identity_mismatch(rrows, [("Wrong", "-", "E:Base", "-"), ("Kid", "-", "E:Old", "-")], set()):
            print("FAIL uscript-package: a wrong surviving name was accepted after the rename undo")
            return 1
        print("ok   uscript-package: a class rename is undone on the written name table for the identity checks")
        print("ok   uscript-package: a drop plus an add reads back by its surviving prefix and the added tail")

        # The `ScriptText` encoder, dump-free: re-encoding a payload's own text is the payload, and a longer text
        # moves the length field and the payload by exactly that much. The length counts the trailing NUL.
        body = "// banner\r\nclass Gate extends Object;\r\nfunction int Opener()\r\n{\r\n\treturn 1;\r\n}\r\n\r\nfunction int Closer()\r\n{\r\n\treturn 2;\r\n}\r\n"
        raw = b"\x00" * 9 + pw.write_index(len(body) + 1) + body.encode("latin1") + b"\x00"
        if ue2pkg.text_buffer(raw, "synth-text") != body:
            print("FAIL uscript-package: the fixture's own TextBuffer does not read back")
            return 1
        if text_payload(raw, body) != raw:
            print("FAIL uscript-package: re-encoding a TextBuffer's text changed its bytes")
            return 1
        grown = text_payload(raw, body + "// more\r\n")
        if ue2pkg.text_buffer(grown, "synth-text") != body + "// more\r\n" or len(grown) != len(raw) + 9:
            print("FAIL uscript-package: a 9-character longer text did not move the payload by 9 bytes")
            return 1
        print("ok   uscript-package: the TextBuffer payload re-encodes its own text and grows with it")

        # A declaration cut is a text edit: the block goes, the declaration after it keeps every byte of its own
        # text, and the cut is measured in characters and lines (the pair rule's two units).
        cut_text, cut = drop_declaration(body, "Opener")
        if "Opener" in cut_text or "function int Closer()" not in cut_text:
            print("FAIL uscript-package: dropping a declaration did not leave exactly the other one")
            return 1
        if cut[0] != len(body) - len(cut_text) or cut_text != body.replace(body[body.find("function int Opener"):
                                                                             body.find("function int Closer")], ""):
            print("FAIL uscript-package: the declaration cut is not the declaration's own span")
            return 1
        try:
            drop_declaration(body, "Door")
        except ValueError:
            pass
        else:
            print("FAIL uscript-package: a name the text does not declare was cut anyway")
            return 1
        print("ok   uscript-package: a declaration cut removes that block and no other character")

        # A cut and an insert are inverses: the text `declaration_text` takes out is the text `--add` puts back,
        # character for character, and `_block_end` reads a bodyless prototype and a body the same way.
        back, after, start = declaration_text(body, "Opener")
        if after != "Closer" or insert_declaration(cut_text, back, after)[0] != body:
            print("FAIL uscript-package: a cut declaration does not insert back where it was")
            return 1
        # The offset anchor is the drop's own span, and it is the only one that restores a text whose declarations
        # are separated by something other than whitespace: a name anchor puts the cut text after the comment.
        gapped = body.replace("function int Closer", "// banner\r\nfunction int Closer")
        gcut, _gnext, gstart = declaration_text(gapped, "Opener")
        gdropped, _ = drop_declaration(gapped, "Opener")
        if insert_declaration(gdropped, gcut, "@%d" % gstart)[0] != gapped:
            print("FAIL uscript-package: the cut offset does not restore a text with a comment after the cut")
            return 1
        if insert_declaration(gdropped, gcut, "Closer")[0] == gapped:
            print("FAIL uscript-package: the name anchor restored a text whose comment sits between declarations")
            return 1
        proto = "function int Bare();\r\n\r\nfunction int Kept()\r\n{\r\n\treturn 1;\r\n}\r\n"
        got, nxt, _gstart = declaration_text(proto, "Bare")
        if got != "function int Bare();\r\n\r\n" or nxt != "Kept":
            print("FAIL uscript-package: a bodyless prototype is not cut to its semicolon")
            return 1
        print("ok   uscript-package: a cut and an insert are inverses, body or prototype")

        # A new declaration a spec names a `state` for anchors at the end of that state's body -- the closing brace
        # of a braced state, the next header of a brace-less one -- so the record's `Outer` names a state whose
        # body carries the declaration. Both shapes are here because a class text spells both.
        st_text = ("class S extends T;\r\n"
                   "function int H()\r\n{\r\n\treturn 3;\r\n}\r\n"
                   "state A\r\n{\r\n\tfunction int F()\r\n\t{\r\n\t\treturn 1;\r\n\t}\r\n}\r\n"
                   "state B\r\n\tfunction int G()\r\n\t{\r\n\t\treturn 2;\r\n\t}\r\n"
                   "state C\r\n{\r\n\r\n}\r\n")
        new_decl = "function int N()\r\n{\r\n\treturn 9;\r\n}\r\n"
        anchor_a = state_anchor(st_text, "A")
        if st_text[int(anchor_a[1:])] != "}":
            print("FAIL uscript-package: the anchor of a braced state is not its closing brace")
            return 1
        anchor_b = state_anchor(st_text, "B")
        if not st_text[int(anchor_b[1:]):].lower().startswith("state c"):
            print("FAIL uscript-package: the anchor of a brace-less state is not the next state header")
            return 1
        for state_name, anchor in (("A", anchor_a), ("B", anchor_b)):
            placed = insert_declaration(st_text, new_decl, anchor)[0]
            pos = placed.find("function int N")
            if pos < 0 or hr.state_of(hr.state_spans(placed), pos).lower() != state_name.lower():
                print("FAIL uscript-package: the new declaration anchored at %s is not inside state %s"
                      % (anchor, state_name))
                return 1
        try:
            state_anchor(st_text, "D")
        except ValueError:
            pass
        else:
            print("FAIL uscript-package: a state the text does not declare answered an anchor")
            return 1
        print("ok   uscript-package: a state declaration anchors inside its own state body, braced or not")

        # Name-table removal is deferred to `prune_names`: the pop helpers record a candidate and the
        # prune removes the unreferenced ones wherever they sit, shifting every name-index site.
        import types as _types

        class _NPk(_types.SimpleNamespace):
            def name(self, i):
                return self.names[i][0] if 0 <= i < len(self.names) else "?"

            def class_name_of(self, e):
                return getattr(self, "_kinds", {}).get(e["index"] + 1)

        def _np(names, front_vals):
            ns = _NPk(names=[(n, 0) for n in names],
                      exports=[{"index": 0, "name": front_vals[-1], "offset": 0, "size": 20}],
                      imports=[], path="probe.u", data=b"")
            ns._kinds = {1: "Function"}
            pay = b"".join(pw.write_index(v) for v in front_vals) + b"\x00" * 4
            return ns, {0: pay}

        st_t = Stats()
        st_t["name_count0"] = 5
        fake, fblobs = _np(["None", "Kept", "Dostuff", "Count", "Tag"], [0, 0, 0, 0, 0, 4])
        pop_name_tail(fake, {"c": "class C;"}, 2, None, st_t)
        _pr = prune_names(fake, {1: "Function"}, fblobs, st_t)
        if (_pr or [n[0] for n in fake.names] != ["None", "Kept", "Count", "Tag"]
                or sd.read_index(fblobs[0], 5)[0] != 3 or st_t.get("names_removed") != 1):
            print("FAIL uscript-package: prune_names left %r / %r / %r"
                  % (_pr, fake.names, fblobs[0].hex()))
            return 1
        st_t = Stats()
        st_t["name_count0"] = 5
        fake, fblobs = _np(["None", "Kept", "Dostuff", "Count", "Tag"], [0, 0, 0, 0, 0, 2])
        pop_name_tail(fake, {"c": "class C;"}, 2, None, st_t)
        _pr = prune_names(fake, {1: "Function"}, fblobs, st_t)
        if _pr or len(fake.names) != 5:
            print("FAIL uscript-package: prune_names removed a name a front still names")
            return 1
        st_t = Stats()
        st_t["name_count0"] = 1
        st_t["name_tokens_removed"] = {"count"}
        st_t["name_floor"] = 4
        fake, fblobs = _np(["None", "Kept", "Dostuff", "Count", "Tag"], [0, 0, 0, 0, 0, 4])
        _pr = prune_names(fake, {1: "Function"}, fblobs, st_t)
        if _pr or len(fake.names) != 5:
            print("FAIL uscript-package: prune_names went below the add's name floor: %r" % (fake.names,))
            return 1
        del st_t["name_floor"]
        _pr = prune_names(fake, {1: "Function"}, fblobs, st_t)
        if _pr or [n[0] for n in fake.names] != ["None", "Kept", "Dostuff", "Tag"]:
            print("FAIL uscript-package: prune_names kept an unreferenced removed-token name")
            return 1
        print("ok   uscript-package: a drop's released name is pruned wherever it sits, renumbering every site")
        st_t = Stats()
        st_t["name_count0"] = 5
        fake, fblobs = _np(["None", "Kept", "Dostuff", "Count", "Tag"], [0, 0, 0, 0, 0, 64])
        _n64 = len(fblobs[0])
        pop_name_tail(fake, {"c": "class C;"}, 2, None, st_t)
        _pr = prune_names(fake, {1: "Function"}, fblobs, st_t)
        if (_pr or [n[0] for n in fake.names] != ["None", "Kept", "Count", "Tag"]
                or fake.exports[0]["name"] != 63 or len(fblobs[0]) != _n64 - 1
                or sd.read_index(fblobs[0], 5)[0] != 63
                or st_t.get("name_prune_width_shrunk") != 1):
            print("FAIL uscript-package: prune_names across a compact width: %r / %r / %r"
                  % (_pr, fake.names, fblobs[0].hex()))
            return 1
        st_t = Stats()
        st_t["name_count0"] = 5
        fake, fblobs = _np(["None", "Kept", "Dostuff", "Count", "Tag"], [0, 0, 0, 0, 0, 64])
        pop_name_tail(fake, {"c": "class C;"}, 2, None, st_t)
        _pr = prune_names(fake, {1: "Function"}, fblobs, st_t, keep_widths=True)
        if (_pr or len(fake.names) != 5 or st_t.get("name_prune_kept_width") != 1
                or sd.read_index(fblobs[0], 5)[0] != 64):
            print("FAIL uscript-package: prune_names keep_widths kept a width-crossing entry: %r / %r / %s"
                  % (_pr, fake.names, st_t.get("name_prune_kept_width")))
            return 1

        # The cascade's arithmetic, on a synthetic table: a `Function` at export 3 owns exports 4 and 5, a record
        # above the cut (7) is named by another front, and two records sit **below** it (1, 2) so the shift is not
        # "minus one everywhere". Every positive reference moves by the number of removed records below it, in one
        # pass -- the case a one-record `renumber_after_removal` could not express.
        names = ["n%d" % i for i in range(12)]
        import types
        synth = types.SimpleNamespace(path="synth-cascade.u", names=names, imports=[], data=b"")

        def front(values):
            return b"".join(pw.write_index(v) for v in values)

        def row(index, name, outer=0, cls=-1, sup=0):
            return {"index": index, "name": name, "outer": outer, "class": cls, "super": sup,
                    "flags": 0, "size": 0, "offset": 0}

        synth.exports = [row(0, 9), row(1, 10), row(2, 11, outer=1), row(3, 9, outer=3),
                         row(4, 10, outer=3), row(5, 11, outer=1), row(6, 11, outer=1)]
        synth_blobs = {0: front([0, 0, 2, 6, 9]) + b"\x00" * 8,      # class A: Children names export 6
                       1: b"\x00" * 9,                               # a TextBuffer carries no front
                       2: front([0, 0, 0, 4, 11]) + b"\x00" * 8,     # F: Children names its first parameter
                       3: front([3, 0, 0, 0, 9]) + b"\x00" * 8,
                       4: front([3, 0, 0, 0, 10]) + b"\x00" * 8,
                       5: front([0, 0, 7, 0, 11]) + b"\x00" * 8,     # G's Next names export 7, above the cut
                       6: front([0, 0, 0, 0, 11]) + b"\x00" * 8}
        keep = [synth.exports[0], synth.exports[1], synth.exports[5], synth.exports[6]]
        st = Stats()
        moved, problems = renumber_after_removal(types.SimpleNamespace(**{**synth.__dict__,
                                                                          "exports": keep}),
                                                 {0: synth_blobs[0], 1: synth_blobs[1],
                                                  5: synth_blobs[5], 6: synth_blobs[6]},
                                                 {3, 4, 5}, st)
        if problems:
            print("FAIL uscript-package: a three-record cascade refused a table it should shift: %s" % problems[0])
            return 1
        if [e["index"] for e in keep] != [0, 1, 2, 3] or keep[2]["outer"] != 1 or keep[3]["outer"] != 1:
            print("FAIL uscript-package: the cascade indexes are %s, two were removed below and above"
                  % [e["index"] for e in keep])
            return 1
        gvals, _ = front_at(moved[2], 11)
        avals, _ = front_at(moved[0], 9)
        if gvals[:3] != [0, 0, 4] or avals[3] != 3:
            print("FAIL uscript-package: the cascade fronts are %s and %s, want Next 7 -> 4 and Children 6 -> 3"
                  % (gvals, avals))
            return 1
        bad = [row(0, 9, cls=3)]
        _b, refused = renumber_after_removal(types.SimpleNamespace(**{**synth.__dict__, "exports": bad}),
                                            {0: synth_blobs[0]}, {3, 4, 5}, Stats())
        if not refused or "class" not in refused[0]:
            print("FAIL uscript-package: a record whose class is removed was shifted onto another record")
            return 1
        print("ok   uscript-package: a cascade shifts every reference by the cuts below it, and refuses a dangling one")

        # A front's length is its kind's, not the first value that equals the export's name index: a `Super` that
        # lands on the export's own name index (`GUIListBox` 376 against name index 376 after a cascade renumber)
        # stopped a first-match read one value in, so its `ScriptText`/`Children` values stayed stale and the
        # added package differed in two payloads. The same bytes read at the kind's length are the whole front.
        collided = front([9, 0, 30, 31, 9]) + b"\x00" * 8
        got, _end = front_at(collided, 9)
        v5, end5 = front_at(collided, 9, FRONT_LEN["Class"])
        moved5 = set_front(collided, 9, {3: 40}, FRONT_LEN["Class"])
        if (len(got) != 1 or v5 != [9, 0, 30, 31, 9] or end5 >= len(collided)
                or front_at(moved5, 9, FRONT_LEN["Class"])[0][:4] != [9, 0, 30, 40]
                or front_at(moved5, 9)[0] != [9]):
            print("FAIL uscript-package: a front whose earlier value is the name index is not read at its kind's length")
            return 1
        print("ok   uscript-package: a front is read at its kind's length, so a value equal to the name index ends nothing")

        # A compiled defaults stream spliced after a drop is in the shipped numbering and has to move with the
        # table: the splice calls the same shift, and a width change or a reference to a removed record refuses.
        ctx2 = class_defaults_ctx()
        de2, supers2, _decl2, props_meta2, _classes2, _structs2 = ctx2
        meta_of = de2.prop_meta_for("Core.Object", supers2, props_meta2)
        blob = b"\x4a" * 4 + pw.write_index(7) + b"\x5a" * 2
        obj_prop = [{"name": "Owner", "type": "Object", "value_offset": 0}]
        shifted, moved_n, ref_prob = shift_defaults_refs(blob, 4, obj_prop, [3, 4, 5], meta_of, ctx2)
        got_v, _ctx = ps.read_index(shifted, 4)
        if moved_n != 1 or ref_prob or got_v != 4 or shifted[:4] != b"\x4a" * 4 or shifted[5:] != b"\x5a" * 2:
            print("FAIL uscript-package: a compiled defaults reference 7 with 3,4,5 gone read %s (moved %d)"
                  % (got_v, moved_n))
            return 1
        wide = b"\x00" * 2 + pw.write_index(70)
        _w, w_moved, w_prob = shift_defaults_refs(wide, 2, obj_prop, [10, 11, 12, 13, 14, 15, 16], meta_of, ctx2)
        if w_moved or not w_prob or "width" not in w_prob[0]:
            print("FAIL uscript-package: a compiled defaults reference that changes width was not refused")
            return 1
        _d, d_moved, d_prob = shift_defaults_refs(blob, 4, obj_prop, [7], meta_of, ctx2)
        if d_moved or not d_prob or "removed record 7" not in d_prob[0]:
            print("FAIL uscript-package: a compiled defaults reference to a removed record was not refused")
            return 1
        print("ok   uscript-package: a compiled defaults stream shifts with a drop, and a width change or a gone ref refuses")

        # A state declaration's spec names its state (`PACKAGE/CLASS.STATE.FUNCTION`) and the cut narrows to that
        # state's body: a class that spells one function name at class level and again inside a state has two
        # records, and cutting the wrong one would write a package no compiler would produce.
        stext = ("class Gate extends Object;\r\n\r\nfunction bool KeyEvent()\r\n{\r\n\treturn true;\r\n}\r\n\r\n"
                 "state Visible\r\n{\r\n\tfunction bool KeyEvent()\r\n\t{\r\n\t\treturn false;\r\n\t}\r\n}\r\n")
        if split_decl_spec("Engine/Weapon.Spectating.Fire") != ("Engine", "Weapon", "Spectating", "Fire"):
            print("FAIL uscript-package: a state declaration spec does not split into package, class, state, function")
            return 1
        if split_decl_spec("SGPageBase.InitComponent", "StargateMenus") != ("StargateMenus", "SGPageBase", None,
                                                                             "InitComponent"):
            print("FAIL uscript-package: a class-level declaration spec did not take its package from the default")
            return 1
        try:
            drop_declaration(stext, "KeyEvent")
        except ValueError:
            pass
        else:
            print("FAIL uscript-package: a name spelled at class level and in a state was cut without a state")
            return 1
        cut_vis, _cut_info = drop_declaration(stext, "KeyEvent", state="Visible")
        if "state Visible" not in cut_vis or "return true;" not in cut_vis or "return false" in cut_vis:
            print("FAIL uscript-package: a state cut did not remove that state's body alone")
            return 1
        dvis, _dnxt, _dstart = declaration_text(stext, "KeyEvent", state="Visible")
        if "return false;" not in dvis or "return true;" in dvis:
            print("FAIL uscript-package: declaration_text with a state read the wrong declaration: %r" % dvis)
            return 1
        print("ok   uscript-package: a state declaration is named by its state and cut from that state's body")

        # A `ClassProperty`'s payload carries two references: the metaclass, then the class. One reference made
        # the parameter record one byte short (`DamageType` in `BotEnemy.Ranged.NotifyTakeHit`), and the corpus's
        # 423 function-owned ClassProperty records all read the two-ref shape.
        cp = property_payload(0, 0x80, ref=-67, dim=1, meta=-20)
        want_cp = (b"\x00\x00\x00" + struct.pack("<i", 1) + struct.pack("<I", 0x80) + b"\x00"
                   + pw.write_index(-20) + pw.write_index(-67))
        if cp != want_cp or property_payload(0, 0x80, ref=-67, dim=1) == want_cp:
            print("FAIL uscript-package: a ClassProperty payload is not its metaclass then its class")
            return 1
        print("ok   uscript-package: a ClassProperty carries its metaclass and then its class")

        # The relink's owner lookup, on the shape that named the wrong class: a cascade whose removed records sit
        # **below** the member's owner, so a list index read off the shortened list is not an export number.
        # `CoopPlayerPanel.Timer`'s predecessor is export 1367, its class is 394, and five of the eight records that
        # cascade removes sit below the class -- the relink recorded `StatusLB`, the export that slid into index 393.
        owner_rows = [row(i, i) for i in range(12)]
        owner_rows[7]["outer"] = 9                     # export 8 is a member of the class the table holds at 9
        survived = [e for e in owner_rows if e["index"] + 1 not in (2, 3)]
        renamed = lambda e: names[e["name"]]           # noqa: E731
        got = owner_map(owner_rows, renamed).get(owner_rows[7]["outer"])
        slipped = renamed(survived[owner_rows[7]["outer"] - 1])
        if got != names[8] or slipped == got:
            print("FAIL uscript-package: the relink's owner map read %r and the shrunken list's index read %r"
                  % (got, slipped))
            return 1
        print("ok   uscript-package: the relink names the owner by export number, not by its place in the cut list")

        # A table that loses its last record: the export count in the header follows the model, and every payload
        # that is left reads back at the offset the re-laid table names.
        drop_path = os.path.join(tmp, "synth-drop.u")
        pkg2 = Package(path)
        pkg2.read_names()
        pkg2.read_imports()
        pkg2.read_exports()
        keep = {e["index"]: pkg2.data[e["offset"]:e["offset"] + e["size"]] for e in pkg2.exports[:-1]}
        last = pkg2.exports[-1]
        pkg2.exports.remove(last)
        built, _info = pw.relayout_blobs(pkg2, keep, counts={"exports": len(pkg2.exports)})
        with open(drop_path, "wb") as fh:
            fh.write(built)
        back2 = Package(drop_path)
        back2.read_names()
        back2.read_imports()
        back2.read_exports()
        if back2.export_count != len(pkg2.exports) or len(back2.exports) != len(pkg2.exports):
            print("FAIL uscript-package: a dropped record left the header's export count at %d" % back2.export_count)
            return 1
        for e in back2.exports:
            if back2.data[e["offset"]:e["offset"] + e["size"]] != keep[e["index"]]:
                print("FAIL uscript-package: export %d did not survive the dropped record" % (e["index"] + 1))
                return 1
        print("ok   uscript-package: dropping the last export rewrites the count and keeps every other payload")

        # A property payload's tail is a Category name index, a two-byte field when the Net flag (0x20) is set, and
        # the kind's type reference(s) -- not `0x00` + ref. The old read refused every class-level property whose
        # `var(X)` named a category (163 of StargateMenus's 252), so its type reference stayed stale on a drop.
        def prop_bytes(next_v, dim, flags, cat, refs, net=None):
            out = front([0, 0, next_v]) + struct.pack("<i", dim) + struct.pack("<I", flags)
            out += pw.write_index(cat)
            if net is not None:
                out += struct.pack("<H", net)
            out += b"".join(pw.write_index(v) for v in refs)
            return out

        plain = prop_bytes(0, 1, 0x1, 5, [3])
        _v0, end0 = prop_front(plain)
        tail = property_tail(plain, end0)
        net = prop_bytes(0, 1, 0x20 | 0x1, 7, [3], net=1226)
        _v1, end1 = prop_front(net)
        tail_net = property_tail(net, end1)
        prim = prop_bytes(0, 1, 0, 4, [])
        _v2, end2 = prop_front(prim)
        tail_prim = property_tail(prim, end2)
        if (tail is None or tail[0] != 5 or [v for _s, v in tail[2]] != [3]
                or tail_net is None or tail_net[0] != 7 or [v for _s, v in tail_net[2]] != [3]
                or tail_prim is None or tail_prim[2]):
            print("FAIL uscript-package: a property tail is not category + (net field) + refs: %r %r %r"
                  % (tail, tail_net, tail_prim))
            return 1
        if tail[2][0][0] != len(plain) - 1:
            print("FAIL uscript-package: the property tail's ref offset is %d, want %d"
                  % (tail[2][0][0], len(plain) - 1))
            return 1
        print("ok   uscript-package: a property payload tail is its Category, an optional net field, then its refs")

        # An array-valued defaults tag: a compact count then untagged elements whose width is the declared inner
        # type. Object elements are compact refs to shift; a region that does not tile exactly is counted, not read.
        ctx_t = (None, {}, {}, {}, {"sound"}, {"somestruct"})
        arr = pw.write_index(2) + pw.write_index(5) + pw.write_index(9)
        hits_t = []
        st_t = collections.Counter()
        walk_array_refs(arr, None, 0, len(arr), "Sound", hits_t, ctx_t, st_t)
        bad_arr = pw.write_index(1) + pw.write_index(5) + b"\x00"
        hits_bad = []
        st_bad = collections.Counter()
        walk_array_refs(bad_arr, None, 0, len(bad_arr), "Sound", hits_bad, ctx_t, st_bad)
        hits_none = []
        st_none = collections.Counter()
        walk_array_refs(arr, None, 0, len(arr), None, hits_none, ctx_t, st_none)
        if ([v for _o, v in hits_t] != [5, 9] or hits_bad or st_bad["defaults_arrays_unread"] != 1
                or hits_none or st_none["defaults_arrays_unread"] != 1):
            print("FAIL uscript-package: an array tag's elements are not walked by the declared inner type: %r %r %r"
                  % (hits_t, hits_bad, hits_none))
            return 1
        print("ok   uscript-package: an array-valued defaults tag is walked by its inner type, a non-tiling one counted")

        # A nested array tag takes the struct member's declared type: the tag names the struct, the struct's own
        # declaration names the array's element type (`inventory/struct_members.csv`, `objectarray.objects`).
        ctx_n = (_module("defaults_emit", "defaults-emit.py"), {}, {}, {}, {"object"}, {"somestruct"})
        nested = [{"name": "Holder", "type": "Struct", "struct": "ObjectArray", "value_offset": 0,
                   "fields": [{"name": "Objects", "type": "Array", "size": len(arr), "value_offset": 0}]}]
        hits_nest = []
        st_nest = collections.Counter()
        _walk_defaults_refs(arr, None, nested, 0, hits_nest, ctx_n, st_nest, None, True)
        unknown = [{"name": "Holder", "type": "Struct", "struct": "NotACensusStruct", "value_offset": 0,
                    "fields": [{"name": "Objects", "type": "Array", "size": len(arr), "value_offset": 0}]}]
        hits_unk = []
        st_unk = collections.Counter()
        _walk_defaults_refs(arr, None, unknown, 0, hits_unk, ctx_n, st_unk, None, True)
        if ([v for _o, v in hits_nest] != [5, 9] or st_nest["defaults_arrays_unread"]
                or hits_unk or st_unk["defaults_arrays_unread"] != 1):
            print("FAIL uscript-package: a nested array tag is not walked by its struct member's declared type: "
                  "%r %r %r %r" % (hits_nest, st_nest, hits_unk, st_unk))
            return 1
        print("ok   uscript-package: an array tag nested in a struct is walked by its member's declared type")

        # The subobject locator's two rules: a whole-payload one-tag block is vouched (the shape 180 of the
        # corpus's subobject blocks have, which the two-property floor withheld), and a trailing byte, an
        # undeclared name or a contradicting tag type is refused rather than called a block.
        ctx_sub = class_defaults_ctx()
        de_sub = ctx_sub[0]

        class _StubPkg:
            def __init__(self, data):
                self.data = data

            def name(self, i):
                return ["None", "VBits", "NotAProp"][i]

        good = b"\x01\x01\x2a\x00"              # name VBits, Byte value 42, None terminator
        one, _why = subobject_block(_StubPkg(good), {"offset": 0, "size": len(good)}, "Texture", de_sub,
                                    ctx_sub[1], ctx_sub[2])
        if not one or not one[2] or one[1] != 0 or len(one[0]) != 1 or one[0][0]["name"] != "VBits":
            print("FAIL uscript-package: a whole-payload one-tag subobject block was not vouched: %r" % (one,))
            return 1
        for label, payload in (("trailing byte", good + b"\x99"),
                               ("undeclared name", b"\x02\x01\x2a\x00"),
                               ("contradicted type", b"\x01\x24" + b"\x00" * 5)):
            got_bad, _w = subobject_block(_StubPkg(payload), {"offset": 0, "size": len(payload)}, "Texture",
                                          de_sub, ctx_sub[1], ctx_sub[2])
            if got_bad is not None:
                print("FAIL uscript-package: a %s one-tag payload was read as a serialized block: %r"
                      % (label, got_bad))
                return 1
        print("ok   uscript-package: a whole-payload one-tag subobject block is vouched, three impostors refused")

        # `--defaults-dir` reads a class manifest and a subobject table; the subobject row is keyed by its
        # container class and its own name so `rebuild_package` can find the export after renumbering.
        sd_dir = os.path.join(tmp, "streams-sub")
        os.makedirs(os.path.join(sd_dir, "Alpha"), exist_ok=True)
        with open(os.path.join(sd_dir, "manifest.csv"), "w", newline="") as fh:
            fh.write("package,class,start,length,shipped_length,stream,sha256\n")
        with open(os.path.join(sd_dir, "subobjects.csv"), "w", newline="") as fh:
            fh.write("package,class,subobject,start,length,shipped_length,stream,sha256\n")
            fh.write("Alpha,Panel,Header,0,3,3,Alpha/Panel.Header.props,abc\n")
        with open(os.path.join(sd_dir, "Alpha", "Panel.Header.props"), "wb") as fh:
            fh.write(b"\x01\x02\x00")
        d_cls, d_sub = defaults_streams(sd_dir, "Alpha")
        if d_cls or d_sub.get(("panel", "header")) != (0, 3, b"\x01\x02\x00"):
            print("FAIL uscript-package: defaults_streams did not read the subobject table: %r %r"
                  % (d_cls, d_sub))
            return 1
        print("ok   uscript-package: defaults_streams reads the class manifest and the subobject table")

        # A pending name from the defaults compiler: the reader takes the rows for its package only and the
        # check refuses an index whose table entry spells another name (or is past the table).
        with open(os.path.join(sd_dir, "pending.csv"), "w", newline="") as fh:
            fh.write("package,class,name,index\n")
            fh.write("Alpha,Panel,ProbeVal,22\nBeta,Other,ProbeOther,3\n")

        class _NamePkg:
            names = [("None",), ("Health",)]

            def name(self, i):
                if not 0 <= i < len(self.names):
                    raise IndexError(i)
                return self.names[i][0]

        pn = pending_names(sd_dir, "Alpha")
        if pn != [("panel", "ProbeVal", 22)]:
            print("FAIL uscript-package: pending_names read %r" % (pn,))
            return 1
        _np = _NamePkg()
        if pending_problem(_np, [("panel", "ProbeVal", 22)]) is None:
            print("FAIL uscript-package: a pending index past the name table was not refused")
            return 1
        _np.names.append(("ProbeVal",))
        if pending_problem(_np, [("panel", "ProbeVal", 22)]) is None:
            print("FAIL uscript-package: a pending index that lands on the wrong name was not refused")
            return 1
        if pending_problem(_np, [("panel", "ProbeVal", 2)]) is not None:
            print("FAIL uscript-package: a pending index that lands on its own name was refused: %r"
                  % pending_problem(_np, [("panel", "ProbeVal", 2)]))
            return 1
        print("ok   uscript-package: pending_names reads one package, pending_problem checks the appended index")

        # A pending row is appended at its recorded index before the add path runs, in index order, so two
        # classes' added properties land on the two indices the defaults compiler predicted.
        class _PendPkg:
            names = [("None",), ("Health",)]

            def name(self, i):
                return self.names[i][0]

        _pp = _PendPkg()
        _pst = {}
        if append_pending_names(_pp, [("panel", "ProbeTwo", 3), ("panel", "ProbeVal", 2)], _pst, "Alpha"):
            print("FAIL uscript-package: appending two pending names was refused")
            return 1
        if [n for n, _f in _pp.names[2:]] != ["ProbeVal", "ProbeTwo"] or _pst.get("add_names") != 2:
            print("FAIL uscript-package: pending names landed at %r (st %r)" % (_pp.names, _pst))
            return 1
        _bad = _PendPkg()
        if not append_pending_names(_bad, [("panel", "ProbeVal", 3)], {}, "Alpha"):
            print("FAIL uscript-package: a pending index past the table was not refused")
            return 1
        print("ok   uscript-package: append_pending_names places the pending rows at their recorded indices")

        # `--only` is the change loop's half of a `--dump` walk: it filters the directory to the named packages
        # (with or without `.u`, any case), refuses a name the dump does not carry rather than writing zero
        # packages and exiting 0, and leaves the unfiltered walk alone.
        import contextlib
        import io
        od = os.path.join(tmp, "only-dump")
        os.makedirs(od, exist_ok=True)
        for fn in ("Alpha.u", "Beta.u"):
            open(os.path.join(od, fn), "wb").close()

        def _paths(**kw):
            return [os.path.basename(x) for x in package_paths(argparse.Namespace(package=None, dump=od, **kw))]

        if _paths(only=None) != ["Alpha.u", "Beta.u"] or _paths(only="alpha") != ["Alpha.u"] \
                or _paths(only="Alpha.u,beta") != ["Alpha.u", "Beta.u"]:
            print("FAIL uscript-package: the --only filter does not select the named packages: %r %r %r"
                  % (_paths(only=None), _paths(only="alpha"), _paths(only="Alpha.u,beta")))
            return 1
        with contextlib.redirect_stdout(io.StringIO()) as _buf:
            gone = _paths(only="NoSuchPkg")
        if gone != [] or "names no package present in the dump" not in _buf.getvalue():
            print("FAIL uscript-package: --only on an absent package answered %r without naming it" % (gone,))
            return 1
        print("ok   uscript-package: --only filters a dump to the named packages and refuses an absent one")

        # The change loop's text half: `--tree-drop` cuts a declaration out of the tree file with the writer's own
        # rule and `--tree-add` appends a declaration file, newlines and the UTF-8-of-bytes encoding preserved.
        tdir = os.path.join(tmp, "tree", "Synth")
        os.makedirs(tdir)
        tfile = os.path.join(tdir, "Gate.uc")
        with open(tfile, "w", encoding="utf-8", newline="") as fh:
            fh.write(body)
        ns = argparse.Namespace(tree=os.path.join(tmp, "tree"), tree_drop=["Synth/Gate.Opener"], tree_add=None)
        with contextlib.redirect_stdout(io.StringIO()):
            rc_drop = run_tree_edits(ns)
        if rc_drop or open(tfile, encoding="utf-8", newline="").read() != cut_text:
            print("FAIL uscript-package: --tree-drop did not cut the declaration out of the tree file")
            return 1
        ns = argparse.Namespace(tree=os.path.join(tmp, "tree"), tree_drop=["Synth/Gate.Door"], tree_add=None)
        with contextlib.redirect_stdout(io.StringIO()):
            rc_miss = run_tree_edits(ns)
        if rc_miss == 0:
            print("FAIL uscript-package: --tree-drop cut a declaration the text does not carry")
            return 1
        with open(tfile, "w", encoding="utf-8", newline="") as fh:
            fh.write(body)
        dfile = os.path.join(tmp, "decl.uc")
        with open(dfile, "w", encoding="utf-8", newline="") as fh:
            fh.write(new_decl)
        ns = argparse.Namespace(tree=os.path.join(tmp, "tree"), tree_drop=None,
                                tree_add=["Synth/Gate.N=" + dfile])
        with contextlib.redirect_stdout(io.StringIO()):
            rc_add = run_tree_edits(ns)
        got_tree = open(tfile, encoding="utf-8", newline="").read()
        if rc_add or got_tree != body + new_decl or "\r\n" not in got_tree:
            print("FAIL uscript-package: --tree-add did not append the declaration with its newlines")
            return 1
        print("ok   uscript-package: --tree-drop/--tree-add edit the tree file with the writer's own rule")

        # A declaration drop applies to the tree's own text when the same run names the class in `--edit`:
        # `tools/build.sh` skips `--tree-drop` for an edited class, so the tree still carries the declaration.
        # A drop-only tree already cut for every drop on the class is the final text beside the shipped cut.
        _base = ("class Gate extends Actor;\r\n\r\nfunction int Opener()\r\n{\r\n\treturn 1;\r\n}\r\n\r\n"
                 "function int Door()\r\n{\r\n\treturn 2;\r\n}\r\n\r\n")
        _ed, _cut, _err = tree_derived(_base, None, lambda t: drop_declaration(t, "Opener"))
        if _err or _ed is None or "Opener" in _ed or "Door" not in _ed:
            print("FAIL uscript-package: tree_derived with no tree did not cut the shipped text")
            return 1
        _pre = drop_declaration(_base, "Opener")[0]
        _ed, _cut, _err = tree_derived(_base, _pre, lambda t: drop_declaration(t, "Opener"))
        if _err or _ed != _pre:
            print("FAIL uscript-package: tree_derived did not take a tree that already carries the cut")
            return 1
        _edited_tree = _base.replace("class Gate extends Actor;", "class Gate extends Actor config(Engine);", 1)
        _ed, _cut, _err = tree_derived(_base, _edited_tree, lambda t: drop_declaration(t, "Opener"))
        if _err or _ed != drop_declaration(_edited_tree, "Opener")[0] or "config(Engine)" not in _ed:
            print("FAIL uscript-package: tree_derived did not cut the --edit's own text")
            return 1
        _both = drop_declaration(drop_declaration(_base, "Opener")[0], "Door")[0]
        _ed, _cut, _err = tree_derived(_base, _both, lambda t: drop_declaration(t, "Opener"))
        if _err or _ed != _both or _cut != drop_declaration(_base, "Opener")[1]:
            print("FAIL uscript-package: tree_derived did not take a tree already cut for two drops")
            return 1
        # A cascade CSV names the shipped class spelling; a same-run rename writes the new name index and
        # `apply_class_name_edits` records `class_name_alias[new] = old`, so the lookup matches either.
        _cspkg = types.SimpleNamespace(
            name=lambda i: ["None", "ProbeNew", "ProbeOld", "Function"][i],
            class_name_of=lambda e: "Class" if e["index"] == 0 else "Function",
            exports=[{"index": 0, "outer": 0, "name": 1, "super": 0},
                     {"index": 1, "outer": 1, "name": 3, "super": 0}])
        _cst = {"class_name_alias": {"probenew": "ProbeOld"}}
        if cascade_class_export(_cspkg, "probeold", _cst) is not _cspkg.exports[0] \
                or cascade_class_export(_cspkg, "probenew", _cst) is not _cspkg.exports[0] \
                or cascade_class_export(_cspkg, "probenew", {}) is not _cspkg.exports[0] \
                or cascade_class_export(_cspkg, "other", _cst) is not None:
            print("FAIL uscript-package: cascade_class_export does not read the rename alias")
            return 1
        print("ok   uscript-package: tree_derived cuts the edited tree text and cascade_class_export reads the rename alias")
        # A cascade row names a class the run also edits (a rename or a body edit) when its own declaration
        # fields do not move: the own edit leaves the payload shipped and the ancestor's delta is the row's.
        # A class whose own words/Within/base move is the own edit's and gets no row, so the two never both write.
        _w = {("p", "a"): ("native",), ("p", "b"): ("native",), ("p", "c"): ("native",)}
        _sup = {("p", "a"): ("", ""), ("p", "b"): ("p", "a"), ("p", "c"): ("p", "b")}
        _wv = {("p", "a"): ("native", "safereplace", "config(probe)")}
        _fr, _gr = cascade_rows_for(("p", "b"), {("p", "b")}, {}, _w, _wv, {}, {}, _sup)
        _fr_c, _gr_c = cascade_rows_for(("p", "c"), {("p", "b")}, {}, _w, _wv, {}, {}, _sup)
        if not _fr or _fr[2:] != (0x12, 0x52) or dict(_gr).get("cfg") != "probe" \
                or not _fr_c or _fr_c[2:] != (0x12, 0x52) or dict(_gr_c).get("cfg") != "probe":
            print("FAIL uscript-package: cascade_rows_for did not emit a row for a renamed cascade descendant")
            return 1
        _fr2, _gr2 = cascade_rows_for(("p", "b"), {("p", "b")}, {}, _w,
                                      {("p", "a"): _w[("p", "a")], ("p", "b"): ("native", "placeable")},
                                      {}, {}, _sup)
        if _fr2 is not None or _gr2:
            print("FAIL uscript-package: cascade_rows_for emitted a row for an edited class whose own declaration moves")
            return 1
        print("ok   uscript-package: cascade_rows_for emits a row for an edited class whose declaration stays and skips one that moves")
        # The plan's `--decl-edits` rows: every edit's new declaration fields, its base, and `own_path`
        # (the classes the plan leaves to the writer's own path). A class the same run edits while an
        # ancestor's edit moves it keeps no cascade row, and `changed_flag_descendants` reads the run's own
        # words so a descendant that spells the moved word itself is not reported as moving.
        _ow = {("p", "root"): (), ("p", "base"): ("native", "safereplace"),
               ("p", "kid"): ("native",), ("p", "own"): ("native",)}
        _osup = {("p", "root"): ("", ""), ("p", "base"): ("p", "root"),
                 ("p", "kid"): ("p", "base"), ("p", "own"): ("p", "base")}
        _dorig = globals().get("_DECL_EDITS")
        with tempfile.TemporaryDirectory() as _otd:
            _bfile = os.path.join(_otd, "Base.uc")
            _ofile = os.path.join(_otd, "Own.uc")
            with open(_bfile, "w", encoding="utf-8", newline="") as _fh:
                _fh.write("class Base extends Root native;\r\n")
            with open(_ofile, "w", encoding="utf-8", newline="") as _fh:
                _fh.write("class Own extends Base native safereplace;\r\n")
            _op = plan_class_edits(["p/Base=" + _bfile, "p/Own=" + _ofile],
                                   words=_ow, sup=_osup, withins={},
                                   pkgs_map={"root": ["p"], "base": ["p"], "kid": ["p"], "own": ["p"]})
            if ([r[1] for r in _op["decl_rows"]] != ["base", "own"]
                    or _op["decl_rows"][0][6] != "yes" or _op["decl_rows"][1][6] != "yes"
                    or _op["decl_rows"][0][2] != "native" or _op["decl_rows"][0][4:6] != ("p", "root")
                    or _op["decl_rows"][1][2] != "native safereplace"
                    or _op["decl_rows"][1][4:6] != ("p", "base")
                    or [r[1] for r in _op["flag_rows"]] != ["kid"]):
                print("FAIL uscript-package: plan_class_edits decl_rows read %r / %r"
                      % (_op["decl_rows"], _op["flag_rows"]))
                return 1
            _ocsv = os.path.join(_otd, "decl.csv")
            with open(_ocsv, "w", encoding="utf-8", newline="") as _fh:
                _fh.write("package,class,words,within,base_package,base_class,own_path\n")
                for _r in _op["decl_rows"]:
                    _fh.write(",".join(str(x) for x in _r) + "\n")
            _posted = load_decl_edits(_ocsv)
            if _posted.get(("p", "own")) != (("native", "safereplace"), "", ("p", "base"), True) \
                    or _posted.get(("p", "base")) != (("native",), "", ("p", "root"), True):
                print("FAIL uscript-package: load_decl_edits read %r" % (_posted,))
                return 1
            globals()["_DECL_EDITS"] = _posted
            try:
                _wf, _wif, _ov = decl_edit_tables(_ow, {}, _osup)
                _cm = changed_flag_descendants(("p", "base"), ("native", "safereplace"), ("native",),
                                               words=_ow, sup=_osup, words_new=_wf, over=_ov)
            finally:
                globals()["_DECL_EDITS"] = _dorig
            _oldk = class_flag_expected(("native",), [("native", "safereplace")]) & CLASS_FLAG_MASK
            _newk = class_flag_expected(("native",), [("native",)]) & CLASS_FLAG_MASK
            if _ov.get(("p", "own")) != ("p", "base") or _wf.get(("p", "own")) != ("native", "safereplace") \
                    or _cm.get(("p", "kid")) != (_oldk, _newk) or ("p", "own") in _cm:
                print("FAIL uscript-package: decl_edit_tables/changed_flag_descendants read %r / %r"
                      % (_cm, _ov))
                return 1
        print("ok   uscript-package: the plan writes every edit's declaration rows and changed_flag_descendants reads them")
        if cascade_flags_pos(49, {"class_front_delta": {7: 1}}, 7) != 50 \
                or cascade_flags_pos(49, {"class_front_delta": {7: 1}}, 8) != 49 \
                or cascade_flags_pos(None, {"class_front_delta": {7: 1}}, 7) is not None:
            print("FAIL uscript-package: cascade_flags_pos does not advance by the export's front delta")
            return 1
        print("ok   uscript-package: cascade_flags_pos advances a census flags position by the export's front delta")

        rows = [{"package": "Alpha.u", "functions": "3", "emitted": "3", "relays": "0", "carried": "0", "resized": "0",
                 "bytes_shipped": "100", "identical": "1"},
                {"package": "Beta.u", "functions": "4", "emitted": "2", "relays": "1", "carried": "1", "resized": "1",
                 "bytes_shipped": "90", "identical": "0"}]
        page = os.path.join(tmp, "page.md")
        with open(page, "w", encoding="utf-8") as fh:
            fh.write("# t\n\n%s\n\n%s\n" % MARKERS)
        if write_doc(page, rows) or check_doc(page, rows):
            print("FAIL uscript-package: the doc block does not round-trip")
            return 1
        if "**1 of 2 packages" not in open(page, encoding="utf-8").read():
            print("FAIL uscript-package: the doc block does not carry the identity count")
            return 1
        # ...and it must bite: a changed count has to make --check-doc fail. Its own FAIL line is the fixture's
        # point, so it is swallowed -- the gate reads the return code, not the text.
        rows[0]["identical"] = "0"
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            stale = check_doc(page, rows)
        if stale == 0:
            print("FAIL uscript-package: --check-doc passed on a page that disagrees with the rows")
            return 1
    print("ok   uscript-package: the doc block round-trips and goes stale when the rows move")

    # `--keep-payload-sizes`' two fitters: a shorter body pads with Nothing, a shorter text with spaces; a longer
    # one of either is refused rather than resized.
    got, pad, why = fit_body_size(bytes.fromhex("040b47"), 6)
    if got != bytes.fromhex("0b0b0b040b47") or pad != 3 or why:
        print("FAIL uscript-package: fit_body_size did not pad a shorter body")
        return 1
    got, pad, why = fit_body_size(bytes.fromhex("0b0b0b040b47"), 3)
    if why is None:
        print("FAIL uscript-package: fit_body_size accepted a longer body")
        return 1
    got, pad, why = fit_text_size("abc", "abcde")
    if got != "abc  " or pad != 2 or why:
        print("FAIL uscript-package: fit_text_size did not pad a shorter text")
        return 1
    got, pad, why = fit_text_size("abcdef", "abcde")
    if why is None:
        print("FAIL uscript-package: fit_text_size accepted a longer text")
        return 1
    msg = keep_size_message("P.u", 43, "C", 466, 468, defaults=True)
    if "compiled defaults stream cannot be padded" not in msg or "466" not in msg:
        print("FAIL uscript-package: the defaults-stream size message reads %r" % msg)
        return 1
    msg2 = keep_size_message("P.u", 43, "C", 466, 468)
    if "cannot pad it" not in msg2 or "defaults" in msg2:
        print("FAIL uscript-package: the payload size message reads %r" % msg2)
        return 1
    # The `Enum` export an inline-enum `var` names is created by the same helper a standalone enum add uses.
    en_names = ["Probe", "Class", "Enum", "EShape", "S_A", "S_B", "Function"]
    e_synth = types.SimpleNamespace(path="synth-enum.u", names=list(en_names), data=b"",
                                    imports=[{"name": 2, "class": 1}])
    e_synth.name = lambda i: en_names[i]
    e_synth.exports = [
        {"index": 0, "class": 0, "super": 0, "outer": 0, "name": 0, "flags": 0x70004, "size": 5,
         "offset": 0},
        {"index": 1, "class": 0, "super": 0, "outer": 0, "name": 6, "flags": 0x70004, "size": 0,
         "offset": 5},
    ]
    e_kinds = {1: "Class", 2: "Function"}
    e_blobs = {0: front([0, 0, 0, 0, 0]) + b"\x00" * 8, 1: b""}
    e_synth.class_name_of = lambda e: e_kinds.get(e["index"] + 1, "Class")
    st_e = Stats()
    e_probs = []
    e_idx, e_next = add_enum_export(e_synth, e_kinds, e_blobs, e_synth.exports[0], "Probe", "EShape",
                                    {"name": "EShape", "entries": ["S_A", "S_B"], "start": 0,
                                     "problems": []}, "class Probe;", "synth", st_e, e_probs)
    want_pay = ue.enum_payload(0, [4, 5])
    if e_probs or e_idx != 2 or e_blobs[e_idx] != want_pay or e_kinds.get(3) != "Enum" \
            or e_synth.exports[-1]["outer"] != 1 or e_synth.exports[-1]["class"] != -1 \
            or front_at(e_blobs[0], 0, FRONT_LEN["Class"])[0][3] != 3:
        print("FAIL uscript-package: add_enum_export wrote %r / %r / %r"
              % (e_probs, e_blobs.get(e_idx), e_kinds))
        return 1
    st_e2 = Stats()
    e_probs2 = []
    e_bad, _bl = add_enum_export(e_synth, e_kinds, e_blobs, e_synth.exports[0], "Probe", "EBad",
                                 {"name": "EBad", "entries": ["9bad"], "start": 0, "problems": []},
                                 "class Probe;", "synth", st_e2, e_probs2)
    if e_bad is not None or not e_probs2:
        print("FAIL uscript-package: add_enum_export admitted a non-identifier entry")
        return 1
    print("ok   uscript-package: an inline-enum `var` add writes its `Enum` export and links it into the class")

    # The `StructProperty` type word: 0x400000 exactly when the struct's closure declares a `string` or an
    # `array<...>` member (measured 1,006 of 1,006 class-level records, inventory/struct_type_words.csv).
    for sname, dmap, want_w in (
            ("MixedStr", {"mixedstr": ["int", "string"]}, 0x400000),
            ("MixedArr", {"mixedarr": ["array<int>"]}, 0x400000),
            ("NestedStr", {"nestedstr": ["Inner"], "inner": ["string"]}, 0x400000),
            ("PlainOnly", {"plainonly": ["int", "float", "name", "class<Actor>"]}, 0),
            ("Join", {"join": ["A"], "a": ["B"], "b": ["byte"]}, 0)):
        got_w = struct_type_word(sname, dmap)
        if got_w != want_w:
            print("FAIL uscript-package: struct_type_word(%s) reads 0x%X, want 0x%X"
                  % (sname, got_w, want_w))
            return 1
    if struct_type_word("QueryData") != 0x400000 or struct_type_word("STest") != 0 \
            or struct_type_word("struct BeaconInfo") != 0x400000 \
            or type_word_checked("StructProperty", "QueryData") != 0x400000:
        print("FAIL uscript-package: the struct type-word rule disagrees with the committed corpus")
        return 1
    _twpkg = types.SimpleNamespace(name=lambda i: ["None", "QueryData"][i], imports=[],
                                   exports=[{"index": 0, "class": 0, "super": 0, "outer": 0, "name": 1}])
    _es = element_spec(_twpkg, {1: "Struct"}, load_type_words(), "QueryData")
    if _es != ("StructProperty", "QueryData", 0x400000, 0, 1):
        print("FAIL uscript-package: element_spec of a struct with no census row reads %r" % (_es,))
        return 1
    print("ok   uscript-package: the StructProperty type word follows the struct's string/array closure "
          "and the array element takes it")

    # A record-class import and a struct type from another package are appended at the import table's end
    # (existing negative indices unchanged): `ArrayProperty` on a package that never imported it, and a
    # corpus struct (`Range`) whose owner class import gives the row its `outer` (docs/COMPILE.md).
    class _ImpPkg:
        def __init__(self):
            self.names = [("None",), ("Core",), ("Engine",), ("Package",), ("Class",), ("Object",)]
            self.imports = [
                {"class_package": 1, "class": 4, "package": 0, "outer": 0, "name": 1},  # -1? keep below
            ]
            self.exports = []

        def name(self, i):
            return self.names[i][0]

        def class_name_of(self, e):
            return "Function"

    _ip = _ImpPkg()
    _ip.names = [("None",), ("Core",), ("Package",), ("Class",), ("Object",), ("Range",)]
    _ip.imports = [
        {"class_package": 1, "class": 2, "package": 0, "outer": 0, "name": 1},  # -1 Core Package
        {"class_package": 1, "class": 3, "package": 0, "outer": 0, "name": 4},  # -2 Object Class
    ]
    _i1 = ensure_import(_ip, "ArrayProperty", "Class", "Core")
    if _i1 != -3 or len(_ip.imports) != 3:
        print("FAIL uscript-package: ensure_import appended %d, index %r" % (len(_ip.imports), _i1))
        return 1
    _row = _ip.imports[-1]
    if (_ip.name(_row["name"]), _ip.name(_row["class"]), _ip.name(_row["class_package"]), _row["outer"]) \
            != ("ArrayProperty", "Class", "Core", -1):
        print("FAIL uscript-package: the property-class import row reads %r" % (_row,))
        return 1
    if ensure_import(_ip, "ArrayProperty", "Class", "Core") != -3 or len(_ip.imports) != 3:
        print("FAIL uscript-package: ensure_import appended a duplicate row")
        return 1
    _i2 = ensure_import(_ip, "Range", "Struct", "Core", "Object")
    _row2 = _ip.imports[-1]
    if _i2 != -4 or (_ip.name(_row2["name"]), _ip.name(_row2["class"]), _row2["outer"]) \
            != ("Range", "Struct", -2):
        print("FAIL uscript-package: the struct import row reads %r at %r" % (_row2, _i2))
        return 1
    _ow = struct_owners().get("range")
    if not _ow or _ow[0] != "Core" or _ow[1] != "Object" or _ow[2] != "Range":
        print("FAIL uscript-package: struct_owners does not carry Range's owner: %r" % (_ow,))
        return 1
    _ip2 = _ImpPkg()
    if property_kind("Range", _ip2, {}) != ("StructProperty", "Range"):
        print("FAIL uscript-package: a corpus struct the package never named is not a StructProperty")
        return 1
    _ip3 = _ImpPkg()
    if resolve_or_import(_ip3, {}, "Range") != -(len(_ip3.imports)) \
            or _ip3.name(_ip3.imports[-1]["name"]) != "Range":
        print("FAIL uscript-package: resolve_or_import did not append the struct import: %r" % (_ip3.imports,))
        return 1
    print("ok   uscript-package: a missing record-class or corpus-struct import is appended at the table's end")

    # A drop's cascade is recorded in shipped numbering through `cur_to_shipped`, so a cut or a second drop
    # before/after it keeps verify_identity's gone set and the signature-cut map agreeing.
    _st = Stats()
    _book = {"cur_to_shipped": [0, 1, 2, 3, 4]}
    note_drop_cascade(_st, _book, {2})
    note_drop_cascade(_st, _book, {3})
    if _st["dropped_set"] != [2, 4] or _book["cur_to_shipped"] != [0, 2, 4]:
        print("FAIL uscript-package: note_drop_cascade reads %r / %r"
              % (_st["dropped_set"], _book["cur_to_shipped"]))
        return 1
    print("ok   uscript-package: a drop records its shipped gone set and folds cur_to_shipped")
    # An inline `struct` var added by `--add` is admitted only when the run names it.
    sbase = "class Probe extends Actor;\r\nfunction DoIt()\r\n{\r\n}\r\n"
    sadd = sbase.replace("function DoIt()",
                         "var struct ProbeInfo\r\n{\r\n\tvar string S;\r\n} ProbeStruct;\r\nfunction DoIt()", 1)
    if uncompiled_edit_problem(sbase, sadd) is None:
        print("FAIL uscript-package: an inline-struct var add was not refused without its name")
        return 1
    swhy = uncompiled_edit_problem(sbase, sadd, allowed=("var:ProbeStruct",))
    if swhy is not None:
        print("FAIL uscript-package: an inline-struct var add the run names was refused: %r" % swhy)
        return 1
    print("ok   uscript-package: an inline-struct var add is admitted by its var:NAME spec and refused otherwise")

    # A replicated `var` dropped and added back restores the exact `replication { }`/`persistent` name slices.
    rtext = ("class Probe extends Actor;\r\n"
             "replication\r\n"
             "{\r\n"
             "\tunreliable if (bNetOwner) Health,Score;\r\n"
             "\tpersistent Health;\r\n"
             "}\r\n"
             "var int Health;\r\n"
             "var int Score;\r\n")
    rreps = []
    red, _rc = drop_var_declaration(rtext, "Health", repairs=rreps)
    rdecl, _rn, rat = var_declaration_text(rtext, "Health")
    rat_dropped = rat - sum(len(sl) for _no, sl, oo in rreps if oo < rat)
    rback, _rat2 = insert_declaration(red, rdecl, "@%d" % rat_dropped)
    rdelta = len(rback) - len(red)
    for roff, rslice, _oo in sorted(rreps, reverse=True):
        aoff = roff + (rdelta if roff >= rat_dropped else 0)
        rback = rback[:aoff] + rslice + rback[aoff:]
    if not rreps or rback != rtext:
        print("FAIL uscript-package: a dropped replicated var's name was not restored (%r, %r)"
              % (rreps, rback))
        return 1
    print("ok   uscript-package: a replicated var added back restores its replication name slice")
    print("ok   uscript-package: --keep-payload-sizes pads a shorter body/text and refuses a longer one "
          "(naming a defaults stream when a splice moved it)")

    # The uncompiled-edit gate: an edit may move a function/event body, a comment or whitespace, and a
    # declaration named by `--drop`/`--add`; a state's own code block or a declaration header is refused.
    base = ("class Probe extends Actor;\r\n"
            "var int Count;\r\n"
            "state Dying\r\n"
            "{\r\n"
            "\tfunction BeginState()\r\n"
            "\t{\r\n"
            "\t\tSleep(5);\r\n"
            "\t}\r\n"
            "Dead:\r\n"
            "\tSleep(5);\r\n"
            "}\r\n")
    body_edit = base.replace("\t\tSleep(5);", "\t\tSleep(6);", 1)
    if uncompiled_edit_problem(base, body_edit) is not None:
        print("FAIL uscript-package: a function body edit was refused: %r"
              % uncompiled_edit_problem(base, body_edit))
        return 1
    state_edit = base.replace("Dead:\r\n\tSleep(5);", "Dead:\r\n\tSleep(6);", 1)
    why = uncompiled_edit_problem(base, state_edit)
    if not why or "outside any function/event body" not in why:
        print("FAIL uscript-package: a state code-block edit was not refused with its own reason: %r" % why)
        return 1
    why = uncompiled_edit_problem(base, state_edit, state_ok=True)
    if why is not None:
        print("FAIL uscript-package: a state code edit with the emitter's State code is still refused: %r" % why)
        return 1
    sig_edit = base.replace("var int Count;", "var float Count;", 1)
    why = uncompiled_edit_problem(base, sig_edit)
    if why is not None:
        print("FAIL uscript-package: a primitive `var` type edit was refused: %r" % why)
        return 1
    if uv.prim_type_edit({"type": "int"}, {"type": "string"}) != ("IntProperty", "StrProperty") or \
            uv.prim_type_edit({"type": "int"}, {"type": "Actor"}):
        print("FAIL uscript-package: prim_type_edit reads the primitive table wrong")
        return 1
    # every scalar type change compiles (primitive, named, pointer, any mix), an `array<X>` element change,
    # a scalar <-> array change and a delegate-type change (a `DelegateProperty` reference rewrite)
    nbase = ("class Probe extends Actor;\r\n"
             "var Actor Count;\r\n"
             "var class<Actor> Kind;\r\n"
             "var Vector Loc;\r\n"
             "var EShape Shape;\r\n"
             "var int Num;\r\n"
             "var pointer Ptr;\r\n"
             "var array<byte> Bytes;\r\n"
             "var array<Actor> Actors;\r\n")
    for old_t, new_t, label in (("var Actor Count;", "var Pawn Count;", "object type"),
                                ("var class<Actor> Kind;", "var class<Pawn> Kind;", "class type"),
                                ("var Vector Loc;", "var Rotator Loc;", "struct type"),
                                ("var EShape Shape;", "var EOther Shape;", "enum type"),
                                ("var array<byte> Bytes;", "var array<int> Bytes;", "array element type"),
                                ("var array<Actor> Actors;", "var array<Pawn> Actors;",
                                 "array object element type"),
                                ("var int Num;", "var Actor Num;", "primitive -> named"),
                                ("var Actor Count;", "var string Count;", "named -> primitive"),
                                ("var int Num;", "var pointer Num;", "primitive -> pointer"),
                                ("var pointer Ptr;", "var Actor Ptr;", "pointer -> named"),
                                ("var Actor Count;", "var array<Actor> Count;", "named -> array"),
                                ("var array<byte> Bytes;", "var byte Bytes;", "array -> scalar"),
                                ("var EShape Shape;", "var array<EShape> Shape;", "enum -> array")):
        why = uncompiled_edit_problem(nbase, nbase.replace(old_t, new_t, 1))
        if why is not None:
            print("FAIL uscript-package: a %s edit was refused: %r" % (label, why))
            return 1
    dbase_t = ("class Probe extends Actor;\r\n"
               "var delegate<OnDone> Handler;\r\n"
               "var array<delegate<OnDone>> Handlers;\r\n")
    for old_t, new_t, label in (("var delegate<OnDone> Handler;", "var delegate<OnOther> Handler;",
                                 "delegate type"),
                                ("var array<delegate<OnDone>> Handlers;",
                                 "var array<delegate<OnOther>> Handlers;", "array delegate element")):
        why = uncompiled_edit_problem(dbase_t, dbase_t.replace(old_t, new_t, 1))
        if why is not None:
            print("FAIL uscript-package: a %s edit was refused: %r" % (label, why))
            return 1
    _dpkg = types.SimpleNamespace(
        name=lambda i: ["none", "OnDone", "OnOther", "Probe"][i],
        class_name_of=lambda e: "Class" if e["index"] == 0 else "Function",
        exports=[{"index": 0, "outer": 0, "name": 3, "super": 0},
                 {"index": 1, "outer": 1, "name": 1, "super": 0},
                 {"index": 2, "outer": 1, "name": 2, "super": 0}],
        imports=[], path="")
    _dk = {1: "Class", 2: "Function", 3: "Function"}
    if uv.delegate_type_edit({"type": "delegate<OnDone>"}, {"type": "delegate<OnOther>"}) != ("ondone", "onother") \
            or uv.delegate_type_edit({"type": "delegate<OnDone>"}, {"type": "int"}) is not None \
            or uv.array_type_edit({"type": "array<delegate<OnDone>>"},
                                  {"type": "array<delegate<OnOther>>"}) != ("delegate<ondone>", "delegate<onother>") \
            or kind_ref_list(_dpkg, _dk, "DelegateProperty", "OnDone") != [2] \
            or kind_ref_list(_dpkg, _dk, "DelegateProperty", "OnOther") != [3] \
            or type_word_checked("DelegateProperty", "OnDone") != 0x400000 \
            or type_word("DelegateProperty", "OnDone", {}) != 0x400000 \
            or element_spec(_dpkg, _dk, load_type_words(), "delegate<OnDone>") \
            != ("DelegateProperty", "OnDone", 0x400000, 0, 2):
        print("FAIL uscript-package: the delegate property rule does not resolve its Function export")
        return 1
    # A class declaration's modelled modifier words compile into its `ClassFlags` dword; the word set is
    # exact two-sided on the corpus, and a comment word / config(arg) / extends change read as what they are.
    _cd = class_declaration("// abstract\r\n/* noexport */ class Probe extends Actor abstract config(Engine);\r\n")
    if _cd is None or _cd[0] != "Probe" or _cd[1] != "Actor" or _cd[3] != {"abstract", "config(engine)"} \
            or class_flag_expected({"abstract", "exportstructs"}, ()) != 0x4001 \
            or CLASS_FLAG_MASK != 0xCE07F5B \
            or class_flag_expected({"safereplace"}, ()) != 0x40 \
            or class_flag_expected((), ({"safereplace"},)) != 0x40 \
            or class_flag_expected({"instanced"}, ()) != 0x200000 \
            or class_flag_expected((), ({"instanced"},)) != 0x200000 \
            or class_flag_expected({"dontcollapsecategories"}, ()) != 0 \
            or class_flag_expected({"dontcollapsecategories"}, ({"collapsecategories"},)) != 0 \
            or class_flag_expected({"collapsecategories"}, ()) != 0x2000 \
            or class_flag_expected({"native"}, ()) != 0x12 \
            or class_flag_expected((), ({"placeable"},)) != 0x200 \
            or class_flag_expected({"notplaceable"}, ({"placeable"},)) != 0 \
            or class_flag_expected({"placeable"}, ({"notplaceable"},)) != 0x200 \
            or class_flag_expected({"perobjectconfig"}, ()) != 0x400 \
            or class_flag_expected((), ({"perobjectconfig"},)) != 0x400 \
            or class_flag_expected((), ({"abstract"},)) != 0 \
            or class_flag_expected({"abstract"}, ({"editinlinenew"},)) != 0x1001 \
            or class_flag_expected({"noteditinlinenew"}, ({"editinlinenew"},)) != 0 \
            or class_flag_expected((), ({"noteditinlinenew"}, {"editinlinenew"})) != 0:
        print("FAIL uscript-package: class_declaration/class_flag_expected reads %r (%r)"
              % (_cd, class_flag_expected({"noteditinlinenew"}, ({"editinlinenew"},))))
        return 1
    _cbase_t = "class Probe extends Actor;\r\nvar int Count;\r\n"
    for new_t, label in (("class Probe extends Actor abstract;", "abstract"),
                         ("class Probe extends Actor noexport;", "noexport"),
                         ("class Probe extends Actor abstract exportstructs;", "two words"),
                         ("class Probe extends Actor transient;", "transient"),
                         ("class Probe extends Actor editinlinenew;", "editinlinenew"),
                         ("class Probe extends Actor placeable;", "placeable"),
                         ("class Probe extends Actor notplaceable;", "notplaceable"),
                         ("class Probe extends Actor native transient;", "two inherited words"),
                         ("class Probe extends Actor config(Engine);", "config(arg)"),
                         ("class Probe extends Actor hidecategories(object);", "hidecategories"),
                         ("class Probe extends Actor showcategories(object);", "showcategories"),
                         ("class Probe extends Actor safereplace;", "safereplace"),
                         ("class Probe extends Actor instanced;", "instanced"),
                         ("class Probe extends Actor dontcollapsecategories;", "dontcollapsecategories"),
                         ("class Probe extends Actor within Actor;", "within"),
                         ("class Probe extends Actor dependsOn(Actor);", "dependsOn"),
                         ("class Probe extends Actor within Actor dependsOn(Actor);", "within+dependsOn"),
                         ("class Renamed extends Actor;", "rename")):
        _cb2 = _cbase_t.replace("class Probe extends Actor;", new_t, 1)
        if uncompiled_edit_problem(_cbase_t, _cb2) is not None:
            print("FAIL uscript-package: a class declaration %s edit was refused: %r"
                  % (label, uncompiled_edit_problem(_cbase_t, _cb2)))
            return 1
    for new_t, label in (("class Probe extends Actor editinline;", "unmodelled word"),
                         ("class Probe extends Actor editinline abstract;", "rename+unmodelled word")):
        _cb2 = _cbase_t.replace("class Probe extends Actor;", new_t, 1)
        if uncompiled_edit_problem(_cbase_t, _cb2) is None:
            print("FAIL uscript-package: a class declaration %s edit was not refused" % label)
            return 1
    # A class declaration's rename writes its export record and Class front (reusing a name the table holds
    # or appending it with the old entry's flags word), refuses another class's text naming it, and pops the
    # old name when the table's tail: driven synthetically so `--check` stays dump-free.
    _orig_ct = globals()["class_texts"]
    try:
        _rn_names = [("None", 0), ("Probe", 0x4070010), ("Other", 0x4070010), ("Count", 0),
                     ("Class", 0), ("Actor", 0)]

        class _RnPkg:
            def __init__(self, other_text="class Other extends Actor;\r\n"):
                self.names = [list(x) for x in _rn_names]
                self.exports = [
                    {"index": 0, "class": 0, "super": 0, "outer": 0, "name": 1},
                    {"index": 1, "class": 0, "super": 0, "outer": 0, "name": 2},
                ]
                self.imports = []
                self.texts = {"Probe": "class Probe extends Actor;\r\nvar int Count;\r\n",
                              "Other": other_text}

            def name(self, i):
                return self.names[i][0] if 0 <= i < len(self.names) else "?"

        globals()["class_texts"] = lambda p: p.texts
        _rp = _RnPkg()
        _rblobs = {0: front([0, 0, 0, 0, 1]) + b"\x00" * 4, 1: front([0, 0, 0, 0, 2]) + b"\x00" * 4}
        _rst = Stats()
        _rnames = {1: "Probe", 2: "Other"}
        _rp_old = _rp.texts["Probe"]
        _rp_new = _rp_old.replace("class Probe ", "class ProbeRenamed ", 1)
        _rprobs = apply_class_name_edits(_rp, {1: "Class", 2: "Class"}, _rp.exports[0], _rp_old,
                                         _rp_new, _rblobs, _rst, names=_rnames)
        if (_rprobs or _rp.exports[0]["name"] != 6 or _rp.names[6] != ("ProbeRenamed", 0x4070010)
                or front_at(_rblobs[0], 6, 5)[0][4] != 6 or _rst.get("class_renamed") != 1
                or _rnames.get(1) != "ProbeRenamed"):
            print("FAIL uscript-package: a class rename wrote %r / %r / %r"
                  % (_rprobs, _rp.exports[0]["name"], _rp.names[6:]))
            return 1
        # An old entry that nothing else names is renamed in place: same index, same front, no prune
        # candidate and no new entry -- a rename back then restores the shipped table order.
        _rpi = _RnPkg()
        _rbli = {0: front([0, 0, 0, 0, 1]) + b"\x00" * 4, 1: front([0, 0, 0, 0, 2]) + b"\x00" * 4}
        _rsti = Stats()
        _orig_cns = globals()["collect_name_sites"]
        try:
            globals()["collect_name_sites"] = lambda p, k, b, s=None: (
                {0: [(4, 1, "front")]}, [(_rpi.exports[0], "name"), (_rpi.exports[1], "name")], {}, {})
            _rprobsi = apply_class_name_edits(_rpi, {1: "Class", 2: "Class"}, _rpi.exports[0], _rp_old,
                                               _rp_new, _rbli, _rsti, names={1: "Probe", 2: "Other"})
        finally:
            globals()["collect_name_sites"] = _orig_cns
        if (_rprobsi or _rpi.names[1][0] != "ProbeRenamed" or _rpi.exports[0]["name"] != 1
                or front_at(_rbli[0], 1, 5)[0][4] != 1 or _rsti.get("names_renamed") != 1
                or _rsti.get("name_cand_idx") or len(_rpi.names) != len(_rn_names)):
            print("FAIL uscript-package: an unshared class name was not renamed in place: %r / %r / %r"
                  % (_rprobsi, _rpi.names, _rsti.get("names_renamed")))
            return 1
        # A shared old entry appends the new spelling and leaves the old one for the unrelated site.
        _rps = _RnPkg()
        _rps.names[1][0] = "Probe"
        _rps.exports.append({"index": 2, "class": 0, "super": 0, "outer": 0, "name": 1})
        _rbls = {i: front([0, 0, 0, 0, 1 if i == 0 else (2 if i == 1 else 1)]) + b"\x00" * 4
                 for i in (0, 1, 2)}
        _rsts = Stats()
        try:
            globals()["collect_name_sites"] = lambda p, k, b, s=None: (
                {0: [(4, 1, "front")]},
                [(_rps.exports[0], "name"), (_rps.exports[1], "name"), (_rps.exports[2], "name")], {}, {})
            _rprobss = apply_class_name_edits(_rps, {1: "Class", 2: "Class", 3: "Class"}, _rps.exports[0],
                                              _rp_old, _rp_new, _rbls, _rsts)
        finally:
            globals()["collect_name_sites"] = _orig_cns
        if (_rprobss or _rps.exports[0]["name"] != 6 or _rps.names[1][0] != "Probe"
                or _rps.names[6][0] != "ProbeRenamed" or _rsts.get("add_names") != 1
                or 1 not in (_rsts.get("name_cand_idx") or ())):
            print("FAIL uscript-package: a shared class name was not appended: %r / %r / %r"
                  % (_rprobss, _rps.exports[0]["name"], _rps.names))
            return 1
        _rp2 = _RnPkg("class Other extends Probe;\r\n")
        _rprobs2 = apply_class_name_edits(_rp2, {1: "Class", 2: "Class"}, _rp2.exports[0], _rp_old,
                                         _rp_new, {0: front([0, 0, 0, 0, 1]) + b"\x00" * 4}, Stats())
        if not _rprobs2 or _rp2.exports[0]["name"] != 1:
            print("FAIL uscript-package: a class rename another class text names was not refused")
            return 1
        _rp3 = _RnPkg("class Other extends Probe;\r\n")
        _rst3 = Stats()
        _rprobs3 = apply_class_name_edits(_rp3, {1: "Class", 2: "Class"}, _rp3.exports[0], _rp_old,
                                          _rp_new, {0: front([0, 0, 0, 0, 1]) + b"\x00" * 4}, _rst3,
                                          allow_text_rewrite=True)
        if (_rprobs3 or _rp3.exports[0]["name"] != 6 or _rst3.get("renamed_exports") != {0}
                or rewrite_rename_text(_rp3.texts["Other"], [("Probe", "ProbeRenamed")])[1] != 1):
            print("FAIL uscript-package: an owner text rewrite was refused (%r / %r)"
                  % (_rprobs3, _rp3.exports[0]["name"]))
            return 1
        _rp4 = _RnPkg('class Other extends Probe;\r\nfunction F() { log("Probe"); }\r\n')
        _rst4 = Stats()
        _rprobs4 = apply_class_name_edits(_rp4, {1: "Class", 2: "Class"}, _rp4.exports[0], _rp_old,
                                           _rp_new, {0: front([0, 0, 0, 0, 1]) + b"\x00" * 4}, _rst4,
                                           allow_text_rewrite=True)
        if (_rprobs4 or _rp4.exports[0]["name"] != 6
                or 'log("Probe")' not in _rp4.texts["Other"]):
            print("FAIL uscript-package: an owner text naming the class in a string was refused or moved (%r)"
                  % (_rprobs4,))
            return 1
        # A renamed class another package imports: the importer's name entry is rewritten in place, so
        # its index and flags stand; a second import row naming the entry, or a table already holding the
        # new spelling, refuses by name.
        class _ImpPkg:
            def __init__(self, names, imports):
                self.names = [list(x) for x in names]
                self.imports = imports

            def name(self, i):
                return self.names[i][0] if 0 <= i < len(self.names) else "?"

        _ip_names = [("None", 0), ("Probe", 0x70010), ("ProbeNew", 0x70010), ("Actor", 0x70010)]
        _ip = _ImpPkg(_ip_names, [{"name": 1, "class": 0, "class_package": 0, "outer": -1}])
        _ist = Stats()
        _ipr = apply_import_renames(_ip, [("Probe", "ProbeRenamed")], _ist)
        if (_ipr or _ip.names[1] != ("ProbeRenamed", 0x70010) or _ist.get("names_renamed") != 1
                or _ip.imports[0]["name"] != 1):
            print("FAIL uscript-package: apply_import_renames wrote %r / %r / %r"
                  % (_ipr, _ip.names[1], _ist.get("names_renamed")))
            return 1
        _rtxt = ("class Probe extends Base; // Base stays\r\n"
                 "var() class<Base> Owner;\r\n"
                 "function F() { local Base X; X = new class'Base'; }\r\n")
        _rnew, _rrep = rewrite_rename_text(_rtxt, [("Base", "BaseX")])
        if (_rrep != 4 or _rnew.count("BaseX") != 4 or "// Base stays" not in _rnew
                or rename_stray_strings("function F() { log(\"Base\"); }", [("Base", "BaseX")]) != {"base"}
                or rewrite_rename_text("class Probe;", [("Base", "BaseX")])[1] != 0):
            print("FAIL uscript-package: rewrite_rename_text wrote %d tokens: %r" % (_rrep, _rnew))
            return 1
        # A shared name-table entry: only the **class** tokens in a text are rewritten -- a type,
        # extends/within, a one-argument cast, `class'X'`, `X'Name'`, `X.default`/`X.static`; a member
        # access (`.X`), a variable called X, a 2-argument call, a quoted state/name string and an
        # inline `enum X` name are not. A same-named one-parameter function makes `X(v)` a call.
        _sh_txt = ("class C extends Probe;\r\nvar array<Probe> Items;\r\n"
                   "function void F(Probe P)\r\n{\r\n\tlocal Probe L;\r\n\tL = Probe(P);\r\n"
                   "\tX = Probe.default.Y;\r\n\tX = Probe'Obj';\r\n\tX = class'Probe';\r\n"
                   "\tA.Probe = A.Probe;\r\n\tGotoState('Probe');\r\n}\r\n")
        _sh_new, _sh_rep = rewrite_rename_text(_sh_txt, [("Probe", "ProbeX")])
        if (_sh_rep != 8 or _sh_new.count("ProbeX") != 8 or "A.Probe = A.Probe;" not in _sh_new
                or "GotoState('Probe')" not in _sh_new):
            print("FAIL uscript-package: a shared class rename rewrote %d tokens: %r" % (_sh_rep, _sh_new))
            return 1
        _sh2, _sh2_rep = rewrite_rename_text(
            "class C;\r\nfunction Probe Probe(int X) { return Probe(X); }\r\n", [("Probe", "ProbeX")])
        if (_sh2_rep != 1 or "function ProbeX Probe(int X)" not in _sh2 or "return Probe(X);" not in _sh2):
            print("FAIL uscript-package: a one-argument call to a same-named one-param function was rewritten: %r" % (_sh2,))
            return 1
        _sh3, _sh3_rep = rewrite_rename_text(
            "class C;\r\nvar() enum Probe { PA } ProbeMode;\r\nvar Probe X;\r\n", [("Probe", "ProbeX")])
        if _sh3_rep != 1 or "enum Probe {" not in _sh3 or "var ProbeX X;" not in _sh3:
            print("FAIL uscript-package: an inline enum name was rewritten or a var type missed: %r" % (_sh3,))
            return 1
        _ip_dup = _ImpPkg(_ip_names, [{"name": 1, "class": 0, "class_package": 0, "outer": -1},
                                      {"name": 1, "class": 0, "class_package": 0, "outer": -1}])
        if not apply_import_renames(_ip_dup, [("Probe", "ProbeRenamed")], Stats()):
            print("FAIL uscript-package: apply_import_renames admitted an entry two import rows name")
            return 1
        _ip_col = _ImpPkg(_ip_names, [{"name": 1, "class": 0, "class_package": 0, "outer": -1}])
        if not apply_import_renames(_ip_col, [("Probe", "ProbeNew")], Stats()):
            print("FAIL uscript-package: apply_import_renames admitted a duplicate name-table spelling")
            return 1
        # Name-index site split (`split_import_name_sites`): the class import row's name and an imported
        # object's `class` field from the owner package are class references; a same-spelled import name of
        # another class, an export name, a category or a script operand is unrelated. An importer with an
        # unrelated site is renamed by appending (or reusing) the new spelling and moving only the class
        # references; the in-place mode refuses that shape by name.
        _sp_names = [("None", 0), ("Probe", 0x70010), ("ObjectProperty", 0x70010), ("Class", 0x70010),
                     ("Core", 0x70010), ("Obj", 0x70010), ("ProbeNew", 0x70010)]
        _sp_imports = [
            {"name": 1, "class": 3, "class_package": 4, "outer": -5},
            {"name": 5, "class": 1, "class_package": 4, "outer": -5},
            {"name": 1, "class": 2, "class_package": 4, "outer": -5},
        ]
        _spk = _ImpPkg(_sp_names, _sp_imports)
        _crefs, _unrel = split_import_name_sites(_spk, "core", 1, [0], {}, [], {})
        if _crefs != 2 or dict(_unrel) != {"import.name(ObjectProperty)": 1}:
            print("FAIL uscript-package: split_import_name_sites read %d refs / %r"
                  % (_crefs, dict(_unrel)))
            return 1
        if not apply_import_renames(_spk, [("Probe", "ProbeRenamed", "importer", "Core", "inplace")],
                                    Stats()):
            print("FAIL uscript-package: an in-place import rename admitted a shared name index")
            return 1
        _spst = Stats()
        _sp_prob = apply_import_renames(_spk, [("Probe", "ProbeRenamed", "importer", "Core", "append")], _spst)
        if (_sp_prob or _spk.names[7] != ("ProbeRenamed", 0x70010)
                or _spk.imports[0]["name"] != 7 or _spk.imports[1]["class"] != 7
                or _spk.imports[2]["name"] != 1 or _spk.imports[2]["class"] != 2
                or _spst.get("names_appended") != 1 or 1 not in (_spst.get("name_cand_idx") or ())):
            print("FAIL uscript-package: an appended import rename wrote %r / %r / %r"
                  % (_sp_prob, _spk.names, _spk.imports))
            return 1
        _sp_ok = _ImpPkg(_sp_names, [
            {"name": 1, "class": 3, "class_package": 4, "outer": -5},
            {"name": 5, "class": 1, "class_package": 4, "outer": -5},
        ])
        _spst2 = Stats()
        _sp_prob2 = apply_import_renames(_sp_ok, [("Probe", "ProbeRenamed", "importer", "Core", "inplace")],
                                         _spst2)
        if (_sp_prob2 or _sp_ok.names[1][0] != "ProbeRenamed" or _sp_ok.imports[0]["name"] != 1
                or _spst2.get("names_renamed") != 1):
            print("FAIL uscript-package: a class-refs-only in-place import rename wrote %r / %r"
                  % (_sp_prob2, _sp_ok.names))
            return 1
        # pop_names_removed records an edit's removed tokens; a token appended this run is pruned only when
        # unreferenced, and a shipped entry below `name_count0` is never a token candidate.
        _pp = types.SimpleNamespace(names=[["None", 0], ["Kept", 0], ["ProbeField", 0]],
                                    exports=[{"index": 0, "name": 1}], imports=[],
                                    name=lambda i, _n=[["None", 0], ["Kept", 0], ["ProbeField", 0]]: _n[i][0])
        _pst = Stats()
        _pst["name_count0"] = 2
        pop_names_removed(_pp, {"Probe": "class Probe; // Kept\r\n"}, {"probefield"}, _pst)
        _pr = prune_names(_pp, {1: "TextBuffer"}, {}, _pst)
        if _pr or len(_pp.names) != 2 or _pst.get("names_removed") != 1:
            print("FAIL uscript-package: pop_names_removed / prune_names left %r (%s)"
                  % (_pp.names, _pst.get("names_removed")))
            return 1
        _pp2 = types.SimpleNamespace(
            names=[["None", 0], ["Kept", 0], ["Pending", 0]], exports=[{"index": 0, "name": 1}],
            imports=[], name=lambda i, _n=[["None", 0], ["Kept", 0], ["Pending", 0]]: _n[i][0])
        _pst2 = Stats()
        _pst2["name_count0"] = 2
        pop_names_removed(_pp2, {"Probe": "class Probe; // Kept r\n"}, {"kept"}, _pst2)
        _pr = prune_names(_pp2, {1: "TextBuffer"}, {}, _pst2)
        if _pr or len(_pp2.names) != 3:
            print("FAIL uscript-package: prune_names popped a shipped or pending tail name")
            return 1
            return 1
    finally:
        globals()["class_texts"] = _orig_ct
    _gw = class_group_words({"config(probe)", "hidecategories(object, lighting)",
                             "showcategories(x)"})
    if _gw != ("probe", ["object", "lighting"], ["x"]):
        print("FAIL uscript-package: class_group_words read %r" % (_gw,))
        return 1
    if (class_depends_words({"dependson(gui)", "dependson(actor,pawn)"}) != ["actor", "gui", "pawn"]
            or class_group_words({"dependson(gui)"}) != (None, [], [])):
        print("FAIL uscript-package: class_depends_words read %r"
              % (class_depends_words({"dependson(gui)", "dependson(actor,pawn)"}),))
        return 1
    _dsup = {("p", "c"): ("q", "b"), ("q", "b"): ("q", "a"), ("q", "a"): ("", ""),
             ("p", "own"): ("p", "c")}
    if (class_dependencies("p", "c", sup=_dsup) != ["p", "q"]
            or class_dependencies("q", "b", sup=_dsup) != ["q"]
            or class_dependencies("p", "own", sup=_dsup) != ["p", "q"]):
        print("FAIL uscript-package: class_dependencies does not follow the ancestor package chain")
        return 1
    class _RP:
        def __init__(self):
            self.exports = [{"index": 0, "name": 0}]
            self.imports = [{"name": 2, "class": 3, "class_package": 4, "package": 0, "outer": 0}]
            self.names = ["Object", "Sample", "Actor", "Class", "Core", "Package"]
            self.path = "Sample.u"
        def name(self, i):
            return self.names[i]
    _rp = _RP()
    if (resolve_class_ref(_rp, {1: "Class"}, "Object") != 1
            or resolve_class_ref(_rp, {1: "Class"}, "Actor") != -1
            or class_group_ref_name(_rp, -1) != "Actor"
            or class_group_ref_name(_rp, 1) != "Object"):
        print("FAIL uscript-package: resolve_class_ref/class_group_ref_name read the wrong reference")
        return 1
    if class_categories({"showcategories(movement)", "hidecategories(new)"},
                        ({"hidecategories(movement,lighting)"},)) != ["lighting", "new"]:
        print("FAIL uscript-package: class_categories does not follow the record list rule")
        return 1
    if (class_config_expected({"config(probe)"}, ({"config(ucmenu)"},)) != "probe"
            or class_config_expected((), ({"config(ucmenu)"},)) != "ucmenu"
            or class_config_expected((), ({"native"},)) != "System"):
        print("FAIL uscript-package: class_config_expected does not follow the chain rule")
        return 1
    _gb = class_group_bytes([1, 2], -3, 2, [1])
    _gp = parse_class_group(_gb, 0, len(_gb), 5)
    if _gp != {"names": [1, 2], "ref": -3, "cfg": 2, "list": [1]}:
        print("FAIL uscript-package: class_group_bytes/parse_class_group do not round-trip (%r)" % (_gp,))
        return 1
    if parse_class_group(_gb[:-1], 0, len(_gb) - 1, 5) is not None or \
            parse_class_group(_gb, 0, len(_gb) - 1, 5) is not None:
        print("FAIL uscript-package: parse_class_group does not require the group to end on stop")
        return 1
    class _GL:
        def __init__(self, names=None, imports=None):
            self.names = names or ["Object", "PkgA", "PkgB", "CfgName", "CatOne", "WithinCls"]
            self.imports = imports if imports is not None else [{"name": 5, "class": 1, "package": 0,
                                                                 "outer": 0, "class_package": 2}]
            self.exports = [{"index": 0, "name": 0}]
        def name(self, i):
            v = self.names[i]
            return v[0] if isinstance(v, (tuple, list)) else v
    _gl = _GL()
    _gg = class_group_bytes([1, 2], -1, 3, [4])
    _gexp = {"deps": ["pkga", "pkgb"], "cfg": "CfgName", "cats": ["CatOne"], "within": "WithinCls"}
    _gpay = b"\x00\x11\x22" + _gg + b"\x00"
    if locate_class_group_decl(_gpay, _gl, _gexp) != (3, 3 + len(_gg)) \
            or locate_class_group_decl(_gpay + _gg, _gl, _gexp) is not None \
            or locate_class_group_decl(_gpay, _gl, dict(_gexp, cfg="OtherCfg")) is not None:
        print("FAIL uscript-package: locate_class_group_decl read %r"
              % (locate_class_group_decl(_gpay, _gl, _gexp),))
        return 1
    # A class the census does not name writes its closing group: the base System's own state gives the
    # chain rule and the declaration-rule locator finds the record's group on the base payload.
    _bnames = ["Object", "Probe", "Core", "System", "Lighting", "PathNodeX", "NewCfg", "ProbeCat"]

    class _BP:
        def __init__(self):
            self.path = "Probe.u"
            self.names = list(_bnames)
            self.imports = [{"name": 0, "class": 1, "package": 2, "outer": 0, "class_package": 3}]
            self.exports = [{"index": 0, "name": 5}]

        def name(self, i):
            v = self.names[i]
            return v[0] if isinstance(v, (tuple, list)) else v

    _bpkg = _BP()
    _bstate = ({("probe", "pathnodex"): ("native",), ("probe", "navigationpoint"): ("native",),
                ("probe", "actor"): ("native",), ("core", "object"): ("native",)}, {},
               {("probe", "pathnodex"): ("probe", "navigationpoint"),
                ("probe", "navigationpoint"): ("probe", "actor"),
                ("probe", "actor"): ("core", "object"), ("core", "object"): ("", "")}, {})
    _bexp = class_group_expect_v(("probe", "pathnodex"), words=_bstate[0], withins=_bstate[1],
                                 sup=_bstate[2])
    _bg = class_group_bytes([1, 2], -1, 3, [])
    _bpay0 = b"\x00\x41" + _bg + b"\x99"
    _bhit = {"index": 0, "name": 5}
    _bold = "class PathNodeX extends NavigationPoint native;\r\n"
    _bnew = "class PathNodeX extends NavigationPoint native config(NewCfg) hidecategories(ProbeCat);\r\n"
    _bblobs = {0: _bpay0}
    _bst = Stats()
    _orig_scs = globals()["_system_class_state"]
    globals()["_system_class_state"] = lambda system: _bstate
    try:
        _bprobs = apply_class_group_edits(_bpkg, {}, _bhit, _bold, _bnew, _bblobs, _bst)
    finally:
        globals()["_system_class_state"] = _orig_scs
    if _bprobs or _bexp["deps"] != ["probe", "core"] or _bexp["cfg"] != "System"             or _bexp["cats"] != [] or _bexp["within"] != "Object":
        print("FAIL uscript-package: a census-less closing-group edit refused %r / %r" % (_bprobs, _bexp))
        return 1
    _bpay1 = _bblobs[0]
    _bg2 = class_group_at(_bpay1, 2, len(_bpkg.names))
    if _bst.get("base_groups") != 1 or _bst.get("class_groups") != 1 or _bg2 is None             or _bpkg.name(_bg2["cfg"]) != "NewCfg"             or [_bpkg.name(v) for v in _bg2["list"]] != ["ProbeCat"]             or class_group_ref_name(_bpkg, _bg2["ref"]) != "Object" or _bpay1.endswith(b"\x99") is False:
        print("FAIL uscript-package: a census-less closing-group edit wrote %r (%r)" % (_bg2, dict(_bst)))
        return 1

    # The reverse edit drops the words the first edit added: the two entries those words name
    # (`NewCfg`, `ProbeCat`) become prune candidates and the group returns to its shipped bytes.
    _bstate_r = ({**_bstate[0], ("probe", "pathnodex"):
                  tuple(sorted(set(_bstate[0][("probe", "pathnodex")])
                               | {"config(newcfg)", "hidecategories(probecat)"}))},
                 _bstate[1], _bstate[2], _bstate[3])
    _bblobs_r = dict(_bblobs)
    _bst_r = Stats()
    globals()["_system_class_state"] = lambda system: _bstate_r
    try:
        _rprobs = apply_class_group_edits(_bpkg, {}, _bhit, _bnew, _bold, _bblobs_r, _bst_r)
    finally:
        globals()["_system_class_state"] = _orig_scs
    if (_rprobs or _bblobs_r.get(0) != _bpay0
            or sorted(_bpkg.name(i) for i in (_bst_r.get("name_cand_idx") or ())) != ["NewCfg", "ProbeCat"]):
        print("FAIL uscript-package: the closing-group reverse edit left %r (%r, cand %r)"
              % (_rprobs, _bblobs_r.get(0), _bst_r.get("name_cand_idx")))
        return 1

    # A `dependsOn(GUIPage)` names a package outside the chain: the record's dependency array gains it
    # (`GUI` at the fake table's index 8), and a declaration that drops the word drops the package again,
    # recording the entry as a prune candidate.
    class _BPD(_BP):
        def __init__(self):
            super().__init__()
            self.names = list(_bnames) + ["GUI", "GUIPage"]

    _doms = _bstate[0][("probe", "pathnodex")]
    _dstate_fwd = ({**_bstate[0], ("gui", "guipage"): ("native",)}, _bstate[1],
                   {**_bstate[2], ("gui", "guipage"): ("core", "object")}, _bstate[3])
    _dstate_bk = ({**_dstate_fwd[0], ("probe", "pathnodex"): tuple(sorted(set(_doms) | {"dependson(guipage)"}))},
                  _bstate[1], _dstate_fwd[2], _bstate[3])
    _dwith = "class PathNodeX extends NavigationPoint native dependsOn(GUIPage);\r\n"
    _dpk = _BPD()
    _dblobs = {0: _bpay0}
    _dst = Stats()
    _dstate = _dstate_fwd
    globals()["_system_class_state"] = lambda system: _dstate
    try:
        _dprobs = apply_class_group_edits(_dpk, {}, _bhit, _bold, _dwith, _dblobs, _dst)
    finally:
        globals()["_system_class_state"] = _orig_scs
    _dg = class_group_at(_dblobs[0], 2, len(_dpk.names))
    _dpk2 = _BPD()
    _dblobs2 = dict(_dblobs)
    _dst2 = Stats()
    _dstate = _dstate_bk
    globals()["_system_class_state"] = lambda system: _dstate
    try:
        _dprobs2 = apply_class_group_edits(_dpk2, {}, _bhit, _dwith, _bold, _dblobs2, _dst2)
    finally:
        globals()["_system_class_state"] = _orig_scs
    if (_dprobs or _dg is None or [_dpk.name(v) for v in _dg["names"]] != ["Probe", "Core", "GUI"]
            or _dprobs2 or _dblobs2.get(0) != _bpay0
            or sorted(_dpk2.name(i) for i in (_dst2.get("name_cand_idx") or ())) != ["GUI"]):
        print("FAIL uscript-package: the dependsOn add/drop wrote %r / %r / %r (%r, cand %r)"
              % (_dprobs, _dg, _dprobs2, _dblobs2.get(0), _dst2.get("name_cand_idx")))
        return 1

    _fpay = bytearray(b"\xaa" * 80)
    _fpay[40:44] = struct.pack("<I", 0x02000001)
    _fpay[44:60] = b"\x00" * 16
    _fnew, _fwhy = rewrite_class_flags(bytes(_fpay), 40, class_flag_expected({"abstract"}, ()),
                                       class_flag_expected({"abstract", "noexport"}, ()))
    if _fwhy or struct.unpack_from("<I", _fnew, 40)[0] != 0x02000101:
        print("FAIL uscript-package: rewrite_class_flags did not write the dword (%r %r)" % (_fwhy, _fnew))
        return 1
    if rewrite_class_flags(bytes(_fpay), 40, class_flag_expected({"noexport"}, ()),
                           class_flag_expected({"noexport"}, ()))[1] is None:
        print("FAIL uscript-package: rewrite_class_flags accepted a shipped word that disagrees")
        return 1
    _fpay2 = bytearray(b"\xaa" * 60)
    _fpay2[30:34] = struct.pack("<I", 0x12 | 0x400)
    _fpay2[34:50] = b"\x00" * 16
    _fnew2, _fwhy2 = rewrite_class_flags(bytes(_fpay2), 30,
                                         class_flag_expected({"native", "perobjectconfig"}, ()),
                                         class_flag_expected({"native"}, ()))
    if _fwhy2 or struct.unpack_from("<I", _fnew2, 30)[0] != 0x12:
        print("FAIL uscript-package: rewrite_class_flags did not clear the word's bit (%r %r)"
              % (_fwhy2, _fnew2))
        return 1
    _dwords = {("p", "root"): (), ("p", "base"): ("native", "safereplace"),
               ("p", "kid"): ("native",), ("q", "far"): ("native",),
               ("p", "own"): ("native", "safereplace")}
    _dsup = {("p", "root"): ("", ""), ("p", "base"): ("p", "root"), ("p", "kid"): ("p", "base"),
             ("q", "far"): ("p", "kid"), ("p", "own"): ("p", "base")}
    _moved = changed_flag_descendants(("p", "base"), ("native", "safereplace"), ("native",),
                                      words=_dwords, sup=_dsup)
    if set(_moved) != {("p", "kid"), ("q", "far")} or \
            changed_flag_descendants(("p", "base"), ("native", "safereplace"),
                                     ("native", "safereplace", "abstract"),
                                     words=_dwords, sup=_dsup) != {}:
        print("FAIL uscript-package: changed_flag_descendants read %r (a descendant that spells the word "
              "or an own-bit change must not move)" % (sorted(_moved),))
        return 1
    # The flag cascade's plan and CSV: an inherited word's change on `Base` moves `kid` (p) and `far` (q),
    # and the CSV round-trips into the loader the writer reads. A declaration that drops an own word moves
    # only descendants whose expectation actually changed (`abstract` moves none).
    with tempfile.TemporaryDirectory() as _ctd:
        _cedit = os.path.join(_ctd, "Base.uc")
        with open(_cedit, "w", encoding="utf-8", newline="") as _fh:
            _fh.write("class Base extends Root native;\r\n")
        _cpkgs, _crows = plan_flag_cascade(["p/Base=" + _cedit], words=_dwords, sup=_dsup)
        if _cpkgs != ["p", "q"]:
            print("FAIL uscript-package: plan_flag_cascade returned packages %r" % (_cpkgs,))
            return 1
        if sorted(_crows) != [("p", "kid", _moved[("p", "kid")][0], _moved[("p", "kid")][1]),
                              ("q", "far", _moved[("q", "far")][0], _moved[("q", "far")][1])]:
            print("FAIL uscript-package: plan_flag_cascade rows %r do not match the rule %r"
                  % (_crows, sorted(_moved.items())))
            return 1
        _ccsv = os.path.join(_ctd, "cascade.csv")
        with open(_ccsv, "w", encoding="utf-8", newline="") as _fh:
            _fh.write("package,class,old_bits,new_bits\n")
            for (_mp, _mc), (_ob, _nb) in sorted(_moved.items()):
                _fh.write("%s,%s,0x%X,0x%X\n" % (_mp, _mc, _ob, _nb))
        if load_flag_cascade(_ccsv) != {k: tuple(v) for k, v in _moved.items()}:
            print("FAIL uscript-package: load_flag_cascade did not round-trip the plan CSV")
            return 1
        with open(_cedit, "w", encoding="utf-8", newline="") as _fh:
            _fh.write("class Base extends Root native safereplace abstract;\r\n")
        if plan_flag_cascade(["p/Base=" + _cedit], words=_dwords, sup=_dsup) != ([], []):
            print("FAIL uscript-package: plan_flag_cascade reported an own-bit change as a cascade")
            return 1
    # An `extends` edit moves the ancestor chain, so the plan diffs the closing group and `ClassFlags`
    # against the shipped chain with the edited class's new super substituted (`plan_class_edits`): the
    # edited class's descendants inherit the new base's config, categories, `Within` and packages.
    _gsup = {("p", "none"): ("", ""), ("q", "none"): ("", ""),
             ("p", "root"): ("p", "none"), ("p", "base"): ("p", "root"),
             ("p", "kid"): ("p", "base"), ("q", "far"): ("p", "kid"),
             ("q", "other"): ("q", "none")}
    _gwords = {("p", "none"): ("native",), ("q", "none"): ("native",),
               ("p", "root"): ("native",),
               ("p", "base"): ("native", "safereplace", "config(base)", "hidecategories(a)"),
               ("p", "kid"): ("native",), ("q", "far"): ("native",),
               ("q", "other"): ("native", "placeable", "config(ocfg)")}
    _gwith = {("q", "other"): "OtherWithin"}
    _gpkgs = {"none": ["p"], "root": ["p"], "base": ["p"], "kid": ["p"], "far": ["q"], "other": ["q"]}
    if class_base_key("p", "Other", sup=_gsup, pkgs_map=_gpkgs) != ("q", "other") \
            or class_base_key("q", "Base", sup=_gsup, pkgs_map=_gpkgs) != ("p", "base") \
            or class_base_key("p", "Nowhere", sup=_gsup, pkgs_map=_gpkgs) is not None:
        print("FAIL uscript-package: class_base_key resolved a base wrong")
        return 1
    _gw2 = dict(_gwords)
    _gw2[("p", "base")] = ()
    _ov = class_group_expect_v(("p", "kid"), words=_gw2, withins=_gwith, sup=_gsup,
                               over={("p", "base"): ("q", "other")})
    if (_ov["deps"] != ["p", "q"] or _ov["cfg"] != "ocfg" or _ov["within"] != "OtherWithin"
            or _ov["cats"] != []):
        print("FAIL uscript-package: class_group_expect_v under a base override reads %r" % (_ov,))
        return 1
    with tempfile.TemporaryDirectory() as _gtd:
        _ge = os.path.join(_gtd, "Base.uc")
        with open(_ge, "w", encoding="utf-8", newline="") as _fh:
            _fh.write("class Base extends Other;\r\n")
        _gp = plan_class_edits(["p/Base=" + _ge], words=_gwords, sup=_gsup, withins=_gwith, pkgs_map=_gpkgs)
        if _gp["super_rows"] != [("p", "base", "q", "other")]:
            print("FAIL uscript-package: plan_class_edits super rows %r" % (_gp["super_rows"],))
            return 1
        _gf = sorted((p, c) for p, c, _ob, _nb in _gp["flag_rows"])
        _gg = {((p, c), f): v for p, c, f, v in _gp["group_rows"]}
        if _gf != [("p", "kid"), ("q", "far")] \
                or _gg.get((("p", "kid"), "cfg")) != "ocfg" \
                or _gg.get((("p", "kid"), "deps")) != "p|q" \
                or _gg.get((("p", "kid"), "within")) != "OtherWithin" \
                or sorted(_gp["pkgs"]) != ["p", "q"]:
            print("FAIL uscript-package: plan_class_edits base-change rows %r / %r / %r"
                  % (_gf, _gg, _gp["pkgs"]))
            return 1
        _gc = os.path.join(_gtd, "group.csv")
        with open(_gc, "w", encoding="utf-8", newline="") as _fh:
            _fh.write("package,class,field,value\n")
            for _mp, _mc, _f, _v in _gp["group_rows"]:
                _fh.write("%s,%s,%s,%s\n" % (_mp, _mc, _f, _v))
        _gl = load_group_cascade(_gc)
        if _gl.get(("p", "kid"), {}).get("deps") != ["p", "q"] \
                or _gl.get(("p", "kid"), {}).get("cfg") != "ocfg" \
                or _gl.get(("q", "far"), {}).get("cats") != []:
            print("FAIL uscript-package: load_group_cascade did not round-trip the plan CSV: %r" % (_gl,))
            return 1
    # An edited class the shipped census does not name is read from the base System's own text: a rename
    # back (`Engine/PathNodeX` -> `class PathNode`, on the packages that rename wrote) is one, and reading
    # its old declaration there is the same rule the census applies to the shipped packages.
    _bw_pk = types.SimpleNamespace(_class_texts_cache={
        "PathNodeX": ("// banner\r\nclass PathNodeX extends NavigationPoint native placeable;\r\n", None)})
    if base_class_words(_bw_pk, "pathnodex") != (("native", "placeable"), "", "NavigationPoint") \
            or base_class_words(_bw_pk, "Missing") is not None:
        print("FAIL uscript-package: base_class_words read %r" % (base_class_words(_bw_pk, "pathnodex"),))
        return 1
    with tempfile.TemporaryDirectory() as _btd:
        _be = os.path.join(_btd, "PathNode.uc")
        with open(_be, "w", encoding="utf-8", newline="") as _fh:
            _fh.write("class PathNode extends Root native;\r\n")
        try:
            plan_class_edits(["Engine/PathNodeX=" + _be], words=_gwords, sup=_gsup, withins=_gwith,
                             pkgs_map=_gpkgs)
            print("FAIL uscript-package: plan_class_edits admitted a class the census does not name")
            return 1
        except ValueError as _exc:
            if "names no shipped class" not in str(_exc):
                print("FAIL uscript-package: plan_class_edits refused %r" % (str(_exc),))
                return 1
        _bp = plan_class_edits(["Engine/PathNodeX=" + _be], words=_gwords, sup=_gsup, withins=_gwith,
                               pkgs_map=_gpkgs,
                               base_words={("engine", "pathnodex"): (("native",), "", "Root")})
        if _bp["flag_rows"] or _bp["group_rows"] or _bp["super_rows"] or _bp["pkgs"]:
            print("FAIL uscript-package: a census-less rename planned rows %r" % (_bp,))
            return 1
        # A derived old base that differs from the edit's moves the chain like any other declaration.
        with open(_be, "w", encoding="utf-8", newline="") as _fh:
            _fh.write("class PathNode extends Base native;\r\n")
        _bp2 = plan_class_edits(["Engine/PathNodeX=" + _be], words=_gwords, sup=_gsup, withins=_gwith,
                                pkgs_map=_gpkgs,
                                base_words={("engine", "pathnodex"): (("native",), "", "Root")})
        if _bp2["super_rows"] != [("engine", "pathnodex", "p", "base")]:
            print("FAIL uscript-package: a census-less base change planned %r" % (_bp2["super_rows"],))
            return 1
    # The plan's old state is the base System's own class texts (`_system_class_state`), so a rebuilt
    # base's renamed class (`PathNodeX` for `PathNode`) is in the descendant chain: `_resolve_base_sup`
    # links the base's own declarations, and a modifier-word change on the renamed class plans the
    # descendants' ClassFlags rows the census chain could not reach.
    _rs_sup = _resolve_base_sup(
        {("p", "pathnodex"), ("p", "kid"), ("q", "far"), ("s", "kid2")},
        {("p", "pathnodex"): "NavigationPoint", ("p", "kid"): "PathNodeX",
         ("q", "far"): "PathNodeX", ("s", "kid2"): "Dup"},
        {"navigationpoint": ["p"], "pathnodex": ["p"], "dup": ["q", "r"]})
    if _rs_sup[("p", "kid")] != ("p", "pathnodex") or _rs_sup[("q", "far")] != ("p", "pathnodex")             or _rs_sup[("p", "pathnodex")] != ("p", "navigationpoint")             or _rs_sup[("s", "kid2")] != ("", ""):
        print("FAIL uscript-package: _resolve_base_sup read %r" % (_rs_sup,))
        return 1
    _rw = {("p", "pathnodex"): ("native", "placeable"), ("p", "kid"): ("native",),
           ("q", "far"): ("native",), ("p", "navigationpoint"): ("native",)}
    with tempfile.TemporaryDirectory() as _rsd:
        _rse = os.path.join(_rsd, "PathNodeX.uc")
        with open(_rse, "w", encoding="utf-8", newline="") as _fh:
            _fh.write("class PathNodeX extends NavigationPoint native;\r\n")
        _rsp = plan_class_edits(["p/PathNodeX=" + _rse], words=_rw, withins={}, sup=_rs_sup,
                                pkgs_map={"pathnodex": ["p"], "navigationpoint": ["p"]})
        if sorted((p, c, ob, nb) for p, c, ob, nb in _rsp["flag_rows"]) != \
                [("p", "kid", 0x212, 0x12), ("q", "far", 0x212, 0x12)] or sorted(_rsp["pkgs"]) != ["p", "q"]:
            print("FAIL uscript-package: a census-less modifier change planned %r / %r"
                  % (_rsp["flag_rows"], _rsp["pkgs"]))
            return 1
    _nspecs = [{"num": None, "inner": None,
                "nested": {"num": None, "specs": [{"num": None, "inner": None, "nested": None},
                                                  {"num": None, "inner": {"num": None}, "nested": None}]}},
               {"num": None, "inner": {"num": None}, "nested": None}]
    if _assign_inline_numbers(_nspecs, 10) != 17 \
            or _inline_chain_heads(_nspecs) != [10, 15] \
            or _nspecs[0]["nested"]["num"] != 10 or _nspecs[0]["nested"]["specs"][0]["num"] != 11 \
            or _nspecs[0]["nested"]["specs"][1]["inner"]["num"] != 13 \
            or _nspecs[0]["num"] != 14 or _nspecs[1]["inner"]["num"] != 16:
        print("FAIL uscript-package: inline struct numbering/chain heads read wrong")
        return 1
    if uv.simple_type_text("pointer") != "pointer" or uv.simple_type_text("array<byte>") is not None \
            or uv.simple_type_text("delegate<OnDone>") is not None \
            or uv.type_edit({"type": "int"}, {"type": "Actor"}) != ("int", "actor") \
            or uv.type_edit({"type": "pointer"}, {"type": "Actor"}) != ("pointer", "actor") \
            or uv.type_edit({"type": "int"}, {"type": "array<int>"}) \
            or uv.scalar_array_edit({"type": "int"}, {"type": "array<Actor>"}) != ("to_array", "int", "actor") \
            or uv.scalar_array_edit({"type": "array<byte>"}, {"type": "float"}) != ("to_scalar", "float", "byte") \
            or uv.scalar_array_edit({"type": "array<byte>"}, {"type": "array<int>"}) \
            or type_word_checked("PointerProperty", "") != 0x2000 \
            or type_word_checked("StrProperty", "") != 0x400000 \
            or type_word_checked("StructProperty", "NoSuchStruct") != 0 \
            or type_flags(0x2002, 0x2002, 0x2002, 0x2000, 0) != 0x2002 \
            or type_flags(0x2002, 0x2002, 0x2, 0x2000, 0) != 0x2 \
            or type_flags(0x2, 0x2, 0x2, 0, 0x2000) != 0x2002 \
            or type_flags(0x400002, 0x2, 0x2, 0x400000, 0) != 0x2:
        print("FAIL uscript-package: the scalar/array type rules read wrong")
        return 1
    if uv.ref_type_edit({"type": "Actor"}, {"type": "Pawn"}) != ("actor", "pawn") \
            or uv.ref_type_edit({"type": "int"}, {"type": "Actor"}) \
            or uv.ref_type_edit({"type": "array<byte>"}, {"type": "array<int>"}) \
            or uv.array_type_edit({"type": "array<byte>"}, {"type": "array<int>"}) != ("byte", "int") \
            or uv.array_type_edit({"type": "byte"}, {"type": "int"}):
        print("FAIL uscript-package: ref_type_edit/array_type_edit reads the type rules wrong")
        return 1
    # a primitive record rewrite: the record's class, type word and references move; a record that does not
    # follow the old type's rule is refused
    _pnames = ["Actor", "IntProperty", "StrProperty", "ByteProperty", "Class"]
    _synth = types.SimpleNamespace(
        imports=[{"name": 1, "class": 4}, {"name": 2, "class": 4}, {"name": 3, "class": 4}],
        exports=[{"index": 0, "class": 1, "super": 0, "outer": 1, "name": 0}],
        name=lambda i: _pnames[i] if i < len(_pnames) else "",
        class_name_of=lambda e: _pnames[e["class"]] if e["class"] > 0 else "")
    _rec = {"index": 0}
    _pay = property_payload(0, 0, 0, 1, 0, "IntProperty")
    _fe = prop_front(_pay)[1]
    _info, _why = apply_prim_type_record(_synth, {1: "IntProperty"}, _rec, _pay, _fe, 0, "IntProperty", "StrProperty")
    if _why or _info[0] != 0x400000 or _info[1] != b"" or _info[2] is None:
        print("FAIL uscript-package: apply_prim_type_record int -> string wrote %r / %r" % (_info, _why))
        return 1
    _info2, _why2 = apply_prim_type_record(_synth, {1: "IntProperty"}, _rec, _pay, _fe, 0x400000, "IntProperty",
                                           "FloatProperty")
    if not _why2 or "ctor word" not in _why2:
        print("FAIL uscript-package: a record carrying a ctor word for an int was not refused: %r" % _why2)
        return 1
    _info3, _why3 = apply_prim_type_record(_synth, {1: "IntProperty"}, _rec, _pay, _fe, 0, "IntProperty", "ByteProperty")
    if _why3 or _info3[1] != b"\x00":
        print("FAIL uscript-package: apply_prim_type_record int -> byte did not write the zero reference: %r / %r"
              % (_info3, _why3))
        return 1
    var_mod = base.replace("var int Count;", "var config int Count;", 1)
    if uncompiled_edit_problem(base, var_mod) is not None:
        print("FAIL uscript-package: a `var` modifier edit was refused: %r"
              % uncompiled_edit_problem(base, var_mod))
        return 1
    const_base = ("class Probe extends Actor;\r\n"
                  "const LIMIT = 4;\r\n"
                  "var int Count[LIMIT];\r\n"
                  "function int GetCount()\r\n"
                  "{\r\n"
                  "\treturn LIMIT;\r\n"
                  "}\r\n")
    const_edit = const_base.replace("const LIMIT = 4;", "const LIMIT = 300;")
    if uncompiled_edit_problem(const_base, const_edit) is not None:
        print("FAIL uscript-package: a const value edit was refused: %r"
              % uncompiled_edit_problem(const_base, const_edit))
        return 1
    if uncompiled_edit_problem(const_base, const_base.replace("const LIMIT = 4;", "const LIMIT = Foo;")) is None:
        print("FAIL uscript-package: a non-literal const value edit was allowed")
        return 1
    _ccnames = ["None", "Probe", "LIMIT"]
    _cpkg = types.SimpleNamespace(
        exports=[{"index": 0, "outer": 0, "name": 1}, {"index": 1, "outer": 1, "name": 2}],
        name=lambda i: _ccnames[i] if i < len(_ccnames) else "",
        class_name_of=lambda e: "Class" if e["index"] == 0 else "Const",
        script_text=lambda e: const_base if e["index"] == 0 else None,
        path="")
    _cblobs = {1: uc.const_payload(0, " 4")}
    _cst = Stats()
    _cprobs = apply_const_edits(_cpkg, {1: "Class", 2: "Const"}, _cpkg.exports[0], const_base, const_edit,
                                _cblobs, _cst)
    if (_cprobs or _cblobs[1] != uc.const_payload(0, " 300") or _cst.get("const_records") != 1
            or _cst.get("resized") != 1):
        print("FAIL uscript-package: apply_const_edits wrote %r / %r / %r"
              % (_cblobs.get(1), _cst, _cprobs))
        return 1
    _cblobs_k = {1: uc.const_payload(0, " 4")}
    _ckprobs = apply_const_edits(_cpkg, {1: "Class", 2: "Const"}, _cpkg.exports[0], const_base, const_edit,
                                 _cblobs_k, Stats(), keep_sizes=True)
    if not _ckprobs or "keep-payload-sizes" not in _ckprobs[0] or _cblobs_k[1] != uc.const_payload(0, " 4"):
        print("FAIL uscript-package: --keep-payload-sizes did not refuse a resized Const payload: %r" % _ckprobs)
        return 1
    _sigtxt = ("class P extends Actor;\r\n"
               "const N = 2;\r\n"
               "var int A[N];\r\n"
               "function F(out int B[N])\r\n"
               "{\r\n"
               "\tlocal string C[N];\r\n"
               "\treturn B[0];\r\n"
               "}\r\n")
    _spans = _const_sig_spans(_sigtxt)
    _bp, _lp = _sigtxt.index("B[N]"), _sigtxt.index("C[N]")
    _vp, _np = _sigtxt.index("A[N]"), _sigtxt.index("B[0]")
    if not (any(s0 <= _bp < e0 for s0, e0 in _spans) and any(s0 <= _lp < e0 for s0, e0 in _spans)
            and not any(s0 <= _vp < e0 for s0, e0 in _spans)
            and not any(s0 <= _np < e0 for s0, e0 in _spans)):
        print("FAIL uscript-package: _const_sig_spans split %r" % (_spans,))
        return 1
    if not _const_specs_dim_only([("B", "IntProperty", "", 0x80, 2)],
                                 [("B", "IntProperty", "", 0x80, 4)]):
        print("FAIL uscript-package: _const_specs_dim_only missed a moved ArrayDim")
        return 1
    if _const_specs_dim_only([("B", "IntProperty", "", 0x80, 2)], [("B", "IntProperty", "", 0x81, 2)]):
        print("FAIL uscript-package: _const_specs_dim_only accepted a moved flag word")
        return 1
    if _const_nearest_index("limit", [{"other"}, {"limit"}, {"limit"}]) != 1 \
            or _const_nearest_index("limit", [{"other"}, set()]) is not None:
        print("FAIL uscript-package: _const_nearest_index did not pick the nearest declarer")
        return 1
    # A `const` declaration added or removed (`--drop`/`--add` `PACKAGE/CLASS.const:NAME`): the line cutter
    # and its inverse, the spec, the mention-kind classifier and the cascade CSV reader.
    cbase = ("class Probe extends Actor;\r\n"
             "\r\n"
             "\tconst FIRST = 1;\r\n"
             "\tconst SECOND = 2;\r\n"
             "\r\n"
             "function Foo()\r\n"
             "{\r\n"
             "\treturn;\r\n"
             "}\r\n")
    if const_spec("const:SECOND") != "SECOND" or const_spec("var:X") is not None \
            or const_spec("enum:Y") is not None:
        print("FAIL uscript-package: const_spec reads %r / %r"
              % (const_spec("const:SECOND"), const_spec("var:X")))
        return 1
    cdropped, ccut = drop_const_declaration(cbase, "FIRST")
    ctext, cnxt, cstart = const_declaration_text(cbase, "FIRST")
    if cnxt != "SECOND" or cbase[:cstart] + ctext + cbase[cstart + len(ctext):] != cbase \
            or cbase[:cstart] + cbase[cstart + len(ctext):] != cdropped \
            or ccut != (len(cbase) - len(cdropped), 1) or ctext != "\tconst FIRST = 1;\r\n":
        print("FAIL uscript-package: drop_const_declaration/const_declaration_text read %r / %r / %r"
              % (ctext, cnxt, ccut))
        return 1
    try:
        drop_const_declaration(cbase, "NOPE")
        print("FAIL uscript-package: drop_const_declaration cut an absent const")
        return 1
    except ValueError:
        pass
    ck = _const_mention_kinds(cbase.replace("\treturn;", "\tCount = SECOND; x = SECOND;"), "second")
    if ck.get("body") != 2 or ck.get("var_dim"):
        print("FAIL uscript-package: _const_mention_kinds read %r" % (dict(ck),))
        return 1
    ck2 = _const_mention_kinds("class P extends Actor;\r\nvar int A[LIM];\r\nfunction F()\r\n"
                               "{\r\n\treturn A[LIM];\r\n}\r\n", "lim")
    if ck2.get("var_dim") != 1 or ck2.get("body") != 1:
        print("FAIL uscript-package: _const_mention_kinds split %r" % (dict(ck2),))
        return 1
    _ccdir = tempfile.mkdtemp()
    try:
        _ccpath = os.path.join(_ccdir, "const-cascade.csv")
        with open(_ccpath, "w", newline="", encoding="utf-8") as _fh:
            _fh.write("package,class,const,kind,old_value,new_value\n"
                      "StargateContent.u,StaffWeaponProjectile,max_spawn_sounds,var_dim, 3, 4\n")
        _ccl = load_const_cascade(_ccpath)
        if _ccl != {("stargatecontent.u", "staffweaponprojectile", "max_spawn_sounds", "var_dim"):
                    (" 3", " 4")}:
            print("FAIL uscript-package: load_const_cascade read %r" % (_ccl,))
            return 1
    finally:
        import shutil
        shutil.rmtree(_ccdir, ignore_errors=True)
    var_add = base.replace("var int Count;", "var int Count;\r\nvar int Extra;", 1)
    why = uncompiled_edit_problem(base, var_add)
    if not why or "adds or removes a class `var`" not in why:
        print("FAIL uscript-package: a `var` declaration added by an edit was not refused: %r" % why)
        return 1
    # A class-level `var` declaration added or removed (`--drop`/`--add` `PACKAGE/CLASS.var:NAME`): the cutter,
    # its inverse and the refusal of a statement that declares two names.
    vbase = ("class Probe extends Actor;\r\n"
             "\r\n"
             "\tvar int Count;\r\n"
             "\tvar float Speed, MaxSpeed;\r\n"
             "\r\n"
             "function Foo()\r\n"
             "{\r\n"
             "}\r\n"
             "}\r\n")
    if (var_spec("var:Count") != "Count" or var_spec("Probe.Foo") is not None
            or split_decl_spec("Probe.var:Count")[3] != "var:Count"):
        print("FAIL uscript-package: var_spec reads %r / %r" % (var_spec("var:Count"), var_spec("Probe.Foo")))
        return 1
    if (delegate_spec("delegate:OnDone") != "OnDone" or delegate_spec("var:Count") is not None
            or split_decl_spec("Probe.delegate:OnDone")[3] != "delegate:OnDone"):
        print("FAIL uscript-package: delegate_spec reads %r" % (delegate_spec("delegate:OnDone"),))
        return 1
    if (struct_spec("struct:Range2") != "Range2" or struct_spec("var:Count") is not None
            or struct_spec("enum:EMode") is not None
            or split_decl_spec("Probe.struct:Range2")[3] != "struct:Range2"):
        print("FAIL uscript-package: struct_spec reads %r" % (struct_spec("struct:Range2"),))
        return 1
    if (enum_spec("enum:EMode") != "EMode" or enum_spec("var:Count") is not None
            or enum_spec("delegate:OnDone") is not None
            or split_decl_spec("Probe.enum:EMode")[3] != "enum:EMode"):
        print("FAIL uscript-package: enum_spec reads %r" % (enum_spec("enum:EMode"),))
        return 1
    dbase = ("class P extends Actor;\r\n\r\n"
             "// delegate OnCommented(int A);\r\n"
             "delegate OnDone(int A);\r\n\r\n"
             "delegate bool OnCheck(GUIComponent Sender)\r\n"
             "{\r\n\treturn true;\r\n}\r\n\r\n"
             "function int F()\r\n{\r\n\treturn 1;\r\n}\r\n")
    if [n for n, _s, _e in _delegate_spans(dbase)] != ["OnDone", "OnCheck"]:
        print("FAIL uscript-package: _delegate_spans read %r" % ([n for n, _s, _e in _delegate_spans(dbase)],))
        return 1
    dcut, dinfo = drop_delegate_declaration(dbase, "OnDone")
    if "OnDone" in dcut or "delegate bool OnCheck" not in dcut \
            or dinfo != (len(dbase) - len(dcut), 2):
        print("FAIL uscript-package: drop_delegate_declaration cut %r (%r)" % (dcut, dinfo))
        return 1
    dcut2, _di2 = drop_delegate_declaration(dbase, "OnCheck")
    if "OnCheck" in dcut2 or "\treturn true;" in dcut2 or "function int F()" not in dcut2:
        print("FAIL uscript-package: drop_delegate_declaration left a body %r" % dcut2)
        return 1
    try:
        drop_delegate_declaration(dbase, "OnMissing")
        print("FAIL uscript-package: drop_delegate_declaration cut an absent delegate")
        return 1
    except ValueError:
        pass
    ddecl, dnext, dat = delegate_declaration_text(dbase, "OnDone")
    if ddecl != "delegate OnDone(int A);\r\n\r\n" or dnext != "OnCheck" or dat != dbase.index("delegate OnDone"):
        print("FAIL uscript-package: delegate_declaration_text read %r %r %r" % (ddecl, dnext, dat))
        return 1
    if insert_declaration(dcut, ddecl, "@%d" % dat)[0] != dbase:
        print("FAIL uscript-package: inserting a dropped `delegate` back at its offset is not the original text")
        return 1
    # A body-bearing delegate declaration parses the same signature; the body is the emitter's bytes.
    dret, dparams, dloc = delegate_signature(
        "delegate bool OnCheck(GUIComponent Sender)\r\n{\r\n\treturn true;\r\n}")
    if dret != "bool" or dloc or len(dparams) != 1 or dparams[0][1:3] != ("GUIComponent", "Sender"):
        print("FAIL uscript-package: a body-bearing delegate declaration read %r %r %r"
              % (dret, dparams, dloc))
        return 1
    dret, dparams, dloc = delegate_signature("delegate bool OnCheck(out byte Key, optional string Text);")
    if dret != "bool" or dloc or [(p[0], p[1], p[2]) for p in dparams] != \
            [(["out"], "byte", "Key"), (["optional"], "string", "Text")]:
        print("FAIL uscript-package: delegate_signature read %r %r" % (dret, dparams))
        return 1
    vcut, vinfo = drop_var_declaration(vbase, "Count")
    if "\tvar int Count;\r\n" in vcut or vinfo != (17, 1):
        print("FAIL uscript-package: drop_var_declaration cut %r (%r)" % (vcut, vinfo))
        return 1
    vdecl, vnext, vat = var_declaration_text(vbase, "Count")
    if vdecl != "\tvar int Count;\r\n" or vnext != "Speed" or vat != vbase.index("\tvar int Count;"):
        print("FAIL uscript-package: var_declaration_text read %r %r %r" % (vdecl, vnext, vat))
        return 1
    if insert_declaration(vcut, vdecl, "@%d" % vat)[0] != vbase:
        print("FAIL uscript-package: inserting a dropped `var` back at its offset is not the original text")
        return 1
    # A statement declaring several names keeps the others: dropping one declarator cuts it from the comma
    # list, and dropping the first carries the type prefix onto the next one.
    v2 = drop_var_declaration(vbase, "Speed")
    if v2[0].count("var float MaxSpeed;") != 1 or "Speed," in v2[0]:
        print("FAIL uscript-package: dropping Speed from `var float Speed, MaxSpeed;` gave %r" % v2)
        return 1
    v3 = drop_var_declaration(vbase, "MaxSpeed")
    if v3[0].count("var float Speed;") != 1 or "MaxSpeed" in v3[0]:
        print("FAIL uscript-package: dropping MaxSpeed from `var float Speed, MaxSpeed;` gave %r" % v3)
        return 1
    v4 = drop_var_declaration(vbase.replace("Speed, MaxSpeed", "Speed, Middle, MaxSpeed"), "Middle")
    if v4[0].count("var float Speed, MaxSpeed;") != 1:
        print("FAIL uscript-package: dropping a middle declarator gave %r" % v4)
        return 1
    try:
        drop_var_declaration(vbase, "Nope")
        print("FAIL uscript-package: dropping a `var` the text does not declare was not refused")
        return 1
    except ValueError:
        pass
    # A dropped `var` a `replication { }` entry or `persistent` list names: the name goes from the list, an
    # unconditional entry standing empty goes whole, and a sole name beside an `if` condition is refused.
    rbase = ("class Probe extends Actor;\r\n"
             "\tvar int Count;\r\n"
             "\tvar int Other;\r\n"
             "replication\r\n"
             "{\r\n"
             "\treliable if (Role == ROLE_Authority)\r\n"
             "\t\tCount, Other;\r\n"
             "\tunreliable\r\n"
             "\t\tOther;\r\n"
             "}\r\n"
             "persistent\r\n"
             "\tCount, Other;\r\n")
    rc, _ri = drop_var_declaration(rbase, "Count")
    if "Count, Other" in rc or "Other, Count" in rc or "\t\tOther;" not in rc \
            or "persistent\r\n\tOther;" not in rc or "var int Count;" in rc:
        print("FAIL uscript-package: dropping Count from a replication/persistent list gave %r" % rc)
        return 1
    ro, _ri = drop_var_declaration(rbase, "Other")
    if "Other" in ro or "reliable if (Role == ROLE_Authority)\r\n\t\tCount;" not in ro \
            or "persistent\r\n\tCount;" not in ro:
        print("FAIL uscript-package: dropping Other from a replication/persistent list gave %r" % ro)
        return 1
    rref = ("class P extends Actor;\r\n\tvar int Only;\r\nreplication\r\n{\r\n"
            "\treliable if (Role == ROLE_Authority)\r\n\t\tOnly;\r\n}\r\n")
    try:
        drop_var_declaration(rref, "Only")
        print("FAIL uscript-package: dropping the sole name of a conditional entry was not refused")
        return 1
    except ValueError as exc:
        if "replication" not in str(exc):
            print("FAIL uscript-package: the conditional-entry refusal does not name the entry: %s" % exc)
            return 1
    # the two-byte field of a `0x20` record is its entry's expanded condition start (`net_property_offset`)
    if net_property_offset([0, 14], [{"names": ["a"]}, {"names": ["b", "c"]}], "c") != 14 \
            or net_property_offset([0, 14], [{"names": ["a"]}, {"names": ["b", "c"]}], "zz") is not None \
            or net_property_offset(None, [{"names": ["a"]}], "a") is not None:
        print("FAIL uscript-package: net_property_offset does not resolve a condition start per name")
        return 1
    vanch = insert_declaration(vbase, "\tvar int Extra;\r\n", class_body_anchor(vbase))[0]
    vextra = [x for x in uv.parse_class_vars(vanch, masked=uv.active_arms(vanch))[0] if x["name"] == "Extra"]
    if len(vextra) != 1 or not vanch.rstrip().endswith("}"):
        print("FAIL uscript-package: a `var` inserted at class_body_anchor is not inside the class body")
        return 1
    # an anchor naming an existing `var` line puts the declaration in front of it
    if insert_declaration(vbase, "\tvar int Extra;\r\n", "Speed")[0].index("Extra") > vbase.index("Speed"):
        print("FAIL uscript-package: a `var` anchor did not insert before the named declaration")
        return 1
    hdr_edit = base.replace("function BeginState()", "function BeginState(int N)", 1)
    why = uncompiled_edit_problem(base, hdr_edit)
    if why is not None:
        print("FAIL uscript-package: a parameter added to a state declaration was refused: %r" % why)
        return 1
    # a signature edit compiles (`apply_signature_edits`): a parameter's type, its modifier word, its
    # dimension, its name, a return type, a parameter added or removed, a return value gained or dropped
    # (an appended or cut child record) and an `array<>` element-type / array<->scalar change (the `Inner`
    # record beside it).
    sigbase = (base.replace("function BeginState()", "function BeginState(float Delta)", 1)
               .replace("state Dying", "function int GetCount()\r\n{\r\n\treturn 1;\r\n}\r\nstate Dying", 1))
    for old_s, new_s, label in (("float Delta", "int Delta", "parameter type"),
                                ("float Delta", "out float Delta", "parameter modifier"),
                                ("float Delta", "float Delta[4]", "parameter dimension"),
                                ("float Delta", "float Dwell", "parameter name"),
                                ("function int GetCount()", "function float GetCount()", "return type")):
        why = uncompiled_edit_problem(sigbase, sigbase.replace(old_s, new_s, 1))
        if why is not None:
            print("FAIL uscript-package: a signature %s edit was refused: %r" % (label, why))
            return 1
    why = uncompiled_edit_problem(sigbase, sigbase.replace("BeginState(float Delta)",
                                                           "BeginState(float Delta, int Extra)", 1))
    if why is not None:
        print("FAIL uscript-package: a parameter added by an edit was refused: %r" % why)
        return 1
    why = uncompiled_edit_problem(sigbase, sigbase.replace("BeginState(float Delta)",
                                                           "BeginState()", 1))
    if why is not None:
        print("FAIL uscript-package: a parameter removed by an edit was refused: %r" % why)
        return 1
    why = uncompiled_edit_problem(sigbase, sigbase.replace("function int GetCount()", "function GetCount()", 1))
    if why is not None:
        print("FAIL uscript-package: a return value dropped by an edit was refused: %r" % why)
        return 1
    why = uncompiled_edit_problem(sigbase, sigbase.replace("function BeginState(float Delta)",
                                                           "function int BeginState(float Delta)", 1))
    if why is not None:
        print("FAIL uscript-package: a return value gained by an edit was refused: %r" % why)
        return 1
    # `align_specs`: an addition beside a renamed or reordered sibling pairs what survived (`pairs`),
    # leaves the rest in `added`/`removed`; equal counts pair every position.
    _o = [("A", "IntProperty", "", 0x80, 1), ("B", "FloatProperty", "", 0x80, 1), ("C", "StrProperty", "", 0x80, 1)]
    _n = [("B", "FloatProperty", "", 0x80, 1), ("A2", "IntProperty", "", 0x80, 1),
          ("C", "StrProperty", "", 0x80, 1), ("D", "ByteProperty", "", 0x80, 1)]
    _pairs, _rem, _add = align_specs(_o, _n)
    if _pairs != [(1, 0), (2, 2)] or _rem != [0] or _add != [1, 3]:
        print("FAIL uscript-package: align_specs paired %r removed %r added %r" % (_pairs, _rem, _add))
        return 1
    _pairs, _rem, _add = align_specs(_o, [("A3", "IntProperty", "", 0x80, 1), ("B", "FloatProperty", "", 0x80, 1),
                                          ("C", "StrProperty", "", 0x80, 1)])
    if _pairs != [(0, 0), (1, 1), (2, 2)] or _rem or _add:
        print("FAIL uscript-package: align_specs at equal count did not pair by position")
        return 1
    _pairs, _rem, _add = align_specs(_o, [("B", "FloatProperty", "", 0x80, 1), ("C", "StrProperty", "", 0x80, 1),
                                          ("D", "ByteProperty", "", 0x80, 1), ("E", "IntProperty", "", 0x80, 1)])
    if _pairs != [(1, 0), (2, 1)] or _rem != [0] or _add != [2, 3]:
        print("FAIL uscript-package: align_specs on a removal plus additions paired %r/%r/%r"
              % (_pairs, _rem, _add))
        return 1
    # the Inner record an `array<X>` record references: same name, outer = the array record, and the
    # `Next` link a chain relink writes
    _names = ["Thing", "Thing"]
    _stub = types.SimpleNamespace(path=None, names=[("Thing", 0), ("Thing", 0)],
                                  exports=[{"index": 0, "class": -1, "super": 0, "outer": 1, "name": 0},
                                           {"index": 1, "class": -2, "super": 0, "outer": 1, "name": 0}],
                                  name=lambda i: _names[i] if i < len(_names) else "",
                                  class_name_of=lambda e: "ArrayProperty" if e["index"] == 0 else "IntProperty")
    _blobs = {0: property_payload(0, 0x400000, 2, 1, 0, "ArrayProperty"),
              1: property_payload(0, 0, 0, 1, 0, "IntProperty")}
    if inner_record(_stub, _blobs, 0, "thing") != 1:
        print("FAIL uscript-package: inner_record did not find the Inner record beside an array record")
        return 1
    if inner_record(_stub, _blobs, 0, "other") is not None:
        print("FAIL uscript-package: inner_record found an Inner record under another name")
        return 1
    _linked = set_prop_next(property_payload(0, 0x80, 0, 1, 0, "IntProperty"), 9)
    if prop_front(_linked)[0][2] != 9:
        print("FAIL uscript-package: set_prop_next did not write the Next link")
        return 1
    if param_flags(0x400000, ["out", "optional", "coerce", "const"]) != 0x400000 | 0x80 | 0x100 | 0x10 | 0x800 | 0x1:
        print("FAIL uscript-package: param_flags does not set the measured bits")
        return 1
    if param_flags(0, ["coerce"]) & 0x20:
        print("FAIL uscript-package: param_flags sets CPF_Net 0x20 for coerce")
        return 1
    if return_flags(0x400000) != 0x400580:
        print("FAIL uscript-package: return_flags is not the word OR 0x580")
        return 1
    # the payload a rebuilt signature record is: [0][0][Next] + ArrayDim + flags + category + ref bytes
    pay = property_payload(7, param_flags(0x400000, ["optional"]), 5, 2, 0)
    if pay != b"\x00\x00\x07" + struct.pack("<i", 2) + struct.pack("<I", 0x400090) + b"\x00" + bytes([5]):
        print("FAIL uscript-package: property_payload does not build the parameter record the rule names: %r"
              % pay)
        return 1
    added = base.replace("Dead:\r\n", "function int Extra()\r\n\t{\r\n\t\treturn 1;\r\n\t}\r\n"
                         "Dead:\r\n", 1)
    if uncompiled_edit_problem(base, added, {"extra"}) is not None:
        print("FAIL uscript-package: an --add declaration was refused: %r"
              % uncompiled_edit_problem(base, added, {"extra"}))
        return 1
    why = uncompiled_edit_problem(base, added)
    if not why or "declaration's header" not in why:
        print("FAIL uscript-package: an un-named added declaration was not refused: %r" % why)
        return 1
    commented = base.replace("var int Count;", "var int Count; // note", 1)
    if uncompiled_edit_problem(base, commented) is not None:
        print("FAIL uscript-package: a comment edit was refused: %r"
              % uncompiled_edit_problem(base, commented))
        return 1
    # an inline `enum`/`struct` on a `var` line is the same record a `var` compiles to; the block's members
    # are an export of their own, so an edit may change the declaration's modifiers/category and not its type.
    ibase = ("class Probe extends Actor;\r\n"
             "var(Display) enum EShape\r\n"
             "{\r\n"
             "\tS_A,\r\n"
             "\tS_B,\r\n"
             "} Shape;\r\n"
             "Var config int Capital;\r\n"
             "function DoIt()\r\n"
             "{\r\n"
             "\tHealth = 1;\r\n"
             "}\r\n")
    for mod, why_ok in (("var(Display) const enum EShape", "modifier"), ("var() enum EShape", "category")):
        why = uncompiled_edit_problem(ibase, ibase.replace("var(Display) enum EShape", mod, 1))
        if why is not None:
            print("FAIL uscript-package: an inline-enum `var` %s edit was refused: %r" % (why_ok, why))
            return 1
    why = uncompiled_edit_problem(ibase, ibase.replace("Var config int Capital;", "Var int Capital;", 1))
    if why is not None:
        print("FAIL uscript-package: a capital-`Var` modifier edit was refused: %r" % why)
        return 1
    why = uncompiled_edit_problem(ibase, ibase.replace("\tS_B,\r\n", "\tS_C,\r\n", 1))
    if why is not None:
        print("FAIL uscript-package: an inline-enum member edit was refused: %r" % why)
        return 1
    ebase = "class Probe extends Actor;\r\nenum EMode\r\n{\r\n\tM_A,\r\n\tM_B\r\n};\r\n"
    eedit = ebase.replace("\tM_B\r\n", "\tM_B,\r\n\tM_C\r\n", 1)
    why = uncompiled_edit_problem(ebase, eedit)
    if why is not None:
        print("FAIL uscript-package: an enum member edit was refused: %r" % why)
        return 1
    why = uncompiled_edit_problem(ebase, ebase + "enum ENew\r\n{\r\n\tN_A\r\n};\r\n")
    if not why or "enum declaration" not in why:
        print("FAIL uscript-package: adding an enum declaration was not refused: %r" % why)
        return 1
    enew = ebase + "enum ENew\r\n{\r\n\tN_A\r\n};\r\n"
    if uncompiled_edit_problem(ebase, enew, allowed=("enum:ENew",)) is not None:
        print("FAIL uscript-package: an enum add the run names was refused: %r"
              % uncompiled_edit_problem(ebase, enew, allowed=("enum:ENew",)))
        return 1
    if uncompiled_edit_problem(ebase, enew, allowed=("enum:EOther",)) is None:
        print("FAIL uscript-package: an enum add the run does not name was allowed")
        return 1
    ecut, einfo = drop_enum_declaration(ebase, "EMode")
    if ecut != "class Probe extends Actor;\r\n" or einfo != (len(ebase) - len(ecut), 5):
        print("FAIL uscript-package: drop_enum_declaration cut %r (%r)" % (ecut, einfo))
        return 1
    edecl, enext, eat = enum_declaration_text(ebase, "EMode")
    if edecl != ebase[len("class Probe extends Actor;\r\n"):] or eat != len("class Probe extends Actor;\r\n"):
        print("FAIL uscript-package: enum_declaration_text read %r %r %r" % (edecl, enext, eat))
        return 1
    if insert_declaration(ecut, edecl, "@%d" % eat)[0] != ebase:
        print("FAIL uscript-package: inserting a dropped `enum` back at its offset is not the original text")
        return 1
    if uncompiled_edit_problem(ebase, ecut, allowed=("enum:EMode",)) is not None:
        print("FAIL uscript-package: a dropped `enum EMode` was refused: %r"
              % uncompiled_edit_problem(ebase, ecut, allowed=("enum:EMode",)))
        return 1
    if uncompiled_edit_problem(ebase, ecut, allowed=("enum:EOther",)) is None:
        print("FAIL uscript-package: an enum removal the drop does not name was allowed")
        return 1
    try:
        drop_enum_declaration(ibase, "EShape")
        print("FAIL uscript-package: drop_enum_declaration cut an inline `var` enum")
        return 1
    except ValueError as exc:
        if "inline" not in str(exc):
            print("FAIL uscript-package: drop_enum_declaration refused an inline enum as %r" % (exc,))
            return 1
    sdrop = "class Probe extends Actor;\r\nstruct ProbeS\r\n{\r\n\tvar() int X;\r\n};\r\n"
    scout, sinfo = drop_struct_declaration(sdrop, "ProbeS")
    if scout != "class Probe extends Actor;\r\n" or sinfo != (len(sdrop) - len(scout), 4):
        print("FAIL uscript-package: drop_struct_declaration cut %r (%r)" % (scout, sinfo))
        return 1
    sdecl_t, snext, sat = struct_declaration_text(sdrop, "ProbeS")
    if sdecl_t != sdrop[len("class Probe extends Actor;\r\n"):] or sat != len("class Probe extends Actor;\r\n"):
        print("FAIL uscript-package: struct_declaration_text read %r %r %r" % (sdecl_t, snext, sat))
        return 1
    if insert_declaration(scout, sdecl_t, "@%d" % sat)[0] != sdrop:
        print("FAIL uscript-package: inserting a dropped `struct` back at its offset is not the original text")
        return 1
    if uncompiled_edit_problem(sdrop, scout, allowed=("struct:ProbeS",)) is not None:
        print("FAIL uscript-package: a dropped `struct ProbeS` was refused: %r"
              % uncompiled_edit_problem(sdrop, scout, allowed=("struct:ProbeS",)))
        return 1
    if uncompiled_edit_problem(sdrop, scout, allowed=("struct:Other",)) is None:
        print("FAIL uscript-package: a struct removal the drop does not name was allowed")
        return 1
    try:
        drop_struct_declaration("class P;\r\nvar struct S { var() int A; } V;\r\n", "S")
        print("FAIL uscript-package: drop_struct_declaration cut an inline `var` struct")
        return 1
    except ValueError as exc:
        if "inline" not in str(exc):
            print("FAIL uscript-package: drop_struct_declaration refused an inline struct as %r" % (exc,))
            return 1
    why = uncompiled_edit_problem(ebase, ebase.replace("EMode", "EOther"))
    if why is not None:
        print("FAIL uscript-package: renaming an enum declaration was refused: %r" % why)
        return 1
    if ue.enum_payload(0, [1, 2]) != bytes([0, 0, 0, 2, 1, 2]):
        print("FAIL uscript-package: enum_payload does not encode [0][0][Next][count][entries]")
        return 1
    why = uncompiled_edit_problem(ibase, ibase.replace("EShape", "EOther"))
    if why is not None:
        print("FAIL uscript-package: an inline-enum rename was refused with its own reason: %r" % why)
        return 1
    why = uncompiled_edit_problem(ibase, ibase.replace("Var config int Capital;", "Var config float Capital;", 1))
    if why is not None:
        print("FAIL uscript-package: a capital-`Var` primitive type edit was refused: %r" % why)
        return 1
    why = uncompiled_edit_problem(ibase, ibase.replace("Var config int Capital;", "Var config actor Capital;", 1))
    if why is not None:
        print("FAIL uscript-package: a capital-`Var` named type edit was refused: %r" % why)
        return 1
    # a `struct` block is a `Struct` export plus one property record per member: an edit may change the
    # struct's modifier words, its `extends` base (`Super`) and a member's modifiers/category or primitive
    # type; the set and any other type change are refused, and the struct block's text is a span the change
    # loop compiles.
    sbase = ("class Probe extends Actor;\r\n"
             "struct Range2\r\n"
             "{\r\n"
             "\tvar() float Min;\r\n"
             "\tvar config float Max;\r\n"
             "};\r\n"
             "struct native export Range3 extends Range2\r\n"
             "{\r\n"
             "\tvar() name Tag;\r\n"
             "};\r\n")
    why = uncompiled_edit_problem(sbase, sbase.replace("struct Range2\r\n", "struct Range9\r\n", 1))
    if why is not None:
        print("FAIL uscript-package: renaming a struct declaration was refused: %r" % why)
        return 1
    for old_s, new_s, label in (("\tvar config float Max;", "\tvar(Collision) float Max;", "struct member category"),
                                 ("\tvar() float Min;", "\tvar() editconst float Min;", "struct member modifier"),
                                 ("\tvar() float Min;", "\tvar() byte Min;", "struct member primitive type"),
                                 ("\tvar() float Min;", "\tvar() actor Min;", "struct member named type"),
                                 ("\tvar() float Min;", "\tvar() array<int> Min;", "struct member scalar->array"),
                                 ("\tvar() float Min;", "\tvar() float Min;\r\n\tvar() byte Extra;",
                                  "struct member add"),
                                 ("\tvar() float Min;", "\tvar() float Min;\r\n\tvar() enum ENewX { E1 } F;",
                                  "inline-enum struct member add"),
                                 ("\tvar() float Min;", "\tvar() float Min;\r\n\tvar() struct InN { var int N; } G;",
                                  "inline-struct struct member add"),
                                 ("\tvar() float Min;\r\n", "", "struct member remove"),
                                 ("\tvar config float Max;\r\n", "", "struct member remove with category"),
                                 ("struct native export Range3", "struct native Range3", "struct modifier"),
                                 ("struct native export Range3 extends Range2",
                                  "struct native export Range3 extends Range2x", "struct base")):
        why = uncompiled_edit_problem(sbase, sbase.replace(old_s, new_s, 1))
        if why is not None:
            print("FAIL uscript-package: a %s edit was refused: %r" % (label, why))
            return 1
    snew = sbase + "struct ProbeS\r\n{\r\n\tvar() int X;\r\n};\r\n"
    why = uncompiled_edit_problem(sbase, snew)
    if not why or "struct declaration" not in why:
        print("FAIL uscript-package: adding a struct declaration was not refused: %r" % why)
        return 1
    if uncompiled_edit_problem(sbase, snew, allowed=("struct:ProbeS",)) is not None:
        print("FAIL uscript-package: a struct add the run names was refused: %r"
              % uncompiled_edit_problem(sbase, snew, allowed=("struct:ProbeS",)))
        return 1
    if uncompiled_edit_problem(sbase, snew, allowed=("struct:Other",)) is None:
        print("FAIL uscript-package: a struct add the run does not name was allowed")
        return 1
    for old_s, new_s, label in (("\tvar() float Min;", "\tvar() repnotify float Min;",
                                  "unfitted member modifier"),
                                 ("\tvar() float Min;", "\tvar() float Min;\r\n\tvar() repnotify byte Extra;",
                                  "unfitted struct member add modifier"),
                                 ("struct Range2\r\n", "struct abstract Range2\r\n",
                                  "unfitted struct modifier")):
        why = uncompiled_edit_problem(sbase, sbase.replace(old_s, new_s, 1))
        if why is None:
            print("FAIL uscript-package: a %s edit was not refused" % label)
            return 1
    # a declaration that carries modifier words is inside its span now: `_SRC_FUNC` opens on the modifier run,
    # so the old gate skipped every one (3,679 of 12,062 declarations over 502 classes, UNKNOWNS U65) and
    # refused a body edit inside it as text outside any body. Its modifier words are a FunctionFlags edit.
    mbase = ("class Probe extends Actor;\r\n"
             "simulated function Tick(float Delta)\r\n"
             "{\r\n"
             "\tSleep(5);\r\n"
             "}\r\n"
             "final event PreBeginPlay()\r\n"
             "{\r\n"
             "\tSuper.PreBeginPlay();\r\n"
             "}\r\n"
             "function DoIt()\r\n"
             "{\r\n"
             "\tHealth = 1;\r\n"
             "}\r\n")
    why = uncompiled_edit_problem(mbase, mbase.replace("\tSleep(5);", "\tSleep(6);", 1))
    if why is not None:
        print("FAIL uscript-package: a body edit inside a `simulated function` was refused: %r" % why)
        return 1
    why = uncompiled_edit_problem(mbase, mbase.replace("\tSuper.PreBeginPlay();",
                                                       "\tSuper.PreBeginPlay();\r\n\tSleep(1);", 1))
    if why is not None:
        print("FAIL uscript-package: a body edit inside a `final event` was refused: %r" % why)
        return 1
    mspans, mhdrs, _mm, _mc = _decl_info(mbase)
    if len(mspans) != 3 or len(mhdrs) != 3 or mhdrs[0][2] != ("simulated",) or not mhdrs[0][3] \
            or mhdrs[1][0] != "prebeginplay" or mhdrs[1][2] != ("final",) or mhdrs[2][2] != ():
        print("FAIL uscript-package: _decl_info does not read a modifier-led declaration: %r" % (mhdrs,))
        return 1
    for old_m, new_m, label in (("simulated function Tick", "simulated final function Tick", "add a modifier"),
                                ("simulated function Tick", "function Tick", "drop a modifier"),
                                ("final event PreBeginPlay", "event PreBeginPlay", "drop a modifier from an event")):
        why = uncompiled_edit_problem(mbase, mbase.replace(old_m, new_m, 1))
        if why is not None:
            print("FAIL uscript-package: a %s edit was refused: %r" % (label, why))
            return 1
    if not set(_MOD_TOKENS) <= (set(ffr.MOD_BITS) | set(ffr.ACCESS)):
        print("FAIL uscript-package: a modifier word the gate admits has no measured FunctionFlags bit: %s"
              % sorted(set(_MOD_TOKENS) - set(ffr.MOD_BITS) - set(ffr.ACCESS)))
        return 1
    why = uncompiled_edit_problem(mbase, mbase.replace("simulated function Tick", "abstract function Tick", 1))
    if not why or "outside any function/event body" not in why:
        print("FAIL uscript-package: a modifier outside the cutter's list was not refused as outside a body: %r"
              % why)
        return 1
    why = uncompiled_edit_problem(mbase, mbase.replace("function DoIt()", "function DoIt(int N)", 1))
    if why is not None:
        print("FAIL uscript-package: a signature edit of a modifier-carrying class was refused: %r" % why)
        return 1
    why = uncompiled_edit_problem(mbase, mbase.replace("simulated function Tick()",
                                                       "simulated function Tick(int N)", 1))
    if why is not None:
        print("FAIL uscript-package: a signature edit of a modifier-led declaration was refused: %r" % why)
        return 1
    dbase = mbase.replace("class Probe extends Actor;\r\n",
                          "class Probe extends Actor;\r\nvar int Count[4];\r\n", 1)
    why = uncompiled_edit_problem(dbase, dbase.replace("var int Count[4];", "var int Count[8];", 1))
    if why is not None:
        print("FAIL uscript-package: a `var` dimension edit was refused: %r" % why)
        return 1
    why = uncompiled_edit_problem(dbase, dbase.replace("var int Count[4];", "var const int Count[4];", 1))
    if why is not None:
        print("FAIL uscript-package: a `var` dimension+modifier edit was refused: %r" % why)
        return 1
    why = uncompiled_edit_problem(dbase, dbase.replace("var int Count[4];", "var float Count[4];", 1))
    if why is not None:
        print("FAIL uscript-package: a primitive `var` type edit under a dimension was refused: %r" % why)
        return 1
    why = uncompiled_edit_problem(dbase, dbase.replace("var int Count[4];", "var actor Count[4];", 1))
    if why is not None:
        print("FAIL uscript-package: a named `var` type edit under a dimension was refused: %r" % why)
        return 1
    rbase = ("class Probe extends Actor;\r\n"
             "var int Count;\r\n"
             "replication\r\n"
             "{\r\n"
             "\treliable if ( Role < ROLE_Authority )\r\n"
             "\t\tServerFoo, Count;\r\n"
             "}\r\n"
             "persistent\r\n"
             "\tCount;\r\n"
             "function Tick() { }\r\n")
    for old_r, new_r, label in (("\t\tServerFoo, Count;", "\t\tServerFoo, Count, Extra;",
                                  "a replication entry added"),
                                 ("\t\tServerFoo, Count;", "\t\tCount;", "a replication entry removed"),
                                 ("\treliable if ( Role < ROLE_Authority )", "\tunreliable if ( Role < ROLE_Authority )",
                                  "a replication entry made unreliable"),
                                 ("\tCount;\r\nfunction Tick()", "\tCount, Other;\r\nfunction Tick()",
                                  "a persistent name added")):
        why = uncompiled_edit_problem(rbase, rbase.replace(old_r, new_r, 1))
        if why is not None:
            print("FAIL uscript-package: a %s edit was refused: %r" % (label, why))
            return 1
    why = uncompiled_edit_problem(rbase, rbase.replace("Role < ROLE_Authority", "Role != ROLE_Authority", 1))
    if not why or "changes replication condition" not in why:
        print("FAIL uscript-package: a changed replication condition was not refused: %r" % why)
        return 1
    if uncompiled_edit_problem(rbase, rbase.replace("Role < ROLE_Authority", "Role != ROLE_Authority", 1),
                               script_ok=True) is not None:
        print("FAIL uscript-package: a changed replication condition the emitter compiled was refused")
        return 1
    rbase_add = rbase.replace("\treliable if ( Role < ROLE_Authority )",
                              "\treliable if ( bNetOwner )\r\n\t\tExtra;\r\n"
                              "\treliable if ( Role < ROLE_Authority )", 1)
    _rwhy = uncompiled_edit_problem(rbase, rbase_add)
    if not _rwhy or "replication condition" not in _rwhy:
        print("FAIL uscript-package: an added replication condition entry was not refused by name: %r" % _rwhy)
        return 1
    if uncompiled_edit_problem(rbase, rbase_add, script_ok=True) is not None:
        print("FAIL uscript-package: an added replication condition entry the emitter compiled was refused")
        return 1
    # `apply_replication_edits`: the 0x20 condition field is inserted, moved to its entry's compiled start and
    # dropped with its last entry name.
    class _FPkg(object):
        def __init__(self, names, recs):
            self._names = names
            self.exports = recs
            self.path = "Core.u"

        def name(self, i):
            return self._names[i]

    _fp = _FPkg(["Probe", "Count", "Other"],
                [{"index": 0, "outer": 1, "name": 1}, {"index": 1, "outer": 1, "name": 2}])
    _fhit = {"index": 0, "name": 0}
    _fkinds = {1: "IntProperty", 2: "IntProperty"}
    _r_old = ("class P extends Actor;\r\nreplication\r\n{\r\n"
              "\treliable if ( bNetOwner )\r\n\t\tCount;\r\n"
              "\tunreliable if ( bDemo )\r\n\t\tOther;\r\n}\r\n")
    _r_new = _r_old.replace("\treliable if ( bNetOwner )\r\n\t\tCount;\r\n", "")
    _orig_css = class_script_starts
    _saved = dict(_COMPILED_SCRIPTS)
    try:
        globals()["class_script_starts"] = lambda pkg, ce, cls: [0, 10]
        _COMPILED_SCRIPTS.clear()
        _COMPILED_SCRIPTS[("core", "probe")] = (b"", 0, [0])
        _blobs = {0: property_payload(0, 0x20) + struct.pack("<H", 0),
                  1: property_payload(0, 0x20) + struct.pack("<H", 10)}
        _p1 = apply_replication_edits(_fp, _fkinds, _fhit, _r_old, _r_new, _blobs, Stats())
        _b0, _b1 = _blobs[0], _blobs[1]
        if _p1 or (struct.unpack_from("<I", _b0, 7)[0] & 0x20) or len(_b0) != len(property_payload(0, 0)) \
                or struct.unpack_from("<H", _b1, 12)[0] != 0:
            print("FAIL uscript-package: a removed entry did not drop/move the 0x20 fields: %r %r %r"
                  % (_p1, _b0.hex(), _b1.hex()))
            return 1
        _r_new2 = ("class P extends Actor;\r\nreplication\r\n{\r\n"
                   "\treliable if ( bDemo )\r\n\t\tOther;\r\n"
                   "\treliable if ( bNetOwner )\r\n\t\tCount;\r\n}\r\n")
        _COMPILED_SCRIPTS[("core", "probe")] = (b"", 0, [0, 10])
        _blobs2 = {0: property_payload(0, 0x20) + struct.pack("<H", 0),
                   1: property_payload(0, 0)}
        _r_old2 = ("class P extends Actor;\r\nreplication\r\n{\r\n"
                   "\treliable if ( bNetOwner )\r\n\t\tCount;\r\n}\r\n")
        _p2 = apply_replication_edits(_fp, _fkinds, _fhit, _r_old2, _r_new2, _blobs2, Stats())
        _c0, _c1 = _blobs2[0], _blobs2[1]
        if _p2 or not (struct.unpack_from("<I", _c1, 7)[0] & 0x20) \
                or struct.unpack_from("<H", _c1, 12)[0] != 0 \
                or struct.unpack_from("<H", _c0, 12)[0] != 10:
            print("FAIL uscript-package: an added entry did not insert/move the 0x20 fields: %r %r %r"
                  % (_p2, _c0.hex(), _c1.hex()))
            return 1
    finally:
        globals()["class_script_starts"] = _orig_css
        _COMPILED_SCRIPTS.clear()
        _COMPILED_SCRIPTS.update(_saved)
    import tempfile as _tf
    with _tf.TemporaryDirectory() as _td:
        with open(os.path.join(_td, "class_script_emit.csv"), "w", newline="", encoding="utf-8") as _fh:
            _fh.write("package,class,conditions,starts,ours,theirs,size_ours,size_theirs,verdict,reason\n")
            _fh.write('(census),,1,,,,"1","1",modelled/identical,"identical 1"\n')
            _fh.write("Engine.u,Actor,2,0+12,9a4700,9a4700,3,3,identical,\n")
            _fh.write("Engine.u,Camera,1,,,,,,unlocated,no row\n")
        _got = emit_class_scripts(_td)
    if _got != {("engine", "actor"): (bytes.fromhex("9a4700"), 3, [0, 12])}:
        print("FAIL uscript-package: emit_class_scripts reads %r" % (_got,))
        return 1
    if _replication_regions(rbase) != [(rbase.index("replication"), rbase.index("}\r\n") + 1),
                                       (rbase.index("persistent"), rbase.index("Count;\r\nfunction") + 6)]:
        print("FAIL uscript-package: _replication_regions does not span the block and the persistent list")
        return 1
    del rbase
    print("ok   uscript-package: an edit may move a function body (a modifier-carrying declaration included), "
          "a declaration's modifier words or enum's members/name, a var's modifiers/category/dimension/primitive "
          "type or a struct's members/modifiers/dimension/base/primitive type or name, a multi-name var "
          "statement drop, a replication block or a persistent list, a "
          "declaration's signature (type, modifier, dimension, name, added, cut, array element or array<->scalar), "
          "refuses a state code block, an enum add, a declaration add/remove, a modifier outside the cutter's "
          "list, a delegate-type change into its delegate Function reference, admits every scalar type "
          "change (primitive/named/pointer), a struct "
          "member added or removed, an `array<>` element change and a scalar <-> `array<>` change on a class "
          "`var` or struct member, admits the declaration --drop/--add names, a replication entry added or "
          "removed once the emitter compiled the class Script, writes its 0x20 condition fields, and reads a "
          "capital-`Var` declaration")
    # A class whose base changes to one that leaves an ancestor behind loses that ancestor's members for
    # itself and its descendants; a name the new chain still declares is not a drop.
    _bd_sup = {("core", "object"): ("", ""), ("ipdrv", "internetlink"): ("core", "object"),
               ("ipdrv", "udplink"): ("ipdrv", "internetlink"),
               ("ipdrv", "udpgamespy"): ("ipdrv", "udplink"),
               ("core", "actor"): ("", "")}
    _bd_members = {("ipdrv", "internetlink"): frozenset({"parsenextquery", "getipaddr"}),
                   ("ipdrv", "udplink"): frozenset({"bindport"}),
                   ("core", "object"): frozenset({"tag"})}
    _bd_texts = {("ipdrv", "udpgamespy"): "class UdpGamespy extends UdpLink;\r\n"
                                           "function X() { ParseNextQuery(TheText); }\r\n",
                 ("ipdrv", "udplink"): "class UdpLink extends InternetLink;\r\n"
                                       "function Y() { BindPort(); }\r\n"}
    _bd_over = {("ipdrv", "udplink"): ("core", "actor")}
    _bd_rows = base_drop_dependents(_bd_over, _bd_sup, _bd_members, _bd_texts, [("ipdrv", "udplink")])
    if _bd_rows != [("ipdrv", "udpgamespy", "parsenextquery", "ipdrv", "internetlink")]:
        print("FAIL uscript-package: the base-drop check reads %r" % (_bd_rows,))
        return 1
    _bd_keep = {("ipdrv", "udplink"): ("ipdrv", "internetlink")}
    if base_drop_dependents(_bd_keep, _bd_sup, _bd_members, _bd_texts, [("ipdrv", "udplink")]):
        print("FAIL uscript-package: a chain-preserving base change refused a dependent")
        return 1
    import tempfile as _tf
    with _tf.TemporaryDirectory() as _td2:
        os.makedirs(os.path.join(_td2, "res"))
        with open(os.path.join(_td2, "res", "residue.csv"), "w", newline="", encoding="utf-8") as _fh2:
            _w2 = csv.writer(_fh2, lineterminator="\n")
            _w2.writerow(["package", "class", "state", "function", "rettype", "reason", "source", "theirs",
                          "ours", "family", "expr", "member", "receiver", "why"])
            _w2.writerow(["IpDrv.u", "UdpGamespyUplink", "", "ParseQuery", "string",
                          "an operator the image does not install (string $ an unknown type)", "src", "", "",
                          "", "", "", "", ""])
            _w2.writerow(["IpDrv.u", "UdpLink", "", "BindPort", "int", "", "", "", "0a0b", "", "", "", "",
                          ""])
        _why = emit_residue_reasons(_td2)
    if _why != {("ipdrv.u", "udpgamespyuplink", "", "parsequery"):
                "an operator the image does not install (string $ an unknown type)"}:
        print("FAIL uscript-package: emit_residue_reasons reads %r" % (_why,))
        return 1
    print("ok   uscript-package: a base change that drops an ancestor names the declarations its descendants "
          "spell, and the no-emitted-body refusal carries the emitter's own reason")
    return 0


def _tree_file(tree, pkgname, cls):
    """The tree's `<Package>/<Class>.uc`, matched case-insensitively (a package filename may differ in case)."""
    for d in sorted(os.listdir(tree)):
        if d.lower() == pkgname.lower() and os.path.isdir(os.path.join(tree, d)):
            for fn in sorted(os.listdir(os.path.join(tree, d))):
                if fn.lower() == (cls + ".uc").lower():
                    return os.path.join(tree, d, fn)
            raise ValueError("the tree has no %s.uc under %s" % (cls, pkgname))
    raise ValueError("the tree has no %s directory" % pkgname)


def run_tree_edits(args):
    """Apply a declaration edit to the extracted tree with the writer's own cut/insert rule.

    `tools/build.sh`'s change loop hands `--drop`/`--add` the same text edit the writer derives, so a declaration
    edit is one flag on the command line: `--tree-drop PACKAGE/CLASS[.STATE].FUNCTION` cuts the declaration with
    `drop_declaration` and `--tree-add PACKAGE/CLASS[.STATE].FUNCTION=DECLFILE` inserts the declaration file's text
    at the end of the class body (or at the end of the named state's body). The file is read and written as UTF-8
    of every byte -- the convention `tree_texts` reads -- with newlines preserved, so the insert is the exact
    inverse the round trip measures and the writer's tree/derived comparison still agrees.
    """
    bad = 0
    for spec in args.tree_drop or []:
        try:
            pkg, cls, state, fname = split_decl_spec(spec)
            path = _tree_file(args.tree, pkg, cls)
            with open(path, encoding="utf-8", newline="") as fh:
                text = fh.read()
            new, cut = (drop_var_declaration(text, var_spec(fname)) if var_spec(fname) is not None
                        else (drop_delegate_declaration(text, delegate_spec(fname))
                              if delegate_spec(fname) is not None
                              else (drop_enum_declaration(text, enum_spec(fname))
                                    if enum_spec(fname) is not None
                                    else (drop_struct_declaration(text, struct_spec(fname))
                                          if struct_spec(fname) is not None
                                          else (drop_const_declaration(text, const_spec(fname))
                                                if const_spec(fname) is not None
                                                else drop_declaration(text, fname, state=state))))))
        except (ValueError, OSError) as exc:
            print("FAIL uscript-package: --tree-drop %s: %s" % (spec, exc))
            bad += 1
            continue
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(new)
        print("TREE-DROP %s/%s.%s: -%d characters, -%d line(s)" % (pkg, cls, fname, cut[0], cut[1]))
    for spec in args.tree_add or []:
        if "=" not in spec:
            print("FAIL uscript-package: --tree-add takes PACKAGE/CLASS[.STATE].FUNCTION=DECLFILE")
            bad += 1
            continue
        where, declfile = spec.split("=", 1)
        try:
            pkg, cls, state, fname = split_decl_spec(where)
            path = _tree_file(args.tree, pkg, cls)
            with open(path, encoding="utf-8", newline="") as fh:
                text = fh.read()
            with open(declfile, encoding="utf-8", newline="") as fh:
                decl = fh.read()
            if (var_spec(fname) is not None or enum_spec(fname) is not None
                    or delegate_spec(fname) is not None or struct_spec(fname) is not None
                    or const_spec(fname) is not None):
                anchor = class_body_anchor(text)
            else:
                anchor = state_anchor(text, state) if state else None
            new, at = insert_declaration(text, decl, anchor)
        except (ValueError, OSError) as exc:
            print("FAIL uscript-package: --tree-add %s: %s" % (spec, exc))
            bad += 1
            continue
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(new)
        print("TREE-ADD  %s/%s.%s: +%d characters at %d" % (pkg, cls, fname, len(decl), at))
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--package")
    ap.add_argument("--dump", help="a System directory: every .u in it")
    ap.add_argument("--only", metavar="PKG", help="write only these packages (comma separated, with or without "
                                                  ".u): the change loop's half of a `--dump` walk, where the "
                                                  "emitter ran with `--only` over the same packages. The others "
                                                  "are placed from the shipped payloads by `tools/build.sh`")
    ap.add_argument("--emit-dir", help="an `uscript-emit.py -o` directory (reads uscript_emit.csv and res/residue.csv)")
    ap.add_argument("--write", help="directory to write the rebuilt packages into")
    ap.add_argument("-o", "--out")
    ap.add_argument("--csv", help="write the per-package artifact here")
    ap.add_argument("--refresh-pairs", action="store_true",
                    help="re-derive each Function's (line, character) pair from its class text")
    ap.add_argument("--text-dir", metavar="TREE",
                    help="also write each class's ScriptText payload from this extracted tree "
                         "(`pkg-script-text.py --tree` layout: <Package>/<Class>.uc)")
    ap.add_argument("--shift", action="append", metavar="CLASS=TEXT",
                    help="prepend TEXT to CLASS's ScriptText and move its functions' pairs with it")
    ap.add_argument("--write-doc", metavar="PATH")
    ap.add_argument("--check-doc", metavar="PATH")
    ap.add_argument("--defaults-dir", metavar="DIR",
                    help="`uscript-defaults.py --write-dir`: per-class defaults streams + manifest.csv")
    ap.add_argument("--drop", action="append", metavar="PACKAGE/CLASS.FUNCTION",
                    help="remove one Function declaration's export and payload, with every record whose outer "
                         "chain reaches it (its parameters and return value); the class text loses the "
                         "declaration, derived from the shipped text")
    ap.add_argument("--add", action="append", metavar="PACKAGE/CLASS.FUNCTION[=DECL]",
                    help="write one *new* declaration: the class text gains it, its export and payload are "
                         "added at the table's end, and the member chain links it by text position")
    ap.add_argument("--flags", metavar="WORD",
                    help="the FunctionFlags word --add writes, when the measured rule is not the right answer")
    ap.add_argument("--body", metavar="HEX",
                    help="the script --add writes for a declaration the corpus does not carry (the emitter's unit, "
                         "trailer included); without it --compile-tree has the emitter compile the body")
    ap.add_argument("--compile-tree", metavar="TREE",
                    help="the extracted source tree the emitter reads, for a declaration --add creates whose record "
                         "the emitter's own run could not walk: the record is written with a placeholder body, "
                         "the emitter compiles that one package against this tree, and the real pass writes its "
                         "bytes (default: --text-dir)")
    ap.add_argument("--link", metavar="CLASS.FUNCTION",
                    help="the member that linked to the added declaration before a drop: its `Next` is put back")
    ap.add_argument("--repare", metavar="CLASS.FUNCTION[,CLASS.FUNCTION]",
                    help="records that overrode the added declaration before a drop: their `Super` is put back")
    ap.add_argument("--at", metavar="POS[,POS]",
                    help="where the added records sit in the table: the shipped positions, in append order")
    ap.add_argument("--type-words", metavar="CSV",
                    help="the (kind, type) flag census the writer reads its property words from")
    ap.add_argument("--name-flags", metavar="WORD",
                    help="the flags word a name entry appended for a new declaration carries (default 0x70010, the "
                         "packages' modal word)")
    ap.add_argument("--tree-drop", action="append", metavar="PACKAGE/CLASS[.STATE].FUNCTION",
                    help="cut that declaration out of the extracted source tree (`--tree TREE`) with the writer's "
                         "own rule: the change loop's text half when no `--edit` names the class")
    ap.add_argument("--tree-add", action="append", metavar="PACKAGE/CLASS[.STATE].FUNCTION=DECLFILE",
                    help="insert that declaration file into the extracted tree (`--tree TREE`), at the end of the "
                         "class body or the named state's body")
    ap.add_argument("--tree", metavar="TREE", help="the extracted source tree the --tree-drop/--tree-add modes edit")
    ap.add_argument("--roundtrip-new", action="append", metavar="PACKAGE/CLASS.FUNCTION=DECL",
                    help="add a declaration the corpus does not carry (with --body) and drop it again: the shipped "
                         "file must come back byte for byte")
    ap.add_argument("--before", metavar="DECL|@OFFSET",
                    help="where --add inserts: a declaration name, or @N for the character offset a drop cut from "
                         "(what --roundtrip passes); default: the end of the class text")
    ap.add_argument("--roundtrip", action="append", metavar="PACKAGE/CLASS[.STATE].FUNCTION",
                    help="drop that declaration, add it back, and report whether the file returns: "
                         "drop->add == shipped and add->drop == dropped; `.STATE.` names a declaration nested in a "
                         "state body")
    ap.add_argument("--roundtrip-state", action="store_true",
                    help="write the round-trip CSV with its `state` column (inventory/package_statedecl.csv)")
    ap.add_argument("--keep-payload-sizes", action="store_true",
                    help="pad every changed body/text back to its shipped length and refuse any payload whose size "
                         "would change (docs/L1_READINESS.md)")
    ap.add_argument("--flag-cascade-plan", action="append", metavar="PACKAGE/CLASS=FILE",
                    help="with --flag-cascade-out: print the packages whose ClassFlags an inherited class-modifier "
                         "word change moves across the class chain and write the cascade rows for --flag-cascade")
    ap.add_argument("--flag-cascade-out", metavar="FILE",
                    help="the CSV --flag-cascade-plan writes (package,class,old_bits,new_bits)")
    ap.add_argument("--group-cascade-out", metavar="FILE",
                    help="the CSV --flag-cascade-plan writes for the closing-group cascade "
                         "(package,class,field,value)")
    ap.add_argument("--super-edits-out", metavar="FILE",
                    help="the CSV --flag-cascade-plan writes of edited class bases for the emitter "
                         "(package,class,base_package,base_class)")
    ap.add_argument("--group-cascade", metavar="FILE",
                    help="apply a --group-cascade-out CSV: rewrite the closing group of every descendant "
                         "whose inherited ConfigName/categories/Within/dependencies moved")
    ap.add_argument("--flag-cascade", metavar="FILE",
                    help="apply a --flag-cascade-plan CSV when writing the named packages: rewrite each descendant's "
                         "ClassFlags from its old expectation to the new one (docs/COMPILE.md)")
    ap.add_argument("--decl-edits-out", metavar="FILE",
                    help="the CSV --flag-cascade-plan writes of every edited class's new declaration fields "
                         "(package,class,words,within,base_package,base_class,own_path)")
    ap.add_argument("--decl-edits", metavar="FILE",
                    help="apply a --decl-edits-out CSV so an edited class's own declaration writer computes "
                         "its new ClassFlags and closing group against the run's edited ancestors")
    ap.add_argument("--const-cascade-plan", action="append", metavar="PACKAGE/CLASS=FILE",
                    help="with --const-cascade-out: name the packages whose classes spell a const a --edit "
                         "changes the value of and whose chain resolves it to the edited class")
    ap.add_argument("--const-cascade-out", metavar="FILE",
                    help="the CSV --const-cascade-plan writes (package,class,const,kind,old_value,new_value)")
    ap.add_argument("--const-cascade", metavar="FILE",
                    help="apply a --const-cascade-out CSV: admit each descendant mention of a changed const "
                         "and rewrite a class-level var's [CONST] ArrayDim to its new resolution")
    ap.add_argument("--rename-cascade-plan", action="append", metavar="PACKAGE/CLASS=FILE",
                    help="with --rename-cascade-out: name the packages that import a class a --edit "
                         "renames (and pass --dump), for a cascade written in place")
    ap.add_argument("--rename-cascade-out", metavar="FILE",
                    help="the CSV --rename-cascade-plan writes (package,owner,old,new,texts,mode)")
    ap.add_argument("--rename-cascade", metavar="FILE",
                    help="apply a --rename-cascade-out CSV: rename the imported class's name entry in "
                         "place in the named importer packages")
    ap.add_argument("--base-state", metavar="SYSTEM",
                    help="compare the base System's own class texts with the shipped census tables "
                         "(words, within, super); needs the dump, not part of --check")
    ap.add_argument("--base-groups", metavar="SYSTEM",
                    help="locate every Class export's closing group on a System by the declaration rule "
                         "and report census agreement; needs the dump, not part of --check")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if not args.compile_tree and args.text_dir:
        args.compile_tree = args.text_dir
    if args.base_state:
        return base_state_report(args.base_state)
    if args.base_groups:
        return base_groups_report(args.base_groups)
    if args.flag_cascade_plan or args.rename_cascade_plan or args.const_cascade_plan:
        return run_flag_cascade_plan(args.flag_cascade_plan or args.rename_cascade_plan
                                     or args.const_cascade_plan,
                                     args.flag_cascade_out,
                                     getattr(args, "group_cascade_out", None),
                                     getattr(args, "super_edits_out", None),
                                     getattr(args, "rename_cascade_out", None),
                                     args.dump,
                                     getattr(args, "const_cascade_out", None),
                                     getattr(args, "decl_edits_out", None))
    if args.check:
        return check(args)
    if args.tree_drop or args.tree_add:
        if not args.tree:
            print("FAIL uscript-package: --tree-drop/--tree-add need --tree TREE")
            return 2
        return run_tree_edits(args)
    if args.write_doc or args.check_doc:
        path = args.write_doc or args.check_doc
        inv = args.csv or os.path.join(ROOT, "inventory", "package_emit.csv")
        if not os.path.exists(inv):
            print("FAIL uscript-package: %s is missing" % inv)
            return 1
        rows = read_csv(inv)
        return write_doc(path, rows) if args.write_doc else check_doc(path, rows)
    if not args.emit_dir:
        print("FAIL uscript-package: --emit-dir is required (the emitter's own output is the input)")
        return 2
    # The class chain reads ancestor packages from the **dump**, not from the directory of the file being
    # written: a round trip's add runs on a temporary copy, whose own directory holds no other package, so a
    # system dir derived per call would find no ancestor and refuse a base that lives one level up (`ChangeHint`).
    global CHAIN
    CHAIN = chain_for(args.dump or (os.path.dirname(args.package) if args.package else None))
    if args.roundtrip:
        bodies, conflicts, counts = emit_bodies(args.emit_dir)
        if counts.get("bad-hex"):
            print("FAIL uscript-package: %d row(s) in the emitter's output are not hex" % counts["bad-hex"])
            return 1
        return run_roundtrip(args, bodies, conflicts)
    if args.roundtrip_new:
        bodies, conflicts, counts = emit_bodies(args.emit_dir)
        if counts.get("bad-hex"):
            print("FAIL uscript-package: %d row(s) in the emitter's output are not hex" % counts["bad-hex"])
            return 1
        return run_roundtrip_new(args, bodies, conflicts)
    if args.package and not args.out and not args.write:
        print("FAIL uscript-package: --package needs -o (or --write)")
        return 2
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
