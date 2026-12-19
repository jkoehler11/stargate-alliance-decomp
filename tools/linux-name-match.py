#!/usr/bin/env python3
"""Names from the Linux clients of UT2004, matched across compilers (docs/LINUX_NAMES.md, PLAN 4.8).

Epic's Linux patches say they are stripped, but the client exports its symbols: about 12,000 functions with address and size, Karma and
the ordinary methods among them. The code is GCC's, so bytes cannot be compared with the game's. What both compilers keep is compared:

* offsets into structures, numbers, float constants and strings;
* which functions call which, once some are paired;
* source order: functions of one file stay neighbours.

Pairs start from names both sides have once. Three rules then add pairs, in turn, until nothing new comes:

* `global`  the best partner both ways in the whole program, well ahead of the second;
* `order`   the same number of functions lies between two paired neighbours on both sides;
* `local`   the best partner among the few functions between two paired neighbours.

Each build is matched alone: 3236 is from GCC 3.2.3, 3204 from GCC 2.95.3. A name is applied if both agree, or if one build has it and the
other has nothing against it, as the control allows (VERDICTS). The control hides a quarter of the known pairs, four times over.

    linux-name-match.py --xbe DUMP/default.xbe --client 3236=ut2004-bin --client 3204=ut2004-bin --write-doc [--apply]
    linux-name-match.py --check | --check-doc             # committed artifact, no dump
"""
import argparse
import bisect
import collections
import concurrent.futures
import csv
import importlib.util
import math
import os
import random
import re
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rn = _load("renderer_names", "renderer-names.py")
lv, lm, sn = rn.lv, rn.lm, rn.sn
INVENTORY = os.path.join(lv.ROOT, "inventory")
OUT, CONTROL = os.path.join(INVENTORY, "linux_names.csv"), os.path.join(INVENTORY, "linux_names_control.csv")
DOC = os.path.join(lv.ROOT, "docs", "LINUX_NAMES.md")
MARK = ("<!-- generated:linux-names -->", "<!-- /generated:linux-names -->")
COLUMNS = ["address", "size", "known_as", "name", "by_3236", "by_3204", "verdict"]
CONTROL_COLUMNS = ["pairs", "right", "wrong"]
BUILDS = ("3236", "3204")
FOLDS = 4
NAMED, SAME = "named", "known before"
BOTH = "both builds"
TAG = "matched with the Linux client of UT2004"
# Classes the Xbox build has its own counterpart of: the body pairs, the name does not fit.
PLATFORM = re.compile(r"SDL|ALAudio|OpenGL|Pixo|Linux|X11")
SOURCE_LABEL = re.compile(r"^(Core|Engine|D3DDrv|Fire|IpDrv|Gui|XboxDrv|XboxAudio)_\w+$")


# -- names -------------------------------------------------------------------
def old_mangling(symbol):
    """`Class::Method` of a GCC 2.95 symbol, the plain symbol if it is C, None if it is a template or a nested class."""
    m = re.match(r"_\._(\d+)(\w+)$", symbol)
    if m and len(m[2]) == int(m[1]):
        return "%s::~%s" % (m[2], m[2])
    m = re.match(r"(.*?)__C?(\d+)(\D\w*)$", symbol)
    if m and len(m[3]) >= int(m[2]):
        cls = m[3][:int(m[2])]
        return "%s::%s" % (cls, m[1] or cls) if not m[1].startswith("__") else None
    if re.search(r"__C?[tQH]\d?\w", symbol) or symbol.startswith("_._"):
        return None
    m = re.match(r"(\w+?)__F\w*$", symbol)
    return m[1] if m else symbol


def short_name(text):
    """The map's spelling of a demangled name: `Class_Method`, `ctor_X`, `dtor_X` without the A or U of an object class."""
    m = re.match(r"\w+\* Cast<(\w+)>\(", text)
    if m:
        return "Cast_" + m[1]
    parts = re.sub(r"\(.*", "", text).split("::")
    if "<" in text or len(parts) > 2 or not re.fullmatch(r"~?\w+", parts[-1]):
        return None
    if len(parts) == 1:
        return parts[0]
    cls, method = parts
    bare = cls[1:] if re.match(r"[AU][A-Z]", cls) else cls
    if method == cls:
        return "ctor_" + bare
    if method == "~" + cls:
        return "dtor_" + bare
    if method.endswith(cls) and re.match(r"(InitializePrivate|GetPrivate)?StaticClass", method):
        method = method[:-len(cls)]
    return "%s_%s" % (cls, method)


