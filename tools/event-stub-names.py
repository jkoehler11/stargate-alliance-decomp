#!/usr/bin/env python3
"""Names for the functions that call a script event, from the event's own name in the image (PLAN 4.8, docs/NATIVE_NOTES.md).

For each `event` a script class declares, UnrealScript's header has an inline `Class::eventName`, which packs the parameters, looks the
function up by name and runs it. The name is a global `FName`, and each package fills its globals once at start-up from plain text. So a
stub says which event it calls:

1. read the (text, global) pairs out of the functions that fill the globals, and which package each one belongs to;
2. a stub uses one such global, calls `UObject::FindFunctionChecked` and then `ProcessEvent` once each, and otherwise calls only code that
   copies or frees strings and arrays;
3. its class is the one that declares the event in that package with no ancestor declaring it first;
4. the parameters that class declares must take the bytes the stub pops on return.

A body that a method table holds is refused: there the compiler has put the stub inside a virtual method (`AActor::NotifyBump`).
Control: names other tools gave before, and the `eventName` exports of UT2004 3236.

    event-stub-names.py --xbe DUMP/default.xbe --system DUMP/System --build 3236=SYSTEM --write-doc [--apply]
    event-stub-names.py --check | --check-doc             # committed artifact, no dump
"""
import argparse
import collections
import csv
import glob
import importlib.util
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ue2pkg import Package  # noqa: E402


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rn, pr = _load("renderer_names", "renderer-names.py"), _load("property_record", "property-record.py")
lv = rn.lv
INVENTORY = os.path.join(lv.ROOT, "inventory")
OUT, DOC = os.path.join(INVENTORY, "event_stub_names.csv"), os.path.join(lv.ROOT, "docs", "NATIVE_NOTES.md")
MARK = ("<!-- generated:event-stub-names -->", "<!-- /generated:event-stub-names -->")
COLUMNS = ["address", "size", "package", "event", "popped", "class", "parameters", "name", "stock", "known_as", "verdict"]
FNAME, FIND, REALLOC = 0x5BED0, 0x62FF0, 0x55ED0  # FName's constructor, FindFunctionChecked, FArray::Realloc
# FArray::Realloc and Remove, appAssertFailed (the bound check of an inlined Remove) and wcslen; the allocator's Free is slot 2
COPYING = {REALLOC, 0x55F00, 0x58A30, 0x3E67ED}
PROCESS_EVENT = "+0x10]"
NAMED, KNOWN = "named", "known before"
TAKES_MORE = "refused: does more than call the event"
TAG = "calls the script event"
IPADDR = {"ipaddr": 8}  # two ints (inventory/struct_members.csv); no code copies one whole, so struct_widths.csv lacks it


def text_at(xbe, va):
    try:
        m = re.match(rb"[\x20-\x7e]{2,}\0|(?:[\x20-\x7e]\0){2,}\0\0", xbe.read_va(va, 160))
    except Exception:  # an immediate that is no address
        return None
    return m.group().replace(b"\0", b"").decode() if m else None


def direct(va, args, base):
    return (int(args, 16) - base + va) & 0xFFFFFFFF if re.fullmatch(r"0x[0-9a-f]+", args) else None


def name_globals(xbe, code):
    """{global: (text, function that fills it)}. The store comes after the next text is pushed, so the value is followed."""
    out = collections.defaultdict(set)
    for va, body in code.items():
        if not any(op == "call" and direct(va, a, b) == FNAME for op, a, _o, b in body):
            continue
        text, held = None, {}
        for op, args, _off, base in body:
            if op == "push" and re.fullmatch(r"0x[0-9a-f]{5,}", args):
                text = text_at(xbe, int(args, 16)) or text
            elif op == "call":
                held = {"eax": ("pointer", text)} if direct(va, args, base) == FNAME else {}
            elif op == "mov":
                to, _, frm = args.partition(",")
                through, where = re.fullmatch(r"DWORD PTR \[(\w+)\]", frm), re.fullmatch(r"(?:DWORD PTR )?ds:(0x[0-9a-f]+)", to)
                if through and held.get(through[1], ("",))[0] == "pointer":
                    held[to] = ("name", held[through[1]][1])
                elif where and held.get(frm, ("",))[0] == "name":
                    out[int(where[1], 16)].add((held[frm][1], va))
                else:
                    held.pop(to, None)
    # A global two functions fill says nothing about its package.
    return {g: next(iter(s)) for g, s in out.items() if len(s) == 1}


