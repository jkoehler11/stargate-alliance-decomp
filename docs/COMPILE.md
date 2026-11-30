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
| defaults: the block the class carries — written by the renderer, absent because nothing is declared, or measured empty | `inventory/class_defaults_emit_classes.csv` + `inventory/class_defaults_misses.csv` | **2,312 of 2,319** — the states table below is the split, and what the other 7 are is named under *What still has to be true* |
| a superclass that is itself in the tree | `inventory/classes.csv` | **2,319 of 2,319** (case-insensitive: the inventory spells `GamePlay` while `package_of_super` says `Gameplay`) |
| function/native counts, so `ucc` knows what has a C++ side | `inventory/classes.csv` | 10,335 functions, 797 of them native |

<!-- generated:compile-readiness -->

**2,312 of 2,319 classes (99.7%) have every input.**

| `defaults_state` | classes | evidence | blocks the compile loop? |
|---|---:|---|---|
| `read` — a block the renderer writes, every tag a property the class declares | 1,197 | `clean` in the emit ledger | no |
| `not-applicable` — no properties anywhere in its ancestry | 869 | nothing to set | no |
| `empty` — the record closes on the payload's terminator: no defaults buffer | 246 | `empty-block` in the misses ledger | no |
| `contradicted` — a located parse the class cannot account for | 7 | `type-contradiction`, `single-property` or `trailer-over-64` | yes |

| package | classes | ready | empty | contradicted |
|---|---:|---:|---:|---:|
| `StargateContent` | 567 | 100.0% | 10 | 0 |
| `Engine` | 367 | 99.5% | 83 | 2 |
| `StargateGame` | 306 | 100.0% | 43 | 0 |
| `GamePlay` | 262 | 99.6% | 22 | 1 |
| `Sharpeffects` | 158 | 100.0% | 2 | 0 |
| `GUI` | 148 | 100.0% | 5 | 0 |
| `StargateVehicles` | 142 | 99.3% | 4 | 1 |
| `StargateMenus` | 98 | 99.0% | 3 | 1 |
| `UWindow` | 78 | 100.0% | 44 | 0 |
| `Stargateeffects` | 77 | 100.0% | 3 | 0 |
| `UDebugMenu` | 38 | 100.0% | 4 | 0 |
| `AmbientCreatures` | 18 | 100.0% | 1 | 0 |
| `Editor` | 16 | 100.0% | 2 | 0 |
| `IpDrv` | 14 | 85.7% | 3 | 2 |
| `UnrealEd` | 12 | 100.0% | 6 | 0 |
| `Core` | 7 | 100.0% | 4 | 0 |
| `Fire` | 7 | 100.0% | 7 | 0 |
| `UPreview` | 4 | 100.0% | 0 | 0 |

Blockers across the tree: defaults-contradicted 7.

<!-- /generated -->

