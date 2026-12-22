# `.sgs` — checkpoints are Unreal packages

**Container:** a UE2 package, same build as the game (`magic 0x9E2A83C1`, version `130`, licensee `4`,
package flag `0x1: AllowDownload`, one generation, zero GUID). UELib loads it with the `SG1_TA` build
profile and parses every object; `Sg1Tool save` does exactly that.

This is the important fact about the save format: a checkpoint is not an opaque blob and not a
`SaveGame` class record. It is a package whose **exports are the level's actors as they stood when the
checkpoint was taken**, each serialised with the engine's normal tagged-property stream. Consequences:

- the reader is the package reader we already have, so no `.sgs` parser has to be written;
- what a checkpoint means is a property-schema question (`inventory/sgs_schema.csv`);
- a rebuilt checkpoint is a rebuilt *package*, so the integrity check in PLAN 6.2 applies to saves too.

## Measured (all 9 shipped checkpoints)

| file | bytes | names | imports | exports | objects with tags | property tags |
|---|---|---|---|---|---|---|
| `C_M02A_Drillsite` | 44,927 | 1,072 | 93 | 210 | 166 | 2,130 |
| `C_M02A_Firstsymbol` | 42,291 | 987 | 93 | 208 | 164 | 1,983 |
| `C_M02B_Secondpositioningdevice` | 38,643 | 884 | 83 | 198 | 152 | 1,879 |
| `C_M02B_Secondsymbol` | 39,247 | 908 | 88 | 198 | 152 | 1,864 |
| `C_M02C_TeopalPyramid` | 47,410 | 1,082 | 99 | 212 | 180 | 2,386 |
| `C_M04a_VanatagePoint2` | 42,256 | 1,035 | 105 | 178 | 152 | 2,026 |
| `C_M04b_Ruins approach` | 30,965 | 877 | 88 | 114 | 98 | 1,238 |
| `C_M10B_EnteringtheDepot..` | 47,813 | 1,072 | 113 | 213 | 178 | 2,357 |
| `C_M12A_Mission 12 - Checkpoint 1` | 57,154 | 1,125 | 107 | 245 | 218 | 3,217 |
| **total** | **390,706** | — | — | 1,776 | 1,460 | **19,080** |

The byte column sums to **390,706**, which is what `inventory/extensions.csv` counts for `sgs`; the total row
read 391,106 until 2026-11-30, 400 bytes high, and the nine per-file rows were the ones that were right.

Zero objects failed to load, in all nine. `Sg1Tool save --path <file> --out <csv>` reproduces the
per-object rows; `tools/sgs-schema.py` reduces them to `inventory/sgs_schema.csv` (1,739 distinct
`class.property/type/size/index` tags, of which **415 appear in all nine** checkpoints).

## Layout

```
0x00  package summary (36 bytes: tag, version, licensee, flags, name/import/export counts + offsets)
0x24  GUID (16 bytes, zero) + generation count (1) + generation record
0x44  name table   -- n × (u8 length, ASCII bytes, u32 flags)
      import table -- one record per referenced class/package
      export table -- one record per object: seven fields, measured below
      object data  -- at each export's serial offset: the tagged-property stream
```

The two tables sit at the *end* of the file (the object data comes first, then imports, then exports), which
is the same order the game's `.u`/`.unr` packages use; only the header and the name table are at the front.

### The export entry, measured (all nine)

```
Class(index)  Super(index)  Outer(int32)  ObjectName(index)  Flags(u32)  SerialSize(index)  [SerialOffset(index)]
```

`Outer` and `Flags` are plain 32-bit words and everything else is a compact index, exactly as in the game's
own packages. The one save-specific rule is at the end: **an export whose serial size is 0 writes no serial
offset at all.** A checkpoint exports actors that hold no serialised data (class defaults, `Squad` markers,
state objects; an object the game did not mark for saving is written without data, see `docs/systems/CHECKPOINTS.md`), so this is not an edge case — 316 of the 1,776 exports across the nine files are zero-size.
Assuming an offset for each of them loses one byte, which desyncs the walk part-way through the table and runs
it off the end of the file; that is exactly what made the table look like an unknown 16.2-byte entry for a
whole session. Entry lengths are 13/14/16/17/18 bytes depending on the compact widths, and with the rule the
walk ends *exactly* at EOF in 9 of 9 files.

Three checks say the layout is right rather than merely plausible:

- **the walk ends at EOF**, with 210/208/198/198/212/178/114/213/245 entries (1,776 total);
- **every class resolves**: all 1,776 class indices name an import whose own class is `Class` or `State`
  (`-38` → `Carter`, `-31` → `Tealc`, `-65` → `LevelInfo`), so the first field is not a coincidence;
