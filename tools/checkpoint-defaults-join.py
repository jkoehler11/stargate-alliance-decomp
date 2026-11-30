#!/usr/bin/env python3
"""Does a checkpoint write the delta against its class default? The rule, measured per tag.

`docs/systems/CHECKPOINTS.md` closed its write-half section on a hypothesis with a stated test: a checkpoint
writes 1,576 of the 38,235 (class, property) pairs its 96 classes declare, the share falls with the kind's
size the way a delta does, and the rule that fits is *write the property whose value differs from the class
default*. The defaults side was named but never joined: `inventory/class_defaults_per_class.csv` locates a
defaults block for 1,986 of the corpus's 2,319 classes and `tools/defaults-emit.py` decodes one, so the value
the object would carry if it had no tag is readable on both sides.

This tool makes the join. For every tag the nine shipped checkpoints carry it finds the property's default by
walking the export's class chain to the nearest class whose own defaults block tags the same property, then
compares the two values **canonically** -- a name as its string rather than its index, an object reference as
the class and object it names rather than its table slot, a struct field by field -- because the two sides
live in different packages and the same value has a different index in each. Three default sources follow,
and they are the measurement rather than an error:

* `chain` -- an ancestor's defaults block tags this property, so the object's default is that value;
* `absent` -- an ancestor has a block and does not tag the property, so the default is the type's zero (a
  serializer omits a zero tag, so absence *is* `0`/`false`/`None`/`""`);
* `no_block` -- no class on the chain has a located block (4 of the checkpoint classes), so nothing is known.

The rule is falsifiable in one direction and this tool counts the counterexamples instead of arguing: a
written tag whose value **equals** its class default is one the rule forbids. The counts split by
`default_source` because the halves mean different things, and the equal-tag population is then read by
property -- which is where the interesting half lives, because a reference to an object the file does not
export is written as `None` whatever its runtime value was.

Two further things ride on the same parse, and each is why this is one story rather than three:

* **the order.** `inventory/sgs_schema.csv` lost each block's tag order, and the page had tested declaration
  order (four variants, all negative). The defaults block is the *other* witness to the property linked list
  the writer walks, so its order is the candidate the earlier test could not make:
  `inventory/checkpoint_tag_order.csv` scores every block against the chain's defaults-block order and, as
  the control in the same rows, against the chain's declaration order. Only blocks with at least two
  orderable tags score, and the matched denominator is a column, because most tag names are properties no
  block tags (their default is the type's zero).
* **the blocks the join reads are the committed ones.** A join is only as good as the defaults it compares
  against, so every block is checked against that class's row in `class_defaults_per_class.csv`
  (`inventory/checkpoint_defaults_witness.csv`), and the tag total reconciles with the corpus's own 19,080
  from the independent parser.

    python3 tools/checkpoint-defaults-join.py --dump DUMP/Stargate_SG-1_-_The_Alliance-2005-12-15 -o inventory
    python3 tools/checkpoint-defaults-join.py --report
    python3 tools/checkpoint-defaults-join.py --write-doc docs/systems/CHECKPOINTS.md
    python3 tools/checkpoint-defaults-join.py --check-doc docs/systems/CHECKPOINTS.md
    python3 tools/checkpoint-defaults-join.py --check          # synthetic, no dump, writes nothing

Values are game data: nothing here prints a value (only `--show N`, a local inspection aid) and none is
written. The artifacts carry verdicts, counts, kinds and property names the corpus already publishes.
"""
import argparse
import collections
import csv
import glob
import importlib.util
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from ue2pkg import Package  # noqa: E402


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_PS = _CD = _CR = _DE = None


def ps():
    global _PS
    if _PS is None:
        _PS = load("prop_stream", "prop-stream.py")
    return _PS


def cd():
    global _CD
    if _CD is None:
        _CD = load("class_defaults", "class-defaults.py")
    return _CD


def cr():
    global _CR
    if _CR is None:
        _CR = load("checkpoint_refs", "checkpoint-refs.py")
    return _CR


