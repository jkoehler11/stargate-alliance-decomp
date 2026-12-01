#!/usr/bin/env python3
"""Read the squad rosters: the `SQUAD_*` classes maps and spawners name.

`docs/systems/AI.md` ends its chain at "the roster is a class default". The defaults reader
(`tools/class-defaults.py`) resolves those blocks, so this is the roster itself: for each `SquadRoster`
subclass, the authoring data that decides what a squad contains and how it behaves.

    python3 tools/squad-rosters.py DUMP/System -o inventory     # rosters + members + presets
    python3 tools/squad-rosters.py DUMP/System --class SQUAD_Anubis --walk
    python3 tools/squad-rosters.py --check                       # the committed artifacts, no dump
    python3 tools/squad-rosters.py --check-doc docs/systems/SQUADS.md

**`Members` is an array of object references, not serial numbers.** The payload is a count and then one
compact index per member, exactly like every other `Array` of objects in this format; each index resolves
to an export whose outer is the roster's own `Class` export and whose name is `SquadMember<index>`. The
member's *class* (`Roster_<Pawn>`) carries the `PawnClass` default, so the chain
`roster -> member -> pawn class` closes here. Reading the two bytes as a little-endian u16 instead of
decoding them gives 30309-family "serial numbers" that no table in the build holds — `docs/systems/SQUADS.md`
recorded that reading for six sessions (U51).

Values are names and counts only. No pawn property value is written here.
"""
import argparse
import collections
import csv
import importlib.util
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ue2pkg import Package  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INVENTORY = os.path.join(ROOT, "inventory")
ROSTERS = os.path.join(INVENTORY, "squad_rosters.csv")
MEMBERS = os.path.join(INVENTORY, "squad_members.csv")
SCRIPTS = os.path.join(INVENTORY, "squad_script_names.csv")
SYSTEM_DIR_CSV = os.path.join(INVENTORY, "squad_scripts.csv")

# `Members` is an Array tag; its value is the raw payload, so the only decoding it needs is the index codec.
ROSTER_HEADER = ["class", "roster_string", "pawn_tag", "members_bytes", "members", "defaults", "block_start",
                 "note", "member_classes", "pawn_classes", "move_preset", "shoot_preset", "engage_preset"]
MEMBER_HEADER = ["roster", "index", "export", "member_name", "member_class", "pawn_class", "entry_defaults",
                 "note"]
SCRIPT_HEADER = ["script", "maps", "spawners", "packages", "package_names"]
PRESETS = (("move_preset", "MovePreset"), ("shoot_preset", "ShootPreset"),
           ("engage_preset", "EngagementPreset"))


def load(name, filename):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), filename)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def text(value):
    """A UStrProperty value: one byte of length, then the characters, then a NUL."""
    if not isinstance(value, str):
        return value
    return value.split("\x00")[0][1:] if value[:1] < " " and value[:1] != "" else value.split("\x00")[0]


def ref_pair(pkg, ref):
    """`Package.Name` for an object reference, or `None` when the index does not resolve.

    A reference into another package is an import whose Outer is the *package* import, so its owner is the
    declaring package and not the name's spelling (`Gameplay` vs `GamePlay.u`, U49). A reference to something
    the package declares itself is an export whose Outer is 0 — its owner is the package the file is, which
    `owner_of` cannot see because there is no entry to walk to.
    """
    if ref is None:
        return None
    name = pkg.ref_name(ref)
    if not name or name == "?":
        return None
    if ref > 0:
        owner = pkg.package_name if pkg.exports[ref - 1]["outer"] == 0 else pkg.owner_of(ref)
    else:
        owner = pkg.owner_of(ref)
    return "%s.%s" % (owner, name) if owner else name


