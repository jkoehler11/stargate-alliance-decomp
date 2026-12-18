#!/usr/bin/env python3
"""Walk the class record end to end from the writer's order, with no anchor on the closing run.

`class-record-group-anchor.py` looks for the array's head only where the element walk can end *exactly* on the
closing group's start, and that start comes from `class-tail-run.py`: the group is parsed between the last
`01 00 00 00` unit before the defaults block and that block. On 954 of the 2,139 located classes no head is found,
and **951 of those 954 are classes whose group does not parse** -- so on that population the group's *start*, not
the array, is what is in question.

The writer's order does not need either end first. `UClass::Serialize` (`0x0003a800`) calls `UState::Serialize`
(`0x000394c0`), which calls `UStruct::Serialize` (`0x000392b0`); the front's field list and widths are measured
(`docs/NATIVE_VM.md`, *The front is the writer's field list, twice over*). So the front can be read at the prefix's
end, the array at the front's end (`FUN_0003d900`: a compact count, then one compact reference plus two dwords per
element), and only then is there a group start to check: `class-tail-run.py`'s own grammar (names, reference, name,
list) has to close exactly on the defaults block start.

Each step is anchored on something outside the payload bytes:

* the front's name field is the class's **own export-name index**, read from the package's export table;
* the array's references are read against the package's export and import tables;
* the group's name indices are read against the package's name table, and its end is the block start that
  `class-prefix.py` located from the defaults side.

Three controls, each a walk whose answer has to be worse than the chain's:

* **one byte later** -- the whole chain from `prefix_end + 1`;
* **two bytes past the array** -- the group parsed from `array_end + 2`, the same shift the group anchor's null uses;
* **the modal front** -- the array taken at `prefix_end + 61` regardless of what the front decoded.

## The block from the group's own end

A row whose group does not end on the located block has a second reading: `class-defaults.py`'s committed group
(`group_intervals`: the writer's four fields, outermost, with a reference the import table can hold) taken at the
array's end, and its **end** offered as the block. That reading is a join between two readers, not a shift of the
boundary to fit: the group's end has to open a tag stream (`prop-stream.py`) whose first tag is a name the payload
could hold, and the located start's own first tag is recorded next to it so the two can be compared.

`--block-from-group` (on by default) records the group's end, how far past the located start it lands, and the first
tag on each side; `--no-block-from-group` reproduces the 1,228-row reading of the previous change.

## The empty block

A class that ships no defaults writes the stream's `None` alone: one `00` byte, and the payload ends there. The
group's end is offered as the block on those rows too, and a **zero-tag** stream that terminates the payload is a
block, not a failed parse -- 103 of the 346 straddled rows close that way. The rule is not "a stream may be empty":
the byte has to terminate the payload, so the same `None` with anything behind it stays open, and `block_tail` (the
bytes after the block's end) is recorded for both readings.

## The located start inside the array

A row whose element walk runs past the located block start is not a failed array: on most of them the located start
sits *inside* the record, because the defaults chooser's start is a name-table entry. The array is re-walked with the
payload as its bound, the group is parsed **forward** from the array's end (`class-record-open-tail.py`'s
`free_group`: names, reference, name, list, with the end as an output), and only a group whose reference the import
table can hold (`committed_group`) is allowed to offer its end as the block. `array_past_block` records how far the
array ran past the located start; `past_group_len`/`past_group_ref` the group; `ctl_past` is the same forward group
read two bytes later, which must not parse.

## The group's reference has two halves

`class-defaults.py`'s commitment test reads the group's reference as an **import** slot (`ref < 0 and -ref <=
nimports`) and calls any other value uncommitted. The field is the class's `ClassWithin` as an object reference, so
it is written negative when the object is an *import* of this package and **positive** (a 1-based export index) when
the package exports it itself. Fifteen of the 2,204 located classes carry the export half at the array's end, and
every one of them names a `Class` export -- `Core.Time`'s `Object`, `Engine.CheatManager`'s `PlayerController`,
the four playlist parsers' `StreamPlaylistManager`. The test here therefore reads both halves (`committed_any`), and
`group_ref`, `group_ref_kind` and `group_object` record which half the writer used and what it resolved to.

The second residue is the same shape read one field early: on `Engine.Admin` and `Engine.M3UParser` the array ends
*on* the located start, so the located start is the group's first byte and its "first tag" is a name-table entry
(`Core`). The group at the array's end runs past that start, and its own end opens the block -- the empty one.

## The array's count is bounded by its own payload, not by a sample

`MAX_COUNT` was 8, then 512; both were the anchored population's own range (it holds 2 on 1,184 of 1,185), and the
seven rows the 512 refused turned out to be **the build's largest classes**, not a misparse: `Engine.GameInfo` holds
610 elements, `StargateGame.BotEnemy` 1,259, and every one of the seven walks to a group that ends *exactly* on the
located block with the stride identity intact (`count + sum(reference width + 8)`). The bound is now the payload's own
arithmetic: an element is a compact reference (1 byte at its narrowest) plus eight bytes of body, so a count that
cannot fit in the bytes behind it is refused on structure (`ELEMENT_MIN`). That is what a count field means, and it
does not move when a bigger class is found.

    python3 tools/class-record-chain.py --dump $SG1_DUMP --sweep -o inventory
    python3 tools/class-record-chain.py --report
    python3 tools/class-record-chain.py --dump $SG1_DUMP --class AmbientCreatures.AmbientCreature
    python3 tools/class-record-chain.py --check

Reads the packages and three committed artifacts; no boot, no value decoded, no property value published.
"""
import argparse
import collections
import csv
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ue2pkg import Package  # noqa: E402

ROOT = os.path.dirname(HERE)
FRONT_DWORDS = 4 + 8 + 4           # `+0x5c`, then `+0x58`/`+0x54`, then the script's length
STATE_BYTES = 8 + 8 + 2 + 4        # `+0x80`, `+0x88`, `+0x94`, `+0x90`
CLASS_DWORDS = 4 + 16              # the flags word and `+0x4a0`..`+0x4ac`
FIXED_TAIL = FRONT_DWORDS + STATE_BYTES + CLASS_DWORDS
FRONT_TAIL = STATE_BYTES + CLASS_DWORDS   # the front's own tail, read as the witness of where a store ends
ELEMENT_BODY = 8                   # the two dwords `FUN_0003d900` streams after each reference
MAX_FIELD = 5                      # one compact field is 1 to 5 bytes
ELEMENT_MIN = 9                    # the narrowest element: a one-byte compact reference plus eight bytes of body
SEARCH_LO, SEARCH_HI = 56, 80      # where a front's end can sit, in bytes after the prefix
GROUP_MAX = 64                     # the group is 6-11 bytes on the anchored rows; a walk that needs more failed
MODAL_FRONT = 61                   # the front's modal length over the anchored rows
CTL_SHIFT = 2                      # the group's null aim, in bytes past the array
TRAILER = 64                       # class-defaults.py's own trailer bound for a block that reaches the payload's end
ARTIFACT = "class_record_chain.csv"
COLUMNS = ["package", "class", "payload", "prefix_end", "block_start", "x", "x_len", "name", "name_len",
           "name_matches", "front_len", "head_tail", "head_walk", "head_match", "heads", "count", "count_slack",
           "ref_widths",
           "array_len", "array_end", "group_start_tail", "group_off", "verdict_tail", "verdict_walk", "group_len",
           "chain", "heads_all", "head_index", "best_end", "best_delta", "best_count", "ctl_offsets", "ctl_shift",
           "ctl_aim", "ctl_modal", "slack", "slack_hex", "script_len", "script_store", "store_head", "store_hits",
           "store_wide", "store_flags", "tb_size", "array_span", "group_span",
           "stride_ok", "group_end", "block_delta", "witness_props", "witness_first", "block_first",
           "witness_len", "block_tail", "block_first_pkg", "head_count", "array_block_gap",
           "array_past_block", "past_group_len", "past_group_ref", "ctl_fwd", "fwd_group", "nolen_chain",
           "group_ref", "group_ref_kind", "group_object", "past_group_kind", "past_group_object"]

