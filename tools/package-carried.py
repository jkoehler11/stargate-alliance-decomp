#!/usr/bin/env python3
"""The payloads a whole-package emit does not write from the emitter, joined to the disassembler's census.

`tools/uscript-package.py` writes every `Function` payload from the emitter's body or from the **native relay
rule** (one `NativeParm` per parameter, read off the export's `Children` chain) -- 11,689 emitter bodies (the
11,687 scripted bodies `locate()` places plus the two scripted `==` operator bodies of `Engine.MaplistRecord`,
whose front names the operator symbol) and 783 relays (the 673 scriptless natives plus the 110 `native` operator
declarations), none carried (`docs/COMPILE.md`). Two committed artifacts carry both sides of that split:

* `inventory/package_emit.csv` -- per package: `functions`, `emitted`, `relays`, `carried`;
* `inventory/matching_baseline.csv` -- the disassembler's census, per package: `functions`, `scripted`,
  `scriptless`, `refused`, `operator`, `unaligned`, `other` (`tools/uscript-dis.py --baseline SYSTEM`).

If the writer and the census are the same walk, then for every package `emitted == scripted + operator_bodies`
(the census's `operator` status counts a scripted operator declaration with the relays, so the writer's own
`operator_bodies` column is the difference) and `relays + operator_bodies + carried` is exactly the sum of the
non-scripted statuses. This tool makes that join a gate rather than a sentence, and writes the result to
`inventory/package_carried.csv`. It reads only the two committed CSVs: no dump
and no writes under `--check`.

    make package-carried                # writes inventory/package_carried.csv
    make ci                             # tools/package-carried.py --check
"""

import argparse
import csv
import os
import sys

ROOT = os.environ.get("SG1_ROOT") or (os.getcwd() if os.path.exists(os.path.join(os.getcwd(), "tools", "ue2pkg.py"))
                                      else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
COLUMNS = ["package", "functions", "functions_baseline", "emitted", "scripted", "relays", "operator_bodies",
           "carried", "scriptless", "operator", "refused", "unaligned", "other", "expected_nonemitted", "verdict"]
STATUSES = ("scriptless", "operator", "refused", "unaligned", "other")


def read(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def as_int(v):
    v = (v or "").strip()
    return int(v) if v.lstrip("-").isdigit() else 0


def join(emit_rows, base_rows):
    """One row per package: the writer's counts beside the census's, and whether they agree."""
    base = {r["package"].strip().lower(): r for r in base_rows}
    rows = []
    for e in emit_rows:
        pkg = e["package"].strip()
        b = base.get(pkg.lower())
        if b is None:
            rows.append({c: "" for c in COLUMNS} | {"package": pkg,
                                                    "verdict": "no baseline row for this package"})
            continue
        statuses = {s: as_int(b.get(s)) for s in STATUSES}
        expected = sum(statuses.values())
        row = {
            "package": pkg,
            "functions": as_int(e.get("functions")),
            "functions_baseline": as_int(b.get("functions")),
            "emitted": as_int(e.get("emitted")),
            "scripted": as_int(b.get("scripted")),
            "relays": as_int(e.get("relays")),
            "operator_bodies": as_int(e.get("operator_bodies")),
            "carried": as_int(e.get("carried")),
            "scriptless": statuses["scriptless"],
            "operator": statuses["operator"],
            "refused": statuses["refused"],
            "unaligned": statuses["unaligned"],
            "other": statuses["other"],
            "expected_nonemitted": expected,
        }
        ok = (row["functions"] == row["functions_baseline"]
              and row["emitted"] == row["scripted"] + row["operator_bodies"]
              and row["relays"] + row["operator_bodies"] + row["carried"] == expected)
        row["verdict"] = "ok" if ok else "differs"
        rows.append(row)
    return rows


def check(_args):
    emit_path = os.path.join(ROOT, "inventory", "package_emit.csv")
    base_path = os.path.join(ROOT, "inventory", "matching_baseline.csv")
    for path in (emit_path, base_path):
        if not os.path.exists(path):
            print("FAIL package-carried: no %s" % path)
            return 1
    emit_rows, base_rows = read(emit_path), read(base_path)
    if len(emit_rows) != 18 or len(base_rows) != 18:
        print("FAIL package-carried: %d emit rows, %d baseline rows, want 18 of each"
              % (len(emit_rows), len(base_rows)))
        return 1
    if "relays" not in emit_rows[0]:
        print("FAIL package-carried: inventory/package_emit.csv has no relays column (regenerate it)")
        return 1
    rows = join(emit_rows, base_rows)
    bad = [r for r in rows if r["verdict"] != "ok"]
    if bad:
        print("FAIL package-carried: %d package(s) where relays + operator bodies + carried is not the census's "
              "non-scripted sum: %s"
              % (len(bad), [(r["package"], r["relays"], r["operator_bodies"], r["carried"], r["expected_nonemitted"])
                            for r in bad[:4]]))
        return 1
    if sum(r["relays"] + r["operator_bodies"] + r["carried"] for r in rows) != sum(
            r["scriptless"] + r["operator"] + r["refused"] + r["unaligned"] + r["other"] for r in rows):
        print("FAIL package-carried: the totals do not reconcile")
        return 1
    path = os.path.join(ROOT, "inventory", "package_carried.csv")
    if os.path.exists(path):
        have = read(path)
        if [[str(r.get(c, "")) for c in COLUMNS] for r in have] != [[str(r[c]) for c in COLUMNS] for r in rows]:
            print("FAIL package-carried: inventory/package_carried.csv is not this join")
            return 1
    total = sum(r["relays"] + r["operator_bodies"] + r["carried"] for r in rows)
    print("ok   package-carried: %d non-emitted over 18 packages = %d relay(s) + %d scripted operator body(ies) + "
          "%d carried = %d scriptless + %d operator + %d refused + %d unaligned + %d other"
          % (total, sum(r["relays"] for r in rows), sum(r["operator_bodies"] for r in rows),
             sum(r["carried"] for r in rows),
             sum(r["scriptless"] for r in rows), sum(r["operator"] for r in rows),
             sum(r["refused"] for r in rows), sum(r["unaligned"] for r in rows), sum(r["other"] for r in rows)))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("-o", "--out", default=os.path.join(ROOT, "inventory"))
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        return check(args)
    emit_path = os.path.join(ROOT, "inventory", "package_emit.csv")
    base_path = os.path.join(ROOT, "inventory", "matching_baseline.csv")
    rows = join(read(emit_path), read(base_path))
    os.makedirs(args.out, exist_ok=True)
    path = os.path.join(args.out, "package_carried.csv")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, COLUMNS, lineterminator="\r\n")
        w.writeheader()
        w.writerows(rows)
    print("%-20s %6s %7s %7s %5s %5s %6s  %s"
          % ("package", "fns", "emitted", "relays", "opbod", "car", "expect", "kinds"))
    for r in rows:
        kinds = " ".join("%s %d" % (s, r[s]) for s in STATUSES if r[s])
        print("%-20s %6s %7d %7d %5d %5d %6s  %-30s %s"
              % (r["package"], r["functions"], r["emitted"], r["relays"], r["operator_bodies"],
                 r["carried"], r["expected_nonemitted"], kinds, r["verdict"]))
    print("%d relay(s) + %d carried of %d functions over %d packages"
          % (sum(r["relays"] for r in rows), sum(r["carried"] for r in rows),
             sum(r["functions"] for r in rows), len(rows)))
    print("wrote " + path)
    return 0 if all(r["verdict"] == "ok" for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
