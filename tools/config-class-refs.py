#!/usr/bin/env python3
"""Which classes the shipped tuning corpus names as a value (PLAN 5.6 cut-content evidence, PLAN 2.5x).

`tools/class-reach.py` asks, for each of the 2,319 classes, whether anything in the dump is built out of it, from
eight committed artifacts. The `defaultproperties` channel is the last one added: a class literal in a reached
class's block. This is the same evidence one file over -- a tuning INI states `BulletEmitterClass=class'X'` on a
surface's own section, and the loader applies that value to a `config` `Class<...>` property when the surface
class loads. The class named there is instantiated by the engine on a bullet impact, so a rebuild has to carry
it, and nothing else in `inventory/` sees it.

Five rules make a row, and each is a committed artifact rather than a reading of this tool:

  * the file is in the tuning corpus, `System/tweak/**.ini` (the 137 files `tools/tweak-census.py` counts);
  * its section resolves and sits in the **class's own** file (`tweak_sections.csv`, `file_match=match`) -- the
    loader looks a section up inside one parsed file, so a section in another class's file is never applied;
  * the key is a **`config`** property on that class's chain (`tweak_keys.csv`, `config=yes`) -- UE2 copies a
    value into a property only when the chain marks it `CPF_Config`;
  * the literal resolves to a class in `inventory/classes.csv`;
  * the literal is the **declared type** of the property (`Class<T>`, or `array< Class<T> >`) or a subclass of it
    (`class_properties.csv`), so the value is storable rather than the wrong shape.

A line whose key is commented out (`//Key=...`) or whose value is behind a `;` comment is not a value and is not
a row; both cases exist in this corpus and each one would otherwise name a class nothing reads.

    python3 tools/config-class-refs.py DUMP/System -o inventory   # writes the CSV + summary (needs the dump)
    python3 tools/config-class-refs.py --check                    # no dump: reconcile the committed CSV
    python3 tools/config-class-refs.py --readers DUMP/System -o inventory   # who spawns each named key
    python3 tools/config-class-refs.py --write-doc docs/systems/TUNING.md
    python3 tools/config-class-refs.py --check-doc docs/systems/TUNING.md

The CSV is `file,section,key,index,literal,class,target_package,target_class,declared_class,declared_type,
type_ok`: `file` is relative to `System/tweak/` (the same convention as `tweak_sections.csv`), `index` is the
ordinal of the literal inside an array value, `class` is the section's class as the tree spells it, and
`declared_class` is the class on the chain that declares the property. No property value other than the class
literal is written -- the literal is a class name the tree already carries.
"""
import argparse
import collections
import csv
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORPUS = "tweak"
SUFFIXES = (".ini", ".int")
LITERAL = re.compile(r"[Cc]lass'([A-Za-z_][A-Za-z0-9_.]*)'")
CLASS_TYPE = re.compile(r"Class<\s*([A-Za-z_][A-Za-z0-9_]*)\s*>")
CONFIG_FLAG = "0x4000"
COLUMNS = ["file", "section", "key", "index", "literal", "class", "target_package", "target_class",
           "declared_class", "declared_type", "type_ok", "refs"]
SUMMARY = "config_class_refs_summary.csv"