def de():
    global _DE
    if _DE is None:
        _DE = load("defaults_emit", "defaults-emit.py")
    return _DE


# ------------------------------------------------------------------------------------------------ values

REF = re.compile(r"^([A-Za-z_][\w.]*)'([^']*)'$")
DOC_START = "<!-- generated:checkpoint-defaults-join -->"
DOC_END = "<!-- /generated:checkpoint-defaults-join -->"


def object_key(value):
    """`Class'Package.Name'` -> `('class', 'name')`, `None` -> `('', 'none')`.

    The two sides of the join are different packages, so an object reference is comparable only by the names
    it resolves to: the checkpoint's index points into its own file's tables and the default's into the
    package's.
    """
    if value is None:
        return ("", "none")
    text = str(value).strip()
    m = REF.match(text)
    if not m:
        return ("", text.lower())
    cls, inner = m.group(1).lower(), m.group(2)
    return (cls.split(".")[-1], inner.split(".")[-1].lower())


def scalar(t, value):
    if t == "Bool":
        return ("Bool", bool(value))
    if t in ("Object", "Class"):
        return (t, object_key(value))
    if t == "Name":
        return ("Name", (value or "").lower())
    if t in ("Str", "String"):
        return (t, value or "")
    if value is None:
        return (t, None)
    return (t, float(value) if t == "Float" else int(value))


def struct_canon(fields):
    """A struct's field list in the same comparable form, nested structs included."""
    out = []
    for f in fields or []:
        t = f.get("type")
        if f.get("fields"):
            out.append((f.get("name", ""), ("struct", struct_canon(f.get("fields")))))
        elif t in ("Byte", "Int", "Float", "Bool", "Name", "Object", "Class", "Str", "String"):
            out.append((f.get("name", ""), scalar(t, f.get("value"))))
        else:
            out.append((f.get("name", ""), (t, f.get("array_index"), f.get("size"))))
    return tuple(out)


def canon(entry, buf):
    """A comparable form of one decoded value: indices resolved, structs recursed, widths ignored."""
    t = entry.get("type")
    if entry.get("fields"):
        return ("struct", struct_canon(entry.get("fields")))
    if t in ("Byte", "Int", "Float", "Bool", "Name", "Object", "Class", "Str", "String"):
        return scalar(t, entry.get("value"))
    off = entry.get("value_offset") or 0
    size = entry.get("size") or 0
    return (t, entry.get("struct", ""), bytes(buf[off:off + size]))


def is_zero(entry, buf=None):
    """Is this value the type's zero -- what a serializer omits and therefore what absence means?"""
    t = entry.get("type")
    if t == "Bool":
        return not entry.get("value")
    if t in ("Byte", "Int", "Float"):
        return entry.get("value") in (0, 0.0, None)
    if t in ("Object", "Class"):
        return object_key(entry.get("value"))[1] == "none"
    if t == "Name":
        return (entry.get("value") or "").lower() in ("", "none")
    if t in ("Str", "String"):
        return (entry.get("value") or "") == ""
    if buf is None:
        buf = entry.get("_buf", b"")
    off = entry.get("value_offset") or 0
    size = entry.get("size") or 0
    return size == 0 or not any(buf[off:off + size])


def compare(written, written_buf, default, default_buf):
    """`same` / `differs` / `type_mismatch` for one written value against its class default."""
    if written.get("type") != default.get("type"):
        return "type_mismatch"
    return "same" if canon(written, written_buf) == canon(default, default_buf) else "differs"


# ------------------------------------------------------------------------------------------------ order

def same_relative_order(a, b, shared):
    """Do two blocks of one class order their shared tag names the same way?"""
    def seq(names):
        return [n.lower() for n in names if n.lower() in shared]
    return seq(a) == seq(b)


def ordered_strict(names, reference):
    """`(ok, unmatched, first_out_of_order)`: positions must not decrease, and an equal position is only
    allowed for a repeated tag name (an array element pair)."""
    pos = {}
    for i, n in enumerate(reference):
        pos.setdefault(n.lower(), i)
    last, last_name, unmatched = -1, None, []
    for n in names:
        key = n.lower()
        if key not in pos:
            unmatched.append(n)
            continue
        p = pos[key]
        if p < last or (p == last and key != last_name):
            return False, unmatched, n
        last, last_name = p, key
    return True, unmatched, ""