PACKAGE_NAMES = set()   # the corpus's package names; empty under --check, so the column stays blank there

_TR = None
_GA = None
_CD = None
_PS = None
_OT = None


def package_names(dump):
    """The corpus's package names: a name table's first entries are these, so a stream opening on one is not a tag."""
    system = os.path.join(dump, "System")
    return {f[:-2] for f in os.listdir(system) if f.endswith(".u")}


def tail_run():
    """`tools/class-tail-run.py` (hyphenated), loaded on first use: its group grammar is the last link."""
    global _TR
    if _TR is None:
        path = os.path.join(HERE, "class-tail-run.py")
        spec = importlib.util.spec_from_file_location("class_tail_run", path)
        _TR = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_TR)
    return _TR


def group_anchor():
    """`tools/class-record-group-anchor.py`, for its `array_heads` scanner (the same rule the anchor uses)."""
    global _GA
    if _GA is None:
        path = os.path.join(HERE, "class-record-group-anchor.py")
        spec = importlib.util.spec_from_file_location("group_anchor_tool", path)
        _GA = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_GA)
    return _GA


def defaults_side():
    """`tools/class-defaults.py`, for the committed-group geometry and its tag-stream reader.

    Only the two readers are used: `group_intervals` (the writer's four fields, outermost, reference inside the
    import table) and `prop-stream.py`'s `read_block`. No candidate choice, no block published.
    """
    global _CD
    if _CD is None:
        path = os.path.join(HERE, "class-defaults.py")
        spec = importlib.util.spec_from_file_location("class_defaults_tool", path)
        _CD = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_CD)
    return _CD


def prop_stream():
    global _PS
    if _PS is None:
        _PS = defaults_side().load_prop_stream()
    return _PS


def open_tail():
    """`tools/class-record-open-tail.py`, for `free_group`: the writer's group with its end as an output."""
    global _OT
    if _OT is None:
        path = os.path.join(HERE, "class-record-open-tail.py")
        spec = importlib.util.spec_from_file_location("class_record_open_tail", path)
        _OT = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_OT)
    return _OT


def read_index(buf, off):
    """UE2 `FCompactIndex`: bit 7 is the sign, bit 6 means a byte follows, 6 bits then 7 per byte."""
    b = buf[off]
    sign, cont, val = b & 0x80, b & 0x40, b & 0x3F
    off += 1
    shift = 6
    while cont and shift < 32:
        b = buf[off]
        off += 1
        cont = b & 0x80
        val |= (b & 0x7F) << shift
        shift += 7
    return (-val if sign else val), off


def read_front(data, start, name_index=None, no_len=False):
    """The front's fields in the writer's order, read without a known end.

    Returns `(fields, end)`; `fields` is `None` and `end` a refusal string when a field overruns the payload or the
    name compact does not decode to `name_index` (which is read from the export table, not from the bytes).
    `no_len` reads the fourth field as absent -- the null the 62 rows that read it nonzero are tested against.
    """
    out = {"x": "", "x_len": "", "name": "", "name_len": "", "script_len": ""}
    try:
        out["x"], p = read_index(data, start)
        out["x_len"] = p - start
        if out["x_len"] > 3:
            return None, "x wider than 3"
        out["name"], q = read_index(data, p)
        out["name_len"] = q - p
        if out["name_len"] > MAX_FIELD:
            return None, "name wider than 5"
        if name_index is not None and out["name"] != name_index:
            return None, "name is not the class"
        if q + FRONT_DWORDS > len(data):
            return None, "overruns the payload"
        script_len = 0 if no_len else int.from_bytes(data[q + FRONT_DWORDS - 4:q + FRONT_DWORDS], "little")
        out["script_len"] = script_len
        p = q + FRONT_DWORDS + script_len + STATE_BYTES + CLASS_DWORDS
        if p > len(data):
            return None, "script overruns the payload"
    except IndexError:
        return None, "overruns the payload"
    return out, p


def read_array(data, start, stop, nexp, nimp):
    """`FUN_0003d900`'s stream at `start`: a compact count, then one compact reference plus two dwords each.

    Returns `(count, widths, end)` or `(None, refusal, None)`.
    """
    try:
        count, o = read_index(data, start)
    except IndexError:
        return None, "count overruns", None
    if count <= 0:
        return None, "count %d is not positive" % count, None
    if o + count * ELEMENT_MIN > len(data):
        # the count cannot fit in the bytes behind it even at the narrowest element: not a count field
        return None, "count %d over the %d bytes behind it" % (count, len(data) - o), None
    widths = []
    for _ in range(count):
        try:
            ref, e = read_index(data, o)
        except IndexError:
            return None, "element overruns", None
        if e - o > MAX_FIELD:
            return None, "reference wider than 5", None
        if not (0 < ref <= nexp or -nimp <= ref < 0):
            return None, "reference outside the tables", None
        widths.append(e - o)
        o = e + ELEMENT_BODY
        if o > stop:
            return None, "array overruns", None
    return count, widths, o


def read_tags(data, start, pkg=None):
    """The tag stream at `start`: `(n_props, first_name, reason, trailer_ok, length)`. No tag value is decoded.

    A class that ships no defaults writes the stream's `None` alone, so a **zero-tag** block is a block: its
    `length` is what tells the empty one from a parse that stopped on a byte it could not read.
    """
    if pkg is None:
        return "", "", "no reader", False, ""
    try:
        props, end, reason = prop_stream().read_block(data[start:], pkg, False)
    except Exception as exc:                      # a reader that cannot decode the stream is a reading, not a crash
        return "", "", type(exc).__name__, False, ""
    first = props[0]["name"] if props else ""
    return len(props), first, reason, (reason == "None" and len(data) - (start + end) <= TRAILER), end


def committed_any(ref, nimp, nexp):
    """Is this group reference one the package's own tables can hold? Both halves of the field.

    Negative is an import slot (1-based on the magnitude, the archive's own sign) and positive is a 1-based export
    index. `class-defaults.py`'s `committed_group` reads the import half only; the export half is the same field
    written when the object it names is exported by this package (`docs/NATIVE_VM.md`, *The group's reference has
    two halves*).
    """
    if ref < 0:
        return -ref <= nimp
    return 0 < ref <= nexp


def ref_kind(ref, nimp, nexp):
    if ref == "" or ref is None:
        return ""
    ref = int(ref)
    if ref < 0:
        return "import" if -ref <= nimp else "import-out-of-range"
    if ref == 0:
        return "null"
    return "export" if ref <= nexp else "export-out-of-range"


def ref_object(pkg, ref):
    """The name a group reference resolves to, read from the package's tables (blank without one)."""
    if pkg is None or ref == "" or ref is None:
        return ""
    ref = int(ref)
    imports = getattr(pkg, "imports", None) or ()
    exports = getattr(pkg, "exports", None) or ()
    if ref < 0:
        i = -ref - 1
        return pkg.name(imports[i]["name"]) if i < len(imports) else ""
    if ref > 0:
        i = ref - 1
        return pkg.name(exports[i]["name"]) if i < len(exports) else ""
    return ""


