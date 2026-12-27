# The rebuild pipeline: the game runs from packages this project builds, and no `ucc` is in the loop

PLAN 6.1 asks for `tools/build.sh` → compile → repack → place. This is that script, and the interesting
result is not that it runs: it is *which* stages run. All seven run today — the four container and input stages,
`write-check-data` and `package-check`, and **`compile` + `repack` through this project's own front end**
(`tools/uscript-emit.py` → `tools/uscript-package.py`), which is behind `--emit` because the emit is an ~8-minute
walk over the corpus. `boot` stays SKIP in the script, because it needs a disc image and an emulator:
`tools/xemu/rebuild-boot.py` does it (*The game runs from rebuilt packages*, below).

A change loop (`--edit`/`--drop`/`--add`/`--default-edit`) does not pay that walk: it names one package, or a few, so stages 5-6 run with
`--only` over those packages alone and the run takes **32 seconds** for one package against ~11 minutes, writing the same bytes the
full walk does (a run of several edits is measured at the end)  (measured 2026-12-15, the section *the change loop compiles only the package it edited*). A class declaration's **name** is an edit too: `--edit` rewrites the export record's `name` and the
Class payload front's Name slot (and reuses or appends a name-table entry with the old entry's flags word);
an add-then-remove of a member is byte-identical to the shipped package, and a rename back to the shipped name
is too (`docs/COMPILE.md`).

    tools/build.sh --dry-run                                  # every stage that needs no compiler
    SG1_DUMP=~/sg1/dump tools/build.sh                        # + the dump-side stages (target `full`)
    SG1_DUMP=~/sg1/dump tools/build.sh --target hybrid        # the packages a hybrid build carries + a manifest
    SG1_DUMP=~/sg1/dump tools/build.sh --target hybrid --emit # the same, every payload written from the emitter
    SG1_DUMP=~/sg1/dump tools/build.sh --target hybrid --emit \
        --edit StargateMenus/MainMenu=MainMenu.uc             # a compile loop's input: one edited class
    SG1_DUMP=~/sg1/dump tools/build.sh --target hybrid --emit \
        --default-edit 'IpDrv/MasterServerUplink.MSUPropText="Advertise Server X"'   # one default edited

One directory per run under `build/rebuild/<UTC>/`, one log per stage, `summary.txt` at the top, nothing committed.

## Stage by stage

| # | stage | what it proves | today |
|---|---|---|---|
| 1 | `writer-relay` | every package re-lays through the writer's own placement path and comes back byte-identical (18 of 18) | **proven** |
| 2 | `rebuild-identity` | each package is assembled from header + tables + payloads and matches the original byte for byte (**100 of 100** — 18 `.u`, 9 `.sgs` checkpoints, 73 `.unr` maps; 100% of bytes accounted for, zero gaps in every file) | **proven** |
| 3 | `source-tree` | the 2,319 classes' own source is written out as one `.uc` per class; a copy is kept **before** the defaults merge, because a class's text payload does not carry its `defaultproperties` | **proven** |
| 4 | `merge-defaults` | each class's `defaultproperties` block is merged into that tree — **1,981 of 2,319 classes**, which is every block the renderer writes: 1,664 the locator's floor of two calls clean plus the **317 one-tag blocks** whose start is the class record's own end (`inventory/class_defaults_emit_classes.csv`) | **proven** |
| 5 | `compile` | a compiler turns that tree into `.u` payloads | **proven with this project's front end** (`--emit`): `tools/uscript-emit.py` compiles the 11,689 bodies it walks to the shipped bytes (the 11,687 scripted bodies plus the two scripted `==` operator bodies of `Engine.MaplistRecord`). No `ucc` reads a 130/4 package, so an external compiler is not in the loop |
| 6 | `repack` | generated payloads are placed by the writer | **proven** (`--emit`): `tools/uscript-package.py` writes every `Function` payload from that output — the 11,689 bodies it compiles and, for the 673 scriptless natives and the 110 `native` operator declarations, the relay the export's `Children` chain gives (**none carried**) — recomputes the header dword and re-derives every class-text pair from the text (**12,472 of 12,472**, exact) and re-lays the tables — **18 of 18 packages byte-identical** on the shipped tree, one payload resized when a class compiles at a new length. With `--text-dir` it writes each class's `ScriptText` payload from the pre-merge tree too (**2,319 written, 0 changed** on the shipped tree), and with `--defaults-dir` it splices each class's compiled **defaults property stream** (**1,981 of 1,981** located blocks compile to the shipped bytes, 0 refused, `make defaults-write`), so an edited class moves its text, its body and its defaults together, and each class's **default subobjects** are compiled from the same `Begin Object` blocks: `--defaults-dir` reads `subobjects.csv`, splices each subobject's stream into its export payload and resizes it, **1,697 of 1,697** subobject blocks compiling byte-identically across the 18 packages (`docs/COMPILE.md`). A `--drop PACKAGE/CLASS.FUNCTION` goes further and removes a declaration's `Function` export and payload, rewriting the header's export count and cutting the declaration out of the class text (1,809 → 1,808 exports, 0 refused, deterministic — `make package-drop`), and a `Function` dropped from **anywhere** in a table renumbers every later record and every reference to it —
record fields, payload fronts and the object-record compact indices inside every surviving body, property record
and defaults tag -- and the property block of every default **subobject** export, the population `make
subobject-refs` / `inventory/subobject_refs.csv` counts (167 blocks / 187 references, plus 180 whole-payload one-tag
blocks with no reference among them; `docs/UNKNOWNS.md` U55) --
(`verify_ref_identity`, 1,659 operands in 333 bodies on `make package-midremove`), all survivors
naming the same object as before; a body that still calls the removed record by index is refused by its name. A declaration that takes arguments owns records — its parameters and its return value are exports of their own — and the cut takes the whole chain in one pass and renumbers once against the removed set (**9,335 of 12,472** `Function` exports own **24,508** records, `inventory/function_children.csv`; `make package-cascade`, `SGPageBase.InitComponent` losing exports 5, 762 and 765 with **16 of 18** packages byte-identical as the control). `--edit PACKAGE/CLASS=FILE` makes that an input: the edited package is a **named expected diff** at `package-check` and the manifest, every other package must still be the source's own bytes, and the run is deterministic under the edit (**17 identical, 1 expected edit**, `docs/COMPILE.md`). A declaration the corpus does not carry is written too: `--roundtrip-new` has the emitter compile its body from the text (`--compile-tree`, two passes -- the record with the bare trailer first; `--body` is kept for a script the tree does not spell) and appends its **name entry** (the flags word measured over 37,094 names, `inventory/name_flags.csv`), and add-then-drop returns the shipped `StargateMenus.u` byte for byte (**1,016 -> 1,017 -> 1,016** names, 1,809 -> 1,810 -> 1,809 exports) — and four shapes of it now round-trip byte for byte: a declaration inside a `state` body (anchored at the end of the state), a *new* state declaration overriding a name the class also spells, one taking arguments and a local (four exports, three appended names taken back by the drop's tail pop; 285,884 bytes both ways), and four emitter-compiled bodies (`DoAnswer` `return 42;`, a parameter read/write, an `assert` whose operand is the text's own line, and a local + float literal + `if`; `docs/COMPILE.md`), `make package-newdecl`, `inventory/package_newdecl.csv`. A declaration that was cut out goes back at **the offset the cut started** (`--before @OFFSET`, which `--roundtrip` passes), not in front of the next declaration's name: a comment banner between two declarations moved that anchor by its own length, and **twelve of twelve** sampled declarations drop and add back byte for byte (`make package-children`; the last two were an insertion anchor and a relink that read a record's *owner* by list index -- both writer bugs, `docs/COMPILE.md`) |
| 7 | `write-check-data` + `package-check` | the build **writes** its own `Packages.md5` from the packages it places, then checks them against the cook's records | **proven on the hybrid target**: **18 records** written for 18 placed packages (17 of them records the cook's file already has, 1 new: `UPreview.u`), read back 18 of 18 (`tools/package-check-emit.py`, byte-identical reproduction of the shipped 20,111-byte file); **17 of 17** placed records still reproduce against the source (`tools/package-check-quick.py`; the quick transform `0x00121cf0` hashes the header dwords plus 8 bytes per name entry, `docs/PACKAGE_CHECK.md`). `UPreview.u` is the one `System/*.u` package with no record. **Both targets run it** — a generated tree is described the same way a placed one is, so a `full --emit` build hands back its own `Packages.md5` and a manifest |
| 8 | `boot` | the rebuilt packages run | **proven** outside the script: `tools/xemu/rebuild-boot.py` puts them on a copy of the disc and loads maps (the next section) |

## The game runs from rebuilt packages (measured 2026-12-22)

    tools/build.sh --target hybrid --emit --edit ... --add ...
    make rebuild-boot REBUILT=build/rebuild/<UTC>/workdir/System ISO=sg1.iso BIOS=... HDD=... EEPROM=... MAPS=10-70 JOBS=3

**The edits.** Three classes in three packages, compiled from edited `.uc` files in one run:

| package | edit | on the screen |
|---|---|---|
| `StargateMenus.u` | `MainMenu.InitComponent`: another, longer text in front of the build stamp | title: `Rebuilt from source: Dec 15 2005 ...` |
| `Engine.u` | `MissionObjective.Trigger`: `"New Objective"` becomes `"Rebuilt Objective"` | `M00`: `Rebuilt Objective : Open the door for the doctor` |
| `StargateGame.u` | `GameHud`: two **new** functions, and a call to one of them from `PostRender` | `M00`: `REBUILT HUD pawns 8 health 500` |

The last line is a function the game never had. It has parameters, locals, a return value and a `foreach` over the pawns
of the level, and the count on the screen went from 8 to 7 between two frames. The shipped disc in the same setup shows
`Build:` and `New Objective`, and no third line.

**It did not work at first, for two reasons no offline check had seen.**

1. The disc died at the splash screen, and `Engine.u` alone was enough. The textures in it say where in the file their
   pixels end, and the writer moved them without changing that (`docs/PACKAGE_WRITER.md`). So before this date every
   edit that moved a payload in one of seven packages gave a package the game cannot load, although it read back
   correctly.
2. A new function and a call to it could not be in one edit. The first pass wants a body for every existing function, and
   the caller has none until the new function has a record. The caller now keeps its shipped body in the first pass and is
   compiled in the second.

**The campaign.** For `inventory/rebuild_boot.csv` I also moved every payload of the other 15 packages, with one unused
name at the end of the name table, so all 18 packages on that disc differ from the shipped ones. **All 61
campaign maps load**, 48 of them on the first boot, 11 on the second and two on the third. In no boot of that run did a
wrong map come up; nearly all of the repeated boots were needed because the map list did not open.
The frames without a HUD are the same six as on the shipped disc (`inventory/map_frames.csv`: five cutscenes, and `M10B` with
its `Mission failed` page).

**Which map is checked, not assumed.** The list takes one press for two when the machine is busy. In a first run with four
emulators at once every index "loaded", and many had loaded another map: index 52 showed the frame of `M17B` instead of
`M17A`. That run is not used. Now `tools/xemu/loaded-map.py` reads the name of the loaded level out of the guest's memory, a
map counts only when it is the map asked for, and anything else is booted again.

**What this does not say.** A map counts when its first frame draws, the guest is running and its level is in memory.
The one recorded playthrough of a mission did not reach its end (next section). The 15 other packages carry their shipped bodies, which the emitter reproduces byte for byte.

### Playing `M00` on a rebuilt disc: it runs out of memory (measured 2026-12-23)

I played `M00` on a disc whose 18 packages all differ from the shipped ones and carry no edit. The screen ended at
"Please insert an Xbox disc..." three times. I recorded the third run with a dump of the guest's memory every 20 seconds.

- The log in the last dump says `Critical: Error reentered: Ran out of virtual memory`.
- It was not the change to the next map. O'Neill was at the firing range, about 5,000 units from the lift that
  ends the map. For the first two runs I have no dump, so what ended them is not known.
- The memory that no page table maps (`tools/xemu/loaded-map.py --memory`) went down until nothing was left:

| when | disc | unmapped |
|---|---|---|
| `M00` just started | shipped | 15.3 MB |
| `M00` just started | rebuilt | 15.2 MB |
| 2 minutes before the end | rebuilt | 1.8 MB |
| last dump before the end | rebuilt | 0.4 MB |

Most of the growth is in the contiguous region at `0x80000000`: 4,574 pages at the start, 7,911 in the last dump. At the
start both discs hold the same 48,637 objects, and the rebuilt one uses 8 pages more.

**The change of map itself works on a rebuilt disc.** With a test edit that puts O'Neill in the lift right after the start,
`M00` ends and `M02A` loads. **Open:** whether the shipped disc runs out in the same way. It loses memory in the
same region as new things are drawn, textures among them (`docs/UNKNOWNS.md` U83).

## A State export's own pair moves with the text too (measured 2026-12-15)

A `State` payload carries `(0, Line, TextPos, ScriptStorageSize)` after its six-value front exactly as a `Function`
does; the pair names the position where the state's own label code begins (or its closing brace when it declares
none at its own scope), and `header-run.py`'s `state_derive` derives it for **553 of 553** states (166 name the first token of the
state's own code — the same 166 `inventory/state_code.csv` walks — and 387 its closing brace). The writer
refreshes it in `--refresh-pairs`/`--text-dir`/`--shift`/`--drop`/`--add` beside the `Function` pairs:
`inventory/package_emit.csv` reads `state_pairs_exact` 553 / `differ` 0, the shipped tree is 18 of 18 packages
byte-identical, and `--shift` moves both states of `TransientAmbientPawn` by exactly the inserted text (Dying
184/3620 -> 185/3625) while the package's nine other states stay put. Before that, `--shift` moved 17 `Function`
pairs and left both `State` payloads unchanged (`docs/UNKNOWNS.md` U59, `docs/COMPILE.md`).

