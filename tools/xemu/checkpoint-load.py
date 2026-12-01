#!/usr/bin/env python3
"""Does a shipped checkpoint load back into its own level, and does play resume? (PLAN 5.4, `docs/systems/CHECKPOINTS.md`)

`docs/systems/CHECKPOINTS.md` reads the nine shipped `.sgs` files as containers and names what is not measured: the
**load** side. The one attempt on record typed `checkpointload c_m02a_drillsite.sgs` from a loaded `M00` -- a
checkpoint of a different level -- and the guest fell to the kernel's `Please insert an Xbox disc...` prompt, which
is a foreign-level load and also the route the shipped scripts do not use: `RestartCheckpoint` and `SavedGameList`
both go through `PlayerController.LoadGame` -> `LoadSaveGame`, while `CheckpointLoad` issues `LoadCheckPoint`.
`tools/xemu/checkpoint-load.sh` boots one map, waits for a gameplay frame, types a **control** command and then both
spellings at the same shipped file, and shoots a frame every 30-40 s. This reads those runs back.

The witness is `map-frame.py`'s, not a new one: `StargateHUD` draws a portrait and a name in the frame's top-left
corner on every gameplay frame, that corner reads **0.140-0.986** on 65 frames that are play and **0.000-0.027** on
the 7 that are not, and the threshold is 0.06. Three readings per shot are kept here:

* `verdict` -- `hud` / `no-hud`, the same corner test `docs/MAP_FRAMES.md` is built on;
* `repeat_of` -- the earlier shot in the same run with the **same frame bytes**. A guest whose picture is
  byte-identical 30 s and 100 s after a submit is not rendering: `docs/XEMU.md` draws that line for an idle guest,
  and it is the strongest cheap evidence that the picture stopped rather than the scene went quiet;
* the `cpu=` line `drive.py` prints next to it -- `vm running|paused`, the EIP samples and how many are in the
  kernel -- so "the frames repeat" can be read against "the CPU is still executing".

    python3 tools/xemu/checkpoint-load.py --run $WORK/ckpt1 --run $WORK/ckpt2 -o inventory/checkpoint_loads.csv
    python3 tools/xemu/checkpoint-load.py --write-doc docs/systems/CHECKPOINTS.md
    python3 tools/xemu/checkpoint-load.py --check-doc docs/systems/CHECKPOINTS.md
    python3 tools/xemu/checkpoint-load.py --check          # synthetic logs and digests, no frames, no writes

`--write-doc` and `--check-doc` render and compare the page's generated block from the committed CSV alone, so
`make ci` holds the page to the table without a boot. The tool reports readings; it does not decide what a reading
means -- `CHECKPOINTS.md` carries the prose, and a round's `frames` column is the count of distinct pictures after
the submit, which is a number a reader can check against the table.
"""

import argparse
import csv
import hashlib
import importlib.util
import os
import re
import sys
import tempfile

COLUMNS = ["run", "kind", "step", "name", "portrait", "prompt", "verdict", "repeat_of", "detail"]
BLOCK_MARK = ("<!-- generated:checkpoint-load -->", "<!-- /generated:checkpoint-load -->")
ARM_MARK = ("<!-- generated:checkpoint-arms -->", "<!-- /generated:checkpoint-arms -->")
SHOT_RE = re.compile(r"^step (\d+): shot (\S+) (?:differing pixels: (\d+) \(threshold \d+\) (?:PASS|FAIL)"
                     r"|\(first frame, nothing to compare\))$")
CPU_RE = re.compile(r"^step (\d+): vm (\w+); (\d+) eip samples, (\d+) in kernel: (.*)$")
ROUND_RE = re.compile(r"^r(\d+)([a-z])-")
# `drive.py`'s watch step: the needle, its form, and whether any copy is in the guest's RAM at that step
WATCH_RE = re.compile(r"^step (\d+): watch '(.*)' \(([^)]*)\) -- \S+ holds \d+ byte\(s\), (\d+)\+? "
                      r"cop(?:y|ies) of the UTF-16 text")
# the CR3 line that follows when there is a copy to translate
WATCH_CR3_RE = re.compile(r"^CR3 0x([0-9a-f]+): (\d+) cop(?:y|ies), (\d+) with an FString field and "
                          r"(\d+) with a named owner")
