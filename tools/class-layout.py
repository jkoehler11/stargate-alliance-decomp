#!/usr/bin/env python3
"""Where every class property lives in memory: the byte offset of each field, from the compiled packages (docs/CLASS_LAYOUT.md).

A compiled class lists its properties in order. UnLink lays them out the way the C++ header does: the parent's size first, then
each property at its own alignment (a byte at 1, the rest at 4), a run of `bool` sharing one 32-bit word (an array of them does
not share), a struct at its own size, the class rounded up to 4. So an offset in native code has a property's name.

The control is independent: the image's registration records give the byte size of a class (inventory/xbe_class_table_names.csv).
It cannot see order. A `noexport` class has a C++ header somebody wrote by hand, and its order can differ from the script's
(the game's `Sound` does), so its offsets are the script's claim and no more. `by_hand` marks those classes.

    class-layout.py --system DUMP/System -o inventory --write-doc
    class-layout.py --check | --check-doc

`Tree` is the reader other tools use. Names, types and offsets only; no default value is read.
"""
import argparse
import bisect
import collections
import csv
import glob
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import ue2pkg  # noqa: E402

DOC = os.path.join(ROOT, "docs", "CLASS_LAYOUT.md")
MARK = ("<!-- generated:class-layout -->", "<!-- /generated:class-layout -->")
SIZES = os.path.join(ROOT, "inventory", "xbe_class_table_names.csv")
WIDTH = {"Byte": 1, "Int": 4, "Bool": 4, "Float": 4, "Object": 4, "Class": 4, "Name": 4, "Str": 12, "Array": 12, "Delegate": 8,
         "Pointer": 4, "Map": 20}
FIELDS = ["package", "class", "property", "offset", "bytes", "mask", "kind"]
CONTROL_FIELDS = ["class", "registered_bytes", "computed_bytes", "by_hand"]
COMMENT = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)
HEADER = re.compile(r"\bclass\s+\w+[^;]*;", re.I)
NET = 0x20

Field = collections.namedtuple("Field", "owner name offset bytes kind mask ref")


def up(n, to):
    return (n + to - 1) // to * to


def place(members, size=0):
    """(size, [(offset, bytes, mask)]) for [(kind, element bytes, array dim)] after `size` bytes of parent."""
    out, mask = [], 0
    for kind, width, dim in members:
        if kind == "Bool":
            if mask and mask < 1 << 31 and dim == 1:
                mask <<= 1
                out.append((out[-1][0], 4, mask))
                continue
            at, mask = up(size, 4), 1 if dim == 1 else 0
            out.append((at, 4 * dim, 1))
            size = at + 4 * dim
            continue
        mask = 0
        at = up(size, 1 if kind == "Byte" else min(4, max(1, width)) if width != 3 else 4)
        out.append((at, width * dim, 0))
        size = at + width * dim
    return size, out