def rows_of(name, outdir="inventory"):
    path = os.path.join(ROOT, outdir, name)
    if not os.path.isfile(path):
        return []
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def read_artifact(outdir="inventory"):
    path = os.path.join(ROOT, outdir, "config_class_refs.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def tables(outdir="inventory"):
    """The five committed indexes the rules read, keyed case-insensitively."""
    classes = rows_of("classes.csv", outdir)
    known = {r["class"].lower(): r["class"] for r in classes}
    package = {r["class"].lower(): r["package"] for r in classes}
    super_of = {r["class"].lower(): (r["super"] or "").lower() for r in classes}
    props = collections.defaultdict(list)
    for r in rows_of("class_properties.csv", outdir):
        if CONFIG_FLAG in (r.get("property_flags") or ""):
            props[(r["class"].lower(), r["property"].lower())].append(r)
    sections = {(r["file"], r["section"].rsplit(".", 1)[-1].lower()): r
                for r in rows_of("tweak_sections.csv", outdir)}
    keys = {(r["class"].lower(), r["key"].lower()): r for r in rows_of("tweak_keys.csv", outdir)}
    return known, package, super_of, props, sections, keys


def chain(name, super_of):
    """The class and its ancestors, case-folded."""
    out, seen = [], set()
    cur = name.lower()
    while cur and cur not in seen:
        out.append(cur)
        seen.add(cur)
        cur = super_of.get(cur, "")
    return out


def declared(prop_rows, klass, key, super_of):
    """The property row that decides the value: the nearest ancestor that declares it `config`."""
    for anc in chain(klass, super_of):
        for r in prop_rows.get((anc, key), ()):
            return r
    return None


def wanted_class(friendly):
    m = CLASS_TYPE.search(friendly or "")
    return m.group(1).lower() if m else ""


def walk(system_dir):
    """Yield (file, line number, section, key, literal, index) for every class literal in a key's value."""
    for base, _dirs, files in os.walk(system_dir):
        for one in sorted(files):
            if not one.lower().endswith(SUFFIXES):
                continue
            path = os.path.join(base, one)
            rel = os.path.relpath(path, system_dir).replace(os.sep, "/")
            section = ""
            with open(path, encoding="latin-1") as fh:
                for lineno, line in enumerate(fh, start=1):
                    text = line.strip()
                    if text.startswith("[") and text.endswith("]"):
                        section = text[1:-1]
                        continue
                    body = text.split(";", 1)[0]
                    if not body or body.startswith("//") or "=" not in body:
                        continue
                    key, value = body.split("=", 1)
                    for index, literal in enumerate(LITERAL.findall(value)):
                        yield rel, lineno, section, key.strip(), literal, index


def build(system_dir):
    known, package, super_of, props, sections, keys = tables()
    graph = collections.Counter()
    drops = collections.Counter()
    lines = 0
    for rel, _lineno, section, key, literal, index in walk(system_dir):
        lines += 1
        if not rel.startswith(CORPUS + "/"):
            drops["outside the tuning corpus"] += 1
            continue
        corpus_file = rel[len(CORPUS) + 1:]
        short = section.rsplit(".", 1)[-1]
        sec = sections.get((corpus_file, short.lower()))
        if sec is None or sec["file_match"] != "match":
            drops["section not in its class's own file"] += 1
            continue
        klass = short.lower()
        krow = keys.get((klass, key.lower()))
        if krow is None or krow["config"] != "yes":
            drops["key not a config property on the chain"] += 1
            continue
        target = known.get(literal.rsplit(".", 1)[-1].lower())
        if target is None:
            drops["literal names no class"] += 1
            continue
        prop = declared(props, klass, key.lower(), super_of)
        want = wanted_class(prop["friendly_type"] if prop else "")
        type_ok = "yes" if want and want in chain(target, super_of) else "no"
        if not want:
            drops["property carries no Class<...> type"] += 1
            continue
        if type_ok == "no":
            drops["literal is not the property's declared type"] += 1
            continue
        graph[(corpus_file, sec["section"], key, index, literal, known[klass], package[target.lower()],
               target, prop["class"], prop["friendly_type"], type_ok)] += 1
    return graph, drops, lines


def write(graph, outdir, drops=None, lines=0):
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, "config_class_refs.csv")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(COLUMNS)
        for key in sorted(graph):
            w.writerow(list(key) + [graph[key]])
    print("wrote %s (%d rows)" % (path, len(graph)))
    if drops is not None:
        write_summary(graph, outdir, drops, lines)
    return path


def summary_rows(graph, drops, lines):
    targets = {k[7] for k in graph}
    carriers = {k[5] for k in graph}
    files = {k[0] for k in graph}
    sections = {(k[0], k[1]) for k in graph}
    keys = {k[2].lower() for k in graph}
    out = [("literal_lines", lines, "`class'X'` in a key's value over the whole `System` INI/INT text"),
           ("refs", len(graph), "rows: one applied value per class literal"),
           ("distinct_targets", len(targets), "classes named as a value"),
           ("distinct_carriers", len(carriers), "classes whose section names one"),
           ("files", len(files), "tuning files carrying a row"),
           ("sections", len(sections), "sections carrying a row"),
           ("keys", len(keys), "distinct property names"),
           ("corpus_files", 137, "`System/tweak/**.ini` (tools/tweak-census.py)")]
    for name, n in sorted(drops.items()):
        out.append(("dropped:" + name, n, "not an applied value"))
    return out


def write_summary(graph, outdir, drops, lines):
    path = os.path.join(outdir, SUMMARY)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["metric", "value", "detail"])
        for row in summary_rows(graph, drops, lines):
            w.writerow(list(row))
    print("wrote %s" % path)
    return path


