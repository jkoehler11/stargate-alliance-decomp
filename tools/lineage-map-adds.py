#!/usr/bin/env python3
"""Functions the map lacks and a stock method table names (docs/LINEAGE_NAMES.md, PLAN 4.8).

Two kinds of table point at code the function map has no row for:

**class tables** -- `tools/lineage-vtable-names.py` and `tools/lineage-ut2004-names.py` align every class table with a stock one.
Where the body has no map row they give the name and stop. This tool measures the body and makes the row.

**the render interface** -- `FD3DRenderInterface` is no UObject, so no registration names its table. UT2004's D3DDrv.dll has the
same table, and its methods carry exception labels. Slots are paired in order by

* a string that one slot holds on each side, or
* the set of render-state numbers a method caches. The image numbers every state one higher than 3236, so a stock set plus
  one must equal the image's set, and only one slot may fit on either side.

A stock slot between two pairs takes the image slot beside it only when both sides have the same number of slots there.

A body ends at the first return or jump that no earlier branch passes, and what follows must be padding or the next function.
The control runs that rule on every function the map already has.

    lineage-map-adds.py --xbe DUMP/default.xbe --build 3236=SYSTEM --write-doc [--apply]
    lineage-map-adds.py --check | --check-doc             # committed artifact, no dump
"""
import argparse
import bisect
import collections
import csv
import importlib.util
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ln = _load("lineage_label_names", "lineage-label-names.py")
sn, bn, lv = ln.sn, ln.bn, ln.lv

INVENTORY = os.path.join(lv.ROOT, "inventory")
OUT = os.path.join(INVENTORY, "lineage_map_adds.csv")
CONTROL = os.path.join(INVENTORY, "lineage_map_adds_control.csv")
BOUNDARIES = os.path.join(lv.ROOT, "symbols", "xbe_boundaries.csv")
MARK = ("<!-- generated:lineage-map-adds -->", "<!-- /generated:lineage-map-adds -->")
COLUMNS = ["source", "address", "size", "table", "slot", "stock_slot", "paired_by", "name", "verdict"]
ADDED, RENAMED, NAMED = "added", "named in the map", "already named"
CLASS, RENDER = "class table", "render interface"
INTERFACE, SLOTS = 0x0052BBF8, 65  # the table whose slot 0 is PushState, inventory/class_plain_tables.csv
STATE_SHIFT = 1
ANCHOR = ("FD3DRenderInterface", "PushState")


# -- bounds ------------------------------------------------------------------
def body_end(insns):
    """Offset behind the first return or jump no earlier branch passes, or None. `insns`: [(op, args, offset, base)]."""
    far = 0
    for k, (op, args, at, base) in enumerate(insns):
        after = insns[k + 1][2] if k + 1 < len(insns) else None
        m = re.match(r"0x([0-9a-f]+)$", args)
        target = int(m.group(1), 16) - base if m and op[0] == "j" else None
        leaves = op in ("ret", "jmp")
        if target is not None and target > at and (op != "jmp" or target <= insns[-1][2]):
            if not (op == "jmp" and at >= far and after is not None and target > after + 4096):
                far = max(far, target)
        if op == "jmp" and target is None and "*4" in args:
            return None  # a jump table: the cases behind it are no branch's target
        if leaves and at >= far:
            return after
    return None


def measure(starts, read, limits):
    """{va: size} for each start whose body closes before its limit with only padding behind it."""
    blobs = {va: (va, read(va, limits[va] - va)) for va in starts if limits[va] > va}
    out = {}
    for va, insns in sn.disassemble(blobs).items():
        # a jump out of the blob ends a body; the blob is the whole gap, so such a target is another function
        end = body_end(insns)
        blob = blobs[va][1]
        if end is None and insns and insns[-1][0] in ("ret", "jmp"):
            end = len(blob)
        if end and (end == len(blob) or blob[end] == 0xCC):
            out[va] = end
    return out


