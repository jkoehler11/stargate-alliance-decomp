#!/usr/bin/env python3
"""Diff the *types* of the declarations the fork shares with stock UE2.5 (PLAN 4.8x).

`tools/stock-decl-diff.py` diffs declaration **names**: which vars, functions, states and structs each
side carries. That measurement cannot see the change the compile loop actually trips on, because a
property that keeps its name and changes its type is `same` there -- and the 3374 compiler's first two
errors on the fork's own sources are both that (`BeamEndPoint.ActorTag` read as `string`,
`ParticleEmitter.Opacity` missing from the 126 runtime). This tool reads the same `ScriptText` on both
sides at **type level**: every `var` statement and every `struct` member, each side's declared type
normalised to the property class the compiler would emit.

    python3 tools/stock-type-diff.py --dump $(SYSTEM_DIR) \
        --stock 3374=$(WORK)/ut2004/patch/System \
        --stock 126=$(HOME)/sg1/tools/ue2rt/x/System -o inventory
    python3 tools/stock-type-diff.py --check          # committed artifacts, no trees needed

`--stock` may be repeated; the first is the diff base and the rest are only consulted for a class the
base does not carry (the 126 rows). A row is written where a property exists on both sides and either
its canonical type or the property class it maps to differs, so a spelling-only difference (`array<name>`
against `array < name >`) is not a row.

Artifacts:
  inventory/stock_type_diff.csv     one row per property whose type differs
  inventory/stock_type_summary.csv  one row per total (the doc's table is rendered from it)
  inventory/stock_type_probes.csv   the named compile-loop properties, on every tree that carries them

Nothing game-derived is written: types, names and verdicts only; the texts stay in the dump and the
stock trees.
"""
import argparse
import collections
import csv
import glob
import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import ue2pkg  # noqa: E402


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


decls = _load("uscript_decls", os.path.join(ROOT, "tools", "uscript-decls.py"))

PACKAGE_CASE = {"gameplay": "GamePlay"}
MODIFIERS = frozenset("""
config globalconfig localized private protected public const transient native noexport
editinlinenotify editinline editconst editconstarray editfixedsize instanced databinding
input export travel deprecated duplicatetransient interp repnotify notforconsole editoronly
automated cache noclear privatestate init serializetext nativereplication edfindable editinlineuse noimport nativereplication duplicateTransient
""".split())
SCALAR_KIND = {
    "bool": "BoolProperty", "byte": "ByteProperty", "int": "IntProperty", "float": "FloatProperty",
    "string": "StrProperty", "name": "NameProperty", "pointer": "PointerProperty",
    "interface": "InterfaceProperty", "coords": "StructProperty", "vector": "StructProperty",
    "rotator": "StructProperty", "color": "StructProperty", "plane": "StructProperty",
    "scale": "StructProperty", "range": "StructProperty", "rangevector": "StructProperty",
    "guid": "StructProperty", "matrix": "StructProperty", "box": "StructProperty",
    "twopointer": "StructProperty", "compressedposition": "StructProperty",
    "pointregion": "StructProperty", "quat": "StructProperty",
}
OPENERS = "([{"
CLOSERS = ")]}"


def canon(tokens):
    """A type expression's tokens as one canonical, case-folded string.

    `<...>` is kept as one unit so `array<name>` and `class<Actor>` are one spelling each; a modifier
    that slipped past the statement split is dropped rather than becoming part of the type. Type names
    are case-folded (UnrealScript is case-insensitive) but their spelling is otherwise kept: the stock
    tree's `FOctreeNode` and the fork's `OctreeNode` are different declarations here, and the change
    class says which kind of difference that is.
    """
    low = [t for t in tokens if t.lower() not in MODIFIERS]
    if not low:
        return ""
    s = ""
    for t in low:
        if t in ("<", ">", ".", ",", "*"):
            s += t
        else:
            if s and not s.endswith(("<", ".", "*")):
                s += " "
            s += t.lower()
    return s.strip()


def base_name(type_name):
    """The name inside a container type, or the type's own last word: what a type *names*."""
    if "<" in type_name:
        inner = type_name.split("<", 1)[1].rstrip(">")
        return inner
    return type_name.split(" ")[-1]