def summarise(graph):
    targets = collections.Counter()
    for key, n in graph.items():
        targets[key[7]] += n
    print("%d rows over %d carriers naming %d classes; keys %s"
          % (len(graph), len({k[5] for k in graph}), len(targets),
             ", ".join("%s %d" % kv for kv in collections.Counter(k[2].lower() for k in graph).most_common(6))))
    print("top targets: %s" % ", ".join("%s %d" % kv for kv in targets.most_common(8)))


def check(outdir="inventory"):
    """Reconcile the artifact against the five committed indexes. No dump, no writing.

    The literals cannot be re-extracted without the dump, but every rule that admitted a row can be re-run on
    the committed columns, and the summary must agree with the rows' own arithmetic.
    """
    path = os.path.join(ROOT, outdir, "config_class_refs.csv")
    if not os.path.isfile(path):
        sys.exit("FAIL config-class-refs: %s is missing" % path)
    got = read_artifact(outdir)
    if not got:
        sys.exit("FAIL config-class-refs: %s is empty" % path)
    known, package, super_of, props, sections, keys = tables(outdir)
    ident = [(r["file"], r["section"], r["key"], r["index"], r["literal"], r["target_class"]) for r in got]
    if ident != sorted(set(ident)):
        sys.exit("FAIL config-class-refs: %s rows are unsorted or duplicated" % path)
    for r in got:
        short = r["section"].rsplit(".", 1)[-1].lower()
        sec = sections.get((r["file"], short))
        if sec is None or sec["file_match"] != "match":
            sys.exit("FAIL config-class-refs: %s %s is not an own-file section" % (r["file"], r["section"]))
        krow = keys.get((short, r["key"].lower()))
        if krow is None or krow["config"] != "yes":
            sys.exit("FAIL config-class-refs: %s %s: %s is not a config key on the chain"
                     % (r["file"], r["section"], r["key"]))
        target = known.get(r["literal"].rsplit(".", 1)[-1].lower())
        if target is None or target != r["target_class"]:
            sys.exit("FAIL config-class-refs: %s: literal %r resolves to %r, not %r"
                     % (r["file"], r["literal"], target, r["target_class"]))
        if package.get(target.lower()) != r["target_package"]:
            sys.exit("FAIL config-class-refs: %s: %s's package is %r, not %r"
                     % (r["file"], target, package.get(target.lower()), r["target_package"]))
        if known.get(short) != r["class"]:
            sys.exit("FAIL config-class-refs: %s: section class %r is %r in the tree"
                     % (r["file"], r["section"], known.get(short)))
        prop = declared(props, short, r["key"].lower(), super_of)
        if prop is None:
            sys.exit("FAIL config-class-refs: %s: %s declares no config %s" % (r["file"], r["class"], r["key"]))
        if (prop["class"], prop["friendly_type"]) != (r["declared_class"], r["declared_type"]):
            sys.exit("FAIL config-class-refs: %s: %s.%s is declared on %s as %r, not %r as %r"
                     % (r["file"], r["class"], r["key"], prop["class"], prop["friendly_type"],
                        r["declared_class"], r["declared_type"]))
        want = wanted_class(r["declared_type"])
        ok = "yes" if want and want in chain(target, super_of) else "no"
        if ok != r["type_ok"] or ok != "yes":
            sys.exit("FAIL config-class-refs: %s: %s is not a %s" % (r["file"], target, r["declared_type"]))
    summary = {r["metric"]: r["value"] for r in rows_of(SUMMARY, outdir)}
    if not summary:
        sys.exit("FAIL config-class-refs: %s is missing" % os.path.join(outdir, SUMMARY))
    expect = {"refs": len(got), "distinct_targets": len({r["target_class"] for r in got}),
              "distinct_carriers": len({r["class"] for r in got}),
              "files": len({r["file"] for r in got}), "sections": len({(r["file"], r["section"]) for r in got}),
              "keys": len({r["key"].lower() for r in got})}
    for metric, value in expect.items():
        if summary.get(metric) != str(value):
            sys.exit("FAIL config-class-refs: %s says %s, the rows say %d"
                     % (SUMMARY, summary.get(metric), value))
    readers = read_readers(outdir)
    if readers:
        named = {r["key"].lower() for r in got}
        known_cls = {(r["package"], r["class"]) for r in csv.DictReader(open(os.path.join(ROOT, outdir,
                                                                                        "classes.csv"), newline=""))}
        for r in readers:
            if r["key"].lower() not in named:
                sys.exit("FAIL config-class-refs: %s reads %s, which no row names" % (READERS, r["key"]))
            if (r["package"], r["class"]) not in known_cls or not r["function"]:
                sys.exit("FAIL config-class-refs: %s names %s.%s, not a shipped class" % (READERS, r["package"],
                                                                                          r["class"]))
            if r["use"] not in ("spawn", "read", "load"):
                sys.exit("FAIL config-class-refs: %s use %r" % (READERS, r["use"]))
    print("ok   config-class-refs: %d rows over %d carriers naming %d classes reconcile with the tuning census"
          % (len(got), expect["distinct_carriers"], expect["distinct_targets"]))
    return 0