- **the payloads tile their region**: the `SerialSize`s sum to exactly `export_offset - first_payload_offset`
  in 9 of 9 files, so no export's data overlaps another's or leaves a hole.

Re-encoding the table from the parsed model reproduces the file's own bytes in all nine, and the rule costs
nothing elsewhere: the dump's other 407 packages (279,280 exports) encode identically with and without it. The
single file that answers differently, `M01A_sounds.uax`, has a 20-entry table that reads as 20 zero-size
entries under either rule and resolves 0 of 20 classes, so it is an unread table of its own and neither
fixed nor broken here.

Property tags are the engine's `FPropertyTag`: property name, type name, serialised size, array index,
bool value, then the value. The stream ends with the `None` name. That is why the schema can be listed
without understanding a single value.

### What an object reference is

An `ObjectProperty` value is a **compact index into the package's own object list** -- positive an export
(1-based), negative an import (`-1` is the first), zero `None` -- the same space the import and export tables
are addressed in, and never a name and never a four-byte index. Measured over all 7,272 object tags in the nine
files: 5,427 references resolve to an export of the same file, 106 to an import (all of them class-valued
properties such as `PawnClass` pointing at a `Class` import), 1,739 are zero, none is out of range, and every
value is one or two bytes (6,448 and 824) because the tables it addresses are at most 113 imports and 245
exports. The consequence for a load is that a checkpoint cannot name an object in a level that is not in the
file: the level's actors are found again by the export's *name*, which is the map's object name, and the
classes the level does not place are constructed. The census, with the map-name match per file, is
`docs/systems/CHECKPOINTS.md`, *How a checkpoint's references resolve*.

## What a checkpoint contains

Exports by class, all nine files (the actors that appear in every checkpoint are the persistent
infrastructure, not the mission-specific content):

| class | files | role |
|---|---|---|
| `Mover` | 9 | doors, lifts, the moving pieces of a level |
| `IntelligentSpawner` | 9 | enemy spawn control |
| `SVehicleTrigger`, `Trigger`, `TriggeredCondition` | 9 | volumes and the conditions attached to them |
| `BotSG`, `JaffaSerpentL`, `JaffaHorusL` | 9 | NPC instances |
| `InventoryAttachment`, `FragGrenade`, `FragGrenadeAmmo`, `AttachmentP90Weap`, `Binoculars` | 9 | the player's carried kit |
| `GameReplicationInfo`, `HealthRegenerator`, `FORMATION_4_Y` | 9 | level infrastructure |
| character pawn (`Oneill`, `Carter`, `Tealc`, `Jackson`) | per checkpoint | 37–38 tags: `Location`, `Physics`, `Inventory`, `Controller`, `PlayerReplicationInfo`, `KParams`, `InitialHealth`, `OwnerName`, … |

Tag types across the nine: `ObjectProperty` 7,272, `StructProperty` 5,889, `FloatProperty` 2,076,
`NameProperty` 1,512, `BoolProperty` 1,041, `IntProperty` 542, `StrProperty` 316, `ArrayProperty` 264,
`ByteProperty` 168.

What it does **not** contain is the profile: character choice, volumes and difficulty live in
[sgp-profile.md](sgp-profile.md). A checkpoint is level state; the profile is player state.

## Who reads and writes it

From the shipped classes and native declarations (not from guessing):

- `Engine.GameInfo.SavePackage` and `Engine.GameInfo.LoadSaveGame` are natives with no serialised
  index (`inventory/natives.csv`), i.e. engine-side implementations — the writer and reader are in the
  XBE, not in script.
- `StargateGame.AutosaveCheckpoint` is a `Trigger` subclass: walking into it is what takes a
  checkpoint.
- `StargateGame.ACTION_SaveGame` is a `ScriptedAction` (a Kismet/level-script action), and
  `StargateMenus.SaveGameMenu`, `SavedGameInfo`, `SavedGameList`, `OverwriteSavedGamePage`,
  `DeleteSavedGamePage` are the UI side.
- `Core.Object.MarkForSaveGame` is the per-object flag that decides whether an actor is written.

Which of those calls `SavePackage` in which order is script behaviour to be read from the
reconstructed sources (PLAN 3.10); the format itself is settled. See U5 in `docs/UNKNOWNS.md`.

## The two natives, measured (2026-11-09)

Both addresses come from the registration table (`inventory/native_targets.csv`, `docs/NATIVE_VM.md` *The
registration table*), so none of this needed a boot.

