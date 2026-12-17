#!/usr/bin/env python3
"""A class text's declaration modifier words and the `ClassFlags` bits they compile to (the rule and its census).

`tools/uscript-package.py` writes a class declaration's modifier word into the `ClassFlags` dword beside the
class record's tail, and that writer is only as trustworthy as the rule over the corpus. This tool measures
it. For every `Class` export of the 18 packages it reads the class's `ScriptText` declaration
(`uscript-package.class_declaration`), its modifier words, the shipped `ClassFlags` dword and the class chain
(`inventory/classes.csv`), and scores `uscript-package.class_flag_expected()`:

* **own bits** -- set exactly when the class's own declaration spells the word: `abstract` 0x1, `noexport`
  0x100, `nativereplication` 0x800, `exportstructs` 0x4000, `cacheexempt` 0x800000, `hidedropdown` 0x400000;
* **inherited bits** -- the nearest declaration in the class chain (own first, then ancestors) decides, a
  positive word sets the bit and its negating word clears it: `native` 0x12, `transient` 0x8,
  `safereplace` 0x40, `placeable` 0x200 (negated by `notplaceable`), `perobjectconfig` 0x400,
  `editinlinenew` 0x1000 (negated by `noteditinlinenew`), `instanced` 0x200000, `collapsecategories` 0x2000
  (negated by `dontcollapsecategories`), `allowsavegame` 0x4000000 (negated by `dontsavegame`), `forcecleanup`
  0x8000000. `native` is on every class because `Core.Object` declares it; `abstract` is not inherited.
  `safereplace` and `instanced` are attributed to UELib's ClassFlags names: Engine.Texture declares both
  `safereplace` and `dontcollapsecategories` (the only class declaring either, so 0x40 is ambiguous by
  measurement), and its 0x40 is inherited by 12 of 12 classes under it; `dontcollapsecategories` is modelled
  only as the negation of `collapsecategories`. GUI.GUI declares `instanced` and 236 of 236 classes under it
  carry 0x200000, 0 elsewhere.

The dword sits 20 bytes before the end of the class record's 42-byte tail and is followed by sixteen zero
bytes (`inventory/class_record_chain.csv` places the tail on the located rows). `--census` checks the rule
against `ClassFlags & 0xCE07F5B` on every located row and finds the dword on the classes the chain file does
not locate by the same witness: a candidate position whose following sixteen bytes are zero and whose masked
dword equals the rule's expectation. `inventory/class_decl_words.csv` carries the words and the dword's
payload offset per class (the writer reads it for the ancestor walk and the offset), and
`inventory/class_flags_rule.csv` carries the measured table the writer's constants mirror.

    python3 tools/uscript-classflags.py --census "$SG1_DUMP/System" -o inventory
    python3 tools/uscript-classflags.py --check        # dump-free, writes nothing: `make ci`

`--check` cross-checks the writer's tables against the committed rule CSV, the position artifact against the
committed chain and class tables, and drives the rule and the witness search synthetically.
"""

import argparse
import collections
import csv
import importlib.util
import os
import struct
import sys

ROOT = os.environ.get("SG1_ROOT") or os.getcwd()
sys.path.insert(0, os.path.join(ROOT, "tools"))

_MODS = {}


def _module(name, filename):
    if name not in _MODS:
        spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "tools", filename))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _MODS[name] = mod
    return _MODS[name]


def _usp():
    return _module("usp", "uscript-package.py")


def _pkgmod():
    return _module("ue2pkg", "ue2pkg.py")


WORDS_COLUMNS = ["package", "class", "mods", "located", "flags_pos", "candidates", "unique", "flags_ok"]
RULE_COLUMNS = ["word", "mode", "negate", "mask", "classes", "located", "bad"]


