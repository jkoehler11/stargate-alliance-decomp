# What a rebuild would have, per class

PLAN 3.6 asks for a compile loop, and the blocker everyone knows is `ucc`: this project cannot obtain the UE2
compiler, so nothing has been compiled here. What is *not* blocked is measuring whether the inputs are present,
and that is what this page is — no compile happened, and nothing below claims one did.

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
| `read` — a block the renderer writes, every tag a property the class declares | 1,197 | `clean` in the emit ledger | no |
| `not-applicable` — no properties anywhere in its ancestry | 869 | nothing to set | no |
| `empty` — the record closes on the payload's terminator: no defaults buffer | 246 | `empty-block` in the misses ledger | no |
| `no-block` — a located parse contradicts the class and no offset of the payload carries a block that names only declared properties | 7 | `no-block` in `inventory/defaults_no_block.csv`, control 40 of 40 recovered | no |
| `contradicted` — a located parse the class cannot account for | 0 | `type-contradiction`, `single-property` or `trailer-over-64` | yes |

| package | classes | ready | empty | no-block | contradicted |
|---|---:|---:|---:|---:|---:|
| `StargateContent` | 567 | 100.0% | 10 | 0 | 0 |
| `Engine` | 367 | 100.0% | 83 | 2 | 0 |
| `StargateGame` | 306 | 100.0% | 43 | 0 | 0 |
| `GamePlay` | 262 | 100.0% | 22 | 1 | 0 |
| `Sharpeffects` | 158 | 100.0% | 2 | 0 | 0 |
| `GUI` | 148 | 100.0% | 5 | 0 | 0 |
| `StargateVehicles` | 142 | 100.0% | 4 | 1 | 0 |
| `StargateMenus` | 98 | 100.0% | 3 | 1 | 0 |
| `UWindow` | 78 | 100.0% | 44 | 0 | 0 |
| `Stargateeffects` | 77 | 100.0% | 3 | 0 | 0 |
| `UDebugMenu` | 38 | 100.0% | 4 | 0 | 0 |
| `AmbientCreatures` | 18 | 100.0% | 1 | 0 | 0 |
| `Editor` | 16 | 100.0% | 2 | 0 | 0 |
| `IpDrv` | 14 | 100.0% | 3 | 2 | 0 |
| `UnrealEd` | 12 | 100.0% | 6 | 0 | 0 |
| `Core` | 7 | 100.0% | 4 | 0 | 0 |
| `Fire` | 7 | 100.0% | 7 | 0 | 0 |
| `UPreview` | 4 | 100.0% | 0 | 0 | 0 |

Blockers across the tree: none.

<!-- /generated -->