# -- the two programs ----------------------------------------------------------
Function = collections.namedtuple("Function", "features calls length")


def text_of(blob):
    """A string of either width. Three characters or more, so that a float is rarely taken for one."""
    m = re.match(rb"(?:[\x20-\x7e\t\n]\0){3,}\0\0", blob)
    if m:
        return m.group()[:-2].replace(b"\0", b"").decode()
    m = re.match(rb"[\x20-\x7e\t\n]{3,}\0", blob)
    return m.group()[:-1].decode() if m else None


def features(insns, read, constant, address, starts):
    """What survives a change of compiler. `insns`: [(op, args)] with absolute targets."""
    out, calls = collections.Counter(), []
    frame = any(op == "mov" and a == "ebp,esp" for op, a in insns[:6])
    for op, args in insns:
        if op in ("call", "jmp") and re.fullmatch(r"(0x)?[0-9a-f]+", args):
            if int(args, 16) in starts:
                calls.append(int(args, 16))
            continue
        if op[0] == "j":
            continue
        for regs, value in re.findall(r"\[([a-z]{3}(?:[+*][a-z0-9]{1,3})*)\+0x([0-9a-f]+)\]", args):
            if "esp" not in regs and not ("ebp" in regs and frame) and not address(int(value, 16)):
                out["offset", int(value, 16)] += 1
        for value in re.findall(r"(?:ds:|[^x\w\[+-]|^|,)0x([0-9a-f]{5,8})\b", args):
            value = int(value, 16)
            if not address(value):
                out["number", value] += 1
                continue
            blob, wide = read(value, 400), "QWORD" in args
            text = text_of(blob)
            if text:
                out["text", text] += 1
            elif (op[0] == "f" or op.endswith(("ss", "ps"))) and constant(value) and len(blob) >= 8:
                number = struct.unpack("<d" if wide else "<f", blob[:8 if wide else 4])[0]
                out["float", float("%.5g" % number) if number == number else 0] += 1
        if not args.startswith("esp"):
            for value in re.findall(r",0x([0-9a-f]{2,4})$", args):
                out["number", int(value, 16)] += 1
    return Function(out, tuple(calls), len(insns))


def game(path, functions):
    xbe = _load("xbe", "xbe.py").Xbe(path)
    spans = [(s.name.strip("\0"), s.va, s.va + s.vsize, s.va + s.fsize) for s in xbe.sections]

    def read(va, n):
        return next((xbe.read_va(va, min(n, end - va)) for _n, start, _z, end in spans if start <= va < end), b"")
    low, high = min(s[1] for s in spans), max(s[2] for s in spans)
    constants = [(s[1], s[2]) for s in spans if s[0] == ".rdata"]
    out = {}
    code = sn.disassemble({va: (va, xbe.read_va(va, n)) for va, (_n, n) in functions.items() if n > 0})
    for va, body in code.items():
        insns = [(op, hex((int(a, 16) - base + va) & 0xFFFFFFFF) if op in ("call", "jmp") and re.fullmatch(r"0x[0-9a-f]+", a) else a)
                 for op, a, _off, base in body]
        out[va] = features(insns, read, lambda v: any(a <= v < z for a, z in constants), lambda v: low <= v < high, functions)
    return out