def chain_row_map():
    """`(package, class) -> row` of `inventory/class_record_chain.csv` (the located class records)."""
    out = {}
    cpath = os.path.join(ROOT, "inventory", "class_record_chain.csv")
    if os.path.exists(cpath):
        with open(cpath, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                out[(row["package"].lower(), row["class"].lower())] = row
    return out


def chain_position(row):
    """The `ClassFlags` dword's offset in the class export payload for a `class_record_chain.csv` row."""
    pe = int(row["prefix_end"])
    fl = int(row["store_head"]) if row.get("store_head") not in ("", None, "0") else int(row["front_len"])
    return pe + fl - 20


def witness_candidates(pay, expected, mask):
    """Payload offsets whose masked dword equals `expected` and whose next sixteen bytes are zero."""
    out = []
    for p in range(0, max(0, len(pay) - 19)):
        if pay[p + 4:p + 20] != b"\x00" * 16:
            continue
        if (struct.unpack_from("<I", pay, p)[0] & mask) == (expected & mask):
            out.append(p)
    return out


def census(system_dir, outdir):
    usp = _usp()
    pkgmod = _pkgmod()
    Package = pkgmod.Package
    mask = usp.CLASS_FLAG_MASK
    lok = chain_row_map()
    sup = usp.class_super_map()

    classes = []          # (package, cls, mods, payload)
    for fn in sorted(f for f in os.listdir(system_dir) if f.lower().endswith(".u")):
        pkg = Package(os.path.join(system_dir, fn))
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        pname = fn[:-2]
        texts = usp.class_texts(pkg)
        for ce in pkg.exports:
            if pkg.class_name_of(ce) != "Class":
                continue
            cls = pkg.name(ce["name"])
            txt = None
            for k, v in texts.items():
                if k.lower() == cls.lower():
                    txt = v[0] if isinstance(v, tuple) else v
                    break
            cd = usp.class_declaration(txt) if txt else None
            mods = tuple(sorted(cd[3])) if cd is not None else ()
            pay = pkg.data[ce["offset"]:ce["offset"] + ce["size"]]
            classes.append((pname, cls, mods, pay))

    words_map = {(p.lower(), c.lower()): m for p, c, m, _pay in classes}
    words_rows, rule_rows = [], []
    stats = collections.Counter()
    per_word = {}
    for mode, table in (("own", usp.CLASS_OWN_BITS),
                        ("inherited", {w: (m, n) for w, (m, n) in usp.CLASS_INHERITED_BITS.items()})):
        for word in sorted(table):
            got = table[word]
            bit, neg = (got, None) if mode == "own" else got
            per_word[word] = [mode, neg or "", bit, 0, 0, 0]

    for pname, cls, mods, pay in classes:
        key = (pname.lower(), cls.lower())
        anc = usp.class_ancestor_words(key[0], key[1], words=words_map, sup=sup)
        exp = usp.class_flag_expected(mods, anc) & mask
        for w in usp.class_flag_mod_bases(mods):
            if w in per_word:
                per_word[w][3] += 1
        row = lok.get(key)
        located = row is not None
        cands = witness_candidates(pay, exp, mask)
        pos = ""
        ok = "n/a"
        if located:
            stats["located"] += 1
            pos = chain_position(row)
            have = struct.unpack_from("<I", pay, pos)[0] if 0 <= pos <= len(pay) - 4 else 0
            ok = "yes" if (have & mask) == exp else "no"
            if ok == "yes":
                stats["rule_ok"] += 1
            else:
                stats["rule_bad"] += 1
            for w in usp.class_flag_mod_bases(mods):
                if w in per_word:
                    per_word[w][4] += 1
            for w, (mode, neg, bit, nc, lc, _bad) in list(per_word.items()):
                if ((have ^ exp) & bit) != 0:
                    per_word[w][5] += 1
            if pos in cands and len(cands) == 1:
                stats["witness_located_unique"] += 1
            elif pos in cands:
                stats["witness_located_other"] += 1
            else:
                stats["witness_located_miss"] += 1
        else:
            stats["unlocated"] += 1
            if len(cands) == 1:
                pos = cands[0]
                stats["witness_unlocated_unique"] += 1
            elif cands:
                stats["witness_unlocated_other"] += 1
            else:
                stats["witness_unlocated_miss"] += 1
        words_rows.append({"package": pname, "class": cls, "mods": " ".join(mods),
                           "located": "yes" if located else "no", "flags_pos": str(pos) if pos != "" else "",
                           "candidates": len(cands), "unique": "yes" if len(cands) == 1 else "no",
                           "flags_ok": ok})

    for word in sorted(per_word, key=lambda w: (per_word[w][0], w)):
        mode, neg, bit, nc, lc, bad = per_word[word]
        rule_rows.append({"word": word, "mode": mode, "negate": neg, "mask": "0x%x" % bit,
                          "classes": nc, "located": lc, "bad": bad})

    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "class_decl_words.csv"), "w", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, fieldnames=WORDS_COLUMNS, lineterminator="\n")
        wr.writeheader()
        wr.writerows(words_rows)
    with open(os.path.join(outdir, "class_flags_rule.csv"), "w", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, fieldnames=RULE_COLUMNS, lineterminator="\n")
        wr.writeheader()
        wr.writerows(rule_rows)

    print("classes %d: located %d rule ok %d bad %d; witness located unique %d other %d miss %d; "
          "unlocated %d unique %d other %d miss %d; rule mask 0x%X over %d word(s)"
          % (len(words_rows), stats["located"], stats["rule_ok"], stats["rule_bad"],
             stats["witness_located_unique"], stats["witness_located_other"],
             stats["witness_located_miss"], stats["unlocated"], stats["witness_unlocated_unique"],
             stats["witness_unlocated_other"], stats["witness_unlocated_miss"], mask, len(rule_rows)))
    return 0 if stats["rule_bad"] == 0 else 1


