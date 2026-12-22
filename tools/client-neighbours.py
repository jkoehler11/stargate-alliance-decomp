#!/usr/bin/env python3
"""Names from the Linux client of UT2004 3236, by who calls a function, whom it calls and which strings it uses (docs/LINUX_NAMES.md, PLAN 4.8).

tools/linux-name-match.py compares the order of calls. This tool ignores order. Each function of the image is scored against each named
function of the client by the callers, callees and strings they share. A rare neighbour counts more than a common one, and what only one of the
two has counts against. A name is given when

* the function is the best for the name and the name the best for the function, both by a clear margin;
* the sizes are in proportion;
* they share two of the three kinds (callers, callees, strings) and the score is at least NEAR; or linux-name-match had seen the same name, and the score is at least
  BOTH.

* a method of a class with a class table is in no table of a class that does not inherit from it.

Names found are neighbours in the next round. A run starts without the names it gave before. More named neighbours can lower a score, so a name
given before keeps its row, with the figures of that run, while it is still the best match.

The names of a first run were read against the code, and MISTAKEN holds the ones that were wrong and still pass the rules.

Control: the same rules on functions whose name came from somewhere else than a client, each with its own name hidden.

    client-neighbours.py --xbe DUMP/default.xbe --client ut2004-bin --write-doc [--apply]
    client-neighbours.py --check | --check-doc             # committed artifact, no dump
"""
import argparse
import bisect
import collections
import importlib.util
import math
import os
import re
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import source_labels  # noqa: E402


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, filename))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


rn, lnm = _load("renderer_names", "renderer-names.py"), _load("linux_name_match", "linux-name-match.py")
lv = rn.lv
INVENTORY = os.path.join(lv.ROOT, "inventory")
OUT, CONTROL, ORDER = (os.path.join(INVENTORY, n) for n in ("client_neighbours.csv", "client_neighbours_control.csv", "linux_names.csv"))
DOC = os.path.join(lv.ROOT, "docs", "LINUX_NAMES.md")
MARK = ("<!-- generated:client-neighbours -->", "<!-- /generated:client-neighbours -->")
COLUMNS = ["address", "size", "name", "round", "rule", "score", "margin", "callers", "callees", "strings", "size_ratio", "verdict"]
CONTROL_COLUMNS = ["address", "known_as", "name", "rule", "verdict"]
NAMED, TAG = "named", "the same callers, callees and strings as in the Linux client of UT2004 3236"
TEXT = (0x11000, 0x34D000)
NEAR, NEAR_GAP, BOTH, BOTH_GAP = 0.5, 0.3, 0.4, 0.2
RIVAL = 0.2          # how far behind the next function for the same name must be
SIZES = (0.25, 1.6)  # the image's body over the client's
COMMON = 400         # a neighbour of this many functions says nothing
NOT_OURS = re.compile(r"PrivateStaticClass|^non-virtual|SDL|Linux|(?:^|_)A?ONS|^Cast_|<|_xpad|ALAudio")
RULES = {"neighbours": "neighbours and strings alone", "order": "and linux-name-match had the same name"}
LINE = re.compile(r"\s*([0-9a-f]+):\s+(\S+)\s*(.*)")


# Read by hand: the score is good and the code is another function's.
MISTAKEN = {
    0x000AB1E0: "the cofactors of a matrix, returned as a matrix; a constructor of FBoxCheckInfo has it inside",
    0x001E0420: "fills an object from a pointer and an index; FMemStack::PushBytes is inside it",
}


def wide(blob):
    """The 16-bit string at the start of `blob`. Both builds use 16-bit characters."""
    out = bytearray()
    for i in range(0, len(blob) - 1, 2):
        if blob[i + 1] or not (32 <= blob[i] < 127 or blob[i] == 0):
            return ""
        if not blob[i]:
            return out.decode() if len(out) > 2 else ""
        out.append(blob[i])
    return ""


def plain(text):
    return re.sub(r"\s+", " ", text.strip().lower())


def disassemble(args):
    done = subprocess.run(["objdump", "-Mintel", "--no-show-raw-insn", *args], capture_output=True, text=True, check=True)
    return [(int(m[1], 16), m[2], m[3]) for m in map(LINE.match, done.stdout.splitlines()) if m]