def property_kind(type_name, fixed_array):
    """The UE2 property class a declared type compiles to (the export class, not the spelling)."""
    if not type_name:
        return "UnknownProperty"
    if type_name.startswith("array<"):
        return "ArrayProperty"
    if type_name.startswith("class<"):
        return "ClassProperty"
    if type_name.startswith("map<"):
        return "MapProperty"
    if type_name.startswith("delegate<") or type_name.startswith("delegate "):
        return "DelegateProperty"
    if type_name.startswith("struct "):
        return "StructProperty"
    if type_name.startswith("enum "):
        return "ByteProperty"
    if type_name == "class":
        return "ClassProperty"
    if type_name.startswith("delegate "):
        return "DelegateProperty"
    head = type_name.split(" ")[0].split("<")[0]
    # a fixed array is not a property class in this build: `byte Data[1024]` compiles to one
    # `UByteProperty` whose array dimension is recorded beside it (`inventory/value_layouts.csv`: the
    # element's rule repeated ArrayDim times), so the element's class is what the record carries and
    # the dimension is the `fixed` column's job.
    return SCALAR_KIND.get(head, "ObjectProperty")


def split_parts(seg):
    """Split a `var` statement's tokens on top-level commas, keeping group tokens in place."""
    parts, cur, depth = [], [], 0
    for kind, val in seg:
        if kind == "op" and val in OPENERS:
            depth += 1
        elif kind == "op" and val in CLOSERS:
            depth -= 1
        if kind == "op" and val == "," and depth == 0:
            parts.append(cur)
            cur = []
            continue
        cur.append((kind, val))
    parts.append(cur)
    return parts


def part_type(part):
    """(name, canonical type, is_fixed_array) for one comma part of a `var` statement.

    The name is the last word of the part (the same rule the name-level read uses) and the type is
    everything before it, *with* its punctuation: `array<FOctreeNode>` is only readable if `<`, `>` and
    `.` survive, which is why the type is taken from the raw tokens rather than from the word list.
    """
    toks, fixed = [], False
    i = 0
    while i < len(part):
        kind, val = part[i]
        if kind == "op" and val == "[":
            fixed = True
            i = decls.skip_group(part, i)
            continue
        if kind == "op" and val in "()":
            i = decls.skip_group(part, i)
            continue
        toks.append((kind, val))
        i += 1
    word_at = [n for n, (k, _v) in enumerate(toks) if k in ("ident", "keyword")]
    if not word_at:
        return None
    ni = word_at[-1]
    name = toks[ni][1]
    type_name = canon([v for _k, v in toks[:ni]])
    return (name, type_name, fixed)


def read_var_statement(toks, i):
    """`toks[i]` is a `var` keyword. Returns ([(name, canon_type, is_fixed_array)], next_index).

    `var int A, B;` declares two properties of one type, so a later part with no type of its own
    inherits the first part's -- reading each part alone would leave `B` untyped and unjoinable.
    """
    seg = []
    j = i + 1
    while j < len(toks):
        kind, val = toks[j]
        if kind == "op" and val == ";":
            break
        if kind == "op" and val in OPENERS:
            end = decls.skip_group(toks, j)
            seg.extend(toks[j:end])
            j = end
            continue
        if kind == "keyword" and val.lower() == "enum" and j + 1 < len(toks):
            end = None
            for m in range(j + 1, len(toks)):
                if toks[m] == ("op", "{"):
                    end = m
                    break
                if toks[m] == ("op", ";"):
                    break
            if end is not None and toks[j + 1][0] in ("ident", "keyword"):
                seg.append(("keyword", "enum"))
                seg.append(("ident", toks[j + 1][1]))
                j = decls.skip_group(toks, end)
                continue
        seg.append((kind, val))
        j += 1
    out, first_type = [], None
    for part in split_parts(seg):
        got = part_type(part)
        if got is None:
            continue
        name, type_name, fixed = got
        if not type_name:
            type_name = first_type or ""
        elif first_type is None:
            first_type = type_name
        out.append((name, type_name, fixed))
    return out, j + 1


def read_body_vars(toks, start=0, stop=None):
    """Every `var` statement at this token range's own brace level."""
    stop = len(toks) if stop is None else stop
    out = []
    i = start
    while i < stop:
        kind, val = toks[i]
        if kind == "op" and val in OPENERS:
            i = decls.skip_group(toks, i)
            continue
        if kind == "keyword" and val.lower() == "var":
            got, i = read_var_statement(toks, i)
            out.extend(got)
            continue
        i += 1
    return out, i


