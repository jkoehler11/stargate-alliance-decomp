#!/usr/bin/env python3
"""Where an ancestor's tuning section sits -- and therefore which file the class-chain loop must open.

`tools/tweak-loader.py` settled that a section is visible only inside the file it was parsed from, and the
query `FConfigCacheIni_GetString(section, out, ?, key, filename)` (243 bytes, `ret 0x14`) carries the *file* as an argument:
per-file is what the caller decides, per call. Its only direct caller in the image is the `cache.ini` reader
(`FUN_0014b430`, site `0x14b574`, `"%s\\\\cache.ini"` at `0x4fd210` and the section literal `Cache` at `0x4dca50`),
so the class-config loop reaches a sibling entry -- and the shape of *that* loop is what this tool measures from
the corpus instead of from a decompile.

The census's inheritance surface is **1,938 keys across 180 classes**, reachable only through an ancestor's
section. This tool asks, for each (class, ancestor) pair that feeds those keys, which file actually holds the
ancestor's section, against the two files a loop could plausibly name:

* the **descendant's** own file -- the name its `config(...)` (or its record's `ConfigName`) composes to;
* the **ancestor's** own file -- the same rule applied to the ancestor's own name.

A verification rule of `ancestor_file` means the corpus put the ancestor's section in the ancestor's own
`Tweak_` file, so a loop that opens only the object's file never reads it; `descendant_file` is the mirror case.
The pair is the finding: the corpus's own layout needs **both** files, and the classes whose ancestor section
sits only in a third class's file, or whose path is spelled under the wrong package, are keys no loop can reach.

    python3 tools/tweak-inherit.py -o inventory
    python3 tools/tweak-inherit.py --report
    python3 tools/tweak-inherit.py --write-doc docs/systems/TUNING.md
    python3 tools/tweak-inherit.py --check        # recomputes from the committed CSVs, writes nothing

Reads only committed artifacts: `classes.csv`, `tweak_keys.csv`, `tweak_sections.csv`, `tweak_loader.csv` and
`class_config_names.csv`. No dump, no boot, no Ghidra round -- and values are game content, so every row is a
name, a path or a count.
"""
import argparse
import collections
import csv
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

DOC = os.path.join(ROOT, "docs", "systems", "TUNING.md")
ARTIFACT = "tweak_inherit.csv"
FIELDS = ["class", "package", "class_file", "ancestor", "ancestor_package", "depth", "section", "ancestor_file",
          "section_files", "named_elsewhere", "verdict", "keys", "config_keys", "tune", "restate", "no_default",
          "no_block", "uncompared", "conflict"]
VERDICTS = ("both_files", "ancestor_file", "class_file", "other_file", "misspelled", "absent")
# a verdict that means "the ancestor's section is in a file one of the pair's two names composes to"
REACHABLE = ("both_files", "ancestor_file", "class_file")
# ... and the two names themselves, as independent facts, because a family file answers both
IN_CLASS = ("both_files", "class_file")
IN_ANCESTOR = ("both_files", "ancestor_file")


def path(name):
    return os.path.join(ROOT, "inventory", name)


def compose(config):
    """The reader's `Tweak_` arm: `Tweak_A_B` -> `a/b.ini`, relative to `System/tweak`. Otherwise `None`."""
    if not config or not config.lower().startswith("tweak_"):
        return None
    return config[6:].replace("_", "/").lower() + ".ini"


def load():
    classes, by_class = {}, collections.defaultdict(list)
    for r in csv.DictReader(open(path("classes.csv"), newline="", encoding="utf-8")):
        classes[(r["package"].lower(), r["class"].lower())] = r
        by_class[r["class"].lower()].append(r)
    sections = list(csv.DictReader(open(path("tweak_sections.csv"), newline="", encoding="utf-8")))
    section_files = collections.defaultdict(set)
    section_classes = collections.defaultdict(set)
    for r in sections:
        section_files[r["section"].lower()].add(r["file"].lower())
        section_classes[r["class"].lower()].add(r["section"])
    # the class's own file: the loader join first (it carries the record's name for classes whose declaration
    # has none), then the record census's own name
    own = {}
    for r in csv.DictReader(open(path("tweak_loader.csv"), newline="", encoding="utf-8")):
        if r["file_named"] == "yes" and r["composed"]:
            own[(r["package"].lower(), r["class"].lower())] = r["composed"].lower()
    for r in csv.DictReader(open(path("class_config_names.csv"), newline="", encoding="utf-8")):
        key = (r["package"].lower(), r["class"].lower())
        if key in own:
            continue
        composed = compose(r["declared"] or r["record"])
        if composed:
            own[key] = composed

    def own_file(pkg, cls):
        return own.get((pkg.lower(), cls.lower()))

    def chain(pkg, cls):
        out, seen = [], set()
        p, c, depth = pkg, cls, 0
        while (p.lower(), c.lower()) not in seen:
            seen.add((p.lower(), c.lower()))
            out.append((p, c, depth))
            r = classes.get((p.lower(), c.lower()))
            if not r:
                break
            sup_pkg, sup = r.get("package_of_super") or "", r.get("super") or ""
            if not sup or sup.lower() == "none":
                break
            p, c, depth = (sup_pkg or p), sup, depth + 1
        return out

    inherited = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    for r in csv.DictReader(open(path("tweak_keys.csv"), newline="", encoding="utf-8")):
        source = r["source"]
        if not source.startswith("ancestor:"):
            continue
        c = inherited[r["class"].lower()][source.split(":", 1)[1].lower()]
        c["keys"] += 1
        c["config_keys"] += r["config"] == "yes"
        c["tune"] += r["default"] == "differs"
        c["restate"] += r["default"] == "same"
        c["no_default"] += r["default"] == "no_default"
        c["no_block"] += r["default"] == "no_block"
        c["uncompared"] += r["default"] == "uncompared"
        c["conflict"] += r["default"] == "conflict"
    return by_class, chain, own_file, section_files, section_classes, inherited


