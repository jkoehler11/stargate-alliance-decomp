#!/usr/bin/env python3
"""Name virtual methods by aligning class tables with a stock engine binary (docs/LINEAGE_NAMES.md, PLAN 4.8).

`docs/ENGINE_LINEAGE.md` measures which engine this build forked and points at the one public source of C++
names for it: the export tables of Epic's own Windows DLLs. Bodies do not compare byte for byte across the two
builds (SSE, direct globals and scheduling all differ), but a class table's *order* is the declaration order of
its virtual methods, and that does not depend on the code generator. So this tool aligns tables, not bodies.

1. The stock side: every exported `??_7Class@@6B@` table of the UE2 Runtime 2226 `Core.dll`/`Engine.dll`, each
   slot followed through the incremental-link jump to the exported method (or imported one) behind it.
2. The image side: the tables of `inventory/xbe_class_tables.csv`, named by `inventory/xbe_class_table_names.csv`.
3. Each class both sides have is aligned over the slots it *adds* to its nearest common ancestor, with a
   three-state pair HMM. A pair scores on the bytes `ret N` pops (the method's argument size, fixed by the
   ABI), on the shape and instruction count of the body, and on which descendants override the slot. The result
   is a posterior per pair, so a slot that could go two ways is refused rather than chosen.
4. Descendants inherit the alignment, including the classes only the fork has: an override there is named
   `<Class>_<method>`, because the slot says which method it overrides.

String literals are **not** part of the score. They are the held-out check: where a literal sits in exactly one
body on each side, the aligned pair either agrees with it or does not, and the same question asked of the
alignment shifted by one and two slots is the control. The artifact carries the counts, never the text.

Refused, and recorded as such: a posterior under --min-posterior, a body that fills more than one method or more
than one unrelated class (the linker folds identical bodies), a slot whose stock method has no exported name, a
thunk, a name two bodies would claim. A name this tool writes is inferred, not matched: no tier (L0-L3) is claimed.

    lineage-vtable-names.py --xbe DUMP/default.xbe --runtime UE2RT/System --write-doc [--apply]
    lineage-vtable-names.py --check       # synthetic alignment, then the committed artifact; no dump
    lineage-vtable-names.py --check-doc   # the page against the artifact; no dump
"""
import argparse
import bisect
import collections
import csv
import math
import os
import re
import struct
import subprocess
import sys
import tempfile

import source_labels

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

OUT = os.path.join(ROOT, "inventory", "lineage_vtable_names.csv")
CONTROL = os.path.join(ROOT, "inventory", "lineage_vtable_control.csv")
DOC = os.path.join(ROOT, "docs", "LINEAGE_NAMES.md")
FUNCTIONS = os.path.join(ROOT, "symbols", "xbox_functions.csv")
OVERRIDES = os.path.join(ROOT, "symbols", "xbe_overrides.csv")
TABLES = os.path.join(ROOT, "inventory", "xbe_class_tables.csv")
TABLE_NAMES = os.path.join(ROOT, "inventory", "xbe_class_table_names.csv")
EDGES = os.path.join(ROOT, "inventory", "class_table_parent_edges.csv")
CLASSES = os.path.join(ROOT, "inventory", "classes.csv")
DOC_MARK = ("<!-- generated:lineage-vtable-names -->", "<!-- /generated:lineage-vtable-names -->")

COLUMNS = ["address", "size", "class", "slot", "runtime_class", "runtime_slot", "posterior", "runtime_symbol",
           "kind", "name", "literal", "verdict"]
CONTROL_COLUMNS = ["shift", "agree", "disagree"]
NAMED = "named"
MODULES = ("Core", "Engine")
NEG = -math.inf
GAP_OPEN, GAP_EXTEND = -4.0, -0.7
# How often each argument size occurs on a random slot: agreeing on `ret 0` says less than agreeing on `ret 20`.
RET_PRIOR = {0: 0.40, 4: 0.27, 8: 0.10, 12: 0.08}
RET_RARE = 0.04
PLACEHOLDER = re.compile(r"_vt\d+$")
SYMBOL = re.compile(r"^\?(\w+)@(\w+)@@")


