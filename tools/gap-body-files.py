#!/usr/bin/env python3
"""What a body says about the file it was compiled in, and the channel the gap heads do not carry.

`docs/UNKNOWNS.md`'s U40 ends on a name for 1,249 bodies the function map has no row for, and the
naming half of the interface population ends on the same thing: an interface's own name is the name of
a body, and a body nothing names cannot name the interface it implements. The map itself derives its
`<Module>_<File>` names from the build's `__FILE__` assert paths, so the question a per-body read has
to answer is whether a body *holds* that reference.

Three channels, read at the body instead of at the map's name:

  * **`assert`** -- a code site holding the address of one of the image's assert-path strings
    (`alienbrainWork\\Stargate-sg1\\Game\\GameXBOX\\<Module>\\Src\\<File>.cpp`). This is the reference
    the map's own `<Module>_<File>` names are built from, so on the map's population it is a control:
    a body's name and the path it references have to be the same file.
  * **`string`** -- a code site holding the address of any printable string in the image (a UTF-16 run
    of six characters or more, or a narrow run of eight). A body that pushes `invalid stencil op` is a
    D3DDrv body whatever else is unknown about it.
  * **`callee`** -- the `<Module>_<File>` tokens of the map bodies a body calls through a direct
    `E8 rel32`. This places a body in a module and never names it (that channel is already measured in
    `tools/class-interface-behaviour.py`), and an `E8` byte inside another instruction's displacement
    can encode a false call, so the instruction-boundary read below is the control it is scored against.

The first two channels are read **twice**: once as a 4-byte-aligned dword in the image, which is how a
pointer in a table looks, and once as the *operand of the instruction that carries it*, which is what a
`push 0x4e1aa8` or a `mov edi,0x4e1aa8` is whether or not its own address is aligned. The operand read is
the one the verdicts use (`objdump` decodes the instruction, so a value inside another instruction's
bytes is not a reference); the aligned read is kept beside it as the control, and a `Class::Method`
literal -- UE2's log and assert text names the method that emitted it -- is read from the same operands
as a name the body states about itself.

Both ends are in one artifact: the 1,249 gap-head bodies U40 decodes, and a `census` row carrying the
control's counts, which is what lets the page be rebuilt from the committed CSV with no dump.

    SG1_DUMP=$HOME/nfs/sg1-dump python3 tools/gap-body-files.py \\
        --xbe "$SG1_DUMP/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory
    python3 tools/gap-body-files.py --report
    python3 tools/gap-body-files.py --write-doc docs/systems/CLASS_REGISTRATION.md
    python3 tools/gap-body-files.py --check-doc docs/systems/CLASS_REGISTRATION.md
    python3 tools/gap-body-files.py --check        # synthetic, no dump, writes nothing

Addresses, file names, string heads and counts only; no package or image content is written.
"""
import argparse
import bisect
import collections
import csv
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile

import source_labels

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

SYMBOLS = os.path.join(ROOT, "symbols", "xbox_functions.csv")
HEADS = os.path.join(ROOT, "inventory", "gap_heads.csv")
REP = os.path.join(ROOT, "inventory", "class_interface_rep_bodies.csv")
OUT = os.path.join(ROOT, "inventory", "gap_body_files.csv")
DOC = os.path.join(ROOT, "docs", "systems", "CLASS_REGISTRATION.md")
DOC_A = ("<!-- generated:gap-body-files -->", "<!-- /generated:gap-body-files -->")

BODY = ("body_va", "size", "assert_file", "assert_sites", "string_sites", "string_head", "string_aligned",
        "callee_file", "callee_files", "callee_insn", "literal_file", "literal_kind", "method_token", "verdict")
CENSUS = ("heads", "bodies", "islands", "unclosed", "with_assert", "with_string", "with_callee", "silent",
          "with_literal_src", "with_literal_inc", "map_literal_src", "map_literal_src_agree",
          "map_literal_inc", "map_literal_inc_agree",
          "rep_heads", "rep_bodies", "rep_islands", "rep_assert", "rep_string", "rep_callee", "map_bodies", "map_assert",
          "map_string", "map_callee", "name_pairs", "name_agree", "name_other", "name_wrong", "multi_files",
          "with_assert_any", "with_string_aligned", "string_both", "string_operand_only", "string_aligned_only",
          "map_string_aligned", "map_assert_any", "map_assert_operand", "callee_byte_only", "callee_insn_only",
          "with_method", "method_ambiguous", "map_method", "map_method_agree", "map_method_other",
          "with_literal_file", "map_literal_file", "map_literal_agree", "map_literal_other")