**The load half is whole.** `GameInfo.LoadSaveGame` is `0x00149370` (237 bytes). It decodes its one `string`
argument through the VM's step (`Stack.Code` at `+0xc`, `GNatives[b]`), then calls `0x00134d40` (2,472 bytes) — the
loader, which logs through one prefix of its own:

    [VL:LOADGAME]: Loading save game: %s            literal 0x00508f10, xref site 0x00134eb2
    [VL:LOADGAME]: Loading save game: FAILED because no viewports!
    [VL:LOADGAME]: LevelName: %s %d
    [VL:LOADGAME]: LoadGame [%s] Summary Names=%d Import=%d Export=%d

It answers 1 when the loader returns non-zero and 0 otherwise, and the `no viewports` branch calls `Disconnect` —
the shape of a load that is refused, not of one that is missing.

**The write half is a stub.** `GameInfo.SavePackage` is `0x00298bb0` (145 bytes) and its whole body is the same
argument decode: it builds the `FString` local, steps the parameter, and stores **0** into the result pointer. There
is no call, no log and no package writer in it, so `bool SavePackage(string)` answers *false* on every call. Its two
script callers are `GameProfile.StartNewMatch` and `GameProfile.ContinueSinglePlayerGame`
(`inventory/savegame_paths.csv`), and neither reads the return value, so that path fails silently.

**A writer exists, but not there.** The `[VL:SAVEGAME]` family is in the image:

    [VL:SAVEGAME]: Saving game to file: %s          literal 0x00509b50, xref site 0x00138c7b, in UGameEngine_SaveGame
    [VL:SAVEGAME]: SaveGame Summary Names=%d Import=%d Export=%d   literal 0x004df8e8, site 0x00070938

`UGameEngine_SaveGame` (2,278 bytes) is the save routine — the 2,278-byte counterpart of the loader's 2,472 — and it has no
direct call site in the image, because it is a **virtual**: the only dword in the whole image equal to its address is
slot 59 of the `GameEngine` vtable. The console command that reaches that slot is measured in *The console path*
below. The `SaveGame Summary` literal lives at `0x00070938`, inside `Core_UnObjBas`
(5,552 bytes), i.e. the exporter that prints those counts is the engine's own package serializer, which is what U5
asked.

**Consequence for the rebuild.** A checkpoint can be read — `LoadSaveGame` is complete and is what
`PlayerController.RestartCheckpoint` reaches through `ConsoleCommand("LoadSaveGame …")`. Writing is split: the
**stubbed** half is only the script-visible `GameInfo.SavePackage` that `GameProfile` calls, while the engine's own
writer behind the `SaveGame` console command is whole (`The console path`, below). So a rebuild does not have to
reimplement saving to keep the checkpoint key working; it has to keep — or re-point — the `SavePackage` native.
The nine `.sgs` files on the disc are still authoring output rather than something this build demonstrably writes.

## The console path, measured (2026-11-09)

**The console save commands are UnrealScript, and none of them is a native.** `CheckpointSave` and `QuickSave` are
live `exec function`s on `PlayerController` (`inventory/console_commands.csv`; `function_flags.csv` lists them
`Defined;Exec;Public`), so there is no registration-table record to look up — "one `native_targets.csv` lookup
each" was the wrong instrument. Their bodies, read from `Engine.u`'s `ScriptText` with
`tools/pkg-script-text.py`, are the dispatch, and every live one ends in a `ConsoleCommand` string:

    QuickSave              ConsoleCommand("SaveGame Q Quicksave")   after a Pawn / Health / NetMode guard
    CheckpointSave(desc)   ConsoleCommand("SaveGame C" @ desc)      same guard, and skips a repeated desc
    MapChangeAutoSave      ConsoleCommand("SaveGame A")
    MatineeAutoSave        ConsoleCommand("SaveGame M")

The kind of save is therefore the **second token, one letter**. `NewSaveGame`, which this table listed here with
`ConsoleCommand("SaveGame Manual Save")` and no kind, **is not a command in this build** (corrected 2026-11-18): it has
no `Function` record in `inventory/function_flags.csv` at all, and its only occurrence in `PlayerController`'s text is
inside a 3,700-byte commented-out revision of "Normal gameplay execs" that the package read now masks. The extracted
tree this table was first written from had it un-commented, and `docs/XEMU.md` carries the same correction for the
whole command surface. So the build has no argument-less save path: a save that names no kind is one this disc cannot
make.

**The handler is `FUN_00139d50` (4,829 bytes).** It walks a fixed command list with `FUN_00056dd0`, which takes a wide
literal and an `FString` by pointer, answers nonzero on a match and strips the token (an `FParse::Command`). The
literals, in the order the body tests them:

