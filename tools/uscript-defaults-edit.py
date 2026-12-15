#!/usr/bin/env python3
"""An edited `defaultproperties` whose compiled stream changes length: written, re-laid and read back.

`tools/uscript-defaults.py` reproduces every located defaults block on the shipped tree, so the stream writer is
scored on identity. What a compile loop does is *edit* a default, and the two string shapes change the stream's
length: a longer string grows the `Str` tag's size class, a shorter one shrinks it, and the `Class` export payload
carrying the stream has to grow or shrink with it while every other payload in the package stays the shipped bytes.
This is the round trip for that case -- text edit, stream compile, splice by `tools/uscript-package.py
--defaults-dir`, then the written package read back through the package reader and the defaults locator. A fifth
row edits a property the class declares and its block never spelled (`StargateMenus.SaveGamePanel.bIsSave`): the
rendered block is the shipped tag stream, so the edit adds the line, at its declaration rank (the new tag is the
block's **second**, after the class's own `SavedGames` and ahead of the inherited `bTabStop`/`StyleName`, +4
bytes; the first version appended it last). A sixth row edits a class whose payload carries no defaults block at all
(`UWindow.UWindowList.CompareCount`): the compiled block is **appended** at the record's end and the class payload
grows by its length. A seventh names one fixed-array element line
(`StargateVehicles.AlkeshBomber.KParams0.KInertiaTensor(3)`), the shape `apply_edit` used to refuse
`edit-property-absent`.

    python3 tools/uscript-defaults-edit.py --dump SYSTEM --tree MERGED_TREE --write $WORK/defaults-edit -o inventory
    python3 tools/uscript-defaults-edit.py --check

`--tree` is the merged source tree (`defaults-emit.py --merge`), because the block the edit rewrites is the
rendered `defaultproperties` text. `--emit-dir` can be given; otherwise the emitter is run for each package the
table edits (`--only PKG.u`) into a temporary directory. `--write` holds the per-edit scratch and the written
package. `--check` reads the committed artifact and its own readback predicate on synthetic bytes -- no dump, no
writes.
"""

import argparse
import csv
import hashlib
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.environ.get("SG1_ROOT") or (os.getcwd() if os.path.exists(os.path.join(os.getcwd(), "tools", "ue2pkg.py"))
                                      else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))

COLUMNS = ["package", "class", "subobject", "property", "value", "stream_shipped", "stream_compiled",
           "delta", "file_shipped", "file_rebuilt", "payloads_differ", "block_matches", "block_at_end",
           "others_identical", "sha256", "note"]

# The edits: one string that grows the stream, one that shrinks it, and one that changes a value at the same
# length. `IpDrv.MasterServerUplink` is the smallest class with a `Str` default (`MSUPropText`), so an emitter
# run for its package is ~10 s and the whole table is a few seconds.
EDITS = [
    {"package": "IpDrv", "class": "MasterServerUplink", "property": "MSUPropText",
     "value": '"Advertise Server X"', "note": "a longer string"},
    {"package": "IpDrv", "class": "MasterServerUplink", "property": "MSUPropText",
     "value": '"Advertise"', "note": "a shorter string"},
    {"package": "IpDrv", "class": "MasterServerUplink", "property": "CachePlayerCount",
     "value": "1", "note": "same length, new value"},
    {"package": "StargateMenus", "class": "InGameMenu", "subobject": "cExitBN", "property": "Caption",
     "value": '"Return to Main Menu X"', "note": "a subobject string, +2 bytes"},
    {"package": "StargateMenus", "class": "SaveGamePanel", "property": "bIsSave",
     "value": "True", "note": "a property the block did not spell: the line is added, +4 bytes"},
    {"package": "UWindow", "class": "UWindowList", "property": "CompareCount",
     "value": "3", "note": "a class whose payload carries no defaults block: the first block is appended"},
    {"package": "StargateVehicles", "class": "AlkeshBomber", "subobject": "KParams0",
     "property": "KInertiaTensor(3)", "value": "5.5", "note": "a fixed-array element line, same length"},
]