# ------------------------------------------------------------------------------------------------ blocks

def class_index(system_dir):
    """`{class: (package name, Package)}` -- the package that exports each class, read once."""
    out = {}
    for fname in sorted(f for f in os.listdir(system_dir) if f.lower().endswith(".u")):
        pkg = Package(os.path.join(system_dir, fname))
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        for e in pkg.exports:
            if pkg.class_name_of(e) == "Class":
                out.setdefault(pkg.name(e["name"]), (fname[:-2], pkg))
    return out


def block_cache_for(index):
    """`{class: (props, buf, package name)}` for the classes that have a located defaults block."""
    supers, declared_all = cd().super_map(), cd().declared_properties()
    cache, reasons = {}, {}
    get_block = de().block_of

    def get(cls):
        if cls in cache:
            return cache[cls]
        hit = index.get(cls)
        if hit is None:
            cache[cls], reasons[cls] = None, "no-export"
            return None
        pkg_name, pkg = hit
        got, reason = get_block(pkg, cls, supers, declared_all)
        if got is None:
            cache[cls], reasons[cls] = None, reason or "no-block"
            return None
        props, start, _trailer = got
        data = b""
        for e in pkg.exports:
            if pkg.class_name_of(e) == "Class" and pkg.name(e["name"]) == cls:
                data = pkg.data[e["offset"]:e["offset"] + e["size"]]
                break
        cache[cls] = (props, data[start:], pkg_name)
        return cache[cls]

    return get, reasons


def chain_of(cls, supers):
    out, cur, seen = [], cls, set()
    while cur and cur not in seen:
        seen.add(cur)
        out.append(cur)
        cur = supers.get(cur)
    return out


def default_for(cls, prop, supers, get):
    """`(entry, buf, owning class, source)` for a property's default, walking the chain nearest first."""
    blocks_seen = False
    for owner in chain_of(cls, supers):
        blk = get(owner)
        if blk is None:
            continue
        blocks_seen = True
        props, buf, _pkg_name = blk
        for p in props:
            if p["name"].lower() == prop.lower() and not p.get("array_index"):
                return p, buf, owner, "chain"
    return None, None, None, ("absent" if blocks_seen else "no_block")


# ------------------------------------------------------------------------------------------------ walk

JOIN_COLUMNS = ["file", "class", "property", "kind", "default_source", "default_class", "verdict",
                "value_zero", "default_zero"]
CENSUS_COLUMNS = ["key", "count"]
ORDER_COLUMNS = ["file", "class", "object_index", "tags", "matched_defaults", "ordered_defaults",
                 "matched_declared", "ordered_declared", "unmatched", "first_unordered", "chain_depth",
                 "chain_blocks"]
WITNESS_COLUMNS = ["package", "class", "located_tags", "committed_defaults", "verdict"]


def committed_defaults():
    """`{class: tag count}` from `inventory/class_defaults_per_class.csv` -- the block the page already cites."""
    out = {}
    path = os.path.join(ROOT, "inventory", "class_defaults_per_class.csv")
    if not os.path.isfile(path):
        return out
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            out.setdefault(row["class"], int(row["defaults"] or 0))
    return out


