#!/usr/bin/env python3
"""Methods of the engine's templates and the functions of their elements (docs/NATIVE_NOTES.md, PLAN 4.8).

tools/array-names.py names the array methods that do nothing but the method. This tool names what that leaves, by four rules.

* **clients**: the UT2004 clients 3236 and Mac put the same method of the same template at a function. Not used for `TArray::Remove`, which
  they give to destructors that contain it, nor for constructors, which they give to other constructors. A method that must have a mark in its
  code needs that mark (MARKS). The control is the methods array-names found by running the code.
* **class**: `FindObject<T>` is a small function around the class T it asks for, and the call that makes that class has a name.
* **lazy**: the destructor of `TLazyArray<T>` sets its class table, takes itself off the archive and calls the destructor of its array. Slots 0 and 1
  of that table are `Load` and `Unload`. The type is that of the array.
* **element**: the destructor or `operator<<` that the array methods of one element type call is that of the element.

    template-names.py --xbe DUMP/default.xbe --write-doc [--apply]
    template-names.py --check | --check-doc             # committed artifact, no dump
"""
import argparse
import collections
import importlib.util
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import source_labels  # noqa: E402


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rn = _load("renderer_names", "renderer-names.py")
lv = rn.lv
INVENTORY = os.path.join(lv.ROOT, "inventory")
OUT, ARRAYS, CLIENTS = (os.path.join(INVENTORY, n) for n in ("template_names.csv", "array_names.csv", "linux_names.csv"))
DOC = os.path.join(lv.ROOT, "docs", "NATIVE_NOTES.md")
MARK = ("<!-- generated:template-names -->", "<!-- /generated:template-names -->")
COLUMNS = ["address", "size", "rule", "template", "type", "method", "name", "verdict"]
NAMED, RIGHT, WRONG = "named", "control: right", "control: wrong"
CLIENT = re.compile(r"(T\w+)<(.*)>::(\S+) \(\w+\)$")
SPELLED = {"operator=": "Assign", "TArray": "copy_ctor"}  # as array-names calls them
READ_COUNT = 0x637E0  # operator<< of FCompactIndex, which reads and writes the count of an array
FIND = {"UObject_StaticFindObject": "FindObject", "UObject_StaticFindObjectChecked": "FindObjectChecked"}
UNSURE = {"FOutstandingPingInfo", "FGUIListElem"}  # another size in the client, see docs/NATIVE_NOTES.md
RULES = {"clients": "two clients agree on the template and the method", "class": "the class it asks for", "lazy": "a lazy array: class table, archive and array",
         "element": "called by the array methods of the type"}


def calls(code, va):
    """Direct calls. A byte E8 that is no call has a target no function starts at, and the callers look the target up."""
    return [va + i + 5 + struct.unpack_from("<i", code, i + 1)[0] for i in range(len(code) - 4) if code[i] == 0xE8]


def marked(xbe, functions, code, va, template, kind, method):
    """What the code must have: an array reads its count, a rehash allocates `HashMapHash`, an iterator asks for its class."""
    names = [functions[t][0] for t in calls(code, va) if t in functions]
    if (template, method) == ("TArray", "Serialize"):
        return READ_COUNT in calls(code, va)
    if method == "Rehash":
        pushed = [struct.unpack_from("<I", code, i + 1)[0] for i in range(len(code) - 4) if code[i] == 0x68]
        return any(xbe.section_for(va) and xbe.read_va(va, 24) == "HashMapHash\0".encode("utf-16-le") for va in pushed)
    if template == "TFieldIterator":
        return kind + "_InitializePrivateStaticClass" in names
    return True


def flat(kind):
    """`TMapBase<FString,FString>::TPair` as TPair_FString_FString."""
    kind = re.sub(r"^TMapBase<(.*)>::TPair$", r"TPair_\1", kind)
    return re.sub(r"\W+", "_", re.sub(r",\(EClassFlags\)\d+", "", kind).replace("*", "Ptr"))


