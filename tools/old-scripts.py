#!/usr/bin/env python3
"""Older versions of the game's scripts, found inside asset packages, compared with the shipped ones (docs/OLD_SCRIPTS.md).

    python3 tools/old-scripts.py --dump GAME_DIR [--out DIR] [-o inventory]
    python3 tools/old-scripts.py --dump GAME_DIR --refs                       # does a package refer to these classes?
    python3 tools/old-scripts.py --check                                      # the committed table, no dump

A few texture, mesh and animation packages were saved with script classes in them, source text included. `--out` writes those texts, one
file a class; they are the game's and stay out of the repository (docs/LEGAL.md). The table has names, counts and dates only:

    status          same, changed or gone: against the class of that name in `System/*.u`, white space at line ends not counted
    lines_removed   lines of the old text that are not in the shipped one, as `diff` pairs them; lines_added the other way
    functions_gone  functions of the class whose name no shipped script declares (counted for a changed class)
    latest          the latest date in a comment, day first as the developers wrote it; a lower bound for the age of the text
"""
import argparse
import collections
import csv
import datetime
import difflib
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mesh_data  # noqa: E402

tex = mesh_data.tex
ROOT = os.path.dirname(HERE)
CSV = os.path.join(ROOT, "inventory", "old_scripts.csv")
FIELDS = ["package", "version", "class", "parent", "lines", "status", "shipped_in", "lines_removed", "lines_added", "functions",
          "functions_gone", "latest"]
ENDS = (".utx", ".usx", ".ukx", ".uax")
FUNCTION = re.compile(r"^[ \t]*(?:(?:simulated|final|exec|static|singular|latent|private|protected|native(?:\(\d+\))?)\s+)*"
                      r"(?:function|event)\s+(?:function\s+)?(?:\w+(?:\s*<[^>]*>)?\s+)?(\w+)\s*\(", re.M | re.I)
PARENT = re.compile(r"\bclass\s+\w+\s+(?:extends|expands)\s+(\w+)", re.I)
DATE = re.compile(r"\b(\d{1,2})/(\d{1,2})/((?:20)?0[2-6])\b")


def lines(text):
    return [line.rstrip() for line in text.replace("\r", "").split("\n")]


def code(text):
    return re.sub(r"/\*.*?\*/", "", re.sub(r"//[^\n]*", "", text), flags=re.S)


def functions(text):
    return {name.lower() for name in FUNCTION.findall(code(text))}


def latest(text):
    found = []
    for day, month, year in DATE.findall(text):
        try:
            found.append(datetime.date(2000 + int(year) % 100, int(month), int(day)))
        except ValueError:                       # 10/27/2003: month first, a rare one
            continue
    return max(found).isoformat() if found else ""


def texts(path):
    """(version, {class name: text}) of a package."""
    pkg, out = tex.opened(path), {}
    for e in pkg.exports:
        if pkg.class_name_of(e) != "TextBuffer" or e["outer"] <= 0:
            continue
        b = pkg.data[e["offset"]:e["offset"] + e["size"]]
        size, o = tex.compact(b, 9)              # no properties, two numbers, a string
        if o + size != len(b):
            raise SystemExit("%s: a text of another form" % path)
        out[pkg.name(pkg.exports[e["outer"] - 1]["name"])] = b[o:o + max(size - 1, 0)].decode("latin-1")
    return pkg.data[4], out


def row(package, version, name, text, shipped, known):
    mine, body = lines(text), functions(text)
    parent = PARENT.search(code(text))
    out = dict.fromkeys(FIELDS, 0)
    out.update({"package": package, "version": version, "class": name, "parent": parent.group(1) if parent else "", "lines": len(mine),
                "functions": len(body), "latest": latest(text), "status": "gone", "shipped_in": ""})
    for where, other in shipped.get(name.lower(), ())[:1]:
        theirs = lines(other)
        moves = [line[0] for line in list(difflib.unified_diff(mine, theirs, lineterm="", n=0))[2:]]
        out.update({"shipped_in": where, "status": "changed" if mine != theirs else "same", "lines_removed": moves.count("-"),
                    "lines_added": moves.count("+"), "functions_gone": len(body - known)})
    return out


def survey(dump, out, inventory):
    shipped, known = collections.defaultdict(list), set()
    system = os.path.join(dump, "System")
    for f in sorted(os.listdir(system)):
        if f.lower().endswith(".u"):
            for name, text in texts(os.path.join(system, f))[1].items():
                shipped[name.lower()].append((f, text))
                known |= functions(text)
    rows, copies = [], {}
    for path in sorted(os.path.join(d, f) for d, _, files in os.walk(dump) for f in files if f.lower().endswith(ENDS)):
        version, found = texts(path)
        base = os.path.basename(path)
        for name, text in sorted(found.items()):
            rows.append(row(base, version, name, text, shipped, known))
            if out:
                os.makedirs(os.path.join(out, base), exist_ok=True)
                with open(os.path.join(out, base, name + ".uc"), "w", encoding="utf-8", newline="") as fh:
                    fh.write(text)
        if found:
            twin = copies.setdefault(tuple(sorted(found.items())), base)
            count = collections.Counter(r["status"] for r in rows if r["package"] == base)
            print("%-22s version %d: %3d classes, %3d same, %3d changed, %2d gone, latest date %s%s"
                  % (base, version, len(found), count["same"], count["changed"], count["gone"],
                     max(r["latest"] for r in rows if r["package"] == base) or "none", "" if twin == base else ", the texts of " + twin))
    if inventory:
        with open(os.path.join(inventory, os.path.basename(CSV)), "w", newline="", encoding="utf-8") as fh:
            table = csv.DictWriter(fh, FIELDS, lineterminator="\n")
            table.writeheader()
            table.writerows(rows)
    print("%s old-scripts: %d texts" % ("ok  " if rows else "FAIL", len(rows)))
    return 0 if rows else 1