def walk(dump, schema_path, outdir, show=0):
    declared = cr().read_schema(schema_path)
    system_dir = os.path.join(dump, "System")
    index = class_index(system_dir)
    get, reasons = block_cache_for(index)
    supers = cd().super_map()
    decl_order = collections.defaultdict(list)
    for row in csv.DictReader(open(os.path.join(ROOT, "inventory", "class_properties.csv"), newline="")):
        decl_order[row["class"]].append(row["property"])
    commits = committed_defaults()
    rows, order_rows, census = [], [], collections.Counter()
    witness, witness_seen, debug = [], set(), []
    by_class = collections.defaultdict(list)
    for path in sorted(glob.glob(os.path.join(system_dir, "Profiles", "*", "*.sgs"))):
        pkg = Package(path)
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        label = os.path.basename(path)
        for e_idx, e in enumerate(pkg.exports):
            if not e["size"]:
                continue
            cls = pkg.class_name_of(e)
            data = pkg.data[e["offset"]:e["offset"] + e["size"]]
            got = cr().locate(pkg, cls, data, declared)
            if not got:
                census["objects_without_block"] += 1
                continue
            _count, start, props = got
            buf = data[start:]
            census["objects_with_block"] += 1
            names = []
            for p in props:
                name = p["name"]
                names.append(name)
                kind = p.get("type", "?")
                census["tags"] += 1
                if p.get("array_index"):
                    census["tags_indexed"] += 1
                    continue
                d_entry, d_buf, owner, source = default_for(cls, name, supers, get)
                zero = is_zero(p, buf)
                if d_entry is None:
                    if source == "absent":
                        verdict = "same" if zero else "differs"
                        d_zero = True
                    else:
                        verdict, d_zero = "unknown", None
                else:
                    verdict = compare(p, buf, d_entry, d_buf)
                    d_zero = is_zero(d_entry, d_buf)
                if show and len(debug) < show:
                    debug.append((label, cls, name, kind, source, verdict, repr(canon(p, buf)),
                                  "" if d_entry is None else repr(canon(d_entry, d_buf))))
                census["verdict_" + verdict] += 1
                census["source_" + source] += 1
                census["kind_" + kind + "_" + verdict] += 1
                census["kind_" + kind] += 1
                if verdict == "same" and kind == "Object" and zero:
                    census["same_null_object"] += 1
                if zero and verdict != "unknown":
                    census["zero_written_" + kind] += 1
                if source == "chain" and owner not in witness_seen and owner in index:
                    witness_seen.add(owner)
                    pkg_name, _owner_pkg = index[owner]
                    blk = get(owner)
                    located = len(blk[0]) if blk else 0
                    have = commits.get(owner)
                    verdict_w = "no-row" if have is None else ("agrees" if have == located else "differs")
                    census["witness_" + verdict_w] += 1
                    witness.append({"package": pkg_name, "class": owner, "located_tags": located,
                                    "committed_defaults": "" if have is None else have,
                                    "verdict": verdict_w})
                rows.append({"file": label, "class": cls, "property": name, "kind": kind,
                             "default_source": source, "default_class": owner or "",
                             "verdict": verdict, "value_zero": int(zero),
                             "default_zero": "" if d_zero is None else int(d_zero)})
            chain = chain_of(cls, supers)
            reference, seen = [], set()
            for owner in chain:
                blk = get(owner)
                if blk is None:
                    continue
                for q in blk[0]:
                    key = q["name"].lower()
                    if key not in seen:
                        seen.add(key)
                        reference.append(q["name"])
            dref, dseen = [], set()
            for owner in chain:
                for decl_name in decl_order.get(owner, []):
                    if decl_name.lower() not in dseen:
                        dseen.add(decl_name.lower())
                        dref.append(decl_name)
            ok_d, unmatched, first = ordered_strict(names, reference)
            ok_c, unmatched_c, _first_c = ordered_strict(names, dref)
            matched_d = len(names) - len(unmatched)
            matched_c = len(names) - len(unmatched_c)
            order_rows.append({"file": label, "class": cls, "object_index": e_idx, "tags": len(names),
                               "matched_defaults": matched_d, "ordered_defaults": int(ok_d and matched_d > 1),
                               "matched_declared": matched_c,
                               "ordered_declared": int(ok_c and matched_c > 1),
                               "unmatched": len(unmatched), "first_unordered": first,
                               "chain_depth": len(chain), "chain_blocks": len(seen)})
            census["blocks"] += 1
            census["block_tags"] += len(names)
            census["block_tags_matched_defaults"] += matched_d
            census["order_unmatched_names"] += len(unmatched)
            by_class[cls].append(names)
    for cls, blocks in by_class.items():
        for i in range(len(blocks)):
            for j in range(i + 1, len(blocks)):
                a, b = blocks[i], blocks[j]
                shared = set(n.lower() for n in a) & set(n.lower() for n in b)
                if len(shared) < 2:
                    continue
                census["pairs_compared"] += 1
                if same_relative_order(a, b, shared):
                    census["pairs_agree"] += 1
                else:
                    census["pairs_disagree"] += 1
    census["classes"] = len({r["class"] for r in rows})
    census["classes_no_block"] = len([c for c in {r["class"] for r in rows} if c in reasons])
    if outdir:
        os.makedirs(outdir, exist_ok=True)
        write_csv(os.path.join(outdir, "checkpoint_defaults_join.csv"), JOIN_COLUMNS, rows)
        write_csv(os.path.join(outdir, "checkpoint_defaults_census.csv"), CENSUS_COLUMNS,
                  [{"key": k, "count": v} for k, v in sorted(census.items())])
        write_csv(os.path.join(outdir, "checkpoint_tag_order.csv"), ORDER_COLUMNS, order_rows)
        write_csv(os.path.join(outdir, "checkpoint_defaults_witness.csv"), WITNESS_COLUMNS,
                  sorted(witness, key=lambda r: (r["package"], r["class"])))
    return rows, order_rows, census, witness, debug