# an indented copy row: `0x01234567 (9 char(s), match +0x0); field at 0x... -> 0x..., Count/Max 9/12,
# TeamPlayerReplicationInfo at 0x... +0x30`
WATCH_COPY_RE = re.compile(r"^(0x[0-9a-f]+) \((\d+) char\(s\).*?(?:, ([A-Za-z_][A-Za-z0-9_]*) at "
                           r"0x[0-9a-f]+ \+0x[0-9a-f]+)?$")
# `drive.py`'s brk= step: the arm set's search, the set the stub accepted, and the reading per label. The
# readings follow the step in print order, so the parser carries the step forward instead of re-deriving it.
BRK_RE = re.compile(r"^step (\d+): brk (\S+) -- (\d+) cop(?:y|ies) of (\d+) byte\(s\) in (\S+) "
                    r"\((\d+) byte\(s\) dumped\), (\d+) with a linear address$")
BRK_ARMED_RE = re.compile(r"^(\d+) (read watchpoint\(s\)|breakpoint\(s\)) armed: (.*); running up to ([\d.]+)s$")
BRK_REFUSED_RE = re.compile(r"^(\S+)\s+at (0x[0-9a-f]+): the stub refused (Z3|Z0) \((.*)\)$")
BRK_FIRED_RE = re.compile(r"^FIRED (\S+) at (0x[0-9a-f]+), eip (0x[0-9a-f]+), t\+([\d.]+)s esp (\S+)"
                          r"(?:; stack [0-9a-f ]+)?$")
BRK_HIT_RE = re.compile(r"^(\S+)\s+fired \(eip (0x[0-9a-f]+)\)$")
BRK_SILENT_RE = re.compile(r"^(\S+)\s+did not fire in (\d+)s$")
BRK_NEVER_RE = re.compile(r"^(\S+)\s+never armed: (.*)$")
TSV = "runs.tsv"


# ---------------------------------------------------------------- the corner measure

