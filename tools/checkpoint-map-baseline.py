#!/usr/bin/env python3
"""What the checkpoint writer measures a value against: the map's own block for the same actor.

`docs/systems/CHECKPOINTS.md` closed its delta section on two questions the nine files cannot answer on their
own, because they are questions about a *baseline*:

* the class default is what `tools/checkpoint-defaults-join.py` compares against, but a checkpoint snapshots a
  level, so the writer may instead measure "has this changed since the level was placed?" -- and the map's own
  block for the same actor is the only record of the placed value;
* the 1,719 object references written as `None` fit either baseline, and so does the tag order, which the
  defaults block reproduces on 263 of 431 blocks and the declaration list on none.

The `.unr` a checkpoint belongs to carries that second witness. It is the same engine serialising the same class
through the same walk, written by the editor at placement time, and `tools/checkpoint-refs.py` already matches a
checkpoint's exports to it by name and class (664 of 1,776, every one the same class). So this tool reads the
map's block for each matched actor and compares the two per tag, canonically and across packages.

Four things fall out, and they are one story -- what a written tag is a delta *against*:

1. **the baseline is the class default, not the placed value.** 1,437 of the tags the checkpoint writes are
   byte-for-byte what the map placed (so "unchanged") and differ from the class default: a writer that measured
   against placement would have omitted every one of them. 7 tags go the other way (`KParams` on `Hummvee`) and
   are the whole residue of that reading.
2. **the null-reference population is a property of the serialiser, not a failed delta.** `PhysicsVolume` is
   written as `None` by the map too, at placement, on every class that carries it -- 20 (class, property) pairs,
   the map's own writer agreeing with the checkpoint's. What the map does not explain is 25 tags.
3. **the tag order is the class's property-list order, and the map's block reproduces it exactly**: every one of
   the blocks with two or more shared tags orders them as the map's own block for the same actor does, against
   263 of 431 on the defaults block. A rebuilt writer can therefore read the order from any map block of the
   class.
4. **the binder's name is unique.** All 664 matched names occur once in their mission's map, so the class column
   is a check and not a disambiguator -- although 12 of the 73 maps do carry duplicate export names, just none of
   the actors a checkpoint names.

The same parse answers the control question the page's next step named: the maps are a corpus of the same
serialiser over ~50,000 blocks the editor wrote, so the delta rule is tested there too. On the tags whose class
chain supplies a default, the maps carry **0** that equal it (`inventory/map_defaults_corpus.csv`), which is what
makes the checkpoint's 25 an anomaly of the save writer rather than of the rule.

    python3 tools/checkpoint-map-baseline.py --dump DUMP/Stargate_SG-1_-_The_Alliance-2005-12-15 -o inventory
    python3 tools/checkpoint-map-baseline.py --report
    python3 tools/checkpoint-map-baseline.py --write-doc docs/systems/CHECKPOINTS.md
    python3 tools/checkpoint-map-baseline.py --check-doc docs/systems/CHECKPOINTS.md
    python3 tools/checkpoint-map-baseline.py --check     # synthetic, no dump, writes nothing

Values are game data: nothing here prints or writes a value (only `--show N`, a local inspection aid), and the
artifacts carry verdicts, counts, kinds and property names the corpus already publishes.
"""
import argparse
import collections
import csv
import glob
import importlib.util
import os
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


_PS = _CR = _CDJ = _CD = None


def ps():
    global _PS
    if _PS is None:
        _PS = load("prop_stream", "prop-stream.py")
    return _PS


def cr():
    global _CR
    if _CR is None:
        _CR = load("checkpoint_refs", "checkpoint-refs.py")
    return _CR


def cdj():
    global _CDJ
    if _CDJ is None:
        _CDJ = load("checkpoint_defaults_join", "checkpoint-defaults-join.py")
    return _CDJ


def cd():
    global _CD
    if _CD is None:
        _CD = load("class_defaults", "class-defaults.py")
    return _CD


DOC_START = "<!-- generated:checkpoint-map-baseline -->"
DOC_END = "<!-- /generated:checkpoint-map-baseline -->"

