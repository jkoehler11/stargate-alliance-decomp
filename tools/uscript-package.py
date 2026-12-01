#!/usr/bin/env python3
"""Regenerate a whole package from the emitter's bodies: PLAN 6.1's compile stage, joined to the writer.

`tools/uscript-emit.py` compiles every body it walks and proves the bytes equal the shipped ones;
`tools/pkg-write.py` re-lays a container; `tools/l1-change.py` splices **one** body. The join that was missing is
in this file: every `Function` payload in a package is written from the emitter's own output, the header dword at
`name_end + 12` (the script's in-memory size, `docs/L1_READINESS.md`) is recomputed from the new body, and the file
is laid out again with every payload's new length -- the three tables move, the size words move, and the only
payloads carried unchanged are the `Function`s the emitter does not model (scriptless, operator, native stubs).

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
descending text position), its `Children` zero, the name index the table carries (or one **appended** to it when
the table does not carry the name: a name entry is a position like every other index, so the last one is free),
the `FunctionFlags` word from the declaration's modifiers, and the class's `Children` head moved only when the new
declaration is the highest in the text. The body is the emitter's; a declaration the corpus does not carry has none
unless `--body` supplies one, and that is an input rather than a guess.

`--roundtrip-new PACKAGE/CLASS.FUNCTION=DECL` is the round trip for a declaration the corpus does not carry: add it
(with `--body`, and with a name the table gains), drop it again, and the file must come back byte for byte -- which
is only true if the drop takes the name entry back too.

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
import sys
import tempfile

ROOT = os.environ.get("SG1_ROOT") or (os.getcwd() if os.path.exists(os.path.join(os.getcwd(), "tools", "ue2pkg.py"))
                                      else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from ue2pkg import Package                                        # noqa: E402
import ue2pkg                                                     # noqa: E402

MARKERS = ("<!-- generated:package-emit -->", "<!-- /generated -->")
COLUMNS = ["package", "functions", "emitted", "carried", "missing", "pairs_exact", "pairs_differ", "pairs_absent",
           "resized", "texts", "texts_changed", "texts_resized", "bytes_shipped", "bytes_rebuilt", "identical",
           "sha256", "note", "dropped"]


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


def front_at(payload, name_index, limit=8):
    """`(values, end)`: the compact values through the export's own name, and where they stop.

    A `Function` front is six values and a `Class` front five -- `[Super][0][ScriptText][Children][Name]` -- and
    the first value equal to the export's own name index ends it, which is the rule `sd.locate` pins
    (`inventory/export_front.csv`, `tools/uscript-front.py`).
    """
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


def set_front(payload, name_index, changes):
    """The payload with front values replaced: the values before the name are re-encoded, the rest is carried.

    A compact value's width is not fixed, so replacing one re-encodes every value in front of the name; the run,
    the script and the trailer follow the name and are untouched, which is what keeps this a front edit rather
    than a payload rewrite.
    """
    vals, end = front_at(payload, name_index)
    for i, v in changes.items():
        vals[i] = v
    return b"".join(pw.write_index(v) for v in vals) + payload[end:]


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
        try:
            vals, _end = front_at(pay, e["name"])
        except ValueError:
            # A `TextBuffer` front is nine zero bytes and no name at all: nothing in it names an export.
            st["fronts_unread"] += 1
            continue
        changes = {}
        for i, v in enumerate(vals[:-1]):
            if i > 3:
                break
            if i == 1 and old_of.get(e["index"]) in remap_fronts:
                changes[i] = remap_fronts[old_of[e["index"]]]
            elif v in gones:
                problems.append("%s: export %d's front still names the removed record (slot %d)"
                                % (os.path.basename(pkg.path), e["index"] + 1, i))
            elif v > 0 and shift(v) != v:
                changes[i] = shift(v)
        if changes:
            rekeyed[e["index"]] = set_front(pay, e["name"], changes)
            st["fronts_moved"] += 1
            st.setdefault("fronts_touched", set()).add(e["index"])
            moved += len(changes)
    st["renumbered"] = moved
    return rekeyed, problems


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

    The anchor is a *declaration*, not a character offset, because the pair a `Function` carries is a position in
    this text: inserting in front of a known declaration is what a compiler sees when a source file gains a
    function, and it is the inverse of `drop_declaration`'s cut when `decl` is the text that was cut.
    """
    if before is None:
        return text + decl, len(text)
    hits = [m for m in sd._SRC_FUNC.finditer(text) if m.group(2).lower() == before.lower()]
    if not hits:
        raise ValueError("the text declares no %r to insert before" % before)
    if len(hits) > 1:
        raise ValueError("the text declares %r %d times; the anchor is ambiguous" % (before, len(hits)))
    pos = hits[0].start()
    return text[:pos] + decl + text[pos:], pos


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