# -- stock side --------------------------------------------------------------
class Runtime:
    """One UE2 Runtime DLL: mapped image, exports, imports, relocations, function starts behind the jump table."""

    def __init__(self, path, module):
        with open(path, "rb") as fh:
            raw = fh.read()
        self.module = module
        pe = struct.unpack_from("<I", raw, 0x3C)[0]
        count, optsize = struct.unpack_from("<H", raw, pe + 6)[0], struct.unpack_from("<H", raw, pe + 20)[0]
        opt = pe + 24
        self.base, image = struct.unpack_from("<I", raw, opt + 28)[0], struct.unpack_from("<I", raw, opt + 56)[0]
        mem = bytearray(image)
        self.lo = self.hi = 0
        for i in range(count):
            name, vsize, va, rsize, roff = struct.unpack_from("<8sIIII", raw, opt + optsize + 40 * i)
            size = min(rsize, vsize) or rsize
            mem[va:va + size] = raw[roff:roff + size]
            if name.rstrip(b"\0") == b".text":
                self.lo, self.hi = va, va + vsize
        self.mem = bytes(mem)
        self.dirs = [struct.unpack_from("<II", raw, opt + 96 + 8 * i) for i in range(16)]
        self._exports()
        self._imports()
        self._relocations()
        self._functions()

    def u32(self, rva):
        return struct.unpack_from("<I", self.mem, rva)[0]

    def text(self, rva):
        return self.mem[rva:self.mem.index(b"\0", rva)].decode("latin-1")

    def _exports(self):
        d = self.dirs[0][0]
        count, funcs, names, ords = self.u32(d + 24), self.u32(d + 28), self.u32(d + 32), self.u32(d + 36)
        self.exports = {}
        for i in range(count):
            ordinal = struct.unpack_from("<H", self.mem, ords + 2 * i)[0]
            self.exports[self.u32(funcs + 4 * ordinal)] = self.text(self.u32(names + 4 * i))

    def _imports(self):
        self.imports, d = {}, self.dirs[1][0]
        while self.u32(d + 12):
            lookup, bound = self.u32(d) or self.u32(d + 16), self.u32(d + 16)
            k = 0
            while self.u32(lookup + 4 * k):
                entry = self.u32(lookup + 4 * k)
                if not entry & 0x80000000:
                    self.imports[self.base + bound + 4 * k] = self.text(entry + 2)
                k += 1
            d += 20

    def _relocations(self):
        self.relocs, (o, size) = set(), self.dirs[5]
        end = o + size
        while o + 8 <= end:
            page, block = self.u32(o), self.u32(o + 4)
            if block < 8:
                break
            for k in range((block - 8) // 2):
                entry = struct.unpack_from("<H", self.mem, o + 8 + 2 * k)[0]
                if entry >> 12 == 3:
                    self.relocs.add(page + (entry & 0xFFF))
            o += block

    def _functions(self):
        """The incremental linker's jump table holds every function, exported or not: its targets are the starts."""
        self.jump, a = {}, self.lo
        while a < self.hi - 5:
            run, r = [], a
            while self.mem[r] == 0xE9:
                target = r + 5 + struct.unpack_from("<i", self.mem, r + 1)[0]
                if not self.lo <= target < self.hi:
                    break
                run.append((r, target))
                r += 5
            if len(run) > 20:
                self.jump.update(run)
                a = r
            else:
                a += 1
        starts = sorted(set(self.jump.values()) or self._aligned_starts())
        self.size = {}
        for s, e in zip(starts, starts[1:] + [self.hi]):
            while e > s and self.mem[e - 1] == 0xCC:
                e -= 1
            self.size[s] = e - s
        self.symbol = {self.jump.get(r, r): n for r, n in self.exports.items() if self.lo <= r < self.hi}

    def _aligned_starts(self):
        """A release link (UT2004 3369) has no jump table, but starts every function on a 16-byte boundary.

        A start is an export, the end of padding, or a direct call's or pointer's target that follows a `ret`. The
        last rule needs the `ret`: any 0xE8 byte reads as a call, and a target inside a body would cut it short. Padding
        is a 0xCC that is no part of a relocated address, two of them or one after a `ret`."""
        near = {a + 5 + struct.unpack_from("<i", self.mem, a + 1)[0]
                for a in range(self.lo, self.hi - 5) if self.mem[a] == 0xE8}
        near |= {self.u32(r) - self.base for r in self.relocs}

        def after_ret(a):
            return self.mem[a - 1] == 0xC3 or (self.mem[a - 3] == 0xC2 and self.mem[a - 1] == 0)

        def padded(a):
            return self.mem[a - 1] == 0xCC and not any(a - k in self.relocs for k in range(1, 5)) and \
                (self.mem[a - 2] == 0xCC or after_ret(a - 1))
        return {a for a in range(self.lo + 15 & ~15, self.hi, 16)
                if self.mem[a] != 0xCC and (padded(a) or a in self.exports or (a in near and after_ret(a)))}

    def slot_name(self, va):
        rva = va - self.base
        if not self.lo <= rva < self.hi:
            return None
        rva = self.jump.get(rva, rva)
        if rva in self.symbol:
            return self.symbol[rva]
        if self.mem[rva:rva + 2] == b"\xff\x25" and self.u32(rva + 2) in self.imports:
            return self.imports[self.u32(rva + 2)]
        return "sub_%s_%x" % (self.module, rva)

    def tables(self):
        """{C++ class: [slot name]}; a table ends at the next export or the first non-relocated dword."""
        out = {}
        for rva, name in self.exports.items():
            m = re.match(r"^\?\?_7(\w+)@@6B@$", name)
            if not m:
                continue
            slots, o = [], rva
            while o in self.relocs and (o == rva or o not in self.exports):
                target = self.slot_name(self.u32(o))
                if target is None:
                    break
                slots.append(target)
                o += 4
            out[m.group(1)] = slots
        return out


# -- bodies ------------------------------------------------------------------
Body = collections.namedtuple("Body", "count shape pops operands")
EMPTY = Body(0, None, None, ())


def decode(blobs):
    """{key: Body} for {key: bytes}, in one objdump run: bodies are laid out with NOP gaps and split again."""
    gap, image, spans = b"\x90" * 16, bytearray(), []
    for key, blob in blobs.items():
        spans.append((len(image), len(image) + len(blob), key))
        image += blob + gap
    with tempfile.NamedTemporaryFile(suffix=".bin") as fh:
        fh.write(image)
        fh.flush()
        text = subprocess.run(["objdump", "-D", "-z", "-b", "binary", "-m", "i386", "-M", "intel",
                               "--no-show-raw-insn", fh.name], capture_output=True, text=True, check=True).stdout
    per, at = collections.defaultdict(list), 0
    for line in text.splitlines():
        m = re.match(r"^\s*([0-9a-f]+):\s+(\S.*)$", line)
        if not m:
            continue
        off = int(m.group(1), 16)
        while at < len(spans) and off >= spans[at][1]:
            at += 1
        if at < len(spans) and off >= spans[at][0]:
            per[spans[at][2]].append(m.group(2).strip())
    return {key: summarise(per.get(key, [])) for key in blobs}


def summarise(insns):
    if not insns:
        return EMPTY
    heads = [i.split(None, 1)[0] for i in insns]
    pops = {int(i.split()[1], 16) if len(i.split()) > 1 else 0 for i, h in zip(insns, heads) if h == "ret"}
    shape = "/".join(heads) if len(heads) <= 3 else "body"
    operands = {int(x, 16) for i in insns for x in re.findall(r"0x([0-9a-f]{5,8})\b", i)}
    return Body(len(insns), shape, pops.pop() if len(pops) == 1 else None, tuple(sorted(operands)))


def likeness(a, b):
    """Log-odds that two bodies implement one method. Never reads a literal: those are the held-out check."""
    s = 0.0
    if a.pops is not None and b.pops is not None:
        s += math.log(1 / RET_PRIOR.get(a.pops, RET_RARE)) if a.pops == b.pops else -4.0
    if a.shape and b.shape:
        same = a.shape == b.shape
        s += (0.15 if a.shape == "body" else 1.2) if same else -1.2
        if same and a.shape == "body":
            s += 0.5 - abs(math.log(a.count / b.count))
    return s


# -- alignment ---------------------------------------------------------------
def lse(*values):
    top = max(values)
    return top if top == NEG else top + math.log(sum(math.exp(v - top) for v in values))


def posteriors(score, n, m):
    """[(i, j, posterior)] over 0.5 for an n x m score function: forward-backward over match / gap / gap."""
    s = [[score(i, j) for j in range(m)] for i in range(n)]
    fm, fg, fh = ([[NEG] * (m + 1) for _ in range(n + 1)] for _ in range(3))
    fm[0][0] = 0.0
    for i in range(n + 1):
        for j in range(m + 1):
            if i and j:
                fm[i][j] = s[i - 1][j - 1] + lse(fm[i - 1][j - 1], fg[i - 1][j - 1], fh[i - 1][j - 1])
            if i:
                fg[i][j] = lse(fm[i - 1][j] + GAP_OPEN, fg[i - 1][j] + GAP_EXTEND, fh[i - 1][j] + GAP_OPEN)
            if j:
                fh[i][j] = lse(fm[i][j - 1] + GAP_OPEN, fh[i][j - 1] + GAP_EXTEND)
    total = lse(fm[n][m], fg[n][m], fh[n][m])
    bm, bg, bh = ([[NEG] * (m + 1) for _ in range(n + 1)] for _ in range(3))
    bm[n][m] = bg[n][m] = bh[n][m] = 0.0
    for i in range(n, -1, -1):
        for j in range(m, -1, -1):
            if i == n and j == m:
                continue
            d = s[i][j] + bm[i + 1][j + 1] if i < n and j < m else NEG
            g = bg[i + 1][j] if i < n else NEG
            h = bh[i][j + 1] if j < m else NEG
            bm[i][j] = lse(d, g + GAP_OPEN, h + GAP_OPEN)
            bg[i][j] = lse(d, g + GAP_EXTEND)
            bh[i][j] = lse(d, g + GAP_OPEN, h + GAP_EXTEND)
    out = []
    for i in range(n):
        for j in range(m):
            p = fm[i + 1][j + 1] + bm[i + 1][j + 1] - total
            if p > math.log(0.5):
                out.append((i, j, min(math.exp(p), 1.0)))
    return out


class Aligner:
    """`image`/`stock`: {class: [slot]}, slots being keys of `ibody`/`sbody`; `parent`: {class: class or None}."""

    def __init__(self, image, stock, parent, ibody, sbody):
        self.image, self.stock, self.ibody, self.sbody = image, stock, ibody, sbody
        self.chain = {c: self._chain(c, parent) for c in image}
        self.common = [c for c in image if c in stock]
        self.near = {c: next((p for p in self.chain[c] if p in stock and p in image), None) for c in image}
        self.kids = collections.defaultdict(list)
        for c in self.common:
            p = self.near[c]
            while p:
                self.kids[p].append(c)
                p = self.near[p]
        self.maps = {}

    @staticmethod
    def _chain(c, parent):
        out, seen = [], {c}
        while parent.get(c) and parent[c] not in seen:
            c = parent[c]
            seen.add(c)
            out.append(c)
        return out

    def _overrides(self, tables, c, k):
        p = self.near[c]
        if not p or k >= len(tables[c]) or k >= len(tables[p]):
            return None
        return tables[c][k] != tables[p][k]

    def score(self, c, i, j):
        s = likeness(self.ibody[self.image[c][i]], self.sbody[self.stock[c][j]])
        for k in self.kids[c]:
            a, b = self._overrides(self.image, k, i), self._overrides(self.stock, k, j)
            if a and b:
                s += 1.5 + 0.3 * likeness(self.ibody[self.image[k][i]], self.sbody[self.stock[k][j]])
            elif a is not None and b is not None and a != b:
                s -= 0.7
        return s

    def slots(self, c):
        """{image slot: (stock class, stock slot, posterior)}, inherited slots included."""
        if c in self.maps:
            return self.maps[c]
        p = self.near[c]
        out = dict(self.slots(p)) if p else {}
        if c in self.stock:
            # An inherited slot is the same slot in the descendant's own table.
            out = {i: (c, j, q) for i, (_k, j, q) in out.items()}
            i0, j0 = (len(self.image[p]), len(self.stock[p])) if p else (0, 0)
            n, m = len(self.image[c]) - i0, len(self.stock[c]) - j0
            if n > 0 and m > 0:
                for i, j, q in posteriors(lambda a, b: self.score(c, i0 + a, j0 + b), n, m):
                    out[i0 + i] = (c, j0 + j, q)
        self.maps[c] = out
        return out


# -- naming ------------------------------------------------------------------
def placements(image, chain):
    """{body: {(introducing class, slot): [topmost classes carrying it there]}} over every table."""
    out = collections.defaultdict(lambda: collections.defaultdict(list))
    for c, slots in image.items():
        ups = [p for p in chain[c] if p in image]
        for i, body in enumerate(slots):
            holders = [p for p in ups if i < len(image[p])]
            if any(image[p][i] == body for p in holders):
                continue
            out[body][((holders or [c])[-1], i)].append(c)
    return out


def cpp_class(c, chain, stock_cpp):
    if c in stock_cpp:
        return stock_cpp[c]
    return ("A" if c == "Actor" or "Actor" in chain[c] else "U") + c


def propose(aligner, names, stock_cpp, literal, min_posterior):
    """One row per body that some aligned slot introduces or overrides."""
    rows = []
    for body, where in sorted(placements(aligner.image, aligner.chain).items()):
        hits = [(c, i, aligner.slots(c).get(i)) for (_r, i), owners in where.items() for c in owners]
        hits = [(c, i, h) for c, i, h in hits if h]
        if not hits:
            continue
        c, i, (sc, j, q) = min(hits, key=lambda h: (len(aligner.chain[h[0]]), h[0], h[1]))
        symbol = aligner.stock[sc][j]
        m = SYMBOL.match(symbol)
        fork_only = c not in aligner.stock
        sp = aligner.near[c]
        inherited = fork_only or (sp and j < len(aligner.stock[sp]) and aligner.stock[sp][j] == symbol)
        row = {"address": "0x%08x" % body, "size": names[body][1] if body in names else "", "class": c, "slot": i,
               "runtime_class": stock_cpp[sc], "runtime_slot": j, "posterior": "%.4f" % q, "runtime_symbol": symbol,
               "kind": "fork-class override" if fork_only else "fork override" if inherited else "stock method",
               "name": "%s_%s" % (cpp_class(c, aligner.chain, stock_cpp), m.group(1)) if m else "",
               "literal": literal(body, symbol) if not inherited else ""}
        if len(where) > 1:
            row["verdict"] = "refused: folded across methods"
        elif len(next(iter(where.values()))) > 1:
            row["verdict"] = "refused: folded across classes"
        elif q < min_posterior:
            row["verdict"] = "refused: posterior"
        elif not m:
            row["verdict"] = "refused: stock slot not exported"
        elif body not in names:
            row["verdict"] = "not in the function map"
        elif row["literal"] == "disagree":
            row["verdict"] = "refused: literal disagrees"
        elif names[body][0].startswith("thunk_"):
            row["verdict"] = "refused: thunk"
        elif PLACEHOLDER.search(names[body][0]):
            row["verdict"] = "slot placeholder in the map"
        elif not names[body][0].startswith("FUN_") and names[body][0] != row["name"]:
            row["verdict"] = "already named"
        else:
            row["verdict"] = NAMED
        rows.append(row)
    claims = collections.Counter(r["name"] for r in rows if r["verdict"] == NAMED)
    taken = {n for a, (n, _s) in names.items()}
    for r in rows:
        if r["verdict"] == NAMED and (claims[r["name"]] > 1 or
                                      (r["name"] in taken and names[int(r["address"], 16)][0] != r["name"])):
            r["verdict"] = "refused: name claimed twice"
    return rows


# -- the held-out check --------------------------------------------------------
def wide(read, va):
    raw, out = read(va), []
    for k in range(0, len(raw) - 1, 2):
        ch = raw[k] | raw[k + 1] << 8
        if not ch:
            return "".join(out) if len(out) >= 4 else None
        if not (32 <= ch < 127 or ch in (9, 10, 13)):
            return None
        out.append(chr(ch))
    return None


def literal_index(bodies, read):
    """{literal: {bodies}} over the wide strings a body's operands address."""
    where = collections.defaultdict(set)
    for key, body in bodies.items():
        for va in body.operands:
            text = wide(lambda v, k=key: read(k, v), va)
            if text:
                where[text].add(key)
    return where


def literal_votes(ibody, iread, sbody, sread):
    """{image body: {stock symbols}} over literals that sit in exactly one body on each side."""
    left, right = literal_index(ibody, iread), literal_index(sbody, sread)
    votes = collections.defaultdict(set)
    for text, owners in left.items():
        if len(owners) == 1 and len(right.get(text, ())) == 1:
            votes[next(iter(owners))].add(next(iter(right[text])))
    return votes


def control(rows, aligner, votes, min_posterior):
    out = []
    for shift in (0, -2, -1, 1, 2):
        agree = disagree = 0
        for r in rows:
            vote = votes.get(int(r["address"], 16))
            if r["kind"] != "stock method" or float(r["posterior"]) < min_posterior or not vote:
                continue
            table, j = aligner.stock[r["class"]], int(r["runtime_slot"]) + shift
            if 0 <= j < len(table):
                if table[j] in vote:
                    agree += 1
                else:
                    disagree += 1
        out.append({"shift": shift, "agree": agree, "disagree": disagree})
    return out


# -- files -------------------------------------------------------------------
def read_csv(path):
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def write_csv(path, columns, rows):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=columns, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def function_names(path):
    return {int(r["address"], 16): (r["name"], int(r["size"])) for r in read_csv(path)}


def generate(args):
    from xbe import Xbe  # noqa: PLC0415 - dump reader
    xbe = Xbe(args.xbe)
    names = function_names(args.functions)
    count = {r["table_va"]: int(r["slots"]) for r in read_csv(TABLES)}
    image = {}
    for r in read_csv(TABLE_NAMES):
        if r["class"] in image:
            sys.exit("two tables are named %s" % r["class"])
        n = count[r["table_va"]]
        image[r["class"]] = list(struct.unpack("<%dI" % n, xbe.read_va(int(r["table_va"], 16), 4 * n)))
    parent = {r["class"]: r["super"] for r in read_csv(CLASSES)}
    parent.update({r["class"]: r["parent_class"] for r in read_csv(EDGES) if r["parent_class"]})
    # A class cut off from Object would read every shared body as folded, so a second root is an error, not a row.
    roots = [c for c in image if c != "Object" and "Object" not in Aligner._chain(c, parent)]
    if roots:
        sys.exit("no chain to Object: %s" % ", ".join(roots[:10]))

    dlls = {m: Runtime(os.path.join(args.runtime, m + ".dll"), m) for m in MODULES}
    stock, stock_cpp = {}, {}
    for m in MODULES:
        for cpp, slots in dlls[m].tables().items():
            if cpp[1:] in image and cpp[0] in "AU":
                stock[cpp[1:]], stock_cpp[cpp[1:]] = slots, cpp

    starts = sorted(names)

    def image_bytes(va):
        if va in names:
            size = names[va][1]
        else:
            k = bisect.bisect(starts, va)
            size = min(400, starts[k] - va) if k < len(starts) else 400
        return xbe.read_va(va, size)

    want = set(names) | {t for slots in image.values() for t in slots}
    ibody = decode({va: image_bytes(va) for va in sorted(want)})
    where, blobs = {}, {}
    for m in MODULES:
        for rva, size in dlls[m].size.items():
            key = dlls[m].symbol.get(rva, "sub_%s_%x" % (m, rva))
            where[key], blobs[key] = dlls[m], dlls[m].mem[rva:rva + size]
    sbody = collections.defaultdict(lambda: EMPTY, decode(blobs))

    def iread(_key, va):
        try:
            return xbe.read_va(va, 600) or b""
        except KeyError:
            return b""

    def sread(key, va):
        rva = va - where[key].base
        return where[key].mem[rva:rva + 600] if 0 < rva < len(where[key].mem) else b""

    votes = literal_votes(ibody, iread, dict(sbody), sread)

    def literal(body, symbol):
        vote = votes.get(body)
        return "" if not vote else "agree" if symbol in vote else "disagree"

    aligner = Aligner(image, stock, parent, ibody, sbody)
    rows = propose(aligner, names, stock_cpp, literal, args.min_posterior)
    write_csv(args.out, COLUMNS, rows)
    write_csv(args.control, CONTROL_COLUMNS, control(rows, aligner, votes, args.min_posterior))
    print("lineage-vtable-names: %d classes aligned, %d of the image's %d inherit a map; %d rows" % (
        len(aligner.common), sum(bool(aligner.slots(c)) for c in image), len(image), len(rows)))
    for verdict, n in collections.Counter(r["verdict"] for r in rows).most_common():
        print("  %-34s %5d" % (verdict, n))
    return rows


# `Native_<index>` says a dispatch slot is filled, not by what; only a registration record may replace it.
PLACEHOLDERS = ("FUN_", "Native_")


def apply_names(rows, functions, overrides, evidence=None):
    """Append to the override file and rename placeholder rows in the map; nothing else in either file moves.

    `rows` carry address, name and verdict; `evidence(row)` is the override's evidence cell."""
    evidence = evidence or slot_evidence
    named = {r["address"]: r for r in rows if r["verdict"] == NAMED}
    old = read_csv(overrides)
    have = {r["address"].lower() for r in old}
    with open(overrides, newline="") as fh:
        text = fh.read()
    # A row that only put a body in the map still says FUN_*: it takes the name and keeps its own evidence.
    placed = 0
    for r in old:
        hit = named.get(r["address"].lower())
        if hit and r["name"].startswith("FUN_"):
            head = "%s,%s," % (r["address"], r["name"])
            quote = '"' if text[text.index(head) + len(head)] == '"' else ""
            lead = evidence(hit)
            if not quote and "," in lead:
                sys.exit("%s: the evidence needs quoting" % r["address"])
            text = text.replace(head + quote, "%s,%s,%s%s; " % (r["address"], hit["name"], quote, lead), 1)
            placed += 1
    with open(overrides, "w", newline="") as fh:
        fh.write(text)
    added = 0
    with open(overrides, "a", newline="") as fh:
        w = csv.writer(fh, lineterminator="\r\n")
        for a, r in sorted(named.items()):
            if a not in have:
                w.writerow([a, r["name"], evidence(r), "", "", "", "", "", "", ""])
                added += 1
    with open(functions, newline="") as fh:
        lines = fh.readlines()
    renamed, labels = 0, source_labels.load()  # a source label is a file, not a name
    for k, line in enumerate(lines):
        a, _, rest = line.partition(",")
        hit = named.get(a.lower())
        if hit and (rest.startswith(PLACEHOLDERS) or rest.partition(",")[0] == labels.get(int(a, 16))):
            lines[k] = "%s,%s,%s" % (a, hit["name"], rest.partition(",")[2])
            renamed += 1
    with open(functions, "w", newline="") as fh:
        fh.writelines(lines)
    print("overrides: +%d rows, %d placeholders named; function map: %d renamed" % (added, placed, renamed))


def slot_evidence(r):
    return "inferred: class table slot %s of %s aligns with stock slot %s (%s)" % (
        r["slot"], r["class"], r["runtime_slot"], r["kind"])


def report(rows, ctrl):
    verdicts = collections.Counter(r["verdict"] for r in rows)
    kinds = collections.Counter(r["kind"] for r in rows if r["verdict"] == NAMED)
    out = ["| verdict | bodies |", "|---|---:|"]
    out += ["| %s | %d |" % kv for kv in sorted(verdicts.items(), key=lambda kv: (-kv[1], kv[0]))]
    out += ["| **all rows** | **%d** |" % len(rows), "", "| kind of named body | bodies |", "|---|---:|"]
    out += ["| %s | %d |" % kv for kv in sorted(kinds.items(), key=lambda kv: (-kv[1], kv[0]))]
    out += ["", "| alignment shifted by | literal agrees | literal disagrees |", "|---:|---:|---:|"]
    out += ["| %s | %s | %s |" % (r["shift"], r["agree"], r["disagree"]) for r in ctrl]
    return "\n".join(out)


def doc_block(path, text=None, mark=DOC_MARK):
    with open(path, encoding="utf-8") as fh:
        page = fh.read()
    head, rest = page.split(mark[0], 1)
    body, tail = rest.split(mark[1], 1)
    if text is None:
        return body.strip()
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("%s%s\n%s\n%s%s" % (head, mark[0], text, mark[1], tail))
    return None


# -- checks ------------------------------------------------------------------
def selftest():
    """A made-up hierarchy: one slot inserted, one ambiguous run, one fork-only class, one folded body."""
    def body(pops, count=20):
        return Body(count, "body", pops, ())
    stock_pops = {"?A@UBase@@X": 20, "?B@UBase@@X": 4, "?C@UBase@@X": 12, "?D@UBase@@X": 8, "?C@UKid@@X": 12,
                  "?E@UKid@@X": 16}
    stock = {"Base": ["?A@UBase@@X", "?B@UBase@@X", "?C@UBase@@X", "?D@UBase@@X"],
             "Kid": ["?A@UBase@@X", "?B@UBase@@X", "?C@UKid@@X", "?D@UBase@@X", "?E@UKid@@X"]}
    pops = {1: 20, 2: 4, 3: 24, 4: 12, 5: 8, 6: 12, 7: 16, 8: 8, 9: 0}
    image = {"Base": [1, 2, 3, 4, 5], "Kid": [1, 2, 3, 6, 5, 7], "Fork": [1, 2, 3, 4, 8], "X": [9], "Y": [9]}
    parent = {"Kid": "Base", "Fork": "Base"}
    al = Aligner(image, stock, parent, {k: body(v) for k, v in pops.items()},
                 {k: body(v) for k, v in stock_pops.items()})
    names = {k: ("FUN_%08x" % k, 64) for k in pops}
    rows = {int(r["address"], 16): r for r in propose(al, names, {"Base": "UBase", "Kid": "UKid"},
                                                      lambda b, s: "", 0.9)}
    want = {1: "UBase_A", 2: "UBase_B", 4: "UBase_C", 5: "UBase_D", 6: "UKid_C", 7: "UKid_E", 8: "UFork_D"}
    got = {k: r["name"] for k, r in rows.items() if r["verdict"] == NAMED}
    bad = [] if got == want else ["aligned %r, expected %r" % (got, want)]
    if rows.get(8, {}).get("kind") != "fork-class override" or rows.get(6, {}).get("kind") != "stock method":
        bad.append("kinds are wrong")
    folded = placements({"P": [1, 1], "Q": [2], "R": [2]}, {"P": [], "Q": [], "R": []})
    if len(folded[1]) != 2 or len(folded[2]) != 2:
        bad.append("folded bodies are not seen")
    # Two identical stock slots against one image slot cannot be told apart: neither may pass.
    if any(q > 0.9 for _i, _j, q in posteriors(lambda i, j: 1.0, 1, 2)):
        bad.append("an ambiguous slot got a confident posterior")
    return bad


def check(args):
    bad = selftest()
    rows, names = read_csv(args.out), function_names(args.functions)
    seen = collections.Counter(r["name"] for r in rows if r["verdict"] == NAMED)
    bad += ["%s is claimed %d times" % kv for kv in seen.items() if kv[1] > 1]
    have = {r["address"].lower(): r["name"] for r in read_csv(args.overrides)}
    for r in rows:
        a = int(r["address"], 16)
        if r["verdict"] != NAMED:
            continue
        if float(r["posterior"]) < args.min_posterior or r["literal"] == "disagree" or not r["name"]:
            bad.append("%s is named against the rules" % r["address"])
        if names.get(a, ("",))[0] != r["name"]:
            bad.append("%s is %s in the map, %s here" % (r["address"], names.get(a, ("absent",))[0], r["name"]))
        if have.get(r["address"]) != r["name"]:
            bad.append("%s has no override row" % r["address"])
    ctrl = {int(r["shift"]): r for r in read_csv(args.control)}
    if sorted(ctrl) != [-2, -1, 0, 1, 2]:
        bad.append("the control does not carry the five shifts")
    literal = collections.Counter(r["literal"] for r in rows if float(r["posterior"]) >= args.min_posterior)
    if ctrl and (literal["agree"], literal["disagree"]) != (int(ctrl[0]["agree"]), int(ctrl[0]["disagree"])):
        bad.append("the control's unshifted row does not count the rows' literals")
    if bad:
        print("FAIL lineage-vtable-names: " + "; ".join(bad[:8]))
        return 1
    print("ok   lineage-vtable-names: %d rows, %d named, each in the map and the overrides; synthetic cases pass"
          % (len(rows), sum(seen.values())))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xbe", help="default.xbe")
    ap.add_argument("--runtime", help="the UE2 Runtime 2226 System folder (Core.dll, Engine.dll)")
    ap.add_argument("--functions", default=FUNCTIONS)
    ap.add_argument("--overrides", default=OVERRIDES)
    ap.add_argument("-o", "--out", default=OUT)
    ap.add_argument("--control", default=CONTROL)
    ap.add_argument("--min-posterior", type=float, default=0.99)
    ap.add_argument("--write-doc", nargs="?", const=DOC)
    ap.add_argument("--apply", action="store_true", help="append the overrides and rename in the function map")
    ap.add_argument("--check", action="store_true", help="synthetic alignment and the committed artifact, no dump")
    ap.add_argument("--check-doc", nargs="?", const=DOC)
    args = ap.parse_args()
    if args.check:
        return check(args)
    if args.check_doc:
        if doc_block(args.check_doc) != report(read_csv(args.out), read_csv(args.control)):
            print("FAIL lineage-vtable-names: %s is stale" % os.path.relpath(args.check_doc, ROOT))
            return 1
        print("ok   lineage-vtable-names: the page matches the artifact")
        return 0
    if not args.xbe or not args.runtime:
        ap.error("--xbe and --runtime are required to generate")
    bad = selftest()
    if bad:
        sys.exit("selftest: " + "; ".join(bad))
    rows = generate(args)
    if args.apply:
        apply_names(rows, args.functions, args.overrides)
    if args.write_doc:
        doc_block(args.write_doc, report(read_csv(args.out), read_csv(args.control)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
