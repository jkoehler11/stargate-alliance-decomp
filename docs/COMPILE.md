# What a rebuild would have, per class

PLAN 3.6 asks for a compile loop. The compiler in this loop is this project's own front end
(`tools/uscript-emit.py`, `docs/COMPILER_FRONTEND.md`): it compiles the 11,689 bodies the shipped corpus walks to
the shipped bytes, and `tools/uscript-package.py` writes a whole `.u` from that output. A stock UE2 `ucc` cannot
read a 130/4 package (`docs/COMPILER.md`), so it is not in the loop. This page is what a rebuild would have, per
class, and the rest of the compile stage (`docs/L1_READINESS.md` carries the boot history and the size-field rule).

    make compile-readiness        # tools/compile-readiness.py, reads only committed artifacts
    make compile-readiness-doc    # regenerate the tables below from that run (`--check-doc` in `make ci`)

Per class, four things a compiler would need:

| input | source of truth | present |
|---|---|---|
| shipped source | `inventory/package_script_text.csv` | **2,319 of 2,319 classes** |
| defaults: the block the class carries — written by the renderer, absent because nothing is declared, or measured to carry no block | `inventory/class_defaults_emit_classes.csv` + `inventory/class_defaults_misses.csv` + `inventory/defaults_no_block.csv` | **2,319 of 2,319** — the states table below is the split |
| a superclass that is itself in the tree | `inventory/classes.csv` | **2,319 of 2,319** (case-insensitive: the inventory spells `GamePlay` while `package_of_super` says `Gameplay`) |
| function/native counts, so `ucc` knows what has a C++ side | `inventory/classes.csv` | 10,335 functions, 797 of them native |

<!-- generated:compile-readiness -->

**2,319 of 2,319 classes (100.0%) have every input.**

| `defaults_state` | classes | evidence | blocks the compile loop? |
|---|---:|---|---|
| `read` — a block the renderer writes, every tag a property the class declares | 1,981 | `clean` in the emit ledger | no |
| `not-applicable` — no properties anywhere in its ancestry (none: every class inherits `Core.Object`'s 5) | 0 | nothing to set | no |
| `empty` — the record closes on the payload's terminator: no defaults buffer | 331 | `empty-block` in the misses ledger | no |
| `no-block` — a located parse contradicts the class and no offset of the payload carries a block that names only declared properties | 7 | `no-block` in `inventory/defaults_no_block.csv`, control 40 of 40 recovered | no |
| `contradicted` — a located parse the class cannot account for | 0 | `type-contradiction`, `single-property` or `trailer-over-64` | yes |

| package | classes | ready | empty | no-block | contradicted |
|---|---:|---:|---:|---:|---:|
| `StargateContent` | 567 | 100.0% | 46 | 0 | 0 |
| `Engine` | 367 | 100.0% | 98 | 2 | 0 |
| `StargateGame` | 306 | 100.0% | 64 | 0 | 0 |
| `GamePlay` | 262 | 100.0% | 26 | 1 | 0 |
| `Sharpeffects` | 158 | 100.0% | 2 | 0 | 0 |
| `GUI` | 148 | 100.0% | 6 | 0 | 0 |
| `StargateVehicles` | 142 | 100.0% | 5 | 1 | 0 |
| `StargateMenus` | 98 | 100.0% | 4 | 1 | 0 |
| `UWindow` | 78 | 100.0% | 45 | 0 | 0 |
| `Stargateeffects` | 77 | 100.0% | 5 | 0 | 0 |
| `UDebugMenu` | 38 | 100.0% | 6 | 0 | 0 |
| `AmbientCreatures` | 18 | 100.0% | 2 | 0 | 0 |
| `Editor` | 16 | 100.0% | 2 | 0 | 0 |
| `IpDrv` | 14 | 100.0% | 3 | 2 | 0 |
| `UnrealEd` | 12 | 100.0% | 6 | 0 | 0 |
| `Core` | 7 | 100.0% | 4 | 0 | 0 |
| `Fire` | 7 | 100.0% | 7 | 0 | 0 |
| `UPreview` | 4 | 100.0% | 0 | 0 | 0 |

Blockers across the tree: none.

<!-- /generated -->

Every package reads 100.0%; the state column now splits each one into its `read`, `empty` and `no-block`
inputs, none of which blocks a compile. **The number moved because the join moved, not because a byte changed.**
This page used to read the locator's floor-of-two verdict in `class_defaults_per_class.csv`, and that counted two
measured populations as gaps: the **317 one-tag blocks** the renderer writes (exactly the 317 starts the class
record's closing group ends on, `origin=group-end`), and the **331 classes that carry no defaults buffer at all** —
their record's group ends on the payload's terminator, so the class ships an empty property stream and a rebuild
writes nothing (`empty-block` in `inventory/class_defaults_misses.csv`, `docs/CLASS_DEFAULTS.md` *The record ends
on the payload's terminator*). Both are inputs the compile loop has, and counting them is what moves readiness
from 1,824 to 2,312. The seven that used to remain are **not** a class whose block a type rule would find:
`tools/defaults-no-block.py` scans *every* offset of each payload for a parse that names only declared properties,
reaches a terminator and ends on the payload's last byte, and finds **none of the seven** — while the same scan
recovers the block of **40 of 40** control classes at exactly its located start (`inventory/defaults_no_block.csv`,
`make defaults-no-block`). So those seven payloads carry no block, which is a `no-block` state beside the `empty`
one, and readiness is **2,319 of 2,319**.

**Corrected 2026-12-18: the closure is a closure, and the split now equals the renderer's own ledger.** The
`not-applicable` row read 869 classes because its walk added the class's own properties and its direct super's in
the *same* package (`cur = r["super"]` read the same row again), so it stopped after one hop; every one of those
869 inherits properties — 1,215 classes declare nothing and inherit everything. Walking `package_of_super`
case-insensitively to the root makes the closure at least `Core.Object`'s five properties for every class: 1,981
`read` equals the emit ledger's 1,981 `clean` blocks, 331 `empty` equals the misses ledger's 331 `empty-block`
rows, 7 `no-block` equals `inventory/defaults_no_block.csv`'s seven class rows, `not-applicable` 0 and
`contradicted` 0. The seven `no-block` rows also stop reporting 15 phantom `defaults`/`defaults_written` tags
from their coincidental parses (both columns are 0 outside `read`). `tools/compile-readiness.py --selftest`
drives a synthetic cross-package chain, a case-folded package and a cycle (and `--check` runs the same fixture
before comparing), and `tools/defaults-no-block.py --check`
now ties the seven class rows to the readiness state (it had selected `contradicted` rows, so a rerun would have
rewritten the artifact with only 40 controls).

**`read` therefore means a block the class accounts for, not a block with every declared property in it.** The
test has always been that every property *the block names* is declared by the class, and the 317 one-tag blocks
pass it; the reason they were withheld before is that a floor of two could not rule out a parse of the record's own
bytes, and the record's end now rules it out independently. Whether a one-tag block is *complete* for its class is
measured under
*Not measured* below: 315 of the 317 have nothing richer anywhere in the payload, and the two that do read a tag of
type `Invalid` — the coincidence, not a missing property.

## A declaration removed from the middle of the table (measured 2026-11-30)

The drop above is one case: `DoNo` is its package's **last** record, which is why removing it moves nothing. The
general edit -- a declaration dropped from the middle of a class's member chain -- moves everything after it,
because a table's indices are positions. `tools/uscript-package.py --drop PACKAGE/CLASS.FUNCTION` now does it for a
`Function`, and the fields that carry an index each have their own spelling (measured over all 18 packages):

| where the reference lives | encoding | what the removal does to it |
|---|---|---|
| export record `class`, `super` | signed compact index -- **positive is an export number, negative an import** | `-1` on every value above the cut |
| export record `outer` | plain `int32`, the 1-based export number | `-1` above the cut |
| payload front: parent, text child, `Next`, `Children` | plain 1-based export numbers in the same signed slot space | `-1` above the cut, and the class's own chain is relinked first |

**The case is `StargateMenus/XBoxLiveFindGameMenu.Timer`** -- export **1,069 of 1,809** with two auxiliary records
removed with it, so 740 records follow the cut. `make package-midremove` is the run; the row is
`$WORK/midremove` and the console carries the counts. (The original sample, `VirtualKeyboardPanel.UpdateKeyboard`
at export 95, is now **refused by its callers**: it is a `final function` called from two bodies, and rewriting a
call to a removed record would be a guess -- see the payload-references section below.)

| | shipped | dropped |
|---|---|---|
| exports | 1,809 | **1,806** |
| the class's text | 3,234 characters | **2,416** (-818 characters, -28 lines) |
| `Function` payloads written from the emitter | 334 | **333 of 333**, 0 refused |
| payloads whose length changed | -- | **1** (the text; the function's payload is gone, not resized) |
| pairs: exact / differ / absent | 333 / 0 / 0 | **327 / 0 / 0**; 6 shifted (5 unmoved, 1 by exactly the cut) |
| `StargateMenus.u` | 285,884 bytes | **284,685** |

**What the read-back proves, and what it does not.** `verify_identity` compares the two tables at *name* level --
each surviving record's own name, class, super and outer, resolved through the tables they point into, with the
removed record deleted -- so **1,808 of 1,808** records name the same object they named before; an index-level
comparison would pass on a table that shifted a link into a neighbouring record, which is the one way this edit can
be wrong while the file still reads. The paragraph that used to stand here said a payload names no export for its own
reasons -- **that was wrong**, and the section below measures the three places it does and rewrites them. The table
edit is refused when a surviving body still calls the removed record by record index and no `super` remap covers it,
naming the caller (`VirtualKeyboardPanel.UpdateKeyboard`, a `final function`, is refused for its two callers).

### A middle removal rewrites the payload references too (measured 2026-12-14)

A table edit that moves records is only half an edit: the **scripts and property payloads** inside the surviving
records name exports by the same 1-based compact index. A drop of export 95 shifted every later record while
`SGPageBase.InitComponent`'s body bytes stayed put, so its `01 6a` (TitleBar, export 266) then resolved to
`PosX` (now 266) -- the read-back accepted the file and every body named the wrong record. `tools/uscript-dis.py`
now separates the compact-index operands that name an object record from the ones that name a **name** entry
(`OBJECT_REF_OPS`: local/instance/default variable, `MetaClassCast`, `FinalFunction`, `ObjectConst`, `NativeParm`,
`DynamicCast`, `StructCmpEq`/`Ne`, `StructMember`, and the first operand of `DelegateFunction`; `VirtualFunction`,
`NameConst`, `GlobalFunction`, `DelegateProperty` and `DelegateFunction`'s second operand index the name table and
do not move -- `38 50 06` is name 400 `VehicleCeaseFire`, not export 400), and `tools/uscript-package.py` rewrites
them against the cut:

* every surviving `Function` body (`sd.rewrite_refs`), with the script's size dword recomputed from the new bytes;
* every property record: the type reference(s) after the front, `ArrayDim`, `PropertyFlags` and the compact
  **Category** name index, plus a two-byte field only when the Net flag (`0x20`) is set (`property_tail()`,
  measured on all 11,496 class-level property records in the 18 packages: `ArrayProperty`'s `Inner`,
  `StructProperty`'s struct, `ByteProperty`'s enum, `ObjectProperty`'s class, `ClassProperty`'s metaclass then
  class, `DelegateProperty`'s function, and none for the primitive kinds -- 0 unread);
* every `Class` payload's defaults stream: the `Object`/`Class` tags (top-level and inside struct fields) and the
  elements of its array-valued tags, located with `defaults-emit.block_of`, the declared-property locator (1,986
  blocks -- the 1,981 `read` classes plus five `no-block` classes whose located parse is a coincidence; the 333
  classes without one are 331 `empty` and 2 `no-block`). An
  array tag is walked by its declared inner type (`inventory/class_properties.csv`'s `friendly_type`): an object or
  `Class<X>` element is a compact reference to shift, a `name` one does not move, primitives, FStrings and atomic
  structs have known widths, and a tagged struct element is a block of its own. The 1,986 blocks carry 2,311 object
  references. A reference whose compact width would change is refused rather than patched, because the tag's own
  size field is a recompile, not a renumber. The `super` value of the removed
  declaration is the replacement for a `Super.F()` call in a body that overrode it -- `SGPageBase.InitComponent`'s
  23 overrides each call `Super.InitComponent()` and their call now names the same parent record their remapped
  `super` does; a caller outside that set is a refusal naming the body, not a dangling operand.

`verify_ref_identity` resolves every surviving operand's target through the tables on both sides (name and record
kind; an export and an import of the same kind and name compare equal, which is what a repointed `super` is) and
fails by name on any mismatch, next to `verify_identity` for the tables:

| drop | records / fronts moved | body operands moved | property records / defaults refs | verified |
|---|---:|---:|---:|---:|
| `StargateMenus/XBoxLiveFindGameMenu.Timer` (export 1069, `make package-midremove`) | 2,977 / 1,046 | **1,659 in 333 bodies** | 46 / 155 | 333 bodies, 4,294 operands, 155 defaults refs |
| `StargateMenus/QuestionPage.DoYes` (export 455, overrides remapped) | 2,260 / 838 | **601 in 333 bodies** | 34 / 153 | 333 bodies, 4,317 operands, 155 defaults refs |
| `StargateMenus/RightLockingMenuPanel.Timer` (export 703) | 1,900 / 698 | **309 in 333 bodies** | 31 / 100 | 333 bodies, 4,315 operands, 155 defaults refs |
| `StargateMenus/SGPageBase.InitComponent` cascade (exports 5, 762, 765) | 3,468 / 1,118 | **2,771 in 333 bodies** | 76 / 155 | 333 bodies, 4,279 operands, 155 defaults refs |
| `AmbientCreatures/TransientAmbientCreature.PickDestination` cascade (export 70) | 576 / 215 | **223 in 96 bodies** | 0 / 8 | 96 bodies, 1,244 operands, 11 defaults refs |

The files move (`package_cascade.csv`'s StargateMenus row 284,975 -> **284,991 bytes**, 27 payloads resized instead
of 26; the two superdrop shas change) because a compact index that crosses a width boundary re-encodes one byte
shorter or longer -- the same rule `l1-change.py` measures for a body. Two shapes the rewrite used to count are
decoded now (`docs/UNKNOWNS.md` U53): the class-level property tail (163 of StargateMenus's 252 records were
unread because the Category byte was taken for a separator, so their type reference stayed stale) and the
array-valued defaults tags (walked by the declared inner type). **2026-12-14: the 28 nested array tags are read
too, and the residue is 0.** An `Array` tag inside a struct carries no element type of its own; its declared
member's does (`inventory/struct_members.csv` — `interpcurve.points` is `array<interpcurvepoint>`), and the walk now
carries the struct type into the recursion (`pr["struct"]`, or the array's own inner element type). Over all 1,986
located blocks it finds **2,311** object references and leaves **0** array tags unread (was **28**: 12 in
`StargateVehicles`'s four `InterpCurve` defaults, 16 inside `Engine.TextToSpeechAlias`'s `array<SpeechReplacement>`
elements); `defaults block(s) unread` is still the classes with no defaults stream (4 in StargateMenus, 2 in
AmbientCreatures), and the drop artifacts reproduce byte for byte (`make package-midremove`, `package-superdrop`,
`package-cascade`).

**A function other records override is remapped, not refused (measured 2026-11-30).** `QuestionPage.DoYes` (export
455) is the `super` of exports 1213 and 1215, and the cut used to answer `is referenced by export 1213's super …`
and write nothing — 26 of that package's 334 functions were droppable. An override is not a dangling reference: the
record that overrode the dropped declaration now overrides *what it overrode*, which is the link the compiler writes
for a two-level override, so the cut repoints it and measures the result. Two cases, because the value it takes is
spelled two ways:

| | shipped | dropped |
|---|---|---|
| `QuestionPage.DoYes` (export 455, `super` 0) | 1,809 exports | **1,808**, the 2 overrides now `super 0` |
| class text | 749 characters | **730** (-19 characters, -1 line) |
| `StargateMenus.u` | 285,884 | **285,811**; 333 of 333 bodies written, 0 refused |
| `RightLockingMenuPanel.Timer` (export 703, `super` -122) | 1,809 exports | **1,808**, its override now `super I:Timer` (-122) |
| class text | 1,332 characters | **1,200** (-132, -8 lines) |
| `StargateMenus.u` | 285,884 | **285,665**; 333 of 333 written, 0 refused |

`make package-superdrop` is both rows (`inventory/package_superdrop.csv`, `inventory/package_superdrop_import.csv`);
the read-back is held to the remapped value, so a table that left the old link in place fails it rather than passing
on a coincidence.

**A field with two copies moves in two places, and one of them changes width.** A `Function`'s `super` is in the
export record *and* in its payload's front, and a compact index is variable-width: remapping 455 to 0 shortens the
front by a byte, which moves the name — and the size dword twelve bytes past it. The renumber rewrites both copies
and the read-back compares the record table, but the payload loop was still reading the dword at the *shipped*
payload's `name_end`, which reported `the shipped size dword is 452984832, the rule says 10` on the two remapped
bodies: a header read four bytes off, not a rule that failed. The writer now re-locates a payload whose front it
rewrote and keeps the indices of those payloads (`fronts_touched`), so the front and the header cannot drift apart.

**A declaration that takes arguments owns records, and the cut takes them with it (measured 2026-11-30).**
`SGPageBase.InitComponent` (export 5) is the `super` of exports 148, 260 and 505 *and* the outer of exports 762 and
765 -- its parameters are exports whose `outer` is the function -- so the cut used to answer `is referenced by
export 762's outer, export 765's outer` and write nothing. That refusal is not an edge case: **9,335 of the 12,472
`Function` exports own at least one child record, 24,508 records between them** (largest 28), and the children sit
wherever the compiler put them, not beside the function -- so a writer that removes "the record" leaves records
naming a parent that is gone. A parameter is a record, and a declaration's removal removes its records.

`--drop` now takes the whole `outer` chain (the function, its parameters, its return value, recursively) and shifts
the table **once** against the removed set: `renumber_after_removal` takes an export number or a set, and every
positive `class`/`super`/`outer`, every payload front and every payload index moves by the number of removed records
below it. A cascade removed one record at a time would renumber against a table that is still moving, which is why
the pass is atomic. `make package-cascade` runs it over **all 18 packages**, so the artifact carries its own control:

| | `StargateMenus/SGPageBase.InitComponent` | `AmbientCreatures/TransientAmbientCreature.PickDestination` |
|---|---|---|
| the declaration | export 5, `super` -122 (`I:InitComponent`) | export 70, `super` 0 |
| records removed with it | **2** (762, 765 -- `MyOwner`, `MyController`) | **2** (`P`, `ReturnValue` -- a struct return) |
| overrides remapped | **23** -> `I:InitComponent` | **4** -> none |
| exports | 1,809 -> **1,806** | 367 -> **364** |
| class text | 1,940 -> **1,306** characters (-634, -22 lines) | 7,328 -> **7,239** (-89, -5 lines) |
| payloads whose length moved | **26** (the text and 25 fronts crossing a compact width) | **5** |
| file | 285,884 -> **284,975** | 73,342 -> **73,128** |
| two runs | sha256 equal (`92aaf860…`) | equal |
| read-back | 1,806 of 1,806 records name the same object | 364 of 364 |
| the other 16 packages | **byte-identical** (`identical=1` in the artifact) | |

`inventory/package_cascade.csv` is the run; `inventory/function_children.csv` (`make function-children`) is the
population it rests on, per package and as a kind histogram -- object parameters dominate (6,706 records), then
floats (3,995), structs (3,536) and ints (3,324). A drop spec naming a package the run does not carry is now a
failure rather than a silent no-op.

**What the cascade does not prove, and what has since closed.** This paragraph read that the inverse was open
because `--add` wrote `Children` 0; it now builds each parameter's own export record from the declaration, using the
record shape `tools/property-record.py` measured (`inventory/property_record.csv`), and **six of seven** sampled
declarations drop and add back byte for byte (the section below). The drop is still one-way in the name table: the
parameters' names stay (an unused name entry is legal), as they did for a childless drop.

**A table edit that refuses after it has touched the table writes nothing.** The cut and the add both mutate
`pkg.exports` before every refusal can be decided, and the payload loop walked the surviving records with the
pre-edit `kinds`/`names` maps — which surfaced as a dozen `no emitted body for .Foo (class)` lines naming the
symptom and not the refusal. The writer returns at the first problem now, so a refused edit reports its own reason.

## The compile stage, joined: a whole package written from emitted bodies

The distance between "the emitter reproduces every body it walks" and "a class compiles" was never a rule: it was
the join. `tools/uscript-emit.py` writes bodies, `tools/pkg-write.py` re-lays a container, and `tools/l1-change.py`
splices exactly one body — so every boot on `docs/L1_READINESS.md` carried one compiled body inside a package that
was otherwise copied. `tools/uscript-package.py` is the join: for every `Function` export it takes the emitter's
own bytes, recomputes the header dword at `name_end + 12` (the script's in-memory size) and re-lays the whole file
with every payload's length — the names, imports and exports tables move. The **785 payloads `uscript-dis.locate()`
refuses** are two populations: the **673 scriptless natives** (no epilogue to place a script in, 5 of them Net) are
written too, as the **relay** their export's `Children` chain compiles to — one `NativeParm` (`0x29`) per `Parm`
parameter in chain order, then `EndOfScript` (`0b 47`) — and the **112 operator declarations**, whose six-value
front's last value names the operator **symbol** (`==`) rather than the export's composed record name
(`EqualEqual_IntInt`). `place_payload()` places both: the relay rule writes the **110** `native` operator rows,
and the other **2** — `Engine.MaplistRecord`'s `==` over `GameInfo.KeyValuePair` and over `MapItem` — are
**compiled by the emitter** from the class text, where `native-operators.py`'s `compose()` gives the record name
(23 and 89 bytes, both byte-identical to the shipped bodies). So **12,472 of 12,472 `Function` payloads are
written — 11,689 emitter bodies and 783 relays, none carried** — and the join of `package_emit.csv`'s
`relays + operator_bodies + carried` against `matching_baseline.csv`'s `scriptless + operator` is exact on all 18
packages (`make package-carried`, `inventory/package_carried.csv`).

    make package-emit OUT=$WORK/package-emit            # the artifact below, from an emit of the shipped tree

<!-- generated:package-emit -->

**18 of 18 packages regenerated from emitted bodies are the shipped file, byte for byte.**

12,472 `Function` payloads, **11,689 written from the emitter's output** (**2** of them scripted operator bodies), **783 native relays** from the export's `Children` chain, 0 carried; the class-text pair the writer re-derives agrees with the shipped pair on **12,472 of 12,472** rows, and a `State` payload's own pair on **553 of 553**. With `--text-dir` it also writes **2,319 `ScriptText` payloads** from the tree, **0 of them changed** and 0 resized.

| package | functions | from the emitter | native relays | carried | pair exact | pair differs | state pair exact | state pair differs | payloads resized | texts written | texts changed | file bytes | identical |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `AmbientCreatures.u` | 97 | 97 | 0 | 0 | 97 | 0 | 11 | 0 | 0 | 18 | 0 | 73,342 | yes |
| `Core.u` | 214 | 19 | 195 | 0 | 214 | 0 | 0 | 0 | 0 | 7 | 0 | 79,165 | yes |
| `Editor.u` | 37 | 23 | 14 | 0 | 37 | 0 | 0 | 0 | 0 | 16 | 0 | 457,514 | yes |
| `Engine.u` | 3,842 | 3,398 | 444 | 0 | 3,842 | 0 | 89 | 0 | 0 | 367 | 0 | 3,090,635 | yes |
| `Fire.u` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 7 | 0 | 15,474 | yes |
| `GUI.u` | 800 | 719 | 81 | 0 | 800 | 0 | 1 | 0 | 0 | 148 | 0 | 658,290 | yes |
| `GamePlay.u` | 382 | 382 | 0 | 0 | 382 | 0 | 17 | 0 | 0 | 262 | 0 | 334,722 | yes |
| `IpDrv.u` | 111 | 83 | 28 | 0 | 111 | 0 | 0 | 0 | 0 | 14 | 0 | 83,120 | yes |
| `Sharpeffects.u` | 40 | 40 | 0 | 0 | 40 | 0 | 2 | 0 | 0 | 158 | 0 | 365,841 | yes |
| `StargateContent.u` | 1,834 | 1,834 | 0 | 0 | 1,834 | 0 | 202 | 0 | 0 | 567 | 0 | 1,743,988 | yes |
| `StargateGame.u` | 3,273 | 3,256 | 17 | 0 | 3,273 | 0 | 159 | 0 | 0 | 306 | 0 | 3,031,678 | yes |
| `StargateMenus.u` | 334 | 334 | 0 | 0 | 334 | 0 | 0 | 0 | 0 | 98 | 0 | 285,884 | yes |
| `StargateVehicles.u` | 549 | 545 | 4 | 0 | 549 | 0 | 62 | 0 | 0 | 142 | 0 | 498,874 | yes |
| `Stargateeffects.u` | 58 | 58 | 0 | 0 | 58 | 0 | 6 | 0 | 0 | 77 | 0 | 131,482 | yes |
| `UDebugMenu.u` | 157 | 157 | 0 | 0 | 157 | 0 | 1 | 0 | 0 | 38 | 0 | 402,839 | yes |
| `UPreview.u` | 13 | 13 | 0 | 0 | 13 | 0 | 1 | 0 | 0 | 4 | 0 | 734,635 | yes |
| `UWindow.u` | 731 | 731 | 0 | 0 | 731 | 0 | 2 | 0 | 0 | 78 | 0 | 652,275 | yes |
| `UnrealEd.u` | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 12 | 0 | 17,588 | yes |
<!-- /generated -->

**The no-op case is the measurement, and it is exact.** On the shipped source tree the emitter's body *is* the
shipped body, so a package written from that output has to equal the shipped file; all eighteen do, with 12,472
`Function` payloads of which **11,689 are written from the emitter's bytes** (the 11,687 scripted bodies plus
the two scripted operator bodies), 783 as the native relay from the `Children` chain, and none is carried. A no-op rebuild
that returned the input would prove nothing here — `pkg-write.py --rebuild` already does that — and this one does
not: the payloads are re-spliced, the size dwords are rewritten from the new bodies by the widening rule, and the
tables are placed again from the settled layout.

**The edited case is the compile loop.** One word in `StargateMenus/MainMenu.uc` — `"Build: "` → `"Build: X"` —
compiles to a **51-byte** `InitComponent` against the shipped 50, and the same command writes a package where
`InitComponent`'s payload goes 81 → 82, **one payload changes length**, the file goes 285,884 → 285,885, and the
result re-reads with the new script and every other payload byte-identical. Nothing is spliced by hand and no other
class moves: the package is a function of the emitted bodies.

**The class-text pair (UNKNOWNS U46) is a position, and the writer treats it as one.** Each `Function` payload's
`w1`/`w2` names a declaration's position inside the class's `ScriptText`, so a text that changes length moves it.
`--refresh-pairs` re-derives the pair from the text, and the rule it uses is the compiler's own: the position of
the body's first **compiled statement**. Three things that look like a statement are not one, and each used to be
read as a text difference — an `#ifdef` arm this build did not compile (`#ifdefPS2`/`#ifdefPC`; the build compiled
the XBox arms), a `local` declaration split over two lines, and a `const` declaration inside a body. Skipping the
three, the writer derives **12,472 of 12,472** pairs (the 11,689 emitter bodies and the 783 relays) to the shipped
(line, character) and leaves **nothing** as shipped: before the rule it was 11,668, with the 19 rows `docs/UNKNOWNS.md` U46 named. An operator declaration's pair is the `;` of a `native` declaration or the body's first
statement of a scripted one, under the composed record name (`header-run.py`'s operator shape, which reads
`native-operators.py`'s `compose()`). The reader that measures the
same thing (`tools/header-run.py`, `make header-run`) moves with it, so the two tools are one rule, and its
`--check` drives three synthetic bodies — one per shape — because a gate that only re-reads a CSV cannot see it
regress.

When the text *does* change the pair follows it, and the control is the rows that must not move: prepending
`abcdef\n` (seven characters and one newline) to `PlayerController`'s text moves **335** of its **360** class-level
`Function` pairs by exactly one line and seven characters, leaves **25** untouched because they sit before the
insertion, and moves **none** by anything else. `--shift CLASS=TEXT` is that experiment; the earlier reading of
486 of 487 was the same experiment over a pair set that included the `DualServerMove` residue row, which the rule
now places.

**The class's own text is a payload this writer writes too.** A compile loop edits a class's *text*, not only its
bodies, so `--text-dir TREE` writes every class's `ScriptText` payload from the extracted source tree as well: the
payload is `<9 zero bytes><compact index length><text><NUL>`, so a text of a new length is a payload of a new length,
and it is re-laid with the functions. On the shipped tree the result is the shipped payload on **2,319 of 2,319**
classes, and the eighteen files stay byte-identical while **2,319 text payloads are written and none changes**
(`make package-emit` runs this way; the `texts written` column above is that count).

**The tree is not the payload's bytes, and that is the one thing to get right.** `pkg-script-text.py --tree` writes
each text as **UTF-8 of every byte** (the convention `uscript-emit.py`'s `_string_bytes` already reads), so 2,278 of
the 2,319 files are byte-identical to their payload's text and 41 carry a `©` (0xA9) that the file spells `C2 A9`;
decoding the file and encoding latin-1 is the inverse and reproduces **2,319 of 2,319**. The writer refuses a tree
that adds or drops a class rather than writing a partial package, because that changes the export table and is a
different job.

**An edit moves the text, the body and the pairs together.** One word in `StargateMenus/MainMenu.uc` —
`"Build: "` → `"Build: X"` — grows the class text 2,094 → 2,095 characters and compiles `InitComponent` to 51 bytes
against 50, so that package has **two** payloads resized (the function 81 → 82 and the text 2,094 → 2,095), the file
goes 285,884 → 285,886, the export table is re-laid, and the class's two function pairs are recomputed:
`InitComponent`'s is **unmoved** (the edit is inside its body, so its first statement does not move) and the
declaration after it moves by exactly the one character. Every other class in the package is the shipped bytes.

**What this does not prove.** The shipped-tree result is reproduction, not a behavioural change: no payload differs
from what the disc already carries, and the edited package is the other stream's instrument (a boot). *(Corrected
later: a class whose text adds or removes a declaration is measured — `--drop`/`--add` write the record and the
pair rule `derive()` places the pair from the text without a shipped value; see the declaration sections below and
`docs/L1_READINESS.md`.)* It also says nothing about a class's `defaultproperties`
serialisation: the renderer writes the *text* a compiler would consume (`inventory/class_defaults_emit_classes.csv`),
and `tools/uscript-defaults.py` writes the binary stream — the section below is that measurement.

## The pipeline builds an edited tree, and every gate names the difference (measured 2026-11-30)

`tools/build.sh --emit` was a shipped-tree identity: stage 5 walked the source, stage 6 wrote the packages, and any
difference failed at the end. A compile loop's input *is* a difference, so the script now takes
`--edit PACKAGE/CLASS=FILE`: the file replaces that class's `.uc` in the **pre-merge** tree, stage 4's copy carries
it into the tree the compiler reads, and `--text-dir` writes the `ScriptText` payload from the same edited text.
Every package edited that way is an **expected diff** — `--expect-diff` names it in `package-check` and the
manifest, which stay strict for the other seventeen — while a *refusal* in stage 6 is still a failure. Identity
was never the writer's gate (`uscript-package.py` exits non-zero only on a refusal); it is the manifest's, and
`build.sh`'s header used to say otherwise.

    SG1_DUMP=~/sg1/dump tools/build.sh --target hybrid --emit \
        --edit StargateMenus/MainMenu="$WORK/MainMenu.uc"

One word — `"Build: "` → `"Build: X"` — and every stage runs to PASS:

| stage | result |
|---|---|
| `source-tree` + `EDIT` | `MainMenu.uc` replaced in the pre-merge tree: 2,094 → 2,095 characters |
| `merge-defaults`, `defaults-streams` | PASS |
| `compile` | 11,689 of 11,689 bodies walked; the residue is **one** row, `MainMenu.InitComponent` — the edit |
| `repack` | 18 packages, 12,472 `Function` payloads (11,689 written, 783 relays, 0 carried), **2 payloads resized** (the function 81 → 82 and the text 2,094 → 2,095), 2,319 texts written with **1 changed**; `StargateMenus.u` 285,884 → **285,886**; **17 identical**, 0 refused |
| `write-check-data` | 18 records for the placed tree, read back 18 of 18 |
| `package-check` | 17 records present, **16 reproduce**, `StargateMenus.u` the named edit |
| `manifest` | **17 identical, 1 expected edit** (`StargateMenus.u`, sha256 `be637e55…`) |

Pair and body move together in that package: **331** function pairs still agree with the shipped pair (the edit is
inside one body, so every pair but the one after it is unmoved), and of the **2** pairs recomputed under the moved
text one is unmoved (`InitComponent`) and the other moves by exactly the one character; no pair is left to the old
shipped value. The other seventeen packages are still the source's own files byte for byte, which is what makes the
edit the only difference the tree carries.

**It is deterministic under an edit too.** Two independent runs of that edited tree — each its own source tree,
emitter walk and repack — produce the same eighteen files: the seventeen source files and the edited
`StargateMenus.u` (sha256 `be637e55c4d3fda3…` both runs). On the shipped tree that property was trivial because every
payload was the shipped bytes; here the edited package's text, body, size dwords and tables are all generated, and
they are generated identically.

**What this does not prove.** The edit is a body, not a declaration: a text that adds or removes a function changes
the export table, and the sections below measure both halves on a package directly — the **removal** (a record from
the middle, and a record other declarations override) and the **add** (a record built from the front's five values,
`inventory/export_front.csv`); `build.sh` now carries both directions (`--drop` and `--add`; the body of a
declaration the corpus does not carry is compiled by the emitter from the tree in a two-pass loop, `--compile-tree`
below — `--body HEX` is kept for a script the text does not spell). And the bytes are only read back by this project's reader — whether the guest accepts this
tree is the runtime stream's disc experiment, and `boot` stays SKIP for that reason.

## A removed declaration is a table edit, and the exports follow the text (measured 2026-11-30)

Every edit above changes a *body*. A compile loop also edits the declaration **set**, and that is the one thing a
payload writer cannot do alone: the export table has to lose (or gain) a record, the header's export count has to
follow it, and the class text has to lose (or gain) the declaration the pair rule positions.

`tools/uscript-package.py --drop PACKAGE/CLASS.FUNCTION` is the removal half. The class text loses the declaration
block — cut from the `function`/`event` keyword through the body's closing brace and the blank line after it, with
braces inside a string or a comment ignored, and refused when the name is declared zero or two times — the
`ScriptText` payload is written from the shorter text, the `Function` export and its payload go, and
`pkg-write.py`'s `relayout_blobs` rewrites the header's three counts (0x0c names, 0x14 exports, 0x1c imports)
because this caller edited the table rather than only a payload.

**The case is `StargateMenus/SinglePlayerNewGame.DoNo`** — the 1809th and last export of its package, and an
override whose base (`QuestionPage`) still declares `DoNo`, so the edited text is one a compiler would compile to
one export fewer. `make package-drop` is the run; the row is `inventory/package_drop.csv`.

| | shipped | dropped |
|---|---|---|
| exports | 1,809 | **1,808** |
| the class's text | 623 characters | **578** (-45 characters, -5 lines) |
| the class's declarations | 5 | **4** — exactly its 4 remaining `Function` exports |
| `Function` payloads written from the emitter | 334 | **333 of 333** |
| payloads whose length changed | — | **1** (the text; the function's payload is gone, not resized) |
| pairs: exact / differ / absent | 333 / 1 / 0 | **328 / 1 / 0** |
| pairs that moved | — | **3, each by exactly the cut**; 1 unmoved (`DoYes`, before it) |
| `StargateMenus.u` | 285,884 bytes | **285,782** |
| refused | — | **0** |

**The exports are the text's declarations, both ways.** The class has four `Function` exports after the drop and its
text carries four `function` declarations — `DoYes`, `LoadMap`, `HandleParameters`, `SetURL` — with `DoNo` in
neither. Every other class's text and every other payload in the package is the shipped bytes, and the read-back
(the writer's own reader, plus a separate pass that keys payloads by owner and name) finds 1,382 payloads identical
and five that differ: the class's `ScriptText`, the three function payloads whose pairs moved, and `LoadMap` --
whose front linked to the record the drop removed, and now links to `DoNo`'s successor (`DoYes`, 1213). A drop that
leaves that link dangling is a class the guest follows off the table; the shipped drop run did, and the front is a
payload, so the fix is a rewrite of one front rather than a table edit.

**The pair rule survives a shape change of the whole text.** The three declarations after the cut are recomputed
against the shorter text and move by exactly (-45 characters, -5 lines) — the cut's own measure — because the cut is
whole: each surviving name still has the one declaration it had, so `header-run.py`'s candidate list keeps its
shape and only the position moves. `DoYes`, declared before the cut, is unmoved and byte-identical. The drop
rebuilds **329 exact / 0 differ** of its 333 pairs (4 shifted, 1 unmoved and 3 by the cut's exact length): the one
`differ` row the old artifact carried was a moved-text rule falling back to the shipped pair, not a drop artefact,
and it closes with the rule that derives the pair from the text the compiler parsed.

**It is deterministic.** Two independent runs of the drop write the same 285,782 bytes (sha256
`39a93cf5…` both runs): the text, the body set, the tables and the counts are all generated.

**What this does not prove, and what it costs.** The **added** direction is measured in the next section: the
front is decoded (all five values before the name, `inventory/export_front.csv`), and a declaration inserted in
front of an anchor restores the shipped file byte for byte. What is still open there is a body the corpus does
not carry -- the emitter only compiles declarations it can score -- and the name table's flags word. The drop is
**not** limited to the table's last record: a middle removal renumbers every record after the cut, and it is
measured (`make package-midremove`): a `Function` dropped from anywhere in a table moves every later record and every
reference to it -- record fields, payload fronts, and the object-record compact indices inside every surviving body,
property record and defaults tag (`verify_ref_identity`) -- and all survivors name the same object their record named before. And the name table keeps
`DoNo`'s entry (a compiler would drop a name nothing references): an unused name is legal in a UE2 package, and
removing it would renumber every name index after it, which is the same renumbering problem from the other table --
unless it is the table's **last** entry and nothing names it, which is the one case a drop takes back (the section
after the next).

## A declaration is added by writing the record, and the two table edits are inverses (measured 2026-11-30)

The drop above removes a declaration; the other half is adding one, and it was blocked on a sentence rather than
on a rule: *"a new `Function` export needs a payload whose front is six compact values, and only the sixth is
decoded"*. The front was decoded a month earlier (`docs/UNKNOWNS.md` U13, the eighth and ninth sessions) and never
joined to a writer. `tools/uscript-front.py` joins it: it reads the front of every export the packages spell,
resolves each value against the tables and writes the result as a census (`inventory/export_front.csv`, 15,522
rows; `make function-front`).

| export | values before the name | read as | measured over |
|---|---|---|---|
| `Function` | 5 | `[0][Super][Next][0][Children][FriendlyName]` | **12,359** fronts, `v0`/`v3` zero on every one |
| `Class` | 4 | `[Super][0][ScriptText][Children][FriendlyName]` | **2,316** fronts, the `ScriptText` export third on **2,316** |

Then the run: four `u32`s after the name -- `0`, the declaration's `Line`, its `TextPos` and the script's
in-memory size -- which is `(0, Line, TextPos, size)` on the functions and `(0, -1, -1, 0)` on **2,174 of 2,316**
classes (a class has no body, so no position and no size).

What each field resolves to, over the 12,359 function fronts:

| field | 0 | import | in-package export |
|---|---:|---:|---:|
| `Super` | 6,727 | 3,226 | **2,406**, every one a same-named function of an ancestor class |
| `Next` | 783 | — | **11,576**, every one a member of the same outer |

**The member chain is the class in reverse declaration order, and that is what lets a writer place a new
declaration.** Of the 11,576 `Next` links, 10,512 point at another `Function` and **every one of those is a lower
text position** (0 higher); the rest point at a property, const or state of the same class. So a declaration's
sibling is the member whose `TextPos` brackets it, and the class's fourth front value is that chain's head (1,374
classes carry one, 942 carry `0`).

**`--add PACKAGE/CLASS.FUNCTION[=DECL]`** writes the record from those rules rather than copying one: the class
text gains the declaration in front of an anchor (`--before`, or the declaration that followed a cut), the
`ScriptText` payload is written from the longer text, a `Function` export is appended to the table, and its payload
is **built** -- `Super` from the same-named ancestor in this package, `Next` from the declaration's text position,
`Children` zero, the name index the table already carries, the record's `Flags` field from the package
(**0x70004**, one value across every `Function` record), the `FunctionFlags` word from the declaration's
modifiers, and the class's chain head moved only when the new declaration is the highest in the text. Before it
writes anything it rebuilds three shipped payloads of the package it is editing from their own parts; a formula
that does not reproduce them is a refusal.

`--roundtrip` runs the two edits against each other in both orders and compares whole files (`make package-add`,
`inventory/package_add.csv`):

| | shipped | dropped | added back |
|---|---:|---:|---:|
| exports | 1,809 | 1,808 | **1,809** |
| `StargateMenus.u` | 285,884 | 285,782 | **285,884** |
| sha256[0:16] | `773c6f97158e9c3e` | `39a93cf5929d5200` | **`773c6f97158e9c3e`** |

The record it writes for `SinglePlayerNewGame.DoNo` -- the declaration the drop removes -- is `Super` **454**
(`QuestionPage.DoNo`), `Next` **1,213** (`DoYes`), `Children` 0, `Line` **12**, `TextPos` **142**, size **10**,
`FunctionFlags` **0x20002**, record `Flags` **0x70004**: every field either derived from the text and the tables or
measured over the corpus, none of them copied from the record being restored. Two runs write the same bytes, and
`add -> drop` returns the dropped file byte for byte as well.

**A drop used to leave the chain pointing at the record it removed.** The front is a payload, so removing an
export that a member names leaves a link into a record that no longer exists: the shipped drop run left
`LoadMap.Next` at **1809** with 1,808 exports in the file, and a loader following the chain would have read the
name table's next record. The drop now rewrites the class's head and the sibling whose `Next` is the removed
index, pointing both at the removed record's own successor -- **`LoadMap.Next` 1809 -> 1213** -- which is also why
`add -> drop == dropped` holds.

**What this does not prove.** The body is the **emitter's**: a declaration the corpus does not carry has no body
to score, so `--add` used to refuse it by name (*the emitter's output carries no body for a declaration the corpus
does not have*) rather than compiling it -- unless `--body` supplied the script. **Updated 2026-12-14:** the body
is no longer an input: `--compile-tree` runs the two-pass loop that has the emitter compile it once the record
exists (section below, `inventory/package_newdecl.csv`). Every structural field of the record is written. One
field keeps a named residue:

* **`FunctionFlags`** follows the declaration's modifiers (`final` 1, `iterator` 4, `latent` 8, `simulated` 0x100,
  `exec` 0x200, `static` 0x2000, `event` 0x800) over the class-scope base `0x20000` and the `Defined` bit 2:
  **7,175 of 7,554** class-scope declarations and **1,509 of 1,545** overrides carry exactly that word. The
  disagreements are the `event` bit and `Defined`, and `--flags` is the input for a declaration whose rule the
  corpus has not settled.

A name the table does not carry used to be the second residue (955 of 1,016 names in one package carry one word, and
nothing here wrote that word). It is measured and written in the next section; an override -- a name its base already
declares -- remains the shape that needs no new entry.

And nothing here boots: the added package is read back by this project's reader, and the disc remains the runtime
stream's instrument.

## A declaration the corpus does not carry: a given body and an appended name (measured 2026-11-30)

The add above ends on two named residues, and they were two *refusals* rather than two rules it lacked: a declaration
the corpus does not carry has no body in the emitter's output, and a name the name table does not hold had no flags
word to write. Both are inputs now.

**The name table's flags word, measured.** A name entry is `length, text, flags dword`, and over all **37,094** names
the eighteen packages carry the dword takes three values (`inventory/name_flags.csv`, `make name-flags`): `0x70010` on
**35,612** (96.0%), `0x4070010` on 1,229 and `0x4070410` on 253. The two rarer words share the low bits and add two
above them, and they sit on names this build does not own: the 253 are the seeded type and package names every package
carries the same set of (`None` at index 0, `Class`, `Function`, `State`, `Package`, `Struct`, `Vector`, `Rotator`,
`Color`, ...), and the 1,229 are names an ancestor package owns and this one imports. So an entry appended for a
declaration takes `0x70010`, and `--name-flags` writes another when a caller has a reason to.

**The body was an input (updated 2026-12-14: the emitter compiles it now).** `--body HEX` is the script the new
record carries, in the emitter's own unit (trailer included) -- exactly what `--flags` is for the word, because the
emitter walks a package's exports and a declaration with no record yet had none; `--compile-tree` closes that gap in
the section at the end of this page, and `--body` stays for a script the tree does not spell.

**The round trip, on a declaration that exists only in the run.** `--roundtrip-new PACKAGE/CLASS.FUNCTION=DECL`
adds it and drops it again (`inventory/package_newdecl.csv`, `make package-newdecl`):

| | value |
|---|---|
| declaration | `function DoNothingB()` with an empty body, inserted at the end of `SinglePlayerNewGame`'s text |
| body | `--body 040b47` -- `Return Nothing`, `EndFunction`, the shape the shipped `LogDropped` carries |
| name | `DoNothingB` is not in the table: entry **1016** appended, 1,016 -> **1,017** names |
| exports | 1,809 -> **1,810** |
| `StargateMenus.u` | 285,884 -> **285,981** (+97: the declaration's text, the record, its payload, the name entry) |
| drop it again | 285,981 -> **285,884**, sha256 `773c6f97158e9c3e`: **the shipped file, byte for byte** |
| names after the drop | 1,017 -> **1,016** -- the drop takes the appended entry back |

**Why the name comes back, and the rule that has to be right.** The drop removes a name entry only when it is the
table's **last** one and nothing still names it, and "nothing" is checked two ways: no export record and no import
record carries the index, and the name's word appears in no class **text** -- a property name or a call site lives
there, not in a table. A payload *front* is not a name reference at all: its values before the name are object
references into the export and import tables, and reading them as names is what made the first version of this rule
refuse every drop (it found `InitComponent`'s `Children`, export 1016, "naming" a name entry that happened to share
the number).

**What this does not prove.** The declaration is one the corpus does not carry *in this class*; its body was an
input when these rows were measured, and the emitter compiles one from the tree now (`--compile-tree`, next
sections). Compiling a *new construct* from source is still the front end's work and this changes nothing about
it. Nothing here boots -- the disc that reads a package with an added record is the runtime
stream's instrument -- and a **middle** removal of an **export** is measured rather than refused (`--drop` renumbers
every later record and every payload reference to it, `make package-midremove`; a surviving body that still calls the
removed record by index is refused naming the body); what a middle removal still cannot do is take a **name** entry, because
a name is an index in every payload that carries one, so the drop only takes the table's last entry when nothing
names it.

## A new declaration in a state, over a class name, or taking arguments (measured 2026-12-14)

The round trip above is one shape: a no-argument declaration at the end of a class whose name the table appended.
Three more shapes of the same edit are measured now (`inventory/package_newdecl.csv`; four rows in this measurement,
eight after the emitter-compiled bodies below) -- every one add then drop back to the shipped file byte for byte:

| shape | spec | what changed | round trip |
|---|---|---|---|
| in a `state` body | `AmbientCreatures/FishBase.Flopping.DoNothingB` | placed before `Flopping`'s closing brace by `state_anchor`, its record's `Outer` the `State` export; name appended 313 -> 314 -> 313; file 73,342 -> 73,438 | **identical** |
| a state declaration overriding a class-level name | `GUI/ExtendedConsole.ConsoleVisible.ConsoleToggle` | the name is already in the table, so nothing is appended (2,116 -> 2,116); the writer separates the two positions by the state the spec names; exports 3,682 -> 3,683 -> 3,682, file 658,290 -> 658,374 | **identical** |
| taking arguments and a local | `StargateMenus/SinglePlayerNewGame.DoStuff(int Count, string Tag)` with `local float Scale` | 4 exports written -- the function, two parameters and the local, from the declarations as `--add` already does -- and 3 names appended (`DoStuff`, `Count`, `Tag`: 1,016 -> 1,019); file 285,884 -> 286,124 | **identical**: 1,019 -> **1,016** names, 1,813 -> **1,809** exports |
| the control (class level, no arguments) | `StargateMenus/SinglePlayerNewGame.DoNothingB` | 1,016 -> 1,017 -> 1,016, file 285,884 -> 285,981 -> 285,884 | identical |

**A drop that released a tail run of names takes them all back.** The arguments row's drop had to remove three
entries and the old rule (`gone_name == len(pkg.names) - 1`) could not: a new declaration's parameters and locals
append their names *after* its own, so the function's name is not the table's last entry and the file came back
35 bytes long (285,919 against 285,884). `pop_name_tail` now pops from the table's tail while each entry is
unreferenced since the cut, bounded by `name_floor` -- the table length the round trip started from, passed only by
`--roundtrip-new`, so a shipped table's own unused tail is never swept up. `--check` drives the floor, the pop, a
name the text still spells (the pop stops) and the no-floor case.

**What this does not prove.** These four rows' bodies are the empty stub `--body 040b47` (the four compiled bodies
are the next section). Compiling a new *construct* from its text remains the front end's open item, and nothing
here boots.

## The body of a declaration the corpus does not carry is the emitter's (measured 2026-12-14)

`--add` writes every structural field of a new declaration's record, and its body was the one field that was an
input: the emitter walks a package's `Function` exports, and a declaration the package does not export yet has none
in its output. The dependency runs the other way too -- a new declaration's parameters and locals are exports
`--add` creates, and their one-based compact indices are what a compiled body names -- so the body cannot be
compiled before the record exists. `tools/uscript-package.py --compile-tree TREE` (default `--text-dir`) runs the
two passes itself:

1. `--add` builds the record with the bare trailer `04 0b 47` (the shape a bodyless declaration compiles to) and
   writes that one package to a temporary `System/` directory -- the dump is never touched.
2. `tools/uscript-emit.py --only PKG` runs over that one package against the source tree, and the emitter's `ours`
   for the new declaration -- the row that differs from the placeholder, or the identical row when the body is the
   stub -- is its body.
3. The real pass rebuilds the package with that body.

**Four bodies compiled from text, and every one round-trips** (`inventory/package_newdecl.csv`, eight rows with
`body_from=emitted`, `make package-newdecl`; the four rows above are empty bodies and compile to `040b47` the same
way):

| declaration (`StargateMenus/SinglePlayerNewGame.*`) | body it compiles to | what it exercises | add -> drop |
|---|---|---|---|
| `int DoAnswer()` { `return 42;` } | `042c2a040b47` (6 bytes) | a literal return | `285,884 -> 286,024 -> 285,884`, identical |
| `int DoSum(int Count)` { `Count = Count + 1; return Count;` } | `0f00531c9200531c26160400531c040b47` (17) | a parameter read and write (`0x53` is the parameter record the add created) and `IntAdd` | `285,884 -> 286,102 -> 285,884`, identical |
| `int DoCheck(int Count)` { `assert(Count > 0); return Count;` } | `092b009700531c25160400531c040b47` (16) | an `assert` whose uint16 operand is **43** -- the line the declaration's text sits on -- read from the new text, not from a shipped byte | `285,884 -> 286,105 -> 285,884`, identical |
| `float DoLocal(int Count)` { `local float Scale; Scale = 1.0; if (Count > 0) { Scale = 2.0; } return Scale;` } | `0f00551c1e0000803f0721009700531c25160f00551c1e000000400400551c040b47` (34) | a local record, a float literal, a comparison and an `if` | `285,884 -> 286,222 -> 285,884`, identical |

The `body_from` column reads `emitted` on all eight rows; `--body` is kept for a script the tree does not spell.
`tools/build.sh --add PACKAGE/CLASS.FUNCTION` needs no `--body` for the same reason: stage 6 passes
`--compile-tree "$out/text-tree"`, so a declaration an `--edit` adds to the tree has its body compiled there. The
whole pipeline on that edit (`--target hybrid --emit --edit StargateMenus/SinglePlayerNewGame=SPNG.uc --add
StargateMenus/SinglePlayerNewGame.DoAnswer`) runs every stage to PASS: stage 6 reports `1 new declaration body(ies)
compiled by the emitter (0 bare stub)`, the manifest reads **17 identical + 1 expected edit**, and `StargateMenus.u`
goes 285,884 -> **286,024** (sha256 `fa72b7ebb7688c77…`) -- the same `sha_added` the `package_newdecl` row records
for `DoAnswer`. The two-pass path is deterministic: a second round trip writes the same `sha_added`
(`fa72b7ebb7688c77`). `tools/uscript-emit.py --only` now accepts the package name its help prints (`--only Engine`
used to match no `Engine.u` and exit 2).

**What this does not prove.** The bodies use constructs the corpus spells, so each rule is one of the eleven
thousand measured ones rather than an unverified one; a *new* construct is still `docs/UNKNOWNS.md` U52's question,
with no byte oracle. And nothing boots: a package this path writes with an added record has been read back by this
project's reader only, which is the runtime stream's disc experiment.

## The `FunctionFlags` word is a rule, not a residue (measured 2026-11-30)

`--add` wrote a `Function` record's `FunctionFlags` dword as `0x20000 | bits | Defined` and took `--flags` for a
declaration "whose rule the corpus has not settled": that rule was exact on 7,175 of 7,554 class-scope declarations
and 1,193 of 1,545 overrides, and the residue was named as the `event` bit and `Defined`. Read as five inputs the
word is exact on **9,683 of 9,683** declarations the class text spells (`inventory/function_flags_rule.csv`,
`make function-flags-rule`) — no residue:

| input | rule |
|---|---|
| access | `private` 0x40000, `protected` 0x80000, otherwise Public 0x20000 |
| modifier bits | `final` 1, `iterator` 4, `latent` 8, `singular` 0x20, `simulated` 0x100, `exec` 0x200, `native` 0x400, `event` 0x800, `static` 0x2000, `noexport` 0x4000, `const` 0x8000 |
| `Defined` | 0x2 when the declaration has a body, and not when it is a stub (`;`) |
| `Net` / `NetReliable` | 0x40 / 0x80 from the `replication { }` entry that names the function, read from the class or the nearest ancestor -- **across a package boundary** when that ancestor's `super` is an import |

**The word does not inherit itself, and that was the old rule's error in both directions.** An override that spells
`function` over an `event` base carries no `Event` bit (`LevelInfo.Destroyed`), and one that spells `simulated` does
carry `Simulated` (`Controller.DisplayDebug`). What an override inherits is the *replication entry*: `ServerFire` is
declared across a dozen Stargate classes with no modifier at all and ships 0x200C2 because `Weapon`'s block names it.
The block has to be read with a balanced-paren scan, not a regex: a condition may nest parentheses
(`if ( bNetOwner && (ViewTarget != Pawn) )`), and a condition read to its first `)` drops every entry behind it —
that one reading took the residue from 69 rows to 24.

<!-- generated:function-flags-rule -->

**The `FunctionFlags` word is a rule: 9683 of 9683 declarations the class text spells reproduce the shipped dword exactly, 0 differ** (`inventory/function_flags_rule.csv`).

| how the word was reached | declarations |
|---|---:|
| `class` | 8418 |
| `stub` | 1064 |
| `class-entry` -- an ancestor's replication entry | 175 |
| `import:Engine.Weapon` -- an ancestor's replication entry | 7 |
| `import:Engine.Vehicle` -- an ancestor's replication entry | 5 |
| `import:Engine.PlayerController` -- an ancestor's replication entry | 4 |
| `ancestor:Controller` -- an ancestor's replication entry | 2 |
| `ancestor:Vehicle` -- an ancestor's replication entry | 2 |
| `import:Engine.Controller` -- an ancestor's replication entry | 2 |
| `import:StargateGame.StargateWeapon` -- an ancestor's replication entry | 2 |
| `ancestor:StargateVehiclePassenger` -- an ancestor's replication entry | 1 |
| `ancestor:UnrealPlayer` -- an ancestor's replication entry | 1 |

<!-- /generated -->

**What the twenty-four needed, and why the last four went.** 24 -> 4 is two rules, and the first is the instrument the
paragraph here used to name: the walk crosses the package boundary. A base outside the package is reached through an
import whose text lives in that package's own file, and the import's **`package` field is a reference to the package
import that holds it** (`0xFFFFFFFE` = -2 = the second import, `Engine`), not a name index -- reading `class_package`
there answers the metaclass's package, `Core`, for every class in the build, which is why a first attempt at the walk
resolved nothing. The walk now continues on *that* package's own `super` chain and `basis` says which side answered
(`import:Engine.Weapon` 7, `import:Engine.Vehicle` 5, `import:Engine.PlayerController` 4, `import:Engine.Controller` 1,
`import:StargateGame.StargateWeapon` 2).

The second rule was not a walk at all, and it is why crossing the boundary alone moved 24 to 7 and then 7 to 17 before
it was read correctly: **an entry sets a bit only when its name is a function the naming class declares**. A
`replication { }` block names properties as well as functions (`Engine.Inventory`'s `reliable if(...)
Charge,ThirdPersonActor` is a `var() travel int Charge`), and the word is a *record's*, so an entry over a property
sets nothing -- which is exactly why `Weapon.Charge` ships `0x20002` with a block above it that names `Charge`. The
filter has to read **every** declaration rather than the first per name: `Engine.Weapon` declares `ServerFire` twice
and a name-major index drops both.

**The last four were reading bugs, not missing rules (measured 2026-11-30).** 9,679 -> **9,683 of 9,683**, with no
residue, and neither rule is about `FunctionFlags` at all:

- **A comment inside an entry list drops the list's first name.** `StargatePlayer`'s block reads
  `reliable if ( Role==ROLE_Authority )\t// Client Side functions\n\t\tClientPawnDied, ClientNotifyInventoryChanged;`
  -- a segment read to the next comma began with `// Client Side functions`, failed the name test, and took
  `ClientPawnDied` with it. `UpdateWeaponMenu` sat behind the same shape. The list is read with both comment forms
  stripped (block comments first, which may span the comma).
- **An import's package file is spelled its own way.** `BotBase`'s ancestor is `ScriptedController`, whose import
  names the package `Gameplay` while the dump's file is `GamePlay.u`: on a case-sensitive filesystem the lookup
  missed, the chain read as ended, and `SetNewTeam`'s entry (in `Engine.Controller`) was never reached. `_load`
  matches the directory entry case-insensitively now.
- **`PlayerController.ClientReceiveIntStat` needed the guard fold *and* the comment rule.** Its entry sits between
  `#ifdefXBox` and `#endif`, and `#ifdefXBox` is not a name but is also not a comma: the directive is blanked and
  the dead arms (`#ifdefPC`, `#ifdefPS2`) are blanked with it, using `tools/text-branches.py`'s `guard_map` -- the
  same fold `docs/CLASS_DEFAULTS.md` needed for `TexModifier.ETexCoordSource`, not a second copy of the rule. So an
  entry inside an arm this build never compiled sets nothing.
- `--check` now holds both readings on synthetic text (a comment inside a list that continues past it, and an entry
  in a `#ifdefPC` arm that must not set a bit), and the copy with either rule reverted prints its own `FAIL`.

**What this changes.** `--flags` is still an input for a caller with a reason of its own, but no declaration needs
it: `make package-newdecl` writes `DoNothingB`'s record with the rule alone and the round trip still returns the
shipped `StargateMenus.u` byte for byte (its word is 0x20002 either way, and the artifact's `flags` column now reads
`modifiers`). Nothing here boots, and the word is the compiler's *class* of decision, so a construct whose
declaration spells a modifier this table does not name is a refusal rather than a default.

## The binary half: a class's defaults stream is a payload this writer writes

`tools/defaults-emit.py` renders a class's `defaultproperties` block as the *text* a compiler would consume, and the
stages above write the text and the bodies. A class record also carries its defaults as a **binary property
stream** after its property list, and until now nothing here wrote one — a rebuilt class with an edited default
still shipped the retail bytes. `tools/uscript-defaults.py` is that writer, scored the only way a writer can be:
against streams that already exist.

    make defaults-write       # the artifact below, from the shipped tree (needs the dump)
    python3 tools/uscript-package.py --dump "$SG1_DUMP/System" --emit-dir "$WORK/emit" \
        --defaults-dir "$WORK/defaults-streams" --write "$WORK/rebuilt"

Two measurements, in the order of what they prove about the encoder:

* **identity** — every located block is parsed, re-encoded from the parse and compared with the shipped bytes:
  **1,986 of 1,986 exact, 0 differing**, over **15,853 tags**. That is the tag encoder (name index, info byte, bool
  bit, array bit, struct name index, the size forms and the `None` terminator) on every block the locator
  publishes, not on examples.
* **text** — each class's `defaultproperties` block in the merged tree is typed against the class's own declared
  properties, encoded and compared with the shipped stream: **1,981 of 1,981 exact**, **0 differ**, **0 refused**
  (was 1,953 / 2 / 26). The 26 were three shapes and two wrong readings, all five now written: a **delegate
  property**'s value is `{class export, handler name}` and compiles from the name the renderer writes
  (`tools/delegate-defaults.py` measured it; the renderer used to write the raw bytes as an FString, which is also
  why five classes' `"` or newline broke the line outright); an **inline enum member** (`var ... enum E { .. } M;`)
  was missing from the struct census, so `Scale.SheerAxis` was a `struct-member` refusal; the enum table's comma
  split read `Engine.TexModifier`'s last `ETexCoordSource` element as `#endif` followed by `TCS_NoChange`, one
  `line-shape` refusal, and the body is now folded to this build's preprocessor branches; a float that needs more
  than six decimals (`GamePlay.LavaVolume.ViewFog`) is written as the shortest text that packs back to its float32;
  and an **object reference names its Outer**, which for a subobject is the class that declares it
  (`Sound'AlkeshBomber.TakeHit'` and `Sound'GoauldDrone.TakeHit'` were one spelling, `Sound'Engine.TakeHit'`).

<!-- generated:defaults-write -->

**1986 of 1986 located class blocks re-encode from their own parse; 1981 of 1986 compile from the rendered text, byte for byte; and 1697 of 1697 default subobject blocks compile from the same tree, byte for byte.**

| | blocks |
|---|---:|
| located class blocks | 1986 |
| identity: re-encoded from the parse | **1986 exact** |
| class text: compiled from the tree | **1981 exact**, 0 differ, 0 refused |
| class blocks carrying a struct | 362 |
| class blocks carrying an array | 377 |
| default subobject blocks | **1697 exact** of 1697 (0 differ, 0 refused, 0 missing) |
| class blocks added where the payload carried none | 0 |

<!-- /generated -->

**The 451 refusals this page used to name were four grammars, not one, and three of them are now written.**
`tools/uscript-defaults.py` refused by *element* shape until this pass; 661 properties carried the refusal, and the
three shapes below are 635 of them.

* **An array whose element names a class is an array of object references** — 300 properties. `array<export
  editinline ParticleEmitter>` (190), `array<export editinline RosterEntry>` (71), `array<VoiceSet>` (9),
  `array<Material>`, `array<SGInteraction>`, `array<SVehicleWheel>`, `array<Sound>`, `array<GameMenu>` and the rest:
  each element is **one compact index** into the export/import tables, exactly the index a scalar `Object` property
  writes, and nothing per element is tagged. The element text (`SpriteEmitter'SpriteEmitter0'`) resolves against
  the class's own exports — through the export whose **outer is this class**, which is what makes a package with
  several subobjects of one name (`Sharpeffects` has 34) resolve to the right one.
* **An array whose element names a struct is `[count][one tagged block per element]`** — 23 properties. Each
  element is a property block of its own fields terminated by `None`, so an element ends at *its own* terminator,
  not at the array's end. That is not a second rule: `tools/map-to-t3d.py`'s `decode_struct_elements` measures it
  over the level payloads, and the defaults blocks obey it too (`FaceInformation`, `DriverWeaponStruct`,
  `PassengerWeaponStruct`, `SoundDataStruct`, and `InterpCurve.Points`, an array inside a struct).
* **A struct's value is a tagged block of its fields, and the field's *declared* type picks the tag** — 146
  properties at the top level, plus every struct inside the two shapes above. `Range` compiles as `Min`/`Max` float
  tags and a `None`; `Region` as four int tags; `Plane` — which is not one of the three packed structs in this build
  — as four float tags; `InterpCurve` as one `Points` array tag holding four `(InVal,OutVal)` blocks. The
  declarations come from `inventory/struct_members.csv` (`tools/struct-members.py`), the same artifact
  `uscript-emit.py` reads for struct member types, so a field whose tag type the census cannot name is a refusal
  (`struct-member`) rather than a guess. A **fixed-size** array of a struct (`var Color TeamColors[4]`, `var Vector
  Offsets[2]`, `var Region Bevel[4]`) is the same tag per element with the index in its info byte — 106 properties.
* **`None` is a reference like any other, and its index is 0** — 21 properties (`Images(2)=None`,
  `AttachmentClass=None`). The text's `None` is the name-table entry 0, which is what the shipped streams write.

**The FString length prefix is a compact index, and eleven blocks stopped differing because of it (measured
2026-11-30).** `prop-stream.read_fstring` chose between a one- and a two-byte prefix on **bit 7**, which is the
`0x8000`-flagged form a UE1 reader expects; this build never writes that form. The prefix is the **compact index**
(the name-index codec, no sign bit) and its value is the text length plus one — one byte below 64 characters, two
above (`41 01` for 64), four for a longer one — and the text follows it with its terminating NUL. All **22** prefixes
in the located blocks that reach the second form read as a compact index equal to `size - 2`, and every `Str` tag's
`size - text bytes` is 2 (`--rules` prints the histogram). The old reading decoded every text of 63..127 characters
with a **stray first character** — which is why a handful of blocks wrote one byte too many — so the reader and the
writer were both corrected. The 2 that still differ are not this: one is a `Vector` whose printed text does not
round-trip to its float32 (`LavaVolume.ViewFog`), the other a duplicate name index (`GoauldKillerDroid`).

**The splice is a length-checked replacement, and a compiled stream may be a different length.** `tools/uscript-package.py
--defaults-dir` reads the writer's `manifest.csv` (package, class, start, length, shipped_length, stream), re-reads
the shipped block at that start and **refuses** when the block it reads is not `shipped_length` bytes — the check
names the payload, so a stream that does not describe this class stops the package rather than shifting the rest of
it. The stream it splices is `length` bytes and need not be the shipped block's length: the `Class` export payload
grows or shrinks with it, the export table's `SerialSize` and every offset after it are re-laid exactly as stage 6
lays them, and the write reports the resized payload (`defaults streams: 1 written, 1 resized`).

**What the split means for a compile loop.** Every class whose block the writer compiles carries an edited
default as a stream -- the sweep renders **1,981** blocks of the 1,986 located (the other five have no
`defaultproperties` block to render) and all 1,981 compile to the shipped bytes -- **including an edited
delegate**, which resolves its handler name to the function index the shipped value carries. `--rules` prints the
tag histogram the encoder follows, and the sweep prints any residue by class, so the next grammar is measured
against it rather than guessed.

**What this does not prove.** The streams are the shipped bytes on the shipped tree, so nothing here is a
behavioural change, and no package carrying an edited stream has been booted — that disc is the other stream's
instrument (rebuild the hybrid tree with `--defaults-dir`, then `checkpoint-load.sh`).

## An edited default at a new stream length is written, re-laid and read back (measured 2026-12-14)

An edit to `defaultproperties` is the one compile-loop change the streams above had not been measured on: they are
the shipped bytes on the shipped tree, so every splice took the shipped length. `tools/uscript-defaults-edit.py`
(`make package-defaults-edit`, `inventory/package_defaults_edit.csv`) walks three edits over
`IpDrv.MasterServerUplink` — one `Str` value that grows the stream, one that shrinks it, and one that changes the
value at the same length — through the compile loop: `uscript-defaults.py --edit PKG.CLASS.PROP=Value` compiles the
stream, `uscript-package.py --defaults-dir` splices it in a rebuild whose bodies are an emitter run for that one
package (`--only IpDrv.u`), and the written package is read back through the package reader and the defaults locator.

| edit | stream shipped -> compiled | file shipped -> rebuilt | payloads that differ | the block |
|---|---:|---:|---:|---|
| `MSUPropText="Advertise Server X"` (longer) | 211 -> **213** | 83,120 -> **83,122** | **1** | equals the stream, ends on the payload's last byte |
| `MSUPropText="Advertise"` (shorter) | 211 -> **204** | 83,120 -> **83,113** | **1** | equals the stream |
| `CachePlayerCount=1` (same length) | 211 -> **211** | 83,120 -> **83,120** | **1** | equals the stream |

So an edited default **does not have to fit its block**: the `Class` export payload is resized, every other payload
(533 of 534) is the shipped bytes, the names and import tables are unchanged, and the written block re-parses to the
edited value (`MSUPropText` reads `'Advertise Server X'`). The writer's own read-back holds it — `0 refused` — and
the file moved by exactly the stream's delta on each row. `--check` drives the read-back predicate on synthetic
tails and holds the three rows' shapes (grow, shrink, same length; delta equals the file's move; one payload
differs).

**What this does not prove.** Nothing here boots — a package carrying an edited default is a disc the runtime stream
builds — and the other shapes the encoder carries (an edited array's element count, a struct field) are the same
splice and are not in this table.

## A class's default subobjects are compiled from the same text (measured 2026-12-15)

A `Class` export is not the only export with a defaults stream: its **default subobjects** (`Begin Object
Class=.. Name=..` blocks in the rendered `defaultproperties`, 1,697 over the 18 packages) are exports of their
own, and each carries its own property block as its payload. `tools/uscript-defaults.py` compiles those blocks
from the same merged tree now, with the subobject's own class as the declaration closure and its own export as its
delegate subject. The sweep counts them in `inventory/defaults_write.csv` beside the class blocks and the
generated block above renders both: **1,697 of 1,697 compile byte-identically**, 0 differing, 0 refused, 0
missing.

**What the measurement needed.** The rendered tree already carried 1,697 `Begin Object` blocks, but they were not
the same text a compiler would consume until four things moved:

* **180 one-tag blocks were rendered as empty blocks.** `defaults-emit.block_for_export` applied the
  two-property candidate floor, which withholds a subobject whose whole payload is one declared tag (`U55`'s
  `subobject_block` accepts exactly that shape). `block_for_export` now takes the whole-payload one-tag rule,
  and the renderer's subobject property count moves 17,089 -> **17,269** (of 17,269 rendered).
* **Eight `BeamEndPoints` arrays were unrendered.** Each element is a `ParticleBeamEndPoint` whose `offset` is a
  `RangeVector` of three `Range`s -- two nested tagged structs -- and both renderer depth guards stopped at 3/4.
  Raising them to 8 renders the eight arrays (the class-level block count is unchanged).
* **Fixed-array scalar lines dropped their element index.** `render_subobject` wrote `KInertiaTensor=3.0` three
  times instead of `KInertiaTensor=3.0`, `(3)=5.0`, `(5)=5.0`; `render_class` already printed `array_index`, the
  subobject path did not. The compiler's indexed-scalar branch then wrote the three tags (`KarmaParamsRBFull`)
  byte-identically.
* **A dotted struct-member enum type was not recognised.** `declared_id` looked up `actor.emsgtone` as a whole
  where the enum table keys `EMsgTone`; 298 `VoiceDesc`-bearing subobject blocks refused `member-type-actor.emsgtone`.
  The lookup now uses the tail after the last dot, and those 298 compile.

**A subobject delegate binds its own export or the container class, and the text has the rule.** 155 of the
corpus's 194 delegate values in subobject blocks bind the subobject itself; the other 39 bind the container class.
Every one of the 39 has a handler its subobject class chain does not declare and the container class does (the
same test over `inventory/function_flags.csv` + the super map separates all 194). `compile_text` takes the
subject class and container export, and `View.ref_outer` now separates the duplicate-resolution context from the
delegate subject: an object reference inside a subobject block resolves against its **container class**'s
exports (`QuestionPage.cPanel.MyComponents` -> `cYesButton`), while the delegate's object index is the subobject's
own export. Both are driven by synthetic cases in `uscript-defaults.py --check`.

**The splice writes subobject streams beside the class streams.** `--write-dir` writes `subobjects.csv`
(`package,class,subobject,start,length,shipped_length,stream,sha256`) and `uscript-package.py --defaults-dir`
splices each one at its located start, resizing the subobject export's payload when the compiled stream changes
length and relaying the tables exactly as it does for a class. On the shipped tree one package (`StargateMenus`,
93 class + 176 subobject streams) rebuilds **byte-identical**; a `--default-edit` of
`StargateMenus/InGameMenu.cExitBN.Caption="Return to Main Menu X"` compiles the block 114 -> **116** bytes,
grows `StargateMenus.u` 285,884 -> **285,886**, and read back has one differing payload (that subobject export)
with the class streams untouched (`inventory/package_defaults_edit.csv`). The four-row edit artifact also carries
the class-level grow/shrink/same-length rows; its subobject row is the same write path.

**What this does not prove.** Nothing here boots: a package carrying an edited subobject default is still input
to the runtime stream's disc. The 148 empty subobject blocks (a lone `\x00` terminator) compile to that byte and
are counted in the 1,697; the 769 unread exports `U55` counts by kind are not `Begin Object` blocks in the tree
(641 are classes whose closure declares no property) and are not part of this count.

## The writer's output is a function of its input, not of its order (measured 2026-12-01)

PLAN 6.3 asks for a rebuild that diffs cleanly between runs. After the emit determinism, the residue it named was a
compiler's *ordering*; this is the writer's half of that, and it is the half a repeated run cannot reach: two runs of
one command agree because both walk the tree in the same order and hash with the same seed, so an order-dependent
writer reads exactly like a deterministic one. `tools/package-order.py` (`make package-order`,
`inventory/package_order.csv`) runs stage 6 three ways over the same eighteen packages — hash seed 0, seed 31337,
and a class tree whose files were **created** in reverse listing order — and every package is the same bytes each
time: **18 of 18 identical, 0 differ**, 12,472 `Function` payloads and 2,319 class texts written per run. So the
tables, the payload order and the name indices are a function of the input; what 6.3 still leaves to a compiler is
which order *it* would have chosen. `--check` in `make ci` holds the committed rows to three runs each.

## The manifest a compile loop reads: one row per class, joined from the four writers (measured 2026-12-01)

The stages above each answer their own question, and a rebuild reads all four at once. `tools/compile-manifest.py`
(`make compile-manifest`, `inventory/compile_manifest.csv`) **joins** them at class granularity: the declarations
the class spells and its `defaults_state` (`compile_readiness.csv`), the bodies the emitter writes and how many are
state bodies (`uscript_emit.csv`), the `FunctionFlags` rows the rule reproduces (`function_flags_rule.csv`), and the
U46 change points it carries (`header_run_residue.csv`). The join is also a **drift gate**: an artifact naming a
class the readiness table does not is a `FAIL` rather than a row, because that is a class one writer would write and
a rebuild would not describe (`--check` in `make ci`, no dump).

<!-- generated:compile-manifest -->

**2319 of 2319 classes are written from this project's own output; the 1115 with nothing to write, the 14 that are native-only and the 0 whose U46 pairs are left as shipped are counted here and named in the artifact's `note` column.**

| package | classes | bodies | state bodies | flags exact | pair residue rows | written |
|---|---:|---:|---:|---:|---:|---:|
| `AmbientCreatures` | 18 | 97 | 34 | 59 | 0 | 18 |
| `Core` | 7 | 19 | 0 | 53 | 0 | 7 |
| `Editor` | 16 | 23 | 0 | 37 | 0 | 16 |
| `Engine` | 367 | 3398 | 365 | 3262 | 0 | 367 |
| `Fire` | 7 | 0 | 0 | 0 | 0 | 7 |
| `GUI` | 148 | 719 | 5 | 734 | 0 | 148 |
| `GamePlay` | 262 | 382 | 38 | 334 | 0 | 262 |
| `IpDrv` | 14 | 83 | 0 | 104 | 0 | 14 |
| `Sharpeffects` | 158 | 40 | 7 | 31 | 0 | 158 |
| `StargateContent` | 567 | 1834 | 669 | 1100 | 0 | 567 |
| `StargateGame` | 306 | 3256 | 846 | 2317 | 0 | 306 |
| `StargateMenus` | 98 | 334 | 0 | 334 | 0 | 98 |
| `StargateVehicles` | 142 | 545 | 149 | 386 | 0 | 142 |
| `Stargateeffects` | 77 | 58 | 12 | 46 | 0 | 77 |
| `UDebugMenu` | 38 | 157 | 2 | 155 | 0 | 38 |
| `UPreview` | 4 | 13 | 2 | 11 | 0 | 4 |
| `UWindow` | 78 | 731 | 8 | 720 | 0 | 78 |
| `UnrealEd` | 12 | 0 | 0 | 0 | 0 | 12 |
| **all** | **2319** | **11689** | **2137** | **9683** | **0** | **2319** |

<!-- /generated -->

Three of the four states a row can hold are not blockers and are named so they cannot be read as one: `no-functions`
(a class whose text declares nothing has nothing to write -- 1,115 of 2,319, most of them content classes that are
all defaults), `native-only` (every declaration is `native`, so no package carries a script body for it -- 14, the
class of `Engine.CacheManager`, `Engine.FileLog` and `Engine.Movie`), and `pairs:U46` (a label for a class whose
text carries a change point in `header_run_residue.csv`; that artifact is now **0 change points**, because the
pair rule is exact on 11,687 of 11,687 anchored rows, so no class carries the label today). A row is
`written` 0 only for a defaults state outside the four, a readiness blocker, a flags word the rule misses, or a
class that declares script functions and has no emitted body; that last shape is the one the join exists to catch,
and it is **0 classes** today.

**What the join proves.** Every one of the 2,319 classes is written from this project's own output: 11,689 bodies,
9,683 flags words exact, 2,319 defaults states accounted, and no class where a declared script function has nothing
behind it. What it does not prove is that the *set* is closed: the manifest reads the artifacts, so a class missing
from all four is a class it cannot see -- `inventory/classes.csv` is the roster the readiness table is built from,
and the 2,319 is that roster's count.

## A declaration's arguments are records, and the writer builds them (measured 2026-12-01)

`--drop` has cascaded since the previous bundle: a `Function`'s parameters and its return value are exports of their
own (`9,335 of the 12,472` `Function` exports own one, 24,508 records between them). `--add` wrote `Children` 0, so
that shape had no writer path back in, and a compile loop that edits a declaration's *arguments* could remove one and
not restore it. The record was the missing measurement, not the missing code: `tools/property-record.py`
(`make property-record`, `inventory/property_record.csv`, `--check` in `make ci`) joins **22,086** records
over **1,119** classes to the declaration each class's own text spells. The join reads them in **chain**
order -- `Children` head, then each record's `Next`, then the parameters in declaration order and `ReturnValue` last
-- not table order, which is why it could not be done before the front was read. It pairs **11,550** children with a
declared name; the rest are the `local` records a body declares, which this census keys separately because its
subject is the argument records (the row's `declared` column is empty for them; the local census is
`inventory/local_records.csv`).

| kind | records |
|---|---:|
| `ObjectProperty` | 6,151 |
| `FloatProperty` | 3,466 |
| `IntProperty` | 3,110 |
| `StructProperty` | 2,929 |
| `BoolProperty` | 2,901 |
| `StrProperty` | 1,969 |
| `ByteProperty` | 626 |
| `NameProperty` | 409 |
| `ClassProperty` | 359 |
| `ArrayProperty` | 166 |

**The payload is `[0][0][Next]` + `ArrayDim` + `PropertyFlags` + a compact Category name index + an optional type
reference** (the Category is `0` on every function-owned record; a class-level `var(X)` property carries the
`var` category there, and the Net flag adds a two-byte field -- `docs/UNKNOWNS.md` U53). `Super` is 0 on
every record; `ArrayDim` is 1 on every one; and the trailing compact value is the **type** and nothing else -- the
class an `ObjectProperty` holds, the struct a `StructProperty` names, the enum a `ByteProperty` carries, the
metaclass of a `ClassProperty`, the `Inner` record of an `ArrayProperty`. It resolves to the declared type on
**5,928** rows, and the primitives carry no reference at all (`ref=0` on **12,558** rows), which is
the same finding the local-variable work in `docs/UNKNOWNS.md` states from the other side: a property payload holds
no *name*, so the class a local is typed with is read from the class's text or from this reference, never from the
export record.

**The flag word is the declaration's bits plus the type's.** `0x80` `Parm`, `0x100` `out`, `0x10` `optional`, `0x20`
`coerce`, `0x1` `const`, and `0x580` for a return value (`Parm|OutParm|ReturnParm`) -- and on top of those a
per-`(kind, type)` word: `0x400000` on every `StrProperty`, every `ArrayProperty` and the struct types a package
declares, `0x4000008` on the GUI object classes, `0` on the primitives. That word is constant per key over the
corpus (**371** keys, none with two values among the rows whose declaration parses), and **no reading here names the
bit**: the writer takes the modal word from the census and refuses a key with a tie, rather than calling `0x4000008`
something it has not measured.

**Three of the record's fields are the shipped table's, and the drop is what knows them.** A record's *position* is
the retail compiler's choice (6.3), so `--at` takes it; the records a declaration overrode were remapped by the drop
to their ancestor's `Super`, so `--repare` takes that set; and the member that linked to the declaration is not
recoverable from the chain or the text -- it can be a **variable**, and `PickDestination`'s is record 162 -- so
`--link` takes the predecessor. All three are the drop's own output (`st["override_keys"]`, `st["link_keys"]`), so the
round trip is one tool's two halves rather than a fixture handed to the writer.

`make package-children` runs seven declarations, each a drop and an add, and compares whole files both ways
(`inventory/package_children.csv`):

| declaration | records | drop -> add |
|---|---:|---|
| `SGPageBase.InitComponent` -- 2 object params, `Super` **-86** (an import), 23 overrides | 2 | **285,884 -> 284,975 -> 285,884**, identical both ways |
| `TransientAmbientCreature.PickDestination` -- object param, `vector` return, 4 state/class overrides | 2 | **73,342 -> 73,128 -> 73,342**, identical both ways |
| `SGPageBase.ButtonClick` -- 1 object param, 23 overrides | 1 | identical both ways |
| `OptionsEditBase.SaveSettings` -- `bool` return | 1 | identical both ways |
| `VirtualKeyboardPanel.UpdateKeyboard` -- 3 params | 3 | identical both ways |
| `InGameMenu.ButtonClick` -- 1 object param | 1 | **285,884 -> 285,177 -> 285,884**, identical both ways |
| `SGPageBase.ChangeHint` -- `string` param, base two levels up | 1 | **285,884 -> 285,631 -> 285,884**, identical both ways |

**Seven of seven close byte for byte**, and the shapes they cover are the ones a compile loop meets: a declaration
whose base is in another package (its `Super` is an **import**, an entry whose object name is the function and whose
`Outer` is the ancestor class), one whose base is a class the package does not extend but does descend from two
levels up, and one whose return is a struct. The one that used not to close was a text-insertion question, and it is
the rule now:

**The declaration goes back where the cut started, so `--before` takes an offset.** `InGameMenu.ButtonClick` used to
differ because the name anchor put the re-inserted text in front of the *next declaration*, which sits 84 characters
past the cut: a comment banner between the two bodies is not whitespace, so the declaration, its pair and the whole
class text moved with it (516 bytes). The drop knows the offset it cut at (`declaration_text` returns it),
`--before` accepts `@OFFSET`, and `--roundtrip` passes the cut's own start, so the declaration goes back where the
text had it and the package is the shipped file. `InGameInfoPanel.Update` had a 209-character banner between it and
its neighbour and closes for the same reason (the locals section below). What is left of the sampled twelve is
`CoopPlayerPanel.Timer`, and it is not a text or pair question at all -- see the next section.

**What it does not prove.** A body that declares a `local` was still refused when this section was measured; the
section below writes them. Nothing here boots: the disc experiment on `docs/L1_READINESS.md` is the runtime half, and
a package whose export table has gained a record with children has not been run.


## A declaration's `local`s are records too, and the writer places them (measured 2026-12-01)

`--add` built a declaration's parameters and its return value and **refused** a body that opens with a `local` --
"records too, and not written yet". That was the writer's last refusal on the declaration side, and it is the reason
a compile loop could not put back a declaration like `CurrentProfilePanel.SetProfile` (three locals) or
`CoopPlayerPanel.AddPlayer` (one). The records were never missing from the package: `tools/uscript-locals.py`
(`make local-records`) joins every `Function`'s shipped `Children` chain to the declaration its class text spells and
writes `inventory/local_records.csv` -- one row per `local` record, with the type, the kind, the chain position, the
shipped word and the verdict of each rule. It is the same join shape as `inventory/property_record.csv`, run on the
family that census left to the writer.

<!-- generated:uscript-locals -->
**6,428 `local` records over 2,940 functions, and the four rules that write them hold on all of them** (`inventory/local_records.csv`; `tools/uscript-locals.py`): the `Children` chain is the parameters, then `ReturnValue`, then the locals in declaration order (**2,938 of 2,940** functions chain exactly that way), the kind is the declared type's property class (**6,428 of 6,428**), the word is the type's own (**6,428 of 6,428**; the words themselves: 0x0 5,925, 0x400000 453, 0x4000008 50) and `ArrayDim` is the declared `[n]` (**6,428 of 6,428**).

The word is scored against two measurements, so that a table cannot agree with itself: **183** of the **361** `(kind, type)` keys appear in the parameter census (`type_word`) and take its word there, and the other **178** appear only as locals -- a GUI class nothing takes as a parameter, a struct only a body names -- so they are measured here and written to `inventory/local_words.csv`, each from rows that agree (**0 keys with two words**). A local's `PropertyFlags` is therefore **not** zero, as an earlier reading had it: a `string`, an `array<...>`, a struct holding one, or a GUI object carries `0x400000` / `0x4000008`, and an `int`, `float`, `bool` or plain object carries 0. `--add` writes the word the way it writes a parameter's, with no Parm bit set.
<!-- /generated -->

**Four rules, and the census scores each one against the shipped package.**

* **Position.** The chain is the parameters in declaration order, then `ReturnValue`, then the locals in declaration
  order -- which is not table order, so it is read by following each record's `Next` from the function's `Children`
  head. Every function whose declaration has a local is checked as a whole chain, not row by row.
* **Kind.** The declared type's property class, by the rule `--add` already applied to a parameter -- and the census
  found three ways that rule was wrong, none of which a parameter-only census could show, because a local is where a
  type is used that no signature spells: **an enum name is a `ByteProperty`** (`ESurfaceTypes`, `eKillZType` -- an
  export or import whose class is `Enum`; the old rule typed every one as an `ObjectProperty`); **a dotted name is
  that package's type** (`GameInfo.KeyValuePair`, `MaplistRecord.MapItem`); and **only a type record answers** --
  `Engine` declares a `FloatProperty` named `Volume` and an `ArrayProperty` named `TeamInfo` beside the classes of
  those names, so matching any export of the name typed a `Volume` local by whichever record came first.
* **Word.** A local's `PropertyFlags` is the **type's** word and nothing else: no `Parm`, no `out`. So the earlier
  reading, "locals are the children with `PropertyFlags` 0", is wrong wherever the type is a `string`, an
  `array<...>`, a struct holding one (`0x400000`) or a GUI class (`0x4000008`) -- and the rule is now scored two
  ways, because a table that lists the words it is checking says nothing: every key the **parameter** census already
  carries must agree with the local rows, and a key that appears only as a local (a GUI class nothing takes as a
  parameter) is measured here and written to `inventory/local_words.csv`, only where its rows are constant.
* **Dim.** `ArrayDim` is the `[n]` a declared name carries, and the bracket can be an **expression**:
  `float filter[MaxFilterEntries]` is `4` in the shipped record, resolved from the class's own
  `const MaxFilterEntries = 4;`. `--add` therefore resolves a dimension through `resolve_dim` and refuses one that is
  neither a number nor a const the class declares -- a parameter's `ArrayDim` is now written from the declaration too,
  where it used to be 1 on every record.

**An `#ifdefPS2` arm is text, not code, and the census is what showed it.** `Weapon.RenderOverlays` opens with a
`local vector NewScale3D;` inside `#ifdefPS2`; this build compiled the XBox arms, so that local is not a record, and
seven locals over the corpus sit in arms the build did not compile. `signature_of` now reads the declaration through
`active_arms`, which **blanks** an inactive arm rather than deleting it -- every character keeps its position, so the
pair a `Function` payload carries still names the right one -- and the writer inherits the rule with the signature.

`--add` writes all four fields, so a local is placed in the chain, typed, worded and dimensioned like any other
record. `make package-children` runs ten sampled declarations through a drop and an add and compares whole files both
ways (`inventory/package_children.csv`); the three added here are the first to carry locals:

| declaration | children | drop -> add |
|---|---|---:|
| `CurrentProfilePanel.SetProfile` | 3 locals | **285,884 -> 285,049 -> 285,884**, identical both ways |
| `CoopPlayerPanel.AddPlayer` | 1 local | **285,884 -> 285,275 -> 285,884**, identical both ways |
| `InGameScoreboard.MyOnPreDraw` | 4 locals | **285,884 -> 284,242 -> 285,884**, identical both ways |
| `InGameInfoPanel.Update` | 4 locals | **285,884 -> 284,913 -> 285,884**, identical both ways |
| `CoopPlayerPanel.Timer` | 7 locals | **285,884 -> 284,234 -> 285,884**, identical both ways |

**Twelve of twelve close byte for byte, and the last two were not missing rules.** `InGameInfoPanel.Update` was the
insertion anchor (a 209-character banner between it and `Timer`, now the cut offset -- the section above) and closes;
`CoopPlayerPanel.Timer` was a bug in the drop's own bookkeeping, recorded as three rotating member-chain `Next`
values and settled in the section below. The sample is also the census's control: every local row still matches its
shipped record on all four rules, so a round trip that started closing by writing *fewer* records would show up here.

**What it does not prove.** Nothing here boots. A package whose export table has gained a record with locals has not
been run, and the three rows above prove the bytes, not the loader -- that experiment is
`docs/L1_READINESS.md`'s disc, which the runtime stream owns.


## The relink names the owner by export number, and a cascade removes records below it (measured 2026-12-01)

`CoopPlayerPanel.Timer` was the last sampled declaration whose drop and add did not come back as the shipped file,
and every payload field it owns was already right: the class text, the pair, the payload and its seven `local`
records were the shipped bytes, and what rotated was the class's member chain -- `Timer` 1356 -> 1367, `AddPlayer`
1359 -> 1356, `MyOnDrawItem` 1367 -> 1359 (shipped -> added).

The cause is one line in the drop's relink. A cut rewrites the front of the member that named the removed record, and
the drop recorded that member's **owner** as `pkg.exports[target["outer"] - 1]` -- a *list index* into `pkg.exports`
**after** the cascade had been filtered out of it. A list index is not an export number once records are gone, and
this package is where the two diverge sharply: `Timer` is export 1359, its predecessor `AddPlayer` is 1367, the class
is 394, and **five of the eight records the cascade removes sit below the class** -- the locals of this `event` are
exports 76, 160, 271, 274, 290, 637 and 638, not 1360..1366, because a `Children` chain is not table order. So
`pkg.exports[394 - 1]` read export 399, a `StatusLB` property of a *different* class, and the drop handed the add the
key `(StatusLB, AddPlayer, Function, 2)`, which names no member of `CoopPlayerPanel`. The add's lookup missed, fell
back to the text's successor, and rebuilt the chain in the wrong order -- three links, no missing rule.

The names are now captured before the filter (`owner_map`), so the relink records `(CoopPlayerPanel, AddPlayer,
Function, 2)` and the add restores `AddPlayer.Next` to the new record. The measurement is one artifact row:
`inventory/package_children.csv`'s `CoopPlayerPanel.Timer` line moves from `**no**` / `round trip does not close` to
`yes` / empty, **285,884 -> 284,234 -> 285,884**, and the sample reads **12 of 12**.

**The rule, stated without the package.** An index into a list a filter has shortened is not an identifier: the
table's export number is the only key that survives a cut, so anything that reads a record's *owner* after a cascade
has to be resolved through a number-keyed map taken before it. This is the second bug of that shape in the writer --
the first was a *verification* harness resolving a function with `i + 1` instead of `e["index"]`
(`docs/L1_READINESS.md`), and both read as a broken writer from the outside. `--check` holds the invariant on a
synthetic table where two records below the owner are removed, and asserts that the shrunken list's index reads a
different name. The fixture guards the *shape* (that a cascade still produces a slip at all); the discrimination
against the old code is the artifact row above, which reads `**no**` / `round trip does not close` on the pre-fix
tool (`inventory/package_children.csv` before this commit).

## The `Super` a declaration writes is a rule the corpus scores, and the walk crosses packages (measured 2026-12-01)

Every declaration that overrides something writes a value in its `Super` field, and until now the writer derived it
from the class's **own** export table: the nearest ancestor in this file that declares the name, or the import the
class's immediate parent names. `SGPageBase.ChangeHint` broke that, because the ancestry leaves the file at the
first imported parent: `SGPageBase extends GUIPage`, `GUIPage extends GUIPanel` -- and that link is in `GUI.u`, not
in `StargateMenus.u`, so the class's own import table says a `ChangeHint` exists but not which class declares the
one this declaration overrides.

`tools/class-chain.py` (`make class-chain`, `inventory/class_chain.csv` + `inventory/super_rule.csv`, `--check` in
`make ci`) reads the ancestry from the **packages**, one hop at a time, and answers the value a declaration writes:
an export index when the base is in this file, an import index when it is in another. A level whose class this file
does not import is walked *through* rather than stopping the walk, because `Volume` is an `Engine` class that
`GamePlay` never imports while `Actor` above it is imported -- 18 class-level overrides read that way before the
step existed.

| | |
|---|---:|
| `Class`/`State` records in the 18 packages | **2,872** |
| whose whole ancestry stays in its own file | **1,109** |
| whose ancestry needs one other package | **1,389** |
| whose ancestry needs two | **1** |
| class-level declarations that write a `Super` | **3,633** |
| **the walk reproduces the shipped value on** | **3,633 (100%)** |
| declarations nested in a **state** (scored by the state chain, below) | 1,999 |

**`--add` now applies that rule**, through the same function (`tools/uscript-package.py`'s `super_reference` reads
`class-chain.resolve_super`), so the score above is the writer's rule and not a parallel description of it:
`SGPageBase.ChangeHint` drops and adds back to **285,884 bytes byte for byte** with its `Super` `-144` restored, and
the children round trip reads **six of seven**. The chain is read from `--dump` (the System directory), not from the
directory of the file being written, because a round trip's add runs on a temporary copy beside no other package --
a system dir derived per call finds no ancestor and refuses a base that lives one level up.

**The 1,999 state-nested declarations are scored by the same walk (measured 2026-12-14).** A state function's
`Super` walks the state chain first -- a state's `Super` names the state it extends, a same-package export or an
import whose `Outer` is a class import, resolved by the owning class because state names repeat -- and then the
class the state sits in and its ancestors, including that class, because a state function can override its own
class's class-level declaration. `tools/class-chain.py` reproduces **1,999 of 1,999 (100%)**: the old name-keyed
walk matched 1,180, and the 784 it missed were the repeated state names and the state imports whose package
`package_of_import` could not name through the class import. The last 35 were not a rule about bases at all; they
are two **text** rules, both measured over the corpus and each scored by a `--check` fixture on a synthetic class:

* **A same-class declaration later in the class text is not visible.** The compiler resolves `Super` from the
  declarations it has parsed so far, so a state function that sits above the class-level declaration of the name
  it overrides points at the *ancestor's* declaration instead -- `Pawn`'s state `Dying` declares `event AnimEnd`
  above the class's `simulated event AnimEnd`, so its `Super` is `Actor.AnimEnd` (`3197`), not `Pawn.AnimEnd`
  (`10246`); `AlarmSiren`'s state `Disabled` sits above `AlarmSiren.TakeDamage`, so its stub's `Super` is
  `Actor.TakeDamage` (`-327`). **16 rows**, each a statement earlier than the class-level declaration in its own
  text (`resolve_super` compares the pair's character position, the third word of the 16-byte run).
* **A state `ignores` entry is skipped.** The `Function` export the compiler writes for an ignored name is a no-op
  stub, not an implementation, so the walk passes through it: `Bird.Dying` ignores `BreathTimer` and its stub's
  `Super` is `Pawn.BreathTimer` (`-49`), past `TransientAmbientPawn.Dying`'s own stub; `Controller.GameEnded`'s
  stub of `KilledBy` resolves to `Actor.KilledBy` (`871`). **19 rows**, each a stub whose name the state's own
  `ignores` clause lists, read from the class's `ScriptText` (`ignores_by_state`). A bodyless *declared*
  `function f();` is not an `ignores` entry and is **not** skipped (`TestInfo`'s states `AA`/`CCAA`/`DDAA`/`EEDDAA`
  and `BotBase.Waiting.EndState` are the control rows the rule has to keep).

**The writer applies both rules.** `super_reference` passes the new declaration's character position to
`class-chain.resolve_super`, so an `--add` of a state declaration writes the `Super` the compiler would have:
the position is the one the edit's text cut names (`hr.candidates`), not a search. **The writer edits a state
declaration too (measured 2026-12-14).** `--drop`,
`--add` and `--roundtrip` take `PACKAGE/CLASS.STATE.FUNCTION`: a state declaration's record has `Outer` = the
`State` export, its state front is six values with the member-chain head in slot 4 (`[0][Super][Next][0][Children]
[Name]`, the slot 3 rule being a `Class`'s five-value front), and `super_reference` walks the state chain and then
the class chain through `class-chain.resolve_super`. `make package-statedecl` (`inventory/package_statedecl.csv`)
round-trips **ten of ten** sampled state declarations over seven packages -- each drop -> add the shipped file byte
for byte and add -> drop the dropped one, including three whose name the class also declares at class level
(`ExtendedConsole.ConsoleVisible.KeyEvent`, `BotEnemy.Ranged.NotifyTakeHit`,
`TeltakBot.StabiliseForTransport.HearNoise`). Three rules a rewritten front needed, each with a `--check` fixture:

* **A front's length is its kind's** -- five values for a `Class`, six for a `Function`/`State`/`Struct` -- not the
  first value equal to the export's own name index. Eight of the 15,522 shipped named fronts carry an earlier value
  equal to the name index, and a cascade that moved a `Super` onto its own name index (`GUIListBox` 378 -> 376
  against name index 376) stopped the read one value in and left `ScriptText`/`Children` stale: two of the ten
  samples differed on exactly two payloads until `front_at` read the kind's length.
* **A relinked front above a cut keeps its index through the renumber.** The drop records the predecessor it
  relinked in `fronts_touched` by its pre-renumber index, while the payload loop's re-read of the size dword is
  keyed by the post-renumber one: `BotEnemy.Ranged`'s `EnemyNotVisible`, the predecessor of the dropped
  `NotifyTakeHit`, was refused as `the shipped size dword is 117440512` until the set was shifted with the table.
* **A `ClassProperty` carries two references** -- the metaclass (the `Class` import on all 423 function-owned
  `ClassProperty` records in the corpus) and then the class the declaration names. One reference left
  `NotifyTakeHit`'s `DamageType` parameter record one byte short.

And a chain whose *next* level
this file cannot name answers the next ancestor it can, which the corpus endorses (all 3,633 agree) but a package
written against a tree with a different import table could disagree with.

## The constructs the corpus never spells: the front end refuses each one it is asked, by name (measured 2026-12-14)

Every body `tools/uscript-emit.py` compiles is a body the shipped corpus already contains, so `docs/PATH.md`'s
second critical-path item is a *construct the corpus never spells*. `tools/uscript-constructs.py`
(`make uscript-constructs`, `inventory/uscript_constructs.csv`) counts the lexer's own tables over the 2,319-class
tree — the keyword and operator tokens `tools/uscript-lex.py` carries, plus the one statement *shape* that has no
token of its own (a bare nested block: a `{` whose previous token is `;`, `{` or `}`) — and carries twelve spelled
constructs as controls, because a counter that answered zero everywhere would agree with a counter that finds
nothing (`+=` 835, `$=` 53, `switch` 337, `do`/`until` 9 each, `goto` 196, `assert` 100, ...). It then asks the
emitter, on one synthetic `Probe` class with a function per absent body construct, and records the answer: bytes, a
refusal and its reason, or a crash.

<!-- generated:uscript-constructs -->
**18 constructs the corpus never spells** — 13 refuse (13 of them naming their own spelling in the reason), 1 emit bytes, and 4 are declaration modifiers the declaration scan reads; 12 spelled controls count through the same pass.
**The refusals are the build's own limit.** The 13 refused spellings are 0 rows of the engine's operator table between them (`inventory/native_operators.csv`, counted per spelling): `Core.Object` declares no function for any of them, while the same count reads `+=` 5, `$=` 1, `<<` 2, `>>>` 1, `~=` 2, `**` 1 for the spelled controls.

| construct | kind | witness | corpus | sample | engine rows | the emitter's answer |
|---|---|---|---:|---|---:|---|
| `%=` | operator | `%=` | 0 | `Health %= 3;` | 0 | refused: a compound assignment whose operator this build installs no function for ('%=') |
| `&=` | operator | `&=` | 0 | `Health &= 3;` | 0 | refused: a compound assignment whose operator this build installs no function for ('&=') |
| `|=` | operator | `|=` | 0 | `Health \|= 3;` | 0 | refused: a compound assignment whose operator this build installs no function for ('\|=') |
| `^=` | operator | `^=` | 0 | `Health ^= 3;` | 0 | refused: a compound assignment whose operator this build installs no function for ('^=') |
| `<<=` | operator | `<<=` | 0 | `Health <<= 1;` | 0 | refused: a compound assignment whose operator this build installs no function for ('<<=') |
| `>>=` | operator | `>>=` | 0 | `Health >>= 1;` | 0 | refused: a compound assignment whose operator this build installs no function for ('>>=') |
| `**=` | operator | `**=` | 0 | `Health **= 2;` | 0 | refused: a compound assignment whose operator this build installs no function for ('**=') |
| `~~` | operator | `~~` | 0 | `return ~~Health;` | 0 | refused: a compound expression, which needs the statement walk ('~~ Health') |
| `?` | operator | `?` | 0 | `return B ? 1 : 2;` | 0 | refused: a compound expression, which needs the statement walk ('B ? 1 : 2') |
| `#` | operator | `#` | 0 | `return Health # 3;` | 0 | refused: a compound expression, which needs the statement walk ('Health # 3') |
| `->` | operator | `->` | 0 | `return Health -> 1;` | 0 | refused: a compound expression, which needs the statement walk ('Health -> 1') |
| `...` | operator | `...` | 0 | `return Health ...;` | 0 | refused: a compound expression, which needs the statement walk ('Health ...') |
| `not` | keyword | `not` | 0 | `return not B;` | 0 | refused: a compound expression, which needs the statement walk ('not B') |
| `nested-block` | shape | `{ after ; { }` | 0 | `{ Health = 1; }` | - | emits 0f016e0426040b47 (assign) |
| `public` | modifier | `public` | 0 | `function public int ModFn() { return 1; }` | 0 | declared (functions_of: rettype 'int') |
| `expands` | modifier | `expands` | 0 | `function expands int ModFn() { return 1; }` | 0 | declared (functions_of: rettype 'int') |
| `repnotify` | modifier | `repnotify` | 0 | `function repnotify int ModFn() { return 1; }` | 0 | declared (functions_of: rettype 'int') |
| `returns` | modifier | `returns` | 0 | `function returns int ModFn() { return 1; }` | 0 | declared (functions_of: rettype 'int') |
<!-- /generated -->

**What it settles.** Of the 18 absent constructs, **13 are refused** — twelve operators and the `not` keyword — and
every one of those refusals **names its own spelling**; **one emits** (the bare nested block: `{ Health = 1; }` is
`0f 01 6e 04 26 04 0b 47`, the inner statement's own bytes under shape `block`, a rule the corpus never witnesses);
and the four declaration modifiers are the declaration scan's: **all four** — `public`, `repnotify`, `expands` and
`returns` — are skipped as modifiers, so the function is declared with its `int` return
(`function expands int ModFn()` -> `rettype 'int'`). The first probe of the table read `expands` and `returns` as
**the return type** (`expands.int`), because `MODIFIERS` did not list the two keywords the lexer table carries:
adding them is the whole rule (`tools/uscript-emit.py`), and `--check` holds all four as a declaration fixture. No
probe crashed.

**The diagnostic the probe fixed.** The seven compound-assignment spellings this build installs no function for —
`%=`, `&=`, `|=`, `^=`, `<<=`, `>>=` and `**=`, which the lexer knows and the operator table does not list — were
declined by `_compound` and fell through the statement walk to `emit_call`, which refused them as *a call the
statement walk cannot bound (a receiver, or a statement after the call)*, a message pointing at a receiver. The walk
now names the declined operator (`a compound assignment whose operator this build installs no function for
(`%=`)`); `--check` holds all seven and a `Health += 3;` control (an injected spelling must still emit), and the
corpus emit is unchanged: 11,689 of 11,689 identical (the same sha256 before and after that patch).

**What it does not settle** is whether an emitted byte for a new construct is what the compiler would write — that
needs an oracle (a `ucc` or a boot), and a rule's output on a construct with no shipped body is reachability, not
verification. Nor is the table the whole grammar: it is the lexer's own tokens plus one shape, so a construct spelled
with tokens the corpus uses (a `switch` arm form, say) is not in this census.

## The operator rows the engine declares and the corpus never exercises (measured 2026-12-14)

The section above asked what the front end does with a *spelling* the corpus never writes. The same question has a
second half: an operator can be **declared** by the engine and still never instantiated by a shipped body.
`Core.Object` declares its operators in its own class text — `native(133) static final operator(34) byte *= ( out
byte A, byte B )` — and `inventory/native_operators.csv` holds all **110** of those declarations, **107** of them
carrying a `native(N)` token. The disassembler's site census (`inventory/native_opcodes.csv`) counts the sites each
token dispatches across the placed bodies, and the lexer counts the spellings in the 2,319-class tree (a symbol is
usually spelled on another type row: `*=`, `++`, `-=`), so a row can be counted from both sides.
`tools/uscript-operator-rows.py` (`make operator-rows`, `inventory/uscript_operator_rows.csv`) joins the two
readings and then asks `tools/uscript-emit.py` each token-bearing row a synthetic witness **typed by the row's own
declaration** — a binary `return A <sym> B;`, a compound `A <sym> B;` whose first parameter is `out`, a one-operand
`return <sym>A;` (pre) or `return A<sym>;` (post) — with struct-typed operands resolved through the `friendly`
table the way a real class resolves `Vector`/`Rotator`/`Color`. It records the bytes the emitter writes and where
the row's declared token sits in them (one byte for a token `0x70..0xff`, `0x60 + (token >> 8), token & 0xff`
above that).

<!-- generated:operator-rows -->
**110 operator declarations the engine's `Core.Object` writes, 107 carrying a `native(N)` token** — 92 have a site in the shipped bodies and 15 have none. The front end composes a node for every one of the 107 indexed rows and writes the row's own token at its head on **107 of 107** (the 92 witnessed rows are the rule's control group); the 3 tokenless rows write the `FinalFunction` on the operator's own record once it is imported.

| symbol | composed | token | head | sites | text | witness | emitted | token at |
|---|---|---:|---|---:|---:|---|---|---:|
| `*=` | `MultiplyEqual_ByteByte` | 133 | `85` | 0 | 158 | `pbyte1 *= pbyte2;` | `85017a07017b0716040b47` | 0 |
| `/=` | `DivideEqual_ByteByte` | 134 | `86` | 0 | 17 | `pbyte1 /= pbyte2;` | `86017a07017b0716040b47` | 0 |
| `++` | `AddAdd_PreByte` | 137 | `89` | 0 | 1329 | `return ++pbyte1;` | `0489017a0716040b47` | 1 |
| `/=` | `DivideEqual_IntFloat` | 160 | `a0` | 0 | 17 | `pint1 /= pfloat2;` | `a001760701430816040b47` | 0 |
| `*=` | `MultiplyEqual_VectorVector` | 297 | `6129` | 0 | 158 | `pvector1 *= pvector2;` | `6129014a08014b0816040b47` | 0 |
| `==` | `EqualEqual_RotatorRotator` | 142 | `8e` | 0 | 5731 | `return protator1 == protator2;` | `048e014e08014f0816040b47` | 1 |
| `/` | `Divide_RotatorFloat` | 289 | `6121` | 0 | 826 | `return protator1 / pfloat2;` | `046121014e0801430816040b47` | 1 |
| `*=` | `MultiplyEqual_RotatorFloat` | 290 | `6122` | 0 | 158 | `protator1 *= pfloat2;` | `6122014e0801430816040b47` | 0 |
| `/=` | `DivideEqual_RotatorFloat` | 291 | `6123` | 0 | 17 | `protator1 /= pfloat2;` | `6123014e0801430816040b47` | 0 |
| `-=` | `SubtractEqual_RotatorRotator` | 319 | `613f` | 0 | 211 | `protator1 -= protator2;` | `613f014e08014f0816040b47` | 0 |
| `@=` | `AtEqual_StrStr` | 323 | `6143` | 0 | 1 | `pstring1 @= pstring2;` | `0e614301460801470816040b47` | 1 |
| `-=` | `SubtractEqual_StrStr` | 324 | `6144` | 0 | 211 | `pstring1 -= pstring2;` | `0e614401460801470816040b47` | 1 |
| `-` | `Subtract_ColorColor` | 549 | `6225` | 0 | 3707 | `return pcolor1 - pcolor2;` | `04622501520801530816040b47` | 1 |
| `*` | `Multiply_FloatColor` | 550 | `6226` | 0 | 2627 | `return pfloat1 * pcolor2;` | `04622601420801530816040b47` | 1 |
| `+` | `Add_ColorColor` | 551 | `6227` | 0 | 2704 | `return pcolor1 + pcolor2;` | `04622701520801530816040b47` | 1 |
<!-- /generated -->

**What it settles, and what the control is.** Every one of the 107 indexed rows compiles to a node whose head is
the row's own declared token; the **92** rows with a corpus site are the control group for the rule (their
witnesses are the shipped-bodies' own typing), and the **15** rows with no site are the population: declared,
dispatchable, and never written by any shipped body — `@=` (spelled once, in its own declaration in `Core.Object`)
and the `color` arithmetic rows are among them. That moves `docs/UNKNOWNS.md` U52's answer from "the front end
refuses the spellings the corpus never writes" to both halves: **the 13 refused spellings are not rows of the
engine's table at all** (0 rows each, while the spelled controls read rows in the same table — `+=` 5, `$=` 1,
`<<` 2, `>>>` 1, `~=` 2, `**` 1 — the `engine_rows` column of `inventory/uscript_constructs.csv`), so the refusal is the build's own limit; and every **declared** row the corpus
never exercises is composed by the same operator rule with its declared token. `--check` re-probes all 107 rows
against the committed artifact (a change to the emitter's operator rule fails it, naming the row), checks the site
column against `inventory/native_opcodes.csv`, and drives the witness parser on three declaration shapes; it reads
no dump and writes nothing.

The **three tokenless rows** (`ClockwiseFrom_IntInt`, `Multiply_StrStr`, `MultiplyEqual_StrStr`) take the other
path the emitter carries: an operator with no `native(N)` index compiles to a `FinalFunction` on the operator's own
record (`1c` + index — `ClockwiseFrom` is the corpus's witness of that shape, `1c c5 04`), and the probe writes it
for all three once the record is imported. Only `ClockwiseFrom_IntInt` is imported anywhere in the eighteen
packages' tables (`GamePlay.u`, import 261 — the corpus's one use); neither `Multiply_StrStr` nor
`MultiplyEqual_StrStr` is, so a source that spelled `string * string` would also need the import the compiler writes
when it first sees the declaration.

**What it does not settle** is whether the compiler would write the same *bytes* for a construct with no shipped
body — a rule's output on an unwitnessed row is reachability and a declaration's own token, not an oracle; the
oracle is still U52's open question, a `ucc` or a boot. Nor does a declared row cover a *type pair* the declaration
table lacks: the census is keyed on rows the engine writes, so a mixed pair the compiler might promote is outside
it — the next section measures that set.

## The type pairs the operator table lacks, and the rule the compiler used instead (measured 2026-12-15)

The section above scores the front end on the **rows** `Core.Object` declares, so its key is the row. An operator
the corpus spells with a **pair of operand types the table has no row for** is outside it: `inventory/native_operators.csv`
holds no `(byte, byte)` row for `==`, and the shipped bytes still write `EqualEqual_IntInt` (154) with both sides
promoted. `tools/uscript-emit.py --op-pairs PATH` records every resolution the walk makes on its emitting path —
the pair it typed, the row the table answered, the token written and which branch of `_operator_types` matched —
**one record per emitted node** (the statement and expression walks ask the type question up to three times about
one expression, so the record is taken in `_emit_operator` after its own call rather than in the type query).
`tools/uscript-operator-pairs.py` (`make operator-pairs`, `inventory/uscript_operator_pairs.csv`, `--check` in
`make ci`) writes that census beside a **probe**: a synthetic `Probe` class, one property per type over the ten
primitive types (struct-typed ones through the `friendly` table), asked `_operator_types` for every `(symbol, pair)`
at a neutral site — so the answer is the whole matrix over that vocabulary, not only the pairs the corpus happens
to spell.

<!-- generated:operator-pairs -->
**43724 operator node(s) resolved over the corpus's 11,689 bodies** across 499 distinct typed pair(s) -- **32560** on a pair the declaration table holds and **11164** on one it does not, each through a named rule. The neutral-site probe asks the same question of every `(symbol, pair)` over the probe's 10 types: **3300** cells, 738 resolve and **2562** have neither a row nor a rule.

| rule | what it is | corpus nodes | pairs | pairs the table lacks | probe cells |
|---|---|---:|---:|---:|---:|
| `exact` | the typed pair is a row of the declaration table | 32342 | 76 | 0 | 90 |
| `numeric` | `byte` promoted to `int` (or a class name to `object`), then the promoted pair's row | 5555 | 319 | 319 | 50 |
| `int-promoted` | an `int` side promoted to `float` and the `(float, float)` row used (right side, then left, then both) | 3203 | 38 | 35 | 80 |
| `compound-target` | a compound assignment's row chosen by the target's declared type | 224 | 12 | 12 | 168 |
| `byte-compound` | a compound assignment on a `byte` keeps the `(byte, byte)` row | 11 | 2 | 2 | 40 |
| `float-site` | a `float` site retypes an all-`int` pair to the `(float, float)` row | 205 | 6 | 2 | 0 |
| `promote-both` | a promoted subtree takes the `(float, float)` row of a both-`int` pair | 1 | 1 | 0 | 0 |
| `string-cast` | the `(string, string)` row with the non-string side cast by the image's cast table | 2142 | 51 | 51 | 304 |
| `no-index` | a declaration with no `native(N)` token: a `FinalFunction` on the operator's own record | 1 | 1 | 0 | 6 |
| `untyped` | no operator row: a struct comparison (the struct path) in the corpus, or a pair the table declines | 40 | 5 | 5 | 0 |

**Closed against the other census.** The declaration table holds **97** binary rows and `inventory/native_opcodes.csv` gives a site to **80** of them; the corpus census selects **81** declared rows -- those 80 and `ClockwiseFrom/int/int` -- and never selects the other **16** (14 token-bearing row(s) with no site, 2 tokenless declaration(s)).

The `untyped` corpus rows are the struct comparisons -- `!=` over `color`; `==` over `gameinfo.keyvaluepair`, `voiceref`, `mapitem`, `ipaddr` (40 node(s)) -- which `_emit_operator` compiles through its struct path (`StructCmpEq` or a class-declared operator record) rather than an operator row.

The pairs the declaration table lacks, by the nodes that use them:

| symbol | typed pair | row the table answered | rule | nodes | bodies |
|---|---|---|---|---:|---:|
| `!=` | `(class, object)` | `(object, object)` | `numeric` | 1039 | 700 |
| `==` | `(byte, byte)` | `(int, int)` | `numeric` | 804 | 445 |
| `-` | `(float, int)` | `(float, float)` | `int-promoted` | 674 | 197 |
| `/` | `(float, int)` | `(float, float)` | `int-promoted` | 419 | 128 |
| `*` | `(int, float)` | `(float, float)` | `int-promoted` | 369 | 156 |
| `$` | `(string, int)` | `(string, string)` | `string-cast` | 353 | 152 |
| `$` | `(string, object)` | `(string, string)` | `string-cast` | 312 | 156 |
| `$` | `(string, float)` | `(string, string)` | `string-cast` | 304 | 104 |
| `>` | `(float, int)` | `(float, float)` | `int-promoted` | 268 | 193 |
| `!=` | `(byte, byte)` | `(int, int)` | `numeric` | 259 | 216 |
| `<` | `(float, int)` | `(float, float)` | `int-promoted` | 259 | 158 |
| `*` | `(float, int)` | `(float, float)` | `int-promoted` | 257 | 115 |
| `==` | `(object, uwindowcheckbox)` | `(object, object)` | `numeric` | 252 | 21 |
| `$` | `(string, name)` | `(string, string)` | `string-cast` | 249 | 104 |
| `!=` | `(pawn, object)` | `(object, object)` | `numeric` | 223 | 140 |

*`407` more such pair(s) in `inventory/uscript_operator_pairs.csv`.*
<!-- /generated -->

**What it settles.** Every one of the corpus's operator nodes resolves either to a **declared row** of
`inventory/native_operators.csv` or through a named rule to one; the 36 `untyped` nodes are the struct comparisons
(`==`/`!=` over `color`, `ipaddr`, `mapitem`, `voiceref` and `gameinfo.keyvaluepair`), which `_emit_operator`
compiles through its struct path (`StructCmpEq` or a class-declared operator record) and not through an operator
row. Roughly a quarter of the nodes sit on a typed pair the declaration table does **not** hold — `(class, object)`
for `!=` 1,039 nodes, `(byte, byte)` for `==` 804, `(float, int)` for `-` 674, `$` over a non-string 2,142 — and
each is a rule this front end implements rather than a gap: `numeric` (byte→int, a class name→object),
`int-promoted` (promote the int side to float and take the `(float, float)` row), `string-cast`,
`compound-target`, `byte-compound`, and the site rules `float-site` / `promote-both`. The census closes against
the other one in both directions: of the **97** binary rows the declaration table holds, the **80** with a site in
`inventory/native_opcodes.csv` are all selected by some corpus body, `ClockwiseFrom` is the one tokenless row
selected (its `FinalFunction` path), and the **16** never selected are the 14 token-bearing rows with no site plus
the two tokenless `string *` / `string *=` declarations.

The probe asks the other direction — a pair the corpus never spells: of 3,300 `(symbol, pair)` cells **738
resolve** (each to a declared row by one of the same rules) and **2,562 have neither a row nor a rule**, so a source
that spells one gets a named refusal, the same limit `tools/uscript-constructs.py` records for an unwitnessed
*spelling*.

**What it does not settle** is what the compiler would write for a pair the corpus never spells: the rules are this
front end's model of the shipped bytes on 11,689 bodies, not an independent oracle, and the probe's 2,562 declined
cells are declines, not measurements — U52's byte-oracle half is unchanged (a `ucc` or a boot). `--check` reads no
dump: it reconciles every row's declared column and token against `native_operators.csv`, joins the selected rows
to `inventory/native_opcodes.csv` (both directions), and **recomputes the whole probe half live**, so a rule change
in the emitter fails the gate naming the cell.

## A default subobject's payload is a property block too (measured 2026-12-15)

`renumber_after_removal` walked three payload kinds on a middle removal -- every surviving `Function` body's
record operands, every property record's type references, and every `Class` export's defaults stream -- and a
`Class`'s defaults are not the only tagged property block a package carries. A class's **default subobjects** are
exports of their own kind (`GUIButton`'s `cPanel`, `StargateContent`'s `RosterEntry`, a `VoiceSet`), their payloads
are property blocks, and an `Object`/`Class` tag or an object-reference array element inside one is a compact
record index like any defaults tag. The loop skipped them, so after a middle removal every such block named the
record that used to sit at its number. Measured on `StargateMenus/XBoxLiveFindGameMenu.Timer` (export 1069, its two
cascade records at 119 and 186 below it): the written package's six `cPanel` blocks -- **26 references**, 14 in
`RightLockingMenuPanel.MyComponents` and 12 in `FullSlidingPanel.MyComponents` -- each named a neighbouring export
(`OptionsEditProfile.cPanel`'s `cControls` read `GUIEditBox:TextEditBox` instead of `GUIButton:cControls`,
`MainMenu.cPanel`'s `cContinueBN` read `Class:LoadGameMenu`, and every later element of each array shifted with
it), while every stage the tool printed was a success and `verify_ref_identity` passed: its payload half walked
`Class` exports only.

**Now walked.** `renumber_after_removal` scores every non-standard export's payload with
`uscript-package.subobject_block` (the scored subobject path, with the prefiltered start list and the whole-payload
one-tag rule the section below measures), requires its own `clean` verdict (every tag a declared property and none
contradicting its kind), walks it with `_walk_defaults_refs` against the subobject's own class
(`prop_meta_for(kind, ...)`) and rewrites each hit with the same `shift()`. A reference that would change the
tag's width is refused naming the block, as a defaults stream is; a block the locator does not place or does not
vouch for is counted (`subobject_unread`), never rewritten; and an export over the 1 MiB safety guard is counted
(`subobject_large`), which is 0 on the corpus. The same drop reads `26 subobject ref(s) in 173 block(s)`.

**And verified.** `verify_ref_identity` gains the same half: every vouchable block's targets are compared at name
level between the two packages, keyed by `export_path` (the subobject's name under its outer chain, which a drop
does not move), and only blocks the locator vouches for on both sides are compared. It is the check that bites: on
the pre-fix `midremove` output it names **all six** blocks (`subobject ErrorPage.cPanel's payload references
[['GUIButton:cAudio', 'GUILabel:cTitle']], was [['GUIButton:cOkayButton', 'GUILabel:cDesc']]`), and on the rebuilt
one **173 blocks / 26 references** resolve to the same object beside the 333 bodies / 4,294 operands / 155 defaults
refs that were already checked. 13 StargateMenus subobjects are `unread` (`Const`/`Enum` exports carry no block)
and none is over the guard.

**The census** (`tools/uscript-subobj-refs.py`, `make subobject-refs`, `inventory/subobject_refs.csv`, `--check`
in `make ci`): the same walk over all 18 packages, so the population the renumber covers is a number rather than a
claim. `--check` reads no dump: it validates the artifact's shape and arithmetic (each package row against the
census row) and drives the walker over a synthetic block (an `Object` tag and a two-element object-reference
array, and a `Name` value that must add nothing).

<!-- generated:subobject-refs -->
Of **2498** default-subobject exports across 18 packages, **1589** are placed by the scored locator, **1401** vouched for by the two-tag floor and **180** more as whole-payload one-tag blocks (`inventory/subobject_refs.csv`); **167** of those blocks hold **187** object reference(s). **148** carry an empty block (a lone terminator byte), **0** are over the 1,048,576-byte safety guard and **769** are unread — **128** of those a payload whose class closure declares properties (native data: a palette's fixed array, texture mips, a sound's stream bytes), which no tag stream starts in.

| package | blocks with references | references | clean blocks |
|---|---:|---:|---:|
| StargateContent.u | 134 | 134 | 490 |
| StargateMenus.u | 6 | 26 | 155 |
| UWindow.u | 14 | 14 | 14 |
| UDebugMenu.u | 13 | 13 | 14 |

Total references: **187** in **167** blocks; array tags the walk could not read: **0**.
<!-- /generated -->

Of the **187** references: StargateContent's **134** are `RosterEntry.PawnClass` in 134 blocks, StargateMenus's
**26** are the two `MyComponents` array-of-widget defaults above, UWindow's **14** and UDebugMenu's **13** are
`Texture.Palette` in blocks under the bound. Nothing else in the corpus holds one, and no array tag is unread.

## A one-tag subobject block is a block, and the residue is nine kinds (measured 2026-12-15)

The census left 1,067 exports unplaced and the renumber skipped **30** over its 8,192-byte bound, and two questions
sat inside those numbers: does the two-property floor withhold blocks that are really there, and does the bound hide
a block `clean` would vouch for? Both were answered from the bytes.

**The one-tag block.** The floor of two properties was written for a class export, where one tag ending on a
payload's last byte is a weak witness. For a **subobject** the witness is stronger: the block starts at offset 0 and
the whole payload is one tag. **180** of the 1,067 are that shape, and every one is a real property block: **62**
`PlayerName` strings on the `Roster_*` exports (`Roster_Haaken`'s `"Haaken"`, `Roster_BloodyGrahamCoulder`'s
`"Graham Coulder Bloodied Dirty"`), **50** `MultiLayerSound.layeredSounds` arrays, **36** `VoiceSet.VDesc` structs
(the `VoiceDesc` with its `MSGID_*` names), **18** `__OnActivate__Delegate` strings on the `GUI` panels, **7**
`SGInteraction.DisplayText`, **2** `RandomVolume.VolumeRange` structs, **2** `ACTION_WaitForTimer.PauseTime`, and one
each of `USoundEmitter.Radius` (`400.0`), `MoveDuration` and `bAllowSuppressionFire`. `uscript-package.subobject_block`
accepts that shape -- start 0, ends on the last byte, every tag declared, no type contradicted, the same `clean`
test otherwise -- and **none of the 180 carries an object reference** (the census's reference columns are unchanged
at 167 blocks / 187 refs), so the renumber never had a byte to move. A trailing byte, an undeclared name and a
contradicting tag type each stay refused; `uscript-package.py --check` drives all four cases on a stub package.

**The 30 over the bound, and the bound was the scan.** `defaults-emit.block_for_export` parses a block at every
offset of a payload, which is O(len): UPreview's 349,734-byte `iMapListBk` never finished. Prefiltering the candidate
starts on the first compact index naming a declared property -- the condition every `clean` block satisfies by
construction -- leaves **15** candidate starts in that payload and scores it in **0.09 s**; the whole 2,498-export
census now runs in 2 s. Checked against the unfiltered scan on the **2,468** exports under the old bound: the clean
set and every chosen start are identical, and the only additions are the 180 one-tag blocks. With the scan cheap the
8,192-byte bound is retired to a 1 MiB safety guard: **29** of the 30 admit no candidate at all, and the one that has
one (`UPreview.iMapListBk`) is a two-tag parse (`MipZero`, then an undeclared `Color`) the locator does not vouch
for. None carries a block, and the census reads `large` 0.

**The residue is nine kinds.** `tools/uscript-subobj-refs.py --explain` buckets the remaining **769** unread exports
by kind: **368** `Const`, **222** `Enum`, **63** `Palette`, **63** `Texture`, **44** `PointerProperty`, **4**
`VertMesh`, **2** `StaticMesh`, **2** `Sound`, **1** `Font`. Six of the nine kinds -- `Const`, `Enum`,
`PointerProperty`, `VertMesh`, `StaticMesh`, `Font`, **641** exports -- declare **no property in their class closure
at all**, so a tag cannot name a declared property and no block could exist there. The other 128 (`native` in
`inventory/subobject_refs.csv`) are asset payloads whose parse the locator already rejects (`Palette`'s 1,027-byte
colour table, `Texture`'s bits, `Sound`'s samples): 120 of them admit no candidate parse at any offset, and 8
`Texture` exports admit a parse the locator refuses -- 6 carry a tag whose type contradicts its declaration
(`MipZero`, a struct property, read as a `Class`) and 2 a tag naming a property the closure does not declare (1 of 2
tags on `UPreview.iMapListBk` and `UWindow.MouseHand`). Walking those rejected parses would call 14 byte positions
inside them object references, which is the parse and not the payload: none is a vouched block, so the renumber
never reads them. **148** more exports carry an
**empty block** -- a one-byte `\x00` terminator and nothing else, the subobject counterpart of the 246 classes whose
payload carries no defaults buffer.

**What it does not settle.** A block the locator does not place or does not vouch for (769 of 2,498 here; 641 of
them kinds that declare no property and 128 native payloads; `--explain` splits the residue by kind and prints each
kind's candidate statistics) is counted, never rewritten: a reference inside one of those is left alone by a
drop. And nothing here boots -- the disc that reads a package whose subobject block was rewritten is the runtime
stream's instrument.

## The change loop compiles only the package it edited (measured 2026-12-15)

`tools/uscript-emit.py --only` already restricted the walk to one package, and `tools/uscript-package.py` now
takes the same `--only` filter (`PKG` or `PKG.u`, comma separated): `tools/build.sh` hands it the packages an
`--edit`/`--drop`/`--add` names, so a change-loop build runs stages 5-6 over those packages alone and `place-others`
builds the rest from the shipped payloads through the writer's own assembly. A package named in `--only` that the
dump does not carry is refused by both tools (`FAIL … names no package present in the dump`) instead of writing
zero packages and exiting 0; `uscript-package.py --check` drives the filter on a synthetic dump.

| one `--edit` build (`StargateMenus/MainMenu`: `"Build: "` → `"Build: X"`) | full `--emit` walk | change loop (`--only`) |
|---|---:|---:|
| stage 5 `compile` | 524 s, 11,689 bodies | **12 s**, 334 bodies of `StargateMenus`, 1 differs (the edit) |
| stage 6 `repack` | 128 s, 12,472 payloads | **1 s**, 334 payloads, 2 resized |
| the whole `build.sh` run | ~11 min | **32 s** (`manifest.csv`: 17 identical + 1 expected edit) |

**The incremental path writes the full path's bytes.** A full-emit writer run over the same edited tree and the
change-loop build give **18 of 18 identical packages**, the edited `StargateMenus.u` sha256
`be637e55c4d3fda31eee9026555ef987b2dd46793b38ae2b659159e46850ad4f` in both, and `--only StargateMenus` on the
emitter reproduces the 334 rows the committed `inventory/uscript_emit.csv` holds for that package exactly. A
one-package tree now reads the same index as the whole one: the emitter completes a tree that lacks classes from
the dump's own packages (the section below), and stage 4b takes the same `--only` filter (the section after
that), so the change loop is **32 s** rather than 42. What this does not change is the construct frontier
(`docs/UNKNOWNS.md` U52) and nothing here boots (`docs/L1_READINESS.md`).


### A declaration edit is one flag, and the tree is cut by the writer's own rule

`--drop PACKAGE/CLASS.FUNCTION` and `--add PACKAGE/CLASS.FUNCTION=DECLFILE` used to need a companion `--edit` file
spelling the same text change, because stage 6 compares the text it derives from the declaration edit with the
tree's text and refuses a disagreement. Stage 3 now applies that text half itself when no `--edit` names the class:
the new `tree-edit` stage calls `tools/uscript-package.py --tree TREE --tree-drop ...` / `--tree-add ...`, which cut
the declaration with the writer's own `drop_declaration` rule and insert a declaration file at the end of the class
body (or the named state's body) with its newlines preserved as UTF-8 of every byte. `--add` with neither an
`--edit` nor `=DECLFILE` is refused at stage 3 rather than at stage 6's tree/derived comparison, and a package is
named once in `edited` however many flags name it (an `--edit` and an `--add` on one class used to pass
`--expect-diff` twice). `uscript-package.py --check` drives both tree edits on a synthetic class.

| one-flag change-loop build (`--target hybrid --emit`) | result |
|---|---|
| `--drop StargateMenus/SGPageBase.InitComponent` | 1,809 -> 1,806 exports, file 285,884 -> 284,991, **17 identical + 1 expected edit**, sha256 `66d2a2a4...`; tree cut -634 characters / -22 lines; the same sha on a repeat |
| `--add StargateMenus/SinglePlayerNewGame.DoAnswer=doanswer.uc` | `function int DoAnswer() { return 42; }`, tree +44 characters, file 285,884 -> 286,024, **17 identical + 1 expected edit**, sha256 `fa72b7eb...` |

**A compiled defaults stream is in the shipped numbering.** `--defaults-dir` streams are produced against the
shipped export table, and `renumber_after_removal` walks the *shipped* stream -- so a drop above a reference left
the spliced compiled stream stale. `shift_defaults_refs` now shifts it after the splice with the same rule
(`v - count(gone < v)`), refusing a width change or a reference to a removed record; on the drop above **155**
compiled defaults references moved (the same 155 the shipped streams carry) and the read-back verified they name
the same object. The run reports the count (`compiled defaults references shifted: 155`).

## A `defaultproperties` edit is one flag, and a whole-block `--edit` compiles (measured 2026-12-15/16)

A default could not be edited through the pipeline. Stage 4's merge writes the shipped block over a class's
`defaultproperties` in the tree, and stage 6 writes the class's `ScriptText` payload from the *unmerged* tree, so
an `--edit` file carrying a block got both halves wrong at once -- the merge replaced the edited value, and the
block it carried was written into the `ScriptText` payload. Measured on `IpDrv/MasterServerUplink` with one
changed string (`MSUPropText="Advertise Server X"`): the build passed, writing `IpDrv.u` 83,120 -> 83,261 bytes
that carried the literal `defaultproperties` block inside the class's `ScriptText` payload while the class's
defaults stream was still the shipped 211 bytes -- the edit lost and the payload wrong. The first fix refused an
`--edit` file that introduces such a block; the larger fix compiles it:

**A whole `defaultproperties` block in an `--edit` file is compiled (2026-12-16).** `tools/uscript-defaults.py
--split-edit-source SRC BASE BLOCK` splits the class source at its last `defaultproperties` head: BASE is the
exact prefix before the block (the `ScriptText` payload's text, byte for byte) and BLOCK is the block itself.
`tools/build.sh --edit PACKAGE/CLASS=FILE` writes BASE into the pre-merge tree (`--text-dir` reads it, so the
block never lands in `ScriptText`) and passes BLOCK to stage 4b as `Package.Class=FILE` on `--block-edits-file`
(`uscript-defaults.py --block-edit PACKAGE.CLASS=BLOCKFILE` for one). The sweep compiles the class's lines from
that block instead of the rendered tree's, and a `Begin Object` subobject block the file spells replaces that
subobject's rendered lines (one it does not spell keeps the rendered block). A `--default-edit` line still edits
the block's lines when both are given, and a class whose shipped text already carries a block
(`GUI.SGVertScrollBar`, 2 of 2,319) keeps the edited block in its text payload too. `--split-edit-source` is
driven by `uscript-defaults.py --check` (a block-bearing source splits to its base, a second split leaves a
blockless source alone, and appending the block back recovers base + block) and by `--block-edit` parsing.

| whole-block `--edit` build (`--target hybrid --emit`) | compiled stream | file | manifest |
|---|---:|---:|---|
| `IpDrv/MasterServerUplink`, block with `MSUPropText="Advertise Server X"` | 211 -> 213 | 83,120 -> **83,122** (sha `6aad968f...`, the `--default-edit` sha) | 17 identical + 1 expected edit; `texts_changed` 0 |
| `StargateMenus/InGameMenu`, block with `cExitBN.Caption="Return to Main Menu X"` | class 31 -> 31, subobject 114 -> 116 | 285,884 -> **285,886** (sha `e7590034...`, the `--default-edit` sha) | 17 identical + 1 expected edit; `texts_changed` 0 |

Both shas equal what the same changes produce through `--default-edit` (the class text's `ScriptText` payload
is unchanged from the shipped bytes in both runs), so the two edit forms are one compile path. A block edit that
writes no stream fails the stage (`uscript-defaults: ... block edit wrote no stream`), like a line edit.

`--default-edit PACKAGE/CLASS.PROPERTY=VALUE` is the one-line form. Stage 4b compiles that class's block from the
merged tree with the line rewritten (`tools/uscript-defaults.py --edits-file`, which filters to the named packages
and classes and applies several edits to one class in order), writes the one stream, and stage 6 splices it
(`--defaults-dir`) -- the `Class` payload resizes when the compiled stream changes length and the tables re-lay.
The value is the text as the block spells it, quotes included:
`--default-edit 'IpDrv/MasterServerUplink.MSUPropText="Advertise Server X"'`.

| one `--default-edit` build (`--target hybrid --emit`) | compiled stream | file | manifest |
|---|---:|---:|---|
| `IpDrv/MasterServerUplink.MSUPropText="Advertise Server X"` | 211 -> 213 | 83,120 -> **83,122** (sha `6aad968f...`) | 17 identical + 1 expected edit |
| `IpDrv/MasterServerUplink.MSUPropText="Advertise"` | 211 -> 204 | 83,120 -> **83,113** (sha `7958505e...`) | 17 identical + 1 expected edit |
| `IpDrv/MasterServerUplink.CachePlayerCount=1` (same length, new value) | 211 -> 211 | 83,120 (sha `9ac94060...`) | 17 identical + 1 expected edit |
| the shipped value (control) | 211 -> 211 | **identical**, 18 of 18 | 18 identical |

Those three shas are the ones `inventory/package_defaults_edit.csv` records for the same edits made at tool level:
the pipeline writes the same bytes the writer-level round trip measured, in **28-32 seconds** end to end (stage 4b
reads one package and compiles one stream, stage 5 walks that package's 111 `Function` payloads, stage 6 writes
its 111 functions and 14 class texts with 1 payload resized). Two `--default-edit` flags naming two packages build
both in one run (`ONLY IpDrv,StargateMenus`, `StargateMenus.u` 285,884 -> 285,869, sha `d7bcc58c...`) and build the
same shas twice. A refusal is not silent: an edited class that writes no stream fails the stage (`FAIL uscript-defaults: ... no
stream written`, rc 1) instead of leaving the package untouched and the build green -- measured through the
pipeline with `--default-edit IpDrv/MasterServerUplink.NoSuchProp=1` (`FAIL defaults-streams`, `RESULT FAIL`). A
default subobject's line is edited the same way by naming its block (`--default-edit
PACKAGE/CLASS.SUBOBJECT.PROPERTY=VALUE`), and one fixed-array element line is named with its index
(`PROPERTY(3)=VALUE`); a plain `PROPERTY` edit of a block that carries only indexed elements is still refused
`edit-property-absent`, an index the block does not carry is refused `edit-index-absent` when the block already
spells that property (a property with no line at all takes its first element line, `PROPERTY(0)=VALUE`, at its
declaration rank), and a misspelt name is refused as `undeclared` by the compiler (`apply_edit` adds a line the
block does not spell -- next section).

Combined with a declaration edit the edited stream shifts with the table:
`--drop StargateMenus/XBoxLiveFindGameMenu.Timer --default-edit StargateMenus/XBoxLiveFindGameMenu.TitleString='"XBox Live"'`
gives 284,670 bytes (the drop alone 284,685; `TitleString` is 15 characters shorter), 17 identical + 1 expected edit, one defaults
stream written and resized, and **3** of its compiled references shifted by `shift_defaults_refs` beside the 155
shipped ones (1,659 body operands in 333 bodies, 155 defaults refs and 26 subobject refs in 173 blocks all
verified to name the same object).

**What it does not prove.** Nothing boots: the edited package is still the disc experiment's input. A subobject's
own default is written too (`--default-edit PACKAGE/CLASS.SUBOBJECT.PROPERTY=VALUE`; all 1,697 blocks compile,
above), so the refused shape here is only a misspelt property or an unknown subobject.

## A default is added, an indexed element is edited, and a class with no block gains one (measured 2026-12-15)

The rendered `defaultproperties` block is the shipped tag stream, so a class that inherits a property and never
overrode it has no line for it, and `--default-edit` used to refuse that edit `edit-property-absent`. Three shapes
close the editor. The shipped blocks' own order is the rule: `tools/uscript-defaults.py SYSTEM --tree TREE
--order-stats` scores a block whose every tag name resolves to a class-level `var` line along the derived-first
class chain against the rank of that `var` line, and **1,185 of 1,185** such blocks ascend the order, 0 out of it
(1,986 located blocks: 317 one-tag, 188 repeat a property name, 296 carry a tag whose name resolves to no
class-level `var` line). The first reading of that rule, 591 of 600, measured the scan rather than the blocks --
the next section but one corrects it.

1. **A line the block does not spell is added at its declaration rank.** `apply_edit` inserts the line where the
   class chain declares the property, not last: `StargateMenus/SaveGamePanel.bIsSave=True` now writes the new
   `Bool` tag second, after the class's own `SavedGames` and ahead of the inherited `bTabStop`/`StyleName`
   (stream 28 -> 32 bytes, file 285,884 -> 285,888, sha `77beb3c96fc66946`); it used to be appended last
   (`docs/UNKNOWNS.md` U58).
2. **One fixed-array element line is edited by naming its index.** `--default-edit`'s property may carry `(N)`:
   `StargateVehicles/AlkeshBomber.KParams0.KInertiaTensor(3)=5.5` rewrites that element of the subobject's block
   (stream 66 -> 66 bytes, file 498,874 unchanged, sha `d38a7a9ae6417d13`); an index the block does not carry is
   refused `edit-index-absent`, and a plain `Prop` edit still refuses an indexed-only line `edit-property-absent`.
3. **A class whose payload carries no defaults block gains one.** 333 classes meet no `block_of` block at all; the
   `Class` payload is the record only. An edit on one compiles the block from the (usually empty) tree text and
   the manifest names `start` at the payload's own end with `shipped_length` 0, so `uscript-package.py
   --defaults-dir` **appends** it and resizes the class export: `UWindow/UWindowList.CompareCount=3` writes an
   8-byte tag stream (`73 11 22 03 00 00 00 00`), file 652,275 -> 652,283 (sha `974726ea4a1a59fe`), one payload
   differs, and the block locates again through `block_of` on the written package.
   **`Core.Locale` names no limit: it is an empty class in this build.** Its whole body -- 17 `var` declarations
   and the `defaultproperties` block that spells `Months(0..11)` -- sits inside the class text's `/* ... */`
   block (`inventory/class_text_comments.csv`: `body-in-comment`, `live_vars` 0, `comment_vars` 17,
   `comment_defaults` 1). All **53** body-in-comment classes read `live_vars` 0 and `record_properties` 0,
   against **214 of 227** live-body classes with both nonzero, so `Months(3)` has no property to name and the
   compiler's `undeclared` refusal is the correct answer rather than a metadata gap.

A name the class closure does not declare is still refused by the compiler as `undeclared`, so a misspelt
`--default-edit` still fails the stage (`FAIL defaults-streams`).

| edit | block | stream | file | manifest |
|---|---|---:|---:|---|
| `StargateMenus/SaveGamePanel.bIsSave=True` | 28 -> **32** bytes, the new `Bool` tag second | 28 -> 32 | 285,884 -> **285,888** (sha `77beb3c96fc66946`) | one payload differs, block reads back at the payload's end |
| `UWindow/UWindowList.CompareCount=3` | 0 -> **8** bytes, a new block appended | 0 -> 8 | 652,275 -> **652,283** (sha `974726ea4a1a59fe`) | one payload differs, block locates again at the payload's end |
| `StargateVehicles/AlkeshBomber.KParams0.KInertiaTensor(3)=5.5` | 66 -> 66 bytes, one indexed element | 66 -> 66 | 498,874 (sha `d38a7a9ae6417d13`) | one subobject payload differs, block matches |

All seven rows are in `inventory/package_defaults_edit.csv` (`make package-defaults-edit`, `--check` in `make ci`)
beside the grow, shrink, same-length and subobject edits; the generated block above reports `added_blocks` (0 on
the shipped tree, where no class gains a block). `uscript-defaults.py --check` drives the append, the
declaration-rank insertion, the indexed rewrite and its two refusals, and the `undeclared` refusal with no dump.

**What it does not prove.** Nothing boots: the edited packages are the disc experiment's input. The appended block
is placed at the payload's end because that is the only position after the record the payload carries, and its
read-back is the locator, not a loader.

## The declaration-order scan reads class-level `var` lines only, and scores 1,185 of 1,185 (measured 2026-12-15)

The rule an added default line is placed by is the class chain's `var` order, and the scan behind it counted
every line that looked like a declaration. Working the nine blocks `--order-stats` called out of order showed the
nine were the scan, not the blocks, in three layers:

* **A repeated name took its last rank.** `declaration_order` tested `name.lower() not in order` against a list of
  the names as spelled, so every repeat appended a second entry -- a super redeclaring a field, a `var` inside a
  function body -- and the rank dict built from the list kept the *last* index (`Engine.Canvas`'s `Z` ranks 11
  and 78 in the same list). Deduped lowercased, the score goes 591 -> **599 of 600**; `rank.setdefault` keeps the
  first occurrence in `order_stats` and `insert_by_declaration` too, so an added line can no longer be placed
  after a duplicate.
* **Templated types are types.** The emitter's `VAR_DECL_MOD` requires a bare identifier for the type, so it
  missed every `Class<FractalTexture>`, `class<Pawn>` and `array<string>` declaration -- **438** var lines over
  the tree. The order scan now uses its own pattern with an optional `<...>` after the type: scored blocks
  600 -> **1,148**, unresolved 881 -> 333, and `Editor.FractalTextureFactory` (whose first own `var` is
  `var() Class<FractalTexture> Class;`) moves into the ascending set.
* **A `var` in a `struct` or a function body is not a class property.** Blanking comments and string literals in
  place (length-preserving) and taking only lines that start at brace depth 0 drops the **868** `var` lines
  inside bodies (11,028 of 11,896 remain) -- and blanking comments also repairs a multi-line declaration whose
  continuation sits behind a trailing `//` (`MaterialBlendingOp, // ...\n FrameBufferBlendingOp;` in
  `Engine.Projector`; **37** blocks move from unresolved to scored with the masked scan). Scored **1,185**,
  ascending **1,185**, 0 out of order: `StargateGame.DeathMatch`'s `MaxPlayers` was `GameInfo`'s struct field at
  line 59 outranking the class's own at line 158.

The scan is `VAR_DECL` + `mask_depth` + `class_var_names` in `tools/uscript-defaults.py`; `--check` drives a
synthetic class with a templated var, a commented continuation, a struct field and a function local, plus a
duplicated order name. The editor's own artifacts are the control: `make package-defaults-edit` rebuilds all
seven rows of `inventory/package_defaults_edit.csv` byte-identically (the `SaveGamePanel.bIsSave` tag is still
second, sha `77beb3c96fc66946`), and `make ci` is green.

## The change loop composes its four edits in one run (measured 2026-12-15)

`--edit`, `--drop`, `--add` and `--default-edit` had each been measured alone and in pairs; a run naming all four
on one package failed at stage 6 with `1808 records read back, 1806 survived the drop`. The drop's name-level
identity check (`verify_identity`) compared the written table against the shipped table minus the dropped set and
knew nothing of records an `--add` appends, so its length test refused every combined run: `StargateMenus.u`
drop `SGPageBase.InitComponent` (3 records: export 5 plus `MyController`/`MyOwner`) plus add
`SinglePlayerNewGame.DoAnswer` (2 records: the function and its `ReturnValue` child) leaves 1809 - 3 + 2 = 1808.
`verify_identity` now takes `added` (`st["add_rows"]`, incremented at both append sites) and compares the
surviving prefix; `identity_mismatch` is the pure comparison `--check` drives with a synthetic table.

One `tools/build.sh --target hybrid --emit` run with all four flags -- `--edit StargateMenus/MainMenu=...`,
`--drop StargateMenus/SGPageBase.InitComponent`, `--add StargateMenus/SinglePlayerNewGame.DoAnswer=...`,
`--default-edit StargateMenus/SaveGamePanel.bIsSave=True` -- passes every stage with the manifest reading
**17 identical + 1 expected edit**: `StargateMenus.u` 285,884 -> 285,137 bytes (sha `a5a514927f69363b`), 1809 ->
1808 exports (3 records dropped, 2 added), 333 bodies emitted, 30 payloads resized, 155 shipped defaults
references shifted beside the one compiled stream, and a repeat build writes the same sha256. A `--drop` alone is
unchanged (1809 -> 1806 exports, 285,037 bytes) and nothing boots: the edited package is the disc experiment's
input.

## A body that differs from the shipped bytes, predicted byte for byte (measured 2026-12-15)

Every score the front end has compares a body compiled from the **shipped** text with the shipped bytes, so the
corpus run has never carried a difference — an emitter that echoed the package's payload would pass all of them.
`tools/uscript-boolflip.py` (`make bool-flip`, `inventory/uscript_boolflip.csv`) is a corpus run whose text
betrays the bytes, with an answer computable in advance: a bool literal is one opcode byte (`0x27` for `true`,
`0x28` for `false`), so flipping every `true`/`false` keyword inside every function/event body must leave each
body the shipped length and move exactly the flipped bytes. The edit is the lexer's own tokens, restricted to
bodies (`uscript-dis._SRC_FUNC` plus the lexer's brace tokens, a bodyless `native` skipped by its `;` and an
inactive `#ifdef` declaration by `uscript-package.active_arms`); a `true` in a string, a comment or a
`defaultproperties` block is not one of those tokens.

| measure | count |
|---|---:|
| bodies the emitter walked | 11,689 |
| **identical** — the control: no bool literal in the body | **8,065** |
| **differ** — the edit's bodies | **3,624** |
| refused | 0 |
| bool literals flipped in the extracted tree | 7,887 |
| bytes the emitter moved | 7,864 |
| differing bodies whose every changed byte is a `0x27`/`0x28` swap at the literal the edited source spells | **3,624 of 3,624 (0 mismatch)** |
| flipped literals that moved no byte (`unmoved`) | 23 |
| ... of those inside an inactive `#ifdef` arm (`inactive`) | **23** (`unexplained` 0) |

**All 3,624 differing bodies are pure swaps** and every one keeps its shipped length: the residue row's own
`theirs`/`ours` byte strings are checked byte for byte — the n-th difference must be `ours` = the n-th bool
literal of the body's (edited) source and `theirs` its opposite — with a package-level cross-check that the
bytes moved never exceed the literals flipped. The **23** that moved nothing are every one a bool literal inside
an inactive `#ifdef` arm of an active declaration -- `inactive` **23**, `unexplained` 0, split Engine 7 (including
`Engine.GameInfo.Login`'s two), StargateGame 15 and StargateContent 1 -- which `uscript-package.active_arms`
blanks in place; the artifact carries both columns and `--check` holds `unexplained` to 0, so a literal that
moves nothing for any other reason fails the gate instead of being read past. `--check` drives the transform on
synthetic text (a string, a comment, a
`defaultproperties` value, a bodyless `native` before a `state` block and an inactive `#ifdef` duplicate are all
left alone), the swap prediction in both directions, and the artifact's arithmetic with no dump.

**What it does not prove.** Nothing boots: this is a compile-level prediction about bytes the writer never
installed in a package. It also does not replace the 3.7 comparator for a body whose *constructs* differ — the
edit changes literal values in shapes the corpus spells, not a statement the corpus never spells (`U52`).

## A one-package tree reads the whole corpus's declarations (measured 2026-12-15)

The change loop's `--only` filtered the emitter's *walk*, not its source index, and the tool's help said so ("a
one-package tree is not enough context -- hand it the whole tree"): a tree holding only `StargateMenus` modelled
**142 of its 334 bodies** and refused the other 192, because a callee's return type, its parameters and a
`local`'s class are declared in the other seventeen packages. `tools/uscript-emit.py`'s `score` now completes the
tree from the dump the command already takes: `_complete_tree(tree, dump)` links the tree's `.uc` files and
writes the text of every class the tree lacks out of the packages' own `ScriptText` (2,319 texts, 6.1 M
characters, **0.8 s** over the 18 packages) into a temp directory, and the source index walks that. A tree that
already carries every class is returned untouched with nothing written (`filled` 0, the half `--check` drives on
a synthetic tree); the completing half needs the dump and is measured here. The emitter prints a `note:` line
naming how many texts it read when the fallback fires.

| one-package tree, `--only PKG` | modelled before | modelled after | committed rows |
|---|---:|---:|---:|
| AmbientCreatures | 40 | **97** | 97 |
| Core | 19 | **19** | 19 |
| Editor | 18 | **23** | 23 |
| Engine | 2665 | **3398** | 3398 |
| Fire | 0 | **0** | 0 |
| GUI | 602 | **719** | 719 |
| GamePlay | 215 | **382** | 382 |
| IpDrv | 48 | **83** | 83 |
| Sharpeffects | 10 | **40** | 40 |
| StargateContent | 793 | **1834** | 1834 |
| StargateGame | 1723 | **3256** | 3256 |
| StargateMenus | 142 | **334** | 334 |
| StargateVehicles | 218 | **545** | 545 |
| Stargateeffects | 22 | **58** | 58 |
| UDebugMenu | 17 | **157** | 157 |
| UPreview | 2 | **13** | 13 |
| UWindow | 623 | **731** | 731 |
| UnrealEd | 0 | **0** | 0 |
| **total** | **7157** | **11689** | **11689** |

Sweep: 18 packages, one tree and one emitter run each side (`--tree one --only PKG`; the emitter at `HEAD` and the
patched one). The after column equals `inventory/uscript_emit.csv`'s row count for every package, and for
`StargateMenus` all 334 rows were compared field by field (`ours`, `theirs`, `verdict`, `walked`, `differ`)
against the committed artifact and are equal.

**What it does not prove.** A class neither the tree nor the dump carries is still unread; the fallback reads
the dump the run already requires, so this is the same command with a smaller tree, not a dump-free compile.

## Stage 4b takes the change loop's filter (measured 2026-12-15)

`tools/uscript-defaults.py` compiled the whole corpus's defaults -- 1,981 class blocks and 1,697 subobject
blocks, **27 s** on this host -- on every change-loop run, even an `--edit` that touches no defaults: its only
filter was the `--edits-file` package list, and an `--edit` build passes none. It now takes `--only PKG[,PKG]`
(the rule `uscript-package.py --only` already keeps: the `.u` spelling or not, and a name the dump does not carry
is refused rather than matching nothing), and `tools/build.sh` hands it the packages the edit names. `--only
IpDrv` compiles that package's 11 blocks in **1 s** and writes the **9** manifest rows the full sweep writes,
equal field for field (`docs`'s own bytes for the shipped tree; a full sweep is still 1,981 + 1,697). One
`--edit StargateMenus/MainMenu` build is **32 s** end to end (was 42 s), manifest still **17 identical + 1
expected edit** (`StargateMenus.u` 285,884 -> 285,876, sha `9bc7d1951dfc5dbd…`). `--check` drives the filter on a
synthetic System directory (both spellings, an absent name, an empty spec).

## The size rule under `--keep-size` names the defaults stream (measured 2026-12-15)

A payload the loop changes can be padded back to its shipped serial size only when it is a body (`Nothing`
statements) or a class text (trailing spaces). A compiled **defaults stream** has no padding form -- the property
block has to end on the payload's last byte -- so a default edit whose stream changes length changes the export's
serial size and `--keep-payload-sizes` refuses it. The refusal now names the payload and the stream (the defaults
splice records the payload in `defaults_written`):

| build (`--keep-size`) | result |
|---|---|
| `--default-edit IpDrv/MasterServerUplink.MSUPropText="Advertise Server X"` (stream 466 -> 468) | **FAIL** stage `repack`: `IpDrv.u: payload 43 (MasterServerUplink) changes size 466 -> 468: a compiled defaults stream cannot be padded, so the edit has to keep its block's shipped 466 bytes (a same-length value builds)` |
| `--default-edit IpDrv/MasterServerUplink.CachePlayerCount=1` (stream 466 -> 466) | every stage PASS; `IpDrv.u` **83,120 -> 83,120** bytes (sha `9ac940606c3aea51…`, the row `inventory/package_defaults_edit.csv` records), manifest 17 identical + 1 expected edit, 0 payloads resized |
| `--edit StargateMenus/MainMenu` lengthened (`"Build: XXXXX"`) | **FAIL** stage `repack`: `the edited class text is 2099 bytes, longer than the shipped 2094; --keep-payload-sizes cannot shorten a class text (docs/L1_READINESS.md)` |

The measured rule is narrower than "a payload's size may not change": a payload may change size once the
header's size dword is rewritten with it (`docs/L1_READINESS.md`); `--keep-size` is the conservative shape every
boot on that page accepted, and that is what the fitter docstrings (`tools/uscript-pad.py`, `tools/uscript-fit.py`)
and `tools/build.sh` now say -- they still stated the retracted rule.

## A State payload's own class-text pair is a position too (measured 2026-12-15)

A `State` export's payload carries `(0, Line, TextPos, ScriptStorageSize)` after its six-value front — the header
layout a `Function` payload has (`pair_at` reads `name_end + 4` and `+ 8`) — and the writer never moved it. Prepending
`// p\n` to `AmbientCreatures.TransientAmbientPawn` moved 17 `Function` pairs and left both `State` payloads
byte-identical (Dying 184/3620, Wandering 148/2881), so an edit that moves a state's declaration would leave its
record naming the old position.

**The pair names where the state's own label code begins** — the first label or statement after the declarations at
the state's own scope (`function`/`event`/`ignores`/`var` skipped with its body), or the state's closing brace when
it declares nothing there. The text is the compiler's (`header-run.compiler_text`: comments and inactive `#ifdef`
arms blanked) and a state header may carry `extends Parent` before its brace (`auto State Swimming extends
Wandering`). `tools/header-run.py`'s `state_derive` derives **553 of 553** states' shipped pairs from the text,
with `--check` driving synthetic cases (labelled code, a statement first, no own code, a brace-less body, an
inactive `#ifdefPS2` arm, `extends`). Of the 553, **166 name the first token of the state's own code** — the same 166 payloads
`inventory/state_code.csv` walks a code region for — and **387 name the state's closing brace** (the 387 whose
`LabelTableOffset` is `0xffff`: no code); one state is written brace-less (`BotEnemy.FindAir`).

`tools/uscript-package.py` refreshes a State payload's pair beside the `Function` pairs in `--refresh-pairs`,
`--text-dir`, `--shift`, `--drop` and `--add`. On the shipped tree all **18 of 18** packages stay byte-identical and
`inventory/package_emit.csv` gains `state_pairs_exact`/`state_pairs_differ`/`state_pairs_absent` = **553 / 0 / 0**;
the same `--shift` build moves Dying 184/3620 -> 185/3625 and Wandering 148/2881 -> 149/2886
(`state pairs shifted: 2 (unmoved 0, moved by exactly the text's length 2, otherwise 0)`) and leaves the package's
nine other states unmoved. The state's own code is still carried, so the payload's size dword stays the shipped
one — compiling that code is the open piece below. Nothing boots.

## A State's own code compiles too: 553 of 553 scripts are the emitter's bytes (measured 2026-12-16)

A `State` export carries a second code region of its own beside its `Function` children: the statements at state
scope under its labels (`Dead:` / `Sleep(5);`), with its own `(0, Line, TextPos, ScriptStorageSize)` header, label
table and 22-byte `UState` record. `tools/uscript-emit.py` now compiles it from the class text with the same
statement walk (`state_code_of` / `emit_state_code`): a label occupies a position and writes no bytes, `Goto('Label')`
writes `0d 21 <name index>`, an explicit `Stop;` is `08`, and the compiler's implicit `Stop` ends the code (an
explicit `Stop;` still takes it: three corpus states end `08 08`). The `0x0b` `Nothing` tokens between that `Stop`
and the `LabelTable` are padding to a four-byte boundary in the **widened** code array; the table is in reverse declaration order (each entry a compact name index and a 4-byte
widened offset, terminated by the None name with offset `0xffff`) and the record's `LabelTableOffset` is the
widened position of the table's first entry (`0xffff` when the state has no labels). The header's
`ScriptStorageSize` is the widened script length including the `0x47` marker. A call may omit trailing arguments,
required or optional, and writes nothing for them: `BotEnemy.Mellee`'s state code calls `PickDestination()` over a
`function PickDestination(bool bNoCharge)` and ships `1b 32 16` (that rule was what refused 22 State scripts before
it was measured).

All **553** State scripts in the 18 packages compile to the shipped bytes -- **553 identical, 0 differ, 0 refused**
(`inventory/state_code_emit.csv`, written by `make l1-ready` beside `uscript_emit.csv`) -- **166** carrying label
code and **387** the bare `08 47` script. `tools/uscript-package.py` splices the emitter's script into every
`State` payload beside its pair (header size, script, record offset), so the shipped tree stays **18 of 18 packages
byte-identical** and a state's own code is an input the change loop compiles:

| edit to `AmbientCreatures/TransientAmbientPawn` (`tools/build.sh --target hybrid --emit`) | result |
|---|---|
| `Dying`'s own code `Sleep(5);` -> `Sleep(6);` | every stage PASS; `AmbientCreatures.u` **73,342 -> 73,342** bytes (same length); export 189 `State Dying` differs at the literal (`1e 0000a040` -> `1e 0000c040`) and export 314 `ScriptText` with it |

The refusal gate no longer treats a state code-block edit as uncompiled: `uncompiled_edit_problem` admits the
state-scope token spans when the emitter's State-code artifact is present (`state_ok`), while a `var` line's
modifiers or category compile into its property record and an enum declaration's members into its `Enum`
export payload (the two sections below), and a function declaration's **signature** compiles at the same
arity (`apply_signature_edits`, the signature section below); a parameter added or removed and a
return value gained or dropped compile too (the appended or cut child record; its **modifier words** compile into the
`FunctionFlags` dword, and a modifier-carrying declaration is inside its span -- the section below).
`uscript-emit.py --check` drives the
synthetic label/table/padding case and the extractor's declaration skipping, and its artifact check holds the
committed rows. **What this does not prove.** Nothing boots: the edited package is the disc experiment's input.

## A class `var` declaration compiles into its property record (measured 2026-12-16)

`tools/uscript-vars.py` (`make class-var-records`, `inventory/class_var_records.csv`, `--check` in `make ci`)
reads every class-level `var` line from the class text (depth 0, active `#ifdef` arms only, comments and
strings blanked) and matches it to the property record the class owns: of **11,496** class-level property
records **11,416** match a declaration and every one of the text's **11,416** parsed declarations is read with
**0** parse problems. The three shapes a plain line scan missed are read now:

* a declaration that spells its own type in a brace block — **56** inline `enum`s and **2** inline
  `struct`s (`var(Display) enum ERenderStyle { STY_None, ... } Style;`, `var struct BeaconInfo { ... }
  Beacons[32];`): the statement ends at its `;` outside the braces, the type is `enum EName` / `struct Name`,
  and the block's members are carried as that declaration's own (`inline.body_key`);
* a keyword spelled `Var` — **7** declarations in the corpus (`AlkeshBombProjectile`'s `FearRadius`/`FearHeight`/
  `BombFearspot`/`bSpawnFearSpot`/`bInBlastRadius`, `UnrealPawn.BloodSmudgeCount`, `StaffCannonGun.TargetTexPanner`):
  the scan is case-insensitive, as the language's keywords are;
* the **80** `DelegateProperty` records the text declares no `var` for are the compiler's own holders, one per
  `delegate` declaration (`delegate OnThing();` or `delegate bool OnClick(GUIComponent Sender);` makes
  `__<Name>__Delegate`, the name being the identifier before the parameter list); checked by name and kind,
  they are `delegate_holder` rather than an unexplained record. The **34** `var ... pointer` declarations
  (`Core.Object.ObjectInternal`, `Engine.Sound.Handle`, ...) are matched too: each carries a
  `PointerProperty` record and the census's record filter (`PROPERTY_KINDS`) simply did not list that kind
  — the same flag/category rule holds on all 34 (0 missing bits, every Category agrees), so **11,416 of
  11,496** records match a declaration and 80 are delegate holders. (Corrected 2026-12-16: an earlier
  version reported 11,382 of 11,462 and called the 34 recordless.)

The record's fields are a rule:

* `ArrayDim` is the declaration's `[n]`;
* `PropertyFlags` is the word the declaration's modifiers OR together — measured bits: `config` `0x4000`,
  `globalconfig` `0x44000` (both bits), `const` `0x2`, `localized` `0x8000`, `transient` `0x2000`,
  `native` `0x1000`, `editconst` `0x20000`, `editconstarray` `0x40`, `noexport` `0x800000`,
  `cache` `0x1000000`, `deprecated` `0x20000000`, `travel` `0x10000`, `export` `0x8`,
  `editinline` `0x04000000`, `editinlinenotify` `0x44000000` (implies `editinline`: one record,
  `GUIMultiComponent.Controls`, flags `0x44400001`), `editinlineuse` `0x14000000`, `input` `0x4`,
  `automated` `0xc0000000`, `edfindable` `0x8000000`, and `private`/`protected`/`public` none — **0 of
  11,416** records miss a bit their declaration spells, and **0** carry the editable bit (`0x1`) without a
  Category;
* the Category name index is the class's own name for `var()` or an `automated` declaration, the spelled name
  for `var(X)`, and `0` for a bare `var`: **11,416 of 11,416** agree;
* the residual bits (`residual_bits`, everything `PropertyFlags` carries beyond the declaration's own bits)
  are the type's word and the class's `replication` block — `0x20` when a `reliable`/`unreliable if` entry
  names the property and `0x80000` when the `persistent` statement does (`Pawn.EyeHeight` `0x80000`,
  `Pawn.JumpZ` `0x84020`); an `automated` declaration carries the implied `editinline` bit there too.

`tools/uscript-package.py` imports the same `parse_class_vars`, `rule_bits` and `category_name` for the
change loop: an `--edit` may change a class-level `var` declaration's **modifiers or its `var(X)` category**
— including a capital-`Var` declaration and one that spells its own type inline (`var(Display) enum EShape
{ ... } Shape;`) — and the writer rewrites that property record — the old modifiers' bits cleared, the new
ones set, the `0x1` editable bit following the category, the Category index re-encoded (the category name
appended to the name table when the table does not spell it) and the record's type-reference bytes and
replication bits carried. A **primitive type change** (`int` -> `float`, `string` -> `name`, `byte` -> `int`)
compiles: the record's kind, type word and reference list are the `uscript-vars.prim_type_edit` rule (the
section below); a **named reference type change** (`Actor` -> `Pawn`, `class<A>` -> `class<B>`, a struct or
enum type) and an `array<X>` **element type** change compile too (the section at the end of this page).
Adding or removing a `var` is a record-set edit (`--drop`/`--add`); every scalar type change (primitive,
named, `pointer`), an `array<X>` element change and a scalar <-> `array<X>` change compile (the section at
the end of this page), while a modifier whose bit is not in the table is refused by name:
those are unmeasured words, not guesses (updated 2026-12-17: a delegate-type change compiles too -- the section
at the end of this page). An
inline **enum**'s member list and any enum declaration's entries compile into their `Enum` export payload (the
section below); a `struct` block's modifier words, its `extends` base and member fields compile into its
`Struct` export and their property records (the section below); a declaration's **name** compiles into its
export record (the rename section below). **Updated 2026-12-16 (later):** a struct's member set is compiled
too -- a member added or removed by the edit writes or cuts its record (the section at the end). Measured through
`tools/build.sh --target hybrid --emit --edit …`:

| edit | result |
|---|---|
| `StargateMenus/SGPageBase`: `localized` dropped from `var localized string TitleString;` | every stage PASS; record flags `0x408000` -> `0x400000` (the string's word kept, `0x8000` cleared), `StargateMenus.u` **285,884 -> 285,874** (the class text 10 bytes shorter), pairs shifted 6, manifest **17 identical + 1 expected edit** |
| `StargateMenus/SGPageBase`: `var(Display) localized string TitleString;` | every stage PASS; flags `0x408001`, category index 680 (`Display`), record payload **13 -> 14** bytes (a two-byte index), `StargateMenus.u` **285,884 -> 285,894** |
| `GUI/GUIMultiComponent`: `editinlinenotify` dropped from `var(Menu) editinlinenotify array<GUIComponent> Controls;` | every stage PASS; the record's `PropertyFlags` `0x44400001` -> `0x00400001` (the implied `editinline` bit goes with the modifier), `GUI.u` **658,290 -> 658,273** (the class text 17 bytes shorter; the one resized payload), 148 `ScriptText` payloads written with 1 changed, pairs shifted 42, 800 functions / 719 emitted / 81 relays, manifest **17 identical + 1 expected edit** |
| `Engine/Trigger`: `var() enum ETriggerType { ... } TriggerType;` -> `var(Collision) enum ETriggerType { ... } TriggerType;` | every stage PASS; the record's Category index **4 -> 12** (`Collision`), payload 15 bytes both ways, `Engine.u` **3,090,635 -> 3,090,644** (the text 9 bytes longer; the one resized payload is the `ScriptText`), 3,842 functions, 3,398 emitted, 444 relays, 0 carried, manifest **17 identical + 1 expected edit** |

The GUI build needed one fix first: `GUI.moImageListMap` carries **both** a `StrProperty` named `MapName`
and a `GUILabel` default subobject named `MapName`, and the subobject splice keyed on
`(container class, export name)` so it read the property record's payload as the 50-byte subobject block and
refused it (`the payload reads None at 1`). The loop skips `PROPERTY_KINDS` exports now (a property record is
not a subobject) and the package writes.

`uscript-vars.py --check` re-derives each row's modifier bits, editable bit, residual and verdict from the
committed CSV and drives the parser on a synthetic class (capital `Var`, an inline `enum`, an inline `struct`
with its `var` members at depth 1, a `pointer` declaration, an `editinlinenotify` word and an inline member
list that moves its `body_key`); `uscript-package.py --check` drives the type-change, added-`var`,
modifier-admit, unmeasured-modifier, inline-member/rename and capital-`Var` cases. **What this does not
prove.** Nothing boots: the edited packages are the disc experiment's input.

## A class text's `enum` declaration compiles into its `Enum` export payload (measured 2026-12-16)

A `State` payload carries its own code and a `var` line its record's fields; the same is true of an enum. The
`Enum` export an owning class carries holds a payload that is a plain rule over all **222** enums in the 18
packages (`tools/uscript-enums.py`, `make enum-exports`, `inventory/enum_exports.csv`, `--check` in `make ci`):

    [0] [0] [Next] [count] <count compact name indices>

`Next` is the member-chain link the Function/Struct fronts carry (an export index of the same owning class or
0), `count` is the number of entries, and the entries follow in declaration order as compact **name** indices.
The class text is read from the compiler's active arms with comments and strings blanked
(`header-run.compiler_text`); a declaration may be top-level (`enum EMode { A, B };`), inline on a `var`
(`var enum ELinkState { ... } LinkState;`, 56 of them), capitalised (`Enum ETeamGoalType`), or owned by an
inline `Struct` export (two: `Core.ESheerAxis`, `Engine.EOutputBlending`, found by walking the export's Outer
chain to the nearest `Class`). **A name's case is the name table's**: `PlayType`'s text spells `PLAY3D` and
ships `Play3D`, `AlkeshSubPart`'s `ALKESH_Cockpit` ships `Alkesh_cockpit`, because the FName lookup is
case-insensitive and keeps the first spelling; the text list matches the shipped list case-insensitively on
**222 of 222** (`exact` 220, `case-folded` 2) and the entries read `222 of 222`.

`tools/uscript-package.py` imports the same parser: an `--edit` may change an existing enum's **member list**
(entries added, removed, reordered or renamed, including an inline enum on a `var` line), and
`apply_enum_edits` rewrites that `Enum` export payload — `Next` carried from the shipped payload, the count
recomputed, each entry resolved to the name table's existing index case-insensitively or its spelling appended
with the measured `NAME_FLAGS` word (`inventory/name_flags.csv`), the export resized and the header count
written. A standalone `enum` declaration drops and is added back with its `Enum` export (the sections below);
renaming one compiles into the export record's `name` (the rename section below). A `struct`
declaration's modifier words and member records compile (the section above).

| edit to `IpDrv/TcpLink` (`tools/build.sh --target hybrid --emit --edit`) | result |
|---|---|
| `var enum ELinkState { ... }` gains `STATE_EnumProbe` | every stage PASS, 30 s; `ELinkState` export 244 payload **22 -> 24** bytes (`[0][0][0][10]` + the new index **445**), name 445 appended (`STATE_EnumProbe`, names 445 -> **446**), `IpDrv.u` **83,120 -> 83,202**, manifest **17 identical + 1 expected edit**; `tools/uscript-enums.py --census` over the written package reads the edited row `agree`. `--keep-size` fails the stage on the class text growing 3,603 -> 3,660 bytes (`--keep-payload-sizes` refuses a longer text) |

The payload-only re-lay needed one fix the measurement found: an appended name (an enum entry or a `var`
category) has to move the header's `name_count` (0x0c) as well as the table, which the writer only did when
the export table also changed; `rebuild_package` now passes `counts={"exports", "names"}` whenever either
moved. `uscript-enums.py --check` drives the parser on a synthetic class (comment/string-blanked entries, an
inline enum, a capitalised `Enum`, a struct-owned enum), the edit rule (entry change and rename admitted; add
and remove refused) and the artifact's verdicts; `uscript-package.py --check` drives the enum edit, the add
refusal and the `[0][0][Next][count]` encoder. **What this does not prove.** Nothing boots: the edited package
is the disc experiment's input; a struct's member set (adding or removing a member) compiles since the end of
this page.

## A class text's `struct` declaration compiles into its `Struct` export and its members' records (measured 2026-12-16)

A `struct` block was the last declaration shape the change loop carried instead of compiling. Three rules cover
it, scored against every struct the 18 packages carry (`tools/uscript-structs.py`, `make struct-exports`,
`inventory/struct_exports.csv`, `--check` in `make ci`):

* **the `Struct` export's payload** is a six-value front `[0][Super][Next][0][Children][FriendlyName]` (the
  same shape the `Function` front has; `Children` is a child export on 178 of 178, `FriendlyName` the export's
  own name) then a **16-byte tail**: a little-endian `StructFlags` dword and 12 zero bytes. `StructFlags` is
  the OR of the declaration's modifier words — `native` 0x1, `export` 0x2, `init` 0x8 — and **178 of 178**
  agree: the corpus spells `()` (124), `native` (37), `native export` (9) and `native init` (8). The modifier
  words before the name (`struct native init MapRecord`) and a comment between the name and `{`
  (`xProcMesh.ProcMeshVertex`) are read from the compiler's active, comment-blanked text;
* **one property record per declared member**, whose `outer` is the `Struct` export: **854 declared members,
  854 records**, the name sets equal on 178 of 178, and the record kind is `property_kind()`'s answer for the
  declared type on 854 of 854. A `var pointer` member is a `PointerProperty` record (9 in structs beside 34 at
  class level) — a kind `PROPERTY_KINDS` does not list, which is why the class-level `var` census had counted
  `pointer` as recordless (corrected above);
* **the member's fields are the class `var` rule**: its modifiers' bits, the type's word, `0x1` exactly when
  it carries a Category, and the Category index is the **struct's own name** for `var()` and the spelled name
  for `var(X)` — **0** of 854 missing a modifier bit, **0** editable-bit disagreements, **363 of 363**
  categorized members agreeing.

`tools/uscript-package.py` imports the same parser and rule (`struct_edit_problem`, `apply_struct_edits`): an
`--edit` may change a struct's modifier words (the `StructFlags` dword), its `extends` base (the `Super` front
value and the record's `super`, both the same signed compact reference) and an existing member's modifiers or
`var(X)` category (that member's record, exactly as `apply_var_edits` rewrites a class `var`), including a
member declared with its own inline `enum` (whose member list is the `Enum` rule's). A struct declaration's
**name** compiles into its record (`FriendlyName`). Adding or removing a struct or member, renaming a
member, changing a member's type or dimension, and a modifier word the table does not carry are refused by
name. Measured through
`tools/build.sh --target hybrid --emit --edit StargateGame/StargateVehicle=…` — three edits in one class:
`struct native export DriverWeaponStruct` -> `struct native` (`StructFlags` **3 -> 1**, payload 24 bytes both
ways), `var() name WeaponBone;` -> `var() editconst name WeaponBone;` (flags **0x80001 -> 0xa0001**) and
`var() class<Weapon> WeaponClass;` -> `var(Display) …` (Category index **482 -> 287**): every stage PASS in
3.9 min, `StargateGame.u` **3,031,678 -> 3,031,688** (+10, the class text's own growth; one payload resized),
manifest **17 identical + 1 expected edit**, and `tools/uscript-structs.py --census` over the written package
reads **178 of 178** agree, the edited struct's row `mods native`, `flags 1`.

**A struct's `extends` base compiles into its `Super` (measured 2026-12-16).** The corpus carries two struct
bases (`Core.Object.Plane extends Vector`, `BoundingVolume extends Box`); both hold the same
value in the export record's `super` and the payload front's slot 1 (1 and 71), and every other struct is 0.
`apply_struct_edits` resolves a changed base by name to one `Struct` export of the package (a same-owner match
when the name is duplicated) or one `Struct` import, verifies the shipped value names the declared old base,
and rewrites the front and the record together. Measured through `tools/build.sh --target hybrid --emit
--edit Core/Object=…` with `struct Plane extends Vector` -> `struct Plane extends Box`: every stage PASS,
`Core.u` 79,165 -> **79,164** (text -3 characters, the front +1 byte for 71's two-byte compact index), sha
`00f89e68...`, manifest **17 identical + 1 expected edit**, and the written package reads `Plane` `super` 71 /
front `[0, 71, 1, 0, 852, 34]` beside `Box` 0. An unknown base is refused by name (`Object.Plane: the base
'Boxx' resolves to 0 Struct export(s) and 0 import(s); cannot write Super`, stage `repack` FAIL — measured).
**What this does not prove.** Nothing boots: the edited package is the disc experiment's input; a struct's
member set compiles since the end of this page (its name compiles in the next section).

## A declaration's name compiles into its export record (measured 2026-12-16)

An enum or struct declaration can be **renamed in place** by an `--edit`. The export keeps its slot and its
payload; the record's `name` moves to the new spelling (`tools/uscript-enums.py`'s `enum_renames` and
`tools/uscript-structs.py`'s `struct_renames` pair the two declaration lists positionally, reject a new name
that collides with an old one, and require the same member set for a struct / the same entries for an enum).
The rule follows the record's other name-bearing fields:

* an `Enum` export's record `name` moves; its payload is untouched unless the member list also changed. A name
  the rename leaves behind is popped when it is the name table's tail and nothing in the package's records,
  imports or class texts still names it, so renaming back restores the shipped bytes;
* a `Struct` export's record `name` **and** its payload front slot 5 (`FriendlyName`) move, and every member
  record whose Category named the old struct name (the `var()` rule, the struct section above) is re-encoded
  to the new name index;
* a `var` or struct-member type line that changes only from the old enum/struct name to the new one is the
  rename, not an untracked type edit: `uscript-vars.type_renamed` substitutes the renamed identifiers and
  compares, so `var ELineMode Mode;` -> `var ELineModeX Mode;` and `array<...>` references are admitted while a
  delegate type change compiles since 2026-12-17 (the section at the end; primitive, named, pointer,
  `array<>` element and scalar <-> `array<>` type changes compile -- the sections below and at the end).

Adding or removing a declaration through `--edit` alone is still refused (a struct member set change
compiles since the end of this page; a standalone `struct` declaration is added or removed by `--add`/`--drop
...struct:NAME`, the last section). Measured through
`tools/build.sh --target hybrid --emit --edit`:

| edit on `IpDrv` (shipped 83,120 bytes, sha `669c831b...`) | result |
|---|---|
| `InternetLink`: `enum ELineMode` -> `enum ELineModeX` | every stage PASS; `IpDrv.u` **83,138** bytes, manifest **1 expected edit**; `tools/uscript-enums.py --census` over the written package reads `ELineModeX` `agree` (13 of 13); renaming it back on the written package restores the shipped `IpDrv.u` byte for byte (sha `669c831bcdc0b4dd35a489709dc8b4dfba46515912c81bf4a044d4aa40cf5595`) |
| `MasterServerUplink`: `struct MD5UpdateData` -> `struct MD5UpdateDataX` | every stage PASS; `IpDrv.u` **83,143** bytes; `tools/uscript-structs.py --census` reads `MD5UpdateDataX` `agree` with its 3 member Categories re-indexed; renaming back restores the shipped sha byte for byte |

**The change loop's `--add` reads the state it names.** `--add PACKAGE/CLASS.STATE.FUNCTION=DECL` with a tree
used to pass no state to `declaration_text`, so a name the class text spells at class level and in a state (or
in two states) was refused as a multi-position match before the state-specific position check ran;
`rebuild_package` now passes `state=state`. Measured: `--add AmbientCreatures/FishBase.Swimming.Landed` (the
name is also class-level and in `Flopping`; the body `GotoState('Flopping');`) builds with every stage PASS,
`AmbientCreatures.u` 73,342 -> **73,520** bytes, manifest **1 expected edit**. `uscript-package.py --check`
drives `declaration_text` with a state against the class-level/state double match.

**What this does not prove.** Nothing boots: the renamed or added packages are the disc experiment's input.
Cross-package references to a renamed enum/struct are not rewritten (the rename is one package's text and
record; a renamed type's users in another package's text would need their own edit), and a member rename is
still refused (property names also index a defaults stream).

## A modifier-carrying declaration is inside its span, and a modifier word is a FunctionFlags field (measured 2026-12-16)

`tools/uscript-package.py`'s gate (`_decl_info`) required the first code token of an `_SRC_FUNC` match to be
`function`/`event`, but the cutter's regex opens on the declaration's modifier run -- so every
`simulated`/`final`/`native`/`static`/`exec`/`latent`/`iterator`/`singular`/`protected`/`private`/`public`
declaration was skipped: **3,679 of 12,062** declarations over **502 classes**. The gate's span list was missing
them, so a body edit inside one was refused as *text outside any function/event body* -- at the previous head
`IpDrv/MasterServerUplink.Tick` `10.0` -> `20.0` was refused exactly so, and its `simulated` -> `static` read as
a token diff. `_decl_info` now walks the match's leading words (`_MOD_TOKENS`, the cutter's own list) to the
keyword, the span starts at the declaration's first token, and a header is
`(name, tokens, modifier words, has_body)`. `--check` reads a `simulated function` and a `final event`, refuses
`abstract function Tick` (a word outside the cutter's list, so still *outside any function body*) and asserts
every word the gate admits has a bit in the measured `FunctionFlags` table.

**A modifier word is a `FunctionFlags` field.** With the `Net`/`NetReliable` pair (`0x40`/`0x80`) carried from
the shipped word -- a `replication { }` block is not a region this loop compiles -- `declaration_word(mods, kind,
has_body, shipped & 0xC0)` reproduces the shipped dword on **9,683 of 9,683** declarations the class text spells
(`inventory/function_flags.csv`; **3,101** of them carry a modifier word). `function-flags-rule.py`'s own 9,659 of
9,683 re-derived the pair from the class's own block, and the 24 it missed are an ancestor's entry.
`rebuild_package` writes the new dword at the payload's last four bytes when an edit changes a declaration's
modifier words, and refuses the edit when the shipped word is not the rule's. Measured through
`tools/build.sh --target hybrid --emit --edit`:

| edit on `IpDrv/MasterServerUplink` (shipped 83,120 bytes) | result |
|---|---|
| `simulated function Tick` -> `function Tick` | every stage PASS; flags `0x00020102` -> `0x00020002`, payload 127 bytes both ways, `IpDrv.u` **83,110** bytes |
| `Tick` body `ReconnectTime > 10.0` -> `> 20.0` (the shape refused before) | every stage PASS, flags unchanged |

**A `var`'s `[n]` is the record's `ArrayDim`.** The four bytes after the three-value front are the declared
dimension: `inventory/class_var_records.csv` carries `dim` and `dim_ok` and reads **11,415 of 11,416** `yes` (an
empty `[]` is 1; `resolve_dim` reads a number or the class's own `const`; the one `unresolved` is
`StargateContent/StaffWeaponProjectile.NormalSpawnSound`'s `[MAX_SPAWN_SOUNDS]`). `var_edit_problem` admits a
dimension change (the type still refuses), `apply_var_edits` writes the dword from the declaration and refuses a
shipped dword that does not follow the old one. Measured: `var localized string MSUPropText[MSUPROPNUM]` ->
`[4]` builds every stage PASS, `MSUPropText`'s `ArrayDim` 2 -> 4 (payload 13 bytes both ways), `IpDrv.u`
83,120 -> **83,111** bytes.

**What it does not prove.** Nothing boots. A struct member's `[n]`, a `[Const]` whose const another class
declares, an edit to a `replication { }` block (a function's `Net`/`NetReliable` pair or a property's
`0x20`/`0x80000` bits), and a declaration whose modifier is outside the cutter's list stay refused by name.

## A dimension resolves through the class's ancestors, and a `replication { }` block is a compiled region (measured 2026-12-16)

**A `[n]` dimension.** `resolve_dim` searched only the class's own text, so
`StargateContent.StaffWeaponProjectile.NormalSpawnSound`'s `[MAX_SPAWN_SOUNDS]` -- a `const` in
`Engine.Projectile` (`const MAX_SPAWN_SOUNDS = 3;`), an ancestor across a package boundary -- was `unresolved`
(11,415 of 11,416 `dim_ok`). `ancestor_texts` walks the super chain (`function-flags-rule.py`'s `_parent`,
crossing a package boundary) and `resolve_dim(value, text, extra)` reads the class's own `const`s then the
ancestors': `inventory/class_var_records.csv` reads **11,416 of 11,416** `dim_ok` (the one row moves
`unresolved` -> `yes`, 0 `no`). `apply_var_edits` and `apply_struct_edits` validate the shipped `ArrayDim`
against the old text and write the new one from the new text, so a dimension edit compiles for a class `var`
**and** for a struct member: `inventory/struct_exports.csv` gains `dim_total`/`dim_ok` and reads **854 of 854**
member records following their declaration (4 of them declare a non-trivial `[n]`).

**The replication block.** `tools/uscript-replication.py` (`make replication-blocks`,
`inventory/replication_blocks.csv`, `--check` in `make ci`) scores the **152 classes** with a block, a
`persistent` list or a replicated function and agrees on every one:

| rule | shipped | agree |
|---|---|---|
| a `replication { }` entry names a function -> `Net` 0x40, `reliable` adds `NetReliable` 0x80 (own class, else the nearest ancestor, across a package boundary) | 5,247 `Function` records | 5,247 of 5,247 |
| an entry names a property -> its `PropertyFlags` `0x20` | 318 records | 318 of 318 |
| the `persistent` statement names a property -> `0x80000` | 705 records | 705 of 705 |
| 522 entry names, each a declared function or a declared property | 522 | 522 of 522 |

The text is masked by `uscript-lex.py` first (a `replication` word in a comment or string is not a block, a
commented name behind `//` is not in a list) and arm-filtered (`function-flags-rule.live_text`), so a name
inside an `#ifdefPC`/`#ifdefPS2` arm never counts. The `FunctionFlags` word is read at `end-4` for the 7-byte
tail and `end-6` for a Net function's 9-byte tail (`flags_offset_from_end`, chosen by where the `04 0b 47`
epilogue sits, or the Net bit at `end-4` when there is no epilogue): reading `end-4` for every function read
247 Net payloads' `RepOffset` as half the word.

**The writer.** `uncompiled_edit_problem` admits the two regions (`_replication_regions`);
`apply_replication_edits` rewrites each class-level property record's `0x20`/`0x80000` from the new text after
validating the shipped bits against the old; the body loop writes the `FunctionFlags` word from the new
text's `replication_bits` when the entry naming that function changes, and also compiles a **modifier** edit
on a replicated function (the word is no longer read at `end-4` for a Net one). Measured through
`tools/build.sh --target hybrid --emit --edit`:

| edit | result |
|---|---|
| `StargateContent/StaffWeaponProjectile`: `NormalSpawnSound[MAX_SPAWN_SOUNDS]` -> `[4]` | every stage PASS; the record's ArrayDim 3 -> 4, `StargateContent.u` 1,743,988 -> **1,743,973** bytes (text 15 shorter) |
| `Engine/Interaction`: `var() byte XUID[12];` -> `[16]` (a struct member of `PlayerRungData`) | every stage PASS; the member record's ArrayDim 12 -> 16, `Engine.u` 3,090,635 -> **3,090,635** bytes (same length) |
| `Engine/Controller`: `reliable if ( Role < ROLE_Authority ) ServerReStartPlayer;` -> `unreliable` | every stage PASS; the function's word `0x000200c2` -> `0x00020042` (`Net` set, `NetReliable` clear), `Engine.u` 3,090,635 -> **3,090,637** bytes (text 2 longer) |
| `Engine/LevelInfo`: the first entry loses `Pauser` | every stage PASS; `Pauser`'s `PropertyFlags` `0x20` -> `0x0`, `Engine.u` 3,090,635 -> **3,090,627** bytes (text 8 shorter) |

**What it does not prove.** A change to a function's **`Net`** bit compiles from the entry's condition offset in
the class's own `Script` (the section below; `docs/UNKNOWNS.md` U67), while a changed or added *condition* is
refused by name because its expression bytes are not compiled here. Nothing boots.

## A declaration's signature compiles at the same arity (measured 2026-12-16)

A function/event declaration's **signature** was the change loop's last header refusal: a parameter's type, its
modifier words (`out`/`optional`/`coerce`/`const`), its dimension or its name, or a return type. They are records
of their own -- the `Function`'s `Children` chain -- so a signature edit is a record edit, and
`tools/uscript-signature-records.py` (`make signature-records`, `inventory/signature_records.csv`, `--check` in
`make ci`) scores the rule on the 18 packages against the class text:

<!-- generated:signature-records -->
**21,126 function-owned records over 10,148 functions follow the signature's rule, and the residue is named** (`inventory/signature_records.csv`; `tools/uscript-signature-records.py`): of the **21,126** records whose function the class text declares (11,047 parameters, 3,400 return values, 6,679 locals), **10,135 of 10,148** functions chain `parameters, ReturnValue, locals` exactly, the kind agrees on **21,081**, `ArrayDim` on **21,081 of 21,126**, `PropertyFlags` on **21,079 of 21,126** (the type word OR the modifier bits -- `out` 0x100, `optional` 0x10, `const` 0x1, `coerce` 0x800, `Parm` 0x80; a return value OR 0x580; a local the word alone), and the type reference on **20,970 of 21,126** (`yes`) plus **111** `ArrayProperty` records whose reference is the compiler's `Inner` record, which agrees with the element's property class -- and those Inner records carry the element's own rule (class, `PropertyFlags` = the element type's word, `ArrayDim` 1, reference) on **110 of 111** -- the exception GUIController.GetMutatorList is the census's own `differ` row (a package-qualified struct name the word table keys by the struct's own name).

Residue: **2** rows `differ` and **45** `chain`; **2,272** functions carry no unique declaration in their class text and **52** signatures do not parse (`note` on each row names the field that disagrees). The `coerce` word is 0x800, not 0x20: 0x20 is `CPF_Net` and no shipped parameter record carries it for a `coerce` modifier.
<!-- /generated -->

Three corrections the census found:

* **`coerce` is 0x800**, not 0x20: 0x20 is `CPF_Net`, and 97 of the 107 records the old `--add` rule missed were
  this bit (`param_flags` replaces the inline bits in the `--add` path and the new writer);
* **a `ByteProperty` writes its type reference even when it is 0** (no enum): 308 records carry that trailing
  `0x00` and a payload without it is one byte short (`property_payload` takes the kind now);
* **`type_reference` filters an import by its own class**, because `StargateGame` imports `Font` twice -- as
  `Class` and as an `ObjectProperty` -- and the first import of a name answered a property for 31 records; a bare
  `class` parameter is `class<Object>` (reference pair the `Class` metaclass and `Object`: Core 3, Engine -3,
  UWindow -9). `load_type_words` also never read its `inventory/local_words.csv` supplement (the `if path is None`
  test after `path` had been rebound); 179 local-only keys were missing from the writer's word table.

The writer: `uncompiled_edit_problem` admits a header change within the same declaration set when the parameter
count and the presence of a return value are unchanged (a parameter added or removed, or a return value gained
or dropped, stays a record-set edit for `--drop`/`--add`, refused by name). `apply_signature_edits` then walks
each changed declaration's `Children` chain, validates each changed record against the declaration's **old** rule
(kind, `PropertyFlags`, `ArrayDim` -- a record the rule cannot explain is refused, not rewritten), and rebuilds
it from the new rule: the export's name index moves to a renamed parameter (the name appended when the table
lacks it), the record's class moves when the property kind changes, `ArrayDim` is `resolve_dim` against the class
and its ancestors' `const`s, and the reference bytes are **carried** when the kind and the reference type name
are unchanged or rebuilt by `type_reference` when the type changed. An `array<X>` element-type change rewrites
the `Inner` record beside the array, and a state-nested declaration, a parameter added or a return value gained
compiled in the next section.

Measured through `tools/build.sh --target hybrid --emit --edit IpDrv/InternetLink=...` -- all four every stage
PASS, manifest **17 identical + 1 expected edit**:

| edit | result |
|---|---|
| `native function int GetLastError();` -> `byte` | `ReturnValue` IntProperty 0x580 12 bytes -> **ByteProperty** 0x580 refs `[0]` 13 bytes; `IpDrv.u` 83,120 -> **83,122** |
| `StringToIpAddr( string Str, ... )` -> `coerce string Str` | `str` `PropertyFlags` 0x400080 -> **0x400880**; `IpDrv.u` 83,120 -> **83,127** (text 7 longer) |
| `IpAddrToString( IpAddr Arg )` -> `( IpAddr Thing )` | child record name `Arg` -> **`Thing`** (name appended); `IpDrv.u` 83,120 -> **83,134** |
| `bool StringToIpAddr( string Str, ... )` -> `name Str` | `str` record class **StrProperty -> NameProperty**, flags 0x400080 -> **0x80**; `IpDrv.u` 83,120 -> **83,118** |

**What it does not prove.** Nothing boots. At this head a resize under `--keep-payload-sizes` is refused by
name; the other shapes the section left refused -- a state-nested declaration, an `array<>` element-type
change, a record added, removed or beside a rename/reorder, and an `array<>` <-> scalar change -- are the next
two sections'. `docs/UNKNOWNS.md` U67's `RepOffset` is measured in the class-script section above.

## The rest of a signature compiles: a state declaration, an array's element, a record added (measured 2026-12-16)

The previous section left four shapes of a signature refused. Three of them are the same rule read further
(`docs/UNKNOWNS.md` U68's residue):

* **a state-nested declaration's** `Function` record is owned by the `State` export, not the `Class`; the lookup
  is `declaration_export(pkg, kinds, hit, name, state=...)` with the state the declaration sits in
  (`hr.state_of(hr.state_spans(new), span)`), and the chain rewrite is the same one a class-level declaration
  gets. `AmbientCreatures/TransientAmbientPawn` state `Wandering`'s `function Landed(vector HitNormal)` ->
  `float HitNormal`: every stage PASS, `AmbientCreatures.u` 73,342 -> **73,340** bytes (the `Vector` struct
  record 14 bytes becomes a `FloatProperty` 13, the text one character shorter);
* **an `array<X>` -> `array<Y>` element type** does not move the array record's reference: it names the
  compiler's `Inner` record beside the array (same name, `Outer` = the array record, `ArrayDim` 1), whose own
  class, `PropertyFlags` word and reference are the element's (`inner_record` / `element_spec`). The census now
  scores that rule on the **111** Inner records the corpus declares from text: **110 agree**, and the one
  exception is the census's own `differ` row (`GUI.u GUIController.GetMutatorList`, whose declaration spells
  the package-qualified struct name `GUI.GUIMutatorRecord`, which the word table keys by the struct's own
  name). The writer validates the shipped Inner against the **old** element's rule and refuses a record it
  cannot explain. `StargateMenus/VirtualKeyboardPanel`
  `final function constructKeyboard(string Keytops, out array<GUIButton> Keyboard)` -> `array<GUILabel>`:
  every stage PASS, the Inner record's class moves `ObjectProperty` with its reference, `StargateMenus.u`
  285,884 -> **285,883** bytes;
* **a parameter added or a return value gained** appends the new child record at the export table's end (its
  name appended to the table when absent) and relinks the whole chain -- the `Function` front's slot 4 is its
  `Children` head, each record's front `Next` its successor's export number, and the rewritten front is added to
  `fronts_touched` so the body pass re-locates the payload before it reads the size dword (without it the
  front's wider compact index shifted the name offset and the build refused `the shipped size dword is 8192,
  the rule says 32`). Built: `function DestroyAll()` -> `DestroyAll(int N)` gives `AmbientCreatures.u` 73,342 ->
  **73,383** (2 payloads resized); `function MakePermanent()` -> `function int MakePermanent()` gives 73,342 ->
  **73,375**; both in one class with a state parameter added too (`Landed(vector, int)`) gives **73,435** with
  3 payloads resized -- each every stage PASS, manifest **17 identical + 1 expected edit**.

**What is still refused.** An edit whose shipped record does not follow the old declaration's rule is
refused by name (a second class in the same package that also removes a signature record compiles since the
`sig_cut` count below); a signature-record cut
beside `--drop`/`--add` composes since the section at the end of this page; a whole declaration added or removed
is still `--drop`/`--add`'s.
`docs/UNKNOWNS.md` U67's `RepOffset` is measured in the class-script section above (a Net flip compiles).

**What it does not prove.** Nothing boots: the edited packages are the disc experiment's input.

## A record-set edit of a signature: the cut renumbers, and the `Inner` record is written or dropped (measured 2026-12-16)

A function declaration's `Children` chain is a record set like any other (`docs/UNKNOWNS.md` U68/U69): a
parameter, a return value, a local, and the `Inner` record an `array<X>` owns beside its `ArrayProperty`
record. The writer now compiles the three shapes the section above refused, each through
`tools/build.sh --target hybrid --emit --edit` (every stage PASS, manifest **17 identical + 1 expected
edit**, nothing boots):

| edit | result |
|---|---|
| **removal**: `AmbientCreatures/TransientAmbientPawn` `function float MoveTimeTo(vector Destination)` -> `MoveTimeTo()` | `Destination` is export 245 and `ReturnValue` 248 -> **247**; `AmbientCreatures.u` 73,342 -> **73,294** bytes, **367 -> 366** exports, 97 of 97 bodies from the emitter; `verify_identity` (366 surviving rows at name level) and `verify_ref_identity` pass |
| **addition beside a reorder/rename**: `Engine/GameProfile` `function bool CanChangeTeam(Controller Other, int NewTeam)` -> `(int NewTeam, Controller OtherRenamed, bool bExtra)` | the alignment pairs `NewTeam` (reordered), cuts `Other` (export 17082), appends `OtherRenamed` and `bExtra` (names 10,406 -> **10,408**, exports 17,980 -> **17,981**); `Engine.u` 3,090,635 -> **3,090,717** bytes |
| **`{scalar} -> array<X>`**: `Engine/Controller` `function vector GetDebugLocation(int LocNum)` -> `GetDebugLocation(array<int> LocNum)` | the `Inner` record is appended (export **17,981**, class `IntProperty`, `Outer` = the array record 10,261), the array record's tail names it; `Engine.u` 3,090,635 -> **3,090,674** bytes, 2 payloads resized |
| **`array<X> -> {scalar}`**: `Engine/MaplistManagerBase` `function int AddList(string GameType, string NewName, array<string> Maps)` -> `string Maps` | `Maps` record class `ArrayProperty` -> `StrProperty`, its `Inner` record is cut with the middle drop's renumber (`ReturnValue` 10,877 -> **10,876**); `Engine.u` 3,090,635 -> **3,090,597** bytes, exports 17,980 -> **17,979** |

**How the cut works.** `align_specs` pairs the old and new `Children` specs (equal counts pair every position,
a different count aligns by name: identical spec 3, same name 2), so a record added beside a renamed or
reordered sibling pairs what survived. The writer rewrites the surviving records and appends any new ones,
relinks the whole `Children` chain (`Function` front slot 4 and every record's `Next`), then cuts the removed
records and their `outer` descendants in one pass through `renumber_after_removal` -- the same renumber the
middle declaration drop uses, including the surviving bodies' compact record operands. `st["dropped_set"]` is
the shipped numbering the read-back's `verify_identity`/`verify_ref_identity` compare against; their
`changed`/`edited_funcs` arguments name the rows and functions this edit rewrote, and the relayout takes the
new export count when the table grew or shrank (`len(pkg.exports) != export_count0`, which the name-count test
alone missed when a new `Inner` record reused an existing name). A scalar -> `array<>` change appends the
`Inner` record the element rule names (`element_spec`), and the `array<>` -> scalar change drops the old one
after validating it against the old element -- the earlier writer would have left it orphaned.

**What it does not prove.** Nothing boots: the edited packages are the disc experiment's input. A cut beside
`--drop`/`--add` composes since the section at the end of this page; `--keep-payload-sizes` still
refuses a resized record.

## The class's own `Script` is its compiled replication conditions, and `RepOffset` is a position in it (measured 2026-12-16)

`UFunction::Serialize` (`0x00039f10`) writes a 9-byte tail for a Net function: the 7-byte
`[NativeToken u16][OperPrec u8][FunctionFlags u32]` plus `RepOffset u16` after the flags
(`docs/BYTECODE.md`). Its consumer is `0x00219290`, which walks the `Function`'s `Super` chain (`+0x28`) to the
base-most override, takes the owning `UClass`'s `Script` buffer (`+0x48`), adds `RepOffset` and dispatches the
first opcode through `GNatives` to evaluate the replication condition. **`RepOffset` is a byte offset into the
class's own `Script`, widened to its in-memory form**: the `Class` export serialises the concatenation of one
compiled expression per `if` entry of its `replication { }` block, in source order, then the `0x47` marker; in
memory every compact index operand is a four-byte slot (the widening `tools/class-script-expand.py` already
scored on the same 62 classes). `tools/uscript-repconditions.py` (`make rep-conditions`,
`inventory/rep_conditions.csv`, `--check` in `make ci`) scores the rule over the 18 packages:

| measure | answer |
|---|---|
| classes with a `replication { }` entry or a replicated function | **81** (80 `agree`, 1 `unlocated`) |
| classes whose block is conditional (`if` entries) | **63**; **62** have a `Script` located in `inventory/class_record_chain.csv` and all 62 expand to the declared length, with one condition start per `if` entry (**updated 2026-12-17:** all 63, `Engine.Powerups` located by the chain fallback, section at the end of this page) |
| entries without an `if` in the corpus | **0** |
| class-level Net functions carrying a condition offset | **204**; every one equals the expanded start of the condition of the entry that names it (**204 of 204**) |
| class-level Net functions carrying `0xffff` | **26** -- every one an override of an ancestor declaration (the consumer walks `Super` to the base-most function, which carries the offset) |
| state-nested Net functions | **112**, all `0xffff` |
| total Net `Function` records | **342** = 204 + 26 + 112 |

The one `unlocated` class is `Engine.Powerups`: it carries a conditional entry and no Net function, and
`class_record_chain.csv` never placed its class record (`unlocated` is recorded, not folded into `agree`). **Updated 2026-12-17:** the chain places it and `class_script_emit.csv` reads 63 of 63 identical (section at the end of this page). The
condition starts come from the serialised stream itself: `sd.parse` returns its top-level expressions in order,
a root `0x01` immediately after a `0x2d` is the operand of a bare bool variable (`2d 01 <index>`) and not a new
start, and `--check` drives both shapes synthetically.

**The writer.** The change loop now compiles a **`Net` flip** when the condition list is unchanged -- a name
added to or removed from an existing `replication { }` entry, or `reliable`/`unreliable` switched -- by writing
the 2-byte `RepOffset` at the condition's expanded start (or dropping it), rewriting `FunctionFlags` at the new
tail position and resizing the payload. `uncompiled_edit_problem` refuses a **changed, added or removed
condition** by name (`the edit changes replication condition N (...)`), because the class's `Script` bytes would
have to be recompiled and no rule here does that; `--keep-payload-sizes` refuses the 2-byte change. A Net flip
on a declaration that overrides an ancestor writes `0xffff` (the consumer walks `Super` to the base-most
declaration, so all 26 shipped overriding Net functions carry the sentinel; updated 2026-12-16).
Measured through `tools/build.sh --target hybrid --emit --edit`:

| edit | result |
|---|---|
| `StargateVehicles/StargateCar`: add `CreateFlipTrigger` to `unreliable if(Role == ROLE_Authority)` | every stage PASS; `CreateFlipTrigger` payload 156 -> **158**, `FunctionFlags` 0x00020002 -> **0x00020042**, `RepOffset` **0** (the only condition starts at 0), `StargateVehicles.u` 498,874 -> **498,895**, manifest **17 identical + 1 expected edit** |
| `Engine/Weapon`: add `CanFire` to `reliable if (Role<ROLE_Authority)` (the third entry) | every stage PASS; `CanFire` payload 89 -> **91**, flags 0x00020002 -> **0x000200c2** (`Net`+`NetReliable`), `RepOffset` **48** (the third condition starts at 48), `Engine.u` 3,090,635 -> **3,090,646**, manifest **17 identical + 1 expected edit** |
| `Engine/Weapon`: remove `ClientBulletImpact` from `reliable if (Role==ROLE_Authority)` | every stage PASS; payload 77 -> **75**, flags 0x000201c2 -> **0x00020102** (`Net` and `NetReliable` cleared), `RepOffset` dropped (9-byte tail -> 7), `Engine.u` 3,090,635 -> **3,090,613** |

A changed condition was refused by the gate, not written stale: `Role == ROLE_Authority` -> `Role != ROLE_Authority`
in `StargateCar` exited `RESULT FAIL` at stage `repack` with
`the edit changes replication condition 1 ('Role == ROLE_Authority' -> 'Role != ROLE_Authority')`. **Updated
2026-12-17:** a changed condition expression compiles into the class `Script` (the section at the end of
this page), so the gate admits it when the emitter's `class_script_emit.csv` row exists.
`uscript-package.py --check` and `uscript-repconditions.py --check` drive the condition comparison, the two
synthetic script shapes and the writer gate without the dump.

**What it does not prove.** Nothing boots. (Updated 2026-12-17: a changed condition expression compiles into
the class `Script`, and an entry added or removed compiles too -- the sections at the end of this page; the
class flags dword beside the `Script` stays as shipped unless the class declaration's own modelled modifier
word changes, which `rewrite_class_flags` writes since 2026-12-17 -- the section at the end of this page.)

## A class-level `var` declaration is dropped and added: `PACKAGE/CLASS.var:NAME` (measured 2026-12-16)

A class-level `var` is a **property record** of the class's `Children` chain, not a `Function` export: no body, no
signature records, no state owner. `--drop`/`--add`/`--roundtrip` now take `PACKAGE/CLASS.var:NAME` beside
`PACKAGE/CLASS.FUNCTION` (the `var:` prefix keeps the two apart -- a class can spell a `var Foo` and a
`function Foo()` at once), and the writer does the three edits a function drop makes, on a property record:

- **the record goes, with its descendants**: an `array<X>`'s `Inner` record has `outer` = the array record, so the
  cascade takes both in one pass (`SendFIFO` is export 321 and its `Inner` 322);
- **the chain relinks**: the `Class` front's slot 3 is the `Children` head and every member's `Next` is the link,
  but a member's front is not one shape -- a property, an `Enum` and a `Const` carry `[0][0][Next]` with no name
  (`prop_front`), a `Function`/`State`/`Struct` the named front (`front_at`), and an operator `Function`'s sixth
  front value is its symbol's name index so the named read refuses it. `member_next` reads all three
  (`inventory/export_front.csv` counts only the named kinds; 96 `Const` and 167 `Enum` members sit in the chains);
- **the text loses the statement**: the whole `var ... ;` line, its indent and the line ending (the shape
  `drop_declaration` cuts a function with); a statement that declares several names (`var int A, B;`, **280**
  statements over the corpus, **805** declarations) keeps the other names — the dropped declarator is cut from
  the comma list, and dropping the first carries the type prefix onto the next one (`var int A, B;` dropping
  `A` gives `var int B;`);
- **the pairs and the table move** as a function drop's do (`renumber_after_removal`, `verify_identity`,
  `verify_ref_identity`).

`--add` builds the record from the declaration's own rule (`tools/uscript-vars.py`): the kind and type reference
from the declaration's type, `ArrayDim` from the `[n]`, `PropertyFlags` as the type's word OR the modifier bits
OR the editable bit and the Category (`var(X)`), the `Inner` record of an `array<X>`, the name's index (appended
when the table does not spell it), and the record's place in the chain: the property run is contiguous and in
declaration order, so the new record goes in front of the first property declared later in the text (or of a
`delegate` holder, which closes the run). The `var` statement goes in at the end of the class body
(`class_body_anchor` -- the line that closes the class, or the end of the text for the many classes whose text
carries no closing brace), and `--before @OFFSET` is the inverse of the cut. `uncompiled_edit_problem` admits the
declaration the run names (`var:NAME`) and still refuses a `var` set changed by an `--edit`.

**The round trip closes on 8 of 10 sampled declarations** (`--roundtrip`, two packages: `IpDrv` and
`AmbientCreatures`): drop -> add gives the shipped file back byte for byte and add -> drop the dropped one, for a
`bool` at the head and an `object` in the middle of the property run, a `string` with a Category, a
`globalconfig int`, a `config int` with a Category, an `array<byte>` with its `Inner` record,
`array<class<Pawn>>[8]`, and a `class<...>` array with a Category. **Updated 2026-12-16:** both shapes this paragraph refused build now -- a
`var struct X { ... } Name[a];` adds its `Struct` export and member records, and an `array<QueryData>` takes
its `Inner` `StructProperty` word from the struct-closure rule (the section at the end of this page).

**Measured through the change loop** (`tools/build.sh --target hybrid --emit`, every stage PASS, manifest 17
identical + 1 expected edit, nothing boots):

| edit | result |
|---|---|
| `--drop IpDrv/TcpLink.var:SendFIFO` | exports 534 -> 532 (the array and its `Inner`), `IpDrv.u` 83,120 -> **83,029**, sha256 `163ce355...`, 5 property records' references renumbered, 14 ScriptText written (1 changed, 1 resized) |
| `--add IpDrv/UdpGamespyQuery.var:ProbeCounter=decl` | `\tvar int ProbeCounter;\r\n` (+24 characters at 15,117, the end of the text), 1 payload appended, `IpDrv.u` 83,120 -> **83,193**, sha256 `81ef1256...` |
| `--drop UWindow/UWindowDialogControl.var:MinHeight` | the second declarator of `var float MinWidth, MinHeight;` is cut (`var float MinWidth;`, text 2,831 -> **2,820** characters), export 2,538 removed and the table renumbered 3,446 -> **3,445**, `UWindow.u` 652,275 -> **652,235**, 715 pairs exact / 0 differ, pairs shifted 16, 5 compiled defaults references shifted, manifest **17 identical + 1 expected edit** |

Two corrections came out of it. `relocate_records` (`--at`) rewrote a property record's **front** references and
left its **tail** references alone -- an `array<X>`'s `Inner` reference lives in the tail, so a relocated array
pointed at the appended number instead of the one it was moved to; the tail pass now runs for the records `--at`
moved, and a relaxed round trip's intermediate (`relax_gone`) only for the records the add appended, because its
tails are still in the shipped numbering (the intermediate skips the reference rewrites). And the type word of a
`StrProperty`/`ArrayProperty` is the kind's (`0x400000` on every row of `inventory/property_record.csv`) while a
`StructProperty`'s is per type -- so a `(kind, type)` key the census has no row for takes the kind's modal word
only for the uniform kinds, and a struct type is refused by name instead of written with a 0 word.

**What it does not prove.** Nothing boots (the edited packages are the disc experiment's input). **Updated
2026-12-16:** a class-level `var` named in a `replication { }` entry or the `persistent` list now drops and adds
too -- the `0x20` record's two-byte field is its entry's condition offset (section below); a sole name beside an
`if` condition stays refused; a `var` whose default the class's `defaultproperties` block sets used to be refused
by name and now drops, taking the tag with it (the `@DROP` edit, section *A dropped declaration's own records*).
Still refused by an `--edit`: a `var` added or removed (that is `--drop`/`--add`), an
inline `enum`/`struct` declaration. Updated 2026-12-16: the property-kind rule reads the `enum`/`struct`
keyword in front of a type and `pointer` (`inventory/class_var_records.csv` gains `kind_rule`/`kind_ok`:
**11,415 of 11,416**); a primitive type change compiles for a class `var` and a struct member (section
below); a **named reference type change** (object, class, struct, enum -- `Actor` -> `Pawn`, `class<A>` ->
`class<B>`, a struct or enum name), an `array<X>` element type change, **a scalar <-> `array<X>` change** and
**every scalar type change (primitive, named, pointer)** compile too (the section at the end of this page);
and a `var` statement declaring several names drops one declarator (the `UWindow` row above).

## A property's kind and a primitive type change (measured 2026-12-16)

`property_kind()` now reads the type keyword a declaration may spell in front of its name (`var enum
EPhysics Physics;`, `var struct Pair P;`, **58** class-level declarations) and a bare `pointer` as a
`PointerProperty` (**34** declarations). `tools/uscript-vars.py` scores the rule into
`inventory/class_var_records.csv` (`kind_rule`, `kind_ok`): **11,415 of 11,416** class-level property records
agree. The one exception is `Engine.LevelInfo.EventCache`, declared `array<Name> EventCache[64]` but written
as a `NameProperty`; the writer refuses that record rather than guessing.

The six **primitive** types are the one family whose property record is fully described by the measured
fields — whose kind `property_kind()` answers (`ByteProperty`, `IntProperty`, `BoolProperty`,
`FloatProperty`, `StrProperty`, `NameProperty`), type word (`0x400000` on `StrProperty`, `0` on the other
five) and reference list (`[0]` on `ByteProperty`, empty on the rest). Scored over the corpus: **7,484**
class-level primitive records read **7,483** (`1` type-word exception, `Engine.Sound.FileName`, a native
transient `string` whose word is 0; **0** kind and **0** reference disagreements), and **598 of 598**
struct-member primitive records read. `tools/uscript-vars.py`'s `prim_type_edit` admits a primitive->primitive
change; `tools/uscript-package.py`'s `apply_prim_type_record` validates the old record's kind, word and
references against the old type, writes the new word and reference list (a `ByteProperty` gains or drops its
one-byte zero reference), moves the record's export class on a kind change (`property_class_import`) and
carries the record's residual bits. Any other type change is refused by name.

Measured through `tools/build.sh --target hybrid --emit --edit` (every stage PASS, manifest **17 identical +
1 expected edit**, nothing boots):

| edit | result |
|---|---|
| `IpDrv/UdpLink`: `var() const int BroadcastAddr;` -> `float` | `IpDrv.u` 83,120 -> **83,122** (the class text 2 bytes longer), 111 functions, 83 emitted, 103 pairs exact / 0 differ, 1 resized payload (the `ScriptText`) |
| `IpDrv/InternetLink`: struct `IpAddr`'s `var int Port;` -> `float` | `IpDrv.u` 83,120 -> **83,122**, 100 pairs exact / 0 differ, 1 resized payload (the `ScriptText`) |

`tools/uscript-structs.py`'s `struct_edit_problem` admits a primitive member type change through the same
`prim_type_edit` rule. Both gates are in `--check`: `uscript-package.py --check` drives
`apply_prim_type_record` on a synthetic record (`int` -> `string` sets the ctor word, `int` -> `byte` writes
the zero reference, a record carrying the ctor word for an `int` is refused), the primitive/non-primitive
gate and the multi-name `var` drop. **What this does not prove.** Nothing boots; at this section's commit object/class/struct/enum/array/
delegate/pointer type changes were still refused by name -- **updated 2026-12-16:** every scalar type change
(primitive, named, pointer), an `array<X>` element type change and a scalar <-> `array<X>` change compile for
a class `var` and a struct member (the section at the end of this page); **updated 2026-12-17:** a
delegate-type change compiles too (the section at the end of this page).

## What still has to be true before 3.6 can start

1. **Not `ucc`** — no UE2 build matching licensee 4, version 130 is required or in the loop: the front end here
   compiles the 11,689 bodies it walks to the shipped bytes, a whole package
   written from that output is the shipped file, the class's `ScriptText` payload is written from the same tree,
   and the defaults a class carries are accounted for on **2,319 of 2,319** classes. A declaration the corpus
   does not carry is compiled too, once its record exists (`--compile-tree`, two passes: the record with the bare
   trailer then the emitter over that one package), and four of its bodies round-trip add -> drop byte for byte. The *binary* half of a
   compiler's defaults job is written too: `tools/uscript-defaults.py` compiles a class's `defaultproperties` into
   its property stream and reproduces the shipped stream on **1,981 of 1,981** located blocks (**1,986 of 1,986**
   when the five classes a rebuild writes nothing for are counted), with nothing refused and nothing differing: a
   delegate's value compiles from its handler's name, and the last difference was an object reference whose Outer is
   a class, which the text now spells (`StargateVehicles.GoauldKillerDroid`). A class's **default subobjects**
   are compiled the same way: all **1,697 of 1,697** `Begin Object` blocks in the 18 packages compile to their
   export payloads byte-identically (`inventory/defaults_write.csv`, the section above), including the 180
   one-tag blocks and the 298 dotted-enum struct blocks. A `State` export's **own code** is written too: **553 of 553** State scripts
   compile from the class text to the shipped bytes (`inventory/state_code_emit.csv`, the section above). The
   **declaration set** is edited both
   ways: a drop removes a record, relinks the class's member chain and remaps the records that overrode it, and an
   add writes one from the front's rules -- drop then add restores the shipped package byte for byte (the section
   above). A declaration the corpus does not carry is written too, with its name appended and its body compiled by
   the emitter from the tree (`--compile-tree`, the section *the body of a declaration the corpus does not carry*;
   `--body` is kept for a script the text does not spell): add then drop returns the shipped file (the next section
   but one). An enum declaration's member list compiles into its `Enum` export payload (`inventory/enum_exports.csv`,
   the section above); a `struct` declaration's modifier words compile into its `Struct` export's
   `StructFlags` dword and each member into its property record (`inventory/struct_exports.csv`, the
   section above), **178 of 178** and **854 of 854**, and a struct member set edit compiles since the end of
   this page; an enum
   or struct declaration's **name** compiles into its export record and reverses byte for byte (the rename
   section below); a function/event declaration's **modifier words** compile into its `FunctionFlags` dword
   and a `var`'s **`[n]`** into its record's `ArrayDim` (the section above: 9,683 of 9,683 and 11,416 of
   11,416), as is a struct member's `[n]` (854 of 854, `inventory/struct_exports.csv`), and a class's
   **`replication { }`** entries / `persistent` statement compile into the property bits and the function's
   `NetReliable` bit (152 classes, 5,247 of 5,247 pairs; a `Net` flip compiles from the entry's condition
   offset in the class's own `Script`, 204 of 204; a changed condition compiles since 2026-12-17, U67), and a
   declaration that carries modifier words is inside the gate's span (3,679 of 12,062 were not); a **signature** compiles for a state-nested declaration and for an `array<X>` -> `array<Y>` element
   type too, and the record set is edited both ways -- a parameter or return value added, cut and renumbered,
   and an `array<X>` <-> scalar change writes or drops the `Inner` record -- the three sections above.
2. ~~**A block for the seven contradicted classes**~~ (the state is named `no-block` now). **Settled -- they
   carry none.** `Engine.Armor`,
   `Engine.ArmorPickup`, `GamePlay.SP_Timer`, `IpDrv.ClientBeaconReceiver`, `IpDrv.MasterServerClient`,
   `StargateMenus.MultiplayerMapFileList` and `StargateVehicles.VehicleRemoteTurret` were the page's last data gap,
   read as "a type the grammar gets wrong". Scanning every offset of each payload finds no parse that names only
   declared properties, reaches a terminator and ends on the payload's last byte, while the same scan recovers 40
   of 40 control blocks at their located start -- so the five "contradicted" parses are coincidences of name indexes
   (`SP_Timer.bBlockPlayers` read as a `Byte`, `ClientBeaconReceiver.bAlwaysTick` as a `Class`) inside payloads that
   carry something other than a defaults stream, and two of the seven had no located start at all. The state is
   `no-block` in `inventory/defaults_no_block.csv`; a rebuild writes nothing there and readiness is 2,319 of 2,319.
3. **A bytecode comparator** (3.7) before any rebuild is *trusted*: matching source text is not matching
   compilation, and `ScriptText` has already been through the retail compiler. **Updated 2026-12-18:** the
   comparator exists (`tools/uscript-dis.py --compare`, `docs/BYTECODE.md`'s L2/L3 comparator); what it lacks
   is a rebuilt package to score (3.8 `[~]`).

## Not measured

* Whether the bytes the emitter writes for a construct the corpus never spells are what the compiler would write:
  `tools/uscript-constructs.py` records what the front end **answers** (13 named refusals, one emit, four
  declaration modifiers read as modifiers), and with no shipped body there is no byte to compare a new construct
  against.
* ~~Whether the shipped source compiles clean — `L1` stays `--` in `docs/STATUS.md`, not `0%`.~~ **The compile
  stage's own set is a row now** (2026-12-15): `classes whose bodies compile to the shipped bytes (L1)` reads
  **1,200 of 1,200** from `inventory/l1_ready.csv` — every class that carries a body. The row's source says what
  the number is: the emitter's reproduction, not a boot (`docs/L1_READINESS.md`); the `bootable rebuild (6.x)`
  row is the one still unmeasured.
* ~~Whether the classes that are ready would produce byte-identical bytecode.~~ **The text-only half is
  measured**: an edit that adds a comment and no statement leaves **11,671 of 11,689** bodies byte-identical, and
  the 18 that move are the bodies carrying an `assert`, whose operand the compiler writes from the text's position
  (`tools/uscript-invariance.py`, `make edit-invariance`, `docs/L1_READINESS.md`). A body whose *statements*
  differ is measured too: `inventory/uscript_boolflip.csv` flips every bool literal and scores **3,624
  differing bodies, all pure `0x27`/`0x28` swaps (0 mismatch)**; the two-package comparator is
  `tools/uscript-dis.py --compare` (`docs/BYTECODE.md`). What is still open is a construct the corpus never
  spells (`docs/UNKNOWNS.md` U52).
* ~~Whether the 317 one-tag blocks are *complete* for their classes.~~ **Measured, with two named rows.** The
  block's own extent cannot answer it (a parse that ends on the payload's last byte has no room *after* it, but a
  wrong start could have skipped a tag in front), so the same every-offset scan `tools/defaults-no-block.py` uses
  was run over all 317 payloads: at **315 of 317** no offset carries a parse that names only declared properties,
  reaches a terminator and ends on the payload's last byte other than the located one — there is nothing richer in
  the payload. The two exceptions are `StargateMenus.SelectPawnPanel` and `SelectTeamPanel`: each admits a
  **two-tag** parse two bytes *before* its located start, and its first tag is a `WinTop` of type **`Invalid`** —
  the type the value grammar cannot account for, which is what a parse of the record's own closing bytes looks
  like, not a property the block is missing. So the located one-tag block stands on both, and the pair is named
  here rather than folded into a "317 of 317". (The text is no oracle: `ScriptText` does not carry
  `defaultproperties` — 2 of 2,319 classes keep it.)
* ~~Whether a declaration that **takes arguments** can be *added*.~~ **Measured**: its parameter and return-value
  exports are records of their own (`inventory/property_record.csv`), `--add` builds them from the declaration, and
  **all twelve** sampled declarations drop and add back byte for byte (`inventory/package_children.csv`, the
  section above) — including one whose base is a class two levels up in another package and three that declare
  `local`s. The twelfth, `CoopPlayerPanel.Timer`, was a list index the relink read after the cascade had filtered
  the removed records out of `pkg.exports` (`owner_map`). **A name declared in two states is no longer a refusal
  shape**: `--refresh-pairs` now calls `header-run.py`'s `derive()` with the export's own state instead of carrying
  a candidate *index* into the new text, and the shape-list comparison that refused a changed candidate list is gone, so 1,984 rows over 603 names in 115 classes are placed from the text —
  1,983 by state and 1 by the scripted-beside-`ignores` separation, with **no shipped pair left** (the last four
  were an `#ifdefPS2` arm's native declaration whose phantom anchor landed in the next function's body;
  `compiler_text()` blanks inactive arms, and a bodyless declaration is not a scripted pair;
  `inventory/header_run_ties.csv`, `docs/L1_READINESS.md`) — and the 18 packages written on the shipped tree stay byte-identical, 12,360 of 12,360
  pairs exact, 0 refused. The same path on moved text: `--shift GUIPage` prepends a 17-byte comment, 24 pairs move
  by exactly that length, 0 by anything else, 0 refused (file 658,290 -> 658,307). `--add`'s own position check is unchanged (`len(spots) != 1` is still
  refused), so adding a *new* override of a name already spelled twice is not in this measurement; **2026-12-14: an
  existing state declaration of such a name does round-trip when the spec names its state**
  (`PACKAGE/CLASS.STATE.FUNCTION`, `make package-statedecl`, ten of ten); adding a *new* state declaration whose
  body the corpus does not carry is measured too (`inventory/package_newdecl.csv`: a state declaration, one
  overriding a class-level name, one taking arguments and a local, and four with emitter-compiled bodies, all
  add -> drop byte for byte) -- **2026-12-14: the body is the emitter's now** (`--compile-tree`; the four compiled
  bodies are `docs/COMPILE.md`'s section, `docs/UNKNOWNS.md` U54).
* Whether a package this project wrote is accepted by a loader at package scale: the boot history on
  `docs/L1_READINESS.md` is per-body, and the whole-package disc is the next experiment there.
* ~~**The `RepOffset` a Net function's 9-byte tail carries.**~~ **Measured** (`tools/uscript-repconditions.py`,
  `inventory/rep_conditions.csv`): `RepOffset` is the expanded offset of its entry's condition in the class's
  own `Script`; 204 base class-level Net functions carry their entry's offset, 26 class-level overrides and 112
  state-nested functions carry `0xffff` (accounting for all 342), and the writer compiles a `Net` flip when the
  condition list is unchanged. What was still open was compiling a **changed condition** into new class `Script`
  bytes -- **updated 2026-12-17:** it compiles from the emitter's class-script emission (section at the end of
  this page); an entry added or removed compiles since the section at the end of this page.
* ~~What a delegate default's two indices mean as a name.~~ **Measured and written**: the pair is `{class export,
  handler name}`, 39 of 42 class-level values bind the class itself (`inventory/delegate_defaults.csv`), 155 of 194
  subobject ones bind the subobject and 39 the container class, and the writer compiles an edited delegate from the
  handler's name. What is *not* measured is a delegate bound to another object, which this corpus does not carry.
* ~~Whether `Scale.SheerAxis` is a declared member the census dropped.~~ **It was the census**: the struct parser
  never read a member declared with its own inline enum, and `inventory/struct_members.csv` gains
  `scale.sheeraxis` and `materialpassitem.shaderoutputblending` (813 -> 815 rows).


## A replicated property's two-byte field is its condition start, and a `var` a `replication { }` entry names drops and adds (measured 2026-12-16)

A class-level property record carrying the Net flag `0x20` has a two-byte field between its Category index and
its type reference(s) (`property_tail()`), and `tools/uscript-repconditions.py` (`inventory/rep_conditions.csv`,
`--check` in `make ci`) reads it as the expanded start of the `if` condition of the `replication { }` entry
naming the property -- the same expanded offsets `RepOffset` uses (`docs/UNKNOWNS.md` U67). The census columns
`net_props` / `net_prop_agree` / `net_prop_differ` / `net_prop_unlocated` read **318** records over 56 classes:
**315 agree**, **0 differ**, and the **3 unlocated** are `Engine.Powerups`, whose class record the chain does not
place. **Updated 2026-12-17:** the chain places it and the census reads **318 agree, 0 differ, 0 unlocated** (section at the end of this page). On every agreeing row the property is named by one conditional entry.

The writer (`tools/uscript-package.py`, `docs/UNKNOWNS.md` U71):

* `--drop PACKAGE/CLASS.var:NAME` also cuts the name from the class's `replication { }` entries and the
  `persistent` list (`drop_replication_name`); the scan is of the lexer-masked, arm-filtered text, so a name
  behind `//` is not a list. An unconditional entry whose last name goes is cut whole with its line, and a sole
  name beside an `if` condition is refused by name -- cutting it would drop a condition from the class's `Script`;
* `--add ...var:NAME=DECL` writes the `0x20` bit and the field from the entry's condition start
  (`net_property_offset`); a name no single `if` entry resolves, or a class whose script is not located, is
  refused by name. The property-run placement now ends at the first non-property member (`Enum`, `Const`,
  `Struct`) after the run, so a `var` declared past every property goes in front of it instead of after it (the
  `ProgressTrigger` walk had reached an `Enum` front with no name and failed the relink).

Measured through `tools/build.sh --target hybrid --emit` (every stage PASS, manifest **17 identical + 1 expected
edit**, nothing boots):

| edit | result |
|---|---|
| `--edit StargateGame/GravCrane` (`var byte GravProbe;` added to the class and to the second `reliable if` entry) `--add StargateGame/GravCrane.var:GravProbe` | `StargateGame.u` 3,031,678 -> **3,031,759**, exports 13,425 -> **13,426**; `GravProbe` record 15 bytes, `PropertyFlags` 0x20, field **24** (`starts [0, 24]`), reference 0; 3,257 pairs exact / 0 differ |
| `--edit StargateGame/ProgressTrigger` (`var byte ProbeState;` added to the class and the second entry) `--add ...var:ProbeState` | `StargateGame.u` 3,031,678 -> **3,031,762**; `ProbeState` record 16 bytes, field **13** (`starts [0, 13]`), `Next` = the `Enum` export 4,570 and `ProgressLoopStartTime`'s `Next` = 13,426 (property run contiguous); 3,261 pairs exact / 0 differ |
| `--edit StargateGame/GravCraneConsole` (adds `PostBeginPlay` to the existing `reliable if` entry) | `StargateGame.u` 3,031,678 -> **3,031,695**; `PostBeginPlay` 255 -> **257** bytes, `FunctionFlags` 0x00020102 -> **0x000201c2** (`Net` 0x40 + `NetReliable` 0x80), `RepOffset` **0xffff** (it overrides an ancestor declaration); 3,258 pairs exact / 0 differ |
| `--drop Engine/Pawn.var:HitFxTicker` | export 11,373 cut, text 102,468 -> **102,419** characters, `Engine.u` 3,090,635 -> **3,090,554**, exports 17,980 -> **17,979**, 3,153 pairs exact / 0 differ |
| `--drop StargateGame/StargatePawn.var:LastIdleAnim` | export 11,291 cut, text 146,798 -> **146,759** characters, `StargateGame.u` 3,031,678 -> **3,031,609**, exports 13,425 -> **13,424**, 3,029 pairs exact / 0 differ |
| `--drop StargateGame/GravCraneConsole.var:Crane` | refused at `repack` (`RESULT FAIL`, 1 refused): ``the `replication { }` entry naming 'Crane' carries an `if` condition and no other name; dropping it would recompile the class's Script`` |
| `--drop StargateGame/GravCrane.var:bLifterActive` | refused: `a body operand still names the removed export 5849` (`ToggleGravBeam` reads it) |

**What it does not prove.** Nothing boots; a changed condition expression was refused by name (the class's
`Script` was not compiled here; **updated 2026-12-17:** it compiles, section at the end of this page); a `var`
whose `defaultproperties` block sets it and an inline `enum` `var` drop
now (section *A dropped declaration's own records*); an inline `struct` `var` now drops with its
`Struct` export's cascade (the section at the end of this page).


## A dropped declaration's own records: the defaults tag, the inline `Enum`, the delegate pair (measured 2026-12-16)

Three declarations the change loop could not drop are dropped now (`tools/build.sh --target hybrid --emit --drop`):

* **A `var` whose class `defaultproperties` block sets it.** Stage 4b compiles the class's block with the tag's
  line cut: `tools/build.sh` asks `tools/uscript-defaults.py --block-has` whether the merged block names the
  property and, when it does, appends a `Pkg.Class.Property=@DROP` edit (`apply_edit`'s drop branch cuts the
  line, plain or indexed, and refuses an absent one). The writer lifts the old refusal only when a defaults
  stream for that class is supplied (`--defaults-dir`), and after splicing it re-reads the block and fails if
  a tag still names the dropped property.
* **A `var` that declares an inline `enum`.** Its `Enum` export is a member of the class chain and the record's
  `ByteProperty` type reference names it, so the drop takes the export with the record: the drop adds the
  export its record references to the cascade, `uscript-enums.enum_edit_problem(old, new, allowed)` admits the
  var's own inline enum name, and another record that still names that export (a second declarator of a
  `var enum X { .. } A, B;`) refuses the drop by name.
* **A `delegate` declaration** (`--drop PKG/CLASS.delegate:NAME`). The compiler writes both a callable
  `Function` (with its parameter and return records) and the `__<Name>__Delegate` `DelegateProperty`; the drop
  cuts the declaration from the text (`drop_delegate_declaration`), takes both records and the function's
  children in one cascade, and the gate masks an allowed delegate declaration's span.

Two passes the drops needed: the class's member-chain relink handles a cascade that removes **two** members (a
`var` record and its `Enum`, or the `delegate`'s `Function` and holder) by taking the next surviving member for
every link that names a removed one, and the `--defaults-dir` splice locates the block as the payload's
**tail** when a drop moved the class record's length (the manifest `start` is the shipped offset).

Measured through `tools/build.sh --target hybrid --emit` (every stage PASS, manifest **17 identical + 1 expected
edit**, nothing boots):

| drop | result |
|---|---|
| `--drop Editor/BrushBuilder.var:ToolTip` | defaults stream 35 -> **15** bytes, `Editor.u` 457,514 -> **457,427** bytes |
| `--drop Engine/TexEnvMap.var:EnvMapType` (inline `enum ETexEnvMapType`) | `Engine.u` 3,090,635 -> **3,090,408**, exports 17,980 -> **17,978**, the `Enum` export and the cell gone (`ETexEnvMapType` exports 1 -> 0), block 9 -> **5** bytes |
| `--drop GUI/GUIComponent.delegate:OnArrival` | `GUI.u` 658,290 -> **658,085**, exports 3,682 -> **3,678**, class children 243 -> **241**, 799 functions |

A drop a body still reads is refused by name, as before: `--drop Editor/SheetBuilder.var:Axis` stops at the
emitter having no body for `SheetBuilder.Build`, `--drop UWindow/UWindowSmallOKButton.var:OKText` at `a body
operand still names the removed export 2167`, and `--drop GUI/GUIComponent.delegate:OnPreRender` at `a body
operand still names the removed export 1295`.

**What it does not prove.** Nothing boots; **updated 2026-12-16:** an inline `enum` `var` and a body-bearing
`delegate` are added back at the end of this page, and an inline `struct` `var` is added back there too; a
`var` added back with a default value also writes its tag since the end of this page (a `--default-edit`
after the `--add`); a middle removal from the name table compiles since the last section of `docs/COMPILE.md` (an appended tail name an `--edit` removal releases now pops).

## A standalone `enum` declaration drops, and its `Enum` export goes with it (measured 2026-12-16)

`--drop PACKAGE/CLASS.enum:NAME` removes a class text's standalone `enum NAME { ... };` declaration: the text
loses the block (`drop_enum_declaration`; an `enum` declared inline on a `var` line belongs to that record and
is refused here), the class's `Enum` export -- a member of the class chain, as the inline one is -- leaves the
table and the chain relinks and renumbers like a `var` drop, and `enum_edit_problem(old, new, allowed=...)`
admits the removal by name (`enum_spec`, the third spec prefix beside `var:` and `delegate:`). A record that
still names the export -- a `ByteProperty` whose type reference is the enum, or an export whose
class/outer/super is it -- keeps the declaration, refused by name. `tools/uscript-enums.py`'s `enum_spans` now
ends on the block's terminating `;`, so the gate's outside-a-body comparison does not read the leftover
semicolon as a changed token; `--tree-drop` cuts the same block out of the tree file, and `--check` drives
`enum_spec`, the cutter, the allowed removal and the refusal of an enum the drop does not name.

Measured through `tools/build.sh --target hybrid --emit --drop IpDrv/MasterServerUplink.enum:EServerToMaster`
(every stage PASS, manifest 17 identical + 1 expected edit, nothing boots):

| drop | result |
|---|---|
| `IpDrv/MasterServerUplink.enum:EServerToMaster` | export 430 cut, `IpDrv.u` 83,120 -> **82,932**, exports 534 -> **533**; text 4,301 -> **4,146** characters (-155, -10 lines); 166 export fields and 93 payload fronts renumbered, 1 property record's reference moved, 0 body operands, 0 defaults references; 77 pairs exact / 0 differ, 83 bodies emitted |

**What it does not prove.** Nothing boots; adding a standalone `enum` declaration compiles since the section below (a struct member set edit compiles
since the end of this page); a middle removal from the name table compiles since the last section of `docs/COMPILE.md`.


## A standalone `enum` declaration is added back with its `Enum` export (measured 2026-12-16)

`--add PACKAGE/CLASS.enum:NAME=DECLFILE` is the other half of the `enum` drop: the declaration file's
`enum NAME { ... };` block is inserted into the class text (`--tree-add` stage 3, `@OFFSET` in a round trip),
its `Enum` export is appended at the table's end (the class import for `Enum`, the record's flags word
`0x70004`, `Outer` the class export) and its payload `[0][0][Next][count][entry indices]` is written from the
declaration's entries, each entry an existing name-table index or appended at the end (`NAME_FLAGS`); the
chain links it at its declaration position among the class's enums (descending declaration order, the order
the corpus chains them; the first enum goes at the chain's tail). A name already exported as the class's
enum, an empty entry list and a non-identifier entry are refused by name. `--roundtrip` closes byte for byte
on three sampled enums (`IpDrv/MasterServerUplink.enum:EServerToMaster`, `EMasterToServer` and
`EHeartbeatType`: 83,120 -> 82,932/82,844/83,004 -> 83,120 and add->drop back to the dropped file), and
*(Corrected in the closing section: the prune-everywhere rule landed after that measurement, so the drop
now prunes the released enum name where it sits and the add appends it at the table's tail --
`EServerToMaster` measures 83,120 -> 82,909 -> 83,120 with 0 payloads differing and 121 of 445 name
rows moved; `--add ...enum:NAME` also raised `UnboundLocalError: name_index` and is fixed there.)*
`--check` drives the declaration-text inverse (`enum_declaration_text`) and the gate's allowance for the named
add (`enum_edit_problem` and `apply_enum_edits` subtract the run's `enum:` names from both the gone and added
sets).

Measured through `tools/build.sh --target hybrid --emit --add` (every stage PASS, manifest 17 identical + 1
expected edit, nothing boots): `--add IpDrv/MasterServerUplink.enum:EProbe=probe_enum.uc` (`enum EProbe { P_A,
P_B };`) gives `IpDrv.u` 83,120 -> **83,211** bytes, exports 534 -> **535**, names 445 -> **448**, text
4,301 -> 4,334 characters, 6 function pairs shifted by the inserted 33 characters.

## A `delegate` declaration is added back: the `Function` and its `DelegateProperty` holder (measured 2026-12-16)

`--add PACKAGE/CLASS.delegate:NAME=DECLFILE` writes the two class-chain records a `delegate` declaration owns:
a `Function` (front `[0][0][Next][0][Children][Name]`, pair `(line, offset of the ';')`, body `04 0b 47`,
`FunctionFlags` `0x120000`, `Super` 0 -- measured on all 65 bodyless delegates of the corpus's 80) with its
parameter and `ReturnValue` records in declaration order, and a `__<Name>__Delegate` `DelegateProperty` (flag
word `0x400000`, its type reference the Function's export number) in the property run at the declaration's
text position. The declaration is inserted into the class text (`--tree-add`; `@OFFSET` in a round trip); a
body-bearing declaration (15 of 80, flags `0x120002`) is added back from the emitter's body (see the section
at the end of this page); a duplicate delegate and an unresolvable type are refused by name. `--roundtrip` closes byte for byte on three sampled delegates
(`Engine/StreamPlaylist.delegate:OnPlaylistChanged` 3,090,635 -> 3,090,518 -> 3,090,635;
`GUI/GUIComponent.delegate:OnClick` 658,290 -> 658,107 -> 658,290; `OnDeActivate` 658,290 -> 658,132 ->
658,290), covering a zero-parameter, a return-value + parameter and a parameter-only signature. Measured
through `tools/build.sh --target hybrid --emit --add GUI/GUIComponent.delegate:OnProbe=probe_delegate.uc`
(`delegate bool OnProbe(int N);`, every stage PASS, manifest 17 identical + 1 expected edit): `GUI.u` 658,290
-> **658,498** bytes, exports 3,682 -> 3,686, 104 function pairs shifted.

**What neither section proves.** Nothing boots: the edited packages are the disc experiment's input (the
runtime stream owns it). **Updated 2026-12-16:** an inline `enum` `var` and a body-bearing `delegate` are
added back in the sections at the end of this page, and an inline `struct` `var` is added back there too; a
struct's member set compiles since the end of this page; a middle removal from the name table compiles since the last section of `docs/COMPILE.md` (an appended tail name an `--edit` removal releases now pops).

## The chain relink and the `Enum`/`Const`/`PointerProperty` fronts (corrected 2026-12-16)

Three defects in shared helpers were exposed by driving the new adds through `--roundtrip`:

* `survivor()` read `removed_next` after the drop had already filtered the cascade out of `pkg.exports` and
  popped its payloads, so every relinked predecessor was pointed at `0` instead of the removed record's own
  `Next` -- a middle drop truncated the class's member chain at the predecessor (seen on
  `IpDrv/TcpLink.var:SendFIFO`, whose round trip came back one byte short). `chain_successors()` reads each
  removed record's `Next` before the filter and all three drops (`var`, `delegate`, `enum`) use it.
* `renumber_after_removal`'s front pass treated only `PROPERTY_KINDS` as the three-value `[0][0][Next]` front
  and not `PointerProperty`, `Enum` or `Const` (all three carry the same front), so their `Next` links stayed
  in the pre-cut numbering; `relocate_records` had the same gap. Both now read the three-value front for those
  kinds too.
* `--add ...enum:NAME`/`--add ...delegate:NAME` are admitted through `--tree-add` at the class-body anchor;
  the `--compile-tree` branch no longer expects an emitter body for a non-`Function` declaration spec.

After the corrections the same round trips are byte-identical: `IpDrv/TcpLink.var:SendFIFO` 83,120 -> 83,029
-> 83,120, the three enums above, and the three delegates above.

## An inline `enum` `var` is added back with its `Enum` export (measured 2026-12-16)

`--add PACKAGE/CLASS.var:NAME=FILE` accepts a declaration that declares its `enum` inline (`var() enum E { ... }
X;`, the 56 inline-enum vars of the 18 packages). `add_enum_export` (shared with `--add ...enum:NAME`) appends
the class's `Enum` export and its `[0][0][Next][count][entry indices]` payload -- entries looked up
case-insensitively or appended with `NAME_FLAGS`, the chain link at the declaration position -- and the var's
`ByteProperty` record is then built with the type reference `type_reference` resolves to the new export. An
inline enum whose name the class already exports is refused by name. The enum edit gate admits the declaration
under the `var:NAME` spec (`uncompiled_edit_problem` and `apply_enum_edits` read the inline enum off the new
text when the `var` add names it). `--roundtrip` builds the var record and the `Enum` export in that order and
relocates both (`--at` takes the enum position first): `Engine/LevelInfo.var:LevelAction` 3,090,635 -> 3,090,426
-> 3,090,635, drop->add and add->drop byte-identical. Measured through `tools/build.sh --target hybrid --emit
--add Engine/LevelInfo.var:LevelProbe=decl_inline_enum.uc` (`var() enum ELevelProbe { LP_One, LP_Two }
LevelProbe;`, every stage PASS, manifest 17 identical + 1 expected edit): `Engine.u` 3,090,635 -> **3,090,814**
bytes (sha `9a54334485024c7d...`), 3,842 functions / 3,398 emitted / 444 relays, 3,811 pairs exact, 3 payloads
resized, 367 texts written / 1 changed, 31 pairs shifted by the declaration added at the class body's end. An
inline `struct` `var` is added back in the section at the end of this page; nothing boots.

## A body-bearing `delegate` declaration is added back (measured 2026-12-16)

The 15 body-bearing delegates of the 80 the corpus declares (`delegate bool OnKeyType(...) { return false; }`)
were refused by `--add`; they are written now. `delegate_signature` reads the signature from the declaration up
to its `{`, the body is the emitter's bytes for the same `(package, class, state, name)` key a `Function` add
reads (or `--body`), and the `Function` record's `FunctionFlags` is `0x120002` (Defined beside the bodyless
delegates' `0x120000`). The record pair's `TextPos` is the **first non-whitespace token after the `{`** -- for
`{}` the closing brace (`DialogStreamFinishDelegate` pair `(549, 20626)` beside brace 20,625), for
`{ return false; }` the `return` (`OnKeyType` `(314, 12659)` beside brace 12,655). `--roundtrip` closes byte for
byte: `Engine/PlayerController.delegate:DialogStreamFinishDelegate` 3,090,635 -> 3,090,458 -> 3,090,635;
`GUI/GUIComponent.delegate:OnKeyType` (non-empty body) 658,290 -> 658,015 -> 658,290; `GetHoverControl` (body
`return self;`) 658,290 -> 658,113 -> 658,290. A body the emitter's output does not carry and no `--body` gives
is still refused by name; nothing boots.

## A replicated `var` added back restores its replication name, and a two-record cascade tags its relinks

Dropping a replicated `var` cuts the name out of the class's `replication { }` entries and `persistent` list
(`drop_replication_name`); the round trip's add put the declaration back but not that name, so
`Engine/Actor.var:LightType` (a replicated inline-enum var, listed in an `unreliable if (...) Role,RemoteRole,
bNetOwner,LightType,bTearOff;` entry) failed the text comparison. `drop_replication_name` now returns the exact
slice each cut removed and its offset in the dropped text plus its original offset; the round trip's add
re-inserts the slices around the inserted declaration (`repl=` passed by `run_roundtrip`, the insertion offset
shifted when a replication cut sat above the declaration), and the `0x20` bit plus two-byte condition offset
then resolve from the repaired text. The var drop also tags each relinked predecessor's `link_keys` entry with
the removed member's `kind:name`, so an inline-enum `var`'s two records (`Enum:ELightType` and
`ByteProperty:LightType`) each recover their own chain slot instead of a text-position guess: `Actor`'s chain
is not ordered by text alone (`ELightType` is the class's chain tail). Measured: `Engine/Actor.var:LightType`
3,090,635 -> 3,090,320 -> 3,090,635, drop->add and add->drop byte-identical (`--roundtrip`). A `var` added
with a default writes its tag since the section *An added `var` with a default edit* above; a changed
`replication` condition expression compiles since the section at the end of this page; nothing boots.


## A named reference type and an `array<>` element type change compile (measured 2026-12-16)

A class `var` or struct member whose **type name** changes now compiles its property record through the same
measured rule: `tools/uscript-vars.py`'s `named_type_name` / `ref_type_edit` admit a named object/class/struct/
enum change (`Actor` -> `Pawn`, `class<A>` -> `class<B>`, a struct name, an enum name) and `array_element_type`
/ `array_type_edit` admit an `array<X>` element-type change; `tools/uscript-package.py`'s `rewrite_ref_type`
validates the shipped record against the old type's **kind**, **type word** and **reference list** before
moving the record's class, word and reference(s) to the new type (the metaclass-then-class pair for
`ClassProperty`, the enum reference for `ByteProperty`), and `array_inner_rewrite` validates and rewrites the
`Inner` record an `ArrayProperty` references (kind, type word, `ArrayDim` 1, references) before updating the
array's own type word. **Updated 2026-12-16:** a scalar <-> `array<>` change, a primitive <-> named change
and a `pointer` change compile too (the section below), and a delegate-type change compiles since 2026-12-17 (the
section at the end of this page);
the change loop requires the shipped record to follow the old declaration's rule rather than rewriting a
record the old type cannot explain. Both `apply_var_edits` and `apply_struct_edits` call the type rule, and
the gates (`var_edit_problem`, `tools/uscript-structs.py`'s `struct_edit_problem`) admit the same shapes.

Measured through `tools/build.sh --target hybrid --emit --edit` (every stage PASS, manifest **17 identical +
1 expected edit**, nothing boots):

| edit | result |
|---|---|
| `UWindow/UWindowRootWindow`: `var UWindowWindow FocusedWindow;` -> `UWindowDialogControl` | `UWindow.u` 652,275 -> **652,282**, 731 functions / 731 emitted, 698 pairs exact / 0 differ, `FocusedWindow` record ref 1 -> **38** (`UWindowDialogControl`), 1 resized payload |
| `IpDrv/TcpLink`: `var class<TcpLink> AcceptClass;` -> `class<UdpLink>` | `IpDrv.u` 83,120 -> **83,119**, 111 functions / 83 emitted / 28 relays, 96 pairs exact / 0 differ, `AcceptClass` refs `[-14, 114]` -> `[-14, 16]` (`UdpLink`), 1 resized payload |
| `IpDrv/TcpLink`: `var IpAddr RemoteAddr;` -> `tMasterServerEntry` | `IpDrv.u` 83,120 -> **83,133**, 111 / 83 / 28, 96 pairs exact / 0 differ, `RemoteAddr` record 14 -> **15** bytes and ref 1 -> **173** (`tMasterServerEntry`), 2 payloads resized |
| `IpDrv/MasterServerClient`: struct `QueryData`'s `var() EQueryType QueryType;` -> `ELinkMode` | `IpDrv.u` 83,120 -> **83,119**, 111 / 83 / 28, 103 pairs exact / 0 differ, enum ref 259 -> **245** (`ELinkMode`), 1 resized payload |
| `IpDrv/TcpLink`: `var const Array<byte> SendFIFO;` -> `Array<int>` | `IpDrv.u` 83,120 -> **83,118**, 111 / 83 / 28, 96 pairs exact / 0 differ, `SendFIFO` ref **322** (`Inner`), Inner record kind `ByteProperty` -> **`IntProperty`** (12 bytes, flags 0, no references), 2 payloads resized |

The read-back over each written `workdir/System/*.u` confirms the changed field carries the new type
reference and the same record class where the kind did not change (`ObjectProperty`, `ClassProperty`,
`StructProperty`, `ByteProperty`) or the new class where it did (`ByteProperty` -> `IntProperty` for the
`array<int>` `Inner`). `tools/uscript-package.py --check` drives the gate's admission of the named shapes
and its admission of the scalar <-> `array<>`, primitive <-> named and `pointer` changes below, of a
delegate-type change and of the delegate reference rule. **What this does not prove.** Nothing boots (the disc
experiment belongs to the runtime stream); a struct member set edit compiles since the end of this page and a
delegate-type change since 2026-12-17 (the section at the end of this page).


## An inline `struct` `var` adds back, and a `StructProperty` word is its closure (measured 2026-12-16)

`--add PACKAGE/CLASS.var:NAME=FILE` now accepts a `var` that declares its `struct` inline
(`var struct ProbeInfo { var int A; var string S; } ProbeStruct;`). The add writes the `Struct` export the
declaration compiles to -- its six-value front `[0][Super][Next][0][Children][FriendlyName]`, the
`StructFlags` word and 12 zero bytes -- one property record per declared member (outer the `Struct` export,
`Next` chained in declaration order, a `ClassProperty` child appended after its owner), links the `Struct`
export into the class chain by declaration position, appends the names it needs, and writes the `var` record
whose type reference is the new `Struct` export. A member whose type is another struct with no census row
takes the closure rule below.

`--roundtrip` closes byte for byte on both inline `struct` `var`s the corpus ships (drop->add and add->drop
identical): `IpDrv/ClientBeaconReceiver.var:Beacons` 83,120 -> 82,845 -> 83,120 and
`Engine/TestInfo.var:ST` 3,090,635 -> 3,090,353 -> 3,090,635. A probe add through `tools/build.sh --target
hybrid --emit --add UWindow/UWindowDialogControl.var:ProbeStruct=decl_probestruct.uc`
(`var struct ProbeInfo { var int A; var string S; } ProbeStruct;`) passes every stage with manifest
**17 identical + 1 expected edit**; `UWindow.u` 652,275 -> **652,506** bytes, the new `Struct` export and its
two member records appended with the `var` record. The drop cascade that an inline `enum` already used now
covers an inline `struct` `var` too: the `Struct` export and its member records leave with the `var`, and a
surviving record that still names them is refused by name.

The `StructProperty` type word is a rule: `0x400000` exactly when the struct's own or nested members declare
a `string` or an `array<...>`, 0 otherwise -- **1,006 of 1,006** class-level `StructProperty` records agree
(`tools/uscript-structs.py --type-words`, `inventory/struct_type_words.csv`, `make struct-type-words`,
`--check` in `make ci`, inline structs `BeaconInfo` and `STest` included). `tools/uscript-package.py`'s
`struct_type_word` is the function the census and the writer both read, and the writer consults it wherever
the function-owned census has no row: a `var` or member whose type is a struct, a named reference type change
to or from a struct, and the `Inner` record of an `array<X>` whose element is a struct. Measured:
`--add IpDrv/MasterServerClient.var:QueryProbe=decl_arrayquery.uc` (`var(Query) array<QueryData> QueryProbe;`)
passes every stage with manifest **17 identical + 1 expected edit**; `IpDrv.u` 83,120 -> **83,239** bytes,
exports 534 -> **536**, the `ArrayProperty` 15 bytes with its `Inner` reference 536 and the `Inner`
`StructProperty` 14 bytes carrying flags **0x400000** (`QueryData` declares `string Key` and `Value`).
`tools/uscript-package.py --check` drives the closure rule's synthetic cases (a string member, an `array<>`
member, a nested string, a primitive/name/class-only struct, a chain that terminates) and `element_spec` on
a struct with no census row.

**What this does not prove.** Nothing boots (the disc experiment belongs to the runtime stream); a struct member
set edit and a `var` added back with a default value now compile (the sections at the end of this page); a
middle removal from the name table compiles since the last section of this page.


## Every scalar type change compiles, and a scalar <-> `array<>` writes or drops its `Inner` (measured 2026-12-16)

`tools/uscript-vars.py` reads one scalar rule for a class `var` and a struct member: `simple_type_text`
(a primitive, `pointer` or a named object/class/struct/enum type, with the `enum`/`struct` keyword stripped;
an `array<...>`/`delegate<...>` is not scalar), `type_edit` (primitive <-> named/pointer, any mix) and
`scalar_array_edit` (a scalar <-> `array<X>` change, both directions). `tools/uscript-package.py`'s
`rewrite_record_type` dispatches all three shapes for `apply_var_edits` and `apply_struct_edits`:
`type_flags` keeps every flag bit outside the old declaration's modifier bits and the old type word and ORs in
the new ones (`type_word_checked` gives `0x2000` for `PointerProperty`, which `transient` also sets, and a
struct-typed `StructProperty` goes through `struct_type_word`); a scalar change resolves the new kind's class
(`property_class_import`), type word and reference list (`kind_ref_list`); a scalar -> `array<X>` change
appends the element's `Inner` record (`element_spec`, `property_payload`, `ArrayDim` 1), points the array's
tail at it and moves its kind to `ArrayProperty`; an `array<X>` -> scalar change validates the old `Inner`
record (kind, type word, `ArrayDim` 1, references), writes the scalar record and cuts the `Inner` through
`cut_export_records` (the middle-drop renumber; several cuts may run in one package, the end of this page).
The earlier
`rewrite_ref_type` helper is replaced by `rewrite_simple_type`; an `array<X>` element change still goes
through `array_inner_rewrite`; a delegate declaration type change compiles since the section at the end of this page (its `DelegateProperty` reference resolves through the owning class chain).

Measured through `tools/build.sh --target hybrid --emit --edit` (every stage PASS, manifest **17 identical +
1 expected edit**, nothing boots), with the written package read back:

| edit | written record | file |
|---|---|---|
| `IpDrv/ServerQueryClient`: `var bool bLANQuery;` -> `array<bool>` | export 474 `BoolProperty` flags `0x0` -> `ArrayProperty` flags `0x400000` refs `[535]`, new `Inner` 535 `BoolProperty` flags `0x0`; exports 534 -> **535** | 83,120 -> **83,157** |
| `IpDrv/TcpLink`: `var const Array<byte> SendFIFO;` -> `byte` | export 321 `ArrayProperty` flags `0x400002` (Inner 322 `ByteProperty` flags `0x0`) -> `ByteProperty` flags `0x2` refs `[0]`; `Inner` cut, exports 534 -> **533** | 83,120 -> **83,083** |
| `IpDrv/MasterServerLink`: `var native const pointer LinkPtr;` -> `int` | export 416 `PointerProperty` flags `0x3002` -> `IntProperty` flags `0x1002` | 83,120 -> **83,116** |
| `IpDrv/MasterServerUplink`: `var const int MatchID;` -> `TcpLink` | export 445 `IntProperty` flags `0x2` refs `[]` -> `ObjectProperty` flags `0x2` refs `[114]` | 83,120 -> **83,126** |
| `IpDrv/MasterServerClient` struct `QueryData`: `var() string Key;` -> `array<string>` | export 499 `StrProperty` flags `0x480001` -> `ArrayProperty` flags `0x480001` refs `[535]`, new `Inner` 535 `StrProperty` flags `0x400000`; exports 534 -> **535** | 83,120 -> **83,157** |
| `IpDrv/MasterServerClient` struct `QueryData`: `var() string Value;` -> `EQueryType` | export 500 `StrProperty` flags `0x480001` -> `ByteProperty` flags `0x80001` refs `[259]` | 83,120 -> **83,126** |
| `Editor/BrushBuilder`: `var array<int> VertexIndices;` -> `int` | export 309 `ArrayProperty` flags `0x480000` (Inner 308 `IntProperty`, `ArrayDims` 1) -> export 308 `IntProperty` flags `0x80000` after the `Inner` cut; exports 384 -> **383** | 457,514 -> **457,477** |
| `UWindow/UWindowBase` struct `HTMLStyle`: `var bool bCenter;` -> `Texture` | export 552 `BoolProperty` flags `0x80000` -> `ObjectProperty` flags `0x80000` refs `[-15]` (`Texture` import) | 652,275 -> **652,279** |

`tools/uscript-package.py --check` drives the new rules (primitive <-> named/pointer, both scalar <-> `array<>`
directions, a named -> array, `type_flags` on `0x2002`/`0x400002`, `type_word_checked` for `PointerProperty`,
`StrProperty` and an unknown struct, and a delegate refusal) and `tools/uscript-structs.py --check` admits the
same member shapes. **What this does not prove.** Nothing boots (the disc experiment belongs to the runtime
stream); a struct member set edit compiles since the end of this page and a delegate-type change since
2026-12-17 (the section at the end of this page); bit patterns outside the
declaration's own modifiers and type word are refused rather than guessed.




## An added `var` with a default edit compiles its tag (measured 2026-12-16)

`--add PACKAGE/CLASS.var:NAME` plus a `--default-edit` for the same property used to fail at stage 4b:
`defaults-streams FAIL`, `UWindow.UWindowDialogControl: refused undeclared`. Two things were missing: the
defaults compiler types every tag from the shipped inventory (`inventory/class_properties.csv`), which has no
row for a property the merged text has just gained, and the property's name is not in the shipped name table
yet -- the writer appends it at stage 6.

* `tools/uscript-defaults.py`'s `tree_var_meta` reads the merged tree text's class-level `var` declarations
  (`tools/uscript-vars.py`'s `parse_class_vars`) into the same `(kind, friendly_type)` pair the inventory
  carries (`U`-prefixed kind, the declaration's type text); `meta_for` falls back to it when the shipped
  inventory has no row for the property.
* `View.name` / `View.name_any` allocate a **pending** index for a property name the table lacks --
  `len(pkg.names) + k` for the k-th pending name in the run -- and record `(name, index)`; the run writes
  `pending.csv` beside `manifest.csv`.
* `tools/uscript-package.py` reads `pending.csv` (`pending_names`) and, after its own add path appended the
  names, checks `pending_problem`: the table at that index must spell the property, or the package is refused.

Measured through `tools/build.sh --target hybrid --emit --add UWindow/UWindowDialogControl.var:ProbeVal=FILE
--default-edit UWindow/UWindowDialogControl.ProbeVal=7` (every stage PASS, manifest **17 identical + 1 expected
edit**, 1 class stream written, 0 refused; `pending.csv` row `UWindowDialogControl,ProbeVal,1388`):
`UWindow.u` 652,275 -> **652,337** bytes. Read back from the written package: the defaults block carries a
`ProbeVal` tag of type `Int` (size 4, value 7) naming index **1388**, `pkg.names[1388] == "ProbeVal"`, and the
new record is export 3446 `IntProperty`, outer the class export, name index 1388. Without the change the same
command failed at `defaults-streams` with `refused undeclared`.

**What this does not prove.** Nothing boots. The pending index assumed the added property was the next name
the writer appends; that held for one class's properties and failed across two classes until `View.begin_class`
made the counter package-wide and `append_pending_names` made the writer's appends match it (the section at the
end of this page measures two classes and a non-scalar default; a struct type name the package's name table
lacks is written as an import row since the end of this page, and a new `name` default value and an array element
line for a new array property compile there).

## A struct member is added or removed by an `--edit` (measured 2026-12-16)

`tools/uscript-structs.py`'s `struct_edit_problem` admits a struct declaration whose **member set** changes
(an added member whose modifier word has no measured bit is refused, and a member that declares its own inline
`struct` is refused; an inline `enum` member compiles in the section at the end of this page), and
`tools/uscript-package.py`'s `apply_struct_edits` writes it:

* an **added** member is appended to the export table as a property record (the `add_struct_export` rule: the
  type word, the modifier bits and the `0x80000` member baseline bit, its `array<X>` `Inner` record beside
  it), its name and category appended to the name table when absent, and linked into the `Struct` export's
  `Children` chain at its declaration position (`link_member`);
* a **removed** member's record is cut with its `outer` descendants after the surviving chain is relinked
  past it (the `Struct` front's slot 4 and the surviving predecessor's `Next` re-pointed), through
  `cut_export_records`' middle-drop renumber.

Measured through `tools/build.sh --target hybrid --emit --edit` (every stage PASS, manifest **17 identical +
1 expected edit**, nothing boots):

| edit | result |
|---|---|
| `IpDrv/MasterServerClient` `struct QueryData`: add `var() int ProbeField;` | `IpDrv.u` 83,120 -> **83,190** bytes, exports 534 -> 535; new export 535 `IntProperty` 12 bytes outer `QueryData`, `QueryType`'s `Next` 0 -> 535 (its record 14 -> 15 bytes); chain `499 Key -> 500 Value -> 501 QueryType -> 535 ProbeField -> 0` |
| `IpDrv/MasterServerClient` `struct QueryData`: add `var(ProbeCat) array<int> ProbeArr;` | `IpDrv.u` 83,120 -> **83,247**, exports 534 -> 536; export 535 `ArrayProperty` flags `0x480001` (type word + member bit + category) referencing `Inner` 536 `IntProperty` 12 bytes; names 445 -> 447 (`ProbeArr`, `ProbeCat`) |
| `IpDrv/MasterServerClient` `struct QueryData`: remove `var() string Value;` | `IpDrv.u` 83,120 -> **83,069**, exports 534 -> 533; record 500 cut, `QueryType` 501 -> 500, chain `499 Key -> 500 QueryType -> 0`, 77 pairs exact / 0 differ |
| `IpDrv/ClientBeaconReceiver` inline `struct BeaconInfo`: add `var int ProbeTag;` | `IpDrv.u` 83,120 -> **83,184**, exports 534 -> 535 |

`tools/uscript-structs.py --check` drives the member-set edit (added and removed admitted, including an
inline-enum member; an unfitted added-member modifier refused; an inline-struct member compiles since
2026-12-17, section at the end of this page) and
`tools/uscript-package.py --check` moves its `struct member add` fixture to the admitted list and adds the
inline and unfitted refusals.

**What this does not prove.** Nothing boots. An added or removed member that declares an inline `enum` or
`struct` writes or cuts its export (the inline `struct` since the section at the end of this page); a removal
beside `--drop`/`--add` composes since the section at the end of this page; a member removal together with a
signature cut in one package compiles since the end of this page.

## Several removal cuts compile in one package (measured 2026-12-16)

`book["cut_used"]` (one removal cut per package) is now a count, `book["cuts"]`: `cut_export_records` and
`apply_signature_edits`' inline pass each renumber against the table as it stands, so a second cut's numbers
are the post-first-cut ones and `cur_to_shipped` has already been filtered to the survivors. A cut beside
`--drop`/`--add` composes since the section at the end of this page. Measured through `tools/build.sh --target hybrid
--emit --edit` with two classes of `AmbientCreatures`, each dropping a function parameter (every stage PASS,
manifest **17 identical + 1 expected edit**, 97 bodies emitted, nothing boots): `FishBase.AnimEnd(int
Channel)` -> `AnimEnd()` and `HerdAnimal.NotifyPhysicsVolumeChange(PhysicsVolume NewVolume)` ->
`NotifyPhysicsVolumeChange()` give `AmbientCreatures.u` 73,342 -> **73,249** bytes (3 payloads resized, 0
refused, 68 pairs exact / 0 differ, 7 state pairs exact). Before the change the same command failed at
`repack` with `FishBase.animend: another class in this package already removes a signature record; one
removal cut per package is compiled here`.

**What this does not prove.** Nothing boots; a second cut in the same package that is itself a struct member
removal now compiles in the section at the end of this page, and a cut beside `--drop`/`--add` composes there too.


## A pending name takes a package-wide index, across classes (measured 2026-12-16)

`tools/uscript-defaults.py` allocated a pending name at `len(pkg.names) + len(view.pending)`, but `sweep`
reset `view.pending = []` for every class. Two classes in one package therefore each got the next shipped
index: `UWindow/UWindowDialogControl.var:ProbeText` and `UWindow/UWindowBase.var:ProbeTwo` both wrote
`pending.csv` index **1388** and the writer appended `ProbeText` at 1388, so stage 6 refused with `ProbeTwo:
the compiled defaults stream names the added property 'ProbeTwo' at name index 1388, the written table carries
'ProbeText' there`. `View.begin_class()` now keeps the package-wide counter (only the class's own
`pending_ok` resets), and `sweep` records the rows a class added from the counter's `pending_start`. On the
writer side `append_pending_names()` appends the `pending.csv` rows at their recorded indices, in index order,
before any other edit can append a name ahead of them, so the add path finds each name already at its slot;
`pending_problem` still checks the final table.

Measured through `tools/build.sh --target hybrid --emit` with the two adds and defaults (`ProbeText="Hi"`,
`ProbeTwo=22`) on `UWindow`: every stage PASS, manifest **17 identical + 1 expected edit**, `pending.csv`
rows `ProbeText,1388` and `ProbeTwo,1389`, `UWindow.u` 652,275 -> **652,422** bytes (2 classes' defaults
streams resized, 6 payloads changed length, 21 pairs shifted), nothing boots. Before the change the same run
failed at `repack` with the 1388 refusal above. Two pending names in one class already worked (`ProbeFlag`
1388, `ProbeRatio` 1389: 652,275 -> 652,419).

## A non-scalar default compiles for an added `var` (measured 2026-12-16)

`--add PACKAGE/CLASS.var:NAME=FILE` plus `--default-edit PACKAGE/CLASS.NAME=VALUE` now builds every
non-scalar value shape the shipped encoder reads, not only a scalar int. Each run goes through
`tools/build.sh --target hybrid --emit` with every stage PASS, manifest **17 identical + 1 expected edit**,
nothing boots; the written package re-read cleanly:

| added `var` and default | package | result |
|---|---|---|
| `var() string ProbeText;` `ProbeText="Hello World"` | `UWindow/UWindowDialogControl` | 652,275 -> **652,362**, pending `ProbeText,1388` |
| `var bool ProbeFlag;` + `var float ProbeRatio;` `True`, `1.5` | `UWindow/UWindowDialogControl` | 652,275 -> **652,419**, pending 1388/1389 |
| `var Vector ProbeVec;` `(X=1.0,Y=2.0,Z=3.0)` | `UWindow/UWindowDialogControl` | 652,275 -> **652,590** (with the next three) |
| `var name ProbeName;` `UWindowWindow` | `UWindow/UWindowDialogControl` | existing name; pending `ProbeName,1389` |
| `var UWindowWindow ProbeRef;` `None` | `UWindow/UWindowDialogControl` | object reference 0 |
| `var class<UWindowWindow> ProbeCls;` `class'UWindowWindow'` | `UWindow/UWindowDialogControl` | class reference resolves in-package |
| `var Range ProbeRange;` `(Min=1.0,Max=2.0)` | `StargateGame/GravCrane` | 3,031,678 -> **3,031,766**, tagged struct block |
| `var EScriptFollow ProbeEnum;` `2` | `StargateGame/GravCrane` | 3,031,678 -> **3,031,760**, pending `ProbeEnum,8029` |

The boundaries measured in the same runs and closed in the sections at the end of this page: a `name` default
the package's name table does not hold now takes a pending index beside the added property's name
(`ProbeNewName` / `ProbeFreshName` 1388/1389), and an array element line for a new array property inserts its
first element at the declaration rank (`ProbeArr(0)=3`). A non-atomic struct whose type name the package has
never spelled (`var Range` in `UWindow`) and a package without an `ArrayProperty` import (`UWindow`) compile
since the section at the end of this page: the writer appends the import row.

## A struct member removal and a signature cut compile in one package (measured 2026-12-16)

In one `tools/build.sh --target hybrid --emit --edit` run on `IpDrv`, `MasterServerClient` loses the struct
member `QueryData.Value` (`var() string Value;` cut) and `BufferedTCPLink.GotMatch(int MatchData)` becomes
`GotMatch()` with its two call sites in `DoBufferQueueIO` edited to `GotMatch();` (the emitter refuses a call
arities mismatch as a missing callee). Every stage PASS, manifest **17 identical + 1 expected edit**, nothing
boots: `IpDrv.u` 83,120 -> **82,998** bytes, 2 records cut (`MatchData`, `Value`), 83 bodies emitted / 28
carried, 4 payloads resized, 65 pairs exact / 18 shifted. Two failures on the way were real: the edited body of
`DoBufferQueueIO` changes its reference operand count, and `verify_ref_identity` compared it with the shipped
body (`bufferedtcplink.dobufferqueueio: 41 reference operand(s), was 43`). `rebuild_package` now records every
function whose emitted body differs from the shipped bytes (`st["body_edited_funcs"]`) and `verify_ref_identity`
skips those alongside the signature-edited functions, while an unchanged body still has every operand checked.
A cut beside `--drop`/`--add` composes since the section at the end of this page.


## A new `name` default takes a pending index and compiles (measured 2026-12-17)

A `--default-edit` whose value is a `name` the package's name table lacks used to refuse `no-such-name`: only
property names got pending indices. `tools/uscript-defaults.py` now adds the explicit edit's identifier-shaped
value (unquoted) to `view.pending_ok` when the table does not hold it, so the `Name` scalar branch's
`view.name()` allocates the next package-wide index beside the added property's name and records the row in
`pending.csv`; the writer appends both rows in index order (`append_pending_names`) before the add path and
`pending_problem` still verifies the final table.

Measured through `tools/build.sh --target hybrid --emit --add UWindow/UWindowDialogControl.var:ProbeNewName=FILE
--default-edit UWindow/UWindowDialogControl.ProbeNewName=ProbeFreshName` (every stage PASS, manifest **17
identical + 1 expected edit**, nothing boots): `pending.csv` rows `ProbeNewName,1388` and
`ProbeFreshName,1389`, `UWindow.u` 652,275 -> **652,371** bytes, the class's defaults stream 9 -> 14 bytes.
Read back from the written package: `pkg.names[1388] == "ProbeNewName"`, `pkg.names[1389] == "ProbeFreshName"`,
and the compiled block carries the tag `ProbeNewName` of type `Name` size 2 whose value index is 1389 beside
the shipped `TextColor` tag. A `name` value the run does not name in an edit is still refused; a struct type
name the package never spells compiles since the section at the end of this page.

## An array element line is added for a new array property (measured 2026-12-17)

`apply_edit` refused every indexed edit whose index the block did not carry (`edit-index-absent`), including a
newly added `array<T>` property with no line in the block at all. It now tracks whether the block spells the
property: a missing index on a property the block already names still refuses, while a property with no line
gets its first element (`PROPERTY(0)=VALUE`) inserted at its declaration rank.

Measured through `tools/build.sh --target hybrid --emit --add IpDrv/MasterServerUplink.var:ProbeArr=FILE
--default-edit 'IpDrv/MasterServerUplink.ProbeArr(0)=3'` (every stage PASS, manifest **17 identical + 1 expected
edit**, nothing boots): `IpDrv.u` 83,120 -> **83,229** bytes, exports 534 -> **536**, names 445 -> 446; export
535 `ArrayProperty` outer the class with reference `[536]`, export 536 `Inner` `IntProperty`; the defaults
stream 211 -> **220** bytes, its new tag property index 445 is an `Array` of size 5: count 1, element `3`
(`7d 06 59 05 01 03 00 00 00 00`). Still refused: an index absent from a block that already spells that
property and a plain edit of an indexed-only block (a package with no `ArrayProperty` import compiles since
the section at the end of this page).

## A struct member's inline `enum` is exported with the member (measured 2026-12-17)

A member declaration with its own inline `enum` (`var() enum EProbeMode { PM_A, PM_B } ProbeMode;`) used to be
refused by the member-set gate: the `Enum` is an export of its own. `tools/uscript-package.py`'s
`apply_struct_edits` now writes it: a member added with an inline `enum` appends an `Enum` export (outer the
`Struct` export, linked into the struct's `Children` chain as predecessor -> enum -> member, payload
`[0][0][Next][count]` with entries resolved case-insensitively) and the member's `ByteProperty` references that
export; a member removed with an inline `enum` takes its `Enum` export into the same cut/renumber cascade.
`tools/uscript-structs.py`'s gate and the enum gate allow the inline-enum member add/remove, matching the
inline enum name by the struct parse; an inline `struct` member compiles since 2026-12-17 (section at the
end of this page).

Measured through `tools/build.sh --target hybrid --emit --edit` (every stage PASS, manifest **17 identical + 1
expected edit**, nothing boots):

| edit | result |
|---|---|
| `IpDrv/MasterServerClient` struct `QueryData`: add `var() enum EProbeMode { PM_A, PM_B } ProbeMode;` | `IpDrv.u` 83,120 -> **83,281** bytes, exports 534 -> **536**, names 445 -> 449; export 535 `Enum EProbeMode` outer `QueryData`, export 536 `ByteProperty ProbeMode` referencing 535; chain `Key -> Value -> QueryType -> EProbeMode -> ProbeMode -> 0`; enum payload `00 00 58 08 02 7d 06 7e 06` (`Next` 536, count 2, entries 445/446) |
| `Core/Object` struct `Scale`: remove `var() config enum ESheerAxis { ... } SheerAxis;` | `Core.u` 79,165 -> **78,957** bytes, exports 906 -> **904** (`ESheerAxis` and `SheerAxis` cut), names 472 unchanged, chain `Scale -> SheerRate -> 0`, 16 pairs shifted by the text length, 4 payloads resized |

`tools/uscript-structs.py --check` admits an inline-enum member add/remove and refuses an inline-`struct`
member; `tools/uscript-package.py --check` moves the inline-enum member add fixture to the admitted list.
Nothing boots.

## A standalone `struct` declaration drops and adds with its member records (measured 2026-12-17)

`tools/uscript-package.py --drop PACKAGE/CLASS.struct:NAME` removes a class text's standalone
`struct NAME { ... };` declaration and its `Struct` export, and `--add PACKAGE/CLASS.struct:NAME=FILE`
writes one from its declaration text. A `Struct` export is a member of the class's member chain whose
members are property records of its own (`outer` the `Struct` export, and an `array<X>` member's `Inner`
record below it), so the drop takes the whole outer cascade through the middle-drop renumber and relinks the
class chain; a record that still names the struct (`class`, `outer`, `super` or a property tail's type
reference) keeps it, refused by name. The text half is `drop_struct_declaration` / `struct_declaration_text`
(the `enum` rule: the block through its `}` plus the terminating `;` and line endings; a `struct` declared
inline on a `var` is refused -- drop the `var` instead). The add is `add_struct_export`, which builds the
`Struct` export's six-value front `[0][Super][Next][0][Children][FriendlyName]`, the `StructFlags` dword and
12 zero bytes, each member's property record (and `Inner`), and links it into the class chain by declaration
position.

Measured through `tools/build.sh --target hybrid --emit` (every stage PASS, manifest **17 identical + 1
expected edit**, nothing boots):

| edit | result |
|---|---|
| `--drop Core/Object.struct:ObjectArray` (`var() array<object> Objects;`) | `Core.u` 79,165 -> **79,009** bytes, exports 906 -> 903, cascade 2 records (`ArrayProperty objects` + `Inner objects`), text -56 characters / -4 lines, 16 pairs shifted by exactly the length |
| `--add Core/Object.struct:ProbeStruct=b_decl_probestruct.uc` (`var() int A; var() float B;`) | `Core.u` 79,165 -> **79,342** bytes, exports 906 -> 909, names 472 -> 473; export 907 `Struct ProbeStruct` outer 3, 908 `IntProperty A` outer 907, 909 `FloatProperty B` outer 907; class chain position 212 of 250, its `Children` chain reads `A -> B -> 0` |

`--roundtrip` closes byte for byte in both directions for two shapes:
`Core/Object.struct:BoundingVolume` (`extends Box`, one member) 79,165 -> 79,029 -> 79,165 and
`Core/Object.struct:ObjectArray` (`array<object>`) 79,165 -> 79,009 -> 79,165 (drop->add == shipped,
add->drop == dropped). `Core/Object.struct:InterpCurve` is refused by name because three `StructProperty`
records name it as their type.

The gate admits a struct declaration's set change only when the run names it (`struct:NAME` on
`--add`/`--drop`, or the inline-`var` struct name on a `var:NAME` drop): `uncompiled_edit_problem` maps
`struct_spec` into `allow_structs` and `struct_edit_problem` pops the allowed added/removed declarations;
`--tree-drop`/`--tree-add` dispatch `struct:`; `struct_spans` now includes the terminating `;` (the rule
`enum_spans` carries) so the outside-a-body comparison does not see the leftover semicolon. The drop
read-back's `absent` check now looks for a `Struct`/`Enum` export under the class for `struct:`/`enum:`
specs instead of a `Function` named with the qualified spec. Refused by name: a struct member declaring an
inline `struct`, a struct type name the package never spells, a struct another record still names, and a
`struct:NAME` spec naming an inline-`var` struct. Nothing boots.


## A signature cut composes with `--drop`/`--add`, and two drops compile in one package (measured 2026-12-17)

`book["allow_cut"]` is gone and `note_drop_cascade` records each drop's cascade in shipped numbering through
`book["cur_to_shipped"]` (the same map the signature cut filters), so a removal cut and a declaration drop or add
compose in one package, and the drop loop rebuilds the `kinds`/`names` maps per spec so a second drop reads the
table as the first left it. Measured through `tools/build.sh --target hybrid --emit` (every stage PASS, manifest
**17 identical + 1 expected edit**, nothing boots):

| run | result |
|---|---|
| `--edit IpDrv/BufferedTCPLink=FILE` (`GotMatch(int MatchData)` -> `GotMatch()` with both `GotMatch(WaitMatchData);` call sites cut to `GotMatch();`) `--drop IpDrv/TcpLink.var:SendFIFO` | `IpDrv.u` 83,120 -> **82,957** bytes, exports 534 -> **531** (the array property and its `Inner`, plus `MatchData` export 380), 65 pairs exact / 0 differ, 0 refused |
| the same `--edit` with `--add IpDrv/UdpGamespyQuery.var:ProbeCut=FILE` (`var int ProbeCut;`) | `IpDrv.u` 83,120 -> **83,111** bytes, 5 texts, 65 pairs exact / 0 differ, 0 refused |
| `--drop IpDrv/TcpLink.var:SendFIFO --drop IpDrv/MasterServerUplink.enum:EServerToMaster` | `IpDrv.u` 83,120 -> **82,841** bytes, exports 534 -> **531**, 71 pairs exact / 0 differ, 2 declarations dropped |

Before the change the first run refused (`531 records read back, 532 survived the drop`, because the drop
overwrote the signature cut's `dropped_set`), the third refused `MasterServerUplink carries no `Enum` export` (a
stale `kinds` map from the first drop's renumber), and an unmapped second drop disagrees with `verify_identity` at
record 426. A dropped property whose class defaults block names it still needs the `@DROP` defaults stream,
unchanged.

**What it does not prove.** Nothing boots; the edited packages are the disc experiment's input. A middle removal from the name table compiles since the last section of this page (an appended tail name an `--edit` removal releases now pops); a changed replication condition, an inline-`struct` member and a
delegate-type change compile since later on 2026-12-17 (sections at the end of this page).

## A missing record-class import and a cross-package struct type are written as import rows (measured 2026-12-17)

`ensure_import` appends one import row at the table's end (existing negative indices unchanged) and `ensure_name`
appends a name it needs; `record_class` is `property_class_import` with that fallback. The row shapes are measured:
a record class is `{class_package: Core, class: Class, outer: <the Core Package import>, name: <kind>}`
(`ArrayProperty` at -31 in `IpDrv`, a `Class` in Core, outer its Core Package import -1) and a struct the package
never named is `{class_package: <owner package>, class: Struct, outer: <the owner class import>, name: <struct>}`
from `inventory/struct_exports.csv` (`Range` -> Core, object class `Object`: `Engine.u` -28 outer -3, `GUI.u` -25
outer -9, `StargateContent.u` -312 outer -6). `property_kind` reads the same census so a corpus struct name the
package never spelled is a `StructProperty`, and `struct_owners` gives `type_reference` the row to append.
`tools/uscript-defaults.py` lets the struct's own name take a pending index beside the added property's name in
`pending.csv` when the struct is in `ctx["structs"]`.

Measured through `tools/build.sh --target hybrid --emit` (every stage PASS, manifest **17 identical + 1 expected
edit**, nothing boots):

| run | result |
|---|---|
| `--add UWindow/UWindowDialogControl.var:ProbeArrWin=FILE` (`var() array<int> ProbeArrWin;`) | `UWindow.u` 652,275 -> **652,412** bytes, imports 97 -> **98** (import -98 `ArrayProperty` Class Core outer -1), names 1,388 -> **1,390**, exports 3,446 -> **3,448** (export 3,447 `ArrayProperty` outer the class referencing `Inner` 3,448 `IntProperty`), 715 pairs exact / 0 differ |
| `--add UWindow/UWindowDialogControl.var:ProbeRange=FILE` (`var() Range ProbeRange;`) `--default-edit UWindow/UWindowDialogControl.ProbeRange=(Min=1.0,Max=2.0)` | `UWindow.u` 652,275 -> **652,389** bytes, imports 97 -> **98** (-98 `Range` Struct Core outer -9 the `Object` class import), names -> **1,390** (`ProbeRange` 1,388, `Range` 1,389), exports -> **3,447** (export 3,447 `StructProperty ProbeRange` referencing -98, 15 bytes), the class's defaults stream 1 class resized (0 scalar blocks, 1 struct block), 715 pairs exact / 0 differ |

Both the `Range` build and the cut-plus-drop build write the same sha256 on a second independent run
(`dea9b3df5ae4c90eb51c13c937e7291235b64bb3f450c264a579b5925f486974` and
`ca08639193851296c1a09f25d6f147446a789eca8bb3242a0d0a9b89e2b5c6f3`).

**What it does not prove.** Nothing boots; the edited packages are the disc experiment's input.


## A replication condition compiles into the class's own `Script` (measured 2026-12-17)

The class `Script` described above is now **compiled** as well as read, and the writer splices a changed
condition into it. `tools/uscript-emit.py`'s `class_conditions` reads the `if (...)` token lists of a class
text's `replication { }` entries and `emit_class_script` emits each with the same `emit_expr(cond, "bool",
env)` an `if` statement's condition uses: a short-circuit `Skip` word is measured from its right operand's own
start, so a condition is position-independent and the conditions concatenate before the `0x47` marker. The
third code region beside the 11,689 `Function` bodies and the 553 State scripts has its own artifact,
`inventory/class_script_emit.csv` (`--check` in `make ci`):

| measure | answer |
|---|---|
| classes with a conditional `replication { }` entry | **63** (156 conditions) |
| compiled `Script` byte-identical to the shipped one (and the declared size equal) | **62** of 62 located |
| unlocated | **1** -- `Engine.Powerups`, the class `inventory/class_record_chain.csv` places no `Script` for (the same row `inventory/rep_conditions.csv` records) |

`tools/uscript-package.py` reads that artifact (`emit_class_scripts`, `--emit-dir`) and, when an `--edit`
changes a condition **expression** at an unchanged count of entries, writes the Class payload's `Script`:
`start = prefix_end + store_head - 42 - script_store` (`inventory/class_record_chain.csv`), the declared
expanded size is the dword at `start - 4`, and the stored stream carries no length field (it ends on the
`0x47` marker) -- so the stream replaces the stored bytes and the dword is rewritten. Every Net `Function`'s
`RepOffset` and every `0x20` property record's two-byte condition field that equalled an entry's old expanded
start moves to the compiled start of the same entry.

Measured through `tools/build.sh --target hybrid --emit --edit` (every stage PASS, manifest **17 identical +
1 expected edit**, nothing boots):

| edit | result |
|---|---|
| `StargateGame/GameObject`: `Role == ROLE_Authority` -> `Role != ROLE_Authority` | `StargateGame.u` 3,031,678 -> **3,031,678** (the file size is unchanged); the Script's first token `9a` -> **`9b`** (`9a 39 3a 01 d5 01 39 3a 24 04 16 47` -> `9b 39 3a 01 d5 01 39 3a 24 04 16 47`), declared size 14 -> 14 |
| `Engine/Actor`: the fourth condition gains `&& bNetDirty` (a longer expression) | `Engine.u` 3,090,635 -> **3,090,657**; Actor payload 2,649 -> **2,658**, declared script size 1,652 -> **1,663**, stored 1,374 -> **1,383**; the 22 condition starts move from index 4 on by +11 (`580` -> **591**, ..., `1,645` -> **1,656**); `DemoPlaySound`'s `RepOffset` **1,645 -> 1,656**; **49 of 56** `0x20` property fields move by +11 |

`tools/uscript-emit.py --check` drives `class_conditions` and `emit_class_script` on synthetic input and
validates the committed artifact's census and its identical rows' bytes; `tools/uscript-package.py --check`
drives `emit_class_scripts` and the gate's admission of a changed condition with `script_ok` (and its refusal
without).

**What it does not prove.** Nothing boots. An entry **added or removed** compiles since the section at the
end of this page (the `Script` is written at a changed count from `align_conditions`' pairing), and the class
flags dword beside the Script is written only for a class declaration modifier word that changed (the section
at the end of this page). On the shipped tree the emitted stream equals the shipped one
on all 62 located classes -- the identity is the control that the bytes are compiled, not copied.


## A struct member's inline `struct` is exported with the member (measured 2026-12-17)

A member declaration that carries its own `struct` block (`var() struct ProbeInner { var int A; ... }
ProbeField;`) used to be refused by the member-set gate: the inner `Struct` is an export of its own, with its
own member records. `tools/uscript-package.py`'s `apply_struct_edits` now builds it:

* an **added** member's inline `struct` appends a `Struct` export (outer = the enclosing `Struct` export,
  a member of its `Children` chain like an inline `enum`; front `[0][Super][Next][0][Children][FriendlyName]`
  + the `StructFlags` dword + 12 zero bytes) and its declared members as property records whose `outer` is
  that export, linked as predecessor -> struct -> member; the member's `StructProperty` record refers to the
  struct export and its type word is the closure rule (`struct_type_word` over the edited text);
* a **removed** member's inline `struct` export and its member records go into the same cut/renumber cascade
  as the member (`member_chain` of the inner export).

`tools/uscript-structs.py`'s `struct_edit_problem` admits the inline-struct member on add and remove (the
parser also lists the inner `struct` as a top-level declaration; `_drop_inline_structs` drops it from the
declaration-set comparison so the edit is the member's, not a struct declaration's).

Measured through `tools/build.sh --target hybrid --emit --edit` (every stage PASS, manifest **17 identical +
1 expected edit**, nothing boots):

| edit | result |
|---|---|
| `IpDrv/MasterServerClient` struct `QueryData`: add `var() struct ProbeInner { var int A; var() float B; } ProbeField;` | `IpDrv.u` 83,120 -> **83,370** bytes, exports 534 -> **538**, names 445 -> **448**; chain `Key -> Value -> QueryType -> ProbeInner` (535) `-> ProbeField` (538) `-> 0`; `ProbeInner`'s own chain `A` (536) `-> B` (537), `Children` 536; the struct payload `00 00 5a 08 00 58 08 <name> 00000000` + 12 zero bytes; `ProbeField`'s `StructProperty` reference **535** |
| removing that member from the written package (the built `IpDrv.u` as the dump's base) | `IpDrv.u` 83,370 -> **83,162**, exports 538 -> **534**, chain `Key -> Value -> QueryType -> 0`; the removed names stay in the name table (445 -> 448), so the file is 42 bytes above the shipped one -- the middle name-table removal, still refused then; the closing section of this page removes it and gives back the shipped file byte for byte then; the closing section of this page removes it and gives back the shipped file byte for byte |

`tools/uscript-structs.py --check` and `tools/uscript-package.py --check` drive the inline-struct member add
and remove; `--check` still refuses an unfitted member modifier; a delegate member and a nested inline
`struct` member compile since the section at the end of this page (the nested `struct` with each of its own
members on its own line, and written on one line too since the last section of this page).

**What it does not prove.** Nothing boots. A member of the inner struct that is itself an `array<>`, a nested
inline `struct` or a `delegate<X>` compiles since the section at the end of this page; the
round-trip does not pop the appended names (the name table is left with unreferenced entries).


## A replication condition entry is added or removed into the class `Script` (measured 2026-12-17)

`tools/uscript-replication.py`'s `align_conditions` pairs the old and new conditional entries by the names
they list (a name is carried by one entry; a name in two entries of one text is refused by name), so a
surviving entry keeps its identity across an added or removed one. `tools/uscript-package.py`'s
`apply_class_script_edits` moves each surviving entry's `RepOffset` and `0x20` property field to its compiled
start from the emitter's `class_script_emit.csv` row, and the Net-flip path reads those compiled starts too;
an entry added or removed used to be refused (`the edit changes the number of replication conditions`).
`apply_replication_edits` now writes the whole `0x20` record tail -- the two-byte condition field inserted
or dropped with the bit and set to `net_property_offset`'s start of the new entry (`inventory/rep_conditions.csv`'s
rule) -- where it used to flip the bit alone.

Measured through `tools/build.sh --target hybrid --emit --edit` (every stage PASS, manifest **17 identical +
1 expected edit**, nothing boots):

| edit | result |
|---|---|
| `Engine/Weapon`: a new first entry `reliable if( bNetOwner ) FireSoundCount;` | `Engine.u` 3,090,635 -> **3,090,689**, class payload 2,865 -> 2,869, stored `Script` 49 -> **53** bytes (wide 62 -> 68; starts `0+6+41+54`), `FireSoundCount` flags 0x0 -> **0x20** payload 13 -> 15 field **0**, `AmmoType`/`Affector`/`ReloadCount` fields 0 -> **6** |
| `Engine/Weapon`: the first entry (`AmmoType, Affector, ReloadCount;`) removed | 3,090,635 -> **3,090,497**, stored `Script` 49 -> **21** (starts `0+13`), the three records lose `0x20` and their two-byte field (flags 0x90020 -> **0x90000**, 16 -> 14 / 18 -> 16 / 16 -> 14) |
| `Engine/Weapon`: `FireSoundCount` added to the existing first entry (no condition change) | 3,090,635 -> **3,090,653**, class payload unchanged 2,865, `Script` unchanged; `FireSoundCount` flags 0x0 -> **0x20** 13 -> 15 field **0** |
| `StargateGame/GravCrane`: the second entry (`ServerGravMoveUp, ServerGravMoveDown, ServerGravMoveRight, ServerGravMoveLeft;`) removed | `StargateGame.u` 3,031,678 -> **3,031,515**, stored `Script` 41 -> **21** bytes (wide 49 -> 25, one condition at 0); the four functions lose the Net pair (flags 0x200c2 -> **0x20002**) and `RepOffset` **24** (payload 138 -> 136 bytes) |

`uscript-replication.py --check` drives `align_conditions` on synthetic added/removed/duplicate entries;
`uscript-package.py --check` drives the script-ok gate on an added condition entry and `apply_replication_edits`
on synthetic payloads (field inserted, moved, dropped). **What it does not prove.** Nothing boots; the class
flags dword beside the `Script` is left as shipped for a replication edit and written for a class declaration
modifier word edit (the section at the end of this page), and a middle removal from the name table compiles since the last section of `docs/COMPILE.md` (an appended tail name an `--edit` removal releases now pops).


## A struct member's inline struct member that is an `array<>` is exported with its `Inner` record (measured 2026-12-17)

`tools/uscript-package.py`'s added-member inline-struct builder (`apply_struct_edits`) now builds an
`array<X>` member of that inner struct: the member is an `ArrayProperty` whose tail references its own
`Inner` record (the element kind, `ArrayDim` 1, the element's type word and reference, appended after the
member with `outer` = the member and the member's name). Measured through `tools/build.sh --target hybrid
--emit --edit` (every stage PASS, manifest **17 identical + 1 expected edit**, nothing boots):
`IpDrv/MasterServerClient` struct `QueryData` gains
`var() struct ProbeInner { var int A; var array<int> B; } ProbeField;` -> `IpDrv.u` 83,120 -> **83,402**,
exports 534 -> **538**; exports 535 `ProbeInner` (`Struct`, outer 262 `QueryData`) with `Children` 536 `A`
(`IntProperty`), 537 `B` (`ArrayProperty`, flags 0x480000, tail reference **538**), 538 `B` (`IntProperty`,
outer 537); `ProbeField` 539 `StructProperty` referencing 535. **What it does not prove.** Nothing boots; a
member of the inner struct that is itself a `struct` or `delegate` compiles since the section at the end of
this page.


## A delegate-typed property's record resolves its delegate Function, and a delegate type change compiles (measured 2026-12-17)

A `DelegateProperty` record's type reference names the delegate declaration's `Function` export. The rule is
measured on the **80 of 80** shipped `DelegateProperty` records (read off the 18 packages in this run): every
one is a `__<Name>__Delegate` holder with `PropertyFlags` **0x400000**, `ArrayDim` 1, and one compact reference
that resolves to the `Function` export named `Name`. `delegate_function_ref` resolves that name in the owning
class's own `Children` and then its `Super` chain (`ffr._parent`, crossing packages): 75 of the 80 holders name
a unique `Function` in their package and **5** share a name with another class's `Function` (`GUI`
`__OnScrollZoneClick__Delegate` twice, `__OnXControllerEvent__Delegate`, `__OnDraw__Delegate`), which the
owning chain separates.

`tools/uscript-package.py`: `type_word_checked`/`type_word` give a `DelegateProperty` its measured word
`0x400000`, `kind_ref_list` resolves `DelegateProperty` through `delegate_function_ref` (owner-aware, its
`Super` chain walked from `owning_class`), `element_spec` does the same for an `array<delegate<X>>` element,
and `rewrite_simple_type`'s scalar kinds include `DelegateProperty`, so a same-kind delegate change rewrites the
reference and keeps the word. `tools/uscript-vars.py`: `delegate_type_name` and `delegate_type_edit` admit a
`delegate<X>` -> `delegate<Y>` declaration edit; `array_type_edit` admits a delegate element. `--add
PACKAGE/CLASS.var:NAME=FILE` resolves a delegate-typed `var`'s reference through the same helper.

Measured through `tools/build.sh --target hybrid --emit --add Engine/StreamPlaylist.var:ProbeDelegate=$WORK/deleg_decl.uc`
(`var delegate<OnPlaylistChanged> ProbeDelegate;`; every stage PASS, manifest **17 identical + 1 expected
edit**, nothing boots): `Engine.u` 3,090,635 -> **3,090,737**, export 17,981 `DelegateProperty ProbeDelegate`
outer 64, payload 15 bytes, `PropertyFlags` **0x400000**, category 0, reference 6067 `Function`
`OnPlaylistChanged`. `tools/uscript-package.py --check` drives `delegate_type_edit`, `kind_ref_list`,
`element_spec` and `type_word` on a synthetic delegate package.

**What it does not prove.** Nothing boots; no shipped class text spells a `var delegate<X>` (`delegate<` occurs
0 times over the 2,319 `ScriptText`s), so the type-change path is exercised synthetically and the `--add` run is
the shipped-package witness for the reference and word. The `--drop` refusal of a delegate declaration whose
`Function` a `var delegate<X>` record references stays (a dangling reference is refused by name).

## A class declaration's modelled modifier word writes the `ClassFlags` dword beside the Script (measured 2026-12-17)

`inventory/class_record_chain.csv` places the class record's 42-byte tail: for a class that stores a `Script`,
`store_head` (relative to `prefix_end`) is the tail's end; for a class with none, `front_len` is. The tail is 22
state bytes, `ClassFlags`, then sixteen zero bytes, so the dword is at `tail_end - 20`. Measured over the
**2,204** located rows: the sixteen-zero witness reads on **2,204 of 2,204**, the dword at that position equals
the recorded `store_flags` on the **62 of 62** rows that carry one, and four class-declaration words follow
their bits two-sided over the whole corpus -- `abstract` (bit 0) 105 vs 0, `noexport` (bit 8) 35 vs 0,
`perobjectconfig` (bit 10) 2 vs 0, `exportstructs` (bit 14) 7 vs 0 (declaring vs non-declaring). `transient`
(19 vs 17) and `placeable` (114 vs 480) are inherited through `CLASS_Inherit`, and `editinlinenew` (164 vs 515)
and `collapsecategories` (22 vs 313) have non-declaring carriers. The section at the end of this page measures
that inheritance as a rule (the nearest declaration in the class chain wins, a negating word clears the bit),
adds `allowsavegame`, `forcecleanup`, `nativereplication`, `cacheexempt` and `hidedropdown`, and locates the
115 classes the chain rows above do not. `config(...)` and `hidecategories`/`showcategories` compile into the
record's closing group, and `safereplace`/`instanced` write their inherited bits (the sections at the end of
this page).

`tools/uscript-package.py`: `CLASS_OWN_BITS`/`CLASS_INHERITED_BITS`/`CLASS_FLAG_MASK`/`class_flag_expected` are
the rule (the tables mirror `inventory/class_flags_rule.csv`); `class_declaration` reads the active
`class NAME extends BASE <mods>;` declaration (comments and strings blanked, `config(Engine)` kept as one
normalised token) for the gate; `uncompiled_edit_problem` excludes the declaration tokens from the edit canon
when the change is only modelled modifier word(s) or a closing-group/`within`/`dependsOn` field and refuses a
class rename and an unmodelled word (an `extends` change compiles since the last section); `rewrite_class_flags` validates the shipped dword against the old declaration's rule and
the sixteen-zero witness before rewriting the four bytes in place, and `apply_class_flag_edits` is called on
every edited class.

Measured through `tools/build.sh --target hybrid --emit --edit Engine/LevelInfo=$WORK/LevelInfo_edit.uc`
(`noexport` added to the class declaration; every stage PASS, manifest **17 identical + 1 expected edit**,
nothing boots): `Engine.u` 3,090,635 -> **3,090,644**; `Engine.LevelInfo`'s `ClassFlags` **0x4000836 ->
0x4000936** (bit 8 set), the class payload unchanged at 868 bytes, the class text +9 characters. `--check`
drives `class_declaration` (a commented `// abstract` is not a modifier), the gate's admission and refusals,
and `rewrite_class_flags` on both the `front_len` and `store_head` tail shapes.

**What it does not prove.** Nothing boots. A class not located in `class_record_chain.csv` (115 of 2,319) is
located by the sixteen-zero witness (the section at the end of this page) and its dword written (**updated 2026-12-17:** the chain places all 2,319 classes, so every class's dword is located by the chain, last section); an `extends` change, a `within X` change and `dependsOn(...)` compile since the sections at the end of this
page, and an inherited word whose change moves a descendant's bits
is written across every moved descendant's package since the cascade section at the end of this page,
and `config(...)`/`hidecategories(...)`/`showcategories(...)` compile their own record fields instead of a
dword (the sections at the end of this page).

## An inline-struct member that is itself a nested inline `struct` or a `delegate<X>` compiles with the member (measured 2026-12-17)

`tools/uscript-package.py`'s inline-struct builder (`_inline_struct_specs`, `_assign_inline_numbers`,
`_inline_chain_heads`, `_emit_inline_specs`) recurses: a member of an inline `struct` that declares its own
inline `struct` gets a nested `Struct` export (outer = the enclosing inline struct's export), its member
records and the referencing `StructProperty` record, chained `nested struct -> member record -> next sibling`
with the nested struct's own `Children` pointing at its members; a `delegate<X>` member gets a
`DelegateProperty` record (`PropertyFlags` `0x400000 | 0x80000` for a `var()` member) whose reference is
`delegate_function_ref(..., owner=hit)`. `apply_struct_edits`'s added-member record for a delegate member
resolves its reference the same way.

Measured through `tools/build.sh --target hybrid --emit --edit IpDrv/MasterServerClient=$WORK/MSC_edit.uc`
(struct `QueryData` gains `var() struct ProbeInner { var int A; var() struct ProbeDeep { var int C; } Deep; var delegate<OnQueryFinished> Cb; } ProbeField;` written multi-line; every stage PASS, manifest **17 identical
+ 1 expected edit**, nothing boots): `IpDrv.u` 83,120 -> **83,584**, exports 534 -> **541**; 535 `ProbeInner`
`Struct` (outer QueryData, `Next` 541, `Children` 536), 536 `A` `IntProperty` next 537, 537 `ProbeDeep`
`Struct` (outer ProbeInner, `Next` 539, `Children` 538), 538 `C` `IntProperty`, 539 `Deep` `StructProperty`
reference 537, 540 `Cb` `DelegateProperty` flags 0x480000 reference 272 `Function OnQueryFinished`, 541
`ProbeField` `StructProperty` reference 535. `--check` drives the numbering and chain-head helpers.

**What it does not prove.** Nothing boots; the removal cascade for a nested inline `struct` relies on the
existing outer-descendant cut, and a nested inline declaration written on one line compiles since the section
at the end of this page (`parse_class_vars` matches `var` at any depth-0 position; `docs/UNKNOWNS.md` U63).


## A class declaration's inherited modifier words write their `ClassFlags` bits (measured 2026-12-17)

The class declaration's modifier words split into two kinds, and the split is a measurement, not a naming
convention. **Own** bits are set exactly when the class's own declaration spells the word: `abstract` 0x1
(121 classes), `noexport` 0x100 (44), `nativereplication` 0x800 (21), `exportstructs` 0x4000 (7),
`cacheexempt` 0x800000 (3), `hidedropdown` 0x400000 (1). **Inherited** bits follow the nearest declaration in
the class chain (`inventory/classes.csv`, own first then ancestors): a positive word sets the bit, its
negating word clears it, and a class that spells neither keeps its parent's answer. Measured over the 2,204
located class records (`tools/uscript-classflags.py --census`, `make class-flags`,
`inventory/class_decl_words.csv` + `inventory/class_flags_rule.csv`, `--check` in `make ci`):
`native` 0x12 (396 classes), `transient` 0x8 (23), `safereplace` 0x40 (1), `placeable` 0x200
(119, negated by `notplaceable`), `perobjectconfig` 0x400 (2), `editinlinenew` 0x1000 (176, negated by
`noteditinlinenew`), `instanced` 0x200000 (1), `collapsecategories` 0x2000 (26, negated by
`dontcollapsecategories`), `allowsavegame` 0x4000000 (29, negated by `dontsavegame`), `forcecleanup`
0x8000000 (2). `dontcollapsecategories` is modelled only as `collapsecategories`'s negation: its one declaring
class (`Engine.Texture`) also declares `safereplace`, so a 0x40 attribution is ambiguous by measurement, and
`safereplace`/`instanced` take the bits the whole subtrees carry (the section at the end of this page). The
union mask is **0xCE07F5B** and `ClassFlags & 0xCE07F5B` equals the rule on **2,204 of 2,204** located records
(0 bad). `native` is on every class because `Core.Object` declares it; `abstract` is not inherited (children of
an abstract class do not carry its bit).

The writer (`class_flag_expected`, `class_ancestor_words`, `rewrite_class_flags`) reads the class's own mods
and its ancestors' mods from `inventory/class_decl_words.csv` + `inventory/classes.csv`, validates the
shipped dword's masked bits against the old declaration's expectation, and writes
`(have & ~0xCE07F5B) | new_bits` so unmodelled engine flags are preserved. `uncompiled_edit_problem` admits
every word in `CLASS_OWN_BITS` / `CLASS_INHERITED_BITS` and their negations.

Measured through `tools/build.sh --target hybrid --emit --edit` (every stage PASS, manifest **17 identical +
1 expected edit**, nothing boots):

| edit | result |
|---|---|
| `Engine/LevelInfo` +`transient` (inherited word, own declaration) | `Engine.u` 3,090,635 -> **3,090,645**; `ClassFlags` **0x4000836 -> 0x400083E** (bit 3 set), class payload 868 bytes unchanged, text +10 characters |
| `Engine/TexModifier` -`noteditinlinenew` (own negation removed -> ancestor `Modifier`'s `editinlinenew`) | `Engine.u` 3,090,635 -> **3,090,616**; `ClassFlags` **0x2012 -> 0x3012** (bit 12 set), class payload 109 bytes unchanged, text 1,165 -> 1,146 characters. **Corrected in the next note:** the build moved only the edited class's dword; `Engine.TexMatrix`, which inherits from it and declares neither word, stayed at 0x2012 where the rule now expects 0x3012 -- the writer then refused such an edit by name; **updated 2026-12-17:** the cascade is written and the edit now rewrites `TexMatrix` too (last section) |
| `Engine/CacheManager` +`editinlinenew` (a class `class_record_chain.csv` does not locate) | `Engine.u` 3,090,635 -> **3,090,649**; `ClassFlags` **0x11A -> 0x111A** (bit 12 set), class payload 95 bytes unchanged, text 6,397 -> 6,411 characters |

**What it does not prove.** Nothing boots; the edits are the disc experiment's input. `dependsOn(...)`, a `within X` change and an `extends` change compile since the sections at the end of this page, and an inherited word's change that
would move a descendant's bits writes its cascade across every moved descendant's package since the cascade
section at the end of this page; `safereplace`/`instanced` write their bits and
`config(...)`/`hidecategories(...)`/`showcategories(...)` compile their closing-group fields (the sections at
the end of this page). An `--edit` file follows the extracted tree's UTF-8-of-bytes convention; a raw latin-1
file reads through the fallback at the end of this page.


## A class record the chain file does not locate is placed by its sixteen-zero witness (measured 2026-12-17)

`inventory/class_record_chain.csv` locates the class record's tail on **2,204** of the 2,319 classes. The
other **115** had no `ClassFlags` dword the writer could find, and were refused by name when edited. The
witness is the 42-byte tail's own shape: a candidate payload offset whose following sixteen bytes are zero
and whose masked dword equals `class_flag_expected()`'s answer. `--census` scans every offset of each class
export payload: on the **2,204 located** rows the witness finds exactly one candidate, and it is the chain
file's own offset (**2,204 of 2,204**), and on the **115 unlocated** classes it finds exactly one candidate
each (**115 of 115**, 0 missing, 0 ambiguous). `inventory/class_decl_words.csv` records per class the own mods,
whether the chain file located it, the dword's payload offset (`flags_pos`), the witness candidate count and
`flags_ok`; `rewrite_class_flags` reads `flags_pos` and still requires the sixteen zero bytes as its witness.
The `Engine/CacheManager` build in the table above is the unlocated case (payload offset 48). **Updated 2026-12-17:** after the chain fallback `class_record_chain.csv` places all 2,319 classes, the witness is unique and equal to the chain's own offset on every row (2,319 of 2,319; last section).

**What it does not prove.** A candidate is a position, not a class-wide proof: the measurement is the 115 of
115 unique answers plus the 2,204-of-2,204 agreement against the independent chain file. Nothing boots.


## A nested inline struct member declared on one line compiles (measured 2026-12-17)

`tools/uscript-vars.py`'s `VAR_START` matched a `var` only at a line's start, so an inline `struct` body
written on one line (`var() struct ProbeOne { var int A; var() struct ProbeNest { var int C; } Deep; }
ProbeField;`) had its members skipped and the add/edit was refused. It now matches a depth-0 `var` anywhere
(`(?:^[ \t]*|\b)var\b`); the depth test is what separates a class-level declaration from a function-body
local, and the census reproduces `inventory/class_var_records.csv` byte for byte (11,416 rows, 0 parse
problems). `tools/uscript-vars.py --check` and `tools/uscript-structs.py --check` drive a one-line nested
inline struct synthetically (outer member, nested member, both declarations read).

Measured through `tools/build.sh --target hybrid --emit --edit IpDrv/MasterServerClient=$WORK/MSC_oneline.uc`
(struct `QueryData` gains the member above, written on one line; every stage PASS, manifest **17 identical +
1 expected edit**, nothing boots): `IpDrv.u` 83,120 -> **83,483** bytes, exports 534 -> **540**, names 445 ->
**450**; `QueryData`'s chain gains 535 `ProbeOne` (`Struct`, outer 262 `QueryData`, `Children` 536 `A`
`IntProperty`) -> 537 `ProbeNest` (`Struct`, outer 535, `Children` 538 `C` `IntProperty`) -> 539 `Deep`
(`StructProperty`, outer 535, reference 537) and 540 `ProbeField` (`StructProperty`, outer 262, reference
535).

**What it does not prove.** Nothing boots; a standalone `struct` declaration written entirely on one line
(outside a `var`) reads through the same `parse_struct_decls`/`parse_class_vars` path but was not the
measured edit.


## A class `config(NAME)` declaration compiles into the class record's `ConfigName` (measured 2026-12-17)

`UClass::Serialize`'s closing group after the class record's array is a names array, one reference, the
class's `ConfigName` name index and a second names array (`tools/class-tail-run.py`). The group parses on
**984** of the 2,139 class records `inventory/class_tail_run.csv` places (`verdict` `names-ref-name-list`,
`last_unit + 8` .. `block_start`) and the declaration rule locates **673 more** (the section below), so
`tools/uscript-classgroup.py --census` (`make class-group`) records **1,657** rows in
`inventory/class_group_rule.csv`. On those 1,657, **348** declare a `config(NAME)` word and the record's
`ConfigName` agrees with it case-insensitively (**348 of 348**, 0 disagree); the shipped record spells the name
table's own case (`config(user)` -> `User`, `config(tweak_pawns_jaffabase)` -> `Tweak_Pawns_JaffaBase`).
`class_config_expected` is the rule for the other 1,309: the nearest `config(NAME)` in the class chain, else
`System`; the record agrees with it on **1,657 of 1,657** (0 disagree; the 1,309 declaring none carry `System`
1,173, `UCMenu` 58, `User` 52, `Tweak_MP_GameModes` 8 and so on). The `ClassFlags` dword is not touched: the
407 classes declaring `config(...)` split 406/1 on bit 0x4 while 1,155 that declare no `config` also carry it.

`tools/uscript-package.py`: `class_group_words`, `class_categories`, `class_config_expected`,
`parse_class_group`, `class_group_bytes`, `class_group_tables` (the `(start, stop)` span from
`inventory/class_group_rule.csv`) and `class_group_name_index` (case-insensitive lookup in the package's name
table, else append with `NAME_FLAGS`). `apply_class_group_edits` checks the shipped record's `ConfigName` against
the old declaration's expectation before rewriting the group in place, writes the new expectation's name index
(at an unchanged name it keeps the index; at a changed one it looks it up or appends it) -- so adding or
removing a `config(...)` word moves the record name to the new chain's expectation -- and refuses a group the
census does not locate. `uncompiled_edit_problem` and `apply_class_flag_edits` admit `CLASS_GROUP_WORDS`
(`config`, `hidecategories`, `showcategories`) beside the flag words.

Measured through `tools/build.sh --target hybrid --emit --edit` (every stage PASS, manifest **17 identical + 1
expected edit**, nothing boots):

| edit | result |
|---|---|
| `Engine/Player` `config(User)` -> `config(System)` (a name the table has) | `Engine.u` 3,090,635 -> **3,090,636**; the class payload 109 -> 108 bytes, the group 87..94 -> 87..93, `ConfigName` `User` -> `System`, `ClassFlags` 0x116 unchanged, text 1,630 -> 1,632 characters |
| `Engine/Player` `config(User)` -> `config(ProbeCfg)` (a name the table lacks) | `Engine.u` 3,090,635 -> **3,090,654**, names 10,406 -> 10,407 (`probecfg` appended), class payload 109 -> 110 bytes, group 87..94 -> 87..95, text 1,630 -> 1,634 characters |
| `Engine/Player` `config(User)` removed (no ancestor declares one -> `System`) | `Engine.u` 3,090,635 -> **3,090,619**; class payload 109 -> 108 bytes, the group 87..94 -> 87..93, `ConfigName` `User` -> `System`, `ClassFlags` 0x116 unchanged, text 1,630 -> 1,615 characters |
| `Engine/PlayerInput` `config(User)` -> `config(System)` (located by the declaration rule) | `Engine.u` 3,090,635 -> **3,090,636**; class payload 258 -> 257 bytes, group 210..217 -> 210..216, `ConfigName` `User` -> `System`, text 12,038 -> 12,040 characters, 14 pairs moved by exactly the text's length |
| `Engine/LevelInfo` `config(ProbeCfg)` added (declared none -> the word is the rule) | `Engine.u` 3,090,635 -> **3,090,670**, names 10,406 -> 10,407 (`probecfg` appended), class payload 868 -> 870 bytes, group 390..402 -> 390..404, `ConfigName` `System` -> `probecfg`, text 20,385 -> 20,404 characters, 31 pairs moved by exactly the text's length |

`--check` (in `make ci` through `tool-check-contract`) drives the group codec round trip, the chain rule's
remove/append order and the artifact's verdict columns; `uscript-package --check` drives `class_group_words`,
`class_categories`, `class_config_expected`, the codec and the gate's admission and refusals.

**What it does not prove.** Nothing boots; the edited package is the disc experiment's input. 662 of the
2,319 classes have no located closing group (427 with a run the rule does not place, 235 with none), so a
`config`/`hidecategories`/`showcategories` edit on one is refused by name; a fresh config name the table lacks
is appended as the declaration spells it lowercased, which is the only spelling available rather than a
measured compiler rule; `dependsOn(...)`, a `within X` change and an `extends` change compile since the sections below.


## `hidecategories(...)` and `showcategories(...)` compile into the record's categories list (measured 2026-12-17)

The closing group's second names array is the class's categories list, and it follows one rule over the class
chain (`class_categories`, shared by the writer and the census): walking root-first, an ancestor's
`hidecategories(...)` appends its names, a class's own `showcategories(...)` removes its names from what it
inherited, and its own `hidecategories(...)` appends after that removal (a duplicate stays duplicated). Scored
on **1,657 of 1,657** located records (`inventory/class_group_rule.csv`, `list_record`/`list_ok`): 19 classes
declare `hidecategories(...)` and 5 `showcategories(...)`. Examples of the inheritance: `Engine.AmbientSound`'s
own `hidecategories(collision,lighting,lightcolor,karma,force,wind)` is its record list; `Engine.PSBumpBSP`
shows `Object,PixelShaderMaterial,PixelShaderMaterial` (two ancestors plus its own); `Engine.FinalBlend`
declares `showcategories(material)` over `Engine.Modifier`'s `hidecategories(material)` and
`Engine.Material`'s `hidecategories(object)`, and its record list is `Object`.

Measured through `tools/build.sh --target hybrid --emit --edit` (every stage PASS, manifest **17 identical +
1 expected edit**, nothing boots):

| edit | result |
|---|---|
| `Engine/Sound` `hidecategories(Object)` -> `hidecategories(Object,Lighting)` | `Engine.u` 3,090,635 -> **3,090,645**; class payload 108 -> 109 bytes, group 86..93 -> 86..94, list `Object` -> `Object,Lighting`, `ClassFlags` 0x112 unchanged, text 1,563 -> 1,572 characters |
| `Engine/FinalBlend` `showcategories(Material)` -> `showcategories(Object)` | `Engine.u` 3,090,635 -> **3,090,634**; class payload 116 -> 117 bytes, group 90..97 -> 90..98, list `Object` -> `Material`, `ClassFlags` 0x3012 unchanged, text 742 -> 740 characters |

**What it does not prove.** Nothing boots; the edits are the disc experiment's input. All 10 category names the
1,657 located classes declare resolve case-insensitively in their package's name table, so the append of a fresh
category (as the declaration spells it, lowercased) is exercised only synthetically; a `within X` change and
`dependsOn(...)` compile since the sections below, and `safereplace`/`instanced` write their inherited bits.


## A raw latin-1 `--edit` file reads (measured 2026-12-17)

The tree convention is UTF-8 of every byte (`pkg-script-text.py --tree`), so a `.uc` saved from the classes'
own latin-1 convention -- one byte `0xA9`, not `C2 A9` -- failed `tree_texts` with `UnicodeDecodeError`.
`tree_texts` now reads bytes and falls back to latin-1 when UTF-8 decoding fails, which yields the same text
either way (a raw latin-1 byte and its two-byte UTF-8 spelling decode to the same character). Measured through
`tools/build.sh --target hybrid --emit --edit Engine/CacheManager=$WORK/CacheManager_latin1.uc` (a raw latin-1
file with one non-ASCII byte 0xA9, `editinlinenew` added to the class declaration; every stage PASS, manifest
**17 identical + 1 expected edit**, nothing boots): `Engine.u` 3,090,635 -> **3,090,650**, `Engine.CacheManager`
`ClassFlags` **0x11A -> 0x111A** at its unchanged 95-byte class payload, `ScriptText` 6,409 -> **6,424** bytes.

**What it does not prove.** Nothing boots; the file is the same edit a UTF-8 tree file makes, now read from the
raw convention too. `uscript-defaults.py --split-edit-source` still reads an `--edit` file as latin-1 for the
`defaultproperties` split, so both conventions name the same block.


## A class declaration's `safereplace` and `instanced` words write their inherited `ClassFlags` bits (measured 2026-12-17)

Two more class modifier words are inherited bits, measured over the 2,204 located class records (**updated 2026-12-17:** all 2,319, last section)
(`tools/uscript-classflags.py --census`, `make class-flags`, `inventory/class_flags_rule.csv`):

* **`safereplace` 0x40** -- `Engine.Texture` is the one class that declares it, and all **12** classes of its
  subtree (itself and 11 descendants: 4 in `Engine`, 7 in `Fire`) carry 0x40;
* **`instanced` 0x200000** -- `GUI.GUI` is the one class that declares it, and all **236** classes of its
  subtree (itself and 235 descendants: 139 in `GUI`, 97 in `StargateMenus`) carry 0x200000.

`dontcollapsecategories` was previously modelled as an own bit 0x40 from its one declaring class; that class
(`Engine.Texture`) also declares `safereplace`, so the attribution is ambiguous by measurement and the word is
now `collapsecategories`'s negation only (clears 0x2000). The union mask is **0xCE07F5B** and
`ClassFlags & 0xCE07F5B` equals the rule on **2,204 of 2,204** located records (0 bad), 16 words (**updated 2026-12-17:** 2,319 of 2,319, last section).
`tools/uscript-classflags.py --census` reproduces `inventory/class_decl_words.csv` and
`inventory/class_flags_rule.csv` byte for byte.

Measured through `tools/build.sh --target hybrid --emit --edit` (every stage PASS, manifest **17 identical + 1
expected edit**, nothing boots):

| edit | result |
|---|---|
| `Engine/Texture` -`safereplace` | `Engine.u` 3,090,635 -> **3,090,621**; `Texture`'s `ClassFlags` **0x152 -> 0x112** (bit 6 cleared), its class payload 129 bytes unchanged, text 2,871 -> 2,857 characters. Only the edited class's dword moved: the 11 descendants keep 0x40, which the rule no longer expects -- the writer then refused this edit by name; **updated 2026-12-17:** the cascade is written (last section) and the 11 descendants follow |
| `Engine/Material` +`dontcollapsecategories` (it also declares `collapsecategories`) | `Engine.u` 3,090,635 -> **3,090,660**; `ClassFlags` **0x2112 unchanged** (the positive word is read first, so the negation does not clear 0x2000), class payload 118 bytes unchanged, text 2,240 -> 2,265 characters, 4 pairs moved by exactly the text's length |

**What it does not prove.** Nothing boots; the edits are the disc experiment's input. A class declaring both a
word and its negation has no shipped instance, so the precedence the writer applies is its implementation's
order, not a corpus measurement (`Engine.Material` is the one build that exercises it). The `Texture` row is
what the writer did **before** the cascade was written; the cascade section at the end of this page measures
the edit with it.

## The closing group is located on 1,657 classes, and a `config(...)` word is added or removed (measured 2026-12-17)

`inventory/class_tail_run.csv` parses the class record's closing group on 984 rows; the other 1,152 runs are
`no-parse`. `tools/uscript-classgroup.py --census`'s `locate_by_declaration` scans `[last_unit + 8, block_start)`
of each `no-parse` run for the unique start whose group ends exactly on `block_start`, carries a duplicate-free
dependency-package names array naming the class's own package and only package names, and whose `ConfigName` and
categories list equal the declaration rules (`class_config_expected`, `class_categories`): **673 of the 1,152**
have exactly one such start (479 none, 0 ambiguous), and on the 984 tail-run rows the same scan selects the
row's own start on **984 of 984** (a deliberately wrong `ConfigName` expectation matched 0 of 300).
`inventory/class_group_rule.csv` now carries **1,657** rows (984 `tail-run`, 673 `declaration-rule`), 662
classes stay unlocated (427 with a run the rule does not place, 235 with none), and `class_group_tables` reads
every row's `(start, stop)` instead of the tail-run subset, so the writer's edits work on 673 more classes.

Adding or removing a `config(...)` word is a rule now: `class_config_expected` gives the nearest declaration in
the class chain else `System`, so the writer compares the record's name against the old rule and moves it to the
new one (a name the table lacks is appended as spelled, lowercased -- `probecfg`). Measured through
`tools/build.sh --target hybrid --emit --edit` (rows in the `ConfigName` section above): `Engine/Player`
removing `config(User)` gives `Engine.u` 3,090,635 -> **3,090,619** (`User` -> `System`), `Engine/PlayerInput`
(a declaration-rule row) `config(User)` -> `config(System)` gives **3,090,636**, and `Engine/LevelInfo` (a
declaration-rule row declaring none) adding `config(ProbeCfg)` gives **3,090,670** names 10,406 -> 10,407.

**What it does not prove.** Nothing boots; a class whose group is one of the 662 unlocated stayed refused by
name (**updated 2026-12-17:** all 2,319 now locate, see the last section), an `extends` change, a `within X` change and `dependsOn(...)` compile since the sections below.

## An inherited modifier word's change is refused while it would move a descendant's `ClassFlags` (measured 2026-12-17)

An inherited word's change on a class propagates to every descendant whose chain reaches it and that does not
spell the word itself, and those descendants can live in another package: `Engine.Texture`'s subtree reaches 11
descendants (4 `Engine`, 7 `Fire`), `Engine.TexModifier`'s one (`TexMatrix`), `GUI.GUI`'s 235 (138 `GUI`, 97
`StargateMenus`). The writer rewrites only the edited class's dword and the change loop's `--only` compiles only
the package the edit names, so a change that would move a descendant's expectation cannot be written
consistently yet: `Engine/TexModifier` -`noteditinlinenew` left `TexMatrix` at 0x2012 (the table above) and
`Engine/Texture` -`safereplace` left its 11 descendants at 0x40. `changed_flag_descendants(key, old_mods,
new_mods, words, sup)` enumerates the descendants from `inventory/classes.csv` + `inventory/class_decl_words.csv`
by giving each an expectation with the edited class's old and new declaration, and `apply_class_flag_edits`
refuses the edit naming them. Measured: `tools/build.sh --target hybrid --emit --edit Engine/Texture=...`
reaches stage 6 and fails `repack` rc=1 (`RESULT FAIL`) with

    FAIL uscript-package: Engine.u -- Engine.u: Texture: the edit moves the ClassFlags of 11 descendant class(es)
    (engine.backbuffertexture, engine.cubemap, engine.movietexture, engine.textureeditable, ...) in engine, fire;
    the inherited-word cascade is not written

`--check` drives the helper on a synthetic chain: a descendant that spells the word itself is not reported and an
own-bit change moves nothing.

**What it does not prove.** Nothing boots; the cascade itself is not written in this pass, so an inherited-word
change on a class with descendants stays refused until stage 6 can rewrite the affected packages too.
**Updated later (2026-12-17):** the cascade is written -- `--flag-cascade-plan` names the moved descendants'
packages, `tools/build.sh` adds them to `--only` and passes `--flag-cascade`, and `rebuild_package` rewrites
their dwords; the last section measures `Engine/Texture` -`safereplace` with it.


## The class record's dependency array is the ancestor package chain (measured 2026-12-17)

`inventory/class_group_rule.csv` gains `deps_ok` and `within_inherited` (1,657 rows, 0 disagree). The closing
group's first names array is the deduplicated packages of the class's own package and its `Super` chain
(`inventory/classes.csv`'s `package_of_super`/`super`), own package first, in chain order:
`uscript-package.class_dependencies` reproduces the recorded array on **1,657 of 1,657** located classes
(40 distinct arrays; a set comparison was already exact, the order is the added claim). The locator
`tools/uscript-classgroup.py locate_by_declaration` now requires that chain as well; the census still places
the same 984 tail-run + 673 declaration-rule spans (0 ambiguous), and `--check` drives a wrong-order array as a
refusal. The writer validates the shipped array against the rule before rewriting any closing-group field.

## A class declaration's `within X` compiles into the closing group's `Within` reference (measured 2026-12-17)

Seven of the 2,319 class texts declare `within X` (`Engine.PlayerInput`/`AdminBase`/`CheatManager` ->
`PlayerController`, `Engine.AIMsgManager` -> `Controller`, `Engine.PlaylistParserBase` ->
`StreamPlaylistManager`, `Engine.StreamTag` -> `Stream`, `StargateGame.SGPlayerInput` -> `StargatePlayer`);
`Engine.XBoxPlayerInput` carries the inherited `PlayerController` (`within_inherited` column). The rule
(`within_expected`, already 1,657 of 1,657) is own `within X`, else the nearest ancestor's declaration, else
`Object`. `resolve_class_ref`/`class_group_ref_name` in `tools/uscript-package.py` resolve a class name to
this package's `Class` export (positive) or a `Class` import (negative), appending a package import and a class
import row (`ensure_class_import`, the measured `{class_package: Core, class: Class, outer: -package}`
shape) when the package names no such class, and refusing a class `inventory/classes.csv` declares in two
packages.

Measured through `tools/build.sh --target hybrid --emit --edit Engine/LevelInfo=$WORK/LevelInfo_withinActor.uc`
(`class LevelInfo extends ZoneInfo within Actor;`; every stage PASS, manifest **17 identical + 1 expected edit**,
nothing boots): `Engine.u` 3,090,635 -> **3,090,648** (+13, the text's own growth), `LevelInfo`'s closing group
ref **-3 (`Object`) -> 2 (`Actor`)** at an unchanged 868-byte payload, text payload 1 resized, 31 pairs moved by
exactly the text's length. A `within` change that drops a body's outer-class scope is refused by the emitter,
not written green: removing `within PlayerController` from `Engine/PlayerInput` fails stage 6 `repack` with
`no emitted body for PlayerInput.PlayerInput (class)` and the residue rows `a member that is not a property of
the receiver's class` (`PlayerInput.PlayerInput`) and `an operator the image's table does not install`
(`PlayerInput.CheckForDoubleClickMove`, `XBoxPlayerInput.VelToAccel`, `XBoxPlayerInput.PlayerInput`,
`XBoxPlayerInput.GetComponentAccel`).

**What it does not prove.** Nothing boots; when this section was written 4 of the 7 declaring classes whose
closing group was unlocated (`CheatManager`, `PlaylistParserBase`, `StreamTag`, `SGPlayerInput`) refused the
edit by name — **updated later 2026-12-17:** all 2,319 locate, and a cross-package `within` target whose
package import is absent is measured through a build (last section).

## `dependsOn(...)` compiles, in or outside the dependency chain, and so does an `extends` change (measured 2026-12-17)

Five class texts spell `DependsOn(...)` (6 tokens: `Engine.PlayerController` `interactions`,
`Engine.Mutator`/`Engine.MaplistRecord` `gameinfo`, `Engine.MaplistManager` `cachemanager`+`maplistrecord`,
`GUI.GUIController` `gui`), and every token names a class whose package is already in the class's
`class_dependencies` chain. The record's dependency array is that chain, not a `dependsOn` list, so a
`dependsOn` edit changes no record field when the target is in the chain; `uncompiled_edit_problem` admits
the token and `apply_class_group_edits` appends a target's package to the dependency array when the chain
does not carry it (a writer's rule: no shipped class measures what the compiler writes for one; a target
declared in two packages with neither in the chain is refused by name). Measured through `tools/build.sh --target hybrid --emit --edit
Engine/Mutator=$WORK/Mutator_dependsCache.uc` (`DependsOn(GameInfo)` -> `DependsOn(CacheManager)` in both
arms; every stage PASS, manifest **17 identical + 1 expected edit**, nothing boots): `Engine.u` 3,090,635 ->
**3,090,643** (+8 text only), 30 pairs moved by exactly the text's length, no record field changed. A target outside the chain now appends its package: `Engine/PlayerController` `DependsOn(Interactions)` ->
`DependsOn(StargatePlayer)` gives names 10,406 -> **10,407** (`stargategame`), imports unchanged at 120,
array `Engine Core` -> **`Engine Core stargategame`**, class payload 14,205 -> 14,208, 512 Function pairs
and 19 State pairs moved by the text's length, `Engine.u` 3,090,635 -> **3,090,658** (last section).

**What it does not prove.** Nothing boots; an `extends` change and a `dependsOn` target outside the chain
compile since the last section, and the inherited-word `ClassFlags` cascade is written there.


## The class record's closing group is located on all 2,319 classes (measured 2026-12-17)

`tools/uscript-classgroup.py --census` placed 1,657 classes and refused a closing-group edit on the other
662 by name. Two more stops close them, each candidate still checked against all four declaration rules
(dependency array, `ConfigName`, categories list, `Within`):

* **`defaults-start`** (324) -- the block start `inventory/class_defaults_per_class.csv` publishes, where
  `class_record_bound.csv`'s stop fell 3-19 bytes short of the block; the group ends exactly on that start;
* **`payload-terminator`** (338) -- no defaults buffer: the class payload's last byte is the `00` tag-block
  terminator, and the group ends one byte before it. Those 338 are the 331 `empty-block` misses of
  `class_defaults_misses.csv` plus all 7 classes `inventory/compile_readiness.csv` calls `no-block`
  (`type-contradiction` 5, `Engine.Armor` `single-property`, `VehicleRemoteTurret` `trailer-over-64`): the
  7 were a defaults start the locator had placed on a payload that has no block, and their class record
  group parses 4/4 at the terminator.

`inventory/class_group_rule.csv` now carries **2,319** rows (984 `tail-run`, 673 `declaration-rule`, 324
`defaults-start`, 338 `payload-terminator`), 0 `no-parse`: `ConfigName` agrees on 407 of 407 declaring
classes and the categories list, `Within` and the dependency array on **2,319 of 2,319**. `--check` drives
both new stops on synthetic payloads (wrong expectation, non-zero terminator, wrong run stop first).
`class_group_tables` reads every row, so a `config`/`hidecategories`/`showcategories`/`within` edit now
compiles on all 2,319 classes; the 4 `within`-declaring classes that were unlocated
(`Engine.PlaylistParserBase`, `Engine.StreamTag`, `Engine.CheatManager`, `StargateGame.SGPlayerInput`)
locate too.

Measured through `tools/build.sh --target hybrid --emit --edit` (every stage PASS, manifest 17 identical +
1 expected edit, nothing boots):

| edit | located_by | result |
|---|---|---|
| `Engine/AnimNotify` `hidecategories(Object)` -> `hidecategories(Object,Lighting)` | payload-terminator | `Engine.u` 3,090,635 -> **3,090,645**; class payload 96 -> 97, text 247 -> 256, 2 payloads resized |
| `Engine/PlayerStats` `config(Stats)` -> `config(User)` | defaults-start | `PlayerStats` class payload 99 -> 99, text 8,167 -> 8,166 |
| `Engine/Material` `hidecategories(Object)` -> `hidecategories(Object,Lighting)` | defaults-start | `Material` class payload 118 -> 119, text 2,228 -> 2,237 |
| `Engine/StreamTag` `within Stream` -> `within StreamBase` | payload-terminator | `StreamTag` class payload 97 -> 97, text 1,854 -> 1,858 |

The last three ran in one build: `Engine.u` 3,090,635 -> **3,090,648**, 3 texts changed, 4 payloads
resized, 3,806 pairs exact / 0 differ and 36 pairs moved by exactly the text's length. The per-class
payload/text figures are the built `Engine.u` diffed against the shipped one; the first row is its own
build.

**What it does not prove.** Nothing boots. A fresh config or category name compiles through the writer's
append rule, now exercised by a build in each case (`config(ProbeCfg)` and `hidecategories(Object,ProbeCat)`,
last section); no shipped class spells one, so the spelling the compiler would pick is the writer's rule
rather than a measured compiler rule. A `within` removal a body depends on still fails the emitter; an `extends` change compiles since the last
section.


## An inherited class-modifier word's change cascades across packages (measured 2026-12-17)

`tools/uscript-package.py --flag-cascade-plan PACKAGE/CLASS=FILE` reads the edit file's class declaration
against the shipped `mods` (`inventory/class_decl_words.csv`) and runs `changed_flag_descendants`: it prints
the packages of every descendant whose `ClassFlags` expectation moves and writes the rows
(`package,class,old_bits,new_bits`) to `--flag-cascade-out`. `tools/build.sh` calls it for every `--edit`,
adds those packages to the touched / `--only` set and the expected-diff list, and passes `--flag-cascade` to
stage 6, where `rebuild_package` checks each descendant's shipped dword against `old_bits` and rewrites it
to `new_bits` at its `flags_pos` (bits outside `CLASS_FLAG_MASK` preserved). `apply_class_flag_edits`
accepts a moved descendant only when the plan carries its exact `(old_bits, new_bits)` pair; without the
plan it still refuses by name (both paths are driven by `--check` on a synthetic chain). Consequently
`Engine/TexModifier` -`noteditinlinenew` now rewrites `TexMatrix` as well.

Measured through `tools/build.sh --target hybrid --emit --edit Engine/Texture=...` (`-safereplace`; every
stage PASS, manifest **16 identical + 2 expected edits**, nothing boots): the plan printed `Engine Fire`
and 11 rows; `Engine.u` 3,090,635 -> **3,090,621** (`Texture` `ClassFlags` 0x152 -> 0x112 at an unchanged
129-byte class payload, text 2,871 -> 2,857; 4 Engine descendants moved -- `BackBufferTexture`/`Cubemap`
0x152 -> 0x112, `MovieTexture`/`TextureEditable` 0x52 -> 0x12; 3,842 pairs exact); `Fire.u` 15,474 ->
**15,474 bytes** (same size, different sha256), its 7 Class exports moved (`FireTexture`, `FluidTexture`,
`IceTexture`, `WaveTexture`, `WetTexture` 0x152 -> 0x112; `FractalTexture`, `WaterTexture` 0x153 -> 0x113).
Diffing the built packages against the shipped ones finds exactly **13 changed exports**: the 12 Class dwords
(`Texture` + 11 descendants) and `Texture`'s one `ScriptText`; every other export is byte-identical, and all
11 descendants read back at their `new_bits` under `CLASS_FLAG_MASK`.

**What it does not prove.** Nothing boots; `GUI.GUI` -`instanced` (235 descendants across `GUI` and
`StargateMenus`) is measured through a build in the last section; `extends` compiles since the last section.

## The three class-declaration edges a build had not exercised (measured 2026-12-17)

Each of these was a named gap in the sections above: a cascade that was planned but never built, an import
rule exercised only by `--check`, and a fresh category name the writer appended without a build showing the
record takes it. All three run through `tools/build.sh --target hybrid --emit --edit` with the edit file taken
from the **pre-merge** source tree (`pkg-script-text.py --tree`), so the text is the shipped one plus the edit
and no line-ending conversion is mixed in; each ran twice with the same package sha256 (deterministic), every
stage PASS, and nothing boots.

### `GUI.GUI` -`instanced` cascades across two packages

Removing the `instanced` line from `GUI/GUI`'s declaration (`class GUI extends object ...`) runs the
`--flag-cascade-plan`: it prints `CASCADE GUI` and `CASCADE StargateMenus` and writes **235** descendant rows
(138 `GUI`, 97 `StargateMenus`); the build treats both packages as expected edits (manifest **16 identical +
2 expected edits**). `GUI.u` 658,290 -> **658,278** (-12, the removed `\tinstanced\r\n` line), `StargateMenus.u`
285,884 -> **285,884** bytes:

* `GUI.GUI` `ClassFlags` `0x201013` -> **`0x1013`** at its unchanged 92-byte class payload; **139** Class
  payloads differ in `GUI.u` (`GUI` + its 138 descendants) and **97** in `StargateMenus.u`, all read back with
  `0x200000` cleared (`0x201012` -> `0x1012` on the descendants, cascade CSV rows like `gui,controllerbutton`);
* `GUI.u`'s 5 `Function` payloads (`JoinArray`, `PadLeft`, `PadRight`, `NextToken`, `AllObjectProperties`) move
  only their line word `-1` (byte 13: `JoinArray` 209 -> 208) and their pair `-12` (byte 17: 35 -> 23), because
  the removed line shifts both; 795 pairs exact / 0 differ, `texts_changed` 1, `resized` 1.

The built-vs-shipped diff is exactly those 139 + 97 Class payloads, the 5 Functions and `GUI`'s `ScriptText`;
every other export is byte-identical. Nothing boots.

### A cross-package `within` target appends a package and class import

`Engine/AnimNotify_DestroyEffect` (`class AnimNotify_DestroyEffect extends AnimNotify within StargatePlayer;`;
`StargatePlayer` is a `StargateGame` class and `Engine` names neither the package nor the class) resolves
through `resolve_class_ref` / `ensure_class_import`: names 10,406 -> **10,408** (`stargategame`,
`StargatePlayer` appended), imports 120 -> **122** (121 `Package stargategame` outer 0, 122 `Class
StargatePlayer` outer -121), exports unchanged at 17,980. The class record's closing group ref moves `-3`
(`Object`) -> **-122** (`StargatePlayer`) and grows 7 -> **8** bytes, so the class payload 103 -> **104**;
its `ScriptText` payload 203 -> **225** (+22, the inserted clause); `Engine.u` 3,090,635 -> **3,090,718**.
Every other payload is byte-identical, 3,842 pairs exact / 0 differ, `texts_changed` 1, `resized` 2, manifest
**17 identical + 1 expected edit**.

### A fresh category name is appended and lands in the record's list

`Engine/Sound` `hidecategories(Object)` -> `hidecategories(Object,ProbeCat)` (`ProbeCat` is in no shipped
name table): names 10,406 -> **10,407** (`probecat` appended), imports unchanged at 120, exports unchanged at
17,980. The record's categories list `Object` -> **`Object probecat`**, the closing group 7 -> **10** bytes
and the class payload 108 -> **111**; `ScriptText` 1,563 -> **1,572** (+9, the edited word); `Engine.u`
3,090,635 -> **3,090,661**. Every other payload is byte-identical, 3,842 pairs exact / 0 differ, manifest
**17 identical + 1 expected edit**.

## A class declaration's `extends` and a `dependsOn` outside the chain compile, and inherited closing-group fields cascade (measured 2026-12-17)

The last refused class-declaration edit was `extends`, and a declaration change also moves fields a
descendant's own record copies from the class chain. Both are written now from one plan
(`plan_class_edits`): it diffs `class_group_expect_v` and `class_flag_expected` between the shipped chain and
the chain with every edit's declaration substituted, and emits three CSVs -- `--flag-cascade-out` (the
`ClassFlags` rows), `--group-cascade-out` (`package,class,field,value` for `ConfigName`, categories,
`Within` and the dependency array) and `--super-edits-out` (the edited class's new base for the emitter).
`tools/build.sh` adds every named package to `--only` and the expected-diff list, passes `--group-cascade`
to stage 6 and `--super-edits` to stage 5, where `uscript-emit.py` replaces the edited class's super in the
ancestor walk so bodies compile against the new chain.

`apply_class_base_edits` writes the base as the record's `super` and the `Class` payload front's slot 0
(measured: both agree on all 2,310 non-root classes, 0 mismatches), appends a `Package`/`Class` import pair
when the new base is in another package (`resolve_class_ref`), and shifts the `ClassFlags` dword and closing
group offsets by the front's width change. A base in another package that the package never named also
changes the class's own dependency array, `ConfigName`/categories/`Within` (inherited from the new
ancestors), and descendants' copies of all four are rewritten from the plan's rows after the shipped fields
are checked against the shipped rule. `dependsOn(...)` appends a target's package to the dependency array
when the chain does not carry it (a writer's rule: no shipped class measures a `dependsOn` target outside
its chain; a target declared in two packages with neither in the chain is refused by name).

Measured through `tools/build.sh --target hybrid --emit --edit` (every stage PASS, nothing boots):

| edit | result |
|---|---|
| `Engine/AnimNotify_DestroyEffect` `extends AnimNotify` -> `extends Actor` (same package) | `Engine.u` 3,090,635 -> **3,090,627**; record/front `super` 374 (`AnimNotify`) -> **2** (`Actor`); class payload 103 -> 101, closing group 91..98 -> 90..96 (categories `Object` -> [], deps `Engine Core` unchanged); exactly **2** payloads differ (the Class and its `ScriptText`) |
| `Engine/AnimNotify_DestroyEffect` `extends AnimNotify` -> `extends StargatePlayer` (another package) | names 10,406 -> **10,409** (`stargategame`, `StargatePlayer`, `tweak_misc_stargateplayer`), imports 120 -> **122** (`Package stargategame` and `Class StargatePlayer`), `super` **-122**, class payload 103 -> 107, deps `Engine stargategame Core`, `ConfigName` `System` -> **`Tweak_Misc_StargatePlayer`**, categories []; `Engine.u` 3,090,635 -> **3,090,734**; exactly 2 payloads differ |
| `Engine/PlayerController` `DependsOn(Interactions)` -> `DependsOn(StargatePlayer)` (outside the chain) | names 10,406 -> **10,407** (`stargategame`), imports unchanged 120, deps `Engine Core` -> **`Engine Core stargategame`**, class payload 14,205 -> 14,208; 512 Function pairs and 19 State pairs moved by the text's length; `Engine.u` 3,090,635 -> **3,090,658** |
| `Engine/GameInfo` `config(Tweak_MP_GameModes)` -> `config(ProbeGameCfg)` (closing-group cascade across packages) | `Engine.u` 3,090,635 -> **3,090,648** (`GameInfo` Class + 172 Function pair shifts + `ScriptText`); `StargateGame.u` 3,031,678 -> **3,031,696** with names 8,029 -> 8,030 (`probegamecfg`) and exactly its **8** `Class` payloads differing (the `GameInfo` descendants `CTFGame`, `DeathMatch`, ...); manifest **16 identical + 2 expected edits** |
| `Engine/PlayerStats` `config(Stats)` -> `config(User)` (descendant in the same package) | `Engine.u` 3,090,635 -> **3,090,634**; `PlayerStats` and its descendant `PlayerStatCache` both read `ConfigName` **`User`** (the earlier build of this edit left `PlayerStatCache` at `Stats`); 2 Class payloads and 29 Function pair shifts |

`--check` drives `class_base_key`, `class_group_expect_v` under a base override, `plan_class_edits`' three
row sets and `load_group_cascade` on a synthetic chain. Determinism: the cross-package `extends` build ran
three times with the same `Engine.u` sha256 (`749bf6799b7c7d03...`); the cascade build's two packages are in
the PLAN note.

**What it does not prove.** Nothing boots (the disc experiment belongs to the runtime stream); a base change
that would make a body resolve a different member is compiled by the emitter against the new chain and
refused by name if the body no longer resolves; a `dependsOn` target declared in two packages with neither in
the chain is refused by name; a middle removal from the name table compiles since the last section of `docs/COMPILE.md`, a
`--add`/`--drop` of a declaration is still `--add`/`--drop`'s, and a **class rename compiles** in the section below.

## The class record chain places all 2,319 classes, and the last class Script compiles (measured 2026-12-17)

`inventory/class_record_bound.csv` bounds 2,204 classes; the other 115 had no row, so `class_record_chain.csv` did
not walk them and `class_script_emit.csv`, `rep_conditions.csv` and `uscript-classflags.py` all carried the same
hole. `tools/class-record-chain.py`'s `load_artifacts` now extends the bound from two committed artifacts:
`class_prefixes.csv`'s `prefix_end` (agrees with the bound's own on **2,204 of 2,204** rows the bound has) and
`class_group_rule.csv`'s closing-group `stop` as the block start (equal to the per-class defaults start on the
`defaults-start` rows and to the payload's lone `None` byte `payload - 1` on **338 of 338** `payload-terminator`
rows). `fill_bound` is a pure helper driven synthetically by `--check` (a row the bound has is never moved; an
empty prefix or stop is skipped).

| measure | before | after |
|---|---:|---:|
| `inventory/class_record_chain.csv` rows, all closing | 2,204 | **2,319** (the 2,204 existing rows are byte-identical) |
| the 115 added: `payload-terminator` / `defaults-start` | -- | 89 / 26; **114 carry no Script** (`script_len` 0), one (`Engine.Powerups`) has `script_len` 36, `script_store` 29, `store_head` 91 |
| `inventory/class_script_expand.csv` rows (exact) | 62 | **63** (63 of 63) |
| `inventory/class_script_emit.csv` (class `Script` byte-identical) | 62 of 63, 1 unlocated | **63 of 63**, 0 unlocated |
| `inventory/rep_conditions.csv` property condition fields | 315 agree, 3 unlocated | **318 of 318 agree**, 0 unlocated |
| `inventory/class_decl_words.csv` located | 2,204 yes / 115 no | **2,319 yes**, every `flags_ok` yes (witness located unique 2,319) |
| `inventory/class_flags_rule.csv`, per word (located / classes) | partial on 10 words | **located equals classes on all 16 words**, mask 0xCE07F5B, 0 bad |
| `inventory/class_defaults_chain_join.csv` rows | 2,204 | **2,319** (agree 1,981, empty-block 244, withheld 89, disagree 5 -- the five `no-block` classes whose co-located start was a coincidental parse) |

`Engine.Powerups`'s class `Script` is the 29 stored bytes `82 82 2d 01 6a 04 18 07 00 2d 01 74 01 16 18 0e 00 9a 39
3a 01 15 39 3a 24 04 16 16 47` at payload offset 25 (the declared expanded size 36 sits at 25 - 4), its
`ClassFlags` dword at offset 76. `make l1-ready` re-ran the whole emit cascade (445 s) with `uscript_emit.csv`
unchanged (11,689 identical -- the control).

Measured through `tools/build.sh --target hybrid --emit --edit Engine/Powerups=FILE` (every stage PASS, manifest
**17 identical + 1 expected edit**, nothing boots):

| edit (the one conditional `replication { }` entry) | result |
|---|---|
| `(Role==ROLE_Authority)` -> `(Role!=ROLE_Authority)` (same length, 270 s) | `Engine.u` 3,090,635 -> **3,090,635**, sha `8f059c3f...`; **2 payloads differ**: the `Class` (331 bytes, one byte at payload offset 42: `9a` -> `9b`, the stored Script's first token) and `ScriptText` (3,730 bytes); the 3 `0x20` property fields stay 0 |
| the same condition gains `&& bHidden` (+11 characters, 269 s) | `Engine.u` 3,090,635 -> **3,090,655** (+20), sha `2646f10c...`; the `Class` payload 331 -> **340** (declared script size 36 -> **47**, stored 29 -> **38**), `ScriptText` 3,730 -> **3,741**, and **15 `Function`/`State` pairs move by the text's +11** |

**What it does not prove.** Nothing boots (the built packages are the disc experiment's input); a middle removal from the name table compiles since the last section of `docs/COMPILE.md`, a
`--add`/`--drop` of a declaration is still `--add`/`--drop`'s, and a **class rename compiles** in the section below.


## A class rename compiles, and an edit removal gives back the shipped package byte for byte (measured 2026-12-17)

`tools/uscript-package.py`'s `uncompiled_edit_problem` admits a class declaration's **name** change and
`apply_class_name_edits` writes it: the export record's `name` index and the fifth (last) value of the Class
payload front `[Super][0][ScriptText][Children][Name]` are rewritten together, the new spelling reuses a
name-table entry when the table holds it or is appended carrying the **old entry's flags word** (package-owned
names set bits the modal `0x70010` does not: `Fire`'s seven class names read `0x4070010`), and the old entry
pops when it is the table's tail (`pop_name_tail`). Another class's text or an import row that still names the
old spelling refuses the rename by name -- a class rename is one class's text and record, as an enum/struct
rename is; cross-package imports are not rewritten (the 18 packages import only `Core`, `Engine` and `Gameplay`,
measured over their import tables, so a `Fire` or `IpDrv` class has no importer).

| edit (`tools/build.sh --target hybrid --emit --edit Fire/IceTexture=FILE`) | result |
|---|---|
| `class IceTexture` -> `class IceTextureX` | `Fire.u` 15,474 -> **15,495**, names 173 -> **174** (`IceTextureX` at 173 with flags **0x4070010**), export 81's name index 19 -> **173**, Class payload 92 -> **93** (the front's Name index widens 1 -> 2 bytes), exactly **2 payloads differ** (`Class` 81 and `ScriptText` 11, 1,531 -> 1,532); manifest **17 identical + 1 expected edit**, every stage PASS |
| the same package renamed back against the built 15,495-byte file as the base (`--text-dir`) | 15,495 -> **15,474**, sha256 `df7a73d4...` = the shipped `Fire.u` **byte for byte** (2 payloads resized, 7 texts written, 1 changed) |

**The name-table tail an `--edit` removal released is popped** (`pop_names_removed`): a removed member or
parameter name that is a token the edit removed from the class text, unreferenced by any export, import or
class text (`name_unreferenced`), and at the table's tail comes off -- a pending defaults name never appears in
the class text and is never a candidate. Measured add-then-remove on `IpDrv/MasterServerClient`'s `QueryData`:
`--edit` adding `var() int ProbeZed;` builds `IpDrv.u` 83,120 -> **83,186** (names 445 -> **446**, exports
534 -> **535**); removing it with the built package as the base gives **83,120**, names **445**, exports
**534**, sha256 `669c831b...` = the shipped `IpDrv.u` byte for byte. The earlier inline-`struct` row of this
page stood 42 bytes above the shipped file with the three appended names still in the table; the add-then-remove
round trip below, with the tail pop and the carried-pair fix, is exact.

**A carried scriptless `Function` payload's pair moves with the text too.** The round trip exposed it: a
`--drop` or cut sets `dropped_set`, which disables `place_payload`, so the **28** `Function` payloads `locate`
calls `scriptless` in `IpDrv` (the `0b 47` bodies a relay names) were carried with the old `(line, character)`
pair -- `IpDrv`'s `Stop` (76, 1373) and `LaunchAutoUpdate` (77, 1410) kept the added line's positions after
the line was removed. The carried branch now reads the six-value front off the current blob and writes the
pair `hr.derive` gives for the new text: both move to (75, 1351) and (76, 1388), the shipped values, and the
round trip's file is exact. `--check` drives `apply_class_name_edits` on a synthetic class (record name, Class
front, appended flags, the refusal when another class's text names it) and `pop_names_removed` (a removed
unreferenced tail name pops, a non-removed tail entry stays).

**What it does not prove.** Nothing boots; a middle removal from the name table compiles since the last section of `docs/COMPILE.md`, and a rename of a class another package imports or whose
name another package's text spells does not rewrite that package.

## More than one edit in one run: the cascade plan takes a spec per edit (measured 2026-12-17)

A run of several edits was broken by the cross-package cascade plan: `--flag-cascade-plan` is
`action="append"` in `tools/uscript-package.py`, and `tools/build.sh` passed every `--edit` spec to one
occurrence (`--flag-cascade-plan $edits`), so any invocation with two `--edit` flags died at the plan step
before the first stage (measured: `--edit StargateMenus/MainMenu=... --edit IpDrv/MasterServerClient=...`
answers `uscript-package.py: error: unrecognized arguments: IpDrv/...` and `FAIL flag-cascade-plan refused
the edit`, rc 2). The plan now gets one `--flag-cascade-plan` per spec (`cascade_specs=$(for e in $edits; do
printf -- '--flag-cascade-plan %s ' "$e"; done)`), and the same command builds. Every multi-edit run below
passes every stage and names only the touched packages as expected diffs at `package-check` and the
manifest.

| run (`tools/build.sh --target hybrid --emit`) | identical + expected | files written (source -> built, sha prefix) | seconds |
|---|---:|---|---:|
| `--edit StargateMenus/MainMenu` + `--edit IpDrv/MasterServerClient` (`QueryData` +`var() int ProbeTwo;`) | 16 + 2 | `StargateMenus.u` 285,884 -> 285,886 (`be637e55`), `IpDrv.u` 83,120 -> 83,186 (`8a7f6c48`) | 39 |
| `--edit Engine/Texture` (`-safereplace`; plan names `Engine Fire`) + `--edit StargateMenus/MainMenu` | 15 + 3 | `Engine.u` 3,090,635 -> 3,090,621 (`d21420e4`), `Fire.u` 15,474 -> 15,474 (`7a10f914`), `StargateMenus.u` 285,884 -> 285,886 | 267 |
| `--edit StargateMenus/MainMenu` + `--edit StargateMenus/ChapterList` (`i=0` -> `i=2`) | 17 + 1 | `StargateMenus.u` 285,884 -> 285,887 (`b87076b6`) | 36 |
| `--edit StargateMenus/MainMenu` + `--drop Engine/Pawn.var:HitFxTicker` | 16 + 2 | `StargateMenus.u` 285,886, `Engine.u` 3,090,635 -> 3,090,554 (`3e0adb8b`) | 270 |
| `--add IpDrv/MasterServerUplink.var:ProbeA` + `--add StargateMenus/ChapterList.var:ProbeB` | 16 + 2 | `IpDrv.u` 83,120 -> 83,179 (`c6a20c51`), `StargateMenus.u` 285,884 -> 285,942 (`8482ccaa`) | 37 |
| `--add IpDrv/MasterServerUplink.var:ProbeA` + `--add IpDrv/ServerQueryClient.var:ProbeB` | 17 + 1 | `IpDrv.u` 83,120 -> 83,238 (`98555c27`) | 32 |
| `--drop IpDrv/MasterServerUplink.enum:EServerToMaster` + `--drop StargateMenus/SinglePlayerNewGame.DoNo` | 16 + 2 | `IpDrv.u` 83,120 -> 82,932 (`ddd85950`), `StargateMenus.u` 285,884 -> 285,782 (`39a93cf5`) | 37 |
| `--add IpDrv/MasterServerUplink.var:ProbeA` + `--drop StargateMenus/SinglePlayerNewGame.DoNo` | 16 + 2 | `IpDrv.u` 83,179 (`c6a20c51`), `StargateMenus.u` 285,782 (`39a93cf5`) | 38 |
| `--edit StargateMenus/MainMenu` + `--default-edit IpDrv/MasterServerUplink.MSUPropText="Advertise Server X"` | 16 + 2 | `StargateMenus.u` 285,886 (`be637e55`), `IpDrv.u` 83,120 -> 83,122 (`6aad968f`) | 38 |

**The bytes do not depend on which edits share the run.** `StargateMenus/MainMenu`'s `StargateMenus.u` is sha
`be637e55c4d3fda31eee9026555ef987b2dd46793b38ae2b659159e46850ad4f` in three different multi-edit
compositions and in the one-edit build of the section above, and `IpDrv/MasterServerUplink.var:ProbeA`'s
`IpDrv.u` is `c6a20c51...` beside a second add in `StargateMenus`, beside two adds in `IpDrv`, and beside a
drop in `StargateMenus`. The cascade + edit run is the one that exercises the fixed plan with a non-empty
cascade: `Engine/Texture` -`safereplace` still plans `Engine Fire` (11 descendants; `Engine.u` 3,090,621
matches the single-edit build) while the second edit adds `StargateMenus` to `--only`.

**What it does not prove.** Nothing boots (the edited packages are the disc experiment's input); a middle
removal from the name table and a cross-package rename stay refused (the section above).

## A released name entry is removed wherever it sits, and every name index moves with it (measured 2026-12-17)

The name table is a position like every other index, so a drop or an edit could take a name entry back only at
the table's tail (`pop_names_removed`/`pop_name_tail`): the inline-struct add-then-remove round trip stood **42
bytes** above the shipped `IpDrv.u` in the section above (8 bytes at this head -- the entry `A` survived because
the old text check matched the English article "a" case-insensitively). `tools/uscript-package.py` now records
every released name as a candidate (`_note_cut_names` for the export records a cut removes, and
`pop_name_tail`/`pop_names_removed` for the rest) and `prune_names` removes the unreferenced ones **wherever they
sit** at the end of `rebuild_package`, shifting every later name index.

`collect_name_sites` walks every name-index site a package carries and counts a region it cannot parse rather
than guessing: **228,443 sites over the 18 packages, 0 unread** -- 80,249 table fields (export names and an
import's three names), 15,522 fronts, 4,239 property Categories, 10,796 class closing-group fields, 1,626
`Enum` entries, 81,732 defaults tags + 15,767 struct type names + 184 `Name` array elements (class and
subobject blocks), 18,002 stored-script name operands (`VirtualFunction`, `NameConst`, `GlobalFunction`, the
second `DelegateFunction` operand) and 326 state label-table / `GotoLabel` entries. A name any surviving site
still names is kept; a name index whose compact encoding would change width refuses the whole prune rather than
resizing a payload.

Measured through `tools/build.sh --target hybrid --emit` (every stage PASS, manifest 17 identical + 1 expected
edit, nothing boots):

| build | result |
|---|---|
| `--edit IpDrv/MasterServerClient`: add the inline-struct member (83,370), then remove it on that built file | **`IpDrv.u` 83,120 bytes, sha256 `669c831b...` = the shipped file byte for byte** (names 448 -> 445 removed in one prune; was 83,128 at this head), the 42-byte residue row above closed |
| `--drop IpDrv/TcpLink.var:SendFIFO` | `IpDrv.u` 83,120 -> **83,014** (was 83,029): name entry `SendFIFO` removed at index **283**, **381** surviving exports' name indices moved down; imports unchanged, surviving export names align with the shipped table minus the two cut records |
| `--edit IpDrv/MasterServerUplink` (remove `var string Guid;` from struct `MD5UpdateData`) | `IpDrv.u` 83,120 -> **83,061**; `Guid` **index 233** removed and payload name sites above it shifted (a defaults tag 248 -> 247), unread 0; the name table equals the shipped table minus `Guid` |

`tools/uscript-package.py --check` drives `prune_names` on a synthetic package: a front-shifting removal, a
name a front still names kept, an add's `name_floor`-bounded token candidate and its removal once the floor is
gone.

**What it does not prove.** Nothing boots (the edited packages are the disc experiment's input); a shift that
would change a compact index's width (64 or 16,384 boundary) refuses the prune by name, and cross-package
importers or texts of a renamed class stay refused -- the import-row-only case above is
written now.


## A class rename cascades to an importing package that names it only in an import row (measured 2026-12-17)

The rename section above stopped at the package border: another package that imports the class names the old
spelling in **its own** name table (a `Class` import's `name` field is an index into the importer's table and
its owner package is the class's package). `tools/uscript-package.py` gains `plan_rename_cascade`
(`--rename-cascade-plan PACKAGE/CLASS=FILE --rename-cascade-out CSV`, run by `tools/build.sh` from its existing
plan step with `--dump SYSTEM`; its package line now carries the importers into `--only` and the expected-diff
list) and `apply_import_renames` (`--rename-cascade CSV`, stage 6). An importer joins the cascade when its class
texts never spell the old identifier and the import row is the only site naming that name-table entry
(`collect_name_sites`); the entry's string is then replaced **in place** and its index and flags word stand, so
the import table and every payload need no write. A text that still spells the identifier, a second site naming
the entry, a second import row, or a table that already holds the new spelling refuses by name.

| census over the 18 packages | count |
|---|---:|
| foreign class-import targets (`Class` import whose owner package is not the importer) | 503 |
| at least one importer's class text names the class (refused by name, the texts listed) | 394 |
| importer texts silent | 109 |
| of those, the import row is the entry's only site -- written by the cascade | **99** |
| importer texts silent, the entry named by 2-15 other sites -- refused | 10 |

Measured through `tools/build.sh --target hybrid --emit --edit Sharpeffects/SE_HOL_BurnLoop=FILE` (`class
SE_HOL_BurnLoop` -> `class SE_HOL_BurnLoopX`; `StargateContent` is its only importer, its texts are silent and
name index 3649 is the entry's only site; every stage PASS, manifest **16 identical + 2 expected edits**,
nothing boots):

| result | measurement |
|---|---|
| `Sharpeffects.u` | 365,841 -> **365,864** bytes; names 856 -> **857** (`SE_HOL_BurnLoopX` appended at index 856 with the entry's flags `0x70010`, read back on export 355's record and its Class front, the class now `Class SE_HOL_BurnLoopX`); the old entry at 349 **stays** -- the prune walk cannot key a renamed class's closing group (`name_prune_unread {'class-group': 1}`) |
| `StargateContent.u` | 1,743,988 -> **1,743,989** bytes: exactly one name entry, index **3649** `SE_HOL_BurnLoop` -> `SE_HOL_BurnLoopX`, flags 458,768 unchanged; names 6,970 and imports 2,796 identical, every export's record offset +1 (the table one byte longer), all payloads and pairs identical (1,834 pairs exact) |
| determinism | two runs of the same command: `Sharpeffects.u` sha256 `4da84416...`, `StargateContent.u` `1d2a6a6d...` both times |

What stays refused is measured: renaming `Engine.Actor` fails the plan naming 12 importer packages and a text
that spells it in each (`AmbientCreatures`, `GUI`, `GamePlay`, `IpDrv`, `Sharpeffects`, `StargateContent`,
`StargateGame`, `StargateMenus`, `StargateVehicles`, `Stargateeffects`, `UWindow`, `UnrealEd`); an importer
whose entry 2-15 other sites name refuses on the site count. **Updated 2026-12-18:** the closing section
rewrites an importer's class text at its class references and splits a shared entry; the census now reads
**473 of 503** targets writable (`tools/rename-cascade-census.py`), the 30 left naming classes the owner
package exports no `Class` for (`refused:no-export`), and `Engine.Actor` builds there.

**What it does not prove.** Nothing boots (the edited packages are the disc experiment's input). An importer's
class text that spells the old identifier was refused here; the next section writes that case, the renamed
package's old name entry is pruned there, and a shift that would change a compact index's width still refuses
the prune by name.


## A class rename rewrites the importing texts, prunes the old name entry, and fixes the prune read-back (measured 2026-12-17)

A rename is the declaration's own name, and the previous section stopped wherever anything else spelled it:
an importer whose class text named the old identifier was refused, and the renamed package kept its old
name-table entry because `collect_name_sites` could not key a renamed class's closing group. Three changes
close that residue.

`tools/uscript-package.py`'s `rewrite_rename_text` rewrites a class text **token-aware** through
`tools/uscript-lex.py`: `ident` tokens equal to the old spelling (UnrealScript is case-insensitive) and
`quoted` tokens whose inner spelling is exactly it (`class'Old'`, `IsA('Old')`) change; comments and
double-quoted strings stay as they are (a compiler does not rewrite them). `rename_stray_strings` refuses a
text whose **double-quoted** string still names the class rather than leaving it stale (**updated
2026-12-18:** no longer a blocker -- the closing section admits it with the string left unchanged).
`plan_rename_cascade`
now admits a spelling importer (rows carry a `texts` count) and refused an owner package whose **own**
other class text named the class (a base rename whose same-package descendants still spell it, e.g.
`Fire.FractalTexture`'s `FireTexture`/`IceTexture`/`WaterTexture`; **updated 2026-12-17:** the closing section
of this page rewrites those texts instead). `apply_import_text_rewrites` runs after
the tree's text pass: it writes the rewritten `ScriptText` payload and sets `new_texts`, so the Function and
State pair loops move their declarations' `(line, character)` pairs exactly as an `--edit` would. The
importer's name-table entry is still renamed **in place** (`apply_import_renames`), so every compiled name
index in its bodies resolves to the new spelling without moving -- body bytes stay the emitter's.

`apply_class_name_edits` records the renamed class's shipped spelling (`class_group_alias`), which
`collect_name_sites` uses to key its closing group, so `prune_names` now drops the old name entry. It also
records `class_name_alias`: the emitter's rows and the tree texts are keyed by the **shipped** class name, so
the body lookup and the pair-loop text lookup use that name for the renamed class (a renamed class with
functions failed `no emitted body for X` without it). And `prune_names` now refreshes the recorded bodies and
defaults streams it shifted (`st["written"]` / `st["defaults_written"]`, handed to it before the prune):
previously the read-back compared a shifted script/defaults stream against the pre-shift bytes it recorded
(`export 545 reads back 87 bytes, wrote 87`, two defaults streams reported missing at their offsets).

| census over the 18 packages (`$WORK/census_rename.py`) | count |
|---|---:|
| foreign class-import targets (`Class` import whose owner is another package; 1,117 import rows) | 503 |
| importer-target pairs whose text spells the class in a token (rewritten) | 452 (3,363 tokens) |
| pairs refused because a double-quoted string names it | 27 |
| pairs refused because another site names the name index (`collect_name_sites` count != 1) | 363 |
| pairs text-silent (the previous section's case) | 275 |
| targets with at least one token-spelling importer | 334 |
| targets newly writable (every importer pair good, no owner other-text spelling) | 110 |
| all writable targets (including the silent case) | 181 |

Measured through `tools/build.sh --target hybrid --emit --edit UWindow/UWindowListBox=$WORK/ren/UWindowListBoxX.uc`
(`class UWindowListBox` -> `class UWindowListBoxX`; plan rows `UDebugMenu` texts=1, `UPreview` texts=1;
every stage PASS, manifest **15 identical + 3 expected**, two runs the same sha256, nothing boots):

| result | measurement |
|---|---|
| `UWindow.u` | 652,275 -> **652,277** bytes; names 1388 -> 1388 (old index 438 removed, `UWindowListBoxX` appended at 1387), export 218 `Class UWindowListBoxX`, 731 functions written, 78 texts (1 changed, 1 resized), pairs 712 exact + 19 shifted by the text's +1 |
| `UDebugMenu.u` | 402,839 -> **402,841** bytes; `UDebugMapListBox`'s text `extends UWindowListBox;` -> `extends UWindowListBoxX;` (1,445 chars), 157 functions written, pairs 156 exact + 1 shifted |
| `UPreview.u` | 734,635 -> **734,639** bytes; `UPreviewMapListClient`'s text (`var UWindowListBox MyMaps;`, `UWindowListBox(CreateControl(class'UwindowListBox',...))`) -> `UWindowListBoxX` (3,291 chars, the quoted literal by its token), 13 functions written, pairs 9 exact + 4 shifted (+3 by the text's length, 1 otherwise) |
| determinism | two runs of the same command: `UWindow.u` sha256 `110a34c5...`, `UDebugMenu.u` `225804fe...`, `UPreview.u` `a7921b92...` both times |

The rename that exposed the prune read-back (`--edit Sharpeffects/SE_HOL_BurnLoop=FILE`, `StargateContent`
its only text-silent importer) now writes `Sharpeffects.u` 365,841 -> **365,843** bytes (was 365,864 with the
old entry kept): names 856 (old `SE_HOL_BurnLoop` at 349 removed, `SE_HOL_BurnLoopX` appended at 855), export
355 `Class SE_HOL_BurnLoopX`, all 40 functions and 158 texts written, and `StargateContent.u` 1,743,989 sha
`1d2a6a6d...` unchanged; every stage PASS, manifest 16 identical + 2 expected.

**What stays refused** (updated 2026-12-17: the closing section of this page rewrites an owner's own other
texts and keeps a width-changing name entry; **updated 2026-12-18:** a double-quoted string is left alone and
a name index another site names is split into class references and unrelated sites, see the closing section
-- 430 of 503 targets writable; **updated later 2026-12-18:** 473 of 503, the 30 refused being imports with no
owner `Class` export, and `Engine.Actor` builds there). `Engine.Actor`'s rename (12 importer packages). A
shared index whose importer text spells the old identifier stays refused there. An owner package's own other
class text no longer refuses, and a shift that would change a compact index's width no longer refuses
either -- the prune keeps that entry (124 of the 503 targets). Nothing boots: the edited packages are the
disc experiment's input.

## An owner package rewrites its own other class texts on a class rename (measured 2026-12-17)

The last rename refusal on this page was an owner package whose own other class text names the renamed
class -- `Fire.FractalTexture`, spelled by its three subclasses `FireTexture`, `IceTexture`, `WaterTexture`.
`plan_rename_cascade` now tests the owner's other texts with the same `rewrite_rename_text` it applies to an
importer (no double-quoted string naming the class, a clean lex) and writes an **owner row** (`package ==
owner`); `apply_import_text_rewrites` rewrites those texts at stage 6, the renamed class's own text is left
as the `--edit` wrote it (a `var(Old)` category or a quoted name in it is the edit's own text, and the
name-index sites it compiles to keep the old entry the prune would drop), and `apply_class_name_edits`
admits the other texts it is going to have rewritten. `apply_import_text_rewrites` no longer takes the
owner's `texts` lookup by a lowercased key in a map keyed by the shipped spelling, so the rewritten texts are
counted again (`texts_changed` / `texts_resized`).

A second change was needed to let the rename finish. `prune_names` used to **refuse** whenever removing a
released name would move a later site across a compact-index width boundary (63/64, 8191/8192). In `Fire.u`
(173 names) releasing `FractalTexture` at index 27 shifts a site holding index 64 to 63, which is 2 bytes ->
1 (`sd.write_index(64)` is 2 bytes, `63` is 1). The prune now **keeps** a candidate whose removal would change
any site's width (`name_prune_kept_width`) and removes the rest; `Fire`'s old entry stays at 27 unreferenced
and `FractalTextureX` is appended at 173.

| census over the 18 packages (`$WORK/census_owner.py`) | count |
|---|---:|
| classes | 2,319 |
| whose own package's other class texts name it (a token) | 866 |
| rewriteable (no double-quoted string naming it) | 801 |
| ... also carrying a double-quoted string naming it | 65 |
| foreign class-import targets (`Class` import whose owner is another package) | 503 |
| writable after this change | **383** (was 181) |
| newly writable through the owner's own texts | **202** |
| still refused: a name index another site names | 363 |
| still refused: an owner text carries a string literal naming the class | 87 |
| still refused: an importer text carries a string literal | 27 |

Measured through `tools/build.sh --target hybrid --emit --edit Fire/FractalTexture=$WORK/ren/FractalTextureX.uc`
(plan rows `Fire` owner texts 3, `Editor` importer texts 1; every stage PASS, manifest **16 identical + 2
expected edits**, nothing boots):

| result | measurement |
|---|---|
| `Fire.u` | 15,474 -> **15,502** bytes; names 173 -> 174 (old `FractalTexture` at 27 kept by the width rule, `FractalTextureX` at 173); 7 texts: **4 changed / 4 resized** (the edited class's text +1 and `FireTexture`/`IceTexture`/`WaterTexture` `extends FractalTextureX` +1 each); 5 payloads resized (4 texts + the Class front: its Name index 27 -> 173, 1 byte -> 2) |
| `Editor.u` | 457,514 -> **457,516**; 1 text rewritten (token), 1 payload resized, pairs shifted 1 |
| determinism | two runs the same sha256: `Fire.u` `5c57a70c...`, `Editor.u` `330e90da...` |
| rename back (`Fire/FractalTextureX` -> `FractalTexture` on the built files as the base) | `Fire.u` **15,474** sha256 `df7a73d4857dd21e...` and `Editor.u` **457,514** sha256 `b2c2608b5ab47f65...` = the shipped files byte for byte; plan rows Fire owner texts 3 + Editor importer texts 1 |
| `Editor/BrushBuilder` -> `BrushBuilderX` (owner row only, no importer) | `Editor.u` 457,514 -> **457,547** (+33); names 299 -> 300 (old `BrushBuilder` at 49 **kept** -- its two property-category sites name it; `BrushBuilderX` appended at 299); **10** subclasses' texts rewritten (`extends BrushBuilderX`), 11 texts changed/resized, 12 payloads resized, 33 pairs shifted; the renamed class's own text keeps its `var(BrushBuilder)` categories |

`tools/uscript-package.py --check` drives the new rules synthetically: `apply_class_name_edits` admits a
rename whose other text names the class with `allow_text_rewrite=True` (and refuses one whose double-quoted
string names it), and `prune_names` keeps a candidate whose removal would move a site holding 64 to 63.

**What stays refused** *(updated 2026-12-18: double-quoted strings no longer block, and a shared name index
is split into class references and unrelated sites; see the closing section)*: a shared name index whose
importer text spells the old identifier (73 targets, `Engine.Actor` among them; **updated later 2026-12-18:**
none -- the closing sections read 473 of 503 targets writable and `Engine.Actor` builds, the 30 refused being
imports with no owner `Class` export). A name entry the width rule
keeps (or a `var(Old)` category names) stays in the table as an unreferenced/renamed survivor -- the prune
never renumbers across a compact width (171 targets' old name entry sits where removing it crosses a compact
width, 124 of them with no other site naming it). Nothing boots: the edited packages are the disc
experiment's input.


## A class rename's string literal and shared name index: the append mode and the split (measured 2026-12-18)

The last two refusals on this page's rename cascade were a double-quoted string literal and a name index
another site also names. Both are settled by reading the site rather than the spelling:

* **A double-quoted string is not a name-index site.** The shipped script stores a string literal as a
  NUL-terminated `str` operand in the bytecode (`tools/uscript-dis.py`'s `_spans_with_op` pattern `str`),
  not in the name table, and a compiler leaves strings alone. `rewrite_rename_text` already leaves string
  tokens untouched, and `rename_stray_strings` no longer blocks a rename (it remains a census helper).
  The `class Other ... log("Probe")` `--check` fixture is admitted with its string unchanged.
* **The other name-index sites are classified, not counted.** `split_import_name_sites` separates a site
  that names the class (the class import row's `name`, another import row's `class` field whose
  `class_package` is the owner package) from an unrelated identifier sharing the spelling (another
  import row's `name` of a non-`Class` type, an export's name, a property Category, a closing-group
  value, a defaults tag, a script operand). Where every site is a class reference the importer's entry
  is still renamed **in place**; `Engine/Combiner` was the one-site-count refusal that case uncovered.
* **An unrelated sharing site takes the append mode.** When the table also holds an unrelated identifier
  with the same spelling and the importer's texts never spell the old identifier, the writer appends
  the new spelling (reusing an entry that already holds it) and moves only the class references to the
  new index, leaving the old entry for the unrelated sites; the released index is recorded as a prune
  candidate (`name_cand_idx`).

Census over the 18 packages (from the shipped System directory): **430 of 503** foreign class-import
targets are now writable -- the previous rule's 383, rescored without colliding with an existing `OldX`
name, reads 373; **57 newly writable** -- **428 by in-place** and **2 by append** (`Core.State`,
`GUI.GUI`), with **73 refused** because a name index is shared by an unrelated site *and* an importer text
spells the old identifier. The 73 keep the named refusal (`... is shared by ... and ...'s text spells
it`); top families are `import.name(ObjectProperty)` (a property named like the class), `export.name`,
`payload:script-name`, `payload:property-category` and `class-group`.

Measured through `tools/build.sh --target hybrid --emit --edit` (every stage PASS, nothing boots, two runs
with the same sha256):

| edit (what it exercises) | result |
|---|---|
| `GamePlay/SP_Trigger` -> `SP_TriggerTmpX` (the importer was refused for a string literal in `StargateContent`'s text) | `GamePlay.u` 334,722 -> **334,670** (`31e5ed69...`), `StargateContent.u` 1,743,988 -> **1,744,012** (`e0c9e93e...`); manifest **16 identical + 2 expected**; both runs equal |
| `Engine/Combiner` -> `CombinerTmpX` (the importer's name index had 2 sites, both class references) | `Engine.u` 3,090,635 -> **3,090,635** (`9f5c89f7...`), `StargateGame.u` 3,031,678 -> **3,031,690** (`05396e2c...`); manifest **16 + 2**; both runs equal |
| `GUI/GUI` -> `GUIClassTmpX` (append mode: `StargateMenus` shares `GUI` with category sites and an `import.name(Package)` row and spells it in no text) | `GUI.u` 658,290 -> **658,131** (`1aba6058...`), `StargateMenus.u` 285,884 -> **285,903** (`66736255...`); manifest **16 + 2**; both runs equal |

**What was refused at this point.** A shared name index whose importer text spelled the old identifier (73
targets) was refused because the text rewrite could not tell a class token from a same-named
property/function/category token; the closing section classifies those positions and makes all 503 targets
plan. A rename that takes the width of a compact index across a boundary still keeps the name entry (the
prune never renumbers across a compact width). Nothing boots: the edited packages are the disc experiment's
input.


## A shared name index appends and rewrites only class tokens (measured 2026-12-18)

The section above left **73 of 503** foreign class-import targets refused: the name entry they import was
also named by an unrelated site (an imported property, an export's name, a category, a defaults tag, a
script operand or a class-group value) **and** the importer's class text spelled the old identifier. The
refusal was about the text, not the container: `rewrite_rename_text` rewrote every ident or quoted token
with the spelling, so a shared entry could not append without also changing a member, variable, state name
or function that only shares the spelling.

`tools/uscript-package.py`'s `_class_ref_marks` now classifies the tokens of a class text by position: a
class **reference** is `extends`/`within`, a type (`var`/`local`/parameter/return, `array<X>`/`class<X>`), a
one-argument cast (the emitter's own arity rule; a same-named one-parameter function makes it a call), a
`class'X'` literal, an `X'Name'` object literal, or `X.default`/`X.static`. A member access (`.X`), a
local/parameter/property called `X`, a multi-argument call, an inline `enum X` or `struct X` name, a quoted
state/name string and anything in a comment or double-quoted string are not class references and stay as
written. `rewrite_rename_text` rewrites only the marked tokens, and `apply_class_name_edits` likewise lets
an **owner** package share its renamed class's old name entry: the class takes the new entry, the unrelated
export/import keeps the old one, and the old index is recorded as a prune candidate (the prune keeps it
while any site names it).

`tools/rename-cascade-census.py` (`make rename-cascade-census`, `inventory/rename_cascade_census.csv`)
measures the whole population from the 18 packages: **503 targets -- 473 writable (406 inplace, 26 append,
41 mixed), 30 refused `no-export`** (several importers, some sharing an entry and some not); **75 targets**
share a name entry with an unrelated site (the 2 already in append mode plus the 73 refused), the importers'
texts carry **9,545 class tokens** (rewritten) beside **9,298 unrelated tokens** (left alone), the owner
packages' other texts carry class references in **2,050 class texts**, and **52** owner packages share the
old entry with another export or import. **Corrected 2026-12-18 (later):** the 503 rows included **30
imports of a `Class` the owner package exports none of** -- Core's 21 native class names (`ArrayProperty`,
`BoolProperty`, `Class`, `Enum`, `State`, `Struct`, `TextBuffer` ...) and Engine's 9 (`Font`, `Level`,
`Mesh`, `MeshAnimation`, `Model`, `NetConnection`, `StaticMesh`, `VertMesh`, `Viewport`) -- which carry no
`Class` export and so no declaration to rename; the census now refuses them `no-export` instead of planning
their import rows, and adds `old_index` (the owner's name index for the class) and `width_cross` (1 when
removing that entry would shift a site across a compact-index width): **171 of the 503 targets** carry a
width-crossing old entry, **124** of them with no other site naming it (the entries the prune keeps)
*(corrected in the next section: with `owner_shared` counting every owner name site, 122 of the 171 are
shared and 49 are the clean width-only bucket; owner_shared is 170, not 52)*.

Measured through `tools/build.sh --target hybrid --emit --edit` (every stage PASS, manifest **16 identical +
2 expected**, nothing boots):

| edit | result |
|---|---|
| `Engine/Speech` -> `SpeechX` | `Engine.u` 3,090,635 -> **3,090,651** (names 10,406 -> 10,407; export 16,589 `Class SpeechX`, export 11,588 `Function Speech` kept); `StargateGame.u` 3,031,678 -> **3,031,717** (import 43 `Class Speech` -> `SpeechX`, its `ObjectProperty Speech` exports kept; `SGVoicePackExtended` +9 and `StargateVoicePack` +17 tokens, including one `class'Speech'` literal; the 31 and 51 remaining `Speech` tokens are parameter/member uses) |
| `Engine/AmbientSound` -> `AmbientSoundX` | `Engine.u` 3,090,635 -> **3,090,657** (export 150 `ObjectProperty AmbientSound` kept, export 17,710 `Class AmbientSoundX`, names +1); `GamePlay.u` 334,722 -> **334,750** (import 27 moved, import 77 `ObjectProperty AmbientSound` kept; `ACTION_FadeOutAmbientSound` +2 and `ACTION_PlayAmbientSound` +7; the 1 and 6 remaining old tokens are `.AmbientSound`, `var sound AmbientSound` and `@AmbientSound`) |
| `Engine/SVehicle` -> `SVehicleX` (a mixed target: owner rewrite + one importer appending + one in-place) | `Engine.u` 3,090,635 -> **3,090,656** (names 10,406 -> 10,407; export 2,026 `Class SVehicleX`; `CheatManager` +2 and `Pawn` +1 tokens); `StargateGame.u` 3,031,678 -> **3,031,700** (import 194 moved; 4 texts +3/+1/+2/+1; 1 remaining old token is a variable use); `StargateVehicles.u` 498,874 -> **498,875** (import 69 renamed in place, 0 text changes, names 1,848 unchanged) |

**What it does not prove.** Nothing boots; the edited packages are the disc experiment's input. A census row
is the planner's admission (`_class_ref_marks` + `split_import_name_sites`), not a build of each of the 503
targets; three targets are built above (two single-importer append-mode and one mixed with an owner-text
rewrite, an appended importer and an in-place importer). A rename whose prune would move a compact width
still keeps the old name entry, and an importer's bodies resolve class references by object record, so the
importer's rewritten text moves only its `ScriptText` payload and its `(line, character)` pairs.


## Engine.Actor renames, the census refuses 30 imports with no class export, and the width residue is 171 (measured 2026-12-18)

`Engine.Actor` was the refusal every earlier rename section on this page named: 12 importer packages, 852
class-reference tokens in their class texts, 129 `Engine` texts naming it and its `Engine` name entry shared
with another export. It builds through `tools/build.sh --target hybrid --emit --edit Engine/Actor=FILE`
(`class Actor` -> `class ActorX`, the edit being the shipped text with its declaration line rewritten;
every stage PASS, nothing boots): manifest **5 identical + 13 expected** (`Core`, `Editor`, `Fire`,
`UDebugMenu`, `UPreview`). The plan (`rename-cascade.csv`, 13 rows) is the owner row (`Engine`, 129 texts)
and twelve importer rows -- seven **inplace** (`AmbientCreatures` 7 texts, `IpDrv` 1, `Sharpeffects` 7,
`StargateMenus` 2, `StargateVehicles` 23, `Stargateeffects` 6, `UnrealEd` 1) and five **append** (`GUI` 1,
`GamePlay` 55, `StargateContent` 101, `StargateGame` 115, `UWindow` 1): **449 texts** rewritten, 0 functions
missing or carried.

| package | bytes | written | pairs |
|---|---:|---|---|
| `Engine.u` | 3,090,635 -> **3,091,179** | 3,842 functions, 3,398 emitted, 130 texts changed/resized, 131 payloads resized | 1,023 exact, 2,819 shifted |
| `StargateGame.u` | 3,031,678 -> **3,032,061** | 3,273 functions, 3,256 emitted, 115 texts, 115 resized | 460 exact, 2,813 shifted |
| `StargateContent.u` | 1,743,988 -> **1,744,256** | 1,834 functions, 1,834 emitted, 101 texts, 101 resized | 648 exact, 1,186 shifted |
| `UWindow.u` | 652,275 -> **652,288** | 731 functions, 1 text, 1 resized | 628 exact, 103 shifted |
| `StargateVehicles.u` | 498,874 -> **498,929** | 549 functions, 545 emitted, 23 texts, 23 resized | 211 exact, 338 shifted |
| `GamePlay.u` | 334,722 -> **334,860** | 382 functions, 55 texts, 55 resized | 137 exact, 245 shifted |
| `Sharpeffects.u` | 365,841 -> **365,854** | 40 functions, 7 texts, 7 resized | 12 exact, 28 shifted |
| `AmbientCreatures.u` | 73,342 -> **73,357** | 97 functions, 7 texts, 7 resized | 22 exact, 75 shifted |
| `Stargateeffects.u` | 131,482 -> **131,495** | 58 functions, 6 texts, 6 resized | 37 exact, 21 shifted |
| `IpDrv.u` | 83,120 -> **83,122** | 111 functions, 83 emitted, 1 text, 1 resized | 95 exact, 16 shifted |
| `StargateMenus.u` | 285,884 -> **285,889** | 334 functions, 2 texts, 2 resized | 327 exact, 7 shifted |
| `GUI.u` | 658,290 -> **658,303** | 800 functions, 719 emitted, 1 text, 1 resized | 798 exact, 2 shifted |
| `UnrealEd.u` | 17,588 -> **17,590** | 0 functions, 1 text, 1 resized | 0 |

A repeat of the same command (618 s) wrote the same eighteen sha256s (5 identical, 13 expected);
`Engine.u` was `85aa2a89c5e35aa62e928a720f16f96ad0596ed5d5fddcfc872fbb3b3445ec2f`, 3,091,179 bytes, twice.

**The census was over-counting by 30.** `tools/rename-cascade-census.py` read **503 targets, 0 refused** in
the section above; its owner lookup (the owner package's `Class` export for the target's name) failed on
**30 of the 503**. They are Core's 21 native class names (`ArrayProperty`, `BoolProperty`, `Class`,
`ClassProperty`, `Const`, `DelegateProperty`, `Enum`, `FloatProperty`, `Function`, `IntProperty`,
`NameProperty`, `ObjectProperty`, `Package`, `PointerProperty`, `Property`, `State`, `StrProperty`, `Struct`,
`StructProperty`, `TextBuffer`) and Engine's 9 (`Font`, `Level`, `Mesh`, `MeshAnimation`, `Model`,
`NetConnection`, `StaticMesh`, `VertMesh`, `Viewport`): `Class` imports whose owner package carries no export
of that name (Core's `Class` exports are its 7: `Object`, `Commandlet`, `Time`, `SimpleCommandlet`,
`Locale`, `HelloWorldCommandlet`, `Subsystem`), so there is no class declaration to rename. The census now
records them `mode=refused:no-export` and reads **503 targets, 473 writable -- 406 inplace, 26 append, 41
mixed -- 30 refused**. Beside `mode` it now carries `old_index` (the owner package's name index for the
class) and `width_cross` (1 when removing that entry would change a site's compact-index width over the
sites `collect_name_sites` walks -- `prune_names`' own predicate): **171 of the 503 targets** have
`width_cross` 1, and **124** of those have no other owner site naming the entry (`owner_shared` 0), so the
prune keeps the old class-name entry instead of renumbering across the width *(corrected in the next
section: **122** are shared and **49** have no other owner site once the field counts every owner name
site, not just export/import names)*.

**The width-kept prune builds.** `Fire/WetTexture` -> `WetTextureX` (census row
`fire,wettexture,1,inplace,0,,0,0,0,0,22,1`: one import row, no texts spell it, old index 22 and
`width_cross` 1; every stage PASS, manifest **16 identical + 2 expected**, nothing boots): `Fire.u` 15,474
-> **15,495** bytes -- names 173 -> **174** (`WetTexture` **stays** at 22, `WetTextureX` appended at 173),
export 78 `Class WetTextureX` (name index 22 -> 173, Class payload 93 -> 94), one text changed/resized --
and `Editor.u` 457,514 -> **457,515**: import 41 `WetTexture` -> `WetTextureX` renamed in place (name index
170 stands), names 299 -> 299 (the one-byte longer string), **no payload differs**, 37 functions and 37
pairs exact. A rename with `width_cross` 0 prunes the old entry instead (the earlier `UWindow/UWindowListBox`
build: names 1388 -> 1388, old index 438 removed, `uwindow,uwindowlistbox,...,438,0`). *(Corrected 2026-12-20: the keep came from the renamed class's
closing group being unread, and `Fire/WetTexture` now renames in place -- `Fire.u` 15,474 -> 15,476,
names 173 -> 173, old index 22 holds `WetTextureX`; see the closing section.)*

**What it does not prove.** Nothing boots; the edited packages are the disc experiment's input. A census row
is still the planner's admission, not a build of each of the 473 writable targets -- seven are built across
this page's sections now (`Engine/Speech`, `Engine/AmbientSound`, `Engine/SVehicle`, `Engine/Actor`,
`Fire/FractalTexture`, `Fire/WetTexture`, `UWindow/UWindowListBox`); the 30 refused are refused by the owner
lookup, not attempted; and 47 of the 171 `width_cross` targets are `owner_shared` 1 (their old entry is also
named by another site), so they are not a clean width test *(corrected in the next section: 122 of the 171
are shared once payload and group sites are counted, and the clean width-only bucket is 49)*.


## Three more rename cells build, and `owner_shared` was counting only export/import names (measured 2026-12-18)

The previous section's census described `owner_shared` as another export or import naming the old entry and
read **52** owners sharing it; it also built three of its cells. One multi-edit run now builds three more
cells and shows the column is too narrow: `StargateGame/TransportRings` was planned `owner_shared` 0 and
`width_cross` 0 (a clean prune like `UWindowListBox`), but the built `StargateGame.u` keeps the old name
index **342** and appends `TransportRingsX` at **8,029** (names 8,029 -> **8,030**). `collect_name_sites`
finds seven property-Category payload sites in the owner package naming 342 (`Height`, `SpawnRoster`,
`bEnabled`, `bEmergeFromGround`, `SpawnScript`, `TeamIndex`, `ToggleTag`, exports 589, 3,120, 3,121, 4,480,
6,343, 6,352, 6,385) plus its own Class front, which `prune_names` keeps. `_owner_shared` now counts every
site in the owner's `collect_name_sites` walk (table fields, payload sites, class-group values) except the
renamed `Class` export's own `name` field and its own Class-front last value; `--check` drives four
fixtures. Recounted: **owner_shared 1 on 170 targets (was 52; 118 flip 0 -> 1)**; of the **171** targets
with `width_cross` 1, **122** are also `owner_shared` and **49** have no other site naming the old entry --
so the clean width-only bucket is 49, not 124, and the shared count the previous section called 47 of 171
is 122 (that section's numbers are superseded here). `Fire/WetTexture` and `Engine/PathNode` remain in the
49; `Engine/MapList` is in the 122; `TransportRings` is the first built target of the 48 `width_cross` 0,
`owner_shared` 1 rows.

`tools/rename-cascade-census.py` also adds `owner_decl`: `export` on all 473 writable rows; of the 30
refused, **25** name a class in the owner's own `Class` import rows (Core's 17: `ArrayProperty`,
`BoolProperty`, `ByteProperty`, `Class`, `ClassProperty`, `Const`, `Enum`, `FloatProperty`, `Function`,
`IntProperty`, `NameProperty`, `ObjectProperty`, `PointerProperty`, `StrProperty`, `Struct`, `StructProperty`,
`TextBuffer`; Engine's 8: `Font`, `Level`, `Mesh`, `MeshAnimation`, `Model`, `NetConnection`, `StaticMesh`,
`Viewport`) and **5** name it in neither table (Core `DelegateProperty`, `Package`, `Property`, `State`;
Engine `VertMesh`). `--check` ties `owner_decl` to `mode` and fails a corrupted row by name.

The run: `tools/build.sh --target hybrid --emit --edit Engine/MapList=FILE --edit Engine/PathNode=FILE
--edit StargateGame/TransportRings=FILE` (every stage PASS, manifest **14 identical + 4 expected**, nothing
boots; plan rows: owner `Engine` texts 2 for MapList, `StargateGame` inplace; owner 3 for PathNode,
`StargateGame` inplace, `StargateVehicles` append; `StargateContent` inplace and `StargateVehicles` append
for TransportRings):

| edit | census cell (`width_cross`,`owner_shared`,mode) | result |
|---|---|---|
| `Engine/MapList` -> `MapListX` | (1,1,inplace) | `Engine.u` 3,090,635 -> **3,090,684**, names 10,406 -> **10,408**: old 1665 kept for export 16,295 `Function MapList`, `MapListX` appended 10,406 on export 303 `Class`; `PathNode` old 5,215 kept, `PathNodeX` 10,407 on export 1,445; 7 texts changed/resized, 3,604 pairs exact and 238 shifted (0 differ). `StargateGame.u` 3,031,678 -> **3,031,705**, names 8,029 -> 8,030: import entries 7,907 and 5,337 renamed in place, `TransportRings` old 342 kept, `TransportRingsX` 8,029 on export 11,950; 3 texts, 3,236 pairs exact and 37 shifted |
| `Engine/PathNode` -> `PathNodeX` | (1,0,mixed) | `Engine.u` (above) and `StargateVehicles.u` 498,874 -> **498,919**, names 1,848 -> **1,850**: `PathNode` old 1,773 kept for export 402 `ObjectProperty`, `PathNodeX` 1,848 appended; `TransportRings` old 1,199 kept for exports 11 and 12, `TransportRingsX` 1,849 appended; 5 texts, 366 pairs exact and 183 shifted (0 differ) |
| `StargateGame/TransportRings` -> `TransportRingsX` | (0,1,mixed) | `StargateGame.u` (above) and `StargateContent.u` 1,743,988 -> **1,743,991**, names 6,970 unchanged (`TransportRings` entry 4,207 renamed `TransportRingsX` in place); 1 text, 1,811 pairs exact and 23 shifted (0 differ) |

Three renames in three owners compose in one run; every expected package is named and the plan rows match
the census modes and importer sets. `python3 tools/rename-cascade-census.py --check` reads **503 targets,
473 writable (406 inplace, 26 append, 41 mixed), 30 refused (25 owner Class import row, 5 no declaration);
171 with a width-crossing old name entry (122 also shared by another owner site); 170 owner_shared**.
`--check $SYSTEM` recomputes the CSV byte-for-byte. The run was not repeated (earlier bundles cover
determinism; this bundle's 4 packages are the same writer path).

**What it does not prove.** Nothing boots; the edited packages are the disc experiment's input. Ten of the
473 writable targets are built across this page's sections now (`Engine/Speech`, `Engine/AmbientSound`,
`Engine/SVehicle`, `Engine/Actor`, `Engine/MapList`, `Engine/PathNode`, `Fire/FractalTexture`,
`Fire/WetTexture`, `UWindow/UWindowListBox`, `StargateGame/TransportRings`); a census row is still the
planner's admission, not a build of all 473; the 30 refused are unattempted; of the 49 clean width-only
rows 2 are built (`Fire/WetTexture`, `Engine/PathNode`), of the 122 width+shared rows 1 (`Engine/MapList`),
of the 48 shared-no-width rows 1 (`TransportRings`).


## All eleven rename cells build, and the 30 refused targets refuse through the planner (measured 2026-12-18)

`inventory/rename_cascade_census.csv` sorts the 473 writable foreign `Class` import targets into eleven
non-empty `(width_cross, owner_shared, mode)` cells; ten targets were built across the sections above and
four cells had no measured build (`0/0/append`, `0/0/mixed`, `0/1/append`, `0/1/inplace`).
`tools/rename-cascade-census.py --check` now prints the cell matrix and fails a writable row whose
`width_cross`/`owner_shared` is outside 0/1 (a corrupted row reads `FAIL ... 1 writable row(s) ... (e.g.
core/commandlet)`; restored passes):

| cell (`width_cross`/`owner_shared`/`mode`) | targets |
|---|---:|
| `0/0/inplace` | 251 |
| `0/0/append` | 2 |
| `0/0/mixed` | 1 |
| `0/1/inplace` | 41 |
| `0/1/append` | 1 |
| `0/1/mixed` | 6 |
| `1/0/inplace` | 44 |
| `1/0/mixed` | 5 |
| `1/1/inplace` | 70 |
| `1/1/append` | 23 |
| `1/1/mixed` | 29 |

One build per missing cell (`tools/build.sh --target hybrid --emit --edit`, every stage PASS, nothing boots;
each repeated with the same sha256s):

| edit (`class Old` -> `class New`) | cell | plan rows | result |
|---|---|---|---|
| `GamePlay/Drowned` -> `DrownedX` | `0/0/append` | `StargateGame` append, 1 text | `GamePlay.u` 334,722 -> **334,724** (`aa88111c...`), `StargateGame.u` 3,031,678 -> **3,031,693** (`e69fb05a...`); manifest **16 identical + 2 expected** |
| `Stargateeffects/BloodHit` -> `BloodHitX` | `0/0/mixed` | `StargateContent` inplace, `StargateGame` append, `StargateVehicles` inplace, 0 texts | `Stargateeffects.u` 131,482 -> **131,484** (`b561826e...`), `StargateContent.u` 1,743,988 -> **1,743,989** (`37aa7f36...`), `StargateGame.u` 3,031,678 -> **3,031,693** (`22b3c06d...`), `StargateVehicles.u` 498,874 -> **498,875** (`e93b4dc8...`); manifest **14 identical + 4 expected** |
| `StargateMenus/InGameScoreboard` -> `InGameScoreboardX` | `0/1/append` | `StargateGame` append, 1 text | `StargateMenus.u` 285,884 -> **285,908** (`df0cfe8f...`), `StargateGame.u` 3,031,678 -> **3,031,703** (`39a3bb6b...`); manifest **16 identical + 2 expected** |
| `GamePlay/TriggerLight` -> `TriggerLightX` | `0/1/inplace` | `StargateContent` inplace, 1 text | `GamePlay.u` 334,722 -> **334,742** (`62d622ff...`), `StargateContent.u` 1,743,988 -> **1,743,990** (`07ac0103...`); manifest **16 identical + 2 expected** |

The 30 targets the census refuses (`refused:no-export`: 25 whose owner package names the class only in a
`Class` import row, 5 in neither table) were each handed to the build's own plan step
(`tools/uscript-package.py`'s `plan_class_edits`, the call `tools/build.sh`'s `--flag-cascade-plan` makes)
with a synthetic `class ProbeX extends Object;` edit file: **30 of 30 raise** `<pkg>/<class> names no
shipped class in inventory/class_decl_words.csv`, none is admitted, and the plan refuses before any stage
runs.

**What it does not prove.** Nothing boots (the disc experiment is the runtime stream's instrument); a
census row is still the planner's admission, not a build of all 473 targets -- fourteen are built across
this page's sections now (ten before this one plus these four); the 30 refused are refused at the plan step,
not built.

## Every census target goes through the planner, and the planner agrees with the census (measured 2026-12-18)

`inventory/rename_cascade_census.csv` predicted a mode per foreign class-import target but a census row was
not a planner admission: 14 of the 473 writable targets had been built end to end. `tools/rename-cascade-census.py`
`--plan-sweep` (`make rename-cascade-plan`, artifact `inventory/rename_cascade_plan.csv`) now hands **every one
of the 503 targets** to the build's own plan step -- `plan_class_edits` on a real edit file (the class's own
text with only its declaration's name renamed) and then `plan_rename_cascade` over the System directory --
and records what came back:

| measurement | result |
|---|---:|
| census targets | 503 |
| writable targets admitted by `plan_class_edits` and given importer rows | **473 of 473** |
| rows where planned mode, importer count and owner-text count equal the census row | **503 of 503** (`agree=1`) |
| `refused:no-export` targets admitted | **0 of 30** |
| refused targets whose `plan_class_edits` raise names `no shipped class in inventory/class_decl_words.csv` | **30 of 30** |

None of the 30 refused names is a `Class` export in any of the 18 packages (`inventory/classes.csv`, 0 of 30);
in the owner packages 25 sit as `Class` import rows with `package=-1`/`outer=-1` (engine-native names) and 5 in
neither table, so there is no declaration to rename. The sweep also made the planner scale: `plan_rename_cascade`
caches each loaded package's name-site walk and class texts (`_pkg_name_sites`, `_pkg_class_texts`) and
pre-filters importer texts on the class name, and the full 503-target sweep runs in ~2 minutes. `--check` ties
`inventory/rename_cascade_plan.csv` to the census row for row (corrupt one `agree` to 0: `FAIL ... 1 row ...`
names it).

**What this does not prove.** A planner admission is not a build: 14 of the 473 writable targets are built
end to end across this page's sections; nothing boots (the disc experiment is the runtime stream's instrument).


## Every census target is applied by the writer: 473 of 473 writable targets write, re-parse and name-check (measured 2026-12-18)

`inventory/rename_cascade_plan.csv` recorded the planner's admission of the 503 census targets while only fourteen
of the 473 writable ones had been built end to end. `tools/rename-cascade-census.py --apply-sweep`
(`make rename-cascade-apply`, `inventory/rename_cascade_apply.csv`, tied to the census row for row by `--check`
in `make ci`) now hands **every** census row to the build's own plan step and stage-6 writer instead of a
prediction: the plan step (`--flag-cascade-plan ... --rename-cascade-out`) on the owner class's text with its
declaration renamed (`class Old` -> `class OldX`), then the writer (`--emit-dir` an emitter output for the shipped
tree, `--only` the owner and every package the plan names, `--text-dir`/`--compile-tree` a private copy of the
shipped tree with that one class replaced, `--write` a scratch `System` directory, the plan's `--flag-cascade`,
`--group-cascade` and `--rename-cascade` CSVs). Every written package is re-read and checked: it parses, its
export count equals the shipped file's, the owner exports a `Class` named `OldX`, every importer carries a `Class`
import row named `OldX`, and at least one package differs from the shipped bytes. `--emit-dir` reuses the
emitter's output on the shipped tree (`tools/uscript-emit.py --tree <merged tree> --dump SYSTEM -o DIR
--residue-out DIR/res`, ~7 min); `--jobs N` runs the targets in parallel (28 workers here) and a partial artifact
is resumed by `(package, class)` key.

| measurement (`--apply-sweep` over the dump's 18 packages) | result |
|---|---:|
| census targets | 503 |
| plan step admitted (`plan_ok=1`) | **473 of 503** |
| writable targets the writer applied and every check passed on | **473 of 473** (406 inplace, 26 append, 41 mixed) |
| writable targets with `applied=0` | 0 |
| `refused:no-export` targets refused at the plan step, not applied | 30 of 30 |
| packages written across the 473 runs | 1,300 |
| packages whose bytes differ from the shipped file | 1,300 of 1,300 |
| bytes over those package writes (shipped -> written) | 1,928,554,056 -> 1,928,576,806 |

The 30 refused rows' `detail` is the plan step's own raise (`<pkg>/<class> names no shipped class in
inventory/class_decl_words.csv`), the message `inventory/rename_cascade_plan.csv` records. Every row reports the
owner's `Class` export (`owner_ok=1`) and the importers' `Class` import rows (`importers_ok=1`) named `OldX` after
re-reading the written bytes. The widest run touched 18 packages (`Core/Object`, 12,657,346 -> 12,657,677 bytes);
`Engine/Actor` touched 13 (its 12 importers) and `Engine/LevelInfo`, `Engine/PlayerController` 13 each.

**What it does not prove.** Nothing boots: the written packages are the disc experiment's input. A target the
writer applied is still a writer run, not a `tools/build.sh` run; the fourteen end-to-end builds of the sections
above remain the pipeline's control, and three of them were re-derived through this sweep's own inputs (a
baseline text tree plus one emitter output) and reproduce the build's sha256s (`GamePlay/Drowned`
`aa88111c...`/`e69fb05a...`, `GamePlay/TriggerLight` `62d622ff...`/`07ac0103...`, `Engine/SVehicle`
`8e1cf158...`/`72f319c7...`/`873e8e37...`). The 30 `refused:no-export` targets still have no declaration to
rename, and a rename whose prune crosses a compact width still keeps the old name entry (the census's 171
`width_cross` targets). *(Corrected 2026-12-20: an unshared old entry renames in place and a prune
crossing a compact width now re-encodes the narrowed site; the closing section carries the numbers.)*


## The readiness closure walks packages, and the split equals the renderer's ledger (measured 2026-12-18)

`tools/compile-readiness.py`'s state test is the inherited property closure, and the walk was
`cur = r["super"]` against the *same* row: it added the class's own properties and its direct super's only when
that super sat in the same package (`props.get((r["package"], cur))`). Every class lost its ancestors past one
hop; `Engine.WayBeacon` (`Keypoint` -> `Actor` -> `Core.Object`) read `properties_inherited` 0 and state
`not-applicable`, while the renderer had already written its clean one-tag block. `class_closure()`/`super_key()`
now follow `package_of_super` case-insensitively across packages to the root, stop on a cycle, and find every
one of the 2,318 non-root supers uniquely; the minimum closure is **5** (`Core.Object`'s own native properties),
so no class is `not-applicable`.

| `defaults_state` | before | after | the ledger it now equals |
|---|---:|---:|---|
| `read` | 1,197 | **1,981** | `class_defaults_emit_classes.csv` `clean` blocks = 1,981 |
| `empty` | 246 | **331** | `class_defaults_misses.csv` `empty-block` rows = 331 |
| `no-block` | 7 | **7** | `defaults_no_block.csv` class rows = 7 |
| `not-applicable` | 869 | **0** | every class inherits `Core.Object`'s 5 properties |
| `contradicted` | 0 | **0** | — |
| ready | 2,319 of 2,319 | **2,319 of 2,319** | unchanged: every state except `contradicted` is an input |

**2,314 of 2,319 `properties_inherited` values move**; the five that stay are `Core.Object` and its four
one-hop `Core` children (`Commandlet`, `Locale`, `Subsystem`, `Time`), whose chain was already inside one
package. `properties_inherited` is the closure total: own plus every ancestor's declared properties. The seven
`no-block` rows also stop reporting the 15 tags of their coincidental located parses as
`defaults`/`defaults_written` (both columns are 0 outside `read`). `--selftest` drives a synthetic three-level
cross-package chain, a case-folded `package_of_super` and a cycle, and `--check` runs the same fixture before
comparing (so `make ci` runs it through the tool-check contract); the one-hop walk fails it.

`tools/defaults-no-block.py`'s `todo` still selected `defaults_state == "contradicted"` — empty since the state
was named `no-block` — so a rerun would have written 40 controls and one census row and dropped the seven class
rows. It selects `no-block`/`contradicted` now and its `--check` ties its class rows and census count to
`inventory/compile_readiness.csv`. Rerun on the dump: **7 no-block classes, 7 with no clean block at any offset,
control 40/40 recovered** (`inventory/defaults_no_block.csv`, 48 rows; the control sample is drawn from the
corrected 1,981 `read` classes).


## An unshared class name renames in place, and a prune crossing a compact width re-encodes the narrowed site (measured 2026-12-20)

`tools/uscript-package.py`'s `apply_class_name_edits` appended the new spelling and handed the old name entry
to `prune_names`, while `prune_names` kept any candidate whose removal would narrow a compact index across its
6-bit boundary (64, 8192, ...). Measuring a width-crossing target exposed two other causes instead: the prune
was skipping the whole package because `collect_name_sites` could not locate the renamed class's closing group
(`name_prune_unread: class-group 1`) -- the rename had grown the Class payload front by one byte and
`apply_class_name_edits` did not record the front delta the way `apply_class_base_edits` does -- and
`prune_names` had no re-encode path for a site that narrows. Both are fixed: `apply_class_name_edits` records
`_front_delta` when the front resizes, and `prune_names` re-encodes a site that narrows one byte shorter
(63/64, 8191/8192), shifts the payload's class closing group and recorded defaults stream, and re-lays the
file (`name_prune_width_shrunk`); `--keep-payload-sizes` still keeps such an entry
(`name_prune_kept_width`).

A class rename whose old name entry is named by nothing else in the package (`_old_name_unshared` walks
`collect_name_sites`: table rows, property Categories, defaults tags, stored-script name operands and class
closing-group values, locating the group by position when its table row is keyed by the shipped class name)
now renames the entry **in place**: same name index, same Class front, no renumber of later names and no
payload resize beyond the class text. A shared or already-present spelling still appends/reuses an entry and
releases the old one through `prune_names`. This supersedes the `Fire/WetTexture` 15,495 result above and any
unshared old-entry result printed by the earlier rename sections: those builds had skipped the prune on the
missing class-group row, which the earlier text attributed to the width rule.

| measurement (`tools/build.sh --target hybrid --emit`, every stage PASS, nothing boots) | result |
|---|---|
| `Fire/WetTexture` -> `WetTextureX` | `Fire.u` 15,474 -> **15,476** (names 173 -> **173**, `WetTextureX` at **22**, only `ScriptText` 500 -> 501 resizes; Class payload stays 93 -> 93); `Editor.u` 457,514 -> **457,515** (import 41 renamed in place) |
| `Engine/PathNode` -> `PathNodeX` in the same run | `Engine.u` 3,090,635 -> **3,090,640** (names 10,406 -> **10,406**, `PathNodeX` at **5,215**, four owner texts 493/287/338/544 -> +1 each, Class payload stays 112 -> 112); `StargateGame.u` 3,031,678 -> **3,031,681**; `StargateVehicles.u` 498,874 -> **498,892**; manifest **13 identical + 5 expected** |
| rename `Fire/WetTextureX` back to `WetTexture` against the built packages as the base | `Fire.u` **15,474**, sha256 `df7a73d4857dd21e...`; `Editor.u` **457,514**, sha256 `b2c2608b5ab47f65...` -- both the shipped files byte for byte |

The width rule itself is driven by the `--check` fixtures: `prune_names` over a synthetic name table with a
site at index 64 shrinks the payload one byte (`name_prune_width_shrunk` == 1, the read-back index 63), the
same fixture with `keep_widths=True` keeps the entry (`name_prune_kept_width` == 1), an unshared class rename
leaves the index and front unchanged (`names_renamed`), and a shared rename appends the new spelling while
recording the old entry as a candidate. `tools/rename-cascade-census.py` keeps its columns: `width_cross` is
still the 171 targets whose old entry sits where removal narrows a site, and for an unshared target the entry
now renames in place, so the column bears only on a shared or reused entry whose old name is released.

**What it does not prove.** Nothing boots; the edited packages are the disc experiment's input. The rename
back was measured for the `Fire`/`Editor` pair only, not for the `Engine`/`StargateGame`/`StargateVehicles`
side of the same run.


## A rename back compiles through the pipeline, and the emitter reads a rebuilt base's class chain (measured 2026-12-21)

The last section of the 2026-12-20 work measured a rename back for `Fire`/`Editor` only, through the writer's own
`--text-dir` path, and left two gaps: `tools/build.sh --target hybrid --emit --edit Engine/PathNodeX=...` refused the
edit at the plan step, and the two bodies that name the renamed class in the *importers* could not compile on a
rebuilt base. Both are closed and the whole reverse round trip now runs through the pipeline.

* **The plan reads an edited class the shipped census does not name.** `inventory/class_decl_words.csv` and
  `inventory/classes.csv` are keyed by the shipped class names, so `Engine/PathNodeX` (the class the 2026-12-20
  build wrote) had no row and `--flag-cascade-plan` refused with `names no shipped class in
  inventory/class_decl_words.csv`. `_edited_chain` now takes the edited class's old declaration from the base
  System's own `Class` export text (`base_class_words`, `_system_class_words`; `--check` injects `base_words`), so a
  rename back plans like a rename of a shipped class; `words_v` is sorted so the plan no longer depends on the hash
  seed. A rebuilt base with a modifier change on such a class still plans no descendant cascade (the census cannot
  name it).
* **The emitter supplements its class chain from the dumped packages.** On a rebuilt base the importer texts spell
  `PathNodeX`, which no `classes.csv` row carries, so `_class_of(P)`'s member lookup walked no ancestors and two
  bodies refused: `StargateGame.u -- no emitted body for SGFormation.GetViewPointFor` (`P.Location` resolved to a
  `StructProperty` with no friendly type) and `StargateVehicles.u -- no emitted body for GoauldDroneBot.NearestPathNode`
  (`vector - struct`). `_supplement_rows` / `_chain_supplement` add a `chain` row for every `Class` export of the
  dump whose `(package, class)` `classes.csv` does not name, reading the export record's own `super` (a positive index
  is the same package's `Class` export, a negative one an import kept as `("", name)` for `_CLASS_PKG` to re-home).
  On the shipped dump it adds **0** rows. `_chain()` now re-merges the supplement (`_CHAIN_EXTRA`) because
  `_all_class_names()` calls `_chain()` a second time and rebuilt `_CLASS_PKG` without it -- measured: the first
  attempt still refused both bodies with the supplement visible in `class_names` (2,320 names) and gone from
  `_CLASS_PKG`.

| measurement (`tools/build.sh --target hybrid --emit` on the 2026-12-20 output as the base) | result |
|---|---|
| before the emitter fix (plan fix only) | plan admits both edits, `Engine`/`Fire`/`Editor` write; stage 6 fails `StargateGame.u` / `StargateVehicles.u` with the two bodies above, 2 refused of 7,701 |
| after the emitter fix | every stage PASS; compile `7222` bodies walked, `7222` identical, `0 not modelled`, `0` residue rows; stage 6 `7222` written from the emitter, `838` ScriptText payloads (7 changed), `0 refused` |
| manifest against the base | **13 identical + 5 expected edits** (`Engine.u` 3,090,640 -> **3,090,635**, `StargateGame.u` 3,031,681 -> **3,031,678**, `StargateVehicles.u` 498,892 -> **498,874**, `Fire.u` 15,476 -> **15,474**, `Editor.u` 457,515 -> **457,514**) |
| output against the shipped dump | **18 of 18 `.u` byte-identical** (`Engine.u` sha `05de77060e7a6e8d...`, `StargateGame.u` `89d9f93c37717648...`, `StargateVehicles.u` `e7a9540e6fa33e46...`, `Fire.u` `df7a73d4857dd21e...`, `Editor.u` `b2c2608b5ab47f65...`) |
| rename cascade rows | `Engine` owner 3 texts, `StargateGame` inplace 1, `StargateVehicles` append 1, `Editor` for `Fire/WetTextureX` inplace 0 text |

The round trip now closes for all five packages the 2026-12-20 edit moved, not only the `Fire`/`Editor` pair.
`tools/uscript-package.py --check` and `tools/uscript-emit.py --check` drive the new rules synthetically (a
census-less class refused without a base, admitted with one, a derived base change moving the chain; the supplement
rows for a same-package, an imported and an orphan `super`). **What it does not prove.** Nothing boots: the rebuilt
packages are the disc experiment's input, and a census-less class whose declaration changes a modifier word (not just
its name) still plans no descendant cascade.

## The widest rename builds end to end: `Core/Object` writes all 18 packages through the pipeline (measured 2026-12-21)

`inventory/rename_cascade_apply.csv` applied all 473 writable targets through the writer, and 14 of them had been
built through `tools/build.sh` (the page's own count). `Core/Object` is the widest target the census carries (owner
plus 17 importers) and is now the control over the whole corpus:
`tools/build.sh --target hybrid --emit --edit Core/Object=FILE` (`class Object` -> `class ObjectX`) every stage PASS,
**18 expected edits, 0 identical** against the shipped dump, `boot` SKIP.

| measurement | result |
|---|---|
| packages written | 18 of 18, **12,657,346 -> 12,657,677** bytes (+331) -- the same two totals the apply sweep records for its `Core/Object` row |
| function payloads | 12,472; 11,689 written from the emitter (2 operator bodies), 783 relay, 0 carried, **0 refused** |
| class texts | 2,319 written, 131 changed, 132 payloads resized, 211 pairs shifted (`Core.u`) |
| per package (bytes) | `Core.u` 79,165 -> **79,186** (+21), `Engine.u` 3,090,635 -> **3,090,746** (+111), `StargateGame.u` 3,031,678 -> **3,031,720** (+42), `GUI.u` +37, `Editor.u` +21, `UnrealEd.u` +21, `GamePlay.u` +18, `Fire.u` +15, `StargateContent.u` +15, `StargateVehicles.u` +14, `UWindow.u` +5, `IpDrv.u` +4, `StargateMenus.u` +2, `AmbientCreatures.u`/`Sharpeffects.u`/`Stargateeffects.u`/`UDebugMenu.u`/`UPreview.u` +1 each |
| sha256 (`Core.u` / `Engine.u`) | `4ad7202c2bc950e8...` / `997fd9f75da475f1...` (run under `$WORK/coreobj/rebuild`, nothing committed) |

**What it does not prove.** Nothing boots; the written tree is the disc experiment's input. The apply sweep's other
472 targets remain writer runs, not build runs.

## The cascade plan reads its old state from the base System (measured 2026-12-21)

A change loop's second round edits a base that a previous round wrote: after `Engine/PathNode` -> `PathNodeX`
the rebuilt `Engine.u` exports the class as `PathNodeX` and its three descendants' `Super` names it, while
`inventory/class_decl_words.csv` and `inventory/classes.csv` still spell the shipped `PathNode`. The planner
walked the census chain, so a modifier-word change on that class planned **no** descendant cascade (a
header-only `--flag-cascade-out`) and stage 6 refused the edited class itself with `Engine.u: PathNodeX: the
class record carries no located ClassFlags dword (inventory/class_decl_words.csv)` -- the writer's `posmap` is
census-keyed too.

`tools/uscript-package.py`'s `_system_class_state(system)` reads the base's own class texts (`class_declaration`
over every `Class` export's `ScriptText`) into `(words, withins, sup, canon)`; `_resolve_base_sup` links the
bases by the same rule `class_base_key` applies to the census (the base package's own class wins, else the one
base package that declares the name). `plan_class_edits` takes that state as its old state when given
`--dump` (`_edited_chain`'s `base_words` fallback stays for a caller that injects it), and
`apply_class_flag_edits` uses it for a class the census does not name, locating that record's dword by the
same sixteen-zero witness the census used for its 115 unlocated classes (refused unless exactly one
candidate). `--base-state SYSTEM` prints the comparison: on the shipped dump **2,319 of 2,319 classes agree**
on words, within and super (0 differing, exit 0), which is why nothing over the shipped tree moves; on the
2026-12-20 rebuilt base it reads **2,317 shared, 2 base-only** (`engine.pathnodex`, `fire.wettexturex`), **2
census-only**, **3 super differ** (`engine.flyingpathnode`, `engine.replicatorpathnode`,
`engine.roadpathnode`) and exits 1.

Measured with `class PathNodeX extends NavigationPoint native;` (dropping `placeable`) on that base
(`tools/build.sh --target hybrid --emit --edit Engine/PathNodeX=FILE`, every stage PASS, nothing boots):

| measurement | result |
|---|---|
| before the fix | planner wrote a header-only `flag-cascade.csv`; stage 6 `repack` FAIL `Engine.u -- Engine.u: PathNodeX: the class record carries no located ClassFlags dword (inventory/class_decl_words.csv)` |
| plan after the fix | **2 rows** `engine,flyingpathnode,0x212,0x12` and `engine,roadpathnode,0x212,0x12` -- the shipped-name control (`--edit Engine/PathNode=FILE` on the shipped dump) writes the same two rows |
| build | manifest **17 identical + 1 expected edit** (`Engine.u` 3,090,640 -> **3,090,362**); 4 payloads differ: `Class PathNodeX` 112 -> 112, `ScriptText` 339 -> 62, `Class FlyingPathNode` 119 -> 119, `Class RoadPathNode` 126 -> 126 |
| ClassFlags dword | `PathNodeX` **0x216 -> 0x16**, `FlyingPathNode` **0x216 -> 0x16**, `RoadPathNode` **0x216 -> 0x16**, `ReplicatorPathNode` 0x216 unchanged (its own declaration carries the word) |
| regression: the rename back through the same pipeline | every stage PASS, **18 of 18 packages byte-identical to the shipped dump** (`Engine.u` 3,090,635 `05de7706...`, `StargateGame.u` 3,031,678 `89d9f93c...`, `StargateVehicles.u` 498,874 `e7a9540e...`, `Fire.u` 15,474 `df7a73d4...`, `Editor.u` 457,514 `b2c2608b...`) |
| shipped-dump control | `make rename-cascade-plan` re-run: identical sha256 `63d065a4b456...`, 503 targets, 473 admitted, 503 agree (2m34) |

`--check` drives `_resolve_base_sup` (the own-package, one-candidate and ambiguous cases) and a synthetic
census-less modifier change that must plan two descendant rows.

**What it does not prove.** Nothing boots; the written package is the disc experiment's input. A
**closing-group** edit on a census-less class stays refused: `class_group_rule.csv`'s start/stop are
census-keyed, so `apply_class_group_edits` has no located group for `PathNodeX` -- an `extends` change on it
plans rows (`engine.flyingpathnode`/`replicatorpathnode`/`roadpathnode` and
`stargatecontent.pterolandingpoint` `cats`) and would need that locator before it builds.

## A closing-group edit on a class the census does not name compiles (measured 2026-12-21)

The previous closing section left a closing-group edit (`config(...)`, `hidecategories`, `within`,
`extends`) on a class the census does not name refused: `inventory/class_group_rule.csv`'s start/stop are
census-keyed, and `apply_group_cascade` validated a descendant's record fields against the shipped census
rather than the base its payload came from.

**The locator.** `tools/uscript-package.py`: `class_group_at` parses the closing group forward from
its own start (the group is self-delimiting: a counted names array, one reference, one `ConfigName` index, a
counted categories array), and `locate_class_group_decl` scans every start in a payload for the group whose
dependency packages, `ConfigName`, categories and `Within` reference equal the declaration rule
(`class_group_expect_v`), returning the unique span and refusing two matches. `--base-groups SYSTEM` runs it
over a System's own 2,319 `Class` exports against `_system_class_state` and reports the census comparison:

| `--base-groups` | result |
|---|---|
| shipped dump | 2,319 classes: **2,319 located**, 0 unlocated, 0 ambiguous; tail 1,981 defaults streams + 338 `00` terminators; census **2,319 agree**, 0 differ, 0 not in census |
| 2026-12-20 rebuilt base | 2,319 classes: **2,319 located**, 0 unlocated, 0 ambiguous; same tail split; census **2,317 agree**, 0 differ, **2 not in census** (`PathNodeX`, `WetTextureX`) |

`class_group_pos` tries the recorded census span (`+ _front_delta`) first and accepts it only when the
group parses there and its fields equal the base's rule; a stale span (a rebuilt base's moved payload) or an
absent row falls through to the declaration-rule scan. `apply_class_group_edits`, `apply_group_cascade` and
the plan all take the old state from `_system_class_state` (the base System's own class texts), so the
planner and writer read the same declaration on the shipped dump and on a rebuilt base.

**A cascade that changes a payload's length must run before the defaults splice.** On the `PathNodeX`
closing-group edit below the four descendant groups grow by 5 bytes each; `apply_group_cascade` used to run
after the class-defaults splice, so the spliced stream's recorded start was the pre-cascade offset and the
read-back refused `Engine.u -- export 17716 does not carry the defaults stream at 101; export 17751 ... 99;
export 17754 ... 101`. The cascade now runs before the class defaults loop, whose tail rule
(`len(payload) - slen`) then derives each stream's start from the final payload; the same build passes.

| measurement (`tools/build.sh --target hybrid --emit --edit Engine/PathNodeX=FILE` on the 2026-12-20 rebuilt base; every stage PASS, nothing boots) | edit | result |
|---|---|---|
| closing-group word | `config(ProbeCfg)` + `hidecategories(ProbeCat)` added to the base text | manifest **16 identical + 2 expected**; `Engine.u` 3,090,640 -> **3,090,735** (`2b150afc71b44043...`), `StargateContent.u` 1,743,988 -> **1,744,019** (`a6227b5f025d8258...`) |
| payloads | the same edit | Engine 5 differ: `PathNodeX` Class 112 -> **117**, its `ScriptText` 339 -> **386**, `ReplicatorPathNode` 122 -> **127**, `FlyingPathNode` 119 -> **124**, `RoadPathNode` 126 -> **131**; `PteroLandingPoint` 103 -> **106**; 2 name entries appended per package (`probecfg`, `probecat`), Engine names 10,406 -> **10,408**, StargateContent 6,970 -> **6,972** |
| group cascade | the same edit | 8 rows: `flyingpathnode`/`replicatorpathnode`/`roadpathnode`/`pterolandingpoint` each `cfg=probecfg`, `cats` = lighting, lightcolor, karma, force, probecat; flag and rename cascades empty |
| repack log | the same edit | 2 packages, 5,676 Function payloads (5,232 emitted, 444 relay, 0 carried), 6 payloads changed length, 934 text payloads written (1 changed), **0 refused** |
| `extends` change | `class PathNodeX extends Actor` on the base text | manifest **16 identical + 2 expected**; `Engine.u` 3,090,640 -> **3,090,615** (`5d84891b6739a731...`), `StargateContent.u` 1,743,988 -> **1,743,980** (`cfd376bfc95bca97...`); `super-edits.csv` row `engine,pathnodex,engine,actor`; group cascade 4 `cats` rows (empty list); `PathNodeX` record `super` 36 -> **2**, Class 112 -> **108**, descendants 122/119/126 -> **118/115/122**, `ScriptText` 339 -> 330, `PteroLandingPoint` 103 -> **95**; names unchanged; 0 refused |
| round trip on the closing-group output as the base | remove `config(ProbeCfg)`/`hidecategories(ProbeCat)` (the base text as the edit) | every stage PASS, manifest **16 identical + 2 expected**; `Engine.u` 3,090,735 -> **3,090,669** (`ae6cc8f9d2c08d8f...`), `StargateContent.u` 1,744,019 -> **1,744,016** (`23b4ce0b87a42221...`); every group and every non-text payload returns to the 2026-12-20 base bytes |

**What it does not prove.** Nothing boots. The round trip restores the groups and every payload except the
`ScriptText`, which reads 340 bytes against the base's 339: the edit file came from `pkg-script-text --print`,
whose output carries one trailing newline beyond the stored text. The two names the first round appended
(`probecfg`, `probecat`) stay in the table as unreferenced entries (+28 bytes on `Engine.u`, +29 on
`StargateContent.u`): a closing-group edit does not yet record the entries its group stops naming as
`prune_names` candidates, so the table does not return to 10,406 / 6,970. A `within` change and a
`dependsOn(...)` addition on a census-less class are wired through the same base state but not built separately
here; the class-group `--check` fixture drives the `config`/`hidecategories` branch and the declaration-rule
locator (unique, ambiguous and wrong-`ConfigName` cases), and the two recorded failures above are what the
base-state old fields and the moved cascade fix. *(Measured later the same day: the removal round trip now
returns the base bytes and both edits build and reverse -- see the closing section.)*


## A closing-group removal returns the base bytes, and within/dependsOn build on a census-less class (measured 2026-12-21)

The 2026-12-21 closing-group section left three things open: the removal round trip kept `probecfg`/`probecat`
as unreferenced entries (+28/+29 bytes) and a `ScriptText` one byte long from `pkg-script-text --print`'s
trailing newline, and a `within`/`dependsOn(...)` change on a census-less class was wired but not built. All
three are measured here.

**Why the names survived.** Two causes. `pop_names_removed`'s token rule only reaches entries at or above this
run's `name_count0`, and on a rebuilt base the two entries are already in the table below it; and `prune_names`
locates a class group by the shipped census (`inventory/class_group_rule.csv`, keyed by shipped class names),
so `collect_name_sites` reported `class-group` unread for `Engine/PathNodeX` and skipped all of `Engine.u`
while StargateContent's two names were dropped.

**The change** (`tools/uscript-package.py`):
* `_release_group_names(st, g, cfg_idx, list_idx, names_idx)` records every name index a rewritten closing
  group no longer carries as a `name_cand_idx` candidate (called from `apply_class_group_edits` and
  `apply_group_cascade`). `prune_names` still drops a candidate only when no surviving site names it.
* The writer records the span it located (`class_group_spans`, front-shifted by `_front_delta`) and
  `collect_name_sites` falls back to it for a class the census does not name, then to the base System's own
  declaration rule (`_system_class_state` + `locate_class_group_decl`) for a census-absent class it did not
  edit.
* `apply_class_group_edits` builds the old dependency array from the chain plus the old declaration's
  `dependsOn` packages (`old_deps`), so it validates the record it actually reads, and a declaration that
  drops `dependsOn(...)` drops that package from the array again (`dep_new != dep_old` no longer
  early-returns as a no-op).
* `--check` drives the reverse closing-group edit (the two names become candidates, the group returns to its
  shipped bytes) and a `dependsOn(GUIPage)` add/drop pair on the fixture.

| measurement (`tools/build.sh --target hybrid --emit`; every stage PASS, nothing boots) | result |
|---|---|
| closing-group add on the 2026-12-20 rebuilt base (previous section) | `Engine.u` 3,090,640 -> 3,090,735 (`2b150afc...`), `StargateContent.u` 1,743,988 -> 1,744,019 (`a6227b5f...`) |
| remove those words on that output (this change) | manifest **16 identical + 2 expected**; `Engine.u` 3,090,735 -> **3,090,640** sha `00176954ede2c53b...`, `StargateContent.u` 1,744,019 -> **1,743,988** sha `e0cb6bc4726f5c75...` -- both the 2026-12-20 base byte for byte; names 10,408 -> **10,406** and 6,972 -> **6,970**; 6 payloads changed length, 0 refused |
| `within Actor` on `Engine/PathNodeX` (base = the 2026-12-20 rebuilt base) | `Engine.u` 3,090,640 -> **3,090,655** (`a410e737...`), `StargateContent.u` 1,743,988 -> 1,743,988 (`6f52dbac...`); names unchanged (10,406 / 6,970); only `ScriptText` 339 -> 354 resizes; group cascade 4 rows (`FlyingPathNode`, `ReplicatorPathNode`, `RoadPathNode`, `PteroLandingPoint`: within -> `Actor`) |
| reverse of that (`within` dropped, the base text as the edit) | every stage PASS; `Engine.u` -> **3,090,640** `00176954...`, `StargateContent.u` -> **1,743,988** `e0cb6bc4...` (the base bytes) |
| `dependsOn(GUIPage)` on `Engine/PathNodeX` | `Engine.u` 3,090,640 -> **3,090,673** (`ac71e8a9...`), `StargateContent.u` identical; one package (no cascade); names 10,406 -> **10,407** (`gui` appended); `PathNodeX` Class 112 -> **115** (dependency array `Engine, Core, gui`), `ScriptText` 339 -> 360; 0 refused |
| reverse of that (`dependsOn` dropped, the base text as the edit) | every stage PASS; `Engine.u` -> **3,090,640** `00176954...`; names back to 10,406; 0 payloads resized |

The edit files are the base's own text: 327 bytes, which is `pkg-script-text --print`'s output minus the one
newline `print()` adds (the stored `ScriptText` ends `\r\n\r\n`); the +1 byte the previous section measured was
that newline, not the writer.

**What it does not prove.** Nothing boots (the disc experiment is the runtime stream's instrument). A
`dependsOn` target resolves to its package, not to a class record (the dependency array carries package
names); `within` and `dependsOn` are each measured in both directions on one class, and the `dependsOn`
addition names one target.


## A rename composes with a closing-group, modifier and body edit in one run, and a rebuilt base's declarations read through the shipped name (measured 2026-12-21)

The closing-group sections above left one composition open: a class renamed and closing-group edited in the
same run. The measured edits are all in `IpDrv`: all of `UdpLink`'s descendants are in the same package, so
each build walks one package and runs in ~37 s. Every stage PASS, nothing boots; `tools/build.sh --target
hybrid --emit --edit ...`, each repeated with the same sha256.

| edit (one file, one run) | cascade rows | result |
|---|---|---|
| `IpDrv/UdpLink` -> `UdpLinkX` + `config(SGProbeCfg)` | rename `IpDrv,IpDrv,UdpLink,UdpLinkX,4,owner`; 4 `cfg=sgprobecfg` group rows (`clientbeaconreceiver`, `udpbeacon`, `udpgamespyquery`, `udpgamespyuplink`); 0 flag rows | `IpDrv.u` 83,120 -> **83,189** sha `1cc9d812...`; 14 texts written (5 changed), 10 payloads changed length; repeat the same sha |
| `IpDrv/UdpLink` -> `UdpLinkX` + drop `native` | rename row as above; **0** flag rows (`InternetLink` also declares `native`, so the descendants keep bit 0x12) | 83,120 -> **83,136** sha `1191fed8...`; 6 payloads changed length |
| `IpDrv/UdpBeacon` -> `UdpBeaconX` + a longer log string in `BeginPlay` | rename `IpDrv,IpDrv,UdpBeacon,UdpBeaconX,1,owner` | 83,120 -> **83,159** sha `0f694e81...`; 4 payloads changed length; pairs **99 exact / 0 differ / 0 absent**, 12 shifted (11 by the text's length, 1 otherwise), 111 derived |
| `IpDrv/UdpLink` -> `UdpLinkX` + `extends Actor` | `super-edits` `ipdrv,udplink,engine,actor`; 4 `cats` group rows | **refused at stage 5**: 5 descendant bodies (`UdpGamespyUplink.ParseQuery/Resolved/PreBeginPlay`, `UdpGamespyQuery.GetBasic/ParseQuery`) call `InternetLink.GameSpyGameName()`, which the new base drops -- the edit removes an ancestor its descendants use |
| on the first row's output as the base: `IpDrv/UdpLinkX` -> the rename-only text (config removed) | 4 `cfg=System` group rows | 83,189 -> **83,145** sha `3bd8e224...`, byte for byte the rename-only control built on the shipped dump (83,145, same sha); the `sgprobecfg` entry is pruned |

The last row first failed at stage 5 (`no emitted body for UdpGamespyUplink.Resolved;
ClientBeaconReceiver.BeginPlay`): a tree extracted from a rebuilt base carries the renamed spelling
(`UdpLinkX.uc`), `_source_index` keys a class's declarations by the source file's stem (`udplinkx`), and the
census chain still walks the shipped spelling (`udplink`). `BindPort`, inherited from the renamed class, lost
its declared return type and the operator refused as `(an unknown type == int)` / `(an unknown type > int)`.
`tools/uscript-emit.py` now derives current -> shipped aliases from the base package's own export records
(`_rename_alias_rows`: a descendant whose census super has no `Class` export in the base package and whose
record's super does), copies every text-index row under the shipped spelling (`_alias_source_rows`: params,
rets, rets_state, localtypes, localtypes_fn, proptypes, proptypes_mod, dims, consts, classrefs,
classrefs_fn, enums, stateparents, withins, voids, `final_of`), and matches package owner fields, native keys
and final picks through the same alias in `_scope` and `_import_owner_pick`. The alias map is **empty on the
shipped dump** (0 rows copied, no plan or artifact moves). With it the rebuild-base round trip writes **83 of
83** bodies from the emitter, 0 refused; `--check` drives the alias rule (one alias, and no alias when the
census super is still exported) and the row copy.

**What it does not prove.** Nothing boots; the compositions are one package family (`IpDrv`), and the alias
covers a class renamed in a rebuilt base whose own text file carries the current spelling (the tree the
change loop builds).


## A rename composes with a default edit, a drop and an add in one run, and a second rename on a rebuilt base returns the shipped file (measured 2026-12-21)

The 2026-12-21 sections above composed a class rename with a closing-group word, a modifier and a body
edit in one package (`IpDrv`). This adds the three other change-loop flags beside a rename, a composition
that spans two packages, and a rename on a base a previous build wrote. Every run is `tools/build.sh
--target hybrid --emit ...`, every stage PASS, `boot` SKIP, nothing boots; the rename-only control, the
default, add and drop compositions and the second rename were each run twice with the same sha256.

| run | edit(s) | measurement |
|---|---|---|
| rename-only control | `--edit IpDrv/UdpLink=UdpLinkX` | `IpDrv.u` 83,120 -> **83,145** sha `3bd8e224b94a...`; 111 Function payloads (83 emitted, 28 relay), pairs 64 exact / 0 differ / 0 absent |
| rename + default | `... --default-edit IpDrv/MasterServerUplink.MSUPropText='"Advertise Server X"'` | 83,120 -> **83,147** sha `fed11f8e27ab...` (+2 over the control; the default edit alone is 83,122) |
| rename + drop | `... --drop IpDrv/TcpLink.var:SendFIFO` | 83,120 -> **83,039** sha `2c7c5d0d1609...`; exports 534 -> **532**, text 3,603 -> **3,572** characters, pairs 35 exact / 0 differ / 0 absent, 0 refused, 1 declaration dropped; the drop alone is 83,014 (`47826620421a...`) |
| rename + add | `... --add IpDrv/UdpGamespyQuery.var:ProbeCounter=decl` (24-byte line) | 83,120 -> **83,217** sha `bba129bd959a...`; pairs 64 exact / 0 differ / 0 absent, 0 refused |
| cross-package, rename + default | `--edit Fire/WetTexture=WetTextureX --default-edit Editor/BrushBuilder.ToolTip='"Probe tip"'` | `Fire.u` 15,474 -> **15,476** (`c99951f938df...`), `Editor.u` 457,514 -> **457,508** (`ad025c29a4ca...`, the import renamed in place); 2 packages, 37 Function payloads (23 emitted, 14 relay), 0 refused; manifest 16 identical + 2 expected |
| cross-package, rename + drop | `--edit Fire/WetTexture=WetTextureX --drop Editor/BrushBuilder.var:ToolTip` | `Fire.u` **15,476** (same sha), `Editor.u` 457,514 -> **457,428** (`02ead828f8c3...`); the dropped var's default line is a compiled `@DROP`, 23 ScriptText payloads (2 changed), 0 refused, 1 declaration dropped; manifest 16 identical + 2 expected |
| second rename on a rebuilt base | base = the rename-only `IpDrv.u` (83,145); `--edit IpDrv/UdpLinkX=UdpLinkY` | 83,145 -> **83,145** sha `5f8b085f1b7c...`; 0 payloads changed length, 14 ScriptText (5 changed), pairs 64 exact / 0 differ / 0 absent, 0 refused |
| rename back on that rebuilt base | base = the rename-only `IpDrv.u`; `--edit IpDrv/UdpLinkX=`shipped `UdpLink.uc` | 83,145 -> **83,120** sha `669c831bcdc0...` -- the shipped `IpDrv.u` byte for byte |

**A drop beside a rename needed the identity check to read the run's own rename map.** The first rename +
drop attempt failed stage 6 on the rename's own table rows:

    FAIL uscript-package: IpDrv.u -- record 16 is ('UdpLinkX', '-', 'E:InternetLink', '-'),
    was ('UdpLink', '-', 'E:InternetLink', '-'); record 30 is ('UdpGamespyQuery', '-',
    'E:UdpLinkX', '-'), was ('UdpGamespyQuery', '-', 'E:UdpLink', ...

`verify_identity` compares every surviving record's name, class, super and outer with the shipped table,
and a class rename legitimately moves the class's own row and every row that names it. Normalizing the
rows alone then failed `verify_ref_identity` (`body udplink.class.bindport did not survive the drop`):
its body map is keyed by the owning class's spelling, and its defaults and subobject lookups find a class
by name. `tools/uscript-package.py` now records each rename the run wrote (`renamed_classes`, old -> new,
from `apply_class_name_edits` and `apply_import_renames`) and reads the written name table back through
`_undo_renames` at the start of both checks; a spelling the map does not name stays as the file wrote it,
so a wrong name is still a mismatch. `--check` drives the undo (a renamed entry returns to the shipped
spelling with its flags, an unlisted spelling is untouched, and `identity_mismatch` still refuses a wrong
surviving name).

## A base change that drops a used ancestor refuses at the plan, and a body refusal carries the emitter's reason (measured 2026-12-21)

The 2026-12-21 section above left `extends` to a base that drops a used ancestor refused at stage 5, by name,
for the five descendant bodies that call a native the new base drops. The plan had admitted that edit and the
emitter had walked the package first, and the stage 6 line named only the symptom (`no emitted body for
UdpGamespyUplink.ParseQuery (class)`) while the emitter's own reason sat in `res/residue.csv`. Three changes
close it:

- `tools/uscript-package.py` `base_drop_dependents`: for an edited class whose base moved, the ancestors the
  new chain no longer reaches are the lost set (`ancestor_keys_v` over the base System's own class state), their
  declarations are read from the packages' export tables (`_system_class_members`: the `Function` and
  `*Property` exports `sd.owner_class` places in each `Class`/`State` export), the descendants are the classes
  whose chain still passes the edited class, and a name is kept only when **no** ancestor of the dependent's new
  chain declares it. `_names_spelled` reads the dependent's own class text through `tools/uscript-lex.py`
  (comments and inactive arms are not identifiers). `run_flag_cascade_plan` prints the diagnosis and exits 2, so
  `tools/build.sh`'s plan step refuses the edit before any emit.
- `emit_residue_reasons` reads the refused rows of `res/residue.csv` (no `ours`) and the `no emitted body`
  problem line carries the row's `reason` (plus `why` when it has one) after the symptom. The note printed and
  written to `package_emit.csv` was cut at 200 characters and is 400 now, so three bodies' reasons fit.
- `tools/build.sh` lost the planner's own FAIL line: `cascade_pkgs=$(python3 tools/uscript-package.py ...)`
  captured it and the failure branch only echoed `flag-cascade-plan refused the edit`. It prints the captured
  line first now.

| run (`tools/build.sh --target hybrid --emit --edit ...`; the edit file is the class's own text minus `--print`'s newline; nothing boots) | result |
|---|---|
| `IpDrv/UdpLink` `extends InternetLink` -> `extends Actor`, plan before | admitted; compile PASS; **repack FAIL**: `111 Function payload(s), 78 written from the emitter (0 operator bodies), 28 relay(s), 0 carried, 6 payload(s) changed length, 14 ScriptText payload(s) written (1 changed); 0 identical, 1 refused` -- 5 bodies missing (the emitter refused `UdpGamespyUplink.ParseQuery`/`Resolved`/`PreBeginPlay` and `UdpGamespyQuery.GetBasic`/`ParseQuery`), and the FAIL line cut at 200 characters named only the symptom |
| the same edit, plan after | **exits 2 in 12 s, before any emit**: `the base change drops 5 declaration(s) that 7 descendant row(s) spell -- ipdrv.clientbeaconreceiver spells ipaddrtostring (ipdrv.internetlink); ipdrv.udpbeacon spells getbeacontext (engine.internetinfo); ipdrv.udpgamespyquery spells gamespygamename (ipdrv.internetlink); ipdrv.udpgamespyquery spells gamespyvalidate (ipdrv.internetlink); ...` (`resolve` and `gamespygamename` on `udpgamespyuplink`) |
| positive control: `IpDrv/TcpLink` `extends UdpLink` (chain preserved: `UdpLink` still extends `InternetLink`), plan after | every stage PASS, `IpDrv.u` 83,120 -> **83,113** sha `b7dd15be607b9c2d...`, 111 Function payloads (83 emitted, 28 relay), 0 refused, 96 pairs exact / 0 differ / 0 absent (`pairs shifted 15 (exact 15)`), 0 flag and 0 group cascade rows, `super-edits.csv` `ipdrv,tcplink,ipdrv,udplink`, 2 payloads changed length (`ScriptText` 14 written, 1 changed); twice on one host and once on another, the same sha256 |
| `Engine/PlayerInput` losing `within PlayerController` (the 2026-12-17 case), after | compile PASS, repack FAIL with 5 missing bodies (emitted 3,393 of 3,842 + 444 relays) and the reasons on the line (434 characters): `no emitted body for PlayerInput.PlayerInput (class) -- a member that is not a property of the receiver's class (Outer -> object, object); no emitted body for PlayerInput.CheckForDoubleClickMove (class) -- an operator the image's table does not install (an unknown type == byte) -- a bare name this body declares no type for; no emitted body for XBoxPlayerInput.PlayerInput (class) -- an operator the ...` |

**What it does not prove.** Nothing boots. The base-drop check reads declarations from the export tables and
identifier tokens from the class texts, so it names every dependent that spells a lost declaration -- a
**superset** of the bodies the emitter refuses (`ClientBeaconReceiver` calls `IpAddrToString` in code and was not
one of the five refused bodies) -- and a name that arrives only through a macro or an import's re-spelling is
left to the emitter's residue. One base change per run.

## A `const` declaration's value is a payload the writer compiles, and the bodies that substitute it move (measured 2026-12-21)

A class text's `const NAME = RHS;` is not only source: the owning class's `Const` export carries the value
as `[0][0][Next][compact length][raw right-hand side][NUL]`, and the compiler substitutes that value at
every use, so a value edit moves function bodies too. The change loop refused such an edit as text outside
any function/event body and had no record rule; both halves are measured now.

`tools/uscript-consts.py` (`make const-exports`, `inventory/const_exports.csv`, `--check` in `make ci`)
reads the declarations from the compiler's text (comments and inactive `#ifdef` arms blanked) and scores
every `Const` export: **368 exports, 368 active declarations, 368 agree** (`verdict=agree`, `rule=exact`).
The payload's string is the declaration's right-hand side **verbatim** between `=` and `;`, so
`const QBTN_Ok=1;` carries `1` and `const RF_Public       = 0x00000004;` carries ` 0x00000004` (a leading
space). Nine other `const` lines in the texts are not declarations: eight inside a comment
(`GUI.MenuItemOverlay`) and `Engine.PlayerInput`'s `MAX_BUTTONBINDINGS` inside an `#ifdefPC` arm.

`tools/uscript-package.py`:

* `uc.const_edit_problem` admits a value change only to a literal the emitter substitutes (a number, a
  quoted string or a `vect`/`rot` constructor; `uscript-emit.py`'s `_consts_of` reads no other), and masks
  the declaration span out of `uncompiled_edit_problem`'s outside-a-body check. Adding or removing a
  `const` declaration is refused by name (a record-set edit, `--add`/`--drop`'s job).
* `apply_const_edits` rewrites the `Const` export's string after checking `Next` and the old text against
  the payload, resizing and re-laying when the value's length changes (`--keep-payload-sizes` refuses a
  resize). `apply_var_edits` now triggers on a **resolved dimension** change as well as a spelled one, so
  a class-level `var ... [NAME]` has its `ArrayDim` rewritten by the new const value.
* `_const_admissible` admits the edit only when the const is self-contained: no other class in the package
  and no other package's class text spells the name (a class declaring its own same-named const is
  skipped), and every `[...]` use lies inside a class-level `var` declaration. **212 of the 368** consts
  pass (160 referenced in their own class, 52 unreferenced there); **156** refuse by name -- **127**
  spelled in another class (a textual scan, conservative) and **29** used as a dimension outside a
  class-level `var` (a parameter/local/struct-member or a body bracket), which this writer does not rewrite.
  *(Corrected in the closing section: 41 consts carry a `[...]` outside a class-level `var` -- 38 a body
  subscript the emitter folds, 3 a parameter/local `ArrayDim` now rewritten -- and a mention refuses only
  when the mentioner's chain resolves the name to the edited class. **287 of 368** admitted, 81 refused.)*

Measured through `tools/build.sh --target hybrid --emit --edit` (every stage PASS, nothing boots):

| edit | result |
|---|---|
| `IpDrv/MasterServerUplink`: `const MSUPROPNUM = 2;` -> `300` (a class-level `var` dimension) | `IpDrv.u` 83,120 -> **83,124** (`76343ae7...`), manifest **17 identical + 1 expected**, 34 s. **12** exports differ: `Const MSUPROPNUM` payload 8 -> **10** (`00 00 5b 02 05 " 300" 00`), `StrProperty MSUPropDesc`/`MSUPropText` `ArrayDim` 2 -> **300** (13 bytes each), `ScriptText` 4,313 -> 4,315, and the 8 `Function` payloads after it keep their size but move their `TextPos` pair +2 (e.g. `Reconnect` `e8 05` -> `ea 05`) |
| reverse on that output as the base (`300` -> `2`) | every stage PASS 34 s; `IpDrv.u` 83,124 -> **83,120** sha `669c831bcdc0b4dd35a489709dc8b4dfba46515912c81bf4a044d4aa40cf5595`, the shipped file byte for byte (17 identical + the expected edit) |
| `Stargateeffects/RingTransportEmitter`: `const DEFAULT_HEIGHT = 5000.0;` -> `25000.0` (used in bodies) | `Stargateeffects.u` 131,482 -> **131,484** (`ea02f50a...`), manifest **17 identical + 1 expected**, 35 s. **4** exports differ: `ScriptText` 1,231 -> 1,232, `Const DEFAULT_HEIGHT` payload 12 -> **13** (`00 00 00 09 " 25000.0" 00`), `Function Initiate` (296 -> 296) and `Function Timer` (65 -> 65) recompiled with the new float constant |
| reverse on that output (`25000.0` -> `5000.0`) | every stage PASS; `Stargateeffects.u` **131,482** sha `d7dad2fa45f0360da092b0d795e0672cf3f276228044ebdab113740b15ad6ca5`, the shipped file byte for byte |
| `GamePlay/PuzzleTrigger`: `MAX_CORRECT_MOVER = 5;` -> `6` (a bracketed use in a body) | repack FAIL in 37 s: `GamePlay.u: PuzzleTrigger.max_correct_mover: the edit changes a const used as a dimension outside a class-level var (a parameter, local or struct member record is not rewritten here)` |
| `StargateMenus/InGameScoreboard`: `NumRows = 10;` -> `11` (spelled in `Engine.u:xWeatherEffect`) | repack FAIL in 37 s: `... const numrows is also spelled in Engine.u:xWeatherEffect (1 class(es) in other packages); only a const no other package names compiles here` |

`docs/UNKNOWNS.md` U79 carries the rule and its boundary; nothing boots.

## A const edit rewrites a parameter/local ArrayDim, admits a body subscript and resolves a mention by nearest declarer (measured 2026-12-21)

The section above left 156 of 368 consts refused, and three pieces of that boundary were the rule's
conservatism rather than the format's: `_const_admissible` refused any `[...]` containing the const outside
a class-level `var` declaration (29 consts, 41 counting overlaps), and any mention of the const in another
class, same package or not (127 consts). Measured over all 368 `Const` exports, **41** consts carry a `[...]`
use outside a class-level `var`: **36** only in a body expression, **2** in a body and a `var`, **3** in a
function signature and a `var` (`Engine.XBoxPlayerInput.MaxFilterEntries`,
`StargateGame.TeamDeathMatch.NUMTEAMS`, `StargateVehicles.AlkeshBomber.ALKESH_NUMENGINES`), and **0** in a
struct-member declaration. Of the 127 mentioned consts, **81** have a mentioner whose `Super` chain resolves
the name to the edited class and **46** resolve to another class's same-named const or to no const at all
(an enum constant or a property of that name).

**The rule now.**
- A **body use** (an array subscript or any expression) is the emitter's: the whole package's bodies are
  recompiled from the edited tree, and `uscript-emit.py` folds the const's literal at every expression site.
- A **parameter's or a local's `ArrayDim`** is the declaration's `[...]` resolved through the class's and
  its ancestors' consts; the declaration text itself does not move, so `apply_signature_edits` never saw
  it. `apply_const_dim_edits` reads the class's declarations with the old and the new text (`signature_of`
  + `sig_child_specs`), keeps the ones whose text is unchanged and whose specs differ only in `ArrayDim`
  (`_const_specs_dim_only`), and rewrites the child record's dword only when the shipped one equals the old
  resolution (`_const_sig_spans` classifies the bracket positions).
- A **mention in another class** is a dependency only when that class's own chain resolves the name to the
  edited class: `_const_nearest_declarer` walks the mentioner's `Super` chain across packages with
  `ffr._parent` and takes the first class that declares `const NAME` (`_const_nearest_index`; the emitter's
  `cst` is built nearest first). A mention that resolves elsewhere does not move with this edit and no
  longer refuses it. A mention that resolves to the edited class -- a descendant's body or record -- still
  refuses by name: the descendant cascade is not written here.
- A **struct-member dimension** is refused by name when one appears (none in the shipped corpus).

`tools/uscript-package.py --check` drives the new helpers (`_const_sig_spans` over a synthetic class with a
`var`, a parameter and a local bracket; `_const_specs_dim_only` on a moved dim and a moved flag word;
`_const_nearest_index` on a nearer and a shadowed declaration). `_const_other_mentions` now reads the shared
per-System index (`_const_sys_index`) instead of reopening eighteen packages per const name.

**Admissibility split** (`_const_admissible` over all 368 `Const` exports): **212 of 368** admitted under
the old rule -> **287 of 368**; the **81** refusals are every one a mention whose chain resolves the name to
the edited class.

| build (`tools/build.sh --target hybrid --emit --edit`, every stage PASS, nothing boots) | result |
|---|---|
| `StargateMenus/InGameScoreboard` `NumRows = 10` -> `11` -- previously refused (`Engine.u:xWeatherEffect` spells it; its chain resolves the name to no const) | `StargateMenus.u` 285,884 -> **285,884** sha `de0ae1b4...`, 3 exports differ: `FillList` body 119 (`2c 0a` -> `2c 0b`), `Const` payload 9 (`"10"` -> `"11"`), `ScriptText` 4,191; manifest 17 identical + 1 expected, `Engine.u` byte-identical; reverse `11` -> `10` on that output returns `773c6f97...`, the shipped file |
| `StargateMenus/VirtualKeyboardPanel` `kShift = 1` -> `2` -- body subscripts only | 4 exports differ: `KeyboardOnClick` 374 -> **375**, `ShiftKey` 42 -> **43**, `Const` 8, `ScriptText` 16,596; 2 payloads resized (`1` is one-byte `26`, `2` is `2c 02`), 0 refused |
| `StargateVehicles/AlkeshBomber` `ALKESH_NUMENGINES = 4` -> `5` -- a local's and two `var`s' dims | `StargateVehicles.u` sha `d4903863...`, 8 exports differ: `Engines` 14 and `EngineBone` 12 (`ArrayDim` 4 -> 5), the local `EngineRelativeRotation` 13 (`000008 04000000` -> `000008 05000000`), 3 bodies, `Const`, `ScriptText`; a rerun gives the same sha; reverse `5` -> `4` on that output returns `e7a9540e...`, the shipped file |
| `Engine/XBoxPlayerInput` `MaxFilterEntries = 4` -> `5` -- two parameter dims | `Engine.u` 3,090,635 -> **3,090,635** sha `355a2150...`, 7 exports differ: `filter` on `FilterOutput` and `GetComponentAccel` 13 each, `StrafeFilter` 14 and `ForwardFilter` 13, `FilterOutput` body 124, `Const`, `ScriptText`; 3,842 Function payloads (3,398 emitted, 444 relay), 0 refused, manifest 17 identical + 1 expected |

**What it does not prove.** Nothing boots (the disc experiment is the runtime stream's instrument). A
const a descendant's chain resolves (81 exports) still refuses -- that cascade is not written; adding or
removing a `const` declaration is a record-set edit (`--add`/`--drop`'s job); an expression-valued const
has no byte oracle; and the struct-member dimension refusal has no shipped instance to exercise it.
*(Corrected in the closing section: the cascade is written -- `--const-cascade-plan` / `--const-cascade` --
and `--drop`/`--add ...const:NAME` carry the declaration edit; an expression-valued const is 0 of 368, a
measured negative.)*

## A const value cascades to a descendant's body and var dimension, and a `const` declaration drops and adds (measured 2026-12-21)

The section above left three boundaries: a const a descendant's chain resolves (81 exports) refused, a
`const` declaration added or removed unclaimed, and an expression-valued const with no byte oracle. The
cascade is written now, `--drop`/`--add PACKAGE/CLASS.const:NAME` are record-set edits, and the third is a
measured negative.

**The mention census.** Of the 368 `Const` exports, **81** have at least one mentioner whose `Super` chain
resolves the name to the owning class: **243** mentioner (const, class) rows over **10** packages (UDebugMenu
80, StargateGame 60, UWindow 44, GUI 23, StargateContent 20, Engine 5, Editor 4, StargateMenus 4, UPreview 2,
Stargateeffects 1), 78 same-package and 165 cross-package. Classifying every mention site: **572 body**, **1
var dimension** (`StargateContent.StaffWeaponProjectile.NormalSpawnSound[MAX_SPAWN_SOUNDS]`, the const
`Engine.Projectile.MAX_SPAWN_SOUNDS`), **0** parameter/local dimension, **0** struct-member dimension, **0**
const value. The value census over the same 368 declarations: **354 number, 13 quoted, 1 vector, 0
expression-valued** (`tools/uscript-consts.py`'s `literal_kind`).

**The cascade.** `--const-cascade-plan PACKAGE/CLASS=FILE` (run by `tools/build.sh` beside the flag, group,
super and rename plans) diffs the edit's declared const values against the shipped class text and writes the
resolved mentioner rows to `const-cascade.csv` (`package,class,const,kind,old_value,new_value`); the mentioner
packages join the plan's package list, so `--only` recompiles their bodies against the edited tree and stage 6
writes them from the emitter's output. `--const-cascade` admits each planned mention in `_const_admissible`
and rewrites a `var_dim` row's `ArrayDim` from the old resolution to the new one (a block in
`rebuild_package`: the ancestor text declaring the const is patched to the new value for the second
resolution, and the shipped dword must equal the old one). A mention in a parameter/local or struct-member
dimension is written as `kind=refused` and stays refused by name (0 in the corpus).

| build (`tools/build.sh --target hybrid --emit --edit`, every stage PASS, nothing boots) | result |
|---|---|
| `Engine/Projectile` `MAX_SPAWN_SOUNDS = 3` -> `4` | plan prints cascade package `StargateContent`; manifest **16 identical + 2 expected**. `Engine.u` 3,090,635 -> **3,090,635** sha `93043c5f...`: 4 exports differ -- `Const MAX_SPAWN_SOUNDS` payload ` 3` -> ` 4` (7 bytes), `ObjectProperty SpawnSound` `ArrayDim` 3 -> 4, `PostBeginPlay` 416 bytes with one immediate `2c 03` -> `2c 04` at script offset 304, `ScriptText` 12,636 (the edited line); 19 `Function` pairs in `Projectile` recomputed with an unmoved position. **`StargateContent.u`** (the cascade package) 1,743,988 -> **1,743,988** sha `c2b5db85...`: 2 exports differ -- `ObjectProperty StaffWeaponProjectile.NormalSpawnSound` `ArrayDim` 3 -> 4, `PlayNormalSpawnSound` 109 bytes with `2c 03` -> `2c 04` at script offset 13 |

**The declaration edit.** `--drop PACKAGE/CLASS.const:NAME` cuts the `const` line, removes its `Const` export
record, relinks the class member chain and renumbers (the enum drop's rule); `--add
PACKAGE/CLASS.const:NAME=FILE` inserts the declaration and appends the record. The `Const` export record's
`Flags` word is **0x70000 on 368 of 368** -- the one kind that is not the modal `0x70004` (`Enum` 222 of 222,
`Struct` 178 of 178, `Function` 12,472, `State` 553), so `--add ...const:NAME` writes `0x70000` and
`--roundtrip` of the tail-name const below closes on that byte; the payload is
`[0][0][Next][length][raw right-hand side][NUL]`; the class chain holds a class's `Const`s in descending
declaration order (**62 of 62** classes with two or more).

| round trip (`--roundtrip`, emit dir for the package) | result |
|---|---|
| `UWindow/UWindowWin95LookAndFeel.const:BRSIZEBORDER` (the only const whose name is the name table's last entry: 1,387 of 1,388) | `UWindow.u` 652,275 -> **652,204** -> **652,275**, drop->add and add->drop **byte-identical** |
| `IpDrv/MasterServerUplink.const:MSUPROPNUM` (name 414 of 445) | 83,120 -> 83,055 -> 83,120; **0 payloads differ**; 84 of 445 name rows move: the drop prunes the released entry where it sits and the add appends it at the table's tail |

**The name-table boundary, and the enum claim it corrects.** The round trip closes byte for byte only when
the released name entry is the table's tail (**1 of 368** consts) or is still referenced elsewhere; for a
mid-table name the drop prunes the entry where it sits (the prune-everywhere rule) and the add appends it at
the tail, so the file differs by that rotation alone. The enum round trip the section above quoted as
byte-identical (`IpDrv/MasterServerUplink.enum:EServerToMaster`, name 324 of 445) now measures 83,120 ->
82,909 -> 83,120 with **0 payloads differing and 121 of 445 name rows moved**, because the prune-everywhere
rule landed after that measurement. `--add ...enum:NAME` also raised `UnboundLocalError: name_index` on
`main` (the `added` tuple read a `name_index` that was only assigned in the struct branch, since
`7e9262ae`); both are fixed here.

**Measured negatives.** An expression-valued const (0 of 368), a struct-member dimension mention (0), a
parameter/local dimension mention (0), and a descendant's mention in a record other than a class-level `var`
have no shipped instance; the writer refuses each by name.

**What it does not prove.** Nothing boots (the disc experiment is the runtime stream's instrument). A
mid-table name's round trip is not byte-identical (the name-table rotation above); a descendant mention that
is a parameter/local or struct-member dimension refuses; a cascade composed with a rename or a second edit in
one run is not measured here (one edit, one cascade package). *(Corrected in the closing section: nine
builds compose the cascade with a rename and with a second edit, and three writer defects are fixed.)*

## A const cascade composes with a rename and a second edit in one run (measured 2026-12-21)

The const-cascade section above left one question open: a cascade composed with a rename or with a second
edit in one run, measured on one edit at a time. Nine builds through `tools/build.sh --target hybrid --emit`
(every stage PASS, nothing boots; `Engine/Projectile` `MAX_SPAWN_SOUNDS = 3 -> 4` is the cascade edit unless
the row names its own) answer it, and three writer defects the compositions exposed are fixed.

| composition | flags | manifest | result |
|---|---|---|---|
| two const edits, one cascading | `--edit Engine/Projectile` (`MAX_SPAWN_SOUNDS 3 -> 4`) + `--edit Stargateeffects/RingTransportEmitter` (`DEFAULT_HEIGHT 5000.0 -> 25000.0`) | 3 expected / 15 identical | `Engine.u` 3,090,635 `93043c5f`, `StargateContent.u` 1,743,988 `c2b5db85`, `Stargateeffects.u` 131,484 `ea02f50a` -- each the single-edit build's own sha |
| two const edits in one class | `--edit Engine/Projectile` with `MAX_SPAWN_SOUNDS = 4` and `MAX_IMPACT_SOUNDS = 4` | 2 expected / 16 identical | `Engine.u` 3,090,635 `124edbdc`, `StargateContent.u` 1,743,988 `c2b5db85`; one cascade row (`max_spawn_sounds`, `var_dim`) |
| cascade + rename of the const's own class | `Engine/Projectile` -> `ProjectileX` and `MAX_SPAWN_SOUNDS = 4` | 5 expected / 13 identical | `Engine.u` 3,090,663 `98eb3c7d`, `GamePlay.u` 334,725 `eb81b4de`, `StargateContent.u` 1,743,994 `9350a7e7`, `StargateGame.u` 3,031,692 `2c7605ea`, `StargateVehicles.u` 498,892 `89fe0dc8`; 5 rename rows (owner + 4 importers), 1 const-cascade row |
| cascade + rename cascade | `Sharpeffects/SE_HOL_BurnLoop` -> `SE_HOL_BurnLoopX` + the const edit | 3 expected / 15 identical | `Engine.u` `93043c5f`, `Sharpeffects.u` 365,843 `0f258a27`, `StargateContent.u` 1,743,989 `d0e1b54d` |
| cascade + rename of the mentioner class | `StargateContent/StaffWeaponProjectile` -> `StaffWeaponProjectileX` + the const edit | 2 expected / 16 identical | first refused (`the const cascade names class staffweaponprojectile, the package declares none`); after the fix `Engine.u` `93043c5f`, `StargateContent.u` 1,743,994 `3d52ad91` (4 texts resized) |
| cascade + `--default-edit` + `--drop` on the edited class | `--default-edit StargateContent/StaffWeaponProjectile.MaxDamage=150.0 --drop Engine/Projectile.var:TossZ` | 2 expected / 16 identical | first refused (`the tree's text and the derived text differ; a drop cuts exactly one declaration`); after the fix `Engine.u` 3,090,579 `9f058544` (export 13768 cut, text 12,623 -> 12,604, exports 17,980 -> 17,979), `StargateContent.u` 1,743,988 `a85586a3` |
| cascade + `--add` var | edit file also carries `var int ProbeCounter;` + `--add Engine/Projectile.var:ProbeCounter=decl_probe.uc` | 2 expected / 16 identical | `Engine.u` 3,090,708 `a58d3aee` (`ProbeCounter` `IntProperty` payload written, text +23, 1 payload resized), `StargateContent.u` `c2b5db85` |
| two drops on one class | `--drop Engine/Projectile.var:TossZ --drop Engine/Projectile.var:ZeroCollider` | 1 expected / 17 identical | first refused (`the text declares no var TossZ`); after the fix `Engine.u` 3,090,520 `c4d3bdaf`, exports 17,980 -> 17,978, text 12,623 -> 12,576 |
| drop + add on one class | `--drop Engine/Projectile.var:TossZ --add Engine/Projectile.var:ProbeCounter=decl_probe.uc` | 1 expected / 17 identical | first refused (`17980 exports after the rebuild, wrote 17979`); after the fix `Engine.u` 3,090,652 `8e8327c0`, exports 17,980 -> 17,980, `ProbeCounter` written, `TossZ` cut |

**The three fixes.**

- **A cascade row names the shipped class spelling.** `--flag-cascade`, `--group-cascade` and
  `--const-cascade` are planned from the shipped texts, so their `class` column is the shipped spelling; a run
  that also renames that class has already written the new name index, and `apply_class_name_edits` records
  `st["class_name_alias"][new.lower()] = old`. `cascade_class_export(pkg, cc, st)` matches either spelling and
  the three cascade lookups go through it (the const path is the one measured; the flag and group paths are
  covered by the `--check` fixture only).
- **A declaration drop cuts the tree's own text.** `tools/build.sh` skips `--tree-drop` for any class an
  `--edit` names, and applies **every** drop on a class to the tree in one pass, while the writer derived each
  drop from the shipped text -- so an edit+drop or a two-drop run refused. `tree_derived(old_text, tree_text,
  derive)` picks the source: no tree, or a tree equal to the shipped text, derives from the shipped text; a
  tree equal to the derivation from the shipped text is a drop-only run's pre-cut tree; a tree that still
  carries the declaration (the `--edit` text, or the once-cut text) derives from the tree; a tree that already
  lacks it (every drop applied in the tree half) is the final text beside the cut the shipped text derives.
  The six drop paths (`var`, `delegate`, `enum`, `struct`, `const`, `function`) use it.
- **`exports_after` is the table's count after every table edit.** The drop recorded the interim count
  mid-run and the later `!= export_count0` test skipped the update when an add brought the count back to the
  shipped number, so `verify` compared the read-back file to the interim count; it is now re-recorded whenever
  a table edit (`dropped or added`) ran.

**Control.** The plain builds reproduce byte for byte under the final tool: the two-const build gives
`Engine.u` `93043c5f` / `StargateContent.u` `c2b5db85` / `Stargateeffects.u` `ea02f50a` and the rename build
`93043c5f` / `3d52ad91`, the same shas as their first runs.

**What it does not prove.** Nothing boots (the disc experiment is the runtime stream's instrument). A flag or
group cascade through a same-run rename has no build (synthetic fixture only); a rename that appends a shared
name entry as the cascade row's own class is not measured; expression-valued consts (0 of 368), struct-member
and parameter/local dimension cascade rows (0) and a `--drop` of the const's own declaration beside its value
edit are not measured. `--add ...=DECLFILE` reads the file (a literal `decl` is opened as a path, measured as
`FileNotFoundError: 'decl'`). *(Corrected in the closing section: the flag and group cascades through a same-run rename, a shared-name append rename as the cascade row's own class, and a `--drop` of the const's own declaration beside its value edit are all measured.)*


## A cascade row on a class the same run renames, and a const drop beside its value edit (measured 2026-12-21)

The section above left three residuals: a flag or group cascade through a same-run rename (synthetic fixture
only), a rename appending a shared name entry as the cascade row's own class, and a `--drop` of a const's own
declaration beside its value edit. All three are measured, and the first two exposed two writer defects.

**The plan dropped every class the run also edited.** `plan_class_edits` skipped each `k in edited` when it
made cascade rows, on the assumption the class's own edit writes its own fields, so a descendant the same run
renames (its declaration unchanged) got no row at all:

- pre-fix, dropping `noteditinlinenew` from `Engine/TexModifier` while renaming `Engine/TexMatrix` to
  `TexMatrixX` failed at repack: `FAIL uscript-package: Engine.u -- Engine.u: TexModifier: the edit moves the
  ClassFlags of 1 descendant class(es) (engine.texmatrix) in engine; the inherited-word cascade is not
  written`, its `flag-cascade.csv` header-only;
- pre-fix, adding `config(SGProbeCfg)` `hidecategories(SGProbeCat)` to `Engine/Armor` while renaming
  `Engine/Shield` to `ShieldX` passed the manifest with Shield's record left at its shipped closing group
  (`cfg='System'`, `cats=[]`, payload 149, sha `92551b76...`) while the plan's own rows gave the eight
  descendants below it `sgprobecfg` -- a silent stale field rather than a refusal.

**The change** (`tools/uscript-package.py`). `cascade_rows_for(k, edited, over_sup, words, words_v, withins,
withins_v, sup)` computes one key's flag and group rows: an edited class whose own declaration fields (its
words, `Within`, base) are unchanged keeps its cascade row (its own edit leaves the payload as shipped, so
the ancestor edits' delta is the row), while a class whose own declaration moved still gets no row (its own
writer path, as before). `st["class_front_delta"][export index]` records the payload-front delta each edited
Class's own edit chain leaves; a rename that appends a shared name entry grows the front (a wider compact name
index), so the cascade loops write at the shifted position: `cascade_flags_pos` advances the census
`flags_pos` for the `--flag-cascade` loop and `apply_group_cascade` passes the same delta to
`class_group_pos(..., delta=...)` (it passed `0`). `--check` drives `cascade_rows_for` (a renamed descendant
gets the ancestor's row; one whose declaration moves gets none) and `cascade_flags_pos`.

**Measured** -- `tools/build.sh --target hybrid --emit`, every stage PASS, nothing boots; the repeated runs
on the final tool reproduce their shas:

| build | edits / cascade rows | manifest | result |
|---|---|---|---|
| flag, ancestor renamed | `Engine/TexModifier` -> `TexModifierX`, `noteditinlinenew` dropped; row `engine,texmatrix 0x2012 -> 0x3012` | 16 identical + 2 expected | `Engine.u` 3,090,635 -> 3,090,645 sha `dec1490d...` (10 payloads resized, 9 texts changed); `StargateGame.u` 3,031,678 -> 3,031,679 `16cfe16d...` (the rename's import row) |
| flag, edited descendant renamed in place | same drop plus `Engine/TexMatrix` -> `TexMatrixX`; row `engine,texmatrix 0x2012 -> 0x3012` (pre-fix refused) | 17 identical + 1 expected | `Engine.u` 3,090,635 -> 3,090,620 sha `1a911033...`; names 10,406 unchanged; pairs 3,842 of 3,842 exact; repeated `1a911033...` |
| flag, shared-name append row | `Engine/Armor` gains `safereplace` plus `Engine/Shield` -> `ShieldX`; 8 rows, `engine,shield 0x4000012 -> 0x4000052` | 15 identical + 3 expected | `Engine.u` 3,090,635 -> 3,090,670 sha `9476b36a...`, names 10,406 -> 10,407 (`ShieldX` appended at 10,406), ShieldX payload 149 unchanged, `ClassFlags` `0x6000036 -> 0x6000076` at 50 (census 49 + front delta 1); `StargateContent.u` 1,743,988 -> 1,744,003 `dc497908...`; `StargateGame.u` 3,031,678 -> 3,031,701 `ff3cb496...` |
| group, ancestor renamed | `Engine/TexModifier` -> `TexModifierX` + `config(SGProbeCfg)` `hidecategories(SGProbeCat)`; 10 descendants x (cfg, cats) = 20 rows | 16 identical + 2 expected | `Engine.u` 3,090,635 -> 3,090,782 sha `6f0cc5a0...`; `StargateGame.u` 3,031,679 `16cfe16d...` |
| group, shared-name append row | `Engine/Armor` + `config(SGProbeCfg)` `hidecategories(SGProbeCat)` plus `Engine/Shield` -> `ShieldX`; 10 rows (the pre-fix build missed `engine,shield`'s two) | 15 identical + 3 expected | `Engine.u` 3,090,635 -> 3,090,748 sha `3e95a994...`, names 10,406 -> 10,409 (`sgprobecfg`, `sgprobecat`, `ShieldX` appended), ShieldX payload 149 -> 154 carrying `cfg=sgprobecfg` `cats=sgprobecat` (pre-fix 149 and stale `cfg='System'`, sha `92551b76...`); `StargateContent.u` -> 1,744,021 `c718885f...`; `StargateGame.u` -> 3,031,746 `ad735738...` |
| const drop beside its value edit | `StargateVehicles/AlkeshBomber` `ALKESH_NUMSUBPARTS = 10 -> 12` and `--drop StargateVehicles/AlkeshBomber.const:ALKESH_NUMSUBPARTS` | 17 identical + 1 expected | `StargateVehicles.u` 498,874 -> 498,792 sha `a4834e59...`, identical to the drop-only control (498,792, `a4834e59...`); 1 export dropped, 18 pairs shifted; repeated `a4834e59...` |

**A cascade test needs a word the chain does not already carry.** The first flag attempt added `native` to
`Engine/Armor`; the build passed with a header-only `flag-cascade.csv`, because `Core.Object` declares `native`
so no descendant's expectation moved. `safereplace` (not on the chain) is what moves Shield and its eight
descendants.

**What it does not prove.** Nothing boots (the disc experiment is the runtime stream's instrument). A class
that is both a cascade row and changes its own declaration fields (words, `Within`, base) still gets no
cascade row -- its own writer path, an unmeasured composition; expression-valued consts (0 of 368),
struct-member and parameter/local dimension cascade rows (0) stay refused by name; a mid-table name's round
trip still differs by the name-table rotation.


## An edited ancestor's declaration reaches a descendant the same run edits (measured 2026-12-21)

The 2026-12-21 section above left one composition open: a class that is both a cascade row and changes its
own declaration fields. `cascade_rows_for` gives such a class no cascade row (its own writer path), but both
own writers (`apply_class_flag_edits`, `apply_class_group_edits`) computed the new expectation against the
base's ancestor chain, and `changed_flag_descendants` scored descendants on the base's own words -- so the
edited ancestor's same-run change was dropped. Two builds on `Engine/TexModifier` and `Engine/TexMatrix`
(both in `Engine.u`; nothing boots) measured both halves before the fix:

| pre-fix edit (`tools/build.sh --target hybrid --emit --edit ...`) | result |
|---|---|
| `TexModifier` drops `noteditinlinenew`; `TexMatrix` adds `safereplace` (flag cascade + own word edit) | repack **FAIL**: `TexModifier: the edit moves the ClassFlags of 1 descendant class(es) (engine.texmatrix) in engine; the inherited-word cascade is not written` -- 0 Function payloads written, 1 refused |
| `TexModifier` adds `config(SGProbeCfg)` `hidecategories(SGProbeCat)`; `TexMatrix` adds `within Actor` (closing-group cascade + own group edit) | every stage PASS, but `Engine.u` 3,090,635 -> 3,090,782 sha `731f57dd...`: `TexMatrix`'s record stays at `cfg='System'` `cats=['Object','Material']` with its new `within='Actor'`, while the ten sibling descendants get `cfg=sgprobecfg` `cats` carrying `sgprobecat` from the cascade rows |

**The change** (`tools/uscript-package.py`, `tools/build.sh`).

* `plan_class_edits` returns `decl_rows` -- every `--edit` spec's new `words`, `Within`, base and `own_path`
  (the `class_edit_own_path` test factored out of `cascade_rows_for`) -- and `run_flag_cascade_plan` writes
  it with `--decl-edits-out` (`package,class,words,within,base_package,base_class,own_path`).
  `tools/build.sh` passes that CSV to stage 6 as `--decl-edits`.
* `load_decl_edits`/`decl_edit_tables` turn it into `words_full`, `withins_full` and `over` (each edited
  class's new base), so a writer computing an edited class's expectation walks the ancestor chain as the run
  leaves it. `apply_class_flag_edits` and `apply_class_group_edits` use them for an `own_path` class
  (without the CSV, `own_path` falls back to the edited declaration for synthetic fixtures).
* `changed_flag_descendants` takes `words_new`/`over` and scores a moved descendant on its new own words and
  new base. A descendant the same run edits is `own_path` and its own writer handles it (the coverage check
  skips it); every other moved descendant still needs its `--flag-cascade` row.
* `--check` fixtures drive the `decl_rows` beside the cascade rows, the CSV round-trip,
  `decl_edit_tables`, and `changed_flag_descendants` on a descendant that spells the moved word itself (it
  stays unmoved).

| post-fix build (`--target hybrid --emit`, every stage PASS, nothing boots) | result |
|---|---|
| flag: `TexModifier` drops `noteditinlinenew`; `TexMatrix` adds `safereplace` | `Engine.u` 3,090,635 -> **3,090,630** sha `5bfb62dd...`; 2 payloads resized (both `ScriptText`), names 10,406 / exports 17,980 unchanged; `TexModifier` `ClassFlags` 0x2012 -> **0x3012**, `TexMatrix` 0x2012 -> **0x3052** (the dropped word's 0x1000 + own 0x40), 0 refused |
| group: `TexModifier` adds `config(SGProbeCfg)` `hidecategories(SGProbeCat)`; `TexMatrix` adds `within Actor` | `Engine.u` 3,090,635 -> **3,090,787** sha `8471f399...`, names 10,406 -> **10,408**, exports 17,980 unchanged; `TexMatrix` record `cfg=sgprobecfg` `cats=['Object','Material','sgprobecat']` `within=Actor`; `TexCoordSource` and the other nine siblings also `cfg=sgprobecfg` |
| cross-axis: both edits in one run (`TexModifier` drops `noteditinlinenew` + adds `config`/`hidecategories`; `TexMatrix` adds `safereplace` + `within Actor`) | `Engine.u` 3,090,635 -> **3,090,782** sha `1e132da2...`, names 10,406 -> **10,408**; `TexMatrix` `ClassFlags` **0x3052** and `cfg=sgprobecfg` `cats=['Object','Material','sgprobecat']` `within=Actor`; repeated with the same sha256 |

**What it does not prove.** Nothing boots (the disc experiment is the runtime stream's instrument). A class
whose own edit changes its `extends` base in the same run an ancestor's declaration moves was not built
separately (the `over` table carries the new base, and the plan's base-drop check is unchanged);
expression-valued consts (0 of 368) and struct-member or parameter/local dimension cascade rows (0 in the
corpus) stay refused by name; a mid-table name's round trip still differs by the name-table rotation.


## A mid-table name round trip closes, and the table edit keeps its data offsets (measured 2026-12-22)

`--add` appends a name the table no longer carries at its tail, so a declaration one invocation drops and the
next adds back rotated the name table: the entry landed at the end and every index after its old slot shifted
down a row (`IpDrv/MasterServerUplink.const:MSUPROPNUM`, name 414 of 445: 84 of 445 name rows moved). A
round trip of a declaration whose name sits mid-table now closes byte for byte:

- `tools/uscript-package.py`'s `renumber_names(pkg, kinds, blobs, st, order)` moves every present entry whose
  name `order` lists to its rank among the listed names and keeps an unlisted entry at the tail; every
  name-index site walks with the same `collect_name_sites` collector `prune_names` uses (table fields, fronts,
  property categories, enum entries, class closing groups, scripts and defaults streams), in both directions:
  a site crossing a compact width is re-encoded and counted (`name_remap_resized_sites`). `--roundtrip` passes
  the shipped package's own name table as `order` to its add build, and a payload the walk cannot account for
  refuses the renumber (`name_remap_unread`) instead of shifting indices it cannot see.
- `tools/pkg-write.py`'s `relayout_blobs` takes the layout solve's seed (`offsets`) and `record_order`: the
  `at` branch of `rebuild_package` used to write the packed record-order offsets back onto `pkg.exports`, and
  after an insertion every later record's `offset` then named another export's bytes in `pkg.data` -- the
  defaults walk read the wrong slice and returned unread (`Core.u`: `SimpleCommandlet` and
  `HelloWorldCommandlet`). The seed now travels as its own map, payload placement in record order is explicit,
  and the records keep the offsets they were read at.
- `set_front_soft` relinks a chain through an operator `Function`'s front, whose sixth value is the symbol's
  name index rather than the record's (`member_next` already read such a front raw): `Core.Object.const:Pi`'s
  predecessor is an operator declaration, so the five drop relink loops and `link_member` use the raw fallback.

| `--roundtrip` (`--emit-dir` = the full-corpus emit) | bytes shipped -> dropped -> added | drop->add | add->drop |
|---|---|---|---|
| `IpDrv/MasterServerUplink.const:MSUPROPNUM` (414 of 445) | 83,120 -> 83,055 -> 83,120 | identical | identical |
| `IpDrv/MasterServerUplink.enum:EServerToMaster` (324 of 445) | 83,120 -> 82,909 -> 83,120 | identical | identical |
| `UWindow/UWindowWin95LookAndFeel.const:BRSIZEBORDER` (tail name) | 652,275 -> 652,204 -> 652,275 | identical | identical |
| `Core/Object.const:RF_Standalone` | 79,165 -> 79,074 -> 79,165 | identical | identical |
| `Core/Object.const:MaxInt` | 79,165 -> 79,091 -> 79,165 | identical | identical |
| `Core/Object.enum:EDetailMode` | 79,165 -> 79,057 -> 79,165 | identical | identical |

**A class that both re-bases and sits under an edited ancestor builds.** `Engine/TexMatrix`'s `extends`
changes `TexModifier` -> `Modifier` while `Engine/TexModifier` drops its `noteditinlinenew` word. Control
(base change alone) and composition (`tools/build.sh --target hybrid --emit`, every stage PASS, nothing
boots): both PASS with `Engine.u` 3,090,613 bytes the one expected diff; the control is sha `cc92dc3f...` with
`TexMatrix` `Super=Modifier` `ClassFlags 0x3012`; the composition is sha `89fc8b8e...` because `TexModifier`'s
own dword moves `0x2012 -> 0x3012`, while `TexMatrix`'s super, `ClassFlags` and closing group are unchanged
from the control, and `flag-cascade.csv`/`group-cascade.csv` are header-only (the re-based class is no longer
a descendant of the edited ancestor, and no cascade row is written for it).

**What it does not prove.** Nothing boots. A complete const/enum round-trip sweep was not run: the measured
set is the six rows above plus `Core/Object.const:Pi` (now passes the drop after `set_front_soft` but still
differs both ways: 79,165 -> 79,077 -> 79,165) *(superseded in the closing section: it closes with the operator-front read, and the `DoNo` difference below was a residue body in that emit dir)* and `Core/Object.enum:ESheerAxis` (no row; drop refused). The
`--emit-dir` used for the round trips is `$WORK/full-emit`; `StargateMenus/SinglePlayerNewGame.DoNo` differs
on it (285,884 -> 285,783 -> 285,885) on `origin/main` as well, so that difference predates this change.

## An operator front moves with the table, a struct enum is located, and a stale emit dir is named (measured 2026-12-22)

A `Function` front is six compact values ending on the export's name; an **operator** declaration's sixth value
is its **symbol**'s name index (`!`, `==`) rather than the record's composed name (`Not_PreBool`), so
`front_at`'s name check refuses it. Two table passes caught the `ValueError` as `fronts_unread` and left the
record's `Super`/`Next`/`Children` where they were: `relocate_records` (`--at`) and `renumber_after_removal`.
`Core/Object.const:Pi` sits right after `Not_PreBool` in `Object`'s member chain, so its drop->add round trip
wrote `Not_PreBool`'s `Next` as the appended slot `906` (`4a 0e`) where the shipped table has `677` (`65 0a`):
**79,165 -> 79,077 -> 79,165 bytes, differing both ways**, and the add->drop pass differed at the same two
bytes. `front_any` reads a named front at its kind's length and falls back to the raw values for the symbol
front: the last slot is a name index and is never remapped, while `Super`/`Next`/`Children` (slots 0/2/4)
shift with the table. After the change `Core/Object.const:Pi` is **79,165 -> 79,077 -> 79,165 identical both
ways** and `Core/Object.enum:EDetailMode` **79,165 -> 79,057 -> 79,165 identical both ways**; `--check` drives
both passes with an operator front whose symbol index sits inside the remapping range, so a slot-5 remap
would show.

**The `StargateMenus/SinglePlayerNewGame.DoNo` difference was the emit dir, not the writer.** The `--emit-dir`
those round trips read (`$WORK/full-emit`) was written 2026-12-15 and carried one residue body
(`stargatemenus/MainMenu.InitComponent`: an older tree's `"Build: X"` literal, 51 bytes, against the shipped
50-byte `"Build: "` body), which `emit_bodies` writes over the shipped payload -- so every StargateMenus round
trip came out 285,885 bytes. A fresh full emit from the current emitter (`tools/pkg-script-text.py --tree` into
`$WORK/rt-tree`, then `tools/uscript-emit.py --tree $WORK/rt-tree --dump $SYSTEM -o $WORK/rt-emit
--residue-out $WORK/rt-emit/res`: 11,690 rows, **0 residue rows**) closes it: `DoNo` is **285,884 -> 285,782 ->
285,884 bytes, identical both ways**. `run_roundtrip` now names the emit dir's differing bodies before its
table and inside a failing row's note (`emit_differing_bodies`), so a stale emit cannot be read as a
round-trip defect again.

**Two of the 222 `Enum` exports are members of a `Struct` the class text declares**, not of the class's own
chain: `Core.Object` 62 (`struct Scale { enum ESheerAxis ... }`) and `Engine.MultiPassMaterial` 5948 (`struct`
holding `enum EOutputBlending`). `enum_declaration_export` matched only an `Enum` whose `Outer` is the class, so
`Core/Object.enum:ESheerAxis` was refused with "Object carries no `Enum` export" -- a wrong reason. The locator
now looks in the class's `Struct` children too, and the drop takes its owner from the enum's `Outer` with the
head slot by kind (4 for a `Struct`, 3 for a `Class`, the same rule the function drop already used). Both now
refuse by the actual rule: each is named by a `ByteProperty`'s type reference (`SheerAxis`,
`ShaderOutputBlending`), which keeps the enum. `Core/Object.enum:ESheerAxis` now reads `drop refused:
Object.enum ESheerAxis is named by ByteProperty SheerAxis names it as its type; a record that names the enum
keeps it`, and `Engine/MultiPassMaterial.enum:EOutputBlending` the same for `ShaderOutputBlending`.

**What it does not prove.** Nothing boots. Neither struct-owned enum can drop without a reference cascade, and
a full 590-declaration const/enum sweep is not measured here: the per-spec cost measured on the two big
packages is **75 s** for `Engine/Projectile.const:MAX_SPAWN_SOUNDS` and **184 s** for
`StargateGame/BotEnemy.const:AVERAGECHARGETIME`, so the 311 declarations of those two packages alone would be
about 9 hours at one spec per writer run.


## The const/enum sweep closes on the corpus, and the writer's shape scan is indexed (measured 2026-12-22)

The previous section left the full 590-declaration const/enum sweep unrun: one spec cost 75 s (`Engine.u`) and
184 s (`StargateGame.u`), about 9 hours for those two packages alone. Two changes make it a 12-minute run, and
the sweep then answers the population exactly.

**The cost was `header-run.py`'s `shapes()` scanning each class text once per exported name.** `cProfile` on
one `Engine/Projectile.const:MAX_SPAWN_SOUNDS` round trip (161.6 s wall) put **140 s of 194 s** in `shapes()`
over 20,376 calls (6.9 ms each), each call running the four declaration patterns over the whole class text for
one name. `tools/header-run.py` now builds `_shape_index(text)` once per class text -- each pattern run once
and its matches keyed by lower-case name in the order the per-name filter appended them (`strict`, `delegate`,
`loose`, `ignores`, `operator`) and deduped by `(kind, position)` -- and `shapes()` is one dict lookup;
`state_spans()` gained the same per-text cache. The same round trip is **28.3 s** (and one `StargateGame.u` spec,
`BotEnemy.const:AVERAGECHARGETIME`, is 19.6 s against the 184 s quoted before). The index returns the same
candidate list: its `--check` runs a synthetic class holding every shape against the old per-name scan, and
**6,845 class-function pairs** over `Engine`, `IpDrv`, `StargateMenus`, `Core` and `StargateGame` compare the
old per-name scan with the index with **0 differences**; `header-run.py --check` reads the same 12,472-row
baseline.

**The sweep** (`tools/uscript-package-sweep.py`, `make package-roundtrip-all`, artifact
`inventory/package_roundtrip_all.csv`, `--check` and `--check-doc` in `make ci`) runs
`tools/uscript-package.py --roundtrip` for every `const` and `enum` the two censuses name
(`inventory/const_exports.csv` 368 + `inventory/enum_exports.csv` 222 = **590**), in 105 chunks of up to six
specs on eight worker processes, each chunk `--only` its package, against the fresh emit: **12 min 11 s** wall.
Every row is one declaration with `drop->add` and `add->drop` whole-file comparisons.

<!-- generated:roundtrip-all -->
**392 of 590 `const`/`enum` declarations round-trip through the writer: 392 close byte for byte both ways, 198 refused by name, 0 differ.**

| package | const closed / of | enum closed / of | refused | differs |
|---|---:|---:|---:|---:|
| `Core.u` | 9 / 9 | 4 / 5 | 1 | 0 |
| `Editor.u` | - | 0 / 2 | 2 | 0 |
| `Engine.u` | 88 / 88 | 11 / 122 | 111 | 0 |
| `Fire.u` | - | 0 / 5 | 5 | 0 |
| `GamePlay.u` | 3 / 3 | 0 / 4 | 4 | 0 |
| `GUI.u` | 65 / 65 | 2 / 17 | 15 | 0 |
| `IpDrv.u` | 1 / 1 | 3 / 13 | 10 | 0 |
| `Sharpeffects.u` | - | 0 / 1 | 1 | 0 |
| `StargateContent.u` | 64 / 64 | 0 / 13 | 13 | 0 |
| `Stargateeffects.u` | 4 / 4 | - | 0 | 0 |
| `StargateGame.u` | 72 / 72 | 2 / 29 | 27 | 0 |
| `StargateMenus.u` | 9 / 9 | 0 / 1 | 1 | 0 |
| `StargateVehicles.u` | 26 / 26 | 1 / 1 | 0 | 0 |
| `UDebugMenu.u` | 2 / 2 | - | 0 | 0 |
| `UWindow.u` | 25 / 25 | 1 / 9 | 8 | 0 |
| **total** | **368 / 368** | **24 / 222** | **198** | **0** |

| verdict | reason | count | declarations |
|---|---|---:|---|
| refused | `enum EPriority` is declared inline on `var SpawnPriority`; drop the `var` instead | 2 | `StargateGame/ACTION_SpawnSquad.enum:EPriority`, `StargateGame/IntelligentSpawner.enum:EPriority` |
| refused | `enum ERenderStyle` is declared inline on `var Style`; drop the `var` instead | 2 | `Engine/Actor.enum:ERenderStyle`, `StargateGame/SGMenuInteraction.enum:ERenderStyle` |
| refused | `enum ESurfaceTypes` is declared inline on `var SurfaceType`; drop the `var` instead | 2 | `Engine/Actor.enum:ESurfaceTypes`, `Engine/Material.enum:ESurfaceTypes` |
| refused | `enum ETriggerType` is declared inline on `var TriggerType`; drop the `var` instead | 2 | `Engine/Trigger.enum:ETriggerType`, `GamePlay/TriggeredScript.enum:ETriggerType` |
| refused | ACTION_PlaySGSound.enum PlayType is named by ByteProperty SoundType names it as its type; a record that names the enum keeps it | 1 | `StargateGame/ACTION_PlaySGSound.enum:PlayType` |
| refused | ACTION_PlaySGSound.enum TranslateType is named by ByteProperty TranslationType names it as its type; a record that names the enum keeps it | 1 | `StargateGame/ACTION_PlaySGSound.enum:TranslateType` |
| refused | ACTION_PlaySGSound.enum TranslationUser is named by ByteProperty Translator names it as its type; a record that names the enum keeps it | 1 | `StargateGame/ACTION_PlaySGSound.enum:TranslationUser` |
| refused | ACTION_SetAlertness.enum EAlertnessType is named by ByteProperty Alertness names it as its type; a record that names the enum keeps it | 1 | `GamePlay/ACTION_SetAlertness.enum:EAlertnessType` |
| refused | ACTION_SetCommandStatus.enum ESquadCommand is named by ByteProperty CommandToChange names it as its type; a record that names the enum keeps it | 1 | `StargateGame/ACTION_SetCommandStatus.enum:ESquadCommand` |
| refused | Actor.enum EAffectType is named by ByteProperty AffectType names it as its type; a record that names the enum keeps it | 1 | `Engine/Actor.enum:EAffectType` |
| refused | Actor.enum EDoubleClickDir is named by ByteProperty DoubleClickDir names it as its type, ByteProperty DoubleClickMove names it as its type, ByteProperty DoubleClickMove names it as its type; a record that names the enum keeps it | 1 | `Engine/Actor.enum:EDoubleClickDir` |
| refused | Actor.enum EFilterState is named by ByteProperty StaticFilterState names it as its type; a record that names the enum keeps it | 1 | `Engine/Actor.enum:EFilterState` |
| refused | Actor.enum EFlagState is named by ByteProperty FlagState names it as its type; a record that names the enum keeps it | 1 | `Engine/Actor.enum:EFlagState` |
| refused | Actor.enum EForceType is named by ByteProperty ForceType names it as its type; a record that names the enum keeps it | 1 | `Engine/Actor.enum:EForceType` |
| refused | Actor.enum EMsgBroadcastType is named by ByteProperty BroadcastType names it as its type, ByteProperty msgBroadcastType names it as its type, ByteProperty msgBroadcastType names it as its type; a record that names the enum keeps it | 1 | `Engine/Actor.enum:EMsgBroadcastType` |
| refused | Actor.enum EMsgPriority is named by ByteProperty Priority names it as its type, ByteProperty Priority names it as its type, ByteProperty msgPriority names it as its type; a record that names the enum keeps it | 1 | `Engine/Actor.enum:EMsgPriority` |
| refused | Actor.enum EMsgTone is named by ByteProperty Tone names it as its type, ByteProperty Tone names it as its type, ByteProperty Tone names it as its type; a record that names the enum keeps it | 1 | `Engine/Actor.enum:EMsgTone` |
| refused | Actor.enum EMusicTransition is named by ByteProperty NewTransition names it as its type, ByteProperty NewTransition names it as its type, ByteProperty Transition names it as its type; a record that names the enum keeps it | 1 | `Engine/Actor.enum:EMusicTransition` |
| refused | Actor.enum ENetRole is named by ByteProperty Role names it as its type, ByteProperty RemoteRole names it as its type; a record that names the enum keeps it | 1 | `Engine/Actor.enum:ENetRole` |
| refused | Actor.enum ESoundOcclusion is named by ByteProperty SoundOcclusion names it as its type; a record that names the enum keeps it | 1 | `Engine/Actor.enum:ESoundOcclusion` |
| refused | Actor.enum ESoundSlot is named by ByteProperty Slot names it as its type, ByteProperty Slot names it as its type, ByteProperty Slot names it as its type; a record that names the enum keeps it | 1 | `Engine/Actor.enum:ESoundSlot` |
| refused | Actor.enum ETimeSliceGroup is named by ByteProperty TimeSliceGroup names it as its type; a record that names the enum keeps it | 1 | `Engine/Actor.enum:ETimeSliceGroup` |
| refused | Actor.enum ETravelType is named by ByteProperty TravelType names it as its type; a record that names the enum keeps it | 1 | `Engine/Actor.enum:ETravelType` |
| refused | Actor.enum eKillZType is named by ByteProperty KillType names it as its type, ByteProperty KillType names it as its type, ByteProperty KillType names it as its type; a record that names the enum keeps it | 1 | `Engine/Actor.enum:eKillZType` |
| refused | AnnouncerQueueManager.enum EAPriority is named by ByteProperty Priority names it as its type, ByteProperty Priority names it as its type; a record that names the enum keeps it | 1 | `Engine/AnnouncerQueueManager.enum:EAPriority` |
| refused | BeamEmitter.enum EBeamEndPointType is named by ByteProperty DetermineEndPointBy names it as its type; a record that names the enum keeps it | 1 | `Engine/BeamEmitter.enum:EBeamEndPointType` |
| refused | BotBase.enum EScriptFollow is named by ByteProperty ScriptedCombat names it as its type; a record that names the enum keeps it | 1 | `StargateGame/BotBase.enum:EScriptFollow` |
| refused | BotEnemy.enum ECoveredFire is named by ByteProperty HideAction names it as its type; a record that names the enum keeps it | 1 | `StargateGame/BotEnemy.enum:ECoveredFire` |
| refused | BotEnemy.enum ESquadCover is named by ByteProperty SquadCoverState names it as its type, ByteProperty ReturnValue names it as its type, ByteProperty ReturnValue names it as its type; a record that names the enum keeps it | 1 | `StargateGame/BotEnemy.enum:ESquadCover` |
| refused | ColorModifier.enum EColorInterpMode is named by ByteProperty ColorInterpMode names it as its type; a record that names the enum keeps it | 1 | `Engine/ColorModifier.enum:EColorInterpMode` |
| refused | Combiner.enum EAlphaOperation is named by ByteProperty AlphaOperation names it as its type; a record that names the enum keeps it | 1 | `Engine/Combiner.enum:EAlphaOperation` |
| refused | Combiner.enum EColorOperation is named by ByteProperty CombineOperation names it as its type; a record that names the enum keeps it | 1 | `Engine/Combiner.enum:EColorOperation` |
| refused | Cond_WhenIntVar.enum EComparison is named by ByteProperty _Comparison names it as its type; a record that names the enum keeps it | 1 | `StargateContent/Cond_WhenIntVar.enum:EComparison` |
| refused | Controller.enum EAggroLevel is named by ByteProperty ReturnValue names it as its type; a record that names the enum keeps it | 1 | `Engine/Controller.enum:EAggroLevel` |
| refused | CountTrigger.enum CountTriggerCondition is named by ByteProperty TriggerWhen names it as its type; a record that names the enum keeps it | 1 | `GamePlay/CountTrigger.enum:CountTriggerCondition` |
| refused | Dir_SetIntVar.enum EVar is named by ByteProperty _Operation names it as its type; a record that names the enum keeps it | 1 | `StargateContent/Dir_SetIntVar.enum:EVar` |
| refused | FadeColor.enum EColorFadeType is named by ByteProperty ColorFadeType names it as its type; a record that names the enum keeps it | 1 | `Engine/FadeColor.enum:EColorFadeType` |
| refused | FinalBlend.enum EFrameBufferBlending is named by ByteProperty FrameBufferBlending names it as its type; a record that names the enum keeps it | 1 | `Engine/FinalBlend.enum:EFrameBufferBlending` |
| refused | FireTexture.enum DMode is named by ByteProperty DrawMode names it as its type; a record that names the enum keeps it | 1 | `Fire/FireTexture.enum:DMode` |
| refused | FireTexture.enum ESpark is named by ByteProperty Type names it as its type, ByteProperty SparkType names it as its type; a record that names the enum keeps it | 1 | `Fire/FireTexture.enum:ESpark` |
| refused | FractalTextureFactory.enum EResolution is named by ByteProperty Height names it as its type, ByteProperty Width names it as its type; a record that names the enum keeps it | 1 | `Editor/FractalTextureFactory.enum:EResolution` |
| refused | GUI.enum EIconAlignment is named by ByteProperty Alignment names it as its type; a record that names the enum keeps it | 1 | `GUI/GUI.enum:EIconAlignment` |
| refused | GUI.enum EMenuRenderStyle is named by ByteProperty BackgroundRStyle names it as its type, ByteProperty TextStyle names it as its type, ByteProperty ImageRenderStyle names it as its type; a record that names the enum keeps it | 1 | `GUI/GUI.enum:EMenuRenderStyle` |
| refused | GUI.enum eIconPosition is named by ByteProperty Position names it as its type; a record that names the enum keeps it | 1 | `GUI/GUI.enum:eIconPosition` |
| refused | GUI.enum eImgAlign is named by ByteProperty ImageAlign names it as its type; a record that names the enum keeps it | 1 | `GUI/GUI.enum:eImgAlign` |
| refused | GUI.enum eImgStyle is named by ByteProperty ImageStyle names it as its type, ByteProperty BackgroundStyle names it as its type, ByteProperty ImgStyle names it as its type; a record that names the enum keeps it | 1 | `GUI/GUI.enum:eImgStyle` |
| refused | GUI.enum eMenuState is named by ByteProperty MenuState names it as its type, ByteProperty NewState names it as its type, ByteProperty moreMenuState names it as its type; a record that names the enum keeps it | 1 | `GUI/GUI.enum:eMenuState` |
| refused | GUI.enum eTextAlign is named by ByteProperty LabelJustification names it as its type, ByteProperty ComponentJustification names it as its type, ByteProperty TextAlign names it as its type; a record that names the enum keeps it | 1 | `GUI/GUI.enum:eTextAlign` |
| refused | GUI.enum eTextCase is named by ByteProperty TextCase names it as its type; a record that names the enum keeps it | 1 | `GUI/GUI.enum:eTextCase` |
| refused | GUI.enum eXControllerCodes is named by ByteProperty iCode names it as its type, ByteProperty buttonCode names it as its type, ByteProperty iCode names it as its type; a record that names the enum keeps it | 1 | `GUI/GUI.enum:eXControllerCodes` |
| refused | GUIComponent.enum EAnimationType is named by ByteProperty Type names it as its type, ByteProperty Type names it as its type, ByteProperty Type names it as its type; a record that names the enum keeps it | 1 | `GUI/GUIComponent.enum:EAnimationType` |
| refused | GUIComponent.enum EClickSound is named by ByteProperty OnClickSound names it as its type, ByteProperty SoundType names it as its type, ByteProperty SoundType names it as its type; a record that names the enum keeps it | 1 | `GUI/GUIComponent.enum:EClickSound` |
| refused | GUIComponent.enum ELoopType is named by ByteProperty LoopAnimation names it as its type; a record that names the enum keeps it | 1 | `GUI/GUIComponent.enum:ELoopType` |
| refused | GUIComponent.enum ERelativeScaleType is named by ByteProperty ScalingType names it as its type, ByteProperty BoundingType names it as its type, ByteProperty Type names it as its type; a record that names the enum keeps it | 1 | `GUI/GUIComponent.enum:ERelativeScaleType` |
| refused | GUIScrollBar.enum ScrollBarDisplayState is named by ByteProperty showVertical names it as its type, ByteProperty showHorizontal names it as its type; a record that names the enum keeps it | 1 | `GUI/GUIScrollBar.enum:ScrollBarDisplayState` |
| refused | GUIScrollText.enum eScrollState is named by ByteProperty ScrollState names it as its type; a record that names the enum keeps it | 1 | `GUI/GUIScrollText.enum:eScrollState` |
| refused | GameInfo.enum EMultiplayerMode is named by ByteProperty AllowedMPMode names it as its type; a record that names the enum keeps it | 1 | `Engine/GameInfo.enum:EMultiplayerMode` |
| refused | GameProfile.enum EPlayerPos is named by ByteProperty retval names it as its type, ByteProperty PlayerPositions names it as its type, ByteProperty ReturnValue names it as its type; a record that names the enum keeps it | 1 | `Engine/GameProfile.enum:EPlayerPos` |
| refused | GoaAutoTurretMK2Controller.enum FireState is named by ByteProperty _FireState names it as its type; a record that names the enum keeps it | 1 | `StargateContent/GoaAutoTurretMK2Controller.enum:FireState` |
| refused | HaakenLeaderBot.enum EMindControlOrder is named by ByteProperty Order names it as its type; a record that names the enum keeps it | 1 | `StargateContent/HaakenLeaderBot.enum:EMindControlOrder` |
| refused | HitEffectManager.enum EHitDirection is named by ByteProperty ShotDirection names it as its type, ByteProperty ShotDirection names it as its type, ByteProperty ShotDirection names it as its type; a record that names the enum keeps it | 1 | `StargateGame/HitEffectManager.enum:EHitDirection` |
| refused | IceTexture.enum PanningType is named by ByteProperty PanningStyle names it as its type; a record that names the enum keeps it | 1 | `Fire/IceTexture.enum:PanningType` |
| refused | IceTexture.enum TimingType is named by ByteProperty TimeMethod names it as its type; a record that names the enum keeps it | 1 | `Fire/IceTexture.enum:TimingType` |
| refused | Interactions.enum EInputAction is named by ByteProperty Action names it as its type, ByteProperty Action names it as its type, ByteProperty Action names it as its type; a record that names the enum keeps it | 1 | `Engine/Interactions.enum:EInputAction` |
| refused | Interactions.enum EInputKey is named by ByteProperty Key names it as its type, ByteProperty Key names it as its type, ByteProperty Key names it as its type; a record that names the enum keeps it | 1 | `Engine/Interactions.enum:EInputKey` |
| refused | Interactions.enum EStreamFinishReason is named by ByteProperty Reason names it as its type, ByteProperty Reason names it as its type, ByteProperty Reason names it as its type; a record that names the enum keeps it | 1 | `Engine/Interactions.enum:EStreamFinishReason` |
| refused | LevelInfo.enum EIMusicEndType is named by ByteProperty EndType names it as its type, ByteProperty EnumEndType names it as its type, ByteProperty EndType names it as its type; a record that names the enum keeps it | 1 | `Engine/LevelInfo.enum:EIMusicEndType` |
| refused | LevelInfo.enum EIMusicState is named by ByteProperty DesiredState names it as its type, ByteProperty State names it as its type, ByteProperty SavedStateForTransit names it as its type; a record that names the enum keeps it | 1 | `Engine/LevelInfo.enum:EIMusicState` |
| refused | LocalMessage.enum EStackMode is named by ByteProperty StackMode names it as its type, ByteProperty OutStackMode names it as its type; a record that names the enum keeps it | 1 | `Engine/LocalMessage.enum:EStackMode` |
| refused | MasterServerClient.enum EClientToMaster is named by ByteProperty Command names it as its type; a record that names the enum keeps it | 1 | `IpDrv/MasterServerClient.enum:EClientToMaster` |
| refused | MasterServerClient.enum EMOTDResponse is named by ByteProperty Command names it as its type; a record that names the enum keeps it | 1 | `IpDrv/MasterServerClient.enum:EMOTDResponse` |
| refused | MasterServerClient.enum EQueryType is named by ByteProperty QueryType names it as its type; a record that names the enum keeps it | 1 | `IpDrv/MasterServerClient.enum:EQueryType` |
| refused | MasterServerClient.enum EResponseInfo is named by ByteProperty ResponseInfo names it as its type; a record that names the enum keeps it | 1 | `IpDrv/MasterServerClient.enum:EResponseInfo` |
| refused | MatSubAction.enum ESAStatus is named by ByteProperty Status names it as its type; a record that names the enum keeps it | 1 | `Engine/MatSubAction.enum:ESAStatus` |
| refused | MaterialSequence.enum EMaterialSequenceAction is named by ByteProperty Action names it as its type; a record that names the enum keeps it | 1 | `Engine/MaterialSequence.enum:EMaterialSequenceAction` |
| refused | MaterialSequence.enum EMaterialSequenceTriggerActon is named by ByteProperty TriggerAction names it as its type; a record that names the enum keeps it | 1 | `Engine/MaterialSequence.enum:EMaterialSequenceTriggerActon` |
| refused | MovementMarker.enum EForcedUser is named by ByteProperty ForcedUser names it as its type; a record that names the enum keeps it | 1 | `StargateGame/MovementMarker.enum:EForcedUser` |
| refused | MultiPassMaterial.enum EOutputBlending is named by ByteProperty ShaderOutputBlending names it as its type; a record that names the enum keeps it | 1 | `Engine/MultiPassMaterial.enum:EOutputBlending` |
| refused | Object.enum ESheerAxis is named by ByteProperty SheerAxis names it as its type; a record that names the enum keeps it | 1 | `Core/Object.enum:ESheerAxis` |
| refused | ParticleEmitter.enum EParticleCollisionSound is named by ByteProperty SpawningSound names it as its type, ByteProperty CollisionSound names it as its type; a record that names the enum keeps it | 1 | `Engine/ParticleEmitter.enum:EParticleCollisionSound` |
| refused | ParticleEmitter.enum EParticleCoordinateSystem is named by ByteProperty CoordinateSystem names it as its type; a record that names the enum keeps it | 1 | `Engine/ParticleEmitter.enum:EParticleCoordinateSystem` |
| refused | ParticleEmitter.enum EParticleDrawStyle is named by ByteProperty DrawStyle names it as its type; a record that names the enum keeps it | 1 | `Engine/ParticleEmitter.enum:EParticleDrawStyle` |
| refused | ParticleEmitter.enum EParticleEffectAxis is named by ByteProperty EffectAxis names it as its type; a record that names the enum keeps it | 1 | `Engine/ParticleEmitter.enum:EParticleEffectAxis` |
| refused | ParticleEmitter.enum EParticleMeshSpawning is named by ByteProperty MeshSpawning names it as its type; a record that names the enum keeps it | 1 | `Engine/ParticleEmitter.enum:EParticleMeshSpawning` |
| refused | ParticleEmitter.enum EParticleRotationSource is named by ByteProperty UseRotationFrom names it as its type; a record that names the enum keeps it | 1 | `Engine/ParticleEmitter.enum:EParticleRotationSource` |
| refused | ParticleEmitter.enum EParticleStartLocationShape is named by ByteProperty StartLocationShape names it as its type; a record that names the enum keeps it | 1 | `Engine/ParticleEmitter.enum:EParticleStartLocationShape` |
| refused | ParticleEmitter.enum EParticleVelocityDirection is named by ByteProperty GetVelocityDirectionFrom names it as its type; a record that names the enum keeps it | 1 | `Engine/ParticleEmitter.enum:EParticleVelocityDirection` |
| refused | ParticleEmitter.enum ESkelLocationUpdate is named by ByteProperty UseSkeletalLocationAs names it as its type; a record that names the enum keeps it | 1 | `Engine/ParticleEmitter.enum:ESkelLocationUpdate` |
| refused | PixelShaderMaterial.enum EPixelShader is named by ByteProperty PixelShaderType names it as its type; a record that names the enum keeps it | 1 | `Engine/PixelShaderMaterial.enum:EPixelShader` |
| refused | PixelShaderMaterial.enum EUniqueVertexShader is named by ByteProperty VertexShaderType names it as its type; a record that names the enum keeps it | 1 | `Engine/PixelShaderMaterial.enum:EUniqueVertexShader` |
| refused | PlayInfo.enum EPlayInfoType is named by ByteProperty RenderType names it as its type; a record that names the enum keeps it | 1 | `Engine/PlayInfo.enum:EPlayInfoType` |
| refused | PlayerStats.enum ECharFloatStat is named by ByteProperty Stat names it as its type, ByteProperty Stat names it as its type; a record that names the enum keeps it | 1 | `Engine/PlayerStats.enum:ECharFloatStat` |
| refused | PlayerStats.enum ECharIntStat is named by ByteProperty Stat names it as its type, ByteProperty Stat names it as its type; a record that names the enum keeps it | 1 | `Engine/PlayerStats.enum:ECharIntStat` |
| refused | PlayerStats.enum EIntStat is named by ByteProperty Stat names it as its type, ByteProperty Stat names it as its type, ByteProperty Stat names it as its type; a record that names the enum keeps it | 1 | `Engine/PlayerStats.enum:EIntStat` |
| refused | PlayerStats.enum EMapFloatStat is named by ByteProperty Stat names it as its type, ByteProperty Stat names it as its type; a record that names the enum keeps it | 1 | `Engine/PlayerStats.enum:EMapFloatStat` |
| refused | PlayerStats.enum EMapIntStat is named by ByteProperty Stat names it as its type, ByteProperty Stat names it as its type; a record that names the enum keeps it | 1 | `Engine/PlayerStats.enum:EMapIntStat` |
| refused | PlayerStats.enum EWeaponFloatStat is named by ByteProperty Stat names it as its type, ByteProperty Stat names it as its type; a record that names the enum keeps it | 1 | `Engine/PlayerStats.enum:EWeaponFloatStat` |
| refused | PlayerStats.enum EWeaponIntStat is named by ByteProperty Stat names it as its type, ByteProperty Stat names it as its type; a record that names the enum keeps it | 1 | `Engine/PlayerStats.enum:EWeaponIntStat` |
| refused | ProgressTrigger.enum ProgressTriggerState is named by ByteProperty ProgState names it as its type, ByteProperty OldProgState names it as its type; a record that names the enum keeps it | 1 | `StargateGame/ProgressTrigger.enum:ProgressTriggerState` |
| refused | Projector.enum EProjectorBlending is named by ByteProperty MaterialBlendingOp names it as its type, ByteProperty FrameBufferBlendingOp names it as its type; a record that names the enum keeps it | 1 | `Engine/Projector.enum:EProjectorBlending` |
| refused | Roster_FemaleDoctor.enum DoctorFace is named by ByteProperty FaceType names it as its type; a record that names the enum keeps it | 1 | `StargateContent/Roster_FemaleDoctor.enum:DoctorFace` |
| refused | Roster_SGC.enum SGCFace is named by ByteProperty FaceType names it as its type; a record that names the enum keeps it | 1 | `StargateContent/Roster_SGC.enum:SGCFace` |
| refused | Roster_SGCOfficer.enum SGCOfficerFace is named by ByteProperty FaceType names it as its type; a record that names the enum keeps it | 1 | `StargateContent/Roster_SGCOfficer.enum:SGCOfficerFace` |
| refused | Roster_Tokra.enum GenTokraFace is named by ByteProperty FaceType names it as its type; a record that names the enum keeps it | 1 | `StargateContent/Roster_Tokra.enum:GenTokraFace` |
| refused | Roster_Tokra_Councillor.enum CouncillorFace is named by ByteProperty FaceType names it as its type; a record that names the enum keeps it | 1 | `StargateContent/Roster_Tokra_Councillor.enum:CouncillorFace` |
| refused | Roster_Tokra_CouncillorFemale.enum CouncillorFace is named by ByteProperty FaceType names it as its type; a record that names the enum keeps it | 1 | `StargateContent/Roster_Tokra_CouncillorFemale.enum:CouncillorFace` |
| refused | SE_AdvExplosiveMeshActor.enum MaterialSwitchType is named by ByteProperty MatSwitchType names it as its type; a record that names the enum keeps it | 1 | `Sharpeffects/SE_AdvExplosiveMeshActor.enum:MaterialSwitchType` |
| refused | SGFormation.enum ECombatPosition is named by ByteProperty CombatPosition names it as its type; a record that names the enum keeps it | 1 | `StargateGame/SGFormation.enum:ECombatPosition` |
| refused | SGFormation.enum EFollowUsePosition is named by ByteProperty FollowsUsePosition names it as its type; a record that names the enum keeps it | 1 | `StargateGame/SGFormation.enum:EFollowUsePosition` |
| refused | SGInsetCameraTarget.enum EInsetPriority is named by ByteProperty Priority names it as its type; a record that names the enum keeps it | 1 | `StargateGame/SGInsetCameraTarget.enum:EInsetPriority` |
| refused | SGInteraction.enum InteractionScriptPriority is named by ByteProperty ScriptPriority names it as its type; a record that names the enum keeps it | 1 | `Engine/SGInteraction.enum:InteractionScriptPriority` |
| refused | SGInteraction.enum InteractionType is named by ByteProperty AppliesTo names it as its type; a record that names the enum keeps it | 1 | `Engine/SGInteraction.enum:InteractionType` |
| refused | SGOrder.enum OrderState is named by ByteProperty Condition names it as its type; a record that names the enum keeps it | 1 | `StargateGame/SGOrder.enum:OrderState` |
| refused | SGScreenBloom.enum EFilterType is named by ByteProperty filter names it as its type, ByteProperty FilterType names it as its type; a record that names the enum keeps it | 1 | `StargateGame/SGScreenBloom.enum:EFilterType` |
| refused | SGScreenDOF.enum EDOFFocusType is named by ByteProperty FocusType names it as its type; a record that names the enum keeps it | 1 | `StargateGame/SGScreenDOF.enum:EDOFFocusType` |
| refused | SGScreenMenuPause.enum EMenuPauseFadeMode is named by ByteProperty FadeMode names it as its type, ByteProperty LastFadeMode names it as its type; a record that names the enum keeps it | 1 | `StargateGame/SGScreenMenuPause.enum:EMenuPauseFadeMode` |
| refused | SavedGameInfo.enum ESavedGameType is named by ByteProperty Type names it as its type; a record that names the enum keeps it | 1 | `StargateMenus/SavedGameInfo.enum:ESavedGameType` |
| refused | SceneSubtitles.enum ESST_Mode is named by ByteProperty Mode names it as its type, ByteProperty SubTitleMode names it as its type; a record that names the enum keeps it | 1 | `Engine/SceneSubtitles.enum:ESST_Mode` |
| refused | ServerQueryClient.enum EPingCause is named by ByteProperty PingCause names it as its type, ByteProperty PingCause names it as its type, ByteProperty PingCause names it as its type; a record that names the enum keeps it | 1 | `IpDrv/ServerQueryClient.enum:EPingCause` |
| refused | ServerQueryClient.enum EQueryInterfaceCommand is named by ByteProperty Command names it as its type; a record that names the enum keeps it | 1 | `IpDrv/ServerQueryClient.enum:EQueryInterfaceCommand` |
| refused | SpriteEmitter.enum EParticleDirectionUsage is named by ByteProperty UseDirectionAs names it as its type; a record that names the enum keeps it | 1 | `Engine/SpriteEmitter.enum:EParticleDirectionUsage` |
| refused | SquadAIBasic.enum EForceEnemyMode is named by ByteProperty ForceEnemyMode names it as its type; a record that names the enum keeps it | 1 | `StargateGame/SquadAIBasic.enum:EForceEnemyMode` |
| refused | SquadAIBasic.enum EFormationStatus is named by ByteProperty FormationStatus names it as its type; a record that names the enum keeps it | 1 | `StargateGame/SquadAIBasic.enum:EFormationStatus` |
| refused | SquadAISG.enum ESGTeamMembers is named by ByteProperty MemberToCommand names it as its type, ByteProperty NextTeamMember names it as its type, ByteProperty SGTeamMember names it as its type; a record that names the enum keeps it | 1 | `StargateGame/SquadAISG.enum:ESGTeamMembers` |
| refused | StargatePawn.enum EDirection is named by ByteProperty direction names it as its type, ByteProperty SquadDirection names it as its type, ByteProperty HitDirection names it as its type; a record that names the enum keeps it | 1 | `StargateGame/StargatePawn.enum:EDirection` |
| refused | StargateVoicePack.enum ECustomizeVoice is named by ByteProperty eCustomize names it as its type, ByteProperty eCustom names it as its type, ByteProperty eCustom names it as its type; a record that names the enum keeps it | 1 | `StargateGame/StargateVoicePack.enum:ECustomizeVoice` |
| refused | StreamBase.enum EFileType is named by ByteProperty Type names it as its type, ByteProperty Type names it as its type, ByteProperty Type names it as its type; a record that names the enum keeps it | 1 | `Engine/StreamBase.enum:EFileType` |
| refused | StreamBase.enum EStreamPlaylistType is named by ByteProperty Type names it as its type, ByteProperty Type names it as its type, ByteProperty InType names it as its type; a record that names the enum keeps it | 1 | `Engine/StreamBase.enum:EStreamPlaylistType` |
| refused | TeamScriptedSequence.enum ETeamGoalType is named by ByteProperty TeamGoalType names it as its type; a record that names the enum keeps it | 1 | `StargateGame/TeamScriptedSequence.enum:ETeamGoalType` |
| refused | TerrainInfo.enum ESortOrder is named by ByteProperty DrawOrder names it as its type; a record that names the enum keeps it | 1 | `Engine/TerrainInfo.enum:ESortOrder` |
| refused | TerrainInfo.enum ETexMapAxis is named by ByteProperty TextureMapAxis names it as its type; a record that names the enum keeps it | 1 | `Engine/TerrainInfo.enum:ETexMapAxis` |
| refused | TexOscillator.enum ETexOscillationType is named by ByteProperty UOscillationType names it as its type, ByteProperty VOscillationType names it as its type; a record that names the enum keeps it | 1 | `Engine/TexOscillator.enum:ETexOscillationType` |
| refused | TexOscillatorTriggered.enum ERetriggerAction is named by ByteProperty RetriggerAction names it as its type, ByteProperty RetriggerAction names it as its type; a record that names the enum keeps it | 1 | `Engine/TexOscillatorTriggered.enum:ERetriggerAction` |
| refused | TexRotator.enum ETexRotationType is named by ByteProperty TexRotationType names it as its type; a record that names the enum keeps it | 1 | `Engine/TexRotator.enum:ETexRotationType` |
| refused | TrailEmitter.enum ETrailLocation is named by ByteProperty TrailLocation names it as its type; a record that names the enum keeps it | 1 | `Engine/TrailEmitter.enum:ETrailLocation` |
| refused | TrailEmitter.enum ETrailShadeType is named by ByteProperty TrailShadeType names it as its type; a record that names the enum keeps it | 1 | `Engine/TrailEmitter.enum:ETrailShadeType` |
| refused | Train.enum ETrainType is named by ByteProperty TrainType names it as its type; a record that names the enum keeps it | 1 | `StargateContent/Train.enum:ETrainType` |
| refused | Train.enum TrainState is named by ByteProperty CurrentState names it as its type, ByteProperty NewState names it as its type; a record that names the enum keeps it | 1 | `StargateContent/Train.enum:TrainState` |
| refused | UWindowBase.enum FrameHitTest is named by ByteProperty H names it as its type, ByteProperty H names it as its type, ByteProperty ReturnValue names it as its type; a record that names the enum keeps it | 1 | `UWindow/UWindowBase.enum:FrameHitTest` |
| refused | UWindowBase.enum MenuSound is named by ByteProperty S names it as its type; a record that names the enum keeps it | 1 | `UWindow/UWindowBase.enum:MenuSound` |
| refused | UWindowBase.enum MessageBoxButtons is named by ByteProperty Buttons names it as its type, ByteProperty Buttons names it as its type, ByteProperty Buttons names it as its type; a record that names the enum keeps it | 1 | `UWindow/UWindowBase.enum:MessageBoxButtons` |
| refused | UWindowBase.enum MessageBoxResult is named by ByteProperty EnterResult names it as its type, ByteProperty Result names it as its type, ByteProperty ESCResult names it as its type; a record that names the enum keeps it | 1 | `UWindow/UWindowBase.enum:MessageBoxResult` |
| refused | UWindowBase.enum TextAlign is named by ByteProperty Align names it as its type; a record that names the enum keeps it | 1 | `UWindow/UWindowBase.enum:TextAlign` |
| refused | UWindowLayoutBase.enum EHorizAlign is named by ByteProperty HAlign names it as its type; a record that names the enum keeps it | 1 | `UWindow/UWindowLayoutBase.enum:EHorizAlign` |
| refused | UWindowLayoutBase.enum EVerticalAlign is named by ByteProperty VAlign names it as its type; a record that names the enum keeps it | 1 | `UWindow/UWindowLayoutBase.enum:EVerticalAlign` |
| refused | UWindowWindow.enum WinMessage is named by ByteProperty Msg names it as its type, ByteProperty Msg names it as its type, ByteProperty Msg names it as its type; a record that names the enum keeps it | 1 | `UWindow/UWindowWindow.enum:WinMessage` |
| refused | VoiceChatRoom.enum EJoinChatResult is named by ByteProperty Result names it as its type, ByteProperty ReturnValue names it as its type, ByteProperty ReturnValue names it as its type; a record that names the enum keeps it | 1 | `Engine/VoiceChatRoom.enum:EJoinChatResult` |
| refused | WaterTexture.enum WDrop is named by ByteProperty Type names it as its type, ByteProperty DropType names it as its type; a record that names the enum keeps it | 1 | `Fire/WaterTexture.enum:WDrop` |
| refused | `enum EAffect` is declared inline on `var Affect`; drop the `var` instead | 1 | `Engine/SceneManager.enum:EAffect` |
| refused | `enum EAnimPosture` is declared inline on `var AnimationPosture`; drop the `var` instead | 1 | `StargateGame/ACTION_SetPosture.enum:EAnimPosture` |
| refused | `enum EAttenFunc` is declared inline on `var mAttenFunc`; drop the `var` instead | 1 | `Engine/xEmitter.enum:EAttenFunc` |
| refused | `enum EAttitude` is declared inline on `var AttitudeToPlayer`; drop the `var` instead | 1 | `Engine/Controller.enum:EAttitude` |
| refused | `enum EBBEffect` is declared inline on `var BackBufferEffect`; drop the `var` instead | 1 | `Engine/PSBackBufferEffect.enum:EBBEffect` |
| refused | `enum EBlurBlendMode` is declared inline on `var BlurBlendMode`; drop the `var` instead | 1 | `Engine/PSBlurMaterial.enum:EBlurBlendMode` |
| refused | `enum EBumpType` is declared inline on `var BumpType`; drop the `var` instead | 1 | `Engine/Mover.enum:EBumpType` |
| refused | `enum ECsgOper` is declared inline on `var CsgOper`; drop the `var` instead | 1 | `Engine/Brush.enum:ECsgOper` |
| refused | `enum EDrawType` is declared inline on `var DrawType`; drop the `var` instead | 1 | `Engine/Actor.enum:EDrawType` |
| refused | `enum EEmissiveBlendMode` is declared inline on `var EmissiveBlendMode`; drop the `var` instead | 1 | `Engine/PSEmissiveShader.enum:EEmissiveBlendMode` |
| refused | `enum EEnvMapTransformType` is declared inline on `var EnvMapTransformType`; drop the `var` instead | 1 | `Engine/Texture.enum:EEnvMapTransformType` |
| refused | `enum EFluidGridType` is declared inline on `var FluidGridType`; drop the `var` instead | 1 | `Engine/FluidSurfaceInfo.enum:EFluidGridType` |
| refused | `enum EHingeType` is declared inline on `var KHingeType`; drop the `var` instead | 1 | `Engine/KHinge.enum:EHingeType` |
| refused | `enum ELODSet` is declared inline on `var LODSet`; drop the `var` instead | 1 | `Engine/Texture.enum:ELODSet` |
| refused | `enum ELandingStage` is declared inline on `var LandingStage`; drop the `var` instead | 1 | `StargateContent/GoaDropTurret.enum:ELandingStage` |
| refused | `enum ELevelAction` is declared inline on `var LevelAction`; drop the `var` instead | 1 | `Engine/LevelInfo.enum:ELevelAction` |
| refused | `enum ELightEffect` is declared inline on `var LightEffect`; drop the `var` instead | 1 | `Engine/Actor.enum:ELightEffect` |
| refused | `enum ELightType` is declared inline on `var LightType`; drop the `var` instead | 1 | `Engine/Actor.enum:ELightType` |
| refused | `enum ELineMode` is declared inline on `var InLineMode`; drop the `var` instead | 1 | `IpDrv/InternetLink.enum:ELineMode` |
| refused | `enum ELinkMode` is declared inline on `var LinkMode`; drop the `var` instead | 1 | `IpDrv/InternetLink.enum:ELinkMode` |
| refused | `enum ELinkState` is declared inline on `var LinkState`; drop the `var` instead | 1 | `IpDrv/TcpLink.enum:ELinkState` |
| refused | `enum EMatAction` is declared inline on `var MatTriggerAction`; drop the `var` instead | 1 | `Engine/xMaterialController.enum:EMatAction` |
| refused | `enum EMatTickFunc` is declared inline on `var MatTickFunc`; drop the `var` instead | 1 | `Engine/xMaterialController.enum:EMatTickFunc` |
| refused | `enum EMeshLODDetailLevel` is declared inline on `var MeshLODDetailLevel`; drop the `var` instead | 1 | `Engine/LevelInfo.enum:EMeshLODDetailLevel` |
| refused | `enum EMoverEncroachType` is declared inline on `var MoverEncroachType`; drop the `var` instead | 1 | `Engine/Mover.enum:EMoverEncroachType` |
| refused | `enum EMoverGlideType` is declared inline on `var MoverGlideType`; drop the `var` instead | 1 | `Engine/Mover.enum:EMoverGlideType` |
| refused | `enum ENetMode` is declared inline on `var NetMode`; drop the `var` instead | 1 | `Engine/LevelInfo.enum:ENetMode` |
| refused | `enum EOutputBlending` is declared inline on `var OutputBlending`; drop the `var` instead | 1 | `Engine/Shader.enum:EOutputBlending` |
| refused | `enum EPathStyle` is declared inline on `var PathStyle`; drop the `var` instead | 1 | `Engine/ActionMoveCamera.enum:EPathStyle` |
| refused | `enum EPhysicsDetailLevel` is declared inline on `var PhysicsDetailLevel`; drop the `var` instead | 1 | `Engine/LevelInfo.enum:EPhysicsDetailLevel` |
| refused | `enum EPhysics` is declared inline on `var Physics`; drop the `var` instead | 1 | `Engine/Actor.enum:EPhysics` |
| refused | `enum EProcMeshType` is declared inline on `var ProcType`; drop the `var` instead | 1 | `Engine/xProcMesh.enum:EProcMeshType` |
| refused | `enum EPuzzleType` is declared inline on `var PuzzleType`; drop the `var` instead | 1 | `GamePlay/PuzzleTrigger.enum:EPuzzleType` |
| refused | `enum EReceiveMode` is declared inline on `var ReceiveMode`; drop the `var` instead | 1 | `IpDrv/InternetLink.enum:EReceiveMode` |
| refused | `enum ESheetAxis` is declared inline on `var Axis`; drop the `var` instead | 1 | `Editor/SheetBuilder.enum:ESheetAxis` |
| refused | `enum ESpecularExponent` is declared inline on `var Shininess`; drop the `var` instead | 1 | `Engine/PSBumpSpecular.enum:ESpecularExponent` |
| refused | `enum ETexClampMode` is declared inline on `var UClampMode`; drop the `var` instead | 1 | `Engine/BitmapMaterial.enum:ETexClampMode` |
| refused | `enum ETexCoordCount` is declared inline on `var TexCoordCount`; drop the `var` instead | 1 | `Engine/TexModifier.enum:ETexCoordCount` |
| refused | `enum ETexCoordSrc` is declared inline on `var TexCoordSource`; drop the `var` instead | 1 | `Engine/TexModifier.enum:ETexCoordSrc` |
| refused | `enum ETexEnvMapType` is declared inline on `var EnvMapType`; drop the `var` instead | 1 | `Engine/TexEnvMap.enum:ETexEnvMapType` |
| refused | `enum ETextureFormat` is declared inline on `var Format`; drop the `var` instead | 1 | `Engine/BitmapMaterial.enum:ETextureFormat` |
| refused | `enum EUV2Mode` is declared inline on `var UV2Mode`; drop the `var` instead | 1 | `Engine/Actor.enum:EUV2Mode` |
| refused | `enum EVehicleSteerType` is declared inline on `var SteerType`; drop the `var` instead | 1 | `Engine/SVehicleWheel.enum:EVehicleSteerType` |
| refused | `enum EWeatherType` is declared inline on `var WeatherType`; drop the `var` instead | 1 | `Engine/xWeatherEffect.enum:EWeatherType` |
| refused | `enum ExParticleTypes` is declared inline on `var mParticleType`; drop the `var` instead | 1 | `Engine/xEmitter.enum:ExParticleTypes` |
| refused | `enum ExSpawningTypes` is declared inline on `var mSpawningType`; drop the `var` instead | 1 | `Engine/xEmitter.enum:ExSpawningTypes` |
<!-- /generated -->

**What the sweep says.** **368 of 368 `const` declarations** drop and add back byte for byte both ways, and
**24 of 222 `enum` declarations** do; **198 enums refuse, in exactly two families**: 144 are named by a
`ByteProperty` whose type reference is the enum (the declaration still spells the enum's name), and 54 are
declared inline on a `var` (`var() enum E X;`), which the writer answers by naming the `var` the drop should
target. **No row `differs`**: no round trip wrote a file that did not close. Nothing was booted; a rebuilt
package is the disc experiment's input (`docs/L1_READINESS.md`).

**The `ByteProperty` family is a reference cascade, not a writer defect.** Dropping the enum leaves a
`ByteProperty` record whose type reference names the removed export and a declaration (`var`, parameter,
local or struct member) that spells the enum's name, so the drop refuses rather than writing an inconsistent
package. The residual U81 named for `ESheerAxis` and `EOutputBlending` is this rule, now measured with its
population.