READERS = "config_value_readers.csv"


def readers(system_dir, wanted):
    """Which shipped script body spawns (or reads) each key the corpus states a value for.

    The class names a rebuild must carry are the ones a body *spawns*, so this reads the same `ScriptText` the
    front end walks and keeps the line's enclosing function. Only class, function and key names are written --
    no source text.
    """
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    from ue2pkg import Package                                    # noqa: PLC0415 - only for a real package
    files = ([os.path.join(system_dir, f) for f in sorted(os.listdir(system_dir)) if f.lower().endswith(".u")]
             if os.path.isdir(system_dir) else [system_dir])
    keys = sorted(wanted)
    out = []
    fn = re.compile(r"^\s*(?:simulated\s+|static\s+|final\s+|latent\s+)*function\s+"
                    r"(?:[\w<>\[\]]+\s+)?(\w+)\s*\(", re.IGNORECASE)
    for one in files:
        pkg = Package(one)
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        name = os.path.basename(one).rsplit(".", 1)[0]
        for e in pkg.exports:
            if pkg.class_name_of(e) != "Class":
                continue
            text = pkg.script_text(e)
            if not text:
                continue
            owner = pkg.name(e["name"])
            current, in_defaults = "", False
            for line in text.splitlines():
                m = fn.match(line)
                if m:
                    current, in_defaults = m.group(1), False
                stripped = line.strip()
                if stripped.startswith("defaultproperties"):
                    in_defaults = True
                    continue
                if in_defaults:
                    if stripped == "end":
                        in_defaults = False
                    continue
                if not current:
                    continue
                body = stripped
                if not body or body.startswith("//") or body.lower().startswith("var "):
                    continue
                low = body.lower()
                for key in keys:
                    if key.lower() not in low:
                        continue
                    use = "spawn" if re.search(r"\bspawn\s*\(", low) else (
                        "load" if "dynamicloadobject" in low else "read")
                    if body.split("//")[0].count("=") and use == "read":
                        continue
                    out.append((key, name, owner, current, use))
    return out


def write_readers(rows, outdir):
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, READERS)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["key", "package", "class", "function", "use"])
        for row in sorted(set(rows)):
            w.writerow(list(row))
    print("wrote %s (%d reader sites)" % (path, len(set(rows))))
    return path


def read_readers(outdir="inventory"):
    path = os.path.join(ROOT, outdir, READERS)
    if not os.path.isfile(path):
        return []
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def doc_block(rows, summary):
    targets = collections.Counter()
    for r in rows:
        targets[r["target_class"]] += 1
    carriers = collections.Counter(r["class"] for r in rows)
    keys = collections.Counter(r["key"].lower() for r in rows)
    lines = ["**%d class values in the tuning corpus name %d classes, and the loader applies every one of them: "
             "the key is `config` on the class's chain, the section is the class's own file, and the literal is "
             "the property's declared type.**" % (len(rows), len(targets)),
             "",
             "| metric | value | |", "|---|---:|---|"]
    for name, detail in (("literal_lines", "`class'X'` in a key's value over the whole `System` INI/INT text"),
                         ("refs", "rows: one applied value per class literal"),
                         ("distinct_targets", "classes named as a value"),
                         ("distinct_carriers", "classes whose section names one"),
                         ("files", "tuning files carrying a row"), ("sections", "sections carrying a row"),
                         ("keys", "distinct property names")):
        lines.append("| %s | %s | %s |" % (name.replace("_", " "), summary.get(name, "?"), detail))
    lines += ["",
              "| property | values | the type it must be |",
              "|---|---:|---|"]
    types = {}
    for r in rows:
        types.setdefault(r["key"].lower(), r["declared_type"])
    for key, n in keys.most_common():
        lines.append("| `%s` | %d | `%s` |" % (key, n, types[key]))
    lines += ["", "| carrier | values | file |", "|---|---:|---|"]
    files = {}
    for r in rows:
        files.setdefault(r["class"], r["file"])
    for klass, n in carriers.most_common():
        lines.append("| `%s` | %d | `%s` |" % (klass, n, files[klass]))
    readers = read_readers()
    if readers:
        spawn = collections.Counter(r["key"] for r in readers if r["use"] == "spawn")
        seen = collections.Counter(r["key"] for r in readers)
        who = {}
        for r in readers:
            who.setdefault(r["key"], "%s.%s" % (r["class"], r["function"]))
        lines += ["", "| property | spawning bodies | references | the body that spawns it |", "|---|---:|---:|---|"]
        for key in sorted(seen, key=lambda k: (-spawn[k], k)):
            lines.append("| `%s` | %d | %d | `%s` |" % (key, spawn[key], seen[key], who[key]))
    lines += ["", "The classes it names:", "", "| class | package | values |", "|---|---|---:|"]
    package = {}
    for r in rows:
        package.setdefault(r["target_class"], r["target_package"])
    for klass, n in targets.most_common():
        lines.append("| `%s` | `%s` | %d |" % (klass, package[klass], n))
    return "\n".join(lines)


