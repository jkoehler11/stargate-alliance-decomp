#!/usr/bin/env python3
"""The stored script stream is the executed one, with every object/name operand compact.

`UStruct::Serialize` (`0x000392b0`) writes the script as a length and then a token walk, and its loading branch
empties the array, sets `Num` to the field's own value and reserves `Num * 11/8 + 4` bytes before the walk runs --
so the record's fourth front field is an **expanded** size and the stored stream is smaller. The two bodies say why:

* the saving branch appends `0x47` (`'G'`, `EndOfScript`) when the last byte is not already one, and counts it;
* the loading branch's walk calls the struct's vtable slot `+0xa0` -- `FFrame::Step` at `0x000398e0` -- once per
  token, and that dispatcher writes each token back through the archive's own element methods: a byte for the token
  and its small operands, a word for `0x06`/`0x07`'s offsets, a dword for the fixed `bytes:4` operands, **slot
  `+0x18` (one compact index) for an object reference and slot `+0x1c` for a name**, each followed by `+4` on the
  in-memory cursor.

So the stored stream and the executed stream differ in exactly one place: an object or name operand is one compact
index on disk (1-5 bytes) and a four-byte slot in memory. Nothing else is compressed, which is why the ratio is
close to 1 and why the reserve is `11/8` rather than a real codec: it is an upper bound on that widening.

This tool tests that identity on the 62 classes whose store the record chain locates: it walks the stored stream with
`inventory/opcode_table.csv` (`tools/uscript-dis.py`'s grammar), adds `4 - width` for every compact operand, and
compares with the front's field.

    python3 tools/class-script-expand.py --dump $SG1_DUMP/Stargate_SG-1_-_The_Alliance-2005-12-15 --sweep -o inventory
    python3 tools/class-script-expand.py --report
    python3 tools/class-script-expand.py --check

Reads the packages and two committed artifacts; no boot, no Ghidra round, no value decoded.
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
CHAIN = "class_record_chain.csv"
ARTIFACT = "class_script_expand.csv"
FRONT_TAIL = 8 + 8 + 2 + 4 + 4 + 16      # the front's own tail: `+0x80` .. `+0x4ac` (42 bytes)
COLUMNS = ["package", "class", "payload", "store_start", "stored", "declared", "nodes", "indices",
           "index_bytes", "index_widths", "expanded", "delta", "epilogue", "verdict"]

_DIS = None


def dis():
    global _DIS
    if _DIS is None:
        spec = importlib.util.spec_from_file_location("usdis", os.path.join(HERE, "uscript-dis.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _DIS = mod
    return _DIS


def table():
    return dis().Table()


def measure(data, row):
    """One row: walk its stored stream and compare the widened total with the front's field."""
    out = {k: "" for k in COLUMNS}
    out.update({"package": row["package"], "class": row["class"], "payload": row["payload"]})
    head = int(row["store_head"]) + int(row["prefix_end"])
    stored = int(row["script_store"])
    declared = int(row["script_len"])
    start = head - FRONT_TAIL - stored
    if start < 0 or start + stored > len(data):
        out["verdict"] = "store outside the payload"
        return out
    stream = data[start:start + stored]
    out.update({"store_start": start, "stored": stored, "declared": declared,
                "epilogue": "%02x" % stream[-1] if stream else ""})
    tab = table()
    try:
        tree = dis().parse(stream, tab)
    except Exception as exc:
        out["verdict"] = "walk refused: %s" % exc
        return out
    widths = []
    # the walk, with each compact operand measured where the parse put it: `parse` keeps the raw operand blob, so
    # the widths are re-read here in the pattern's own order
    acc = {"nodes": 0, "stored": 0}
    stack = list(tree)
    while stack:
        node = stack.pop()
        pattern, _n = tab.pattern(node["opcode"])
        blob, pos = node["operands"], 0
        for item in (pattern.split(",") if pattern else []):
            if item == "index":
                b = blob[pos]
                w = 1
                cont = b & 0x60
                while cont and pos + w < len(blob):
                    b = blob[pos + w]
                    w += 1
                    cont = b & 0x80
                widths.append(w)
                pos += w
            elif item.startswith("bytes:"):
                pos += int(item.split(":", 1)[1])
            elif item in ("str", "utf16"):
                pos = len(blob)
        acc["nodes"] += 1
        acc["stored"] += 1 + len(blob)
        stack.extend(node["children"])
    expanded = acc["stored"] + sum(4 - w for w in widths)
    out.update({"nodes": acc["nodes"], "indices": len(widths), "index_bytes": sum(widths),
                "index_widths": "+".join(str(w) for w in widths), "expanded": expanded,
                "delta": declared - expanded})
    if acc["stored"] != stored:
        out["verdict"] = "walk covers %d of %d stored bytes" % (acc["stored"], stored)
    elif expanded == declared:
        out["verdict"] = "exact"
    else:
        out["verdict"] = "delta %+d" % (declared - expanded)
    return out


def sweep(args):
    rows = [r for r in csv.DictReader(open(os.path.join(ROOT, "inventory", CHAIN)))
            if r["script_store"] != "" and r["script_len"] not in ("", "0")]
    by_pkg = collections.defaultdict(list)
    for r in rows:
        by_pkg[r["package"]].append(r)
    out = []
    for name in sorted(by_pkg):
        pkg = Package(os.path.join(args.dump, "System", name + ".u"))
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        payloads = {}
        for e in pkg.exports:
            if pkg.class_name_of(e) == "Class":
                payloads[pkg.name(e["name"])] = pkg.data[e["offset"]:e["offset"] + e["size"]]
        for r in sorted(by_pkg[name], key=lambda x: x["class"]):
            data = payloads.get(r["class"])
            if data is None:
                continue
            out.append(measure(data, r))
    if args.out:
        os.makedirs(args.out, exist_ok=True)
        path = os.path.join(args.out, ARTIFACT)
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=COLUMNS)
            w.writeheader()
            w.writerows({k: r.get(k, "") for k in COLUMNS} for r in out)
        print("wrote %s: %d rows" % (path, len(out)))
    report(out)
    return 0