def ref_class(pkg, ref):
    """`Package.Class` of the object a reference names: the class of an inline object, or the import's class.

    A preset is an *inline object* (an export named `ENGAGE_ORDER_ShootOnSight0` whose class is
    `ENGAGE_ORDER_ShootOnSight`), so the class is what names it; calling `ref_pair` on it would report the
    instance's object name, which is a per-roster spelling of the same preset.
    """
    if ref is None:
        return None
    if ref > 0:
        exp = pkg.exports[ref - 1]
        if exp["class"] == 0:
            return "Class"
        owner = pkg.class_owner_of(exp)
        name = pkg.ref_name(exp["class"])
        return "%s.%s" % (owner, name) if owner and name else name
    imp = pkg.imports[-ref - 1]
    owner = pkg.name(imp["class_package"])
    name = pkg.name(imp["class"])
    return "%s.%s" % (owner, name) if owner and name else name


class Reader:
    def __init__(self, system_dir, package="StargateContent.u", root="SquadRoster"):
        self.package_name = package[:-2] if package.endswith(".u") else package
        self.cd = load("class_defaults", "class-defaults.py")
        self.ps = load("prop_stream", "prop-stream.py")
        self.pkg = Package(os.path.join(system_dir, package))
        self.pkg.read_names()
        self.pkg.read_imports()
        self.pkg.read_exports()
        self.supers = self.cd.super_map()
        self.props = self.cd.declared_properties()
        self.root = root
        self.cache = {}
        # Every roster the *chosen package* declares: seven are `StargateVehicles` classes, and reading only
        # `StargateContent.u` reported them as classes with no `Class` export (U51). The population is the whole
        # chain, not the direct subclasses: `SQUAD_GoauldGrahamCoulder` extends `SQUAD_GrahamCoulder`, and the
        # one-level rule dropped it while two of M18D's spawners name it (`docs/systems/SQUADS.md`).
        self.mine = set()
        for row in class_rows():
            if row.get("package") != self.package_name or row["class"] == root:
                continue
            cls, seen = row["class"], set()
            while cls in self.supers and cls not in seen:
                seen.add(cls)
                cls = self.supers[cls]
                if cls == root:
                    self.mine.add(row["class"])
                    break

    # -- the defaults block of one class -----------------------------------------------------------
    def inherited(self, cls):
        out, seen = set(), set()
        while cls and cls not in seen:
            seen.add(cls)
            out |= self.props.get(cls, set())
            cls = self.supers.get(cls)
        return out

    def class_export(self, cls):
        return next((e for e in self.pkg.exports
                     if self.pkg.name(e["name"]) == cls and self.pkg.class_name_of(e) == "Class"), None)

    def block(self, cls):
        """(export, start, properties) for a class's defaults block, or `None`."""
        if cls in self.cache:
            return self.cache[cls]
        exp = self.class_export(cls)
        got = None
        if exp is not None:
            data = self.pkg.data[exp["offset"]:exp["offset"] + exp["size"]]
            cands, data = self.cd.candidates(self.pkg, self.ps, exp)
            best = self.cd.choose(cands, self.inherited(cls), self.props.get(cls, set()))
            if best is not None:
                _score, count, start, _names, _bad = best
                block, _end, _reason = self.ps.read_block(data[start:], self.pkg, True)
                got = {"export": exp, "start": start, "count": count, "props": block}
        self.cache[cls] = got
        return got

    def field(self, cls, name):
        got = self.block(cls)
        if not got:
            return None
        return next((p for p in got["props"] if p["name"] == name), None)

    def field_chain(self, cls, name):
        """The first `name` on the class's own chain: a member class may inherit the value.

        `Roster_GoauldGrahamCoulder` extends `Roster_GrahamCoulder` and declares no `PawnClass` of its own, so
        the own-block-only lookup left the one member of `SQUAD_GoauldGrahamCoulder` with no pawn.
        """
        seen = set()
        while cls and cls not in seen:
            seen.add(cls)
            got = self.field(cls, name)
            if got is not None:
                return got
            cls = self.supers.get(cls)
        return None

    def own_defaults(self, export):
        """How many properties an *object's own* payload sets, or 0 when it is not a block.

        A `SquadMember<n>` export is a small tagged block of its own (`PlayerName` for most of them), and the
        count is what separates a member that only names itself from one that overrides the entry's rules.
        """
        data = self.pkg.data[export["offset"]:export["offset"] + export["size"]]
        try:
            props, _end, reason = self.ps.read_block(data, self.pkg, False)
        except Exception:                                   # noqa: BLE001 - a short payload is a count of 0
            return 0
        if reason != "None":
            return 0
        return len(props)

    # -- Members -----------------------------------------------------------------------------------
    def member_refs(self, cls):
        """The member export indices a roster's `Members` array names, or `(None, note)`.

        The array is `count` then one compact index per member; every index has to land on an export whose
        outer is the roster's own `Class` export, which is what makes the reading a measurement rather than
        a parse that happened to consume the bytes.
        """
        got = self.block(cls)
        if not got:
            return None, "no class export" if self.class_export(cls) is None else "no default block"
        entry = next((p for p in got["props"] if p["name"] == "Members"), None)
        if entry is None:
            return [], ""
        raw = entry["value"]
        if not isinstance(raw, str):
            return None, "members not bytes"
        raw = raw.encode("latin1")
        off = 0
        try:
            count, off = self.ps.read_index(raw, off)
        except IndexError:
            return None, "members count unreadable"
        refs = []
        for _ in range(count):
            try:
                ref, off = self.ps.read_index(raw, off)
            except IndexError:
                return None, "members run short"
            refs.append(ref)
        if off != len(raw):
            return None, "members payload %d of %d bytes" % (off, len(raw))
        outer = got["export"]["index"] + 1
        for ref in refs:
            if ref <= 0 or ref > len(self.pkg.exports):
                return None, "member %d is not an export" % ref
            if self.pkg.exports[ref - 1]["outer"] != outer:
                return None, "member %d is not owned by the class" % ref
        return refs, ""

    def member_rows(self, cls):
        refs, note = self.member_refs(cls)
        rows = []
        for i, ref in enumerate(refs or []):
            exp = self.pkg.exports[ref - 1]
            member_cls = self.pkg.class_name_of(exp)
            pawn = None
            entry = self.field_chain(member_cls, "PawnClass")
            if entry is not None and entry.get("ref") is not None:
                pawn = ref_pair(self.pkg, entry["ref"])
            rows.append([cls, i, ref, self.pkg.name(exp["name"]), member_cls, pawn or "",
                         self.own_defaults(exp), note])
        return rows

    def presets(self, cls):
        out = []
        for _col, prop in PRESETS:
            entry = self.field(cls, prop)
            out.append(ref_class(self.pkg, entry["ref"]) if entry and entry.get("ref") is not None else "")
        return out

    def roster_classes(self):
        return sorted(self.mine)