`StargateContent`, `Sharpeffects` and `Stargateeffects` sit at 100%; `IpDrv` (85.7%) is the worst package, and the
state column says why rather than which package is hard. **The number moved because the join moved, not because a
byte changed.** This page used to read the locator's floor-of-two verdict in `class_defaults_per_class.csv`, and
that counted two measured populations as gaps: the **317 one-tag blocks** the renderer writes (exactly the 317
starts the class record's closing group ends on, `origin=group-end`), and the **331 classes that carry no defaults
buffer at all** — their record's group ends on the payload's terminator, so the class ships an empty property
stream and a rebuild writes nothing (`empty-block` in `inventory/class_defaults_misses.csv`,
`docs/CLASS_DEFAULTS.md` *The record ends on the payload's terminator*). Both are inputs the compile loop has, and
counting them is what moves readiness from 1,824 to 2,312. The seven that used to remain are **not** a class whose
block a type rule would find: `tools/defaults-no-block.py` scans *every* offset of each payload for a parse that
names only declared properties, reaches a terminator and ends on the payload's last byte, and finds **none of the
seven** — while the same scan recovers the block of **40 of 40** control classes at exactly its located start
(`inventory/defaults_no_block.csv`, `make defaults-no-block`). So those seven payloads carry no block, which is a
`no-block` state beside the `empty` one, and readiness is **2,319 of 2,319**.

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

**The case is `StargateMenus/VirtualKeyboardPanel.UpdateKeyboard`** -- export **95 of 1,809**, so 1,714 records
follow it. `make package-midremove` is the run; the row is `$WORK/midremove` and the console carries the counts.

| | shipped | dropped |
|---|---|---|
| exports | 1,809 | **1,808** |
| the class's text | 16,583 characters | **15,768** (-815 characters, -36 lines) |
| `Function` payloads written from the emitter | 334 | **333 of 333**, 0 refused |
| payloads whose length changed | -- | **1** (the text; the function's payload is gone, not resized) |
| pairs: exact / differ / absent | 333 / 1 / 0 | **316 / 1 / 0**; 16 shifted (10 unmoved, 6 by exactly the cut) |
| `StargateMenus.u` | 285,884 bytes | **284,673** |
| sha256 over two independent runs | -- | **identical** (`ecb0ec354536bc1a…`) |

**What the read-back proves, and what it does not.** `verify_identity` compares the two tables at *name* level --
each surviving record's own name, class, super and outer, resolved through the tables they point into, with record
95 deleted -- so **1,808 of 1,808** records name the same object they named before; an index-level comparison would
pass on a table that shifted a link into a neighbouring record, which is the one way this edit can be wrong while
the file still reads. What is *not* measured is a payload that names an export for its own reasons: a defaults
stream's object reference is written in **import** space by every block this project reproduces (1,986 of 1,986),
so no such reference can move with an export renumber -- but a subobject export named from a defaults stream would,
and the tool refuses a drop whose record another record names rather than guessing.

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

**What the cascade does not prove.** The inverse is still open: `--add` writes a new record with `Children` 0, so a
declaration that *takes arguments* has no writer path back in -- adding one means writing each parameter's own export
record and payload front, which is a property-payload writer this project has not built. The drop is also one-way in
the name table: the parameters' names stay (an unused name entry is legal), as they did for a childless drop.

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
with every payload's length — the names, imports and exports tables move, and the only payloads carried unchanged
are the `Function`s the emitter does not model (scriptless, operator, native stubs).

    make package-emit OUT=$WORK/package-emit            # the artifact below, from an emit of the shipped tree

<!-- generated:package-emit -->

**18 of 18 packages regenerated from emitted bodies are the shipped file, byte for byte.**

12,472 `Function` payloads, **11,687 written from the emitter's output**, 785 carried; the class-text pair the writer re-derives agrees with the shipped pair on **11,668 of 11,687** rows. With `--text-dir` it also writes **2,319 `ScriptText` payloads** from the tree, **0 of them changed** and 0 resized.

| package | functions | from the emitter | carried | pair exact | pair differs | payloads resized | texts written | texts changed | file bytes | identical |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `AmbientCreatures.u` | 97 | 97 | 0 | 97 | 0 | 0 | 18 | 0 | 73,342 | yes |
| `Core.u` | 214 | 19 | 195 | 19 | 0 | 0 | 7 | 0 | 79,165 | yes |
| `Editor.u` | 37 | 23 | 14 | 23 | 0 | 0 | 16 | 0 | 457,514 | yes |
| `Engine.u` | 3,842 | 3,396 | 446 | 3,391 | 5 | 0 | 367 | 0 | 3,090,635 | yes |
| `Fire.u` | 0 | 0 | 0 | 0 | 0 | 0 | 7 | 0 | 15,474 | yes |
| `GUI.u` | 800 | 719 | 81 | 719 | 0 | 0 | 148 | 0 | 658,290 | yes |
| `GamePlay.u` | 382 | 382 | 0 | 381 | 1 | 0 | 262 | 0 | 334,722 | yes |
| `IpDrv.u` | 111 | 83 | 28 | 83 | 0 | 0 | 14 | 0 | 83,120 | yes |
| `Sharpeffects.u` | 40 | 40 | 0 | 40 | 0 | 0 | 158 | 0 | 365,841 | yes |
| `StargateContent.u` | 1,834 | 1,834 | 0 | 1,828 | 6 | 0 | 567 | 0 | 1,743,988 | yes |
| `StargateGame.u` | 3,273 | 3,256 | 17 | 3,250 | 6 | 0 | 306 | 0 | 3,031,678 | yes |
| `StargateMenus.u` | 334 | 334 | 0 | 333 | 1 | 0 | 98 | 0 | 285,884 | yes |
| `StargateVehicles.u` | 549 | 545 | 4 | 545 | 0 | 0 | 142 | 0 | 498,874 | yes |
| `Stargateeffects.u` | 58 | 58 | 0 | 58 | 0 | 0 | 77 | 0 | 131,482 | yes |
| `UDebugMenu.u` | 157 | 157 | 0 | 157 | 0 | 0 | 38 | 0 | 402,839 | yes |
| `UPreview.u` | 13 | 13 | 0 | 13 | 0 | 0 | 4 | 0 | 734,635 | yes |
| `UWindow.u` | 731 | 731 | 0 | 731 | 0 | 0 | 78 | 0 | 652,275 | yes |
| `UnrealEd.u` | 0 | 0 | 0 | 0 | 0 | 0 | 12 | 0 | 17,588 | yes |
<!-- /generated -->

**The no-op case is the measurement, and it is exact.** On the shipped source tree the emitter's body *is* the
shipped body, so a package written from that output has to equal the shipped file; all eighteen do, with 12,472
`Function` payloads of which **11,687 are written from the emitter's bytes** and 785 are carried. A no-op rebuild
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
`--refresh-pairs` re-derives the pair from the text and counts where the rule and the shipped pair disagree:
**11,668 exact, 19 differ** — the same 19 `docs/UNKNOWNS.md` already names, re-measured by the writer rather than
by the reader. Those 19 are **left alone**, because their class text does not change here and "fixing" a pair the
text does not justify would be inventing a difference. When the text *does* change, the pair moves with it:
prepending seven characters and one newline to `PlayerController`'s text moved **486 of its 487 function pairs by
exactly that many characters and one line**, and the one exception is `DualServerMove` — the row U46 already
records as 52 characters and 2 lines off. `--shift CLASS=TEXT` is that experiment.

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
from what the disc already carries, and the edited package is the other stream's instrument (a boot). It also says
nothing about a class whose text adds or removes a *declaration* — the pair rule refuses a candidate list that
changes shape rather than guessing, and no such edit is measured here — nor about a class's `defaultproperties`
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
| `compile` | 11,687 of 11,687 bodies walked; the residue is **one** row, `MainMenu.InitComponent` — the edit |
| `repack` | 18 packages, 12,472 `Function` payloads (11,687 written, 785 carried), **2 payloads resized** (the function 81 → 82 and the text 2,094 → 2,095), 2,319 texts written with **1 changed**; `StargateMenus.u` 285,884 → **285,886**; **17 identical**, 0 refused |
| `write-check-data` | 18 records for the placed tree, read back 18 of 18 |
| `package-check` | 17 records present, **16 reproduce**, `StargateMenus.u` the named edit |
| `manifest` | **17 identical, 1 expected edit** (`StargateMenus.u`, sha256 `be637e55…`) |

Pair and body move together in that package: **331** function pairs still agree with the shipped pair, **1** is
U46's known residue, and of the **2** pairs recomputed under the moved text one is unmoved (`InitComponent` — the
edit is inside its body) and the other moves by exactly the one character. The other seventeen packages are still
the source's own files byte for byte, which is what makes the edit the only difference the tree carries.

**It is deterministic under an edit too.** Two independent runs of that edited tree — each its own source tree,
emitter walk and repack — produce the same eighteen files: the seventeen source files and the edited
`StargateMenus.u` (sha256 `be637e55c4d3fda3…` both runs). On the shipped tree that property was trivial because every
payload was the shipped bytes; here the edited package's text, body, size dwords and tables are all generated, and
they are generated identically.

**What this does not prove.** The edit is a body, not a declaration: a text that adds or removes a function changes
the export table, and the sections below measure both halves on a package directly — the **removal** (a record from
the middle, and a record other declarations override) and the **add** (a record built from the front's five values,
`inventory/export_front.csv`); `build.sh` itself has no `--add` yet, because a declaration the corpus does not carry
also has no emitted body. And the bytes are only read back by this project's reader — whether the guest accepts this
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
shape and only the position moves. `DoYes`, declared before the cut, is unmoved and byte-identical. The one
`differ` row is the same 19-row U46 residue this page already names, not a drop artefact.

**It is deterministic.** Two independent runs of the drop write the same 285,782 bytes (sha256
`39a93cf5…` both runs): the text, the body set, the tables and the counts are all generated.

**What this does not prove, and what it costs.** The **added** direction is measured in the next section: the
front is decoded (all five values before the name, `inventory/export_front.csv`), and a declaration inserted in
front of an anchor restores the shipped file byte for byte. What is still open there is a body the corpus does
not carry -- the emitter only compiles declarations it can score -- and the name table's flags word. The drop is
**not** limited to the table's last record: a middle removal renumbers every record after the cut, and it is
measured (`make package-midremove`): a `Function` dropped from anywhere in a table moves every later record and every
reference to it and all 1,808 survivors name the same object their record named before. And the name table keeps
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
to score, so `--add` refuses it by name (*the emitter's output carries no body for a declaration the corpus does
not have*) rather than compiling it -- unless `--body` supplies the script, which is the next section. That is the
gap a new function still has, and it is the emitter's, not the writer's: every structural field of the record is
written. One field keeps a named residue:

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

**The body is an input.** `--body HEX` is the script the new record carries, in the emitter's own unit (trailer
included) -- exactly what `--flags` is for the word, because nothing here can compile a declaration the corpus does
not contain.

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

**What this does not prove.** The declaration is one the corpus does not carry *in this class*, and its body is an
input rather than the emitter's output: compiling a new construct from source is still the front end's work and this
changes nothing about it. Nothing here boots -- the disc that reads a package with an added record is the runtime
stream's instrument -- and a **middle** removal of an **export** is measured rather than refused (`--drop` renumbers
every later record, `make package-midremove`); what a middle removal still cannot do is take a **name** entry, because
a name is an index in every payload that carries one, so the drop only takes the table's last entry when nothing
names it.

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