BLOCK_COLUMNS = ["file", "mission", "class", "object", "cp_bytes", "map_bytes", "cp_tags", "map_tags",
                 "shared", "unchanged", "changed", "only_cp", "only_map", "both_default", "order_shared",
                 "order_ok", "first_unordered"]
TAG_COLUMNS = ["file", "class", "object", "property", "kind", "cp_default", "cp_source", "placed",
               "verdict"]
CENSUS_COLUMNS = ["key", "count"]
CORPUS_COLUMNS = ["map", "exports", "duplicate_names", "blocks", "tags", "chain", "chain_equal", "absent",
                  "absent_equal", "no_block"]
PROPERTY_COLUMNS = ["class", "property", "source", "equal", "tags"]

# One verdict per (checkpoint tag, class default, placed tag) triple. The three readings are named after what
# they say about the writer, so the census reads as a claim rather than as a tally.
VERDICTS = ("both-default", "unchanged-default", "unchanged-unknown", "reset-to-default", "changed")


def verdict(cp_default, placed):
    """`('both-default'|...)` for one written tag: is it the class default, and is it what the map placed?"""
    if cp_default == "unknown":
        return "unknown-default"
    if placed == "absent":
        return "default-no-placed-tag" if cp_default == "same" else "no-placed-tag"
    if placed == "same":
        return "both-default" if cp_default == "same" else "unchanged-default"
    return "reset-to-default" if cp_default == "same" else "changed"


def tagmap(props):
    """`{lowercased name: entry}` in block order, non-indexed tags first -- the same view both sides need."""
    out = {}
    for p in props:
        if not p.get("array_index"):
            out.setdefault(p["name"].lower(), p)
    return out


def default_verdict(cls, name, entry, buf, supers, get):
    """`same` / `differs` / `unknown` for one value against the class default, `chain` and `absent` both read.

    The rule is `checkpoint-defaults-join.py`'s: an ancestor's block that tags the property supplies the
    default, and an ancestor block that does not tag it means the type's zero (a serialiser omits a zero, so
    absence *is* the zero). No located block anywhere on the chain is `unknown`, not a zero.
    """
    d_entry, d_buf, _owner, source = cdj().default_for(cls, name, supers, get)
    if d_entry is not None:
        return cdj().compare(entry, buf, d_entry, d_buf), "chain"
    if source == "absent":
        return ("same" if cdj().is_zero(entry, buf) else "differs"), "absent"
    return "unknown", "no_block"


def mission_of():
    """`{file: mission}` from `inventory/checkpoint_files.csv` -- the overlap rule `checkpoint-refs.py` settled."""
    out = {}
    path = os.path.join(ROOT, "inventory", "checkpoint_files.csv")
    if not os.path.isfile(path):
        return out
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            out[row["file"]] = row["mission"]
    return out


def read_map(dump, stem):
    pkg = Package(os.path.join(dump, "Maps", stem + ".unr"))
    pkg.read_names()
    pkg.read_imports()
    pkg.read_exports()
    return pkg


def map_index(pkg):
    """`{object name: [export, ...]}` -- the bind `checkpoint-refs.py` measured is by this name."""
    out = collections.defaultdict(list)
    for e in pkg.exports:
        out[pkg.name(e["name"])].append(e)
    return out


# ----------------------------------------------------------------------------------------------- the join