def graph(code, bodies, string):
    """{start: (callees, strings)} for `bodies`, {start: size}."""
    starts, out = sorted(bodies), collections.defaultdict(lambda: (set(), set()))
    for at, op, text in code:
        i = bisect.bisect_right(starts, at) - 1
        if i < 0 or at >= starts[i] + bodies[starts[i]]:
            continue
        me = starts[i]
        if op in ("call", "jmp"):
            m = re.match(r"(?:0x)?([0-9a-f]+)(?:\s|$)", text)
            if m and int(m[1], 16) in bodies and int(m[1], 16) != me:
                out[me][0].add(int(m[1], 16))
        for h in re.findall(r"0x([0-9a-f]{6,8})\b", text):
            found = string(int(h, 16))
            if found:
                out[me][1].add(plain(found))
    return out


def read_client(path):
    """{name: [callers, callees, strings, size]} by the map's spelling of the names. Overloads are one."""
    names, bodies = {}, {}
    for line in subprocess.run(["llvm-nm", "-DC", "--defined-only", "--print-size", path], capture_output=True, text=True, check=True).stdout.splitlines():
        m = re.match(r"([0-9a-f]+) ([0-9a-f]+) [TtWw] (.*)", line)
        if m:
            bodies[int(m[1], 16)] = int(m[2], 16)
            short = lnm.short_name(m[3])
            if short and "<" not in short:
                names[int(m[1], 16)] = short
    with open(path, "rb") as fh:
        raw = fh.read()
    head, count = struct.unpack_from("<I", raw, 28)[0], struct.unpack_from("<H", raw, 44)[0]
    parts = [s for s in (struct.unpack_from("<8I", raw, head + 32 * i) for i in range(count)) if s[0] == 1]
    text = {}

    def string(va):
        if va not in text:
            part = next((s for s in parts if s[2] <= va < s[2] + s[4]), None)
            text[va] = wide(raw[part[1] + va - part[2]:part[1] + va - part[2] + 400]) if part else ""
        return text[va]
    out = collections.defaultdict(lambda: [set(), set(), set(), 0])
    for va, (callees, strings) in graph(disassemble(["-d", path]), bodies, string).items():
        if va not in names:
            continue
        me = out[names[va]]
        me[2] |= strings
        for t in callees & names.keys():
            me[1].add(names[t])
            out[names[t]][0].add(names[va])
    for va, name in names.items():
        out[name][3] = max(out[name][3], bodies[va])
    return dict(out)


def read_image(path, functions):
    """{va: (callers, callees, strings)}, as addresses."""
    xbe = _load("xbe", "xbe.py").Xbe(path)
    bodies = {va: max(f[1], 1) for va, f in functions.items() if TEXT[0] <= va < TEXT[1]}
    text = {}

    def string(va):
        if va not in text:
            at = xbe.section_for(va)
            text[va] = wide(xbe.read_va(va, min(400, at.va + at.fsize - va))) if va >= TEXT[1] and at and va < at.va + at.fsize else ""
        return text[va]
    with tempfile.NamedTemporaryFile() as fh:
        fh.write(xbe.read_va(TEXT[0], TEXT[1] - TEXT[0]))
        fh.flush()
        found = graph(disassemble(["-D", "-bbinary", "-mi386", "--adjust-vma=%d" % TEXT[0], fh.name]), bodies, string)
    out = {va: (set(), found[va][0], found[va][1]) for va in bodies}
    for va in bodies:
        for t in out[va][1]:
            out[t][0].add(va)
    return out


