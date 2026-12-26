# The path to a build, and what the estimates rest on

Two different goals get called "builds and runs", they are three orders of magnitude apart in effort, and conflating
them is why estimates for this kind of project are usually worthless. This page separates them, states the measured
position of each, and gives ranges with their reasoning rather than a number to hold me to.

Everything below is measured from committed artifacts; the command that regenerates each is in the file named.

## Goal A — a hybrid rebuild: our scripts, the shipped engine and assets

Compile the 2,319 classes' `ScriptText`, drop the resulting `.u` packages next to the original assets, and boot the
game in xemu. The compiler is this project's own front end now (`tools/uscript-emit.py`), not `ucc`.

| what it needs | measured state | source |
|---|---|---|
| shipped source for every class | **2,319 of 2,319** | `inventory/package_script_text.csv` |
| every input a rebuild needs, per class | **2,319 of 2,319 (100%)** | `inventory/compile_readiness.csv`, `docs/COMPILE.md` |
| defaults: the bytes the class carries | 1,981 a block the renderer writes + 331 measured empty (no defaults buffer in the payload) + 7 whose payload carries no block at any offset; **0 contradicted, 0 not-applicable** (every class inherits `Core.Object`'s 5 properties) | same |
| a compiler for these 130/4 packages | **the front end here**: `tools/uscript-emit.py` compiles 11,689 of 11,689 walked bodies and 553 of 553 State scripts to the shipped bytes | `docs/COMPILER_FRONTEND.md`, `inventory/uscript_emit.csv`, `inventory/state_code_emit.csv` |
| a package writer that places generated bodies | **built**: every payload from the emitter, size dword recomputed, tables re-laid, and every class's `ScriptText` written from the tree — 18 of 18 packages are the shipped file | `docs/COMPILE.md`, `inventory/package_emit.csv` |
| a UE2 `ucc` (for a *new* construct) | **not needed and not usable**: a stock UE2 Runtime 2226 under Wine emits 126/0 and stops in `SerializeExpr`, so a *new* construct is the front end's job (`tools/uscript-emit.py`): the spellings the engine declares no operator for are refused by name (`inventory/uscript_constructs.csv`), and all 107 declared operator rows compile to their own token (`inventory/uscript_operator_rows.csv`) | `docs/COMPILER.md`, `docs/COMPILER_FRONTEND.md` |
| package integrity check (`Packages.md5`) | **reproduced** (168 of 168 records, `tools/package-check-quick.py`; the file itself byte-identical from its records), and the loader never opens it on a play path | `docs/PACKAGE_CHECK.md` |
| a boot harness | **works**: the title boots in xemu and executes game code | `docs/XEMU.md` |
| rebuilt packages that run | **done**: all 61 campaign maps load with 18 rebuilt script packages and 399 rebuilt asset packages, and the game can be played from that disc | `docs/PLAYING.md`, `inventory/rebuild_boot.csv`, `inventory/asset_boot.csv` |
| mission-load automation | **measured**: `tools/xemu/drive.py` + `vpad.py` press the pad and load the list's maps — 71 of 73 entries load | `inventory/map_loads.csv`, PLAN 7.2 |

**Goal A is reached except for one thing: no mission is confirmed to its end on a rebuilt disc** (`docs/RELEASES.md`, milestone E).

**The compiler is no longer the unknown.** The front end compiles every body the corpus walks, and a whole
package written from its output is the shipped file (`docs/COMPILE.md`). Besides that mission, what is
left is a *new* construct the emitter has never been asked to compile, and the boot-and-diff loop. A declaration the corpus does not carry gets its body from the same front end (two passes
through the writer, `docs/COMPILE.md`), so the record is no longer the gap. The seven classes whose only located defaults parse contradicted its own declaration carry no
block at all (measured with a control, `inventory/defaults_no_block.csv`), so a rebuild writes nothing there. The *binary*
serialisation of an edited `defaultproperties` block is written too — `tools/uscript-defaults.py` compiles
**1,981 of 1,981** located blocks to the shipped stream — so what a `ucc` would still own is a *new* construct, not the defaults encoding; `docs/CLASS_DEFAULTS.md` is the alternative route.

Confidence: moderate on the remaining work, high on the compile-and-repack path, because it is measured rather than
estimated. The critical path is no longer "acquire `ucc`".

## Goal B — a full reconstruction: C++ that compiles and links

Rebuild the engine and game code from the decompilation. This is the project's stated long-term aim, and it is where
the numbers are least encouraging:

| what it needs | measured state |
|---|---|
| functions to reconstruct | **17,819** — the function map's entries (`symbols/xbox_functions.csv`); the registration table's 883 distinct native bodies are inside it (`inventory/native_census.csv`, `docs/NATIVE_CLASSES.md`) |
| functions carrying any name at all | **14,593 of 17,819 (81.90%)** (`symbols/xbox_functions.csv`, the figure `docs/STATUS.md` prints) |
| functions with reconstructed C | **0** — `src/Native/` is empty |
| class tables named | **492 of 492** (`inventory/xbe_class_table_names.csv`) |
| classes agreeing with the 2006 source | 204 of 291 (`inventory/oracle_diff.csv`) |
| assets indexed | 73 maps, 1,923 music cues, 55 `.uax` packages / 3,047 sounds |

3,226 functions have no name, and there is no reconstructed C. Naming went much faster once whole classes were matched against
public builds of the same engine, so the older estimate by names per session is gone. Reconstruction is slower than naming. A realistic statement is **years, not months**, and the honest framing is
that Goal B does not get there by continuing this pace function by function.

What would change it: a different *method* rather than more effort. Reconstructing from a matching UE2.5 source
lineage (the engine portions are largely stock) and treating the fork's own classes — the ~500 insertion points in
`inventory/fork_surface.csv` — as the real target, is a tractable project. Reconstructing 15,000 functions one at a
time is not.

**The lineage is measured** (`docs/ENGINE_LINEAGE.md`, 2026-12-16): the UT2004 code base from Epic's licensee drop,
build 3236 or just after (before 3270), stamped `Version: 4236 (130.4)`. No source for that line is public, so "by lineage" means
matching against the line's public Windows binaries, whose `Core.dll`/`Engine.dll` export their C++ names (the UE2
Runtime 2226 pair alone exports 8,417). The first run
(`docs/LINEAGE_NAMES.md`, 2026-12-18) aligns class tables against those two DLLs and names **556** bodies in one
pass, about thirty sessions at the pace above. Three more rules on the same page (native registration records, destructor slots,
unique literals) and the constructors they unlock add **1,087**, and the same rules against UT2004 3369 add **158** more.