WIDE = re.compile(rb"(?:[ -~]\x00){6,}")
NARROW = re.compile(rb"[ -~]{8,}")
TOKEN = re.compile(r"^([A-Za-z][A-Za-z0-9]*)_([A-Za-z0-9_]+)$")
# An objdump listing line: `  4d1aa8:\t68 a8 1a 4e 00     \tpush   0x4e1aa8`.
OBJ_LINE = re.compile(r"^\s*([0-9a-f]+):\t([0-9a-f ]+?)\s*\t(.*)$")
# A 32-bit value an instruction carries as an operand. `-0x...` is a frame offset, never a VA.
IMM_VA = re.compile(r"(?<!-)0x([0-9a-f]{5,8})\b")
# A build path inside a literal: the assert text often carries the file *and* the expression in one
# string (`..\\..\\Core\\Inc\\FFileManagerXbox.h | InPos<=Size`), where the reference points at the
# combined literal and not at the path's own first byte.
SRC_IN_LITERAL = re.compile(r"([A-Za-z][A-Za-z0-9_]*)[\\/](Src|Inc)[\\/]([A-Za-z0-9_]+)\.(?:cpp|hpp|cxx|h)")
# UE2's log and assert text names the method that emitted it: `FMallocError::Init`, `CPlayer::Tick`.
METHOD = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(?:::[A-Za-z_~][A-Za-z0-9_]*)+$")
MAX_HEAD = 40


def read_csv(path):
    if not path or not os.path.isfile(path):
        return []
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def load_symbols(path):
    names, sizes = {}, {}
    for row in read_csv(path):
        try:
            va = int(row["address"], 16)
        except (KeyError, ValueError):
            continue
        names[va] = row.get("name") or ""
        try:
            sizes[va] = int(row.get("size") or 0)
        except ValueError:
            sizes[va] = 0
    return names, sizes


def load_heads(path):
    """{head_va: (size, verdict)} for every gap head the census lists, sized or not.

    A head the rule could not close has no size of its own, so it can never be a body this read
    visits -- but dropping it here is what made the artifact's `heads` count disagree with the
    census it joins (2,398 rows against 2,476 heads) and its `unclosed` column unobservable.
    """
    out = {}
    for row in read_csv(path):
        try:
            va = int(row["head_va"], 16)
            size = int(row.get("size") or 0)
        except (KeyError, ValueError):
            continue
        if row.get("verdict"):
            out[va] = (size, row["verdict"])
    return out


class Bodies:
    """Body extents (map rows and decoded gap heads) and the body a site falls inside."""

    def __init__(self, extents):
        self.extents = dict(extents)
        self.starts = sorted(self.extents)

    def at(self, va):
        i = bisect.bisect_right(self.starts, va) - 1
        if i < 0:
            return None
        start = self.starts[i]
        return start if start <= va < start + self.extents[start] else None


def name_token(name, modules):
    """`<Module>_<File>` -> (module, file) when the prefix is one of the build's modules."""
    m = TOKEN.match(name or "")
    if not m:
        return None
    module = m.group(1)
    for known in modules:
        if module.lower() == known.lower():
            return known, m.group(2)
    return None


def e8_targets(blob, va):
    """{target_va: [site_vas]} for every `E8 rel32` in `blob`; the caller decides which targets count.

    The range is deliberately not bounded here: a call leaves its own body, and a rule that kept only
    targets inside it would answer zero calls by construction.
    """
    out = collections.defaultdict(list)
    for i in range(len(blob) - 4):
        if blob[i] != 0xE8:
            continue
        disp = int.from_bytes(blob[i + 1:i + 5], "little", signed=True)
        out[va + i + 5 + disp].append(va + i)
    return out


def strings_of(image):
    """{string_va: text} for every printable run in the image, wide runs first."""
    out = {}
    for s in image.sections:
        blob = image.data[s.foff:s.foff + min(s.fsize, s.vsize)]
        for m in WIDE.finditer(blob):
            try:
                text = m.group().decode("utf-16-le")
            except UnicodeDecodeError:
                continue
            out.setdefault(s.va + m.start(), text)
        for m in NARROW.finditer(blob):
            out.setdefault(s.va + m.start(), m.group().decode("latin-1"))
    return out


def dword_sites(image, starts):
    """[(site_va, string_va)] for every 4-aligned dword in the image that names a string start."""
    out = []
    for s in image.sections:
        blob = image.data[s.foff:s.foff + min(s.fsize, s.vsize)]
        n = len(blob) - 3
        for i in range(0, n, 4):
            v = int.from_bytes(blob[i:i + 4], "little")
            if v in starts:
                out.append((s.va + i, v))
    return out



def objdump_bin():
    """The independent decoder, refused loudly rather than silently answering zero references."""
    exe = shutil.which("objdump")
    if not exe:
        sys.exit("gap-body-files: objdump not found (the operand read needs binutils)")
    return exe


