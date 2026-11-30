#!/usr/bin/env python3
"""Every class a shipped `defaultproperties` block names (PLAN 5.6, cut-content evidence).

`inventory/class_reach.csv` asks, for each of the 2,319 classes, whether anything in the dump is built out of
it, from seven committed artifacts. One channel it cannot see is a **default property value**: a pawn's
`InventoryClasses`, a projectile's `ExplosionEmitter`, a squad's `SquadMemberClass` are class literals that a
map's content never spells, so a class the seven artifacts call invisible can still be instantiated every time
a reached class is spawned.

This tool reads those values out of the same blocks `tools/defaults-emit.py` renders, by importing that tool's
own locator, guard and value decoder rather than re-deriving any of them: the sweep is the one that decides
which block is a class's block (`--sweep`'s `clean` rows), and it is monkey-patched here only to observe the
references it resolves. So the population is exactly the emitted one and a class this tool cannot name is one
the renderer could not render either.

    python3 tools/defaults-refs.py DUMP/System -o inventory     # writes inventory/defaults_refs.csv
    python3 tools/defaults-refs.py --check                      # no dump: reconcile the committed CSV

The CSV is a class-to-class reference graph, aggregated: `source_package,source_class,scope,kind,
target_package,target_class,refs`. No property value and no object name is written -- a target is the *class*
the value names, which is a name the tree already carries in `inventory/classes.csv`.

`scope` is `block` for a value in the class's own block and `subobject` for one inside a `Begin Object` block
(the value belongs to that subobject's defaults, but it is still this class's default state).
`kind` is `class-literal` for a `Class`-typed property whose value is `class'X'` (the strongest evidence: the
class is named as a class), and `object` for an `Object`-typed value, where the class reached is the *value's*
class (a `Texture'..'` names `Texture`).
"""
import argparse
import collections
import csv
import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COLUMNS = ["source_package", "source_class", "scope", "kind", "target_package", "target_class", "refs"]


def load(name, filename):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), filename)
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def rows_of(name, outdir="inventory"):
    path = os.path.join(ROOT, outdir, name)
    if not os.path.isfile(path):
        return []
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def name_of(pkg):
    """defaults-emit's sweep names a package from the filename it opened; `pkg` keeps that path."""
    base = os.path.basename(getattr(pkg, "path", "") or "")
    return base[:-2] if base.lower().endswith(".u") else base


def build(system_dir):
    mod = load("defaults_emit", "defaults-emit.py")
    graph = collections.Counter()
    state = {"src": None, "subobject": 0}
    orig_ref, orig_class, orig_sub = mod.render_ref, mod.render_class, mod.render_subobject

    def render_ref(pkg, ref, meta):
        text = orig_ref(pkg, ref, meta)
        if not text or text == "None" or state["src"] is None:
            return text
        got = mod.ref_name(pkg, ref)
        if not got:
            return text
        cls, package, name = got
        scope = "subobject" if state["subobject"] else "block"
        if meta and meta[0] == "UClassProperty":
            owner = mod.outer_package(pkg, ref) or package
            graph[(state["src"][0], state["src"][1], scope, "class-literal", owner or "", name)] += 1
        elif cls and cls != "?":
            graph[(state["src"][0], state["src"][1], scope, "object", "", cls)] += 1
        return text

    def render_class(pkg, cls, *a, **kw):
        state["src"] = (name_of(pkg), cls)
        try:
            return orig_class(pkg, cls, *a, **kw)
        finally:
            state["src"] = None

    def render_subobject(*a, **kw):
        state["subobject"] += 1
        try:
            return orig_sub(*a, **kw)
        finally:
            state["subobject"] -= 1

    mod.render_ref, mod.render_class, mod.render_subobject = render_ref, render_class, render_subobject
    mod.sweep(system_dir, None)
    return graph


def write(graph, outdir):
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, "defaults_refs.csv")
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(COLUMNS)
        for key in sorted(graph):
            w.writerow(list(key) + [graph[key]])
    print("wrote %s (%d rows, %d references)" % (path, len(graph), sum(graph.values())))
    return path


def check(outdir="inventory"):
    """Dump-free reconciliation: the artifact's sources are the sweep's clean blocks, and no package the
    emit census counts zero object values for has a row here. Both sides are committed CSVs, so a change to
    the block chooser or the value decoder makes this fail without the dump."""
    path = os.path.join(ROOT, outdir, "defaults_refs.csv")
    if not os.path.isfile(path):
        sys.exit("FAIL defaults-refs: %s is missing" % path)
    with open(path, newline="") as fh:
        got = list(csv.DictReader(fh))
    if not got:
        sys.exit("FAIL defaults-refs: %s is empty" % path)
    keys = [(r["source_package"], r["source_class"], r["scope"], r["kind"], r["target_package"],
             r["target_class"]) for r in got]
    if keys != sorted(set(keys)):
        sys.exit("FAIL defaults-refs: %s rows are unsorted or duplicated" % path)
    clean = {(r["package"], r["class"]) for r in rows_of("class_defaults_emit_classes.csv", outdir)
             if r["status"] == "clean"}
    stray = sorted({(r["source_package"], r["source_class"]) for r in got} - clean)
    if stray:
        sys.exit("FAIL defaults-refs: %d source class(es) are not a clean block in "
                 "class_defaults_emit_classes.csv: %s" % (len(stray), ", ".join("%s.%s" % s for s in stray[:5])))
    no_objects = {r["package"] for r in rows_of("class_defaults_emit.csv", outdir) if r.get("objects") == "0"}
    bad = sorted({r["source_package"] for r in got} & no_objects)
    if bad:
        sys.exit("FAIL defaults-refs: %s carries rows but class_defaults_emit.csv counts 0 object values"
                 % ", ".join(bad))
    print("ok   defaults-refs: %d rows over %d source classes reconcile with the emit census"
          % (len(got), len({(r["source_package"], r["source_class"]) for r in got})))
    return 0


def summarise(graph):
    kinds = collections.Counter(k[3] for k in graph)
    scopes = collections.Counter(k[2] for k in graph)
    literals = collections.Counter()
    for key, n in graph.items():
        if key[3] == "class-literal":
            literals[key[5]] += n
    print("%d rows: %s; scope %s" % (len(graph), dict(kinds), dict(scopes)))
    print("%d distinct classes named as a class literal, %d named as an object type"
          % (len(literals), len({k[5] for k in graph if k[3] == "object"})))
    print("top class literals: %s" % ", ".join("%s %d" % kv for kv in literals.most_common(10)))
    return graph


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("system_dir", nargs="?", help="the dump's System directory (needs the dump)")
    ap.add_argument("-o", "--out", default="inventory")
    ap.add_argument("--check", action="store_true", help="reconcile the committed CSV without the dump")
    args = ap.parse_args()
    if args.check:
        return check(args.out)
    if not args.system_dir:
        ap.error("a System directory is required to write the artifact (--check needs none)")
    graph = build(args.system_dir)
    write(graph, args.out)
    summarise(graph)
    return 0


if __name__ == "__main__":
    sys.exit(main())