class Matcher:
    def __init__(self, client, image, names, sizes, seen):
        self.client, self.image, self.names, self.sizes, self.seen = client, image, names, sizes, seen
        self.has = collections.defaultdict(set)
        for name, (callers, callees, strings, _size) in client.items():
            for kind, group in enumerate((callers, callees, strings)):
                for x in group:
                    self.has[kind, x].add(name)

    def weight(self, key):
        return math.log(len(self.client) / len(self.has[key])) if key in self.has else 0

    def near(self, va):
        """What a function has, as the keys the client's names are filed under."""
        callers, callees, strings = self.image[va]
        return [{(0, self.names[x]) for x in callers if x in self.names}, {(1, self.names[x]) for x in callees if x in self.names}, {(2, x) for x in strings}]

    def rank(self, va, taken):
        keys = set().union(*self.near(va))
        score, mine = collections.Counter(), sum(map(self.weight, keys))
        for key in keys:
            if key in self.has and len(self.has[key]) < COMMON:
                for name in self.has[key]:
                    if name not in taken or name == self.names.get(va):
                        score[name] += self.weight(key)
        out = []
        for name, got in score.items():
            callers, callees, strings, _size = self.client[name]
            theirs = sum(self.weight((0, x)) for x in callers if x in taken) + sum(self.weight((1, x)) for x in callees if x in taken) + \
                sum(self.weight((2, x)) for x in strings)
            out.append((2 * got / (theirs + mine) * min(1, got / 12), name))
        return sorted(out, reverse=True)[:2]

    def pick(self, vas):
        """{va: row} for the functions among `vas` that get a name."""
        taken, best, by = set(self.names.values()), {}, collections.defaultdict(list)
        for va in vas:
            ranked = self.rank(va, taken)
            if ranked:
                best[va] = (ranked[0][0], ranked[0][0] - (ranked[1][0] if len(ranked) > 1 else 0), ranked[0][1])
                by[ranked[0][1]].append((ranked[0][0], va))
        out = {}
        for va, (score, gap, name) in best.items():
            ratio = self.sizes[va] / max(self.client[name][3], 1)
            rival = max((s for s, w in by[name] if w != va), default=0)
            if NOT_OURS.search(name) or not SIZES[0] <= ratio <= SIZES[1] or score - rival < RIVAL:
                continue
            shared = [sum(name in self.has[k] for k in group if k in self.has) for group in self.near(va)]
            rule = "order" if name in self.seen.get(va, ()) and score >= BOTH and gap >= BOTH_GAP else \
                "neighbours" if sum(map(bool, shared)) > 1 and score >= NEAR and gap >= NEAR_GAP else None
            if rule:
                out[va] = {"address": "0x%08x" % va, "size": self.sizes[va], "name": name, "rule": rule, "score": "%.2f" % score, "margin": "%.2f" % gap,
                           "callers": shared[0], "callees": shared[1], "strings": shared[2], "size_ratio": "%.2f" % ratio, "verdict": NAMED}
        return out


def misplaced(args, xbe):
    """A test of (address, name): whether a class table has the function in a class that does not inherit from the name's class."""
    classes = {int(r["table_va"], 16): r["class"] for r in lv.read_csv(lv.TABLE_NAMES)}
    parents = {int(r["table_va"], 16): int(r["parent_va"], 16) for r in lv.read_csv(lv.EDGES) if r["parent_va"]}
    holders = collections.defaultdict(set)
    for r in lv.read_csv(lv.TABLES):
        table = int(r["table_va"], 16)
        if table in classes:
            for va in struct.unpack("<%dI" % int(r["slots"]), xbe.read_va(table, 4 * int(r["slots"]))):
                holders[va].add(table)
    known = set(classes.values())

    def test(va, name):
        owner = re.match(r"[UA]([A-Za-z0-9]+)_", name)
        if not owner or owner[1] not in known:
            return False
        for table in holders.get(va, ()):
            chain = [table]
            while chain[-1] in parents and parents[chain[-1]] not in chain:
                chain.append(parents[chain[-1]])
            if owner[1] not in {classes.get(t) for t in chain}:
                return True
        return False
    return test


def same(ours, theirs):
    """One function under two spellings: the map writes many script natives without their class."""
    short = re.search(r"(?:^|_)(exec\w+)$", theirs)
    return ours == theirs or bool(short) and ours == short[1]


