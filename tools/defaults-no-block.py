#!/usr/bin/env python3
"""Is there a defaults block anywhere in a class payload? -- the question the seven no-block classes pose.

`tools/compile-readiness.py` calls seven classes `no-block`: a located parse names one of their declared
properties and types it as something its kind forbids (`GamePlay.SP_Timer.bBlockPlayers` read as a `Byte`,
`IpDrv.ClientBeaconReceiver.bAlwaysTick` as a `Class`, `Engine.ArmorPickup.bDirectional` as an `Invalid`), or the
class's located start is missing altogether (`Engine.Armor`, `StargateVehicles.VehicleRemoteTurret`). Read as a
data gap, that is PATH's critical-path item 1, and the fix would be a type-correction rule in the value grammar.

This tool tests the other reading: **the payload carries no defaults block at all**, and the located parse is a
coincidence of name indexes. It scans *every* offset of each no-block class's payload for a parse that

  * reaches a property terminator (`read_block` answers `None` as its terminator reason),
  * names only properties the class or an ancestor declares, and
  * ends exactly at the payload's last byte -- where a class payload's stream does end,

and it measures the same scan on a **control** sample of classes the renderer already reads cleanly: the control's
own located start has to be recovered, or the negative on the seven means nothing.

    python3 tools/defaults-no-block.py --system DUMP/System -o inventory/defaults_no_block.csv
    python3 tools/defaults-no-block.py --check        # dump-free: the scan on a synthetic payload

Rows are `kind,package,class,payload,located_start,clean_starts,verdict`, with `kind` one of `class` (a no-block
class), `control` (a clean class the scan must recover) and `census` (the run's totals, on one row). The
`--check` compares the committed artifact's class rows against the `no-block` state of
`inventory/compile_readiness.csv`, so a target whose selector names no state (or a different state) fails
instead of rewriting an artifact with only controls.
"""
import argparse
import collections
import csv
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

CSV_PATH = os.path.join(ROOT, "inventory", "defaults_no_block.csv")
FIELDS = ["kind", "package", "class", "payload", "located_start", "clean_starts", "verdict"]


def load(name, filename):
    path = os.path.join(HERE, filename)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


DE = load("defaults_emit", "defaults-emit.py")


def clean_starts(ps, pkg, data, names):
    """Offsets where a parse names only declared properties, terminates, and ends on the payload's last byte."""
    out = []
    for off in range(len(data)):
        try:
            props, end, why = ps.read_block(data[off:], pkg, True)
        except Exception:                                # noqa: BLE001 - an unparsable offset is a skip
            continue
        if why != "None" or not props or end != len(data) - off:
            continue
        if all(p["name"] in names for p in props):
            out.append(off)
    return out


def declared(supers, declared_all, cls):
    out, cur, seen = set(), cls, set()
    while cur and cur not in seen:
        seen.add(cur)
        out |= set(declared_all.get(cur, ()))
        cur = supers.get(cur)
    return out


def classify(ps, pkg, data, names, start):
    starts = clean_starts(ps, pkg, data, names)
    verdict = "no-block" if not starts else ("at-located-start" if start in starts else "elsewhere")
    return starts, verdict


def scan(system_dir, control=40):
    from ue2pkg import Package  # noqa: PLC0415 - only with a real dump

    supers = DE.cd.super_map()
    declared_all = DE.cd.declared_properties()
    rows = list(csv.DictReader(open(os.path.join(ROOT, "inventory", "compile_readiness.csv"), newline="")))
    emitted = {(r["package"], r["class"]): r for r in
               csv.DictReader(open(os.path.join(ROOT, "inventory", "class_defaults_emit_classes.csv"), newline=""))}
    todo = [("class", r["package"], r["class"]) for r in rows
            if r["defaults_state"] in ("no-block", "contradicted")]
    # A control every k-th class the renderer reads cleanly: the same scan, on payloads whose block is known.
    clean = [r for r in rows if r["defaults_state"] == "read"]
    step = max(1, len(clean) // max(1, control))
    todo += [("control", r["package"], r["class"]) for r in clean[::step][:control]]
    out, census = [], collections.Counter()
    pkgs = {}
    for kind, pname, cls in todo:
        path = os.path.join(system_dir, pname + ".u")
        if not os.path.isfile(path):
            continue
        pkg = pkgs.get(pname)
        if pkg is None:
            pkg = Package(path)
            pkg.read_names()
            pkg.read_imports()
            pkg.read_exports()
            pkgs[pname] = pkg
        exp = next((e for e in pkg.exports
                    if pkg.class_name_of(e) == "Class" and pkg.name(e["name"]) == cls), None)
        if exp is None:
            continue
        data = pkg.data[exp["offset"]:exp["offset"] + exp["size"]]
        e = emitted.get((pname, cls))
        start = int(e["start"]) if e and (e.get("start") or "").isdigit() else None
        starts, verdict = classify(DE.ps, pkg, data, declared(supers, declared_all, cls), start)
        out.append({"kind": kind, "package": pname, "class": cls, "payload": len(data),
                    "located_start": "" if start is None else start, "clean_starts": len(starts),
                    "verdict": verdict})
        census[kind + ":" + verdict] += 1
    census["contradicted"] = sum(1 for r in out if r["kind"] == "class")
    census["no_block"] = sum(1 for r in out if r["kind"] == "class" and r["verdict"] == "no-block")
    census["control"] = sum(1 for r in out if r["kind"] == "control")
    census["control_recovered"] = sum(1 for r in out if r["kind"] == "control"
                                      and r["verdict"] == "at-located-start")
    out.append({"kind": "census", "package": "", "class": "",
                "payload": census["contradicted"], "located_start": census["no_block"],
                "clean_starts": census["control"], "verdict": census["control_recovered"]})
    return out, census


def write(path, rows):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in FIELDS})