| literal | VA | what the body does with it |
|---|---|---|
| `SAVEGAME` | `0x00509854` | reads the second token `A` / `C` / `M` / `Q` into four booleans, then dispatches the writer |
| `DELETESAVEGAME` | `0x0050a56c` | calls `0x001347d0` |
| `LOADCHECKPOINT` | `0x0050a54c` | calls `0x00136a40` with one mode flag set |
| `LOADQUICK` (+ optional `BACKUP`) | `0x0050a538` / `0x0050a528` | two more calls to `0x00136a40`, different flags |
| `LOADTRAVEL` | `0x0050a510` | a third |
| `LOADSAVEGAME` | `0x0050a4f4` | a fourth, all flags clear |
| `CANCEL` | `0x0050a4e4` | a guarded travel-cancel branch |
| `GSPYLITE` | `0x0050a5b4` | takes a `GSpyLite.exe` argument |

**`SAVEGAME` reaches the writer through a vtable slot, which is why no caller exists.** At `0x0013a5bb` the body does

    13a5a5  mov  eax,[esi-0x28]        ; the GameEngine object's vtable
    13a5b7  lea  ecx,[esi-0x28]        ; this
    13a5bb  call DWORD PTR [eax+0xec]  ; slot 59

and slot 59 of the `GameEngine` vtable (`0x00509438`, 66 slots, named by `inventory/xbe_class_table_names.csv` from
the registration literal and the constructor's store) is `0x00138680` — the `[VL:SAVEGAME]: Saving game to file: %s`
writer. Two independent structures agree, and neither is a guess: `0x00509438 + 59*4 = 0x00509524` is the **only**
dword in the image equal to `0x00138680`, and `0x0013a5bb` is the only `call [reg+0xec]` inside the exec body. The
call passes an `FString` (the description, copied out of the command tail at `0x0013a58e`) and four booleans — the
kind flags, so `SaveGame C <desc>` and `SaveGame Q Quicksave` differ only in that word.

**The name is composed on the load side, in `0x00136a40` (1,053 bytes).** All five load commands call it directly
(`E8` sites `0x0013a613`, `0x0013a657`, `0x0013a66e`, `0x0013a697`, `0x0013a6c3`, all inside the exec body) with
different flag words; it is `FString` concatenation and compares the same `SAVEGAME` / `CHECKPOINT` / `QUICKSAVE`
literals (`0x00509854`, `0x00509868`, `0x00509880`) twice each. Nothing else in the image calls it. What the write
side does with the name is inside the writer, which is the remaining read.

**What the writer does with the name.** `0x00138680` opens by choosing a *label* from its three stack arguments, in
the order `[esp+0x678]` → `Map Change`, `[esp+0x674]` → `QUICKSAVE`, `[esp+0x670]` → `CHECKPOINT` (else `SAVEGAME`),
and logs it as `[VL:LOADGAME]: %s` (`0x00509c0c` — the writer reuses the loader's prefix). The filename comes from a
second chain over the same arguments, and its whole vocabulary is five format strings:

| branch, in body order | format | then |
|---|---|---|
| first flag | `TRAVEL_%s` | `%s.sgs` |
| quick | `Q_A_%s` | `%s.sgs` |
| checkpoint | `C_%s` | `%s.sgs` |
| matinee | `MATINEE_%s` | `%s.sgs` |
| none of them (manual) | `%s_%s.sgs` | `%s%s` |

Which argument feeds which row is *not* settled by this read — the label chain is ordered by stack offset and the name
chain by the decompiler's argument order, and they do not have to agree. The checkpoint row is checkable against the
shipped data anyway: `C_%s` followed by `%s.sgs` gives
`C_<SaveDescription>.sgs`, and **all nine** `.sgs` files in `System/Profiles/DefaultProfile/` have exactly that shape
(`C_M02A_Drillsite.sgs`, `C_M04b_Ruins approach.sgs`, `C_M12A_Mission 12 - Checkpoint 1.sgs`). The manual row is the
only two-part one, which is how a manual save carries its map name in front. The loader composes `TRAVEL_%s.sgs` for
its travel case too (`0x00136cc7`), so the two sides agree on that name.

**After the name.** It logs `[VL:SAVEGAME]: Saving game to file: %s`, sets a byte at `+0x708` to **2**, calls the
engine serializer (`Core_UnObjBas` — the body that prints `SaveGame Summary Names=%d Import=%d Export=%d`), walks the
object at `[engine+0x11c]`, and restores `+0x708` to **0**. So the shipped build's checkpoint write is whole, and the
only stub on the path is the script-visible `SavePackage` native.

**Correction to the note this one follows.** PR #299 said the writer "compares the same `SAVEGAME` / `CHECKPOINT` /
`QUICKSAVE` literals" at `0x001386dc`… — measured now, it *selects* one of them for that log line, in the order
`Map Change`, `QUICKSAVE`, `CHECKPOINT`, `SAVEGAME`; nothing there is compared. Where the letter lands is the second
chain above, which tests the flags positionally rather than comparing strings.

**The instrument, and the trap it exists for.** `tools/vtable-reach.py --va <addr>` runs the three scans a "zero
callers" result hides behind: `E8 rel32` call sites (a direct call is relative, so no dword scan can see it —
`0x00136a40` has five and `tools/xbe.py xrefs` answers none), dword references (what a dispatcher table or a vtable
looks like), and — for a reference that lands inside a known class table — the class, the slot index and the
`call [reg+slot*4]` sites for that offset. The offset alone never names a class: every object's slot 59 answers to
`+0xec`, which is why the tool prints those sites as *candidates* and the surrounding literal (`SAVEGAME` at
`0x0013a4f2`) is what fixes the object.

## The write's second half, measured (2026-11-09)

**Every literal here was read at the address the instruction pushes, not from the decompiler's text.**
`ExportAt.java` labels this build's wide literals two bytes late, so the reading instrument is
`tools/ghidra/ghidra_scripts/ExportLiterals.java` (new): the full instruction listing of a function with each
operand that lands in memory resolved to the string at that VA. On `0x00138680` it gives:

| VA | text | site |
|---|---|---|
| `0x004d491c` | `%s%s` | `0x00138c5e`, second half of the name |
| `0x00509b50` | `[VL:SAVEGAME]: Saving game to file: %s` | `0x00138c7a` |
| `0x004c7948` | `Engine` | `0x00138ca5` |
| `0x004df84c` | `Saving` | `0x00138caa` |

**`Engine` and `Saving` are a config *read*, not the profile write the earlier note assumed.** They are the
two arguments of `FUN_000584a0` (31 bytes), which calls `FUN_00058010` with the literal `Progress` in front;
that body formats `%s%ssystem%s%s.%s`, then calls slot `+0x10` of the config object at `0x005fbed4` with a
`0x400`-byte output buffer — a `GetString`, with the `.int` file patched in as a fallback. Its result is handed
to slot 3 of the object at `0x005fbed0`, and the matching slot 4 call (`0x00138ea4`) closes it after the
serializer: a begin/end pair around the write, not an ini write. The save routine writes **one** artefact, the
package; the index row is written two frames further down (*The profile index*, below).

**The flag.** `0x00138c96` sets byte `[[[this+0x11c]+0x2c]]+0x708` to **2**, `0x00138ebc` restores it to **0**,
and the serializer call sits between them. `[this+0x11c]` is the level the writer saves: its `+0x2c`/`+0x30`
pair is a counted pointer array that the same body then walks actor by actor (`0x00138df0`–`0x00138e96`), and
the flag sits on the array's **first element**. So 2 is "saving", 0 is "running", and no other value is written
anywhere in the body.

**The serializer call, `0x00138cf2`.** The argument block is three loads and seven pushes
(`0x00138cd1`–`0x00138cf1`): `MOV EDX,[0x005bf500]`, `MOV EAX,[EBP+0x11c]`, `MOV ECX,[EAX+0x18]`, then
`PUSH EDI`, `PUSH EDX`, `LEA EDX,[ESP+0x468]`/`PUSH EDX` (the composed filename buffer, the same string that was
just logged), `MOV EDX,[ESP+0x4c]`/`PUSH EDX`, `PUSH EAX`, `PUSH ECX`. The callee is `0x0006f4b0`
(`Core_UnObjBas`, 5,552 bytes), the exporter that prints `SaveGame Summary Names=%d Import=%d Export=%d`
(`0x00070938`). **Its arity is seven arguments and it is `cdecl`** — measured below, and it is what a rebuilt
caller has to match.

**The seven arguments, and the two the callee names.** `cdecl` pushes right to left, so the last push is
argument 1 and each argument's frame slot is `+0x08 + 4*(n-1)`:

| arg | slot | value at the call site | site |
|---|---|---|---|
| 1 | `+0x08` | `[[EBP+0x11c]+0x18]` — asserted non-null as `InOuter` | push at `0x00138cf1` |
| 2 | `+0x0c` | `[EBP+0x11c]`, the level; null-checked and its address taken | push at `0x00138cf0` |
| 3 | `+0x10` | a caller local read with `MOV EDX,[ESP+0x4c]` | push at `0x00138cef` |
| 4 | `+0x14` | `EDI` | push at `0x00138cee` |
| 5 | `+0x18` | `LEA EDX,[ESP+0x468]`, the filename buffer — asserted non-null as `Filename` | push at `0x00138ce9` |
| 6 | `+0x1c` | `[0x005bf500]`, a `.data` pointer | push at `0x00138ce1` |
| 7 | `+0x20` | `EDI` | push at `0x00138ce0` |

The two asserts are what name the parameters: `0x0006f4dd` tests `[EBP+0x08]` against 0 with the literal
`InOuter` (`0x004df8dc`, line `0x1346`) and `0x0006f4f9` tests `[EBP+0x18]` with `Filename` (`0x004df8d0`, line
`0x1347`), both against `...GameXBOX\Core\Src\UnObj.cpp` (`0x004dd358`). So `InOuter` is argument 1 and
`Filename` argument 5, and a rebuild can name them.

### The serializer's arity, measured (2026-11-09)

`tools/argc-pass.py --va 0x0006f4b0` (`make argc-pass`) answers a native's arity from the code three ways and
prints all three, so a single misreading cannot stand alone:

| reading | result on `0x0006f4b0` |
|---|---|
| frame slots read (`[EBP+disp]`, `disp >= 8`) | `+0x08` x10, `+0x0c` x2, `+0x10`, `+0x14`, `+0x18` x3, `+0x1c`, `+0x20` x8 — a contiguous run, **7 arguments** |
| epilogues | **3**, all plain `RET` (`c3`): `0x00070981`, `0x00070a88`, `0x00070a9b` — nothing popped, so `cdecl` |
| the call site's block | 7 dwords pushed at `0x00138ce0`–`0x00138cf1`, caller adds 16 → "callee cleans 12" — which is *not* cleanup (below) |

**Why the arity looked unsettled for a session: the instrument looked for the wrong byte.** The earlier scan
looked for `C2 xx xx` (`RET n`) in the 5,552-byte declared body and found none; this function's epilogues are
plain `RET`, which that scan cannot see, and the two `C2 28 00` bytes at `0x00070b0f`/`0x00070b26` really do
belong to the next function (`0x00070aa0`). The frame also has to be read on the right instruction boundaries:
a strict linear sweep desyncs in this body (jump tables) and reports only `+0x08` and `+0x18`; the tool's sweep
resyncs on an undecodable byte and stops at the `RET` followed by `INT3` padding, which recovers all seven.
The same instrument reads the writer `0x00138680` as 7 arguments (`RET 0x1c`), and correctly refuses a frame
count for it: that body reads `[EBP+0x30]` and `[EBP+0x11c]` because it re-bases `EBP` over a large local frame,
so those are not argument slots.

**The caller's `ADD ESP,0x10` is a stack temporary, not the argument cleanup.** With a `cdecl` callee the caller
must remove all 28 bytes, and this one removes 16 at `0x00138cfe` — then immediately re-bases the 12 that are
left: `MOV EDI,ESP` (`0x00138d01`) and three stores `[EDI]=0`, `[EDI+4]=EAX`, `[EDI+8]=EAX` build a
stack-resident `TArray` header, which `0x00055ed0` then grows (`PUSH 2`, `ECX=EDI`). So the argument pushes and a
3-dword stack temporary were merged by the compiler: **the call takes seven arguments, and a rebuilt caller has
to clean `0x1c` bytes and keep its own temporary elsewhere.**

**The writer's own arity is seven stack arguments** (`RET 0x1c` at `0x00138f63`), and the three the name chain
reads are `[esp+0x670]`/`0x674`/`0x678` — the kind of save arrives in the arguments, not in a global.

## The profile index, measured (2026-11-09)

`DefaultProfile.sgp` is a **UE2 text INI** (CRLF, `[section]` and `key=value`), two sections, 153 rows:
`[Engine.PlayerProfile]` (11 settings) and `[Saved Games]` (142). The second one is the checkpoint index —
key = the `.sgs` file name, value = the description the menu shows (`AutosaveCheckpoint4`, `Mission 7 - Tombs -
Lower Cavern`) — so a checkpoint is **two artefacts**, and the package alone is not resumable.

Counted by `tools/sgs-profile.py` (`make sgs-profile`, dump-side, `--check` is a synthetic self-test):

| key shape | rows | example |
|---|---|---|
| `C_M07b_#_#.sgs` | 111 | `C_M07b_20050413_170733.sgs` |
| `C_M07b_OLD_#_#.sgs` | 19 | `C_M07b_OLD_20050414_194043.sgs` |
| `C_M07C_#_#.sgs` | 11 | `C_M07C_20050415_212331.sgs` |
| `C_M07B_loadtest_#_#.sgs` | 1 | `C_M07B_loadtest_20050417_174330.sgs` |

(`#` is a run of six or more digits.) Values: `autosave` 10, `label` 132. **None of the nine shipped `.sgs`
files is in the index and none of the 142 rows has a file.** The index is a mission-7 authoring session
(`20050413`–`20050418`) whose keys carry a `_<YYYYMMDD>_<HHMMSS>` suffix; the nine files are
`C_<description>.sgs` with no timestamp, which is exactly what the writer's `C_%s` + `%s.sgs` produces. The
index and the files therefore come from different builds, and the writer's name chain matches the files, not
the index.

**Which code owns the section, with an address.** The wide literal `Saved Games` at `0x00515664` (its
neighbours are `Profiles` and `.sgp`) has exactly three xrefs: `0x001be619` and `0x001be67b` inside
`FUN_001be520`, and `0x001bf9df` inside `FUN_001bf7b0`. `FUN_001be520` is on the save path: the writer calls
`FUN_001be720` at `0x00138d9d`, and that body calls `FUN_001be520` when `[this+0xa8]` is non-null. `+0xa8` is
the profile's saved-game array — count at `+0x38`, two parallel string arrays at `+0x28` (names) and `+0x34`
(descriptions). Inside `FUN_001be520` the section is touched through the config object's slot `+0x20`, then
each element is written through slot `+0x34` with **five** arguments (section first, then the two array
strings, then `[profile+0x4c]` plus the `.sgp` literal at `0x0051567c`, then a literal `1`). Four arguments is
what `SetString(Section, Key, Value, Filename)` takes and the fourth argument is the profile's own file name,
which fits; the trailing `1` does not, so the callee is *probably* the config setter but is **not confirmed**.
`FUN_001be520` ends `RET 0x10`.

## Not a reader: `0x001226a0` is the engine's name table (2026-11-09)

U5 called this 7,486-byte body "where the save/load/check module begins" because it is the one function that
references the wide literal `LoadSaveGameInfo`. It is the engine's **startup name table**: 290 wide literals, one
`FName` construction each (`CALL 0x0005bed0` with the find mode `2`), each stored into its own global across
`0x007aae9c`–`0x007b5dbc` (`0x001226bf`–`0x00124171`, 296 stores). The names are the engine's exec/event
vocabulary in alphabetical order — `Accept`, `AcceptInventory`, … `ZoneChange` — with four appended in a block of
their own (`OnQueryCompleted`, `CalculateRating`, `ReceivedPlayerSkill`, `UpdatePlayerSkill`, the XOnline/XNet
pair behind them). `LoadSaveGameInfo` is **row 118 of 290** (`0x00505b14`, site `0x0012318a`), between
`LIPSincAnimEnd` and `Login`; `PreSaveGame` is row 189 and `PostLoadSavedGame` row 176 — same list, nothing
special about the save names.

After the names the body does three things: resolves the packages `Engine` (`0x004c7948`, sites `0x00124273` and
`0x001242d4`) and `Core` (`0x004c793c`, site `0x00124367`), walks the global class array (`DAT_006c21b0`, count
`DAT_006c21b4`) running the class registration step with flag `0x2002`, and logs `Unreal engine initialized`
(`0x0050494c`, site `0x001243b9`).

**Consequence for U5.** The save/load native half has **no missing reader**: the loader `0x00134d40`, the writer
`0x00138680` and the profile writer `FUN_001be520` are the whole path. The literal-xref route is what made this
look like a lead — every engine name appears exactly once in a table like this, so the body found by an xref
search will always look like the module that "starts" that subsystem.

## Using this for the rebuild (PLAN 6.4 / 7.2)

A rebuilt build needs checkpoints that the profile lists and `LoadSaveGame` accepts. Since a
checkpoint is a package, that work is: write the package, keep its class/property layout identical,
and add the slot to the profile's `[Saved Games]` section. The nine shipped files are the fixture set
for verifying a rebuilt one.

## The write side, measured (2026-11-09)

`tools/sgs-write.py` (`make sgs-write`) exercises the two artefacts a resumable checkpoint needs — the package and
the `[Saved Games]` row — without a boot, and writes only under `$WORK`. **Both halves work now**, and the second
one is what the export-entry rule above bought.

**The row half works.** On a *copy* of `DefaultProfile.sgp`, adding one row under `[Saved Games]` takes the section
from 142 keys to 143, lands the row inside that section, keeps the file's CRLF endings, and changes no other byte;
adding the same key again is refused, because the index is a map. The copy re-reads through
`tools/sgs-profile.py` as `2 sections, 154 rows` / `[Saved Games] 143 keys`, so the writer and the reader agree
rather than the writer grading its own work.

**The package half rebuilds every checkpoint byte-identically.** `pkg-write.rebuild` reassembles each file from the
parsed model — header, name/import/export tables, every export payload at its offset — and compares it with the
shipped bytes: **9 of 9 identical**, with all three tables re-encoding exactly and no gap left for the original
bytes to fill. The tool prints a per-table column precisely because that was the route to the answer: names and
imports came back exact while exports did not, which localised the last unknown to one rule.

What that rule was, and why the search missed it: the entry *width* was never wrong (210 entries in 3,401 bytes is
16.2 average, and `M00.unr`'s 5,078 in 86,534 is 17.0), and it was not a field *order* (256 uniform width
combinations and 15,120 ordered layouts yield no plausible table). What was wrong was **when a field is absent** —
a zero serial size writes no serial offset, and a search over field widths and orders cannot find a rule about a
missing field. 316 of the 1,776 exports are zero-size, so the error accumulated a byte at a time until the walk
left the file.

So a rebuilt checkpoint is no longer blocked on the container: the container round-trips, and `sgs-write.py` exits
0 for that state. Exit 1 is reserved for a checkpoint that parses and then rebuilds *differently* — a real
regression. What remains is content, not container: a rebuilt package's export payloads come from a compiler
rather than from this tool, and whether the game's package check accepts a rebuilt save is PLAN 6.2.

## The name grammar and the serializer call, measured (2026-11-30)

U5 left two things open about the writer at `0x00138680`, and both are answers the body's own instructions give:
which name literals it actually pushes, and the arity of the serializer it calls. `tools/savegame-writer.py`
(`make savegame-writer`, `inventory/savegame_writer.csv`) reads them, so the page states a site and a count
instead of a remembered set.

**The file name is a small grammar, and every part of it has a site.** The body resolves `Auto` and
`defaultdevice`, takes its label from the three stack arguments and formats through `sprintf` (`FUN_00036c90`).
The parts are `TRAVEL_%s` (`0x138a87`), `%s_%s.sgs` (`0x138ae1`), `%s%s` (`0x138b0d`, `0x138c5e`), `Q_A_%s`
(`0x138b7e`), `C_%s` (`0x138bb3`), `MATINEE_%s` (`0x138be9`), a bare `%s` (`0x138c13`) and `%s.sgs`
(`0x138c32`). Only `C_%s` + `%s.sgs` spells a shipped file's name (`C_<text>.sgs`), which is what makes the nine
shipped checkpoints this writer's checkpoint family rather than an arbitrary set of files.

**The serializer's arity is seven, and "the caller cleans 16" was never the arity.** `0x138cf2` pushes seven
words and then calls `0x0006f4b0` (`Core_UnObjBas`, 5,612 bytes), and it cleans 16 bytes afterwards — a
disassembly that follows `esp` from the call alone reads that as four arguments. The callee settles it: its whole
span holds **three** `ret`s, all plain `ret`s, the last at the span's last byte (`0x70a9b`), and a plain `ret`
pops nothing, so the seven words are the call's arguments; the caller reclaims four of them immediately and the
other twelve bytes ride on the stack until its own `mov esp,ebp` epilogue. The earlier sentence — "its epilogue is
not where its Ghidra body size puts it" — described the caller's partial cleanup, not the callee's return, and is
corrected here.

<!-- generated:savegame-writer -->
**The writer's serializer is a 7-argument call: 7 words pushed, 16 bytes cleaned, and a callee whose 3 returns are all plain `ret`s (the last at the span's last byte of 5612).**

| format literal | site | role |
|---|---:|---|
| `TRAVEL_%s` | `0x138a87` | travel |
| `%s_%s.sgs` | `0x138ae1` | manual-join |
| `%s%s` | `0x138b0d` | join |
| `Q_A_%s` | `0x138b7e` | quicksave |
| `C_%s` | `0x138bb3` | checkpoint |
| `MATINEE_%s` | `0x138be9` | matinee |
| `%s.sgs` | `0x138c32` | extension |
| `%s%s` | `0x138c5e` | join |

The load side composes its travel name in one call (`TRAVEL_%s.sgs`, site `0x136cc6`); the writer's travel arm pushes `TRAVEL_%s` and joins it, so the two sides spell the family differently: only the writer's checkpoint arm (`C_%s` + `%s.sgs`) is a complete file name on its own, and it is the one the nine shipped files carry.

| measurement | value |
|---|---:|
| words pushed before the call | 7 |
| bytes the caller cleans | 16 |
| returns inside the callee's span | 3 |
| last return | `0x070a9b` |
<!-- /generated:savegame-writer -->