class Tree:
    """Every class and struct of one directory of packages."""
    def __init__(self, directory):
        self.packages, self.classes, self.memo, self.chains = {}, {}, {}, {}
        for path in sorted(glob.glob(os.path.join(directory, "*.u"))):
            p = ue2pkg.Package(path)
            p.read_names()
            if p.name_error:
                continue
            p.read_imports()
            p.read_exports()
            name = p.package_name.lower()
            self.packages[name] = p
            for e in p.exports:
                if e["size"] and p.class_name_of(e) == "Class":
                    self.classes.setdefault(p.name(e["name"]).lower(), (name, e["index"]))

    def resolve(self, package, idx):
        p = self.packages[package]
        if idx > 0:
            return package, idx - 1
        path = []
        while idx < 0:
            path.append(p.name(p.imports[-idx - 1]["name"]).lower())
            idx = p.imports[-idx - 1]["outer"]
        path.reverse()
        other = self.packages.get(path[0]) if path else None
        at = 0
        for part in path[1:] if other else ():
            hit = next((e for e in other.exports if e["outer"] == at and other.name(e["name"]).lower() == part
                        and other.class_name_of(e) in ("Class", "Struct", "State", "Function")), None)
            if hit is None:
                return None
            at = hit["index"] + 1
        return (path[0], at - 1) if at else None

    def head(self, package, index):
        """(super, next, where the rest starts) of a UField payload."""
        p = self.packages[package]
        e = p.exports[index]
        at = e["offset"]
        if p.class_name_of(e) != "Class":
            tag, at = p.read_index(at)          # the empty tagged-property list
            if p.name(tag) != "None":
                raise ValueError("%s export %d has tagged properties" % (package, index))
        up_, at = p.read_index(at)
        nxt, at = p.read_index(at)
        return up_, nxt, at

    def layout(self, key):
        """(bytes, own fields, parent key)"""
        if key in self.memo:
            return self.memo[key]
        package, index = key
        p = self.packages[package]
        parent, _next, at = self.head(*key)
        _text, at = p.read_index(at)
        child, at = p.read_index(at)
        base = self.resolve(package, parent) if parent else None
        size = self.layout(base)[0] if base else 0
        found = []
        while child > 0:
            e = p.exports[child - 1]
            kind = p.class_name_of(e)
            _super, following, at = self.head(package, child - 1)
            if kind.endswith("Property"):
                kind = kind[:-8]
                dim, flags = struct.unpack_from("<iI", p.data, at)
                _category, at = p.read_index(at + 8)
                if flags & NET:
                    at += 2
                ref = None
                width = WIDTH.get(kind)
                if kind in ("Struct", "Object", "Class"):
                    ref, at = p.read_index(at)
                    if kind == "Struct":
                        ref = self.resolve(package, ref)
                        width = self.layout(ref)[0]
                        width = width if width < 4 else up(width, 4)
                    else:
                        ref = p.ref_name(ref).lower() if ref else None
                if width is None:
                    raise ValueError("no width for %sProperty" % kind)
                found.append((p.name(e["name"]), kind, width, dim & 0xffff, ref))
            child = following
        size, placed = place([(k, w, d) for _n, k, w, d, _r in found], size)
        me = p.exports[index]
        if p.class_name_of(me) == "Class":
            size = up(size, 4)
        owner = p.name(me["name"])
        own = [Field(owner, n, o, b, k, m, r) for (n, k, _w, _d, r), (o, b, m) in zip(found, placed)]
        self.memo[key] = size, own, base
        return self.memo[key]

    def by_hand(self):
        """The classes declared `noexport`, lower case: the compiler writes no header for them."""
        out = set()
        for name, (package, index) in self.classes.items():
            p = self.packages[package]
            head = HEADER.search(COMMENT.sub(" ", p.script_text(p.exports[index]) or ""))
            if head and re.search(r"\bnoexport\b", head.group(0), re.I):
                out.add(name)
        return out

    def chain(self, key):
        """Own and inherited fields by offset."""
        if key not in self.chains:
            fields, at = [], key
            while at:
                _size, own, at_ = self.layout(at)
                fields += own
                at = at_
            fields.sort(key=lambda f: (f.offset, f.mask))
            self.chains[key] = [f.offset for f in fields], fields
        return self.chains[key]

    def at(self, key, offset):
        """The fields that cover a byte: one, or every bool of the word."""
        offsets, fields = self.chain(key)
        i = bisect.bisect_right(offsets, offset) - 1
        if i < 0 or offset >= fields[i].offset + fields[i].bytes:
            return []
        return fields[bisect.bisect_left(offsets, fields[i].offset):i + 1]


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def write_csv(path, fields, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        out = csv.DictWriter(fh, fields, lineterminator="\n")
        out.writeheader()
        out.writerows(rows)


def generate(args):
    tree = Tree(args.system)
    rows = []
    for name, key in sorted(tree.classes.items(), key=lambda kv: kv[1]):
        for f in tree.layout(key)[1]:
            rows.append({"package": tree.packages[key[0]].package_name, "class": f.owner, "property": f.name,
                         "offset": "0x%03x" % f.offset, "bytes": f.bytes, "mask": "0x%x" % f.mask if f.mask else "",
                         "kind": f.kind})
    by_hand = tree.by_hand()
    control = [{"class": r["class"], "by_hand": "yes" if r["class"].lower() in by_hand else "no", "registered_bytes": r["object_size"],
                "computed_bytes": tree.layout(tree.classes[r["class"].lower()])[0]}
               for r in read_csv(SIZES) if r["object_size"] and r["class"].lower() in tree.classes]
    write_csv(os.path.join(args.out, "class_field_offsets.csv"), FIELDS, rows)
    write_csv(os.path.join(args.out, "class_layout_control.csv"), CONTROL_FIELDS, control)


def load(directory):
    return [read_csv(os.path.join(directory, n)) for n in ("class_field_offsets.csv", "class_layout_control.csv")]


def off(control):
    return [r for r in control if r["registered_bytes"] != r["computed_bytes"]]


def report(rows, control):
    kinds = collections.Counter(r["kind"] for r in rows)
    out = ["**%d fields in %d classes.** The image registers the size of %d of the classes:" % (
        len(rows), len({r["class"] for r in rows}), len(control)), "",
        "| header | classes | size exact | size off |", "|---|---:|---:|---|"]
    for label, flag in (("written by the compiler", "no"), ("written by hand (`noexport`)", "yes")):
        part = [r for r in control if r["by_hand"] == flag]
        wrong = ", ".join("`%s` (%s, computed %s)" % (r["class"], r["registered_bytes"], r["computed_bytes"]) for r in off(part))
        out.append("| %s | %d | %d | %s |" % (label, len(part), len(part) - len(off(part)), wrong or "none"))
    out += ["", "| property kind | fields |", "|---|---:|"]
    return "\n".join(out + ["| %s | %d |" % kn for kn in sorted(kinds.items(), key=lambda kn: (-kn[1], kn[0]))])


def doc_block(path, text=None):
    with open(path, encoding="utf-8") as fh:
        page = fh.read()
    a, b = page.index(MARK[0]) + len(MARK[0]), page.index(MARK[1])
    if text is None:
        return page[a:b].strip("\n")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(page[:a] + "\n" + text + "\n" + page[b:])
    return text


def check(args):
    bad = []
    cases = [([("Byte", 1, 1), ("Byte", 1, 1), ("Int", 4, 1)], 8, [0, 1, 4]),
             ([("Bool", 4, 1), ("Bool", 4, 1), ("Float", 4, 1), ("Bool", 4, 1)], 12, [0, 0, 4, 8]),
             ([("Bool", 4, 1)] * 33, 8, [0] * 32 + [4]),
             ([("Bool", 4, 2), ("Bool", 4, 1)], 12, [0, 8]),
             ([("Byte", 1, 3), ("Struct", 12, 2)], 28, [0, 4])]
    for i, (members, size, offsets) in enumerate(cases):
        got = place(members)
        if (got[0], [p[0] for p in got[1]]) != (size, offsets):
            bad.append("synthetic case %d gives %s" % (i, got))
    rows, control = load(args.out)
    for r in off(control):
        if r["by_hand"] == "no":
            bad.append("%s is %s bytes, not %s" % (r["class"], r["registered_bytes"], r["computed_bytes"]))
    last = {}
    for r in rows:
        key, at = (r["package"], r["class"]), int(r["offset"], 16)
        if at < last.get(key, 0):
            bad.append("%s.%s overlaps the field before it" % (r["class"], r["property"]))
        last[key] = at if r["mask"] else at + int(r["bytes"])
    print("FAIL class-layout: " + "; ".join(bad[:8]) if bad else "ok   class-layout: %d fields, %d of %d class sizes exact; "
          "synthetic cases pass" % (len(rows), len(control) - len(off(control)), len(control)))
    return bool(bad)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--system")
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "inventory"))
    ap.add_argument("--write-doc", nargs="?", const=DOC)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--check-doc", nargs="?", const=DOC)
    args = ap.parse_args()
    if args.check:
        return check(args)
    if args.check_doc:
        ok = doc_block(args.check_doc) == report(*load(args.out))
        print("ok   class-layout: the page matches the artifacts" if ok else "FAIL class-layout: the page is stale")
        return not ok
    if not args.system:
        ap.error("--system is required to generate")
    generate(args)
    if args.write_doc:
        doc_block(args.write_doc, report(*load(args.out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
