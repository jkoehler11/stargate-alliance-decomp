#!/usr/bin/env python3
"""What one mission load actually asks the config cache for: the runtime half of PLAN 2.5x.

The static half of 2.5 closes from every entry -- the loader's only file is the object's own class
`ConfigName` -- but the corpus cannot say which of those files a *level* asks for, because the objects are
spawned, not shipped. `tools/xemu/bp-fstrings.py` arms the slot-3 read inside `UObject::LoadConfig`
(`0x6b622`) and decodes its four arguments as strings; this tool turns one run's CSV into the committed census:
one row per `(section, file)` pair, its key count, and whether the file is the one the section's class composes
to from its record's `ConfigName`.

    python3 tools/tweak-runtime.py --from-csv $WORK/tune-rt/index-11/loadconfig.csv -o inventory
    python3 tools/tweak-runtime.py --report
    python3 tools/tweak-runtime.py --write-doc docs/systems/TUNING.md
    python3 tools/tweak-runtime.py --check         # artifact, doc block and the committed CSV, no dump

The join is the falsifier: a `differ` row is a level asking a file its class's record does not name, and that is
the one shape the static census cannot produce. Values are never read -- the decoder sees the out buffer as an
empty string -- so the artifact carries names only.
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

DOC = os.path.join(ROOT, "docs", "systems", "TUNING.md")
RUNS = os.path.join(ROOT, "inventory", "loadconfig_runtime_runs.csv")
ARTIFACT = "loadconfig_runtime.csv"
CLASSES = os.path.join(ROOT, "inventory", "classes.csv")
NAMES = os.path.join(ROOT, "inventory", "class_config_names.csv")
FIELDS = ["section", "package", "class", "class_home", "file", "composed", "verdict", "keys", "reads",
          "first_s", "last_s", "run"]
RUN_FIELDS = ["run", "index", "iso_sha256", "boot_seconds", "arm_at_s", "window_s", "stops", "pairs", "csv"]
VERDICTS = ("agree", "differ", "unknown")


def _load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), os.path.join(HERE, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


tc = _load("tweak-census")


def classes():
    """{(package_lower, class_lower): row} plus {class_lower: [package, ...]}."""
    by_key, by_name = {}, collections.defaultdict(list)
    for r in csv.DictReader(open(CLASSES, newline="", encoding="utf-8")):
        pkg = r.get("package", "")
        by_key[(pkg.lower(), r["class"].lower())] = r
        if pkg and pkg not in by_name[r["class"].lower()]:
            by_name[r["class"].lower()].append(pkg)
    return by_key, by_name


def record_names():
    out = {}
    for r in csv.DictReader(open(NAMES, newline="", encoding="utf-8")):
        if r["record"]:
            out[(r["package"].lower(), r["class"].lower())] = r["record"]
    return out


def resolve(section, by_key, by_name, records):
    """(package, class, class_home, config_name) for one `Prefix.Class` section."""
    prefix, _, cls = section.partition(".")
    if not cls:
        return "", section, "", ""
    key = (prefix.lower(), cls.lower())
    if key in by_key:
        return prefix, cls, "", records.get(key, "")
    homes = by_name.get(cls.lower(), [])
    if len(homes) == 1:
        return prefix, cls, homes[0], records.get((homes[0].lower(), cls.lower()), "")
    return prefix, cls, "", ""


def aggregate(path, by_key, by_name, records, run, index, meta):
    groups = collections.OrderedDict()
    with open(path, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            section = (r.get("section") or "").strip()
            key = (r.get("key") or "").strip()
            name = (r.get("filename") or "").strip()
            if not section or not name:
                continue
            g = groups.setdefault((section, name), {"keys": collections.OrderedDict(), "reads": 0,
                                                    "first": None, "last": None})
            g["reads"] += 1
            g["keys"][key] = g["keys"].get(key, 0) + 1
            t = float(r.get("elapsed") or 0)
            g["first"] = t if g["first"] is None else min(g["first"], t)
            g["last"] = t if g["last"] is None else max(g["last"], t)
    rows = []
    for (section, name), g in groups.items():
        pkg, cls, home, cfg = resolve(section, by_key, by_name, records)
        composed = tc.file_for_config(cfg) if cfg else ""
        # the loader is handed the *name*; the composed path is what makes two spellings comparable
        observed = tc.file_for_config(name)
        verdict = ("unknown" if not cfg else
                   "agree" if (cfg.lower() == name.lower() or (composed and composed == observed)) else "differ")
        rows.append({"section": section, "package": pkg, "class": cls, "class_home": home,
                     "file": name, "composed": composed or "", "verdict": verdict,
                     "keys": len(g["keys"]), "reads": g["reads"],
                     "first_s": "%.1f" % g["first"], "last_s": "%.1f" % g["last"], "run": run})
    return rows


def run_rows(path):
    """The committed run manifest is optional; the artifact is the census."""
    if not os.path.isfile(path):
        return []
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames != RUN_FIELDS:
            raise SystemExit("FAIL tweak-runtime: %s header is %r" % (RUNS, reader.fieldnames))
        return list(reader)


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
            raise SystemExit("FAIL tweak-runtime: %s header is %r" % (ARTIFACT, reader.fieldnames))
        return list(reader)


def totals(rows):
    t = collections.Counter()
    t["pairs"] = len(rows)
    for r in rows:
        t["verdict_" + r["verdict"]] += 1
    t["sections"] = len({r["section"] for r in rows})
    t["files"] = len({r["file"].lower() for r in rows})
    t["keys"] = sum(int(r["keys"]) for r in rows)
    t["reads"] = sum(int(r["reads"]) for r in rows)
    return t


def report(rows=None):
    rows = rows or read_artifact()
    t = totals(rows)
    print("pairs %d over %d section(s) and %d file(s): %d key(s) read, %d read(s)"
          % (t["pairs"], t["sections"], t["files"], t["keys"], t["reads"]))
    print("verdicts: agree %d, differ %d, unknown %d"
          % (t["verdict_agree"], t["verdict_differ"], t["verdict_unknown"]))
    for r in rows:
        print("  %-42s %-32s %-8s %3s key(s)" % (r["section"], r["file"], r["verdict"], r["keys"]))


def doc_table(rows):
    t = totals(rows)
    runs = sorted({r["run"] for r in rows})
    lines = ["| | count | |", "|---|---:|---|",
             "| `(section, file)` pairs | %d | one row per pair the loader asked for |" % t["pairs"],
             "| distinct sections | %d | the object name and class the loader composed |" % t["sections"],
             "| distinct files | %d | the class `ConfigName`s a level opened |" % t["files"],
             "| keys read | %d | every key the log holds, deduplicated per pair |" % t["keys"],
             "| pairs whose file is the class's own | %d | `ConfigName` composed, as the static census says |"
             % t["verdict_agree"],
             "| pairs whose file is a different one | %d | the falsifier the static half cannot see |"
             % t["verdict_differ"],
             "| pairs with no class record | %d | resolve no `ConfigName`, so nothing to compare |"
             % t["verdict_unknown"]]
    if runs:
        lines += ["| runs | %d | %s |" % (len(runs), ", ".join(sorted(runs)))]
    lines += ["", "| section | file | verdict | keys |", "|---|---|---|---:|"]
    for r in rows:
        lines.append("| `%s` | `%s` | %s | %d |" % (r["section"], r["file"], r["verdict"], int(r["keys"])))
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
    new = splice(text, "tweak-runtime", doc_table(rows))
    if new is None:
        print("FAIL tweak-runtime: %s has no <!-- generated:tweak-runtime --> markers" % os.path.relpath(path, ROOT))
        return 1
    if new != text:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(new)
        print("wrote %s" % os.path.relpath(path, ROOT))
    else:
        print("ok   tweak-runtime: %s is current" % os.path.relpath(path, ROOT))
    return 0


def check():
    """Reconcile the artifact with its inputs and the doc block. No run, no dump, no writing."""
    rows = read_artifact()
    by_key, by_name = classes()
    records = record_names()
    for r in rows:
        if r["verdict"] not in VERDICTS:
            print("FAIL tweak-runtime: %s.%s verdict %r" % (r["package"], r["class"], r["verdict"]))
            return 1
        pkg, cls, home, cfg = resolve(r["section"], by_key, by_name, records)
        if (pkg, cls) != (r["package"], r["class"]):
            print("FAIL tweak-runtime: %s resolves %s.%s, the row says %s.%s"
                  % (r["section"], pkg, cls, r["package"], r["class"]))
            return 1
        composed = tc.file_for_config(cfg) if cfg else ""
        observed = tc.file_for_config(r["file"])
        want = ("unknown" if not cfg else
                "agree" if (cfg.lower() == r["file"].lower() or (composed and composed == observed)) else "differ")
        if want != r["verdict"]:
            print("FAIL tweak-runtime: %s in %s is %r, the join says %r" % (r["section"], r["file"], r["verdict"], want))
            return 1
        if not (r["keys"].isdigit() and int(r["keys"]) > 0):
            print("FAIL tweak-runtime: %s carries %r keys" % (r["section"], r["keys"]))
            return 1
    with open(DOC, encoding="utf-8") as fh:
        text = fh.read()
    if splice(text, "tweak-runtime", doc_table(rows)) != text:
        print("FAIL tweak-runtime: docs/systems/TUNING.md block is stale")
        return 1
    print("ok   tweak-runtime: %d pair(s), artifact and doc block reconcile" % len(rows))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-csv", help="a bp-fstrings.py run CSV to aggregate")
    ap.add_argument("--run", default="index-11", help="the run id the rows carry")
    ap.add_argument("--index", default="11", help="the map-list index the run selected")
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "inventory"))
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--write-doc", nargs="?", const=DOC, metavar="PATH")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check()
    if args.from_csv:
        by_key, by_name = classes()
        rows = aggregate(args.from_csv, by_key, by_name, record_names(), args.run, args.index, {})
        print("%d pair(s)" % len(rows))
        print("wrote %s" % os.path.relpath(write(rows, args.out), ROOT))
    if args.write_doc:
        return write_doc(read_artifact(), args.write_doc)
    if args.report or not args.from_csv:
        report()
    return 0


if __name__ == "__main__":
    sys.exit(main())
