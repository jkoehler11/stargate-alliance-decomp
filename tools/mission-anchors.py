#!/usr/bin/env python3
"""Resolve every class/state anchor named in the PLAN 7.4x mission matrix.

The matrix in docs/REGRESSION.md names a class (and often a function or property)
for each mission-level acceptance row.  This tool turns those anchors into rows of
inventory/mission_anchors.csv and checks them against the committed inventory, so a
typo or a renamed class cannot hide in the matrix.  It is a static check, not the
7.4y behaviour driver: the observable rows still need a runtime.

No dump or package tree is read: the classes, properties, functions and natives
come from inventory/classes.csv, class_properties.csv, uscript_signatures.csv and
natives.csv.  --check is dump-free and read-only.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

MATRIX_HEADING = "## Mission-level acceptance matrix"
ROW_PREFIX = "| M-"
TOKEN = re.compile(r"`([^`]+)`")


def matrix_rows(path: Path):
    text = path.read_text(encoding="utf-8")
    if MATRIX_HEADING not in text:
        raise SystemExit("mission matrix heading not found in %s" % path)
    section = text.split(MATRIX_HEADING, 1)[1]
    section = section.split("\n## ", 1)[0]
    rows = []
    for line in section.splitlines():
        if not line.startswith(ROW_PREFIX):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 3:
            continue
        rid, map_name, anchor = cells[0], cells[1], cells[2]
        for token in TOKEN.findall(anchor):
            rows.append((rid, map_name, token))
    return rows


class Inventory:
    def __init__(self, root: Path):
        self.classes: dict[str, list[tuple[str, str]]] = {}
        self.props: dict[tuple[str, str, str], str] = {}
        self.funcs: dict[tuple[str, str, str], str] = {}
        self._load_classes(root / "classes.csv")
        self._load_props(root / "class_properties.csv")
        self._load_funcs(root / "uscript_signatures.csv")
        self._load_natives(root / "natives.csv")

    def _load_classes(self, path: Path):
        with path.open(newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                self.classes.setdefault(r["class"].lower(), []).append(
                    (r["package"], r["class"])
                )

    def _load_props(self, path: Path):
        with path.open(newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                self.props[(r["package"].lower(), r["class"].lower(), r["property"].lower())] = "property"

    def _load_funcs(self, path: Path):
        with path.open(newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                pkg = r["file"].split("/", 1)[0] if "/" in r["file"] else ""
                self.funcs[(pkg.lower(), r["class"].lower(), r["function"].lower())] = "function"

    def _load_natives(self, path: Path):
        with path.open(newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                self.funcs[(r["package"].lower(), r["class"].lower(), r["function"].lower())] = "native"

    def member(self, pkg: str, cls: str, name: str):
        key = (pkg.lower(), cls.lower(), name.lower())
        if key in self.props:
            return self.props[key]
        if key in self.funcs:
            return self.funcs[key]
        return None

    def class_candidates(self, name: str, package: str | None = None):
        if package:
            return [(p, c) for p, c in self.classes.get(name.lower(), []) if p.lower() == package.lower()]
        return list(self.classes.get(name.lower(), []))

    def resolve_class(self, name: str, package: str | None = None):
        cands = self.class_candidates(name, package)
        if len(cands) == 1:
            return cands[0], "ok"
        if len(cands) > 1:
            # A member on exactly one candidate disambiguates a bare class.member.
            return None, "ambiguous"
        return None, "missing"

    def resolve_token(self, token: str):
        parts = token.split(".")
        if len(parts) == 1:
            got, status = self.resolve_class(parts[0])
            if got:
                return got[0], got[1], "", "class", status
            return "", "", "", "", status
        if len(parts) == 3:
            pkg, cls, member = parts
            got, status = self.resolve_class(cls, pkg)
            if not got:
                return pkg, cls, member, "", status
            kind = self.member(got[0], got[1], member)
            return got[0], got[1], member, kind or "", "ok" if kind else "member-missing"
        # Two parts: class.member first, then package.class.
        a, b = parts
        cands = self.class_candidates(a)
        if len(cands) == 1:
            kind = self.member(cands[0][0], cands[0][1], b)
            if kind:
                return cands[0][0], cands[0][1], b, kind, "ok"
            got, status = self.resolve_class(b, a)
            if got:
                return got[0], got[1], "", "class", status
            return cands[0][0], cands[0][1], b, "", "member-missing"
        if len(cands) > 1:
            hits = [(p, c) for p, c in cands if self.member(p, c, b)]
            if len(hits) == 1:
                return hits[0][0], hits[0][1], b, self.member(hits[0][0], hits[0][1], b), "ok"
            got, status = self.resolve_class(b, a)
            if got:
                return got[0], got[1], "", "class", status
            return "", "", "", "", "ambiguous"
        got, status = self.resolve_class(b, a)
        if got:
            return got[0], got[1], "", "class", status
        return "", "", "", "", status


def build(root: Path, matrix: Path):
    inv = Inventory(root / "inventory")
    out = []
    seen = set()
    for rid, map_name, token in matrix_rows(matrix):
        key = (rid, token)
        if key in seen:
            continue
        seen.add(key)
        pkg, cls, member, kind, status = inv.resolve_token(token)
        out.append(
            {
                "row": rid,
                "map": map_name,
                "anchor": token,
                "package": pkg,
                "class": cls,
                "member": member,
                "kind": kind,
                "status": status,
            }
        )
    out.sort(key=lambda r: (r["row"], r["anchor"].lower()))
    return out


def write(rows, out_path: Path):
    fields = ["row", "map", "anchor", "package", "class", "member", "kind", "status"]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def check(root: Path, matrix: Path, out_path: Path):
    rows = build(root, matrix)
    if not out_path.exists():
        raise SystemExit("missing %s; run with --write" % out_path)
    with out_path.open(newline="", encoding="utf-8") as fh:
        have = {(r["row"], r["anchor"]): r for r in csv.DictReader(fh)}
    errors = []
    expected = {(r["row"], r["anchor"]) for r in rows}
    for r in rows:
        got = have.get((r["row"], r["anchor"]))
        if not got:
            errors.append("%s %s: not in %s" % (r["row"], r["anchor"], out_path))
        elif got.get("status") != "ok":
            errors.append("%s %s: status %s" % (r["row"], r["anchor"], got.get("status")))
        elif got.get("class", "").lower() != r["class"].lower():
            errors.append("%s %s: artifact resolves to %s, tool resolves to %s" % (
                r["row"], r["anchor"], got.get("class"), r["class"]))
    # Both directions: an anchor the matrix dropped, or a row the CSV still carries, is drift too.
    for key in sorted(set(have) - expected):
        errors.append("%s %s: in %s but no longer in the matrix" % (key[0], key[1], out_path))
    if errors:
        for e in errors:
            print("FAIL", e, file=sys.stderr)
        return 1
    unresolved = sum(1 for r in rows if r["status"] != "ok")
    print("ok mission-anchors: %d rows, %d anchors, %d unresolved" % (
        len({r["row"] for r in rows}), len(rows), unresolved))
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--matrix", default="docs/REGRESSION.md")
    p.add_argument("--inventory", default="inventory")
    p.add_argument("--out", default="inventory/mission_anchors.csv")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--write", action="store_true", help="write the anchor CSV")
    g.add_argument("--check", action="store_true", help="check the matrix against the CSV")
    a = p.parse_args(argv)
    root = Path(a.inventory).resolve().parent
    matrix = Path(a.matrix)
    out_path = Path(a.out)
    if a.check:
        return check(root, matrix, out_path)
    rows = build(root, matrix)
    write(rows, out_path)
    unresolved = [r for r in rows if r["status"] != "ok"]
    print("wrote %s: %d rows, %d anchors, %d unresolved" % (
        out_path, len({r["row"] for r in rows}), len(rows), len(unresolved)))
    for r in unresolved:
        print("  %s %s -> %s" % (r["row"], r["anchor"], r["status"]), file=sys.stderr)
    return 1 if unresolved else 0


if __name__ == "__main__":
    raise SystemExit(main())
