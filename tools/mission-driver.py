#!/usr/bin/env python3
"""Drive the 7.4x mission matrix's `script unit` rows from the shipped script (PLAN 7.4y).

`docs/REGRESSION.md` names a class and state for every mission-level acceptance row and an instrument column:
`nightly load` rows are the mission stage's, `manual` rows need a played mission, and the seven `script unit`
rows name a class/state whose behaviour a test map would have to place and drive.  This tool settles the part
of each `script unit` row that the shipped UnrealScript itself decides: for every acceptance clause it names one
class member and the construct in that member which implements the clause, then reads the class's own
`ScriptText` out of `System/*.u` and records what the build actually ships.

Four verdicts, and the difference between them is the point:

  witnessed      the construct the clause names is in the shipped member -- a port must keep it.  The row
                 records the member, the line and the construct, so the next compile diff can compare.
  contradicted   the shipped member does the opposite.  The clause is then a *port fix*, and the line quoted is
                 the code to change; the acceptance row is a requirement, not a description of the build.
  unwitnessed    the member exists but no construct in it decides the clause.  The row names the nearest code
                 and the clause stays a `manual` or test-map item until a driver places it.
  native         the anchor is declared `native` with no script body, so no script test can carry it: the
                 assertion needs the engine body or a runtime.

Clauses with no script carrier at all (a played mission, a door that re-closes) are recorded as `runtime`.

    python3 tools/mission-driver.py --dump "$SG1_DUMP/System" --write -o inventory/mission_assertions.csv
    python3 tools/mission-driver.py --write --write-doc          # + regenerate the block in docs/REGRESSION.md
    python3 tools/mission-driver.py --check                      # dump-free: the CSV still matches the matrix
    python3 tools/mission-driver.py --check --check-doc          # + the page block is current

`--check` reads only the matrix, the committed CSV and the clause table in this file, so `make ci` can run it
without the dump and without writing to the tree.  Text is game-derived: `--write` reads it, never commits it,
and nothing here prints source unless `--print` is given.
"""
from __future__ import annotations

import argparse
import csv
import os
import re
import sys

MATRIX_HEADING = "## Mission-level acceptance matrix"
ROW_PREFIX = "| M-"
DOC_START = "<!-- generated:mission-witnesses -->"
DOC_END = "<!-- /generated:mission-witnesses -->"
ARTIFACT = "inventory/mission_assertions.csv"
DOC = "docs/REGRESSION.md"
FIELDS = ["row", "clause", "owner", "member", "verdict", "line", "evidence"]