def class_rows(path=os.path.join(INVENTORY, "classes.csv")):
    """`(package, class, super)` for every class the packages declare, from the committed census."""
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def roster_packages(root="SquadRoster"):
    """The packages that declare a subclass of the root, in name order.

    Chain-aware, like the population itself: a package whose only roster extends another roster's class is
    still a package that declares one.
    """
    supers = {r["class"]: r.get("super") for r in class_rows()}
    out = set()
    for r in class_rows():
        cls, seen = r["class"], set()
        while cls in supers and cls not in seen:
            seen.add(cls)
            cls = supers[cls]
            if cls == root:
                out.add(r["package"])
                break
    return sorted(out)


def read_rosters(reader, outdir=None):
    roster_rows, member_rows = [], []
    for cls in sorted(reader.roster_classes()):
        got = reader.block(cls)
        refs, note = reader.member_refs(cls)
        if got is None:
            roster_rows.append([cls, "", "", "", "", 0, 0, note, "", "", "", "", ""])
            continue
        rs = reader.field(cls, "RosterString")
        pt = reader.field(cls, "PawnTag")
        mem = reader.field(cls, "Members")
        mrows = reader.member_rows(cls)
        member_rows.extend(mrows)
        member_classes = "|".join(sorted({r[4] for r in mrows}))
        pawn_classes = "|".join(sorted({r[5] for r in mrows if r[5]}))
        present = reader.presets(cls)
        roster_rows.append([cls, text(rs["value"]) if rs else "", pt["value"] if pt else "",
                            mem.get("size", "") if mem else "", len(refs or []), len(got["props"]),
                            got["start"], note, member_classes, pawn_classes] + present)
    if outdir:
        write_csv(os.path.join(outdir, "squad_rosters.csv"), ROSTER_HEADER, roster_rows)
        write_csv(os.path.join(outdir, "squad_members.csv"), MEMBER_HEADER, member_rows)
    return roster_rows, member_rows


