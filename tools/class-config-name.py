#!/usr/bin/env python3
"""The class record's `ConfigName`: the field the loader asks for a file, against the script declaration.

`UClass::Serialize` writes a closing group after the record's units -- a names array, a reference field, one name
and a second names array (`tools/class-tail-run.py`, `tools/class-record-open-tail.py`). The third field is the
class's `ConfigName`, the name `FUN_000287d0` composes a path from, and the census's one disagreement is the
classes whose *script declaration* carries no `config(...)` while the record sets `0x4:Config`: the record's name
is where that is settled.

The two committed readers each measure the field and neither resolves it: `class_tail_run.csv` carries the index
for the rows whose group ends on the block start, `class_record_open_tail.csv` carries the group's hex for the
rows whose block start falls inside it. This tool joins both to the package's name table -- the index is a name
index, so it can only be read from the package -- and compares the result with the declaration the corpus census
already read:

    python3 tools/class-config-name.py --dump $(SG1_DUMP)/System -o inventory
    python3 tools/class-config-name.py --report
    python3 tools/class-config-name.py --check          # the artifact against its two inputs, no dump

A record name that names a `Tweak_` file is a placement claim: the class reads that file whatever its declaration
says. `--report` prints the rows where the two disagree and the rows the shipped group grammar cannot read.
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

import ue2pkg  # noqa: E402

ARTIFACT = "class_config_names.csv"
CLOSED = os.path.join(ROOT, "inventory", "class_tail_run.csv")
OPEN = os.path.join(ROOT, "inventory", "class_record_open_tail.csv")
FIELDS = ["package", "class", "flag", "declared", "record_index", "record", "verdict"]
VERDICTS = ("agree", "record_only", "declared_only", "differ", "unreadable")


def _load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), os.path.join(HERE, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


tc = _load("tweak-census")


def read_index(buf, off):
    """UE2 `FCompactIndex`, the same grammar `class-record-open-tail.py` walks."""
    b = buf[off]
    sign, cont, val = b & 0x80, b & 0x40, b & 0x3F
    off += 1
    shift = 6
    while cont and shift < 32:
        b = buf[off]
        off += 1
        cont = b & 0x80
        val |= (b & 0x7F) << shift
        shift += 7
    return (-val if sign else val), off


def walk_names(buf, p, nnames, max_names=256):
    count, o = read_index(buf, p)
    if count < 0 or count > max_names:
        return None
    vals = []
    for _ in range(count):
        v, o = read_index(buf, o)
        vals.append(v)
    if any(not (0 <= v < nnames) for v in vals):
        return None
    return {"vals": vals, "end": o}


def cfg_from_group(hexs, nnames):
    """The group's name field, from its hex: names array, reference, name, list array."""
    buf = bytes(int(x, 16) for x in hexs.split())
    names = walk_names(buf, 0, nnames)
    if names is None:
        return None
    q = names["end"]
    try:
        _, q = read_index(buf, q)
        cfg, q = read_index(buf, q)
    except IndexError:
        return None
    if not (0 <= cfg < nnames):
        return None
    walk_names(buf, q, nnames)
    return cfg


def inputs():
    """{(package, class): (index or hex, kind)} from the two committed readers."""
    out = {}
    for r in csv.DictReader(open(OPEN, newline="", encoding="utf-8")):
        key = (r["package"].lower(), r["class"].lower())
        if r["group_hex"]:
            out[key] = ("hex", r["group_hex"])
    for r in csv.DictReader(open(CLOSED, newline="", encoding="utf-8")):
        key = (r["package"].lower(), r["class"].lower())
        if key not in out and r["cfg_name"]:
            out[key] = ("index", r["cfg_name"])
    return out


def flags():
    """{class_lower: class_flags} from the committed class table -- `0x4:Config` is the loader's own test."""
    out = {}
    for r in csv.DictReader(open(os.path.join(ROOT, "inventory", "classes.csv"), newline="", encoding="utf-8")):
        out[r["class"].lower()] = r.get("class_flags", "")
    return out