def read_structs(toks, prefix=""):
    """Class-scope struct members, as (path, field, canon_type, is_fixed_array).

    A struct's own name is not the property's type: `BeamEndPoints[i].ActorTag` is a member of the
    `BeamEndPoint` struct, so the member is recorded under the struct's name and joined across trees
    by that path. Structs nested in a struct are recorded with their own dotted path.
    """
    out = []
    i = 0
    while i < len(toks):
        kind, val = toks[i]
        if kind == "op" and val in OPENERS:
            i = decls.skip_group(toks, i)
            continue
        if kind == "keyword" and val.lower() == "struct":
            j = i + 1
            name = None
            while j < len(toks) and toks[j][0] in ("ident", "keyword"):
                w = toks[j][1]
                if w.lower() in MODIFIERS:
                    j += 1
                    continue
                if w.lower() == "extends":
                    j += 2
                    break
                name = w
                j += 1
                break
            while j < len(toks) and not (toks[j] == ("op", "{")):
                if toks[j] == ("op", ";"):
                    break
                j += 1
            if name and j < len(toks) and toks[j] == ("op", "{"):
                end = decls.skip_group(toks, j)
                body = toks[j + 1:end - 1]
                path = "%s%s" % (prefix, name)
                fields, _ = read_body_vars(body)
                for fname, ftype, fixed in fields:
                    out.append((path, fname, ftype, fixed))
                out.extend(read_structs(body, path + "."))
                i = end
                continue
        i += 1
    return out


def read_tree(system_dir, packages=None):
    """(package, class) -> {super, vars, structs, chars} over one package directory's ScriptText."""
    rows, census = {}, collections.Counter()
    for path in sorted(glob.glob(os.path.join(system_dir, "*.u"))):
        package = os.path.basename(path)[:-2]
        package = PACKAGE_CASE.get(package.lower(), package)
        if packages is not None and package not in packages:
            continue
        pkg = ue2pkg.Package(path)
        pkg.read_names()
        pkg.read_imports()
        pkg.read_exports()
        census["package v%d" % pkg.version] += 1
        for e in pkg.exports:
            if pkg.class_name_of(e) != "Class":
                continue
            name = pkg.name(e["name"])
            try:
                text = pkg.script_text(e)
            except ValueError:
                census["unreadable text"] += 1
                continue
            if text is None:
                census["class without text"] += 1
                continue
            toks = decls.tokens_of(text)
            if toks is None:
                census["unlexable text"] += 1
                continue
            toks = decls.unbuilt_removed(toks)
            cls, sup = decls.header(toks, name)
            if cls is None:
                census["no header"] += 1
                continue
            variables, _ = read_body_vars(toks)
            names, ambiguous = {}, set()
            for vname, vtype, fixed in variables:
                key = vname.lower()
                if key in names and names[key][1] != vtype:
                    # two live declarations of one name with different types (an `#ifdef` pair the build
                    # guard did not remove): the text cannot say which is compiled, so the row is not
                    # decidable this way and is counted rather than joined
                    ambiguous.add(key)
                names.setdefault(key, (vname, vtype, fixed))
            for key in ambiguous:
                names[key] = (names[key][0], None, False)
            fields = {}
            for owner, fname, ftype, fixed in read_structs(toks):
                fields.setdefault((owner.lower(), fname.lower()), (owner, fname, ftype, fixed))
            rows[(package, name.lower())] = {"class": cls, "super": sup or "", "vars": names,
                                            "structs": fields, "chars": len(text)}
            census["parsed"] += 1
    return rows, census


def change_class(kind_ours, kind_stock, t_ours, t_stock, fixed_ours=False, fixed_stock=False):
    """What kind of difference one row is: the property class, the named type, or only its spelling."""
    if kind_ours == kind_stock and t_ours == t_stock and fixed_ours != fixed_stock:
        return "fixed-array"
    if kind_ours != kind_stock:
        return "%s->%s" % (kind_ours, kind_stock)
    if "pointer<" in t_stock and "pointer<" not in t_ours:
        # the stock text names the C++ type a native pointer targets; the fork's text does not
        return "pointer-target"
    a, b = base_name(t_ours), base_name(t_stock)
    if a == b:
        return "spelling"
    strip_f = lambda s: s[1:] if s.startswith("f") else s
    if strip_f(a) == strip_f(b):
        return "f-prefix"
    if kind_ours == "ArrayProperty":
        return "element-type"
    if kind_ours == "StructProperty":
        return "struct-retype"
    if kind_ours in ("ObjectProperty", "ClassProperty"):
        return "object-class"
    return "scalar-retype"