**1986 of 1986 located blocks re-encode from their own parse; 1981 of 1986 compile from the rendered text, byte for byte.**

| | blocks |
|---|---:|
| located blocks | 1986 |
| identity: re-encoded from the parse | **1986 exact** |
| text: compiled from the tree | **1981 exact**, 0 differ, 0 refused |
| blocks carrying a struct | 362 |
| blocks carrying an array | 377 |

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

**The splice is a length-checked replacement, not an append.** `tools/uscript-package.py --defaults-dir` reads the
writer's `manifest.csv` (package, class, start, length, stream), re-reads the shipped block at that start, and
**refuses** a stream whose manifested length is not the block's own before it replaces anything — so a stream that
does not describe this payload stops the package rather than shifting the rest of it. The class payload is then
re-laid with every other payload exactly as stage 6 lays it.

**What the split means for a compile loop.** Every class whose block the writer compiles carries an edited
default as a stream -- the sweep renders **1,981** blocks of the 1,986 located (the other five have no
`defaultproperties` block to render) and all 1,981 compile to the shipped bytes -- **including an edited
delegate**, which resolves its handler name to the function index the shipped value carries. `--rules` prints the
tag histogram the encoder follows, and the sweep prints any residue by class, so the next grammar is measured
against it rather than guessed.

