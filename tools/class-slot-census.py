#!/usr/bin/env python3
"""Census one table slot across all 492 class tables, joined to the class each table belongs to.

`docs/systems/CHECKPOINTS.md` ends on a slot it could name by offset only: the load raises
`LoadSaveGameInfo` and `PostLoadSavedGame` through `[receiver_table + 0x10]`, and `+0x10` is not
`ProcessEvent`'s `+0x54`. `inventory/xbe_class_table_slots.csv` answers the *slot* (four distinct
bodies over 492 tables at most slots) but not *which class* carries which body, and that split is
the whole question: a slot with two implementations is an override, and its class set says what it
guards.

    python3 tools/class-slot-census.py DUMP/default.xbe -o inventory            # slot 4, +0x10
    python3 tools/class-slot-census.py DUMP/default.xbe --offset 0x54 --limit 1
    python3 tools/class-slot-census.py --check                                   # no dump

Table starts are read from the committed `inventory/xbe_class_tables.csv` (the 492 tables
`tools/class-tables.py` measured, not a re-derivation), names from
`inventory/xbe_class_table_names.csv`, and parents from `inventory/class_table_parent_edges.csv`.
Each row is one table: the dword at the slot, the symbol name and the symbol map's size for it. The
summary groups rows by body and reports the classes' nearest named ancestor, so an override that
every class of a subtree carries is visible as its root.

**A body with no symbol row is not a hole.** `symbols/xbox_functions.csv` names every function start
with at least one xref, so a slot dword the map does not know is either a non-function dword (a
wide string's first half, a null) or a body nothing calls directly -- the census reports it as
`unnamed-slot` with the raw dword instead of dropping the row.
"""
import argparse
import collections
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

DEFAULT_OFFSET = 0x10


def load_tables(path):
    """[table_va] from an xbe_class_tables.csv, in file order."""
    out = []
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            va = (row.get("table_va") or "").strip()
            if va.startswith("0x"):          # the artifacts end with a "census" totals row
                out.append(int(va, 16))
    return out


def load_names(path):
    """table_va -> class name (blank when the rule could not name it)."""
    out = {}
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            va = (row.get("table_va") or "").strip()
            if va.startswith("0x"):
                out[int(va, 16)] = (row.get("class") or "").strip()
    return out


def load_parents(path):
    """(table_va -> parent, class -> parent) from the parent-edge artifact.

    `parent_class` is the *measured* edge and it is blank where the census found no install store
    (`GameInfo`'s row is `no-edge`), so the artifact's own `script_super` -- the class header's
    `extends` -- is the fallback. Without it the guard's class set reads as 164 below `Actor` plus
    one orphan, when the orphan is `GameInfo` extending `Info`.
    """
    by_table, by_class = {}, {}
    if not os.path.exists(path):
        return by_table, by_class
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            va = (row.get("table_va") or "").strip()
            if not va.startswith("0x"):
                continue
            parent = ((row.get("parent_class") or "").strip()
                      or (row.get("script_super") or "").strip())
            by_table[int(va, 16)] = parent
            cls = (row.get("class") or "").strip()
            if cls:
                by_class[cls] = parent
    return by_table, by_class


def load_symbols(path):
    """address -> (name, size). The third column is a byte count in decimal, never hex."""
    out = {}
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            try:
                out[int(row["address"], 16)] = (row.get("name") or "", int(row.get("size") or 0))
            except (KeyError, ValueError):
                continue
    return out


def groups_of(rows):
    """body -> [row], ordered by count desc then body address; `rows` is [(table, class, body)]."""
    groups = collections.OrderedDict()
    for table, cls, body in rows:
        groups.setdefault(body, []).append((table, cls))
    order = sorted(groups, key=lambda b: (-len(groups[b]), b))
    return [(b, groups[b]) for b in order]


def root_of(cls, parents):
    """The topmost named ancestor of `cls` in the parent artifact (or `cls` itself)."""
    seen = set()
    cur = cls
    while cur and cur in parents and cur not in seen:
        seen.add(cur)
        nxt = parents[cur]
        if not nxt or nxt == cur:
            break
        cur = nxt
    return cur


def ancestry(cls, parents):
    """[cls, parent, ..., root] -- the walk root_of() takes, as a list."""
    out, seen = [], set()
    cur = cls
    while cur and cur not in seen:
        out.append(cur)
        seen.add(cur)
        cur = parents.get(cur, "")
    return out


def common_ancestor(members, parents):
    """The deepest class every member is under, or "" when they share none.

    `parents` is one level per class, so "is X an ancestor of Y" is "X in ancestry(Y)" and the
    answer is the *first* entry of the smallest ancestry that is in every other one. A body that
    is one class's override and every descendant's inheritance answers that class; a body shared
    by unrelated classes answers `Object` (or nothing).
    """
    chains = [ancestry(c, parents) for _, c in members if c]
    if not chains:
        return ""
    chains.sort(key=len)
    for cand in chains[0]:
        if all(cand in ch for ch in chains[1:]):
            return cand
    return ""


def read_slot(xbe, va):
    """The 4-byte dword at `va`, or None when it is outside every section."""
    try:
        raw = xbe.read_va(va, 4)
    except KeyError:
        return None
    return int.from_bytes(raw, "little") if len(raw) == 4 else None


