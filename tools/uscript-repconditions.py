#!/usr/bin/env python3
"""A class's own `Script` is the compiled replication conditions, and `RepOffset` is a position in it (U67).

A `Function` payload's 9-byte tail is `[NativeToken u16][OperPrec u8][FunctionFlags u32][RepOffset u16]` and
the field is written only when `FunctionFlags & 0x40` (Net). Its consumer is `0x00219290`, which walks the
`Function`'s `Super` chain (`+0x28`) to the base-most override, calls the owning `UClass`'s `Script` buffer
(`+0x48`) plus `RepOffset`, and dispatches the first opcode through `GNatives` to evaluate the replication
condition. So `RepOffset` is a byte offset into the **expanded** class script.

This tool scores that reading over the 18 packages:

* the class's serialized `Script` is the concatenation of every `if` condition of its `replication { }` block,
  one expression per `if` entry in source order, plus the `0x47` marker -- `starts[k]` is the expanded offset of
  the k-th entry's condition, where each compact index operand widens to a four-byte slot (the rule
  `tools/class-script-expand.py` already scored on the same 62 classes);
* a base class-level Net function named by a conditional entry carries that entry's condition offset; a
  function that overrides an ancestor carries `0xffff` (the consumer walks `Super` to the base declaration), and
  every state-nested Net function carries `0xffff` too;
* the same two-byte field on a class-level property record carrying the Net flag (`PropertyFlags & 0x20`) is
  the expanded start of the condition of the `if` entry naming it: `net_props`, `net_prop_agree`,
  `net_prop_differ` and `net_prop_unlocated` in `inventory/rep_conditions.csv` (315 of 318 agree, 0 differ, 3
  unlocated: `Engine.Powerups`, whose class record the chain does not place).

    python3 tools/uscript-repconditions.py --census "$SG1_DUMP/System" -o inventory
    python3 tools/uscript-repconditions.py --check        # dump-free, writes nothing: make ci

The dump-free `--check` validates the committed CSV and drives the script reader on synthetic streams (a
`&&`-rooted condition and a bare bool variable written `2d 01 <index>`).
"""
import argparse
import collections
import csv
import importlib.util
import os
import re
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


COLUMNS = ["package", "class", "entries", "if_entries", "uncond", "stored", "declared", "roots", "expanded",
           "script", "net", "numeric", "agree", "numeric_differ", "ffff", "ffff_override", "ffff_other",
           "state_net", "state_ffff", "net_props", "net_prop_agree", "net_prop_differ", "net_prop_unlocated",
           "verdict"]


def chain_rows(path):
    out = {}
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            if row.get("script_store") not in ("", "0") and row.get("script_len") not in ("", "0"):
                out[(row["package"].lower(), row["class"].lower())] = row
    return out


def _declares(pkg, cls, fname):
    ffr = _module("ffr", "function-flags-rule.py")
    text = ffr.class_texts(pkg).get((cls or "").lower(), "")
    return any(m.group(3).lower() == fname.lower() for m in ffr.DECL.finditer(text))


def has_ancestor_decl(pkg, ce, fname, system_dir):
    """True when a class above `ce` declares a function of `fname` (so `ce`'s declaration is an override)."""
    ffr = _module("ffr", "function-flags-rule.py")
    curpkg, cur, seen = pkg, ce, set()
    while True:
        key = (getattr(curpkg, "path", id(curpkg)), cur.get("index"))
        if key in seen:
            return False
        seen.add(key)
        parent_pkg, parent = ffr._parent(curpkg, cur, system_dir)
        if parent is None:
            return False
        if _declares(parent_pkg, parent_pkg.name(parent["name"]), fname):
            return True
        curpkg, cur = parent_pkg, parent