def load_map_frame():
    """`map-frame.py`'s own decode and corner test, imported by path (the file name has a hyphen)."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "map-frame.py")
    spec = importlib.util.spec_from_file_location("map_frame", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ---------------------------------------------------------------- parsing one run

def parse_log(text):
    """[(kind, step, name-or-'', payload)] in the order `drive.py` printed them."""
    rows = []
    pending = None          # the watch row waiting for its CR3 and copy lines
    arms = {}               # arm label -> the payload its `brk` step appended, mutated by the readings below
    for line in text.splitlines():
        stripped = line.strip()
        match = WATCH_RE.match(stripped)
        if match:
            step, needle, form, copies = match.groups()
            pending = ("watch", int(step), needle,
                       {"form": form, "copies": int(copies), "fstring": "", "owners": [], "cr3": ""})
            rows.append(pending)
            continue
        match = WATCH_CR3_RE.match(stripped)
        if match and pending is not None:
            cr3, copies, fields, owners = match.groups()
            pending[3]["cr3"] = cr3
            pending[3]["copies"] = int(copies)
            pending[3]["fstring"] = int(fields)
            pending[3]["owners_n"] = int(owners)
            continue
        match = WATCH_COPY_RE.match(stripped)
        if match and pending is not None:
            owner = match.group(3)
            if owner and owner not in pending[3]["owners"]:
                pending[3]["owners"].append(owner)
            continue
        line = stripped
        match = SHOT_RE.match(line)
        if match:
            step, name, pixels = match.group(1), match.group(2), match.group(3)
            rows.append(("shot", int(step), name, pixels))
            continue
        match = CPU_RE.match(line)
        if match:
            step, status, samples, kernel, eips = match.groups()
            rows.append(("cpu", int(step), "",
                         {"vm": status, "samples": int(samples), "kernel": int(kernel), "eips": eips.split()}))
            continue
        match = BRK_RE.match(line)
        if match:
            step, label, copies, width, mem, dumped, lineas = match.groups()
            payload = {"armed_at": "", "kind": "", "fired": "", "eip": "", "when": "", "armed": 0,
                       "copies": int(copies), "width": int(width), "mem": mem, "dumped": int(dumped),
                       "lineas": int(lineas), "note": ""}
            arms[label] = payload
            rows.append(("arm", int(step), label, payload))
            continue
        match = BRK_ARMED_RE.match(line)
        if match:
            count, kind, listing, seconds = match.groups()
            for pair in listing.split():
                site, _, addr = pair.partition("@")
                if site in arms:
                    arms[site]["armed_at"] = addr
                    arms[site]["kind"] = "read" if kind.startswith("read") else "exec"
            if arms:
                arms[list(arms)[-1]]["armed"] = int(count)
                arms[list(arms)[-1]]["wait"] = float(seconds)
            continue
        match = BRK_REFUSED_RE.match(line)
        if match:
            label, addr, packet, why = match.groups()
            if label in arms:
                arms[label]["note"] = "the stub refused %s (%s)" % (packet, why)
                arms[label]["armed_at"] = arms[label]["armed_at"] or addr
            continue
        match = BRK_FIRED_RE.match(line)
        if match:
            label, addr, eip, when, esp = match.groups()
            if label in arms:
                arms[label].update({"fired": "fired", "eip": eip, "when": when, "esp": esp})
                arms[label]["armed_at"] = arms[label]["armed_at"] or addr
            continue
        match = BRK_HIT_RE.match(line)
        if match:
            label, eip = match.groups()
            if label in arms and not arms[label]["fired"]:
                arms[label].update({"fired": "fired", "eip": eip})
            continue
        match = BRK_SILENT_RE.match(line)
        if match:
            label, seconds = match.groups()
            if label in arms and not arms[label]["fired"]:
                arms[label].update({"fired": "silent", "wait": float(seconds)})
            continue
        match = BRK_NEVER_RE.match(line)
        if match:
            label, why = match.groups()
            if label in arms:
                arms[label].update({"fired": "never-armed", "note": why})
            continue
    return rows


def digest(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()[:12]


def run_meta(directory):
    """`{key: value}` from the runner's own `runs.tsv`: the map index, the files, and which disc was booted.

    A run started before the runner wrote its `disc` row is still readable: the runner's `clean.log` has always
    recorded `iso <path> md5 <hash>`, so the disc is taken from there when the tsv does not name one.
    """
    out = {}
    path = os.path.join(directory, "runs.tsv")
    if os.path.exists(path):
        for line in open(path, errors="replace"):
            bits = line.rstrip("\n").split("\t")
            if len(bits) == 2:
                out.setdefault(bits[0], bits[1])
    clean = os.path.join(directory, "clean.log")
    if "disc" not in out and os.path.exists(clean):
        match = re.search(r"^iso (\S+) md5 ([0-9a-f]+)$", open(clean, errors="replace").read(), re.M)
        if match:
            out.setdefault("disc", match.group(1))
            out.setdefault("disc_md5", match.group(2))
    return out


def build_run(directory):
    """One run directory's rows, and the digest each shot has, in print order."""
    text = open(os.path.join(directory, "run.log"), errors="replace").read()
    label = os.path.basename(os.path.normpath(directory))
    meta = run_meta(directory)
    seen = {}          # digest -> first shot name that had it
    rows = []
    for kind, step, name, payload in parse_log(text):
        if kind == "watch":
            if payload["copies"]:
                detail = ("%d cop%s%s; %s with an FString field; owners: %s"
                          % (payload["copies"], "y" if payload["copies"] == 1 else "ies",
                             " (CR3 0x%s)" % payload["cr3"] if payload["cr3"] else "",
                             payload["fstring"] or "-",
                             ", ".join(payload["owners"]) or "none named"))
                verdict_ = "found"
            else:
                detail = "0 copies of the text"
                verdict_ = "absent"
            rows.append({"run": label, "kind": "watch", "step": step, "name": name,
                         "portrait": "", "prompt": "", "verdict": verdict_, "repeat_of": "",
                         "detail": detail})
            continue
        if kind == "arm":
            armed_at = payload["armed_at"] or "-"
            if payload["fired"] == "fired":
                verdict_ = "fired"
                detail = ("armed at %s; eip %s, t+%ss; %d cop%s of %d byte(s) in the dump"
                          % (armed_at, payload["eip"], payload["when"],
                             payload["copies"], "y" if payload["copies"] == 1 else "ies", payload["width"]))
            elif payload["fired"] == "silent":
                verdict_ = "silent"
                detail = ("armed at %s; no stop in %.0fs; %d cop%s of %d byte(s) in the dump"
                          % (armed_at, payload.get("wait", 0),
                             payload["copies"], "y" if payload["copies"] == 1 else "ies", payload["width"]))
            elif payload["fired"] == "never-armed":
                verdict_ = "never-armed"
                detail = payload["note"]
            elif payload["note"].startswith("the stub refused"):
                verdict_ = "refused"
                detail = payload["note"]
            else:
                verdict_ = "unread"
                detail = "the step printed no reading for this label"
            rows.append({"run": label, "kind": "arm", "step": step, "name": name,
                         "portrait": "", "prompt": "", "verdict": verdict_, "repeat_of": "",
                         "detail": detail})
            continue
        if kind == "cpu":
            detail = "%s; %d samples, %d distinct, %d in kernel: %s" % (
                payload["vm"], payload["samples"], len(set(payload["eips"])), payload["kernel"],
                " ".join(payload["eips"]))
            rows.append({"run": label, "kind": "cpu", "step": step, "name": "", "portrait": "",
                         "prompt": "", "verdict": payload["vm"], "repeat_of": "", "detail": detail})
            continue
        path = os.path.join(directory, name + ".png")
        if not os.path.exists(path):
            rows.append({"run": label, "kind": "shot", "step": step, "name": name, "portrait": "",
                         "prompt": "", "verdict": "missing", "repeat_of": "",
                         "detail": "frame gone"})
            continue
        portrait, prompt = MEASURE(path)
        again = seen.get(digest(path), "")
        if not again:
            seen[digest(path)] = name
        rows.append({"run": label, "kind": "shot", "step": step, "name": name,
                     "portrait": "%.4f" % portrait, "prompt": "%.4f" % prompt,
                     "verdict": verdict(portrait), "repeat_of": again,
                     "detail": "first frame" if payload is None else "repaint %s px" % payload})
    if meta.get("disc"):
        # the needle is the run's own `watch=` step when the runner did not name one in its tsv
        needle = meta.get("watch") or next((r["name"] for r in rows if r["kind"] == "watch"), "")
        rows.insert(0, {"run": label, "kind": "disc", "step": "", "name": os.path.basename(meta["disc"]),
                        "portrait": "", "prompt": "", "verdict": needle, "repeat_of": "",
                        "detail": meta.get("disc_md5", "")})
    return rows