def client(path):
    """({va: Function}, {va: names}, {va: size}) of an ELF client, from its dynamic symbols. The file is read and never run."""
    with open(path, "rb") as fh:
        data = fh.read()
    if data[:5] != b"\x7fELF\x01":
        sys.exit("%s is no 32-bit ELF file" % path)
    table, count = struct.unpack_from("<I", data, 28)[0], struct.unpack_from("<H", data, 44)[0]
    load = [p for p in (struct.unpack_from("<8I", data, table + 32 * i) for i in range(count)) if p[0] == 1]

    def read(va, n):
        return next((data[p[1] + va - p[2]:p[1] + va - p[2] + min(n, p[2] + p[4] - va)] for p in load if p[2] <= va < p[2] + p[4]), b"")
    low, high = load[0][2], max(p[2] + p[5] for p in load)
    symbols, sizes = collections.defaultdict(list), collections.Counter()
    for line in subprocess.run(["nm", "-DS", "--defined-only", path], capture_output=True, text=True, check=True).stdout.splitlines():
        p = line.split(" ")
        if len(p) == 4 and p[2] in "TtWw":
            symbols[int(p[0], 16)].append(p[3].partition("@")[0])
            sizes[int(p[0], 16)] = max(sizes[int(p[0], 16)], int(p[1], 16))
    flat = sorted({s for v in symbols.values() for s in v})
    if any(s.startswith("_ZN") for s in flat):
        texts = subprocess.run(["c++filt"], input="\n".join(flat), capture_output=True, text=True, check=True).stdout.splitlines()
    else:
        texts = [old_mangling(s) for s in flat]
    spelled = {s: t and short_name(t) for s, t in zip(flat, texts)}
    for s in flat:  # the deleting destructor; the second copies of a constructor and a destructor
        if re.search(r"D0Ev$", s) and spelled[s]:
            spelled[s] = "deleting_" + spelled[s]
        elif re.search(r"[CD]2E\w*$", s) and re.sub(r"([CD])2(E\w*)$", r"\g<1>1\2", s) in spelled:
            spelled[s] = None
    names = {va: {spelled[s] for s in v} - {None} for va, v in symbols.items()}
    starts, body = sorted(symbols), collections.defaultdict(list)
    dump = subprocess.Popen(["objdump", "-d", "-Mintel", "--no-show-raw-insn", path], stdout=subprocess.PIPE, text=True)
    for line in dump.stdout:
        m = re.match(r"\s*([0-9a-f]+):\t(\S+)\s*(.*)", line)
        if m:
            i = bisect.bisect_right(starts, int(m[1], 16)) - 1
            if i >= 0 and int(m[1], 16) < starts[i] + sizes[starts[i]]:
                body[starts[i]].append((m[2], re.sub(r"\s*<.*", "", m[3])))
    first = (load[0][2], load[0][2] + load[0][4])
    return {va: features(b, read, lambda v: first[0] <= v < first[1], lambda v: low <= v < high, symbols) for va, b in body.items()}, names, sizes