def _read_csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def check():
    """Dump-free gate: the artifacts match the writer's tables and the rule/witness selftests pass."""
    usp = _usp()
    rpath = os.path.join(ROOT, "inventory", "class_flags_rule.csv")
    wpath = os.path.join(ROOT, "inventory", "class_decl_words.csv")
    if not os.path.exists(rpath) or not os.path.exists(wpath):
        print("FAIL uscript-classflags: the class flags artifacts are missing")
        return 1
    rule = _read_csv(rpath)
    words = _read_csv(wpath)
    if not rule or list(rule[0].keys()) != RULE_COLUMNS:
        print("FAIL uscript-classflags: class_flags_rule.csv shape is %r" % (list(rule[0].keys()) if rule else None,))
        return 1
    if not words or list(words[0].keys()) != WORDS_COLUMNS:
        print("FAIL uscript-classflags: class_decl_words.csv shape is %r" % (list(words[0].keys()) if words else None,))
        return 1
    # The writer's tables and the measured artifact are one rule.
    want = {}
    for word, bit in usp.CLASS_OWN_BITS.items():
        want[word] = ("own", "", bit)
    for word, (bit, neg) in usp.CLASS_INHERITED_BITS.items():
        want[word] = ("inherited", neg or "", bit)
    got = {}
    mask = 0
    for row in rule:
        bit = int(row["mask"], 16)
        got[row["word"]] = (row["mode"], row["negate"], bit)
        mask |= bit
        if row["bad"] != "0":
            print("FAIL uscript-classflags: rule word %s carries %s disagreement(s)"
                  % (row["word"], row["bad"]))
            return 1
        if int(row["located"]) > int(row["classes"]):
            print("FAIL uscript-classflags: rule word %s located %s > classes %s"
                  % (row["word"], row["located"], row["classes"]))
            return 1
    if got != want or mask != usp.CLASS_FLAG_MASK:
        print("FAIL uscript-classflags: the writer's flags table and class_flags_rule.csv disagree (%r vs %r, 0x%x)"
              % (sorted(set(want) ^ set(got)), mask, usp.CLASS_FLAG_MASK))
        return 1
    # The position artifact covers every class and agrees with the chain file's located set.
    classes = {(r["package"].lower(), r["class"].lower()) for r in _read_csv(os.path.join(ROOT, "inventory", "classes.csv"))}
    located = {(r["package"].lower(), r["class"].lower()) for r in _read_csv(
        os.path.join(ROOT, "inventory", "class_record_chain.csv"))}
    seen, seen_loc = set(), set()
    for row in words:
        key = (row["package"].lower(), row["class"].lower())
        if key in seen:
            print("FAIL uscript-classflags: %s.%s appears twice in class_decl_words.csv" % key)
            return 1
        seen.add(key)
        if row["unique"] != "yes" or not row["flags_pos"].isdigit():
            print("FAIL uscript-classflags: %s.%s has no unique flags position (%r, %r)"
                  % (row["package"], row["class"], row["flags_pos"], row["unique"]))
            return 1
        if row["located"] == "yes":
            seen_loc.add(key)
            if row["flags_ok"] != "yes":
                print("FAIL uscript-classflags: located %s.%s does not match the rule" % key)
                return 1
        elif row["flags_ok"] != "n/a":
            print("FAIL uscript-classflags: unlocated %s.%s carries flags_ok %r" % (key, row["flags_ok"]))
            return 1
    if seen != classes or seen_loc != located:
        print("FAIL uscript-classflags: class_decl_words.csv covers %d classes (%d located) against classes.csv %d "
              "(chain %d)" % (len(seen), len(seen_loc), len(classes), len(located)))
        return 1
    # Synthetic rule probes: own-only is not inherited, inherited follows nearest, a negation clears.
    exp = usp.class_flag_expected
    if (exp({"abstract"}, ({"abstract"},)) != 0x1
            or exp((), ({"abstract"},)) != 0
            or exp({"native"}, ()) != 0x12
            or exp((), ({"placeable"},)) != 0x200
            or exp({"notplaceable"}, ({"placeable"},)) != 0
            or exp({"placeable"}, ({"notplaceable"},)) != 0x200
            or exp((), ({"noteditinlinenew"}, {"editinlinenew"})) != 0
            or exp((), ({"editinlinenew"}, {"noteditinlinenew"})) != 0x1000
            or exp({"perobjectconfig"}, ()) != 0x400
            or exp((), ({"perobjectconfig"},)) != 0x400
            or exp((), ({"dontsavegame"}, {"allowsavegame"})) != 0
            or exp({"safereplace"}, ()) != 0x40
            or exp((), ({"safereplace"},)) != 0x40
            or exp({"instanced"}, ()) != 0x200000
            or exp((), ({"instanced"},)) != 0x200000
            or exp({"dontcollapsecategories"}, ()) != 0
            or exp({"dontcollapsecategories"}, ({"collapsecategories"},)) != 0
            or exp({"collapsecategories"}, ()) != 0x2000
            or exp({"forcecleanup"}, ()) != 0x8000000):
        print("FAIL uscript-classflags: the expected-bits rule probe reads wrong")
        return 1
    # Synthetic witness probe: a masked hit inside a zero run wins over an unmasked zero run.
    pay = bytearray(b"\xab" * 64)
    pay[10:14] = struct.pack("<I", 0x5)
    pay[14:30] = b"\x00" * 16
    pay[34:38] = struct.pack("<I", 0x105)
    pay[38:54] = b"\x00" * 16
    if witness_candidates(bytes(pay), 0x5, 0x5) != [10, 34] \
            or witness_candidates(bytes(pay), 0x105, 0xFFFFFF) != [34]:
        print("FAIL uscript-classflags: witness_candidates read %r"
              % (witness_candidates(bytes(pay), 0x5, 0x7),))
        return 1
    if witness_candidates(bytes(pay), 0x800, 0xFF) != []:
        print("FAIL uscript-classflags: witness_candidates admitted a mismatched dword")
        return 1
    print("ok   uscript-classflags: %d rule word(s) agree with the writer (mask 0x%X, 0 bad); %d class rows "
          "(%d located, %d witness-only) carry a unique flags position"
          % (len(rule), usp.CLASS_FLAG_MASK, len(words), len(seen_loc), len(seen) - len(seen_loc)))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--census", metavar="SYSTEM_DIR", help="the dump's System directory, to measure the rule")
    ap.add_argument("-o", "--out", default="inventory")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check()
    if args.census:
        if not os.path.isdir(args.census):
            print("FAIL uscript-classflags: %s is not a directory" % args.census)
            return 2
        return census(args.census, args.out)
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