**What this does not prove.** The streams are the shipped bytes on the shipped tree, so nothing here is a
behavioural change, and no package carrying an edited stream has been booted — that disc is the other stream's
instrument (rebuild the hybrid tree with `--defaults-dir`, then `checkpoint-load.sh`).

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

**2319 of 2319 classes are written from this project's own output; the 1115 with nothing to write, the 14 that are native-only and the 17 whose U46 pairs are left as shipped are counted here and named in the artifact's `note` column.**

| package | classes | bodies | state bodies | flags exact | pair residue rows | written |
|---|---:|---:|---:|---:|---:|---:|
| `AmbientCreatures` | 18 | 97 | 34 | 59 | 0 | 18 |
| `Core` | 7 | 19 | 0 | 53 | 0 | 7 |
| `Editor` | 16 | 23 | 0 | 37 | 0 | 16 |
| `Engine` | 367 | 3396 | 365 | 3262 | 9 | 367 |
| `Fire` | 7 | 0 | 0 | 0 | 0 | 7 |
| `GUI` | 148 | 719 | 5 | 734 | 0 | 148 |
| `GamePlay` | 262 | 382 | 38 | 334 | 2 | 262 |
| `IpDrv` | 14 | 83 | 0 | 104 | 0 | 14 |
| `Sharpeffects` | 158 | 40 | 7 | 31 | 0 | 158 |
| `StargateContent` | 567 | 1834 | 669 | 1100 | 11 | 567 |
| `StargateGame` | 306 | 3256 | 846 | 2317 | 9 | 306 |
| `StargateMenus` | 98 | 334 | 0 | 334 | 2 | 98 |
| `StargateVehicles` | 142 | 545 | 149 | 386 | 0 | 142 |
| `Stargateeffects` | 77 | 58 | 12 | 46 | 0 | 77 |
| `UDebugMenu` | 38 | 157 | 2 | 155 | 0 | 38 |
| `UPreview` | 4 | 13 | 2 | 11 | 0 | 4 |
| `UWindow` | 78 | 731 | 8 | 720 | 0 | 78 |
| `UnrealEd` | 12 | 0 | 0 | 0 | 0 | 12 |
| **all** | **2319** | **11687** | **2137** | **9683** | **33** | **2319** |

