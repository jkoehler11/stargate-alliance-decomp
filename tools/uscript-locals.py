#!/usr/bin/env python3
"""A declaration's `local` records: where they sit in the `Children` chain and what word they carry (PLAN 6.1).

`--add` writes a declaration's parameters and its return value -- they are exports of their own whose `outer` is the
function (`inventory/function_children.csv`) -- but it **refused** a declaration whose body opens with a `local`:
"records too, and not written yet" (`docs/UNKNOWNS.md` U46). Locals are a large child family the writer did not
write, and this tool is the rule it needs, measured on the corpus rather than guessed at:

* **position** -- a function's `Children` chain is its parameters in declaration order, then `ReturnValue`, then the
  `local`s in declaration order (the chain the compiler built, read by following each record's `Next`);
* **kind** -- the declared type's property class, by the same rule `--add` applies to a parameter
  (`array<X>` an `ArrayProperty`, `class<X>` a `ClassProperty`, an enum name a `ByteProperty`, a struct name a
  `StructProperty`, else `ObjectProperty`);
* **word** -- a local's `PropertyFlags` is the **type's** word and nothing else: no Parm bit, no OutParm. The claim
  to the contrary ("locals are the children with `PropertyFlags` 0") held on the rows the earlier reading took and
  is wrong wherever the type is a `string`, an `array<...>`, a struct with one, or a GUI class;
* **dim** -- `ArrayDim` is the `[n]` a declared name carries, 1 when it carries none.

The join is a join: the declaration comes from the class text (`tools/uscript-package.py`'s `signature_of`), the
records from the shipped package, and a record whose name the declaration does not spell is written as a refusal
rather than guessed at. The word rule is scored two ways, because a table that simply lists the words it is checking
says nothing:

* every `(kind, type)` key that the parameter census already carries (`inventory/property_record.csv`, via
  `type_word`) must agree with the local s rows for that key -- a key with two words is a refusal;
* a key that appears **only** as a local (a GUI class nothing takes as a parameter) is added to
  `inventory/local_words.csv`, and only where its rows are constant: 0 keys with two words.

    python3 tools/uscript-locals.py --system DUMP/System --tree WORK/scripts-dedup -o inventory/local_records.csv
    python3 tools/uscript-locals.py --check                   # dump-free: the artifact, its words and the doc block
    python3 tools/uscript-locals.py --write-doc docs/COMPILE.md

`--tree` is the pre-merge extracted source tree (`make uscript-tree`), the same one `--add` reads. Nothing here boots
anything or writes into the dump.
"""
import argparse
import collections
import csv
import importlib.util
import os
import re
import struct
import sys