## A State export's own code is a payload the writer writes (measured 2026-12-16)

The 553 State scripts compile from the class text through the same statement walk: labels are positions, `Goto('Label')`
is `0d 21 <index>`, `Stop;` is `08`, the widened code is padded with `0x0b` to four bytes before the reverse-order
`LabelTable`, and the header's `ScriptStorageSize` and the record's `LabelTableOffset` are recomputed with it.
**553 identical, 0 differ** on the shipped tree (`inventory/state_code_emit.csv`); the writer splices them into the
`State` payloads so `--edit` to a state's own code is a build (`AmbientCreatures/TransientAmbientPawn` `Dying`
`Sleep(5);` -> `Sleep(6);`, 73,342 bytes both ways, `State` payload 189 and `ScriptText` 314 differ, every stage PASS).

## An enum declaration's members are a payload the writer writes (measured 2026-12-16)

An `Enum` export's payload is `[0][0][Next][count]` then one compact name index per entry, and the rule holds on
**222 of 222** enums (`tools/uscript-enums.py`, `inventory/enum_exports.csv`, `--check` in `make ci`): the
class text's declaration — top-level, inline on a `var`, capitalised, or owned by an inline `Struct` —
resolves case-insensitively to the name table's spelling. The writer compiles an edit to an enum's member list
into that payload (count recomputed, `Next` carried, an unknown entry appended to the name table and the
header's name count moved with it): `IpDrv/TcpLink`'s `ELinkState` gaining `STATE_EnumProbe` builds with
every stage PASS (`IpDrv.u` 83,120 -> **83,202** bytes, names 445 -> 446, manifest **17 identical + 1 expected
edit**); adding or removing an enum declaration stays refused while renaming one compiles into the export
record's `name` (`IpDrv/InternetLink`'s `ELineMode` -> `ELineModeX`: 83,120 -> **83,138** bytes, reversed back
byte for byte), and a struct declaration's modifier words, name and member records compile into its `Struct`
export (`tools/uscript-structs.py`, `inventory/struct_exports.csv`: **178 of 178** `Struct` exports, **854 of
854** members; `StargateGame/StargateVehicle` edits build `StargateGame.u` 3,031,678 -> **3,031,688**;
`IpDrv/MasterServerUplink`'s `MD5UpdateData` -> `MD5UpdateDataX` is 83,120 -> **83,143** bytes and reverses
byte for byte), and a struct member set edit compiles since the end of this page (its `extends` base compiles
into the `Super`, `docs/COMPILE.md`).

## `--keep-size` writes the shape a boot has accepted (measured 2026-12-15)

`--keep-size` (passed to the writer as `--keep-payload-sizes`) enforces `docs/L1_READINESS.md`'s size rule on a
change-loop build: a changed body compiled shorter than its shipped body is padded back with `Nothing` statements
(`tools/uscript-pad.py`), a changed class text shorter than its shipped text is padded back with trailing spaces,
and an edit that would grow a payload is refused by name instead of resizing it. On the shipped tree the flag is
the identity (`StargateMenus`: 334 bodies, 98 texts, 0 resized, byte-identical); `--edit StargateMenus/MainMenu`
with `"Build: "` -> `"B: "` passes every stage with manifest **17 identical + 1 expected edit** and
`StargateMenus.u` 285,884 -> **285,884** (sha `79be8cb480d6a3bb…`), 1,809 payloads with **0 size differences**,
one body padded 4 bytes and one text padded 4 spaces; the lengthened edit (`"Build: XXXXX"`) fails stage `repack`
naming the class text (2,099 > 2,094). A compiled **defaults stream** has no padding form, so a `--default-edit`
whose stream changes length is refused naming the payload (`a compiled defaults stream cannot be padded`, 466 ->
468 on `MasterServerUplink.MSUPropText`), while a same-length value passes with the file unchanged (83,120 bytes,
`CachePlayerCount=1`, sha `9ac940606c3aea51…`). Nothing boots: the fitted package is the disc experiment's input.

## The change loop compiles only the package it edited (measured 2026-12-15)

Every `--edit`, `--drop` or `--add` names a package, and everything from emitted bodies is a function of the
source tree, so the whole-corpus walk (524 s, 11,689 bodies) is not what a loop that edits one class needs.
`tools/build.sh` passes the named packages to both tools as `--only`: stage 5 walks only them and stage 6 writes
only them, while the new `place-others` stage builds the other seventeen from the shipped payloads through the
writer's own assembly (`pkg-write --rebuild --write`). The manifest still requires every untouched package to be
the source's own bytes.

| one `--edit` build (`MainMenu.uc`, `"Build: "` → `"Build: X"`) | full `--emit` walk | change loop (`--only`) |
|---|---:|---:|
| stage 5 `compile` | 524 s, 11,689 bodies, 1 differs | **12 s**, 334 bodies, 1 differs (the edit) |
| stage 6 `repack` | 128 s, 12,472 payloads | **1 s**, 334 payloads, 2 resized |
| the whole `build.sh` run | ~11 min | **32 s** |
| `manifest.csv` | 17 identical + 1 expected edit | 17 identical + 1 expected edit (285,884 → 285,886) |

The two paths write the same bytes: a full `--emit` writer run over the same edited tree and the change-loop
build are **18 of 18 packages identical** (`sha256` equal; the edited package is
`be637e55c4d3fda31eee9026555ef987b2dd46793b38ae2b659159e46850ad4f` in both), and `--only StargateMenus` on the
emitter writes the 334 rows the committed `inventory/uscript_emit.csv` carries for that package, byte for byte.
Both tools refuse a package name the dump does not carry rather than writing no packages and exiting 0, and
`uscript-package.py --check` drives the filter on a synthetic dump (exact name, `PKG.u` spelling, comma list,
absent name). A one-package tree reads the same index as the whole one: the emitter completes a tree that lacks
a class from the dump's own packages' `ScriptText` (`StargateMenus` 142 -> **334** of 334 modelled rows, every one
of the 18 packages at its committed row count, `docs/COMPILE.md`). Stage 4b (`uscript-defaults.py`) takes the same
`--only`, so an `--edit` compiles its own package's defaults blocks rather than the corpus's 1,981 (27 s -> 1 s),
and the change loop is **32 s** end to end.

