#!/usr/bin/env python3
"""Which corpus file each tuning section's class actually opens -- the loader's own name rule, applied.

`FUN_000287d0` is the reader the game loads a `Tweak_` ini through: it appends `.ini` when the name does not
already end in a dot, composes `D:\\System\\` + the name with every `_` rewritten to `\\` (literal `0x4d0ff8`,
site `0x288fb`), takes the two stock names `System`/`User` from the profile directory member instead (`+0x24`),
and parses the result into a table keyed by the **composed path** (`0x29400`), whose sections are hashed inside
that file's own record (`0x28dc0`, 0x24-byte section records). The query path proves the test is per file, not
corpus-wide: `FConfigCacheIni_GetString(file, section, ...)` calls the reader for one file (`0x2982a`) and then looks the
section up in *that* file's map (`0x29852`), so a section is only visible inside the file it was parsed from.

So a section's reachability is decided by its class's `config(...)` name, and this tool joins the two committed
tables to it: one row per section occurrence of `inventory/tweak_sections.csv`, with the name the class declares,
the arm of the reader's rule it takes, the file that name composes to, and whether that file is the one the
section sits in. A file no class's name composes to is never opened, whatever its sections say.

    python3 tools/tweak-loader.py --dump $(SG1_DUMP)/System -o inventory
    python3 tools/tweak-loader.py --report
    python3 tools/tweak-loader.py --write-doc docs/systems/TUNING.md
    python3 tools/tweak-loader.py --check         # artifacts and the doc block, no dump, writes nothing

Reads the corpus's class declarations and the committed census; no boot, no Ghidra round, no value decoded.
Values are game content and are never written: a row is a name, a path or a verdict.
"""
import argparse
import collections
import csv
import importlib.util
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

DOC = os.path.join(ROOT, "docs", "systems", "TUNING.md")
SECTIONS = os.path.join(ROOT, "inventory", "tweak_sections.csv")
RECORDS = os.path.join(ROOT, "inventory", "class_config_names.csv")
KEYS = os.path.join(ROOT, "inventory", "tweak_keys.csv")
ARTIFACT = "tweak_loader.csv"
FIELDS = ["file", "line", "section", "package", "class", "class_home", "config_name", "arm", "composed",
          "file_named", "verdict"]
ARMS = ("tweak", "profile", "written", "none")
VERDICTS = ("own", "other", "misnamed", "no_name", "no_class")