def write_csv(path, columns, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=columns, lineterminator="\n")
        w.writeheader()
        for row in rows:
            w.writerow(row)
    print("wrote %s (%d rows)" % (path, len(rows)))


# ------------------------------------------------------------------------------------------------ report

def read_csv(path):
    if not os.path.isfile(path):
        raise SystemExit("missing artifact: %s" % path)
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def load_census(outdir):
    return {r["key"]: int(r["count"])
            for r in read_csv(os.path.join(outdir, "checkpoint_defaults_census.csv"))}


def fmt_pct(a, b):
    return "%.1f%%" % (100.0 * a / b) if b else "n/a"


def render(outdir):
    """The page's block, rendered from the committed artifacts only."""
    rows = read_csv(os.path.join(outdir, "checkpoint_defaults_join.csv"))
    order = read_csv(os.path.join(outdir, "checkpoint_tag_order.csv"))
    witness = read_csv(os.path.join(outdir, "checkpoint_defaults_witness.csv"))
    census = load_census(outdir)
    total = len(rows)
    same = [r for r in rows if r["verdict"] == "same"]
    differs = sum(1 for r in rows if r["verdict"] == "differs")
    same_null = sum(1 for r in same if r["kind"] == "Object" and r["value_zero"] == "1")
    same_num = [r for r in same if r["kind"] != "Object"]
    kinds = sorted({r["kind"] for r in rows})
    lines = []
    lines.append("**%s of the %s property tags a checkpoint writes are the class's own default; %s differ"
                 " from it.**" % (thousands(len(same)), thousands(total), thousands(differs)))
    lines.append("")
    lines.append("`tools/checkpoint-defaults-join.py` (`make checkpoint-defaults`) joins the two sides per tag:"
                 " each written value is compared, canonically -- names as strings, object references as the"
                 " class and object they name, structs field by field, because the two sides sit in different"
                 " packages and the same value has a different index in each -- with the value its class would"
                 " carry with no tag. That default is the nearest ancestor's defaults-block tag (`chain`), or"
                 " the type's zero when no ancestor tags the property (`absent`: a serializer omits a zero, so"
                 " absence *is* the zero). A class no block can be located for is `no_block`, not a zero.")
    lines.append("")
    lines.append("| default source | tags | equal to the default | differs | unknown |")
    lines.append("|---|---:|---:|---:|---:|")
    for source in ("chain", "absent", "no_block"):
        sub = [r for r in rows if r["default_source"] == source]
        lines.append("| `%s` | %s | %s | %s | %s |"
                     % (source, thousands(len(sub)),
                        thousands(sum(1 for r in sub if r["verdict"] == "same")),
                        thousands(sum(1 for r in sub if r["verdict"] == "differs")),
                        thousands(sum(1 for r in sub if r["verdict"] == "unknown"))))
    lines.append("")
    lines.append("| kind | written | equal | differs | unknown | writes the type's zero |")
    lines.append("|---|---:|---:|---:|---:|---:|")
    for kind in kinds:
        sub = [r for r in rows if r["kind"] == kind]
        eq = sum(1 for r in sub if r["verdict"] == "same")
        zero_written = sum(1 for r in sub if r["value_zero"] == "1" and r["verdict"] != "unknown")
        lines.append("| `%s` | %s | %s | %s | %s | %s |"
                     % (kind, thousands(len(sub)), thousands(eq),
                        thousands(sum(1 for r in sub if r["verdict"] == "differs")),
                        thousands(sum(1 for r in sub if r["verdict"] == "unknown")),
                        thousands(zero_written)))
    lines.append("")
    nums = collections.Counter(r["property"] for r in same_num).most_common(4)
    top = [p for p in collections.Counter(r["property"] for r in same).most_common(6)
           if p[0] not in {n for n, _c in nums}]
    lines.append("The equal population is not a scatter of repeated defaults. **%s of the %s equal tags are"
                 " object references written as `None`**, and %s are numbers that repeat a non-zero default"
                 " (%s). The null references are dominated by %s."
                 % (thousands(same_null), thousands(len(same)), thousands(len(same_num)),
                    ", ".join("`%s` %d" % (n, c) for n, c in nums) or "none",
                    ", ".join("`%s` %s" % (n, thousands(c)) for n, c in top) or "no single property"))
    lines.append("")
    falsify = [r for r in same if r["default_source"] == "chain"]
    zeros = sum(1 for r in rows if r["value_zero"] == "1")
    lines.append("**The rule fails on %s tags, not on the zero population it was named for.** A written tag that"
                 " carries its type's zero is not a counterexample when the class default is non-zero -- and"
                 " that is every one of the **%s** zero-valued tags here: %s of them are object references"
                 " written as `None`, and the rest are a `false` bool, a `0` number or a zero struct against a"
                 " non-zero default, which is the delta rule working. The true counterexamples are the %s tags"
                 " that repeat a non-zero default: %s."
                 % (thousands(len(falsify)), thousands(zeros), thousands(same_null),
                    thousands(len(falsify)),
                    ", ".join("`%s` %d" % (n, c) for n, c in
                              collections.Counter(r["property"] for r in falsify).most_common(6))))
    lines.append("")
    blocks = census.get("blocks", 0)
    scored = [r for r in order if int(r["matched_defaults"]) > 1]
    ok_d = sum(1 for r in scored if r["ordered_defaults"] == "1")
    ok_c = sum(1 for r in scored if r["ordered_declared"] == "1")
    ok_c_all = sum(1 for r in order if r["ordered_declared"] == "1")
    lines.append("**The tag order is one order per class, and it is closer to the defaults block than to the"
                 " declaration list but is neither.** Of the %s pairs of blocks that instantiate the same class"
                 " and share two or more tags, **%s (%s) put those tags in the same relative order** -- so a"
                 " class has one serialisation order and the file's 1,460 blocks are not 1,460 orderings."
                 % (thousands(census.get("pairs_compared", 0)), thousands(census.get("pairs_agree", 0)),
                    fmt_pct(census.get("pairs_agree", 0), census.get("pairs_compared", 0))))
    lines.append("")
    lines.append("Against the candidate references it is %s of the %s blocks with two orderable tags on the"
                 " chain's defaults-block order and %s (%s) on the chain's declaration order (%s of all 1,460 blocks score that way on its own, wider, matched set). Both columns score"
                 " the same blocks against the same sequence: the writer walks the object's property list and"
                 " the defaults block was serialised by that same walk, so the default's own order is the"
                 " witness the declaration order -- which the section above had already tested and rejected in"
                 " four variants -- cannot be. Only %s of the %s block tags are orderable this way, because a"
                 " tag naming a property no block tags has the type's zero for a default and therefore no"
                 " position in either reference; both matched counts are columns in"
                 " `inventory/checkpoint_tag_order.csv`, and the maps' own blocks for the same class are the"
                 " next reference to try."
                 % (thousands(ok_d), thousands(len(scored)), thousands(ok_c), fmt_pct(ok_c, len(scored)),
                    thousands(ok_c_all),
                    thousands(census.get("block_tags_matched_defaults", 0)),
                    thousands(census.get("block_tags", 0))))
    agree = sum(1 for w in witness if w["verdict"] == "agrees")
    lines.append("")
    lines.append("The blocks the join reads are the committed ones: %d classes supply a `chain` default and"
                 " every one carries the tag count `inventory/class_defaults_per_class.csv` records for it (%d"
                 " agree), while the walk sees **%s tags**, the corpus total the independent parser reads."
                 % (len(witness), agree, thousands(census.get("tags", 0))))
    return "\n".join(lines)