# -- matching ------------------------------------------------------------------
class Matcher:
    def __init__(self, left, right, right_sizes):
        self.l, self.r = left, right
        self.lo, self.ro = sorted(left), sorted(right)
        self.ri = {b: i for i, b in enumerate(self.ro)}
        self.lc, self.rc = self.callers(left), self.callers(right)
        # A space between two exported functions holds a private one: the order rule must not count across it.
        self.holes = [0]
        for a, b in zip(self.ro, self.ro[1:]):
            self.holes.append(self.holes[-1] + (b - a - right_sizes[a] >= 24))
        seen = collections.Counter(k for side in (left, right) for f in side.values() for k in f.features)
        self.total = len(left) + len(right)
        self.rare = {k: max(0.1, math.log(self.total / n) - 1) for k, n in seen.items()}

    @staticmethod
    def callers(side):
        out = collections.defaultdict(set)
        for va, f in side.items():
            for to in f.calls:
                out[to].add(va)
        return out

    def weights(self, side, callers, va, number):
        """Features by weight. A call counts once its other end is paired; `number` gives both ends one identity."""
        out = {k: self.rare[k] * (1 + 0.3 * min(n - 1, 3)) for k, n in side[va].features.items()}
        for to in set(side[va].calls):
            if to in number:
                out["calls", number[to]] = 1.6 * max(0.5, math.log(self.total / (1 + len(callers[to]))) - 1)
        for by in callers.get(va, ()):
            if by in number:
                out["called by", number[by]] = 1.6 * max(0.5, math.log(self.total / (1 + len(set(side[by].calls)))) - 1)
        return out

    def whole(self, pairs, least=0.45, margin=1.35, weight=14):
        """The `global` rule, once over everything that is not paired yet."""
        back = {b: b for b in pairs.values()}
        left = {a: self.weights(self.l, self.lc, a, pairs) for a in self.l if a not in pairs}
        right = {b: self.weights(self.r, self.rc, b, back) for b in self.r if b not in back}
        index, size = collections.defaultdict(list), {b: sum(w.values()) for b, w in right.items()}
        for b, w in right.items():
            for k, v in w.items():
                index[k].append((b, v))
        best, rivals = {}, collections.defaultdict(list)
        for a, w in left.items():
            mass, common = sum(w.values()), collections.Counter()
            if mass < weight:
                continue
            for k, v in w.items():
                if len(index.get(k, ())) < 1500:
                    for b, u in index.get(k, ()):
                        common[b] += min(u, v)
            top = sorted(((2 * v / (mass + size[b]), v, b) for b, v in common.items() if v >= 0.6 * weight), reverse=True)[:3]
            if top:
                best[a] = top
            for s, _v, b in top:
                rivals[b].append((s, a))
        out = {}
        for a, top in best.items():
            s, v, b = top[0]
            mine = sorted(rivals[b], reverse=True)
            second = max(top[1][0] if len(top) > 1 else 0, mine[1][0] if len(mine) > 1 else 0)
            if mine[0][1] == a and s >= least and v >= weight and s >= margin * second:
                out[a] = b
        return out

    def gaps(self, pairs, longest):
        """(functions here, functions there, holes) between neighbours that are both paired."""
        at = [i for i, a in enumerate(self.lo) if a in pairs]
        for i, j in zip(at, at[1:]):
            p, q = self.ri[pairs[self.lo[i]]], self.ri[pairs[self.lo[j]]]
            if 1 < j - i <= longest and 1 < q - p <= longest and self.lo[j] - self.lo[i] < 0x10000:
                yield self.lo[i + 1:j], self.ro[p + 1:q], self.holes[q] - self.holes[p]

    def order(self, pairs):
        out, taken = {}, set(pairs.values())
        for here, there, holes in self.gaps(pairs, 13):
            if len(here) != len(there) or holes or taken & set(there):
                continue
            for a, b in zip(here, there):
                f, g = self.l[a], self.r[b]
                union = sum((f.features | g.features).values())
                alike = sum((f.features & g.features).values()) / union if union else None
                mine, theirs = {pairs[t] for t in f.calls if t in pairs}, set(g.calls)
                hit, miss = len(mine & theirs), len(mine - theirs) + len((theirs & taken) - mine)
                if (alike is None or alike >= 0.3 or hit and not miss) and miss <= hit and 0.4 < f.length / max(1, g.length) < 2.5:
                    out[a] = b
        return out

    def likeness(self, a, b, pairs, taken):
        f, g = self.l[a], self.r[b]
        same = sum(self.rare[k] * min(f.features[k], g.features[k], 3) for k in f.features.keys() & g.features.keys())
        mass = sum(self.rare[k] * min(n, 3) for side in (f, g) for k, n in side.features.items())
        for mine, theirs in ((set(f.calls), set(g.calls)), (self.lc[a], self.rc[b])):
            here, there = {pairs[t] for t in mine if t in pairs}, {t for t in theirs if t in taken}
            same += 5 * len(here & there)
            mass += 5 * (len(here) + len(there))
        size = min(f.length, g.length) / max(f.length, g.length, 1)
        return (2 * same / mass if mass else 0) * (0.6 + 0.4 * min(1, 1.6 * size)), same

    def local(self, pairs):
        out, taken = {}, set(pairs.values())
        for here, there, _holes in self.gaps(pairs, 40):
            there = [b for b in there if b not in taken]
            grade = {(a, b): self.likeness(a, b, pairs, taken) for a in here for b in there}
            for a in here:
                top = sorted(((grade[a, b][0], b) for b in there), reverse=True)
                if not top or top[0][0] < 0.4 or grade[a, top[0][1]][1] < 5:
                    continue
                second = max([s for s, _b in top[1:2]] + [grade[c, top[0][1]][0] for c in here if c != a], default=0)
                if top[0][0] >= 1.3 * second:
                    out[a] = top[0][1]
        return out

    def run(self, seeds):
        """{a: b} and {a: rule}."""
        pairs, rule = dict(seeds), {a: "name" for a in seeds}

        def add(found, name):
            once = collections.Counter(found.values())
            new = {a: b for a, b in found.items() if once[b] == 1}
            pairs.update(new)
            rule.update({a: name for a in new})
            return len(new)
        while True:
            before = len(pairs)
            while add(self.whole(pairs), "global") > 5:
                pass
            for step, name in ((self.order, "order"), (self.local, "local"), (self.order, "order")):
                add(step(pairs), name)
            if len(pairs) - before < 10:
                return pairs, rule