def _load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), os.path.join(HERE, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


tc = _load("tweak-census")


def rule(config):
    """The reader's arms, as measured at `0x287d0`.

    Returns `(arm, corpus-relative path)`; the path is lowercase and relative to `System/tweak` for the `Tweak_`
    arm, `None` for a name that composes no corpus file.
    """
    if not config:
        return "none", None
    low = config.lower()
    if low in ("system", "user"):
        return "profile", None
    if low.startswith("tweak_"):
        return "tweak", tc.file_for_config(config)
    return "written", None


def record_names():
    """{(package, class): ConfigName} from the class record's closing group (`tools/class-config-name.py`)."""
    out = {}
    if os.path.isfile(RECORDS):
        for r in csv.DictReader(open(RECORDS, newline="", encoding="utf-8")):
            if r["record"]:
                out[(r["package"], r["class"])] = r["record"]
    return out


def class_homes():
    """{class_lower: [package, ...]} for the bare class names of the committed class table.

    A section's path prefix is part of the key the loader looks up, so a section written under the wrong package
    is dead -- but the class it *meant* is still in the table, and its record carries the file it reads. The home
    lookup is what separates "names no class" from "names this one under a package it does not live in".
    """
    out = collections.defaultdict(list)
    path = os.path.join(ROOT, "inventory", "classes.csv")
    for r in csv.DictReader(open(path, newline="", encoding="utf-8")):
        pkg = r.get("package", "")
        if pkg and pkg not in out[r["class"].lower()]:
            out[r["class"].lower()].append(pkg)
    return out


def build(system_dir):
    rows = list(csv.DictReader(open(SECTIONS, newline="", encoding="utf-8")))
    wanted = {(r["package"].lower(), r["class"].lower()) for r in rows if r["resolution"] == "ok"}
    names = tc.config_names(system_dir, wanted)
    # the record is the field the loader asks; the declaration is what the ScriptText says, and the census's
    # disagreement is exactly the classes where only the record has a name
    records = record_names()
    for key, rec in records.items():
        if not names.get(key):
            names[key] = rec
    # which corpus files any class's name composes to
    named = collections.defaultdict(list)
    for (pkg, cls), cfg in names.items():
        arm, path = rule(cfg)
        if arm == "tweak":
            named[path].append("%s.%s" % (pkg, cls))
    out = []
    homes = class_homes()
    for r in rows:
        key = (r["package"].lower(), r["class"].lower())
        cfg = names.get(key) if r["resolution"] == "ok" else None
        home = ""
        if not cfg:
            # The section's prefix is part of its key, but the class it meant may live under another package:
            # take the bare name's home when exactly one package carries it, and its record's file name.
            cands = homes.get(r["class"].lower(), [])
            if len(cands) == 1 and cands[0].lower() != r["package"].lower():
                home = cands[0]
                cfg = names.get((home.lower(), r["class"].lower()))
        arm, path = rule(cfg)
        row = {"file": r["file"], "line": r["line"], "section": r["section"], "package": r["package"],
               "class": r["class"], "class_home": home, "config_name": cfg or "",
               "arm": arm, "composed": path or "",
               "file_named": "yes" if named.get(r["file"].lower()) else "no"}
        if home:
            row["verdict"] = "misnamed"
        elif r["resolution"] != "ok":
            row["verdict"] = "no_class"
        elif not cfg:
            row["verdict"] = "no_name"
        elif path == r["file"].lower():
            row["verdict"] = "own"
        else:
            row["verdict"] = "other"
        out.append(row)
    return out, named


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
            raise SystemExit("FAIL tweak-loader: %s header is %r" % (ARTIFACT, reader.fieldnames))
        return list(reader)


def keys_per_class():
    """Own-key rows per class: the weight a section carries when its class loads."""
    out = collections.Counter()
    for r in csv.DictReader(open(KEYS, newline="", encoding="utf-8")):
        if r["source"] == "own":
            out[r["class"].lower()] += 1
    return out


def totals(rows, cls_keys):
    t = collections.Counter()
    t["sections"] = len(rows)
    for r in rows:
        t["verdict_" + r["verdict"]] += 1
    # a class weight is counted once, under the best verdict its sections reach
    best = {}
    for r in rows:
        cur = best.get(r["class"].lower())
        if cur != "own":
            best[r["class"].lower()] = r["verdict"] if cur is None else ("own" if r["verdict"] == "own" else cur)
    for cls, verdict in best.items():
        t["own_keys" if verdict == "own" else "lost_keys"] += cls_keys.get(cls, 0)
    files = collections.OrderedDict()
    for r in rows:
        files.setdefault(r["file"].lower(), {"file": r["file"], "sections": 0, "named": r["file_named"]})
        files[r["file"].lower()]["sections"] += 1
    t["files"] = len(files)
    t["files_unreached"] = sum(1 for f in files.values() if f["named"] == "no")
    t["files_unreached_sections"] = sum(f["sections"] for f in files.values() if f["named"] == "no")
    arms = collections.Counter(r["arm"] for r in rows)
    t["arms"] = ", ".join("%s %d" % (a, arms.get(a, 0)) for a in ARMS)
    return t, files


def report(rows=None):
    rows = rows or read_artifact()
    t, files = totals(rows, keys_per_class())
    print("sections %d: own %d, other %d, misnamed %d, no_name %d, no_class %d"
          % (t["sections"], t["verdict_own"], t["verdict_other"], t["verdict_misnamed"],
             t["verdict_no_name"], t["verdict_no_class"]))
    print("keys: %d reachable through the class's own file, %d outside it" % (t["own_keys"], t["lost_keys"]))
    print("arms: %s" % t["arms"])
    print("files %d, never opened by any class's name: %d (%d sections)"
          % (t["files"], t["files_unreached"], t["files_unreached_sections"]))
    for f in files.values():
        if f["named"] == "no":
            print("  %-44s %d section(s)" % (f["file"], f["sections"]))


def doc_table(rows):
    t, files = totals(rows, keys_per_class())
    lost = sorted({(r["file"], r["section"], r["verdict"]) for r in rows if r["verdict"] != "own"})
    lines = ["| | count | |", "|---|---:|---|",
             "| section occurrences | %d | the census's own population |" % t["sections"],
             "| the class's name composes to that section's file | %d | reachable whatever the file order |"
             % t["verdict_own"],
             "| the class reads a different file | %d | the section is dead unless its own file is the one named |"
             % t["verdict_other"],
             "| the section names a class of another package | %d | the path is the key, so the row is dead |"
             % t["verdict_misnamed"],
             "| the class declares no `config(...)` | %d | no file name to compose |" % t["verdict_no_name"],
             "| the section names no class | %d | no object to load it |" % t["verdict_no_class"],
             "| keys on an own-file section | %d | applied when that class loads its file |" % t["own_keys"],
             "| keys on a section outside its class's file | %d | not applied through that class |" % t["lost_keys"],
             "| INI files carrying a section | %d | |" % t["files"],
             "| files no class's name composes to | %d | never opened by the tuning reader |" % t["files_unreached"],
             "| sections in those files | %d | |" % t["files_unreached_sections"],
             "| name arms | %s | `Tweak_`, `System`/`User`, other, none |" % t["arms"]]
    if lost:
        lines += ["", "| file | section | verdict |", "|---|---|---|"]
        lines += ["| `%s` | `%s` | %s |" % (f, s, v) for f, s, v in lost[:40]]
    return "\n".join(lines)


def splice(text, name, block):
    start = "<!-- generated:%s -->" % name
    end = "<!-- /generated:%s -->" % name
    i, j = text.find(start), text.find(end)
    if i < 0 or j < 0 or j < i:
        return None
    return text[:i + len(start)] + "\n" + block + "\n" + text[j:]


def write_doc(rows, path=DOC):
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    new = splice(text, "tweak-loader", doc_table(rows))
    if new is None:
        print("FAIL tweak-loader: %s has no <!-- generated:tweak-loader --> markers" % os.path.relpath(path, ROOT))
        return 1
    if new != text:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(new)
        print("wrote %s" % os.path.relpath(path, ROOT))
    else:
        print("ok   tweak-loader: %s is current" % os.path.relpath(path, ROOT))
    return 0


def check():
    """Reconcile the artifact with the census and the doc block. No dump, no writing.

    The declarations cannot be re-read without the dump, but the artifact's own arithmetic can: every section
    occurrence of the census must have a row, every arm and verdict must be a declared name, the composed path
    must be what the arm implies, `file_named` must be recomputable from the rows' own composed paths, and the
    doc block must be the one the rows render.
    """
    sections = list(csv.DictReader(open(SECTIONS, newline="", encoding="utf-8")))
    rows = read_artifact()
    homes_by_class = class_homes()
    if len(rows) != len(sections):
        print("FAIL tweak-loader: %d rows against %d section occurrences" % (len(rows), len(sections)))
        return 1
    # every class's name can open a file, not only the corpus's: the record census carries them all
    named = {r["composed"] for r in rows if r["arm"] == "tweak" and r["composed"]}
    for r in csv.DictReader(open(RECORDS, newline="", encoding="utf-8")):
        arm, path = rule(r["declared"] or r["record"])
        if arm == "tweak" and path:
            named.add(path)
    for r, s in zip(rows, sections):
        if (r["file"], r["line"], r["section"]) != (s["file"], s["line"], s["section"]):
            print("FAIL tweak-loader: row order diverges at %s:%s" % (s["file"], s["line"]))
            return 1
        if r["arm"] not in ARMS or r["verdict"] not in VERDICTS:
            print("FAIL tweak-loader: %s:%s arm %r verdict %r"
                  % (r["file"], r["line"], r["arm"], r["verdict"]))
            return 1
        if r["verdict"] == "misnamed":
            homes = homes_by_class.get(r["class"].lower(), [])
            if r["class_home"] not in homes or r["class_home"].lower() == r["package"].lower():
                print("FAIL tweak-loader: %s:%s home %r does not carry %s"
                      % (r["file"], r["line"], r["class_home"], r["class"]))
                return 1
        elif r["class_home"]:
            print("FAIL tweak-loader: %s:%s carries a home under verdict %r"
                  % (r["file"], r["line"], r["verdict"]))
            return 1
        if r["arm"] == "tweak" and r["composed"] != tc.file_for_config(r["config_name"]):
            print("FAIL tweak-loader: %s:%s composes %r from %r"
                  % (r["file"], r["line"], r["composed"], r["config_name"]))
            return 1
        if r["arm"] != "tweak" and r["composed"]:
            print("FAIL tweak-loader: %s:%s arm %s carries a path" % (r["file"], r["line"], r["arm"]))
            return 1
        if r["file_named"] != ("yes" if r["file"].lower() in named else "no"):
            print("FAIL tweak-loader: %s:%s file_named %r against the rows' own paths"
                  % (r["file"], r["line"], r["file_named"]))
            return 1
        want = ("misnamed" if r["class_home"] else
                "no_class" if s["resolution"] != "ok" else
                "no_name" if not r["config_name"] else
                "own" if r["composed"] == r["file"].lower() else "other")
        if r["verdict"] != want:
            print("FAIL tweak-loader: %s:%s verdict %r, the rows imply %r"
                  % (r["file"], r["line"], r["verdict"], want))
            return 1
    with open(DOC, encoding="utf-8") as fh:
        text = fh.read()
    if splice(text, "tweak-loader", doc_table(rows)) != text:
        print("FAIL tweak-loader: docs/systems/TUNING.md block is stale")
        return 1
    print("ok   tweak-loader: %d rows, %d sections, artifact and doc block reconcile" % (len(rows), len(sections)))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump", help="the game directory's System/ (for the class declarations)")
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "inventory"))
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--write-doc", nargs="?", const=DOC, metavar="PATH")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check()
    if args.report:
        report()
        return 0
    if args.write_doc:
        return write_doc(read_artifact(), args.write_doc)
    if not args.dump:
        ap.error("one of --dump, --report, --write-doc or --check is required")
    rows, named = build(args.dump)
    print("wrote %s (%d rows)" % (os.path.relpath(write(rows, args.out), ROOT), len(rows)))
    report(rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