def census(system_dir, chain_path):
    sd = _module("sd", "uscript-dis.py")
    ur = _module("ur", "uscript-replication.py")
    ffr = _module("ffr", "function-flags-rule.py")
    from ue2pkg import Package
    table = sd.Table()
    chain = chain_rows(chain_path)
    rows = []
    for fn in sorted(f for f in os.listdir(system_dir) if f.lower().endswith(".u")):
        pkg = Package(os.path.join(system_dir, fn))
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        kinds = {i + 1: pkg.class_name_of(e) for i, e in enumerate(pkg.exports)}
        for ce in pkg.exports:
            if kinds.get(ce["index"] + 1) != "Class":
                continue
            cls = pkg.name(ce["name"])
            live = ffr.live_text(pkg.script_text(ce) or "")
            ents = ur.block_entries(live)
            ifs = [e for e in ents if e["has_if"]]
            nets = []
            state_nets = 0
            for e in pkg.exports:
                if kinds.get(e["index"] + 1) != "Function" or e["outer"] <= 0:
                    continue
                pay = pkg.data[e["offset"]:e["offset"] + e["size"]]
                tr = sd.trailer_of(pay)
                if not tr or not (tr[1] & 0x40):
                    continue
                owner = pkg.exports[e["outer"] - 1]
                if kinds.get(owner["index"] + 1) == "State":
                    if owner["outer"] == ce["index"] + 1:
                        state_nets += 1
                elif owner["index"] == ce["index"] and pkg.name(owner["name"]) == cls:
                    nets.append((pkg.name(e["name"]), tr[4]))
            if not ents and not nets and not state_nets:
                continue
            row = {c: "" for c in COLUMNS}
            row.update({"package": pkg.package_name, "class": cls, "entries": str(len(ents)),
                        "if_entries": str(len(ifs)), "uncond": str(len(ents) - len(ifs)),
                        "net": str(len(nets)), "state_net": str(state_nets), "state_ffff": "0"})
            crow = chain.get((pkg.package_name.lower(), cls.lower()))
            payload = pkg.data[ce["offset"]:ce["offset"] + ce["size"]]
            starts, script_ok = [], False
            if crow is not None:
                stored = int(crow["script_store"])
                declared = int(crow["script_len"])
                stream = ur.script_slice(payload, crow)
                row.update({"stored": str(stored), "declared": str(declared)})
                if stream is not None and len(stream) == stored:
                    try:
                        starts, total, rootn = ur.class_condition_starts(stream, table)
                        row.update({"roots": str(rootn), "expanded": str(total)})
                        script_ok = (total == declared and len(starts) == len(ifs))
                    except Exception as exc:                       # noqa: BLE001 - recorded per row
                        row["script"] = "unreadable: %s" % exc
            elif not ifs:
                script_ok = True
            row["script"] = "1" if script_ok else "0"
            numeric = agree = differ = ffff = over = other = 0
            for fname, rep in nets:
                if rep == 0xFFFF:
                    ffff += 1
                    if has_ancestor_decl(pkg, ce, fname, system_dir):
                        over += 1
                    else:
                        other += 1
                    continue
                numeric += 1
                hits = [k for k, e in enumerate(ifs) if fname.lower() in e["names"]]
                if len(hits) == 1 and script_ok and hits[0] < len(starts) and starts[hits[0]] == rep:
                    agree += 1
                else:
                    differ += 1
            row.update({"numeric": str(numeric), "agree": str(agree), "numeric_differ": str(differ),
                        "ffff": str(ffff), "ffff_override": str(over), "ffff_other": str(other),
                        "state_ffff": str(state_nets)})
            # The same two-byte field on a replicated property record: a class-level property whose
            # `PropertyFlags & 0x20` carries the expanded start of the `if` condition of the entry naming it,
            # between its Category and its type reference (class_var_records: 318 records carry the bit).
            usp = _module("usp", "uscript-package.py")
            propset = usp.PROPERTY_KINDS | {"PointerProperty"}
            np_tot = np_agree = np_differ = np_unloc = 0
            for e in pkg.exports:
                if kinds.get(e["index"] + 1) not in propset or e["outer"] != ce["index"] + 1:
                    continue
                pay = pkg.data[e["offset"]:e["offset"] + e["size"]]
                _fv, fe = usp.prop_front(pay)
                pflags = int.from_bytes(pay[fe + 4:fe + 8], "little")
                if not (pflags & ur.PROP_NET):
                    continue
                _cat, off = sd.read_index(pay, fe + 8)
                val = int.from_bytes(pay[off:off + 2], "little")
                np_tot += 1
                nm = pkg.name(e["name"]).lower()
                hits = [k for k, en in enumerate(ifs) if nm in en["names"]]
                if len(hits) != 1 or not script_ok or hits[0] >= len(starts):
                    np_unloc += 1
                elif starts[hits[0]] == val:
                    np_agree += 1
                else:
                    np_differ += 1
            row.update({"net_props": str(np_tot), "net_prop_agree": str(np_agree),
                        "net_prop_differ": str(np_differ), "net_prop_unlocated": str(np_unloc)})
            ok = differ == 0 and other == 0 and agree == numeric and np_differ == 0
            if ifs and not script_ok:
                # No located class Script: the class record chain did not place this class at all
                # (`Engine.Powerups`), so the script is unmeasured rather than contradicted -- and it owns no
                # Net function whose RepOffset would need it; its replicated property records are unlocated too.
                row["verdict"] = "unlocated" if ok and not nets and not state_nets else "differ"
            else:
                row["verdict"] = "agree" if ok else "differ"
            rows.append(row)
    return rows


def write_csv(path, rows):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(COLUMNS)
        for r in rows:
            w.writerow([r.get(c, "") for c in COLUMNS])