def wide_intervals(data, nnames, nimp, nexp):
    """`group_intervals` with the reference read in both halves.

    A full scan of the payload, so it is only built where the anchored parse has already failed.
    """
    otail = open_tail()
    found = []
    for q in range(len(data)):
        g = otail.free_group(data, q, nnames)
        if g is not None and committed_any(g["ref"], nimp, nexp):
            found.append((q, q + g["len"]))
    return defaults_side().outermost(found)


def group_end_at(data, start, block, nnames, nimp, nexp):
    """The committed group that begins at `start` and runs past `block`: `(end, len, ref)`.

    The reference is read back out of the interval's own start so the row can say which half of the field the
    writer used; `None` when no interval begins there.
    """
    try:
        intervals = wide_intervals(data, nnames, nimp, nexp)
    except Exception:
        return None, None, None
    hits = [(q, e) for q, e in intervals if q == start and e > block]
    if not hits:
        return None, None, None
    q, e = max(hits, key=lambda t: t[1])
    g = open_tail().free_group(data, q, nnames)
    return e, e - q, (g["ref"] if g else None)


def front_tail_ok(data, at):
    """The front's own 42-byte tail, read as its witnesses: `+0x80`, eight `0xff`, two `0xff`, four zeros, the class
    flags and sixteen zeros. Two `0xff` runs of that width and a sixteen-byte zero run are not a coincidence."""
    if at < 0 or at + FRONT_TAIL > len(data):
        return False
    tail = data[at:at + FRONT_TAIL]
    return (tail[8:16] == b"\xff" * 8 and tail[16:18] == b"\xff" * 2
            and tail[18:22] == b"\x00" * 4 and tail[26:42] == b"\x00" * 16)


def store_head(data, front_end, declared, block, nexp, nimp, nnames, wide=False):
    """Where the script store ends, anchored on the front's own tail rather than fitted.

    The fourth front field is the **expanded** size, not the stored byte count: `UStruct::Serialize` (`0x392b0`)
    appends its `'G'` terminator and writes the size, then calls the token walker once per token, and the loader
    resets the script array and preallocates `size + 3*size/8 + 4` bytes *before* the same walk -- headroom for an
    expansion, so the stored stream is shorter than the field on every row that has one. The front's remaining
    fields sit after the store, so the array's head is `base + stored + 42`, not `base + declared + 42`.

    A candidate end is accepted only where the 42 bytes in front of it read as the front's own tail (the same
    joint the front grammar is validated on) *and* the array starting there answers -- and the array is walked to
    the payload, not to the located start, because that start can sit inside the group (the 527 straddled rows) or
    inside the array itself. Its end has to open the writer's group under one of the two witnesses the rest of this
    tool uses: a group that ends on the located block, or a committed group (a reference the import table can hold)
    that ends past it. `wide` runs the same test over the whole payload up to the located start instead of the
    field's bound, which is the base rate the bound is measured against -- so a head *past* that start reads 0 there
    and 1 in the bounded column, and the two columns are quoted with that bound rather than as agreement. Returns
    `(base, hits)`; `base` is the store's start, so `hits[i][0] - base - FRONT_TAIL` is the store.
    """
    base = front_end - declared - FRONT_TAIL
    lo = base + FRONT_TAIL + 1
    hi = min(block, len(data)) if wide else front_end
    hits = []
    for h in range(lo, hi + 1):
        if not front_tail_ok(data, h - FRONT_TAIL):
            continue
        # the array is walked to the payload, not to the located start: on the rows that block start is a
        # few bytes inside the group, so a block bound would refuse the head the tail just witnessed
        count, _w, aend = read_array(data, h, len(data), nexp, nimp)
        if count is None:
            continue
        got = tail_run().parse_group(data, aend, block, nnames)
        if got and got["ok"]:
            hits.append((h, count))
            continue
        # the located start can sit *inside* the group: the array's end still opens the writer's group, and a
        # committed reference there is the same witness the block start cannot give when it lands mid-field
        fw = open_tail().free_group(data, aend, nnames)
        if fw is not None and fw["end"] > block and committed_any(fw["ref"], nimp, nexp):
            hits.append((h, count))
    return base, hits


def chain(data, pe, block, nexp, nimp, nnames, name_index, pkg=None, block_from_group=True, no_len=False):
    """The whole walk: front, array, group. Returns a dict of what each link answered."""
    out = {"x": "", "x_len": "", "name": "", "name_len": "", "name_matches": 0, "script_len": "", "front_len": "",
           "count": "", "ref_widths": "", "array_len": "", "array_end": "", "verdict_walk": "", "group_len": "",
           "chain": "", "array_span": "", "group_span": "", "stride_ok": "", "group_end": "", "block_delta": "",
           "witness_props": "", "witness_first": "", "block_first": "", "group_ref": "",
           "group_ref_kind": "", "group_object": ""}
    front, front_end = read_front(data, pe, name_index, no_len)
    if front is None:
        out["chain"] = "front: %s" % front_end
        return out
    out.update(front)
    out["name_matches"] = int(front["name"] == name_index)
    # the located start's own first tag, on every row: the column is what separates a block from a name-index parse
    _bn, bfirst, _breason, _bok, _blen = read_tags(data, block, pkg)
    out["block_first"] = bfirst
    out["block_first_pkg"] = int(bfirst in PACKAGE_NAMES) if bfirst else ""
    out["front_len"] = front_end - pe
    out["head_walk"] = out["front_len"]
    head = front_end
    if out["script_len"] not in ("", "0"):
        # a nonzero field is an expanded size: the store ends inside the field's own bound, and its end is the
        # front's own tail witness. The whole-payload count is recorded beside the bounded one as the base rate.
        base, hits = store_head(data, front_end, int(out["script_len"]), block, nexp, nimp, nnames)
        _b, wide = store_head(data, front_end, int(out["script_len"]), block, nexp, nimp, nnames, wide=True)
        out["store_hits"], out["store_wide"] = len(hits), len(wide)
        if len(hits) == 1:
            head = hits[0][0]
            out["store_head"] = head - pe
            out["script_store"] = head - base - FRONT_TAIL
            out["store_flags"] = int.from_bytes(data[head - 20:head - 16], "little")
    count, widths, array_end = read_array(data, head, block, nexp, nimp)
    if count is None:
        if widths == "array overruns":
            return past_block(data, out, head, block, nexp, nimp, nnames, pkg)
        out["chain"] = "array: %s" % widths
        return out
    out["count"], out["ref_widths"] = count, "+".join(str(w) for w in widths)
    # elements of headroom between the count and the payload's capacity at this head: the structural bound's own
    # slack, so the rule can be read off the artifact instead of trusted
    out["count_slack"] = (len(data) - head) // ELEMENT_MIN - count
    out["array_len"] = array_end - head
    out["array_end"] = array_end
    out["array_span"] = array_end - head
    got = tail_run().parse_group(data, array_end, block, nnames)
    out["verdict_walk"] = tail_run().verdict(got)
    out["group_len"] = block - array_end
    if got:
        out["group_ref"] = got["ref"]
        out["group_ref_kind"] = ref_kind(got["ref"], nimp, nexp)
        out["group_object"] = ref_object(pkg, got["ref"])
    if got and got["ok"]:
        out["chain"] = "close"
        out["group_end"] = block
        out["block_delta"] = 0
        out["group_span"] = block - array_end
        out["stride_ok"] = 1
        return out
    if not block_from_group:
        out["chain"] = "group: %s" % out["verdict_walk"]
        return out
    # the second reading: the writer's group taken at the array's end, its own end offered as the block
    end, glen, ref = group_end_at(data, array_end, block, nnames, nimp, nexp)
    if end is not None and ref is not None:
        out["group_ref"], out["group_ref_kind"] = ref, ref_kind(ref, nimp, nexp)
        out["group_object"] = ref_object(pkg, ref)
    if end is None:
        # `group_intervals` is the interval list of every committed group, minus the parses that begin inside
        # another -- and a parse can begin a byte or two *before* the array's end and end on the same byte, which
        # leaves the writer's own field in the list under a start this join will not accept. Reading the grammar
        # forward at the array's end is the same field with the same commitment test, so it is tried here and
        # the column `fwd_group` says which join found it.
        end, glen, ref = forward_group(data, array_end, nnames, nimp, nexp)
        out["ctl_fwd"] = int(forward_group(data, array_end + CTL_SHIFT, nnames, nimp, nexp)[0] is not None)
        if ref is not None:
            out["group_ref"], out["past_group_len"] = ref, glen
            out["group_ref_kind"], out["group_object"] = ref_kind(ref, nimp, nexp), ref_object(pkg, ref)
        if end is not None:
            out["fwd_group"] = 1
    if end is None:
        out["chain"] = "group: %s" % out["verdict_walk"]
        return out
    out["group_end"], out["block_delta"], out["group_span"] = end, end - block, glen
    out["stride_ok"] = 1
    out["chain"] = read_block_end(data, out, end, block, pkg)
    return out


