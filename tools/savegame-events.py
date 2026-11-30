#!/usr/bin/env python3
"""Which classes the loader's two script events reach, read from the shipped ScriptText (U5).

The loader raises `LoadSaveGameInfo` on the level's `GameInfo` once, then `PostLoadSavedGame` per surviving
actor through the two-argument `ProcessEvent` slot (`docs/systems/CHECKPOINTS.md`, *the slot the load
dispatches through*).  Both are `event`s, so an actor only reacts if its class chain declares one -- and
because the dispatcher they arrive through is `Actor`'s gated override, an actor whose gate refuses
receives nothing.

Nothing here needs reconstruction: the packages carry their own `ScriptText`.

    python3 tools/pkg-script-text.py Engine.u --all --write $WORK/UnrealScript     # extract first
    python3 tools/savegame-events.py --src $WORK/UnrealScript -o inventory         # then measure
    python3 tools/savegame-events.py --write-doc docs/systems/CHECKPOINTS.md
    python3 tools/savegame-events.py --check-doc docs/systems/CHECKPOINTS.md
    python3 tools/savegame-events.py --check      # no source tree, writes nothing

The artifact is `inventory/savegame_events.csv`: one row per declaration, with the class, its script parent,
whether an ancestor declares the same event (an override, not a first declaration), and whether the body
chains `Super`.  Class names, event names and line numbers only; no body text.
"""
import argparse
import csv
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARTIFACT = os.path.join(ROOT, "inventory", "savegame_events.csv")
DOC = os.path.join(ROOT, "docs", "systems", "CHECKPOINTS.md")
EVENTS = ("LoadSaveGameInfo", "PostLoadSavedGame")
COLUMNS = ["package", "class", "parent", "event", "kind", "form", "actor", "super_call", "line"]
MARK_A = "<!-- generated:savegame-events -->"
MARK_B = "<!-- /generated:savegame-events -->"

CLASS_RE = re.compile(r"^\s*class\s+(\w+)(?:\s+extends\s+(\w+))?", re.I)
DECL_RE = re.compile(r"^\s*(?:simulated\s+|final\s+|static\s+|native\s+|exec\s+|latent\s+|singular\s+)*"
                     r"(event|function)\s+(\w+)\s*\(", re.I)


def strip_comments(lines):
    """The same lines with `//` and `/* */` comments blanked, keeping one entry per source line.

    A declaration that sits inside a block comment is not a declaration: `Controller.uc` carries an earlier
    revision of its `PostLoadSavedGame` body that way, and counting it would report two bodies where the
    compiler saw one.
    """
    out, in_block = [], False
    for line in lines:
        code, i = [], 0
        while i < len(line):
            if in_block:
                j = line.find("*/", i)
                if j < 0:
                    i = len(line)
                else:
                    in_block, i = False, j + 2
            elif line.startswith("//", i):
                break
            elif line.startswith("/*", i):
                in_block, i = True, i + 2
            else:
                code.append(line[i])
                i += 1
        out.append("".join(code))
    return out


def parse(path, package):
    """(class, parent, [rows]) for one .uc file."""
    cls, parent, rows = "", "", []
    with open(path, encoding="utf-8", errors="replace") as fh:
        raw = fh.read().splitlines()
    lines = strip_comments(raw)
    for number, line in enumerate(lines, 1):
        m = CLASS_RE.match(line)
        if m and not cls:
            cls, parent = m.group(1), m.group(2) or ""
            continue
        m = DECL_RE.match(line)
        if not m or m.group(2) not in EVENTS:
            continue
        kind = m.group(1).lower()
        # a chained Super call is in the body, which starts after the declaration's brace
        body, depth = [], 0
        for rest in lines[number - 1:]:
            depth += rest.count("{") - rest.count("}")
            body.append(rest)
            if "{" in rest and depth <= 0:
                break
        rows.append({"package": package, "class": cls, "parent": parent, "event": m.group(2),
                     "kind": kind, "line": number,
                     "super_call": "yes" if re.search(r"super\s*(?:\([^)]*\))?\s*\.\s*%s\s*\(" % m.group(2),
                                                       "\n".join(body), re.I) else "no"})
    return cls, parent, rows


def build(src):
    parents, rows = {}, []
    for package in sorted(os.listdir(src)):
        root = os.path.join(src, package)
        if not os.path.isdir(root):
            continue
        for dirpath, _dirs, names in os.walk(root):
            for name in sorted(names):
                if not name.endswith(".uc"):
                    continue
                cls, parent, found = parse(os.path.join(dirpath, name), package)
                if not cls:
                    continue
                parents.setdefault(cls, parent)
                rows.extend(found)
    for row in rows:
        seen, chain, cur = set(), [], row["class"]
        while cur and cur not in seen:
            seen.add(cur)
            cur = parents.get(cur, "")
            if cur:
                chain.append(cur)
        row["actor"] = "yes" if "Actor" in chain or row["class"] == "Actor" else "no"
        row["form"] = "override" if any(
            r["class"] in chain and r["event"] == row["event"] for r in rows) else "declare"
    rows.sort(key=lambda r: (r["event"], r["form"], r["class"]))
    return rows