COMPILED = os.path.join(ROOT, "inventory", "class_properties.csv")
_COMPILED_CACHE = {}


def load_compiled(path):
    """(package, class, property) -> the property class the fork's own package records.

    The stock trees ship text only, so their property class is derived from the type; the fork's packages
    carry the compiled record, and where one exists it is the authority -- a native struct name
    (`ActorRenderDataPtr`) is a `StructProperty` there and only a word in the text.
    """
    if not path or not os.path.exists(path):
        return {}
    if path in _COMPILED_CACHE:
        return _COMPILED_CACHE[path]
    out = {}
    with open(path, newline="") as fh:
        for r in csv.DictReader(fh):
            kind = r["kind"]
            if kind.startswith("U"):
                kind = kind[1:]
            out[(r["package"].lower(), r["class"].lower(), r["property"].lower())] = kind
    _COMPILED_CACHE[path] = out
    return out


DIFF_FIELDS = ["package", "class", "scope", "owner", "property", "type_ours", "type_stock",
               "fixed_ours", "fixed_stock", "kind_ours", "kind_stock", "compiled_ours", "text_kind_note",
               "change", "stock_package"]


def build(dump, trees, primary, probes, compiled_path=None):
    labels = [label for label, _ in trees]
    compiled = load_compiled(compiled_path)

    def text_kind_note(t, fixed, compiled_kind):
        """Why a text-derived class and the package's own record can disagree, or ""."""
        if not compiled_kind:
            return ""
        kind = property_kind(t, fixed)
        if kind == compiled_kind:
            return ""
        if fixed:
            return "array-dim"
        head = t.split("<")[0].split(" ")[-1].split(".")[-1]
        if compiled_kind == "ByteProperty" and "<" not in t and " " not in t:
            # a bare identifier is an enum or an object type; only the package says which
            return "enum-name"
        if compiled_kind == "StructProperty":
            return "native-struct"
        return "unexplained"

    ours, ours_census = read_tree(dump)
    stock, stock_census = {}, {}
    for label, path in trees:
        stock[label], stock_census[label] = read_tree(path)
    shared = {pkg for pkg, _ in ours} & {pkg for pkg, _ in stock[primary]}
    counts = collections.Counter()
    rows = []
    probe_rows = []
    for key in sorted(ours, key=lambda k: (k[0], k[1])):
        package, _cls = key
        if package not in shared:
            continue
        present = [label for label in labels if key in stock[label]]
        if not present:
            continue
        base_label = primary if primary in present else present[0]
        base = stock[base_label][key]
        mine = ours[key]
        counts["classes_compared"] += 1
        if base_label != primary:
            counts["classes_secondary"] += 1
        for lname, (vname, vtype, fixed) in mine["vars"].items():
            if lname not in base["vars"]:
                continue
            _svname, svtype, sfixed = base["vars"][lname]
            if vtype is None or svtype is None:
                counts["vars_ambiguous_text"] += 1
                continue
            k_ours = property_kind(vtype, fixed)
            k_stock = property_kind(svtype, sfixed)
            comp = compiled.get((package.lower(), mine["class"].lower(), vname.lower()), "")
            note = text_kind_note(vtype, fixed, comp)
            counts["vars_compared"] += 1
            if comp:
                counts["vars_with_a_compiled_record"] += 1
                counts["text_kind_" + (note or "agrees")] += 1
            if k_ours == k_stock and vtype == svtype and fixed == sfixed:
                counts["vars_same"] += 1
                continue
            counts["vars_differ"] += 1
            ch = change_class(k_ours, k_stock, vtype, svtype, fixed, sfixed)
            counts["change_" + ch] += 1
            rows.append({"package": package, "class": mine["class"], "scope": "var", "owner": "",
                         "property": vname, "type_ours": vtype, "type_stock": svtype,
                         "fixed_ours": "yes" if fixed else "no",
                         "fixed_stock": "yes" if sfixed else "no",
                         "kind_ours": k_ours, "kind_stock": k_stock,
                         "compiled_ours": comp, "text_kind_note": note, "change": ch,
                         "stock_package": base_label})
        for fkey, (owner, fname, ftype, fixed) in mine["structs"].items():
            if fkey not in base["structs"]:
                continue
            _so, _sf, sftype, sfixed = base["structs"][fkey]
            k_ours, k_stock = property_kind(ftype, fixed), property_kind(sftype, sfixed)
            counts["struct_fields_compared"] += 1
            if k_ours == k_stock and ftype == sftype and fixed == sfixed:
                counts["struct_fields_same"] += 1
                continue
            counts["struct_fields_differ"] += 1
            ch = change_class(k_ours, k_stock, ftype, sftype, fixed, sfixed)
            counts["change_" + ch] += 1
            rows.append({"package": package, "class": mine["class"], "scope": "struct", "owner": owner,
                         "property": fname, "type_ours": ftype, "type_stock": sftype,
                         "fixed_ours": "yes" if fixed else "no",
                         "fixed_stock": "yes" if sfixed else "no",
                         "kind_ours": k_ours, "kind_stock": k_stock, "compiled_ours": "",
                         "text_kind_note": "", "change": ch, "stock_package": base_label})
    seen = set()
    for r in rows:
        seen.add((r["package"], r["class"].lower()))
    counts["classes_with_a_type_difference"] = len(seen)
    rows.sort(key=lambda r: (r["package"], r["class"].lower(), r["scope"], r["owner"].lower(),
                             r["property"].lower()))
    # the named compile-loop properties, on every tree -- including the trees that do not carry them,
    # because "the 126 runtime has no `Opacity`" is a row this artifact has to be able to state.
    for spec in probes:
        parts = spec.split(".")
        cls_name = parts[0]
        for label in ["fork"] + labels:
            tree = ours if label == "fork" else stock[label]
            hits = [(key, row) for key, row in tree.items() if row["class"].lower() == cls_name.lower()]
            if not hits:
                probe_rows.append({"probe": spec, "side": label, "package": "-", "type": "",
                                   "fixed": "", "kind": "no-class"})
                continue
            got, t, fixed, wk = None, "", False, ""
            for key, row in hits:
                if len(parts) == 2:
                    if parts[1].lower() in row["vars"]:
                        _n, t, fixed = row["vars"][parts[1].lower()]
                        got, wk = key, property_kind(t, fixed)
                        break
                elif len(parts) == 3:
                    owner, field = parts[1], parts[2]
                    owners = [owner]
                    if owner.lower() in row["vars"]:
                        owners.append(base_name(row["vars"][owner.lower()][1]))
                    for cand in owners:
                        v = row["structs"].get((cand.lower(), field.lower()))
                        if v:
                            _o, _f, t, fixed = v
                            got, wk = key, property_kind(t, fixed)
                            break
                    if got:
                        break
            if got is None:
                probe_rows.append({"probe": spec, "side": label, "package": hits[0][0][0],
                                   "type": "", "fixed": "", "kind": "absent"})
            else:
                probe_rows.append({"probe": spec, "side": label, "package": got[0], "type": t,
                                   "fixed": "yes" if fixed else "no", "kind": wk})
    order = ["fork"] + labels
    probe_rows.sort(key=lambda r: (r["probe"], order.index(r["side"])))
    summary = summarize(rows, counts, ours_census, stock_census, labels, primary, shared, len(ours))
    return rows, summary, probe_rows