def forward_group(data, start, nnames, nimp, nexp):
    """`free_group` at `start` under the writer's commitment test: `(end, len, ref)`.

    `end` is `None` when the bytes there do not parse as the group or when the parse's reference is one neither of
    the package's tables can hold. The group's *end* is what a caller wants; `len`/`ref` are kept so a refusal can
    be named rather than averaged away.
    """
    g = open_tail().free_group(data, start, nnames)
    if g is None:
        return None, None, None
    if committed_any(g["ref"], nimp, nexp):
        return g["end"], g["len"], g["ref"]
    return None, g["len"], g["ref"]


def read_block_end(data, out, end, block, pkg):
    """Offer `end` as the block: the two witnesses the tool uses, recorded in `out`. Returns the chain verdict."""
    nprops, first, reason, ok, blen = read_tags(data, end, pkg)
    out["witness_props"], out["witness_first"], out["witness_len"] = nprops, first, blen
    if blen != "":
        out["block_tail"] = len(data) - (end + blen)
    if ok and int(nprops or 0) >= 1:
        return "close (group end)"
    if ok and nprops == 0 and blen == 1 and end + blen == len(data):
        # a class that ships no defaults: the block is the stream's own `None`, and it ends the payload
        return "close (empty block)"
    return "group end: %s, %s tags" % (reason, nprops)


def past_block(data, out, front_end, block, nexp, nimp, nnames, pkg):
    """The located start sits inside the array: walk the array to the payload, then the group forward.

    The block bound is what made the array overrun, so the walk is given the payload instead. What follows the
    array's end has to be the writer's group *with a reference the import table can hold* -- the same test the
    defaults chooser's committed groups pass -- and the group's end is then offered as the block under the two
    witnesses the rest of this tool uses (a tag stream that reaches the payload's end, or the `None` alone that
    ends it). A forward group is cheap to fit, so the caller records the two-byte-late control beside it.
    """
    count, widths, array_end = read_array(data, front_end, len(data), nexp, nimp)
    if count is None:
        out["chain"] = "array: array overruns, unbound walk: %s" % widths
        return out
    out["count"], out["ref_widths"] = count, "+".join(str(w) for w in widths)
    out["array_len"] = out["array_span"] = array_end - front_end
    out["array_end"], out["array_past_block"] = array_end, array_end - block
    end, glen, ref = forward_group(data, array_end, nnames, nimp, nexp)
    out["ctl_fwd"] = int(forward_group(data, array_end + CTL_SHIFT, nnames, nimp, nexp)[0] is not None)
    out["past_group_len"], out["past_group_ref"] = (glen if glen is not None else ""), (ref if ref is not None else "")
    if ref is not None:
        out["past_group_kind"], out["past_group_object"] = ref_kind(ref, nimp, nexp), ref_object(pkg, ref)
        out["group_ref"], out["group_ref_kind"], out["group_object"] = ref, out["past_group_kind"], out["past_group_object"]
    if end is None:
        out["chain"] = ("array: array overruns, group ref %d uncommitted" % ref if ref is not None
                        else "array: array overruns, no group at its end")
        return out
    out["group_span"], out["stride_ok"] = glen, 1
    out["group_end"], out["block_delta"] = end, end - block
    out["chain"] = read_block_end(data, out, end, block, pkg)
    return out


def search_end(data, pe, block, nexp, nimp, nnames, name_index, walked):
    """The first end in the front's own window where the array and the group both close.

    Only run on a row the writer's decoded fields do not close: the search is the measurement of *where* the front
    really ends, not a replacement for the grammar. Returns `(end - pe, count, n_closing_offsets)`; the count of
    closing offsets is the fit's own base rate and has to be 1.
    """
    hits = []
    for end in range(pe + SEARCH_LO, min(pe + SEARCH_HI, block) + 1):
        if end == walked:
            continue
        count, widths, array_end = read_array(data, end, block, nexp, nimp)
        if count is None:
            continue
        got = tail_run().parse_group(data, array_end, block, nnames)
        if got and got["ok"]:
            hits.append((end - pe, count))
    if not hits:
        return "", "", 0
    return hits[0][0], hits[0][1], len(hits)


def fill_bound(bound, prefixes, groups):
    """Add the classes `class_record_bound.csv` has no row for, from two committed artifacts.

    `class_prefixes.csv` carries every class's `prefix_end` (it agrees with the bound's `prefix_end` on all
    2,204 rows the bound has, and its `block_start` is empty on the 110 classes that ship no defaults buffer),
    and `class_group_rule.csv`'s closing-group `stop` is the block start for the rest: equal to the per-class
    defaults start on the `defaults-start` rows and to the payload's lone `None` byte (`payload - 1`) on the
    `payload-terminator` rows (338 of 338). A row is added only when both a `prefix_end` and a `stop` exist.
    Mutates `bound` in place; returns the number of rows added.
    """
    added = 0
    for r in prefixes:
        key = (r["package"], r["class"])
        if key in bound or not r.get("prefix_end"):
            continue
        g = groups.get(key)
        if not g or not g.get("stop"):
            continue
        bound[key] = {"package": r["package"], "class": r["class"],
                      "prefix_end": r["prefix_end"], "block_start": g["stop"]}
        added += 1
    return added


def load_artifacts():
    def rows(name):
        with open(os.path.join(ROOT, "inventory", name), newline="", encoding="utf-8") as fh:
            return list(csv.DictReader(fh))
    # split names: a file another tool writes is credited to that tool, not to this one, by inventory-index.py
    bound = {(r["package"], r["class"]): r for r in rows("class_record_" "bound.csv")
             if r["prefix_end"] and r["block_start"]}
    anchor = {(r["package"], r["class"]): r for r in rows("class_record_group_" "anchor.csv")}
    # the 115 classes the bound has no row for: their prefix is in `class_prefixes.csv` and the closing
    # group's `stop` (`class_group_rule.csv`) is the block start, so the record walks on all 2,319 classes
    fill_bound(bound, rows("class_prefixes.csv"),
               {(r["package"], r["class"]): r for r in rows("class_group_rule.csv")})
    return bound, anchor


def class_payloads(pkg):
    out = {}
    for exp in pkg.exports:
        if pkg.class_name_of(exp) == "Class":
            out[pkg.name(exp["name"])] = (exp["offset"], exp["size"], exp["name"])
    return out