def splice(text, name, block):
    start = "<!-- generated:%s -->" % name
    end = "<!-- /generated:%s -->" % name
    i, j = text.find(start), text.find(end)
    if i < 0 or j < 0 or j < i:
        return None
    return text[:i + len(start)] + "\n" + block + "\n" + text[j:]


def check_doc(path, outdir="inventory"):
    rows = read_artifact(outdir)
    summary = {r["metric"]: r["value"] for r in rows_of(SUMMARY, outdir)}
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    new = splice(text, "config-class-refs", doc_block(rows, summary))
    if new is None:
        sys.exit("FAIL config-class-refs: %s has no <!-- generated:config-class-refs --> markers"
                 % os.path.relpath(path, ROOT))
    if new != text:
        sys.exit("FAIL config-class-refs: the %s block is not the one the rows render"
                 % os.path.relpath(path, ROOT))
    print("ok   config-class-refs: %s carries the generated block" % os.path.relpath(path, ROOT))
    return 0


def write_doc(path, outdir="inventory"):
    rows = read_artifact(outdir)
    summary = {r["metric"]: r["value"] for r in rows_of(SUMMARY, outdir)}
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    new = splice(text, "config-class-refs", doc_block(rows, summary))
    if new is None:
        sys.exit("FAIL config-class-refs: %s has no <!-- generated:config-class-refs --> markers"
                 % os.path.relpath(path, ROOT))
    if new != text:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(new)
        print("wrote %s" % os.path.relpath(path, ROOT))
    else:
        print("ok   config-class-refs: %s is current" % os.path.relpath(path, ROOT))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("system_dir", nargs="?", help="the dump's System directory (needs the dump)")
    ap.add_argument("--dump", dest="dump_dir", help="the same, for the make target's spelling")
    ap.add_argument("-o", "--out", default="inventory")
    ap.add_argument("--check", action="store_true", help="reconcile the committed CSV without the dump")
    ap.add_argument("--report", action="store_true", help="print what the committed CSV says, write nothing")
    ap.add_argument("--readers", metavar="SYSTEM_DIR", help="write who spawns or reads each named key")
    ap.add_argument("--write-doc", metavar="PAGE", help="regenerate the page's generated block")
    ap.add_argument("--check-doc", metavar="PAGE", help="verify the page's generated block")
    args = ap.parse_args()
    if args.check_doc:
        return check_doc(args.check_doc, args.out)
    if args.check:
        return check(args.out)
    if args.write_doc:
        return write_doc(args.write_doc, args.out)
    if args.report:
        summarise(collections.Counter({(r["file"], r["section"], r["key"], r["index"], r["literal"], r["class"],
                                        r["target_package"], r["target_class"], r["declared_class"],
                                        r["declared_type"], r["type_ok"]): int(r["refs"] or 1)
                                       for r in read_artifact(args.out)}))
        return 0
    if args.readers:
        wanted = {r["key"] for r in read_artifact(args.out)}
        write_readers(readers(args.readers, wanted), args.out)
        return 0
    if not (args.system_dir or args.dump_dir):
        ap.error("a System directory is required to write the artifact (--check needs none)")
    graph, drops, lines = build(args.system_dir or args.dump_dir)
    write(graph, args.out)
    write_summary(graph, args.out, drops, lines)
    summarise(graph)
    print("dropped: %s" % (", ".join("%s %d" % kv for kv in sorted(drops.items())) or "none"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