def summarize(rows, counts, ours_census, stock_census, labels, primary, shared, n_ours):
    out = []

    def add(metric, value, detail=""):
        out.append({"metric": metric, "value": value, "detail": detail})

    add("packages_shared", len(shared), ",".join(sorted(shared)))
    add("classes_ours", n_ours, "all 18 packages")
    add("classes_compared", counts["classes_compared"], "a class both sides carry text for")
    add("classes_secondary", counts["classes_secondary"], "no class in the base stock; read against a later one")
    add("vars_compared", counts["vars_compared"], "a property name both sides declare")
    add("vars_same", counts["vars_same"], "same canonical type and property class")
    add("vars_differ", counts["vars_differ"], "one row each in stock_type_diff.csv")
    add("vars_ambiguous_text", counts["vars_ambiguous_text"], "declared twice with two types; not joined")
    add("vars_with_a_compiled_record", counts["vars_with_a_compiled_record"],
        "the fork's own package record for the property")
    for key in ("agrees", "array-dim", "enum-name", "native-struct", "unexplained"):
        add("text_kind_%s" % key, counts["text_kind_" + key],
            "text-derived class against the compiled record" if key == "agrees" else
            "text class differs, explained" if key != "unexplained" else "text class differs, not explained")
    add("struct_fields_compared", counts["struct_fields_compared"], "a struct member both sides declare")
    add("struct_fields_same", counts["struct_fields_same"], "")
    add("struct_fields_differ", counts["struct_fields_differ"], "")
    add("classes_with_a_type_difference", counts["classes_with_a_type_difference"], "")
    for ch in sorted(k for k in counts if k.startswith("change_")):
        add("change_" + ch[len("change_"):], counts[ch], "rows by change class")
    for label in [primary] + [l for l in labels if l != primary]:
        for k, v in sorted(stock_census[label].items()):
            add("census_%s_%s" % (label, k.replace(" ", "_")), v, "")
    for k, v in sorted(ours_census.items()):
        add("census_dump_%s" % k.replace(" ", "_"), v, "")
    return out


