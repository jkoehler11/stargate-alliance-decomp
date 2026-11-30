#!/usr/bin/env python3
"""The load's read path: what a name becomes, and which body can open a file (PLAN 6.4, U5)

`tools/loadgame-loader.py` read the loader's interior and found the one call that decides the load: `0x134f64`,
entered four instructions after the composed name is logged, whose null return jumps to the FAILED log. It also
found that `0x00134960` -- the body a previous reading named as the loader's file reader -- is not in the loader's
own call list, and stopped there: "the read is the object system's" was left as a sentence with no edges under it.

This census puts the edges under it. It scans the image once for `E8 rel32` call sites, keeps only those whose
site and target both land inside a symboled body, and walks that graph breadth-first from the loader. For every
body it reaches within `--depth` steps it records the site and caller it was first entered from, its size, how many
direct call sites the whole image gives it, how many dwords anywhere in the file equal its address (the only way a
virtual body is referenced at all), and any file-or-package literal the body itself pushes.

Three things fall out, and each is a statement about the bytes rather than about a guess:

* **The loader's read is two bodies deep.** `0x134f64` -> `0x00073660` (a 197-byte wrapper) -> `0x736d4` ->
  `0x00072b70`, and `0x72b70` is the only body inside the loader's reach that pushes a file-or-package literal:
  `PackageResolveFailed`, `PackageNotFound`, `FileNotFound`, `FilenameToPackage` and
  `New File, Existing Package (%s, %s)`. So the read is a *name resolution*: the string is split on the separators
  the same body carries (`\\`, `/`, `:`, `.`) into a package and an object before anything is opened.
* **`0x00073660` exists for this call alone.** The whole image has one `E8` site targeting it -- the loader's own
  `0x134f64` -- and not one dword anywhere equals its address, so it is nobody's method and nothing else's helper.
* **The body the page used to name as the reader is unreferenced.** `0x00134960` has no `E8` caller and no dword
  reference in the file: not a direct call, not a vtable slot, not a stored pointer. Whatever opens a checkpoint
  file, it is not reached from here -- which is why the loader's own path is the one to read.

    python3 tools/loadgame-readpath.py --xbe "$SG1_DUMP/default.xbe" -o inventory
    python3 tools/loadgame-readpath.py --write-doc docs/systems/CHECKPOINTS.md
    python3 tools/loadgame-readpath.py --check-doc docs/systems/CHECKPOINTS.md
    python3 tools/loadgame-readpath.py --check     # the committed CSV: chain consistency, no dump, no writes

Addresses, counts and the engine's own literal text only: no game data, no decompiled output.
"""

import argparse
import bisect
import collections
import csv
import importlib.util
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)

# The loader, from `symbols/xbox_functions.csv` (2,488 bytes) -- the body `tools/loadgame-loader.py` censuses.
START = 0x00134D40
DEPTH = 4

# The bodies the page names, so that one that is *not* reachable still gets a row: a negative with no row in an
# artifact is a claim with no evidence behind it.
ENDPOINTS = {
    0x00073660: "object-load-wrapper",
    0x00072B70: "name-resolver",
    0x00134960: "file-manager-reader",
}

# The literals that make a body a candidate for "this is where a file or a package is opened".
VOCAB = ("FileNotFound", "PackageNotFound", "PackageResolveFailed", "FilenameToPackage",
         "New File, Existing Package")

ARTIFACT = "loadgame_readpath.csv"
FIELDS = ["body", "role", "depth", "entry_site", "entry_caller", "size", "e8_callers", "dword_refs", "literals"]


