#!/usr/bin/env python3
"""Which UT2004 patch the engine was cut from, by what each patch added and removed (docs/ENGINE_LINEAGE.md, U76).

Two consecutive Windows patches differ by a few dozen strings in their DLLs and a few dozen names in their script
packages. An engine cut after a patch carries what that patch added and lacks what it removed; an engine cut before it
does the opposite. So every step between two patches votes on which side of it the image lies.

**strings**: wide strings of six or more characters that hold a four-letter word, from the `.rdata` and `.data` of the
eight engine DLLs, against the whole XBE. Other sections are skipped because relocation blocks decode as text.
**names**: the name table of each stock `.u`, against the name table of the game's package of the same name.

    lineage-build-bracket.py --xbe DUMP/default.xbe --system DUMP/System --patches DIR     # DIR/w<build>/UT2004-Patch
    lineage-build-bracket.py --check | --check-doc                                         # committed artifact

The artifact holds counts only. No string or package from a patch or from the game is written anywhere.
"""
import argparse
import csv
import os
import re
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "inventory", "lineage_build_bracket.csv")
DOC = os.path.join(ROOT, "docs", "ENGINE_LINEAGE.md")
MARK = ("<!-- generated:lineage-build-bracket -->", "<!-- /generated:lineage-build-bracket -->")
BUILDS = ("3204", "3236", "3270", "3323", "3339", "3355", "3369")
MODULES = ("Core", "Engine", "IpDrv", "Fire", "XInterface", "XGame", "UWeb", "Onslaught")
PACKAGES = ("Core", "Engine", "Fire", "Gameplay", "IpDrv", "UnrealEd", "Editor", "UWeb")
COLUMNS = ["from", "to", "evidence", "added", "added_in_game", "removed", "removed_in_game"]
WIDE = re.compile(rb"(?:[\x09\x0a\x0d\x20-\x7e]\x00){6,}")
WORD = re.compile(r"[A-Za-z]{4}")


def wide_strings(data):
    return {s for s in (m.group().decode("utf-16le") for m in WIDE.finditer(data)) if WORD.search(s)}


def data_sections(raw):
    pe = struct.unpack_from("<I", raw, 0x3C)[0]
    count, opt = struct.unpack_from("<H", raw, pe + 6)[0], struct.unpack_from("<H", raw, pe + 20)[0]
    for i in range(count):
        name, _vs, _va, size, off = struct.unpack_from("<8sIIII", raw, pe + 24 + opt + 40 * i)
        if name.rstrip(b"\0") in (b".rdata", b".data"):
            yield raw[off:off + size]


def package_names(raw):
    if raw[:4] != b"\xc1\x83\x2a\x9e":
        raise ValueError("not a package")
    count, o = struct.unpack_from("<II", raw, 12)
    out = set()
    for _ in range(count):
        b = raw[o]
        o += 1
        size, shift = b & 0x3F, 6
        while b & (0x40 if shift == 6 else 0x80):
            b = raw[o]
            o += 1
            size |= (b & 0x7F) << shift
            shift += 7
        out.add(raw[o:o + size].rstrip(b"\0").decode("latin-1").lower())
        o += size + 4
    return out


def read(path):
    with open(path, "rb") as fh:
        return fh.read()


def step(a, b, game):
    added, removed = b - a, a - b
    return {"added": len(added), "added_in_game": len(added & game),
            "removed": len(removed), "removed_in_game": len(removed & game)}