def verdict(portrait):
    return "hud" if portrait >= PORTRAIT_MIN else "no-hud"


# ---------------------------------------------------------------- rounds

def rounds(rows):
    """{round label: [shot rows]} for the shots the runner names `r<N><letter>-<label>`."""
    found = {}
    for row in rows:
        if row["kind"] != "shot":
            continue
        match = ROUND_RE.match(row["name"])
        if not match:
            continue
        found.setdefault("r" + match.group(1), []).append(row)
    return found


def as_int(value):
    """A `step` from either source: a string from the CSV, an int from a parsed log, or nothing at all."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def summarise(rows):
    """Per round: the distinct pictures after the submit, and whether any of them draws the HUD.

    `r<N>a` is the frame taken with the command typed and not yet submitted; every later shot in the round is
    after the `ret`. A round typed from *inside* an armed wait has no `r<N>a` shot at all -- the keys are a
    schedule in the wait and no frame is taken with the line typed -- so that round's `typed` is empty and its
    CPU samples are read from step 0 rather than from a frame that does not exist.
    """
    out = []
    for label in sorted(rounds(rows)):
        shots = rounds(rows)[label]
        typed = [s for s in shots if ROUND_RE.match(s["name"]).group(2) == "a"]
        after = [s for s in shots if ROUND_RE.match(s["name"]).group(2) != "a"]
        pictures = {s["repeat_of"] or s["name"] for s in after}
        out.append({
            "round": label,
            "typed": typed[0]["name"] if typed else "",
            "after": len(after),
            "frames": len(pictures),
            "hud": sum(1 for s in after if s["verdict"] == "hud"),
            "cpus": [r for r in rows if r["kind"] == "cpu"
                     and as_int(r["step"]) > (as_int(typed[0]["step"]) if typed else 0)],
        })
    return out


# ---------------------------------------------------------------- arm sets

ARM_COLUMNS = ("label", "site", "pattern", "what")


def read_arm_set(path):
    """`[(label, site, pattern, what)]` from a committed arm set, refusing any row that could arm the wrong site.

    An arm set is input, not an artifact: the pattern is the instruction's own bytes, so a typo in one hex digit
    arms nothing at all (which reads exactly like a silent arm) or arms the nearest identical sequence. The checks
    here are the ones that do not need the dump -- four columns, one label once, a `0x` site, an even-length hex
    pattern long enough to be an instruction's start -- and the dump-side half (one copy, at that site) is what
    `tools/xbe.py` answers for an image, in the doc, not here.
    """
    sets = []
    labels = set()
    for line in open(path, errors="replace"):
        line = line.rstrip("\n")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        columns = line.split("\t")
        if len(columns) != 4:
            raise ValueError("%s: %d column(s), want %d: %r"
                             % (path, len(columns), len(ARM_COLUMNS), line))
        label, site, pattern, what = [c.strip() for c in columns]
        if not re.fullmatch(r"[a-z][a-z0-9_-]*", label):
            raise ValueError("%s: %r is not a label" % (path, label))
        if label in labels:
            raise ValueError("%s: the label %r appears twice" % (path, label))
        labels.add(label)
        if not re.fullmatch(r"0x[0-9a-f]+", site):
            raise ValueError("%s: %r is not a 0x address" % (path, site))
        if not re.fullmatch(r"(?:[0-9a-f]{2}){4,}", pattern):
            raise ValueError("%s: %r is not an even-length hex pattern of 8+ digits" % (path, pattern))
        sets.append((label, site, pattern, what))
    if not sets:
        raise ValueError("%s: no arms" % path)
    return sets


def arm_spec(path):
    """The `label=hex,...` string `drive.py`'s brk= step takes, built from a committed arm set."""
    return ",".join("%s=%s" % (label, pattern) for label, _site, pattern, _what in read_arm_set(path))