def function_chain(pkg, kinds, names, class_export):
    """`{export index: (next value, textpos)}` for the class's own functions, and the class's head value.

    `textpos` is the run's third word -- the declaration's character position in the class text -- and `next` is
    the front's `[0][Super][Next][0][Children]` third value. The chain visits a class's members in **descending**
    text position (measured: 10,512 links to another function, none to a higher position), so a declaration
    inserted before an anchor sits between the functions whose positions bracket it.
    """
    out, head = {}, 0
    idx = class_export["index"] + 1
    pay = pkg.data[class_export["offset"]:class_export["offset"] + class_export["size"]]
    try:
        vals, _end = front_at(pay, class_export["name"])
        head = vals[3] if len(vals) >= 4 else 0
    except ValueError:
        head = 0
    for e in pkg.exports:
        if kinds.get(e["index"] + 1) != "Function" or e["outer"] != idx:
            continue
        pay = pkg.data[e["offset"]:e["offset"] + e["size"]]
        try:
            vals, end = front_at(pay, e["name"])
        except ValueError:
            continue
        run = struct.unpack_from("<4I", pay, end) if len(pay) >= end + 16 else (0, 0, 0, 0)
        out[e["index"] + 1] = (vals[2] if len(vals) > 2 else 0, run[2])
    return out, head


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


def drop_declaration(text, fname):
    """The class text with `fname`'s declaration cut out, and how much was cut: `(new_text, (chars, lines))`.

    A dropped declaration is a *text* edit as well as a table one -- the compiler's buffer no longer names the
    function -- so this cuts from the `function`/`event` keyword through the body's closing brace and the blank
    line that separated the declaration from the next. Braces inside a string literal or a `//` comment do not
    count, which is the only parsing a cut needs. A name with no declaration, or with two, is refused rather than
    guessed: cutting the wrong one of two states' bodies would write a package no compiler would produce.
    """
    hits = [m for m in sd._SRC_FUNC.finditer(text) if m.group(2).lower() == fname.lower()]
    if not hits:
        raise ValueError("the text declares no %r" % fname)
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


def declaration_text(text, fname):
    """The text `drop_declaration` cuts for `fname`, and the declaration that follows it: `(decl, next_name)`.

    The cut is from the keyword through the closing brace and the blank line that separated it from the next
    declaration, so its own bytes are the inverse of the same function: inserting them back in front of the
    declaration that followed restores the text character for character. That is what makes "a drop and an add are
    inverses" a test rather than a claim.
    """
    hits = [m for m in sd._SRC_FUNC.finditer(text) if m.group(2).lower() == fname.lower()]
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
    return text[m.start():cut], (after.group(2) if after else None)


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
        with open(os.path.join(d, f), "r", encoding="utf-8", newline="") as fh:
            out[os.path.splitext(f)[0].lower()] = fh.read()
    return out


def defaults_streams(dirpath, pname):
    """{class (lower): (start, shipped length, stream)} from the writer's own manifest, for one package."""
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
    return out


class Stats(collections.Counter):
    """The per-package tallies, plus the drop's records -- which are data, not a count, so they are an attribute."""

    dropped_records = {}