# -- the render interface -----------------------------------------------------
def pair_slots(stock, image, shift=STATE_SHIFT):
    """{stock slot: (image slot, evidence)} for two lists of (strings, state numbers); monotone, or the odd one is dropped."""
    votes = {}

    def single(side, key, want):
        hits = [i for i, f in enumerate(side) if key(f) == want]
        return hits[0] if len(hits) == 1 else None
    holds_s, holds_i = collections.defaultdict(set), collections.defaultdict(set)
    for holds, side in ((holds_s, stock), (holds_i, image)):
        for i, (strings, _states) in enumerate(side):
            for s in strings:
                holds[s].add(i)
    for s in set(holds_s) & set(holds_i):
        if len(holds_s[s]) == 1 == len(holds_i[s]):
            votes.setdefault(next(iter(holds_s[s])), {}).setdefault(next(iter(holds_i[s])), "string")
    for j, (_strings, states) in enumerate(stock):
        if states and j not in votes:
            i = single(image, lambda f: f[1], {v + shift for v in states})
            if i is not None and single(stock, lambda f: f[1], states) == j:
                votes[j] = {i: "state numbers"}
    pairs = {j: next(iter(v.items())) for j, v in votes.items() if len(v) == 1}
    keep = {j: p for j, p in pairs.items()
            if all((j < k) == (p[0] < q[0]) for k, q in pairs.items() if k != j)}
    known = sorted(keep)
    for a, b in zip(known, known[1:]):
        if b - a == keep[b][0] - keep[a][0]:
            for k in range(1, b - a):
                keep[a + k] = (keep[a][0] + k, "position")
    return keep


def states(f):
    return {v for op, v in f.ints if 3 <= v < 32}


def render_rows(args, xbe, functions):
    """Rows for the interface's slots, and the control: pairs found with other state shifts."""
    sn.MODULES = ("Core", "Engine", "D3DDrv")
    directory = dict(s.split("=", 1) for s in args.build)["3236"]
    _single, by_va, _imports = sn.stock_build(directory)
    facts = {va: f for (m, va), f in by_va.items() if m == "D3DDrv"}
    label = {}
    for va, f in facts.items():
        found = {m.groups() for m in map(ln.LABEL.match, f.labels) if m}
        if len(found) == 1:
            c, name = next(iter(found))
            label[va] = ("FD3DRenderInterface" if c == "F3DRenderInterface" else c, name)
    dll = lv.Runtime(os.path.join(directory, "D3DDrv.dll"), "D3DDrv")
    start = [dll.base + r for r in dll.relocs if label.get(dll.u32(r)) == ANCHOR and not dll.lo <= r < dll.hi]
    start = [va for va in start if dll.u32(va - dll.base + 4) in label]
    if len(start) != 1:
        sys.exit("the stock interface table is not unique: %s" % [hex(v) for v in start])
    stock = []
    while True:  # the table ends where the next one starts with the exported Exec
        w = dll.u32(start[0] - dll.base + 4 * len(stock))
        if "Exec" in dll.symbol.get(w - dll.base, "") or start[0] - dll.base + 4 * len(stock) not in dll.relocs:
            break
        stock.append(w)
    image = struct.unpack("<%dI" % SLOTS, xbe.read_va(INTERFACE, 4 * SLOTS))
    sizes = {va: functions[va][1] for va in image if va in functions}
    sizes.update(measure([va for va in image if va not in sizes], xbe.read_va, limits(image, functions)))
    bodies = sn.image_build(args.xbe, {va: ("", n) for va, n in sizes.items()})
    empty = sn.Facts(0, set(), set(), set(), set(), False, set(), 0, set())
    left = [(sn.words(facts.get(w, empty).strings), states(facts.get(w, empty))) for w in stock]
    right = [(sn.words(bodies.get(w, empty).strings), states(bodies.get(w, empty))) for w in image]
    pairs = pair_slots(left, right)
    rows = []
    for j, (i, how) in sorted(pairs.items()):
        c, name = label.get(stock[j], ("", ""))
        rows.append({"source": RENDER, "address": "0x%08x" % image[i], "size": sizes.get(image[i], ""), "slot": i,
                     "table": "0x%08x" % INTERFACE, "stock_slot": j, "paired_by": how, "name": c and "%s_%s" % (c, name)})
        if not c:
            rows[-1]["verdict"] = "refused: no label"
        elif any(stock[j] < w < stock[j] + dll.size.get(stock[j] - dll.base, 0) for w in stock):
            rows[-1]["verdict"] = "refused: two methods in the stock body"
        elif image.count(image[i]) > 1:
            rows[-1]["verdict"] = "refused: folded"
    control = [{"control": "state numbers shifted by %+d" % k, "count": sum(
        how == "state numbers" for _i, how in pair_slots([(set(), s) for _t, s in left], [(set(), s) for _t, s in right], k).values())}
               for k in (-2, -1, 0, 1, 2, 3)]
    return rows, control, image


# -- everything ----------------------------------------------------------------
def limits(starts, functions, more=()):
    edges = sorted(set(starts) | set(functions) | set(more))
    return {va: min(edges[bisect.bisect_right(edges, va)] if edges[-1] > va else va + 4096, va + 16384) for va in starts}