A **state-nested** declaration goes through the same loop: editing `AmbientCreatures/TransientAmbientPawn`'s
`Dying.Landed` body (+8 bytes, 14 -> 22) passes every stage with `AmbientCreatures.u` 73,342 -> 73,365, the payload
46 -> 54 and 17 pairs shifted, and `--drop`/`--add` name `PACKAGE/CLASS.STATE.FUNCTION` for a one-flag build
(`Dying.Landed` drop: 96 functions, 73,103 bytes; `Dying.DoStateThing` add: 97 functions, 73,486 bytes, `texts_changed`
1). A `State` export's **own** code block (statements at state scope under a label) compiles too: the emitter walks
all **553** State scripts to the shipped bytes (`inventory/state_code_emit.csv`, 166 with label code, 387 the bare
`08 47` script) and stage 6 splices each into its `State` payload beside its pair. `Dying`'s `Sleep(5);` -> `Sleep(6);`
builds with every stage PASS, `AmbientCreatures.u` 73,342 -> 73,342 bytes, the `State` payload differing at the
literal (`docs/COMPILE.md`).

**A declaration edit is one flag.** `--drop PACKAGE/CLASS.FUNCTION` and
`--add PACKAGE/CLASS.FUNCTION=DECLFILE` need no `--edit`: the new `tree-edit` stage applies the text half through
the writer's own cut/insert (`uscript-package.py --tree-drop`/`--tree-add`), so the tree and the derived text still
agree at stage 6. Measured: dropping `StargateMenus/SGPageBase.InitComponent` (1,809 -> 1,806 exports, file
285,884 -> 284,991) and adding `SinglePlayerNewGame.DoAnswer` from a 44-character declaration file (file 285,884 ->
286,024) each run every stage PASS with **17 identical + 1 expected edit**, and the drop builds the same sha256 on
a repeat. A compiled defaults stream spliced by `--defaults-dir` is in the shipped numbering and moves with the
table: **155** references shifted on that drop.

**A class-level `var` is a declaration edit too, spelled `PACKAGE/CLASS.var:NAME`.** It is a property record of
the class's `Children` chain rather than a `Function` export, so `--drop`/`--add` cascade its `Inner` record,
relink the chain, cut the `var ... ;` statement and renumber/verify exactly as a function drop does;
`--add PACKAGE/CLASS.var:NAME=DECLFILE` builds the record from `tools/uscript-vars.py`'s rule (kind, type
reference, `ArrayDim`, `PropertyFlags`, Category, the name index and the `Inner` record of an `array<X>`) and puts
it in the chain's property run at its
declaration's text position. Measured (`tools/build.sh --target hybrid --emit`, every stage PASS, manifest
**17 identical + 1 expected edit**): `--drop IpDrv/TcpLink.var:SendFIFO` (534 -> 532 exports, `IpDrv.u` 83,120 ->
**83,029**) and `--add IpDrv/UdpGamespyQuery.var:ProbeCounter=file` (83,120 -> **83,193**); `--roundtrip` closes
byte for byte on 8 of 10 sampled declarations, and the two shapes it refused by name are written now: an
inline `struct` `var` adds its `Struct` export and member records, and an `array<>` struct element takes the
struct-closure type word (the subsection at the end).

**A default is edited one flag too, and a whole-block `--edit` compiles.** `--default-edit PACKAGE/CLASS.PROPERTY=VALUE`
rewrites that line when stage 4b compiles the class's block (`tools/uscript-defaults.py --edits-file`) and stage 6
splices the stream: `IpDrv/MasterServerUplink.MSUPropText="Advertise Server X"` is 83,120 -> 83,122 bytes, **17
identical + 1 expected edit**, sha `6aad968f...` (the same sha `inventory/package_defaults_edit.csv` records), in
29 seconds; a value equal to the shipped one is the 18-of-18 control, and two packages in one run build both. An
edited stream shifts with a drop (`--drop StargateMenus/XBoxLiveFindGameMenu.Timer` beside a 15-character
`TitleString` edit: 284,670 bytes, 3 compiled references shifted beside the 155 shipped ones), a default subobject's
line is edited by naming its block (`--default-edit StargateMenus/InGameMenu.cExitBN.Caption='"Return to Main Menu X"'`:
subobject stream 114 -> 116 bytes, file 285,884 -> 285,886, one subobject payload resized), a property the
block does not spell at all has its line added at its declaration rank -- the rank rule scores **1,185 of
1,185** blocks (`docs/COMPILE.md`) -- (`--default-edit StargateMenus/SaveGamePanel.bIsSave=True`: stream 28 -> 32
bytes, file 285,884 -> 285,888, sha `77beb3c9...`, **17 identical + 1 expected edit**), one fixed-array element is edited by naming its index
(`--default-edit StargateVehicles/AlkeshBomber.KParams0.KInertiaTensor(3)=5.5`), a class whose payload carries no
defaults block gains one appended at the record's end (`--default-edit UWindow/UWindowList.CompareCount=3`:
0 -> 8 bytes, 652,275 -> 652,283), and an edit that writes no stream fails the stage.
**A whole `defaultproperties` block in an `--edit` file compiles (2026-12-16):** `uscript-defaults.py
--split-edit-source` separates the class source (written to `ScriptText`, byte-identical to the shipped text) from
the block, which stage 4b compiles through `--block-edits-file` instead of the rendered block; a `Begin Object`
subobject block the file spells replaces that subobject's lines. `IpDrv/MasterServerUplink`'s block with
`MSUPropText="Advertise Server X"` is 83,120 -> 83,122 bytes with sha `6aad968f...` and `StargateMenus/InGameMenu`'s
block with the `cExitBN` caption is 285,884 -> 285,886 with sha `e7590034...` -- both the `--default-edit` shas,
**17 identical + 1 expected edit**, `texts_changed` 0 (`docs/COMPILE.md`). All four edits compose in one run: `--edit StargateMenus/MainMenu`,
`--drop StargateMenus/SGPageBase.InitComponent`, `--add StargateMenus/SinglePlayerNewGame.DoAnswer` and
`--default-edit StargateMenus/SaveGamePanel.bIsSave=True` is one `--emit` build, every stage PASS, **17 identical +
1 expected edit** at 285,884 -> 285,137 bytes (the drop's identity check had refused the add's appended records:
`docs/COMPILE.md`).

So 6.1 is *built through repack*: the container is a non-risk (stages 1-2), the input tree carries the defaults
bytes for **2,319 of 2,319** classes (stages 3-4; the seven the page used to leave are `no-block` — their payloads
carry no defaults stream at all, `docs/COMPILE.md`), stages 5-6 run through the front end and the writer this
project wrote, and stage 4b compiles the defaults the class carries into its binary property stream (**1,981 of
1,981** blocks reproduce the shipped bytes, 0 refused, `make defaults-write`). What is still missing is not a stage
of the container: it is a body that uses a **construct the corpus never spells** (the emitter compiles a new
declaration's body from its text once the writer has built its record -- `--compile-tree`, `docs/COMPILE.md` -- but
a new construct has no byte oracle, `docs/UNKNOWNS.md` U52), the operator *type pairs* the declaration table
lacks are measured as named rules rather than left open (`tools/uscript-operator-pairs.py`, `docs/COMPILE.md`),
and the boot of a disc this pipeline writes. A
**middle** removal is no longer one of them: `--drop` renumbers every record after the cut and every payload
reference to it, so a `Function` can go from anywhere in a table (1,809 -> 1,806 exports on the `make
package-midremove` sample, all surviving records, body operands, property type references and defaults tags naming
the same object, `docs/COMPILE.md`);
a middle removal from the **name** table compiles since 2026-12-17 (`collect_name_sites`/`prune_names`
prune a released entry wherever it sits and shift every later name index, `docs/UNKNOWNS.md` U77; an
inline-struct member add-then-remove round trip gives back the shipped `IpDrv.u` byte for byte). The cascade's **inverse** is written: `--add` builds a new declaration's parameter, return-value and **`local`** records from the declaration (`inventory/local_records.csv`: 6,428 locals over 2,940 functions, chain order, kind, word and `ArrayDim` scored on all of them), and **twelve of twelve** sampled declarations drop and add back byte for byte -- several carrying `local`s — including one whose base is two levels up a chain that leaves the package (`SGPageBase.ChangeHint`, `docs/COMPILE.md`). The last two closed when the insertion anchor became the cut's own offset (`InGameMenu.ButtonClick`) and when the drop stopped resolving a relinked member's owner through a list the cascade had already shortened (`CoopPlayerPanel.Timer`).

## A class `var` declaration's modifiers compile into its record (measured 2026-12-16)

`tools/uscript-vars.py` (`make class-var-records`, `inventory/class_var_records.csv`) matches **11,416** of the
**11,496** class-level property records to the class text's `var` declaration (11,416 parsed declarations,
0 parse problems; the 80 records left are the compiler's `__<Name>__Delegate` holders, one per `delegate`
declaration; the 34 `pointer` declarations carry `PointerProperty` records and match) — the modifier bits
(including `editinlinenotify` `0x44000000`), the Category rule and the editable bit agree on **11,416 of
11,416** —
and `tools/uscript-package.py` imports the same `parse_class_vars`/`rule_bits`/`category_name` so an `--edit`
may change a class-level `var`'s modifiers or `var(X)` category (including the 56 inline `enum`s and 2 inline
`struct`s a declaration spells, and a capital-`Var` keyword) and the writer rewrites that record
(`--edit StargateMenus/SGPageBase=…`: `localized` dropped writes flags `0x408000` -> `0x400000` and
`StargateMenus.u` 285,884 -> **285,874**; adding `var(Display)` writes flags `0x408001`, category index 680
and payload 13 -> 14 bytes, 285,884 -> **285,894**; `GUI/GUIMultiComponent` dropping `editinlinenotify` writes
flags `0x44400001` -> `0x00400001` and `GUI.u` 658,290 -> **658,273**; `Engine/Trigger`'s inline-enum var
`var()` -> `var(Collision)` writes category index 4 -> 12 and `Engine.u` 3,090,635 -> **3,090,644**, each run
**17 identical + 1 expected edit**). A `var` added, removed, retyped, given an unmeasured modifier, or with
its inline block's name or members changed is refused by name (`docs/COMPILE.md`). Nothing boots. The
subobject splice also skips a property record that shares a subobject's name (`GUI.moImageListMap` has both a
`MapName` `StrProperty` and a `MapName` `GUILabel` subobject), which is what kept `GUI.u` from writing at all.