def check_arm_sets(directory=None):
    """Every file in `tools/xemu/arms/` -- the sets a boot actually uses, validated without the dump."""
    directory = directory or os.path.join(os.path.dirname(os.path.abspath(__file__)), "arms")
    found = []
    if not os.path.isdir(directory):
        return found
    for name in sorted(os.listdir(directory)):
        if not name.endswith(".tsv"):
            continue
        path = os.path.join(directory, name)
        found.append((name, read_arm_set(path), arm_spec(path)))
    return found


# ---------------------------------------------------------------- CSV and page

def write_csv(rows, path):
    with open(path, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in COLUMNS})


def read_csv(path):
    with open(path, newline="") as handle:
        return list(csv.DictReader(handle))


def render(rows):
    """The page's block: one line per run, one table of every shot, one table of the CPU samples."""
    runs = []
    for row in rows:
        if row["run"] not in runs:
            runs.append(row["run"])
    lines = []
    lines.append("| run | round | frames after the submit | of those, pictures | drawing the HUD |")
    lines.append("|---|---|---:|---:|---:|")
    for label in runs:
        group = [r for r in rows if r["run"] == label]
        for row in summarise(group):
            lines.append("| `%s` | `%s` | %d | %d | %d |"
                         % (label, row["round"], row["after"], row["frames"], row["hud"]))
    lines.append("")
    lines.append("| run | shot | corner | prompt | read | note |")
    lines.append("|---|---|---:|---:|---|---|")
    for row in rows:
        if row["kind"] != "shot":
            continue
        note = row["detail"]
        if row["repeat_of"]:
            note = "same bytes as `%s`" % row["repeat_of"]
        lines.append("| `%s` | `%s` | %s | %s | %s | %s |"
                     % (row["run"], row["name"], row["portrait"] or "-", row["prompt"] or "-",
                        row["verdict"], note))
    discs = [r for r in rows if r["kind"] == "disc"]
    if discs:
        lines.append("")
        lines.append("| run | disc booted | md5 | the rewritten value the run watches for |")
        lines.append("|---|---|---|---|")
        for row in discs:
            lines.append("| `%s` | `%s` | `%s` | %s |"
                         % (row["run"], row["name"], row["detail"] or "-",
                            "`%s`" % row["verdict"] if row["verdict"] else "none (the shipped disc)"))
    watch = [r for r in rows if r["kind"] == "watch"]
    if watch:
        lines.append("")
        lines.append("| run | step | the rewritten text | copies in the guest | reading |")
        lines.append("|---|---:|---|---:|---|")
        for row in watch:
            lines.append("| `%s` | %s | `%s` | %s | %s |"
                         % (row["run"], row["step"], row["name"], row["verdict"],
                            row["detail"].replace("|", "/")))
    cpu = [r for r in rows if r["kind"] == "cpu"]
    if cpu:
        lines.append("")
        lines.append("| run | step | vCPU | samples | distinct | in kernel |")
        lines.append("|---|---:|---|---:|---:|---:|")
        for row in cpu:
            bits = row["detail"].split("; ")
            counts = bits[1].split(", ") if len(bits) > 1 else ["", "", ""]
            lines.append("| `%s` | %s | %s | %s | %s | %s |"
                         % (row["run"], row["step"], bits[0],
                            counts[0].split(" ")[0], counts[1].split(" ")[0],
                            counts[2].split(" ")[0]))
    return "\n".join(lines) + "\n"


