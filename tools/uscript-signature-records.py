#!/usr/bin/env python3
"""A declaration's parameter, return-value and local records, scored against the class text (PLAN 6.1).

`--add` writes a new declaration's child records from `signature_of` and `property_payload`; the change
loop could not *edit* an existing declaration's signature, because no tool said what the shipped records
of a signature are. This is that rule, measured on the corpus rather than guessed at:

* a function's `Children` chain is its parameters in declaration order, then `ReturnValue` (when the
  declaration spells a return type), then its `local`s (`inventory/local_records.csv`, `tools/uscript-locals.py`);
* a **parameter**'s `PropertyFlags` is the type's word (`type_word`) OR the `Parm` bit 0x80 OR one bit per
  modifier word -- `out` 0x100, `optional` 0x10, `const` 0x1, `coerce` 0x800 -- and **not** 0x20: 0x20 is
  `CPF_Net`, which a parameter does not carry (an earlier `--add` path set 0x20 for `coerce` and no shipped
  record agrees with it);
* a **return value**'s word is the type's OR 0x580 (`Parm` | `OutParm` | `ReturnParm`);
* a **local**'s word is the type's with no Parm bit at all;
* the `ArrayDim` dword is the declared `[n]` resolved against the class and its ancestors' `const`s;
* the trailing compact reference is the declared type's (`type_reference`, the writer's own rule) for
  every kind except **`ArrayProperty`**: an array's reference points at an `Inner` record the compiler
  exports beside it (same name, `Outer` = the array record, class = the element's property class), so an
  array's element type is checked through that record rather than by a type name.

Those last two are the residue the writer refuses by name; everything else is what `apply_signature_edits`
writes, and the numbers below are what it is scored against.

    python3 tools/uscript-signature-records.py --census "$SG1_DUMP/System" -o inventory/signature_records.csv
    python3 tools/uscript-signature-records.py --check      # dump-free: shape, verdicts and the block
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

_MODS = {}


def _module(name, filename):
    if name not in _MODS:
        spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "tools", filename))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _MODS[name] = mod
    return _MODS[name]


COLUMNS = ["package", "class", "function", "role", "order", "record", "name", "declared", "kind", "dkind",
           "dim", "dim_ok", "flags", "word", "flags_ok", "ref", "ref_ok", "verdict", "note",
           "n_functions", "n_chain_ok", "n_no_decl", "n_sig_refused", "n_params", "n_returns", "n_locals",
           "inner_kind", "inner_flags", "inner_ok"]
MARKERS = ("<!-- generated:signature-records -->", "<!-- /generated -->")


def _package_rows(entry, system, up, sd, ue2, words):
    """Rows for one package plus its census counters."""
    pkg = ue2.Package(os.path.join(system, entry))
    pkg.read_names()
    pkg.read_imports()
    pkg.read_exports()
    kinds = {e["index"] + 1: pkg.class_name_of(e) for e in pkg.exports}
    texts = {}
    for e in pkg.exports:
        if kinds.get(e["index"] + 1) == "Class":
            try:
                texts[e["index"] + 1] = pkg.script_text(e) or ""
            except ValueError:
                texts[e["index"] + 1] = ""
    rows = []
    cnt = collections.Counter()
    info_cache = {}
    extra_cache = {}
    for e in pkg.exports:
        if kinds.get(e["index"] + 1) != "Function" or e["outer"] <= 0:
            continue
        outer = pkg.exports[e["outer"] - 1]
        if kinds.get(outer["index"] + 1) not in ("Class", "State"):
            continue
        cls_exp = outer
        while cls_exp is not None and kinds.get(cls_exp["index"] + 1) != "Class":
            oo = cls_exp.get("outer", 0)
            cls_exp = pkg.exports[oo - 1] if 0 < oo <= len(pkg.exports) else None
        if cls_exp is None:
            continue
        text = texts.get(cls_exp["index"] + 1, "")
        fname = pkg.name(e["name"])
        cls = pkg.name(cls_exp["name"])
        if cls_exp["index"] not in info_cache:
            spans, headers, _masked, _code = up._decl_info(text)
            byname = collections.defaultdict(list)
            for i, h in enumerate(headers):
                byname[h[0]].append((h, spans[i]))
            info_cache[cls_exp["index"]] = byname
        hits = info_cache[cls_exp["index"]].get(fname.lower(), [])
        if len(hits) != 1:
            cnt["no_decl"] += 1
            continue
        span = hits[0][1]
        decl = text[span[0]:span[1]]
        try:
            ret_type, params, locals_ = up.signature_of(decl)
        except ValueError:
            cnt["sig_refused"] += 1
            continue
        cnt["functions"] += 1
        if cls_exp["index"] not in extra_cache:
            extra_cache[cls_exp["index"]] = up.ancestor_texts(
                pkg, cls_exp, os.path.dirname(getattr(pkg, "path", os.path.join(system, entry))))
        extra = extra_cache[cls_exp["index"]]
        try:
            specs = up.sig_child_specs(pkg, kinds, text, ret_type, params, locals_, words, extra)
        except ValueError as exc:
            cnt["sig_refused"] += 1
            for _why in (str(exc),):
                rows.append(_row(entry, cls, fname, "signature", 0, 0, fname, "", "", "", "", "", "", "", "",
                                 "", "differ", str(exc)[:120]))
            continue
        status, _b, _s, _e, _ne, front = sd.locate(e, pkg.data)
        chain, seen, link = [], set(), (front[4] if len(front) >= 6 else 0)
        while link:
            idx = link - 1
            if idx < 0 or idx >= len(pkg.exports) or idx in seen:
                break
            seen.add(idx)
            chain.append(idx)
            pay = pkg.data[pkg.exports[idx]["offset"]:pkg.exports[idx]["offset"] + pkg.exports[idx]["size"]]
            try:
                cv, _o = up.prop_front(pay)
            except (IndexError, sd.Refused):
                break
            link = cv[2]
        got = [pkg.name(pkg.exports[i]["name"]) for i in chain]
        chain_ok = [x.lower() for x in got] == [s[0].lower() for s in specs]
        if chain_ok:
            cnt["chain_ok"] += 1
        for i, spec in enumerate(specs):
            name, kind_k, ref_type, flags, dim = spec[0], spec[1], spec[2], spec[3], spec[4]
            role = "param" if i < len(params) else ("return" if (ret_type and i == len(params)) else "local")
            if i >= len(chain) or not chain_ok:
                rows.append(_row(entry, cls, fname, role, i, 0, name, _declared(ret_type, params, locals_, i),
                                 "", kind_k, "", "?", "", "0x%X" % flags, "?",
                                 "", "?", "chain", "the Children chain does not spell the declaration"))
                cnt[role] += 1
                continue
            idx = chain[i]
            child = pkg.exports[idx]
            pay = pkg.data[child["offset"]:child["offset"] + child["size"]]
            try:
                _vals, off = up.prop_front(pay)
                sdim = struct.unpack_from("<i", pay, off)[0]
                sflags = struct.unpack_from("<I", pay, off + 4)[0]
            except (IndexError, struct.error):
                rows.append(_row(entry, cls, fname, role, i, idx + 1, name,
                                 _declared(ret_type, params, locals_, i), "?", kind_k, "?", "?",
                                 "?", "0x%X" % flags, "no", "", "no", "differ", "the record payload does not read"))
                cnt[role] += 1
                continue
            kind_ok = kinds.get(idx + 1) == kind_k
            dim_ok = "yes" if sdim == dim else "no"
            flags_ok = "yes" if sflags == flags else "no"
            tail = up.property_tail(pay, off)
            refs = [v for _o, v in tail[2]] if tail else []
            inner_kind, inner_flags, inner_ok = "", "", ""
            if kind_k == "ArrayProperty":
                # the reference points at the compiler's `Inner` record: same name, Outer = this record
                inner = None
                if refs and refs[0] > 0:
                    tgt = pkg.exports[refs[0] - 1]
                    if tgt["outer"] == child["index"] + 1 and pkg.name(tgt["name"]).lower() == name.lower():
                        inner = tgt
                if inner is None:
                    ref_ok, ref_txt = "no", "|".join(str(r) for r in refs)
                else:
                    dkind, elem = up.property_kind(up._angle("array<%s>" % ref_type), pkg, kinds)
                    ref_ok = "inner" if kinds.get(inner["index"] + 1) == dkind else "no"
                    ref_txt = refs[0]
                    # The Inner record's own rule: class = the element's property class, `PropertyFlags` = the
                    # element type's word, `ArrayDim` 1, reference = the element's (`type_reference`; two refs
                    # for a `class<>` element, the trailing 0 for an enum-less `byte`).
                    ipay = pkg.data[inner["offset"]:inner["offset"] + inner["size"]]
                    try:
                        _iv, ioff = up.prop_front(ipay)
                        idim = struct.unpack_from("<i", ipay, ioff)[0]
                        iflg = struct.unpack_from("<I", ipay, ioff + 4)[0]
                        itail = up.property_tail(ipay, ioff)
                        igot = [v for _o, v in (itail[2] if itail else [])]
                    except (IndexError, struct.error):
                        inner_ok = "no"
                    else:
                        ekind, eref = up.property_kind(ref_type, pkg, kinds)
                        eword = up.type_word(ekind, eref, words)
                        emeta = up.type_reference(pkg, kinds, "Class") if ekind == "ClassProperty" else 0
                        erefnum = up.type_reference(pkg, kinds, eref) if eref else 0
                        ewant = ([emeta, erefnum] if ekind == "ClassProperty"
                                 else ([erefnum] if (erefnum or ekind == "ByteProperty") else []))
                        inner_ok = "yes" if (kinds.get(inner["index"] + 1) == ekind and iflg == eword
                                             and idim == 1 and igot == ewant) else "no"
                    inner_kind = kinds.get(inner["index"] + 1) or ""
                    inner_flags = "0x%X" % iflg
            elif kind_k == "ClassProperty":
                meta = up.type_reference(pkg, kinds, "Class")
                ref = up.type_reference(pkg, kinds, ref_type) if ref_type else 0
                ref_ok = "yes" if refs == [meta, ref] else "no"
                ref_txt = "|".join(str(r) for r in refs)
            elif kind_k == "ByteProperty":
                want = [up.type_reference(pkg, kinds, ref_type) if ref_type else 0]
                ref_ok = "yes" if refs == want else "no"
                ref_txt = "|".join(str(r) for r in refs)
            else:
                want = [up.type_reference(pkg, kinds, ref_type)] if ref_type else []
                ref_ok = "yes" if refs == want else "no"
                ref_txt = "|".join(str(r) for r in refs)
            verdict = "agree" if (kind_ok and dim_ok == "yes" and flags_ok == "yes"
                                  and ref_ok in ("yes", "inner")) else "differ"
            note = ""
            if not kind_ok:
                note = "record class %r" % kinds.get(idx + 1)
            elif flags_ok == "no":
                note = "flags 0x%X vs 0x%X" % (sflags, flags)
            elif ref_ok == "no":
                note = "refs %r" % (refs,)
            rows.append(_row(entry, cls, fname, role, i, idx + 1, pkg.name(child["name"]),
                             _declared(ret_type, params, locals_, i), kinds.get(idx + 1) or "?", kind_k,
                             str(sdim), dim_ok, "0x%X" % sflags, "0x%X" % flags, flags_ok, str(ref_txt), ref_ok,
                             verdict, note, inner_kind=inner_kind, inner_flags=inner_flags, inner_ok=inner_ok))
            cnt[role] += 1
    census = _row("(all)", "(census)", "(census)", "census", 0, 0, "", "", "", "", "", "", "", "", "", "", "",
                  "census", "package counters for %s" % entry,
                  n_functions=cnt["functions"], n_chain_ok=cnt["chain_ok"], n_no_decl=cnt["no_decl"],
                  n_sig_refused=cnt["sig_refused"], n_params=cnt["param"], n_returns=cnt["return"],
                  n_locals=cnt["local"])
    return rows, census


def _declared(ret_type, params, locals_, i):
    if i < len(params):
        pmods, ptype, _n, pdim = params[i]
        return (" ".join(pmods) + " " if pmods else "") + ptype + ("[%s]" % pdim if pdim not in ("", "1") else "")
    if ret_type and i == len(params):
        return ret_type
    j = i - len(params) - (1 if ret_type else 0)
    if 0 <= j < len(locals_):
        ltype, _n, ldim = locals_[j]
        return ltype + ("[%s]" % ldim if ldim not in ("", "1") else "")
    return ""


def _row(package, cls, function, role, order, record, name, declared, kind, dkind, dim, dim_ok, flags, word,
         flags_ok, ref, ref_ok, verdict, note, **kw):
    r = {"package": package, "class": cls, "function": function, "role": role, "order": order, "record": record,
         "name": name, "declared": declared, "kind": kind, "dkind": dkind, "dim": dim, "dim_ok": dim_ok,
         "flags": flags, "word": word, "flags_ok": flags_ok, "ref": ref, "ref_ok": ref_ok, "verdict": verdict,
         "note": note}
    for k in ("n_functions", "n_chain_ok", "n_no_decl", "n_sig_refused", "n_params", "n_returns", "n_locals",
              "inner_kind", "inner_flags", "inner_ok"):
        r[k] = kw.get(k, "")
    return r


def census(system):
    up = _module("uscript_package", "uscript-package.py")
    sd = _module("uscript_dis", "uscript-dis.py")
    ue2 = _module("ue2pkg", "ue2pkg.py")
    words = up.load_type_words()
    rows, censuses, totals = [], [], collections.Counter()
    for entry in sorted(os.listdir(system)):
        if not entry.lower().endswith(".u"):
            continue
        r, c = _package_rows(entry, system, up, sd, ue2, words)
        rows.extend(r)
        censuses.append(c)
        for k in ("n_functions", "n_chain_ok", "n_no_decl", "n_sig_refused", "n_params", "n_returns", "n_locals"):
            totals[k] += int(c[k])
    all_c = _row("(all)", "(census)", "(census)", "census-total", 0, 0, "", "", "", "", "", "", "", "", "", "",
                 "", "census", "corpus totals", n_functions=totals["n_functions"], n_chain_ok=totals["n_chain_ok"],
                 n_no_decl=totals["n_no_decl"], n_sig_refused=totals["n_sig_refused"],
                 n_params=totals["n_params"], n_returns=totals["n_returns"], n_locals=totals["n_locals"])
    return rows + censuses + [all_c]


def summarise(rows):
    rec = [r for r in rows if r["role"] in ("param", "return", "local")]
    total = [r for r in rows if r["role"] == "census-total"][0]
    out = collections.Counter()
    out["params"] = sum(1 for r in rec if r["role"] == "param")
    out["returns"] = sum(1 for r in rec if r["role"] == "return")
    out["locals"] = sum(1 for r in rec if r["role"] == "local")
    for col in ("dim_ok", "flags_ok"):
        out[col + "_yes"] = sum(1 for r in rec if r[col] == "yes")
    out["ref_yes"] = sum(1 for r in rec if r["ref_ok"] == "yes")
    out["ref_inner"] = sum(1 for r in rec if r["ref_ok"] == "inner")
    out["inner_yes"] = sum(1 for r in rec if r.get("inner_ok") == "yes")
    out["inner_no"] = sum(1 for r in rec if r.get("inner_ok") == "no")
    out["agree"] = sum(1 for r in rec if r["verdict"] == "agree")
    out["differ"] = sum(1 for r in rec if r["verdict"] == "differ")
    out["chain"] = sum(1 for r in rec if r["verdict"] == "chain")
    out["kind_ok"] = sum(1 for r in rec if r["kind"] == r["dkind"] and r["dkind"])
    out["functions"] = int(total["n_functions"])
    out["chain_ok"] = int(total["n_chain_ok"])
    out["no_decl"] = int(total["n_no_decl"])
    out["sig_refused"] = int(total["n_sig_refused"])
    return out


INNER_EXC = [""]


def block(rows):
    s = summarise(rows)
    exc = ["%s.%s" % (r["class"], r["function"]) for r in rows if r.get("inner_ok") == "no"]
    INNER_EXC[0] = (" -- the exception %s is the census's own `differ` row (a package-qualified struct name "
                    "the word table keys by the struct's own name)" % ", ".join(exc)) if exc else ""
    n = lambda v: format(int(v), ",")
    rec = s["params"] + s["returns"] + s["locals"]
    return "\n".join([
        "**%s function-owned records over %s functions follow the signature's rule, and the residue is named** "
        "(`inventory/signature_records.csv`; `tools/uscript-signature-records.py`): of the **%s** records whose "
        "function the class text declares (%s parameters, %s return values, %s locals), **%s of %s** functions "
        "chain `parameters, ReturnValue, locals` exactly, the kind agrees on **%s**, `ArrayDim` on **%s of %s**, "
        "`PropertyFlags` on **%s of %s** (the type word OR the modifier bits -- `out` 0x100, `optional` 0x10, "
        "`const` 0x1, `coerce` 0x800, `Parm` 0x80; a return value OR 0x580; a local the word alone), and the "
        "type reference on **%s of %s** (`yes`) plus **%s** `ArrayProperty` records whose reference is the "
        "compiler's `Inner` record, which agrees with the element's property class -- and those Inner records "
        "carry the element's own rule (class, `PropertyFlags` = the element type's word, `ArrayDim` 1, "
        "reference) on **%s of %s**%s."
        % (n(rec), n(s["functions"]), n(rec), n(s["params"]), n(s["returns"]), n(s["locals"]),
           n(s["chain_ok"]), n(s["functions"]), n(s["kind_ok"]), n(s["dim_ok_yes"]), n(rec),
           n(s["flags_ok_yes"]), n(rec), n(s["ref_yes"]), n(rec), n(s["ref_inner"]),
           n(s["inner_yes"]), n(s["ref_inner"]), INNER_EXC[0]),
        "",
        "Residue: **%s** rows `differ` and **%s** `chain`; **%s** functions carry no unique declaration in their "
        "class text and **%s** signatures do not parse (`note` on each row names the field that disagrees). The "
        "`coerce` word is 0x800, not 0x20: 0x20 is `CPF_Net` and no shipped parameter record carries it for a "
        "`coerce` modifier."
        % (n(s["differ"]), n(s["chain"]), n(s["no_decl"]), n(s["sig_refused"])),
    ])


def splice(text, new_block):
    a = text.find(MARKERS[0])
    if a < 0:
        return None
    b = text.find(MARKERS[1], a + len(MARKERS[0]))
    if b < 0:
        return None
    return text[:a + len(MARKERS[0])] + "\n" + new_block + "\n" + text[b:]


def write_doc(path, rows):
    with open(path, "r", encoding="utf-8", newline="") as fh:
        text = fh.read()
    new = splice(text, block(rows))
    if new is None:
        print("FAIL uscript-signature-records: %s has no %s block" % (path, MARKERS[0]))
        return 1
    if new != text:
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(new)
        print("wrote the generated block in %s" % path)
    return 0


def check_doc(path, rows):
    text = open(path, "r", encoding="utf-8", newline="").read()
    i = text.find(MARKERS[0])
    j = text.find(MARKERS[1], i + len(MARKERS[0])) if i >= 0 else -1
    if i < 0 or j < 0:
        print("FAIL uscript-signature-records: %s has no %s block" % (path, MARKERS[0]))
        return 1
    if text[i + len(MARKERS[0]):j].strip() != block(rows).strip():
        print("FAIL uscript-signature-records: the %s block has drifted from inventory/signature_records.csv"
              % path)
        return 1
    print("ok   uscript-signature-records: the doc block matches the artifact")
    return 0


def check(csv_path):
    """Dump-free: the artifact's arithmetic and the flag bits rule, with a synthetic fixture for the bits."""
    up = _module("uscript_package", "uscript-package.py")
    if up.param_flags(0, ["out", "optional", "coerce", "const"]) != (0x80 | 0x100 | 0x10 | 0x800 | 0x1):
        print("FAIL uscript-signature-records: param_flags does not set the measured bits")
        return 1
    if up.param_flags(0, ["coerce"]) & 0x20:
        print("FAIL uscript-signature-records: param_flags still sets 0x20 (CPF_Net) for coerce")
        return 1
    if up.return_flags(0x400000) != 0x400580:
        print("FAIL uscript-signature-records: return_flags is not the type word OR 0x580")
        return 1
    with open(csv_path, "r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        print("FAIL uscript-signature-records: %s is empty" % csv_path)
        return 1
    rec = [r for r in rows if r["role"] in ("param", "return", "local")]
    if not rec:
        print("FAIL uscript-signature-records: %s carries no signature rows" % csv_path)
        return 1
    for r in rec:
        if not r["dkind"] or not r["word"]:
            print("FAIL uscript-signature-records: %s.%s %s has no derived kind/word"
                  % (r["class"], r["function"], r["name"]))
            return 1
        if r["verdict"] == "agree" and (r["dim_ok"] != "yes" or r["flags_ok"] != "yes" or r["ref_ok"] not in
                                        ("yes", "inner") or r["kind"] != r["dkind"]):
            print("FAIL uscript-signature-records: %s.%s %s reads agree with a field that disagrees"
                  % (r["class"], r["function"], r["name"]))
            return 1
        if r["verdict"] == "agree" and r["flags_ok"] == "yes" and r["flags"] != r["word"]:
            print("FAIL uscript-signature-records: %s.%s %s flags %s != word %s"
                  % (r["class"], r["function"], r["name"], r["flags"], r["word"]))
            return 1
        if r["flags_ok"] == "yes" and r["flags"] != r["word"]:
            print("FAIL uscript-signature-records: %s.%s %s reads flags_ok with %s != %s"
                  % (r["class"], r["function"], r["name"], r["flags"], r["word"]))
            return 1
        bad = (r["dim_ok"] != "yes" or r["flags_ok"] != "yes" or r["ref_ok"] not in ("yes", "inner")
               or r["kind"] != r["dkind"])
        if r.get("inner_ok") == "yes" and r["ref_ok"] != "inner":
            print("FAIL uscript-signature-records: %s.%s %s reads inner_ok yes with ref_ok %s"
                  % (r["class"], r["function"], r["name"], r["ref_ok"]))
            return 1
        if r.get("inner_ok") == "no" and r["verdict"] != "differ":
            print("FAIL uscript-signature-records: %s.%s %s reads inner_ok no on a row whose own verdict is %s"
                  % (r["class"], r["function"], r["name"], r["verdict"]))
            return 1
        if r["verdict"] == "differ" and not bad:
            print("FAIL uscript-signature-records: %s.%s %s reads differ with every field agreeing"
                  % (r["class"], r["function"], r["name"]))
            return 1
        if r["verdict"] not in ("agree", "differ", "chain"):
            print("FAIL uscript-signature-records: %s.%s %s has verdict %r"
                  % (r["class"], r["function"], r["name"], r["verdict"]))
            return 1
    tot = [r for r in rows if r["role"] == "census-total"]
    pack = [r for r in rows if r["role"] == "census"]
    if len(tot) != 1 or not pack:
        print("FAIL uscript-signature-records: the artifact carries no census rows")
        return 1
    for k in ("n_functions", "n_chain_ok", "n_no_decl", "n_sig_refused", "n_params", "n_returns", "n_locals"):
        if int(tot[0][k]) != sum(int(r[k]) for r in pack):
            print("FAIL uscript-signature-records: the total %s %s is not the package sum" % (k, tot[0][k]))
            return 1
    s = summarise(rows)
    print("ok   uscript-signature-records: %d signature rows over %d functions (%d chain exactly), %d kind, "
          "%d dim, %d flags, %d ref (+%d inner, %d inner agree), %d differ, %d chain"
          % (len(rec), s["functions"], s["chain_ok"], s["kind_ok"], s["dim_ok_yes"], s["flags_ok_yes"],
             s["ref_yes"], s["ref_inner"], s["inner_yes"], s["differ"], s["chain"]))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--census", metavar="SYSTEM", help="the dump's System directory")
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "inventory", "signature_records.csv"))
    ap.add_argument("--write-doc", metavar="DOC")
    ap.add_argument("--check-doc", metavar="DOC")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check or args.check_doc:
        path = args.out if os.path.exists(args.out) else os.path.join(ROOT, "inventory", "signature_records.csv")
        if args.check:
            rc = check(path)
            if rc:
                return rc
        if args.check_doc:
            with open(path, "r", encoding="utf-8", newline="") as fh:
                rows = list(csv.DictReader(fh))
            return check_doc(args.check_doc, rows)
        return 0
    if not args.census:
        if args.write_doc:
            # a reporting-only run: re-render the block from the committed artifact without a second walk
            with open(args.out, "r", encoding="utf-8", newline="") as fh:
                rows = list(csv.DictReader(fh))
            return write_doc(args.write_doc, rows)
        ap.error("--census is required unless --check/--write-doc")
    rows = census(args.census)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow(r)
    s = summarise(rows)
    print("wrote %s: %d rows, %d functions (%d chain), %d kind, %d dim, %d flags, %d ref (+%d inner, %d inner "
          "agree), %d differ, %d chain" % (args.out, len(rows), s["functions"], s["chain_ok"], s["kind_ok"],
                        s["dim_ok_yes"], s["flags_ok_yes"], s["ref_yes"], s["ref_inner"], s["inner_yes"],
                        s["differ"], s["chain"]))
    if args.write_doc:
        write_doc(args.write_doc, rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