## A modifier-carrying declaration is in the gate's span, and a modifier word is a FunctionFlags field (measured 2026-12-16)

The change loop's gate skipped every declaration that opens on a modifier word (`simulated`, `final`, `native`,
`static`, ...): **3,679 of 12,062** declarations over **502 classes**, so a body edit inside one was refused as
text outside any body. `_decl_info` now walks the leading modifier words to the keyword, a declaration's
**modifier words** are compiled into its `FunctionFlags` dword (`rebuild_package`: the rule reproduces the
shipped word on **9,683 of 9,683** declarations the class text spells, the `Net`/`NetReliable` pair carried from
the shipped word; `IpDrv/MasterServerUplink.Tick` losing `simulated` builds every stage PASS with flags
`0x00020102` -> `0x00020002` and `IpDrv.u` 83,120 -> **83,110** bytes), and a `var`'s `[n]` is compiled into its
record's `ArrayDim` (**11,416 of 11,416** rows of `inventory/class_var_records.csv` read `dim_ok` once the
dimension resolves through the class's ancestors; `MSUPropText` `[MSUPROPNUM]` -> `[4]` builds PASS at 83,120 ->
**83,111** bytes), as is a struct member's `[n]` (**854 of 854** member records, `inventory/struct_exports.csv`).
A signature edit compiles in both directions: a parameter's type, modifier words, dimension, name or added /
removed record and a return value gained or dropped are rebuilt or cut in the `Children` chain by
`apply_signature_edits` from the scored rule (`inventory/signature_records.csv`: 21,126 records, 2 differ, 45
chain; `docs/COMPILE.md`), an `array<X>` element change rewrites its `Inner` record and a scalar <-> `array<>`
change writes or drops it, and an addition beside a renamed or reordered sibling pairs by `align_specs`.
A modifier outside the cutter's list stays refused by name; a `Net` flip compiles from the entry's condition
offset in the class's own `Script`, and a changed condition compiles since 2026-12-17 (`docs/COMPILE.md`).

## A `replication { }` block is a compiled region (measured 2026-12-16)

