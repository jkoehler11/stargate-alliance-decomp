#!/usr/bin/env python3
"""What Perception changed in the engine's scripts, function body by function body (PLAN 4.8, docs/systems/FORK_BODIES.md).

`tools/stock-decl-diff.py` compares declared names, and its baselines are later than the engine drop. This tool compares
the bodies, and its baseline is UT2004 3236, the build the engine was cut from (docs/ENGINE_LINEAGE.md section 3).

A class text is lexed, comments and the branches this build did not compile are dropped, and the rest is lower-cased
and split into units: functions (per state), state headers, state code, and the other class-level statements. Two units
are the same when their tokens are. So a change of spacing, case or comment is not a change.

Every other stock build given is a control and a second opinion. `fit` counts how much of the game's text each build
reproduces, which tests the choice of baseline. A function that differs from the baseline but has the body of another
stock build is `other stock`, not Perception's. On a `removed` row, `equals` names the builds that lack the function too.

`GUI` has its own baseline. Its classes fit UE2 Runtime 2226 better than any UT2004 build, where they live in `XInterface`.

    stock-body-diff.py --dump DUMP/System --build 3236=DIR --build 126=DIR [--build LABEL=DIR ...] -o inventory --write-doc
    stock-body-diff.py --check | --check-doc             # committed artifacts, no trees

The artifacts hold names, counts and ratios. No script text is written.
"""
import argparse
import collections
import csv
import difflib
import glob
import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import ue2pkg  # noqa: E402

_spec = importlib.util.spec_from_file_location("uscript_decls", os.path.join(ROOT, "tools", "uscript-decls.py"))
decls = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(decls)

DOC = os.path.join(ROOT, "docs", "systems", "FORK_BODIES.md")
MARK = ("<!-- generated:stock-body-diff -->", "<!-- /generated:stock-body-diff -->")
ENGINE = ("core", "editor", "engine", "fire", "gameplay", "ipdrv", "unrealed")
BASE = {"engine": "3236", "gui": "126"}
ALIAS = {"gui": ("gui", "xinterface")}
VERBS = ("function", "event", "delegate", "operator", "preoperator", "postoperator")
FUNCTION_VERDICTS = ("same", "other stock", "changed", "added", "removed")
CLASS_FIELDS = ["package", "class", "base", "verdict"] + ["functions_" + v.replace(" ", "_") for v in FUNCTION_VERDICTS] \
    + ["other_same", "other_added", "other_removed"]
FUNCTION_FIELDS = ["package", "class", "function", "verdict", "similarity", "tokens", "tokens_stock", "equals"]
FIT_FIELDS = ["group", "build", "classes", "identical_classes", "identical_functions", "changed", "added", "removed"]


# -- splitting ---------------------------------------------------------------
def statements(toks):
    """Class-level statements: up to a `;` outside braces, or through the `}` that closes the outermost brace."""
    i = 0
    while i < len(toks):
        start, depth = i, 0
        while i < len(toks):
            t = toks[i]
            i += 1
            if t == ("op", "{"):
                depth += 1
            elif t == ("op", "}"):
                depth -= 1
                if depth <= 0:
                    break
            elif t == ("op", ";") and depth == 0:
                break
        yield toks[start:i]


def units(text):
    """{(kind, name): tokens} for one class, or None when the text does not lex."""
    toks = decls.tokens_of(text)
    if toks is None:
        return None
    out = {}

    def put(kind, name, words):
        key, n = (kind, name), 2
        while key in out:
            key, n = (kind, "%s#%d" % (name, n)), n + 1
        out[key] = tuple(words)

    def walk(part, state):
        code = []
        for seg in statements(part):
            words = [v for _k, v in seg]
            stop = next((i for i, w in enumerate(words) if w in "{;"), len(words))
            head = words[:stop]
            verb = next((w for w in head if w in VERBS), None)
            if head[:1] == ["defaultproperties"]:
                continue
            if verb and head[0] not in ("var", "struct", "const"):
                at = head.index(verb)
                name = " ".join(head[at:]) if "operator" in verb else decls.name_before_paren(seg, at + 1)
                put("function", "%s%s" % (state + "." if state else "", name), words)
            elif not state and "state" in head[:4] and stop < len(words) and words[stop] == "{":
                name = head[head.index("extends") - 1] if "extends" in head else head[-1]
                put("state", name, head)
                walk(seg[stop + 1:-1], name)
            elif state:
                code += words
            else:
                put("statement", " ".join(words)[:120], words)
        if code:
            put("state code", state, code)

    walk([(k, v.lower()) for k, v in decls.unbuilt_removed(toks)], "")
    return out