def declarations(system):
    """{event: [(class, package, bytes, parameters)]} for the topmost declarers, and {class: super}."""
    widths = {r["struct"]: int(r["table_width"]) for r in lv.read_csv(os.path.join(INVENTORY, "struct_widths.csv")) if r["table_width"]} | IPADDR
    events = {(r["package"].lower(), r["class"].lower(), r["function"].lower())
              for r in lv.read_csv(os.path.join(INVENTORY, "function_flags.csv")) if "Event" in r["flag_names"].split(";")}
    parent, own = {}, collections.defaultdict(dict)
    for path in sorted(glob.glob(os.path.join(system, "*.u"))):
        pkg, package = Package(path), os.path.basename(path)[:-2]
        pkg.read_names(), pkg.read_imports(), pkg.read_exports()
        classes = {e["index"] + 1: pkg.name(e["name"]) for e in pkg.exports if pkg.class_name_of(e) == "Class"}
        for e in pkg.exports:
            if e["index"] + 1 in classes:
                parent[pkg.name(e["name"]).lower()] = pr.ref_name(pkg, e["super"]).lower()
            elif pkg.class_name_of(e) == "Function" and e["outer"] in classes:
                cls, name = classes[e["outer"]], pkg.name(e["name"])
                own[cls.lower()][name.lower()] = None
                if (package.lower(), cls.lower(), name.lower()) in events:
                    own[cls.lower()][name.lower()] = (cls, package, *parameters(pkg, e, widths))
    out = collections.defaultdict(list)
    for cls, functions in own.items():
        for name, row in functions.items():
            if row and not any(name in own.get(a, ()) for a in ancestors(cls, parent)):
                out[name].append(row)
    return out, parent


def ancestors(cls, parent):
    while parent.get(cls):
        cls = parent[cls]
        yield cls


def parameters(pkg, function, widths):
    """(bytes on the stack or None, text). Strings go by reference, arrays and structs by value; a returned one needs a hidden pointer."""
    total, words = 0, []
    for k in pr.chain_of(pkg, function):
        pay, at, idx = pkg.data[k["offset"]:k["offset"] + k["size"]], 0, 0
        for _ in range(3):
            idx, at = pr.idx_at(pay, at)
        dim, flags = struct.unpack_from("<iI", pay, at)
        if not flags & 0x80:
            continue  # a local
        kind, returned = pkg.class_name_of(k)[:-8], flags & 0x400
        width = 4
        if returned:
            width = 4 if kind in ("Str", "Array", "Struct") else 0
        elif kind in ("Array", "Struct") and not flags & 0x100 and dim == 1:
            width = 12 if kind == "Array" else widths.get(pr.ref_name(pkg, pr.shape_of(pay)["ref"]).lower())
        total = None if width is None or total is None else total + width
        words.append(("returns " if returned else "out " if flags & 0x100 else "") + kind)
    return total, ", ".join(words)


def copies_only(image, va, seen=()):
    """True for code that calls nothing but, in the end, the functions that grow, shrink and free a string or an array."""
    if va in COPYING:
        return True
    calls = [(direct(va, a, b), a) for op, a, _o, b in image.code.get(va, ()) if op == "call"]
    return bool(calls) and va not in seen and all(
        a.endswith("+0x8]") if to is None else copies_only(image, to, (*seen, va)) for to, a in calls)


def packages_of(globals_, declared):
    """{function that fills names: package}: the one that declares most of its events."""
    votes = collections.defaultdict(collections.Counter)
    for text, filler in globals_.values():
        votes[filler].update({row[1] for row in declared.get(text.lower(), ())})
    return {f: v.most_common(1)[0][0] for f, v in votes.items() if v}