`tools/uscript-replication.py` (`make replication-blocks`, `inventory/replication_blocks.csv`, `--check` in
`make ci`) is the rule over 152 classes: entry -> function `Net` 0x40 / `NetReliable` 0x80 (`reliable`), entry ->
property `0x20`, `persistent` -> property `0x80000`; **5,247 of 5,247** function pairs (own class, else the
nearest ancestor, across packages), **318 of 318** and **705 of 705** property bits, 522 entry names. The writer
compiles the block: `apply_replication_edits` rewrites property bits and the body loop writes the `FunctionFlags`
word (`NetReliable` compiled from the text, the word read at `end-6` for a Net function's 9-byte tail; a `Net`
flip compiles when the condition list is unchanged: `RepOffset` is the expanded offset of the entry's condition
in the class's own `Script`, measured on all 342 Net records, `docs/UNKNOWNS.md` U67). Built:
`Engine/Controller` `reliable` -> `unreliable` on `ServerReStartPlayer` gives `0x000200c2` -> `0x00020042`,
`Engine.u` 3,090,635 -> **3,090,637** bytes; `Engine/LevelInfo`'s entry losing `Pauser` clears the property's
`0x20` (`Engine.u` 3,090,635 -> **3,090,627**). Nothing boots.

## A property's kind and a primitive type change (measured 2026-12-16)

`property_kind()` reads the `enum`/`struct` keyword in front of a type and `pointer` -> `PointerProperty`
(`inventory/class_var_records.csv` gains `kind_rule`/`kind_ok`: **11,415 of 11,416**), and a primitive type
change now compiles for a class `var` and a struct member (`tools/uscript-vars.py`'s `prim_type_edit`; the
field rule reads **7,483 of 7,484** primitive class-level records and **598 of 598** struct-member records).
`tools/build.sh --target hybrid --emit --edit` writes `IpDrv/UdpLink` (`var() const int BroadcastAddr;` ->
`float`) and `IpDrv/InternetLink` (struct `IpAddr`'s `var int Port;` -> `float`) with every stage PASS,
`IpDrv.u` 83,120 -> **83,122** and manifest **17 identical + 1 expected edit** each. A `--drop` of one
declarator from a multi-name statement (`UWindowDialogControl.var:MinHeight` from `var float MinWidth,
MinHeight;`) keeps the other names, cuts the comma declarator and removes the record: text 2,831 -> **2,820**,
3,446 -> **3,445** exports, `UWindow.u` 652,275 -> **652,235**, 715 pairs exact / 0 differ, **17 identical + 1
expected edit**. Any other type change was refused by name at this section's commit. **Updated 2026-12-16:**
a named reference type change (object/class/struct/enum) and an `array<X>` element type change compile for a
class `var` and a struct member (`docs/COMPILE.md`); **updated later the same day:** every scalar type
change (primitive, named, pointer), a scalar <-> `array<>` change and a delegate-type change compile too.
Nothing boots.

## The two targets (PLAN 6.4)

`--target hybrid|full` selects what the run is *for*; stages 1-4 are shared.

| target | definition | what it does today |
|---|---|---|
| `hybrid` | our scripts + the original assets | places **18 assembled packages** into `workdir/System` (the writer's own output, not a copy — `--rebuild --write`), **writes** `Packages.md5` beside them from those packages (`write-check-data`), writes `manifest.csv` + `missions.csv`, and checks the merged source tree is 2,319 files. Every package must be `identical=1` or be the one `--edit` named as this build's expected diff, and it runs `package-check` over the placed tree, so a record that no longer matches fails the build |
| `full` | our scripts + re-extracted assets | the same four stages plus `compile`/`repack` under `--emit`, then the same `write-check-data` / `package-check` / `manifest` / `source-count` stages the hybrid target runs. Without `--emit` it has no payload source, so `compile` reports SKIP with that reason and nothing is placed; `boot` reports SKIP on both targets |

Two things this deliberately does **not** claim:

* **`hybrid` is not a compiled build in the `ucc` sense, and with `--emit` it is not a copy either.** The plain
  hybrid target places the writer's assembly of the original payloads; `--emit` writes every `Function` payload from
  `tools/uscript-emit.py`'s output and every class's `ScriptText` from the tree first. On the shipped source both are
  the same bytes — that is the identity `docs/COMPILE.md` measures — so the manifest cannot tell them apart, and the
  difference shows up only when a class is edited (its body and its text change length, the tables re-lay, and
  `manifest.csv` stops saying `identical=1`).
* **a mission that boots is not a mission played.** Which maps load is in `inventory/rebuild_boot.csv` (rebuilt scripts) and
  `inventory/asset_boot.csv` (rebuilt scripts and assets): 61 of 61 campaign maps in both. The `boot` stage of the script stays SKIP;
  `make rebuild-boot` does it. `docs/PLAYING.md` shows how to build a disc and play it.

`make rebuild-hybrid` / `make rebuild-full` are the same two invocations. Verifying the hybrid target by hand:

    SG1_DUMP=~/sg1/dump tools/build.sh --target hybrid
    grep -c ',1$' build/rebuild/<UTC>/manifest.csv        # 18
    cmp build/rebuild/<UTC>/workdir/System/Engine.u ~/sg1/dump/*/System/Engine.u

## What 6.3 can claim now, and what it still cannot

PLAN 6.3 asks for deterministic output so two rebuilds diff cleanly. Through 2026-11-29 that was trivially true and
therefore evidence of nothing: every payload was *copied*. With `--emit` the payloads are generated, and **two
independent emit runs of the same source tree, each repacked, produced identical packages (18 of 18, sha256 equal)**
— a real determinism result for the generator. So is an edited tree: the body edit above and the declaration drop
each write the same bytes on two independent runs (the drop's `StargateMenus.u`, sha256 `6c4355b0…` both times).

**Order is measured too, and it is the half a repeated run cannot answer.** Two runs of one command agree because both walk the tree in the same order and hash with the same seed, so an order-dependent writer reads exactly like a deterministic one. `tools/package-order.py` (`make package-order`, `inventory/package_order.csv`, `--check` in `make ci`) runs `tools/uscript-package.py` three ways over the same eighteen packages — Python hash seed 0, seed 31337, and a copy of the class tree whose files were **created** in reverse listing order — and compares the bytes of every package each run writes: **18 of 18 identical across all three runs**, 0 differ, with 12,472 `Function` payloads and 2,319 class texts written each time. The writer's tables, payload order and name indices are therefore a function of its input, not of the order it is read in; what stays with a real `ucc` is which order *it* would have chosen, which no run on this disc answers.

**There is no clock in the format to control.** A UE2 package header is 44 bytes of ten fields — tag, version,
licensee, flags, and the name/export/import counts with their offsets (`tools/ue2pkg.py`) — and none of them is a
time or a date; a payload carries its script, not a build stamp. That retires the "timestamps" half of what this
section used to leave to a compiler. What a real `ucc` still owns is **order**: the sequence in which names and
exports enter their tables, which becomes the tables' byte order, and no run on this disc can measure what another
compiler would have chosen. So 6.3's residue is one field of behaviour, not a package-format unknown.

Stage 2 covers every container kind rather than the game packages alone: 18 `.u`, the nine `.sgs` checkpoints and
the 73 `.unr` maps all reassemble byte for byte through the same writer (`make pkg-rebuild-all`). The checkpoints
only joined it once the save package's export entry was read — an export whose serial size is 0 writes no serial
offset, which is 316 of the 1,776 save exports and a byte lost at each of them (`docs/formats/sgs-checkpoint.md`).

## The shader compiles are part of the rebuild

The image carries 63 shader programs as assembly source — 19 `vs.1.1`, 3 `xvs.1.1`, 10 `ps.1.1`,
12 `xps.1.1`, 19 `ps.1.4` — plus
`#pragma screenspace`, one `#include` and two `#define`, and the SDK's own `// Xbox Shader Assembler %s`
banner (`docs/NATIVE_NOTES.md`, "The shader toolchain"). They are not in any package: the title compiles them
at runtime through `PreProcessor` → `d3dxasm_parse` → `XGRAPHICS::D3DTokensToUCode` → the
`VS_GRAPH_OPTIMIZER::Instruction` graph pass, and **every one of the 63 is referenced** — 59 from per-program
wrappers that call `ShaderCompileVertex` or `ShaderCompilePixel`, 4 from one function's `mov` immediates
(`inventory/shader_programs.csv`). The compile is **not** in the boot window: 1,200 EIP samples across the first
102 s, with rendering active, hit neither dispatcher nor `_XGAssembleShader` (`docs/NATIVE_NOTES.md`, "Runtime
sampling"). It is a map-load cost, and that is where a rebuild must reproduce it — **seven programs, and the same seven on
each of three missions sampled** (`M00`, `M04B`, `M12F`, counted at the assembler), not all 63, and not a different
set per map.

That makes shaders the one part of the script/toolchain surface a rebuild cannot skip by reusing shipped
assets: either the compile path is reproduced, or the microcode for the programs a map actually selects is produced once and
shipped in their place. `tools/build.sh` does neither today, and the difference is invisible in a script-only
check — the packages would verify and the first draw would fail.

## Where files go: the game's own deploy scripts (2026-11-19)

`System/` carries four `.bat` files that are not game data but the **build's deploy step**: `copybuild.bat` (69 lines),
`copycontent.bat` (21), `copyini.bat` (27) and `copyscript.bat` (5). They drive the Xbox SDK's `xbmkdir`/`xbcp`/`xbdel`
against `xe:\\stargate\\`, so they state the shipped layout exactly — which is what a rebuilt tree has to match.

**The tree.**

| path under `xe:\stargate\` | what lands there |
|---|---|
| `Animations/`, `Maps/`, `StaticMeshes/`, `Sounds/`, `Textures/`, `Resources/`, `Speech/` | whole directories, copied recursively |
| `Music/` | `*.wma` **and** `*.wav`, copied as two separate patterns |
| root | `default.xbe`, `xbox.bin`, `splash.raw` |
| `System/` | `*.u`, `*.int`, `Default.ini`, `DefUser.ini`, `uw.ini`, `Stats.ini`, `Packages.md5` |
| `System/tweak/` | `misc/`, `pawns/`, `vehicles/`, `weapons/`, `surfaces/`, `mp/` |
| `System/LIPSincData/` | the `.lad`/`.dat`/`.map` set, copied recursively |

**Three details that matter and are easy to miss.**

1. **`Packages.md5` is part of the build, not a side file.** `copybuild.bat` and `copyscript.bat` both copy it into
   `System/`, next to the packages it describes — so the integrity manifest ships with the game and a rebuilt package
   must be reflected there or the shipped tree is internally inconsistent.
2. **The deploy deletes stale config first.** `xbdel` removes `UnrealEngine2.ini`, `Uw.ini`, `user.ini` and `Stats.ini`
   from `System/` *before* copying `Default.ini`, `DefUser.ini`, `uw.ini` and `Stats.ini` — i.e. per-user configs are
   expected to exist at run time and are deliberately not shipped, only the defaults.
3. **`Music` ships two formats.** The scripts copy `*.wma` and `*.wav` as separate lines rather than one wildcard, so the
   directory legitimately holds both; a rebuild that assumes one format will silently drop half the music.

**What this changes for the rebuild.** PLAN 6/7's placement question has an answer that does not need guessing: a rebuilt
`.u` goes in `System/` beside `Packages.md5`, `default.xbe` and `xbox.bin` stay at the root, `splash.raw` stays at the root,
and the content directories keep their names and case. `copyscript.bat` exists precisely because the script half is the
part that gets rebuilt repeatedly — it copies only `*.u`, `*.int`, `xbox.bin` and `Packages.md5`, which is the minimum a
script-only rebuild has to replace.

**Limits.** These are the *build's* scripts, so they describe what the developers deployed to a dev kit (`xe:`) rather
than the retail disc image; the retail layout is the same shape but the scripts do not prove the disc used it verbatim.
Nothing here says what `xbox.bin` is (it is copied, never produced, by these files).

## `Packages.md5` is a package, and the game reads it as a wide string (2026-11-19)

The shipping layout above says a rebuilt package "must be reflected" in `System/Packages.md5`. That claim is now measured,
and the file is not what its name suggests.

**It is a UE2 package.** `System/Packages.md5` begins `C1 83 2A 9E` — the package magic — and is 20,111 bytes holding
**`PackageCheckInfo0` … `PackageCheckInfo167`**: 168 entries, each carrying **two** md5 strings (168 uppercase, 168
lowercase), plus the class names `Core`, `Engine` and `Package`. It is not a text manifest and cannot be edited by
appending a line.

**The engine does open it — as UTF-16, and the references are in code.** `"Packages.md5"` occurs **twice in `default.xbe`
encoded as UTF-16LE and zero times as ASCII**, and `"Packages"` occurs eight times wide against zero narrow. The wider of
the two occurrences is at `0x00504470` and carries **nine references** from code; the second, at `0x005086d6`, has none.
So an ASCII-only scan reports the file as unreferenced — the conclusion this page first drew before checking the wide
encoding — while the truth is nine call sites. The integrity check is real, and it covers **168** packages, far more than
the 18 `.u` files.

**Reference counts need the runtime to settle them.** `splash.raw` is also named twice as UTF-16LE (`0x004c8656`,
`0x004d1326`) and has **zero** direct xrefs from either — and this page first concluded from that count that the game never
opens it, calling it launcher material. A breakpoint on `_CreateFileA@28` shows the opposite: `d:\splash.raw` is opened
**three times at boot**, plus once as `z:\splash.raw`, in the first seconds before anything else. It is a 640×480×3 raw
image (921,600 bytes) that the build itself puts on screen, and the zero count meant the name is composed or reached
through a table, not that it is unused.

**Consequences for a rebuild.**

1. **Refreshing an entry means regenerating a package**, not editing text: the manifest is loaded by the engine's package
   machinery, so it has to stay a well-formed package. PLAN 3.6's package writer is the tool that can produce it.
2. **Two hashes per entry, and the target is not a visible string.** No package filename appears anywhere in the manifest —
   only the class names — so the entries are keyed some other way (name-table index or order), and mapping entry → file is
   not something this reading established.
3. **A rebuilt tree that leaves `Packages.md5` stale is detectable at run time**, because the game verifies 168 packages,
   not just the scripts.

**Limits.** The mapping from `PackageCheckInfoN` to a package file is unidentified; the meaning of the upper/lower hash pair
is not established (candidate: the manifest's own hash beside the package's, which would explain the pairing); and which
168 packages are covered is not enumerated.

## Where a rebuilt package has to live (2026-11-19)

The engine does not open `StargateGame.u` by name; it opens a *package name* and tries eight locations in a fixed order,
declared in `Default.ini`'s `[Core.System]` block and confirmed at run time by a breakpoint on `_CreateFileA@28`:

```
Paths=..\System\*.u          Paths=..\Sounds\*.uax
Paths=..\Maps\*.unr          Paths=..\Music\*.umx
Paths=..\TestMaps\*.unr      Paths=..\StaticMeshes\*.usx
Paths=..\Textures\*.utx      Paths=..\Animations\*.ukx
```

Three consequences for a rebuild, and they are requirements rather than observations:

1. **A rebuilt script package goes in `System/` as `<name>.u`.** That is the first probe, so it wins; a file placed in any
   other probed directory would be found only if `System/` has no match.
2. **`TestMaps` can be dropped from the config.** The retail disc has no such directory and every package load still probes
   it, which is developer I/O left in the shipped build. Removing that `Paths=` line changes nothing a player sees.
3. **A map is not addressed separately.** `Maps\<name>.unr` is one line of the same search, so a rebuilt level loads by
   being present under that name in `Maps/` — there is no second registry to update.

**Limits.** The order is measured for the engine packages this trace reached; a package name that resolves in an earlier
directory would hide the later ones, and nothing here exercised that case. Which of the eight probes the engine *stops* at
is likewise not established — the trace shows it asking all eight for a name that only exists in `System/`.

## The boot chain: `Default.ini` is read, `UW.ini` is not, and the missing map is named anyway (2026-11-19)

`System/UW.ini` (745 lines) is the game's own engine configuration; `Default.ini` (430) is the SDK default and repeats the
same four keys, so the values below hold whether the shipped tree reads one or the other.

| section | key | value |
|---|---|---|
| `[URL]` | `Map` | **`Index.unr`** |
| `[URL]` | `LocalMap` | `Entry.unr` |
| `[URL]` | `MapExt` | `unr` |
| `[Engine.Engine]` | `Console` | `Engine.Console` |
| `[Engine.Engine]` | `GameEngine` | `Engine.GameEngine` |
| `[Engine.Engine]` | `DefaultGame` | **`StargateGame.StoryModeGame`** |
| `[Engine.GameEngine]` | `ServerPackages` | `GamePlay`, `StargateEffects`, `StargateGame` |
| `[Engine.GameEngine]` | `ServerActors` | `IpDrv.MasterServerUplink` |

**The discrepancy worth knowing about.** `Maps/` holds 73 `.unr` files and **none of them is `Index.unr`**; `Entry.unr` is
there (337,241 bytes). Neither name appears in `default.xbe` — both occur only in `UW.ini` and `UnrealEngine2.ini` — so the
startup map is config data, and the config names a map the shipped tree does not contain. Either the front end is reached
through `LocalMap` (or a launch-time URL), or this default is stale relative to what the retail disc boots; the config
alone cannot say which.

**`ServerPackages` is a dependency list.** `GamePlay`, `StargateEffects` and `StargateGame` are the packages the engine
loads for a server-side game, so they are the ones a rebuild must keep loadable even when it replaces script content — a
useful short list to test against instead of "all 18 `.u` files".

**What would settle the boot question.** The engine's own startup path reads `[URL] Map` before any `LoadMap`, so a
breakpoint on the map-name reader with the config value in hand shows whether `Index.unr` is consumed or skipped — the
same instrument `docs/XEMU.md` documents for the mission harness, pointed one step earlier in the boot.

**Limits.** These are config values, not behaviour: the keys are read, but which one wins at startup is exactly the open
part. `Entry.unr`'s role (front end, intro, or a fallback) is not established here either.

### What is resident twelve seconds in

A RAM dump taken **12 s after boot** (`drive.py --step=watch=`, `tools/xemu/ramscan.py` over the 128 MB image) settles
which of these names the running build actually carries. Counting terminated UTF-16 strings:

| text | copies in RAM at t = 12 s |
|---|---|
| `Index.unr` | **3** |
| `Entry.unr` | **3** |
| `StoryModeGame` | **3** |
| `Default.ini` | **3** |
| `Packages.md5` | **2** |
| `UW.ini` | **none** |

Three readings, in order of strength:

1. **The config values are consumed, not ignored.** `Map=Index.unr`, `LocalMap=Entry.unr` and
   `DefaultGame=StoryModeGame` are all resident three times over, so the engine has parsed those keys and is holding the
   values. The map it names is absent from the disc, and the build still reaches the menu — so the failure is handled
   rather than fatal.
2. **The name that is resident is `Default.ini`, and `UW.ini` does not appear at all.** That answers the question this
   page opened with: the ini the engine reads at boot is `Default.ini`, the standard UE2 file, and `UW.ini` — the one the
   deploy scripts copy into `System/` — is not present in memory. It is the player-facing config the build does not read
   when no user copy exists, not the boot configuration the engine loads.
3. **The package manifest is already open.** `Packages.md5` is resident twice at 12 s, which is consistent with the nine
   code references to it and with the check running early.

**Limits.** Presence is not proof of an open: a filename can be resident without ever having been passed to the file
system, so "`Default.ini` was read" rests on the value strings being parsed alongside it rather than on a traced open.
The reader of `Index.unr` was **not** caught — the watchpoint armed on one of the three copies and saw no read in twenty
seconds, and the read may well have happened before the dump. Tracing the open itself is the instrument that would close
both gaps; nothing here did that.

## Bake or reproduce: the two costs, with the numbers in hand

The requirement is settled — a mission compiles seven of the 63 programs, through a 50-class assembler-and-optimiser
suite (`docs/NATIVE_NOTES.md`, "How many of the 60 programs a map compiles" and "Inside the assembler"). What is not
settled is which side a rebuilt build takes, and the two sides are not close in size:

| | bake the microcode | reproduce the compile path |
|---|---|---|
| what it takes | one instrumented campaign run (`missions.sh --all` with the `_XGAssembleShader` breakpoint) to get the union of programs any mission compiles, then a table of program → microcode | reimplementing `PreProcessor`, the yacc grammar in `CD3DXAssembler`, the encoder, `DeadCodeStripper`, `Renamer`, `Swizzle`, `InstructionGraph`'s scheduler and temp allocator, `PixelShaderAssembler`, `TLEngineSim` |
| size | N programs × a few hundred bytes of microcode | **50 classes, 464 methods, 84,387 bytes** of assembler and optimiser |
| pass criterion | the blobs equal what the original driver received | byte-identical microcode from a re-implementation |
| main risk | a mission outside the measured set needs a program the table lacks — mitigated by logging an unknown program at runtime instead of failing | any policy difference (scheduling order, renaming choice, swizzle preference) changes the output, and the pass criterion is exact |
| unblocked after | the union run, which is one automated campaign | a faithful backend, which is the largest single item in Phase 6 |

**The recommendation this measurement supports is bake-first.** The set a mission needs is small and enumerable,
the alternative is a compiler backend whose output must match byte for byte, and nothing in `PLAN.md` requires the
rebuilt build to compile shaders the original did not ship — which is the only case that would demand the
reimplementation. Reproducing the path remains the right answer if that requirement ever appears, and the interior
mapping above is what that work would start from.

This is a project decision rather than a technical one, so it belongs here as a costed pair rather than as a
unilateral choice: the next session should run the union measurement, and the decision is James's once N is known.

## What the script does not do

* **It never writes into the repository.** Everything lands under `build/` (git-ignored) or `$WORK`.
* **It does not touch the dump.** Stages read the dump, never modify it; `docs/LEGAL.md` and `AGENTS.md` apply.
* **It is not a packaging tool.** `--dry-run` still runs stages 1-4, because they are cheap and they are the ones
  a change is likely to break, and it reports stages 5-6 as a dry run rather than walking the corpus. No external
  compiler is consulted: a stock UE2 `ucc` cannot read a 130/4 package (`docs/COMPILER.md`), and the header no
  longer prints a `$UCC` it does not use.

## Reproducing each claim

```
make rebuild              # == tools/build.sh --dry-run with SG1_DUMP
python3 tools/pkg-write.py SYSTEM_DIR --relay    # stage 1 alone
make pkg-rebuild          # stage 2 alone, on the 18 game packages
make pkg-rebuild-all      # stage 2 over every container kind: .u, .sgs checkpoints and .unr maps
make extract-script       # stage 3 alone
make defaults-tree        # stage 4 alone
```

### A declaration's `enum` drops with its `Enum` export (measured 2026-12-16)

`tools/uscript-package.py --drop PACKAGE/CLASS.enum:NAME` removes a standalone `enum` declaration from the
class text and its `Enum` export from the class's member chain, renumbering the records after it like a `var`
drop (`IpDrv/MasterServerUplink.enum:EServerToMaster`: `IpDrv.u` 83,120 -> 82,932 bytes, exports 534 -> 533,
17 identical + 1 expected edit through `tools/build.sh --target hybrid --emit`). Nothing boots.



### An `enum` and a `delegate` declaration are added back (measured 2026-12-16)

`tools/uscript-package.py --add PACKAGE/CLASS.enum:NAME=FILE` writes a standalone `enum` declaration's `Enum`
export and payload beside its text block, and `--add PACKAGE/CLASS.delegate:NAME=FILE` writes a bodyless
`delegate` declaration's `Function` (with its parameter/return records) and `__<Name>__Delegate`
`DelegateProperty` holder, each linked into the class's member chain by declaration position. Both are the
inverse of the `--drop ...enum:`/`--drop ...delegate:` cuts and round-trip byte for byte; through `tools/build.sh
--target hybrid --emit --add` (17 identical + 1 expected edit) `IpDrv/MasterServerUplink.enum:EProbe` gives
`IpDrv.u` 83,120 -> 83,211 bytes and `GUI/GUIComponent.delegate:OnProbe` gives `GUI.u` 658,290 -> 658,498 bytes.
**Updated 2026-12-16:** an inline `enum` `var`, a body-bearing `delegate` and a replicated `var` are added
back in the subsections below, and an inline `struct` `var` is added back in the subsection at the end;
a struct's member set compiles since the end of this page, and a middle name-table removal and a changed
replication condition compile since 2026-12-17 (`prune_names`, `docs/UNKNOWNS.md` U77); nothing boots.


### An inline `enum` `var`, a body-bearing `delegate` and a replicated `var` are added back (measured 2026-12-16)

`--add PACKAGE/CLASS.var:NAME=FILE` writes an inline-enum `var` and its `Enum` export (`--roundtrip` closes
byte for byte on `Engine/LevelInfo.var:LevelAction`); `--add PACKAGE/CLASS.delegate:NAME=FILE` writes a
body-bearing delegate with the emitter's body, `FunctionFlags` `0x120002` and the first body token as its pair
(`Engine/PlayerController.delegate:DialogStreamFinishDelegate`, `GUI/GUIComponent.delegate:OnKeyType` and
`GetHoverControl` round-trip byte for byte); and a replicated `var` added back restores the exact
`replication { }`/`persistent` name slice its drop cut (`Engine/Actor.var:LightType` 3,090,635 -> 3,090,320 ->
3,090,635). Through `tools/build.sh --target hybrid --emit --add Engine/LevelInfo.var:LevelProbe=decl` (every
stage PASS, manifest 17 identical + 1 expected edit) `Engine.u` is 3,090,635 -> **3,090,814** bytes, sha
`9a54334485024c7d...`. An inline `struct` `var` is added back in the subsection at the end; a struct's member
set and a default tag on an added `var` stay refused (a changed replication condition compiles since
2026-12-17, subsection at the end, and a middle name-table removal since the same day -- `prune_names`,
`docs/UNKNOWNS.md` U77); nothing boots.


### An inline `struct` `var` adds back, and a `StructProperty` type word is its closure (measured 2026-12-16)

`--add PACKAGE/CLASS.var:NAME=FILE` writes an inline `struct` declaration's `Struct` export, its member
records and the `var` record that references it; `--roundtrip` closes byte for byte on
`IpDrv/ClientBeaconReceiver.var:Beacons` (83,120 -> 82,845 -> 83,120) and `Engine/TestInfo.var:ST`
(3,090,635 -> 3,090,353 -> 3,090,635), and a probe add through `tools/build.sh --target hybrid --emit`
passes every stage with manifest **17 identical + 1 expected edit** (`UWindow.u` 652,275 -> **652,506**).
The `StructProperty` type word is a measured rule (`make struct-type-words`,
`inventory/struct_type_words.csv`, **1,006 of 1,006**): `0x400000` iff the struct's closure declares a
`string` or an `array<...>`; the writer reads the same `struct_type_word` for a struct-typed `var`/member, a
struct type change and an `array<X>` element, so `--add IpDrv/MasterServerClient.var:QueryProbe=decl_arrayquery.uc`
(`var(Query) array<QueryData> QueryProbe;`) builds every stage PASS (`IpDrv.u` 83,120 -> **83,239**, exports
534 -> **536**). Nothing boots.


### Every scalar type change and a scalar <-> `array<>` change compile (measured 2026-12-16)

`tools/uscript-vars.py`'s `simple_type_text` / `type_edit` / `scalar_array_edit` and
`tools/uscript-package.py`'s `rewrite_record_type` cover every scalar type change (primitive, named,
`pointer`, any mix), an `array<X>` element type change and a scalar <-> `array<X>` change on a class `var`
and a struct member; a scalar -> array appends the element's `Inner` record and an array -> scalar cuts it
through the middle-drop renumber. Measured through `tools/build.sh --target hybrid --emit --edit` (every
stage PASS, manifest **17 identical + 1 expected edit**, nothing boots): `IpDrv/ServerQueryClient`
`bLANQuery` bool -> `array<bool>` 83,120 -> **83,157** (exports 534 -> 535); `IpDrv/TcpLink` `SendFIFO`
`array<byte>` -> `byte` 83,120 -> **83,083** (exports 534 -> 533); `IpDrv/MasterServerLink` `LinkPtr`
`pointer` -> `int` 83,120 -> **83,116**; `IpDrv/MasterServerUplink` `MatchID` `int` -> `TcpLink` 83,120 ->
**83,126**; struct member changes in `IpDrv/MasterServerClient` (`Key` string -> `array<string>` 83,120 ->
**83,157**, `Value` string -> `EQueryType` 83,120 -> **83,126**) and `UWindow/UWindowBase` (`HTMLStyle`
`bCenter` bool -> `Texture` 652,275 -> **652,279**); `Editor/BrushBuilder` `VertexIndices` `array<int>` ->
`int` 457,514 -> **457,477** (exports 384 -> 383). A delegate-type change, a class declaration modifier word
(`ClassFlags`) and a struct member whose type is a nested inline struct or a delegate compile since
2026-12-17 (`docs/COMPILE.md`); a struct's member set and a `var` added with a default edit compile since the
end of this page; nothing boots.



## Change-loop additions at the end of 2026-12-16

Three gaps close in the change loop (`docs/COMPILE.md` carries the measurements): a `var` added with
`--add ...var:NAME` writes its default tag when the run also passes `--default-edit` for it (the defaults
compiler types the property from the merged tree and assigns its name a pending index, the writer checking its
own append landed there); a `struct` declaration's member set compiles (a member record appended and linked at
its declaration position, or relinked and cut through the middle-drop renumber; named and inline structs);
and several signature-record removal cuts compile in one package (`book["cuts"]`, each pass renumbering the
table as it stands). Nothing boots.


### Added defaults across a package and edits beside a cut (measured 2026-12-16)

Two classes' added `var`s with defaults now take successive pending name indices (the counter spans the
package, and `append_pending_names` places the writer's appends at the recorded slots): `UWindow.u` 652,275 ->
**652,422** bytes with `ProbeText,1388` and `ProbeTwo,1389`. Non-scalar defaults compile for an added `var`
(`string`, `bool`, `float`, `Vector`, `Range`, `name`, object `None`, `class'...'`, enum: 652,275 -> 652,362 /
652,419 / 652,590 on `UWindow`, 3,031,678 -> 3,031,766 / 3,031,760 on `StargateGame`). A struct member removal
(`MasterServerClient.QueryData.Value`) and a signature cut (`BufferedTCPLink.GotMatch(int MatchData)` ->
`GotMatch()`, call sites updated) now compile in one package: `IpDrv.u` 83,120 -> **82,998** bytes, 4 payloads
resized, and an edited body is skipped by `verify_ref_identity` (`body_edited_funcs`) while unchanged bodies
still compare. Every run: every stage PASS, manifest 17 identical + 1 expected edit, nothing boots. A cut
beside `--drop`/`--add` composes since 2026-12-17 (`docs/COMPILE.md`).


### A new `name` default, an array default and an inline-enum member compile (measured 2026-12-17)

Three defaults/member boundaries closed in the change loop (`docs/COMPILE.md` carries the measurements). A
`name` default whose value the name table lacks takes a pending index beside the added property's name
(`ProbeNewName,1388` / `ProbeFreshName,1389`; `UWindow.u` 652,275 -> **652,371**, stream 9 -> 14 bytes). An
array element line for a new array property inserts `PROPERTY(0)=VALUE` at declaration rank
(`IpDrv/MasterServerUplink.var:ProbeArr` + `ProbeArr(0)=3`: 83,120 -> **83,229**, exports 534 -> 536, stream
211 -> 220). A struct member's inline `enum` is exported with the member and cut with it: adding
`var() enum EProbeMode { PM_A, PM_B } ProbeMode;` to `IpDrv/MasterServerClient`'s `QueryData` gives 83,120 ->
**83,281** (exports 534 -> 536, names 445 -> 449, chain `Key -> Value -> QueryType -> EProbeMode -> ProbeMode
-> 0`), while removing `Scale`'s `SheerAxis` member from `Core/Object` gives `Core.u` 79,165 -> **78,957**
(exports 906 -> 904, chain `Scale -> SheerRate -> 0`). Every run: every stage PASS, manifest 17 identical + 1
expected edit, nothing boots. An inline `struct` member compiles since 2026-12-17 (subsection at the end).

### A standalone `struct` declaration drops and adds with its member records (measured 2026-12-17)

`tools/uscript-package.py --drop PACKAGE/CLASS.struct:NAME` cuts the class text's `struct NAME { ... };`
declaration (`drop_struct_declaration`) and removes its `Struct` export plus the outer cascade of member
records (`array` `Inner` and inline enums included), relinking and renumbering like the `enum` drop; a record
that still names the struct keeps it, refused by name. `--add PACKAGE/CLASS.struct:NAME=FILE` writes the
declaration into the class text and builds the `Struct` export and member records through `add_struct_export`,
linked into the class chain by declaration position. Through `tools/build.sh --target hybrid --emit` (every
stage PASS, 17 identical + 1 expected edit) `--drop Core/Object.struct:ObjectArray` gives `Core.u` 79,165 ->
**79,009** bytes (exports 906 -> 903, cascade 2 records) and `--add Core/Object.struct:ProbeStruct=FILE` gives
79,165 -> **79,342** bytes (exports 906 -> 909, names 472 -> 473); `--roundtrip` closes byte for byte on
`BoundingVolume` (`extends Box`) 79,165 -> 79,029 -> 79,165 and `ObjectArray` 79,165 -> 79,009 -> 79,165.
Nothing boots; an inline-`struct` member stays refused and a struct another record names stays refused.


### A cut beside `--drop`/`--add`, two drops and missing import rows compile (measured 2026-12-17)

`tools/uscript-package.py`: `note_drop_cascade` maps a drop's cascade into shipped numbering through
`book["cur_to_shipped"]` and the drop loop rebuilds `kinds`/`names` per spec, so a signature cut composes with
`--drop`/`--add` and two drops compile in one package (`IpDrv` 83,120 -> 82,957 with `GotMatch` cut + `SendFIFO`
dropped, -> 83,111 with `--add ProbeCut` beside the cut, -> 82,841 for the two drops). `ensure_import`/`record_class`
append an import row at the table's end when the package lacks it: `UWindow` `--add ...var:ProbeArrWin` (`array<int>`)
gives 652,275 -> 652,412 (imports 97 -> 98 `ArrayProperty`), and `--add ...var:ProbeRange` (`Range`) with
`--default-edit ...ProbeRange=(Min=1.0,Max=2.0)` gives 652,275 -> 652,389 (import -98 `Range` Struct Core outer -9
`Object`, names -> 1,390, struct defaults block compiled). Every run: every stage PASS, manifest 17 identical + 1
expected edit, nothing boots.


### A changed replication condition compiles into the class `Script` (measured 2026-12-17)

`tools/uscript-emit.py` writes `inventory/class_script_emit.csv` (63 classes, 156 conditions, 62 identical,
1 unlocated) and `tools/uscript-package.py` splices it: `--edit StargateGame/GameObject` (`Role ==
ROLE_Authority` -> `Role != ROLE_Authority`) gives `StargateGame.u` 3,031,678 -> 3,031,678 with the Script's
first token `9a` -> `9b`; `--edit Engine/Actor` (condition 4 gains `&& bNetDirty`) gives `Engine.u` 3,090,635
-> 3,090,657, declared script size 1,652 -> 1,663, 49 `0x20` property fields and `DemoPlaySound`'s
`RepOffset` shifted by +11. Every stage PASS, manifest 17 identical + 1 expected edit; nothing boots.


### A struct member's inline `struct` compiles with the member (measured 2026-12-17)

`--edit IpDrv/MasterServerClient` adding `var() struct ProbeInner { var int A; var() float B; } ProbeField;`
inside struct `QueryData` gives `IpDrv.u` 83,120 -> 83,370 (exports 534 -> 538, names 445 -> 448, the
`Struct` export `ProbeInner` with its members `A`/`B`, the member's `StructProperty` reference 535); removing
it from that written package gives 83,162 with the exports back at 534 and the chain restored. Every stage
PASS, manifest 17 identical + 1 expected edit; nothing boots.

The class record's closing group is written too (measured 2026-12-17): `config(NAME)` is the record's
`ConfigName` name index and `hidecategories(...)`/`showcategories(...)` its categories list (the chain rule
`class_categories`, 984 of 984 located records; `ConfigName` 164 of 164), rewritten in place by
`apply_class_group_edits` from `inventory/class_group_rule.csv`; a class whose group does not parse refuses
those edits by name (`docs/COMPILE.md`). A raw latin-1 `--edit` file reads through `tree_texts`' fallback.


### A class `config(...)` word is added or removed, and the closing group is located on 1,657 classes (measured 2026-12-17)

The change loop's class group edits now cover 1,657 of 2,319 classes (984 tail-run + 673 located by the
declaration rule) and follow `class_config_expected` (the nearest `config(NAME)` in the class chain, else
`System`), so adding or removing a `config(...)` word compiles: `Engine/Player` -`config(User)` gives
`Engine.u` 3,090,635 -> 3,090,619, and declaration-rule rows `Engine/PlayerInput` `config(User)` ->
`config(System)` 3,090,636 and `Engine/LevelInfo` +`config(ProbeCfg)` 3,090,670 (names 10,406 -> 10,407),
every stage PASS, manifest 17 identical + 1 expected edit, nothing boots. `safereplace`/`instanced` are
inherited `ClassFlags` words (`Engine.Texture` 12-class subtree, `GUI.GUI` 236-class subtree; mask
0xCE07F5B); **Updated 2026-12-17:** the cascade is written and `GUI.GUI` -`instanced` rewrites 235 descendants
across `GUI` and `StargateMenus`; `extends`, `dependsOn`, `within`, the closing-group cascade and a
class rename compile too (`docs/COMPILE.md`; the section at the end of this page).


## Several edits in one run, and the cascade written (measured 2026-12-17)

The cross-package work of 2026-12-17 landed: `--flag-cascade-plan` / `--group-cascade` / `--super-edits`
(`tools/uscript-package.py`, driven by `tools/build.sh`) plan and write an inherited class-modifier word's
move across packages (`Engine/Texture` -`safereplace`: `Engine.u` 3,090,635 -> 3,090,621, `Fire.u` 15,474
-> 15,474 with 7 descendants moved; `GUI.GUI` -`instanced`: 235 descendants in `GUI` and `StargateMenus`),
an `extends` / `dependsOn` / `within` / `config(...)` / category edit with its closing-group cascade, and a
class declaration's rename with the name-table tail pop; `docs/COMPILE.md` carries the measurements.

That plan call had a list bug: `tools/build.sh` passed every `--edit` spec to one `--flag-cascade-plan`
although the option is `action="append"`, so a run with two `--edit` flags died at the plan step with
`unrecognized arguments` before the first stage. It now passes one `--flag-cascade-plan` per `--edit`, and
nine multi-edit builds pass every stage, naming only the touched packages as expected diffs:

| run of several edits (`--target hybrid --emit`) | identical + expected | built |
|---|---:|---|
| two `--edit` in two packages (`MainMenu`, `MasterServerClient` `QueryData` member) | 16 + 2 | `StargateMenus.u` 285,886 (`be637e55`), `IpDrv.u` 83,186 |
| `Engine/Texture` -`safereplace` (cascade `Engine Fire`) + `MainMenu` | 15 + 3 | `Engine.u` 3,090,621, `Fire.u` 15,474, `StargateMenus.u` 285,886 |
| two `--edit` in one package (`MainMenu` + `ChapterList`) | 17 + 1 | `StargateMenus.u` 285,887 |
| `--edit` + `--drop` across packages (`MainMenu` + `Engine/Pawn.var:HitFxTicker`) | 16 + 2 | `Engine.u` 3,090,554, `StargateMenus.u` 285,886 |
| two `--add` (`MasterServerUplink.var:ProbeA`, `ChapterList.var:ProbeB`) | 16 + 2 | `IpDrv.u` 83,179 (`c6a20c51`), `StargateMenus.u` 285,942 |
| two `--add` in one package (`MasterServerUplink.var:ProbeA`, `ServerQueryClient.var:ProbeB`) | 17 + 1 | `IpDrv.u` 83,238 |
| two `--drop` in two packages (`MasterServerUplink.enum:EServerToMaster`, `SinglePlayerNewGame.DoNo`) | 16 + 2 | `IpDrv.u` 82,932, `StargateMenus.u` 285,782 |
| `--add` + `--drop` (`MasterServerUplink.var:ProbeA` + `SinglePlayerNewGame.DoNo`) | 16 + 2 | `IpDrv.u` 83,179 (`c6a20c51`), `StargateMenus.u` 285,782 |
| `--edit` + `--default-edit` across packages (`MainMenu` + `MasterServerUplink.MSUPropText`) | 16 + 2 | `StargateMenus.u` 285,886, `IpDrv.u` 83,122 (`6aad968f`) |

The same package written in different compositions has the same sha256: `MainMenu`'s `StargateMenus.u` is
`be637e55c4d3fda31eee9026555ef987b2dd46793b38ae2b659159e46850ad4f` in four runs (one-edit and three
compositions), and `MasterServerUplink.var:ProbeA`'s `IpDrv.u` is `c6a20c51...` in three. Nothing boots; a
middle removal from the name table compiles since the prune section, and a class rename cascades to
an importing package that names it in an import row (99 of 503 targets) or in a class text token (110 more
targets: the text rewrite plus the old name entry's prune; `docs/COMPILE.md`, `docs/UNKNOWNS.md` U77). An
owner package's own other class texts are rewritten too (an owner row, no importer needed:
`Editor/BrushBuilder` -> `BrushBuilderX`; `Fire/FractalTexture` -> `FractalTextureX` and back to the shipped
bytes), and a prune that would move a name index across a compact width keeps the entry instead of
refusing. Updated 2026-12-18: a double-quoted string literal is left alone (not a name-index site) and a
shared name index is split into class references (in place) and unrelated sites (append mode when the
importer text is silent) -- 430 of 503 targets writable, 73 refused for a shared index whose importer text
spells the old identifier (`Engine.Actor` among them; `docs/COMPILE.md`). **Updated later 2026-12-18:**
`_class_ref_marks` classifies the tokens in that text (types, extends/within, one-argument casts, class and
object literals, `X.default`/`X.static`) and rewrites only class references, so a shared entry appends even
when the importer's text spells it; an owner package may share its own old entry too. The census
(`inventory/rename_cascade_census.csv`, `make rename-cascade-census`) reads **503 of 503 targets writable
-- 428 inplace, 28 append, 47 mixed, 0 refused**; `Engine/Speech`, `Engine/AmbientSound` and the mixed
`Engine/SVehicle` build through the cascade (every stage PASS, manifest 16 identical + 2 expected, 3
expected on SVehicle). **Corrected 2026-12-18 (later):** the census now reads **503 targets, 473 writable (406 inplace, 26
append, 41 mixed), 30 refused `no-export`** -- those 30 name a `Class` the owner package exports none of
(`Core.ArrayProperty`, `Engine.Font` ...) and carry no declaration to rename -- and adds `old_index` /
`width_cross` (171 targets' old entry crosses a compact width, 124 of them with no other site naming it;
corrected below: owner_shared counts every owner name site, so 122 are shared and 49 clean);
`Engine/Actor` builds through the cascade (5 identical + 13 expected, every stage PASS) and so does the
width-kept `Fire/WetTexture` (`docs/COMPILE.md`). **Updated 2026-12-20:** the width-keep was a missing
class-group row in the prune and is now closed -- an unshared class name renames in place
(`Fire/WetTexture`: `Fire.u` 15,474 -> 15,476, names 173 -> 173, rename back the shipped bytes) and
`prune_names` re-encodes a narrowing compact index one byte shorter (`docs/COMPILE.md` closing section).


**2026-12-18 (later): three more rename cells build, and owner_shared counts every owner name site.**
`owner_shared` had counted only another export/import naming the old entry (52 targets); a built
`StargateGame/TransportRings` rename kept old index 342 for seven property-Category payload sites in the
owner package and appended `TransportRingsX` at 8,029 (names 8,029 -> 8,030), so the column now walks all of
`collect_name_sites` except the renamed class's own export name and Class-front value: **170 owner_shared
(118 flip 0 -> 1)**, and of 171 width-crossing targets 122 are shared and 49 clean. The census adds
`owner_decl` (473 writable `export`; 30 refused = 25 owner `Class` import row + 5 no declaration) and
`--check` ties it to `mode` with fixtures. A three-rename build (`Engine/MapList`, `Engine/PathNode`,
`StargateGame/TransportRings`) passes every stage, manifest 14 identical + 4 expected: `Engine.u` 3,090,635
-> 3,090,684, `StargateGame.u` 3,031,678 -> 3,031,705, `StargateVehicles.u` 498,874 -> 498,919,
`StargateContent.u` 1,743,988 -> 1,743,991; nothing boots (`docs/COMPILE.md`).


**2026-12-18 (later): all eleven rename cells build, and the 30 refused targets refuse through the planner.**
The four cells with no measured build (`0/0/append`, `0/0/mixed`, `0/1/append`, `0/1/inplace` of the
`(width_cross, owner_shared, mode)` census matrix printed by `tools/rename-cascade-census.py --check`) now
each carry one build (`GamePlay/Drowned`, `Stargateeffects/BloodHit`, `StargateMenus/InGameScoreboard`,
`GamePlay/TriggerLight`), every stage PASS, every other package of the 18 the source's own bytes (16 + 2,
14 + 4, 16 + 2, 16 + 2), each repeated with the same sha256s. The 30 `refused:no-export` targets all refuse
at `plan_class_edits` naming `no shipped class in inventory/class_decl_words.csv`. Nothing boots
(`docs/COMPILE.md`).

**2026-12-18 (later): the census is a planner admission, not a prediction.** `tools/rename-cascade-census.py
--plan-sweep` (`make rename-cascade-plan`, `inventory/rename_cascade_plan.csv`) runs the build's plan step
(`plan_class_edits` then `plan_rename_cascade`) over all 503 foreign class-import targets on a real declaration
edit: **473 of 473 writable admitted**, planned mode, importer count and owner-text count agreeing with the
census row for row (**503 of 503 `agree=1`**); the 30 `refused:no-export` all raise at `plan_class_edits` and
none of the 30 names is a `Class` export in any package. `--check` ties the artifact to the census; the planner
caches its per-package name-site walk and class texts. Nothing boots (`docs/COMPILE.md`).