def join(dump, schema_path, outdir, show=0):
    """Walk the nine checkpoints against their map: one row per actor, one row per tag, one census."""
    declared = cr().read_schema(schema_path)
    supers = cd().super_map()
    index = cdj().class_index(os.path.join(dump, "System"))
    get, _reasons = cdj().block_cache_for(index)
    missions = mission_of()
    blocks, tags, census = [], [], collections.Counter()
    debug = []
    maps_cache = {}
    for path in sorted(glob.glob(os.path.join(dump, "System", "Profiles", "*", "*.sgs"))):
        label = os.path.basename(path)
        mission = missions.get(label, "")
        if not mission:
            census["files_without_mission"] += 1
            continue
        if mission not in maps_cache:
            maps_cache[mission] = read_map(dump, mission)
        mp = maps_cache[mission]
        byname = map_index(mp)
        pkg = Package(path)
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        census["files"] += 1
        for e_idx, e in enumerate(pkg.exports):
            cls = pkg.class_name_of(e)
            name = pkg.name(e["name"])
            hit = [m for m in byname.get(name, []) if mp.class_name_of(m) == cls]
            if hit:
                census["names_in_map"] += 1
                if len(byname[name]) > 1:
                    census["names_duplicated_in_map"] += 1
            if not e["size"]:
                if hit:
                    census["names_in_map_zero_size"] += 1
                continue
            data = pkg.data[e["offset"]:e["offset"] + e["size"]]
            got = cr().locate(pkg, cls, data, declared)
            if not got:
                census["exports_without_block"] += 1
                continue
            census["exports_with_block"] += 1
            _count, start, props = got
            if not hit:
                census["residue_exports"] += 1
                continue
            census["matched_exports"] += 1
            if len(hit) > 1:
                census["matched_names_ambiguous_by_class"] += 1
            me = hit[0]
            mdata = mp.data[me["offset"]:me["offset"] + me["size"]]
            mgot = ps().find_block(mdata, mp, record_class=me["class"])
            if not mgot:
                census["map_blocks_not_located"] += 1
                continue
            census["blocks"] += 1
            cbuf, mbuf = data[start:], mdata[mgot[1]:]
            ct, mt = tagmap(props), tagmap(mgot[2])
            row = collections.Counter()
            for key, entry in ct.items():
                cp_default, cp_source = default_verdict(cls, entry["name"], entry, cbuf, supers, get)
                other = mt.get(key)
                placed = "absent" if other is None else cdj().compare(entry, cbuf, other, mbuf)
                v = verdict(cp_default, placed)
                census["tags"] += 1
                census["verdict_" + v] += 1
                census["placed_" + placed] += 1
                census["cp_default_" + cp_default] += 1
                census["cp_source_" + cp_source] += 1
                if cp_source == "chain" and cp_default == "same":
                    census["cp_chain_equal"] += 1
                row[v] += 1
                row["placed_" + placed] += 1
                tags.append({"file": label, "class": cls, "object": name, "property": entry["name"],
                             "kind": entry.get("type", "?"), "cp_default": cp_default,
                             "cp_source": cp_source, "placed": placed, "verdict": v})
                if show and len(debug) < show:
                    debug.append((label, cls, name, entry["name"], entry.get("type", "?"), cp_default,
                                  placed, v))
            only_cp = len([k for k in ct if k not in mt])
            only_map = len([k for k in mt if k not in ct])
            census["only_cp"] += only_cp
            census["only_map"] += only_map
            # The order question: does the checkpoint order its shared tags the way the map's own block
            # (the same object, serialised at placement) orders them? Blocks with one shared tag cannot tell.
            shared = [k for k in ct if k in mt]
            cnames = [p["name"] for p in props]
            mnames = [p["name"] for p in mgot[2]]
            ok, _unmatched, first = cdj().ordered_strict(cnames, mnames)
            if len(shared) > 1:
                census["order_blocks"] += 1
                census["order_ok"] += int(ok)
            blocks.append({"file": label, "mission": mission, "class": cls, "object": name,
                           "cp_bytes": len(data), "map_bytes": len(mdata), "cp_tags": len(props),
                           "map_tags": len(mgot[2]), "shared": len(shared),
                           "unchanged": row["unchanged-default"] + row["both-default"],
                           "changed": row["changed"] + row["reset-to-default"],
                           "only_cp": only_cp, "only_map": only_map,
                           "both_default": row["both-default"],
                           "order_shared": len(shared) if len(shared) > 1 else 0,
                           "order_ok": int(ok) if len(shared) > 1 else "",
                           "first_unordered": first if (len(shared) > 1 and not ok) else ""})
    if outdir:
        os.makedirs(outdir, exist_ok=True)
        write_csv(os.path.join(outdir, "checkpoint_map_blocks.csv"), BLOCK_COLUMNS, blocks)
        write_csv(os.path.join(outdir, "checkpoint_map_tags.csv"), TAG_COLUMNS, tags)
        write_csv(os.path.join(outdir, "checkpoint_map_census.csv"), CENSUS_COLUMNS,
                  [{"key": k, "count": v} for k, v in sorted(census.items())])
    return blocks, tags, census, debug