def sweep(image, indices):
    """{instruction_va: (length, text)} from one linear objdump sweep of the given sections.

    A linear sweep decodes from a section's own start, so an `E8` byte or a dword that sits inside
    another instruction's operand does not exist here -- that is the difference between this read and
    the byte scans it controls. A `.byte` line is a place the sweep lost alignment and is dropped, so
    a body's absence from this map is `unread` rather than "no reference".
    """
    exe = objdump_bin()
    out = {}
    for s in image.sections:
        if s.index not in indices:
            continue
        blob = image.data[s.foff:s.foff + min(s.fsize, s.vsize)]
        with tempfile.NamedTemporaryFile(delete=False, suffix=".bin") as fh:
            fh.write(blob)
            path = fh.name
        try:
            listing = subprocess.run([exe, "-D", "-b", "binary", "-m", "i386", "-M", "intel",
                                      "--adjust-vma=0x%x" % s.va, path],
                                     capture_output=True, text=True, check=False).stdout
        finally:
            os.unlink(path)
        for line in listing.splitlines():
            m = OBJ_LINE.match(line)
            if not m or ".byte" in m.group(3):
                continue
            out[int(m.group(1), 16)] = (len(m.group(2).split()), m.group(3))
    return out


def operands(text):
    """The 32-bit values one instruction carries as operands (a `-0x...` frame offset is not a VA)."""
    return [int(v, 16) for v in IMM_VA.findall(text)]


def read_insns(insns, bmap, string_set, assert_set, names):
    """The assert, string and callee channels at instruction boundaries.

    Returns ({body: [(site, value)] per channel}, {body: [(site, target)]} for a direct call into a
    body the map names). A value is bucketed by the instruction that carries it, so a site inside
    another instruction's operand is invisible by construction.
    """
    hits = collections.defaultdict(list)
    callee = collections.defaultdict(list)
    for va in sorted(insns):
        body = bmap.at(va)
        if body is None:
            continue
        text = insns[va][1]
        if text.startswith("call "):
            tok = text.split()[1].rstrip(",")
            if re.fullmatch(r"0x[0-9a-f]+", tok):
                target = int(tok, 16)
                if names.get(target):
                    callee[body].append((va, target))
        for value in operands(text):
            if value in assert_set:
                hits[(body, "assert")].append((va, value))
            elif value in string_set:
                hits[(body, "string")].append((va, value))
    return hits, callee


def assert_refs(image):
    """{string_va: (module, file)} for the image's assert paths, plus {string_va: path}."""
    by_va, paths = {}, {}
    for path, info in image.assert_paths().items():
        mods = sorted(m for m in info["modules"] if m)
        module = mods[0] if mods else "?"
        stem = os.path.basename(path).rsplit(".", 1)[0]
        by_va[info["va"]] = (module, stem)
        paths[info["va"]] = path
    return by_va, paths


def bucket(sites, bodies):
    """{(body_start, channel): [(site, value)]} -- sites with no owner are dropped."""
    out = collections.defaultdict(list)
    for site, value, channel in sites:
        owner = bodies.at(site)
        if owner is not None:
            out[(owner, channel)].append((site, value))
    return out