def seeds_of(functions, names, left):
    here, there = collections.defaultdict(set), collections.defaultdict(set)
    for va in left:
        here[functions[va][0]].add(va)
    for va, v in names.items():
        for n in v:
            there[n].add(va)
    return {next(iter(v)): next(iter(there[n])) for n, v in here.items() if len(v) == 1 and len(there.get(n, ())) == 1}


def job(args):
    """One build, with one part of the known pairs hidden (or none): {va: (names, rule)} for every pair that was not given."""
    left, (right, names, sizes), seeds, hidden = args
    pairs, rule = Matcher(left, right, sizes).run({a: b for a, b in seeds.items() if a not in hidden})
    return {a: ("|".join(sorted(names[b])) or "?", rule[a]) for a, b in pairs.items() if rule[a] != "name"}


# -- verdicts --------------------------------------------------------------------
def combine(a, b):
    """How two builds' answers read together: (name or '', class of evidence)."""
    one, two = (a or ("", ""))[0], (b or ("", ""))[0]
    common = set(one.split("|")) & set(two.split("|")) - {"", "?"}
    if common:
        return (next(iter(common)) if len(common) == 1 else ""), BOTH
    if one and two:
        return "", "the builds disagree"
    if not one and not two:
        return "", ""
    name, rule = a or b
    return ("" if name == "?" or "|" in name else name), "%s alone, %s" % (BUILDS[0] if a else BUILDS[1], rule)


def generate(args):
    functions = lv.function_names(args.functions)
    before = {r["address"]: r["known_as"] for r in lv.read_csv(args.out)} if os.path.exists(args.out) else {}
    # What this tool named is no seed for it.
    functions = {va: (before.get("0x%08x" % va, n), s) if n and before.get("0x%08x" % va) else (n, s) for va, (n, s) in functions.items()}
    left = game(args.xbe, functions)
    clients = {label: client(path) for label, path in (c.split("=", 1) for c in args.client)}
    if set(clients) != set(BUILDS):
        sys.exit("--client 3236=... and --client 3204=... are both needed")
    seeds = {label: seeds_of(functions, clients[label][1], left) for label in BUILDS}
    known = sorted(set(seeds[BUILDS[0]]) | set(seeds[BUILDS[1]]))
    random.Random(1).shuffle(known)
    folds = [set(known[i::FOLDS]) for i in range(FOLDS)] + [set()]
    with concurrent.futures.ProcessPoolExecutor() as pool:
        done = list(pool.map(job, [(left, clients[label], seeds[label], hidden) for hidden in folds for label in BUILDS]))
    tally = collections.Counter()
    for i, hidden in enumerate(folds[:-1]):
        for va in hidden:
            got, kind = combine(done[2 * i].get(va), done[2 * i + 1].get(va))
            if kind:
                tally[kind, not got and "wrong" or ("right" if got == functions[va][0] else "wrong")] += 1
    control = [{"pairs": k, "right": tally[k, "right"], "wrong": tally[k, "wrong"]} for k in sorted({k for k, _v in tally})]
    sure = {c["pairs"] for c in control if c["right"] >= 10 and c["wrong"] <= 0.02 * (c["right"] + c["wrong"])}
    rows, a, b = [], done[-2], done[-1]
    for va in sorted(set(a) | set(b)):
        name, kind = combine(a.get(va), b.get(va))
        known_as = functions[va][0]
        row = {"address": "0x%08x" % va, "size": functions[va][1], "known_as": known_as, "name": name}
        row.update({"by_" + label: "%s (%s)" % x[va] if va in x else "" for label, x in zip(BUILDS, (a, b))})
        if PLATFORM.search(name):
            row["verdict"] = "refused: a class of the Linux build"
        elif name.endswith("_Parms"):
            row["verdict"] = "refused: the parameters of an event"
        elif not name:
            row["verdict"] = "refused: " + (kind if kind == "the builds disagree" else "a template or several names")
        elif name == known_as:
            row["verdict"] = SAME
        elif not rn.PLACEHOLDER.match(known_as):
            row["verdict"] = ("source label" if SOURCE_LABEL.match(known_as) else "differs from the map") + ": " + kind
        else:
            row["verdict"] = "%s: %s" % (NAMED if kind in sure else "refused", kind)
        rows.append(row)
    taken = collections.Counter(n for n, _s in functions.values()) + collections.Counter(r["name"] for r in rows if r["verdict"].startswith(NAMED))
    for r in rows:
        if r["verdict"].startswith(NAMED) and taken[r["name"]] > 1:
            r["verdict"] = "refused: the name is taken"
    return rows, control