def class_rows(functions, own):
    """{address: row} for bodies a class table names and the map lacks (or this tool added)."""
    found = collections.defaultdict(dict)
    for path in (lv.OUT, os.path.join(INVENTORY, "lineage_ut2004_names.csv")):
        for r in lv.read_csv(path):
            if r.get("rule", "class table") == "class table" and r["name"] and \
                    (r["verdict"] == "not in the function map" or int(r["address"], 16) in own):
                found[r["address"]][r["name"]] = r
    rows = []
    for a, names in sorted(found.items()):
        r = next(iter(names.values()))
        rows.append({"source": CLASS, "address": a, "slot": r["slot"], "stock_slot": r["runtime_slot"], "table": r["class"],
                     "paired_by": "alignment", "name": r["name"]})
        if len(names) > 1:
            rows[-1]["verdict"] = "refused: the references disagree"
    return rows


def own_bodies(path=BOUNDARIES):
    return {int(r["address"], 16) for r in lv.read_csv(path) if r["action"] == "add" and "a stock method table names" in r["evidence"]}


def generate(args):
    from xbe import Xbe  # noqa: PLC0415 - dump reader
    xbe = Xbe(args.xbe)
    own = own_bodies()
    functions = {va: f for va, f in lv.function_names(args.functions).items() if va not in own}
    rows = class_rows(functions, own)
    render, control, slots = render_rows(args, xbe, functions)
    rows += render
    starts = [int(r["address"], 16) for r in rows if int(r["address"], 16) not in functions]
    sizes = measure(starts, xbe.read_va, limits(starts, functions, slots))
    spans = sorted((va, va + n) for va, (_name, n) in functions.items())
    taken = {n: va for va, (n, _s) in functions.items()}
    claims = collections.Counter(r["name"] for r in rows if r["name"])
    for r in rows:
        va = int(r["address"], 16)
        r["size"] = functions[va][1] if va in functions else sizes.get(va, "")
        if r.get("verdict"):
            continue
        k = bisect.bisect_right(spans, (va, 1 << 33)) - 1
        if claims[r["name"]] > 1 or taken.get(r["name"], va) != va:
            r["verdict"] = "refused: name already used"
        elif va in functions:
            r["verdict"] = RENAMED if functions[va][0].startswith("FUN_") or functions[va][0] == r["name"] else NAMED
        elif k >= 0 and va < spans[k][1]:
            r["verdict"] = "refused: inside another body"
        else:
            r["verdict"] = ADDED if r["size"] else "refused: the end is not certain"
    known = [va for va in functions if functions[va][1] > 0]
    got = measure(known, xbe.read_va, limits(known, functions))
    right = sum(got[va] == functions[va][1] for va in got)
    control += [{"control": "mapped bodies measured, same size", "count": right},
                {"control": "mapped bodies measured, other size", "count": len(got) - right},
                {"control": "mapped bodies left undecided", "count": len(known) - len(got)}]
    lv.write_csv(args.out, COLUMNS, rows)
    lv.write_csv(args.control, ["control", "count"], control)
    return rows


def evidence(r):
    if r["source"] == CLASS:
        how = "slot %s of the class table of %s; its stock counterpart is slot %s" % (r["slot"], r["table"], r["stock_slot"])
    else:
        how = "slot %s of the render interface table %s paired by %s with slot %s of UT2004 3236's" % (
            r["slot"], r["table"], r["paired_by"], r["stock_slot"])
    return how


def apply(rows, args):
    """Rename what the map has; for the rest write the boundary row and the creation row an import needs."""
    lv.apply_names([dict(r, verdict=lv.NAMED) for r in rows if r["verdict"] == RENAMED], args.functions, args.overrides,
                   lambda r: "inferred: " + evidence(r))
    have = {r["address"] for r in lv.read_csv(BOUNDARIES)} | {r["address"].lower() for r in lv.read_csv(args.overrides)}
    new = [r for r in rows if r["verdict"] == ADDED and r["address"] not in have]
    with open(BOUNDARIES, "a", newline="") as b, open(args.overrides, "a", newline="") as o:
        bw, ow = csv.writer(b, lineterminator="\n"), csv.writer(o, lineterminator="\r\n")
        for r in new:
            why = "a body the map has no row for and a stock method table names: %s; %s bytes to the return or jump no branch passes" % (
                evidence(r), r["size"])
            bw.writerow([r["address"], "add", r["name"], r["size"], why])
            ow.writerow([r["address"], r["name"], "added to the map by symbols/xbe_boundaries.csv: " + why] + [""] * 6 + [r["size"]])
    print("boundaries: +%d rows" % len(new))