<!-- /generated -->

Three of the four states a row can hold are not blockers and are named so they cannot be read as one: `no-functions`
(a class whose text declares nothing has nothing to write -- 1,115 of 2,319, most of them content classes that are
all defaults), `native-only` (every declaration is `native`, so no package carries a script body for it -- 14, the
class of `Engine.CacheManager`, `Engine.FileLog` and `Engine.Movie`), and `pairs:U46` (the class's own text does not
change, so the writer leaves the shipped pair alone -- 17 classes carrying the 33 change points U46 names). A row is
`written` 0 only for a defaults state outside the four, a readiness blocker, a flags word the rule misses, or a
class that declares script functions and has no emitted body; that last shape is the one the join exists to catch,
and it is **0 classes** today.

**What the join proves.** Every one of the 2,319 classes is written from this project's own output: 11,687 bodies,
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
declared name; the rest are the `local` records a body declares, which the writer does not write yet (the row's
`declared` column is empty for them and the doc does not count them as joined).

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

**The payload is `[0][0][Next]` + `ArrayDim` + `PropertyFlags` + `0x00` + an optional reference.** `Super` is 0 on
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
| `InGameMenu.ButtonClick` -- 1 object param | 1 | **differs** |
| `SGPageBase.ChangeHint` -- `string` param | 1 | **refused by name** |

**Five of seven close byte for byte**, and the two that do close first are the shapes a compile loop meets: a
declaration whose base is in another package (its `Super` is an **import**, an entry whose object name is the
function and whose `Outer` is the ancestor class) and one whose return is a struct. The two that do not are named:

* **`ChangeHint` overrides a base two levels up a chain the package does not connect.** `SGPageBase` extends
  `GUIPage` (import -25) while `ChangeHint` overrides `GUIPanel.ChangeHint` (import -144); the import table says which
  class each function import belongs to but not that `GUIPage` extends `GUIPanel`, so the add refuses -- "the base is
  in another package and 1 import(s) name 'ChangeHint', none of them the class this one extends" -- instead of
  writing `Super` 0 over an override. A cross-package class chain (each of the 18 packages declares its own classes'
  `Super`) is the instrument that would settle it.
* **`InGameMenu.ButtonClick` closes in one direction only.** The generic shape it exercises is a same-named override
  in a descendant class, and the remaining difference is a front value the repoint path writes in one order.

**What it does not prove.** A body that declares a `local` still refuses by name: the record shape is measured (the
census counts 22,086 children including them) but the writer does not place them in the chain yet. Nothing here
boots: the disc experiment on `docs/L1_READINESS.md` is the runtime half, and a package whose export table has gained
a record with children has not been run.


## A declaration's arguments are records, and the writer builds them (measured 2026-12-01)

`--drop` has cascaded since the previous bundle: a `Function`'s parameters and its return value are exports of their
own (`9,335 of the 12,472` `Function` exports own one, 24,508 records between them). `--add` wrote `Children` 0, so
that shape had no writer path back in, and a compile loop that edits a declaration's *arguments* could remove one and
not restore it. The record was the missing measurement, not the missing code: `tools/property-record.py`
(`make property-record`, `inventory/property_record.csv`, `--check` in `make ci`) joins **22,086** records
over **1,119** classes to the declaration each class's own text spells. The join reads them in **chain**
order -- `Children` head, then each record's `Next`, then the parameters in declaration order and `ReturnValue` last
-- not table order, which is why it could not be done before the front was read. It pairs **11,550** children with a
declared name; the rest are the `local` records a body declares, which the writer does not write yet (the row's
`declared` column is empty for them and the doc does not count them as joined).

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