def read_tree(directory, packages):
    """{(package, class): (spelling, units)}, keys lower case."""
    out = {}
    for path in sorted(glob.glob(os.path.join(directory, "*.u"))):
        package = os.path.basename(path)[:-2]
        if package.lower() not in packages:
            continue
        pkg = ue2pkg.Package(path)
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        for e in pkg.exports:
            if pkg.class_name_of(e) != "Class":
                continue
            try:
                text = pkg.script_text(e)
            except ValueError:
                text = None
            got = units(text) if text is not None else None
            if got is not None:
                name = pkg.name(e["name"])
                out[(package.lower(), name.lower())] = ((package, name), got)
    return out


# -- comparing ---------------------------------------------------------------
def twin(tree, key):
    return next((tree[(p, key[1])][1] for p in ALIAS.get(key[0], (key[0],)) if (p, key[1]) in tree), None)


def functions(u):
    return {n: t for (k, n), t in u.items() if k == "function"}


def compare(ours, stock, others):
    """(counts, differing function rows); `others` is {build: units} for the same class."""
    a, b = functions(ours), functions(stock)
    elsewhere = {label: functions(u) for label, u in others.items()}
    count, rows = collections.Counter(), []
    for name in sorted(set(a) | set(b)):
        mine, theirs = a.get(name), b.get(name)
        if mine == theirs:
            count["same"] += 1
            continue
        equal = [label for label, f in elsewhere.items() if f.get(name) == mine]
        verdict = "removed" if mine is None else "other stock" if equal else "added" if theirs is None else "changed"
        count[verdict] += 1
        ratio = "%.3f" % difflib.SequenceMatcher(None, theirs, mine, autojunk=False).ratio() if mine and theirs else ""
        rows.append({"function": name, "verdict": verdict, "similarity": ratio, "tokens": len(mine or ()),
                     "tokens_stock": len(theirs or ()), "equals": ";".join(equal)})
    c, d = ({k: t for k, t in u.items() if k[0] != "function"} for u in (ours, stock))
    count["other_same"] = sum(d.get(k) == t for k, t in c.items())
    count["other_added"] = len(c) - count["other_same"]
    count["other_removed"] = sum(c.get(k) != t for k, t in d.items())
    return count, rows