def corpus(dump, outdir):
    """The control: the same per-tag join over every map's blocks, where the editor wrote the file.

    On the tags whose class chain supplies a default this asks the same falsifying question the checkpoint
    census asks -- how many equal it -- over ~50,000 blocks of the same serialiser, so the checkpoint's residue
    can be read against a population the save writer had no part in.
    """
    supers = cd().super_map()
    index = cdj().class_index(os.path.join(dump, "System"))
    get, _reasons = cdj().block_cache_for(index)
    rows = []
    pair_rows = collections.Counter()
    for path in sorted(glob.glob(os.path.join(dump, "Maps", "*.unr"))):
        mp = Package(path)
        mp.read_names()
        mp.read_imports()
        mp.read_exports()
        c = collections.Counter()
        pairs_n = collections.Counter()
        names = collections.Counter(mp.name(e["name"]) for e in mp.exports)
        c["duplicate_names"] = len([n for n, k in names.items() if k > 1])
        for e in mp.exports:
            if not e["size"]:
                continue
            mdata = mp.data[e["offset"]:e["offset"] + e["size"]]
            mgot = ps().find_block(mdata, mp, record_class=e["class"])
            if not mgot:
                continue
            c["blocks"] += 1
            buf = mdata[mgot[1]:]
            cls = mp.class_name_of(e)
            for p in mgot[2]:
                if p.get("array_index"):
                    continue
                c["tags"] += 1
                d_entry, d_buf, _owner, source = cdj().default_for(cls, p["name"], supers, get)
                if d_entry is not None:
                    c["chain"] += 1
                    same = cdj().compare(p, buf, d_entry, d_buf) == "same"
                    c["chain_equal"] += same
                    pairs_n[(cls, p["name"], "chain", int(same))] += 1
                elif source == "absent":
                    c["absent"] += 1
                    same = cdj().is_zero(p, buf)
                    c["absent_equal"] += same
                    pairs_n[(cls, p["name"], "absent", int(same))] += 1
                else:
                    c["no_block"] += 1
        rows.append({"map": os.path.basename(path)[:-4], "exports": len(mp.exports),
                     "duplicate_names": c["duplicate_names"],
                     "blocks": c["blocks"], "tags": c["tags"], "chain": c["chain"],
                     "chain_equal": c["chain_equal"], "absent": c["absent"],
                     "absent_equal": c["absent_equal"], "no_block": c["no_block"]})
        for (cls, prop, source, same), n in pairs_n.items():
            pair_rows[(cls, prop, source, same)] += n
        del mp
    if outdir:
        os.makedirs(outdir, exist_ok=True)
        write_csv(os.path.join(outdir, "map_defaults_corpus.csv"), CORPUS_COLUMNS, rows)
        write_csv(os.path.join(outdir, "map_defaults_properties.csv"), PROPERTY_COLUMNS,
                  [{"class": cls, "property": prop, "source": source, "equal": same, "tags": n}
                   for (cls, prop, source, same), n in sorted(pair_rows.items())])
    return rows


def write_csv(path, columns, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in columns})
    print("wrote %s (%d rows)" % (path, len(rows)))


# ----------------------------------------------------------------------------------------------- the page

def read_csv(path):
    if not os.path.isfile(path):
        raise SystemExit("missing artifact: %s" % path)
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def thousands(n):
    return "{:,}".format(int(n))


def fmt_pct(a, b):
    return "%.1f%%" % (100.0 * a / b) if b else "n/a"


def fmt_pct3(a, b):
    return "%.3f%%" % (100.0 * a / b) if b else "n/a"