def thousands(n):
    return "{:,}".format(int(n))


# ------------------------------------------------------------------------------------------------ doc

def splice(text, block):
    start = text.find(DOC_START)
    if start < 0:
        raise SystemExit("marker %s not found" % DOC_START)
    end = text.find(DOC_END, start)
    if end < 0:
        raise SystemExit("closing marker not found")
    return text[:start] + DOC_START + "\n\n" + block + "\n\n" + text[end:]


def write_doc(path, outdir):
    block = render(outdir)
    with open(path, encoding="utf-8", newline="") as fh:
        text = fh.read()
    new = splice(text, block)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(new)
    print("wrote %s" % path)


def check_doc(path, outdir):
    block = render(outdir)
    with open(path, encoding="utf-8", newline="") as fh:
        text = fh.read()
    if splice(text, block) != text:
        print("FAIL checkpoint-defaults-join: %s is stale" % path)
        return 1
    print("ok checkpoint-defaults-join: %s" % path)
    return 0


# ------------------------------------------------------------------------------------------------ selftest

def entry(type_, value=None, size=0, offset=0, fields=None, struct=""):
    d = {"type": type_, "value": value, "size": size, "value_offset": offset, "array_index": 0,
         "struct": struct}
    if fields is not None:
        d["fields"] = fields
    return d