def read_script_names(system_dir, scripts_csv=SYSTEM_DIR_CSV):
    """Do any of the `TSS_*` names a spawner carries exist in a package's own name table?"""
    pairs = []
    with open(scripts_csv, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            pairs.append(row)
    maps = collections.defaultdict(set)
    spawners = collections.Counter()
    for row in pairs:
        name = (row.get("script") or row.get("squad_script") or "").strip()
        if not name:
            continue
        maps[name].add(row.get("map", ""))
        try:
            spawners[name] += int(row.get("spawners") or 0)
        except ValueError:
            pass
    named = collections.defaultdict(set)
    for entry in sorted(os.listdir(system_dir)):
        if not entry.endswith(".u"):
            continue
        pkg = Package(os.path.join(system_dir, entry))
        pkg.read_names()
        if pkg.names is None:
            continue
        table = {pkg.names[i][0] for i in range(len(pkg.names)) if pkg.names[i][0].startswith("TSS_")}
        for name in maps:
            if name in table:
                named[name].add(pkg.package_name)
    rows = []
    for name in sorted(maps):
        pkgs = named.get(name, set())
        rows.append([name, len(maps[name]), spawners[name], len(pkgs), "|".join(sorted(pkgs))])
    return rows


def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)
    print("wrote %s (%d rows)" % (path, len(rows)))


# -- the committed artifacts, without a dump ------------------------------------------------------
def rows_of(path, header):
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.reader(fh)
        got = next(reader)
        if got != header:
            return None, "header is %r, not %r" % (got, header)
        return [r for r in reader], ""