def selftest():
    """Drive the stream reader and the condition comparison with synthetic inputs (no dump)."""
    sd = _module("sd", "uscript-dis.py")
    ur = _module("ur", "uscript-replication.py")
    table = sd.Table()
    # a `&&`-rooted condition -- StargateGame.GameObject's single condition (`Role == ROLE_Authority`)
    stream = bytes.fromhex("9a393a01d501393a24041647")
    starts, total, roots = ur.class_condition_starts(stream, table)
    if starts != [0] or total != 14 or roots != 2:
        print("FAIL uscript-repconditions: the && condition reads starts %r total %d roots %d"
              % (starts, total, roots))
        return False
    # a bare bool variable is `2d` then `01 <index>` as two roots; one condition starts at the `2d`
    stream2 = bytes.fromhex("2d010047")
    starts, total, roots = ur.class_condition_starts(stream2, table)
    if starts != [0] or total != 7 or roots != 3:
        print("FAIL uscript-repconditions: the bool condition reads starts %r total %d roots %d"
              % (starts, total, roots))
        return False
    base = ("class P extends Actor;\r\nreplication\r\n{\r\n\treliable if (Role == ROLE_Authority)\r\n"
            "\t\tFoo;\r\n}\r\n")
    same = base.replace("Foo;", "Foo, Bar;")
    if ur.condition_problem(base, same) is not None:
        print("FAIL uscript-repconditions: adding a name to an entry reads as a condition change")
        return False
    changed = base.replace("Role == ROLE_Authority", "Role != ROLE_Authority")
    if "changes replication condition" not in (ur.condition_problem(base, changed) or ""):
        print("FAIL uscript-repconditions: a changed condition is not refused")
        return False
    return True


def check(path):
    if not selftest():
        return 1
    if not os.path.exists(path):
        print("FAIL uscript-repconditions: %s is missing" % path)
        return 1
    n = 0
    with open(path, newline="", encoding="utf-8") as fh:
        rd = csv.DictReader(fh)
        if rd.fieldnames != COLUMNS:
            print("FAIL uscript-repconditions: the artifact's header is %r" % (rd.fieldnames,))
            return 1
        for row in rd:
            n += 1
            if row["verdict"] not in ("agree", "unlocated"):
                print("FAIL uscript-repconditions: %s.%s carries verdict %r"
                      % (row["package"], row["class"], row["verdict"]))
                return 1
            if row["verdict"] == "unlocated" and (int(row["if_entries"]) == 0 or int(row["net"]) != 0):
                print("FAIL uscript-repconditions: %s.%s is unlocated but carries %s conditions / %s Net functions"
                      % (row["package"], row["class"], row["if_entries"], row["net"]))
                return 1
            for col in ("numeric_differ", "ffff_other", "uncond", "net_prop_differ"):
                if row[col] != "0":
                    print("FAIL uscript-repconditions: %s.%s %s = %s"
                          % (row["package"], row["class"], col, row[col]))
                    return 1
            if (int(row["net_prop_agree"]) + int(row["net_prop_differ"])
                    + int(row["net_prop_unlocated"]) != int(row["net_props"])):
                print("FAIL uscript-repconditions: %s.%s net property offsets do not split into the records"
                      % (row["package"], row["class"]))
                return 1
            if row["verdict"] == "agree" and row["net_prop_unlocated"] != "0":
                print("FAIL uscript-repconditions: %s.%s agrees with an unlocated replicated property"
                      % (row["package"], row["class"]))
                return 1
            if int(row["numeric"]) != int(row["agree"]):
                print("FAIL uscript-repconditions: %s.%s numeric %s != agree %s"
                      % (row["package"], row["class"], row["numeric"], row["agree"]))
                return 1
            if int(row["if_entries"]) > 0 and row["script"] != "1" and row["verdict"] != "unlocated":
                print("FAIL uscript-repconditions: %s.%s has %s conditions and no located script"
                      % (row["package"], row["class"], row["if_entries"]))
                return 1
    print("ok   uscript-repconditions: %d classes; class scripts and RepOffset agree" % n)
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--census", metavar="SYSTEM", help="the dump's System directory to walk")
    ap.add_argument("--chain", default=os.path.join(ROOT, "inventory", "class_record_chain.csv"))
    ap.add_argument("-o", "--out", default="inventory")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    path = os.path.join(args.out, "rep_conditions.csv") if args.out else \
        os.path.join(ROOT, "inventory", "rep_conditions.csv")
    if args.check:
        if not os.path.isabs(path):
            path = os.path.join(ROOT, path)
        return check(path)
    if not args.census:
        print("FAIL uscript-repconditions: --census SYSTEM or --check is required")
        return 2
    rows = census(args.census, args.chain if os.path.isabs(args.chain) or os.path.exists(args.chain)
                  else os.path.join(ROOT, args.chain))
    write_csv(path, rows)
    tally = collections.Counter(r["verdict"] for r in rows)
    num = sum(int(r["numeric"]) for r in rows)
    fff = sum(int(r["ffff"]) for r in rows)
    st = sum(int(r["state_net"]) for r in rows)
    print("%d class row(s): %s; %d class-level Net with a condition offset, %d with 0xffff, %d state-nested"
          % (len(rows), ", ".join("%s %d" % kv for kv in sorted(tally.items())), num, fff, st))
    print("wrote %s" % path)
    return 0 if tally["differ"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