def report(rows=None):
    if rows is None:
        with open(os.path.join(ROOT, "inventory", ARTIFACT), newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
    exact = [r for r in rows if r["verdict"] == "exact"]
    print("classes whose store the record chain locates: %d" % len(rows))
    print("the walk plus four bytes per compact operand equals the front's field: **%d of %d**"
          % (len(exact), len(rows)))
    print("verdicts: %s" % collections.Counter(r["verdict"] for r in rows).most_common(6))
    if not exact:
        return 0
    w = collections.Counter(int(x) for r in exact for x in (r["index_widths"].split("+") if r["index_widths"] else []))
    print("the compact operands' stored widths: %s (a four-byte slot in memory on every one)"
          % ", ".join("%d byte(s) %d" % kv for kv in sorted(w.items())))
    print("operands per class: %s; tokens per class: %s"
          % (collections.Counter(int(r["indices"]) for r in exact).most_common(8),
             collections.Counter(int(r["nodes"]) for r in exact).most_common(8)))
    print("the epilogue byte: %s" % collections.Counter(r["epilogue"] for r in exact).most_common(4))
    ratios = [(float(r["stored"]) / float(r["declared"]), r) for r in exact]
    lo = min(ratios, key=lambda x: x[0])[1]
    hi = max(ratios, key=lambda x: x[0])[1]
    print("stored / declared: min **%.3f** (`%s.%s`, %s of %s), median %.3f, max **%.3f** (`%s.%s`, %s of %s)"
          % (float(lo["stored"]) / float(lo["declared"]), lo["package"], lo["class"], lo["stored"],
             lo["declared"], sorted(x[0] for x in ratios)[len(ratios) // 2],
             float(hi["stored"]) / float(hi["declared"]), hi["package"], hi["class"], hi["stored"], hi["declared"]))
    grown = [int(r["declared"]) - int(r["stored"]) for r in exact]
    print("the widening: %d to %d bytes, and the loader's reserve is `11/8 + 4` = %d to %d"
          % (min(grown), max(grown), int(int(min(int(r["declared"]) for r in exact)) * 11 / 8) + 4,
             int(int(max(int(r["declared"]) for r in exact)) * 11 / 8) + 4))
    return 0


def self_check():
    """Synthetic streams: the widening is `4 - width` per compact operand, and a stream that does not fit refuses."""
    tab = table()
    cases = [
        (bytes([0x00, 0x02]), 2, 5, "a one-byte operand becomes a four-byte slot"),
        (bytes([0x00, 0x42, 0x01]), 3, 5, "a two-byte operand becomes the same four-byte slot"),
        (bytes([0x04, 0x16]), 2, 2, "no operand, no widening"),
        (bytes([0x1f, 0x41, 0x00]), 3, 3, "a string's bytes are stored as they are"),
        (bytes([0x47]), 1, 1, "the EndOfScript byte"),
        (bytes([0x01, 0x02, 0x00, 0x02, 0x16]), 5, 11, "two operands widen independently"),
    ]
    for stream, stored, expanded, why in cases:
        tree = dis().parse(stream, tab)
        widths, total = [], 0
        stack = list(tree)
        while stack:
            node = stack.pop()
            pattern, _n = tab.pattern(node["opcode"])
            blob, pos = node["operands"], 0
            for item in (pattern.split(",") if pattern else []):
                if item == "index":
                    b = blob[pos]
                    w = 1
                    cont = b & 0x60
                    while cont and pos + w < len(blob):
                        b = blob[pos + w]
                        w += 1
                        cont = b & 0x80
                    widths.append(w)
                    pos += w
                elif item.startswith("bytes:"):
                    pos += int(item.split(":", 1)[1])
                elif item in ("str", "utf16"):
                    pos = len(blob)
            total += 1 + len(blob)
            stack.extend(node["children"])
        assert total == stored, (why, total, stored)
        assert total + sum(4 - w for w in widths) == expanded, (why, total, widths, expanded)
    # a stream the grammar cannot cover is a refusal, not a wide reading
    for bad, why in ((bytes([0x00]), "an operand that runs off the end"),
                     (bytes([0x48]), "the bad-token range"),
                     (bytes([0x04]), "a child that is not there")):
        try:
            dis().parse(bad, tab)
        except Exception:
            continue
        raise AssertionError("refused stream accepted: %s" % why)
    print("ok   class-script-expand: the widening is `4 - width` per compact operand (1-, 2- and 0-operand "
          "streams), a string's bytes are stored as they are, and a stream the grammar cannot cover refuses")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dump", default=os.environ.get("SG1_DUMP", ""))
    ap.add_argument("--sweep", action="store_true")
    ap.add_argument("-o", "--out")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return self_check()
    if args.report:
        return report()
    if not args.dump:
        ap.error("--dump is required (or --check/--report)")
    if args.sweep:
        return sweep(args)
    ap.error("pick --sweep, --report or --check")


if __name__ == "__main__":
    sys.exit(main())