def rebuild_package(path, bodies, conflicts, shifts=None, refresh_pairs=False, text_dir=None, defaults=None,
                    drops=None, adds=None, flags_given=None, body_given=None, name_flags=None):
    """Write every modelled `Function` payload from `bodies` and re-lay the file.

    Returns `(bytes or None, stats)`. A walked body that is missing from the emitter's output, a key with two
    bodies, or a shipped size dword that does not follow the widening rule makes the package **refusable** -- a
    partial package is a package that would read back with one class's payload describing another's body.
    """
    pkg = Package(path)
    pkg.read_names()
    pkg.read_imports()
    pkg.read_exports()
    pname = os.path.basename(path)
    st = Stats()
    st["package"] = pname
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
    drops = drops or []
    if shifts or refresh_pairs or text_dir or drops or adds:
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
                try:
                    blobs[kid["index"]] = text_payload(raw, new)
                except (ValueError, UnicodeEncodeError) as exc:
                    problems.append("%s.%s: %s" % (pname, cls_name, exc))
                    continue
                if new != old:
                    st["texts_changed"] += 1
                if len(blobs[kid["index"]]) != len(raw):
                    st["texts_resized"] += 1
                text_written[kid["index"]] = new
                st["texts"] += 1
                if cls_name in {k.lower() for k in shifted}:
                    problems.append("%s: %s is both shifted and written from the tree" % (pname, cls_name))

    # A text edit that adds or removes a *declaration* changes the export table, not only a payload. The drop is
    # the removal half: the class's text loses the declaration (derived here, or taken from the tree when one is
    # given), the class's text payload is written from it, and the `Function` export and payload go away. A record
    # that is not the table's **last** renumbers the records after it -- every index is a position -- which is
    # `renumber_after_removal`'s job.
    dropped = {}
    if drops and texts is None:
        texts = {}
    for spec in drops:
        cls_name, fname = spec
        hit = next((e for e in pkg.exports if kinds.get(e["index"] + 1) == "Class"
                    and pkg.name(e["name"]).lower() == cls_name.lower()), None)
        if hit is None:
            problems.append("no class named %r to drop from" % cls_name)
            continue
        exp = next((e for e in pkg.exports if kinds.get(e["index"] + 1) == "Function"
                    and e["outer"] == hit["index"] + 1
                    and pkg.name(e["name"]).lower() == fname.lower()), None)
        if exp is None:
            problems.append("%s declares no Function %r" % (cls_name, fname))
            continue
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
        try:
            edited, cut = drop_declaration(old_text, fname)
        except ValueError as exc:
            problems.append("%s.%s: %s" % (pname, cls_name, exc))
            continue
        if new_texts is not None and cls_name.lower() in new_texts and new_texts[cls_name.lower()] != edited:
            problems.append("%s: the tree's text and the derived text differ; a drop cuts exactly one declaration"
                            % cls_name)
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
            dvals, _dend = front_at(blobs[exp["index"]], exp["name"])
            dropped_next = dvals[2] if len(dvals) > 2 else 0
        except ValueError:
            dropped_next = 0
        gone = exp["index"] + 1
        st["dropped_at"] = gone
        st["dropped_set"] = sorted(cascade)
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
        for x in overrides:
            st["super_remaps"][x["index"] + 1] = _resolve_ref(pkg, parent_super)
            x["super"] = parent_super
            # `renumber_after_removal` keys both maps by the export's own 0-based `index`, so the front map is
            # 0-based while the read-back's record map is a 1-based export number.
            remap_fronts[x["index"]] = new_parent
        st["super_remapped"] = len(overrides)
        pkg.exports = [e for e in pkg.exports if e["index"] + 1 not in cascade]
        for g in cascade:
            blobs.pop(g - 1, None)
        # The front is a *payload*, so the member chain that named the removed record has to name its successor
        # instead: otherwise the class carries a link to an export that no longer exists, which is a package the
        # loader would follow into the wrong record or off the table. The class's own `Children` head and any
        # function whose `Next` is the dropped index are the two places the link can be.
        targets = [(hit, 3)] + [(x, 2) for x in pkg.exports if kinds.get(x["index"] + 1) == "Function"
                                and x["outer"] == hit["index"] + 1]
        for target, slot in targets:
            pay = blobs.get(target["index"])
            if not pay:
                continue
            try:
                tvals, _tend = front_at(pay, target["name"])
            except ValueError:
                continue
            if len(tvals) > slot and tvals[slot] == gone:
                blobs[target["index"]] = set_front(pay, target["name"], {slot: dropped_next})
                st.setdefault("fronts_touched", set()).add(target["index"])
                st["relinked"] += 1
        if middle:
            blobs, ren_problems = renumber_after_removal(pkg, blobs, cascade, st, remap_fronts)
            # The payload maps are keyed by export index, so they move with the records -- a text the drop wrote
            # for a class whose record is after the cut would otherwise be looked up at its old number.
            text_written = {(k - sum(1 for g in cascade if g <= k + 1)): v for k, v in text_written.items()}
            if ren_problems:
                problems.extend(ren_problems)
                continue
        dropped[exp["index"]] = (pkg.name(hit["name"]), fname, cut, len(old_text), len(edited))
        st["dropped"] += 1
        # The name table is a position table too, so the drop can take its **last** entry back -- the name the cutter
        # just removed from the text -- when nothing else in the package still names it. That is the other half of an
        # added declaration's round trip: the name was appended at the end, so removing it moves nothing.
        gone_name = exp["name"]
        if gone_name == len(pkg.names) - 1:
            after = {}
            for k, v in (texts or {}).items():
                after[k.lower()] = v[0] if isinstance(v, tuple) else v
            if new_texts:
                after.update({k.lower(): v for k, v in new_texts.items()})
            if name_unreferenced(pkg, gone_name, after):
                pkg.names.pop()
                st["names_removed"] += 1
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
        cls_name, fname, decl, before = spec
        hit = next((e for e in pkg.exports if kinds.get(e["index"] + 1) == "Class"
                    and pkg.name(e["name"]).lower() == cls_name.lower()), None)
        if hit is None:
            problems.append("no class named %r to add to" % cls_name)
            continue
        if any(kinds.get(e["index"] + 1) == "Function" and e["outer"] == hit["index"] + 1
               and pkg.name(e["name"]).lower() == fname.lower() for e in pkg.exports):
            problems.append("%s already exports a Function %r" % (cls_name, fname))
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
                decl, _before = declaration_text(src, fname)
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
        cands = hr.candidates(new_text, fname)
        spots = sorted({pos for _kind, pos in cands})
        if len(spots) != 1:
            problems.append("%s.%s: the text names %d positions for the new declaration" % (pname, cls_name,
                                                                                           len(spots)))
            continue
        textpos = spots[0]
        line = hr.line_of(new_text, textpos)
        body = bodies.get((pname.lower(), cls_name.lower(), "", fname.lower()))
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
        sup = super_function(pkg, kinds, names, hit, fname)
        base = pkg.exports[sup - 1] if 0 < sup <= len(pkg.exports) else None
        try:
            flags, flags_how = declaration_flags(pkg, kinds, decl, base, flags_given, hit, fname,
                                                 os.path.dirname(path))
            rec_flags = export_flags(pkg, kinds)
            check_payload_shape(pkg, kinds, names, table)
            wide = wide_size(body, table)
        except (ValueError, sd.Refused, IndexError) as exc:
            problems.append("%s.%s: %s" % (cls_name, fname, exc))
            continue
        chain, head = function_chain(pkg, kinds, names, hit)
        above = [i for i, (_n, tp) in chain.items() if tp > textpos]
        below = [i for i, (_n, tp) in chain.items() if tp < textpos]
        m = min(above, key=lambda i: chain[i][1]) if above else 0
        s_ = max(below, key=lambda i: chain[i][1]) if below else 0
        want_next = s_
        if m:
            if chain[m][0] != want_next:
                problems.append("%s.%s: the member before it links to %r, not to %r -- a member between them "
                                "is not a function" % (cls_name, fname, chain[m][0], want_next))
                continue
        elif head != want_next:
            problems.append("%s.%s: it would be the class's head, whose link is %r, not %r"
                            % (cls_name, fname, head, want_next))
            continue
        new_index = len(pkg.exports)
        payload = function_payload([0, sup, want_next, 0, 0, name_index], line, textpos, wide, body, flags)
        func_class = next((-(i + 1) for i, imp in enumerate(pkg.imports)
                           if pkg.name(imp["name"]) == "Function"), None)
        if func_class is None:
            problems.append("%s: the imports name no Function class" % pname)
            continue
        by_index = {e["index"]: e for e in pkg.exports}
        if m:
            blobs[m - 1] = set_front(blobs[m - 1], by_index[m - 1]["name"], {2: new_index + 1})
        else:
            blobs[hit["index"]] = set_front(blobs[hit["index"]], hit["name"], {3: new_index + 1})
        pkg.exports.append({"index": new_index, "class": func_class, "super": sup,
                            "outer": hit["index"] + 1, "name": name_index, "flags": rec_flags,
                            "size": len(payload), "offset": max(e["offset"] + e["size"] for e in pkg.exports)})
        blobs[new_index] = payload
        written[new_index] = body
        if new_texts is None:
            new_texts = {}
        new_texts[cls_name.lower()] = new_text
        if kid["index"] not in text_written:
            st["texts"] += 1
        st["texts_changed"] += 1
        blobs[kid["index"]] = text_payload(raw, new_text)
        text_written[kid["index"]] = new_text
        added[new_index] = (cls_name, fname, len(old), len(new_text), line, textpos, sup, want_next, flags,
                            flags_how, name_index, name_added)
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
        if status != "ok" or old_body is None or name_end is None:
            st["carried:" + str(status)] += 1
            st["carried"] += 1
            continue
        cls = sd.owner_class(pkg.exports, kinds, names, e["outer"])
        outer = pkg.exports[e["outer"] - 1]
        state = pkg.name(outer["name"]) if pkg.class_name_of(outer) == "State" else ""
        fname = pkg.name(e["name"])
        key = (pname.lower(), cls.lower(), state.lower(), fname.lower())
        if key in conflicts:
            problems.append("two bodies for %s.%s (%s)" % (cls, fname, state or "class"))
            continue
        body = bodies.get(key)
        if body is None:
            problems.append("no emitted body for %s.%s (%s)" % (cls, fname, state or "class"))
            st["missing"] += 1
            continue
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
            old_text = texts.get(cls, ("", 0))[0]
            if new_texts is not None:
                # The tree's text is the class's source whether or not it changed; `shifted` is the stand-in and
                # the two never apply to one class (the text-dir block refuses that).
                new_text = new_texts.get(cls.lower(), old_text)
            else:
                new_text = shifted.get(cls, (old_text, old_text))[1]
            text_moved = new_text != old_text
            w1, w2 = pair_at(payload, name_end)
            cands_old = hr.candidates(old_text, fname) if old_text else []
            if not cands_old:
                st["pairs_absent"] += 1
            else:
                pick = hr.pick(old_text, cands_old, w1, w2)
                k = cands_old.index(pick)
                cands_new = hr.candidates(new_text, fname)
                if [c[0] for c in cands_new] != [c[0] for c in cands_old] or k >= len(cands_new):
                    st["pairs_refused"] += 1
                else:
                    pos = cands_new[k][1]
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
        blobs[idx] = bytes(new_payload)
        written[idx] = body
        shipped[idx] = payload
        st["emitted"] += 1

    defaults_written = {}
    for e in pkg.exports:
        if kinds.get(e["index"] + 1) != "Class":
            continue
        key = pkg.name(e["name"]).lower()
        if not defaults or key not in defaults:
            continue
        start, slen, stream = defaults[key]
        payload = blobs[e["index"]]
        props, end, why = ps.read_block(payload[start:], pkg, False)
        if why != "None" or end != slen:
            problems.append("%s: the manifest names a %d-byte block at %d, the payload reads %s at %d"
                            % (pkg.name(e["name"]), slen, start, why, end))
            continue
        blobs[e["index"]] = payload[:start] + stream + payload[start + slen:]
        st["defaults"] += 1
        if len(stream) != slen:
            st["defaults_resized"] += 1
        defaults_written[e["index"]] = (start, stream)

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
        if pay != pkg.data[e["offset"]:e["offset"] + e["size"]]:
            expected[e["index"]] = pay
    st["expected"] = expected
    built, info = pw.relayout_blobs(pkg, blobs,
                                   counts={"exports": len(pkg.exports)} if (dropped or added) else None)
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
    for cls_name, fname in absent or []:
        b_kinds = {i + 1: back.class_name_of(e) for i, e in enumerate(back.exports)}
        b_names = {i + 1: back.name(e["name"]) for i, e in enumerate(back.exports)}
        cls = next((e for e in back.exports if b_kinds.get(e["index"] + 1) == "Class"
                    and b_names.get(e["index"] + 1, "").lower() == cls_name.lower()), None)
        still = [e for e in back.exports if b_kinds.get(e["index"] + 1) == "Function"
                 and cls is not None and e["outer"] == cls["index"] + 1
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


def verify_identity(written_path, shipped_path, gone, remaps=None):
    """The middle drop's own test: every surviving record names the same object it named before.

    Compares the two tables at *name* level -- each record's own name, its class, its super and its outer,
    resolved through the tables they point into -- with the removed record deleted from the shipped list. An
    index-level comparison would pass on a table that shifted a link into a neighbouring record, which is the one
    way this edit can be wrong while the file still reads. `remaps` is `{old export number: name-level super}` for
    the records that overrode the dropped declaration: their `super` is *expected* to name a different object, and
    the caller's own record of what it should be is what the comparison holds them to.
    """
    def resolve(pkg, v):
        return _resolve_ref(pkg, v)

    def rows(path):
        pkg = Package(path)
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        out = []
        for e in pkg.exports:
            outer = "-" if not e["outer"] else "E:" + pkg.name(pkg.exports[e["outer"] - 1]["name"])
            out.append((pkg.name(e["name"]), resolve(pkg, e["class"]), resolve(pkg, e["super"]), outer))
        return out

    before = rows(shipped_path)
    after = rows(written_path)
    gones = {gone} if isinstance(gone, int) else set(gone)
    expect = [(i + 1, r) for i, r in enumerate(before) if i + 1 not in gones]
    for k, (old_i, row) in enumerate(expect):
        if remaps and old_i in remaps:
            expect[k] = (old_i, (row[0], row[1], remaps[old_i], row[3]))
    if len(expect) != len(after):
        return ["%d records read back, %d survived the drop" % (len(after), len(expect))]
    problems = []
    for i, ((old_i, want), got) in enumerate(zip(expect, after)):
        if want != got:
            problems.append("record %d is %s, was %s" % (i + 1, got, want))
    return problems[:4]


def package_paths(args):
    if args.package:
        return [args.package]
    if args.dump:
        return [os.path.join(args.dump, f) for f in sorted(os.listdir(args.dump)) if f.lower().endswith(".u")]
    return []


def run(args):
    bodies, conflicts, counts = emit_bodies(args.emit_dir)
    if counts.get("bad-hex"):
        print("FAIL uscript-package: %d row(s) in the emitter's output are not hex" % counts["bad-hex"])
        return 1
    paths = package_paths(args)
    if not paths:
        print("FAIL uscript-package: --package or --dump is required")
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
            print("FAIL uscript-package: --add takes PACKAGE/CLASS.FUNCTION")
            return 2
        where, fname = spec.rsplit(".", 1)
        if "/" in where:
            pkgname, cls = where.split("/", 1)
        elif args.package:
            pkgname, cls = os.path.basename(args.package)[:-2], where
        else:
            print("FAIL uscript-package: --add needs the package: PACKAGE/CLASS.FUNCTION")
            return 2
        adds[pkgname.lower()].append((cls, fname, decl, args.before))
    drops = collections.defaultdict(list)
    for spec in args.drop or []:
        # `--drop PACKAGE/CLASS.FUNCTION`; the package may be omitted when `--package` names it
        if "." not in spec:
            print("FAIL uscript-package: --drop takes PACKAGE/CLASS.FUNCTION")
            return 2
        where, fname = spec.rsplit(".", 1)
        if "/" in where:
            pkgname, cls = where.split("/", 1)
        elif args.package:
            pkgname, cls = os.path.basename(args.package)[:-2], where
        else:
            print("FAIL uscript-package: --drop needs the package: PACKAGE/CLASS.FUNCTION")
            return 2
        drops[pkgname.lower()].append((cls, fname))
    seen_packages = set()
    for path in paths:
        pname = os.path.basename(path)
        seen_packages.add(pname[:-2].lower())
        defaults = (defaults_streams(args.defaults_dir, os.path.basename(path)[:-2])
                    if args.defaults_dir else None)
        built, st = rebuild_package(path, bodies, conflicts, shifts, args.refresh_pairs, args.text_dir,
                                    defaults, drops.get(pname[:-2].lower()) if drops else None,
                                    adds.get(pname[:-2].lower()) if adds else None, flags_given,
                                    bytes.fromhex(args.body.replace(" ", "")) if args.body else None,
                                    int(args.name_flags, 0) if args.name_flags else None)
        row = {c: "" for c in COLUMNS}
        for c in ("functions", "emitted", "carried", "missing", "resized", "texts", "texts_changed",
                  "texts_resized", "bytes_shipped", "bytes_rebuilt", "identical", "sha256", "pairs_exact",
                  "pairs_differ", "pairs_absent", "dropped"):
            row[c] = st.get(c, 0)
        row["package"] = st.get("package", os.path.basename(path))
        if built is None:
            bad += 1
            row["identical"] = 0
            row["note"] = "; ".join(st.get("problems") or ["refused"])[:200]
            rows.append(row)
            print("FAIL uscript-package: %s -- %s" % (os.path.basename(path), row["note"]))
            continue
        target = os.path.join(args.write, os.path.basename(path)) if args.write else args.out
        with open(target, "wb") as fh:
            fh.write(built)
        problems = verify(target, st.get("written") or {}, st.get("shipped") or {}, st.get("texts_written"),
                          st.get("defaults_written"),
                          expect_exports=st.get("exports_after"),
                          absent=[(c, f) for (c, f) in (drops.get(pname[:-2].lower()) or [])] if st.get("dropped")
                          else None,
                          expected=st.get("expected") if st.get("renumbered") else None)
        if st.get("dropped_set"):
            problems = problems + verify_identity(target, path, st["dropped_set"], st.get("super_remaps"))
        if problems:
            bad += 1
            row["note"] = "; ".join(problems[:3])[:200]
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
            if st.get("super_remapped"):
                print("   overrides remapped: %d record(s) now override %s"
                      % (st["super_remapped"], next(iter(st["super_remaps"].values()))))
        notes = []
        if st.get("cascade_children"):
            # A row that removed records the command did not name has to say so: `dropped 1` beside an export
            # count that fell by three reads as a renumbering bug unless the cascade is in the row.
            notes.append("cascade %d record(s): %s" % (st["cascade_children"], ",".join(st["cascade_names"])))
        if st.get("pairs_shifted") and not problems:
            notes.append("pairs shifted %d (exact %d)" % (st["pairs_shifted"], st["pairs_moved_exactly"]))
        if st.get("super_remapped"):
            # A row that carries a remap has to say so: the read-back holds those records to a *different* super
            # than the shipped table names, and a note that reads "identical" without it reads as no edit there.
            notes.append("%d super(s) remapped -> %s" % (st["super_remapped"],
                                                         next(iter(st["super_remaps"].values()))))
        if notes:
            row["note"] = "; ".join(notes)
        print("%-18s functions %5d emitted %5d carried %4d resized %4d texts %4d file %8d -> %8d %s%s"
              % (os.path.basename(path), st.get("functions", 0), st.get("emitted", 0), st.get("carried", 0),
                 st.get("resized", 0), st.get("texts", 0), st.get("bytes_shipped", 0), st.get("bytes_rebuilt", 0),
                 "identical" if st.get("identical") else "differs",
                 ("  pairs %d exact / %d differ / %d absent" % (st.get("pairs_exact", 0), st.get("pairs_differ", 0),
                                                                st.get("pairs_absent", 0)))
                 if st.get("pairs_exact") or st.get("pairs_differ") else ""))
        if st.get("pairs_shifted"):
            print("   pairs shifted: %d (unmoved %d, moved by exactly the text's length %d, otherwise %d)"
                  % (st.get("pairs_shifted", 0), st.get("pairs_unmoved", 0), st.get("pairs_moved_exactly", 0),
                     st.get("pairs_moved_oddly", 0)))
        if st.get("defaults"):
            print("   defaults streams: %d written, %d resized" % (st.get("defaults", 0),
                                                                  st.get("defaults_resized", 0)))
        if st.get("texts_changed"):
            print("   text payloads: %d written, %d changed, %d resized"
                  % (st.get("texts", 0), st.get("texts_changed", 0), st.get("texts_resized", 0)))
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
             ("functions", "emitted", "carried", "missing", "resized", "texts", "texts_changed", "texts_resized",
              "pairs_exact", "pairs_differ", "pairs_absent")}
    print("total: %d package(s), %d Function payload(s), %d written from the emitter, %d carried, "
          "%d payload(s) changed length, %d ScriptText payload(s) written (%d changed); %d identical, %d refused%s"
          % (len(rows), total["functions"], total["emitted"], total["carried"], total["resized"], total["texts"],
             total["texts_changed"], sum(1 for r in rows if str(r["identical"]) == "1"), bad,
             (", %d declaration(s) dropped" % sum(int(r.get("dropped") or 0) for r in rows))
             if any(str(r.get("dropped") or "") not in ("", "0") for r in rows) else ""))
    return 1 if bad else 0