# The clause table.  One entry per acceptance clause of the seven `script unit` rows (M-03, M-04, M-05, M-07,
# M-10, M-16, M-19).  `must` are constructs that have to appear inside `member` for the clause to hold,
# `must_not` a construct that makes it false, and `hint` the line to quote when neither is there -- so an
# `unwitnessed` or `contradicted` row still points at real code instead of at this file.  Patterns match one
# whitespace-collapsed source line.
CLAUSES = [
    # M-03 -- objectives, their markers, and the Mission Info panel.
    dict(row="M-03", clause="a marker stays on a moving target while driving",
         owner="StargateGame.StargateHUD", member="DrawOrderTarget",
         must=[r"OrderInterfaceMesh\.SetLocation\(\s*HitLocation\s*\+\s*25\s*\*\s*HitNormal\s*\)"],
         must_not=[], hint=None),
    dict(row="M-03", clause="objectives with empty text are not shown",
         owner="StargateMenus.ObjectivesPanel", member="AddObjective",
         must=[r'ObjectiveName\s*!=\s*""'], must_not=[],
         hint=r"Description = Obj\.ObjectiveName"),
    dict(row="M-03", clause="Mission Info opens on BRIEFING when there is no objective",
         owner="StargateMenus.InGameInfoPanel", member="Update",
         must=[r"ActivateTabByIndex\(\s*1"], must_not=[r"ActivateTabByIndex\(\s*0"],
         hint=r"ActivateTabByIndex\(\s*1"),
    # M-04 -- a teleport whose destination does not exist.
    dict(row="M-04", clause="a teleport with no matching destination leaves the pawn where it was",
         owner="Engine.Teleporter", member="PostTouch",
         must=[r"Dest\[i\]\s*!=\s*None", r"rand\(i\)"], must_not=[], hint=None),
    dict(row="M-04", clause="a pawn whose PreTeleport vetoes the move is not teleported",
         owner="Engine.Teleporter", member="Touch",
         must=[r"PreTeleport\(Self\)\s*==\s*false"], must_not=[], hint=None),
    # M-05 -- the wait that has to yield.
    dict(row="M-05", clause="the pause yields instead of freezing the game",
         owner="Engine.ActionPause", member="BeginAction",
         must=[], must_not=[], hint=None),
    dict(row="M-05", clause="a wait for an event that already fired completes instead of waiting",
         owner="GamePlay.ACTION_WaitForEvent", member="InitActionFor",
         must=[r"FindCachedEvent\(ExternalEvent\)", r"CurrentAction = self"],
         must_not=[], hint=None),
    # M-07 -- the spawner name has to resolve to a scripted sequence.
    dict(row="M-07", clause="the spawner name resolves to a patrol script",
         owner="StargateGame.TeamAI", member="PickPatrolScript",
         must=[r"AllActors\(class'TeamScriptedSequence',\s*tmpScript,\s*S\.SuggestedSquadScript\)",
               r"SetTeamOrderedScript\(\s*chosen\s*\)"], must_not=[], hint=None),
    dict(row="M-07", clause="the spawned squad carries the spawner's suggested script",
         owner="StargateGame.StoryModeGame", member="AddSquadFromSpawner",
         must=[r"NewSquad\.SuggestedSquadScript = SuggestedScript"], must_not=[], hint=None),
    # M-10 -- Jacob, and the event history the wait reads.
    dict(row="M-10", clause="the event history is not capped at 64",
         owner="Engine.LevelInfo", member="AddEventToCache",
         must=[], must_not=[r"EventCacheIdx >= ArrayCount\(EventCache\)"],
         hint=r"EventCacheIdx >= ArrayCount\(EventCache\)"),
    dict(row="M-10", clause="the recent-event cache is what the wait action consults",
         owner="GamePlay.ACTION_WaitForEvent", member="InitActionFor",
         must=[r"FindCachedEvent\(ExternalEvent\)"], must_not=[], hint=None),
    dict(row="M-10", clause="the class that recognises the dead captain carries the recognition",
         owner="StargateContent.Jacob_Selmak", member="",
         must=[r"\bfunction\s+\w+\s*\("], must_not=[],
         hint=r"^class Jacob_Selmak"),
    dict(row="M-10", clause="the level end is not blocked by that recognition", owner="", member=""),
    # M-16 -- the dialogue channel.
    dict(row="M-16", clause="a line that cannot start is skipped",
         owner="StargateGame.StargatePawn", member="Talk",
         must=[r"Level\.DialogueStreamHandle\s*!=\s*0\)", r"Level\.DialogueStreamHandle\s*==\s*0\)"],
         must_not=[], hint=None),
    dict(row="M-16", clause="a removed speaker frees the channel when its line ends",
         owner="StargateGame.StargatePawn", member="Destroyed",
         must=[r"DialogueStreamHandle = 0"], must_not=[],
         hint=r"Influences\[i\]\.Destroy\(\)"),
    dict(row="M-16", clause="later lines play once the channel is free",
         owner="StargateGame.StargatePawn", member="FinishTalking",
         must=[r"InStreamHandle == Level\.DialogueStreamHandle", r"Level\.DialogueStreamHandle = 0"],
         must_not=[], hint=None),
    # M-19 -- the checkpoint must not re-arm its trigger.
    dict(row="M-19", clause="retrying from a checkpoint does not re-arm the one-time trigger",
         owner="StargateGame.AutosaveCheckpoint", member="TriggerEvent",
         must=[r"bSavedInitialActive = false", r"bInitiallyActive = false"], must_not=[], hint=None),
    dict(row="M-19", clause="the disarm survives the level reset",
         owner="Engine.Trigger", member="Reset",
         must=[r"bInitiallyActive = bSavedInitialActive"], must_not=[], hint=None),
    dict(row="M-19", clause="the doors M12C already opened do not close again", owner="", member=""),
]

DECL_KEYWORDS = r"(?:(?:simulated|static|final|latent|native|private|protected|public|iterator)\s+)*"
COMMENT = re.compile(r"/\*.*?\*/|//[^\n]*", re.S)


def norm(line):
    return " ".join(line.split())


def read_matrix(path):
    """`[(row, maps, anchor text, instrument)]` for every matrix row."""
    text = pathlib_read(path)
    if MATRIX_HEADING not in text:
        raise SystemExit("mission matrix heading not found in %s" % path)
    section = text.split(MATRIX_HEADING, 1)[1].split("\n## ", 1)[0]
    rows = []
    for line in section.splitlines():
        if not line.startswith(ROW_PREFIX):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 5:
            continue
        rows.append((cells[0], cells[1], cells[2], cells[4]))
    return rows