def self_test():
    """Drive the grouping and ancestor walk on synthetic rows; no dump, writes nothing."""
    bad = []

    def eq(want, got, what):
        if want != got:
            bad.append("%s: want %r got %r" % (what, want, got))

    rows = [(0x10, "Actor", 0xaa), (0x20, "Pawn", 0xaa), (0x30, "Info", 0xbb), (0x40, "", 0xbb)]
    got = [(b, len(r)) for b, r in groups_of(rows)]
    eq([(0xaa, 2), (0xbb, 2)], got, "two bodies of two tables each, address order on a tie")

    parents = {"Pawn": "Actor", "Actor": "Object", "Object": ""}
    eq("Object", root_of("Pawn", parents), "ancestor walk reaches the root")
    eq("Object", root_of("Actor", parents), "a class one step from the root")
    eq("Info", root_of("Info", {}), "no parent row: the class is its own root")
    parents["Loop"] = "Loop"
    eq("Loop", root_of("Loop", parents), "a self-parent ends the walk instead of looping")

    # a blank class joins to its root as "" and must not crash the summary
    eq("", root_of("", parents), "an unnamed class has no root")

    eq("Actor", common_ancestor([(0x1, "Pawn"), (0x2, "Actor")], {"Pawn": "Actor", "Actor": "Object"}),
       "an override and its base answer the base")
    eq("Object", common_ancestor([(0x1, "Pawn"), (0x2, "Object")], {"Pawn": "Actor", "Actor": "Object"}),
       "unrelated branches answer the shared root")
    eq("", common_ancestor([(0x1, "")], {}), "an unnamed class shares nothing")

    if bad:
        for b in bad:
            print("FAIL class-slot-census: " + b)
        return 1
    print("class-slot-census --check: ok (2 group cases, 4 ancestor cases, 3 common-ancestor cases)")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("xbe", nargs="?")
    ap.add_argument("-o", "--out", default="inventory")
    ap.add_argument("--offset", type=lambda s: int(s, 0), default=DEFAULT_OFFSET,
                    help="byte offset into the table (default 0x10, slot 4)")
    ap.add_argument("--tables", default=os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                     "..", "inventory", "xbe_class_tables.csv"))
    ap.add_argument("--names", default=os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                    "..", "inventory", "xbe_class_table_names.csv"))
    ap.add_argument("--edges", default=os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                    "..", "inventory", "class_table_parent_edges.csv"))
    ap.add_argument("--symbols", default=os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                      "..", "symbols", "xbox_functions.csv"))
    ap.add_argument("--limit", type=int, default=0, help="print at most this many classes per body")
    ap.add_argument("--check", action="store_true", help="synthetic self-test, no dump")
    args = ap.parse_args()
    if args.check:
        sys.exit(self_test())
    if not args.xbe:
        ap.error("an xbe path is required (or --check)")

    from xbe import Xbe  # noqa: E402  (same reader every other tool here uses)

    if args.offset % 4:
        ap.error("--offset must be 4-aligned: a table is dwords")

    xbe = Xbe(args.xbe)
    tables = load_tables(args.tables)
    names = load_names(args.names)
    edges, parents = load_parents(args.edges)
    syms = load_symbols(args.symbols)

    rows, unknown = [], 0
    for table in tables:
        body = read_slot(xbe, table + args.offset)
        if body is None:
            unknown += 1
            continue
        rows.append((table, names.get(table, ""), body))

    groups = groups_of(rows)
    os.makedirs(args.out, exist_ok=True)
    path = os.path.join(args.out, "class_event_slot.csv")
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["table_va", "class", "parent", "body", "body_name", "body_size", "root"])
        for table, cls, body in rows:
            name, size = syms.get(body, ("", 0))
            w.writerow(["0x%08x" % table, cls, edges.get(table, ""), "0x%08x" % body,
                        name, size, root_of(cls, parents)])

    print("slot %d (byte +0x%02x) over %d table(s)%s"
          % (args.offset // 4, args.offset, len(rows),
             "; %d table(s) outside every section" % unknown if unknown else ""))
    for body, members in groups:
        name, size = syms.get(body, ("", 0))
        under = common_ancestor(members, parents)
        print()
        print("  0x%08x %s  %s  %d table(s)"
              % (body, name or "unnamed", ("%d bytes" % size) if size else "", len(members)))
        if under:
            out = [c for _, c in members if under not in ancestry(c, parents)]
            print("  subtree of %s: %d of %d table(s) under it%s"
                  % (under, len(members) - len(out), len(members),
                     "" if not out else " (outside: %s)" % ", ".join(sorted(c or "<unnamed>" for c in out))))
        else:
            print("  no common class: %d table(s) in %d unrelated subtree(s)"
                  % (len(members), len({root_of(c, parents) or "-" for _, c in members})))
        shown = sorted(c or "<unnamed>" for _, c in members)
        if args.limit:
            shown = shown[:args.limit] + (["..."] if len(members) > args.limit else [])
        print("  classes: %s" % ", ".join(shown))
    print()
    print("wrote %s (%d row(s))" % (path, len(rows)))


if __name__ == "__main__":
    main()