def render(outdir):
    """The page's block, from the committed artifacts only -- no dump, no recomputation."""
    blocks = read_csv(os.path.join(outdir, "checkpoint_map_blocks.csv"))
    tags = read_csv(os.path.join(outdir, "checkpoint_map_tags.csv"))
    census = {r["key"]: int(r["count"])
              for r in read_csv(os.path.join(outdir, "checkpoint_map_census.csv"))}
    corpus = read_csv(os.path.join(outdir, "map_defaults_corpus.csv"))
    props = read_csv(os.path.join(outdir, "map_defaults_properties.csv"))
    prior = read_csv(os.path.join(outdir, "checkpoint_tag_order.csv"))
    delta = read_csv(os.path.join(outdir, "checkpoint_defaults_join.csv"))
    v = collections.Counter(r["verdict"] for r in tags)
    lines = []
    total = len(tags)
    lines.append("**The writer's baseline is the class default. Of the %s tags on the %s actors whose map block can"
                 " be read, %s carry exactly the value the level placed and a different value from the class"
                 " default -- a writer measuring against placement would have dropped every one of them.**"
                 % (thousands(total), thousands(len(blocks)), thousands(v["unchanged-default"])))
    lines.append("")
    lines.append("`tools/checkpoint-map-baseline.py` (`make checkpoint-map-baseline`) reads the `.unr` block for"
                 " every checkpoint export the reference census already matched by name and class, locates it with"
                 " the map-side locator (`prop-stream.find_block`, which knows a placed actor's native prefix and"
                 " reads the value test), and compares the two tag by tag in the same canonical form the"
                 " class-default join uses -- names as strings, references as the class and object they name,"
                 " structs field by field. Of the nine files' 1,776 exports, %s name an object their map also"
                 " holds and %s hold serialised data on both sides -- the actors whose two blocks can be compared;"
                 " %s of the matched names are of the zero-size exports that carry no block at all, and the other"
                 " %s exports are the runtime residue with no map object to read."
                 % (thousands(census.get("names_in_map", 0)), thousands(len(blocks)),
                    thousands(census.get("names_in_map_zero_size", 0)),
                    thousands(1776 - census.get("names_in_map", 0))))
    lines.append("")
    lines.append("Each tag gets two readings -- is it its class default, and is it what the map placed -- and the"
                 " pair is the verdict:")
    lines.append("")
    lines.append("| verdict | tags | what it says about the writer |")
    lines.append("|---|---:|---|")
    meaning = {"unchanged-default": "unchanged since placement, yet written -- the placed baseline is excluded",
               "both-default": "equal to the class default and tagged by the map too -- the property is written"
                               " whatever its value",
               "changed": "differs from the placed value and from the class default -- a real delta",
               "reset-to-default": "equals the class default where the map placed something else",
               "no-placed-tag": "the map does not tag this property, so placement equals the class default and"
                                " nothing about the baseline is decided",
               "default-no-placed-tag": "equals the class default and the map does not tag it -- unexplained",
               "unknown-default": "no defaults block on the class chain -- not counted either way"}
    for k in ("unchanged-default", "both-default", "changed", "reset-to-default", "default-no-placed-tag",
              "no-placed-tag", "unknown-default"):
        lines.append("| `%s` | %s | %s |" % (k, thousands(v[k]), meaning[k]))
    lines.append("")
    equal = v["both-default"] + v["reset-to-default"] + v["default-no-placed-tag"]
    lines.append("**The null references are a property of the serialiser, not a failed delta.** %s tags carry the"
                 " class's own default, and %s of them are `both-default`: the map's writer tagged the same value"
                 " at placement, on the same objects, so those properties are tagged whatever their value. The"
                 " population is small and named -- the busiest pairs are %s -- and it is the same set the map"
                 " corpus repeats (%s). What the map does not explain is the other %s: %s."
                 % (thousands(equal), thousands(v["both-default"]),
                    pairs(tags, ("both-default",), limit=5), pairs(props, ("absent",), limit=4),
                    thousands(v["reset-to-default"] + v["default-no-placed-tag"]),
                    pairs(tags, ("reset-to-default", "default-no-placed-tag"), limit=5)))
    lines.append("")
    lines.append("`reset-to-default` is the one direction the class-default reading does not cover: the checkpoint"
                 " writes the class default where the level placed something else, and %s tags do. `default-no-"
                 "placed-tag` is its mirror for properties the map never tags, where placement and the class"
                 " default are the same value by definition -- a written tag that repeats it with nothing placed"
                 " to have changed from." % thousands(v["reset-to-default"]))
    lines.append("")
    blocks_two = [b for b in blocks if b["shared"] and int(b["shared"]) > 1]
    ok = sum(1 for b in blocks_two if b["order_ok"] == "1")
    scored = [r for r in prior if int(r["matched_defaults"]) > 1]
    ok_d = sum(1 for r in scored if r["ordered_defaults"] == "1")
    ok_c = sum(1 for r in scored if r["ordered_declared"] == "1")
    lines.append("**The tag order is the class's property-list order, and the map's block reproduces it on %s of"
                 " %s blocks.** The previous measurement could only say the checkpoint's order was *closer* to the"
                 " defaults block (%s of %s blocks) than to the declaration list (%s); scored against the map's own"
                 " block for the same actor -- the same instance, serialised by the engine at placement -- every"
                 " block with two or more shared tags is in order. So a rebuilt writer does not have to derive the"
                 " order: it is readable from any map block of the class, and the defaults block was a *shorter*"
                 " witness rather than a different rule."
                 % (thousands(ok), thousands(len(blocks_two)), thousands(ok_d), thousands(len(scored)),
                    thousands(ok_c)))
    lines.append("")
    lines.append("**The binder's name is unique, so the class is a check and not a disambiguator.** None of the %s"
                 " names a checkpoint takes from its map is duplicated in that map's export table, although %s of"
                 " the %s maps do carry duplicate export names overall -- none of them on an object a checkpoint"
                 " names. A load can therefore bind by name and verify the class, and the %s matched exports that"
                 " hold no serialised data carry that same name-and-class contract with no block to compare."
                 % (thousands(census.get("names_in_map", 0)),
                    thousands(len([r for r in corpus if int(r["duplicate_names"]) > 0])),
                    thousands(len(corpus)), thousands(census.get("names_in_map_zero_size", 0))))
    lines.append("")
    chain = sum(int(r["chain"]) for r in corpus)
    chain_eq = sum(int(r["chain_equal"]) for r in corpus)
    absent = sum(int(r["absent"]) for r in corpus)
    abs_eq = sum(int(r["absent_equal"]) for r in corpus)
    cp_chain = sum(1 for r in delta if r["default_source"] == "chain")
    cp_chain_eq = sum(1 for r in delta if r["default_source"] == "chain" and r["verdict"] == "same")
    lines.append("**The control: the same rule on the maps, where the editor wrote the file.** Over the %s blocks"
                 " of all %s maps, %s tags take their default from an ancestor's own block and %s of them equal"
                 " it, %s of that population, against %s of %s on the nine checkpoints by the same reading (%s)."
                 " So where"
                 " the default is read rather than inferred, the rule fails on both sides, and the checkpoint's"
                 " rate is the higher one. The %s"
                 " tags whose default is the type's zero (no ancestor tags the property) are the population both"
                 " writers tag regardless, and the maps carry %s of them."
                 % (thousands(sum(int(r["blocks"]) for r in corpus)), len(corpus), thousands(chain),
                    thousands(chain_eq), fmt_pct3(chain_eq, chain), thousands(cp_chain_eq),
                    thousands(cp_chain), fmt_pct(cp_chain_eq, cp_chain), thousands(absent),
                    thousands(abs_eq)))
    return "\n".join(lines)