def generate(args):
    image = wide_strings(read(args.xbe)) | wide_strings(b"\0" + read(args.xbe))
    ours = {f.lower(): os.path.join(args.system, f) for f in os.listdir(args.system)}
    strings, names = {}, {}
    for v in BUILDS:
        d = os.path.join(args.patches, "w" + v, "UT2004-Patch", "System")
        files = {f.lower(): os.path.join(d, f) for f in os.listdir(d)}
        strings[v] = set()
        for m in MODULES:
            for block in data_sections(read(files[m.lower() + ".dll"])):
                strings[v] |= wide_strings(block)
        names[v] = {p: package_names(read(files[p.lower() + ".u"])) for p in PACKAGES if p.lower() + ".u" in files}
    game = {p: package_names(read(ours[p.lower() + ".u"])) for p in PACKAGES if p.lower() + ".u" in ours}
    rows = []
    for a, b in zip(BUILDS, BUILDS[1:]):
        rows.append(dict(step(strings[a], strings[b], image), evidence="strings", **{"from": a, "to": b}))
        shared = [p for p in PACKAGES if p in game and p in names[a] and p in names[b]]
        if shared:
            parts = [step(names[a][p], names[b][p], game[p]) for p in shared]
            rows.append(dict({k: sum(x[k] for x in parts) for k in parts[0]}, evidence="names",
                             **{"from": a, "to": b}))
        if args.show:
            print(a, b, "added, in image:", sorted(x for x in (strings[b] - strings[a]) & image))
            print("   removed, in image:", sorted(x for x in (strings[a] - strings[b]) & image)[:40])
            print("   names:", {p: sorted((names[b][p] - names[a][p]) & game[p]) for p in shared})
    with open(args.out, "w", newline="") as fh:
        w = csv.DictWriter(fh, COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def rows_of(path):
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def report(rows):
    out = ["| step | evidence | added | of them in the game | removed | of them still in the game |",
           "|---|---|---:|---:|---:|---:|"]
    out += ["| %s -> %s | %s | %s | **%s** | %s | %s |" % tuple(
        r[c] for c in ("from", "to", "evidence", "added", "added_in_game", "removed", "removed_in_game")) for r in rows]
    return "\n".join(out)


def doc_block(path, text=None):
    with open(path, encoding="utf-8") as fh:
        page = fh.read()
    head, rest = page.split(MARK[0], 1)
    body, tail = rest.split(MARK[1], 1)
    if text is not None:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("%s%s\n%s\n%s%s" % (head, MARK[0], text, MARK[1], tail))
    return body.strip()


def check(args):
    bad = []
    if step({"a", "b"}, {"b", "c", "d"}, {"a", "c"}) != {"added": 2, "added_in_game": 1, "removed": 1,
                                                        "removed_in_game": 1}:
        bad.append("a step is counted wrong")
    if wide_strings("Hello there\0".encode("utf-16le") + b">\0<\0>\0<\0>\0<\0>\0") != {"Hello there"}:
        bad.append("the string filter is wrong")
    raw = b"\xc1\x83\x2a\x9e" + struct.pack("<HHIII", 128, 29, 0, 2, 20) + b"\x05Abcd\0" + b"\0" * 4
    raw += b"\x42\x01" + b"x" * 65 + b"\0" + b"\0" * 4
    if package_names(raw) != {"abcd", "x" * 65}:
        bad.append("a name table is read wrong")
    rows = rows_of(args.out)
    if [(r["from"], r["to"]) for r in rows if r["evidence"] == "strings"] != list(zip(BUILDS, BUILDS[1:])):
        bad.append("a step is missing")
    for r in rows:
        if int(r["added_in_game"]) > int(r["added"]) or int(r["removed_in_game"]) > int(r["removed"]):
            bad.append("%s -> %s counts more in the game than there are" % (r["from"], r["to"]))
    print("FAIL lineage-build-bracket: " + "; ".join(bad) if bad else
          "ok   lineage-build-bracket: %d steps over %d builds; synthetic cases pass" % (len(rows), len(BUILDS)))
    return bool(bad)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--xbe")
    ap.add_argument("--system", help="the game's System folder")
    ap.add_argument("--patches", help="folder holding w<build>/UT2004-Patch for every build")
    ap.add_argument("--show", action="store_true", help="print the matches to the terminal only")
    ap.add_argument("-o", "--out", default=OUT)
    ap.add_argument("--write-doc", nargs="?", const=DOC)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--check-doc", nargs="?", const=DOC)
    args = ap.parse_args()
    if args.check:
        return check(args)
    if args.check_doc:
        ok = doc_block(args.check_doc) == report(rows_of(args.out))
        print("ok   lineage-build-bracket: the page matches the artifact" if ok else
              "FAIL lineage-build-bracket: %s is stale" % os.path.relpath(args.check_doc, ROOT))
        return not ok
    if not (args.xbe and args.system and args.patches):
        ap.error("--xbe, --system and --patches are required to generate")
    generate(args)
    if args.write_doc:
        doc_block(args.write_doc, report(rows_of(args.out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