def text_buffer_sizes(pkg):
    """class export index -> the size of the `TextBuffer` outered to it (0 when the package ships none)."""
    out = {}
    for exp in pkg.exports:
        if pkg.class_name_of(exp) == "TextBuffer" and exp["outer"] > 0:
            out.setdefault(exp["outer"], 0)
            out[exp["outer"]] = max(out[exp["outer"]], exp["size"])
    return out


def measure(data, row, anchor_row, nexp, nimp, nnames, name_index, pkg=None, tb_size="", block_from_group=True):
    pe, block = int(row["prefix_end"]), int(row["block_start"])
    out = {k: "" for k in COLUMNS}
    out.update({"prefix_end": pe, "block_start": block, "head_tail": "", "heads": "", "group_start_tail": "",
                "group_off": "", "verdict_tail": "", "ctl_shift": 0, "ctl_aim": 0, "ctl_modal": 0,
                "heads_all": "", "head_index": "", "best_end": "", "best_delta": "", "best_count": "",
                "ctl_offsets": "", "slack": "", "slack_hex": "", "tb_size": tb_size})
    if anchor_row:
        out["heads"] = anchor_row.get("heads", "")
        out["head_tail"] = anchor_row.get("head", "")
        out["group_start_tail"] = anchor_row.get("group_start", "")
        out["verdict_tail"] = anchor_row.get("group_verdict", "")
    got = chain(data, pe, block, nexp, nimp, nnames, name_index, pkg, block_from_group)
    out.update(got)
    out["head_match"] = int(out["head_walk"] != "" and out["head_tail"] != ""
                            and int(out["head_walk"]) == int(out["head_tail"]))
    if out["array_end"] != "" and out["group_start_tail"] != "":
        out["group_off"] = int(out["array_end"]) - int(out["group_start_tail"])
    if out["head_tail"] != "":
        hc, _hw, _he = read_array(data, pe + int(out["head_tail"]), block, nexp, nimp)
        out["head_count"] = hc if hc is not None else ""
    if out["array_end"] != "":
        out["array_block_gap"] = block - int(out["array_end"])
    if out["front_len"] != "" and out["head_tail"] != "":
        out["slack"] = int(out["head_tail"]) - int(out["front_len"])
        lo = pe + int(out["front_len"])
        hi = pe + int(out["head_tail"])
        out["slack_hex"] = data[lo:hi].hex() if 0 <= lo <= hi <= len(data) else ""
    # controls: the same chain one byte later, the group aimed two bytes past the array, and the array at the
    # front's modal length instead of the length it decoded
    heads = (group_anchor().array_heads(data, pe, int(out["group_start_tail"]), nexp, nimp)
             if out["group_start_tail"] != "" else [])
    out["heads_all"] = len(heads)
    if out["head_walk"] != "" and heads:
        offs = [h[0] - pe for h in heads]
        out["head_index"] = offs.index(int(out["head_walk"])) if int(out["head_walk"]) in offs else ""
    if out["chain"] != "close" and out["front_len"] != "":
        end, count, hits = search_end(data, pe, block, nexp, nimp, nnames, name_index, pe + int(out["front_len"]))
        out["best_end"], out["best_count"] = end, count
        out["best_delta"] = (int(end) - int(out["front_len"])) if end != "" else ""
        out["ctl_offsets"] = hits
    # the fourth front field's own null: the same record with the length read as absent. Only the rows that read
    # it nonzero are asked, and the answer is a column so the null is reproducible from the artifact alone.
    if out["script_len"] not in ("", "0"):
        out["nolen_chain"] = chain(data, pe, block, nexp, nimp, nnames, name_index, pkg, block_from_group,
                                   no_len=True)["chain"]
    out["ctl_shift"] = int(chain(data, pe + 1, block, nexp, nimp, nnames, name_index, None, False)
                           ["chain"] == "close")
    if out["array_end"] != "":
        got2 = tail_run().parse_group(data, int(out["array_end"]) + CTL_SHIFT, block, nnames)
        out["ctl_aim"] = int(bool(got2) and got2["ok"])
    modal_end = pe + MODAL_FRONT
    count, widths, mend = read_array(data, modal_end, block, nexp, nimp)
    if count is not None:
        got3 = tail_run().parse_group(data, mend, block, nnames)
        out["ctl_modal"] = int(bool(got3) and got3["ok"])
    return out


def sweep(args):
    PACKAGE_NAMES.update(package_names(args.dump))
    bound, anchor = load_artifacts()
    by_pkg = collections.defaultdict(list)
    for key in bound:
        by_pkg[key[0]].append(key)
    rows = []
    for name in sorted(by_pkg):
        pkg = Package(os.path.join(args.dump, "System", name + ".u"))
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        payloads = class_payloads(pkg)
        tbs = text_buffer_sizes(pkg)
        nnames, nimp, nexp = len(pkg.names), len(pkg.imports), len(pkg.exports)
        for key in sorted(by_pkg[name]):
            if key[1] not in payloads:
                continue
            off, size, name_index = payloads[key[1]]
            data = pkg.data[off:off + size]
            row = measure(data, bound[key], anchor.get(key), nexp, nimp, nnames, name_index, pkg,
                          tbs.get(name_index, ""), args.block_from_group)
            row.update({"package": name, "class": key[1], "payload": size})
            rows.append({k: "" if v is None else str(v) for k, v in row.items()})
    if args.out:
        os.makedirs(args.out, exist_ok=True)
        path = os.path.join(args.out, ARTIFACT)
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=COLUMNS)
            w.writeheader()
            w.writerows({k: r.get(k, "") for k in COLUMNS} for r in rows)
        print("wrote %s: %d rows" % (path, len(rows)))
    report(rows)
    return 0


def _share(rows, key, pred=lambda v: True):
    return collections.Counter(r[key] for r in rows if r[key] != "" and pred(r[key])).most_common(8)