def render_arms(rows):
    """The armed markers: one row per label, with the linear address it was armed at and what the boot saw.

    An arm that fired and one that stayed silent are the same row shape on purpose -- "the refusal did not fire"
    is only evidence next to the arm that did, and a table that lists only the hits cannot show the difference.
    """
    arms = [r for r in rows if r["kind"] == "arm"]
    if not arms:
        return "No boot in the table armed a marker.\n"
    lines = ["| run | step | arm | armed at | reading | detail |",
             "|---|---:|---|---|---|---|"]
    for row in arms:
        match = re.search(r"armed at (0x[0-9a-f]+|-)\b", row["detail"])
        lines.append("| `%s` | %s | `%s` | `%s` | %s | %s |"
                     % (row["run"], row["step"], row["name"],
                        match.group(1) if match else "-",
                        row["verdict"], row["detail"].replace("|", "/")))
    return "\n".join(lines) + "\n"


def splice(text, block, mark=None):
    """Replace what sits between the block markers, and refuse a page that has lost one of them."""
    start, end = mark or BLOCK_MARK
    head, sep, rest = text.partition(start)
    if not sep:
        sys.exit("no %s in the page" % start)
    _old, sep, tail = rest.partition(end)
    if not sep:
        sys.exit("no %s in the page" % end)
    return head + start + "\n" + block.rstrip("\n") + "\n" + end + tail


def write_doc(path, rows):
    """Render first, write second: `splice` exits when a marker is missing, and opening the page for writing before
    calling it truncated a page to zero bytes when this tool was first driven by hand."""
    text = open(path, errors="replace").read()
    body = splice(text, render(rows))
    body = splice(body, render_arms(rows), ARM_MARK)
    with open(path, "w") as handle:
        handle.write(body)
    print("wrote %s from %d rows" % (path, len(rows)))


def check_doc(path, rows):
    text = open(path, errors="replace").read()
    want = splice(text, render(rows))
    want = splice(want, render_arms(rows), ARM_MARK)
    if want != text:
        print("FAIL --check-doc: %s does not render from the CSV" % path)
        return 1
    print("ok   checkpoint-load: %s matches both tables" % path)
    return 0


# ---------------------------------------------------------------- self-test