def check(rows=None):
    """Dump-free: the scan recovers its own start on a synthetic payload, and misses on one that has none."""
    problems = []

    class Fake:
        data = b""

        def __init__(self):
            self.names = [(n,) for n in ["None", "Health", "bHidden", "Foo"]]
            self.imports, self.exports = [], []

        def name(self, i):
            return self.names[i][0] if 0 <= i < len(self.names) else "?"

        def class_name_of(self, e):
            return "Class"

    pkg = Fake()
    ps = DE.ps
    # Two tags (an int and a bool) and the `None` terminator, then a byte that is not part of the block -- the
    # shape a class payload has, where the stream is followed by whatever the payload carries next.
    good = (b"\x01\x22" + (7).to_bytes(4, "little")     # Health=7, Int tag
            + b"\x02\xd3"                             # bHidden=True, Bool tag
            + b"\x00"                                   # None terminator
            + b"\x00")                                  # one byte past the stream
    starts = clean_starts(ps, pkg, good, {"Health", "bHidden"})
    # A suffix of tags parses as a block of its own (`02 d3 00 00` is a valid one-tag block), so the count is
    # "a start exists", and the located start is what the row's verdict names.
    if 0 not in starts:
        problems.append("synthetic clean payload: starts %r, want 0 among them" % starts)
    bad = good + b"\x09\x09"
    starts = clean_starts(ps, pkg, bad, {"Health", "bHidden"})
    if 0 in starts:
        problems.append("synthetic payload with a tail: 0 accepted, starts %r" % starts)
    undeclared = b"\x03\x22" + (9).to_bytes(4, "little") + b"\x00\x00"
    starts = clean_starts(ps, pkg, undeclared, {"Health"})
    if starts != []:
        problems.append("synthetic undeclared name: starts %r, want []" % starts)
    if rows:
        for r in rows:
            if r["kind"] == "control" and r["verdict"] != "at-located-start":
                problems.append("control %s.%s was not recovered" % (r["package"], r["class"]))
            if r["kind"] == "class" and r["verdict"] == "no-block" and int(r["clean_starts"]):
                problems.append("%s.%s says no-block with %s clean start(s)"
                                % (r["package"], r["class"], r["clean_starts"]))
        # The class rows must be the state this tool is meant to scan: drift between the two artifacts means
        # the selector missed a rename again (`contradicted` -> `no-block`) and only controls were rewritten.
        ready_path = os.path.join(ROOT, "inventory", "compile_readiness.csv")
        if os.path.isfile(ready_path):
            want = {(r["package"], r["class"]) for r in csv.DictReader(open(ready_path, newline=""))
                    if r["defaults_state"] in ("no-block", "contradicted")}
            have = {(r["package"], r["class"]) for r in rows if r["kind"] == "class"}
            for pkg, cls in sorted(want - have):
                problems.append("%s.%s is no-block in compile_readiness.csv but has no class row" % (pkg, cls))
            for pkg, cls in sorted(have - want):
                problems.append("%s.%s has a class row but is not no-block in compile_readiness.csv" % (pkg, cls))
            census = [r for r in rows if r["kind"] == "census"]
            if len(census) != 1:
                problems.append("want one census row, found %d" % len(census))
            elif str(census[0]["payload"]) != str(len(have)):
                problems.append("census names %s class row(s), artifact has %d"
                                % (census[0]["payload"], len(have)))
    for p in problems:
        print("FAIL defaults-no-block: %s" % p)
    if not problems:
        print("defaults-no-block --check: the scan finds a clean block, refuses one with a tail, refuses an "
              "undeclared name, and every row's verdict agrees with its clean-start count")
    return 1 if problems else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--system", help="the dump's System directory (the packages)")
    ap.add_argument("-o", "--out", default=CSV_PATH)
    ap.add_argument("--control", type=int, default=40)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        path = args.out if os.path.isfile(args.out) else CSV_PATH
        rows = list(csv.DictReader(open(path, newline=""))) if os.path.isfile(path) else None
        return check(rows)
    if not args.system:
        sys.exit("defaults-no-block: --system is required unless --check (the corpus is game-derived)")
    rows, census = scan(args.system, args.control)
    write(args.out, rows)
    print("defaults-no-block: %d no-block class(es), %d with no clean block at any offset; control %d/%d "
          "recovered -> %s" % (census["contradicted"], census["no_block"], census["control_recovered"],
                               census["control"], args.out))
    return check(rows)


if __name__ == "__main__":
    sys.exit(main())