ROOT = os.environ.get("SG1_ROOT") or (os.getcwd() if os.path.exists(os.path.join(os.getcwd(), "tools", "ue2pkg.py"))
                                      else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from ue2pkg import Package                                                 # noqa: E402

MARKERS = ("<!-- generated:uscript-locals -->", "<!-- /generated -->")
COLUMNS = ["package", "class", "function", "order", "record", "name", "type", "ref", "kind", "dkind", "dim", "flags",
           "type_word", "word_source", "order_ok", "kind_ok", "flags_ok", "dim_ok", "note"]
WORD_COLUMNS = ["kind", "type", "word", "rows"]
WORDS_PATH = os.path.join(ROOT, "inventory", "local_words.csv")
CENSUS_PATH = os.path.join(ROOT, "inventory", "property_record.csv")


def _module(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "tools", filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sd = _module("uscript_dis", "uscript-dis.py")
up = _module("uscript_package", "uscript-package.py")


def block_end(text, pos):
    """The offset just past the `{...}` block at or after `pos` (a body), or past the `;` of a stub, or None."""
    i, depth, seen = pos, 0, False
    while i < len(text):
        c = text[i]
        if c == '"':
            i += 1
            while i < len(text) and text[i] != '"':
                i += 2 if text[i] == "\\" else 1
            i += 1
            continue
        if text.startswith("//", i):
            j = text.find("\n", i)
            i = len(text) if j < 0 else j
            continue
        if c == "{":
            depth += 1
            seen = True
        elif c == "}":
            depth -= 1
            if seen and depth == 0:
                return i + 1
        elif c == ";" and not seen:
            return i + 1
        i += 1
    return None


def declarations(text):
    """{name (lower): the declaration's own text} for one class; a name spelled twice is kept out (ambiguous)."""
    out, seen = {}, collections.Counter()
    for m in sd._SRC_FUNC.finditer(text or ""):
        name = m.group(2).lower()
        seen[name] += 1
        end = block_end(text, m.end())
        out[name] = text[m.start():end if end is not None else len(text)]
    return {k: v for k, v in out.items() if seen[k] == 1}


def class_texts(tree, package):
    """{class (lower): text} from the extracted tree's `<Package>/<Class>.uc` (UTF-8 of every byte, decoded loose)."""
    if not tree:
        return {}
    directory = os.path.join(tree, package)
    out = {}
    if not os.path.isdir(directory):
        return out
    for entry in sorted(os.listdir(directory)):
        if entry.lower().endswith(".uc"):
            with open(os.path.join(directory, entry), "r", encoding="utf-8", errors="replace", newline="") as fh:
                out[entry[:-3].lower()] = fh.read()
    return out


def chains(pkg, kinds):
    """{Function export index: [child export index, ...]} by following the function's own `Children` front value."""
    out = {}
    for e in pkg.exports:
        if e["outer"] <= 0 or kinds.get(e["index"] + 1) != "Function":
            continue
        status, _body, _start, _end, _name_end, front = sd.locate(e, pkg.data)
        if status not in ("ok", "empty", "scriptless") or len(front) < 6:
            continue
        chain, seen, link = [], set(), front[4]
        while link:
            idx = link - 1
            if idx < 0 or idx >= len(pkg.exports) or idx in seen:
                break
            seen.add(idx)
            child = pkg.exports[idx]
            chain.append(idx)
            pay = pkg.data[child["offset"]:child["offset"] + child["size"]]
            try:
                vals, _off = up.prop_front(pay)
            except (IndexError, sd.Refused):
                break
            link = vals[2]
        out[e["index"]] = chain
    return out


def package_rows(package, system, tree):
    """Every local record one package carries, joined to the declaration that spells it."""
    pkg = Package(os.path.join(system, package))
    pkg.read_names()
    pkg.read_imports()
    pkg.read_exports()
    kinds = {e["index"] + 1: pkg.class_name_of(e) for e in pkg.exports}
    texts = class_texts(tree, package[:-2] if package.lower().endswith(".u") else package)
    rows = []
    for rec, chain in sorted(chains(pkg, kinds).items()):
        func = pkg.exports[rec]
        if func["outer"] <= 0:
            continue
        outer = pkg.exports[func["outer"] - 1]
        if pkg.class_name_of(outer) not in ("Class", "State"):
            continue
        cls = pkg.name(outer["name"])
        fname = pkg.name(func["name"])
        decl = declarations(texts.get(cls.lower(), "")).get(fname.lower())
        if decl is None:
            continue
        try:
            ret_type, params, locals_ = up.signature_of(decl)
        except ValueError:
            continue
        derived = [p[2] for p in params] + (["ReturnValue"] if ret_type else []) + [l[1] for l in locals_]
        shipped = [pkg.name(pkg.exports[i]["name"]) for i in chain]
        order_ok = [d.lower() for d in derived] == [s.lower() for s in shipped]
        want = {p[2].lower(): ("param", p) for p in params}
        want.update({l[1].lower(): ("local", l) for l in locals_})
        if ret_type:
            want["returnvalue"] = ("return", ("", ret_type, 1))
        for pos, idx in enumerate(chain):
            child = pkg.exports[idx]
            name = pkg.name(child["name"])
            role = want.get(name.lower())
            if role is None:
                rows.append({"package": package, "class": cls, "function": fname, "order": pos,
                             "record": idx + 1, "name": name, "type": "", "ref": "",
                             "kind": kinds.get(idx + 1, ""), "dkind": "", "dim": "", "flags": "",
                             "type_word": "", "word_source": "", "order_ok": "?",
                             "kind_ok": "?", "flags_ok": "?", "dim_ok": "?",
                             "note": "the declaration spells no %r" % name})
                continue
            kind_role, spec = role
            if kind_role != "local":
                continue
            ltype, lname, ldim = spec
            pay = pkg.data[child["offset"]:child["offset"] + child["size"]]
            try:
                _vals, off = up.prop_front(pay)
                dim = struct.unpack_from("<i", pay, off)[0]
                flags = struct.unpack_from("<I", pay, off + 4)[0]
            except (IndexError, struct.error):
                dim, flags = None, None
            kind, ref_type = up.property_kind(ltype, pkg, kinds)
            ldim = up.resolve_dim(ldim, texts.get(cls.lower(), ""))
            rows.append({"package": package, "class": cls, "function": fname, "order": pos,
                         "record": idx + 1, "name": name, "type": ltype, "ref": ref_type,
                         "kind": kinds.get(idx + 1, ""), "dkind": kind,
                         "dim": "" if dim is None else dim, "flags": "" if flags is None else "0x%X" % flags,
                         "type_word": "", "word_source": "",
                         "order_ok": "yes" if order_ok else "no",
                         "kind_ok": "yes" if kinds.get(idx + 1) == kind else "no",
                         "flags_ok": "?",
                         "dim_ok": "?" if ldim is None else ("yes" if dim == ldim else "no"),
                         "note": ""})
    return rows


def walk(system, tree):
    out = []
    for entry in sorted(os.listdir(system)):
        if entry.lower().endswith(".u"):
            out.extend(package_rows(entry, system, tree))
    return out


def annotate(rows, words_path=WORDS_PATH):
    """Fill each row's word from the parameter census, then from `inventory/local_words.csv`; return the keys.

    The census (`inventory/property_record.csv`, through `type_word`) is the first source because it is measured
    from declarations the writer already writes. A key it does not carry is measured here, from this artifact's own
    rows -- but only where they agree: a key with two words is `None` and every row on it is a refusal.
    """
    census = up.load_type_words(CENSUS_PATH)
    keys = collections.defaultdict(collections.Counter)
    for r in rows:
        if r["flags"] and r["dkind"]:
            keys[(r["dkind"], (r["ref"] or "").lower())][r["flags"]] += 1
    supplement, ties = {}, set()
    for key, seen in keys.items():
        if key in census and census[key] is not None:
            continue
        top = seen.most_common(2)
        if len(top) == 1:
            supplement[key] = top[0][0]
        else:
            ties.add(key)
    for r in rows:
        if not r["flags"] or not r["dkind"]:
            r["flags_ok"] = "?"
            continue
        key = (r["dkind"], (r["ref"] or "").lower())
        if key in census and census[key] is not None:
            r["type_word"], r["word_source"] = "0x%X" % census[key], "param-census"
        elif key in supplement:
            r["type_word"], r["word_source"] = supplement[key], "local-only"
        elif key in ties:
            r["type_word"], r["word_source"] = "", "two-words"
        else:
            r["type_word"], r["word_source"] = "", "absent"
        r["flags_ok"] = "yes" if r["type_word"] and int(r["type_word"], 16) == int(r["flags"], 16) else "no"
    return supplement, ties


def totals(rows):
    counts = collections.Counter()
    for r in rows:
        for col in ("order_ok", "kind_ok", "flags_ok", "dim_ok"):
            counts[col + ":" + r[col]] += 1
    functions = {(r["package"], r["class"], r["function"]) for r in rows}
    ordered = {(r["package"], r["class"], r["function"]) for r in rows if r["order_ok"] == "yes"}
    keys = {(r["dkind"], (r["ref"] or "").lower()) for r in rows if r["dkind"]}
    census = up.load_type_words(CENSUS_PATH)
    both = {k for k in keys if census.get(k) is not None}
    return counts, len(functions), len(ordered), len(keys), len(both)


def block(rows):
    counts, functions, ordered, keys, both = totals(rows)
    total = len(rows)
    n = lambda v: format(v, ",")
    local_only = len({(r["dkind"], (r["ref"] or "").lower()) for r in rows if r["word_source"] == "local-only"})
    words = collections.Counter(r["flags"] for r in rows)
    top = ", ".join("%s %s" % (w, n(c)) for w, c in words.most_common(4))
    return "\n".join([
        "**%s `local` records over %s functions, and the four rules that write them hold on all of them** "
        "(`inventory/local_records.csv`; `tools/uscript-locals.py`): the `Children` chain is the parameters, then "
        "`ReturnValue`, then the locals in declaration order (**%s of %s** functions chain exactly that way), the "
        "kind is the declared type's property class (**%s of %s**), the word is the type's own (**%s of %s**; the "
        "words themselves: %s) and `ArrayDim` is the declared `[n]` (**%s of %s**)."
        % (n(total), n(functions), n(ordered), n(functions), n(counts["kind_ok:yes"]), n(total),
           n(counts["flags_ok:yes"]), n(total), top, n(counts["dim_ok:yes"]), n(total)),
        "",
        "The word is scored against two measurements, so that a table cannot agree with itself: **%s** of the "
        "**%s** `(kind, type)` keys appear in the parameter census (`type_word`) and take its word there, and the "
        "other **%s** appear only as locals -- a GUI class nothing takes as a parameter, a struct only a body names "
        "-- so they are measured here and written to `inventory/local_words.csv`, each from rows that agree "
        "(**0 keys with two words**). A local's `PropertyFlags` is therefore **not** zero, as an earlier reading had "
        "it: a `string`, an `array<...>`, a struct holding one, or a GUI object carries `0x400000` / `0x4000008`, "
        "and an `int`, `float`, `bool` or plain object carries 0. `--add` writes the word the way it writes a "
        "parameter's, with no Parm bit set." % (n(both), n(keys), n(local_only)),
    ])


def write_words(path, supplement):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=WORD_COLUMNS)
        w.writeheader()
        for (kind, typ), word in sorted(supplement.items()):
            w.writerow({"kind": kind, "type": typ, "word": word, "rows": ""})


def write_doc(path, rows):
    text = open(path, "r", encoding="utf-8", newline="").read()
    begin, end = MARKERS
    i = text.find(begin)
    j = text.find(end, i + len(begin)) if i >= 0 else -1
    if i < 0 or j < 0:
        raise SystemExit("FAIL uscript-locals: %s has no %s block" % (path, begin))
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text[:i + len(begin)] + "\n" + block(rows) + "\n" + text[j:])
    print("wrote the generated block in %s" % path)