`StargateContent`, `Sharpeffects` and `Stargateeffects` sit at 100%; `IpDrv` (85.7%) is the worst package, and the
state column says why rather than which package is hard. **The number moved because the join moved, not because a
byte changed.** This page used to read the locator's floor-of-two verdict in `class_defaults_per_class.csv`, and
that counted two measured populations as gaps: the **317 one-tag blocks** the renderer writes (exactly the 317
starts the class record's closing group ends on, `origin=group-end`), and the **331 classes that carry no defaults
buffer at all** — their record's group ends on the payload's terminator, so the class ships an empty property
stream and a rebuild writes nothing (`empty-block` in `inventory/class_defaults_misses.csv`,
`docs/CLASS_DEFAULTS.md` *The record ends on the payload's terminator*). Both are inputs the compile loop has, and
counting them is what moves readiness from 1,824 to 2,312. The seven that remain are not a class whose block was
never found: each is a located parse that contradicts the class's own declaration (5 type contradictions, 1
`single-property`, 1 value wider than the grammar), named under *What still has to be true* below.

**`read` therefore means a block the class accounts for, not a block with every declared property in it.** The
test has always been that every property *the block names* is declared by the class, and the 317 one-tag blocks
pass it; the reason they were withheld before is that a floor of two could not rule out a parse of the record's own
bytes, and the record's end now rules it out independently. Whether a one-tag block is *complete* for its class
stays unmeasured and is the first item under *Not measured*.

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
  properties, encoded and compared with the shipped stream: **1,519 of 1,986 exact**, **11 differ**, **451
  refused**. The refusals are named by shape, not counted: `array-element-ParticleEmitter` 189,
  `array-element-RosterEntry` 71, `type-Struct` 68, `ref-shape` 25, `kind-UDelegateProperty` 18, `struct-Range`
  14, `array-element-VoiceSet` 9, `array-element-DriverWeaponStruct` 8, `array-element-SGInteraction` 6,
  `line-shape` 5, `array-element-Material` 5, `array-element-FaceInformation` 4, `struct-InterpCurve` 4.

<!-- generated:defaults-write -->

**1986 of 1986 located blocks re-encode from their own parse; 1519 of 1986 compile from the rendered text, byte for byte.**

| | blocks |
|---|---:|
| located blocks | 1986 |
| identity: re-encoded from the parse | **1986 exact** |
| text: compiled from the tree | **1519 exact**, 11 differ, 451 refused |
| blocks carrying a struct | 362 |
| blocks carrying an array | 377 |

<!-- /generated -->

**The splice is a length-checked replacement, not an append.** `tools/uscript-package.py --defaults-dir` reads the
writer's `manifest.csv` (package, class, start, length, stream), re-reads the shipped block at that start, and
**refuses** a stream whose manifested length is not the block's own before it replaces anything — so a stream that
does not describe this payload stops the package rather than shifting the rest of it. The class payload is then
re-laid with every other payload exactly as stage 6 lays it.

**What the split means for a compile loop.** For the 1,519 classes whose block the writer compiles, an edited
default now produces a stream, and the stream is what the package carries; for the other 467 the shipped block is
carried and an edit to it would be invisible. The refusals are the array-of-struct element grammars
(`ParticleEmitter`, `RosterEntry`, `VoiceSet`, `Material`, `FaceInformation`, `DriverWeaponStruct`,
`SGInteraction`) and the delegate property, which is the next instrument this thread opens — `--rules` prints the
tag histogram the encoder follows, so a new element grammar is measured against it rather than guessed.

**What this does not prove.** The streams are the shipped bytes on the shipped tree, so nothing here is a
behavioural change, and no package carrying an edited stream has been booted — that disc is the other stream's
instrument (rebuild the hybrid tree with `--defaults-dir`, then `checkpoint-load.sh`). The 11 that encode but
differ are unexplained by any rule in the tool and are the honest residue.

## What still has to be true before 3.6 can start

1. **`ucc`** — a UE2 build of the compiler matching licensee 4, version 130. It is no longer the only route or the
   critical path: the front end here compiles the 11,687 bodies it walks to the shipped bytes, a whole package
   written from that output is the shipped file, the class's `ScriptText` payload is written from the same tree,
   and the defaults a class carries are accounted for on 2,312 of 2,319 classes, and the *binary* half of a
   compiler's defaults job is written too: `tools/uscript-defaults.py` compiles a class's `defaultproperties` into
   its property stream and reproduces the shipped stream on **1,519 of 1,986** located blocks (**1,986 of 1,986**
   re-encode from their own parse). The 451 it refuses are the array-of-struct element grammars and the delegate
   property, so an edited default in one of those classes still carries the shipped bytes — that grammar is the
   next instrument, not a missing tool.
2. **A block for the seven contradicted classes** — `Engine.Armor` (`single-property`), `Engine.ArmorPickup`,
   `GamePlay.SP_Timer`, `IpDrv.ClientBeaconReceiver`, `IpDrv.MasterServerClient`,
   `StargateMenus.MultiplayerMapFileList` (type contradictions) and `StargateVehicles.VehicleRemoteTurret` (a value
   wider than the grammar). Every one is a parse that names one declared property and types it as something its kind
   forbids, or carries an undeclared 147- or 91-byte value; a type correction in the value grammar is the rule that
   would move them, and `docs/CLASS_DEFAULTS.md` *The 342 withheld classes get a reason* is where the shapes are
   named. Until then a rebuilt class differs from the shipped one in those classes' default properties, which is a
   much smaller population than the 495 this page used to name.
3. **A bytecode comparator** (3.7) before any rebuild is *trusted*: matching source text is not matching
   compilation, and `ScriptText` has already been through the retail compiler.

## Not measured

* Whether the shipped source compiles clean — `L1` stays `--` in `docs/STATUS.md`, not `0%`.
* Whether the classes that are ready would produce byte-identical bytecode: the emitter says every body it walks
  is identical, which is a statement about the shipped source, not about a change.
* Whether the 317 one-tag blocks are *complete* for their classes. They are located at the record's end, every tag
  in them is a declared property, and a class that sets two properties while shipping one tag would render one
  short — no byte test on the block alone can tell, because the shipped text is not an oracle for defaults.
* Whether a package this project wrote is accepted by a loader at package scale: the boot history on
  `docs/L1_READINESS.md` is per-body, and the whole-package disc is the next experiment there.