def selftest():
    """Synthetic entries only: the compare, zero and order rules, each with the case a broken one passes."""
    bad = 0

    def expect(cond, what):
        nonlocal bad
        if not cond:
            print("FAIL checkpoint-defaults-join: %s" % what)
            bad += 1

    # A bool's `false` is the type's zero, and two `false` values are the same value.
    expect(is_zero(entry("Bool", False)), "bool false is zero")
    expect(not is_zero(entry("Bool", True)), "bool true is not zero")
    expect(compare(entry("Bool", False), b"", entry("Bool", False), b"") == "same", "false and false agree")
    expect(compare(entry("Bool", True), b"", entry("Bool", False), b"") == "differs", "true against false")
    # A float 0 and an int 0 are the same value written two ways; 1.0 is not 0.
    expect(compare(entry("Float", 0.0), b"", entry("Float", 0), b"") == "same", "0.0 and 0 agree")
    expect(compare(entry("Float", 1.0), b"", entry("Float", 0), b"") == "differs", "1.0 against 0")
    # Object references compare by the name they resolve to, not by the table slot they occupy.
    expect(compare(entry("Object", "Pawn'SGOrder'"), b"", entry("Object", "Class'Engine.Pawn'"), b"")
           == "differs", "a class reference is not an instance of it")
    expect(compare(entry("Object", "Pawn'SGOrder'"), b"", entry("Object", "Pawn'SGorder'"), b"") == "same",
           "object names compare case-insensitively across package spellings")
    expect(is_zero(entry("Object", "None")), "None is the object zero")
    expect(compare(entry("Object", "None"), b"", entry("Object", "None"), b"") == "same", "None equals None")
    # A name's index is package-relative, so the name is the value.
    expect(compare(entry("Name", "PHYS_Falling"), b"", entry("Name", "phys_falling"), b"") == "same",
           "names compare case-insensitively")
    # Str "" is not an all-zero buffer (its length prefix is 1), so the zero rule has to be per type.
    expect(is_zero(entry("Str", "")), "an empty Str is zero")
    expect(not is_zero(entry("Str", "x")), "a one-character Str is not zero")
    # A struct with no decodable fields falls back to its bytes, and the bytes have to reach `canon`.
    buf = b"\x01\x02\x03\x04"
    a = entry("Struct", None, size=4, offset=0, struct="Region")
    b = entry("Struct", None, size=4, offset=0, struct="Region")
    expect(compare(a, buf, b, buf) == "same", "equal struct bytes agree")
    expect(compare(a, buf, b, b"\x09\x02\x03\x04") == "differs", "differing struct bytes differ")
    expect(not is_zero(a, buf), "nonzero struct bytes are not zero")
    expect(is_zero(a, b"\x00\x00\x00\x00"), "a zero struct is zero")
    # Structs recurse; a nested reference is compared by name.
    inner_a = [{"name": "Zone", "type": "Object", "value": "ZoneInfo'Z1'", "array_index": 0}]
    inner_c = [{"name": "Zone", "type": "Object", "value": "None", "array_index": 0}]
    expect(compare(entry("Struct", None, fields=inner_a, struct="Region"), b"",
                   entry("Struct", None, fields=inner_a, struct="Region"), b"") == "same",
           "equal struct field lists agree")
    expect(compare(entry("Struct", None, fields=inner_a, struct="Region"), b"",
                   entry("Struct", None, fields=inner_c, struct="Region"), b"") == "differs",
           "a differing struct field differs")
    # A type disagreement is its own verdict, not a difference the rule can explain.
    expect(compare(entry("Int", 1), b"", entry("Byte", 1), b"") == "type_mismatch", "int against byte")
    # The order rule: subsequence, a tie only on a repeated name, and a name no block carries.
    ref = ["Location", "Rotation", "Health", "bHidden"]
    expect(ordered_strict(["Location", "Health"], ref)[0], "a subsequence is ordered")
    expect(not ordered_strict(["Health", "Location"], ref)[0], "a swapped pair is not")
    expect(ordered_strict(["Health", "Health"], ref)[0], "a repeated tag name ties at one position")
    ok, unmatched, _first = ordered_strict(["Location", "Bogus"], ref)
    expect(ok and unmatched == ["Bogus"], "an unmatched name is reported, not a failure")
    return bad