**The payload is `[0][0][Next]` + `ArrayDim` + `PropertyFlags` + `0x00` + an optional reference.** `Super` is 0 on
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
| `InGameMenu.ButtonClick` -- 1 object param | 1 | **differs** |
| `SGPageBase.ChangeHint` -- `string` param | 1 | **refused by name** |

**Five of seven close byte for byte**, and the two that do close first are the shapes a compile loop meets: a
declaration whose base is in another package (its `Super` is an **import**, an entry whose object name is the
function and whose `Outer` is the ancestor class) and one whose return is a struct. The two that do not are named:

* **`ChangeHint` overrides a base two levels up a chain the package does not connect.** `SGPageBase` extends
  `GUIPage` (import -25) while `ChangeHint` overrides `GUIPanel.ChangeHint` (import -144); the import table says which
  class each function import belongs to but not that `GUIPage` extends `GUIPanel`, so the add refuses -- "the base is
  in another package and 1 import(s) name 'ChangeHint', none of them the class this one extends" -- instead of
  writing `Super` 0 over an override. A cross-package class chain (each of the 18 packages declares its own classes'
  `Super`) is the instrument that would settle it.
* **`InGameMenu.ButtonClick` closes in one direction only.** The generic shape it exercises is a same-named override
  in a descendant class, and the remaining difference is a front value the repoint path writes in one order.

**What it does not prove.** A body that declares a `local` still refuses by name: the record shape is measured (the
census counts 22,086 children including them) but the writer does not place them in the chain yet. Nothing here
boots: the disc experiment on `docs/L1_READINESS.md` is the runtime half, and a package whose export table has gained
a record with children has not been run.


## A declaration's arguments are records, and the writer builds them (measured 2026-12-01)

`--drop` has cascaded since the previous bundle: a `Function`'s parameters and its return value are exports of their
own (`9,335 of the 12,472` `Function` exports own one, 24,508 records between them). `--add` wrote `Children` 0, so
that shape had no writer path back in, and a compile loop that edits a declaration's *arguments* could remove one and
not restore it. The record was the missing measurement, not the missing code: `tools/property-record.py`
(`make property-record`, `inventory/property_record.csv`, `--check` in `make ci`) joins **22,086** records
over **1,119** classes to the declaration each class's own text spells. The join reads them in **chain**
order -- `Children` head, then each record's `Next`, then the parameters in declaration order and `ReturnValue` last
-- not table order, which is why it could not be done before the front was read. It pairs **11,550** children with a
declared name; the rest are the `local` records a body declares, which the writer does not write yet (the row's
`declared` column is empty for them and the doc does not count them as joined).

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

**The payload is `[0][0][Next]` + `ArrayDim` + `PropertyFlags` + `0x00` + an optional reference.** `Super` is 0 on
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
| `InGameMenu.ButtonClick` -- 1 object param | 1 | **differs** |
| `SGPageBase.ChangeHint` -- `string` param | 1 | **refused by name** |

**Five of seven close byte for byte**, and the two that do close first are the shapes a compile loop meets: a
declaration whose base is in another package (its `Super` is an **import**, an entry whose object name is the
function and whose `Outer` is the ancestor class) and one whose return is a struct. The two that do not are named:

* **`ChangeHint` overrides a base two levels up a chain the package does not connect.** `SGPageBase` extends
  `GUIPage` (import -25) while `ChangeHint` overrides `GUIPanel.ChangeHint` (import -144); the import table says which
  class each function import belongs to but not that `GUIPage` extends `GUIPanel`, so the add refuses -- "the base is
  in another package and 1 import(s) name 'ChangeHint', none of them the class this one extends" -- instead of
  writing `Super` 0 over an override. A cross-package class chain (each of the 18 packages declares its own classes'
  `Super`) is the instrument that would settle it.
* **`InGameMenu.ButtonClick` closes in one direction only.** The generic shape it exercises is a same-named override
  in a descendant class, and the remaining difference is a front value the repoint path writes in one order.

**What it does not prove.** A body that declares a `local` still refuses by name: the record shape is measured (the
census counts 22,086 children including them) but the writer does not place them in the chain yet. Nothing here
boots: the disc experiment on `docs/L1_READINESS.md` is the runtime half, and a package whose export table has gained
a record with children has not been run.