def check(path_rosters=ROSTERS, path_members=MEMBERS):
    """Everything the two artifacts say about themselves, against each other. No dump."""
    fails = []
    rosters, why = rows_of(path_rosters, ROSTER_HEADER)
    if rosters is None:
        fails.append("squad_rosters.csv: %s" % why)
        rosters = []
    members, why = rows_of(path_members, MEMBER_HEADER)
    if members is None:
        fails.append("squad_members.csv: %s" % why)
        members = []
    by_roster = collections.defaultdict(list)
    seen_exports = {}
    for row in members:
        if len(row) != len(MEMBER_HEADER):
            fails.append("squad_members.csv: a row has %d fields" % len(row))
            continue
        # A member export is one object, so one index may appear once. The name/class tests alone cannot see
        # a hand edit: swapping 7589 for its neighbour 7590 passed every other assertion, because the neighbour
        # is a real `SquadMember0` of a real `Roster_*` too (measured while proving this gate bites).
        if row[2] in seen_exports:
            fails.append("squad_members.csv: export %s is both %s and %s"
                         % (row[2], seen_exports[row[2]], row[0]))
        seen_exports[row[2]] = row[0]
        by_roster[row[0]].append(row)
    for cls, rows in by_roster.items():
        idx = [int(r[1]) for r in rows]
        if idx != list(range(len(rows))):
            fails.append("squad_members.csv: %s indices are not 0..%d" % (cls, len(rows) - 1))
        for r in rows:
            if r[3] != "SquadMember%s" % r[1]:
                fails.append("squad_members.csv: %s names %r at index %s" % (cls, r[3], r[1]))
            if not r[4].startswith("Roster_"):
                fails.append("squad_members.csv: %s member %s is class %r" % (cls, r[1], r[4]))
            if not r[5]:
                fails.append("squad_members.csv: %s member %s has no pawn class" % (cls, r[1]))
    for row in rosters:
        if len(row) != len(ROSTER_HEADER):
            fails.append("squad_rosters.csv: a row has %d fields" % len(row))
            continue
        cls, members_n, note = row[0], row[4], row[7]
        rows = by_roster.get(cls, [])
        if note:
            if rows:
                fails.append("squad_rosters.csv: %s is '%s' and has member rows" % (cls, note))
            if members_n not in ("", "0"):
                fails.append("squad_rosters.csv: %s is '%s' and claims %s members" % (cls, note, members_n))
            continue
        if len(rows) != int(members_n):
            fails.append("squad_rosters.csv: %s says %s members, the member file has %d" % (cls, members_n, len(rows)))
        classes = "|".join(sorted({r[4] for r in rows}))
        pawns = "|".join(sorted({r[5] for r in rows if r[5]}))
        if row[8] != classes:
            fails.append("squad_rosters.csv: %s member_classes is stale" % cls)
        if row[9] != pawns:
            fails.append("squad_rosters.csv: %s pawn_classes is stale" % cls)
        if not row[6].isdigit():
            fails.append("squad_rosters.csv: %s block_start %r is not a number" % (cls, row[6]))
    # The population is the whole chain: a roster that extends another roster is a roster too, and a one-level
    # rule dropped `SQUAD_GoauldGrahamCoulder` while two of M18D's spawners name it (`docs/systems/SQUADS.md`).
    declared = {row[0] for row in rosters}
    supers = {r["class"]: r.get("super") for r in class_rows()}
    for row in class_rows():
        cls = row["class"]
        if cls == "SquadRoster" or cls in declared:
            continue
        walk, seen = cls, set()
        while walk in supers and walk not in seen:
            seen.add(walk)
            walk = supers[walk]
            if walk == "SquadRoster":
                fails.append("squad_rosters.csv: %s extends a roster but has no row" % cls)
                break
    if fails:
        for f in fails:
            print("FAIL squad-rosters: %s" % f)
        return 1
    read = sum(1 for r in rosters if not r[7])
    print("ok   squad-rosters: %d rosters, %d read, %d members, %d pawn classes"
          % (len(rosters), read, len(members),
             len({r[5] for r in members if r[5]})))
    return 0


def render_doc(reader_rosters, reader_members):
    read = [r for r in reader_rosters if not r[7]]
    by_roster = collections.Counter(r[0] for r in reader_members)
    multi = sorted(((n, c) for c, n in by_roster.items() if n > 1), reverse=True)
    pawns = sorted({r[5] for r in reader_members if r[5]})
    lines = [
        "| | |",
        "|---|---:|",
        "| `SQUAD_*` classes | %d |" % len(reader_rosters),
        "| defaults block read | **%d** |" % len(read),
        "| with a `PawnTag` | %d |" % sum(1 for r in read if r[2]),
        "| total members | **%d** |" % len(reader_members),
        "| rosters holding more than one | %d |" % len(multi),
        "| member classes | %d |" % len({r[4] for r in reader_members}),
        "| pawn classes named | **%d** |" % len(pawns),
        "| members whose class names no `PawnClass` | %d |" % sum(1 for r in reader_members if not r[5]),
        "",
        "The largest rosters: " + ", ".join("`%s` %d" % (c, n) for n, c in multi[:6]) + ".",
        "",
        "Every one of the %d members resolves to an export named `SquadMember<n>` whose outer is its roster's "
        "own `Class` export, and the member's class carries the `PawnClass` default: **%d pawn classes** across "
        "the corpus." % (len(reader_members), len(pawns)),
    ]
    return "\n".join(lines)