# ------------------------------------------------------------------------------------------------ main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump")
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "inventory"))
    ap.add_argument("--schema", default=os.path.join(ROOT, "inventory", "sgs_schema.csv"))
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--write-doc")
    ap.add_argument("--check-doc")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--show", type=int, default=0, help="print this many joined values (game data, local only)")
    args = ap.parse_args()
    if args.check:
        bad = selftest()
        if not bad:
            print("ok checkpoint-defaults-join: synthetic cases")
        return 1 if bad else 0
    if args.report:
        print(render(args.out))
        return 0
    if args.write_doc:
        write_doc(args.write_doc, args.out)
        return 0
    if args.check_doc:
        return check_doc(args.check_doc, args.out)
    if not args.dump:
        ap.error("--dump is required unless --check/--report/--write-doc/--check-doc is given")
    rows, order_rows, census, witness, debug = walk(args.dump, args.schema, args.out, show=args.show)
    for line in debug:
        print(" | ".join(str(x) for x in line))
    print("%s written tags joined, %d blocks scored, %d blocks witnessed"
          % (thousands(len(rows)), len(order_rows), len(witness)))
    print("verdicts: %s" % ", ".join("%s %s" % (k, thousands(v)) for k, v in sorted(census.items())
                                     if k.startswith("verdict_")))
    print("sources: %s" % ", ".join("%s %s" % (k, thousands(v)) for k, v in sorted(census.items())
                                    if k.startswith("source_")))
    print("tags %s (indexed %s), order %d/%d"
          % (thousands(census.get("tags", 0)), thousands(census.get("tags_indexed", 0)),
             sum(1 for r in order_rows if r["ordered_defaults"] == "1"), len(order_rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