def selftest():
    """Two synthetic logs that differ only in what the frames did, plus the round arithmetic on them."""
    failures = []

    def log(pixels, repeated):
        lines = [
            "step 40: shot 03-gameplay differing pixels: 595 (threshold 318) PASS",
            "step 90: shot r1a-typed differing pixels: 27 (threshold 318) FAIL",
        ]
        for index, value in enumerate(pixels):
            lines.append("step %d: shot r1b-%d differing pixels: %d (threshold 318) %s"
                         % (100 + index, 30 * (index + 1), value,
                            "PASS" if value >= 318 else "FAIL"))
        lines.append("step 200: vm running; 6 eip samples, 2 in kernel: 0x0001b300 0x0001b300 "
                     "0x0001b300 0x0001b300 0x0001b300 0x0001b300")
        return "\n".join(lines) + "\n"

    watch_log = "\n".join([
        "step 41: watch 'ZZRULE17' (terminated) -- watch-ram.bin holds 134217728 byte(s), 0 copies of the UTF-16 text",
        "step 230: watch 'ZZRULE17' (terminated) -- watch-ram.bin holds 134217728 byte(s), 3 copies of the UTF-16 "
        "text (0x0123abcd, 0x0233abcd, 0x0333abcd)",
        "         CR3 0x1a2b3000: 3 copies, 1 with an FString field and 1 with a named owner",
        "           0x0123abcd (9 char(s), match +0x0); field at 0x0123abf0 -> 0x0123abe0, Count/Max 9/12, "
        "TeamPlayerReplicationInfo at 0x0123abc0 +0x30",
    ]) + "\n"
    watched = [row for row in parse_log(watch_log) if row[0] == "watch"]
    if [row[3]["copies"] for row in watched] != [0, 3]:
        failures.append("parse_log: watch copies %r" % [row[3]["copies"] for row in watched])
    if watched[1][3]["owners"] != ["TeamPlayerReplicationInfo"] or watched[1][3]["fstring"] != 1:
        failures.append("parse_log: watch owner %r" % (watched[1][3],))

    # an arm set: one label that fires, one that stays silent in the same wait -- the pair the acceptance table has
    # to be able to show, because silence alone is not a reading
    arm_log = "\n".join([
        "step 88: brk open -- 1 copy of 11 byte(s) in brk-ram.bin (134217728 byte(s) dumped), 1 with a linear address",
        "step 88: brk allocator -- 1 copy of 20 byte(s) in brk-ram.bin (134217728 byte(s) dumped), 1 with a linear address",
        "         2 breakpoint(s) armed: open@0x00134eb1 allocator@0x0006c8a0; running up to 140s",
        "         FIRED open at 0x00134eb1, eip 0x00134eb1, t+12.4s esp 0x037ffea0; stack 00073333 00000000 00b0ab86",
        "         open                         fired (eip 0x00134eb1)",
        "         allocator                    did not fire in 140s",
    ]) + "\n"
    parsed_arms = [row for row in parse_log(arm_log) if row[0] == "arm"]
    if [row[2] for row in parsed_arms] != ["open", "allocator"]:
        failures.append("parse_log: arm labels %r" % [row[2] for row in parsed_arms])
    if parsed_arms[0][3]["fired"] != "fired" or parsed_arms[0][3]["eip"] != "0x00134eb1":
        failures.append("parse_log: arm fired payload %r" % (parsed_arms[0][3],))
    if parsed_arms[1][3]["fired"] != "silent" or parsed_arms[1][3]["wait"] != 140.0:
        failures.append("parse_log: arm silent payload %r" % (parsed_arms[1][3],))
    if parsed_arms[0][3]["copies"] != 1 or parsed_arms[0][3]["width"] != 11:
        failures.append("parse_log: arm search payload %r" % (parsed_arms[0][3],))

    parsed = parse_log(log([3204, 0, 0], True))
    if [row[0] for row in parsed] != ["shot", "shot", "shot", "shot", "shot", "cpu"]:
        failures.append("parse_log: kinds %s" % [row[0] for row in parsed])
    shots = [row for row in parsed if row[0] == "shot"]
    if shots[3][3] != "0":
        failures.append("parse_log: pixels %r" % (shots[3][3],))
    cpu = [row for row in parsed if row[0] == "cpu"][0]
    if cpu[3]["kernel"] != 2 or len(cpu[3]["eips"]) != 6:
        failures.append("parse_log: cpu payload %r" % (cpu[3],))

    # round arithmetic: a round with three post-submit shots and one picture versus three pictures are different
    def rounds_from(digests, verdicts):
        rows = [{"run": "t", "kind": "shot", "step": 1, "name": "r1a-typed", "portrait": "0.2171",
                 "prompt": "0.0000", "verdict": "hud", "repeat_of": "", "detail": ""}]
        for index, (digest_, verdict_) in enumerate(zip(digests, verdicts)):
            rows.append({"run": "t", "kind": "shot", "step": 10 + index, "name": "r1" + "bcd"[index] + "-x",
                         "portrait": "0.2000" if verdict_ == "hud" else "0.0000", "prompt": "0.0000",
                         "verdict": verdict_, "repeat_of": "" if digest_ is None else "r1b-30", "detail": ""})
        return rows

    still = summarise(rounds_from(["a", "a"], ["no-hud", "no-hud"]))
    moving = summarise(rounds_from([None, None], ["hud", "hud"]))
    if (still[0]["after"], still[0]["frames"], still[0]["hud"]) != (2, 1, 0):
        failures.append("summarise: still round %r" % (still[0],))
    if (moving[0]["after"], moving[0]["frames"], moving[0]["hud"]) != (2, 2, 2):
        failures.append("summarise: moving round %r" % (moving[0],))
    # a round typed from inside an armed wait has no `r1a` shot: the CSV's `step` is then read as a number for the
    # CPU samples, and a string compared against a missing frame's `0` used to raise instead of reporting
    armed_round = [{"run": "t", "kind": "shot", "step": "75", "name": "r1b-30", "portrait": "0.2160",
                    "prompt": "0.0000", "verdict": "hud", "repeat_of": "", "detail": ""},
                   {"run": "t", "kind": "cpu", "step": "76", "name": "", "portrait": "", "prompt": "",
                    "verdict": "running", "repeat_of": "", "detail": "running; 6 samples, 6 distinct, 0 in kernel"}]
    typed_from_wait = summarise(armed_round)
    if typed_from_wait[0]["typed"] or typed_from_wait[0]["after"] != 1 or len(typed_from_wait[0]["cpus"]) != 1:
        failures.append("summarise: round without a typed shot %r" % (typed_from_wait[0],))

    # the page splice keeps everything outside the markers and refuses a page without them
    page = "before\n" + BLOCK_MARK[0] + "\nold\n" + BLOCK_MARK[1] + "\nafter\n"
    if splice(page, "new\n") != "before\n" + BLOCK_MARK[0] + "\nnew\n" + BLOCK_MARK[1] + "\nafter\n":
        failures.append("splice: text outside the markers did not survive")

    if failures:
        for line in failures:
            print("FAIL --check: " + line)
        return 1
    # every committed arm set parses, and the spec the runner would hand `drive.py` is the set's own order
    try:
        sets = check_arm_sets()
    except ValueError as exc:
        print("FAIL --check: %s" % exc)
        return 1
    for name, arms, spec in sets:
        if not spec.startswith(arms[0][0] + "=") or spec.count("=") != len(arms):
            failures.append("arm set %s: spec %r does not carry its %d arm(s)" % (name, spec, len(arms)))
    # a refused row is refused: a short pattern and a repeated label are the two mistakes that read as silence.
    # The probe goes to the system temp dir, never the tree: `--check` is a per-commit gate and it may not write.
    for bad, want in (("open\t0x1\tabcd\tthe pattern is one instruction short\n", "hex pattern"),
                      ("open\t0x1\taabbccdd\tthe first\nopen\t0x2\taabbccdd\tthe second\n", "appears twice")):
        handle = tempfile.NamedTemporaryFile("w", suffix=".tsv", delete=False)
        try:
            handle.write(bad)
            handle.close()
            read_arm_set(handle.name)
            failures.append("arm set: %r was accepted" % bad.splitlines()[0])
        except ValueError as exc:
            if want not in str(exc):
                failures.append("arm set: %r failed for the wrong reason: %s" % (bad.splitlines()[0], exc))
        finally:
            handle.close()
            os.unlink(handle.name)
    if failures:
        for line in failures:
            print("FAIL --check: " + line)
        return 1
    print("ok   checkpoint-load: %d log rows parsed, two round shapes told apart, the page splice tested, "
          "%d arm set(s) validated" % (len(parsed), len(sets)))
    return 0