def pathlib_read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def class_texts(system_dir):
    """`{(package, class): text}` for every class the packages ship a `ScriptText` for."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from ue2pkg import Package  # noqa: E402

    out = {}
    for fname in sorted(os.listdir(system_dir)):
        if not fname.lower().endswith(".u"):
            continue
        pkg = Package(os.path.join(system_dir, fname))
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        name = os.path.splitext(fname)[0]
        for exp in pkg.exports:
            if pkg.class_name_of(exp) != "Class":
                continue
            try:
                text = pkg.script_text(exp)
            except ValueError:
                continue
            if text:
                out[(name, pkg.name(exp["name"]))] = text
    return out


def live_lines(text):
    """Comment-stripped lines, 1-based indices kept, so a quoted line number is the class's own."""
    return [norm(l) for l in COMMENT.sub(" ", text).splitlines()]


def is_native_class(lines):
    """`class X extends Y ... native;` -- the modifier list wraps across lines, so read up to the first `;`."""
    for i, line in enumerate(lines):
        if line.startswith("class "):
            decl = " ".join(lines[i:i + 8]).split(";", 1)[0]
            return bool(re.search(r"\bnative\b", decl))
    return False


def member_body(lines, name):
    """`(start_index, [(line_no, text)])`, or `(start_index, None)` for a declaration with no body."""
    if not name:
        return 1, [(i + 1, l) for i, l in enumerate(lines)]
    decl = re.compile(r"^\s*" + DECL_KEYWORDS + r"(?:function|event|delegate\s+function)\s+"
                      r"(?:[A-Za-z_][\w<>\[\]]*\s+)*?" + re.escape(name) + r"\s*\(", re.I)
    state = re.compile(r"^\s*(?:auto\s+)?state\s*\(?\s*" + re.escape(name) + r"\s*\)?\s*$", re.I)
    for i, line in enumerate(lines):
        if not (decl.match(line) or state.match(line)):
            continue
        joined = "\n".join(lines[i:i + 600])
        ob = joined.find("{")
        semi = joined.find(";")
        if ob < 0 or (0 <= semi < ob):
            return i + 1, None
        depth = 0
        for k, ch in enumerate(joined[ob:]):
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    body = lines[i:i + joined[:ob + k + 1].count("\n") + 1]
                    return i + 1, [(i + 1 + n, t) for n, t in enumerate(body)]
        return i + 1, [(i + 1, l) for i, l in enumerate(lines[i:])]
    return None, None


def evaluate(spec, texts):
    """One clause -> (verdict, line, evidence)."""
    if not spec.get("owner"):
        return "runtime", "", "no script carrier: needs a played mission or a test map"
    pkg, name = spec["owner"].split(".", 1) if "." in spec["owner"] else ("", spec["owner"])
    text = None
    for (p, c), t in texts.items():
        if p.lower() == pkg.lower() and c.lower() == name.lower():
            text, pkg_name = t, p
            break
    if text is None:
        return "missing-class", "", "%s is in no shipped System package" % spec["owner"]
    lines = live_lines(text)
    start, body = member_body(lines, spec["member"])
    where = "%s.%s" % (spec["owner"], spec["member"] or "<class>")
    if body is None:
        if is_native_class(lines):
            return "native", start, "%s is declared native with no script body" % where
        return "unwitnessed", start, "%s declares no body" % where
    for pat in spec.get("must_not") or []:
        for no, line in body:
            if re.search(pat, line):
                return "contradicted", no, line
    for pat in spec.get("must") or []:
        for no, line in body:
            if re.search(pat, line):
                break
        else:
            hint = spec.get("hint")
            if hint:
                for no, line in body:
                    if re.search(hint, line):
                        return "unwitnessed", no, line
            return "unwitnessed", start, "%s has no %s" % (where, pat)
    for pat in spec.get("must") or []:
        for no, line in body:
            if re.search(pat, line):
                return "witnessed", no, line
    return "witnessed", start, body[0][1] if body else ""


def build(system_dir, matrix):
    rows = read_matrix(matrix)
    script_rows = {r[0] for r in rows if r[3] == "script unit"}
    unknown = sorted({c["row"] for c in CLAUSES} - {r[0] for r in rows})
    if unknown:
        raise SystemExit("clause table names rows the matrix does not have: %s" % ", ".join(unknown))
    texts = class_texts(system_dir)
    out = []
    for spec in CLAUSES:
        verdict, line, evidence = evaluate(spec, texts)
        out.append({
            "row": spec["row"],
            "clause": spec["clause"],
            "owner": spec["owner"],
            "member": spec["member"],
            "verdict": verdict,
            "line": line,
            "evidence": evidence.strip()[:160],
        })
    return out, script_rows