def evidence(r):
    return "inferred: %s: 3236 %s; 3204 %s; see tools/linux-name-match.py" % (TAG, r["by_3236"] or "no match", r["by_3204"] or "no match")


def apply(rows, args):
    """`_vtN` placeholders are renamed in the repair row that made them, or by a rename row; see renderer-names.py."""
    rn.apply([dict(r, verdict=rn.NAMED) for r in rows if r["verdict"].startswith(NAMED)], {}, args, evidence)


def report(rows, control):
    n = collections.Counter(r["verdict"] for r in rows)
    out = ["| verdict | functions |", "|---|---:|"] + ["| %s | %d |" % x for x in sorted(n.items(), key=lambda x: (-x[1], x[0]))]
    out += ["", "| control: known pairs that were hidden | right | wrong |", "|---|---:|---:|"]
    return "\n".join(out + ["| %(pairs)s | %(right)s | %(wrong)s |" % c for c in control])


def check(args):
    rows, names = lv.read_csv(args.out), lv.function_names(args.functions)
    bad = [r["address"] for r in rows if r["verdict"].startswith(NAMED) and names.get(int(r["address"], 16), ("",))[0] != r["name"]]
    bad += [n for n, k in collections.Counter(r["name"] for r in rows if r["verdict"].startswith(NAMED)).items() if k > 1]
    for symbol, want in (("Trace__6AActorP6AActor", "AActor_Trace"), ("_._5UPawn", "dtor_Pawn"), ("__10FOutBunchP8UChannel", "ctor_FOutBunch"),
                         ("McdModelCreate", "McdModelCreate"), ("appSin__Fd", "appSin"), ("Empty__t6TArray1Z4FooBari", None)):
        text = old_mangling(symbol)
        if (text and short_name(text)) != want:
            bad.append(symbol)
    if bad or not rows:
        print("FAIL linux-name-match: %s" % ", ".join(bad[:8]))
        return 1
    print("ok   linux-name-match: %d named of %d matched" % (sum(r["verdict"].startswith(NAMED) for r in rows), len(rows)))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xbe")
    ap.add_argument("--client", action="append", default=[], metavar="BUILD=ut2004-bin")
    ap.add_argument("--functions", default=lv.FUNCTIONS)
    ap.add_argument("--overrides", default=lv.OVERRIDES)
    ap.add_argument("-o", "--out", default=OUT)
    ap.add_argument("--control", default=CONTROL)
    ap.add_argument("--write-doc", nargs="?", const=DOC)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--check-doc", nargs="?", const=DOC)
    args = ap.parse_args()
    if args.check:
        return check(args)
    if args.check_doc:
        ok = lv.doc_block(args.check_doc, mark=MARK) == report(lv.read_csv(args.out), lv.read_csv(args.control))
        print("ok   linux-name-match: the page matches the artifacts" if ok else "FAIL linux-name-match: %s is stale" % os.path.relpath(args.check_doc, lv.ROOT))
        return not ok
    if not args.xbe or not args.client:
        ap.error("--xbe and --client are required to generate")
    rows, control = generate(args)
    lv.write_csv(args.out, COLUMNS, rows)
    lv.write_csv(args.control, CONTROL_COLUMNS, control)
    if args.apply:
        apply(rows, args)
    if args.write_doc:
        lv.doc_block(args.write_doc, report(lv.read_csv(args.out), lv.read_csv(args.control)), MARK)
    return 0


if __name__ == "__main__":
    sys.exit(main())