def generate(args):
    functions = lv.function_names(args.functions)
    xbe = _load("xbe", "xbe.py").Xbe(args.xbe)
    image = rn.Image(xbe, functions, {})
    globals_ = name_globals(xbe, image.code)
    declared, parent = declarations(args.system)
    package = packages_of(globals_, declared)
    tables = set()
    for s in xbe.sections:
        if s.name.strip("\0") in (".rdata", ".data"):
            raw = xbe.read_va(s.va, min(s.vsize, s.fsize) & ~3)
            tables.update(struct.unpack("<%dI" % (len(raw) // 4), raw))
    with open(os.path.join(args.build.partition("=")[2], "Engine.dll"), "rb") as fh:
        stock = {(c.decode()[1:].lower(), e.decode().lower()) for e, c in re.findall(rb"\?event(\w+)@(\w+)@@", fh.read())}
    before = {r["address"]: r["known_as"] for r in lv.read_csv(args.out)} if os.path.exists(args.out) else {}
    rows = []
    for va, body in sorted(image.code.items()):
        calls = [(direct(va, a, b), a) for op, a, _o, b in body if op == "call"]
        used = {int(g, 16) for _op, a, _o, _b in body for g in re.findall(r"ds:(0x[0-9a-f]+)", a)} & globals_.keys()
        through = [a for to, a in calls if to is None]
        if [to for to, _a in calls].count(FIND) != 1 or len(used) != 1 or len(through) != 1 or not through[0].endswith(PROCESS_EVENT):
            continue
        event, filler = globals_[used.pop()]
        popped = {int(a or "0", 16) for op, a, _o, _b in body if op == "ret"}
        here = [r for r in declared.get(event.lower(), ()) if r[1] == package.get(filler)]
        fit = [r for r in here if {r[2]} == popped]
        known = before.get("0x%08x" % va) or functions[va][0]
        row = {"address": "0x%08x" % va, "size": functions[va][1], "package": package.get(filler, ""), "event": event,
               "popped": "/".join(map(str, sorted(popped))), "class": "", "parameters": "", "name": "", "stock": "", "known_as": known}
        if va in tables:
            row["verdict"] = "refused: a virtual method"
        elif not all(to in (None, FIND, REALLOC) or to not in COPYING and copies_only(image, to) for to, _a in calls):
            row["verdict"] = TAKES_MORE
        elif len(fit) != 1:
            row["verdict"] = "refused: %s" % ("two classes declare it" if fit else "the parameters differ")
        else:
            cls, _p, _n, words = fit[0]
            prefix = "A" if cls.lower() == "actor" or "actor" in ancestors(cls.lower(), parent) else "U"
            row.update({"class": cls, "parameters": words, "name": "%s%s_event%s" % (prefix, cls, event),
                        "stock": "yes" if (cls.lower(), event.lower()) in stock else ""})
            row["verdict"] = NAMED if known.startswith("FUN_") else KNOWN if known == row["name"] else "refused: the map says " + known
        rows.append(row)
    twice = collections.Counter(r["name"] for r in rows if r["name"])
    for r in rows:
        if twice[r["name"]] > 1 and r["verdict"] == NAMED:
            r["verdict"] = "refused: two bodies"
    return rows


def evidence(r):
    return "inferred: %s %s, which %s declares first (%s), and pops the %s bytes of its parameters; see tools/event-stub-names.py" % (
        TAG, r["event"], r["class"], r["package"], r["popped"])


def report(rows):
    n = collections.Counter(re.sub(r"the map says .*", "the map has another name", r["verdict"]) for r in rows)
    out = ["| verdict | functions |", "|---|---:|"] + ["| %s | %d |" % x for x in sorted(n.items(), key=lambda x: (-x[1], x[0]))]
    out += ["", "| package | named | event is also in UT2004 3236's exports |", "|---|---:|---:|"]
    for p in sorted({r["package"] for r in rows if r["verdict"] == NAMED}):
        mine = [r for r in rows if r["package"] == p and r["verdict"] == NAMED]
        out.append("| %s | %d | %s |" % (p, len(mine), sum(r["stock"] == "yes" for r in mine) if p == "Engine" else "not compared"))
    return "\n".join(out)


def check(args):
    rows, names = lv.read_csv(args.out), lv.function_names(args.functions)
    bad = [r["address"] for r in rows if r["verdict"] in (NAMED, KNOWN) and names.get(int(r["address"], 16), ("",))[0] != r["name"]]
    bad += [r["address"] for r in rows if r["verdict"] not in (NAMED, KNOWN) and not r["verdict"].startswith("refused: ")]
    bad += [n for n, k in collections.Counter(r["name"] for r in rows if r["verdict"] in (NAMED, KNOWN)).items() if k > 1]
    if bad or not rows:
        print("FAIL event-stub-names: %s" % ", ".join(bad[:8]))
        return 1
    print("ok   event-stub-names: %d stubs named, %d known before, %d refused" % (
        sum(r["verdict"] == NAMED for r in rows), sum(r["verdict"] == KNOWN for r in rows), sum(r["verdict"].startswith("refused") for r in rows)))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xbe")
    ap.add_argument("--system")
    ap.add_argument("--build", metavar="LABEL=SYSTEM")
    ap.add_argument("--functions", default=lv.FUNCTIONS)
    ap.add_argument("--overrides", default=lv.OVERRIDES)
    ap.add_argument("-o", "--out", default=OUT)
    ap.add_argument("--write-doc", nargs="?", const=DOC)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--check-doc", nargs="?", const=DOC)
    args = ap.parse_args()
    if args.check:
        return check(args)
    if args.check_doc:
        ok = lv.doc_block(args.check_doc, mark=MARK) == report(lv.read_csv(args.out))
        print("ok   event-stub-names: the page matches the artifact" if ok else "FAIL event-stub-names: %s is stale" % os.path.relpath(args.check_doc, lv.ROOT))
        return not ok
    if not (args.xbe and args.system and args.build):
        ap.error("--xbe, --system and --build are required to generate")
    rows = generate(args)
    lv.write_csv(args.out, COLUMNS, rows)
    if args.apply:
        lv.apply_names([dict(r, verdict=lv.NAMED) for r in rows if r["verdict"] == NAMED], args.functions, args.overrides, evidence)
    if args.write_doc:
        lv.doc_block(args.write_doc, report(lv.read_csv(args.out)), MARK)
    return 0


if __name__ == "__main__":
    sys.exit(main())