def generate(args):
    builds = dict(spec.split("=", 1) for spec in args.build)
    for label in BASE.values():
        if label not in builds:
            sys.exit("--build %s=DIR is a baseline and is required" % label)
    ours = read_tree(args.dump, set(ENGINE) | {"gui"})
    trees = {label: read_tree(path, set(ENGINE) | {"gui", "xinterface"}) for label, path in builds.items()}
    classes, funcs, fit = [], [], []
    for key, ((package, name), mine) in sorted(ours.items()):
        base = BASE["gui" if key[0] == "gui" else "engine"]
        stock = twin(trees[base], key)
        row = {"package": package, "class": name, "base": base}
        if stock is None:
            found = [label for label, t in trees.items() if twin(t, key) is not None]
            row.update({"verdict": "only in " + ";".join(found) if found else "no stock class",
                        "functions_added": len(functions(mine)), "other_added": len(mine) - len(functions(mine))})
        else:
            others = {label: u for label, u in ((x, twin(t, key)) for x, t in trees.items() if x != base) if u}
            count, rows = compare(mine, stock, others)
            row.update({"functions_" + v.replace(" ", "_"): count[v] for v in FUNCTION_VERDICTS})
            row.update({k: count[k] for k in ("other_same", "other_added", "other_removed")})
            row["verdict"] = "same" if mine == stock else "differs"
            funcs += [dict(r, package=package, **{"class": name}) for r in rows]
        classes.append({f: row.get(f, 0) for f in CLASS_FIELDS})
    for group, packages in (("engine", ENGINE), ("gui", ("gui",))):
        keys = [k for k in ours if k[0] in packages]
        for label, tree in trees.items():
            c = collections.Counter()
            for k in keys:
                stock = twin(tree, k)
                if stock is not None:
                    c["classes"] += 1
                    c["identical_classes"] += stock == ours[k][1]
                    n = compare(ours[k][1], stock, {})[0]
                    c["identical_functions"] += n["same"]
                    for v in ("changed", "added", "removed"):
                        c[v] += n[v]
            fit.append(dict({f: c[f] for f in FIT_FIELDS[2:]}, group=group, build=label))
    for name, fields, rows in (("stock_body_classes.csv", CLASS_FIELDS, classes),
                               ("stock_body_functions.csv", FUNCTION_FIELDS, funcs),
                               ("stock_body_fit.csv", FIT_FIELDS, fit)):
        with open(os.path.join(args.out, name), "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fields, lineterminator="\n")
            w.writeheader()
            w.writerows(rows)


# -- reporting ---------------------------------------------------------------
def load(directory):
    out = []
    for name in ("stock_body_classes.csv", "stock_body_functions.csv", "stock_body_fit.csv"):
        with open(os.path.join(directory, name), newline="", encoding="utf-8") as fh:
            out.append(list(csv.DictReader(fh)))
    return out


def report(classes, funcs, fit):
    out = ["| group | build | classes in both | identical classes | identical functions | changed | added | removed |",
           "|---|---|---:|---:|---:|---:|---:|---:|"]
    for r in fit:
        mark = "**" if BASE[r["group"]] == r["build"] else ""
        out.append("| %s | %s%s%s | %s | %s%s%s | %s%s%s | %s | %s | %s |" % (
            r["group"], mark, r["build"], mark, r["classes"], mark, r["identical_classes"], mark, mark,
            r["identical_functions"], mark, r["changed"], r["added"], r["removed"]))
    out += ["", "| package | classes | same text | differ | no stock class | functions same | changed | added | removed | equal another build |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    total = collections.Counter()
    for package in sorted({r["package"] for r in classes}) + ["**all**"]:
        rows = [r for r in classes if package in (r["package"], "**all**")]
        with_twin = [r for r in rows if r["verdict"] in ("same", "differs")]
        c = [len(rows), sum(r["verdict"] == "same" for r in rows), sum(r["verdict"] == "differs" for r in rows),
             len(rows) - len(with_twin)]
        c += [sum(int(r["functions_" + v]) for r in with_twin) for v in ("same", "changed", "added", "removed", "other_stock")]
        out.append("| %s | %s |" % (package, " | ".join("%d" % x for x in c)))
    for r in funcs:
        if r["verdict"] in ("changed", "added", "removed"):
            total[(r["package"], r["class"]), r["verdict"]] += 1
    top = sorted({k for k, _v in total}, key=lambda k: (-sum(total[k, v] for v in ("changed", "added", "removed")), k))[:25]
    out += ["", "| class | changed | added | removed |", "|---|---:|---:|---:|"]
    out += ["| `%s.%s` | %d | %d | %d |" % (k + tuple(total[k, v] for v in ("changed", "added", "removed"))) for k in top]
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


STOCK = """class T extends A; var int X; // note
function F() { X = 1; }  function G() { X = 2; } function H() { X = 3; } function K() {} function L() {}
state S { function F() { X = 4; } Begin: Sleep(1); }"""
FORK = """class T extends A;
#ifdef PS2
function P() {}
#endif
VAR INT X; function F() { x=1; } function G() { X = 5; } function H() { X = 9; } function N() {}
state S { function F() { X = 4; } Begin: Sleep(2); }"""


def check(args):
    bad = []
    newer = STOCK.replace("X = 3", "X = 9").replace("function L() {}", "")
    count, rows = compare(units(FORK), units(STOCK), {"later": units(newer)})
    got = {r["function"]: (r["verdict"], r["equals"]) for r in rows}
    if got != {"g": ("changed", ""), "h": ("other stock", "later"), "k": ("removed", ""), "l": ("removed", "later"),
               "n": ("added", "")}:
        bad.append("synthetic functions: %r" % got)
    if (count["same"], count["other_same"], count["other_added"], count["other_removed"]) != (2, 3, 1, 1):
        bad.append("synthetic units: %r" % dict(count))
    classes, funcs, fit = load(args.out)
    listed = collections.Counter((r["package"], r["class"], r["verdict"]) for r in funcs)
    for r in classes:
        if r["verdict"] not in ("same", "differs"):
            continue
        for v in FUNCTION_VERDICTS[1:]:
            if listed.pop((r["package"], r["class"], v), 0) != int(r["functions_" + v.replace(" ", "_")]):
                bad.append("%s.%s: %s rows differ from its count" % (r["package"], r["class"], v))
        if r["verdict"] == "same" and any(int(r[f]) for f in CLASS_FIELDS[5:] if f != "other_same"):
            bad.append("%s.%s is same and differs" % (r["package"], r["class"]))
    if listed:
        bad.append("%d function rows have no class row" % len(listed))
    for group, base in BASE.items():
        rows = {r["build"]: int(r["identical_functions"]) for r in fit if r["group"] == group}
        if max(rows, key=rows.get) != base:
            bad.append("%s: %s fits better than its baseline" % (group, max(rows, key=rows.get)))
    print("FAIL stock-body-diff: " + "; ".join(bad[:8]) if bad else
          "ok   stock-body-diff: %d classes and %d differing functions reconcile, each baseline is the best fit; "
          "synthetic cases pass" % (len(classes), len(funcs)))
    return bool(bad)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dump", help="the game's System folder")
    ap.add_argument("--build", action="append", default=[], metavar="LABEL=DIR", help="a stock System folder (repeatable)")
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "inventory"))
    ap.add_argument("--write-doc", nargs="?", const=DOC)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--check-doc", nargs="?", const=DOC)
    args = ap.parse_args()
    if args.check:
        return check(args)
    if args.check_doc:
        ok = doc_block(args.check_doc) == report(*load(args.out))
        print("ok   stock-body-diff: the page matches the artifacts" if ok else
              "FAIL stock-body-diff: %s is stale" % os.path.relpath(args.check_doc, ROOT))
        return not ok
    if not args.dump:
        ap.error("--dump is required to generate")
    generate(args)
    if args.write_doc:
        doc_block(args.write_doc, report(*load(args.out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