def build():
    by_class, chain, own_file, section_files, section_classes, inherited = load()
    rows, skipped = [], []
    for cls in sorted(inherited):
        recs = by_class.get(cls) or []
        if len(recs) != 1:
            skipped.append(cls)
            continue
        pkg = recs[0]["package"]
        class_file = own_file(pkg, cls) or ""
        ancestors = {c.lower(): (p, c, d) for p, c, d in chain(pkg, cls)}
        for anc in sorted(inherited[cls]):
            if anc not in ancestors:
                skipped.append("%s<-%s" % (cls, anc))
                continue
            apkg, acls, depth = ancestors[anc]
            section = "%s.%s" % (apkg, acls)
            files = section_files.get(section.lower(), set())
            ancestor_file = own_file(apkg, acls) or ""
            # the same section can sit in both names when the pair shares a family file
            in_class = bool(class_file) and class_file in files
            in_ancestor = bool(ancestor_file) and ancestor_file in files
            if not files:
                others = sorted(s for s in section_classes.get(acls.lower(), set())
                                if s.lower() != section.lower())
                verdict = "misspelled" if others else "absent"
            elif in_class and in_ancestor:
                verdict = "both_files"
            elif in_ancestor:
                verdict = "ancestor_file"
            elif in_class:
                verdict = "class_file"
            else:
                verdict = "other_file"
            counts = inherited[cls][anc]
            elsewhere = ";".join(sorted(s for s in section_classes.get(acls.lower(), set())
                                       if s.lower() != section.lower()))
            rows.append({"class": recs[0]["class"],
                         "package": pkg, "class_file": class_file, "ancestor": acls,
                         "ancestor_package": apkg, "depth": depth, "section": section,
                         "ancestor_file": ancestor_file, "section_files": ";".join(sorted(files)),
                         "named_elsewhere": elsewhere, "verdict": verdict,
                         "keys": counts["keys"], "config_keys": counts["config_keys"], "tune": counts["tune"],
                         "restate": counts["restate"], "no_default": counts["no_default"],
                         "no_block": counts["no_block"], "uncompared": counts["uncompared"],
                         "conflict": counts["conflict"]})
    return rows, skipped


def write(rows, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    target = os.path.join(out_dir, ARTIFACT)
    tmp = target + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, target)
    return target