## The critical path, in order

1. ~~**Close the seven contradicted defaults parses**~~ — **measured, and there is nothing to close.** Every one of
   the seven payloads was scanned at every offset for a block that names only declared properties, terminates and
   ends on the payload's last byte: none has one, while the same scan recovers 40 of 40 control blocks
   (`tools/defaults-no-block.py`, `inventory/defaults_no_block.csv`, `docs/COMPILE.md`). The other 488 classes this
   page used to call blocked were a join against the locator's floor of two rather than a gap: 317 one-tag blocks
   the record's end confirms and 331 classes whose payload carries no defaults buffer at all. So the remaining data
   problem is none — the critical path starts at item 2.
2. **Ask the front end for a construct it has never seen.** Every body it emits is a body the shipped corpus
   already contains, so the next class of failure is a *new* shape, and `inventory/uscript_emit.csv` is where it
   would appear as a refusal rather than as a mismatch. **Asked (2026-12-14):** `tools/uscript-constructs.py`
   counts the lexer's own tables over the 2,319-class tree and finds **18 constructs the corpus never spells**
   (`inventory/uscript_constructs.csv`); 13 of them are refused and every refusal names its spelling, and the bare
   nested block emits. The 13 refusals are **not** spellings this build's compiler accepts: `Core.Object` declares
   no operator row for any of them (0 rows each in `inventory/native_operators.csv`, the spelled controls read
   rows), and all four declaration modifiers (`public`, `expands`, `repnotify`, `returns`) are read as modifiers.
   The other half is measured too (`inventory/uscript_operator_rows.csv`): every one of the **107** operator rows
   the engine does declare with a token — including the **15** no shipped body dispatches — compiles to a node
   whose head is the row's own declared token. What is still missing for a new construct is an oracle for its
   bytes, not a refusal. A new declaration's *body* is no longer the blocker: its record is built with the bare
   trailer, the emitter compiles that one package against the text, and the bytes round-trip add -> drop
   (`docs/COMPILE.md`, 2026-12-14); a construct with no witness is what has no oracle.
3. ~~**Boot a package this project wrote, at package scale**~~: **done (2026-12-22).** A disc on which all 18 packages differ from the
   shipped ones, three of them with edited classes, loads all 61 campaign maps (`docs/REBUILD.md`).
4. **Boot-and-compare loop** — the map-load automation now exists (`inventory/map_loads.csv`, 71 of 73), so "it
   runs" can mean a mission rather than the menu; what is missing is the diff, not the boot.
5. **Goal B, restructured** — fork classes first, stock engine by lineage, not by address order.

## What is not being claimed

* That the shipped source compiles as a *class*: `L1` in `docs/STATUS.md` is the emitter's own set — **1,200 of
  1,200** classes that carry a body compile to the shipped bytes (`inventory/l1_ready.csv`, `docs/L1_READINESS.md`),
  which is reproduction, not a boot; the defaults a class carries are accounted for on 2,319 of 2,319, and their
  binary streams compile on 1,981 of 1,981 located blocks. Bodies that differ from the shipped
  ones were run in the game for three edited classes (`docs/REBUILD.md`), not for more.
* That a hybrid build would *behave* identically: bytecode equality on the shipped tree is measured by construction
  (18 of 18 packages byte-identical, `inventory/package_emit.csv`) and the comparator exists
  (`tools/uscript-dis.py --compare`, 3.8); packages this project wrote do run
  (`docs/REBUILD.md`), but a map that loads is not a mission compared step by step, and a rebuild whose bodies differ has no
  oracle to grade them against.
* Any date. The only defensible statement is the shape: Goal A is bounded by a mission
  played to its end and by constructs the front end has not been asked to compile, and Goal B is bounded by a change of method.