def measure(image, names, sizes, heads, modules):
    """The whole read: every body's extent, the three channels, and the control's counts."""
    extents = {va: n for va, n in sizes.items() if n}
    for va, (n, _) in heads.items():
        if n:
            extents.setdefault(va, n)
    labels = source_labels.restore(names)
    bmap = Bodies(extents)
    gap = {va: n for va, (n, verdict) in heads.items() if verdict == "body"}

    a_by_va, _ = assert_refs(image)
    strings = strings_of(image)

    # The aligned read: every 4-byte dword in the image that names a string start, kept as the control
    # the operand read is measured against.
    aligned = collections.defaultdict(set)
    for site, sva in dword_sites(image, strings):
        body = bmap.at(site)
        if body is not None:
            aligned[body].add(sva)
    assert_any = collections.defaultdict(set)
    for sva in a_by_va:                      # the assert channel, by the map's own string index
        for site in image.xrefs_to(sva):
            body = bmap.at(site)
            if body is not None:
                assert_any[body].add(sva)

    # The operand read: the same channels from the instruction that carries the value, plus a direct
    # call at an instruction boundary and the `Class::Method` literal a body logs about itself.
    want = set()
    for va in extents:
        sec = image.section_for(va)
        if sec is not None:
            want.add(sec.index)
    insns = sweep(image, want)
    hits, callee_insn = read_insns(insns, bmap, set(strings), set(a_by_va), names)
    callee_byte = collections.defaultdict(list)
    for va, n in extents.items():
        blob = image.read_va(va, n)
        if len(blob) < 5:
            continue
        for target, callers in e8_targets(blob, va).items():
            if target in names and names[target]:
                for site in callers:
                    callee_byte[va].append(target)
    callee = callee_insn

    rows = []
    method_of = {}
    for va in sorted(heads):
        size, verdict_head = heads[va]
        if not size:
            continue
        files = [a_by_va[sva] for _, sva in hits.get((va, "assert"), [])]
        assert_set = sorted({f"{m}/{f}" for m, f in files})
        strs = [strings[sva] for _, sva in hits.get((va, "string"), [])]
        literal_files = sorted({f"{m}_{f}" for s in strs for m, _, f in SRC_IN_LITERAL.findall(s)})
        literal_kinds = sorted({kind for s in strs for _, kind, _ in SRC_IN_LITERAL.findall(s)})
        found = sorted({s for s in strs if METHOD.match(s)})
        method = found[0] if len(found) == 1 else ""
        method_of[va] = (len(found), method)
        tokens = []
        for _, target in callee.get(va, []):
            tok = name_token(labels[target], modules)
            if tok and f"{tok[0]}_{tok[1]}" not in tokens:
                tokens.append(f"{tok[0]}_{tok[1]}")
        head = " | ".join(t.replace("|", "/")[:MAX_HEAD] for t in strs[:2])
        verdict = ("assert-file" if assert_set else
                   "literal-file" if literal_files else
                   "method" if method else
                   "string" if strs else
                   "callee-file" if tokens else "silent")
        if verdict_head != "body":
            verdict = verdict_head
        rows.append({"body_va": f"{va:#010x}", "size": str(size),
                     "assert_file": " ".join(assert_set),
                     "assert_sites": " ".join(f"{site:#010x}" for site, _ in hits.get((va, "assert"), [])),
                     "string_sites": str(len(strs)), "string_head": head,
                     "string_aligned": str(len(aligned.get(va, ()))),
                     "callee_file": tokens[0] if len(tokens) == 1 else "",
                     "callee_files": " ".join(tokens[:3]),
                     "callee_insn": str(len({t for _, t in callee.get(va, [])})),
                     "literal_file": " ".join(literal_files[:2]),
                     "literal_kind": "both" if len(literal_kinds) > 1 else
                                     (literal_kinds[0].lower() if literal_kinds else ""),
                     "method_token": method, "verdict": verdict})

    def count(pop, channel):
        return sum(1 for va in pop if hits.get((va, channel)))

    map_bodies = {va: n for va, n in sizes.items() if n}
    island = {va for va, (_, v) in heads.items() if v == "island"}
    census = {
        "heads": len(heads),
        "bodies": len(gap),
        "islands": len(island),
        "unclosed": sum(1 for va, (n, v) in heads.items() if v not in ("body", "island")),
        "with_assert": count(gap, "assert"),
        "with_string": count(gap, "string"),
        "with_callee": sum(1 for va in gap if callee.get(va)),
        "silent": sum(1 for r in rows if r["verdict"] == "silent"),
        "map_bodies": len(map_bodies),
        "map_assert": count(map_bodies, "assert"),
        "map_string": count(map_bodies, "string"),
        "map_callee": sum(1 for va in map_bodies if callee.get(va)),
        "multi_files": sum(1 for r in rows if " " in r["assert_file"]),
        "with_assert_any": sum(1 for va in gap if assert_any.get(va)),
        "with_string_aligned": sum(1 for va in gap if aligned.get(va)),
        "string_both": sum(1 for va in gap if aligned.get(va) and hits.get((va, "string"))),
        "string_operand_only": sum(1 for va in gap if hits.get((va, "string")) and not aligned.get(va)),
        "string_aligned_only": sum(1 for va in gap if aligned.get(va) and not hits.get((va, "string"))),
        "map_string_aligned": sum(1 for va in map_bodies if aligned.get(va)),
        "map_assert_any": sum(1 for va in map_bodies if assert_any.get(va)),
        "map_assert_operand": count(map_bodies, "assert"),
        "callee_byte_only": sum(1 for va in gap if callee_byte.get(va) and not callee.get(va)),
        "callee_insn_only": sum(1 for va in gap if callee.get(va) and not callee_byte.get(va)),
        "with_literal_file": sum(1 for r in rows
                                 if r["verdict"] == "literal-file"),
        "with_method": sum(1 for va in gap if method_of.get(va, (0, ""))[1]),
        "method_ambiguous": sum(1 for va in gap if method_of.get(va, (0, ""))[0] > 1),
    }
    pairs = agree = other = wrong = 0
    for va in map_bodies:
        tok = name_token(labels.get(va, ""), modules)
        if not tok:
            continue
        got = {f for _, sva in hits.get((va, "assert"), [])
               for m, f in [a_by_va[sva]]}
        pairs += 1
        if tok[1] in got:
            agree += 1
        elif got:
            wrong += 1
        else:
            other += 1
    census.update({"name_pairs": pairs, "name_agree": agree, "name_other": other, "name_wrong": wrong})
    # The method literal's control: a map body that logs `Class::Method` should carry a name that holds
    # one of the token's own parts -- and a name it does not hold is the channel's failure rate.
    m_named = m_agree = 0
    for va in map_bodies:
        name = names.get(va) or ""
        if not name:
            continue
        got = sorted({strings[s] for _, s in hits.get((va, "string"), []) if METHOD.match(strings[s])})
        if not got:
            continue
        m_named += 1
        if any(part and part in name for part in got[0].split("::")):
            m_agree += 1
    census.update({"map_method": m_named, "map_method_agree": m_agree,
                   "map_method_other": m_named - m_agree})
    # The literal path's control: a `<Module>_<File>` body that pushes a build path should push its own
    # file, and a body that pushes another file's is the channel's failure rate.
    # The control splits on the kind of path, because the two kinds are not the same claim: a `Src\\*.cpp`
    # path is the translation unit that was compiled, an `Inc\\*.h` path is a header the code was inlined
    # from or asserted through, and only the first is a name.
    l_named = l_agree = 0
    src_named = src_agree = inc_named = inc_agree = 0
    for va in map_bodies:
        name = names.get(va) or ""
        if not name:
            continue
        got = collections.defaultdict(set)
        for _, s in hits.get((va, "string"), []):
            for m, kind, f in SRC_IN_LITERAL.findall(strings[s]):
                got[f].add(kind)
        if not got:
            continue
        l_named += 1
        if any(f in name for f in got):
            l_agree += 1
        for f, kinds in got.items():
            if "Src" in kinds:
                src_named += 1
                src_agree += 1 if f in name else 0
            if "Inc" in kinds:
                inc_named += 1
                inc_agree += 1 if f in name else 0
    census.update({"map_literal_file": l_named, "map_literal_agree": l_agree,
                   "map_literal_other": l_named - l_agree,
                   "map_literal_src": src_named, "map_literal_src_agree": src_agree,
                   "map_literal_inc": inc_named, "map_literal_inc_agree": inc_agree})
    census["with_literal_src"] = sum(1 for r in rows if "src" in (r["literal_kind"] or ""))
    census["with_literal_inc"] = sum(1 for r in rows if "inc" in (r["literal_kind"] or ""))
    rep = {int(r["body_va"], 16) for r in read_csv(REP)
           if r.get("kind") == "gap" and r.get("body_va")}
    rep_body = rep & set(gap)
    census["rep_heads"] = len(rep)
    census["rep_bodies"] = len(rep_body)
    census["rep_islands"] = len(rep & island)
    census["rep_assert"] = sum(1 for va in rep_body if hits.get((va, "assert")))
    census["rep_string"] = sum(1 for va in rep_body if hits.get((va, "string")))
    census["rep_callee"] = sum(1 for va in rep_body if callee.get(va))
    print(f"{len(rows)} gap-head rows; {census['with_assert']} assert, {census['with_string']} string "
          f"({census['with_string_aligned']} at an aligned dword), {census['with_callee']} callee, "
          f"{census['with_method']} method literal, {census['silent']} silent; "
          f"map control {census['map_assert']} assert / {census['map_string']} string "
          f"({census['map_string_aligned']} aligned) / {census['map_method_agree']} of {census['map_method']} "
          f"method literals named, of {census['map_bodies']}; name agreement {agree} of {pairs}")
    return rows, census