def _module(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "tools", filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def block_matches(payload, start, stream):
    """The written class payload carries `stream` at `start` as its whole tail -- the readback predicate."""
    if start < 0 or len(payload) < start + len(stream):
        return False
    return payload[start:start + len(stream)] == stream


def run(cmd):
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    return proc.returncode, proc.stdout.strip()


def one_edit(edit, system, tree, write, emit_dir, de, ue2pkg, emit_cache=None):
    """Compile one edit's stream, write its package, read it back: a row plus a problem string."""
    pname = edit["package"]
    cls = edit["class"]
    subobject = edit.get("subobject") or ""
    work = os.path.join(write, "%s-%s-%s" % (pname, subobject or cls, edit["property"]))
    shutil.rmtree(work, ignore_errors=True)
    streams = os.path.join(work, "streams")
    emitted = os.path.join(work, "emit")
    rebuilt = os.path.join(work, "rebuilt")
    os.makedirs(work)
    spec = ("%s.%s.%s.%s=%s" % (pname, cls, subobject, edit["property"], edit["value"]) if subobject
            else "%s.%s.%s=%s" % (pname, cls, edit["property"], edit["value"]))
    rc, out = run([sys.executable, os.path.join(ROOT, "tools", "uscript-defaults.py"), system, "--tree", tree,
                   "--edit", spec, "--write-dir", streams, "-o", os.path.join(work, "csv")])
    if rc != 0:
        return None, "uscript-defaults exited %d: %s" % (rc, out[-200:])
    if subobject:
        man = os.path.join(streams, "subobjects.csv")
        if not os.path.isfile(man):
            return None, "no subobjects.csv in the stream directory"
        with open(man, newline="") as fh:
            rows = list(csv.DictReader(fh))
        if (len(rows) != 1 or rows[0]["class"].lower() != cls.lower()
                or rows[0]["subobject"].lower() != subobject.lower()):
            return None, "the subobject manifest names %d row(s), not just %s.%s" % (len(rows), cls, subobject)
        srow = rows[0]
        if os.path.getsize(os.path.join(streams, "manifest.csv")) and \
                len(list(csv.DictReader(open(os.path.join(streams, "manifest.csv"), newline="")))) != 0:
            return None, "the class manifest has a row on a subobject-only edit"
    else:
        man = os.path.join(streams, "manifest.csv")
        if not os.path.isfile(man):
            return None, "no manifest.csv in the stream directory"
        with open(man, newline="") as fh:
            rows = list(csv.DictReader(fh))
        if len(rows) != 1 or rows[0]["class"].lower() != cls.lower():
            return None, "the manifest names %d class(es), not just %s" % (len(rows), cls)
        srow = rows[0]
    with open(os.path.join(streams, srow["stream"]), "rb") as fh:
        stream = fh.read()
    if len(stream) != int(srow["length"]):
        return None, "the stream file is %d bytes, the manifest says %s" % (len(stream), srow["length"])
    if emit_dir:
        emit = emit_dir
    else:
        emit_cache = emit_cache if emit_cache is not None else {}
        emit = emit_cache.get(pname)
        if emit is None:
            emit = os.path.join(write, "_emit-" + pname)
            os.makedirs(emit, exist_ok=True)
            rc, out = run([sys.executable, os.path.join(ROOT, "tools", "uscript-emit.py"), "--tree", tree,
                           "--dump", system, "--only", pname + ".u", "-o", emit,
                           "--residue-out", os.path.join(emit, "res")])
            if rc != 0:
                return None, "uscript-emit exited %d: %s" % (rc, out[-200:])
            emit_cache[pname] = emit
    src = os.path.join(system, pname + ".u")
    rc, out = run([sys.executable, os.path.join(ROOT, "tools", "uscript-package.py"), "--package", src,
                   "--emit-dir", emit, "--defaults-dir", streams, "--write", rebuilt,
                   "--csv", os.path.join(work, "pkg.csv")])
    if rc != 0:
        return None, "uscript-package exited %d: %s" % (rc, out[-300:])
    if "refused" not in out or ", 0 refused" not in out:
        return None, "uscript-package's own total did not read 0 refused: %s" % out[-200:].replace("\n", " / ")
    built_path = os.path.join(rebuilt, pname + ".u")
    if not os.path.isfile(built_path):
        return None, "no %s written" % os.path.basename(built_path)

    a, b = ue2pkg.Package(src), ue2pkg.Package(built_path)
    for p in (a, b):
        p.read_names(); p.read_imports(); p.read_exports()
    if len(a.exports) != len(b.exports) or a.name_count != b.name_count:
        return None, "the tables moved: %d/%d exports, %d/%d names" % (
            len(a.exports), len(b.exports), a.name_count, b.name_count)
    differ = 0
    for ea, eb in zip(a.exports, b.exports):
        pa = a.data[ea["offset"]:ea["offset"] + ea["size"]]
        pb = b.data[eb["offset"]:eb["offset"] + eb["size"]]
        if pa != pb:
            differ += 1
    if differ != 1:
        return None, "%d payloads differ, expected one" % differ
    supers = de.cd.super_map()
    declared = de.cd.declared_properties()
    if subobject:
        ce = next(e for e in b.exports if b.class_name_of(e) == "Class"
                  and b.name(e["name"]).lower() == cls.lower())
        eb = next(e for e in b.exports if b.name(e["name"]).lower() == subobject.lower()
                  and e.get("outer") == ce["index"] + 1)
        got, why = de.block_for_export(b, eb, b.class_name_of(eb), supers, declared)
        if got is None:
            return None, "the edited subobject's property block did not locate in the written payload (%s)" % why
        _props, start, _clean = got
        payload = b.data[eb["offset"]:eb["offset"] + eb["size"]]
    else:
        res = de.block_of(b, cls, supers, declared)
        if not res or res[0] is None:
            return None, "the edited class's defaults block did not locate in the written payload"
        _props, start, _trailer = res[0]
        eb = next(e for e in b.exports if b.class_name_of(e) == "Class"
                  and b.name(e["name"]).lower() == cls.lower())
        payload = b.data[eb["offset"]:eb["offset"] + eb["size"]]
    row = {
        "package": pname + ".u", "class": cls, "subobject": subobject,
        "property": edit["property"], "value": edit["value"],
        "stream_shipped": srow["shipped_length"], "stream_compiled": str(len(stream)),
        "delta": str(len(stream) - int(srow["shipped_length"])),
        "file_shipped": str(len(a.data)), "file_rebuilt": str(len(b.data)),
        "payloads_differ": str(differ),
        "block_matches": "1" if block_matches(payload, start, stream) else "0",
        "block_at_end": "1" if start + len(stream) == len(payload) else "0",
        "others_identical": "1",
        "sha256": hashlib.sha256(b.data).hexdigest()[:16],
        "note": edit["note"],
    }
    if row["block_matches"] != "1":
        return None, "the block at %d is not the compiled stream" % start
    if int(row["file_rebuilt"]) - int(row["file_shipped"]) != int(row["delta"]):
        return None, "the file moved %d bytes, the stream %d" % (
            int(row["file_rebuilt"]) - int(row["file_shipped"]), int(row["delta"]))
    return row, ""


def measure(system, tree, write, emit_dir):
    de = _module("defaults_emit", "defaults-emit.py")
    import ue2pkg
    rows, problems = [], []
    emit_cache = {}
    for edit in EDITS:
        row, why = one_edit(edit, system, tree, write, emit_dir, de, ue2pkg, emit_cache)
        if row is None:
            problems.append("%s.%s.%s: %s" % (edit["package"], edit["class"], edit["property"], why))
        else:
            rows.append(row)
    return rows, problems


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def check(_args):
    """Dump-free: the readback predicate must discriminate, and the committed artifact must hold its own shape."""
    payload = b"\x10\x20" + b"\xaa\xbb\xcc"
    if not block_matches(payload, 2, b"\xaa\xbb\xcc"):
        print("FAIL uscript-defaults-edit: block_matches refuses a matching tail")
        return 1
    if block_matches(payload, 2, b"\xaa\xcc") or block_matches(payload, 9, b"\xaa"):
        print("FAIL uscript-defaults-edit: block_matches accepts a wrong or out-of-range stream")
        return 1
    artifact = os.path.join(ROOT, "inventory", "package_defaults_edit.csv")
    if not os.path.exists(artifact):
        print("FAIL uscript-defaults-edit: no artifact at %s" % artifact)
        return 1
    with open(artifact, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    if not rows or list(rows[0].keys()) != COLUMNS:
        print("FAIL uscript-defaults-edit: the artifact's columns are %r" % (list(rows[0].keys()) if rows else None,))
        return 1
    if len(rows) != len(EDITS):
        print("FAIL uscript-defaults-edit: %d artifact row(s), the table has %d edits" % (len(rows), len(EDITS)))
        return 1
    for r, e in zip(rows, EDITS):
        want = "%s.%s.%s.%s" % (e["package"] + ".u", e["class"], e.get("subobject") or "", e["property"])
        got = "%s.%s.%s.%s" % (r["package"], r["class"], r.get("subobject") or "", r["property"])
        if got != want:
            print("FAIL uscript-defaults-edit: artifact row %s is not the table's %s" % (got, want))
            return 1
        if int(r["stream_compiled"]) - int(r["stream_shipped"]) != int(r["delta"]):
            print("FAIL uscript-defaults-edit: %s's delta %s is not the stream lengths' difference"
                  % (r["class"], r["delta"]))
            return 1
        if int(r["file_rebuilt"]) - int(r["file_shipped"]) != int(r["delta"]):
            print("FAIL uscript-defaults-edit: %s's file moved %s bytes for a %s-byte stream"
                  % (r["class"], int(r["file_rebuilt"]) - int(r["file_shipped"]), r["delta"]))
            return 1
        if r["block_matches"] != "1" or r["payloads_differ"] != "1" or int(r["block_at_end"]) != 1:
            print("FAIL uscript-defaults-edit: %s does not read back as its own stream in one payload" % r["class"])
            return 1
    deltas = sorted(int(r["delta"]) for r in rows)
    if not (deltas[0] < 0 and deltas[-1] > 0 and 0 in deltas):
        print("FAIL uscript-defaults-edit: the table no longer covers grow, shrink and same-length: %r" % deltas)
        return 1
    print("ok   uscript-defaults-edit: %d edited-default rows (grow %+d, shrink %+d, same %+d) read back"
          % (len(rows), deltas[-1], deltas[0], 0))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dump", help="a System directory")
    ap.add_argument("--tree", help="the merged source tree (defaults-emit.py --merge)")
    ap.add_argument("--emit-dir", help="an `uscript-emit.py -o` directory; default: run it per package")
    ap.add_argument("--write", help="scratch directory for the streams and the written package")
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "inventory"))
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check(args)
    if not (args.dump and args.tree and args.write):
        print("FAIL uscript-defaults-edit: --dump, --tree and --write are required")
        return 2
    if not os.path.isdir(args.dump) or not os.path.isdir(args.tree):
        print("FAIL uscript-defaults-edit: --dump and --tree must be directories")
        return 2
    if args.emit_dir and not os.path.isdir(args.emit_dir):
        print("FAIL uscript-defaults-edit: --emit-dir %s is not a directory" % args.emit_dir)
        return 2
    rows, problems = measure(args.dump, args.tree, args.write, args.emit_dir)
    if problems:
        for p in problems:
            print("FAIL uscript-defaults-edit: " + p)
        return 1
    os.makedirs(args.out, exist_ok=True)
    path = os.path.join(args.out, "package_defaults_edit.csv")
    write_csv(path, rows)
    print("%-14s %-18s %-16s %6s %6s %6s %4s %6s %6s" % (
        "class", "property", "value", "ship", "comp", "delta", "pl", "file", "file'"))
    for r in rows:
        print("%-14s %-18s %-16s %6s %6s %6s %4s %6s %6s" % (
            r["class"], r["property"], r["value"][:16], r["stream_shipped"], r["stream_compiled"], r["delta"],
            r["payloads_differ"], r["file_shipped"], r["file_rebuilt"]))
    print("wrote " + path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