ROUND_COLUMNS = ["package", "class", "function", "exports", "shipped_bytes", "dropped_bytes", "added_bytes",
                 "add_identical", "drop_identical", "sha_shipped", "sha_dropped", "sha_added", "before", "line",
                 "textpos", "super", "next", "flags", "relinked", "note"]

NEW_COLUMNS = ["package", "class", "function", "decl_chars", "body", "name_index", "names", "exports",
               "shipped_bytes", "added_bytes", "dropped_bytes", "add_identical", "drop_identical",
               "sha_added", "sha_dropped", "flags", "note"]


def run_roundtrip_new(args, bodies, conflicts):
    """Add a declaration the corpus does not carry, then drop it again: the file must come back.

    The two refusals an `--add` used to make are what this closes. A declaration the corpus does not carry has no
    emitted body, so `--body` supplies one (the emitter's unit, trailer included) -- an input, like `--flags`. And a
    name the package's table does not carry becomes one entry **appended** to it, because a name index is a position
    and the last one costs nothing. The drop then takes both back: the export is the table's last record, and the
    name is its last entry with nothing left naming it, so the round trip is a whole-file comparison of a declaration
    that exists only in this run.
    """
    if not args.body:
        print("FAIL uscript-package: --roundtrip-new needs --body HEX (a declaration the corpus does not carry has no "
              "emitted body)")
        return 2
    try:
        body = bytes.fromhex(args.body.replace(" ", ""))
    except ValueError:
        print("FAIL uscript-package: --body is not hex")
        return 2
    paths = package_paths(args)
    if not paths:
        print("FAIL uscript-package: --roundtrip-new needs --package or --dump")
        return 2
    name_flags = int(args.name_flags, 0) if args.name_flags else NAME_FLAGS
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
            if "=" in spec:
                spec, declfile = spec.split("=", 1)
            else:
                print("FAIL uscript-package: --roundtrip-new takes PACKAGE/CLASS.FUNCTION=DECLFILE")
                return 2
            where, fname = spec.rsplit(".", 1)
            if "/" in where:
                pkgname, cls = where.split("/", 1)
            else:
                pkgname, cls = pname[:-2], where
            if pkgname.lower() != pname[:-2].lower():
                continue
            with open(declfile, "r", encoding="latin-1", newline="") as fh:
                decl = fh.read()
            row = {c: "" for c in NEW_COLUMNS}
            row.update({"package": pname, "class": cls, "function": fname, "decl_chars": len(decl),
                        "body": args.body.replace(" ", "").lower(), "exports": len(pkg0.exports)})
            with tempfile.TemporaryDirectory() as tmp:
                added, st1 = rebuild_package(path, bodies, conflicts, adds=[(cls, fname, decl, args.before)],
                                             body_given=body, name_flags=name_flags)
                if added is None:
                    row["note"] = "add refused: " + "; ".join(st1.get("problems") or [])
                    rows.append(row)
                    bad += 1
                    print("FAIL %s %s.%s: %s" % (pname, cls, fname, row["note"]))
                    continue
                p1 = os.path.join(tmp, pname)
                with open(p1, "wb") as fh:
                    fh.write(added)
                dropped, st2 = rebuild_package(p1, bodies, conflicts, drops=[(cls, fname)])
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
            print("%s %s.%s: +%d bytes, name %s, exports %d -> %d -> %d; add->drop %s"
                  % (pname, cls, fname, len(added) - len(shipped),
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
            where, fname = spec.rsplit(".", 1)
            if "/" in where:
                pkgname, cls = where.split("/", 1)
            else:
                pkgname, cls = pname[:-2], where
            if pkgname.lower() != pname[:-2].lower():
                continue
            row = {c: "" for c in ROUND_COLUMNS}
            row.update({"package": pname, "class": cls, "function": fname, "exports": len(pkg0.exports)})
            key = next((k for k in texts if k.lower() == cls.lower()), None)
            try:
                decl, nxt = declaration_text(texts[key][0] if key else "", fname)
            except ValueError as exc:
                row["note"] = str(exc)
                rows.append(row)
                bad += 1
                continue
            before = args.before or nxt
            row["before"] = before or "(end of text)"
            with tempfile.TemporaryDirectory() as tmp:
                dropped, st1 = rebuild_package(path, bodies, conflicts, drops=[(cls, fname)])
                if dropped is None:
                    row["note"] = "drop refused: " + "; ".join(st1.get("problems") or [])
                    rows.append(row)
                    bad += 1
                    continue
                p1 = os.path.join(tmp, pname)
                with open(p1, "wb") as fh:
                    fh.write(dropped)
                added, st2 = rebuild_package(p1, bodies, conflicts, adds=[(cls, fname, decl, before)],
                                             flags_given=(int(args.flags, 0) if args.flags else None))
                if added is None:
                    row["note"] = "add refused: " + "; ".join(st2.get("problems") or [])
                    rows.append(row)
                    bad += 1
                    continue
                p2 = os.path.join(tmp, pname)
                with open(p2, "wb") as fh:
                    fh.write(added)
                again, st3 = rebuild_package(p2, bodies, conflicts, drops=[(cls, fname)])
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
            print("%s %s.%s: %d -> %d -> %d bytes; drop->add %s, add->drop %s"
                  % (pname, cls, fname, len(shipped), len(dropped), len(added),
                     "identical" if added == shipped else "DIFFERS",
                     "identical" if again == dropped else "DIFFERS"))
    if args.csv:
        write_csv(args.csv, rows, ROUND_COLUMNS)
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
             "%s `Function` payloads, **%s written from the emitter's output**, %s carried; the class-text pair the"
             " writer re-derives agrees with the shipped pair on **%s of %s** rows. With `--text-dir` it also writes"
             " **%s `ScriptText` payloads** from the tree, **%s of them changed** and %s resized."
             % (num(total("functions")), num(total("emitted")), num(total("carried")), num(total("pairs_exact")),
                num(total("pairs_exact") + total("pairs_differ")), num(total("texts")), num(total("texts_changed")),
                num(total("texts_resized"))),
             ""]
    lines.append("| package | functions | from the emitter | carried | pair exact | pair differs "
                 "| payloads resized | texts written | texts changed | file bytes | identical |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in sorted(rows, key=lambda r: r["package"]):
        lines.append("| `%s` | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |"
                     % (r["package"], num(r.get("functions", "")), num(r.get("emitted", "")),
                        num(r.get("carried", "")), num(r.get("pairs_exact", "")), num(r.get("pairs_differ", "")),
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
        back, after = declaration_text(body, "Opener")
        if after != "Closer" or insert_declaration(cut_text, back, after)[0] != body:
            print("FAIL uscript-package: a cut declaration does not insert back where it was")
            return 1
        proto = "function int Bare();\r\n\r\nfunction int Kept()\r\n{\r\n\treturn 1;\r\n}\r\n"
        got, nxt = declaration_text(proto, "Bare")
        if got != "function int Bare();\r\n\r\n" or nxt != "Kept":
            print("FAIL uscript-package: a bodyless prototype is not cut to its semicolon")
            return 1
        print("ok   uscript-package: a cut and an insert are inverses, body or prototype")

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

        rows = [{"package": "Alpha.u", "functions": "3", "emitted": "3", "carried": "0", "resized": "0",
                 "bytes_shipped": "100", "identical": "1"},
                {"package": "Beta.u", "functions": "4", "emitted": "2", "carried": "2", "resized": "1",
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
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--package")
    ap.add_argument("--dump", help="a System directory: every .u in it")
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
                         "trailer included)")
    ap.add_argument("--name-flags", metavar="WORD",
                    help="the flags word a name entry appended for a new declaration carries (default 0x70010, the "
                         "packages' modal word)")
    ap.add_argument("--roundtrip-new", action="append", metavar="PACKAGE/CLASS.FUNCTION=DECL",
                    help="add a declaration the corpus does not carry (with --body) and drop it again: the shipped "
                         "file must come back byte for byte")
    ap.add_argument("--before", metavar="DECL",
                    help="the declaration --add inserts in front of; default: the one after the anchor's own")
    ap.add_argument("--roundtrip", action="append", metavar="PACKAGE/CLASS.FUNCTION",
                    help="drop that declaration, add it back, and report whether the file returns: "
                         "drop->add == shipped and add->drop == dropped")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check(args)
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