## What still has to be true before 3.6 can start

1. **`ucc`** — a UE2 build of the compiler matching licensee 4, version 130. It is no longer the only route or the
   critical path: the front end here compiles the 11,687 bodies it walks to the shipped bytes, a whole package
   written from that output is the shipped file, the class's `ScriptText` payload is written from the same tree,
   and the defaults a class carries are accounted for on **2,319 of 2,319** classes. The *binary* half of a
   compiler's defaults job is written too: `tools/uscript-defaults.py` compiles a class's `defaultproperties` into
   its property stream and reproduces the shipped stream on **1,981 of 1,981** located blocks (**1,986 of 1,986**
   when the five classes a rebuild writes nothing for are counted), with nothing refused and nothing differing: a
   delegate's value compiles from its handler's name, and the last difference was an object reference whose Outer is
   a class, which the text now spells (`StargateVehicles.GoauldKillerDroid`). The **declaration set** is edited both
   ways: a drop removes a record, relinks the class's member chain and remaps the records that overrode it, and an
   add writes one from the front's rules -- drop then add restores the shipped package byte for byte (the section
   above). A declaration the corpus does not carry is written too, with `--body` for its script and an appended name
   entry for its name: add then drop returns the shipped file (the next section but one).
2. ~~**A block for the seven contradicted classes.**~~ **Settled -- they carry none.** `Engine.Armor`,
   `Engine.ArmorPickup`, `GamePlay.SP_Timer`, `IpDrv.ClientBeaconReceiver`, `IpDrv.MasterServerClient`,
   `StargateMenus.MultiplayerMapFileList` and `StargateVehicles.VehicleRemoteTurret` were the page's last data gap,
   read as "a type the grammar gets wrong". Scanning every offset of each payload finds no parse that names only
   declared properties, reaches a terminator and ends on the payload's last byte, while the same scan recovers 40
   of 40 control blocks at their located start -- so the five "contradicted" parses are coincidences of name indexes
   (`SP_Timer.bBlockPlayers` read as a `Byte`, `ClientBeaconReceiver.bAlwaysTick` as a `Class`) inside payloads that
   carry something other than a defaults stream, and two of the seven had no located start at all. The state is
   `no-block` in `inventory/defaults_no_block.csv`; a rebuild writes nothing there and readiness is 2,319 of 2,319.
3. **A bytecode comparator** (3.7) before any rebuild is *trusted*: matching source text is not matching
   compilation, and `ScriptText` has already been through the retail compiler.

## Not measured

* Whether the shipped source compiles clean — `L1` stays `--` in `docs/STATUS.md`, not `0%`.
* ~~Whether the classes that are ready would produce byte-identical bytecode.~~ **The text-only half is
  measured**: an edit that adds a comment and no statement leaves **11,669 of 11,687** bodies byte-identical, and
  the 18 that move are the bodies carrying an `assert`, whose operand the compiler writes from the text's position
  (`tools/uscript-invariance.py`, `make edit-invariance`, `docs/L1_READINESS.md`). What is still open is a body
  whose *statements* differ -- the 3.7 comparator -- not the layout.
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
* Whether a declaration that **takes arguments** can be *added*. Its parameter and return-value exports are
  records of their own (`inventory/function_children.csv`), the cascade *drop* takes them (`make package-cascade`),
  and `--add` writes `Children` as 0 — so the inverse of the cascade is not written.
* Whether a package this project wrote is accepted by a loader at package scale: the boot history on
  `docs/L1_READINESS.md` is per-body, and the whole-package disc is the next experiment there.
* ~~What a delegate default's two indices mean as a name.~~ **Measured and written**: the pair is `{class export,
  handler name}`, 39 of 42 class-level values bind the class itself (`inventory/delegate_defaults.csv`), 155 of 194
  subobject ones bind the subobject and 39 the container class, and the writer compiles an edited delegate from the
  handler's name. What is *not* measured is a delegate bound to another object, which this corpus does not carry.
* ~~Whether `Scale.SheerAxis` is a declared member the census dropped.~~ **It was the census**: the struct parser
  never read a member declared with its own inline enum, and `inventory/struct_members.csv` gains
  `scale.sheeraxis` and `materialpassitem.shaderoutputblending` (813 -> 815 rows).