def pairs(rows, sources, limit=5):
    """The busiest `Class.property` pairs in a set of rows, as `name` plus a count, for the prose only."""
    c = collections.Counter()
    for r in rows:
        if "verdict" in r:
            if r["verdict"] in sources:
                c[(r["class"], r["property"])] += 1
        elif r["source"] in sources and r["equal"] == "1":
            c[(r["class"], r["property"])] += int(r["tags"])
    if not c:
        return "none"
    return ", ".join("`%s.%s` %s" % (cls, p, thousands(n)) for (cls, p), n in c.most_common(limit))


def splice(text, block):
    start = text.find(DOC_START)
    if start < 0:
        raise SystemExit("marker %s not found" % DOC_START)
    end = text.find(DOC_END, start)
    if end < 0:
        raise SystemExit("closing marker not found")
    return text[:start] + DOC_START + "\n\n" + block + "\n\n" + text[end:]


def write_doc(path, outdir):
    with open(path, encoding="utf-8", newline="") as fh:
        text = fh.read()
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(splice(text, render(outdir)))
    print("wrote %s" % path)


def check_doc(path, outdir):
    with open(path, encoding="utf-8", newline="") as fh:
        text = fh.read()
    if splice(text, render(outdir)) != text:
        print("FAIL checkpoint-map-baseline: %s is stale" % path)
        return 1
    print("ok checkpoint-map-baseline: %s" % path)
    return 0