def generate(args):
    functions, labels = lv.function_names(args.functions), source_labels.load()
    before = lv.read_csv(args.out) if os.path.exists(args.out) else []
    mine = {int(r["address"], 16) for r in before}
    said = {int(r["address"], 16): " ".join(str(v) for v in r.values()) for r in lv.read_csv(args.overrides)}
    seen = {int(r["address"], 16): {re.sub(r" \(.*", "", r["by_" + b]) for b in lnm.BUILDS} - {"", "?"} for r in lv.read_csv(ORDER)}
    for r in before:  # linux-name-match drops a row once the map has its name
        if r["rule"] == "order":
            seen.setdefault(int(r["address"], 16), set()).add(r["name"])
    names = {va: n for va, (n, _s) in functions.items() if va not in mine and not rn.PLACEHOLDER.match(n) and labels.get(va) != n and not n.startswith("thunk_")}
    image, sizes = read_image(args.xbe, functions), {va: f[1] for va, f in functions.items()}
    wrong_class = misplaced(args, _load("xbe", "xbe.py").Xbe(args.xbe))
    m = Matcher(read_client(args.client), image, dict(names), sizes, seen)
    control = [{"address": r["address"], "known_as": names[va], "name": r["name"], "rule": r["rule"], "verdict": "right" if same(names[va], r["name"]) else "wrong"}
               for va, r in sorted(m.pick([va for va in image if va in names and "linux-name-match" not in said.get(va, "")]).items())
               if not wrong_class(va, r["name"])]
    jumps = {va for va, (n, _s) in functions.items() if n.startswith("thunk_")}  # named after their target
    rows, turn = {}, 0
    while True:
        turn += 1
        fresh = {va: r for va, r in m.pick([va for va in image if va not in m.names and va not in jumps and va not in MISTAKEN]).items() if not wrong_class(va, r["name"])}
        if not fresh:
            break
        for va, r in fresh.items():
            rows[va] = dict(r, round=turn)
            m.names[va] = r["name"]
    taken = set(m.names.values())
    for r in before:
        va = int(r["address"], 16)
        if va in m.names or va not in image or va in MISTAKEN or r["name"] in taken or wrong_class(va, r["name"]):
            continue
        if [name for _score, name in m.rank(va, taken)][:1] == [r["name"]]:
            rows[va] = r
    return [rows[va] for va in sorted(rows)], control


def evidence(r):
    return "%s: %s callers, %s callees, %s strings, score %s; see tools/client-neighbours.py" % (TAG, r["callers"], r["callees"], r["strings"], r["score"])


def report(rows, control):
    out = ["| rule | named | control right | control wrong |", "|---|---:|---:|---:|"]
    for rule, what in RULES.items():
        n = collections.Counter(r["verdict"] for r in control if r["rule"] == rule)
        out.append("| %s | %d | %d | %d |" % (what, sum(r["rule"] == rule for r in rows), n["right"], n["wrong"]))
    wrong = [r for r in control if r["verdict"] == "wrong"]
    if wrong:
        out += ["", "| control, wrong or another spelling | in the map | this tool |", "|---|---|---|"]
        out += ["| `%s` | `%s` | `%s` |" % (r["address"], r["known_as"], r["name"]) for r in wrong]
    return "\n".join(out)


def check(args):
    rows, control, names = lv.read_csv(args.out), lv.read_csv(args.control), lv.function_names(args.functions)
    bad = ["%s does not have its name in the map" % r["address"] for r in rows if names.get(int(r["address"], 16), ("",))[0] != r["name"]]
    bad += ["%s is named against the rule" % r["address"] for r in rows if not float(r["score"]) >= (NEAR if r["rule"] == "neighbours" else BOTH) - 0.005]
    listed = {r["address"] for r in rows}
    bad += ["%s has a name from here and no row" % r["address"] for r in lv.read_csv(args.overrides) if TAG in r["evidence"] and r["address"].lower() not in listed]
    twice = collections.Counter(n for n, _s in names.values())
    bad += ["%s has a name of another function" % r["address"] for r in rows if twice[r["name"]] > 1]
    wrong = sum(r["verdict"] == "wrong" for r in control)
    if wrong * 40 > len(control):
        bad.append("%d of %d controls are wrong" % (wrong, len(control)))
    if bad or not rows:
        print("FAIL client-neighbours: " + "; ".join(bad[:8]))
        return 1
    print("ok   client-neighbours: %d named; control %d right, %d wrong" % (len(rows), len(control) - wrong, wrong))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xbe")
    ap.add_argument("--client", metavar="ut2004-bin")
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
        print("ok   client-neighbours: the page matches the artifacts" if ok else "FAIL client-neighbours: %s is stale" % os.path.relpath(args.check_doc, lv.ROOT))
        return not ok
    if not args.xbe or not args.client:
        ap.error("--xbe and --client are required to generate")
    rows, control = generate(args)
    lv.write_csv(args.out, COLUMNS, rows)
    lv.write_csv(args.control, CONTROL_COLUMNS, control)
    if args.apply:
        rn.apply([dict(r, verdict=rn.NAMED) for r in rows], {}, args, evidence)
    if args.write_doc:
        lv.doc_block(args.write_doc, report(lv.read_csv(args.out), lv.read_csv(args.control)), MARK)
    return 0


if __name__ == "__main__":
    sys.exit(main())