def read_artifact():
    with open(path(ARTIFACT), newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames != FIELDS:
            raise SystemExit("FAIL tweak-inherit: %s header is %r" % (ARTIFACT, reader.fieldnames))
        return list(reader)


def totals(rows):
    t = collections.Counter()
    for r in rows:
        t["pairs"] += 1
        t["keys"] += int(r["keys"])
        t["config_keys"] += int(r["config_keys"])
        t["tune"] += int(r["tune"])
        t["verdict_" + r["verdict"]] += 1
        t["keys_" + r["verdict"]] += int(r["keys"])
        t["tune_" + r["verdict"]] += int(r["tune"])
    for v in VERDICTS:
        t.setdefault("verdict_" + v, 0)
        t.setdefault("keys_" + v, 0)
        t.setdefault("tune_" + v, 0)
    t["classes"] = len({r["class"] for r in rows})
    t["in_class_pairs"] = sum(t["verdict_" + v] for v in IN_CLASS)
    t["in_class_keys"] = sum(t["keys_" + v] for v in IN_CLASS)
    t["in_class_tune"] = sum(t["tune_" + v] for v in IN_CLASS)
    t["in_ancestor_pairs"] = sum(t["verdict_" + v] for v in IN_ANCESTOR)
    t["in_ancestor_keys"] = sum(t["keys_" + v] for v in IN_ANCESTOR)
    t["in_ancestor_tune"] = sum(t["tune_" + v] for v in IN_ANCESTOR)
    t["reachable_keys"] = sum(t["keys_" + v] for v in REACHABLE)
    t["reachable_tune"] = sum(t["tune_" + v] for v in REACHABLE)
    t["lost_keys"] = t["keys"] - t["reachable_keys"]
    return t


def report(rows=None):
    rows = rows if rows is not None else read_artifact()
    t = totals(rows)
    print("pairs %d over %d classes, %d inherited keys" % (t["pairs"], t["classes"], t["keys"]))
    for v in VERDICTS:
        print("  %-16s pairs %-4d keys %-5d tune %-4d"
              % (v, t["verdict_" + v], t["keys_" + v], t["tune_" + v]))
    print("in the ancestor's own file: %d pairs, %d keys (%d tune)"
          % (t["in_ancestor_pairs"], t["in_ancestor_keys"], t["in_ancestor_tune"]))
    print("in the class's own file:     %d pairs, %d keys (%d tune)"
          % (t["in_class_pairs"], t["in_class_keys"], t["in_class_tune"]))
    print("reachable at all: %d keys (%d tune) of %d; %d in no file either name composes to"
          % (t["reachable_keys"], t["reachable_tune"], t["keys"], t["lost_keys"]))
    return t


def doc_table(rows):
    t = totals(rows)
    return "\n".join([
        "| | count | |",
        "|---|---:|---|",
        "| class/ancestor pairs carrying inherited keys | %d | of %d classes |" % (t["pairs"], t["classes"]),
        "| inherited keys | %d | the census's 1,938-key surface |" % t["keys"],
        "| the section sits in the **ancestor's** own file | %d pairs | %d keys, %d tune |"
        % (t["in_ancestor_pairs"], t["in_ancestor_keys"], t["in_ancestor_tune"]),
        "| the section sits in the **class's** own file | %d pairs | %d keys, %d tune |"
        % (t["in_class_pairs"], t["in_class_keys"], t["in_class_tune"]),
        "|   `both_files` | %d pairs | a family file answers both names -- %d keys, %d tune |"
        % (t["verdict_both_files"], t["keys_both_files"], t["tune_both_files"]),
        "|   `ancestor_file` | %d pairs | only the ancestor's name composes to it -- %d keys, %d tune |"
        % (t["verdict_ancestor_file"], t["keys_ancestor_file"], t["tune_ancestor_file"]),
        "|   `class_file` | %d pairs | only the class's own name composes to it -- %d keys, %d tune |"
        % (t["verdict_class_file"], t["keys_class_file"], t["tune_class_file"]),
        "|   `other_file` | %d pairs | only a third class's file holds the section -- %d keys |"
        % (t["verdict_other_file"], t["keys_other_file"]),
        "|   `misspelled` | %d pairs | the corpus names the class under another package -- %d keys |"
        % (t["verdict_misspelled"], t["keys_misspelled"]),
        "|   `absent` | %d pairs | no section names the ancestor -- %d keys |"
        % (t["verdict_absent"], t["keys_absent"]),
        "| keys either name can reach | %d | %d tune; the other %d need a section no lookup of this pair sees |"
        % (t["reachable_keys"], t["reachable_tune"], t["lost_keys"]),
        "| the file the loader's own body names (the class's own) | %d | %d tune; the body reads "
        "`[class+0x4b4]`, the class record's `ConfigName` |" % (t["in_class_keys"], t["in_class_tune"]),
        "| keys a file no level of that body names | %d | %d tune; they sit in the ancestor's own file or a "
        "third class's |" % (t["keys"] - t["in_class_keys"], t["tune"] - t["in_class_tune"]),
    ] + misspelled_rows(rows))


def misspelled_rows(rows):
    """The corpus's own spellings for a class, so the page never retypes one."""
    groups = collections.defaultdict(lambda: [0, 0])
    for r in rows:
        if r["verdict"] != "misspelled":
            continue
        g = groups[(r["section"], r["named_elsewhere"])]
        g[0] += 1
        g[1] += int(r["keys"])
    if not groups:
        return []
    out = ["", "| the pair's path name | the corpus spells it | pairs | keys |", "|---|---|---:|---:|"]
    for (section, elsewhere), (pairs, keys) in sorted(groups.items(), key=lambda kv: -kv[1][1]):
        out.append("| `%s` | `%s` | %d | %d |" % (section, elsewhere, pairs, keys))
    return out


def splice(text, name, block):
    start, end = "<!-- generated:%s -->" % name, "<!-- /generated:%s -->" % name
    i, j = text.find(start), text.find(end)
    if i < 0 or j < 0 or j < i:
        return None
    return text[:i + len(start)] + "\n" + block + "\n" + text[j:]


def write_doc(rows, target=DOC):
    with open(target, encoding="utf-8") as fh:
        text = fh.read()
    new = splice(text, "tweak-inherit", doc_table(rows))
    if new is None:
        print("FAIL tweak-inherit: %s has no <!-- generated:tweak-inherit --> markers"
              % os.path.relpath(target, ROOT))
        return 1
    if new != text:
        with open(target, "w", encoding="utf-8") as fh:
            fh.write(new)
        print("wrote %s" % os.path.relpath(target, ROOT))
    else:
        print("ok   tweak-inherit: %s is current" % os.path.relpath(target, ROOT))
    return 0


def check():
    """Recompute the artifact from the committed CSVs and reconcile the doc block. No dump, no writing."""
    rows, skipped = build()
    committed = read_artifact()
    same_class = collections.defaultdict(set)
    for s in csv.DictReader(open(path("tweak_sections.csv"), newline="", encoding="utf-8")):
        same_class[s["class"].lower()].add(s["section"].lower())
    recomputed = [{k: str(v) for k, v in r.items()} for r in rows]
    if len(recomputed) != len(committed):
        print("FAIL tweak-inherit: %d rows recompute against %d committed"
              % (len(recomputed), len(committed)))
        return 1
    for new, old in zip(recomputed, committed):
        if new != old:
            diff = [k for k in FIELDS if new[k] != old[k]]
            print("FAIL tweak-inherit: %s <- %s differs in %s" % (new["class"], new["ancestor"], ", ".join(diff)))
            return 1
    # the inherited-key population must be the one tweak_keys carries, to the row
    t = totals(committed)
    keys = sum(1 for r in csv.DictReader(open(path("tweak_keys.csv"), newline="", encoding="utf-8"))
               if r["source"].startswith("ancestor:"))
    if t["keys"] != keys:
        print("FAIL tweak-inherit: rows carry %d inherited keys, tweak_keys has %d" % (t["keys"], keys))
        return 1
    for r in committed:
        if r["verdict"] not in VERDICTS:
            print("FAIL tweak-inherit: %s <- %s verdict %r" % (r["class"], r["ancestor"], r["verdict"]))
            return 1
        parts = ("keys", "config_keys", "tune", "restate", "no_default", "no_block", "uncompared", "conflict")
        if sum(int(r[p]) for p in parts[2:]) != int(r["keys"]):
            print("FAIL tweak-inherit: %s <- %s default split does not sum to keys" % (r["class"], r["ancestor"]))
            return 1
        if bool(r["named_elsewhere"]) != (r["verdict"] == "misspelled"):
            print("FAIL tweak-inherit: %s <- %s verdict %r with named_elsewhere %r"
                  % (r["class"], r["ancestor"], r["verdict"], r["named_elsewhere"]))
            return 1
        files = r["section_files"].split(";") if r["section_files"] else []
        in_class = bool(r["class_file"]) and r["class_file"] in files
        in_ancestor = bool(r["ancestor_file"]) and r["ancestor_file"] in files
        if not files:
            want = "misspelled" if same_class.get(r["section"].split(".")[-1].lower(), set()) - \
                {r["section"].lower()} else "absent"
        elif in_class and in_ancestor:
            want = "both_files"
        elif in_ancestor:
            want = "ancestor_file"
        elif in_class:
            want = "class_file"
        else:
            want = "other_file"
        if r["verdict"] != want:
            print("FAIL tweak-inherit: %s <- %s reads %r, its own columns give %r"
                  % (r["class"], r["ancestor"], r["verdict"], want))
            return 1
    with open(DOC, encoding="utf-8") as fh:
        text = fh.read()
    if splice(text, "tweak-inherit", doc_table(committed)) != text:
        print("FAIL tweak-inherit: docs/systems/TUNING.md block is stale")
        return 1
    print("ok   tweak-inherit: %d pairs, %d inherited keys, %d unreached for want of a class record; "
          "artifact and doc block reconcile" % (t["pairs"], t["keys"], len(skipped)))
    return 0


def main():
    ap = argparse.ArgumentParser()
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
    rows, skipped = build()
    target = write(rows, args.out)
    print("wrote %s (%d rows)" % (os.path.relpath(target, ROOT), len(rows)))
    if skipped:
        print("skipped %d pair(s) with no single package or no chain: %s" % (len(skipped), ", ".join(skipped[:6])))
    report(rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