# ---------------------------------------------------------------- main

MEASURE = None
PORTRAIT_MIN = None


def main():
    global MEASURE, PORTRAIT_MIN
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", action="append", default=[], help="a checkpoint-load.sh run directory")
    parser.add_argument("-o", "--output", help="write the CSV here")
    parser.add_argument("--write-doc", help="render this page's generated block from the CSV")
    parser.add_argument("--check-doc", help="refuse a page whose generated block does not match the CSV")
    parser.add_argument("--check", action="store_true", help="synthetic self-test: no frames, no writes")
    parser.add_argument("--arms-file", metavar="TSV",
                        help="print the `label=hex,...` set a boot arms from a committed arm-set file")
    args = parser.parse_args()

    if args.arms_file:
        try:
            print(arm_spec(args.arms_file))
        except (ValueError, OSError) as exc:
            sys.exit("%s" % exc)
        return 0

    if args.check:
        return selftest()

    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    source = args.output or os.path.join(root, "inventory", "checkpoint_loads.csv")

    if args.write_doc or args.check_doc:
        if not os.path.exists(source):
            sys.exit("%s: no such table" % source)
        rows = read_csv(source)
        if args.check_doc:
            return check_doc(args.check_doc, rows)
        write_doc(args.write_doc, rows)
        return 0

    if not args.run:
        parser.error("one of --run, --write-doc, --check-doc or --check is required")

    module = load_map_frame()
    MEASURE = module.measure
    PORTRAIT_MIN = module.PORTRAIT_MIN
    rows = []
    for directory in args.run:
        if not os.path.isdir(directory):
            sys.exit("%s: no such run directory" % directory)
        rows.extend(build_run(directory))
    write_csv(rows, args.output or os.path.join(root, "inventory", "checkpoint_loads.csv"))
    print("wrote %s: %d rows over %d run(s)" % (source, len(rows), len(args.run)))
    for row in summarise(rows):
        print("  %s: %d frames after the submit, %d picture(s), %d drawing the HUD"
              % (row["round"], row["after"], row["frames"], row["hud"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