def write_doc(doc, block, check_only=False):
    start = "<!-- generated:squad-rosters -->"
    end = "<!-- /generated:squad-rosters -->"
    if not os.path.exists(doc):
        print("FAIL %s: no such page" % doc)
        return 1
    with open(doc, encoding="utf-8") as fh:
        text = fh.read()
    if start not in text or end not in text:
        print("FAIL %s: no %s markers" % (doc, start))
        return 1
    head, rest = text.split(start, 1)
    _old, tail = rest.split(end, 1)
    new = head + start + "\n" + block + "\n" + end + tail
    if check_only:
        if new != text:
            print("FAIL %s: the generated block is stale (run --write-doc)" % doc)
            return 1
        print("ok   %s: the squad-rosters block is on the artifacts" % doc)
        return 0
    with open(doc, "w", encoding="utf-8") as fh:
        fh.write(new)
    print("wrote %s" % doc)
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("system_dir", nargs="?", help="the dump's System directory")
    ap.add_argument("--package", default="StargateContent.u")
    ap.add_argument("--root", default="SquadRoster", help="root class whose subclasses are rosters")
    ap.add_argument("--class", dest="one", help="one class, with its byte walk")
    ap.add_argument("--walk", action="store_true")
    ap.add_argument("-o", "--out", help="write squad_rosters.csv and squad_members.csv here")
    ap.add_argument("--scripts", action="store_true",
                    help="also census the TSS_* spawner names against the packages' name tables")
    ap.add_argument("--check", action="store_true", help="the committed artifacts, no dump")
    ap.add_argument("--write-doc", metavar="PAGE")
    ap.add_argument("--check-doc", metavar="PAGE")
    args = ap.parse_args()

    if args.check or args.check_doc:
        rc = check()
        if rc:
            return rc
        rosters, _ = rows_of(ROSTERS, ROSTER_HEADER)
        members, _ = rows_of(MEMBERS, MEMBER_HEADER)
        if args.check_doc:
            return write_doc(args.check_doc, render_doc(rosters, members), check_only=True)
        return 0
    if args.system_dir is None:
        if not (args.write_doc or args.check_doc):
            ap.error("system_dir is required unless --check/--check-doc/--write-doc")
        rosters, _ = rows_of(ROSTERS, ROSTER_HEADER)
        members, _ = rows_of(MEMBERS, MEMBER_HEADER)
        if args.check_doc:
            return write_doc(args.check_doc, render_doc(rosters, members), check_only=True)
        return write_doc(args.write_doc, render_doc(rosters, members))

    owner = next((r["package"] for r in class_rows() if r["class"] == args.one), None)
    reader = Reader(args.system_dir, (owner + ".u") if owner else args.package, args.root)
    if args.one:
        got = reader.block(args.one)
        if got is None:
            print("%s: no defaults block" % args.one)
            return 1
        print("%s: %d defaults at +%#x" % (args.one, got["count"], got["start"]))
        for p in got["props"]:
            print("   %-22s %-10s size=%-4s %r" % (p["name"], p["type"], p.get("size"), p.get("value")))
        refs, note = reader.member_refs(args.one)
        print("   members: %s%s" % (refs if refs is not None else "-", (" (%s)" % note) if note else ""))
        return 0

    rosters, members = [], []
    for pkgname in roster_packages(args.root):
        one = Reader(args.system_dir, pkgname + ".u", args.root)
        r, m = read_rosters(one)
        rosters.extend(r)
        members.extend(m)
    outdir = args.out or INVENTORY
    write_csv(os.path.join(outdir, "squad_rosters.csv"), ROSTER_HEADER, rosters)
    write_csv(os.path.join(outdir, "squad_members.csv"), MEMBER_HEADER, members)
    if args.write_doc:
        write_doc(args.write_doc, render_doc(rosters, members))
    if args.scripts:
        write_csv(os.path.join(args.out or INVENTORY, "squad_script_names.csv"),
                  SCRIPT_HEADER, read_script_names(args.system_dir))
    return 0


if __name__ == "__main__":
    sys.exit(main())