def report(rows, control):
    out = ["| table | verdict | bodies |", "|---|---|---:|"]
    count = collections.Counter((r["source"], r["verdict"]) for r in rows)
    out += ["| %s | %s | %d |" % (k + (n,)) for k, n in sorted(count.items(), key=lambda kv: (kv[0][0], -kv[1], kv[0][1]))]
    out += ["", "| control | count |", "|---|---:|"] + ["| %(control)s | %(count)s |" % r for r in control]
    out += ["", "| slot | slot in 3236 | paired by | method | address |", "|---:|---:|---|---|---|"]
    out += ["| %(slot)s | %(stock_slot)s | %(paired_by)s | `%(name)s` | `%(address)s` |" % r
            for r in rows if r["source"] == RENDER and r["name"]]
    return "\n".join(out)


def selftest():
    bad = []

    def ins(*ops):
        return [(op, a, 4 * k, 0) for k, (op, a) in enumerate(ops)]
    for want, code in ((8, ins(("mov", "eax,1"), ("ret", ""), ("int3", ""))),
                       (16, ins(("je", "0xc"), ("ret", ""), ("nop", ""), ("ret", ""), ("int3", ""))),
                       (None, ins(("jmp", "DWORD PTR [eax*4+0x10]"), ("ret", ""), ("int3", "")))):
        if body_end(code) != want:
            bad.append("body_end %r, not %r" % (body_end(code), want))
    e = (set(), set())
    got = pair_slots([({"a"}, set()), e, (set(), {5}), e, ({"b"}, set())],
                     [({"a"}, set()), e, e, (set(), {6}), e, ({"b"}, set())])
    if got != {0: (0, "string"), 2: (3, "state numbers"), 3: (4, "position"), 4: (5, "string")}:
        bad.append("pairs %r" % got)
    return bad


def check(args):
    bad, rows = selftest(), lv.read_csv(args.out)
    names = lv.function_names(args.functions)
    bounds = {r["address"]: r for r in lv.read_csv(BOUNDARIES) if r["action"] == "add"}
    for r in rows:
        if r["verdict"] in (ADDED, RENAMED):
            have = names.get(int(r["address"], 16), ("", 0))
            if have != (r["name"], int(r["size"])):
                bad.append("%(address)s is not %(name)s, %(size)s bytes, in the map" % r)
            if r["verdict"] == ADDED and bounds.get(r["address"], {}).get("target") != r["name"]:
                bad.append("%(address)s has no boundary row" % r)
    c = {r["control"]: int(r["count"]) for r in lv.read_csv(args.control)}
    if c["mapped bodies measured, other size"] * 50 > c["mapped bodies measured, same size"]:
        bad.append("the bounds rule misses the sizes the map has")
    shifts = {k: n for k, n in c.items() if k.startswith("state numbers")}
    if max(shifts, key=shifts.get) != "state numbers shifted by %+d" % STATE_SHIFT:
        bad.append("another shift of the state numbers pairs more")
    if bad:
        print("FAIL lineage-map-adds: " + "; ".join(bad[:8]))
        return 1
    print("ok   lineage-map-adds: %d rows, %d bodies added and %d named, each in the map; synthetic cases pass"
          % (len(rows), sum(r["verdict"] == ADDED for r in rows), sum(r["verdict"] == RENAMED for r in rows)))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xbe")
    ap.add_argument("--build", action="append", default=[], metavar="LABEL=SYSTEM")
    ap.add_argument("--functions", default=lv.FUNCTIONS)
    ap.add_argument("--overrides", default=lv.OVERRIDES)
    ap.add_argument("-o", "--out", default=OUT)
    ap.add_argument("--control", default=CONTROL)
    ap.add_argument("--write-doc", nargs="?", const=lv.DOC)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--check-doc", nargs="?", const=lv.DOC)
    args = ap.parse_args()
    if args.check:
        return check(args)
    if args.check_doc:
        ok = lv.doc_block(args.check_doc, mark=MARK) == report(lv.read_csv(args.out), lv.read_csv(args.control))
        print("ok   lineage-map-adds: the page matches the artifact" if ok else
              "FAIL lineage-map-adds: %s is stale" % os.path.relpath(args.check_doc, lv.ROOT))
        return not ok
    if not args.xbe or not args.build:
        ap.error("--xbe and --build are required to generate")
    bad = selftest()
    if bad:
        sys.exit("selftest: " + "; ".join(bad))
    rows = generate(args)
    if args.apply:
        apply(rows, args)
    if args.write_doc:
        lv.doc_block(args.write_doc, report(lv.read_csv(args.out), lv.read_csv(args.control)), MARK)
    return 0


if __name__ == "__main__":
    sys.exit(main())