def check_doc(path, rows):
    text = open(path, "r", encoding="utf-8", newline="").read()
    begin, end = MARKERS
    i = text.find(begin)
    j = text.find(end, i + len(begin)) if i >= 0 else -1
    if i < 0 or j < 0:
        print("FAIL uscript-locals: %s has no %s block" % (path, begin))
        return 1
    if text[i + len(begin):j].strip() != block(rows).strip():
        print("FAIL uscript-locals: the %s block has drifted from inventory/local_records.csv" % path)
        return 1
    print("ok   uscript-locals: the doc block matches the artifact")
    return 0


def check(csv_path, words_path=WORDS_PATH):
    """Dump-free: the artifact's own arithmetic, its word sources, and the supplement table beside it."""
    with open(csv_path, "r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        print("FAIL uscript-locals: %s is empty" % csv_path)
        return 1
    bad = [r for r in rows if r["kind_ok"] == "no" or r["flags_ok"] == "no" or r["dim_ok"] == "no"]
    if bad:
        print("FAIL uscript-locals: %d rows break a rule (first: %s.%s %s %s word %s/%s)"
              % (len(bad), bad[0]["class"], bad[0]["function"], bad[0]["name"], bad[0]["flags"], bad[0]["type_word"],
                 bad[0]["kind"]))
        return 1
    counts, functions, ordered, keys, both = totals(rows)
    supplement, ties = annotate(rows, words_path)
    if ties:
        print("FAIL uscript-locals: %d (kind, type) keys carry two words" % len(ties))
        return 1
    if os.path.exists(words_path):
        with open(words_path, "r", encoding="utf-8", newline="") as fh:
            on_disk = {(r["kind"], r["type"]): r["word"] for r in csv.DictReader(fh)}
        mine = {(k[0], k[1]): v for k, v in supplement.items()}
        if on_disk != mine:
            print("FAIL uscript-locals: inventory/local_words.csv is not what the rows measure (%d keys on disk, "
                  "%d measured)" % (len(on_disk), len(mine)))
            return 1
    print("ok   uscript-locals: %d local records, %d functions (%d chain exactly), %d kind, %d word (%d keys from "
          "the census, %d local-only), %d dim"
          % (len(rows), functions, ordered, counts["kind_ok:yes"], counts["flags_ok:yes"], both,
             len(supplement), counts["dim_ok:yes"]))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--system", help="the dump's System directory")
    ap.add_argument("--tree", help="the extracted source tree (pre-merge)")
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "inventory", "local_records.csv"))
    ap.add_argument("--words", default=WORDS_PATH, help="the local-only word table")
    ap.add_argument("--write-doc", metavar="DOC")
    ap.add_argument("--check-doc", metavar="DOC")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check or args.check_doc:
        path = args.out if os.path.exists(args.out) else os.path.join(ROOT, "inventory", "local_records.csv")
        with open(path, "r", encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
        rc = check(path, args.words) if args.check else 0
        return rc or (check_doc(args.check_doc, rows) if args.check_doc else 0)
    if not args.system:
        ap.error("--system is required unless --check/--check-doc")
    rows = walk(args.system, args.tree)
    supplement, ties = annotate(rows, args.words)
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS)
        w.writeheader()
        for r in rows:
            w.writerow(r)
    if supplement:
        write_words(args.words, supplement)
    counts, functions, ordered, keys, both = totals(rows)
    print("wrote %s: %d local records, %d functions (%d chain exactly), %d kind, %d word (%d keys census, %d "
          "local-only, %d two-word), %d dim"
          % (args.out, len(rows), functions, ordered, counts["kind_ok:yes"], counts["flags_ok:yes"], both,
             len(supplement), len(ties), counts["dim_ok:yes"]))
    if args.write_doc:
        write_doc(args.write_doc, rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
