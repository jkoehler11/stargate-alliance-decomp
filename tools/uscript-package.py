#!/usr/bin/env python3
"""Regenerate a whole package from the emitter's bodies: PLAN 6.1's compile stage, joined to the writer.

`tools/uscript-emit.py` compiles every body it walks and proves the bytes equal the shipped ones;
`tools/pkg-write.py` re-lays a container; `tools/l1-change.py` splices **one** body. The join that was missing is
in this file: every `Function` payload in a package is written from the emitter's own output, the header dword at
`name_end + 12` (the script's in-memory size, `docs/L1_READINESS.md`) is recomputed from the new body, and the file
is laid out again with every payload's new length -- the three tables move, the size words move, and the only
payloads carried unchanged are the `Function`s the emitter does not model (scriptless, operator, native stubs).

The no-op case is what makes the rest checkable: on shipped source the emitter's body *is* the shipped body, so a
package regenerated this way must equal the shipped file byte for byte. Run it on a tree with one class edited and
the same command writes a package whose only differences are that class's -- which is what a compile loop is.

The class-text position pair (a `Function` payload's `w1`/`w2`, UNKNOWNS U46) is a declaration's position inside
the class's `ScriptText`, so it moves when the text does. `--refresh-pairs` re-derives it; `--shift CLASS=TEXT`
prepends text to a class (the cheap stand-in for an edit) and reports, per function, whether the pair moved by
exactly the inserted length -- the measurement that says the rule is a position and not a distance.

    python3 tools/uscript-package.py --package "$SG1_DUMP/System/StargateMenus.u" --emit-dir "$WORK/emit" -o /tmp/M.u
    python3 tools/uscript-package.py --dump "$SG1_DUMP/System" --emit-dir "$WORK/emit" --write "$WORK/rebuilt" \\
        --csv /tmp/package_emit.csv
    python3 tools/uscript-package.py --dump "$SG1_DUMP/System" --write /tmp/paired --refresh-pairs \\
        --shift MainMenu="// padding\\n"

Nothing here boots anything and nothing writes into the dump: `-o`/`--write` are the only outputs besides `--csv`.
"""

import argparse
import collections
import csv
import hashlib
import importlib.util
import os
import shutil
import struct
import sys
import tempfile