def write_csv(path, fields, rows):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow(r)


def check(out_dir):
    """Validate the committed artifacts without the dump: shape, joins and summary agreement."""
    path = os.path.join(out_dir, "stock_type_diff.csv")
    with open(path, newline="") as fh:
        rows = list(csv.DictReader(fh))
    problems = []
    seen = set()
    for n, r in enumerate(rows, 2):
        key = (r["package"], r["class"].lower(), r["scope"], r["owner"].lower(), r["property"].lower())
        if key in seen:
            problems.append("line %d: duplicate row %s" % (n, key))
        seen.add(key)
        if r["scope"] not in ("var", "struct"):
            problems.append("line %d: scope %r" % (n, r["scope"]))
        if r["scope"] == "struct" and not r["owner"]:
            problems.append("line %d: struct row without an owner" % n)
        if r["scope"] == "var" and r["owner"]:
            problems.append("line %d: var row with an owner" % n)
        if (r["kind_ours"] == r["kind_stock"] and r["type_ours"] == r["type_stock"]
                and r["fixed_ours"] == r["fixed_stock"]):
            problems.append("line %d: row whose two sides agree" % n)
        for side in ("ours", "stock"):
            if r["fixed_" + side] not in ("yes", "no"):
                problems.append("line %d: fixed_%s %r" % (n, side, r["fixed_" + side]))
                continue
            want = property_kind(r["type_" + side], r["fixed_" + side] == "yes")
            if r["kind_" + side] != want:
                problems.append("line %d: kind_%s %r, but %r + fixed=%s is %s"
                                % (n, side, r["kind_" + side], r["type_" + side], r["fixed_" + side], want))
        expected = change_class(r["kind_ours"], r["kind_stock"], r["type_ours"], r["type_stock"],
                                r["fixed_ours"] == "yes", r["fixed_stock"] == "yes")
        if r["change"] != expected:
            problems.append("line %d: change %r, computed %r" % (n, r["change"], expected))
        for field in ("type_ours", "type_stock", "kind_ours", "kind_stock"):
            if not r[field]:
                problems.append("line %d: empty %s" % (n, field))
    with open(os.path.join(out_dir, "stock_type_summary.csv"), newline="") as fh:
        summary = {r["metric"]: r["value"] for r in csv.DictReader(fh)}
    for key, value in (("vars_differ", summary.get("vars_differ")), ("struct_fields_differ", summary.get("struct_fields_differ"))):
        if value is None:
            problems.append("summary has no %s" % key)
    nvar = sum(1 for r in rows if r["scope"] == "var")
    nstruct = len(rows) - nvar
    if summary.get("vars_differ") not in (None, str(nvar)):
        problems.append("summary vars_differ %s, rows %d" % (summary.get("vars_differ"), nvar))
    if summary.get("struct_fields_differ") not in (None, str(nstruct)):
        problems.append("summary struct_fields_differ %s, rows %d" % (summary.get("struct_fields_differ"), nstruct))
    compiled = load_compiled(COMPILED)
    if compiled:
        for n, r in enumerate(rows, 2):
            if r["scope"] != "var":
                if r.get("compiled_ours"):
                    problems.append("line %d: a struct row with a compiled record" % n)
                continue
            got = compiled.get((r["package"].lower(), r["class"].lower(), r["property"].lower()), "")
            if got != r.get("compiled_ours", ""):
                problems.append("line %d: compiled_ours %r, the package says %r"
                                % (n, r.get("compiled_ours"), got))
            if got and got != r["kind_ours"] and not r.get("text_kind_note"):
                problems.append("line %d: text class %r, package %r, no note" % (n, r["kind_ours"], got))
            if got and got == r["kind_ours"] and r.get("text_kind_note"):
                problems.append("line %d: classes agree but a note is set" % n)
    else:
        problems.append("the compiled property table is missing: %s" % COMPILED)
    with open(os.path.join(out_dir, "stock_type_probes.csv"), newline="") as fh:
        probes = list(csv.DictReader(fh))
    if not probes:
        problems.append("no probe rows")
    for r in probes:
        if r["kind"] not in ("absent", "no-class"):
            if not r["type"]:
                problems.append("probe %s/%s: %r without a type" % (r["probe"], r["side"], r["kind"]))
            else:
                want = property_kind(r["type"], r.get("fixed") == "yes")
                if r["kind"] != want:
                    problems.append("probe %s/%s: kind %r, computed %r" % (r["probe"], r["side"], r["kind"], want))
    for spec in sorted({r["probe"] for r in probes}):
        if not any(r["probe"] == spec and r["side"] == "fork" for r in probes):
            problems.append("probe %s has no fork row" % spec)
        if not any(r["probe"] == spec and r["side"] == "fork" and r["kind"] != "no-class" for r in probes):
            problems.append("probe %s names a class the fork does not carry" % spec)
    if problems:
        for p in problems[:20]:
            print("FAIL stock-type-diff: %s" % p)
        return 1
    print("ok stock-type-diff: %d rows (%d var, %d struct), %d probes" % (len(rows), nvar, nstruct, len(probes)))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dump", help="the fork's System directory")
    ap.add_argument("--stock", action="append", default=[], metavar="LABEL=DIR",
                    help="a stock tree's System directory; the first is the diff base")
    ap.add_argument("--primary", default="3374", help="the stock label to diff against (default 3374)")
    ap.add_argument("-o", "--out", default="inventory")
    ap.add_argument("--probe", action="append", default=[], metavar="Class.Property",
                    help="a property to report on every tree (repeatable)")
    ap.add_argument("--compiled", default=COMPILED, metavar="CSV",
                    help="the fork's compiled property table (default inventory/class_properties.csv); "
                         "where a property is in it, its property class is used for the fork's side")
    ap.add_argument("--check", action="store_true", help="validate the committed artifacts, no trees")
    args = ap.parse_args(argv)
    if args.check:
        return check(args.out)
    trees = []
    for spec in args.stock:
        label, _, path = spec.partition("=")
        if not path:
            ap.error("--stock wants LABEL=DIR, got %r" % spec)
        trees.append((label, os.path.expanduser(path)))
    if not args.dump or not trees:
        ap.error("--dump and at least one --stock are required (or --check)")
    probes = args.probe or ["BeamEmitter.BeamEndPoints.ActorTag", "ParticleEmitter.Opacity"]
    rows, summary, probe_rows = build(os.path.expanduser(args.dump), trees, args.primary, probes,
                                      os.path.expanduser(args.compiled))
    os.makedirs(args.out, exist_ok=True)
    write_csv(os.path.join(args.out, "stock_type_diff.csv"), DIFF_FIELDS, rows)
    write_csv(os.path.join(args.out, "stock_type_summary.csv"), ["metric", "value", "detail"], summary)
    write_csv(os.path.join(args.out, "stock_type_probes.csv"),
              ["probe", "side", "package", "type", "fixed", "kind"], probe_rows)
    vd = sum(1 for r in rows if r["scope"] == "var")
    ncls = len({(r["package"], r["class"]) for r in rows})
    print("wrote %s/stock_type_diff.csv: %d rows (%d var, %d struct) over %d classes"
          % (args.out, len(rows), vd, len(rows) - vd, ncls))
    return 0


if __name__ == "__main__":
    sys.exit(main())