def import_path(pkg, n):
    """The dotted path of import `n` (negative, as an object reference is)."""
    out = []
    while n < 0 and len(out) < 16:
        entry = pkg.imports[-n - 1]
        out.append(pkg.name(entry["name"]))
        n = entry["outer"]
    return ".".join(reversed(out))


def refs(dump):
    """Imports of all packages against the nine: a class only they have, or a name the shipped script package of the same name lacks."""
    with open(CSV, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    gone = {r["class"].lower() for r in rows if r["status"] == "gone"}
    hosts = {r["package"].lower() for r in rows}
    users, scripts, wanted, bad, count = collections.defaultdict(set), {}, [], 0, 0
    for path in sorted(os.path.join(d, f) for d, _, files in os.walk(dump) for f in files if f.lower().endswith(ENDS + (".u", ".unr"))):
        pkg, base = tex.opened(path), os.path.basename(path).lower()
        if any(not -len(pkg.imports) <= e["outer"] <= 0 for e in pkg.imports):
            print("%-22s not read: its import table has another form (docs/PACKAGE_READER.md)" % base)
            continue
        count += 1
        if base.endswith(".u"):
            scripts[base[:-2]] = {pkg.name(e["name"]).lower() for e in pkg.exports}
        if base in hosts:
            continue
        for n, entry in enumerate(pkg.imports):
            full = import_path(pkg, -n - 1).lower()
            root, last = full.split(".")[0], full.split(".")[-1]
            if pkg.name(entry["class"]) == "Class" and last in gone:
                print("FAIL %s refers to the class %s" % (base, full))
                bad += 1
            if "." in full:
                users[root].add(base)
                wanted.append((base, root, last))
    for host in sorted(hosts):
        stem = host.rsplit(".", 1)[0]
        lacking = {(b, last) for b, root, last in wanted if root == stem and stem in scripts and last not in scripts[stem]}
        print("%-22s %3d packages refer to the name %s%s" % (host, len(users[stem]), stem, "" if stem not in scripts else
              ", which %s.u has first; it lacks %s" % (stem, ", ".join("%s (for %s)" % (last, b) for b, last in sorted(lacking)) or "none of them")))
    print("%s old-scripts: %d packages, %d references to a class only the old copies have" % ("FAIL" if bad else "ok  ", count, bad))
    return 1 if bad else 0


def check():
    bad = []
    sample = "// 1/3/04 and 27/02/04\nclass A extends B;\n/* function No() */\nsimulated function bool Yes( int i )\nstatic final event Go()\n"
    if functions(sample) != {"yes", "go"} or latest(sample) != "2004-03-01" or PARENT.search(code(sample)).group(1) != "B":
        bad.append("the reader of a text")
    old = row("x.utx", 126, "A", sample, {"a": [("S.u", sample.replace("Go", "Run") + "\n")]}, {"yes", "run"})
    if (old["status"], old["lines_removed"], old["lines_added"], old["functions_gone"]) != ("changed", 1, 2, 1):
        bad.append("the comparison")
    with open(CSV, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        moved = int(r["lines_removed"]) + int(r["lines_added"])
        if r["status"] not in ("same", "changed", "gone") or (r["status"] == "changed") != bool(moved) or \
                (r["status"] == "gone") != (not r["shipped_in"]):
            bad.append("%s %s" % (r["package"], r["class"]))
    if bad or not rows:
        print("FAIL old-scripts: %s" % (", ".join(bad[:5]) or "no rows"))
        return 1
    count = collections.Counter(r["status"] for r in rows)
    print("ok   old-scripts: %d texts in %d packages, %d same, %d changed, %d gone"
          % (len(rows), len({r["package"] for r in rows}), count["same"], count["changed"], count["gone"]))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dump", help="the game directory")
    ap.add_argument("--out", help="write the texts here, outside the repository")
    ap.add_argument("-o", "--inventory", help="directory for old_scripts.csv")
    ap.add_argument("--refs", action="store_true", help="look for references to these classes in every package")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check()
    if not args.dump:
        ap.error("--dump")
    if args.refs:
        return refs(args.dump)
    if args.out and os.path.realpath(args.out).startswith((os.path.realpath(ROOT) + os.sep, os.path.realpath(args.dump))):
        ap.error("--out is inside the repository or the game directory")
    return survey(args.dump, args.out, args.inventory)


if __name__ == "__main__":
    sys.exit(main())