def report(rows=None):
    if rows is None:
        with open(os.path.join(ROOT, "inventory", ARTIFACT), newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
    total = len(rows)
    closed = [r for r in rows if r["chain"] == "close"]
    gclose = [r for r in rows if r["chain"] == "close (group end)"]
    print("located classes walked front -> array -> group: %d" % total)
    emptyb = [r for r in rows if r["chain"] == "close (empty block)"]
    print("the chain closes on the defaults block: %d (%.1f%%), on the group's own end on %d more, and on an empty "
          "block on %d: **%d of %d (%.1f%%)**"
          % (len(closed), 100.0 * len(closed) / max(1, total), len(gclose), len(emptyb),
             len(closed) + len(gclose) + len(emptyb), total,
             100.0 * (len(closed) + len(gclose) + len(emptyb)) / max(1, total)))
    print("where it stops: %s" % _share(rows, "chain"))
    print("front lengths: %s" % _share(rows, "front_len"))
    print("array counts: %s; element width pairs: %s" % (_share(rows, "count"), _share(rows, "ref_widths")))
    print("the front's name is the class's own export-name index: %d of %d"
          % (sum(int(r["name_matches"]) for r in rows if r["name_matches"] != ""), total))
    for label, pop in (("anchored rows (a head from the group)", [r for r in rows if r["head_tail"] != ""]),
                       ("head-less rows", [r for r in rows if r["head_tail"] == ""])):
        if not pop:
            continue
        c = [r for r in pop if r["chain"].startswith("close")]
        print("\n%s: %d rows, the chain closes on %d (%.1f%%); their tail verdicts %s"
              % (label, len(pop), len(c), 100.0 * len(c) / len(pop), _share(pop, "verdict_tail")))
        print("  stops: %s" % _share(pop, "chain"))
    a = [r for r in rows if r["head_tail"] != ""]
    print("\non the %d anchored rows: the walked array head equals the anchored one on %d"
          % (len(a), sum(int(r["head_match"]) for r in a if r["head_match"] != "")))
    print("  the walk's head against all heads the anchor finds (head_index): %s" % _share(a, "head_index"))
    two = [r for r in a if r["heads"] == "2"]
    print("  the %d two-head rows: the walk's head is head %s" % (len(two), _share(two, "head_index")))

    # --- the group's own end as the block start
    print("\nthe group's own end as the block start:")
    print("  rows that close on the group's end: %d; their end past the located start: %s"
          % (len(gclose), _share(gclose, "block_delta")))
    print("  the tag stream there: %s; its first tag: %s"
          % (_share(gclose, "witness_props"), _share(gclose, "witness_first")))
    print("  the located start's own first tag on those rows: %s" % _share(gclose, "block_first"))
    straddle = [r for r in rows if r["block_delta"] not in ("", "0")]
    print("  rows whose committed group at the array's end runs past the located start: %d; by how far: %s"
          % (len(straddle), _share(straddle, "block_delta")))
    print("  of them the stream at the group's end: %s (reason/tags); the located start's first tag: %s"
          % (_share(straddle, "witness_props"), _share(straddle, "block_first")))

    # --- the empty block, and the located start as an end witness
    print("\nthe empty block: a class that ships no defaults writes the stream's `None` alone")
    print("  rows that close on it: %d; the block's own length: %s; bytes after it: %s"
          % (len(emptyb), _share(emptyb, "witness_len"), _share(emptyb, "block_tail")))
    print("  how far past the located start the group's end sits: %s" % _share(emptyb, "block_delta"))
    print("  the one-tag closes, bytes after their block: %s" % _share(gclose, "block_tail"))
    pkgn = [r for r in straddle if r["block_first_pkg"] == "1"]
    print("  the located start's first tag is a package name (%s) on %d of the %d straddled rows"
          % (_share(pkgn, "block_first"), len(pkgn), len(straddle)))

    # --- the rows with no committed group at the array's end
    nog = [r for r in rows if r["chain"] == "group: no-parse"]
    print("\nthe %d rows still with no committed group at the array's end:" % len(nog))
    print("  (the forward read at the array's end closed 17 of the 27 rows the interval join refused there)")
    print("  the array's end is the located start on %d (a zero-length group no candidate can be `> block`)"
          % sum(1 for r in nog if r["array_block_gap"] == "0"))
    print("  the gap to the located start, when it is not zero: %s"
          % _share(nog, "array_block_gap", lambda v: v != "0"))
    zero = [r for r in nog if r["array_block_gap"] == "0"]
    print("  on the zero-gap rows the located start's first tag: %s; a package name on %d of %d"
          % (_share(zero, "block_first"), sum(1 for r in zero if r["block_first_pkg"] == "1"), len(zero)))

    # --- the reference's two halves
    refs = [r for r in rows if r["group_ref"] != ""]
    print("\nthe group's reference, by the half of the field the writer used: %s" % _share(refs, "group_ref_kind"))
    exp = [r for r in refs if r["group_ref_kind"] == "export"]
    print("  the %d rows carrying the export half resolve to: %s; they close as: %s"
          % (len(exp), _share(exp, "group_object"), _share(exp, "chain")))
    print("  the class's own within/super on every one of them (a `Class` export, never a property or a package)")

    # --- the located start inside the array
    past = [r for r in rows if r["array_past_block"] != ""]
    print("\nthe located start inside the array, the element walk run past it: %d rows" % len(past))
    print("  how far past it the array's end runs: %s" % _share(past, "array_past_block"))
    print("  how they close: %s" % _share(past, "chain"))
    print("  the forward group's length: %s; its reference: %s"
          % (_share(past, "past_group_len"), _share(past, "past_group_ref")))
    print("  the block at the group's end, tags: %s; bytes after it: %s"
          % (_share(past, "witness_props"), _share(past, "block_tail")))
    print("  the located start's own first tag on them: %s (a package name on %d of %d)"
          % (_share(past, "block_first"), sum(1 for r in past if r["block_first_pkg"] == "1"), len(past)))
    print("  control: a committed group %d bytes past the array's end on %d of %d"
          % (CTL_SHIFT, sum(int(r["ctl_fwd"]) for r in past if r["ctl_fwd"] != ""), len(past)))

    # --- the array's count, the payload's own capacity, and the stride identity
    print("\nthe array's count, the payload's own capacity (9 bytes per element at its narrowest), and the join:")
    big = [r for r in rows if r["count"] != "" and int(r["count"]) > 8]
    print("  rows whose count is above the old bound of 8: %d; counts: %s"
          % (len(big), _share(big, "count")))
    over = [r for r in rows if r["count"] != "" and int(r["count"]) > 512]
    print("  rows with a count over 512: %d; their counts %s" % (len(over), _share(over, "count")))
    if over:
        sl = sorted(int(r["count_slack"]) for r in over if r["count_slack"] != "")
        print("  of them the count is short of the payload's own capacity by %d to %d elements (median %d)"
              % (sl[0], sl[-1], sl[len(sl) // 2]))
    tight = sorted((int(r["count_slack"]), r["package"] + "." + r["class"]) for r in rows
                   if r["count_slack"] not in ("", None))
    if tight:
        print("  the whole corpus's slack against that capacity: %d at its tightest (%s), %d at its widest"
              % (tight[0][0], tight[0][1], tight[-1][0]))
    print("  refused on capacity: %s"
          % _share([r for r in rows if r["chain"].startswith("array: count ") and "bytes behind" in r["chain"]],
                   "chain"))
    print("  of them the group ends exactly on the located start and begins exactly at the array's end: %d"
          % sum(1 for r in big if r["block_delta"] == "0"))
    print("  their array's own length against the group's: %s"
          % collections.Counter("array %s / group %s" % (r["array_span"], r["group_span"]) for r in big).most_common(5))

    # --- the front's fourth field
    print("\nthe front's fourth field (read as a script length):")
    longf = [r for r in rows if str(r["script_len"]) not in ("", "0")]
    print("  rows that read nonzero: %d; their values: %s" % (len(longf), _share(longf, "script_len")))
    withb = [r for r in longf if str(r["tb_size"]) not in ("", "0")]
    print("  the class's own TextBuffer export holds bytes on: %d; of those the field equals that size on: %d"
          % (len(withb), sum(1 for r in withb if r["script_len"] == r["tb_size"])))
    print("  how they stop: %s" % _share(longf, "chain"))
    print("  read as absent -- the same record with the length dropped -- they stop: %s (closing %d)"
          % (_share(longf, "nolen_chain"), sum(1 for r in longf if str(r["nolen_chain"]).startswith("close"))))

    # --- the store: the field is an expanded size, so the array's head is inside its own bound
    print("\nthe script store: the field is the expanded size, and the head is inside it")
    print("  closing heads inside the field's bound: %s" % _share(longf, "store_hits"))
    print("  closing heads over the whole payload, the same rows: %s" % _share(longf, "store_wide"))
    one = [r for r in longf if r["store_hits"] == "1"]
    nos = [r for r in longf if r["store_hits"] == "0"]
    many = [r for r in longf if r["store_hits"] not in ("", "0", "1")]
    print("  the store located on %d; refused for none on %d and for two or more on %d"
          % (len(one), len(nos), len(many)))
    ratios = sorted(int(r["script_store"]) / int(r["script_len"]) for r in one)
    if ratios:
        print("  stored / declared: min **%.3f**, median **%.3f**, max **%.3f**; stored set %s"
              % (ratios[0], ratios[len(ratios) // 2], ratios[-1],
                 sorted(set(int(r["script_store"]) for r in one))))
        print("  every located store is shorter than its field: %d of %d" % (sum(1 for r in one
              if int(r["script_store"]) < int(r["script_len"])), len(one)))
    print("  how the located rows close: %s" % _share(one, "chain"))
    print("  the class flags word in front of the located head carries 0x12 on %d of %d; its values %s"
          % (sum(1 for r in one if int(r["store_flags"] or 0) & 0x12), len(one), _share(one, "store_flags")))
    print("  the rows whose head lies outside the bound (the bound is what excludes them): %d; their store_wide "
          "counts %s" % (sum(1 for r in longf if r["store_wide"] not in ("", "0") and r["store_hits"] == "0"),
                         _share(nos, "store_wide")))

    res = [r for r in rows if not r["chain"].startswith("close") and r["best_end"] != ""]
    print("\nthe %d rows the decoded front does not close, a searched end in [%d, %d] closes: %d; the end it finds "
          "against the decoded one: %s"
          % (sum(1 for r in rows if not r["chain"].startswith("close")), SEARCH_LO, SEARCH_HI, len(res),
             _share(res, "best_delta")))
    print("  closing offsets per recovered row: %s" % _share(res, "ctl_offsets"))
    print("\nthe front's residual against the anchored head (anchored head - walked front): %s"
          % _share([r for r in rows if r["slack"] != ""], "slack"))
    odd = [r for r in rows if r["slack"] not in ("", "0")]
    print("  the %d rows with one: bytes at the join: %s" % (len(odd), _share(odd, "slack_hex")))
    print("  their anchored head as an array start, count: %s; the walk's own end, count: %s"
          % (_share(odd, "head_count"), _share(odd, "count")))
    print("  the chain closes from the front's own end on %d of them: %s; the group's end past the located "
          "start: %s" % (sum(1 for r in odd if r["chain"].startswith("close")), _share(odd, "chain"),
                         _share(odd, "block_delta")))
    print("\ncontrols: one byte later closes %d; the group aimed %d bytes past the array parses on %d; "
          "the array at the modal front (%d bytes) closes the chain on %d"
          % (sum(int(r["ctl_shift"]) for r in rows), CTL_SHIFT, sum(int(r["ctl_aim"]) for r in rows),
             MODAL_FRONT, sum(int(r["ctl_modal"]) for r in rows)))
    return 0


def one(args):
    if "." in args.cls and not args.package:
        args.package, args.cls = args.cls.split(".", 1)
    PACKAGE_NAMES.update(package_names(args.dump))
    pkg = Package(os.path.join(args.dump, "System", args.package + ".u"))
    pkg.read_names()
    pkg.read_imports()
    pkg.read_exports()
    payloads = class_payloads(pkg)
    if args.cls not in payloads:
        print("%s.%s has no class payload" % (args.package, args.cls))
        return 1
    bound, anchor = load_artifacts()
    tbs = text_buffer_sizes(pkg)
    key = (args.package, args.cls)
    off, size, name_index = payloads[args.cls]
    data = pkg.data[off:off + size]
    got = measure(data, bound[key], anchor.get(key), len(pkg.exports), len(pkg.imports), len(pkg.names),
                  name_index, pkg, tbs.get(name_index, ""), args.block_from_group)
    for k in COLUMNS:
        print("%-17s %s" % (k, got.get(k, "")))
    pe = int(bound[key]["prefix_end"])
    end = pe + int(got["front_len"]) if got["front_len"] != "" else pe + MODAL_FRONT
    print("front bytes     %s" % data[pe:end].hex(" "))
    print("array bytes     %s" % data[end:end + 24].hex(" "))
    return 0


def self_check():
    """A synthetic class payload: forty-two bytes of prefix, the writer's front, a two-record array, a group."""
    def compact(v):
        if v < 0x40:
            return bytes([v])
        if v < 0x2000:
            return bytes([(v & 0x3F) | 0x40, v >> 6])
        raise ValueError(v)

    names = ["None", "Alpha", "Beta", "Gamma", "Delta"]
    names_n = len(names)
    front = compact(0) + compact(1)                        # the open compact, the FriendlyName
    front += bytes(4) + b"\xff" * 8 + (0).to_bytes(4, "little")
    front += bytes(8) + b"\xff" * 8 + b"\xff\xff" + bytes(4)
    front += (0x12).to_bytes(4, "little") + bytes(16)
    assert len(front) == 60, len(front)
    array = b"\x02" + b"\x02" + b"\x11" * 8 + b"\x83" + b"\x22" * 8
    group = b"\x02\x01\x02\x83\x03\x00"
    body = bytes(4) + front + array + group
    pe, block = 4, len(body)
    got = chain(body, pe, block, nexp=9, nimp=9, nnames=names_n, name_index=1)
    assert got["chain"] == "close", got
    assert got["name"] == 1 and got["name_matches"] == 1 and got["front_len"] == 60, got
    assert got["count"] == 2 and got["ref_widths"] == "1+1", got
    assert got["array_end"] == pe + 60 + 19 and got["group_len"] == 6, got
    assert got["script_len"] == 0 and got["stride_ok"] == 1, got
    # the chain refuses a front whose name is not the class, an out-of-table reference, and a group that does
    # not end on the block
    assert chain(body, pe, block, 9, 9, names_n, 2)["chain"] == "front: name is not the class"
    bad = bytearray(body)
    bad[pe + 60 + 10] = 0x7F
    assert chain(bytes(bad), pe, block, 9, 9, names_n, 1)["chain"].startswith("array: reference outside"), \
        chain(bytes(bad), pe, block, 9, 9, names_n, 1)
    assert chain(body, pe, block - 1, 9, 9, names_n, 1)["chain"].startswith("group"), \
        chain(body, pe, block - 1, 9, 9, names_n, 1)
    # a block start inside the group: without the second reading the chain stops, with it the group's own end is
    # offered as the block. No package is passed, so the tag stream cannot witness it -- the row says so.
    inside = chain(body, pe, block - 4, 9, 9, names_n, 1)
    assert inside["chain"].startswith("group end:"), inside
    assert inside["group_end"] == block and inside["block_delta"] == 4, inside
    assert inside["witness_props"] == "" and inside["block_first"] == "", inside
    off = chain(body, pe, block - 4, 9, 9, names_n, 1, block_from_group=False)
    assert off["chain"].startswith("group:"), off
    # an array count above the old sample bound of 512 is legal grammar, and the stride it implies is recorded
    wide5 = bytes(4) + front + b"\x58\x09" + (b"\x02" + b"\x11" * 8) * 600 + group
    got5 = chain(wide5, pe, len(wide5), 9, 9, names_n, 1)
    assert got5["chain"] == "close" and got5["count"] == 600, got5
    assert got5["stride_ok"] == 1 and got5["array_span"] == 2 + 600 * 9, got5
    # ... and a count the payload cannot hold is refused on structure, not on a constant
    short = bytes(4) + front + b"\x58\x09" + (b"\x02" + b"\x11" * 8) * 9 + group
    gots = chain(short, pe, len(short), 9, 9, names_n, 1)
    assert gots["chain"].startswith("array: count 600 over the "), gots
    # an array count above the old bound of eight is legal grammar now, and the stride it implies is recorded
    wide = bytes(4) + front + b"\x09" + (b"\x02" + b"\x11" * 8) * 9 + group
    gotw = chain(wide, pe, len(wide), 9, 9, names_n, 1)
    assert gotw["chain"] == "close" and gotw["count"] == 9, gotw
    assert gotw["array_span"] == 1 + 9 * 9 and gotw["stride_ok"] == 1, gotw
    # a class that ships no defaults: the block at the group's end is the stream's `None` alone, and it ends the
    # payload -- that closes. The same byte with one byte behind it does not, because the block has to end there.
    class StubPkg:
        def name(self, i):
            return names[i] if 0 <= i < len(names) else "?"

    stub = StubPkg()
    empty = bytes(4) + front + array + group + b"\x00"
    gotE = chain(empty, pe, len(empty) - 5, 9, 9, names_n, 1, stub)
    assert gotE["chain"] == "close (empty block)", gotE
    assert gotE["witness_props"] == 0 and gotE["witness_len"] == 1 and gotE["block_tail"] == 0, gotE
    tailed = bytes(4) + front + array + group + b"\x00\x00"
    gotT = chain(tailed, pe, len(tailed) - 6, 9, 9, names_n, 1, stub)
    assert gotT["chain"].startswith("group end:"), gotT
    assert gotT["witness_props"] == 0 and gotT["witness_len"] == 1 and gotT["block_tail"] == 1, gotT
    # the two controls: one byte later never closes, and the group aimed two bytes past never parses
    assert chain(body, pe + 1, block, 9, 9, names_n, 1)["chain"] != "close"
    aimed = tail_run().parse_group(body, pe + 60 + 19 + CTL_SHIFT, block, names_n)
    assert not aimed or not aimed["ok"]
    # the located start *inside* the array: the walk is given the payload, the group is read forward from the
    # array's end, and its own end is the block. The block is the stream's `None` here, so the row closes empty.
    inside_arr = bytes(4) + front + array + group + b"\x00"
    gotI = chain(inside_arr, pe, pe + 60 + 9, 9, 9, names_n, 1, stub)
    assert gotI["chain"] == "close (empty block)", gotI
    assert gotI["array_past_block"] == 10 and gotI["count"] == 2, gotI
    assert gotI["past_group_len"] == 6 and gotI["past_group_ref"] == -3, gotI
    assert gotI["block_delta"] == 16 and gotI["block_tail"] == 0, gotI
    assert gotI["ctl_fwd"] == 0, gotI
    # the group's reference has two halves: +3 is export 3 of nine, which is the writer's field written the other
    # way, so the forward read takes it -- and says which half it read
    loose = bytearray(inside_arr)
    loose[pe + 60 + 19 + 3] = 0x03                       # the group's reference: +3, the export half
    gotL = chain(bytes(loose), pe, pe + 60 + 9, 9, 9, names_n, 1, stub)
    assert gotL["chain"] == "close (empty block)", gotL
    assert gotL["past_group_ref"] == 3 and gotL["past_group_kind"] == "export", gotL
    assert gotL["group_ref"] == 3 and gotL["group_ref_kind"] == "export", gotL
    # ... and a reference neither table can hold is still refused, which is what the two halves buy: one byte
    # past nine exports, and one past nine imports
    for byte, kind in ((0x1E, "export-out-of-range"), (0x9D, "import-out-of-range")):
        far = bytearray(inside_arr)
        far[pe + 60 + 19 + 3] = byte
        gotF = chain(bytes(far), pe, pe + 60 + 9, 9, 9, names_n, 1, stub)
        assert gotF["chain"].startswith("array: array overruns, group ref"), gotF
        assert gotF["past_group_kind"] == kind, gotF
    # the fourth front field's null: a record whose length is six bytes longer closes with it read, and the same
    # record with the field dropped does not -- the flag bites, and the length is where the writer puts it.
    lng = front[:14] + (6).to_bytes(4, "little") + b"\xaa" * 6 + front[18:]
    lb = bytes(4) + lng + array + group + b"\x00"
    assert chain(lb, pe, pe + len(lng) + 9, 9, 9, names_n, 1, stub)["chain"] == "close (empty block)"
    assert chain(lb, pe, pe + len(lng) + 9, 9, 9, names_n, 1, stub, no_len=True)["chain"] != "close (empty block)"
    # the store: the field is the expanded size, so a record whose store is six bytes but declares ten has its
    # array's head inside the bound -- and the store's own length is then an output, not the field
    over = front[:14] + (10).to_bytes(4, "little") + b"\xaa" * 6 + front[18:]
    ob = bytes(4) + over + array + group + b"\x00"
    gotO = chain(ob, pe, pe + len(over) + 25, 9, 9, names_n, 1, stub)
    assert gotO["chain"].startswith("close"), gotO
    assert gotO["store_hits"] == 1 and gotO["store_wide"] == 1 and gotO["script_store"] == 6, gotO
    assert gotO["store_head"] == len(over) and gotO["store_flags"] == 0x12, gotO
    # and the witness bites: the same record with one `0xff` of the tail broken has no candidate at all
    broken = bytearray(ob)
    broken[pe + len(over) - FRONT_TAIL + 9] = 0x00          # `+0x88`'s second byte
    gotB = chain(bytes(broken), pe, pe + len(over) + 25, 9, 9, names_n, 1, stub)
    assert gotB["store_hits"] == 0, gotB
    # the bound fallback: a class the bound file has no row for gets its prefix from `class_prefixes.csv`
    # and its block from the closing group's `stop`; a row the bound already has is never moved, and a class
    # whose prefix or stop is empty is skipped
    bnd = {("P", "Kept"): {"package": "P", "class": "Kept", "prefix_end": "5", "block_start": "9"}}
    added = fill_bound(bnd, [{"package": "P", "class": "Kept", "prefix_end": "5", "block_start": "9"},
                             {"package": "P", "class": "New", "prefix_end": "4", "block_start": ""},
                             {"package": "P", "class": "NoStop", "prefix_end": "4", "block_start": ""},
                             {"package": "P", "class": "NoPrefix", "prefix_end": "", "block_start": ""}],
                       {("P", "New"): {"stop": "88"}, ("P", "Kept"): {"stop": "9"},
                        ("P", "NoPrefix"): {"stop": "77"}})
    assert added == 1 and bnd[("P", "Kept")]["block_start"] == "9", (added, bnd)
    assert bnd[("P", "New")] == {"package": "P", "class": "New", "prefix_end": "4", "block_start": "88"}, bnd
    assert ("P", "NoStop") not in bnd and ("P", "NoPrefix") not in bnd, bnd
    print("ok   class-record-chain: the front, array and group close on a synthetic payload; a wrong name, an "
          "out-of-table reference, an out-of-grammar count and a short block all refuse; a block inside the group "
          "closes on the group's end and says the tag stream is unwitnessed; a nine-element array closes with its "
          "stride; a six-hundred-element array -- above the old sample bound of 512 -- closes on the same stride and "
          "one the payload cannot hold refuses on capacity; a store shorter than its field is located inside the "
          "bound; a block that is the stream's None alone closes on an empty block and one with a byte behind it "
          "does not; both nulls miss; the group's reference is taken in either half and refuses one neither "
          "table can hold")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dump", default=os.environ.get("SG1_DUMP", ""))
    ap.add_argument("--sweep", action="store_true")
    ap.add_argument("-o", "--out")
    ap.add_argument("--class", dest="cls", help="one class, `Package.Class` or with --package")
    ap.add_argument("--package", default="")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--block-from-group", dest="block_from_group", action="store_true", default=True,
                    help="offer the closing group's own end as the block start (default)")
    ap.add_argument("--no-block-from-group", dest="block_from_group", action="store_false")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return self_check()
    if args.report:
        return report()
    if not args.dump:
        ap.error("--dump is required (or --check/--report)")
    if args.cls:
        if not args.package and "." not in args.cls:
            ap.error("--class needs `Package.Class` or --package")
        return one(args)
    if args.sweep:
        return sweep(args)
    ap.error("pick --sweep, --class or --report")


if __name__ == "__main__":
    sys.exit(main())