def write_artifact(rows, census, path):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=BODY + CENSUS)
        w.writeheader()
        w.writerows(rows)
        row = {k: "" for k in BODY + CENSUS}
        row["verdict"] = "census"
        for key, value in census.items():
            row[key] = str(value)
        w.writerow(row)


def read_artifact(path):
    rows = read_csv(path)
    census = {}
    out = []
    for r in rows:
        if r.get("verdict") == "census":
            for key in CENSUS:
                if r.get(key) not in (None, ""):
                    census[key] = int(r[key])
        else:
            out.append({k: r.get(k) or "" for k in BODY})
    return out, census


def render(rows, census):
    hits = [r for r in rows if r["verdict"] not in ("silent", "island") and r["verdict"] != "island"
            and not r["verdict"].startswith("no")]
    hits.sort(key=lambda r: (r["verdict"] not in ("assert-file", "method"), -int(r["string_sites"] or 0),
                              r["body_va"]))
    lines = ["| gap head | size | names | the reference |", "|---|---|---|---|"]
    for r in hits[:60]:
        what = r["method_token"] or r["assert_file"] or r["string_head"] or r["callee_files"]
        how = ("assert path at " + " ".join(r["assert_sites"].split())) if r["assert_file"] else (
            f"`Class::Method` literal among {r['string_sites']} string site(s)" if r["method_token"] else (
                f"{r['string_sites']} string site(s)" if r["string_head"] else "a call into a named body"))
        lines.append(f"| `{r['body_va']}` | {r['size']} | {what} | {how} |")
    if len(hits) > 60:
        lines.append(f"| ... | | {len(hits) - 60} more | |")
    lines.append("")
    named = [r for r in rows if r["method_token"]]
    if named:
        lines.append("| gap head | size | the method it names itself by | the literal it pushes |")
        lines.append("|---|---|---|---|")
        for r in named[:40]:
            lines.append(f"| `{r['body_va']}` | {r['size']} | `{r['method_token']}` | {r['string_head']} |")
        if len(named) > 40:
            lines.append(f"| ... | | {len(named) - 40} more | |")
        lines.append("")
    lines.append(
        f"**{census['heads']} heads decode as {census['bodies']} bodies and {census['islands']} islands; of the "
        f"bodies {census['with_assert']} hold an assert path, {census['with_string']} a printable string and "
        f"{census['with_callee']} a call into a body the map names, and {census['silent']} hold none of the "
        f"three. The other {census['unclosed']} heads the census lists hold no extent at all -- {census['unclosed']} "
        f"of the {census['heads']} -- so a per-body read can never visit them.**")
    lines.append("")
    lines.append(
        f"**Control: {census['map_assert']} of the map's {census['map_bodies']} bodies hold an assert site, and "
        f"{census['name_agree']} of the {census['name_pairs']} `<Module>_<File>` bodies carry the file their own "
        f"name is built from, {census['name_wrong']} carry a different one and {census['name_other']} reference no "
        f"assert path at all -- so the name is that reference read one level out.**")
    lines.append("")
    lines.append(
        f"**The read is at instruction boundaries, and the alignment the old one assumed cost it most of its "
        f"names.** An operand is the value the instruction carries whether or not its own address is 4-aligned, "
        f"so the string channel reads **{census['map_string']}** of the map's {census['map_bodies']} bodies against "
        f"**{census['map_string_aligned']}** from a 4-aligned dword scan ({census['map_method']} of those bodies "
        f"also log a `Class::Method` literal, and {census['map_method_agree']} of them carry a name that holds one "
        f"of its parts). On the gap population the same read is **{census['with_string']} bodies against "
        f"{census['with_string_aligned']}**: {census['string_both']} both, {census['string_operand_only']} only at "
        f"an instruction and {census['string_aligned_only']} only at an aligned dword -- an aligned dword no "
        f"instruction owns is a data word inside code, not a reference. The assert channel is unchanged "
        f"({census['map_assert_any']} of the map's bodies by any offset, {census['map_assert_operand']} as an "
        f"operand), because that one was always read at every byte.")
    lines.append("")
    lines.append(
        f"**{census['with_literal_file']} gap bodies push a literal that carries a build path** -- the assert "
        f"text of this build often holds the file and the expression in one string "
        f"(`..\\..\\Core\\Inc\\FFileManagerXbox.h | InPos<=Size`), so the reference points at the combined "
        f"literal and not at the path's first byte. The control splits by the kind of path, because the two "
        f"kinds are not the same claim: of the **{census['map_literal_src']}** named bodies that push a `Src\\` "
        f"path **{census['map_literal_src_agree']}** push their own file and "
        f"{census['map_literal_src'] - census['map_literal_src_agree']} another file's, while of the "
        f"**{census['map_literal_inc']}** that push an `Inc\\` path only "
        f"**{census['map_literal_inc_agree']}** do. A `.cpp` under `Src` is the translation unit that was "
        f"compiled; a `.h` under `Inc` is the header the inlined or asserted code came from, so its name is the "
        f"header's owner and not the body's file. The channel therefore names where the path is `Src` and only "
        f"places where it is `Inc`, and the gap population's {census['with_literal_file']} bodies split "
        f"**{census['with_literal_src']} `Src`** / {census['with_literal_inc']} `Inc`.")
    lines.append("")
    lines.append(
        f"**The callee channel's `E8` byte scan is exact, and it is the byte scan that had the doubt.** Read at "
        f"instruction boundaries the gap population holds **{census['with_callee']}** bodies with a direct call "
        f"into a body the map names, the same count the byte scan gives: {census['callee_byte_only']} bodies are "
        f"named by a byte scan alone and {census['callee_insn_only']} by an instruction alone, so no `E8` inside "
        f"another instruction's displacement reached a mapped body here.")
    lines.append("")
    lines.append(
        f"**{census['with_method']} gap bodies carry exactly one `Class::Method` literal and "
        f"{census['method_ambiguous']} carry two or more.** The literal is UE2's log or assert text naming the "
        f"method that emitted it, so a body with one is named by the image itself; a body that logs about another "
        f"object is the ambiguous case and is refused rather than guessed.")
    lines.append("")
    lines.append(
        f"**The owed interface representatives' slots hold {census['rep_heads']} of these heads and only "
        f"{census['rep_bodies']} are bodies -- {census['rep_islands']} are islands and the rest never close -- "
        f"so the interface population's gap-head slots over-count their methods by "
        f"{census['rep_heads'] - census['rep_bodies']}; of the {census['rep_bodies']} bodies {census['rep_assert']} "
        f"hold an assert path, {census['rep_string']} a string and {census['rep_callee']} a call into a named "
        f"body, and the per-body read cannot name an interface (U40).**")
    return "\n".join(lines)