def load_xbe(path):
    spec = importlib.util.spec_from_file_location("xbe", os.path.join(HERE, "xbe.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.Xbe(path)


def symbols():
    """address -> (name, size) for every body the symbol map knows, and the sorted address list for lookups."""
    sizes = {}
    with open(os.path.join(REPO, "symbols", "xbox_functions.csv"), newline="") as handle:
        for row in csv.reader(handle):
            if row and row[0].strip().lower().startswith("0x"):
                try:
                    sizes[int(row[0], 16)] = (row[1].strip(), int(row[2]))
                except (ValueError, IndexError):
                    continue
    return sizes, sorted(sizes)


def owner(address, sizes, ordered):
    """The symboled body an address sits in, or None."""
    index = bisect.bisect_right(ordered, address) - 1
    if index < 0:
        return None
    candidate = ordered[index]
    _name, size = sizes[candidate]
    return candidate if address < candidate + size else None


def wide_literal(read_va, address):
    raw = read_va(address, 200)
    text = raw.decode("utf-16-le", "ignore").split("\x00")[0]
    if len(text) >= 3 and all(0x20 <= ord(c) <= 0x7E for c in text):
        return text
    return None


def scan(xbe, path):
    """One pass over the file-backed sections: call sites, stored dwords, and pushed wide literals."""
    data = open(path, "rb").read()
    sections = [(sec.va, sec.foff, sec.fsize) for sec in xbe.sections]

    def read_va(va, count):
        for sva, foff, fsize in sections:
            if sva <= va < sva + fsize:
                off = foff + (va - sva)
                return data[off:off + max(0, min(count, sva + fsize - va))]
        return b""

    calls = []           # (site, target)
    dwords = collections.Counter()
    literal_sites = []   # (site, text)
    for sva, foff, fsize in sections:
        blob = data[foff:foff + fsize]
        for i in range(0, len(blob) - 4, 4):
            dwords[struct.unpack("<I", blob[i:i + 4])[0]] += 1
        i = blob.find(b"\xe8")
        while i >= 0:
            if i + 5 <= len(blob):
                rel = struct.unpack("<i", blob[i + 1:i + 5])[0]
                calls.append((sva + i, (sva + i + 5 + rel) & 0xFFFFFFFF))
            i = blob.find(b"\xe8", i + 1)
        i = blob.find(b"\x68")
        while i >= 0:
            if i + 5 <= len(blob):
                immediate = struct.unpack("<I", blob[i + 1:i + 5])[0]
                if 0x200000 < immediate < 0x600000:
                    text = wide_literal(read_va, immediate)
                    if text and any(marker in text for marker in VOCAB):
                        literal_sites.append((sva + i, text))
            i = blob.find(b"\x68", i + 1)
    return calls, dwords, literal_sites


def census(xbe_path):
    xbe = load_xbe(xbe_path)
    sizes, ordered = symbols()
    calls, dwords, literal_sites = scan(xbe, xbe_path)

    callers = collections.Counter()
    edges = collections.defaultdict(set)
    site_of = {}
    for site, target in calls:
        if target not in sizes:
            continue
        callers[target] += 1
        here = owner(site, sizes, ordered)
        if here is None or here == target:
            continue
        edges[here].add(target)
        key = (here, target)
        if key not in site_of or site < site_of[key]:
            site_of[key] = site

    # Breadth-first from the loader: depth, and the edge each body was first entered by.
    depth = {START: 0}
    entered = {}
    queue = collections.deque([START])
    while queue:
        current = queue.popleft()
        if depth[current] >= DEPTH:
            continue
        for nxt in sorted(edges.get(current, ())):
            if nxt in depth:
                continue
            depth[nxt] = depth[current] + 1
            entered[nxt] = (site_of[(current, nxt)], current)
            queue.append(nxt)

    literals_of = collections.defaultdict(list)
    for site, text in literal_sites:
        here = owner(site, sizes, ordered)
        if here is not None:
            literals_of[here].append("%s@0x%x" % (text, site))

    rows = []
    for body in sorted(depth, key=lambda b: (depth[b], b)):
        site, caller = entered.get(body, ("", ""))
        rows.append({
            "body": "0x%08x" % body,
            "role": ENDPOINTS.get(body, ""),
            "depth": depth[body],
            "entry_site": "0x%x" % site if site != "" else "",
            "entry_caller": "0x%08x" % caller if caller != "" else "",
            "size": sizes[body][1],
            "e8_callers": callers[body],
            "dword_refs": dwords[body],
            "literals": ";".join(sorted(literals_of.get(body, ()))),
        })
    for body, role in sorted(ENDPOINTS.items()):
        if body in depth:
            continue
        rows.append({
            "body": "0x%08x" % body,
            "role": role,
            "depth": "unreached",
            "entry_site": "",
            "entry_caller": "",
            "size": sizes.get(body, ("", 0))[1],
            "e8_callers": callers[body],
            "dword_refs": dwords[body],
            "literals": ";".join(sorted(literals_of.get(body, ()))),
        })
    return rows, len(literal_sites)


def write_rows(rows, outdir):
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, ARTIFACT)
    with open(path, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return path


def read_rows(path):
    with open(path, newline="") as handle:
        return list(csv.DictReader(handle))


def doc_block(rows):
    reachable = [r for r in rows if r["depth"] != "unreached"]
    named = [r for r in rows if r["literals"]]
    listed = ", ".join("`%s` (%s) at depth %s" % (r["body"], r["role"], r["depth"]) for r in named)
    verdict = ("the only one that names a file or a package is %s" % listed) if len(named) == 1 else \
        ("the ones that name a file or a package are %s" % listed)
    lines = [
        "<!-- generated:loadgame-readpath -->",
        "**The loader reaches %d bodies by direct call within %d steps, and %s.**"
        % (len(reachable), max(int(r["depth"]) for r in reachable), verdict), ""]
    lines.extend(["| body | role | depth | entered at | from | size | e8 callers | dword refs |",
                  "|---|---|---:|---:|---:|---:|---:|---:|"])
    for row in rows:
        if not (row["role"] or row["depth"] == "0"):
            continue
        lines.append("| `%s` | %s | %s | %s | %s | %s | %s | %s |"
                     % (row["body"], ("`%s`" % row["role"]) if row["role"] else "-",
                        row["depth"], ("`%s`" % row["entry_site"]) if row["entry_site"] else "-",
                        ("`%s`" % row["entry_caller"]) if row["entry_caller"] else "-",
                        row["size"], row["e8_callers"], row["dword_refs"]))
    if named:
        lines.extend(["", "| body | literal | site |", "|---|---|---:|"])
        for row in named:
            for entry in row["literals"].split(";"):
                if not entry:
                    continue
                literal, site = entry.rsplit("@", 1)
                lines.append("| `%s` | `%s` | `%s` |" % (row["body"], literal, site))
    lines.append("")
    lines.append("`inventory/loadgame_readpath.csv` carries every one of the %d reached bodies with its entry edge; "
                 "the rows above are the bodies this page names." % len(reachable))
    lines.append("<!-- /generated:loadgame-readpath -->")
    return "\n".join(lines)


def replace_block(path, block):
    begin, end = "<!-- generated:loadgame-readpath -->", "<!-- /generated:loadgame-readpath -->"
    text = open(path).read()
    if begin not in text or end not in text:
        raise SystemExit("%s has no %s block" % (path, begin))
    head, rest = text.split(begin, 1)
    _old, tail = rest.split(end, 1)
    open(path, "w").write(head + block + tail)


def check_shape(rows, sizes=None):
    """Structural invariants only: a row's depth must be one step past its caller's, and its entry site must sit
    inside that caller. What the census *found* is not asserted here -- a gate that restates the finding fails on
    correct data."""
    problems = []
    if not rows:
        return ["the artifact is empty"]
    by_body = {r["body"]: r for r in rows}
    for row in rows:
        if row["depth"] == "unreached":
            if row["entry_caller"] or row["entry_site"]:
                problems.append("%s: unreached yet carries an entry edge" % row["body"])
            continue
        try:
            depth = int(row["depth"])
            size = int(row["size"])
        except (KeyError, ValueError):
            problems.append("%r: depth or size is not a number" % row.get("body"))
            continue
        if depth == 0:
            if row["body"].lower() != "0x%08x" % START:
                problems.append("%s: depth 0 is not the loader" % row["body"])
            if row["entry_caller"]:
                problems.append("%s: the root has a caller" % row["body"])
            continue
        caller = by_body.get(row["entry_caller"])
        if caller is None:
            problems.append("%s: entry caller %s has no row" % (row["body"], row["entry_caller"]))
            continue
        if caller["depth"] == "unreached" or int(caller["depth"]) != depth - 1:
            problems.append("%s: depth %d entered from a depth %s body"
                            % (row["body"], depth, caller["depth"]))
        site = int(row["entry_site"], 16)
        start, span = int(row["entry_caller"], 16), int(caller["size"])
        if not start <= site < start + span:
            problems.append("%s: entry site 0x%06x is outside its caller" % (row["body"], site))
        if size < 1:
            problems.append("%s: no size" % row["body"])
        for entry in [e for e in row["literals"].split(";") if e]:
            if "@0x" not in entry:
                problems.append("%s: literal %r carries no site" % (row["body"], entry))
    return problems


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xbe", help="default.xbe to read")
    ap.add_argument("-o", "--out", default="inventory", help="artifact directory")
    ap.add_argument("--write-doc", metavar="PAGE", help="replace the generated block in this page")
    ap.add_argument("--check-doc", metavar="PAGE", help="fail if this page's block is stale")
    ap.add_argument("--check", action="store_true", help="validate the committed artifact; no dump, no writes")
    ap.add_argument("--report", action="store_true", help="print the census")
    args = ap.parse_args()

    if args.check:
        rows = read_rows(os.path.join(args.out, ARTIFACT))
        problems = check_shape(rows)
        for problem in problems:
            print("FAIL loadgame-readpath: %s" % problem)
        if problems:
            return 1
        print("ok loadgame-readpath: %d row(s), %d reached, %d naming a file or package"
              % (len(rows), len([r for r in rows if r["depth"] != "unreached"]),
                 len([r for r in rows if r["literals"]])))
        return 0

    if args.check_doc:
        rows = read_rows(os.path.join(args.out, ARTIFACT))
        page = open(args.check_doc).read()
        if doc_block(rows) not in page:
            print("FAIL loadgame-readpath: %s's generated block is stale" % args.check_doc)
            return 1
        print("ok loadgame-readpath: %s's block matches %d row(s)" % (args.check_doc, len(rows)))
        return 0

    if args.write_doc and not args.xbe:
        rows = read_rows(os.path.join(args.out, ARTIFACT))
        replace_block(args.write_doc, doc_block(rows))
        print("wrote the generated block in %s from %d committed row(s)" % (args.write_doc, len(rows)))
        return 0

    if not args.xbe:
        raise SystemExit("--xbe is required to measure (or --check for the committed artifact)")
    rows, literal_total = census(args.xbe)
    print("%d row(s); %d vocabulary literal(s) in the image"
          % (len(rows), literal_total))
    if args.report:
        for row in rows:
            if row["role"] or row["literals"] or row["depth"] in ("0", "1"):
                print("%-12s %-22s depth=%-9s in=%-10s size=%-6s e8=%s refs=%s %s"
                      % (row["body"], row["role"] or "-", row["depth"], row["entry_caller"] or "-",
                         row["size"], row["e8_callers"], row["dword_refs"], row["literals"][:60]))
    if args.out:
        path = write_rows(rows, args.out)
        print("wrote %s (%d row(s))" % (path, len(rows)))
    if args.write_doc:
        replace_block(args.write_doc, doc_block(rows))
        print("wrote the generated block in %s" % args.write_doc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