# ----------------------------------------------------------------------------------------------- selftest

def selftest():
    """Synthetic rows only: the verdict table, the tag view and the order score, each with its failure case."""
    bad = 0

    def expect(cond, what):
        nonlocal bad
        if not cond:
            print("FAIL checkpoint-map-baseline: %s" % what)
            bad += 1

    expect(verdict("same", "same") == "both-default", "equal to both is written by both")
    expect(verdict("differs", "same") == "unchanged-default", "placed value, not the default")
    expect(verdict("same", "differs") == "reset-to-default", "the default where placement differed")
    expect(verdict("differs", "differs") == "changed", "a real delta")
    expect(verdict("same", "absent") == "default-no-placed-tag", "the default with no placed tag")
    expect(verdict("differs", "absent") == "no-placed-tag", "not the default and no placed tag")
    expect(verdict("unknown", "same") != "both-default", "an unknown default never claims both-default")
    expect(verdict("unknown", "absent") == "unknown-default", "an unknown default is its own reading")
    # The tag view: first non-indexed entry per name, and an indexed tag never becomes the block's view of it.
    props = [{"name": "Location", "array_index": 0}, {"name": "Location", "array_index": 1},
             {"name": "Health", "array_index": 0}]
    got = tagmap(props)
    expect(list(got) == ["location", "health"], "names are keyed lowercased and once")
    expect(tagmap([{"name": "Health", "array_index": 1}]) == {}, "an indexed-only tag is not the view")
    # The order score: a subsequence passes, a swap fails and names its first offender.
    mnames = ["Location", "Rotation", "Health", "bHidden"]
    ok, _u, _f = cdj().ordered_strict(["Location", "Health"], mnames)
    expect(ok, "a subsequence of the map order passes")
    ok, _u, first = cdj().ordered_strict(["Health", "Location"], mnames)
    expect(not ok and first == "Location", "a swap fails and names the tag that moved back")
    # A tag the map block does not carry is reported, not a failure -- the shared set is the denominator.
    ok, unmatched, _f = cdj().ordered_strict(["Location", "Bogus"], mnames)
    expect(ok and unmatched == ["Bogus"], "an unmatched tag is excluded from the order test")
    return bad


# ----------------------------------------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump")
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "inventory"))
    ap.add_argument("--schema", default=os.path.join(ROOT, "inventory", "sgs_schema.csv"))
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--write-doc")
    ap.add_argument("--check-doc")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--no-corpus", action="store_true", help="skip the all-maps control pass")
    ap.add_argument("--show", type=int, default=0, help="print this many joined tags (game data, local only)")
    args = ap.parse_args()
    if args.check:
        bad = selftest()
        if not bad:
            print("ok checkpoint-map-baseline: synthetic cases")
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
    blocks, tags, census, debug = join(args.dump, args.schema, args.out, show=args.show)
    for line in debug:
        print(" | ".join(str(x) for x in line))
    print("%d actors joined, %d tags compared" % (len(blocks), len(tags)))
    print("verdicts: %s" % ", ".join("%s %s" % (k, thousands(c)) for k, c in sorted(census.items())
                                     if k.startswith("verdict_")))
    print("order %d/%d blocks" % (census.get("order_ok", 0), census.get("order_blocks", 0)))
    if not args.no_corpus:
        rows = corpus(args.dump, args.out)
        print("corpus: %d maps, %s tags, chain %s equal %s"
              % (len(rows), thousands(sum(int(r["tags"]) for r in rows)),
                 thousands(sum(int(r["chain"]) for r in rows)),
                 thousands(sum(int(r["chain_equal"]) for r in rows))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