def splice_doc(path, block, marks):
    text = open(path, encoding="utf-8").read()
    i, j = text.find(marks[0]), text.find(marks[1])
    if i < 0 or j < 0:
        return None
    return text[:i] + marks[0] + "\n" + block + "\n" + text[j:]


def self_check():
    bad = []
    extents = {0x1000: 0x20, 0x1100: 0x10, 0x1200: 0x40}
    b = Bodies(extents)
    if b.at(0x1000) != 0x1000 or b.at(0x101F) != 0x1000:
        bad.append("a site inside a body is that body")
    if b.at(0x1020) is not None or b.at(0x10FF) is not None:
        bad.append("a site in the hole between bodies belongs to no body")
    if b.at(0x123F) != 0x1200 or b.at(0x1240) is not None:
        bad.append("a body ends at its own size")
    modules = {"Engine", "Core", "IpDrv"}
    if name_token("Engine_UnChan", modules) != ("Engine", "UnChan"):
        bad.append("a module-file name is read as its two halves")
    if name_token("ucpp_Register_GoauldDrone", modules) is not None:
        bad.append("a name whose prefix is not a module is not a file token")
    if name_token("FUN_00011000", modules) is not None:
        bad.append("an unnamed body carries no token")
    targets = e8_targets(b"\xe8\x00\x00\x00\x00\x90\xe8\xfb\xff\xff\xff", 0x1000)
    if dict(targets) != {0x1005: [0x1000], 0x1006: [0x1006]}:
        bad.append("E8 targets are the next instruction plus the displacement")
    far = e8_targets(b"\x90\xe8\x00\x10\x00\x00", 0x1000)
    if dict(far) != {0x2006: [0x1001]}:
        bad.append("a call target outside the body is still reported for the caller to judge")
    if e8_targets(b"\x90\x90", 0x1000):
        bad.append("no E8 is no call")
    hits = bucket([(0x1004, 7, "assert"), (0x1020, 8, "string")], b)
    if hits != {(0x1000, "assert"): [(0x1004, 7)]}:
        bad.append("a site outside every body is dropped, not attributed")
    # The operand read: the value an instruction carries, and the `-0x...` frame offset that is not one.
    if operands("push   0x4e1aa8") != [0x4E1AA8]:
        bad.append("an operand is the value an instruction pushes")
    if operands("mov    edi,DWORD PTR [ebp-0x4c7948]"):
        bad.append("a negative displacement is not an address")
    if operands("mov    eax,DWORD PTR [ecx+0x4]") != []:
        bad.append("a small displacement is not a 32-bit value")
    if not METHOD.match("FMallocError::Init") or not METHOD.match("CPlayer::Tick"):
        bad.append("a Class::Method literal is a method name")
    if METHOD.match("Called %s before memory init") or METHOD.match("ReadFile failed"):
        bad.append("prose is not a method name")
    insns = {0x1000: (5, "push   0x00110004"), 0x1005: (3, "ret"),
             0x1006: (5, "call   0x00110008"), 0x100B: (1, "nop")}
    got, calls = read_insns(insns, b, {0x110004}, {0x110000}, {0x110008: "FUN_00110008"})
    if got != {(0x1000, "string"): [(0x1000, 0x110004)]}:
        bad.append("an operand is bucketed by the instruction that carries it")
    if calls != {0x1000: [(0x1006, 0x110008)]}:
        bad.append("a direct call is read at its instruction boundary")
    if read_insns({0x1000: (5, "push   0x00000000")}, b, {0x110004}, {0x110000}, {})[0]:
        bad.append("a value that names no string is no reference")
    rows = [{"body_va": "0x00000100", "size": "16", "assert_file": "Engine/UnChan", "assert_sites": "0x00000104",
             "string_sites": "0", "string_head": "", "string_aligned": "1", "callee_file": "", "callee_files": "",
             "callee_insn": "0", "literal_file": "", "method_token": "", "verdict": "assert-file"},
            {"body_va": "0x00000200", "size": "8", "assert_file": "", "assert_sites": "0",
             "string_sites": "2", "string_head": "invalid stencil op | D3D", "string_aligned": "0", "callee_file": "",
             "callee_files": "", "callee_insn": "0", "literal_file": "", "method_token": "", "verdict": "string"},
            {"body_va": "0x00000210", "size": "9", "assert_file": "", "assert_sites": "0",
             "string_sites": "1", "string_head": "FMallocError::Init", "string_aligned": "0", "callee_file": "",
             "callee_files": "", "callee_insn": "0", "literal_file": "", "method_token": "FMallocError::Init", "verdict": "method"},
            {"body_va": "0x00000300", "size": "12", "assert_file": "", "assert_sites": "0",
             "string_sites": "0", "string_head": "", "string_aligned": "0", "callee_file": "Core_UnObj",
             "callee_files": "Core_UnObj", "callee_insn": "1", "literal_file": "", "method_token": "",
             "verdict": "callee-file"},
            {"body_va": "0x00000400", "size": "6", "assert_file": "", "assert_sites": "0",
             "string_sites": "0", "string_head": "", "string_aligned": "0", "callee_file": "", "callee_files": "",
             "callee_insn": "0", "literal_file": "", "method_token": "", "verdict": "silent"},
            {"body_va": "0x00000410", "size": "7", "assert_file": "", "assert_sites": "0",
             "string_sites": "1", "string_head": "..\\..\\Core\\Inc\\FFileManagerXbox.h | InPos<=Size",
             "string_aligned": "0", "callee_file": "", "callee_files": "", "callee_insn": "0",
             "literal_file": "Core_FFileManagerXbox", "method_token": "", "verdict": "literal-file"},
            {"body_va": "0x00000500", "size": "3", "assert_file": "", "assert_sites": "0",
             "string_sites": "0", "string_head": "", "string_aligned": "0", "callee_file": "", "callee_files": "",
             "callee_insn": "0", "literal_file": "", "method_token": "", "verdict": "island"}]
    for r in rows:
        r.setdefault("literal_kind", "inc" if r["verdict"] == "literal-file" else "")
    census = {"heads": 7, "bodies": 6, "islands": 1, "unclosed": 0, "with_assert": 1, "with_string": 2,
              "with_callee": 1, "silent": 1, "rep_heads": 2, "rep_bodies": 1, "rep_islands": 1, "rep_assert": 0,
              "rep_string": 1, "rep_callee": 0, "map_bodies": 9, "map_assert": 3, "map_string": 4,
              "map_callee": 5, "name_pairs": 6, "name_agree": 5, "name_other": 1, "name_wrong": 0,
              "multi_files": 0, "with_assert_any": 1, "with_string_aligned": 1, "string_both": 1,
              "string_operand_only": 1, "string_aligned_only": 0, "map_string_aligned": 2,
              "map_assert_any": 3, "map_assert_operand": 3, "callee_byte_only": 0, "callee_insn_only": 0,
              "with_method": 1, "method_ambiguous": 0, "map_method": 4, "map_method_agree": 3,
              "map_method_other": 1, "with_literal_file": 2, "map_literal_file": 2,
              "map_literal_agree": 2, "map_literal_other": 0, "map_literal_src": 1,
              "map_literal_src_agree": 1, "map_literal_inc": 1, "map_literal_inc_agree": 0,
              "with_literal_src": 0, "with_literal_inc": 1}
    text = render(rows, census)
    for want in ("`0x00000100`", "invalid stencil op", "Control: 3 of the map's 9", "5 of the 6",
                 "0 carry a different one", "2 a printable string and 1 a call",
                 "FMallocError::Init", "1 gap bodies carry exactly one"):
        if want not in text:
            bad.append("render lacks %r" % (want,))
    if "`0x00000500`" in text:
        bad.append("an island is not rendered as a body the read names")
    tmp = tempfile.mkdtemp()
    path = os.path.join(tmp, "g.csv")
    write_artifact(rows, census, path)
    back, back_c = read_artifact(path)
    if back != rows:
        bad.append("the artifact round trip differs")
    if back_c != census:
        bad.append("the census row does not round trip")
    if bad:
        print("FAIL gap-body-files: " + "; ".join(bad))
        return 1
    print("ok   gap-body-files: the body lookup, the name token, the E8 target, the owner drop, all four "
          "verdicts, the render and both artifact round trips agree with the synthetic rows")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xbe")
    ap.add_argument("-o", "--out")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--write-doc")
    ap.add_argument("--check-doc")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return self_check()
    if args.check_doc:
        rows, census = read_artifact(OUT)
        if not rows or not census:
            print("FAIL gap-body-files: %s is missing or has no census row" % OUT)
            return 1
        block = render(rows, census)
        text = open(args.check_doc, encoding="utf-8").read()
        i, j = text.find(DOC_A[0]), text.find(DOC_A[1])
        if i < 0 or j < 0:
            print("FAIL gap-body-files: %s has no %s block" % (args.check_doc, DOC_A[0]))
            return 1
        if text[i:j + len(DOC_A[1])] != DOC_A[0] + "\n" + block + "\n" + DOC_A[1]:
            print("FAIL gap-body-files: %s's block does not reproduce" % args.check_doc)
            return 1
        print("ok   gap-body-files: %s reproduces from the committed CSV" % args.check_doc)
        return 0
    if args.report or args.write_doc:
        rows, census = read_artifact(OUT)
        if not rows or not census:
            print("FAIL gap-body-files: %s is missing or has no census row" % OUT)
            return 1
        block = render(rows, census)
        if args.report:
            print(block)
            return 0
        new = splice_doc(args.write_doc, block, DOC_A)
        if new is None:
            print("FAIL gap-body-files: %s has no %s markers" % (args.write_doc, DOC_A[0]))
            return 1
        if new != open(args.write_doc, encoding="utf-8").read():
            open(args.write_doc, "w", encoding="utf-8").write(new)
            print("wrote %s (%s)" % (args.write_doc, DOC_A[0]))
        return 0
    if not args.xbe:
        ap.error("--xbe is required to read the image (or use --report/--check-doc/--check)")

    spec = importlib.util.spec_from_file_location("xbe", os.path.join(ROOT, "tools", "xbe.py"))
    xbemod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(xbemod)
    image = xbemod.Xbe(args.xbe)
    names, sizes = load_symbols(SYMBOLS)
    heads = load_heads(HEADS)
    modules = {row.get("module") for row in read_csv(SYMBOLS) if row.get("module")}
    modules.update({"Engine", "Core", "IpDrv", "Gui", "D3DDrv", "XboxDrv", "XboxAudio", "XboxLive",
                    "Gameplay", "Fire", "stargategame", "stargatevehicles"})
    rows, census = measure(image, names, sizes, heads, modules)
    out = os.path.join(args.out, os.path.basename(OUT)) if args.out else OUT
    write_artifact(rows, census, out)
    print("wrote %s" % out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