def render(rows):
    out = ["**Every declaration of the loader's two events, and whether it chains `Super`.** `form` is"]
    out += ["`override` when a class in the declaring class's own script chain declares the same event, so the"]
    out += ["loader's dispatch reaches a body only at the leaves that declare it; `actor` marks the rows the"]
    out += ["gated `Actor` `+0x10` slot stands in front of.", ""]
    for event in EVENTS:
        sub = [r for r in rows if r["event"] == event]
        if not sub:
            continue
        actors = sum(1 for r in sub if r["actor"] == "yes")
        supers = sum(1 for r in sub if r["super_call"] == "yes")
        out.append("**`%s` — %d class(es), %d under `Actor`, %d chain `Super`.**"
                   % (event, len(sub), actors, supers))
        out.append("")
        out.append("| class | package | form | actor | Super | line |")
        out.append("|---|---|---|---|---|---:|")
        for r in sub:
            out.append("| `%s` | %s | %s | %s | %s | %d |"
                       % (r["class"], r["package"], r["form"], r["actor"], r["super_call"], int(r["line"])))
        out.append("")
    return "\n".join(out).rstrip("\n")


def splice(path, rows):
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    i, j = text.find(MARK_A), text.find(MARK_B)
    if i < 0 or j < i:
        raise SystemExit("savegame-events: markers not found in %s" % path)
    return text[:i + len(MARK_A)] + "\n" + render(rows) + "\n" + text[j:]


def read_artifact(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def check(path):
    if not os.path.exists(path):
        print("FAIL savegame-events: %s is missing" % path)
        return 1
    with open(path, newline="", encoding="utf-8") as fh:
        header = next(csv.reader(fh))
    rows = read_artifact(path)
    problems = []
    if header != COLUMNS:
        problems.append("columns are %s" % header)
    if not rows:
        problems.append("no rows")
    for r in rows:
        if r["event"] not in EVENTS:
            problems.append("%s: event %r" % (r["class"], r["event"]))
            break
        if r["form"] not in ("declare", "override"):
            problems.append("%s: form %r" % (r["class"], r["form"]))
            break
        if r["actor"] not in ("yes", "no"):
            problems.append("%s: actor %r" % (r["class"], r["actor"]))
            break
        if not r["class"] or not r["line"]:
            problems.append("a row has no class or line")
            break
    for event in EVENTS:
        if not any(r["event"] == event for r in rows):
            problems.append("nothing declares %s -- the scan is not seeing the surface" % event)
    if problems:
        print("FAIL savegame-events: " + "; ".join(problems[:4]))
        return 1
    counts = {e: sum(1 for r in rows if r["event"] == e) for e in EVENTS}
    print("ok   savegame-events: %d rows, %s"
          % (len(rows), ", ".join("%s %d" % (e, counts[e]) for e in EVENTS)))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--src", help="a tree of extracted .uc files (from tools/pkg-script-text.py)")
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "inventory"))
    ap.add_argument("--write-doc", nargs="?", const=DOC, help="page to splice the generated block into")
    ap.add_argument("--check-doc", nargs="?", const=DOC, help="page whose block must equal a render")
    ap.add_argument("--check", action="store_true", help="validate the artifact; needs no source tree")
    args = ap.parse_args()
    path = os.path.join(args.out, "savegame_events.csv")
    if args.check:
        return check(path)
    if args.check_doc:
        text = open(args.check_doc, encoding="utf-8").read()
        if text[text.find(MARK_A) + len(MARK_A):text.find(MARK_B)].strip("\n") != render(read_artifact(path)):
            print("FAIL savegame-events: %s is stale" % args.check_doc)
            return 1
        print("ok   savegame-events: %s matches its artifact" % args.check_doc)
        return 0
    if args.write_doc:
        # render before opening: a page opened for writing and then refused for missing markers is left empty
        text = splice(args.write_doc, read_artifact(path))
        with open(args.write_doc, "w", encoding="utf-8") as fh:
            fh.write(text)
        print("wrote %s" % args.write_doc)
        return 0
    if not args.src:
        ap.error("--src is required unless --check, --check-doc or --write-doc")
    rows = build(args.src)
    os.makedirs(args.out, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    print("%d rows -> %s" % (len(rows), path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