def generate(args):
    xbe = _load("xbe", "xbe.py").Xbe(args.xbe)
    functions, labels = lv.function_names(args.functions), source_labels.load()
    mine = {int(r["address"], 16) for r in lv.read_csv(args.out) if r["verdict"] == NAMED} if os.path.exists(args.out) else set()
    arrays = {int(r["address"], 16): r for r in lv.read_csv(ARRAYS)}
    rows = {}

    def put(va, rule, template, kind, method, name):
        old = functions[va][0]
        if va in rows or not (rn.PLACEHOLDER.match(old) or labels.get(va) == old or va in mine):
            return
        rows[va] = {"address": "0x%08x" % va, "size": functions[va][1], "rule": rule, "template": template, "type": kind, "method": method, "name": name,
                    "verdict": NAMED}

    for r in lv.read_csv(CLIENTS):
        va, found = int(r["address"], 16), [CLIENT.match(r["by_" + b]) for b in ("3236", "mac")]
        if not all(found) or found[0].groups() != found[1].groups() or va not in functions:
            continue
        template, kind, method = found[0].groups()
        if va in arrays:
            if (template, method) != ("TArray", "Remove"):
                right = SPELLED.get(method, method) == arrays[va]["method"].removeprefix("TMap_")
                rows[va] = {"address": "0x%08x" % va, "size": functions[va][1], "rule": "clients", "template": template, "type": kind, "method": method,
                            "name": functions[va][0], "verdict": RIGHT if right else WRONG}
            continue
        if (template, method) == ("TArray", "Remove") or method == template or not marked(
                xbe, functions, xbe.read_va(va, functions[va][1]), va, template, kind, method):
            continue
        put(va, "clients", template, kind, method, "%s_%s_%s" % (template.replace("TMapBase", "TMap"), flat(kind), SPELLED.get(method, method)))
    for va, (_name, size) in functions.items():
        if size == 62:
            code = xbe.read_va(va, size)
            called = [functions[t][0] for t in calls(code, va) if t in functions]
            m = len(called) == 3 and re.match(r"(\w+)_InitializePrivateStaticClass$", called[1])
            if m and called[2] in FIND:
                put(va, "class", "", m[1], FIND[called[2]], "%s_%s" % (FIND[called[2]], m[1]))
    named = {va: rows[va]["name"] if va in rows else f[0] for va, f in functions.items()}
    for va, (_name, size) in functions.items():
        code = xbe.read_va(va, size) if size == 90 else b""
        table = re.search(rb"\xc7\x06(....).*\xff\x50\x44.*\x8d\x4e\x0c.*\xe8", code, re.S)  # DetachLazyLoader is at 0x44 of FArchive
        if not table:
            continue
        load, unload = struct.unpack("<2I", xbe.read_va(struct.unpack("<I", table[1])[0], 8))
        reads = calls(xbe.read_va(load, functions[load][1]), load) if load in functions else []
        kinds = [m[1] for m in (re.match(r"TArray_(\w+)_(?:dtor|Serialize)$", named.get(t, "")) for t in reads + calls(code, va)) if m]
        kinds = sorted(set(kinds), key=lambda k: (k.startswith("Size"), k))
        if not kinds or len([k for k in kinds if not k.startswith("Size")]) > 1 or unload not in functions:
            continue
        for at, method in ((va, "dtor"), (load, "Load"), (unload, "Unload")):
            put(at, "lazy", "TLazyArray", kinds[0], method, "TLazyArray_%s_%s" % (kinds[0], method))
    users = collections.defaultdict(set)
    for r in arrays.values():
        if r["element_call"]:
            t = re.match(r"(?:TArray|TMap)_(.+)_%s$" % r["method"].removeprefix("TMap_"), r["name"])
            users[int(r["element_call"], 16), r["method"] == "Serialize"].add(t[1] if t else "?")
    for (va, serial), kinds in sorted(users.items()):
        kind = next(iter(kinds))
        if len(kinds) == 1 and re.match(r"[FA-Z]\w+$", kind) and not kind.startswith("Size") and kind not in UNSURE and va in functions \
                and not functions[va][0].startswith("thunk_"):
            put(va, "element", "", kind, "Serialize" if serial else "dtor", kind + "_Serialize" if serial else "dtor_" + kind)
    return [rows[va] for va in sorted(rows)]


def evidence(r):
    return "%s: %s; see tools/template-names.py" % (RULES[r["rule"]], " ".join(x for x in (r["template"], r["type"], r["method"]) if x))


def report(rows):
    done = [r for r in rows if r["verdict"] == NAMED]
    out = ["%d functions named." % len(done), "", "| rule | named | control right | control wrong |", "|---|---:|---:|---:|"]
    for rule, what in RULES.items():
        n = collections.Counter(r["verdict"] for r in rows if r["rule"] == rule)
        control = (n[RIGHT], n[WRONG]) if rule == "clients" else ("", "")
        out.append("| %s | %d | %s | %s |" % (what, n[NAMED], *control))
    out += ["", "| template | methods named |", "|---|---|"]
    by = collections.defaultdict(collections.Counter)
    for r in done:
        by["`%s`" % r["template"] if r["template"] else {"class": "`FindObject`", "element": "elements"}[r["rule"]]][r["method"]] += 1
    out += ["| %s | %s |" % (t, ", ".join("`%s` %d" % kv for kv in sorted(c.items()))) for t, c in sorted(by.items())]
    return "\n".join(out)


def check(args):
    rows, names = lv.read_csv(args.out), lv.function_names(args.functions)
    bad = ["%s does not have its name in the map" % r["address"] for r in rows if r["verdict"] == NAMED and names.get(int(r["address"], 16), ("",))[0] != r["name"]]
    bad += ["%s: the clients name another method than the code" % r["address"] for r in rows if r["verdict"] == WRONG]
    bad += ["%s: no such rule" % r["address"] for r in rows if r["rule"] not in RULES]
    if bad or not rows:
        print("FAIL template-names: " + "; ".join(bad[:8]))
        return 1
    n = collections.Counter(r["verdict"] for r in rows)
    print("ok   template-names: %d named; control %d right" % (n[NAMED], n[RIGHT]))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xbe")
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
        print("ok   template-names: the page matches the artifact" if ok else "FAIL template-names: %s is stale" % os.path.relpath(args.check_doc, lv.ROOT))
        return not ok
    if not args.xbe:
        ap.error("--xbe is required to generate")
    rows = generate(args)
    lv.write_csv(args.out, COLUMNS, rows)
    if args.apply:
        rn.apply([dict(r, verdict=rn.NAMED) for r in rows if r["verdict"] == NAMED], {}, args, evidence)
    if args.write_doc:
        lv.doc_block(args.write_doc, report(lv.read_csv(args.out)), MARK)
    return 0


if __name__ == "__main__":
    sys.exit(main())