ROOT = os.environ.get("SG1_ROOT") or (os.getcwd() if os.path.exists(os.path.join(os.getcwd(), "tools", "ue2pkg.py"))
                                      else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from ue2pkg import Package                                        # noqa: E402
import ue2pkg                                                     # noqa: E402

MARKERS = ("<!-- generated:package-emit -->", "<!-- /generated -->")
COLUMNS = ["package", "functions", "emitted", "carried", "missing", "pairs_exact", "pairs_differ", "pairs_absent",
           "resized", "bytes_shipped", "bytes_rebuilt", "identical", "sha256", "note"]


def _module(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "tools", filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


pw = _module("pkgwrite", "pkg-write.py")
sd = _module("uscript_dis", "uscript-dis.py")
hr = _module("header_run", "header-run.py")

TRAILER = getattr(sd, "TRAILER", b"\x0b\x47")


def emit_bodies(emit_dir):
    """{(package, class, state, function): body} from an emitter run's two artifacts, plus its conflicts.

    A body the emitter reproduced sits in `uscript_emit.csv`; one that differs from the shipped bytes -- an edited
    source -- is filed in `res/residue.csv` instead (a filing convention, not a refusal), so both are read. A key
    with two different bodies is a conflict and is refused rather than resolved: the same (class, state, function)
    can name a state function and a class function, and picking one silently rewrites the other.
    """
    bodies, conflicts, counts = {}, set(), collections.Counter()
    for parts in (("uscript_emit.csv",), ("res", "residue.csv")):
        path = os.path.join(emit_dir, *parts)
        if not os.path.exists(path):
            counts["no-file:" + os.path.join(*parts)] += 1
            continue
        with open(path, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                ours = (row.get("ours") or "").strip()
                if not row.get("function") or not ours:
                    continue
                key = (row["package"].strip().lower(), row["class"].strip().lower(),
                       (row.get("state") or "").strip().lower(), row["function"].strip().lower())
                try:
                    blob = bytes.fromhex(ours)
                except ValueError:
                    counts["bad-hex"] += 1
                    continue
                if key in bodies and bodies[key] != blob:
                    conflicts.add(key)
                bodies.setdefault(key, blob)
                counts["rows"] += 1
    return bodies, conflicts, counts


def wide_size(body, table=None):
    """The loader-facing size of a script: its length plus each compact index widened to four bytes.

    `tools/l1-change.py` carries the same rule; it is re-derived here because this tool writes the dword for every
    payload it touches and must refuse a payload whose shipped dword does not follow it.
    """
    spans = sd.operand_spans(body, table if table is not None else sd.Table())
    return len(body) + sum(4 - (b - a) for a, b, kind in spans if kind == "index")


def pair_at(payload, name_end):
    return struct.unpack_from("<I", payload, name_end + 4)[0], struct.unpack_from("<I", payload, name_end + 8)[0]


def set_pair(payload, name_end, line, offset):
    out = bytearray(payload)
    struct.pack_into("<I", out, name_end + 4, line)
    struct.pack_into("<I", out, name_end + 8, offset)
    return bytes(out)


def class_texts(pkg):
    """{class: (text, blanks)} -- the tool's own wrapper, so a reader change is one place not two."""
    return hr.class_texts(pkg)


def text_payload(raw, text):
    """A `TextBuffer` payload carrying `text`: the prologue and zero run are the payload's own, the length is new.

    `<4-byte word><zero run><compact index length><text><NUL>` (`ue2pkg.text_parts`), and the length counts the NUL.
    The prologue is a per-package constant on stock builds and zero here, so it is copied rather than written.
    """
    parts = ue2pkg.text_parts(raw)
    if not parts or parts[0] == "ambiguous":
        raise ValueError("the text payload's length field does not account for its %d bytes" % len(raw))
    start, off, n = parts
    body = text.encode("latin1")
    return raw[:start] + pw.write_index(len(body) + 1) + body + b"\x00"


def child_text_export(pkg, cls_export):
    for kid in pkg.exports:
        if kid.get("outer") == cls_export["index"] + 1 and pkg.class_name_of(kid) == "TextBuffer" \
                and pkg.name(kid["name"]).lower() == "scripttext":
            return kid
    return None


def rebuild_package(path, bodies, conflicts, shifts=None, refresh_pairs=False):
    """Write every modelled `Function` payload from `bodies` and re-lay the file.

    Returns `(bytes or None, stats)`. A walked body that is missing from the emitter's output, a key with two
    bodies, or a shipped size dword that does not follow the widening rule makes the package **refusable** -- a
    partial package is a package that would read back with one class's payload describing another's body.
    """
    pkg = Package(path)
    pkg.read_names()
    pkg.read_imports()
    pkg.read_exports()
    pname = os.path.basename(path)
    st = collections.Counter()
    st["package"] = pname
    kinds = {i + 1: pkg.class_name_of(e) for i, e in enumerate(pkg.exports)}
    names = {i + 1: pkg.name(e["name"]) for i, e in enumerate(pkg.exports)}
    blobs = {e["index"]: pkg.data[e["offset"]:e["offset"] + e["size"]] for e in pkg.exports}
    table = sd.Table()
    problems = []
    written, shipped = {}, {}
    shifted = {}
    texts = None
    if shifts or refresh_pairs:
        texts = class_texts(pkg)
    shifts = shifts or {}

    for cls_name, extra in shifts.items():
        hit = next((e for e in pkg.exports if kinds.get(e["index"] + 1) == "Class"
                    and pkg.name(e["name"]).lower() == cls_name.lower()), None)
        if hit is None:
            problems.append("no class named %r to shift" % cls_name)
            continue
        kid = child_text_export(pkg, hit)
        if kid is None:
            problems.append("%s carries no ScriptText to shift" % cls_name)
            continue
        raw = blobs[kid["index"]]
        old = ue2pkg.text_buffer(raw, "%s.%s" % (pname, cls_name))
        new = extra + old
        try:
            blobs[kid["index"]] = text_payload(raw, new)
        except ValueError as exc:
            problems.append("%s: %s" % (cls_name, exc))
            continue
        shifted[pkg.name(hit["name"])] = (old, new)
        st["text_payloads"] += 1

    for e in pkg.exports:
        idx = e["index"]
        kind = kinds.get(idx + 1)
        if kind != "Function" or e["outer"] <= 0:
            continue
        st["functions"] += 1
        status, old_body, start, end, name_end, _front = sd.locate(e, pkg.data)
        if status != "ok" or old_body is None or name_end is None:
            st["carried:" + str(status)] += 1
            st["carried"] += 1
            continue
        cls = sd.owner_class(pkg.exports, kinds, names, e["outer"])
        outer = pkg.exports[e["outer"] - 1]
        state = pkg.name(outer["name"]) if pkg.class_name_of(outer) == "State" else ""
        fname = pkg.name(e["name"])
        key = (pname.lower(), cls.lower(), state.lower(), fname.lower())
        if key in conflicts:
            problems.append("two bodies for %s.%s (%s)" % (cls, fname, state or "class"))
            continue
        body = bodies.get(key)
        if body is None:
            problems.append("no emitted body for %s.%s (%s)" % (cls, fname, state or "class"))
            st["missing"] += 1
            continue
        payload = blobs[idx]
        try:
            shipped_field = struct.unpack_from("<I", payload, name_end + 12)[0]
            predicted = wide_size(old_body, table)
            want = wide_size(body, table)
        except (sd.Refused, IndexError, struct.error) as exc:
            problems.append("%s.%s: the script does not walk (%s)" % (cls, fname, exc))
            continue
        if shipped_field != predicted:
            # Nothing to write that would be a rule rather than a guess: carry the payment's own payload.
            problems.append("%s.%s: the shipped size dword is %d, the rule says %d"
                            % (cls, fname, shipped_field, predicted))
            st["field_refused"] += 1
            continue
        new_payload = bytearray(payload[:start] + body + payload[end:])
        struct.pack_into("<I", new_payload, name_end + 12, want)
        if texts and (shifted or refresh_pairs):
            old_text = texts.get(cls, ("", 0))[0]
            new_text = shifted.get(cls, (old_text, old_text))[1]
            w1, w2 = pair_at(payload, name_end)
            cands_old = hr.candidates(old_text, fname) if old_text else []
            if not cands_old:
                st["pairs_absent"] += 1
            else:
                pick = hr.pick(old_text, cands_old, w1, w2)
                k = cands_old.index(pick)
                cands_new = hr.candidates(new_text, fname)
                if [c[0] for c in cands_new] != [c[0] for c in cands_old] or k >= len(cands_new):
                    st["pairs_refused"] += 1
                else:
                    pos = cands_new[k][1]
                    new_w1, new_w2 = hr.line_of(new_text, pos), pos
                    if cls in shifted:
                        st["pairs_shifted"] += 1
                        if new_w1 - w1 == new_text.count("\n") - old_text.count("\n") \
                                and new_w2 - w2 == len(new_text) - len(old_text):
                            st["pairs_moved_exactly"] += 1
                        else:
                            st["pairs_moved_oddly"] += 1
                    elif (new_w1, new_w2) == (w1, w2):
                        st["pairs_exact"] += 1
                    else:
                        # The rule disagrees with the shipped pair on this row (UNKNOWNS U46's residue). The text
                        # did not change, so the shipped pair is the truth and is left alone rather than "fixed".
                        st["pairs_differ"] += 1
                    if cls in shifted or (new_w1, new_w2) == (w1, w2):
                        new_payload = set_pair(new_payload, name_end, new_w1, new_w2)
        blobs[idx] = bytes(new_payload)
        written[idx] = body
        shipped[idx] = payload
        st["emitted"] += 1

    if problems:
        st["problems"] = problems[:6]
        return None, st
    built, info = pw.relayout_blobs(pkg, blobs)
    st["bytes_shipped"] = len(pkg.data)
    st["bytes_rebuilt"] = len(built)
    st["resized"] = info["resized"]
    st["identical"] = 1 if built == pkg.data else 0
    st["sha256"] = hashlib.sha256(built).hexdigest()[:16]
    st["written"] = written
    st["shipped"] = shipped
    return built, st


def verify(path, written, shipped):
    """Re-read the rebuilt file: every written script exact, every other payload the shipped bytes.

    The read-back is the writer's own reader, and the two halves are one test each: a script that does not come
    back means the layout put the payload somewhere the table does not name, and a payload that moved means the
    rebuild changed something it was not asked to change.
    """
    back = Package(path)
    back.read_names()
    back.read_imports()
    back.read_exports()
    problems = []
    for e in back.exports:
        pay = back.data[e["offset"]:e["offset"] + e["size"]]
        if e["index"] in written:
            status, script, *_rest = sd.locate(e, back.data)
            if status != "ok":
                problems.append("export %d does not locate after the rebuild (%s)" % (e["index"], status))
            elif script != written[e["index"]]:
                problems.append("export %d reads back %d bytes, wrote %d"
                                % (e["index"], len(script or b""), len(written[e["index"]])))
        elif e["index"] in shipped and pay != shipped[e["index"]]:
            problems.append("export %d changed but was carried" % e["index"])
    return problems


def package_paths(args):
    if args.package:
        return [args.package]
    if args.dump:
        return [os.path.join(args.dump, f) for f in sorted(os.listdir(args.dump)) if f.lower().endswith(".u")]
    return []


def run(args):
    bodies, conflicts, counts = emit_bodies(args.emit_dir)
    if counts.get("bad-hex"):
        print("FAIL uscript-package: %d row(s) in the emitter's output are not hex" % counts["bad-hex"])
        return 1
    paths = package_paths(args)
    if not paths:
        print("FAIL uscript-package: --package or --dump is required")
        return 2
    shifts = {}
    for spec in args.shift or []:
        if "=" not in spec:
            print("FAIL uscript-package: --shift takes CLASS=TEXT")
            return 2
        cls, text = spec.split("=", 1)
        shifts[cls] = text.replace("\\n", "\n").replace("\\t", "\t")
    rows, bad = [], 0
    wrote = None
    if args.write:
        os.makedirs(args.write, exist_ok=True)
    for path in paths:
        built, st = rebuild_package(path, bodies, conflicts, shifts, args.refresh_pairs)
        row = {c: "" for c in COLUMNS}
        for c in ("functions", "emitted", "carried", "missing", "resized", "bytes_shipped", "bytes_rebuilt",
                  "identical", "sha256", "pairs_exact", "pairs_differ", "pairs_absent"):
            row[c] = st.get(c, 0)
        row["package"] = st.get("package", os.path.basename(path))
        if built is None:
            bad += 1
            row["identical"] = 0
            row["note"] = "; ".join(st.get("problems") or ["refused"])[:200]
            rows.append(row)
            print("FAIL uscript-package: %s -- %s" % (os.path.basename(path), row["note"]))
            continue
        target = os.path.join(args.write, os.path.basename(path)) if args.write else args.out
        with open(target, "wb") as fh:
            fh.write(built)
        problems = verify(target, st.get("written") or {}, st.get("shipped") or {})
        if problems:
            bad += 1
            row["note"] = "; ".join(problems[:3])[:200]
        rows.append(row)
        if st.get("pairs_shifted"):
            row["note"] = "pairs shifted %d (exact %d)" % (st["pairs_shifted"], st["pairs_moved_exactly"])
        print("%-18s functions %5d emitted %5d carried %4d resized %4d file %8d -> %8d %s%s"
              % (os.path.basename(path), st.get("functions", 0), st.get("emitted", 0), st.get("carried", 0),
                 st.get("resized", 0), st.get("bytes_shipped", 0), st.get("bytes_rebuilt", 0),
                 "identical" if st.get("identical") else "differs",
                 ("  pairs %d exact / %d differ / %d absent" % (st.get("pairs_exact", 0), st.get("pairs_differ", 0),
                                                                st.get("pairs_absent", 0)))
                 if st.get("pairs_exact") or st.get("pairs_differ") else ""))
        if st.get("pairs_shifted"):
            print("   pairs shifted: %d, moved by exactly the inserted length: %d, otherwise: %d"
                  % (st.get("pairs_shifted", 0), st.get("pairs_moved_exactly", 0), st.get("pairs_moved_oddly", 0)))
    if args.csv:
        write_csv(args.csv, rows)
    total = {c: sum(int(r[c] or 0) for r in rows if str(r[c]).isdigit()) for c in
             ("functions", "emitted", "carried", "missing", "resized", "pairs_exact", "pairs_differ",
              "pairs_absent")}
    print("total: %d package(s), %d Function payload(s), %d written from the emitter, %d carried, "
          "%d payload(s) changed length; %d identical, %d refused"
          % (len(rows), total["functions"], total["emitted"], total["carried"], total["resized"],
             sum(1 for r in rows if str(r["identical"]) == "1"), bad))
    return 1 if bad else 0


def write_csv(path, rows):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        for row in rows:
            w.writerow({c: row.get(c, "") for c in COLUMNS})


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def block(rows):
    def total(col):
        return sum(int(r[col]) for r in rows if str(r.get(col, "")).strip().isdigit())

    def num(value):
        return "{:,}".format(int(value)) if str(value).strip().isdigit() else str(value)
    lines = ["**%d of %d packages regenerated from emitted bodies are the shipped file, byte for byte.**"
             % (sum(1 for r in rows if str(r.get("identical")) == "1"), len(rows)),
             "",
             "%s `Function` payloads, **%s written from the emitter's output**, %s carried; the class-text pair the"
             " writer re-derives agrees with the shipped pair on **%s of %s** rows."
             % (num(total("functions")), num(total("emitted")), num(total("carried")), num(total("pairs_exact")),
                num(total("pairs_exact") + total("pairs_differ"))),
             ""]
    lines.append("| package | functions | from the emitter | carried | pair exact | pair differs "
                 "| payloads resized | file bytes | identical |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in sorted(rows, key=lambda r: r["package"]):
        lines.append("| `%s` | %s | %s | %s | %s | %s | %s | %s | %s |"
                     % (r["package"], num(r.get("functions", "")), num(r.get("emitted", "")),
                        num(r.get("carried", "")), num(r.get("pairs_exact", "")), num(r.get("pairs_differ", "")),
                        num(r.get("resized", "")), num(r.get("bytes_shipped", "")),
                        "yes" if str(r.get("identical")) == "1" else "**no**"))
    lines.append("")
    return "\n".join(lines)


def splice(text, new_block):
    # The end marker is searched for *after* this block's own start: the page carries more than one generated
    # block, and `find` from zero would splice over the first block's tail.
    a = text.find(MARKERS[0])
    if a < 0:
        return None
    b = text.find(MARKERS[1], a + len(MARKERS[0]))
    if b < 0:
        return None
    return text[:a + len(MARKERS[0])] + "\n\n" + new_block + text[b:]


def write_doc(path, rows):
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    new = splice(text, block(rows))
    if new is None:
        print("FAIL uscript-package: %s has no %s / %s markers" % (path, MARKERS[0], MARKERS[1]))
        return 1
    if new != text:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(new)
        print("wrote %s" % path)
    else:
        print("ok   uscript-package: %s already current" % path)
    return 0


def check_doc(path, rows):
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    new = splice(text, block(rows))
    if new is None:
        print("FAIL uscript-package: %s has no %s / %s markers" % (path, MARKERS[0], MARKERS[1]))
        return 1
    if new != text:
        print("FAIL uscript-package: %s is stale against inventory/package_emit.csv (re-run --write-doc)" % path)
        return 1
    print("ok   uscript-package: %s matches inventory/package_emit.csv" % path)
    return 0


def check(_args):
    """No dump: the artifact's own premise, then the multi-payload layout, then the doc block."""
    emit = os.path.join(ROOT, "inventory", "uscript_emit.csv")
    if not os.path.exists(emit):
        print("FAIL uscript-package: inventory/uscript_emit.csv is missing")
        return 1
    seen = differ = 0
    with open(emit, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            ours, theirs = row.get("ours") or "", row.get("theirs") or ""
            if not (ours and theirs):
                continue
            seen += 1
            if ours != theirs:
                differ += 1
    if seen < 11000 or differ:
        print("FAIL uscript-package: the emitter's body differs from the shipped one on %d of %d rows"
              % (differ, seen))
        return 1
    print("ok   uscript-package: every artifact row's emitted body equals the shipped body (%d rows)" % seen)

    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "synth.u")
        pw.synthesize(path, [63, 40, 200])
        pkg = Package(path)
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        want = {}
        for e in pkg.exports:
            blob = pkg.data[e["offset"]:e["offset"] + e["size"]]
            want[e["index"]] = blob + (b"\x5a" * 2 if e["index"] == 0 else b"")
            if e["index"] == 2:
                want[e["index"]] = blob[:-5]
        built, info = pw.relayout_blobs(pkg, want)
        out = os.path.join(tmp, "synth-out.u")
        with open(out, "wb") as fh:
            fh.write(built)
        back = Package(out)
        back.read_names()
        back.read_imports()
        back.read_exports()
        for e in back.exports:
            got = back.data[e["offset"]:e["offset"] + e["size"]]
            if got != want[e["index"]]:
                print("FAIL uscript-package: the multi-payload layout lost export %d" % e["index"])
                return 1
        if info["resized"] != 2:
            print("FAIL uscript-package: %d payloads resized, two were given new lengths" % info["resized"])
            return 1
        print("ok   uscript-package: two of three payloads resized at once, every payload reads back")

        rows = [{"package": "Alpha.u", "functions": "3", "emitted": "3", "carried": "0", "resized": "0",
                 "bytes_shipped": "100", "identical": "1"},
                {"package": "Beta.u", "functions": "4", "emitted": "2", "carried": "2", "resized": "1",
                 "bytes_shipped": "90", "identical": "0"}]
        page = os.path.join(tmp, "page.md")
        with open(page, "w", encoding="utf-8") as fh:
            fh.write("# t\n\n%s\n\n%s\n" % MARKERS)
        if write_doc(page, rows) or check_doc(page, rows):
            print("FAIL uscript-package: the doc block does not round-trip")
            return 1
        if "**1 of 2 packages" not in open(page, encoding="utf-8").read():
            print("FAIL uscript-package: the doc block does not carry the identity count")
            return 1
        # ...and it must bite: a changed count has to make --check-doc fail. Its own FAIL line is the fixture's
        # point, so it is swallowed -- the gate reads the return code, not the text.
        rows[0]["identical"] = "0"
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            stale = check_doc(page, rows)
        if stale == 0:
            print("FAIL uscript-package: --check-doc passed on a page that disagrees with the rows")
            return 1
    print("ok   uscript-package: the doc block round-trips and goes stale when the rows move")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--package")
    ap.add_argument("--dump", help="a System directory: every .u in it")
    ap.add_argument("--emit-dir", help="an `uscript-emit.py -o` directory (reads uscript_emit.csv and res/residue.csv)")
    ap.add_argument("--write", help="directory to write the rebuilt packages into")
    ap.add_argument("-o", "--out")
    ap.add_argument("--csv", help="write the per-package artifact here")
    ap.add_argument("--refresh-pairs", action="store_true",
                    help="re-derive each Function's (line, character) pair from its class text")
    ap.add_argument("--shift", action="append", metavar="CLASS=TEXT",
                    help="prepend TEXT to CLASS's ScriptText and move its functions' pairs with it")
    ap.add_argument("--write-doc", metavar="PATH")
    ap.add_argument("--check-doc", metavar="PATH")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check(args)
    if args.write_doc or args.check_doc:
        path = args.write_doc or args.check_doc
        inv = args.csv or os.path.join(ROOT, "inventory", "package_emit.csv")
        if not os.path.exists(inv):
            print("FAIL uscript-package: %s is missing" % inv)
            return 1
        rows = read_csv(inv)
        return write_doc(path, rows) if args.write_doc else check_doc(path, rows)
    if not args.emit_dir:
        print("FAIL uscript-package: --emit-dir is required (the emitter's own output is the input)")
        return 2
    if args.package and not args.out and not args.write:
        print("FAIL uscript-package: --package needs -o (or --write)")
        return 2
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