def build(system_dir):
    found = inputs()
    flag_of = flags()
    pkgs = {}
    for name in sorted(os.listdir(system_dir)):
        if name.lower().endswith(".u"):
            pkgs[name[:-2].lower()] = os.path.join(system_dir, name)
    declared = tc.config_names(system_dir, set(found))
    rows = []
    names_cache = {}
    for (pkg, cls), (kind, val) in sorted(found.items()):
        if pkg not in names_cache:
            p = ue2pkg.Package(pkgs[pkg]) if pkg in pkgs else None
            if p is not None:
                p.read_names()
            names_cache[pkg] = p
        p = names_cache[pkg]
        record, index = "", ""
        if p is not None:
            nnames = len(p.names)
            idx = int(val) if kind == "index" else cfg_from_group(val, nnames)
            if idx is not None and 0 <= idx < nnames:
                index = idx
                record = p.name(idx)
        dec = declared.get((pkg, cls)) or ""
        if not record:
            verdict = "unreadable" if not dec else "declared_only"
        elif not dec:
            verdict = "record_only"
        elif record.lower() == dec.lower():
            verdict = "agree"
        else:
            verdict = "differ"
        rows.append({"package": pkg, "class": cls, "flag": "yes" if "0x4:Config" in flag_of.get(cls, "") else "no",
                     "declared": dec, "record_index": index, "record": record, "verdict": verdict})
    return rows


def write(rows, out_dir):
    path = os.path.join(out_dir, ARTIFACT)
    tmp = path + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\r\n")
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)
    return path


def read_artifact():
    path = os.path.join(ROOT, "inventory", ARTIFACT)
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames != FIELDS:
            raise SystemExit("FAIL class-config-name: %s header is %r" % (ARTIFACT, reader.fieldnames))
        return list(reader)


def corpus_classes():
    """The classes the tuning corpus's sections name -- the population the loader question is about."""
    out = set()
    path = os.path.join(ROOT, "inventory", "tweak_sections.csv")
    for r in csv.DictReader(open(path, newline="", encoding="utf-8")):
        if r["resolution"] == "ok":
            out.add((r["package"].lower(), r["class"].lower()))
    return out


def report(rows=None):
    rows = rows or read_artifact()
    c = collections.Counter(r["verdict"] for r in rows)
    print("classes %d: %s" % (len(rows), ", ".join("%s %d" % (v, c.get(v, 0)) for v in VERDICTS)))
    print("record names that are Tweak_ files: %d"
          % sum(1 for r in rows if r["record"].lower().startswith("tweak_")))
    corpus = corpus_classes()
    flagged = [r for r in rows if (r["package"], r["class"]) in corpus and r["flag"] == "yes" and not r["declared"]]
    print("corpus classes read: %d; flagged 0x4:Config with no declared name: %d" % (len(corpus), len(flagged)))
    for r in flagged:
        print("  %s.%s -> %r" % (r["package"], r["class"], r["record"]))
    for v in ("differ", "unreadable"):
        for r in rows:
            if r["verdict"] == v and (r["package"], r["class"]) in corpus:
                print("  %-9s %s.%s declared=%r record=%r" % (v, r["package"], r["class"], r["declared"],
                                                              r["record"]))


def check():
    """The artifact against its two inputs and its own verdicts. No dump, no writing."""
    found = inputs()
    rows = read_artifact()
    if len(rows) != len(found):
        print("FAIL class-config-name: %d rows against %d classes in the two readers" % (len(rows), len(found)))
        return 1
    for r in rows:
        key = (r["package"], r["class"])
        if key not in found:
            print("FAIL class-config-name: %s.%s is not a class the readers carry" % key)
            return 1
        if r["flag"] not in ("yes", "no"):
            print("FAIL class-config-name: %s.%s flag %r" % (key[0], key[1], r["flag"]))
            return 1
        if r["verdict"] not in VERDICTS:
            print("FAIL class-config-name: %s.%s verdict %r" % (key[0], key[1], r["verdict"]))
            return 1
        if bool(r["record"]) != bool(r["record_index"]):
            print("FAIL class-config-name: %s.%s carries a name without an index" % key)
            return 1
        want = ("unreadable" if not r["record"] and not r["declared"] else
                "declared_only" if not r["record"] else
                "record_only" if not r["declared"] else
                "agree" if r["record"].lower() == r["declared"].lower() else "differ")
        if r["verdict"] != want:
            print("FAIL class-config-name: %s.%s verdict %r, its own fields imply %r"
                  % (key[0], key[1], r["verdict"], want))
            return 1
    print("ok   class-config-name: %d classes, artifact reconciles with both readers" % len(rows))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump", help="the game directory's System/ (for the name tables and declarations)")
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "inventory"))
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check()
    if args.report:
        report()
        return 0
    if not args.dump:
        ap.error("one of --dump, --report or --check is required")
    rows = build(args.dump)
    print("wrote %s (%d rows)" % (os.path.relpath(write(rows, args.out), ROOT), len(rows)))
    report(rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