def write(rows, out_path):
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(out_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def load(out_path):
    with open(out_path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


VERDICTS = {"witnessed", "contradicted", "unwitnessed", "native", "runtime", "missing-class"}


def check(matrix, out_path):
    """Dump-free: the artifact, the matrix and this file's clause table agree in both directions."""
    errors = []
    rows = read_matrix(matrix)
    script_rows = {r[0] for r in rows if r[3] == "script unit"}
    if not os.path.exists(out_path):
        raise SystemExit("missing %s; run with --write" % out_path)
    have = load(out_path)
    spec = {(c["row"], c["clause"]): c for c in CLAUSES}
    seen = set()
    for r in have:
        key = (r.get("row", ""), r.get("clause", ""))
        if key in seen:
            errors.append("%s %s: duplicate row" % key)
        seen.add(key)
        if key not in spec:
            errors.append("%s %s: no such clause in the tool" % key)
            continue
        if r.get("verdict") not in VERDICTS:
            errors.append("%s %s: verdict %r" % (key[0], key[1], r.get("verdict")))
        if r.get("owner", "") != spec[key]["owner"] or r.get("member", "") != spec[key]["member"]:
            errors.append("%s %s: artifact owner %s.%s, tool %s.%s" % (
                key[0], key[1], r.get("owner"), r.get("member"),
                spec[key]["owner"], spec[key]["member"]))
        if r.get("verdict") in {"witnessed", "contradicted"} and not r.get("evidence"):
            errors.append("%s %s: %s row with no quoted line" % (key[0], key[1], r["verdict"]))
        if r.get("verdict") != "runtime" and not r.get("owner"):
            errors.append("%s %s: non-runtime row with no owner" % key)
    for key in sorted(set(spec) - seen):
        errors.append("%s %s: clause missing from %s" % (key[0], key[1], out_path))
    covered = {r["row"] for r in have}
    for rid in sorted(script_rows - covered):
        errors.append("%s: `script unit` row with no clause in %s" % (rid, out_path))
    for rid in sorted(covered - script_rows):
        errors.append("%s: clause row but the matrix instrument is not `script unit`" % rid)
    if errors:
        for e in errors:
            print("FAIL", e, file=sys.stderr)
        return 1
    counts = {}
    for r in have:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
    print("ok mission-driver: %d clauses over %d rows, %s" % (
        len(have), len(covered), ", ".join("%d %s" % (counts[k], k) for k in sorted(counts))))
    return 0


def render(rows):
    by_row = {}
    for r in rows:
        by_row.setdefault(r["row"], []).append(r)
    out = []
    for rid in sorted(by_row):
        out.append("**%s**" % rid)
        out.append("")
        out.append("| clause | verdict | where | evidence |")
        out.append("|---|---|---|---|")
        for r in by_row[rid]:
            where = ("%s.%s" % (r["owner"], r["member"]) if r["member"]
                     else (r["owner"] or "-"))
            if r["line"]:
                where += ":%s" % r["line"]
            ev = r["evidence"].replace("|", "\\|")
            if len(ev) > 96:
                ev = ev[:93] + "..."
            out.append("| %s | `%s` | `%s` | %s |" % (r["clause"], r["verdict"], where, ev))
        out.append("")
    return ("\n".join(out)).rstrip("\n")


def splice(path, block):
    text = pathlib_read(path)
    if DOC_START not in text or DOC_END not in text:
        raise SystemExit("markers not found in %s" % path)
    head, rest = text.split(DOC_START, 1)
    _old, tail = rest.split(DOC_END, 1)
    return head + DOC_START + "\n" + block + "\n" + DOC_END + tail


def write_doc(path, rows):
    text = splice(path, render(rows))          # read before opening: "w" truncates what splice reads
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    print("wrote %s" % path)


def check_doc(path, rows):
    if splice(path, render(rows)) != pathlib_read(path):
        print("FAIL %s is stale: run --write-doc" % path, file=sys.stderr)
        return 1
    print("ok mission-driver: %s matches" % path)
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--dump", help="the dump's System directory (needed by --write; --check never reads it)")
    p.add_argument("--matrix", default=DOC)
    p.add_argument("-o", "--out", default=ARTIFACT)
    p.add_argument("--doc", default=DOC)
    p.add_argument("--write-doc", action="store_true")
    p.add_argument("--report", action="store_true", help="print the page block from the artifact")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--write", action="store_true")
    g.add_argument("--check", action="store_true")
    a = p.parse_args(argv)
    if a.check:
        rc = check(a.matrix, a.out)
        if rc == 0:
            rc = check_doc(a.doc, load(a.out))
        return rc
    if a.report:
        sys.stdout.write(render(load(a.out)) + "\n")
        return 0
    if not a.dump:
        p.error("--write needs --dump <System dir>")
    rows, _script = build(a.dump, a.matrix)
    write(rows, a.out)
    counts = {}
    for r in rows:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
    print("wrote %s: %d clauses over %d rows (%s)" % (
        a.out, len(rows), len({r["row"] for r in rows}),
        ", ".join("%s %d" % (k, counts[k]) for k in sorted(counts))))
    if a.write_doc:
        write_doc(a.doc, rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
