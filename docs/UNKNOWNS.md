# Unknowns

Things this project does not know yet, with the evidence that raised the question and what would
settle it. A guess does not belong here either — only a gap that is being tracked.

## U1. 523 of the 797 `native()` declarations serialise no index — answered: they are bound by name

**Observed.** `inventory/natives.csv` records 797 native functions across 18 packages. 274 carry an
explicit index, all 274 distinct (`inventory/native_names.csv`), and 273 of those indices have one
declarer inside the runtime packages. The other 523 carry `native_token` 0 — for example
`Engine.Actor.KWake`, `Engine.Canvas.Clear`, `GUI.GUIComponent.ActualWidth` and every `IpDrv`
native.

**Why 0 is the package's value, not a parser default.** UELib reads `NativeToken` unconditionally
from the serialised `UFunction` (`src/Core/Classes/UFunction.cs`, `NativeToken = _Buffer.ReadUShort()`
in `Deserialize`), and it reads the right value for the 274 indexed declarations in the same
packages, so the offset is correct for build 130/4. The zeros are what the build shipped.

**Which of the three hypotheses the evidence chose.** The candidates were: (1) a direct `UFunction`
reference (`EX_FinalFunction`) instead of a `GNatives` index, (2) the script-to-C++ `ucpp` classes,
whose declaration survives with no VM entry, and (3) a zero index field with the real binding done
by name at engine start. **The third is what the build does, and both others are false for these
rows.** `UFunction::Func`'s filler (`0x0003a030`, `Core\Src\UnClass.cpp`) has an explicit branch for
`FUNC_Native` with `iNative == 0`: it formats `"int%sexec%s"` from the class's C++ name and the
function's own name, looks that up, and stores the first dword of the result as `Func`. An
index-less `native()` therefore claims no slot because it is bound *by name*, which is also why no
reading of `GNatives` will ever name one of them. (1) and (2) are answered by the same read: the
binding is one class-load-time fill of `Func`, the field an indexed declaration's slot also writes, so
there is no separate per-function pointer for a call site to carry; and **508 of the 523** names match
an `int<prefix><Class>exec<Function>` literal in the image (883 of them in one 440.8 KB span), so the
C++ side exists rather than having been compiled away into an interface. The only declarations with no
C++ side at all are in the two editor packages, and those are unbound rather than `ucpp`.

**Cross-checked 2026-10-26 against the other half.** `tools/native-reconcile.py` (`inventory/native_reconcile.csv`,
`docs/NATIVE_CLASSES.md`) compares these records with the `native()` declarations in the shipped script: 256
declarations carry an explicit index and every one of them agrees with its record's token — 0 disagreements. So the
count in the header of this entry needs one refinement: **274 records carry a token, 256 declarations spell one out.**
The 18-record difference is not a parser artefact and is measured below (U3).

**Partially answered 2026-10-23.** Hypothesis 3 is what the build does. The routine that fills
`UFunction::Func` (`0x0003a030`, `Core\Src\UnClass.cpp`) has an explicit branch for
`FUNC_Native` with `iNative == 0`: it formats a name with `"int%sexec%s"`, looks it up, and stores the
first dword of the result as `Func`. So an index-less `native()` declaration claims no dispatch slot
because it is bound by *name*, not by index — which is also why no amount of reading `GNatives` will
name them (`docs/NATIVE_VM.md`, *The body of a script function*).

**Answered 2026-11-08, no boot: the two `%s` are the class's C++ name and the function's own name, and the names are
in the image.** `tools/native-binder.py` (`make native-binder`, `inventory/native_binder_names.csv`) extracts every
`int<prefix><Class>exec<Function>` wide literal from `default.xbe`: **883 distinct names in one 440.8 KB span**, i.e. a
pool shipped with the build rather than a symbol lookup that needs a map. The prefix is `A` exactly when the class
descends from `Actor` (**769 of 769** joined rows agree with `inventory/classes.csv`), and the literal `exec` is part of
the format rather than a mark of an `exec` function -- `Actor.KWake` is index-less, not `exec`. **769 of 797**
declarations have a name, including **508 of the 523** without an index; all 15 index-less misses are
`Editor.BrushBuilder` (13), `Editor.MaterialFactory` (1) and `UPreview.UPreviewSkinnedButton` (1), whose C++ side is not
in the Xbox image. The twelve misses that carry an index are `Core.Object` string operators spelled `_StrStr` in script
and `_StringString` in the pool, so they need no name. The 114 pool names no declaration matches are all `UObject`:
`Iterator`, `HighNative0`..`HighNative15`, and those twins. Depth: `docs/NATIVE_VM.md`, *What the two `%s` hold*.

**The residual is a named population, not a gap in the binding (measured 2026-11-15 from the committed
channel census).** The 523 split by channel into **467 `stub+record` + 41 `record-only` + 15 `unbound`**,
and that split coincides exactly with the names: **all 508** rows a stub or a record carries have a
binder name and **all 15** without either have none, so the two measurements are one population read
two ways. The 15 are **13 `Editor.BrushBuilder`, 1 `Editor.MaterialFactory.ConsoleCommand` and 1
`UPreview.UPreviewSkinnedButton.SetRenderInfo`**, and the record check makes that 14 declarations: the
`UPreview` row reads `0x00020002` (`Defined;Public`) in its own payload, i.e. a script function with a
body, not a native. So **523 = 508 bound by name + 14 unbound editor declarations + 1 artifact row**,
and every unbound one sits in a package `Default.ini`'s `EditPackages` loads and the shipped game never
does. The pool's 114 names that match no declaration are all `Core.Object` (`Iterator`,
`HighNative0`..`HighNative15` and their twins), not editor code -- so the editor natives are absent
from the image rather than hidden in it. Depth: `docs/NATIVE_VM.md` (*The name side: 467 stubs that
push `-1`*, *The 55 without a stub*).

**Status.** Answered. The index question is settled (the 523 claim no slot), the binding route is the binder at
`0x0003a030`, and the shipped prototype resolves every game-side declaration because the names it looks up are in the
image. **And the map those names are looked up in is in the image too (2026-11-09).** A `{name, body}` record per
registration — 1,104 records in 203 contiguous runs of `.data`, 883 distinct names — gives every declaration an
address with no boot, and the 261 records whose declaration also carries an index agree with the runtime
`GNatives` dump 261 of 261. `tools/native-table.py`, `inventory/native_targets.csv`, `docs/NATIVE_VM.md`
*The registration table*. 274 of the table's 883 distinct body addresses are outside every function in the call-graph census (275
records: one address carries two registrations) and all 274 are verified function starts — one Ghidra import
accepted 274, rejected 0, `inventory/native_census.csv` — so the records also seed the function map and correct its
denominator to 15,231 (`docs/PATH.md` at the time; the map is 16,909 as of 2026-12-16). **And the records that *do* carry a token are now explained one by one**
(`inventory/native_tokens.csv`, *Every token has a basis* in `docs/NATIVE_CLASSES.md`): 166 spell their index in the
class's own text, 107 are operator signatures the compiler expands, 0 come from a declaration that spelled no index,
1 is an artefact of the editor package `UPreview` — so a token never means "the compiler filled this in".

## U2. Three `Engine.Actor` natives declare indices beyond the table — closed

**Closed 2026-10-23.** They are not beyond the table. `GNatives` has `EX_Max` = 4,096 entries
(`docs/NATIVE_VM.md`); 3969–3971 are ordinary indices inside it. The bound of 994 that made them look
impossible came from the pointer array that was wrongly identified as the table.

**Observed.** `Actor.MoveSmooth`, `Actor.SetPhysics` and `Actor.AutonomousPhysics` declare indices
3969, 3970 and 3971. Under the bound of 994 entries reported for the table at `0x00598e00`, they were
past its end, and U2 asked whether they belonged to a different numbering space.

**Resolution.** The table they were measured against was not the dispatch table (it is the CRT
initialiser list). The real bound is `EX_Max` = 4,096, read from the interpreter's own assert, so all
three indices are ordinary slots. Nothing about them is anomalous after all.

**Status.** Closed 2026-10-23. What remains unknown about them is U7, not their index.

## U3. `UPreviewMapListClient.Created` claims index 2

**Observed.** The only declarer of index 2 is `UPreview.UPreviewMapListClient.Created`. The claim was
written when slot 2 of the array at `0x00598e00` was null; that array is the CRT initialiser list, not
`GNatives`, so the null-slot half of the observation no longer holds. `UPreview` is an editor-side
package that the shipped game does not load, and its small indices remain suspicious on their own.

**Hypotheses.** Editor packages number their natives inside the package rather than in the engine's
global index space, so their small indices are unrelated to the runtime table.

**What would settle it.** Reading the runtime table (U7) and checking whether slot 2 is used at all,
or the same test on a second editor package with indexed natives (`UnrealEd` and `Editor` have none
with an index here, which is consistent with the hypothesis but does not prove it).

**Status.** **Answered 2026-11-08** — see *Answered* below; the index is not a compiler assignment, and the entry's
guess was wrong. `Editor`, `UPreview` and `UnrealEd` are excluded from naming (`tools/native-names.py`), so nothing
depended on the answer.


**Measured 2026-10-26.** The class is one of exactly **two** where the record carries a token and the shipped text
does not: `Core.Object` has 160 token-carrying records against 143 indexed declarations (17 more), and
`UPreview.UPreviewMapListClient` has 1 against 0. So `Created`'s index 2 is not a stray value — it is the compiler
assigning an index to a declaration that does not spell one out, and the same happens 17 times in `Core.Object`,
mostly for the per-signature operator records (`Concat_StrStr`, `EqualEqual_ObjectObject`, …) the compiler
synthesises. The practical consequence for the native work: **the record's token is authoritative and the text's
index is not exhaustive**, so a rebuild must read indices from the packages, never from the source.

Still open: which 17 of `Object`'s records are compiler-synthesised and which are hand-declared without an index —
the class's own text does not distinguish them.

**Corrected and answered 2026-11-08, no boot: neither half of the 2026-10-26 sentence holds.**
`tools/native-reconcile.py --tokens` (`inventory/native_tokens.csv`, one row per token-carrying record) classifies
all **274** records against the class's own text: **166** spell their index on a declaration of that name, **107**
are `operator` signatures no declaration names, **0** belong to a declaration that named a function and spelled no
index, **0** disagree, and **1** — this class's `Created` — is unresolved. So the compiler never assigns an index to
an index-less `native` on this build.

* **`Core.Object`'s 17 are all operator records.** 160 token records = **57** function records that spell their
  index + **103** operator records; the text spells 143 indices = **57** functions + **86** `operator` statements, so
  the surplus is 103 − 86 = 17 — `Add_IntInt` (146), `Concat_StrStr` (112), `EqualEqual_ObjectObject` (114) and the
  like. None is a hand-declared function without an index.
* **`Created` is not a native declaration at all.** The class's shipped text carries `function Created()` **with a
  body** (`Super.Created()`), and the package holds two `Function` exports of that name (indices 59 and 78) whose
  outers resolve to a `FloatProperty` (`XL`, export 7) and a `TextBuffer` (`ScriptText`, export 81) — neither can be
  a function's outer — while every function export in the file shares the flag word `0x70004` and both payloads end
  in the same eight bytes `47 00 00 00 02 00 02 00`. The token 2 is therefore the second dword of a tail that belongs
  to a script function, i.e. an artefact of `UPreview`'s export table rather than an index the compiler assigned.
  Depth: `docs/NATIVE_CLASSES.md`, *Every token has a basis*.

What survives for a rebuild is narrower and still actionable: read indices from the package records, because the
runtime packages' **text** is incomplete (2 records with no declaration, 9 declarations with no record — the
reconciliation table above), not because the text omits indices it should have spelled.

**Measured 2026-11-15, no boot: the record is not native and the class text is right.** `natives.csv`'s flag
column and its token were the only claimants. `tools/native-record-check.py` joins all 797 rows to their record's
own tail and reproduces the artifact on **795**, with the two exceptions being `UPreview`'s: both records read
`0x00020002` = `Defined;Public` (token 0), i.e. a script function with a body, which is what the class texts
declare. 795 of 797 records carry `Native`; these two do not. So the residual rows and `native_tokens.csv`'s one
`unresolved` row (`Created`'s token 2) describe a record the image does not hold -- `native-reconcile.py` now asks
the record first and both read `record-not-native`, closing that token row -- and the 9.7 KB
`UPreviewMapListClient` text is complete, not missing a native declaration. Depth: `docs/NATIVE_CLASSES.md`,
*The two editor residual rows are the artifact's*.

## U4. The `.lad` payload layout is not established

**Observed.** All 8 files share a header (`u32 2`, `u32 2`, `u8` channel count, then that many
length-prefixed bone names) which ends at `0x181` for 21 channels and `0x160` for 19
(`docs/formats/lipsinc-lad.md`). The payload after the table is float data: it opens with `532` and a
second word whose second byte equals the channel count (`0x21500` for 21, `0x21300` for 19), and the
last 128 bytes of every file end in `-1.0f` sentinels and `undefined` name strings. File size tracks
clip length, not channel count, so it is per-frame curve data.

**Why it is not parsed yet.** Nothing in the script reads it: the five `Engine.Actor`
`*LIPSincAnim` natives carry no serialised index, so the loader is engine-side. Guessing a record
layout from one clip would produce exactly the plausible-looking wrong output this project bans.

**What a census rules out (2026-11-04).** `tools/lad-scan.py` counts the `-1.0f` hits against the records that share a
file's commonest 12-byte tail: 352 hits vs 222 records in a 21-channel file (the rest are the four bytes of `-1.0f`
occurring inside float data), and the commonest tail differs between two 21-channel files whose stride histograms are
identical -- so neither `-1.0f` alone nor a fixed tail identifies a record. **What the loader says (2026-11-04).** `LIPSincReadControllerFile`
(`0x000b7260`) indexes its pose array with a **32-byte stride** and fills a record by copying **eight floats** into it
after writing the integer 2 -- so the payload's `-1.0f` is the *eighth float of a record*, not a sentinel after one, which
is what the census's twelve "tail" bytes really are (floats four to six). `LIPSincReadAnimFile` (`0x000b8340`) is the
track reader and parses text through `__wtof`, so it is not the `.lad` path. **What would settle the field meanings:** a
value-by-value check against a known clip, or the offline writer, since the runtime function is too inlined to read its
field order.

**What would settle it.** The middleware's own format notes (LIPSinc authoring tool), or the native
loader from PLAN 4.8. Two cheap experiments in the meantime: compare a clip whose speech waveform is
short with the `Controllers/` pack for the same character (the difference is the per-frame data), and
test whether the `0x21300`/`0x21500` word is a count of visemes or frames (both files with the same
channel count share the value exactly, so it is not per-file).

**Narrowed 2026-10-27: the container and the stride are measured, the fields are not.** `tools/lipsinc-index.py`
(`make lipsinc-index`, `inventory/lipsinc_lad.csv`, `inventory/lipsinc_phonemes.csv`) establishes:

* after the channel table a **10-byte prelude** (`532`, `0`, `0x21500`/`0x21300`, `0`), then a **32-byte-strided
  record stream** — the `-1.0f` at a record's bytes 24–27 recurs at exactly 32-byte steps in `grey.lad`,
  `sg1_crew_jackson.lad` and `Controllers/sg1_crew_tealc.lad` (352 of 424 records in the smallest clip, no
  exceptions in the run) — ending in a block of three names (`BN-Head`, `undefined`, `undefined`);
* a record is 12 bytes of three small signed float32, 12 bytes of three near-zero float32, `-1.0f`, and a `2`;
* **seven of the eight files do not end on a stride boundary** (0–28 bytes over), so the last record or the
  trailer's prefix has a different shape — that residue is the open question, not a rounding error;
* the `.map` siblings are **plain text**: `[PhonemeToSpeechTargetMapping]`, `NumSpeechTargets=15`, 43 phonemes,
  and **all four maps carry identical weights**, so character differentiation is in the `.lad` packs.

What is still open: what the three floats mean (position? rotation?), whether the near-zero triple is padding, and
the trailer's exact length. The route is unchanged — the LIPSinc authoring tool's notes, or the native loader from
4.8 — but the file is no longer opaque, and `--check` in `make ci` keeps the measurement honest.

**Correction, and one more measured step (same day, later).** An earlier revision of this entry and of
`docs/formats/lipsinc-lad.md` described the whole `.lad` body as 32-byte-strided records with a small remainder. That
is wrong, and the comparison with the channel table is what shows it: the stride holds for **exactly one record per
channel** — a 21- or 19-entry bind pose whose first entry is the same `(3.0464, 8.6571, 10.3889)` in every file — and
nowhere after it. `inventory/lipsinc_pose.csv` records the block per file (it starts 10 bytes after the channel table,
i.e. at 395 or 362) and `--check` enforces that it never exceeds the channel count and that the scan reaches the end
of the file. The animation payload that follows is 96–99% of every file: **32-byte-strided runs, not a uniform
array** — 1 of 8 payloads is a whole number of 32-byte records, and the block each record carries recurs at gaps of 32,
37, 64, 128 and 192, so headers or longer records punctuate the runs (37 = five bytes more than the common case). Its
key times and values remain unread, and the questions are now "what does a record hold" and "what makes one 37 bytes". So U4 has narrowed twice in one day: the container is known to a bind pose plus an
unread animation payload, and what is left is a keyframe decoder, not a container.

**The runtime side is located too (same session).** The loader is native but not anonymous: the module logs through 43
`[LIPSinc]:` strings and the image carries `Engine\Src\LIPSincSupport.cpp` as an assert path.
`tools/image-strings.py --topic lipsinc` (`inventory/lipsinc_runtime.csv`) attributes 19 functions to those strings, and nine name
themselves — `LIPSincInitLevel` (`0xba750`), `LIPSincInitGame`, `LIPSincShutdownLevel`, `LIPSincShutdownGame`,
`LIPSincLoadDBFromDisk`, `LIPSincReadAnimFile` (`0x8340`, the *track* reader: `Read Track %s`, the LTF version
errors), `LIPSincReadControllerFile` (`0x7260`, `Parsed %s` and `Attempt to import an obsolete .LBP file!`),
`LIPSincLinkBones`, `LIPSincPlayAnim`. `LIPSincInitLevel` enumerates `L"*.lad"` and hands each file to the two
readers, and `ValuesAtTime, m_nEndTime = %i, time = %f` in `0xb24f0` says the container is per-bone key lists with an
end time — which is what the 32-byte stride and the `-1.0f` sentinel are. The names are evidence for a rename, not
applied: the symbol map only changes in a Ghidra run.

**Answered for the container, and the `37` was a header (2026-11-09).** `tools/lad-frames.py`
(`make lipsinc-frames`, `inventory/lipsinc_frames.csv`) walks the body instead of pattern-matching it, and the five
bytes past a record are a **frame header**: `u32 2` (the same word that opens a record) followed by a `u8` equal to the
channel count, then exactly `channel_count` 32-byte records. All eight files, **160 frames, 3,200 records, no short
frame, no empty frame**, and every record's first word is `2`. The earlier "10-byte prelude -- 532, 0, 0x21500, 0" was
this header read two bytes late (`0x14` is a single leading byte equal to 20, the frame count in all eight), and the
"bind pose block, one record per channel" is **frame 0 of 20**. What is left is a second section: where the twentieth
frame ends, five of the eight files continue into a body that repeats the channel table (`04 02 00 00 00 13` then
`0b "BN-Blink_L"` at `Controllers/sg1_crew_carter.lad` 12,613), leaving 6 bytes to 1.8 MB of the body unread by this
walk; the two 1.3 MB and 1.8 MB `Controllers/` packs are 96-99% second section. `-1.0f` recurs in 84% of one file's
records, so it is the pose weight, not a terminator, and the twelve bytes before it take 125-145 distinct values per
file, so they are not padding. **The open question is now the second section's records, not the 37.**

**The second section is a clip section and a track table (2026-11-09).** `tools/lad-tracks.py` (`make lipsinc-tracks`,
`inventory/lipsinc_tracks.csv`, `--check` in `make ci`) walks on from the twentieth frame and the body's remaining 96-99%
splits into two parts rather than one. In the four 19-channel packs, a **clip section**: a count, then that many clips,
each `u32 2`, a bone count, that many `BN-` names, a frame section, and a **clip name** (`carter_happy`,
`tealc_yelling`, `oneill_squint`) — 17 clips, every one 20 frames, and each clip's bone list a subset of the channel
table (19, 11, 9, 5 or 3 bones). In seven of the eight files, a **track table**: 2,231 records named
`<Map>.<Animation>` (`AlkeshBomber.ca_firing_ge_s_02`), each with a constant ten-field header — `u32 2`, short name,
qualified name, `u32 1`, `160.0`, `220.0`, key count **26** — followed by a key block. Those key blocks are
**4,572,880 bytes, 4.36 MiB of the 6.5 MiB corpus**, which is where the mass that this entry called "96-99% unread"
actually lives. **What is left of U4 is the key block alone**: its `u32 2` marker recurs 33-1,247 times per block at
11-15 bytes per marker, which with a constant key count of 26 means variable-length key entries, not a struct array.
One smaller unknown is recorded rather than explained: `JAnderson.lad` lists `AlkeshBomber.Beware` twice, so a name
is not a unique key. **What would settle the key
block:** the same route that has worked three times on this format — read `LIPSincReadAnimFile`'s loop at `0x000b8340`
for the entry stride (it is 4,977 bytes and already located), or count `ValuesAtTime` lookups against a clip whose
end time is known, since 26 keys over `160.0`-`220.0` milliseconds gives a 2.4 ms step to test against.

**The key block decodes (2026-11-09).** `tools/lad-keys.py` (`make lipsinc-keys`, `inventory/lipsinc_keys.csv`,
`--check` in `make ci`) walks all 2,231 blocks: a block is **26 groups**, each `u32 2`, a `0` byte and a 7-bit varint key
count, then that many 16-byte keys of `u32 2`, `i32` time, `f64` value, and a `0x00` terminator. All 2,231 parse with
none refused — 263,900 keys, 58,006 groups, 4,572,880 bytes, exactly the key bytes the track table counted — the time
field is non-decreasing in all 58,006 groups, the values stay inside the pose range (−9.45942 to 9.45942), and the groups
come in mirrored pairs (`0.4289, 4.887` against `-0.4289, -4.887`). The `26` in the track header is therefore the group
count, not a key count. Still open: which group is which curve, what a value means, and the header's invariant
`160.0`/`220.0`.

**A value's sign splits the slots at 19, and six of the 26 are redundant (2026-11-09).** `tools/lad-groups.py`
(`make lipsinc-groups`, `inventory/lipsinc_groups.csv`, `--check` in `make ci`) measures every group against every
other group in the same track, 208 file x slot rows over the 58,006 groups. **Slots 0-18 never carry a negative
value in any row** and their widest is `1.33783`; **slots 19-25 are signed**, -9.45942 to 9.45942. So the table is
19 weight curves and 7 signed curves, split exactly at the nineteenth slot -- the same 19 as the channel count of
the four `Controllers/` packs, which is recorded rather than explained. And the slots repeat: 24 = 25 in 2,230 of
2,231 tracks, 17 = 18 in 1,845, 22 = 23 in 883, 15 = 16 in 2, while 19 = -24 = -25 in 1,890 and 21 = -22 = -23 in
193. A pair is compared only when both slots carry the *same* time sequence and then every `f64` must be bitwise
equal or the exact negation, so those counts are evidence and the gaps are silence: 19 and 24 share a grid in 1,890
of the 2,230 tracks where both are populated, and the other 340 say nothing either way. **At most 20 of the 26
slots are independent curves**, which is what a decoder has to read. The header constants are now a negative:
`--headers` re-scans every `u32 2` marker under a relaxed test (name pair, `u32 1`, two `f32`, any count byte) and
finds 2,231 track-like records with exactly one tuple `(160.0, 220.0, 26)` and zero the strict reader refuses, so
they cannot be per-clip data (a duration or a rate would vary) and the open question is what the *format* means by
them. What is left of U4: which weight slot is which bone (the clip sections' bone subsets are the only ordered
bone list in the file), and the meaning of the 7 signed slots' values.

**The track table's extent is declared, not inferred (2026-11-09).** The bytes the walk counted before the first
header are the table's **record count**, in the same 7-bit varint the key counts use (`0x40` in the first byte means a
second follows and contributes `<< 6`): `60 09` is `0x20 + (9 << 6)` = **608** in the carter pack, `52 0c` = 786,
`65 07` = 485, `58 05` = 344, and `00 03` = 3 in `grey.lad` and `JAnderson.lad`, `00 02` = 2 in
`sg1_crew_carter.lad`. **Seven files, every count exactly the number of records the pattern walk found**, which
retires one of the two items this entry recorded as unexplained and turns the table's extent from a pattern into a
declared one. The count is decoded *backwards* from a record the walk already found and `--check` refuses a CSV whose
`declared` column disagrees with its `tracks` column, so it verifies the walk rather than steering it. The leading
`0x00` in four of the seven is the previous section's last byte, not part of the count.
`sg1_crew_jackson.lad`, which has no table, keeps its six bytes (`000002000000`) as that file's residue -- they are
not a count of 0. This is the third appearance of the same varint in the format (a group's key count, a group of 69
keys' two-byte count, and now the table's count), which is worth knowing before reading `LIPSincReadAnimFile`.

**The runtime half is measured, and the reader the entry kept naming is the wrong two functions (2026-11-09).**
`docs/formats/lipsinc-runtime.md` reads the engine side: `LIPSincInitLevel` (`0xba750`) finds `*.lad` itself and
matches the names against the level's prefix list; `LIPSincLoadDBFromDisk` (`0xb9e90`) reduces each file to its
**stem** (the controller name) and parses it through an object of the class at `PTR_005bf508`, whose parse is
`FUN_000bce40` (a five-stage chain, not yet mapped to sections). **The channel-to-bone link is a name match**:
`FUN_000b4930` compares each channel name with the mesh's bone names using `_wcsicmp` and writes the matching
**mesh bone index** into a dword array at controller `+0x10`, one per channel, and rejects a pack
(`NOT VALID CONTROLLER!`) unless every channel matched. So the channel table is a bone list because the loader
resolves it as one, and **the 26 key-block slots are not channels** — the link writes channel entries only.
The names are real, too: `tools/lad-bone-owners.py` (`inventory/lipsinc_bone_owners.csv`) finds all 21 declared
by five `Animations/*_anim.ukx` skeletons and by no other package in the corpus. And `LIPSincReadAnimFile`
(`0x8340`) / `LIPSincReadControllerFile` (`0x7260`) are **text** readers — `Core_UnTemplate(..., L" ")`,
`__wtof`, `Read Track %s`, `not a valid LTF file!`, `obsolete .LBP file!` — so no `.lad` byte goes through
either; what stays open is which parse stage reads which section, and what the 7 signed slots mean.

**The five stages are the file's sections, and the walk ends at the last byte (2026-11-09).** `tools/lad-parse.py`
(`make lipsinc-parse`, `inventory/lipsinc_parse.csv`, `--check` in `make ci`) replays `FUN_000bce40`'s order instead
of recognising sections by shape: two 4-byte scalars (the `2`, `2` header), the channel table, the pose block (20
frames of one 32-byte record per channel), the clip array (`{u32, bone names, 20-frame pose array, name}`), the track
array (`{u32, name, Map.Anim, u32, f32, f32, 26-group key block}`), then a `u32` and three strings as the 35-byte
tail. Every count in the file is `FUN_000637e0`'s 7-bit varint, which is why the channel count reads as a `u8` and the
track table's extent is two bytes. **All eight files parse to their last byte** — 8 files, 160 channels, 3,200 pose
records, 17 clips, 2,231 tracks, 58,006 groups, 263,900 keys — and the totals match the shape-matching tools, so the
container half of U4 is closed: `docs/formats/lipsinc-lad.md` carries the grammar and `docs/formats/lipsinc-runtime.md`
the stage-to-section table. Two readings are corrected by it: the payload does not open with `532`/`0x21500` (those
bytes are the first frame's `20`, `u32 2`, `21`, `u32 2`), and the pose record begins with a `u32 2` and ends with
`-1.0f`, so the `2` the old table put at bytes 28–31 is the next record's leading word.
**The record is a position and a unit quaternion (2026-11-09).** `tools/lad-bones.py` now reads all seven floats:
the last four have `|q| = 1` to within `5.5e-7` in **all 3,200** records and `w` is never positive, so
bytes 16-31 are a rotation in the negated convention and the three "opaque dwords" are its `x, y, z`
(`6.3e-30, -0, 3.6e-30` at rest -- denormal, not zero, which is why they did not read as float data). The angle
is `2*atan2(|v|, -w)`: a whole-degree grid in 3,124 of 3,200 records, 522 turning at all, `77.0` degrees at most
and 42 distinct values, 506 of the turns about `±X` and 16 about `(0.008, 0.239, 0.971)`. The earlier
"half-degree grid" was this grid read with `acos`, which reports half the rotation (`w = -cos(theta/2)`) and
loses small angles to float resolution. **`FUN_000b1bf0` cannot name the fields**: `FUN_00037110` and
`FUN_00037170` are byte-identical 4-byte reads through the archive's `Serialize`, so its eight reads say "one tag
and seven scalars" and the 3 + 4 grouping is measured from the data.
**A group is a named key array, and the name is empty everywhere (2026-11-09).** `FUN_000bc330` reads the key
block as 26 elements of a **28-byte** record -- a `u32` tag, a 12-byte `FString` and a 12-byte `TArray` of keys
(`FString_Serialize` and `FUN_000bb650`) -- so the `u8 0` the format notes called a group flag is the **name's count
byte**, and the varint after it is the key array's count, in the same encoding the strings use. `lad-keys.py`
now reads the name and counts it: **58,006 groups in 2,231 tracks, 0 named** (`inventory/lipsinc_keys.csv`, a
`named` column, `--check` refusing a named row), with the corpus totals unchanged and no block refused. That is
a format-level negative for this entry's oldest question: the one place a group could say which curve it is, is
present in the schema and empty in every shipped block, so the slot-to-bone link has to come from the runtime
or from the values themselves.
**What would settle the rest:** the clip record's `u32 2` and the track header's `160.0`/`220.0` are read by
`FUN_000bc620` and the four record readers into their first dwords and two float fields **without any test**, so
the serialisers answer only that the tag is carried and the pair is constant; naming them needs a caller that
consults those fields. The 7 signed key slots are a separate question, unchanged.

**The sampler fills one vector from one bound, and the file never shares a time axis (2026-11-09).**
`ValuesAtTime` (`0x000b24f0`) fills `*(this + 0x34)` doubles at one `double time`, bounded by a single int at
`+0x1c` (its own warning names it `m_nEndTime`) and a global floor, with no per-slot branch and no slot index —
so the seven signed slots are sampled exactly like the nineteen weights, and their meaning is downstream of the
sampler, not a file property. `tools/lad-groups.py --vector` adds the matching negative: **0 of 2,231 tracks**
share a start, an end, an extent or a key grid across their populated slots (3–23 distinct grids per track,
median 10; median spread between the earliest and latest slot start 696 ticks in an 8,688-tick corpus). What
would settle the remaining half: the evaluator the sampler calls (what it answers outside a curve's own extent —
hold, clamp or extrapolate) and the code that consumes the 26 doubles, where a signed slot would acquire one.

**Answered: the evaluator holds, and a segment is a smoothstep (2026-11-09).** `ValuesAtTime` calls
`Engine_LIPSincSupport` (`0x000b2230`, 435 bytes) once per slot, and its body settles the hold/clamp/extrapolate
question: before a slot's first key and after its last it returns that key's value with no arithmetic in between
(hold, not extrapolation), no keys returns `0.0`, one key returns that value, and between keys it computes
`v0 + (v1-v0)(3a^2-2a^3)` with `a = (t-t0)/(t1-t0)` -- `3.0` at `0x4ea138`, `6.0` at `0x4ea130` -- then snaps
`|v| < 2^-51` to zero on the common exit, which is the `0x4ea0c8` constant. `tools/lad-sampler.py`
(`inventory/lipsinc_sampler.csv`) implements it and counts the corpus: 57.4% of the 26 x domain rectangle over
2,231 tracks is a hold (median track 75.4%, p10 48.7, p90 82.8, max 94.4), 0 tracks have every populated slot
covering the domain, 0 adjacent key pairs decrease, 2 pairs share a tick (slot 2 of `m07_17_h_carter` at 4086 and
`m21_09_b_carter` at 4022 in `sg1_crew_carter.lad`), and no key value is a non-zero magnitude below `2^-51`. What
is left of U4 is not the format or the sampler: it is what a slot means, which lives in the two consumers of the
vector (`0x000b5f10`, `0x000b63f0`) and the accessor `0x000b4710` with its lookup `0x000b45c0`.

**Answered: a slot is read by name, and a zero means "no contribution" (2026-11-09).** The accessor
`0x000b4710` copies a caller's `FString`, resolves it with `0x000b45c0` (`__wcsicmp` over the key block's
28-byte groups, count `+0x40`, returning `index*0x1c + base` or 0) and evaluates the group it finds with
`Engine_LIPSincSupport`, answering `0x4c8848` when nothing matches -- so **a slot's address is the name in
its own group record**, which the corpus leaves empty in all 58,006 groups. The pose-pair blend
`0x000b5f10` evaluates a record only on its `alpha == 0` side (the first frame of a fade), stores the
answer at record `+0x40` and calls pose assembly `0x000b29a0` **only when that answer is non-zero**; the
fade driver `0x000b63f0` runs state 1 = fade in (duration `[request+0x28]`), state 2 = play (its own clock
at `+0x20`, `ValuesAtTime` as the bounds check), state 3 = fade out (duration `[request+0x2c]`, then every
record zeroed), and its play state repeats the same accessor-and-assembly loop. Both paths make the double
a blend weight whose zero is a skip; a negative value is applied like a positive one, so the 7 signed
columns are ordinary weights and not a second curve type. `tools/lad-weights.py` (`make lipsinc-weights`,
`inventory/lipsinc_weights.csv`, `--check` in `make ci`) counts it: at tick 0 **12,080 of 35,031** populated
slots (34.5%) are applied and **22,951 (65.5%)** skipped (median 36.4% per track, p10 9.1, p90 66.7), at a
track's own end only **26** (0.07%) are non-zero, **24 == 25 at tick 0 in all 2,230** tracks that carry
them, **19 == -24 by value in 2,137** and **exact key for key in the 1,890** that share a grid. What is
left of U4 is the binding -- which caller fills a record's name at `+0x34` -- and that is answered below
(the record is a clip and the name is read from the file, not stored).

**The name writer is outside the support region (2026-11-09, one Ghidra import).** All 58 functions of
the LIPSinc support region (`0x000b1770`..`0x000b6fc0`, `~/sg1/work/lip10`) are exported together, and
**no body in that range stores to a 0x48-byte record's `+0x34`/`+0x38`**: the only stores to those two
offsets in the whole set are stack locals plus the fade driver's own request field (`0x000b63f0` writes
`+0x38` of the request, not of a record). The arrays are therefore built outside the region -- by
whatever the object factory at `PTR_005bf508` constructs -- so the next instrument is the
`0x000b9d50`/`0x000bce40` loader, not another pass over these bodies.

**Answered: the record is a clip and its name arrives through the string stage (2026-11-09).** The loader
`0x000bce40` pushes all four destinations before its first call and each callee pops only its own two, so
the stages read `+0x18` (channel names), `+0x30` (pose block), `+0x48` (**clips**) and `+0x54` (**tracks**)
in order. The clip reader `0x000bcb60` names each `0x48`-byte element with `0x00058850(Ar, record + 0x34)`
-- an inline `FString` read, **not a store**, which is exactly why the support-region export saw no writer.
`0x000bb2a0` is the getter that copies that `FString` (`+0x34` data, `+0x38` count), and both consumers
(`0x000b5f10`, `0x000b63f0`) call it over the `+0x48` array, so **the runtime evaluates clips, not tracks**;
the track array is `+0x54`, and a track's `+0x34` is its second group array's base (`0x000bc620`), which is
what separates the two 0x48-byte families. The corpus has **17 clip records against 2,231 track records**,
clips in four files only. What is still open is not the binding but the *names*, and that is answered by
the call graph in the paragraph below.

**Answered: the play path resolves a track, and no name in the shipped data can match (2026-11-09).**
`LIPSincPlayAnim` (`0x00228730`) calls only the track getter `0x000b2ce0` (three sites) and bails when
`[track + 0x24] == 0`, so a play call selects a **track**; the clip array's getter `0x000b2cb0` has a single
caller, `0x00220ba0`, which walks the array once for the bone link `0x000b4930`, i.e. the pose side. The fade driver `0x000b63f0` has one
caller (`0x0022e090` at `0x0022fe9b`) and the blend one (`0x000b63f0` at `0x000b64f0`, key block in `ECX`),
and the blend compares **each clip's `+0x34` name** against every group name of that track's block
(`0x000b4710` -> `0x000b45c0`, `__wcsicmp` over `0x000bb2f0`). All 58,006 groups are unnamed, so no clip
name can match and the per-clip answer is always the `0x4c8848` zero; the `.map` files cannot supply the
names either -- they name 15 near-one-hot *speech targets*, not 26 groups. The runtime half of U4 is
therefore closed on a negative: the shipped data cannot exercise the named-slot path, and which design
fills a group's name is not measured.

What the region does settle is the object model around the records:

* **the controller holds two of those arrays, not one** -- and they are now named: `+0x48` is the **clip**
  array and `+0x54` the **track** one. `0x000b2cb0` and `0x000b2ce0` are a matched
  pair of bounds-checked getters -- `if (count < 1 || count <= i || i < 0) return 0; return base + i *
  0x48` -- over `+0x48`/`+0x4c` and `+0x54`/`+0x58`, which is the pose pair `0x000b5f10` copies between:
  the accessor writes one array's `+0x40` and the blend reads the other's `+0x04`/`+0x10`;
* **the key block has a write-side size function**: `0x000b4200` and `0x000b43e0` are 466-byte twins
  that walk a group array (`+0x30`/`+0x34`) and sum `keys * 0x10 + (namelen - 1) * 2` per 28-byte group,
  i.e. the 16-byte key record and the wide name -- the save path for exactly the record `0x000bc330`
  reads, and the counterpart the earlier notes were missing;
* `0x000b55f0` is the `.map` writer (`; %s.map`, `LIPSinc Phoneme Mapping File for %s`), a text file
  outside this container and not a second home for the track data;
* in the exported set `0x000b4710` has exactly two callers, `0x000b5f10` and `0x000b63f0`; there is no
  third consumer of a single slot.

**Measured 2026-11-15, the value's width, and a correction to the slot split.** `tools/lad-groups.py`'s
`f32_exact` column puts every one of the 263,900 keys through a round trip at the pose block's own width: **128,042
(48.5%) come back bit-identical**, 56.5% of the weight slots and 28.2% of the signed ones, and the share is
43.6-50.4% in each of the seven files with tracks. So roughly half a block's values carry digits only a `f64` holds
and half do not, which is the first property of the values that is not a range. It does not yet say what they mean:
the sampler's snap at `2^-51` is one candidate producer of the wider half and is not shown to be the only one. The
same artifact's `channels` column also retires the 19/7 split's best explanation -- the four files with a
**21**-channel table split at 19 too, so 19 is the schema's weight count and not the corpus's channel count.

**Measured 2026-11-15, the runtime can be ruled out as the writer of the wider half.** `tools/lipsinc-sampler-ops.py`
classifies every instruction that names memory in the two sampler bodies, bounded by their symbol sizes:
`0x000b2230` (the curve evaluator) names memory 36 times, all 29 reads of a key pair plus 7 spills to its own frame --
it never stores into a key -- and `0x000b24f0` (`ValuesAtTime`, named by its own literal, `m_nValues` at `+0x34`) has
exactly one object store of an `f64`: `fstp QWORD PTR [eax]` at `0x000b2569`, filling a caller-owned array at an
8-byte stride (`*(double *)(*param_3 + 8 + i * 8)`), beside one `rdtsc` counter. So a key's `f64` was written by the
pack's producer, not by the game; the runtime is `double` end to end, which is why the interpolator can return a value
only a `double` holds (x87 `float10` computed, `(double)` stored). What is still open is only *which* tool made the
packs.

**Measured 2026-11-15, the packs answer it negatively and carry a directory instead.** No `.lad` names its
writer: the header is `u32 2, u32 2, u8 channels` and then the channel table, with no version field, no date and no
tool string anywhere in the file, and the `.map` siblings are CRLF ini text whose `;` header names the mapping file
itself. What separating the payload's names out of the float data did find is a **key directory**: before a clip's
data sits `dword 2`, `u8 len`, a cue name and its NUL, `u8 len`, `<group>.<cue name>` and its NUL. `tools/lipsinc-pack-keys.py`
counts them (`make lipsinc-pack-keys`, `inventory/lipsinc_pack_keys.csv`): **2,231 keys in 8 packs (2,228 distinct)**,
3/608/485/786/344 in the five `Controllers/` packs and 3/2/0 in the root ones, all with the same trailer (`BN-Head`,
`undefined`). The join says where they came from: 1,005 keys are a shipped `Speech/**/*.wav` basename, and 1,084 occur
verbatim in a shipped package -- Carter's pack has 406 keys that are objects of `Carter.uax` and 351 in
`StargateContent.u`, and Jackson/O'Neill/Teal'c split the same way against their own voice package. So the directory
was written over the shipped voice content by an offline exporter, and its fingerprint is a shape, not a stamp: the
`dword 2` + double length-prefixed name record, the constant group prefix (all 2,231 long names are `AlkeshBomber.*`,
and `Sounds/AlkeshBomber.uax` holds 11 names none of which is a cue, so the prefix resolves to no package), and the
shared trailer. **Answered 2026-11-15: the runtime does not walk it, and the body the question pointed at is not a
`.lad` reader.** `LIPSincReadControllerFile` (`0x000b7260`) is the obsolete text `.LBP` importer (its strings are
`Attempt to import an obsolete .LBP file!` and `Parsed %s`; its body tokenises with `Core_UnTemplate(..., L" ")` and
converts with `__wtol`/`__wtof`), `LIPSincReadAnimFile` (`0x000b8340`) its `.LTF` twin, and neither has a single
`E8` site, `E9` tail call or dword reference in the image -- the `.map` writer `0x000b55f0` likewise
(`inventory/lipsinc_formats.csv`). What is reached is a glob: `LIPSincInitGame` (`0x000ba290`) pushes the literal
`..\System\LIPSincData\Controllers\*.lad` and `LIPSincInitLevel` (`0x000ba750`) builds the same string from a
`..\System\LIPSincData\Controllers\` prefix plus a bare `*.lad`, each handed to the file manager's find loop
(`call [[0x005bf514]+0x30]`) and then to `LIPSincLoadDBFromDisk`. The five `Controllers/` packs are therefore the
loaded set (2,226 of the 2,231 keys), and the three root packs (5 keys) are **not** reachable at all: the body the
last note named as the expander (`FUN_000192a0`) is `FString::operator+=(const TCHAR*)`, the append that builds the
second pattern, and the image holds no literal naming a `.lad` at the `LIPSincData` root
(`inventory/lipsinc_globs.csv`, `make lipsinc-globs`). What remains is not the lookup but the export side: nothing in
the image writes a pack, so the cue names are read as data and their producer is still outside the binary.

## U5. Which script path writes and reads a `.sgs` — the script half is measured

**Observed.** The checkpoint container is settled (a UE2 package whose exports are the level's actors). The engine side
is `Engine.GameInfo.SavePackage` / `LoadSaveGame`, both natives without a serialised index; the game side ships
`StargateGame.AutosaveCheckpoint` (a `Trigger` subclass), `StargateGame.ACTION_SaveGame` (a `ScriptedAction`),
`Core.Object.MarkForSaveGame`, and the menu classes `StargateMenus.SaveGameMenu` / `SavedGameInfo` / `SavedGameList` /
`OverwriteSavedGamePage` / `DeleteSavedGamePage`.

**This did not need PLAN 3.10.** The packages carry their own `ScriptText`, so the call sites are readable today:
`tools/pkg-script-text.py` extracts them and `tools/savegame-paths.py` (`make savegame-paths`,
`inventory/savegame_paths.csv`) finds **16 rows** — 5 declarations, 9 calls, 2 console commands:

| role | class.routine | line | what it says |
|---|---|---|---|
| declare | `GameInfo` | 268 | `native final function bool SavePackage(string packageName)` |
| declare | `GameInfo` | 273 | `native simulated final static function bool LoadSaveGame(string GameFile)` |
| declare | `Object` | 556 | `native final function MarkForSaveGame()` |
| declare | `GameInfo` / `StoryModeGame` | 277 / 47 | `event LoadSaveGameInfo(GameInfo SavedGameInfo)` — base and override |
| **call** | `GameProfile.StartNewMatch` | 160 | `CurrentLevel.Game.SavePackage(PackageName)` |
| **call** | `GameProfile.ContinueSinglePlayerGame` | 191 | `Level.Game.SavePackage(PackageName)` |
| **call** | `GameInfo.PostLogin` | 1860 | `LoadSaveGame(SaveGameFileName)` |
| **console** | `PlayerController.RestartCheckpoint` | 1002 | `ConsoleCommand("LoadSaveGame" @ "c_" $ Left $ "_" $ LastCheckpointFilename $ ".sgs")` |
| **console** | `PlayerController.LoadGame` | 3593 | `ConsoleCommand("LoadSaveGame" @ Filename)` |
| call | `Pawn.PossessedBy`, `KActor.PreSaveGame`, `PlayerReplicationInfo.PreSaveGame`, `UnrealTeamInfo.PreSaveGame`, `GravCrane.PostNetBeginPlay`, `GravCraneLifter.OnMove` | | `MarkForSaveGame()` |

So the chain is: **both writes come from `GameProfile`** (profile start and continue), through `GameInfo.SavePackage`;
**both loads come from `PlayerController` as a console command**, not as a call to the native — and the checkpoint
filename is composed there, `c_<mission>_<checkpoint>.sgs`.

**The write rule is measured, and its residue is a zero reference (2026-11-30).** `tools/checkpoint-defaults-join.py`
(`make checkpoint-defaults`) joins every written tag to its class default: 17,223 of 18,967 differ from it, 1,744
equal it, and 1,719 of those equal tags are object references written with index 0 (`PhysicsVolume` on all 1,407
actors). No bool, byte, name, number, string, struct or array tag writes its type's zero against a non-zero
default, so the omission half of the rule holds exactly.

**The baseline is settled, the maps are the control, and the 32-tag residue is gone (2026-11-30).**
`tools/checkpoint-map-baseline.py` (`make checkpoint-map-baseline`, `inventory/checkpoint_map_census.csv`) reads
the `.unr`'s own block for the 407 matched actors and joins it per tag to the checkpoint's: **3,153 tags are
exactly what the level placed and differ from the class default**, so the writer does not measure against
placement. The equal-to-default population is 443 zero-valued references, and the map says what the value was:
418 place the level's own `DefaultPhysicsVolume4` (56 bytes) that the save file does not export, and 25 are
properties a class assigns at run time (`Mover.SavedTrigger`, `Base`, `AlkeshBomber.TransportRings`) — the tag is
written because the runtime value differs from the class default, and a package can only carry an index into its
own tables, so an unexported target and a cleared field both land on 0. Seven `KParams` rows on the `Hummvee` are
the one comparison the cross-package `(class, name)` key cannot make: three different objects are all named
`KarmaParamsRBFull0` (121, 91 and 92 bytes), so the census reports them `ambiguous-name`. The tag order is the
class's property-list order and the map's block reproduces it on 407 of 407 blocks (263 of 431 for the defaults
block). As a control the same rule runs over all 73 maps — 121,884 blocks, 184,237 ancestor-supplied defaults,
**43** equal (0.023%) against the checkpoints' 25 of 1,744 (1.4%), 7 of them the `ambiguous-name` rows and 18 on
exports no map block can be read for — so where a comparison exists the checkpoint's rule holds without
exception. The name half is settled too: all 664 names a checkpoint takes from its map are unique in that map
(12 of the 73 maps duplicate export names, none on an object a checkpoint names), so a load binds by name and
verifies the class. Open in this section: nothing on the format side; a rebuilt checkpoint's acceptance is the
boot in 6.4.

**What receives the loader's two events (2026-11-30).** `tools/savegame-events.py` (`make savegame-events`,
`inventory/savegame_events.csv`) reads every declaration of `LoadSaveGameInfo` and `PostLoadSavedGame` out of the
shipped `ScriptText` and resolves each class's parent: **2 declarations and 18 overrides**, every row an actor class.
`Actor`'s declaration is empty, so an actor that does not override gets nothing; seventeen do override
`PostLoadSavedGame`, fifteen of them chain `Super`, and `GravCraneLifter` / `KarmaTowActor` do not. Both events are
raised through `Actor`'s gated `+0x10` slot, so a class the gate refuses loses its only post-load callback silently
(`docs/systems/CHECKPOINTS.md`, *Who the load's two events reach*). `GameInfo.PostLogin` is the resume path: when
`bIsSaveGame` is set it calls `LoadSaveGame(SaveGameFileName)` for the filename a console command left pending.
Eligibility is per class, but not opt-in (corrected 2026-12-18): scripts call `MarkForSaveGame` from six places, and the engine's own
code calls the same method from 25, for spawning, state changes, `persistent` variables and the setters of an actor
(`docs/systems/CHECKPOINTS.md`, *What a checkpoint holds*).

**Measured 2026-11-12: the exec route to a checkpoint does not load, and it costs the guest.** From a loaded
`M00`, `checkpointload c_m02a_drillsite.sgs` (`exec function CheckpointLoad(Filename)` ->
`ConsoleCommand("LoadCheckPoint" @ Filename)`, `Engine/PlayerController.uc`) is accepted and executed -- the console
line drew and the submit cleared it -- and the guest is at the kernel's `Please insert an Xbox disc...` prompt inside
50 s. The file is one of the nine shipped `System/Profiles/DefaultProfile/C_*.sgs`, and the command names it exactly,
so the failure is not a missing name: a checkpoint appears to be loadable only inside the level that wrote it
(`RestartCheckpoint` composes `c_<current level>_<checkpoint>.sgs`). Any future save-based route into the other 30
maps has to start from a `Continue` profile, not from a checkpoint of a different level.

**Measured 2026-11-30: the console route reaches the loader, and the loader does not return.** The route's stages
are literals in its own bodies (`tools/loadgame-refusals.py`, `inventory/loadgame_refusals.csv`: 68 literals, 15
stage markers), so an exec breakpoint on each marker is a named stage rather than an address. `acc4` armed thirteen
of them before typing `loadgame c_m02b_secondsymbol.sgs` (the rebuilt disc, md5 `a017b6a5…`, map index 12) and the
trace is: `compose` `0x136a40` at +28.2 s, `file-composed` `0x136b71` at +28.3 s, `travel-url` `0x136d96` at
+28.5 s, `browse` `0x137085` at +28.7 s, **`loader` `0x134d40` at +36.0 s** from `GameInfo.LoadSaveGame`'s call at
`0x00149402`, and `loader-open` `0x134eb1` at +36.2 s (`Loading save game: %s`). No COMPLETE (`0x13560e`), no FAILED
(`0x13567d`), no "no viewports" (`0x1356ba`) and no refusal fired in the remaining 140 s. Thirty seconds after the
submit the CPU samples are **6 of 6 in the kernel** (`0x80024a96`-`0x80024a98`) where `acc1`/`acc2`, which typed the
same command without breakpoints, sample user space -- so the kernel fall may be the load's or the instrument's, and
a single-arm control (`compose` only) is the measurement that separates them. What this settles: the route is a
travel whose payload is the `?loadgame=` URL option, the loader is reached in the travel's level eight seconds
after the submit, and the console route therefore *does* carry an acceptance boot -- 6.4's failure is inside the
loader, between the `Loading save game` log and its COMPLETE/FAILED return. Depth: `docs/systems/CHECKPOINTS.md`,
*The route reaches the loader, and the loader does not return*.

**Measured 2026-11-30, no boot: the interior is one gate and one success marker.** `tools/loadgame-loader.py`
(`make loadgame-loader`, `inventory/loadgame_loader_blocks.csv`) walks the loader `0x00134d40` as **122 basic
blocks in 745 instructions**: 62 calls (46 direct, 16 virtual), 15 pushed literals, one `ret 0x4` at `0x1356f5`
and three outcomes that all converge on it. Its head is the viewport gate (`0x134d60`, `[esi+0x30]` and
`[client+0x30]`), so `acc4`'s silence on the no-viewports literal excludes that refusal. **Exactly one call's
return is branched on to an outcome**, and it is an object load: `0x134f64` enters `0x00073660`, a `LoadObject`
wrapper whose string argument is the composed name; a null return jumps to FAILED (`0x135678`), a non-null one
falls into `0x134f74`, `Loading save game: POST LOAD INITIALISATION`, four instructions later. The loader never
calls `0x00134960`, the file-manager body a previous reading named as its read call -- the read is the object
system's. So the open question is one call: whether `0x00073660` returns, and whether the guest is still executing
when it does; the boot that answers it arms `loader-open` `0x134eb1`, the call site `0x134f64` and
`load-initialised` `0x134f7a`, not thirteen markers. `tools/loadgame-refusals.py` carries that marker as a stage
too, so its artifact is 15 stage rows of 68 literals.

**Measured 2026-11-30, no boot: the read behind that call is a name resolution, and the reader the page named is
dead code.** `tools/loadgame-readpath.py` (`make loadgame-readpath`, `inventory/loadgame_readpath.csv`) walks the
image's direct-call graph -- every `E8 rel32` whose site and target both sit inside a symboled body -- breadth-first
from the loader: **321 bodies within four steps** (24 / 88 / 108 / 100 by depth). Two facts close the
question the block census left open. The wrapper `0x00073660` has **one** `E8` site in the whole image (the
loader's `0x134f64`) and **no** stored dword, so it exists for this load alone; it returns null only for a
zero-length name (`0x7368f`) or when its read comes back empty (`0x736e7`), so the loader's FAILED log can fire
only *after* the read returns -- a silent load is inside it. And the only body in reach that pushes a
file-or-package literal is `0x00072b70` (1,529 bytes, entered at `0x736d4`): `PackageResolveFailed` `0x72c3e`,
`PackageNotFound` `0x72cec`, `FileNotFound` `0x72d39`, `FilenameToPackage` `0x72e31`, plus the separators `\ / : .`
it splits a name on -- a name resolution, not a file read. `0x00134960`, the file-manager body a previous reading
named as the loader's reader, has 0 `E8` callers and 0 dword references anywhere in the file and is unreachable
from the loader at any depth to four: dead code in this build. The next instrument is therefore `0x72b70`'s own
arms, not the loader's return.

**Measured 2026-11-30, two boots: the resolver returns, and a missing name never reaches the loader.** The two arm
sets are committed files now (`tools/xemu/arms/load-acceptance.tsv`, `load-interior.tsv`, read through
`SG1_BRK_FILE`), each pattern the instruction's own bytes and each occurring exactly once in `default.xbe` at the
site its row names, so the instrument outlives the run. On the overlaid disc at map index 12, with the same
schedule and four breakpoints in both boots: `loadgame nothere.sgs` (`accD`) arms `open`, `pkgmissing`,
`filemissing` and `alloc` and **fires none of them**, while the guest stays in user space, repaints 4,042 px after
the submit and still takes a console line afterwards (62 px typed, 17,084 px on that submit) -- so the console
route declines a name that answers no file *before* the loader, and the refusal arms cannot be reached by typing
one. The acceptance name (`accE`) fires all four: `resolver` `0x72b70` +26.2 s, `allocator` `0x6c8a0` +26.4 s,
`open` `0x134eb1` +35.1 s, `postcall` `0x736dd` +35.3 s. The wrapper `0x73660` has one call site in the image, so
the post-call firing 0.2 s after the `Loading save game` log is the **object call returning**: the load is not
stuck in `Core_UnObj`. Its first resolver hit is the travel's own level load, 8.9 s earlier -- with
`--brk-copies=1` a shared body reports only its earliest hit, which is why the checkpoint's own resolve is read
through the wrapper's site and not the resolver's. The guest then falls to the kernel (6 of 6 samples at +30 s,
dead console and pad), and `accD` shows that fall is the load's rather than the instrument's. **Measured 2026-11-30, one more boot: the wrapper returns the object, and the load stops inside `EndLoad`.**
With `tools/xemu/arms/load-far-side.tsv` on the same disc and schedule, `open` `0x134eb1` fires at +33.1 s and
`object-return` `0x7370a` at +33.3 s -- the typed wrapper's success path, reachable only after the resolver
returns non-null and the class check `0x77300` passes -- while `init` `0x134f74` and `failed` `0x135678` stay
silent for 150 s. The success path's next call is `0x66470`, and its own asserts (`GObjBeginLoadCount>0`,
`Obj->GetLinker()`, both `Core\Src\UnObj.cpp`) name it `UObject::EndLoad()`, the pass that walks every object
the load began and calls its linker's preload virtual. The guest falls to the kernel 30 s after the submit (6
of 6 samples, dead console and pad) and the control `accD` does not, so the fall is the load's and it sits
inside that preload loop. What remains is the loop's own arms (`0x66470`, `0x66560`, `0x6659e`, `0x73712`) and
then the HUD frame an acceptance load owes. Depth: `docs/systems/CHECKPOINTS.md`, *The wrapper returns the
object, and the load stops inside `EndLoad`*.

**Measured 2026-11-30, one boot and a block read without one: the pass runs and finishes; the checkpoint's `EndLoad` is inside it.** `tools/loadgame-endload.py` (`make loadgame-endload`, `inventory/loadgame_endload_blocks.csv`) reads `0x66470` as **156 instructions in 32 basic blocks**: only the last load of a batch reaches the pass (the count test at `0x664b9` returns early), the pending objects are copied out of `0x6c2194`/`0x6c2198` and sorted, and the walk calls the linker's preload virtual (`0x6659e`) for every object whose flags carry `0x200`, then a second pass (`FUN_00062f40` `0x665e1`) sweeps the copy. Boot `accG` arms `tools/xemu/arms/load-preload.tsv` -- seven arms, each one copy at its site: on an ordinary object load the pass fires `loop` `0x66560`, `preload-call` `0x6659e`, `preload-post` `0x665a1` and `postload` `0x665e1` **inside 0.5 s**, while the checkpoint's own load (`open`, +35.5 s) leaves `post-endload` `0x73712` silent for the whole 150 s window. Both exits of `EndLoad` land on `0x6664f` and return there, so a silent `0x73712` means the checkpoint **entered** the pass and did not leave it; the guest is 6 of 6 kernel samples from +30 s, and the body's only disc read is the preload. What is left is *which* of the pass's three calls blocks -- the copy/sort, the preload virtual or the second pass -- and the second armed window is now built and measured: `checkpoint-load.sh` takes `SG1_BRK_KEEP=1` and `tools/xemu/arms/load-preload-deep.tsv` arms the pass's copy, drain, sort, `Loading objects...` log, flag test, linker assert, post-load gate and both post-load calls, every pattern once in the image. Boot `accI` then read the pass in order, one stop per arm (`SG1_BRK_KEEP_STOPS=1`): the ordinary pass's copy, drain, sort, log, flag test, preload call and its return, gate and second loop land inside 1.1 s (+26.2 s to +27.3 s, one object in the list), and after the loader's `open` at +35.0 s the checkpoint's pass reaches the object's own post-load calls at +35.2 s (`+0x3c`) and +35.4 s (`+0x6c`) and then stops for the rest of the window. The gate those calls follow sits after the preload call, so a preload **returned**: the block is not the copy/sort and not the preload virtual, and what is left is the second loop's `FUN_00062f40` for a later object or the tail's package-slot sweep. A kept arm with no per-copy limit re-traps on its own address (`accH`, forty stops on `0x664bf`), which is why the trace needs `--brk-keep-stops`. What is still owed is the HUD frame an acceptance load owes, plus the checkpoint pass's last call. The focused trace is built and two boots spent it: `tools/xemu/arms/load-endload-tail.tsv` arms the second loop, its callee, both post-load slots and the tail's package-loop head and `+0x10` store, and `accJ` (two stops per arm) shows the tail **does** run on an ordinary load -- `package-head` +26.3 s, `second-loop` +26.5 s, `conditional-postload` +26.7 s, `package-slot-clear` +26.9 s -- while the checkpoint's pass after `open` (+34.2 s) reaches `0x665b1` at +34.6 s and `0x665bb` at +34.8 s and then has no armed labels left, because the ordinary load spent the budget first. The six-stop boot (`accK`) armed all seven and no arm fired, `open` included: its picture had already frozen before the load was typed and the pad revived it, so it is a control and not a reading. Both remaining calls are named statically: `FUN_00062f40` is `UObject::ConditionalPostLoad` (clears `ObjectFlags` bit `0x01000000`, calls the object's `PostLoad` in slot `0x24`, warns `%s failed to route PostLoad` when the callee did not set `0x20000000`), and the tail is the loaded packages' import-map sweep gated on `0x6c2100` -- entries at a 28-byte stride whose `+0x10` object pointer is zeroed when the object lacks flag `0x4000000`. Depth: `docs/systems/CHECKPOINTS.md`, *Two kept budgets*, and *The tail is an export-map sweep, and the second loop is the post-load dispatch*. Depth: `docs/systems/CHECKPOINTS.md`, *The pass completes on an ordinary load; the checkpoint's never leaves it*. **The second window is built and its first two boots are void for the host's reason.** `tools/xemu/arms/load-second-window.tsv` (sixteen arms, flown with `SG1_BRK_ARM_AT=30`) arms the whole back half after the travel's own pass and is censused -- 58 arms over 7 sets -- but `accM` and `accN` never reached the arming: the emulator stopped before its QMP socket existed, with an amdgpu `MODE1 reset` at 23:52:37 between the last good boot and the first of them. So the pass's last call is still unread, and the instrument is what the next boot spends (depth: `docs/systems/CHECKPOINTS.md`, *The second window is built, and its first two boots never reached the guest*).

**Addresses, with no boot (2026-11-09).** The registration table (`inventory/native_targets.csv`, `docs/NATIVE_VM.md`
*The registration table*) names both bodies: `GameInfo.SavePackage` is `0x00298bb0` and `GameInfo.LoadSaveGame` is
`0x00149370`. So the `0x0012xxxx` neighbourhood search is no longer the way in — these are the two functions to read,
and `0x001226a0` (the one body that references the wide string `LoadSaveGameInfo`) is where the save/load/check
module begins.

**Measured 2026-11-09, no boot: the load half is complete and the write half is a stub.** The registration table
(`inventory/native_targets.csv`) puts `GameInfo.LoadSaveGame` at `0x00149370`, a 237-byte exec that decodes its string
argument and calls the loader `0x00134d40` (2,472 bytes, the `[VL:LOADGAME]` log trail, returns 1 or 0).
`GameInfo.SavePackage` is `0x00298bb0`, 145 bytes: it decodes the same argument and stores **0** into the result
pointer — no call, no log, no writer — so `bool SavePackage(string)` answers false for both of its script callers
(`GameProfile.StartNewMatch`, `ContinueSinglePlayerGame`) and neither reads the result.

**A writer does exist, one address family over:** `UGameEngine_SaveGame` (2,278 bytes) is the routine behind
`[VL:SAVEGAME]: Saving game to file: %s` (literal `0x00509b50`, site `0x00138c7b`) — the counterpart of the loader —
and it has no direct call site, so it is dispatched rather than called. The `SaveGame Summary Names=%d Import=%d
Export=%d` literal (`0x004df8e8`, site `0x00070938`) is inside `Core_UnObjBas`'s 5,552-byte body, i.e. the exporter
is the engine's own package serializer. Depth: `docs/formats/sgs-checkpoint.md`, *The two natives, measured*.

**Answered 2026-11-09: the dispatcher is the engine's exec body, and the writer is a vtable slot.** The three
`PlayerController` commands are UnrealScript only — `NewSaveGame`, `QuickSave`, `CheckpointSave`,
`MapChangeAutoSave` and `MatineeAutoSave` each end in `ConsoleCommand("SaveGame <letter> <text>")`, so the write path
begins as a *console string*, not as a call. `FUN_00139d50` (4,829 bytes) parses it: `SAVEGAME` takes the letter
`A`/`C`/`M`/`Q` into four booleans and dispatches through `call [eax+0xec]` on the `GameEngine` object (`0x0013a5bb`),
and slot 59 of the `GameEngine` vtable `0x00509438` is `0x00138680` — agreeing with the one dword in the image that
holds that address (`0x00509524`). The load commands (`LOADSAVEGAME`, `LOADCHECKPOINT`, `LOADQUICK`, `LOADTRAVEL`) go
to `0x00136a40`, which composes the name and compares the `SAVEGAME`/`CHECKPOINT`/`QUICKSAVE` literals; the
`.sgs` strings are name-table strings with no `push` xrefs, which is why neither side was findable that way.
**The writer's name, measured 2026-11-09.** `0x00138680` labels the save (`Map Change` / `QUICKSAVE` / `CHECKPOINT` /
`SAVEGAME`, logged with the loader's own prefix) and then builds the file from one of five formats: `TRAVEL_%s`,
`Q_A_%s`, `C_%s`, `MATINEE_%s`, all followed by `%s.sgs`, or `%s_%s.sgs` for a manual save. The checkpoint format
reproduces all nine shipped `System/Profiles/DefaultProfile/*.sgs` names exactly. It then logs
`[VL:SAVEGAME]: Saving game to file: %s`, sets a saving flag at `+0x708`, and calls the engine serializer.
**Answered 2026-11-09: the writer's "next" is two artefacts, and the index row has its own address.** The
`Engine` / `Saving` literals (`0x004c7948`, `0x004df84c`, read from the instruction operands with
`tools/ghidra/ghidra_scripts/ExportLiterals.java`) are the arguments of a config **read** (`FUN_000584a0` →
`FUN_00058010`, which formats `%s%ssystem%s%s.%s` and calls slot `+0x10` of `0x005fbed4` with a `0x400` buffer) —
not a profile write. The `+0x708` flag is set to **2** at `0x00138c96` and back to **0** at `0x00138ebc`, on the
first element of the level's actor array, spanning the serializer call at `0x00138cf2`. The `[Saved Games]` row is
written elsewhere: the section name literal at `0x00515664` has three xrefs, all inside `0x001be5xx`–`0x001bfax`,
and the writer reaches that code through `FUN_001be720` (`0x00138d9d`) → `FUN_001be520`, which walks the profile's
array at `+0xa8` (count `+0x38`, names `+0x28`, descriptions `+0x34`) and writes one row per element. The shipped
index has 142 rows in four key shapes and **none of its files is present, while none of the nine shipped `.sgs` is
indexed** — the index is an April 2005 mission-7 session, the files are the writer's `C_<description>.sgs`.
**Answered 2026-11-30: the serializer's arity is seven, and the "cleans 16" was a partial cleanup.**
`tools/savegame-writer.py` (`make savegame-writer`, `inventory/savegame_writer.csv`) reads the call site and the
callee: `0x138cf2` pushes seven words and calls `0x0006f4b0` (`Core_UnObjBas`, 5,612 bytes), the callee's span
holds three `ret`s and all of them are plain `ret`s — the last at the span's last byte, `0x70a9b` — and a plain
`ret` pops nothing, so the seven pushed words are the arguments and the caller's `add esp,0x10` reclaims four of
them, the rest riding on the stack until its own `mov esp,ebp`. **Still open:** whether slot `+0x34` is a
`SetString` (its receiver is a config object whose class is not in any shipped table).

**Corrected 2026-11-09: `0x001226a0` is not a reader, and the native half has no hole.** That 7,486-byte body is the
engine's **startup name table** — 290 wide literals, one `FName` construction each, each stored into its own global
across `0x007aae9c`–`0x007b5dbc`, in alphabetical order from `Accept` to `ZoneChange`. `LoadSaveGameInfo` is row 118
of 290 (`0x00505b14`, site `0x0012318a`), between `LIPSincAnimEnd` and `Login`. After the names the body resolves the
`Engine` and `Core` packages, walks the global class array running the registration step with flag `0x2002`, and logs
`Unreal engine initialized`. So the earlier "the save/load/check module begins here" was an artefact of the
literal-xref route: every engine name appears once in this table, so the body an xref finds is always the one that
looks like it starts that subsystem. The whole path is the loader `0x00134d40`, the writer `0x00138680` and the
profile writer `FUN_001be520`; what remains is the writer's serializer arity, not a missing reader. Depth:
`docs/formats/sgs-checkpoint.md`, *Not a reader*.

**Measured 2026-11-14: the loader composes a rootless path, and the device segment is empty.** The loader's three
joins are the device string, a profile and the name the console typed; the device goes through `FUN_001be350`, which
special-cases `L"defaultdevice"` and asks the file manager (singleton `[0x005bf514]`, vtable slot `+0x38`) for the
device path before appending `\`, `L"Profiles"` and `\`. That slot, `0x00034210`, is 33 bytes whose whole body
constructs the empty string, so the prefix is exactly `\Profiles\<profile>\` and the device name never reaches it;
26 sites across the save/profile module push the same literal, so this is the module's root rather than the loader's
quirk. The disc keeps all twelve save/profile files under `System/Profiles/<profile>/` -- the same tail, one `System\`
short -- and `DefaultProfile` appears in no wide literal while the only save-directory literal is `..\Saves\` and the
inis carry `SavePath=..\Save`, which exists nowhere in the dump. **Still open:** the file manager's base directory,
which decides between a resolved path that fails inside the level and the loader's own `FAILED` branch; the `System\`
literal at `0x004c9790` is stored at `0x00149603`, inside no committed function. Depth:
`docs/systems/CHECKPOINTS.md`, *Where the loader looks*; `tools/save-path-compose.py --check` is dump-free.

**Answered 2026-11-14: there is no base directory to read, and the object the chain asks is an error file manager.**
The `System\` literal at `0x004c9790` is pushed from eight sites and every one is inside a mapped function (`0x00149602`
is `execGetMapName`, `0x00149460` + 2,223 bytes -- the "inside no committed function" reading came from an address one
byte past the push), so it is a caller-side prefix, not a directory the loader inherits. The singleton the chain asks
(`[0x005bf514]` -> `0x005c1a0c`) carries vtable `0x004d2fd0`: 25 slots, `FFileManagerError_CreateFileReader` and
`_CreateFileWriter` at `+0x04`/`+0x08` (log and return 0), `-1` at `+0x0c`, sixteen bodies of eight bytes or less, and
no slot that answers a directory. The only other path-shaped slot, `+0x3c` (`0x00034240`), returns a drive-qualified
or separator-leading argument verbatim and asks the device getter only for a path that is not rooted, so the loader's
`\Profiles\<profile>\<name>` is passed through untouched to `LoadPackage` (`0x00073660` -> `Core_UnObj`, flags
`0x1088`). **Answered 2026-11-30: the root-relative name is not a question the object system can fail on, because the root
never reaches it.** `tools/loadgame-resolver.py` (`make loadgame-resolver`,
`inventory/loadgame_resolver_blocks.csv`, `inventory/checkpoint_names.csv`) reads the resolver `0x00072b70` as 86
basic blocks with a verified table of 31 arms: the name argument is copied into a 256-wide-character buffer
(`FUN_00036c60`, bound `0x100`), `_wcsstr` skips `\`, `/` and `:` until only the last path segment is left, and
then `.` truncates the extension. `\Profiles\<profile>\C_M02B_Secondsymbol.sgs` and the bare file name derive
the **same** package name, for all nine shipped files, so a load's root-relative prefix is shaped away before the
package lookup and no reader ever sees it. The read call the earlier note nominated, `0x00134960`, is dead code in
this build (0 call sites, 0 dword references); what the loader's one call enters is this resolver, and the 2026-11-30
trace puts the guest inside it or after it, not inside a file read. Depth:
`docs/systems/CHECKPOINTS.md`, *What the build's own path strings name*; `tools/path-literals.py --check` is dump-free.

**Answered 2026-11-30: the lookup behind the shaped name is a `System\` file search, and it cannot reach a
checkpoint.** `tools/loadgame-filetable.py` (`make loadgame-filetable`, `inventory/loadgame_filetable_blocks.csv`,
`inventory/loadgame_file_search.csv`) reads the body both refusals call (`FUN_0005a020`: 722 instructions, 113
blocks, 30 verified arms) and the wrapper in front of the resolver (`0x00073660`): the wrapper ORs `0x1088`
(`NoFail`/`NoRedirects`/`NoStub`) into the caller's load flags and inherits the rest, and `PackageNotFound` is
logged only when the caller's `0x20` (`LOAD_NoWarn`) is clear (`0x72c83`) -- so that arm can be taken silently and a
boot has to arm `0x72cec` rather than wait for the line. The file body frames the name against `.dll`, a
`%08X%08X%08X%08X` key and `-`/`_` variants, searches `System\<name>*` (one pass: the second needs a prefix at
`0x5fdef0` that is in no section of the image), and answers 1/0 from three returns without opening anything.
Against the disc, 18 of 18 package names answer their own `System\<name>.u` and 0 of 9 checkpoint names answer
anything: the nine live in `System/Profiles/<profile>/`, two directories below the root that search enumerates.
Depth: `docs/systems/CHECKPOINTS.md`, *What the object load asks the file table for*.

**Sharper again 2026-11-14: 157 virtual calls reach that object and 120 of them land on a body that answers a constant.**
`tools/fmgr-dispatch.py` resolves every `call [reg+disp]` whose receiver is `ds:0x5bf514`: 17 of the 25 slots are
called, `+0x04` (`FFileManagerError_CreateFileReader`) has 20 sites and `+0x08` 10, and one of the twenty is
`0x0013499b` in `UGameEngine_InitSpecial`, so the save module asks for a reader and gets NULL. The resolver `+0x3c` has exactly
one caller (`0x002931dd`, `FUN_00293100`) and it is not the save chain. **Now open:** which object the global holds at
runtime -- its `.data` initializer is `0x005c1a0c` (the error table), and the only write to it in `.text` (`0x00169e3`)
stores a frame-local address from `0x00169d2` in the function that logs `Starting Engine`. Depth:
`docs/systems/CHECKPOINTS.md`, *What the file-manager table is asked for*.

**Answered 2026-11-14: the live value is a frame local of the initialiser, handed in as an argument.** `Core_UnMisc`
(`0x0005a990`) has exactly one caller, `0x00012b7d` in `Core_UnObjBas` (`tools/call-census.py --target 0x0005a990`), and
the value it stores into `[0x005bf514]` is that call's **seventh** argument: three SEH pushes precede
`mov eax,[esp+0x28]` at `0x5a99e`, and the site pushes `[ebp-0x954]` there (`0x12b4c`). The same call re-points three
neighbours -- `0x5bf510` from arg3 `0x0059ed68`, `0x5bf500` from arg4 `0x005bf3ec`, `0x5bf504` from arg5 `0x005bf3f0` --
so the initialiser installs a set of pointers, and only the file manager's comes from the frame. That slot is never
written inside `Core_UnObjBas` (all eight references are `lea`), so the object is built through calls that take its
address, and the `.data` initializer (the error table) describes the state *before* that call. **Still open:** which
class the frame object is -- answered in the note below.

**Answered 2026-11-14: the initialiser builds a file manager with a vtable no script class owns.** The first receiver of
the frame local is `0x128ff` (`lea ecx`, `call 0x1a3b0`), and that constructor stores its table at `0x1a3c2`:
`0x4c8db8`. The table is not in `inventory/xbe_class_tables.csv` -- its only dword reference in the whole image is that
store -- and against the static error object's `0x4d2fd0` it overrides **13 of 25** slots, including `+0x04`
(`CreateFileReader`, `0x0001d290`), `+0x08` (`CreateFileWriter`, `0x0001d6d0`) and the device resolver `+0x38`
(`0x0001c4f0`), and its constructor builds a `Z:\Cache` string beside the object at `+0x4`. So the "asks for a reader
and gets NULL" and the "device path is the empty string" findings describe the `.data` fallback, not the object the
initialiser installs. **Still open:** whether that frame object is alive when the loader runs, which is the
initialiser's exit path rather than another table. Depth: `docs/systems/CHECKPOINTS.md`, *Which class the initialiser
builds there*; `inventory/fmgr_live_vtable.csv` (`--live`, dump-free `--check`).

**Answered 2026-11-14: the file-manager global is installed twice, both times from `main`'s frame.** The containing
function of both stores is the process's own entry body -- one CRT call site at `0x33f2ff`, one `ret`, and the
`Starting Engine` / `Launching map` / `Entering Loop` literals -- so the frame outlives every game call, and the `.data`
object `0x005c1a0c` (table `0x004d2fd0`) describes only the image before it runs. The second store (`0x169e3`,
`[ebp-0xb0]`) comes after the `0x4c8db8` object and immediately before `Starting Engine`, so the engine phase runs with
an object nothing builds -- `0x6c750` writes nothing through `ecx` and only walks the object array at `0x006c2188`,
so the second install is a teardown of the file layer, not the engine's install. The loader `0x00134d40` and
`GameInfo.LoadSaveGame` `0x00149370` never read the global at all; the load path reaches it one call deeper (`0x001347d0`, `0x00134960`), and the save side reads it
directly (writer `0x00138680` once, serializer `0x0006f4b0` three times). Artifact `inventory/fmgr_installs.csv`.


**The purge over the array at `0x006c2188` cannot select a different object, and its `[+0x498]` byte is a class
flag.** `0x77210` answers its own argument on every path (one `ret`, `mov eax,edi` before it, `edi` written once from
`[esp+0xc]`), so the per-element call in `0x6c750` can only log the literal at `0x4d43dc` -- it cannot substitute one
element for another, and "which element does the file layer get" has no second answer. The array itself is one
`TArray` (data `0x006c2188`, count `0x006c218c`, capacity `0x006c2190`): two push sites behind a capacity check
(`0x0005283e`, `0x0005311e`) and one clear that zeroes count and capacity together (`0x00069c38`). Its elements are
containers with a filter field at `+0x28`, two record tables (`+0x7c`/`+0x80` by `0x1c`, `+0x88`/`+0x8c` by `0x24`),
an object at each `0x24` record's `+0x1c`, that object's class at `+0x24`, and one byte of the class at `+0x498`
tested for its sign -- import and export tables with a linker root, not a file-manager slot. **Answered 2026-11-14: the byte is bit 7 of `UClass`'s class-flag dword, and the dword's top bit is not
reachable from it.** The word is the class flags: `Core_UnClass`'s constructor (`0x00039641`) inherits
`super->[+0x498] & 0x0e0f86ec` into `this->[+0x498]`, the registration overload `FUN_0003af60` `or`s the two
compiler bits `0x12` (both outside that mask) into it, and the purge's `mov cl,[eax+0x498]; test cl,cl; js`
therefore gates `0x80`. One shipped class carries that bit -- `UPreview.UPreviewMapListClient` -- so over the 18
packages the gate can drop nothing else, and the save chain never depended on it: the global is set from
`main`'s frame slot at `0x169e3`, not from an element of this array. Artifact `inventory/class_flag_word.csv`,
tool `tools/class-flag-word.py`; its 109-reference census supersedes the 93 counted here (the earlier pattern
missed the mod=10 forms whose base register is not `eax`).

**Answered 2026-11-14: every masked test of the word is a branch on something's class, and the five inheritable
bits the pinned reader cannot name are all read.** `tools/class-flag-readers.py` decodes each of the 29 masked
tests in the image -- operand width, the `Jcc` that consumes the flags, and what each edge does (`zeroes`,
`returns`, `calls`, `continues`) -- so the answer a bit selects is measured rather than named. `0x8000` has one
reader (the collector at `0x00067641`, whose set edge skips the object), `0x10000` three, `0x20000` two,
`0x40000` one (the name-hash walk at `0x000630e2`, which returns the object only when the bit is set), and
`0x80000` five. Bit names stay with the pinned reader: where it has none, the doc reports the behaviour and the
carriers, not a `CLASS_*` spelling. Artifact `inventory/class_flag_readers.csv`; page
`docs/systems/CHECKPOINTS.md`, *What each class-flag bit's readers do with the answer*.

**Answered 2026-11-14: `0x80000` reaches a class at runtime through the registration, and the store this entry
nominated is dead code.** `tools/class-flag-stores.py` lists every instruction in the code sections whose
displacement is `0x498` -- 136 sites, 13 of them writes -- and resolves where each written value comes from. Only
three of those writes touch the class flag word: the constructor's `and` with the build's inherit mask
`0x0e0f86ec` (it can only drop a bit), the registration at `0x0003af99` (`argument | 0x12`, i.e. the caller's
own word), and `0x0003c49d`. That last one is the store named here: its body starts at `0x0003c430`, a start no
function table in the image has and which the image's own `int3` padding gives, and it is a twin of the
registration -- same `Class` table `0x004d4870`, same `+0x49c` zero, same `or 0x12` -- that **nothing in the
image references**: 0 direct `E8` call sites over every code section and 0 dword references over every section.
So the route this entry proposed does not exist. The bit arrives another way: the registration passes its
caller's flags word through, and of the 317 flags arguments this decoder resolves at its 493 call sites one is
exactly `0x80000` -- the body at `0x0003b0fc`, which registers `Function` (its assert is `ReturnClass` at
`UnClass.cpp:0x6c2`) and builds a class whose word is `0x80012`. That class is not one of the 2,319 the packages
ship (this build's `Core.u` carries 7 script classes; the engine's are native), which is why the corpus reports
no carrier: `0x80000` is live, and a class's flag word is the registering caller's word plus the two compiler
bits, not something the loader composes. Artifact `inventory/class_flag_stores.csv`.

**Answered 2026-11-30: the reference question this entry opened is the format's own index space, and a load binds by
name.** 40% of a checkpoint's rows are `ObjectProperty`, and how one of those values names an object was the blocker on
both reading and writing a save. `tools/checkpoint-refs.py` (`make checkpoint-refs`, artifacts
`inventory/checkpoint_refs.csv` and `inventory/checkpoint_files.csv`) decodes every one of the 7,272 object tags in the
nine shipped files: **5,427 resolve to an export of the same file, 106 to a `Class` import, 1,739 are zero, and none is
out of range** — so the value is a compact index into the checkpoint's own object list (positive = export, 1-based;
negative = import; 0 = `None`), never a name, never a four-byte index, and only one or two bytes wide (6,448 and 824)
because the tables it addresses are at most 113 imports and 245 exports. The targets are checkable, which is what makes
the census evidence: all 1,407 `Level` references answer the file's own `LevelInfo` export, all 1,407 `PhysicsVolume`
references are zero (the level's default volume is not written), and `KParams` → `KarmaParams*`, `Team` →
`UnrealTeamInfo`/`SGTeamRoster`, `Squad` → `SQUAD_*`, `Leader` → `Mover`, `Owner`/`Base`/`Instigator` → pawns and
weapons. Since no reference names anything outside the file, a load has to bind the file's export table onto the loaded
level, and the binding is the **name**: 664 of the 1,776 exports carry a name that occurs in their mission's `.unr` and
all 664 carry the same class there (0 exceptions in 9 of 9 files), while the residue of 1,112 is the classes a level
does not place (`*Ammo`, `FragGrenade`, `*Attachment`, `KarmaParams*`, `TeamPlayerReplicationInfo`,
`TriggeredCondition`, `SVehicleTrigger`) and must be constructed. The same comparison names each file's mission without
trusting its file name (82 names shared with `M02A` against 52 with the runner-up; 86 with `M12A` against 41), and the
per-file count settles the shape of a load: 114–245 objects against a map's 1,210–4,783 means the level is built from
its `.unr` and the snapshot applied, not restored wholesale. **Answered 2026-11-30, below:** the loader `0x00134d40` is the binder — it rebuilds the level's actor array and then raises `PostLoadSavedGame` per actor — and the file's export order is not a construction order (1,222 of its 5,427 export references point forward). Depth:
`docs/systems/CHECKPOINTS.md`, *How a checkpoint's references resolve*; `tools/checkpoint-refs.py --check` is dump-free.

**A measurement note the format's own total had wrong:** the nine files total **390,706 bytes**, which is what
`inventory/extensions.csv` has always counted; `docs/formats/sgs-checkpoint.md`'s total row read 391,106 (400 high) and
its nine per-file rows were the right ones.


**Answered 2026-11-30: the bind is the loader's own pass over the level's actor array, and both load events are
raised by the loader.** `tools/load-binding.py` (`make load-binding`, artifacts `inventory/load_binding_calls.csv`
and `inventory/fname_globals.csv`) decodes a body straight from the image, so the load path's request list is
measured rather than decompiled: the loader `0x00134d40` makes one package open (`FUN_00073660`, the
`LoadPackage` wrapper, at `0x00134f64`), tests the pointer it returns and drops it, and then rebuilds
`[level+0x2c]` from the level's non-null actors whose `byte [actor+0x78] & 1` is clear, validating each with
`FUN_00063cb0` (its own literals: `Invalid object index %i`, `Empty slot`, `Other object in slot`) and logging
`[VL:LOADSAVE]: Invalid reference to actor: %d` on a failure. `PostLoadSavedGame` is dispatched afterwards, per
surviving actor with `byte [actor+0x3c] == 2` (`0x001350df`), so the script event is a callee and cannot be the
binder. `LoadSaveGameInfo` is row 118 of the 290-name startup table and `PostLoadSavedGame` row 176 -- rebuilt
from the body, the table reproduces both rows `PLAN.md` states -- and each name is read as its own global
(`0x007ab180`, `0x007aafd8`), resolved by `FUN_00062ff0` (`Failed to find function %s in %s`) and called at the
receiver's `+0x10`, which is *not* `ProcessEvent`'s `+0x54`. The file is opened after the loader has already
walked the level's actors and none of its 13 literals is a map name, so a checkpoint load takes **no
map-parser path** when the level is resident. Depth: `docs/systems/CHECKPOINTS.md`, *Where the bind happens*.

**Answered 2026-11-30: the 1,112 residue objects cannot be constructed in the file's order, because the file
has none.** The reference walk now records each target's position relative to its holder
(`inventory/checkpoint_order.csv`, `make checkpoint-refs`): of the 5,427 export references 4,091 point backward,
**1,222 point forward** and 114 are the holder's own index, the longest jump 232 exports; the residue subset
alone is 3,168 references with 984 forward. One pass in export order would name objects that do not exist yet,
so construction is reference-driven -- the linker's on-demand index-to-object path -- and the loader creates
none of them.

**Answered 2026-11-30: `FUN_00063cb0` is the object-array self-check, and its arity is none.** Bounded
by the span `symbols/xbox_functions.csv` gives it (359 bytes) instead of a fixed sweep, the body has
five plain `ret`s and reads **no stack argument** — `this` in `ecx`, the answer in `eax`, `__fastcall`.
It rejects a null object, an index outside the object array (count `0x006c21b4`, base `0x006c21b0`) and
an empty slot, and answers 1 only when `objects[this->Index] == this`, naming the object's class through
`[this+0x24]+0x20` in its `This is: %s` lines. The loader's per-actor test is therefore "is this pointer
still the object its own index slot names" — a live actor can fail it — and "the sweep mixes in two
neighbours' `ret imm16`" was the 0x1800-byte read's fault, not the body's.

**Answered 2026-11-30: the residue is constructed through a class-valued property, and the console route cannot
carry the acceptance.** `tools/checkpoint-residue.py` (`make checkpoint-residue`, artifacts
`inventory/checkpoint_residue.csv` and `inventory/checkpoint_residue_classes.csv`) splits the nine files the way the
reference census does -- 664 exports name a map object, **1,112 over 86 classes are residue** -- and reads each
residue class's *name* out of the shipped tree in five forms. **720 of the 1,112 (61 classes) are named by a
class-valued property in another class's `defaultproperties` block** and built by that class's generic
`Spawn(<property>)`: `Controller.PostBeginPlay:663` for `TeamPlayerReplicationInfo`, `Inventory.AttachToPawn:84`
for attachments, `Weapon.GiveAmmo:1067`/`StargateWeapon.GiveAmmo:1218` for ammo (55 of the 61 have such a site in
the naming class or an ancestor). 196 (15) come from a `class'X'` literal, 24 (1) from a `"Pkg.X"` string, 59 (1)
from a declared property type (`Actor.KParams` is `KarmaParamsCollision`), 55 (3) are cast-only, and **58 (5) are
named nowhere** -- `KarmaParamsSkel` 45, the three `FORMATION_*` classes 10 and `StaffCannon` 3, whose constructors
are native. 214 of the 1,112 are pointed at by no tag inside their own file. The acceptance boot that followed
(`docs/systems/CHECKPOINTS.md`, *The first acceptance boot*) stalled the guest before any checkpoint file was
opened, on the shipped disc exactly as on the rewritten one: after `loadgame` the 128 MB guest dump holds 0 copies
of the rewritten `ZZRULE17` (ASCII or UTF-16) and 0 of the file name, so what a *loaded* file does is still open.

**Still open:** the name of the `Actor`-side dword the gate's third refusal tests. `tools/gate-field-owners.py`
(`inventory/gate_field_owners.csv`) settles its *owner*: nine of the eighteen sites are methods of an `Actor`
subclass whose deepest common ancestor is `Actor`, so it is an `Actor` displacement and the gate reads the level
actor's copy (`docs/systems/CHECKPOINTS.md`, *Whose `+0x548` the gate reads*). The `+0x10` slot is named since
(`+0x10` is the two-argument `ProcessEvent`), and the write half's selection rule is measured: the delta against
the class default, with the map's own block as the witness (`docs/systems/CHECKPOINTS.md`, *The map's block for the
same actor*). The next instrument for `+0x548` is a guest read of the `Actor` class's property list, because the
packages carry the property names and no offsets.

## U6. Two shared helpers named from their own strings; the third is still `FUN_*`, and the four game bodies are identified

**Observed.** In the 43 functions of the `stargategame`/`stargatevehicles` modules, `FUN_00058a30` is
called by every one of them as `(expression, file, line)`, and `FUN_000340c0`/`FUN_0003af60` by 40 of
them, at the site that constructs a class from `(name, outer, object size, flags)` literals. Those three
unnamed functions were the reason the modules read as `FUN_*` soup. Three of the 43 do not follow the
registration pattern at all — the `StargateCar` physics body (`0x00311520`), two `SGCameraEffects`
bodies (`0x00316b10`, `0x00318060`). A fourth, `0x003107b0`, *does* follow it; what it lacks is a
literal the decompiler would print (below).

**Named 2026-10-24, from the strings each one logs.** Both names are recorded in
`symbols/xbe_overrides.csv` with their evidence; nothing was inferred from a guess.

| address | name | evidence |
|---|---|---|
| `0x00058a30` | `appAssertFailed` | 67 bytes. Wide literal `"Assertion failed: %s [File:%s] [Line: %i]"` (`0x004dafb0`) is the format it logs; **2,432 direct call sites**, every one passing `(expression, __FILE__, line)`. |
| `0x000340c0` | `FMallocError_Malloc` | 29 bytes. Logs the wide literal `"Called %s before memory init"` (`0x004d2ecc`) with `"appMalloc"` (`0x004d2f08`) and returns 0; **961 call sites, all `call [reg]`**, i.e. reached through a pointer, which is what an allocation entry point looks like before `GMalloc` exists. |

What the assert helper does is now measured rather than assumed: it converts the expression and the file
name to wide strings through `0x00058740` (a scratch converter with a `0x400` cap that bumps a 256-slot
block allocator at `0x00637e90`), passes both plus the line to `0x000574d0` (formats into a `0x1000`
stack buffer with `vsnprintf` at `0x003e5cc4`, checks the log-suppression globals at `0x006be0c8`/
`0x006be0dc`, then dispatches through the output device's vtable), and **returns** — there is no `int3`,
no abort and no debugger break in the body, so `check`/`verify` here logs and continues.

**`FUN_0003af60` is classified, and its name is a decision the image does not make (2026-11-10).**
Measured: 273 bytes, **493 direct call sites**, installs the **`Class`** class table (`0x004d4870`, object
size 1312), `or`s `0x12` into the flags at `+0x498`, clears `+0x49c`…`+0x51c`, stores 13 parameters at
`+0x4a0`…, returns `this` with `ret 0x34` (52 bytes of stack arguments), and starts by calling
`FUN_0003a5f0` (125 bytes, itself a `UnClass.cpp` body). `tools/class-ctors.py` puts it in the population it
belongs to (`inventory/class_constructors.csv`): `Vtbl_Class` is installed by **four** functions —
`0x0003ad20` (no stack arguments), `0x0003ae30` (a parent class, 4 bytes), `0x0003af60` (the registration
overload) and the deleting destructor `0x0003dbd0`. `ctor_Class` therefore goes to `0x0003ad20`, the
constructor the `Class` registration itself reaches, and `0x0003af60` is **a second constructor of the same
class**: it constructs a script class's `Class` object from the registration's own data, which is why all 493
registrations call it. An overload has no name in the image, and `docs/CONVENTIONS.md` forbids numbering one
into the map, so it stays `FUN_0003af60`. That answers U6's question — *what to call it* — as far as the
build can: the class is settled, the role is settled, the name is not the image's to give. (`docs/NATIVE_CLASSES.md`
counts the 915 constructors and destructors that do earn names.)

**Closed 2026-11-10: `0x003107b0` is `ucpp_Register_GoauldDrone`.** Its constructor call does carry the
class name -- the decompiler printed that argument as `&DAT_0053b42a`, and a reader that trusts the text
took the label for "no literal". One VA read settles it: `0x53b42a` holds the UTF-16 `L"GoauldDrone"`, the
dword pushed at `0x00310806`, and the body then asserts `ReturnClass` at
`...\stargatevehicles\src\GoauldDrone.cpp:5` exactly like the other stubs. Object size 2,532, the
fortieth row in `symbols/xbe_overrides.csv`. `tools/ucpp-registrations.py --xbe` reads the class name from
the call site's own pushed immediates whenever the decompiled text renders fewer than two literals, so no
body can be written off for what the decompiler declined to print.

**The three real game bodies are described the same way, by their assert seams.** Each calls the assert
helper at its own source line, and both the expression and the `\<Module>\Src\<File>.cpp` path are
immediates the same reader resolves: `0x00311520` asserts `Mesh` at `StargateCar.cpp:190` (three seams in
the body), `0x00316b10` `DOFResourceRefCount > 0` at `SGCameraEffects.cpp:140`, `0x00318060`
`SharedPixelShaderDOFMaterial == NULL && BlurTargets.Num() == 0` at line 119. A third `SGCameraEffects`
body outside the 43, `0x00318140`, asserts `DOFResourceRefCount == 0` at line 162 -- all three read the
counter at `0x007b93f8` -- so "not a registration stub" here means the depth-of-field resource counter and
its constructor/destructor, not unclassified code.

**One extractor bug came out of this and matters more than the row.** `appAssertFailed` was named from its
own literal (above), the export prints the name, and the extractor was still pinned to `FUN_00058a30`: it
matched no assert at all and reported **0 registration stubs named** against 40 bodies that each hold one,
silently, because its only other output is a list of "left unnamed" bodies. It now accepts both spellings,
and `--check` drives them both.

**Call-site census (measured).** `tools/call-census.py` over the Ghidra export: `appAssertFailed` has
**2,432 call sites** in `build/ghidra/evidence/calls.tsv` (2,245 of them from 1,270 distinct callers
after the census collapses repeated sites), spread across the engine's own modules (Core/UnTemplate
731, Core/UnMath 136, Core/UnObjBas 115, Core/UnClass 107, Engine/UnActor 100, Core/UnObj 76,
Engine/UnChan 71, unnamed 60, Gui/UnGUI 32, Engine/KFarfield 31). A helper called from a third of the
binary's functions is not script-specific glue.

## U7. How `GNatives` is populated, and how to read it

**Observed.** `GNatives` is at `0x006313e8` with `EX_Max` = 4,096 entries, in the part of `.data` the
image does not initialise — the file contains no slot bytes (`docs/NATIVE_VM.md`). Startup fills all
4,096 slots with one default stub (`0x000404a0`, the `rep stos` in one of the static initialisers) and
then patches individual slots: 233 `mov [slot], reg` write sites are visible statically, 776 places call
a fixed slot directly (`call [slot+N*4]`), and 1,428 places index it (`call [slot+reg*4]`), covering 256
distinct slots.

**Why it matters.** 4.4 — naming natives from the script's `native(index)` declarations — needs
`index -> address`. Without it, the 274 declared indices can be named but not located, and the 523
index-less declarations (U1) stay unexplained.

**Options, none tried yet.**

1. **Read it from a running build.** The prototype already boots in xemu to the main menu
   (`docs/XEMU.md`). With the symbol map loaded, dump the 16 KB array at `0x006313e8` from guest memory
   once the engine has started; that is the whole table, one command.
2. **Follow the write sites.** The 233 `mov [slot], reg` sites are inside initialisation code that knows
   both the slot number and the function it stores, so disassembling them yields a partial static map.
3. **Trace the interpreter.** Break at `0x0003a0a7` and record `(iNative, GNatives[iNative])` while the
   menu runs; script-visible behaviour then pairs an index with a body.

**Resolved 2026-10-23, partly.** Option 1 was taken: a 16 KB dump over the xemu GDB stub at the main
menu gives 356 registered slots (3,740 still hold the startup default `0x000404a0`), all 356 distinct
and inside `.text`, and **all 273 declared indices are present**. `inventory/gnatives_slots.csv` and
`symbols/xbe_dispatch.csv` carry the map; `docs/NATIVE_VM.md` has the validation and the procedure.

**Option 2 is measured too, and it is a validation rather than a substitute (2026-11-10).**
`tools/gnatives-writes.py` scans the image for the two store forms that name an absolute slot and resolves each
`mov [slot], reg` value through the pointer table the preceding instruction loads from: **233 store sites, 233
different slots, and all 233 store exactly the address the runtime dump holds there** (`0 slots the dump does not
have`). The **123** runtime slots with no static store are registered through `mov [ecx+eax*4], edx`, which encodes
no absolute address -- so a store scan can see two thirds of the table and can never see the rest
(`docs/NATIVE_VM.md`, `inventory/gnatives_write_sites.csv`). A partial static map used to be one of the three ways
this entry could have been closed; it is now a check on the way it was closed.

**The blind 123 are mostly records, not unknown (2026-11-10).** The store scan's blind spot is answered from
`.data`: **113 of the 123** storeless slots hold the body of a `{pool name, body}` record, so those slots are filled
by a walk over the record block rather than by a per-slot store (`tools/gnatives-records.py`, `make
gnatives-records`, `inventory/gnatives_records.csv`). Ten are left -- 302, 333, 384, 385, 501, 503, 509, 511, 528
and 561 -- each with its body present in `.data` but not as a `{name, body}` record. The rest of the entry stands:
83 registered slots have no declarer, and a full map still waits on a dump after a mission load.

**Closed 2026-11-10: the storeless 123 are per-entry stubs, and the ten are in them.** A store scan cannot see
them because the write is `mov [eax*4+0x6313e8], edx` inside the registrar at `0x46c60`, reached from a stub that
pushes `&body` and **the slot index as a literal**: 123 stubs, one per storeless slot, and all 123 store the value
the guest holds there (`tools/gnatives-stubs.py`, `make gnatives-stubs`, `inventory/gnatives_stubs.csv`). 233 + 123 =
**356 of 356** live slots, so every slot's index is in the image and the static map is complete up to a name. The ten
the record pass left -- 302, 333, 384, 385, 501, 503, 509, 511, 528, 561 -- are in the same set, with their stub
named in the artifact; what they lack is a script declarer, not an address. The mechanism above is corrected
accordingly: the 123 are stub-registered, not filled by a walk over the record block, though the record table does
carry most of the same bodies for its own purpose.

**The other half of the registration file is measured too (2026-11-10).** 467 further stubs push `-1` where the
indexed ones push a slot: 467 distinct bodies, 467 distinct `{name, body}` records (no name twice), **0** bodies
shared with the indexed set and **0** in the live table -- the registrar returns for `-1`, so these are the
name-resolved natives, and 467 of the 523 index-less declarations have one (`tools/gnatives-name-stubs.py`, `make
gnatives-name-stubs`, `inventory/gnatives_name_stubs.csv`). The 56 without a stub are Object 41, BrushBuilder 13,
MaterialFactory 1 and UPreviewSkinnedButton 1.

**The 56 are settled, and none of them is missing from the registration file (2026-11-10).** They use the
build's other two channels rather than a gap: **41 of them are `Object`** and carry a `{name, body}` record, which
is what the `int%sexec%s` lookup binds from (U1) -- `Object` is the one class registered through the store table, so
all 230 of its live slots are store-filled, 0 of its 160 indexed natives has a stub and just one of its 42
index-less declarations has a `-1` stub; no stub for the rest is the class's normal state. The other **15** are
`Editor` (13 `BrushBuilder` + 1 `MaterialFactory`) and `UPreview` (1 `UPreviewSkinnedButton`), and the image carries
**no** occurrence of those class names, their functions, or any `int<prefix><Class>exec<Function>` literal for them
-- `Editor` and `UPreview` are the only two packages with 0 of their declarations bound by name, and both sit in
`System/Default.ini`'s `EditPackages` and in no runtime package list, so the shipped build never loads them
(`tools/native-channels.py`, `make native-channels`, `inventory/native_channels.csv`). All 508 declarations that have
a binder literal have it in the image. The same run removed a fabrication in `tools/native-reconcile.py` that had
listed `UPreview`'s two records as `text-missing` against a literal it invented; they read `record-unbound` now.

**Corrected 2026-11-15, no boot: the 15 are 14, and the fifteenth is not a declaration.** `native_channels.csv`'s
join asked which channel carries a row and never whether the row is a native at all, so `UPreview`'s single
index-less entry sat in the unbound population on the strength of `natives.csv`. The tool now joins
`inventory/native_record_check.csv`'s `record_native` column (the row's own `Function` flag word) and writes a
`declaration` verdict: **522 of the 523 rows are natives the image holds, 1 is not** --
`UPreview.UPreviewSkinnedButton.SetRenderInfo`, payload `0x00020002` (`Defined;Public`). So the unbound half is
**14 `Editor` declarations** (13 `BrushBuilder` + 1 `MaterialFactory`, in a package no runtime list loads) plus that
one artifact row, `UPreview`'s real residue is 0, and the 523-row population is 522 declarations.

**The slots no package declares are token bodies, and their registration was never in doubt (2026-11-10).** Slots 66,
67 and 68 are the only store-written `GNatives` entries below the native band, and every store site's setter spells its
index at `0x006353e8` (231 of the 233 as an immediate, the other two through a register), so the question this entry used to ask
about them -- how they were registered -- is answered. What is still missing is a *name*: 356 live slots split 56 / 16
/ 284 at `0x60` and `0x70` (tokens, extended-native trampolines, declared natives from 112 = `execConcat_StrStr`), and
three low-band bodies whose bytes fix the stock numbering (11 = bare `ret 8`, 29 = int const, 30 = float const) put
66-68 at tokens `0x42`-`0x44`. Their behaviour is recorded in `docs/NATIVE_VM.md`; a name needs a dump taken while a
mission's scripts run, because no shipped package references an index below 112.

**Closed 2026-11-10: a mission load registers nothing, so 356 slots is the whole table.** A second dump taken with
`M00` loaded (`tools/xemu/gnatives-mission.sh 10`, `make gnatives-mission`, `inventory/gnatives_mission.csv`) holds
**the same 356 slots with the same bodies as the menu dump — 0 gained, 0 lost, 0 replaced**. Registration finishes
at startup, before any map, so the map needs no further boot, and the 83 registered slots with no declarer are
engine-internal execs registered at the same time (named `Native_<index>`), not natives waiting for a mission.
Two instrument notes worth carrying to any later guest read: the table must be read in the context's **linear**
space (`tools/xemu/mem.py --virtual`; a physical read of `0x6313e8` lands on another frame whose tail page reads
zeros, which looks like a zeroed array), and a boot that never left the menu still serves its stub — the read is
gated on `tools/xemu/frame-diff.py`, because a failed boot would otherwise "confirm" the menu table.

**Closed 2026-11-11: the token is the slot, and the low band was arithmetic, not a table.** The bytecode census
read the opcodes above `0x5f` as `op - 0x70` and so reported 38,143 sites on "slots 0..95 that name nothing" -- an
operator band with no declarer, and a `0xe7` arity that disagreed with the declaration it resolved to. `GNatives`
settles it from both sides. First, the image's own `.data` record for each slot (`{slot, intUObjectexec<Function>}`,
the binder strings this entry already measured) spells the body's name: read by the **token as the index**, **111 of
the 120 direct opcodes' bodies are `exec<Function>` for the declaration at that exact index (38,950 sites)**, the
other nine differing only in spelling (`execConcat_StringString` against the declared `Concat_StrStr`); read by
`op - 0x70`, none of the 120 match. Second, the arity: `0xe7` is slot 231 = `Object.Log`, and 1,072 of its 1,186
sites pass one argument, while `0x77` is slot 119 = `Object.NotEqual_ObjectObject` with 5,368 sites of exactly two.
The one-byte form spans `112..255` -- the declared band -- and the two-byte form exists only beyond it, so nothing is
numbered from 0 and there is no second table. `tools/uscript-dis.py --native-calls` now scores `op`, `op - 0x70` and
`op - 0x60` side by side (42,056 / 5,864 / 5,213 sites resolving) and writes `inventory/native_opcodes.csv` with the
slot's record name and whether it matches; `docs/BYTECODE.md` carries the corrected numbers. What remains open in
this entry is unchanged and unrelated: a name for the 83 registered slots that no package declares.

## U8. Which slot dispatches `ProcessEvent`, and the assert sites with no function

**`ProcessEvent` found 2026-10-24, at `0x0004bf20`.** It was located by scanning the executable for
calls to `ProcessInternal` rather than by name: its two call sites (`0x4c10f`, `0x4c23e`) are the only
ones in the image and both are inside this function. Its shape confirms it — `Function->iNative` at
`[Function+0x84]` selects the native path (`call [Function+0x90]`), and the script path builds an
`FFrame` on the stack (vtable `0x4d9618`, `Object +0x04`, `Node +0x08`, `Code +0x0c`, `Locals +0x10`)
and calls `ProcessInternal` directly (`docs/NATIVE_VM.md`).

**Dispatch slot closed 2026-10-24: slot 21, byte offset `+0x54`.** The 492 pointers are 492 tables
of code pointers in `.rdata` (`0x004c78c0`–`0x0053b168`, 30–143 slots each, packed, and each extent
pinned by a body-start rule and an interior install store -- `tools/class-tables.py`), each with exactly
21 code slots before `0x0004bf20` and no other address at that slot; every table start is named by an
immediate in `.text`. So the fork dispatches `ProcessEvent` as a virtual at a fixed slot through
`[object+0x00]`, which is why nothing calls it. Measurements and the tool:
`docs/NATIVE_VM.md`, `tools/class-tables.py`, `inventory/xbe_class_tables.csv`.

**Two families closed 2026-10-24, two residuals open.** The tables are named from the build's own
class registrations (`docs/NATIVE_CLASSES.md`, `inventory/xbe_class_table_names.csv`): 474 of 492.
Slots 19 and 20 hold `0x00020f00` — one `ret` — in 327 tables and real bodies in 165, and the 165 are
the actor-side engine hierarchy (`Actor`, `Pawn`, `Controller`, `Info`, `NavigationPoint`, …): the
split is which classes override those virtuals, not which are abstract.

Still open: **which virtuals slots 19 and 20 are** (the override reads `[this+0x2dc] & 1`, then
`[this+0xa4]` and `[+0xf4]`; nothing in the property track calls them), and **the 18 tables whose
registration cannot be followed** — their constructors install the table but the registration pushes
neither a literal nor a thunk the tool can follow. Six of the original 24 are named from the constructor
tree (`name_rule` `tree-paired`) and five more carry a family hint
(`inventory/class_table_name_pairs.csv`), so 13 are the live question;
`docs/NATIVE_CLASS_TREE.md` carries the current counts, generated from the committed inventories. What would settle the first: a call site that
dispatches `+0x4c`/`+0x50` through a known object.

**The dispatch census is measured and gated; the virtual is still unnamed (2026-12-01).** The four tables
`docs/NATIVE_CLASS_TREE.md` draws for this question — the site census, the receiver hits, the receiver origins
and the six field offsets — are now rendered from `inventory/vcall_dispatch_sites.csv`,
`vcall_receiver_sites.csv` and `vcall_field_owners.csv` by their own tools, and `make ci` runs the three
`--check-doc` gates, so the page cannot drift from the artifacts again. What they settle: 55 of the 106
`.text` pattern hits are real dispatches, 53 of them `call [[obj]+0x4c|0x50]` on the object's own first dword,
and 28 read that object out of a field of another object (`+0x4c` 12, `+0x220` 8, `+0x48` 3, `+0x1c` 2,
`+0x2c` 2, `+0x310` 1) whose holder no class table names. That leaves the same two routes as before — a typed
receiver at run time, or a class layout that turns an offset into a property name — and neither is a census.

**The class-tree pages' six hand-typed tables are generated and gated (2026-12-01).** The 492-table census,
the override counts, the live-heap offsets, the native vtable census, the merge census and the reach census
now render from their artifacts (`tools/class-tree-docs.py`, `make class-tree-docs`, one `--check-doc` in
`make ci`), and regenerating them moved four numbers the pages had carried past their artifacts: slots per
table 30-159 is **30-143** (this entry's own extent); the `.text` reference split 443/63 is **444 / 39 with 9
tables carrying one**; the override paragraph's 466 named / 302 pairs / 200 classes over 658 slots / 39
classes adding 185 / slot 30 with 62 / four `Serialize` overrides is **492 / 378 / 238 over 802 / 327 / 74 /
eleven**; and the class map is **492 of 492 named since 2026-11-21**, not 478 (`docs/NATIVE_CLASS_TREE.md`).
Nothing here changes U8's verdict: the six field offsets are still displacements until a class layout or a
typed receiver names them.

**The class-tree page's vintage sections are closed, not rewritten (2026-12-01).** `docs/NATIVE_CLASS_TREE.md`
names a count in each section it was written in -- 26 unnamed tables on 2026-10-24, 24 on 2026-11-14, 18 on
2026-11-15, 14 on 2026-11-20, 3 on 2026-11-21 -- and a count is not a set: once the map read 492 of 492
nothing on the page could say which tables a section meant. `tools/class-tree-vintages.py` walks the history
of `inventory/xbe_class_table_names.csv` and records every revision at which the unnamed set shrank (five
vintages, nested 24 ⊂ 26, 18 ⊂ 24, 14 ⊂ 18, 3 ⊂ 14) with the name and rule each of the 26 tables carries
today: `inventory/class_tree_vintages.csv`, `make class-tree-vintages`; the page renders the closure from it
(`tools/class-tree-docs.py --write-doc`, the same `--check-doc` in `make ci`, plus a new
`class-tree-vintages --check` that reads no history and no dump). What it settles: **24 of the 26 were named by
a rule that reads no registration literal** (`child-super` 11, `tree-paired` 6, `slot-file-token` 4,
`child-parent-edge` 3) and only the two texture heads came from a site's own thunk; **none of the 26 carries
an object** on the title or `M00` heap, so the two runtime reads witness which packages load rather than a
name; and the confirmation all 26 have is positional -- the installer's callers agree on 8, are `constrained`
on 17, and answer `no-caller` on `Player` (`0x004c9348`). The check is what keeps it honest: it re-derives
every row against the class map, so a later rename fails `make ci` instead of leaving the page quoting a name
the map no longer carries. U8's own layout question is unchanged -- the six field offsets are still
displacements until a class layout or a typed receiver names them.

**Assert-site residuals: 6 sites, down from 199 (2026-10-24).** Four passes now run, in order: entry
candidates at the fill byte before a site (**76 seeds, 58 verified, 18 rejected**), entries named by
data tables (629), **entries found by decoding the gap** (`seedFromGaps`, 12 entries), and block
promotion for what is left (25 blocks). Measured on the same dump with the same command (`make ghidra`):

| measurement | before the gap pass | after |
|---|---|---|
| sites in no function, end of the seeder | 50 | **5** |
| sites in no function, against the committed map | 49 | **6** |
| the xref count `XbePost` reports | 50 | **5** |
| functions | 14,944 | **14,956** |
| assert-attributed functions | 1,288 | **1,300** |

The gap pass is the "second, independent decode" this section asked for, and it confirms what the
earlier note only suspected: the 49 were not undecodable. It takes the byte after a 0xCC fill run and
accepts an entry only on three measurements — the body created there contains the site, the
instruction covering the site is a `PUSH` whose immediate is the file string the asserts table names
for that row, and the body ends at a terminator. The 47 code sites had been rejected by
`looksLikePrologue`, an opening-byte list: none of the 14 entries they sit behind opens with a byte
the list contains (they open with an argument load — `mov eax,[esp+8]`, `mov eax,[0x7baaf8]`,
`movzx eax,[esp+4]`). The list is kept for the first pass so its measured results do not move; the
entries recovered without it are listed in `inventory/xbe_gap_seeds.csv`, like block seeds.

**What the last six are.** Two are not call sites at all: `0x00592cb6` and `0x00592cbe` are dwords in
a table of 8-byte records in `.rdata` whose value happens to equal the address of the file string
`0x00520040`. The xref scan looks for the address anywhere in an executable section and this build
marks `.rdata` executable, so an address alone cannot tell a dword from an operand;
`tools/assert-residual.py` separates them with the byte before the dword, which has to be `0x68`
(`push`) at a call site and is `0x87` there. The other four are `push` sites whose candidate entries
all belong to a function the analysis already has, and the three tests reject what is left; they are
listed, with the entry the decode found, in `inventory/xbe_assert_residual.csv`
(`make assert-residual`).

**The promoted blocks are not function entries.** `inventory/xbe_block_seeds.csv` lists the 25
blocks the last pass promoted, each with the evidence site it still contains and its body size, so a
decompiled body that starts at one is not mistaken for a function (`docs/NATIVE.md`). They exist so
assert-attributed code can be read and decompiled; they are not entries the build names.

**Status.** `ProcessEvent` closed. The assert-site thread is closed at 6 sites, two of which
are dwords in a data table rather than call sites. The cost of the gap pass is one body that moves:
one line of the map is **not reproducible**: `FUN_00256280`'s body measures **35,070 bytes in four runs
and 38,716 in two others** of identical code on the same dump, and the difference is exactly the 3,646
addresses (0.09% of the image) that fall out of a function in the smaller variant. That is the
analyser's order, not this pass — one run of the unmodified seeder reproduced the committed map byte
for byte and another produced the smaller body. Until that body is explained the map cannot be called
byte-for-byte reproducible, and the next run that moves it is not a regression. The slot-index question (which virtuals 19/20 are, the 26 unnamed tables) is
unchanged and is not a coverage problem. 


**Store evidence, the fourth seed source (2026-11-10).** U8's thread was assert sites; the class-table store
is an independent one, because its immediate names the class. `SeedStores.java` seeded **15 entries from the
31 stores that sat in no function**, taking that count to **8** and functions 14,957 → 14,973, and
`inventory/xbe_store_seed_residual.csv` records each of the 8 with the test it failed (seven: the body from
the nearest `0xCC` boundary ends before the store; two: the body does not end at a terminator). What would
settle the rest is a decode that does not assume the body starts at the nearest fill byte: the
`Struct`/`State`/`Function`/`Class` block at `0x3a180`–`0x3c494` is where the seven are, and the
registration calls one of them without the table store belonging to the same body.

**The tree half of U8 is measured and stops (2026-11-10).** The class constructors encode the subclass
relation: each installs its own table and calls its parent's before the store, and
`inventory/class_constructors.csv` records that call. Inverted, the edge reproduces the script tree for
**375 of 391** named tables that have a child (15 disagree, 76 leaves), so it is evidence -- and it names
`Property` (`0x004d1468`), `LevelBase` (`0x004fc4f0`) and `Player` (`0x004c9348`) among the 26 from their
partly-unnamed child sets. It cannot name the other 23: they have no callers. The site join is now
measured too, and it answers the question this section was waiting for: **25 of the 27 unnamed sites
push one shared pointer** (`0x00034650` -> thunk `0x00062ce0`), and the decompile of that body shows why --
`MOV EAX,ECX; MOV [EAX],0x004dd2a8; RET`, a nine-byte **default constructor** that stores one fixed dword
and names no class. That dword is the table the per-table artifact used to call `VertexStreamBase` (`0x004dd2a8`) -- a
write-order artefact corrected to `Object` by the hierarchy join in `tools/class-table-names.py`
(`docs/systems/CLASS_REGISTRATION.md`, *The table name is a hierarchy join*) -- and the loaded level carries
it on **51 classes / 550 objects**, so it is not an identity either. The other two
sites push the *neighbouring* `WaterTexture` constructor (`Texture`, `FractalTexture`) and the last
(`FireTexture`) one that installs `IceTexture`'s table, so **no one of the 27 pushes a constructor that
installs its own class's table**: the literal path cannot name any of the 26, measured rather than
assumed. What is left is an argument that is not the constructor -- the site's fourth and fifth pushes,
or the registration call read at runtime with a breakpoint. `tools/ctor-argument.py`,
`inventory/registration_ctor_arguments.csv`, `tools/class-tree-edges.py`, `docs/NATIVE_CLASS_TREE.md`.

**The runtime read is taken (2026-11-10), and it names one row and none of the 26.** A booted guest at the title
(`drive.py --gdb=12641 --linger=1800`, 42,152 objects) walked **42,135 of 42,152** object headers over 255 pages
and paired them with **179 class tables / 312 rows** (`inventory/live_class_tables.csv`,
`tools/xemu/class-tables-live.py`). `tools/class-table-reconcile.py` scores that against the literal artifact:
**139 agree**, **12 name an ancestor of the object's class** (both readings true -- the literal names the
constructor that installs the table, the read names the class of the instance, `Triggers`/`SGC_SecurityReader`),
**26 tables are carried by more than one class**, **one is inverted** (`0x004cfba0`: the literal says
`WaterTexture`, 454 objects of class `Texture` carry it) and **one is not a class at all** (`0x004e1ce8`: the
literal read `new`, the objects say `System`). **None of the 26 unnamed tables carries an object at the title**,
and 287 of the 466 named ones do not either, so absence there measures which packages the title loads, not the
walk. What would settle the 26 is the same read in a guest **with a level loaded** (M00 holds ~6,500 more
objects), or a package load that instantiates their classes.

**The loaded-level read is taken (2026-11-10) and the 26 are still not carried.** The same walk in a booted **M00** --
`drive.py --gdb=12391 --linger=1800`, `Continue` -> `QUICK SELECT MAP` -> ten `down` -> `A`, the tutorial modal up, so
the level's actors exist -- reads **48,646 objects / 48,631 headers (15 unreadable) / 346 pages** and pairs them with
**189 class tables / 376 rows** (`~/sg1/work/m00live/read.log`,
`inventory/live_class_tables_m00.csv`; 6,494 more objects than the title's 42,152). `class-table-reconcile.py --live`
scores it **agree 142, installer 13, shared 32, inverted 1, unknown-class 1**, i.e. the title's verdicts hold and one
more table agrees. **Not one of the 26 unnamed tables carries an object here either**, and **277 of the 466 named
tables are just as absent**, so the read names 189 of 492: what it witnesses is the package set a given point in the
game loads, and the 26 sit inside the 303 tables no loaded class instantiates. So the runtime route this section asked
for is measured and cannot settle them; what is left is the other route it already named -- a decompile of
`0x00062ce0` to see what the shared argument at `0x00034650` is.

**The installer's callers are the third edge, and they name six (2026-11-10, counts 2026-11-15).** A class
table is installed by a function (`inventory/class_constructors.csv` `function_va`), and every subclass's
constructor and destructor calls its parent's first, so the *callers* of an installer are the classes
one level below it. `tools/class-table-parents.py` (`inventory/class_table_parents.csv`, 492 rows,
1,978 caller sites) reads that edge from one `E8` pass plus `symbols/xbox_functions.csv`: it
reproduces **468 of 468** committed names (`agrees`, 0 adjacent, 0 differs), names **six** unnamed
tables -- `0x004c7958` `Material`, `0x004c7a10` `RenderedMaterial`, `0x004c7ac8` `BitmapMaterial`,
`0x004c7c78` `CameraEffect`, `0x004cfe68` `WaterTexture`, `0x005040d0` `Engine` -- and has **no
`name-clash` row**: the two it used to report (`0x004cfe68` -> `WaterTexture`, `0x004d0228` ->
`IceTexture`) were the artifact grading a stale `class_committed` column, not the registration, and the
texture-family inversion they pointed at was settled in `0x004cfba0`'s favour by the live read. The other
**seventeen are constrained and not named**, for a measured reason: their installers' callers are
native engine classes (`Struct`, `IntProperty`, `TcpNetDriver`, `ActorChannel`, `VertexBuffer`, ...)
with no row in `inventory/classes.csv`, so there is no super to read; the caller set is kept in the
artifact as the constraint. One (`0x004c9348`) has no named caller at all. What would
settle the seventeen is not another literal: it is the class objects' own **`ClassConstructor`**
field read at runtime (the registration builds one `UClass` per class even when no instance exists),
or an engine-side `Classes.csv` for `Core`/`IpDrv`/`Engine` natives.

**The edge's three misses were the symbols it reads, not the rule (2026-11-15).** Between #533 and this
note the same artifact read 464 `agrees` / 2 `adjacent` / 1 `differs`, and the misses were `own-installer`
rows: `tools/class-ctors.py --apply` names a `FUN_*` installer `ctor_X`/`dtor_X` and never revisits a name
it wrote, so four symbols still carried the classes the pre-#533 map gave their tables (`0x0027e3b0`
`ctor_WaterTexture`, `0x00025550` `dtor_WaterTexture`, `0x00062ce0` `ctor_VertexStreamBase`, `0x00025660`
`dtor_IceTexture`). Renamed from the one table each body installs, every named row agrees. The guard
matters: `0x002e8370` installs two tables (its parent's then its own) and keeps its derived name, which is
why `--fix-stale` corrects only single-store symbols -- and `class-ctors.py --multi-store` shows that exemption is wider than the shape behind it: 6 bodies install more than one class table, only 2 are parent-then-own (the texture pair), and the rest are inlined property constructions (`0x0024af30` stores `BoolProperty` four times in a straight line). `class-ctors.py --check` now fails on a stale row of
that shape, so a later class-map correction cannot leave this artifact grading the old names again.

**The class object's constructor field is not carried, and that is the last literal-free route closed
(2026-11-10).** `tools/xemu/class-ctor-field.py` walks the object array in a booted **M00**
(`drive.py --gdb=12441 --linger=1800`, 48,646 objects), takes the **1,059** objects whose `+0x00` is the
`Class` table `0x004d4870` as the registered classes, reads each one's own `FName` at `+0x20`, and scans
the whole object body -- window from the gap to the next object, clamped to `Class`'s 1,312 bytes -- for
every dword equal to a constructor or a destructor in `inventory/class_constructors.csv` (**1,011** VAs).
**Not one class object carries any of them**: 0 hits over 1,059 class objects (7 of 347 pages unreadable),
so the read reproduces **0 of the 466** names it already has. That failure is the measurement: this build
keeps a class's constructor in its registration code and does not store it in the `UClass` instance, which
is also why the registration literal and the installer's callers were the two edges that worked. The
seventeen stay constrained. What would settle them is an engine-side `Classes.csv` for the `Core`/`IpDrv`/
`Engine` natives, or a breakpoint on a registration call that reads the `UClass` as the registration fills
it -- not another field of the class object.

**The site's "fourth and fifth pushes" were already read, and the docs were wrong to call them
unread.** `0x004d0e90` is `L"System"` -- argument 9 in `docs/NATIVE_CLASSES.md`'s own table -- and the
per-site string VA is argument 7, the class literal; `tools/registration-sites.py` decodes both, which
is how 466 names came out. Reading the 13 pushes of a site in call order (the window is
`sub esp,0x10` for args 3-6, then `push` of arg 7 name, arg 8 the outer object, arg 9 `L"System"`,
arg 10 `0x4084004`, arg 11 the constructor, arg 12 `&DAT_000624d0`) leaves no unread literal: the
arguments that differ per site are the name (read), the size (read) and the constructor (measured as
one shared default). That is why this section's remaining route is an edge, not an argument.

**Measured 2026-11-11: the dispatch census, and one runtime zero.** `tools/vcall-dispatch.py`
(`make vcall-dispatch`, `inventory/vcall_dispatch_sites.csv`) decodes every `call [reg+disp]` form in the nine
executable sections and finds **106** sites in `.text` at the two displacements slots 19/20 occupy — 31 at
`+0x4c`, 75 at `+0x50`, through edx 37, eax 30, ecx 15, edi 12, ebx 8, esi 4 — plus 35 in the statically linked
library sections, 33 of those at `+0x50`, which is the control that marks `+0x50` as the noisy displacement.
Fourteen `.text` sites sit inside a named body and every one of them is the object layer (`Core_UnObjBas` 5,
`Core_UnTemplate` 2, `Core_UnClass`, `Core_UnObj`, `UObject_execDynArrayRemove`, two `MasterServerUplink` destructors,
`IpDrv_InternetLink`, `Engine_UnActCol`), so the pair is dispatched by object/class machinery rather than by
gameplay. The runtime half is started and not finished: a breakpoint on both bodies armed `OK` at a loaded `M00`
and recorded **0 stops in 30 s**, and the arm that would sit *before* a level loads is refused — the front end
idles in the kernel (`EIP=0xfffffe5c`, `0x80065996`, `0x80024a97`). What would settle it: a forced arm plus a
read-back of the patched byte before the level loads, then `tools/vcall-stops.py` over the recorded stops.

**Measured 2026-11-11: the forced arm is taken, and the read-back is itself the negative.** `tools/xemu/bp-args.py
--force` armed both bodies at the title with the CPU in the kernel (`CPL 0`, `EIP=0x80071009`); the stub answered
`OK` for each, and the bytes it read back through the same context were `f6` at `0x000c4f60` and `56` at
`0x000c6d00` -- the XBE's own bytes there, so the `0xCC` went into a mapping the game never executes. That is the
read-back doing the work the `OK` cannot, and it closes the force-the-arm route as this instrument stands: the arm
has to be taken with `CPL 3`, and the front end's halt loop makes that a sampling problem, not an arming one.

**Measured 2026-11-11, the read-back is blind and `CPL 3` is unreachable: the arm does land, and the pair is a true
zero in every window covered so far.** Two boots, each arming through `tools/xemu/bp-args.py --wait-user
--control-self`, where the control is a `Z0` on the sampled `EIP` -- an address the CPU is executing at that moment,
so it has to fire at once if the arm landed anywhere:

- **The ring is not the discriminator.** 88 context samples over one boot all came back `CS=0x8` (`CPL 0`), 84 of
  them with `EIP` deep inside the image (`0x00454510`, `0x00463864`, `0x000c8010`). This build runs the front end,
  the menus and the game at ring 0, so the `CPL 3` the note above asks for can never arrive: that route was
  unreachable, not unsampled. `--wait-user` now gates on the image's `0x00010000..0x007d9000` range and both boots
  armed on their **first** sample (`EIP=0x000544e8`, `EIP=0x002bb740`, both `CPL 0`).
- **The armed byte is not a witness, in either direction.** A `Z0` on this stub leaves no `0xCC` in the bytes a
  memory read returns: the control's own byte read back `8b` -- its body's own byte -- and the control stopped on
  that address anyway, in both boots, while the two measured bodies read back `f6`/`56` and never fired. So "the
  patch never reached the game's mapping" was read off an instrument that cannot see a patch, and the forced-arm
  negative above is withdrawn on that ground.
- **With the arm proven, the pair still does not dispatch.** The first boot's window was 60 s (front end, map list).
  The second kept it open **420 s** across the map-list select, the M00 load (`02-mission` 20,414 px changed) and
  180 s of gameplay (`03-gameplay` 6,829 px), and recorded **0 stops at either body** (`0x000c4f60`, `0x000c6d00`)
  while the control fired at once. A window with a proven arm and a silent body is a measurement, not a stall.

What is left is a window rather than an instrument. The pair is dispatched by object/class machinery, so the places
it could still fire are the ones neither boot covered: a level *unload* or travel, a checkpoint load, and a
multiplayer/dedicated path. `--window` is the knob for that (the tool used to end its measurement at the first 60 s
of silence, which is why the first boot covered only the front end).

**Measured 2026-11-12: the checkpoint-load window, and why it is the last one a boot can reach.** With the same
proven arm and control, a loaded `M00` was sent `checkpointload c_m02a_drillsite.sgs` at the console -- typed key by
key, read back off the frame as `(> checkpointload c_m02a_drillsite.sgs_` (400 cyan px, `console-line.py`), and
submitted with `ret`. The command executes and the guest **resets to the BIOS prompt** within 50 s, so a checkpoint
of another level does not load (see U5). Both bodies stayed silent through the select, the load, gameplay and the
command; a `Z0` does not survive that reset, so the window ends there. A second boot walked the mid-game menu to try
a *graceful* unload instead: three downs reached the bottom of the list (two frames byte-identical) and the
confirmation left the screen unchanged, so the level was never unloaded and the pair recorded **0 stops** over a
420 s window (four 60 s timeouts, control fired at once). Windows still uncovered then: a completed unload and the
multiplayer/dedicated path (the first is covered below).
**Measured 2026-11-12: the unload window is covered, and it is a negative.** A graceful unload does exist and it is
one console command: `RestartLevel` (`Engine/PlayerController.uc:3820`, `ClientTravel("?restart", NM_ListenServer,
false)` in standalone play) typed into a loaded `M00`, read off the frame as `(> restartlevel_` (163 cyan px, `242x33`)
before `ret` submitted it. The level came down and back up with the guest alive -- the load screen's own `Loading...
M00` / `Starting Story Mode Game` at +5 s, the `O'NEILL` HUD at +20 s, M00's tutorial modal at +45 s (identical at
+85 s, which is that modal holding input). With the same proven arm and control over a 380 s window that spans the
select, the load, gameplay, the teardown and 200 s of the reloaded level, both bodies recorded **0 stops** and the
control fired at once (`EIP=0x003ed669`), so a full actor teardown is inside the pair's negative: neither body is a
per-actor `Destroy`-style virtual, which would have run thousands of times across it. That leaves the
multiplayer/dedicated path, which a stock disc boot cannot reach (there is no second client), so U8's slot question
has no window a boot can add -- what would settle it is a typed receiver at one of the 106 `call [reg+0x4c]`/
`[reg+0x50]` sites (`inventory/vcall_dispatch_sites.csv`), not another boot.


**2026-11-12, the base is a `.data` singleton, so the 38 candidates are the wrong field.** The callers were the
route this entry named, but the base they pass is not an argument at all: reading the instruction that writes it
(`base_origin` in `inventory/vcall_field_owners.csv`) shows all eight `+0x220` sites loading `eax` from the absolute
`.data:0x7b9ba0`, which has **one store and 177 `mov`-form loads** in the image. That global is a lazily created
singleton (`FUN_003319fc`: create once, `0x224` bytes, a counter at `+0x190`, the pointer returned through an
out-parameter), and its last dword `+0x220` is filled at `0x3316b7` with a 32-byte helper from `0x331381` whose
constructor installs vtable `0x0053f770` -- outside the 492 packed class tables, so the holder is a **native C++
interface, not a `UObject`**. The eight sites are therefore none of the 38 heap candidates: the `Class`->`Function`
rows (533 of 1,004) are a different field at the same displacement, which is the shared-displacement rule this entry
already stated, now with the exact site group that was supposed to break it. What stays open is the module's name,
and no instrument here has it -- every function in `0x334e00`-`0x337500` is unattributed and carries no `__FILE__`
assert, and the family's only outside edge is the XONLINE section's entry stubs (`0x42bf49` and neighbours, each
`mov ecx,[0x7ba330]` then a `jmp` back into `.text`). What would settle that is a name for the singleton's
constructor family -- a signature, or a caller that asserts with a source path -- not another boot.

**2026-11-12, the object pointer's origin: the pair is dispatched on an object another object holds.** The receiver
load names which object, not where the pointer came from, so the same oracle listing is walked one hop further
(`origin`, `origin_va`, `origin_chain` in `inventory/vcall_receiver_sites.csv`). Of the 55 real sites, **28 read the
object from a field of another object** (six different offsets, so not one object graph), **14** from a stack slot
or a `pop`, **4** from a call's return value, **3** from an absolute `.data` address (`0x5fbed4` twice, `0x5bf514`
once -- and that pointer is not a class table), **3 are a copy of `this`** (`esi<-ecx` with `ecx` never written),
**2** are the stack-slot receiver itself and **1** comes from an argument. So slot 19/20 is dispatched mostly on a
*held* object, and the question this entry carries narrows: the class of that object at run time, with the three
global-pointer sites the only ones where a single shared instance carries the pair.

**2026-11-12, the layout half is measured on a live heap, and `+0x220` is dominated by a class's function pointer.**
Of the two routes this entry named, the RAM-dump one is taken: a boot's `GObjObjects` names, for each of the six
offsets, the class that holds a live object there and the class it holds (`tools/xemu/field-objects.py`,
`inventory/field_object_owners.csv`, 779 rows over 42,128 objects at the title screen). The *displacement* question
is answered and the *property name* question is not: the six offsets resolve to **149 distinct owner classes**
(`+0x2c` 78, `+0x48` 58, `+0x310` 58, `+0x220` 38, `+0x4c` 37, `+0x1c` **0**), so one offset carries different
properties in different classes -- `Shader+0x2c` holds a `Texture` in 107 of 107 objects while `FloatProperty+0x2c`
holds another `FloatProperty` in 2,026 of 4,402. At `+0x220` one population dominates: 539 of 714 sites hold a
`Function`, and 533 of those are a `Class` object (533 of the 1,004 live class objects), with a complete GUI widget
chain behind it (`GUIButton` 10 of 10) and `AnimNotify_Script`→`LinkerLoad` 45 of 63 -- so the eight `[eax+0x220]`
sites' owner is one of **38 candidate classes**, headed by `Class` at eight times the next. Naming *which* of the 38
a given site gets needs the argument's class at that call site, i.e. the callers in `0x335007`-`0x337318` read for
what they pass, not another dump. `+0x1c` is a measured negative: no live object holds a live `UObject` there at the
title screen, so the two `+0x1c` sites read either a non-object dword or one a mission fills in.

**2026-11-12, the field offsets are measured and no table names their owner.** The 28 field origins decode to six
offsets -- `+0x4c` 12, `+0x220` 8, `+0x48` 3, `+0x1c` 2, `+0x2c` 2, `+0x310` 1 -- every one a plain
`mov reg,[base+disp]` with no indexed or absolute load in the set, and they split into two populations: 20 read the
function's own `this` and 8 read `[eax+0x220]` on an object that arrives as an argument, those 8 sitting in eight
small functions whose single direct callers all live in `0x335007`-`0x337318`
(`inventory/vcall_field_owners.csv`, `tools/vcall-field-owner.py`). **Both naming routes answer zero:** a class table
holds virtuals only, and not one of the 23 containing functions is a slot target of any of the 492 tables, nor is any
of their direct callers -- so the class of the held object cannot be read out of the tables at all, which is the
thing this entry's earlier text hoped for ("a call site that dispatches `+0x4c`/`+0x50` through a known object"). What
is left needs a **class layout**: the property stream carries names, kinds and types but no byte offsets, so it cannot
turn `+0x220` into a property name; a `Serialize` override (slot 11, `0x392b0`) that stores its fields at fixed
offsets, or a live object's vtable pointer from a RAM dump (the route that named `StargateHUD+0x398` as `Console`),
would settle it without another boot.

**2026-11-12, corrected by a second decoder: the 106 hits are 55 calls, not 48, and none is unread.** The
paragraph below counted with one narrow decoder, and that decoder was wrong in both directions. It *accepted* 8
displacement bytes, because a `lea`'s own bytes decode as an `add` that lands on the site behind a chain of
wrong-length decodes -- `0x002d113c` is the last byte of `lea ecx,[ebp-0x15c]` -- and it *rejected* 15 real calls,
because a byte it does not know broke the chain in front of them. `tools/vcall-receiver.py` now runs `objdump` over
each site's function start (`oracle`: `agree` / `spans`): **55 of the 106 hits are `call DWORD PTR [reg+0x4c|0x50]`**
and 51 are inside a `lea`'s displacement -- **all 51 in slot 20**, since every slot-19 hit is a call. On the 40 rows
the narrow sweep already read, the oracle picks the same defining instruction in **40 of 40**. All 55 now read from
the function's own start: **53 load the receiver from the object's own first dword** (`mov reg,[reg2]`, 24 of them
through `ecx`, 14 `esi`, 8 `eax`), **2 from a stack local**, **0 unread**, and no site reaches the pair through an
absolute global or a class table. The question this entry carries is unchanged -- which *class* an arbitrary `[obj]`
belongs to at run time, which a stock-disc boot cannot answer because the multiplayer/dedicated path never runs --
and the static half of it is now the object pointer's own provenance (`this`, an argument, a field, a local), which
the same oracle sweep can read next.

**2026-11-12, and the 106 hits are 48 calls: the rest are displacement bytes.** `tools/vcall-receiver.py`
(`inventory/vcall_receiver_sites.csv`) reads the instruction that loads the register each `.text` hit dispatches
through. **58 of the 106 are not instruction boundaries at all** -- at `0x002d0d6e` the `ff` is the last byte of
`lea edx,[ebp-0x418]`'s displacement, followed by `52 50` (`push edx` / `push eax`) -- so the census over-counted
the population by more than a factor of two, and `+0x50` is the worse half (46 of 75, against 12 of 31). Of the 48
real sites, **38 load the receiver with a two-byte `mov reg,[reg2]`** (the object's own first dword, its vtable),
2 from a stack local and 8 unread, so the pair is dispatched as `call [[obj]+0x4c]` on the object's own table and
never through an absolute class table or global. The remaining question is unchanged and is now the only one:
which *class* an arbitrary `[obj]` belongs to at run time -- which a stock-disc boot cannot answer, because the
multiplayer/dedicated path never runs.

**2026-11-12, the helper's table is 21 slots, not 26, and the boundary is a terminator.** `tools/native-vtable.py`
(`inventory/native_vtable_census.csv`) re-reads the table the `.data` singleton's `+0x220` helper installs and finds
**26 code pointers spanning two classes**: `0x53f770` with **21 slots** and `0x53f7c4` with **5**, split because
`0x53f7c4` carries its own install store (`mov [eax],0x53f7c4` at `0x3313ce`, inside slot 0's factory for a `0x14`-byte
adapter). The over-read was not an address error -- every one of the 26 is a valid function start -- it was a missing
rule: a table cannot contain another table's start. On the boundary rule the previous note asked for, a slot qualifies
as `map` (an exact start in `symbols/xbox_functions.csv`) 6 of 21, as `call` (an `E8` target) **0 of 21**, and as
`tail` (the byte before completes `ret`/`ret imm16`/`int3`/`jmp rel`/`jmp [reg]`) **21 of 21**; the sibling scores
2/0/5. So the cheapest naming-free rule is the terminator, and "requires a known function start" would have named under
a third of the table. The bodies also place the pair: slots 17/18 (`0x33122a`, `0x33124e`) call `[eax+0x4c]` on the
object held at `+0x1c`, and slot 20 (`0x33049a`) calls `[eax+0x44]`/`[eax+0x48]` on that same object -- two of the 55
`+0x4c` sites U8 counts are these calls (`0x331247`, `0x331279`) -- while **no body in the table dispatches `+0x50`**.
What stays open is unchanged and is not a coverage problem: no body references a string (0 of 26, so no `__FILE__`
assert), none is a direct call target, and the module's name still needs a signature or an asserting caller.


**2026-11-12, and the merge is general: 109 of the image's 1,007 code-pointer runs hold two tables.** `tools/native-vtable.py
--block` (`inventory/native_vtable_merges.csv`) splits every run of three or more code pointers in `.rdata` at its install
stores: **704 table starts** over **1,007 runs**, **468 runs begin with a table**, and **109 runs hold two or more** (re-measured after the store-form fix below: **724** starts, **476** begin with a table, **114** hold two or more)
(`0x4c7958` six, `0x4c9348` five, `0x4ca618` 797 dwords over six). So the `0x53f770` over-read that this entry
corrected is the normal shape of a packed block, not an anomaly: a slot count read from the next run boundary is wrong
for 109 runs, while the install store is exact for all 704. The UObject class tables' starts are unaffected (they were
named from install literals); their slot counts are read from the next *start*, which is the rule this census shows is
the safe one.


**2026-11-12, no `.text` site names a table, and the store rule was three addressing forms short.**
`tools/native-vtable.py --reach` (`inventory/native_vtable_reach.csv`) classifies every `.text` instruction that
mentions one of the install-started tables: **722 of 724 are mentioned by their install store and nothing else**, **0**
are dispatched through a register base (`mov reg,table` then `call [reg+disp]`), **1** is called absolutely
(`0x00564dbc`, slot 0, from `0x00385936` and `0x0038b29a`), and **1** is loaded into `ebx` as the start of a
`{start, end, constant}` data descriptor inside `Core_UnObjBas` (`0x4d0d80`). So a vtable in this image is only ever
reached through an object pointer, and no call site can supply a name to *any* table, mapped or not -- the "name from a
caller" route is closed for all 724, not only for the native ones. What remains open is the naming question itself, now
with one measured lever: **48 of the 232** unmapped tables are installed by a body that also installs a mapped class's
table (36 of those bodies named `ctor_*`/`dtor_*`, 32 with two slots or fewer, i.e. secondary base tables), while **184**
have no mapped neighbour. The same pass corrected the census it reads: `immediate_store` never accepted
`mov [ebp+disp8],imm32` or `mov [esp+disp8],imm32`, so the table count was 20 short -- **724 starts, 476 runs beginning
with a table, 114 runs holding two or more**, against 704 / 468 / 109 -- and the two independent scans now agree on all
1,503 stores. The tables are also **not related to the class tables at all**: `tools/native-vtable.py --share` compares every
unmapped table's slot bodies against all 492 class tables and finds **0 of 232** with three bodies at the same index
and **0** with a three-slot layout prefix once bodies under 16 bytes are masked -- unmasked, the only "matches" are
the one-byte `ret` stub 327 class tables hold at slots 19/20 -- so a native vtable carries no mapped class's virtual
function and the naming problem is not a lost hierarchy.

**2026-11-14, the slot route is measured out and the 17 have a position.** `inventory/xbe_class_table_slots.csv` holds
143 slot columns (2026-11-20: the extents were re-measured, 34,936 slots over the 492 tables); 17 of them carry one
value on all 492 tables (`0x00062650`, `0x00062660`, `0x00062670` at slots 0-2, `0x00046d20` at slot 5), slot 3 carries
**492 distinct** values, and the rest two to 130 (slot 30). Every pair of tables therefore
shares a prefix that stops at slot 3 at the latest, so joining slot 0 -- or slots 1..n -- against a constructor census
cannot name a table: the one column that differs on every table is the one no other table can match.

**The position is measurable even where the name is not, and it is one call below a named layer.**
`tools/class-table-parent-edge.py` reads each installer's destructor: it installs its own table and then calls its base
destructor, so the first call whose target stores a class table is the parent's constructor (the null-check thunk in
between is nine bytes longer than its symbol-map size, which is why a reader that trusts the size misses it). The edge
exists for **490 of the 492 tables** and reproduces `classes.csv`'s `super` on **345 of 345** tables where both sides are
declared, with no contradiction; a *constructor's* first table-storing call names the grandparent on 13 tables
(`StargateVehicle` -> `Vehicle`, script `SVehicle`), so the destructor body is the one read. All **17** `constrained` rows
of `inventory/class_table_parents.csv` get a parent -- nine directly under `Object`, the other eight under `0x4c78c0`,
`0x4c9348`, `0x4d1468`, `0x4fc4f0` and `0x517860` -- and **48 of their 63** named callers point back at them. Those 17
rows claimed no common ancestor in `classes.csv` because **0 of the 63** caller tables has a class row there: they are
the engine's native-only classes, so the verdict was a gap in the script tree, not an ambiguity in the image. What is
left is the name: the 17 sit inside the 26 tables no registration literal pairs with, so the remaining read is the 27
registration sites whose literal the link cannot pair, matched against position rather than guessed.

**2026-11-15, the 25 unpaired literals are paired as far as the tree goes: six names, five hints, thirteen open.**
`tools/class-table-name-pair.py` is the "pair literal to position" read this entry ended on, and its two rules are
measured on the 467 tables the registration *does* name before either is applied to the 24: **`child-super` 85 of 85**
(a named child's script `super` names the parent table) and **`parent-super` 29 of 29** (the one candidate whose own
super is the measured parent's name -- precise, but it leaves one candidate on only 29 of 389 parented tables). The
family rule -- every named child contains the candidate -- is **10 of 16 and rejected as a namer**: it answers the
family *ancestor* (`Info` for `ZoneInfo`, `Material` for `RenderedMaterial`), which is why five of the six pairings are
the ancestor's child. Named: `Material`, `RenderedMaterial`, `BitmapMaterial`, `CameraEffect`, `WaterTexture` (which
also settles `class_table_parents.csv`'s `WaterTexture`/`Texture` clash, one table below `0x4cfba0`) and `Engine`.
Hints only: `Property` (13 of 13 children are `*Property`), `RenderDevice`, `Channel`, `PendingLevel`, `Download`.
**What would settle the other thirteen:** a runtime `UClass` name read -- `tools/xemu/class-tables-live.py` on a loaded
level, one boot -- or an engine-side class list, since two routes were measured out this run: 0 of the 26 installer
bodies resolves any string, and the registration's size argument cannot key the join because every size in the artifacts
originates at a registration site (`class_size_sources.csv`'s 24 `no-registration` rows are these tables).

**2026-11-15, the six tree pairings are applied, and a second round is measured wrong.** The six names the
child-super rule paired -- `Material`, `RenderedMaterial`, `BitmapMaterial`, `CameraEffect`, `WaterTexture`,
`Engine` -- are now `name_rule` `tree-paired` rows of `inventory/xbe_class_table_names.csv`, filled by
`tools/class-table-names.py` from `inventory/class_table_name_pairs.csv` only where the literal path left the row
empty, so the map reads **474 of 492 named, 18 unnamed**. The installer's-callers instrument closes on all 474
(464 `agrees` + 6 `unnamed->proposed` becomes 474 `agrees` + 0 proposed). **The pairing cannot be extended by
letting these names vote:** iterating the two tools to a fixpoint names `0x4c78c0` `Subsystem` on a single
`Engine` vote and then hands `Engine` to `0x004d0318`, `0x004d2400` and `0x004eaea8`, whose children are the net
drivers, the voice subsystem and the render devices, while `parent-super`'s control falls from 29 of 29 to 30 of
36 -- so the pair tool blanks its own output before any rule reads the map (`unnamed_by_image`) and the pairs
CSV re-renders unchanged. What would settle the other thirteen is unchanged: a runtime `UClass` name read
(`tools/xemu/class-tables-live.py`, one boot) or an engine-side class list.

**2026-11-15, four of the six multi-store bodies install no table of their own.** A decompile of the whole population
(`docs/NATIVE_CLASS_TREE.md`) splits it three ways: two constructors with parent-then-own (`0x002e81f0`, `0x002e8370`),
**one more of the same shape whose own table is unnamed** (`0x002e8260`, second store `0x4cfe68` -- the `WaterTexture`
proposal now has a structural route beside the ancestor vote), and **three that are not installers**: `0x0024af30`
(8 stores) and `0x0014e0e0` (4 sites, one inside an `EInputKey` loop) are native static constructors that build
`UProperty` objects and write each object's class table, and `0x00110120` stores its own table plus two base sub-tables
and then a `PackageMapLevel`'s for a child it builds. So the receiver of a store decides whose class it is, not the body:
a store into `[esi]` after a `call` is an object the body made. **What would settle the names here:** the caller of the
two property bodies -- the static-constructor slot of the class they populate -- and, for `0x0024af30`, a property-set
join against the engine's `UStaticMeshInstance`-style classes, since no literal in the body names its class.

**2026-11-15, the callers name one factory and show the other is not a registration's.** The read this entry
ended on is done, and it splits the two bodies. `0x0024af30` has **no** `E8` site and **no** dword reference
(`tools/vtable-reach.py`); the one reference to it in the image is `PUSH 0x24af30` at `0x0024b6d1` inside
`Engine_UnStaticMesh`, the `StaticClass` body that pushes `0x1a0` (416), `L"StaticMesh"` and the destructor
thunk `0x24f730` into one `ReturnClass` call and asserts at `Engine/Src/UnStaticMesh.cpp:0xf`. So its class is
**`StaticMesh`**, stated by the image rather than inferred from a property set -- the earlier
`StaticMeshInstance` guess is retired. `0x0014e0e0`'s only caller is `0x0013970e` in `UEngine::Init`, and no
registration names it, so no caller slot answers for it; its property set (`Alias`, `Aliases`, one `RawKeys`
element per `EInputKey`) is the engine `Input` class's, and `inventory/class_ctor_receivers.csv` leaves its
receiver blank rather than filling it from that reading. **What is still open:** `0x00110120` (three callers,
none a registration) and `0x002e8260` (base of three named ctors, own table `0x4cfe68` unnamed) have no route
that names a class; the first is settled by reading its three callers' bodies, the second only by naming
`0x4cfe68`.

**Measured 2026-12-01: the typed receiver is taken, and it is not a `UObject`.** This entry's oldest
sentence -- "what would settle the first: a call site that dispatches `+0x4c`/`+0x50` through a known
object" -- is read here, one hop past the origin `inventory/vcall_receiver_sites.csv` already classified.
`tools/vcall-provenance.py` (`make vcall-provenance`, `inventory/vcall_receiver_provenance.csv`) decodes the
producer each site records and scores the receiver against the one fact that decides the question: is its
first dword one of the 492 class tables? **Seven of the 55 sites have a receiver the image types, and none is
a `UObject`.** Two are `this` inside `FUN_0001daf0`/`FArchiveFileWriter_Close`, which are slots 15 and 20 of the native
table `0x004c9858` -- 22 slots and the literal `WindowsFileWriter` right after them -- and both call that
table's own slot 19. Two are the producer `+0x04` (`CreateFileReader`), whose static body installs
`0x004d3118` on the object it returns (22 slots, again no class table): a reader. One is
`0x0029270c`, the single site `fmgr_dispatch.csv` lists for the error file manager's slot 19, whose body
`0x002783d0` is `mov eax,0x1; ret` -- a boolean query on the file manager. Two are the config object
`0x005fbed4` this entry's own save chain named. **The other 48 are untyped by construction**: 28 field reads,
14 stack slots, 2 frame slots, 1 argument and 1 `this` copy the image gives no table. So the site census is
not evidence about slots 19/20 at all: the displacement is shared by FArchive and the file-manager
interfaces, and the class tables' pair (`0x000c4f60`/`0x000c6d00`) is not reached by any dispatch this
census can type. What is left of the slot question is the pair's own bodies -- static, and already read --
and a guest breakpoint, which the unload window took as a negative.

## U9. Phase 4.2's signature libraries cannot be carried by this repository

**Observed.** 12,347 of 14,280 functions are still `FUN_*`. 4.2 asks for MSVC 7.1 / Xbox SDK signature
libraries (xbox-includes, FLIRT-style signatures) to name the CRT, XAPI, D3D8, XNet, XOnline, zlib and
math routines. Those databases are built from Microsoft's SDK libraries and toolchain output, which
`AGENTS.md` forbids committing, and an ordinal-to-name table for `xboxkrnl.exe` is the same kind of
artefact.

**Consequence.** The part of 4.2 that can be done from the image alone is done: the XBE's own library
table names the statically linked libraries and their versions (XAPILIB 1.0.5849, D3D8, D3DX8,
XONLINE, XGRAPHC, DSOUND, XBOXKRNL, XVOICE, VOICEMAIL, HLIBCP, LIBC). What is missing is the
function-level signature data.

**What would settle it.** A signature database supplied locally by whoever runs the analysis (kept
outside the repository, like the 2006 source), with `tools/versions.lock` recording which database was
used and `docs/NATIVE.md` reporting the measured effect. Until then 4.2 stays open with the reason
written down rather than a guess at names.

**Measured 2026-11-10, the static half is closed.** `tools/library-bodies.py` reads every body in the
seven library sections in place (`docs/LIBRARIES.md`, `inventory/library_bodies.csv`): 3,109 bodies /
565,157 bytes, **0** of which reference a build-tree source path, 169 reference any string at all, and the
sections' entire vocabulary is 363 strings. RTTI carries four descriptors (all CRT exception classes), so
the class-level route is closed as well. The engine-module method -- name the translation unit from the
body's own assert -- has nothing to read here, and the sections' 21 `thunk_` names plus one mangled C++ name
are the only names in the population. The engine corpus does no better from its own text:
`tools/body-name.py` (`docs/NAMING.md`) names **27** of its 4,625 unnamed bodies from a `Class::Method`
literal and 0 from a byte-identical twin, so the string-based route is exhausted on both sides of the
image. That leaves this entry's unblock as written: a locally supplied signature database, scored against
the section table in `docs/LIBRARIES.md`.

**Measured 2026-11-11, both halves narrowed (`tools/class-table-residual.py`, `make class-table-residual`).**
The registration-push route is read for all 493 sites: every one calls `0x0003af60` and pushes the class's **name and
outer strings**, a constant flags word `0x04084004`, the constructor and a size -- and **none pushes a class table**,
so the table is installed by the constructor and the 26 names are not on the site at all. The string decode agrees
with `registration_sites.csv`'s independent `literals` column on 493 of 493 rows. Slots 19 and 20 are **one pair**,
not many: `0x00020f00` twice in 327 tables and `0x000c4f60`/`0x000c6d00` in 165, and all 165 are under `Actor` with
`Actor` itself carrying the pair, so those two virtuals are installed once at `AActor`; all 26 unnamed tables are in
the 327. The dispatch-site route is counted (82 `call [reg+0x4c]`/`[reg+0x50]` sites, mixed vtables) and needs a
typed receiver first, so the next instrument is a breakpoint on the two bodies in a booted guest, not another
`.text` scan. `docs/NATIVE_CLASS_TREE.md` carries the numbers.

**Measured 2026-11-19, the call-edge route is read and closed.** A matched library function's `REL32`
relocations name their targets from the library's own symbol table (`tools/xdk-call-names.py`,
`inventory/xdk_call_names.csv`): **482** `FUN_*` addresses named, 256 of them by more than one caller,
which takes the seven sections to **2,838 of 3,109 (91.3%)** and the map from 44.43% to 47.65%
(`docs/LIBRARIES.md`, `docs/NAMING.md`). The route names a target only when a strict majority of its
callers agree, which keeps a wrong body match from propagating: a name voted by 124 callers is a
decoded stub and one voted by a single caller is one match's claim. **What it cannot reach:** the other
**271** bodies -- 250 with no name in the map at all and the 21 `thunk_` stubs -- are landed on by no
call edge any matched body carries, and they reference no string either, so both image-only routes are
now exhausted on them. The residue this entry opened on (12,347 of 14,280 `FUN_*`) is **7,838 of
14,973**, and the unblock is unchanged: a locally supplied signature database, scored against the same
section table.

**Status.** Open, blocked on data the project may not ship.

## U10. The tagged property record's field order — closed 2026-10-24

**Observed.** A `.sgs` checkpoint is a UE2 package whose exports are the level's actors
(`docs/formats/sgs-checkpoint.md`), which means its properties are serialised as tagged records —
a name, a type, a size and the value — not as a positional dump. The walk at `0x0003bdc0` selects
that stream with a flag (`[archive+0x3c] == 0` recurses into nested structs, the binary path only
does so for a property flagged `0x80000`), resolves the tag name against the struct
(`"Property %s of %s not found"`, `__wcsicmp`) and calls each property's serializer through vtable
`+0x94`. `0x0003ceb0` reads a tag name and `0x0003cd70` writes one (`docs/NATIVE_PROPERTIES.md`).

**Why it matters.** PLAN 6.2/6.4 rebuild packages and checkpoints; reproducing a tagged stream needs
the record's field order, and 5.4's schema (`inventory/sgs_schema.csv`, 1,739 tags) is only
describable at the level of names until then.

**What would settle it.** Read `0x0003bdc0`'s two branches to exhaustion and pair every store to the
stream with the read that consumes it, or dump a checkpoint's first 64 bytes at a known tag and map
the fields onto the reader's offsets. The type names are already indexed
(`inventory/property_types.csv`), so the type field can be checked by value, not by string.

**Resolved 2026-10-24.** `0x0003ceb0` is the tag reader and its body gives the order outright
(`docs/NATIVE_PROPERTIES.md` §6): int32 **Name** (index 0 ends the list), one byte **Type** whose low
nibble is the property type, bits 4–6 the size class and bit 7 "array index follows", an int32
**StructName** only for a struct property, a **Size** that is either implied by the size class
(1/2/4/12/16) or read as 1/2/4 bytes, then a compact **ArrayIndex** when bit 7 is set and the type is
not bool, then the value. The type nibble is the reserved name index of the property type (1..16), and
each property class's `vtable+0xcc` returns exactly that byte, so the tag and the class agree by
construction. UELib's `DeserializeTagUE1` — the parser that reads all 9 checkpoints and 19,080 tags
of this build with no failures — implements the same masks (`0x0F`/`0x70`/`0x80`) and the same order
independently.

**Writer measured 2026-10-24.** `0x0003cd70` fills the same record in the same order — name index at
`+4`, struct name at `+8` for a struct property, size at `+0xc`, array index at `+0x10`, type byte that
is OR-ed with the size class (1/2/4/12/16 implied, `<0x100` one byte, `<=0x10000` two, else four) and
with `0x80` when the array index is non-zero or a bool property's value is true. It also shows the
**size is a measured serialized length**, produced by running the value through a scratch archive —
which is why the reader can report a size mismatch. `docs/NATIVE_PROPERTIES.md` §6.

**Writer's on-disk half measured 2026-11-19.** The caller is the walk itself: `0x0003cd70` has one `E8`
site in the image, `0x0003c368` in `0x0003bdc0`, and the call nine bytes later (`0x0003c373`) re-enters
`0x0003ceb0`, the tag routine — the reader *is* the writer, and every field goes through the archive's own
operators. The value follows at `0x0003c384` to `0x00038c30`, whose fourth call site (`0x0003ce00`) is
**inside** the writer: the value is serialised once to be measured and again to be written, which is where the
"measured `Size`" comes from. `tools/tag-encode.py` then re-encodes **1,212,640 shipped tags (137,427 blocks)
to their own bytes with zero mismatches**, which settles four things the two bodies left open — the name on
disk is a compact index and not the int32 §6's table said (188,506 tags would desync a four-byte reader), the
size class takes the five implied widths before the explicit ones (0 exceptions in the corpus), a bool's
`Size` is 0 with its value in bit 7, and the array index is packed 1/2/4 bytes (three one-byte, six two-byte
and fourteen four-byte among the shipped tags). The nine checkpoints are the control and the walk finds 1,216
more tags than the older `Sg1Tool save` table. `docs/NATIVE_PROPERTIES.md` §6.

**The value half measured 2026-11-19.** `0x00038c30` dispatches `[property+0xa0]`, and each property class's
`SerializeItem` body gives its value a rule: four bytes for `Int`/`Float`/`Pointer`, one for `Byte`, no byte
for a `Bool` in a tag, a compact index for `Object`/`Class`/`Name`, an index then a name for a delegate, a
compact length then that many characters for a `Str` (the prefix counts the NUL, so an empty string is one
`0x00` byte), a compact count then the `Inner`'s rule for an `Array`, and the `Inner`'s rule `ArrayDim` times
with no count for a `FixedArray`. A `Struct` is the one branch that decides a format: `0x000795f0` sends
`Vector`, `Rotator` and `Color` (names `0x57`/`0x58`/`0x5a`) to a native body and every other struct to the
tagged walk. `tools/value-layouts.py` decodes **1,211,640 shipped values (82 files)**: 1,136,029 consume
exactly their declared `Size`, 9,001 do not, and the residue is a parse rather than a layout -- 2,487 blocks
pass the header test with a value their class cannot produce, and 2,480 of them carry a later start whose
whole block decodes. `docs/NATIVE_PROPERTIES.md` §6.

## U11. Which D3D8 device caps the renderer asks for

**Observed.** PLAN 2.6 also asks which D3D8 device caps this build uses. There is no import table to
read them from (`docs/IMPORTS.md`): the device is created inside the statically linked `D3D` section
(302 functions, none named), so the caps are arguments at run time, not values in a table.

**Why it matters.** The renderer-side natives (PLAN 4.8) behave the way they do because of the caps the
device was created with; knowing them also says which Xbox features the fork relies on.

**Measured 2026-11-10, static half.** The create path is now located in `D3DDrv`: `0x002b27f0` (2,513 bytes)
logs the three decisions it takes -- back-buffer format, depth-buffer format, and a vertex-processing mode
chosen among `hardware`/`software`/`mixed` after a `D3DVTXPCAPS_MATERIALSOURCE7` test -- and its siblings
enumerate display modes and check depth-stencil compatibility. So *which capability the code tests* is
readable (`docs/systems/RENDERER.md`); the cap bits it passes to `CreateDevice` are still arguments at run
time, and this entry stays open.

**Measured 2026-11-10, runtime half -- the entry is answered.** `tools/xemu/bp-args.py` (`Z0` breakpoints
over the GDB stub) stops at the log sites and at the create call itself. The call is `0x002b2dcd` into the
statically linked D3D8 at `0x44f040`, six pushes at `0x2b2dc5..0x2b2dcc`: adapter `[esi+0x46d8]`, device type
**1** (HAL, a literal push), the focus window from the render interface's slot `0xa8`, `BehaviorFlags` **0x40**
(hardware vertex processing, again a literal push), `pPresentationParameters` = `esi+0x4708` (`lea ebx` then
`push ebx`), and a sixth argument `[esi+0x4704]` that is zero at the call.

The block, read out of the guest at the `Creating device` log (`0x2b2da3`), is thirteen dwords in the SDK's
`D3DPRESENT_PARAMETERS` order: width **640**, height **480**, back-buffer format **30**, back-buffer count **1**,
multisample **0x11**, swap effect **1**, device window 0 (the handle is passed separately), windowed **0**,
auto depth-stencil **1**, depth format **42**, `Flags` **0x121**, refresh **0**, presentation interval **1**.
Three independent readings agree, because the same function logs each decision and the arguments are on the
stack at its `GLog` call: `Best-match display mode: 640x480x32@60` (`0x2b2b29`), `Using back-buffer format
30(32-bit)` (`0x2b2cda`), `Using depth-buffer format 42(32-bit)` (`0x2b2d48`) and `Enter SetRes: 640x480
Fullscreen 1` (`0x2b285b`). So the renderer asks for a **fullscreen 640x480 HAL device with hardware vertex
processing, a 32-bit back buffer and a 32-bit depth-stencil buffer**; 30 and 42 are this build's `D3DFORMAT`
values, not SDK names.

**Measured 2026-11-10, the reported half -- the entry is closed.** What the device *reports* is not a call to
stop on but a struct the render device keeps: a **53-dword `D3DCAPS8` at `this+0x419c`**, already populated when
the post-create capability test at `0x002b3008` (`test BYTE PTR [esi+0x4238],0x2`) reads
`VertexProcessingCaps` (`0xbb`: TEXGEN, MATERIALSOURCE7, DIRECTIONALLIGHTS, POSITIONALLIGHTS, LOCALVIEWER, one
unnamed `0x80` bit). Every field boundary lands on the SDK's, and the runtime writes its own driver name
`"Xbox driver"` at `+0xd4`. The numbers that matter downstream: 4 blend stages and 4 simultaneous textures, 8
active lights, 4096x4096 textures, `MaxVertexIndex` 0xffff (16-bit indices), and **96** vertex-shader constants
with `vs`/`ps` version words `0xffff0101`. Because MATERIALSOURCE7 is set, the `hardware` decision and the
requested `BehaviorFlags` 0x40 agree, and the `D3DVTXPCAPS_MATERIALSOURCE7` fall-through is dead code on this
hardware. The table is in `docs/systems/RENDERER.md` ("What the device reports"), and `tools/xemu/d3d-caps.py`
decodes the window out of a `bp-args.py` log (`--check` needs neither dump nor log).

**Measured 2026-11-10, the fill site.** The struct is filled by `GetDeviceCaps(Adapter=0, DeviceType=1 (HAL),
pCaps=this+0x419c)` at `0x002b1b8a`, into the statically linked D3D8 at `0x004523a0`; the `lea ecx,[ebx+0x419c]`
at `0x002b1b76` is the only instruction in an executable section naming that offset, and the same body stores
adapter 0 into `this+0x46d8`, the field the later `CreateDevice` passes as its adapter. The body then logs six of
the caps by name -- `MaxTextureBlendStages`, `MaxSimultaneousTextures`, `MaxActiveLights`, `MaxPrimitiveCount`,
`MaxVertexIndex`, `MaxStreams` -- from `this+0x4230/+0x4234/+0x423c/+0x4250/+0x4254/+0x4258`, which are
`caps+0x94/+0x98/+0xa0/+0xb4/+0xb8/+0xbc`. The field map therefore rests on the game's own names, not only on
the SDK's order. `tools/xemu/d3d-caps.py --fill-site` re-derives the call from the image.

**Named 2026-11-20, from the supplied SDK's own header.** The three numbers were left as numbers because naming them
needs the Xbox D3D8 header, which the dump does not carry — but the XDK 5849.17 archive already supplied for the library
work does, at `setup/XDK/xbox/include/D3D8Types.h` (kept outside the repository per `AGENTS.md`; only the names below
travel). Read out of it:

| value | name | what it means |
|---|---|---|
| **30** (`0x1E`) | `D3DFMT_LIN_X8R8G8B8` | a **linear** 32-bit XRGB back buffer — the `LIN_` family is the Xbox's non-swizzled layout |
| **42** (`0x2A`) | `D3DFMT_D24S8` | 24-bit depth plus 8-bit stencil, i.e. the 32-bit depth-stencil the log reported |
| **`0x11`** | `D3DMULTISAMPLE_NONE` | no multisampling |

One subtlety worth carrying: `0x1E` is a **union** in that header — `D3DFMT_LIN_X8R8G8B8` and `D3DFMT_LIN_X8L8V8U8` share the
value, so the name is only correct because the field is a back-buffer format. Anyone quoting "30 = LIN_X8R8G8B8" as a
global fact would be over-reading a format union.

**The rest of the presentation block names as well, and one field says what the output is.**

| field | value | name(s) |
|---|---|---|
| `SwapEffect` | 1 | `D3DSWAPEFFECT_DISCARD` |
| `Flags` | `0x121` | `D3DPRESENTFLAG_LOCKABLE_BACKBUFFER` (`0x1`) \| `D3DPRESENTFLAG_INTERLACED` (`0x20`) \| `D3DPRESENTFLAG_10X11PIXELASPECTRATIO` (`0x100`) |
| `BehaviorFlags` | `0x40` | `D3DCREATE_HARDWARE_VERTEXPROCESSING` |

`Flags = 0x121` is the field worth reading twice: **interlaced output at a 10:11 pixel aspect ratio** is a television
signal, not a monitor one, so the request is a 640×480 **interlaced TV** back buffer rather than a 480p progressive one.
That is consistent with the depth-stencil choice (`D24S8`, 32-bit) and with `BehaviorFlags 0x40` agreeing with the
`MATERIALSOURCE7` caps test rather than falling through the software path.

**The last unnamed bit in the caps is a negative capability.** `VertexProcessingCaps` `0xbb` was recorded as TEXGEN,
MATERIALSOURCE7, DIRECTIONALLIGHTS, POSITIONALLIGHTS, LOCALVIEWER "and one unnamed `0x80` bit". `D3D8Caps.h` names it
**`D3DVTXPCAPS_NO_VSDT_UBYTE4`** — *the device does not support `D3DVSDT_UBYTE4` vertex elements*. So `0xbb` is exactly
those five capabilities plus one refusal, and the refusal is the part a rebuild has to honour: a vertex declaration that
packs a component as `UBYTE4` is unsupported on this device, which is the kind of constraint that fails silently as
mis-shaded geometry rather than as an error.

So nothing remains open in this entry: request, reported caps, fill site, the enumerants, the presentation flags and the
capability bits.

**Status.** Closed for both halves (request and report); `tools/xemu/bp-args.py` and
`tools/xemu/d3d-caps.py` are the instruments, and the three stub behaviours `bp-args.py` works around are in
`docs/XEMU.md`.

## U12. ~~The XBE entry point does not decode from the header~~ — resolved

**Was.** The header field at `0x128` reads `0x94B66E5C`. The documented retail key (`0xA8FC57AB`) decrypts it to
`0x3C4A39F7`, outside every section, so the entry looked unreadable. The earlier reader also mistook `0x118` (the
certificate address, `0x10184`) for the entry.

**Resolved.** The field is XOR-encrypted with the **debug-build** key `0x94859D4B`, giving **`0x0033F317`**, which
is inside `.text`. Three independent checks agree: the five bytes before the address are another function's
`xor eax,eax; ret 4` tail, so it is a function start; the body reads the XBE header back (`[0x10118]`,
`[0x10108]`), aligns the heap to 16 bytes and registers a static initialiser, which is what a CRT entry does; and
the retail key produces nothing mapped. `Xbe.entry`/`Xbe.entry_key` now carry it and `tools/xbe.py … sections`
prints it.

**Second half, also resolved.** Ghidra *was* told an entry, just the wrong one: `run-analysis.sh` passed
`0x10184` (the certificate) to both scripts. With the real entry passed, the analysis creates `XbeEntry` at
`0x0033F317` (114 bytes) and the function map goes 14,956 → 14,957 with nothing removed and no name changed.

## U13. Where a function's bytecode lives in its export (PLAN 3.7)

**Observed.** PLAN 3.7 needs a disassembler, and the reader is blocked on the *serialised* layout of a `UFunction`,
not on the opcode table: `tools/uelib` (pinned) maps opcode → token class in `src/Branch/DefaultEngineBranch.cs` and
gives every operand width in `src/Core/Tokens/*.cs`, so the decoding side is specified. What is missing is where the
script bytes start and how long they are inside the function's export payload.

**Two negatives, both measured, both worth keeping.**

1. **UELib's own reader does not transfer.** Its `UStruct.Deserialize` reads `Super`, `ScriptText`, `Children`, an
   optional `StructFlags`, `Line`, `TextPos`, `ByteScriptSize`, then the script — but parsing our 3,931 `Engine.u`
   function payloads that way validates for **1 of them** (identifier widths and the trailing function header were
   tried in both compact and `int32` forms; none fit).
2. **The content side anchors but does not locate.** Trivial bodies are unambiguous: `return true;` compiles to
   `EX_Return` + `EX_True` (`04 27`) and that pair sits exactly **12 bytes before the payload end in 424 functions**
   (`return false;` in 463). So the trailing 12 bytes are the function header and the script ends there — but no
   consistent size field precedes it: a dword at offset *k* with value `payload_end - 12 - (k+4)` exists in only
   **11 of 1,224** candidates.

**What is known.** The runtime side (`docs/NATIVE_VM.md`) reads `Function->Script` at object offset `+0x4c`, and the
interpreter treats `EX_Return` as the terminator, so the loader must fill that field from somewhere in the payload.

**What would settle it.** Decompile `UStruct::Serialize` in `default.xbe` and read the field order: it is the function
that writes `ScriptStorageSize` and the script bytes, and it is reachable through the class tables the project has
already named (`inventory/xbe_class_tables.csv`). Second route, cheaper if it works: find the *store* to `[reg+0x4c]`
in the loader with a Ghidra script and read backwards from it.

**Third session, 2026-10-26: the trailer is identified, the size field is not.** `docs/BYTECODE.md` lands the opcode
table, and its U13 probe (`python3 tools/uscript-dis.py --payloads System/Engine.u`, counts only, no payload bytes)
narrows this entry. Over `Engine.u`'s 3,842 `Function` exports with a payload of 16 bytes or more:

* **`FunctionFlags` is the dword at `payload_end-4`**: 439 of the 444 exports that join to `inventory/natives.csv` by
  (class, function) carry exactly that file's `function_flags`, so the last four payload bytes are flags and not
  script.
* **the script ends 7 bytes before the payload end** in most payloads: `04 0b 47` (`Return`, `Nothing`,
  `EndOfScript`) sits at `payload_end-10..end-8` in **3,197 of 3,842**. So the payload is
  `[header][script][3 bytes][flags]`, and only the header's field order and the script's length encoding are missing.
* **a size field in front of the script is not a plain int32 there**: a dword whose value equals the remaining length
  exists in **937** of the 3,842, and 518 of those are the 3-byte epilogue-only body; for a longer script no such
  dword is at that position.
* **and the walk cannot find the start instead**: requiring a token walk from a candidate offset that lands exactly on
  `payload_end-7` leaves **3,623 of 3,826** payloads with more than one candidate start (a scratch probe, not carried
  by the committed tool), so a self-delimiting walk is not a locator either.

**Fourth session, 2026-10-26: the tail is solved, the header's widths are not.** `UFunction::Serialize`
(`0x00039f10`) settles what the trailing bytes are, and its version gates explain why earlier readings of this
payload went wrong. After `UStruct::Serialize` it writes, in order, a `u16` (`+0x84`, the native token), a `u8`
(`+0x88`, operator precedence), the `u32` `FunctionFlags` (`+0x80`) and — **only when `FunctionFlags & 0x40` (Net)** —
a `u16` `RepOffset` (`+0x86`). The three fields a `UFunction` otherwise carries (`paramsSize`, `paramsCount`,
`returnValueOffset`) sit behind `if (Arch.Version < 0x40)` gates and this build is **version 130**, so they are
**not in the payload at all**; the body recomputes them at load by walking the `Children` chain. UELib's reader
applies the same gate (`PackageObjectLegacyVersion.Release64 = 64`), so for this build its tail order is
`NativeToken`, `OperPrec`, `FunctionFlags` — 7 bytes, or 9 with `RepOffset`.

Measured on `Engine.u`'s 3,842 `Function` payloads (`python3 tools/uscript-dis.py --payloads System/Engine.u`):

* the epilogue `04 0b 47` (Return, Nothing, and `47` = the `'G'` marker `UStruct::Serialize` appends to an
  uncompressed script) sits at `payload_end-10..end-8` in **3,197** payloads, and the `Net` flag is set in **0** of
  them;
* at `payload_end-12..end-10` in **201**, and in **all 201** the `Net` flag is set — the two extra bytes are the
  `RepOffset` the body writes. The trailer's length is therefore *predicted by a flag* with no exceptions in 3,398;
* **444** payloads carry it at neither position, which is the residue this entry now starts from;
* the script's size is a 4-byte field immediately in front of it in **804** payloads, and in exactly those the
  opcode table walks to the boundary. Those scripts are short (2 to ~30 bytes), so the evidence proves the layout
  rather than the table.

**Fifth session, 2026-10-28: the tail's fields are confirmed by content, and the header width is now the only
question left.** `tools/uscript-dis.py --payloads` takes the whole `System` directory (12,472 `Function` payloads,
797 joinable to `inventory/natives.csv`) and compares the `u16` at `payload_end-7` — `payload_end-9` when `Net` —
with the index the function's *script* declares in `native(1234)`:

* **791 of 797** payloads carry exactly the declared `NativeToken`; 5 carry a token where the script declares none
  and 1 the other way, **0 disagree in both**; `FunctionFlags` matches in **790 of 797**. The field order written
  down from `UFunction::Serialize` is therefore checked by a value that appears in two unrelated places, not by
  position alone.
* the epilogue counts over the corpus are **11,379** at 7 bytes, **337** at 9 (all Net) and **756** at neither —
  that last number is the scriptless native half, which is why it sits just under `natives.csv`'s 797.
* **the size field's position is still not derivable**, and two hypotheses have now been tested against each other
  over the 2,166 payloads where a *unique* dword equals the distance to the epilogue: `UStruct::Serialize`
  (`0x000392b0`) writes `Super`, a `Children` chain, `FriendlyName`, `StructFlags` (version > 119), `Line`,
  `TextPos`, `ScriptStorageSize`, then the script; a header of *N* compact indexes plus 16 fixed bytes fits 596
  payloads at two leading references, 22 at three and 618 at four — i.e. no fixed count, so the variable part is
  most likely the `Children` chain (one reference per parameter). **Next test, not tried:** take the parameter
  count from the export table (exports whose `outer` is the function and whose class name ends in `Property`),
  predict the start as `Super` + one reference per child + `FriendlyName` + 16, and require the walk from the
  predicted offset to end exactly on the epilogue.

  **That test has now been run, and the children-chain prediction does not hold.** Over the same 2,171 payloads, the
  prediction `Super` + one reference per child + `FriendlyName` + 16 is exact for **181**, and off by +1/+2/+3 for
  722/639/258 — adding one leading name index raises the exact count to **904** and leaves residuals spread either
  way, which is what a wrong rule looks like rather than a missing byte. Using the walker as the locator is no help
  either: walking from the predicted offset, and from ±3 around it, succeeds for 3,030 payloads at the predicted
  offset against 3,545 at **+2**, i.e. no peak where the rule says the start is — a wrong start still lands on a
  boundary in a quarter of payloads because most scripts are short. So the header width is neither a fixed count of
  references nor the `Children` chain alone, and `uscript-dis` keeps refusing rather than guessing. The two routes
  left are the ones this entry started with: `UStruct::Deserialize` in the image (the reader, not the writer), or a
  payload whose script's first token is unambiguous in the *source* — a function whose `.uc` body begins with a
  distinctive literal — used to pin one start and work outward.

**What is left is the header.** It serialises the struct's `Next`, `Super` and `Children` object references and its
`FriendlyName`, then a `u32` (written when `Version > 119`), then `Line` and `TextPos`, then the size — but the
four indices are archive-encoded and their widths vary per payload (the 804 size fields land at offsets 19..24).
For the other 3,038 payloads no dword at any of the first 48 offsets equals the script's length, so a size field
found by value is not the general rule. **Do not run the walk backwards from the tail to find the start**: a walk
started anywhere near the header walks hundreds of bytes before desynchronising, which is a property of a wrong
start rather than of the table (and 3,623 of 3,826 payloads have more than one start that reaches the boundary).

**Sixth session, 2026-10-29: the header's encoded part is pinned and the `Children`-chain rule is dead.**
`tools/uscript-dis.py --header` decodes the payload's leading values with the archive's own compact index and
requires the **sixth** to be the export's `FriendlyName` name index: that aligns **12,360** payloads, and it is
**11,687 of the 11,716** that carry the epilogue (99.75%) — so the header's last field is identified by content, the
same way the tail's was. The count of values in front of it is **constant at five** for every payload, whatever the
parameter count, which is what the previous session's test got wrong: `Super` + one reference per parameter is not
the rule, and the earlier +1/+2/+3 residuals were the encoded *widths*, not a missing reference. Resolved against the
package tables, the five are `v1` = `Super` (import 3,226, same-named function in a parent class 2,406, zero 6,728),
`v2` = `Next` (another function of the same class 10,529), `v4` = `Children` (a child of this function 9,223), and
`v0`/`v3` always zero.

**What that leaves is the fixed run after the name.** With the writer body's three `u32`s plus the size — 16 bytes
past `FriendlyName` — the size dword equals the remaining length in **672** payloads and the walk from there reaches
the epilogue in **1,975**; the rest fail at that start in the walker's bad-token case (3,824) or on an unterminated
parameter list (1,617), and the failures concentrate in the long scripts, so the 1,975 that land say nothing about
them. The two explanations still standing are therefore (a) a field
in the fixed run that the reading of `UStruct::Serialize` misses, and (b) the opcode table's 35 unnamed opcodes
being what stops the walk. **The test that separates them is a script whose first token the shipped `ScriptText`
fixes** — a body that begins with a literal the table classifies unambiguously — and it is now the cheapest route,
because everything needed is in the packages.

**Seventh session, 2026-10-29: the serializer's call sites are measured, and the loader is a vtable slot.**
`tools/ghidra/ghidra_scripts/Callers.java` exports every function that references an address, so the load side can be
looked for from the reader rather than guessed. `UStruct::Serialize` (`0x000392b0`) has **exactly two direct call
sites** — `0x000394c9` inside `0x000394c0`, and `0x00039f1a` inside `UFunction::Serialize` (`0x00039f10`), which is
the order `docs/BYTECODE.md` documents — and `UFunction::Serialize` itself has **none**, because it is dispatched
through a class table. So **the linker never calls the struct serializer directly**: the payload's header is read by
whatever `Object->Serialize(Ar)` virtual call the export loader makes, and a search for a call to `0x000392b0` from
linker code cannot succeed. The route that remains is the vtable slot, which the project already has named for 492
class tables (`inventory/xbe_class_tables.csv`).

**And the header decode does not line up with what that serializer writes.** Decoding the payload from offset 0 puts
`FriendlyName` sixth in **7,104 of 7,115** `Function` payloads in `Engine.u` and `StargateGame.u`, but decoding from
offset 2 puts it third in 4,629, fourth in 2,121 and fifth in 354 — a variable count that **does not track the export
table's child count** (three values with 0 children: 899 payloads, with 1: 1,472, with 4: 321). So the variable part of
the header is not the parameter list, and the leading values are not simply `Super` + `Children` as the body reads.
Two readings survive: a fixed prefix of linker bytes in front of the struct's own output, or a value whose decoded
width differs from its stored width. Neither is measured yet, and the fixed run after the name stays open on top of it.

**Eighth session, 2026-10-29: the header is a fixed four values for a class and five for a function, and classes are
the control.** A class runs the same `UStruct::Serialize` and carries no `UFunction` tail, so it separates "a field per
child" from "a fixed header" without any reading of the body: a class's children range from 1 (`Time`, `Locale`) to 618
(`Actor`) and **every one of the 2,316 aligned classes holds four values** in front of `FriendlyName`; every one of the
12,355 aligned functions holds five. The `Children`-chain model is therefore dead as a width rule, and the residuals
that killed the earlier per-parameter prediction were compact-encoding widths.

What the five values are, over the whole corpus: `v0` always zero, `v1` = `Super` (3,226 imports, 2,406 same-named
functions in a parent class), `v2` = `Next` (another function of the same outer, 10,529), `v3` always zero, `v4` =
`Children` (9,218). For a class the order shifts: `[Super][0][Children][…]` (2,317 of 2,318 resolve `v2` to a child).

The fixed run after the name is the last piece, and the class control cannot reach it: **no class payload carries the
`04 0b 47` epilogue at all (2,319 of 2,319)**, so a class's script is not stored the way a function's is and there is no
end to measure the run against. On functions the dword at `name_end+16` equals the distance to the epilogue in **2,141**
payloads and the walk from there reaches it in 1,975; the ones that miss fail on the walker's refusals spread across
the opcode range, so the start is probably still wrong for them and the run's length is not settled.

**Ninth session, 2026-10-29: the locator is solved — the script starts 16 bytes past `FriendlyName`.** Three
independent readings agree, and `python3 tools/uscript-dis.py --start System` reproduces all of them:

* the **floor**: an empty body still pays the epilogue and the trailer, so the smallest payload after `FriendlyName` is
  the run plus 3 plus 7 (9 when `Net`). Measured: **25** is the floor over 12,360 payloads, with spikes at **26**
  (1,380) and **28** (801) = `16+3+7` and `16+3+9`. A 12-byte run would floor at 22, where nothing appears.
* the **walk depth**: from `name_end + 16` the decoder gets 16–63 bytes in 3,494 payloads, 64–255 in 1,486, past 256
  in 86, and all the way to the epilogue in 3,328. A wrong start desynchronises within a token or two — that is 979.
* the **dword at +12** is not the script's length: larger than the physical script in 9,298 payloads, equal in 2,052,
  never smaller. So the fourth word of the run is another field, and no size field is required: `SerialSize` already
  fixes the script's end.

That closes 3.7's *locator*: the start is computed from the header, not searched for. What is left is the opcode
table's coverage (the 979 early refusals plus the ~5,000 later ones are unnamed or mis-patterned opcodes) and the
identity of the run's four words.

**Tenth session, 2026-10-29: the disassembler runs on shipped functions, and the walk refusals have no single cause.**
`--script` disassembles a function from `name_end + 16` to the epilogue, and `--usage` runs the corpus: **3,444 of
11,687** scripted payloads walk clean end to end, and their opcode census (`inventory/opcode_usage.csv`, 153 opcodes)
is now the order the per-opcode work should be done in. The refusals are spread across the table — `VirtualFunction`
708, `BadToken` 690, `FinalFunction` 424, `LabelTable` 415, `0x77` 271, `0x00` 186 — and **a single-opcode fix does not
work**: giving `0x03` each operand width from 0 to 6, or an expression, completes at most **75 of its 690** payloads.
That is the signature of a desynchronisation earlier in the stream, which makes the walk refusals a per-opcode
investigation with the usage census as its guide, not a bug to be patched in one place.

**Eleventh session, 2026-10-29: five operand widths were four fixed bytes and are a compact index — 99.3% of scripts
now walk.** The walker's handlers for groups 0, 13, 14, 15 and 19 read an `int`, and `tools/opcode-table.py` recorded
that as `bytes:4`. Held one group at a time against the corpus, with the start now known, the payloads say the operand
is the archive's **compact index** (bit 7 sign, bit 6 continuation, six bits then seven per byte):

| groups as `bytes:4` (shipped) | groups 0, 14, 15 as `index` | + group 13 | + group 19 |
|---:|---:|---:|---:|
| 3,328 of 11,350 walk | 8,869 | 10,040 | **11,269** |

`--usage` over the whole corpus agrees: **11,602 of 11,687** scripted payloads walk clean, against 3,444 before, and
`--start`'s depth histogram moves with it (11,269 to the epilogue, 81 refusing at all). The table now regenerates with
`index` for those groups and `inventory/opcode_usage.csv` is the census of the new set. This is the per-opcode work
3.7 was waiting on, and it was one rule — not the 690-payload `BadToken` case, which a width change still rescues at
most 75 of.

**Twelfth session, 2026-10-29: the index operands resolve, and the encoding indexes two tables.** With 99.3% of
scripts walking, `--resolve` reads every index operand and asks the package what it lands on. The unambiguous tokens
agree perfectly — `FinalFunction` **5,424 of 5,424** resolve to a `Function`, `DynamicCast` **4,153 of 4,153** and
`MetaClassCast` **129 of 129** to a `Class`, every variable token to a property — which is a semantic check on the
operand rules that no walk can give, because a wrong width can still tile. The virtual and global call tokens do not
name objects at all: **10,405 of 13,398** `VirtualFunction` operands and **109 of 109** `GlobalFunction` operands name
a function the package declares, i.e. they index the **name table**, and `NameConst` does the same. So the same compact
codec indexes exports/imports on one token and names on another, and only the opcode distinguishes them.

**Thirteenth session, 2026-10-29: the corpus's call sites are a table.** `--calls` records every call in the 11,602
scripts that walk: **5,424 static** (`FinalFunction`, an object reference — **all 5,424 resolve to a `Function`**) and
**13,507 dynamic** (`VirtualFunction`, `GlobalFunction`, a name), of which **10,514** name a function the package itself
declares. `inventory/script_calls.csv` carries package, class, function, token, dispatch, target and target class. The
2,993 dynamic sites whose name is not declared locally are not a defect to fix but a fact to carry: the name table is
per package, so a call into a native parent's function is indistinguishable from a call into a sibling package's until
the hierarchy is consulted.

**2026-11-11: the hierarchy is consulted, and a quarter of the dynamic calls land above the caller.**
`--calls` now resolves a by-name target along the caller's super chain, in the package that declares each ancestor
(`inventory/classes.csv`'s `package_of_super`), and writes the declaring class to a `resolved_in` column: of the
13,507 dynamic sites, **9,628 (71%) name a function declared on the chain -- 5,136 on the caller's own class and
2,246 on an ancestor**, 305 `Engine.Actor`, 244 `Engine.Pawn`, 187 `Editor.BrushBuilder`, 135 `Engine.Interaction`.
So the "2,993 not declared locally" are two different things: 2,246 are a parent's function, which the hierarchy
does place, and **6,125 remain unresolvable from the site by construction** -- a virtual call resolves on the
receiver's class and the site names no receiver (`SetText` 156, `SetFont` 139, `ShouldCrouch` 63). A rebuild has to
carry the ancestor's declaration for the first group; the second needs a receiver, not a better name table.

**Later the same day: the second group splits, and the first group's number was wrong.** Counting that 9,628 against
its own components gives 5,136 + 2,246 = 7,382, and 13,507 - 6,125 is 7,382 as well, so the chain places **7,382
(55%)**, not 9,628 -- a correction to the entry above. The 6,125 the chain cannot place are not names the build does
not have: `--calls` now also indexes every `Function` export of the 18 packages by name (a state's functions counted
against the class that owns the state), and **2,712 site(s) across 1,080 names reach a class that is the only one in
the corpus declaring that name** (`ShouldCrouch` -> `Engine.Pawn` 63, `AddMenuItem` -> `UWindow.UWindowPulldownMenu`
58, `SetPosImmediate` -> `StargateGame.UIWidget` 51), so the call can reach exactly one implementation whatever the
receiver is. The remaining **3,413 sites over 736 names** are declared by two or more classes -- `SetText` 156 over
5, `SetFont` 139 over 4, `GetValue` 56 over 10, `WhatToDoNext` 52 over 16 -- and placing those needs the receiver's
**static type**, which the bytecode does not carry beside the call. So U13's call table is now resolved to 74% of
its dynamic sites (7,382 + 2,712 of 13,507) rather than 55%, and the last quarter is a receiver-typing problem, not
a name-table one.

**2026-11-11, the receiver measurement: the site does carry its receiver, and it is the expression in front of the
call.** The counts in the three paragraphs above are superseded -- a site inside a `State` was attributed to the
state rather than to the class that owns it, which alone placed **869 more sites on the chain** (7,382 -> **8,251**)
and cut the sites with nothing at all in front of them from 145 to **17**; a self-call always has a declarer on its
chain, so that collapse is the check on the attribution. A by-name call carries no receiver operand because the
compiler has already emitted the object: the **expression immediately in front of the call token** is what the VM
dispatches on. `--calls` now reads it, types it where its token can name a class (a property's declared type from
`inventory/class_properties.csv`, a cast's target, a `Context`'s inner expression) and places the call on the
**receiver's** chain, `receiver:Pkg.Class` in `resolved_in`, with the token and the type in two new columns. **1,228
sites (9%) over 419 names** are placed that way, 198 distinct receiver classes (`Pawn` 80, `UIWidget` 76,
`SquadAIBasic` 65, `Controller` 51, `UWindowComboControl` 50): `Engine.Touch ClientMessage()` has a `Pawn` in front
and lands on `Engine.Pawn`. The corpus-only lookup consequently shrinks to **2,332 (945 names)** and the residue to
**1,696 sites over 412 names**, which is now a *typing* gap: **1,207** have an object expression whose type the corpus
does not record (**628 a local variable** -- a local's type is not a class property, so it is not in
`class_properties.csv` -- and 579 a property the script does not type, arrays/delegates/pointer natives), and **489**
have a completed value in front (a self-call whose declarer the corpus does not carry, or a receiver the walk did not
reach). So **11,811 of the 13,507 (87%)** by-name sites name a declaring class. One caveat, measured: **820** of the
8,251 chain-resolved sites would *also* be placed by the expression in front (a statement ending in an object leaves
one beside the next call), so the pass prefers the chain reading and writes the receiver class into every row it does
place. The obvious next instrument is the local-variable declarations, and it is worth 628 sites.

**2026-11-11, the local-variable declarations: the operand is a record the function owns, the type is in the
source the class ships.** A `LocalVariable` operand is not an index into a locals array -- it resolves to a
property export whose **outer is the calling function** in 540 of 540 local receiver sites in `Engine.u` (389
`ObjectProperty`, 62 `IntProperty`, 37 `StrProperty`, 23 `ClassProperty`, 9 `StructProperty`, 7
`ArrayProperty`), so the record names the variable and nothing else. Its payload does **not** carry the type
where a reader can reach it: of the 281 `ObjectProperty` locals whose source type is known, no payload offset
names that class for more than 30 (offset 4: 30, offset 5: 16, offset 3: 8), so `[ArrayDim][class reference]`
is not what this cook writes. The class ships its own `ScriptText`, and `local <Type> <Name>;` plus the
parameter list bind exactly the name the export table gives, so `--calls` parses each class's source once per
package and reads the type from there. **490 of the 628 local sites are placed that way**, which takes the
untyped locals to **138** and the by-name sites that name a declaring class from 11,811 to **12,301 of 13,507
(91%)**; the residue is **1,206 sites**, 717 with an untyped object expression (138 locals, 579 properties the
script does not type) and 489 with a completed value in front. The control is a shuffle, and it is a flag now
(`--calls --shuffle`): the same walk with each class's declared types rotated onto a neighbouring name leaves
**12,753 of 13,507 (94.4%)** by-name sites naming a declaring class against **13,258 (98.2%)** as shipped, and the
typed-local receiver placements fall **582 -> 80** (whole receiver group **2,641 -> 2,123**) -- so about six in
seven of the local placements are the declaration deciding, and the survivors are names that land on any chain.
What is left of this route
is a local whose source binds no class -- no `ScriptText` for the class, no declaration for the name, two
different declarations of it, or a declared type that is not a class. The 579 untyped properties are the next
instrument, and their declarations come from the tagged property stream that `class_properties.csv` is read
from.

**2026-11-11, later the same day: the numbers above are superseded, and the residue has names.** `--calls` now
counts every site that stays unplaced by *why* its expression typed to nothing, and two labels that used to
overlap are separate: **656** unplaced sites with an object expression that names no class at all, **47** that
typed to a class whose chain declares no function of that name (`Pawn` 14, `BotBase` 14, `GameHUD` 4, fifteen
more over other classes), and **489** with a completed value in front -- **1,192**, so by-name sites naming a
declaring class are **12,315 of 13,507 (91%)**. Of the 656: **474 reference a property no package in the corpus
declares** (`UIWidget` 80, `HaakenMK2Weapon` 59, `Instigator` 56, `Controller` 48, `Pawn` 41, `Outer` 36),
**81 a local whose class's source has no declaration for the name**, **71 a literal or cast that names no
class**, **30 a token that is not a variable**. The largest bucket is therefore **not a script-typing gap a
better walk could close**: an import names an object in another package, so these are properties declared
outside `System` or declared natively, and the only reading that would type them is the native property table
(`docs/NATIVE_PROPERTIES.md`), not the packages. The split also found a real bug: the type-syntax reader knew
`Class<>`/`array<>` and not the lowercase `class<>` the scripts themselves write, which cost 14 sites; with
both spellings accepted the receiver group is 1,732 sites over 546 names and the local share 504.

**2026-11-11, the last of the call residue: the index was keyed on the state, the class was matched on its case.**
The residue above was announced as "a dispatch question", and two thirds of it was not: it was the same class of bug as
`class<LocalMessage>` -- a lookup keyed on a spelling nothing else uses. **(a)** A function declared inside a `State` is
owned by the class that compiles the state, but the by-name index was keyed on the function's *outer* export, which is
the `State`: `IsUnconscious` (declared in `state BotUnconscious`) sat under a name no chain walks. Keying it by the
owning class places **223** chain sites (own class +197, ancestor -127 -- the nearer declarer is the state the caller's
class owns) and 8 receiver sites, and the corpus-alone group falls 2,332 -> 2,290, for **8,321 on the chain**.
**(b)** UnrealScript matches a class name case-insensitively while the source spells `pawn`, `inventory`, `GameHUD`:
folding the case places **26** more receiver sites (`pawn` 14, `GameHUD` 4, `inventory` 2, `pickup` 2, `controller`,
`vehicle`) and types 25 more locals (**1,757** on the receiver's chain, 529 with a local in front). **(c)** The typed
residue -- 47 sites whose expression names a class whose chain lacks the call name -- is then **16**: a base-typed
receiver can hold any subclass, so `--calls` looks *below* the receiver as its last step and **6** place on the one
descendant that declares the name (`IsUnconscious`, `GetAggroLevel` -> `StargateGame.BotEnemy`, 3 each; the first is a
state function, which is why (a) and (c) meet on the same name). The other **10** are the dispatch the entry predicted:
`CallToArms` 3, `UnPossess`, `Possess` over several descendants, `GetMoveTarget` 2, `GetMyPlayer`, `TakeOver`,
`SetPawnClass` only outside the subtree -- and **0 names absent from the corpus**, so what remains is which object, not
which build. Total: **12,374 of 13,507 by-name sites (91.6%)** name a declaring class; the 1,133 that do not are 654
untyped expressions (473 an import no package declares, 81 a local its source does not declare, 70 a literal or cast,
30 not a variable), 10 typed-and-unplaceable, and 469 a completed value in front. `inventory/script_calls.csv` moved
**400 rows**, 327 of them in `resolved_in`.

**2026-11-11, same day: the import branch was dead code, and the reason was a `U`.** The 473 "a property no package
declares" were not absent from the packages: the tagged property stream names the property class `UObjectProperty`
and an import names it `ObjectProperty`, so `c[1] == kind` never matched, and the branch below it (`_class_of_type(c[3])`
on a three-field tuple) could never have run either. Comparing the names without the prefix types **233 more imported
receivers** -- the receiver's chain 1,757 -> **1,954**, the untyped-object residue 654 -> **421** -- and takes by-name
placement to **12,571 of 13,507 (93.1%)**. The 240 imports left in the residue name a property that two or more
packages declare with *different* types (`UIWidget` 61, `HaakenMK2Weapon` 50, `Controller` 48), and the import's outer
already names the owning class (`Pawn` 33, `GUI` 30, `GUIListBox` 16), so the next instrument is to prefer the owner's
declaration instead of requiring the corpus to agree.

**2026-11-11, and the residue above is closed by that instrument: the import's own outer settles the vote.** The 240
sites named a property that two or more packages declare with *different* types, and requiring the whole corpus to
agree was the wrong rule -- `UIWidget.Type` and `GUIText.Type` are different variables, not a tie to break by count.
An import's `OuterIndex` names the class that declares the property, and that is the declaration the compiler resolved
against, so `_receiver_reading` now prefers the owner's own record. **423 receiver readings** come from a disagreeing
import and type that way (`Pawn` 177, `Actor` 57, `GUI` 57, `LevelInfo` 46, `GUIListBox` 37, `BotBase` 19; 15 owner
classes), and **all 240 sites that were unplaced** place: the receiver's chain 1,954 -> **2,194**, by-name placement
**12,811 of 13,507 (94.8%)**, the unplaced residue **936 -> 696**. What is left is 181 expressions that name no class
at all (81 a local its source does not declare, 70 a literal or cast, 30 not a variable -- **no import**), **46**
typed to a class whose chain and subtree lack the name (`Object` 36, `BotBase` 12, `UnrealScriptedSequence` 3, `Pawn`
1; `ClientMessage` 25 of the names, a dispatch over every class in the build) and **469** a completed value in front.
The rule's control: where every declaring package agrees (700 sites) the owner's own class agrees 700 of 700 and
differs 0, so it supplies the vote a tie was missing rather than outvoting a consensus. The remaining gap is which
*object* a completed-value or `Object`-typed site calls on -- not something another reading of these packages can
settle.

**2026-11-11, second half of the same residue: an array element is an object expression and the caller had never asked
for one.** 430 of the 469 "completed value in front" sites were `A[i].Foo()`: the token in front of the call is
`ArrayElement` 349 or `DynamicArrayElement` 81, its two children are the index and the array (in that order, measured),
and the element's class is the array's declared element type (`array<Pawn>` -> `Pawn`). The reading branch alone moved
**nothing** -- `--calls` only asked `_receiver_reading` about a token in `OBJECT_TOKENS` -- so the fix is the set plus
the branch: **501 sites type over 49 (token, class) pairs** and **390 place** on the receiver's chain (2,194 ->
**2,584**), for **13,201 of 13,507 by-name sites placed (97.7%)** and a residue of **696 -> 306**. It also exposed
that a tagged type carrying a struct's inlining flags (`export editinline Order`, `editinlinenotify GUIComponent`) had
been read as a class name: a class is one identifier, so those 21 sites are now "declared, but not as a class" and no
placement moves. What is left of the 306: 221 object expressions that name no class (81 a local its source does not
declare, 70 a literal or cast, 40 an array element of a non-class array, 30 not a variable), 46 typed to a class whose
chain and subtree lack the name (`Object` 36 -- a dispatch over every class in the build) and 39 a completed value in
front. The next reading worth trying is the callee's **declared return type** (12 `FinalFunction` and 5
`VirtualFunction` receivers), which needs a function's return type off the same `ScriptText`; not attempted.

**2026-11-11, and the return-type reading is attempted: the residue it was pointed at is not there, but a spelling bug
beside it placed 57 sites.** `source_returns` reads a function's declared return type off the same `ScriptText` (the
first group of `_SRC_FUNC`), and `_receiver_reading` answers a call-token receiver from it: a `FinalFunction` names its
Function export, so the callee's class is that export's outer (a `State`'s function belongs to the class that owns the
state), and a `VirtualFunction`/`GlobalFunction` callee is resolved on the caller's chain. `OBJECT_TOKENS` had to gain
the three call tokens first, or the branch is unreachable -- the same gate that cost the array round a session.
**822 sites** front a by-name call with another call; **72 type** from the callee's declaration (`sound` 33,
`PlayerController` 22, `SGFormation` 6), **534 name a callee that returns nothing**, **131 an imported `Function`**
(declared in another package -- the route for anyone who wants it, though only 12 of those sites are unplaced), 72 a
return value that is not a class, 11 a callee whose class declares no return type for it and 2 outside the caller's
chain. Only **4** placements come from it, because most of those 822 were already placed on the caller's chain, and
the 39 "completed value in front" turned out to be mostly statement tails (`JumpIfNot` 1,250 sites asked, `Let` 520,
`Jump` 318), not receivers. Two readings beside it did the work instead: the **ancestor's** `ScriptText` for a local
its own class does not declare (**7**, `Engine.Vehicle` 3, `Engine.Actor` 2, `StargateGame.DeathMatch` 2), and
**matching a declared name without case** the way the compiler does (**149 sites**: `Msg` 30, `t` 13, `i` 12, `Dir` 8
-- the same defect as `pawn` and `class<LocalMessage>`). By-name placement **13,201 -> 13,258 of 13,507 (98.2%)**,
residue **306 -> 249**, the receiver's chain 2,584 -> **2,641**, untyped locals **81 -> 28**. What is left is 181
expressions that name no class, 46 a base- or `Object`-typed dispatch and 22 statement tails, and none of those is a
question another reading of these eighteen packages can answer -- which is the negative this entry closes on.

**Fourteenth session, 2026-10-29: two negatives worth keeping.** The 85 scripts that still refuse after the operand
correction are a per-opcode tail, not a rule: `LabelTable` non-termination 16, then `0x52` 6, `0x54` 5, `0x49` 5,
`0x03` 4, `0x4c` 3, `0x2b` 3 and four parameter lists ending on `0xff`. And **class scripts are not compressed**: all
2,319 `Class` payloads were tried at five offsets past `FriendlyName`, with four skips and both zlib framings, and none
inflates to something that starts with a `Return` or ends on the `'G'` marker. Since no class carries the `04 0b 47`
epilogue either, a class's script is stored some third way — a fact to carry, not a lead.

**The image route was attempted and its address is wrong.** `LinkerLoad::Serialize` at `0x000515d0`, named in this
entry as the definitive route, is **not a function start**: `ExportAt.java` reports "no function at this address"
after `SeedGaps` has run, and the cached decompilations of the neighbourhood (`0x00038dc0` = `UObject::Serialize`,
`0x00037110` = the 4-byte field writer, `0x00036740` = a byte writer) contain no reader for this header. So the
route needs the real address first, from a call site into the export loader, rather than the number recorded here.

**What would settle it, now that the tail is known.** The remaining question is only how the script's length is
encoded in front of it, so read the *load* side rather than the payload bytes: `LinkerLoad`'s own `Serialize`
(`0x000515d0`, slot 11 of the `LinkerLoad` table in `inventory/class_serialize_slots.csv`) is the code that fills
`Function->Script` and its size, and the store to `[reg+0x4c]` is the anchor to read backwards from.

**Why it has not been attempted from those two routes yet.** Two sessions tried the payload-bytes route first; this
entry exists so the third starts from the reader, not from another alignment guess.

**Sixth session, 2026-10-29: the header's encoded part is pinned and the `Children`-chain rule is dead.**
`tools/uscript-dis.py --header` decodes the payload's leading values with the archive's own compact index and
requires the **sixth** to be the export's `FriendlyName` name index: that aligns **12,360** payloads, and it is
**11,687 of the 11,716** that carry the epilogue (99.75%) — so the header's last field is identified by content, the
same way the tail's was. The count of values in front of it is **constant at five** for every payload, whatever the
parameter count, which is what the previous session's test got wrong: `Super` + one reference per parameter is not
the rule, and the earlier +1/+2/+3 residuals were the encoded *widths*, not a missing reference. Resolved against the
package tables, the five are `v1` = `Super` (import 3,226, same-named function in a parent class 2,406, zero 6,728),
`v2` = `Next` (another function of the same class 10,529), `v4` = `Children` (a child of this function 9,223), and
`v0`/`v3` always zero.

**What that leaves is the fixed run after the name.** With the writer body's three `u32`s plus the size — 16 bytes
past `FriendlyName` — the size dword equals the remaining length in **672** payloads and the walk from there reaches
the epilogue in **1,975**; the rest fail at that start in the walker's bad-token case (3,824) or on an unterminated
parameter list (1,617), and the failures concentrate in the long scripts, so the 1,975 that land say nothing about
them. The two explanations still standing are therefore (a) a field
in the fixed run that the reading of `UStruct::Serialize` misses, and (b) the opcode table's 35 unnamed opcodes
being what stops the walk. **The test that separates them is a script whose first token the shipped `ScriptText`
fixes** — a body that begins with a literal the table classifies unambiguously — and it is now the cheapest route,
because everything needed is in the packages.

**Seventh session, 2026-10-29: the serializer's call sites are measured, and the loader is a vtable slot.**
`tools/ghidra/ghidra_scripts/Callers.java` exports every function that references an address, so the load side can be
looked for from the reader rather than guessed. `UStruct::Serialize` (`0x000392b0`) has **exactly two direct call
sites** — `0x000394c9` inside `0x000394c0`, and `0x00039f1a` inside `UFunction::Serialize` (`0x00039f10`), which is
the order `docs/BYTECODE.md` documents — and `UFunction::Serialize` itself has **none**, because it is dispatched
through a class table. So **the linker never calls the struct serializer directly**: the payload's header is read by
whatever `Object->Serialize(Ar)` virtual call the export loader makes, and a search for a call to `0x000392b0` from
linker code cannot succeed. The route that remains is the vtable slot, which the project already has named for 492
class tables (`inventory/xbe_class_tables.csv`).

**And the header decode does not line up with what that serializer writes.** Decoding the payload from offset 0 puts
`FriendlyName` sixth in **7,104 of 7,115** `Function` payloads in `Engine.u` and `StargateGame.u`, but decoding from
offset 2 puts it third in 4,629, fourth in 2,121 and fifth in 354 — a variable count that **does not track the export
table's child count** (three values with 0 children: 899 payloads, with 1: 1,472, with 4: 321). So the variable part of
the header is not the parameter list, and the leading values are not simply `Super` + `Children` as the body reads.
Two readings survive: a fixed prefix of linker bytes in front of the struct's own output, or a value whose decoded
width differs from its stored width. Neither is measured yet, and the fixed run after the name stays open on top of it.

**Eighth session, 2026-10-29: the header is a fixed four values for a class and five for a function, and classes are
the control.** A class runs the same `UStruct::Serialize` and carries no `UFunction` tail, so it separates "a field per
child" from "a fixed header" without any reading of the body: a class's children range from 1 (`Time`, `Locale`) to 618
(`Actor`) and **every one of the 2,316 aligned classes holds four values** in front of `FriendlyName`; every one of the
12,355 aligned functions holds five. The `Children`-chain model is therefore dead as a width rule, and the residuals
that killed the earlier per-parameter prediction were compact-encoding widths.

What the five values are, over the whole corpus: `v0` always zero, `v1` = `Super` (3,226 imports, 2,406 same-named
functions in a parent class), `v2` = `Next` (another function of the same outer, 10,529), `v3` always zero, `v4` =
`Children` (9,218). For a class the order shifts: `[Super][0][Children][…]` (2,317 of 2,318 resolve `v2` to a child).

The fixed run after the name is the last piece, and the class control cannot reach it: **no class payload carries the
`04 0b 47` epilogue at all (2,319 of 2,319)**, so a class's script is not stored the way a function's is and there is no
end to measure the run against. On functions the dword at `name_end+16` equals the distance to the epilogue in **2,141**
payloads and the walk from there reaches it in 1,975; the ones that miss fail on the walker's refusals spread across
the opcode range, so the start is probably still wrong for them and the run's length is not settled.

**Ninth session, 2026-10-29: the locator is solved — the script starts 16 bytes past `FriendlyName`.** Three
independent readings agree, and `python3 tools/uscript-dis.py --start System` reproduces all of them:

* the **floor**: an empty body still pays the epilogue and the trailer, so the smallest payload after `FriendlyName` is
  the run plus 3 plus 7 (9 when `Net`). Measured: **25** is the floor over 12,360 payloads, with spikes at **26**
  (1,380) and **28** (801) = `16+3+7` and `16+3+9`. A 12-byte run would floor at 22, where nothing appears.
* the **walk depth**: from `name_end + 16` the decoder gets 16–63 bytes in 3,494 payloads, 64–255 in 1,486, past 256
  in 86, and all the way to the epilogue in 3,328. A wrong start desynchronises within a token or two — that is 979.
* the **dword at +12** is not the script's length: larger than the physical script in 9,298 payloads, equal in 2,052,
  never smaller. So the fourth word of the run is another field, and no size field is required: `SerialSize` already
  fixes the script's end.

That closes 3.7's *locator*: the start is computed from the header, not searched for. What is left is the opcode
table's coverage (the 979 early refusals plus the ~5,000 later ones are unnamed or mis-patterned opcodes) and the
identity of the run's four words.

**Tenth session, 2026-10-29: the disassembler runs on shipped functions, and the walk refusals have no single cause.**
`--script` disassembles a function from `name_end + 16` to the epilogue, and `--usage` runs the corpus: **3,444 of
11,687** scripted payloads walk clean end to end, and their opcode census (`inventory/opcode_usage.csv`, 153 opcodes)
is now the order the per-opcode work should be done in. The refusals are spread across the table — `VirtualFunction`
708, `BadToken` 690, `FinalFunction` 424, `LabelTable` 415, `0x77` 271, `0x00` 186 — and **a single-opcode fix does not
work**: giving `0x03` each operand width from 0 to 6, or an expression, completes at most **75 of its 690** payloads.
That is the signature of a desynchronisation earlier in the stream, which makes the walk refusals a per-opcode
investigation with the usage census as its guide, not a bug to be patched in one place.

**Eleventh session, 2026-10-29: five operand widths were four fixed bytes and are a compact index — 99.3% of scripts
now walk.** The walker's handlers for groups 0, 13, 14, 15 and 19 read an `int`, and `tools/opcode-table.py` recorded
that as `bytes:4`. Held one group at a time against the corpus, with the start now known, the payloads say the operand
is the archive's **compact index** (bit 7 sign, bit 6 continuation, six bits then seven per byte):

| groups as `bytes:4` (shipped) | groups 0, 14, 15 as `index` | + group 13 | + group 19 |
|---:|---:|---:|---:|
| 3,328 of 11,350 walk | 8,869 | 10,040 | **11,269** |

`--usage` over the whole corpus agrees: **11,602 of 11,687** scripted payloads walk clean, against 3,444 before, and
`--start`'s depth histogram moves with it (11,269 to the epilogue, 81 refusing at all). The table now regenerates with
`index` for those groups and `inventory/opcode_usage.csv` is the census of the new set. This is the per-opcode work
3.7 was waiting on, and it was one rule — not the 690-payload `BadToken` case, which a width change still rescues at
most 75 of.

**2026-11-12, the start is anchored on the shipped source, and the walk that used to prove it proves nothing.**
`tools/uscript-dis.py --start-scan` walks from every delta in `name_end+8..+40` and counts the ones that land on the
epilogue: over `Engine.u` that share is **99.3% at +14, 99.2% at +16, 87.1% at +11, 79.3% at +13** and 73% at +30,
because most opcodes are one byte and a garbage stream consumes the payload exactly. So "the walk from +16 reaches the
epilogue" is a coverage figure for the opcode table, not a locator, and the same is true of the payload-floor reading
(a floor of 25 bytes fits any 16-byte run that keeps `3 + 7` behind it). The anchor that discriminates is content:
a `Function` export's class ships its `ScriptText`, so a body opening with `return true;`/`return false;`/`return;`/
`return 0;`/`return 1;`/`if (`/`assert (` fixes its first opcode bytes (`04 27`, `04 28`, `04 0b`, `04 25`, `04 26`,
`07`, `09`), and `--start-anchor` asks which `name_end + delta` carries them. An `if (` or `assert (` body is **not** an anchor: this compiler evaluates the condition before it emits the
conditional jump, so `07`/`09` is not the body's first byte — with those two in the list, 597 of 716 payloads that
matched at no delta carried the expected byte nowhere in the payload at all, which is what a wrong anchor looks
like. On the `return`-only population (`04 27`, `04 28`, `04 0b`, `04 25`, `04 26`) the 18 packages give **658 anchored
payloads, 225 with the expected bytes exactly at +16 and all 225 walking from there to the epilogue**, against at
most **4** at any other delta in `+4..+24` and **0** at payload offset 0. Two residues stay open and are counted:
**422** anchored payloads carry the expected bytes at no delta in `+4..+24` (216 `0428`, 153 `0427`), a
header-alignment question now that the anchor is valid; and the dword at `name_end+12` equals the script's length in
**223 of 236** rows the anchor matched, while corpus-wide it is larger far more often — so it is a size whose
relation to the script is not constant, and it is still unidentified.

**2026-11-12, later: the 422 were a mispairing, and two rules close the locator.** `--start-anchor` had keyed its
declaration by the function *name* alone, so a single class's `return false;` anchored every same-named `Function`
export in the package (`Destroyed` is exported from dozens of classes in `Engine.u` alone); those payloads were then
searched for bytes their own source never contained, which is why 422 of 658 matched at no delta. Keyed by
(class, function) — the export's own `Outer` — and with the literal's opcode chosen by the declaration's **declared
return type** (no return type writes `return <expr>;` as a bare `Return Nothing`, `04 0b`; `float` writes `04 1e`
plus the float; `byte` writes `04 24` plus the byte; only `bool`/`int` reach `04 25`/`04 26`/`04 27`/`04 28`), the 18
packages give **441 anchored payloads, of which 422 carry the expected bytes exactly at `name_end+16` and all 422
walk from there to the epilogue**, against at most **9** at any other delta in `+4..+40` and **0** at payload offset
0. What is left is **12** payloads (3 compile to an empty body, 8 open with `07`, 1 with `04 82`), 31 declarations
made twice in one class, 10 whose return type has no measured rule, and the 2,137 `Function` exports owned by a
`State` object, which this key does not reach. The dword at `name_end+12` is the script's length in **420 of the 422**
rows whose start is +16 — true of this trivial-`return` population and not of the corpus, where the same dword is
larger far more often: the field is equal here and still unidentified.

**2026-11-12, later still: a state's body is reachable from the class's own ScriptText.** The 2,137 `Function`
exports owned by a `State` object are not class declarations, but the class's `ScriptText` does carry its
`state <name> { ... }` blocks, so keying those payloads by (class, state, function) applies the same three rules —
and they hold there even more sharply: **93 anchored, 92 at `name_end+16`, all 92 walking**, 1 with no match (its
body compiles empty). With the 441 class-owned payloads that makes **534 anchored, 514 at +16 and all 514 walking**,
at most 10 at any other delta in `+4..+40`, 0 at payload offset 0, and the dword at `name_end+12` equal to the
script's length in **512 of the 514** rows whose start is +16. What remains unanchored is 31 declarations made twice
under one key and 10 whose return type has no measured rule; what remains unmatched is 13 payloads (4 empty bodies,
8 opening with `07`, 1 with `04 82`). A trap worth recording: offsets inside a spliced state body are already
relative to it, so `first_statement_kind(body, m.end())` — not `m.end() - block_offset` — is the call, and the wrong
one turns the 92-of-93 peak into a flat histogram over `+16..+39`.

**2026-11-12, later again: the residue was the anchor reading a state's body as the class's.** `--start-anchor
--lists N` now names each unmatched payload instead of only counting it (`--lists` prints the expected bytes, what
the payload carries at +16, whether those walk, and the dword at `name_end+12`, plus the two off-population groups),
and the 12 of the 13 above came back as one cause: the class-level pass ran the declaration regex over the whole
`ScriptText`, which also matches every function declared inside a `state { … }` block. Where the class's own
declaration is not an anchor — `Engine.u`'s `Weapon.IsFiring` is `return ((Instigator != None) && …)`, while a state's
`IsFiring` is `return true;` — the state's literal became the class-level expectation, and the class-owned export was
searched for bytes only the state's body has. Blanking those spans before the class-level pass (same length, so every
offset stays valid) takes the corpus to **540 anchored, 536 at `name_end+16` and all 536 walking**, at most 10 at any
other delta (`+18` only, its `+21`/`+22`/`+28` tails gone), **2** declarations dropped as doubled, **10** with no
measured rule, and **4** unmatched. All four are one shape and are not a header misread: they carry `04 0b 47` with a
length field of 3, so the compiled body is empty — `Pawn.CanMultiJump`, `Pawn.CanDoubleJump`,
`ScriptedController.SetRouteToGoal`, `BotEnemy[BotUnconscious].WeaponFireAgain`. **A literal `return` can compile to
nothing, but it is not the rule:** the other 422 bool-literal declarations emit `04 27`/`04 28`, and nothing in the
payload separates the four (same `0x00020000` flags), so what would settle it is their own declaration text and one
`--script` read per case.

**2026-11-12, closing it: their declaration text was the answer, and it has no body.**
**2026-11-17: the corpus count is 906, and the payload says which side is short.** The 82 above were the bodiless
declarations one anchor read reached; `tools/text-stubs.py` reads the question over every class text and every
`Function` export: **906 of the 11,411 declarations the grammar's rule reads** have no body, **903** end in `;`, **2**
put the body after an `#endif` and **1** is a `ScriptText` truncated inside a body. **794** are exported by the class
itself, **112** by a `State` of it and **0** by nothing -- so "implemented in a state or in native code" is now 112 for
the state half and **0** native. The payload is the second half: **759 compile to the empty script**
(`03 00 00 00 04 0b 47` before the trailer), **147 carry a longer one** of which 23 are forward declarations, leaving
**124 bodies the live text does not spell** (the largest `UWindow.UURLTextArea.TextAreaClipText` 734 bytes). The
control keeps it honest: 441 bodied declarations compile to the same empty script too, so the test is *no code*
against *code*. Depth: `docs/PACKAGE_SCRIPT_TEXT.md`, artifact `inventory/text_stubs.csv`.

**2026-11-17, later: the 124 were the reader's, and the text loses one body.** Two rules were answering a
declaration with a record from a scope it does not live in. **227 of the 906 stubs are written inside a `state`
block**, and each is bound by the compiler to that state's own `Function` export -- every one of them compiles to
the empty script -- while the census asked the class and got its script: bodied stubs fall **147 -> 15** and the
"bodies the text does not spell" **124 -> 1**. The other rule was the duplicate test: it looked only *below* the
declaration, and the same text can declare a name again *above* it, so **12** of the 15 are a bodyless
re-declaration of a name the class already defines (2 are forward declarations, 1 is the truncated `ScriptText` of
`UWindow.UWindowURLTextArea.TextAreaClipText`). A third answer came with them: **11** class-level declarations
name a function only a `State` of the class binds, so "every stub has an export" was itself the class-over-state
preference. The comment join the previous note asked for is negative and now measured: joining
`inventory/class_text_bodies.csv`'s 197 commented bodies by package/class/name, **0** of the 15 matches a commented
body of its own name (the 1 residue's class ships no block comment at all), against a **23 of 647** (3.6%) name
rate over every stub name. Depth: `docs/PACKAGE_SCRIPT_TEXT.md`, artifact `inventory/text_stubs.csv` (columns
`scope`, `redeclared_back`, `comment`).
 `function bool CanMultiJump();`
— a declaration-only stub, implemented in a state or in native code. The anchor's body finder takes the first `{`
after the parameter list, so for every such stub it paired the *next* function's body: 82 declarations in the corpus
are like this (all the `VoiceChatReplicationInfo` accessors among them), each searched for a literal its own export
never contained. Checking `;` before `{` and treating the payload as a prediction instead gives
**466 anchored, 466 at `name_end+16`, all 466 walking, 0 unmatched**, with **82 of 82** bodiless payloads compiled to
the empty script and none carrying one — so the four "empty bodies" above were the compiler being right and the parser
being wrong, and the 70 `04 0b` payloads that had been counted as anchored were anchored on a borrowed `return;`.
The two remaining exclusions are `Weapon.GetErrorVec` and `Weapon.GetFireStart`, each declared both `native` and with a
body; they are filed under the bodied declaration (and that body's first statement is not a literal, so they are not
anchors either).

**Sixth session, 2026-11-12, and this closes it: the field is the script's size in memory, and there is no length
to find.** The dword at `name_end+12` is **the script with every compact index operand widened to four bytes** —
`len(script) + sum(4 - width)` over its index operands. `python3 tools/uscript-dis.py --sizefield System` measures
it exactly in **11,485 of 11,602** walked payloads (98.99%), against **2,141** (18.45%) that carry the stored
length; the 464 of 466 above equal it only because those `return` bodies have no operand to widen. That agrees
with the loader, which widens those operands on the way into memory (`StargateHUD.DrawOrderTarget`'s log call is
`b8 2a` in the package and `a0 1e 26 01` in the guest), and it explains why every search for a *length* in front
of a script failed: the loader reads the payload's `SerialSize`, and this field is a check on an extent instead
— a candidate end must satisfy it, which is the first test here that does not depend on the opcode table.
The residue is **117 payloads** (97 above the prediction, 20 below, four of them with a dword in the millions, so
their header decode is ambiguous); `--sizefield --lists N` names each row with its index widths, and **no single
operand class explains them** — every pattern item's count per residue row was compared against the difference and
nothing fits — so they are individual token encodings, not a second rule.

**Seventh session, 2026-11-12: the residue is asked per row, and 99 of the 117 have no first operand to blame.**
`--diverge` tries every span of every residue row as *the* explanation, in the two shapes a single operand can take:
an `index` the compiler did not widen (moving the prediction by `-(4 - width)`) or a `fixed` operand whose bytes decode
as a compact index of exactly its own width (moving it by `+(4 - width)` while the walk stays put). **9 rows have
exactly one** such operand -- 81 `index-not-widened` sites at op `01`, 31 at `00`, 7 at `1b`, and 19 `fixed-is-index`
sites at op `39`, 10 at `2c` -- 9 have several, and **99 have none**, so most of the set is not a mis-widthed operand
but an accumulated difference. The corpus-wide rule test agrees: 2,376 single-feature rules (`dword - widened ==
k * count(feature)` over 297 features of the rows, k 1..8) were tried against all 11,602 walked rows and **none is
exact**; the closest leaves 70 rows. One arithmetic reading is dead rather than merely unproven: the largest
difference is **+4 in 40 rows over at least eight classes** (`GUI.GUIController` 5, `GUI.GUIMessageBox` 4,
`StargateGame.GameMenu` 4), and a `case` value widened from u16 to u32 would have fitted 2 of the 117 while 58 *exact*
rows carry a case. **What would settle the +4 mode is a guest read**: the same instrument that proved the widening
(`StargateHUD.DrawOrderTarget`, `b8 2a` in the package against `a0 1e 26 01` in RAM) applied to one +4 row
(`Engine.StreamPlaylist.AddStream`, dword 200 against a predicted 196) shows which bytes the loader added where the
files cannot speak. The four rows carried as "header decode ambiguous" are one smaller step further in: `--diverge`
searches the 44 header bytes for a dword equal to the prediction at every offset, and **none of the four carries one**
(11,665,408; 3,932,095; 7,798,660; 261,119 differences), so their dword is not this field read a few bytes off -- it is
a payload whose header this reader misaligns, and only a live loader read names what it actually is.

**And the anchor now accounts for every declaration in the corpus**: 466 anchored, 2 declared twice under one
key, 82 with no body, and **0 unanchored payloads carrying a script** — a line `--start-anchor` prints for this
claim, since a row there would be a declaration with an unmeasured return type *and* a script to measure it from.
So the `vector`/`rotator`/`struct`/`array` literal encodings an earlier note named as the next measurement are
not exercised by any shipped body: every declaration that named one of those types is a bodiless stub
(`Weapon.UpdateLeadLag` `rotator/zero`, `VoiceChatReplicationInfo`'s three `array<voicechatroom>/false` accessors
and two `int/false` counters, `BotEnemy.SquadCoverRequest` `esquadcover/false`), and the `vector/zero` row appears
in neither residue.

**Eleventh session, 2026-11-12: the `+4` mode is one opcode's operand -- measured in a guest, then confirmed on
the files.** The previous sessions' feature census counted *tokens*, and the missing quantity lives inside one: the
`0x43` `DelegateFunction` reference is **two compact indices**, not the four fixed bytes the table recorded.
`tools/xemu/script-ram.py` searches a `pmemsave` image for a script's memory model (opcodes and fixed operands exact,
every index operand four wildcard bytes) and measures where the copy's epilogue actually sits. On `Engine.u`'s
`StreamPlaylist.AddStream` (script 146, dword 200, predicted 196) the copy at `0x00cd84c0` agrees with the model for
**176 bytes**, disagrees first at the `0x43` reference -- **8 bytes in RAM** against 4 in the file -- and then agrees
with the model's whole tail **shifted by exactly +4**, ending on the same epilogue: the copy is **200 bytes**, the
field's own number, and `45 1b` / `7b 06` are two two-byte indices, which is exactly the +4 the field counts.
With the row corrected to `index,index,expr`: **11,608 of 11,687 payloads walk (was 11,602), 11,565 of 11,608 satisfy
the identity (99.63%, was 11,485 of 11,602), and the residue falls from 117 rows to 43** -- six previously-refused
payloads now walk and none regressed. **What is left** is 43 rows: `-3` is now the largest shape (14, an index the
loader does not widen, i.e. this question in the other direction), with small `+-1..+-10` differences and the three
million-scale rows this entry already carries as a misaligned header. Each of those needs the same guest instrument
rather than another file-side census.

**Twelfth session, 2026-11-12: the `-3` and `-6` rows read in a guest, and the chosen slot is not the token class.**
The mirror residue is the model over-widening, not the loader mis-reading: `StreamBase.ConvertToFileExtension`
(field 207, predicted 210) has a copy at `0x00cd8b00` that is **207 bytes -- the field's own number** and `205 + 2`,
with 208 of 210 model bytes agreeing; `GameMessage.GetString` (499 against 505) and `TexOscillatorTriggered.Trigger`
(174 against 180) land on their fields the same way. `Trigger`'s last six bytes name the mechanism: the model has four
wildcards, `86 00`, four more, `39 3a`, while the copy carries `07 86 00 9b 39 3a` -- **two slots of one byte**, one
per -3. And the opcode does not decide it: one `LocalVariable` operand in `ConvertToFileExtension` is four bytes in
the copy and the script's last one stays a single byte, so the residual question is not "which opcode" but "which
slot", and each of the 43 residue rows now has a location this instrument can name. The listing that made these rows
findable is fixed in the same change (`--sizefield --lists` printed `Class`, the metaclass, for every row).

**Twelfth session, 2026-11-12: the residue is a slot width, and 10 of the 43 rows are answered.** The dword is not one
field with an exception list; it is `len(script) + sum(4 - width)` over the slots the *loader* widened, and a guest
copy is the only witness to which those are. `tools/xemu/script-ram.py --residue CSV` aligns the model span by span
(an index operand free to be 1, 2 or 4 bytes) over six existing `pmemsave` images: **13 rows align completely, 10 of
those copies are the field's own number**, and the difference is exactly the 1-2 slots left at file width -- all of
them one byte wide, on `op00`/`op01`/`op02` (9/3/1). Neither the opcode nor the operand's value selects them.
`InitializeParsers`, `EnableShadows` and `CalcPathPoint` (the three million-scale fields) have complete copies of the
*model's* length, so those payloads simply do not carry this field at `name_end+12`. The 30 rows still without a copy
split into "not resident in these six images" (`GamePlay.u`, `IpDrv.u`, `StargateContent.u`: 0 spans) and a real
divergence (`Actor.DisplayDebug` at 212 of 1,605 spans, where three slots the model counts as one byte hold four-byte
pointers -- the reverse of the `-3` rows). **What would settle the rest:** name the token at `DisplayDebug`'s stop
from the copy (the bytes are in the model at file offset `0x165`), which is the last row whose difference is not a
slot this reading can already name; and re-read the 8 `StargateMenus.u` and 7 `UWindow.u` rows against a dump taken
with a menu open, since no body of those packages is resident in an in-game image.

**2026-11-12, the stop is a four-byte *opcode* prefix that only some literals get, and a global rule does not fit.**
`tools/xemu/script-ram.py` carries a second model (`op1f`: an `op 1f` opcode is four bytes, the literal after it
unchanged) and reports which rule read each copy. On `Actor.DisplayDebug` the eight `StringConst`s inside the 455
bytes the strict model reproduces are all copied verbatim, and only the two at file 0x167/0x16a are expanded -- 2 of
that script's 83. So widening every `op 1f` desynchronises at the first unexpanded literal (16 spans, 32 bytes), and
keying on the preceding `0f 00` pair reaches 214 spans before the second expanded literal: the deciding property is
per literal, not per opcode and not the preceding token. The four bytes are the same value `0x00fe4980` for both
literals, in all six dumps, 125 times in one 128 MiB image; the target reads as zeros and pointers rather than text,
and `default.xbe` does not contain that dword at all (0 matches), so it is a load-time heap address, not something the
image names -- "a resolved pointer to this literal" is what the bytes disprove. Corpus-wide the rule closes **0 of the
30 unaligned rows**. It also corrects the literal above: it is ` REMOTE ROLE ` (`54 45`), not ` REMOVE ROLE `. **What
would settle it** is the handler rather than the payload: the body behind `GNatives[0x1f]` (`docs/NATIVE_VM.md`) says
whether the four-byte slot is read at all, or a byte-diff over many more copies correlates which literals expand
inside one script.
**2026-11-12, the handler is read and it reads no four-byte slot.** `GNatives[0x1f]` is
`intUObjectexecStringConst` at `0x00047bf0`, 69 bytes (`tools/gnatives-body.py --slot 31`, listed in
`docs/NATIVE_VM.md`): it copies the literal at `FFrame::Code` through a fixed `0x400`-cap helper into the result
`FString` and advances `Code` **one byte at a time** to the NUL and one past it. So the token has no count and no
operand, and the executor's own opcode read is a single byte (`0x48ce5`), which makes the copy's `80 49 fe 00` at both
stops opcode `0x80` (`GNatives[128]`, `execLeft`) plus three operand bytes -- the two literals are not read through
slot 31 from those offsets. The `op1f` model in `script-ram.py` keeps the right byte count and loses the wrong claim:
what the loader writes there is a **replaced opcode**, not a widened `StringConst`. **What is left** is who writes it
-- read the 16 bytes at `0x00fe4980` and the object they point into (125 such dwords in one 128 MiB image, all in a
`0xfe4xxx` heap page of the same shape), or break at `0x48cf5` with `Actor.DisplayDebug` running and read the opcode
that actually arrives at the stop -- and re-read the 8 `StargateMenus.u` / 7 `UWindow.u` rows against a dump taken
with a menu open, which no run has done yet.
**2026-11-12, a menu-open dump does not place the 15 menu rows, and "not resident" is disproved.** A seventh image taken
with the front end's menus open (`$WORK/menu1/ram.bin`, `frame-diff` passed) reads the 8 `StargateMenus.u` rows at
9/9/0/5/5/1/1/5 spans and the 7 `UWindow.u` rows at 0/10/0/5/0/0/0 -- no complete copy, the same 5-10 span peak, so
the menu packages' bodies are not laid out at the modelled offsets even while a menu is running. The image does answer
whether they are there: `tools/xemu/resident-names.py --residue` counts each row's class name in the `FNameEntry` pool
(wide name at `+0x0c`), and **41 of the 43 residue rows' class names are resident in it**, the two exceptions being
`UDebugMenu.u`'s `UGraphParticlePage` and `UDebugMenuBar` -- the package `docs/NATIVE_VM.md` already measured as never
loaded. Two of the six in-game images read the same way (`msg1/try1`, `xemu/findtext4`): `GamePlay.u`,
`StargateContent.u` and `StargateVehicles.u`'s class names are resident in both, while `findtext4` lacks `ExtrasPage`,
a menu class that image never loads -- so the counter separates images, and the earlier "no body of theirs in any of
the six images, not resident" line was an inference from a failed anchor, not a measurement. **What is left** here is
one instrument, not more images: locate a copy by a *content* anchor (a literal the function carries) instead of a
prefix, and read the true script start back from the guest -- the same start problem U13's first rows were about.

**2026-11-12, a content anchor places none of the residue rows, and it clears the *start* of the ones it reaches.**
`tools/xemu/script-ram.py --anchor-literal` derives a copy's start from a literal the script carries
(`hit - model offset`) rather than from the model's prefix, which is the route this entry's last line asked for. Over
the 43 `--sizefield` residue rows against the four 128 MiB images still on disk it closes **0 of the 30 unaligned
rows** -- 13 complete copies and 10 the field's own number, unchanged -- and the population says why: **21 of the 30
carry no literal of 6+ bytes at all**, and **6 of the 9 that do** (three of them `StargateMenus.u` buttons) carry one
that occurs nowhere in any of the four images, so those scripts are absent from the guest rather than hard to anchor.
The three rows that do hit align exactly as far as the prefix search did (`Actor.DisplayDebug` 212 of 1,605 spans from
45 candidate starts, `LadderInfo.UpdateLadders` 0 of 415, `CommandInterface.executeScriptCommand` 0 of 286), so a
wrong start was never what they were missing; **14 of the 30 align nothing at all** (0 spans, e.g. `GameMessage.GetString`
0 of 285, `UWindowWindow.WindowEvent` 0 of 323, `UWindowListBox.DrawItem` 0 of 193). Where a copy is placed the anchor
also answers the start from the guest side: on `PlayerController.ServerJoinVoiceChannel` (327 bytes at `0x00d72000`)
and `StargateWeapon.PlayFiring` (464 at `0x012dc700`) the 16 bytes in front of the derived start match the payload's
header tail in 9 and 10 of 16 positions, never more than 2 from the right, so the export's header does not precede the
script in memory and `name_end + 16` is confirmed from the guest. **What would settle the rest** is an image taken
while one of those functions is running rather than a better anchor: a break (or a read of the `Script` store) at
`0x48cf5` with the menu's own class live, and -- for the `op 1f` wedge inside `Actor.DisplayDebug` -- the writer of the
`0x00fe4980` dword, which no image names and `default.xbe` does not contain.



**2026-11-13: the call residue is named, and the two readings it lost were the tool's.** `--calls --lists N` prints
every site of the untyped-object residue with its package, class, function, call name, the token in front and that
token's operand name; the 181 sites were five shapes -- 70 casts, 28 locals, 40 array elements, 25 struct members, 18
others -- and two of them were reading gaps. A cast names its class through the package's **import** table whenever the
class is declared elsewhere, and the cast branch consulted only the export table; and the shipped source writes
`protected` (and `exec`) before a declaration, which the modifier list did not accept, so a class's own
`protected final event PushMenu` was never keyed and its `local GUIPage NewMenu` read as undeclared. Reading the import
and accepting the modifiers takes the residue **181 -> 83**, by-name placement to **13,356 of 13,507 (98.9%)** and the
receiver's chain to **2,738 sites** (was 2,641). **What is left** is 40 array elements of *struct* arrays (an element
of a struct array is not an object: a negative, not a gap), 25 struct members whose declared type is a class
(`StargateGame.SquadMenu.PostRender`'s `FaceWidget`, `GoauldConsoleHud.DrawHUD`'s `Message`), 17 call results whose
callee is an import with no return type in this corpus, and one local of `Engine.InteractionMaster.AddInteraction`.
**What would settle the 25** is the struct's own member declarations, which the class `ScriptText` carries -- the same
file-level parse as the local pass, with no boot and no Ghidra round.


**2026-11-13, the struct members: the declared class is a `var` line in the class text, and it names 24 of 25.**
The residue after the cast and modifier fixes was 83 sites over five reasons, and 25 of them were a `StructMember`
whose record names the member (`FaceWidget`, `Message`) and, through its Outer, the struct (`SquadItemStruct`,
`HUDLocalizedMessage`) but not the member's class -- a property record carries the kind `ObjectProperty` and no
target class, the same limitation the local records have. The class text does carry it: a struct's members are
`var` lines inside the `struct` block of the declaring class (`SquadItemStruct` in `SquadMenu`, `BackupData` in
`MindControlCrystal`), which `source_structs` parses into `{struct: {member: type}}` and the tool indexes over the
whole corpus. Six of the 25 are *imports* (a class that uses another class's struct imports its members, and the
import's OuterIndex is the struct), so the reading follows that field too. **24 of 25 place on the receiver's
chain** and the twenty-fifth types to `BotBase`, where `Possess` remains a dispatch; by-name placement goes
**13,356 -> 13,385 of 13,507 (99.1%)** and the untyped-object residue **83 -> 53**. The count of "array element:
the array's type names no class" falls 40 -> 35 for the same reason -- five `Engine.MaplistManager` arrays are
struct members declared `array<...>`, so their element type was behind the same block.

**What the 53 are, and none of them is a struct any more.** 35 arrays whose element type is a struct (an element
of a struct array is not an object: a negative), 12 call results whose `FinalFunction` operand names no `Function`
of the package, 5 receivers typed to a class whose subtree does not declare the name, and 1 local the class text
does not declare. The next reading is one of those four, not another pass over the declarations: a `FinalFunction`
operand that lands outside the export table is either an import or a mis-read width, and the import branch that
named the struct members is the same test.


**2026-11-13, the twelfth shape is an import as well, and eleven of the twelve place.** The twelve residue sites
whose receiver expression is a call result read "the operand names no Function of this package", and the operand
was `PlayerOwner` -- not a variable but a function `UWindow` declares, imported into the menu packages. The
`FinalFunction` reading consulted only the export table, so a static call to another package's function looked
like a gap; the import's own OuterIndex names the class that declares it, its return type is a `function` line in
that class's text, and `class_pairs` supplies the package to open. **The call-result reading goes 75 -> 131 sites
typed** (77 `playercontroller`, spelled lowercase in the UWindow source), **eleven of the twelve place** on the
receiver's chain, by-name placement **13,385 -> 13,396 of 13,507 (99.2%)**, the receiver's chain **2,767 ->
2,778**, and the untyped-object residue **53 -> 42**.

**What is left is four shapes, and only one of them is still a question about these packages.** 35 arrays whose
element type is a struct (a negative -- the element is not an object), 5 receivers whose name the caller's chain
does not declare (`GetMoveTarget`, `GetMyPlayer`, `TakeOver`, `SetPawnClass` -- classes outside the receiver's
subtree), 1 local `Engine.InteractionMaster.AddInteraction` declares and the class text does not, and 1 call
result whose callee is declared with no return type. Seven imported functions name a class the eighteen packages
do not declare, and every one of those sites is placed on the caller's chain anyway. So the call table's untyped
residue is 42 of 13,507 by-name sites, and the next pass over it would be a reading of the four shapes above, not
of another declaration.

**2026-11-13, the last local is a parse gap and not a missing declaration: a preprocessor directive sits between
the declaration and its body.** `Engine.InteractionMaster.AddInteraction` is declared twice in its class text, once
under `#ifdefXBOX` and once under `#ifndefXBOX`, and the body both share begins after the closing `#endif`, so the
brace scan stepped onto `#` and dropped it; the archive's own local records name it, the text does declare it, and
the two statements were one line apart. Stripping directive lines before the declaration parse types the local
(`Interaction`), takes the untyped-object residue **42 -> 41**, by-name placement to **13,397 of 13,507 (99.2%)**
and the receiver's chain to **2,779**, and empties the local shape entirely. The population is measured by the same
report: **4 declarations over 173 class texts** are split by a directive, and they are two functions declared twice
under a guard (`AddInteraction`, `StargatePawn.Talk`) -- so an `#ifdef`-guarded signature is now a parsed shape, not
a class-specific exception. **What is left in the residue is three shapes and no declaration**: 35 struct-array
elements (a negative), 5 receivers whose name the class subtree does not declare, and 1 call result whose callee has
no declared return type. **What would settle the 5** is whether their receiver's declared type is too narrow -- each
name is declared by a class outside the receiver's subtree, so the question is which class the site's object
expression really holds, and the receiver chain the tool already writes is the list to read them from.

**2026-11-13, a chained callee is resolved by the corpus too, and the four left are a dispatch.** A call in front
of a call is typed from its callee's declared return type, and the callee was looked up on the caller's super chain
only; the by-name call table already has a second, receiver-free lookup (a name exactly one class in the corpus
declares), so the chained callee now takes it as well. **One site places** (`StargatePawn.CreateShield`'s
`AskForShieldClass` -> `receiver:Engine.GameInfo`), three rows gain the `receiver_type` that says why, by-name
placement goes **13,397 -> 13,398 of 13,507**, the receiver's chain **2,779 -> 2,780**, and the untyped-object
residue **41 -> 40**. The four that stay untyped are named *with their declarer count*: `GetInstigator` 2 classes,
`SetSprinting` 2, `TeamIDLookup` 5, and one callee (`UnrealScriptedSequence`'s `Trigger`) with no declared return
type. **What would settle them is not another parse of this corpus:** several classes declare each name, so the
callee is a virtual dispatch whose receiver the site does not carry -- a runtime question, and the residue's first
shape of that kind.

**2026-11-13, most of the residue was two words inside the array's brackets.** The reason `--calls` gave for 35 sites
was "array element: the array's type names no class", and the pages had been reading it as "the array holds a struct"
for two rounds. The array's element type is `array<editconst editinline Stream>`, `array<export editinline
ScriptEvent>`, `array<editconst editinline direction>`: the tagged stream carries the property's modifiers *inside* the
angle brackets, `_class_of_type` unwrapped the brackets, and the rest -- `editconst editinline Stream` -- was handed on
as a class name, so a class named right there read as absent. Stripping the words `var` already accepts before the
unwrap, and letting a nested `>` follow a space (`array<class<Info> >` was captured one character short), **places all
35**: by-name placement **13,398 -> 13,433 of 13,507 (99.5%)**, the receiver's chain **2,780 -> 2,815**, the
untyped-object residue **40 -> 5**. So the "35 struct arrays" were class arrays -- `StreamPlaylist`, `direction`,
`ScriptEvent` -- and the residue that is left is a dispatch, not a declaration: **5 chained callees**, `GetInstigator`
(2 classes declare it) 2 sites, `TeamIDLookup` (5) 1, `SetSprinting` (2) 1, and one callee with no declared return type.
**A tag that names a struct is now named as one** rather than as an expression that names nothing (`array<PlaylistParser>`
after the strip is one identifier, and `source_structs` decides it), which moves no placement and takes the 157 rows
whose `receiver_type` spelled `vector`/`Rotator`/`IpAddr` down to 3 -- a class column no longer claims a class called
`vector`. **What would settle the 5** is not another parse: each is a virtual dispatch whose receiver the site does not
carry, the same runtime shape the chained-callee round named, so the residue now holds one kind of question and the
next reading of it needs a runtime receiver, not a better walk of these packages.

**2026-11-13, the last 54 receivers are a dispatch, and 36 of them are the root's own property.** The typed residue
(a receiver whose static type's chain declares no such name) is printed with names now: 54 sites, of which 7 place on
the one descendant that declares the name (`IsUnconscious` 4, `GetAggroLevel` 3), 42 stay a dispatch over several
descendants, 5 name a function only classes outside the subtree declare, and **0 name a function no class in the
corpus declares**. **36 of the 54 are `InstanceVariable Outer`** -- `Core.Object`'s `var native const object Outer`,
declared type the universal base -- so the descendant set is every declaring class in the corpus and the residue's
size is each name's declarer count (`ClientMessage` 3: `Pawn`, `PlayerController`, `Security`; `ConsoleCommand` 4;
`Possess` 5; `Save` 5; `ValidIndex` 2). The source those sites ship spells the call with no receiver and declares no
such function (`Engine.CheatManager` calls `ClientMessage` bare and neither it nor its chain declares one), so the
bytecode's `Outer` is the only reading, and for a call site the bytecode outranks the extracted text. **What would
settle the 42** is a receiver from a running image -- the static type is the root, so no walk of these packages can
narrow it -- while the five names outside the subtree (`GetMoveTarget`, `GetMyPlayer`, `TakeOver`, `SetPawnClass`)
are a different question the corpus can still be asked: what the field or local in front is *assigned*, which types
it far more sharply than its declaration does.

**2026-11-13, the five names outside the subtree were a package spelling, and the assignment walk is not needed.**
The question the entry above left open was answered by a cheaper measurement than the one it named: those five names
are not declared outside the receiver's subtree, their receivers' chains were **cut**. `classes.csv` spells a
package two ways -- its own `package` column carries the file's spelling (`GamePlay`) while `package_of_super` carries
the import's (`Gameplay`), 70 rows, all pointing into `GamePlay.u` -- and the super-chain index is keyed by
`(package, class)`, so every step into that one package landed on a key nothing holds and the walk stopped silently.
Twelve chain targets were unreachable that way, `ScriptedAction` alone the super of 46 classes. Folding the package to
the file's spelling (and printing the fold's own audit beside the chain line) takes the typed residue **54 -> 36** and
places **all eight** sites of those five names: `GetMoveTarget` on `receiver:Engine.AIScript` (2), `TakeOver` on
`receiver:GamePlay.ScriptedSequence` and `GamePlay.ScriptedSequence`'s chain (2), `SetPawnClass` on
`receiver:Engine.Controller`, and `GetMyPlayer` (3, one more than the count above) on
`GamePlay.ScriptedController`'s chain -- `UnrealScriptedSequence extends ScriptedSequence extends AIScript` and
`BotBase extends ScriptedController`, so both paths were inside the subtree of a chain that exists. By-name placement
**13,433 -> 13,461 of 13,507 (99.7%)**, the caller's chain **8,321 -> 8,413**, the corpus-alone lookup **2,290 ->
2,234**, `inventory/script_calls.csv` moves **109 rows and loses none** (92 onto the caller's chain, 28 onto a
resolution they lacked, 7 off a descendant guess). **What is left in the typed residue is 36 sites and one reading**:
`Outer` is the root's own `object` property, so an `Object`-typed receiver is a dispatch over every declaring class --
the runtime question above, unchanged and now the only one. A lesson worth carrying past this entry: a chain that
ends early and a class with nothing above it look identical from the outside, so a walk that folds case for *class*
names has to fold it for *package* names too, and should print how many steps it repaired.

**2026-11-14: the header's fourth word is exact in every payload, and the last four residue rows were a reader
defect.** `--sizefield` left four rows, all of them dwords that are multiples of 65,536 (262,144 / 3,932,160 /
7,798,784 / 11,665,408), which is a dword read two bytes late: the low u16 zero and the high u16 the size (4, 60, 119
and 178). The four payloads carry the export's name index as both the fifth and the sixth front value, and
`--sizefield` was still decoding the front for itself -- a loop that stopped on the first match -- while `locate()`,
which the disassembly half uses, reads six values and therefore already had the right name end. Reading the header
through `locate()` (which now returns `name_end` and the six front values) makes all four exact, so
`dword@name_end+12 == len(script) + sum(4 - width)` holds on **11,687 of 11,687 payloads** and the residue is empty;
`inventory/matching_baseline.csv` regenerates byte-identical. Nothing about where a script lives is open now: the start
is `name_end + 16`, the dword at `name_end + 12` is the script's size in memory, and the walk and the field check each
other on every payload the corpus has.

**2026-11-17: the jump operand is the guest copy's offset, and the model was already in this entry.** The 23,778
`Jump`/`JumpIfNot` operands land on a token start in file space only 23.11% of the time, against a 45.57% base rate,
so `docs/BYTECODE.md` called the widened base the missing piece -- while this entry's own tail already held it: the
dword at `name_end + 12` is `len(script) + sum(4 - width)` on 11,687 of 11,687 payloads, i.e. the memory image is the
file with every index operand at four bytes. Read in **that** space the same operands hit **23,778 of 23,778**
(100.00%) against a 33.49% base rate, and 80 copies placed in two `pmemsave` images agree length for length and start for
start (348 operands). `tools/jump-graph.py` now emits the graph (22,270 forward and 1,508 backward edges; 95.62% of statements
reachable; the 4,216 unreachable ones are **measured** there: 4,109 behind a `Return`, 107 behind an unconditional
`Jump`, 3,903 runs of a single statement, most of them the compiler's implicit return). `tools/jump-census.py` owns
the same count from its own walk and `--cross-check` holds the two artifacts together. **What is left is not the
encoding but its user**:
the target is a file offset, so a decompiler's branch rendering can consume it, and the `Case` scan (`execCase` walks
forward to the next `Case`) is modelled as an edge rather than measured in the guest.

**2026-11-29: the line word's count starts at the text start, and what was left is a text difference.** The
pair's line word read one line early on 430 rows, and every one of them is a class whose `ScriptText` begins
with blank line(s) before its first `class ` or `//` token: **52 classes** (409 rows with one blank line, 60
with two, 12 with four) open that way, the compiler counted the blank line as line 1, and the token strip the
tree's text readers make swallows it. Walking the cut back over each leading `\r\n` -- `tools/header-run.py`'s
`class_texts()` now does, and the artifact's `blanks` column records what it restored -- takes the exact count
from **10,967 of 11,477 (95.6%)** to **11,459 of 11,572 (99.0%)**, 405 of the 481 restored rows exact. What is
left is the character delta, which is the wider instrument: **269 rows in 72 classes**, **70** of them within four
characters, with the line word alone catching 113 of them in 20 classes -- the rows where the character delta is not
a whole number of lines. The largest shares are `GUI.moTextOption` 24,
`UWindow.WindowConsole` 16, `AmbientCreatures.TransientAmbientCreature` 15, and `StargateContent.ReetouWeapon` and
`StargateGame.StargatePawn` 14 each;
U46's per-class profile localizes each class's difference to the declaration it follows, and a diffable copy of the
source they were compiled from would settle it in one pass. The same read settles the rows that named no
declaration: **80** spell a `delegate`, **13** put their modifiers between `native(` and `function`, **193** are
`ignores` entries whose stub points at the character after the name, and exactly **1** names none in the text at all
(`BotScarab.DoBury`) -- the artifact's `decl_kind` column keeps the populations apart instead of one residue. Not settled here, and named rather
than guessed: the 112 operator payloads still `locate()` as `unaligned`, and their opening bytes do not decode
as the `Function` header's six values (the first value after the two NULs is not the export's name index), so
reading their run needs its own pass over the payload, not a wider cut.

**2026-11-30: the five values are resolved for every export, the run's four words are named, and a class's front
is five values, not four.** `tools/uscript-front.py` reads the front of each export and resolves it against the
tables (`inventory/export_front.csv`, 15,522 rows, `docs/COMPILE.md` *A declaration is added*). A `Function` front
is `[0][Super][Next][0][Children][FriendlyName]` -- five values before the name, as this entry measured, and
`v0`/`v3` are zero on **12,359 of 12,359**. `Super` is `0` on 6,727, an **import** on 3,226 and an **export that
is the same-named function of an ancestor class** on 2,406; `Next` is `0` on 783 and a **member of the same outer**
on 11,576 (10,512 of them functions, every one at a **lower** `TextPos`: the chain is the class in reverse
declaration order); `Children` is the head of the function's own parameter exports. The run after the name is
`(0, Line, TextPos, ScriptStorageSize)`: the size word equals the script's widened length on 11,683 of the 11,687
body-carrying payloads (the four it misses were this entry's residue), and the first word is 0 on every function.

**A class's payload carries five values, and the third is its `ScriptText` export** -- this entry's eighth session
read four. Measured: **2,316 of 2,316** aligned class fronts end on their own name five values in, the third equal
to the `TextBuffer`/`ScriptText` child's export index, the fourth the **member chain's head** (1,374 classes carry
one, 942 carry `0`), and the run is `(0, -1, -1, 0)` on 2,174 of 2,316 (a class has no body: no line, no position,
no size). The 112 `Function` payloads that still read as `unaligned` are the operator bodies this entry already
names; they are the only fronts the census cannot split.

## U14. Scripted input reaches the guest; one list step, and a mission load, do not (PLAN 7.2, 7.3)

The title boots to its real five-item menu and the frame is capturable, but nothing sent at it from the harness has
changed what it shows. Measured on 2026-10-30, guest executing throughout (`EIP` in user space at every check):
`xdotool key Down` targeted at the window (`XSendEvent`, which SDL ignores), the same through XTEST, XTEST after
`xdotool windowfocus --sync` (the X input focus *is* the xemu window), and XTEST with
`[input] background_input_capture = true` in the run's TOML — in every case the highlight stayed on `Continue` and the
frame moved by no more than the animated background's noise floor (591 pixels in a 640x480 crop at `-fuzz 15%`,
measured with no input sent at all). XTEST `a`, the pad's A button, produced no transition either.

**The input path is found (2026-10-30, later the same day): QMP `sendkey`.** With a `usb-kbd` attached to player 1's
hub (`device_add usb-kbd,port=1.3.2,id=kbd` — the documented `port=1.3` is the hub itself and is refused), `sendkey`
injects into the guest's own keyboard and needs no window focus, no SDL and no X. Measured: `ret` took the title to
`SELECT PROFILE` (18,790 pixels changed), `y` (the pad's Y) to `QUICK SELECT MAP` (2,867–9,753), `esc` (the pad's B) back
out (13,872), while arrows moved nothing (0–246, the noise floor) and `tab` opened no console. Without the keyboard
attached the same `sendkey` changed 0 pixels and still reported success, which is the trap to remember. What remains is
narrower than before: get the map list's highlight onto a campaign map (`M20A`…`M21D` are listed in-game) and select it —
arrows and `tab` do not move it — and then a mission load is demonstrated.

**The list moves by page, and the step it cannot take is one entry (2026-10-31).** `home` → index 0, one `pgdn` →
index 10, `end` → the last entry (16,760 / 14,803 / 14,134 pixels in the list's own crop), while `down`/`up`,
`left`/`right`, `kp_8`, `kp_2`, `ins`, `del`, `spc` and `tab` changed nothing (0–351). The list is **41 entries, ten per
page**, campaign maps inside it — and `M20A` is **entry 31**, so `home` + 3 `pgdn` and `end` + 1 `pgup` both land on
30. The missing step is the d-pad (`GUIVertList.InternalOnXControllerEvent` maps `XC_PadUp`/`XC_PadDown` to
`Up()`/`Down()`), i.e. the virtual pad below, and that is the whole of what U14 still needs. `A` (`ret`) on the page
does not load the highlighted map (13 pixels over 65 s, guest executing, double-tap included): the page's
`LoadMap()` is behind `XC_A` with `bButtonA=True`, but the focused list consumes that event first
(`GUIVertList.InternalOnXControllerEvent` returns `true` after `OnClick`) — or `Travel` refuses the
`?Game=StargateGame.StoryModeGame` URL. Those are the two candidates, and a pad on port 1 (or an assert dialog) tells
them apart. The harness bug behind two sessions of this: an `import` grab taken right after `sendkey` returns the
*pre-key* frame (0 pixels, where the next grab differs by 18,790), so `drive.py` now grabs twice per asserting shot
(`--regrab`).

**The earlier routes, kept because they say why `xdotool` cannot be the answer.** (1) A virtual pad: `/dev/uinput` is writable by the desktop user and
`python-evdev` is installed, so a `UInput` device can be created (`sg1-vpad` was created on `/dev/input/event27`) —
SDL reads an evdev gamepad with no window focus, so this is the one path that does not depend on the compositor handing
focus to an ssh-started process. It needs an SDL mapping so xemu treats the device as a controller, plus
`[input] gamepad_mappings` and `[input.bindings] port1` in the run's TOML. (2) If the virtual pad also shows nothing,
the question moves to the guest: whether this build reads the pad at all before the first frame, which the same
harness answers by sampling what the guest does after a click that must have an effect (a mission load changes the
screen by whole frames, not by the noise floor).

The distinction to keep: what is missing is **input injection**, not a boot or a display. Pixels were the weak channel
until the noise floor was measured; `cpu=` (QMP `EIP` sampling) is what says the guest is alive in the same run.

**Closed 2026-11-03: the virtual pad, and a map that loads.** `tools/xemu/vpad.py` puts a uinput gamepad on port 1
before xemu starts and `drive.py --step=pad=` presses it; `pad=down` steps the list one entry and `pad=a` **loads the
highlighted map** (in-game HUD, no assert dialog, `docs/XEMU.md`). Three traps sat between "pad created" and "the guest
moves": the first identity reused the *physical* pad's SDL GUID, `BTN_DPAD_*` made SDL map the d-pad to buttons instead
of the hats, and xemu merges its base-path settings over `-config_path` so auto-bind handed port 1 to the physical pad and
pushed the virtual one to port 2. The arithmetic is settled too: the list advances exactly one entry per press, so `M00` is index 10 and
31 presses really are `M12F` -- the older page table had been read off scrolled windows, not indices. `M00` now loads
from `Continue` (a profile-carrying EEPROM, `drive.py --eeprom`), with the tutorial overlay and no assert dialog.

## U15. ~~The console's `Tab=Type` binding does not open a console~~ -- corrected twice: it opens, draws nothing, and
keeps no output

`System/DefUser.ini:50` binds `Tab=Type`, `Engine/Console.uc:205` is `exec function Type()`, and `Default.ini` sets
`Console=Engine.Console` -- so the build intends a console on Tab. Measured 2026-11-03: `tab`, `grave_accent` and `kp_7`
each leave the screen unchanged in live gameplay with a guest keyboard attached, while typed letters do reach a
chat-shaped line (frames in `~/sg1/work/xemu/seq8`, `seq10`, `seq12`; tables in `docs/XEMU.md`).

**What would settle it:** attach the USB keyboard before the guest enumerates `XID` (the current `device_add` lands ~75 s
into the boot), or trace the scancode the Xbox kernel delivers for `sendkey tab`. If the kernel never produces `IK_Tab`,
the console is unreachable from the emulator's keyboard by construction and 7.3 needs the scripted-action route instead
(`GamePlay/ACTION_ConsoleCommand.uc` exists and runs console commands from level script).

**Corrected 2026-11-03, after the measurement in `docs/XEMU.md`.** The console does open on `Tab` and it does run what is
typed: `stat fps` produced a visible `60 cur FPS` / `59 avg FPS` overlay in two runs, one with the keyboard attached
during the boot and one after it. What is missing is the *window* -- the console draws nothing, and `bIgnoreKeys` swallows
the first keypress, so a command sent cold loses its first character. The open question is now output: a text-only
command leaves no on-screen trace.

**There is no scrollback to read, and the field this entry named does not exist (measured 2026-11-05).** All 18 packages
ship their `ScriptText`, so the classes are readable without a boot (`tools/pkg-script-text.py <dump>/System/<pkg>.u
--all --write $WORK/scripts`; 2,318 classes over the 18 packages):

| class | what it declares | configured? |
|---|---|---|
| `Engine.Console` (`Console.uc`) | `var string TypedStr, History[16];` -- no output field at all | **yes**: `Default.ini` sets `Console=Engine.Console` |
| `Engine.WindowConsole` | `var int Scrollback, NumLines, TopLine, TextLines;` -- its `Scrollback` is a **count**, not text | no |
| `GUI.ExtendedConsole` | `var array<string> Scrollback;` -- the only real scrollback buffer in the tree | no; it needs the disc rebuilt |

So "the console's scrollback is in guest memory (`Console.Scrollback`)" was wrong twice: `Console` has no such field, and
the only `array<string> Scrollback` belongs to a class this build never instantiates. **What is readable is the command
line**: `History[16]` holds the last sixteen commands, ring-buffered on `Enter` in `KeyType` via `HistoryTop`/`HistoryBot`,
so a memory channel can prove *a command was delivered* and never what it printed. For output, the usable assertions stay
the ones already measured: `stat fps`'s overlay (`docs/XEMU.md`) and `GamePlay/ACTION_ConsoleCommand.uc`, which runs
console commands from level script.

**The instrument that did not finish the read, and the route that would.** Scanning guest RAM for the `Console` class
table (`0x0050cb80`, 1088 bytes, `inventory/xbe_class_table_names.csv`) as a dword finds the constructor's own immediate
twice, at `0x00153bbc` and `0x00153c5f` -- both inside `.text`, because the store that installs the table is
`mov [ecx],0x50cb80`. Instances live **above the loaded image end** (`0x7d95e0` for this XBE), so the scan has to start
there; a 1 MiB-chunk sweep that begins below it aborts on an unmapped page (`read 0x7cc000+0x4000 failed`). The cheaper
route is `GObjObjects`: UE2 keeps every `UObject*` in one global array, and walking it would name the `Console` instance
in a few hundred reads instead of a 120 MiB sweep -- nothing in this tree has located that array yet.

**The object array is located, so the read has an instrument (measured 2026-11-06).** `UObject::GObjObjects` is at
`0x006c21b0` — 42,152 objects at the title — and `tools/xemu/objects.py` walks it into a class histogram
(`docs/XEMU.md`). That settles the route this entry called "the cheaper": objects are addressable by class without
a 120 MiB sweep, and a regression run can ask for a `PlayerController` or a `Level` by name. It does **not** settle
the `History[16]` read: at the title the only object on the `Console` class table holds a `defaultproperties` block,
which reads as the class default object, so the live console appears with a level. The remaining measurement is one
in-game run — `Tab`, a command, `Enter` — then `--class Console --strings` on the instance that run creates.

**The census names the master's slots, and the frame source failed the run (measured 2026-11-09).** `hudsay6` left one
question -- the client route reaches a `Console` that is the class default, so is there a *live* one anywhere? -- and
the answer needs a boot whose receipt runs. The instrument for it is now a census rather than a first-match screen:
`tools/xemu/hud-text.py`'s `master_slots()` reads every object pointer in the `InteractionMaster`'s block and prints
`offset -> target, class, name`, marking a target whose `Outer` is a `Package` (a class default) and one that sits on
the `Console` table; `consoles_from_client()` offers only non-default targets as a console, so a block holding the
default *and* a live console answers with the live one, and a block holding only the default says what it holds and
falls back to the array walk. Both shapes are in `--selftest`. The boot that would ask it did not get there: in
`hudsay7` the level loaded and the reader held the `GameHud` and its dialogue, while every frame from the map select
on was a uniform `(13,13,13)` (`02-mission.png` black 0.9965) and `05-precommands` could not be captured at all, so
`drive.py` exited 3 and killed the guest before the first keystroke; `hudsay8` reproduced the blank frames with one
visible xemu window throughout, so the X window is not the fix. **What would settle U15 now:** a run whose frames come
from QMP `screendump` (the emulated framebuffer, not `import -window`) -- or one with no post-load shots at all -- so
the census is reached and `History` is read.

**The read instrument exists and the three input traps are measured (2026-11-06).** `objects.py --fstrings` resolves
a UE2 `string` as the `(Data, Count)` pair it is, so a console's `History[16]` is readable once an instance exists
(validated on a live `PlayerProfile`: 21 pairs, 6 with text). Three negatives stand between that and the read, and
none of them is the console: a keyboard attached *after* the level loads is never read (0 px on `Tab`, `space`,
`stat fps`, `Return`); attached at 75 s the keys do arrive but a select press can be swallowed, and `drive.py` has no
per-press retry; and a killed `drive.py` leaves its `SG1 virtual pad` uinput device behind, which the next xemu binds
while every `pad=` step silently does nothing. What remains is one clean run with a single pad and the keyboard early,
then `--class Console --fstrings` on the instance — not another measurement of the console.

**The output channel is chosen by the HUD class, not by the console (measured 2026-11-06).** Six commands in one boot
(`god`, `say hello`, `enablecheats`, `god`, `addnotification hello`, `stat fps`) all reached `ConsoleCommand` —
`console-state.py` reads six populated `History[16]` slots — and only `stat fps` drew (`64 cur FPS`/`60 avg FPS` in a
2x crop). The reason is in the script text, not in the console: `StargateHUD` overrides both `Engine.HUD.DrawHUD` and
`Engine.HUD.DisplayMessages`, its `Message` has the engine's `AddTextMessage` call **commented out**, and it routes
`Say`/`TeamSay` to `SetSubtitle(Msg, 2.0, ...)` and every other type to `AddNotification` ->
`StargatePlayer.NotificationManager` -> `GameHud.SetNotifications`, a no-op unless the manager and a `GameHUD` both
exist. `Engine.HUD.TextMessages[8]` — the one message buffer an `Engine.Console` build would fill — is therefore never
filled on this disc, and the drawn channel is the game's own two-second subtitle. A frame 3 s after the submit cannot
see it, and the run's dump holds no stored copy of any of the three message strings. **What would settle it now:**
one boot whose per-command frame is taken *one second* after the submit (the tool does that since this run), plus a
read of `StargatePlayer.NotificationManager` and `GameHUDPtr` — no new external data, one game run.

**A submit delivers, and the receipt is `History[0]` plus an empty `TypedStr` (measured 2026-11-06).** `ret` reads
`Console.TypedStr` (`0x02661b00 +0x44`) at the `FString` assignment `EIP=0x1b300`, whose destination is a fresh heap
buffer, and the state it leaves is the receipt: three seconds later `TypedStr` is `0 0 0` and `History[0]` at `+0x50`
holds `0x07fde61c 6/6 ' hist'`. `History` is `var string History[16]` (`Console.uc:10`) — a static array of 16 inline
12-byte `FString` structs ending at `+0x110`, where `TypedStrPos` reads 5 -> 0 and `bTyping` 1 -> 0 — so
`tools/xemu/console-state.py --cr3 0xf000 --receipt TEXT` reads the slots by offset and exits 0 only when the text is
in a slot *and* the line is empty; the same dump taken before the submit exits 1. The earlier reading, "the trap is
the write", was the pre-execution interpretation of the same register file, and a dump taken at a watch is a
pre-submit snapshot because the guest resumes inside the same second. **What remains:** the console's output has no
sink at all (`Scrollback` belongs to `ExtendedConsole`, which this build never instantiates), and
`kp_enter`/`pad=start` were sent after a submit had already closed the console (`bTyping` 0) and remain untested.
`pad=a` is measured: with the line re-typed and dumped before and after the press, the A button changed neither
`TypedStr` nor `History`, so the pad has no console submit and a scripted console needs the keyboard. **`kp_enter` is measured now, from an open console (2026-11-06).** `submit7` types the line, dumps,
sends `kp_enter`, waits three seconds and dumps again: `TypedStr` and its `Data` pointer, the `History` slots and the
three counters are unchanged across the key, so the keypad Enter reaches no branch of `Console` (— it is not the
`IK_Enter` submit, and not even the `Escape` clear). **What remains** is the output question, which is structural:
`Scrollback` belongs to `ExtendedConsole`, which this build never instantiates.

 **`pad=start` is measured, and the console answers to the keyboard alone (2026-11-06).** `submit8` runs the
two-round shape with the `wait=3` before the Start dump: round 1 `ret` submits and moves `HistoryTop` 0 -> 1,
`HistoryBot` -1 -> 0 and `HistoryCur` 0 -> 1 (the counter map's first measured increment), and round 2 types the line
afresh into the console one `Tab` re-opens and taps Start. Every word of the object (DASH `TypedStr` and its `Data`,
`History[0]`, the three counters, `TypedStrPos`, `bTyping`) — is identical afterwards while the frame moved 813 px.
Start reaches no branch of `Console`, so together with `pad=a` no button on the pad drives it: a scripted console has to
be typed into from the guest keyboard attached before the title.

**A loaded level still has no live `Console`, and `Tab` was the variable, not the level (measured 2026-11-06).** With
the keyboard attached at 75 s and a campaign level up (`48,647 objects over 295 pages`, `StaticMeshActor` 927, the M00
census), `objects.py --walk 0x6c21b0 --class Console --fstrings --object-size 0x800` resolves **one** object on the
`Console` class table, `0x02344b00`, and its window is the class's `defaultproperties` block with **1 FString pair,
0 carrying text**. In the same session `Tab` drew **0 px** and `console-line.py` counted **0 cyan pixels**: no console
was open, so the walk measured the class default object again and the level was never the missing piece. The read is
now conditional on a positive prompt frame, which costs one screenshot instead of a 2m21s walk. What is still not
measured is a `History` entry — and since the console only exists while a `Tab` lands, the scripted route
(`GamePlay/ACTION_ConsoleCommand.uc`) remains the way to get a command in without one.

**Corrected 2026-11-06: the "cyan HUD glyph" was an empty prompt, and `ret` submits.** The frame this entry called a
false positive (`submit1/05-typed`, 56 cyan px in a 64x32 box) is `(>_` -- the console's empty input line with its
caret, read at 4x -- not a HUD glyph; the console was open and empty, which is a *positive* read. `console-line.py` now
separates `absent` / `prompt` (50--64 px wide) / `typed` (176 px stock, 210 px for `GUI.ExtendedConsole`) by the
trimmed extent, because the count alone also called the title screen (22 px over 554x246) and a menu button glyph
(87 px in 18x8) `present`. And the submit is not missing: in `conhist9` the frame after `ret` holds **no input line**
where `kp_enter` left `(> stat fps_` drawn, which is `TypingClose()` from the `IK_Enter` branch; `submit1`'s `ret`
frame is byte-identical to the one before it, so the same key did not arrive there. What remains unmeasured is the
command's *effect* -- no FPS counter draws in `conhist9/07-ret` -- and the console object's `History`, which the class
filter has never resolved (only the class default object, in every session). `docs/XEMU.md` "The console's submit is
`ret`" carries the frames, the extents and the shot-by-shot diff counts.

**Corrected 2026-11-06: the console is not in the object array once it closes.** With `M00` loaded and one `ret`
sent, the walk finds 45,802 live objects over 295 pages, exactly one `PlayerController` (`0x01c31000`) and **no
pointer to a `Console` anywhere in its first 0x800 bytes** -- although `Engine.Player` declares
`Console,UObjectProperty,0x2000:Transient;` (`inventory/class_properties.csv`) and `--class Console` returns only the
class default at `0x02344b00`. The frame after `ret` is `absent` (0 cyan px against `05-typed`'s 109), so the console
had closed: `TypingClose()` takes the object with it, and every walk that reported "only the class default object"
was read minutes after the prompt had gone. **What would settle the `History` read now is a sequence that ends with
the console open** (a non-character submit key, or no submit), then `objects.py --object <controller> --refs` to get
the live `Console` and `--object <console> --fstrings` for its `TypedStr`/`History` pairs -- both read in seconds,
where the array walk under them costs 3 m 29 s. Keys cannot be injected after the driver exits (a QMP client on the
run's `qmp.sock` times out waiting for the greeting), so the sequence itself has to end in that state.

**Corrected again 2026-11-06, with the prompt open: the drawn line is not a `Console` instance, and the boot is
not the swap.** The disc was identified from its own `System/Default.ini` (`tools/xemu/xiso-cat.py`): the booted
`$WORK/xemu/sg1.iso` is stock (`Console=Engine.Console`, md5 `109fff2a...`), and the swap image
`$WORK/console-iso/game.iso` is the `GUI.ExtendedConsole` one -- a `grep` for that string hits the stock image too
(a stray copy at offset 1,881,354,812), so only reading the file settles it. On that stock disc, with `hist` typed and
the crop reading `(> hist_` (82 cyan px, 128x32) and `stat fps`'s counter above it, a walk of `0x6c21b0` still finds
45,802 objects and exactly **one** `Console`, the class default at `0x02344b00`, with no FString carrying text, and no
`ExtendedConsole` at all. **What would settle the object question now** is the console default's interaction block:
`0x02344b00` points at `InteractionMaster` `0x02406720`, whose `+0x028`..`+0x034` name `XboxClient`, `GUIController`,
`Console` (the class default) and `UIXInteraction` -- one `objects.py --object 0x2406720 --refs --object-size 0x200`
turns that block from four addresses into the list the drawing object belongs to. The `Player` arm is closed for the
controller: its first 0xc00 bytes hold no `Console` field, in either prompt state.

**Measured 2026-11-06: the interaction block is four pointers, and none of them carries the text.** With the prompt
open on the stock disc (`hist` typed, 60 cyan px in a 110x32 band, no submit), `objects.py --object 0x2406720 --refs
--object-size 0x200` names the master's block in one read -- `XboxClient` `0x01fb9bc0`, `GUIController` `0x02345500`,
`Console` `0x02344b00`, `UIXInteraction` `0x05b10a80` -- and `--fstrings` over each window finds **0, 0, 0 and 0**
pairs carrying text (1, 4, 8 and 11 slots). The `Console` slot is the class default's `defaultproperties` window, so
the master holds no live console; and since the typed string is in none of its children, live (`XboxClient`,
`UIXInteraction`) or default (`Console`, `GUIController`), this block cannot yield `History` -- and it is not the
object that draws the line either, so "in that list" is now a negative rather than a lead. The console default's own
fields are the stable part and cost seconds: `XboxViewport` `0x022fe200` at `+0x02c` (itself a defaults window -- two
pointers in 0x400, no console field) and `InteractionMaster` `0x02406720` at `+0x030`. **What would settle where the
text lives** is a bounded scan for its payload: the heap the walk covers is `0x970000..0x7eb0000`, 295 pages of
64 KiB, so a two-byte `hist` search over just those pages is ~470 reads (2--3 min, no new external data), and the
buffer it finds is the FString `Data` pointer whose owner is then one window lookup away. One caveat measured the
same session: fifteen minutes into a linger, two of these addresses answered all zeros while the emulator still ran
-- a failed stub reply padded to zero, not a freed object, which is why `--object` now warns on an all-zero window.

**The `Player` arm is closed too: the live player is `XboxClient : Client`, and that chain declares no `Console`
(measured 2026-11-08).** With `M00` loaded and the prompt open (`console-line.py`: `prompt`, 67 cyan px, `95x32` at
`+34+209`), `fields.py --object 0x01fb9bc0 --prop-name Console` prints the chain `XboxClient` `0x00dcea00` ->
`Client` `0x00d40600` -> `Object` `0x00bcf000` and answers *0 declared `Console` properties ... no property named
`Console` in the chain*. `fields.py --object 0x00d40600 --children` shows what `Client` does declare: 32 objects, array
indices 308--339, `ETextureDetail` through `DrawDistanceLOD` -- viewport and renderer settings only, with no `Console`,
`GUIController`, `InteractionMaster` or `LocalInteractions` among them. The row this entry leaned on,
`inventory/class_properties.csv:2907`, is a *script* class whose transient fields all carry `0x2000:Transient`, which is
why no offset is serialized for any of them; the native `Client`'s constructor wires them instead, and the live window
does hold `InteractionMaster` `0x02406720` at `+0x0c0`. So `--prop-name` cannot reach the console from any object on
this build. **What would settle where the live console is** is a diff against the class default
(`fields.py --object 0x01fb9bc0 --compare`): the transient slot is null in the default and set in the instance, so the
differing dword names it without a property chain -- then `--fstrings` on that pointer, in a sequence that types after
one spent key (`bIgnoreKeys` swallowed this run's four characters, which is why the prompt read empty and the `FString`
pairs carried nothing).

**The object pages do not hold it (measured 2026-11-06).** The bounded scan proposed above was run with the
prompt open and `hist` typed and unsubmitted: the 295 64 KiB pages `GObjObjects`' pointers cover (18,880 KiB) were
searched in 2.5 min for the UTF-16LE payload *with* its NUL terminator and returned **0 hits** over 18,624 KiB read,
with four pages (256 KiB) unreadable after four attempts each (`docs/XEMU.md`, "The typed command is not in the
pages the object array covers"). The read rate is what decides the shape of the next attempt: the stub answers
130 KiB/s at one 64 KiB page per request and refuses a `0x20000` request outright, so the 123 MB span is ~16 min of
stub time, and a whole-RAM `pmemsave` has to happen *inside* a boot -- a second client on the run's `qmp.sock`
connects and never gets a greeting. What is still open is where the buffer is allocated: outside the pages the
objects live in, in a form this scan did not search (an 8-bit `char*` copy), or on one of the four unread pages.

**The whole-RAM dump finds the text, and nothing in the image points at it (measured 2026-11-06).** The bounded
scan above was replaced by the cheap route: `pmemsave 0 0x8000000` as a `drive.py` step writes all 128 MiB inside
the boot, and `tools/xemu/ramscan.py` searches it in 0.1 s instead of 17 minutes. With the console drawn
(`console-line.py` reads `typed`, 95 cyan pixels) there is **exactly one** copy of UTF-16 `hist` plus its
terminator, at `0x06823b7a`, inside the string `" hist"` that starts at `0x06823b78`; the control boot, whose pad
press never took and whose frame reads `absent`, has **0** hits, and the 8-bit form has 0 hits in the positive
image, so this is the console's own UTF-16 buffer and not a `char*` echo. What the image does **not** contain is a
pointer to it: no 4-byte-aligned dword names the match or any even address in the 0x40 before it, and no class
table sits within 0x8000 before the bytes, so the buffer is neither reachable by a stored pointer nor a field of
any object the vtable walk can name. **What would settle the owner:** the register file at the same step
(`--step=monitor=info registers`, or a GDB stack read there), because a `Data` pointer absent from 128 MiB of RAM
can only be live in a register or in the stack frame of whatever draws the line -- and `pmemsave` covers neither. **A whole-image census says the same about the object**: the `Console` class table occurs exactly twice in all 128 MiB -- a `mov` that mentions it at `0x00291bbc` and the object at `0x02661b00` whose fields run into the class-defaults text -- so there is no live console anywhere in the image, only its default (`docs/XEMU.md`, "two mentions of `Console`").

**Resolved 2026-11-06: the buffer has an owner, and the earlier search had the wrong address space.** `pmemsave`
writes *physical* memory while every address in this entry is a *linear* one, and the page tables travel in the dump
(`CR3=0x0000f000`), so `tools/xemu/vamap.py` translates between the two. The typed line at physical `0x06bfcb78` is
linear **`0x0802db78`**, and that value occurs exactly once in 131,072 KiB: at `+0x44` of the object at `0x02661b00`,
whose first word is the `Console` class table — an `FString` of `Count=6`, `Max=6` (`" hist"`), with `History[16]`
behind it still all zero. The earlier dump reproduces it at the same object offset, with its heap `0x3d9000` away, so
the owner is not an artefact of one boot. "Nothing in 128 MiB names it" was true of the physical value and false of
the string's address; the read that is still missing is not a pointer question: `Engine.Console.KeyType` fills
`History` only on a submit, so one run that submits (`ret` is the key that closes the console and runs the command,
measured) and one `objects.py --object 0x2661b00 --fstrings` would read it. The register file at the dump step was
measured too and names nothing: `CPL=0`, `EIP=0x00020669`, `ESP=0xd0169d38` — a ring-0 frame on a kernel stack, and
a `pmemsave` covers that stack anyway.

**The line's owner is measurable in one boot; the reader is not (measured 2026-11-06).** `drive.py --step=watch=hist
--watch-key=x` resolves every copy of the text to its `FString` field (`ramscan.string_copies`), translates the winner
with `vamap.py`, arms `Z3` on its *linear* address and sends one key so that something reads it. On `findtext8` the line
is `Console.TypedStr` at `+0x44` of `0x02661b00`, `Count/Max 6/6`, and the watchpoint's three stops are one instruction,
`TArray_Size2_Assign+0x40` (`0x1b2c0`), the `rep movsl` of an `FString` assignment copying `12` bytes *into* the line from `line+0xC`.
Settled: the console keeps the typed command where its class says it does, and a keystroke rewrites it in place
(`Data` unchanged, `Max` 6, no realloc). Open: the instruction that *reads* it — this stub accepts `Z3` but traps the
store, so **what would settle it** is the same run with `--watch-key=ret`, whose submit copies `TypedStr` into
`History[HistoryTop]` before it clears the line; if that stops only on stores too, the read channel is a breakpoint in
the interpreter's dispatch rather than a data watchpoint.

**The command list is settled, so "the console did not run it" is no longer a guess (measured 2026-11-06).**
`tools/console-commands.py` joins the `exec function` declarations in the shipped text to the binary's `Exec`
FunctionFlag: **363 declarations over 47 class/state scopes, 305 names, 350 of them also carrying the flag** -- plus
131 `Exec` records with no declaration of their own, 121 of which name a command the text declares elsewhere (a
state's function table carries what it inherits). **Re-read from the packages 2026-11-18**; the figures this
paragraph carried (336 / 37 / 292 / 125) were measured on the extracted tree, which is a reconstruction.
`stat`, `open` and `cheats` appear in neither source, so they are engine handlers: `stat fps` drawing and `stat game`
not drawing is the handler's business, not delivery. What remains for output is the route this entry's own table left
out -- `PlayerController.ClientMessage` and `Say`/`TeamSay` reach `HUD.Message`, which draws, and `CheatManager`'s
refusal messages go through it -- so **a command that messages the client draws a readable line even though
`Engine.Console` has no `PostRender`**. `tools/xemu/console-commands.sh` types a list of commands in one boot and
photographs each; it has not yet produced a reading (two boots lost to input on a busy desktop, `docs/XEMU.md`).

**The player object was there and the census called it code (measured 2026-11-06).** A mission boot that submitted
`say hello`, `addnotification hello` and `stat fps` drew nothing for the first two even with the frame one second after
the submit (`docs/XEMU.md`, `~/sg1/work/msg1`), and the dump could not be asked why: `ramscan --objects --class
StargatePlayer` answered six hits and read every one as `not-object`, although the sixth is the player --
`0x4d0b68 0xbb0d 0x7e57640 0x9335d60 0 0xffffffff` at physical `0x05aaf800`. The screen had two guessed bounds and
both fail on a loaded level: the `ObjectInternalInteger` cap (`0x10000`, measured `0xbb0d`) and an "in-image"
range test on the two words after it (measured `0x09335d60`, above the 128 MiB dump). With the screen on the measured
pair (`+0x10` zero then `0xffffffff`) the object is named, its pointer fields decode to `Pawn`,
`PlayerReplicationInfo`, `AIMsgManager`, `StargateHUD` and `XboxViewport`, and `--refs --cr3` names the `History`
slots that own the typed line. **What still blocks the drawing half**: `SetSubtitle` and `AddNotification` both end in
a `GameHud` actor (`StargatePlayer.GameHudPtr`, `NotificationManager`), and `GameHud` is a script class with **no XBE
class table**, so the 492-table census cannot see one. **What would settle it**: a package-class-table resolver (the
tables a `.u` package's classes get at load, which no artifact enumerates today), plus a `pmemsave` taken at the
`ret` that submits `say hello` rather than ten seconds later -- `M00`'s own dialogue rewrites `SubTitleText`, so the
absence of `O'Neill: hello` from a late dump is not evidence either way.

**The class-table half is answered, and the answer is that no such table exists (measured 2026-11-07).** The
resolver this entry asked for would have enumerated "the tables a `.u` package's classes get at load"; there are
none. `tools/xemu/ramscan.py --headers` groups every object-shaped header in a 128 MiB dump by its first word:
3,820 of 11,275 sit on one of the inventory's 492 tables (127 distinct), and of the 5,485 distinct words it does not
know **none** names a block with six or more of its first eight slots inside `.text` -- so `GameHud extends
Interaction` (a plain script class, no `native`) carries `Interaction`'s table, and a class is simply not a thing an
object carries. `ramscan.py --fields` then reads the object instead, translating each field through the page tables,
and on `msg1`'s dump the player names ten objects over seven classes (`Package`, `Pawn` x4, `ScriptedController`,
`PlayerReplicationInfo`, `AIMsgManager`, `XboxViewport`, `StargateHUD` at `+0x748`) with **no `Interaction` among
them**: `GameHudPtr` and `NotificationManager` are `none`, so `Say` and `AddNotification` had no sink to reach and
the frame's timing was never the question. The 19 objects on the `Interaction` table are 52 bytes each (the class's
`object_size`) against `GameHud`'s 106 properties, so none of them is the HUD actor either. **What remains** is
where a `GameHud` is supposed to come from: repeat `--fields` after a checkpoint load rather than a
`QUICK SELECT MAP` entry, since `areCheatsEnabled()` already gates on `Level.Game.CurrentGameProfile`, and if the
pointer stays `none` the question moves to `InteractionMaster`, which the player's first `Interaction` does name.
**The route is read, and the profile is not in it (measured 2026-11-07).** `make interaction-setup`
(`inventory/interaction_setup.csv`) lists every `AddInteraction` call site in the shipped scripts: **7 sites over 5
interaction classes, all in `StargateGame`**. `GameHudPtr` is written in two of them, both a routine named
`SetupInteractionsFor` (`StoryModeGame`, `StargateDeathMatch`) — and each of those also installs `CommandInterface`,
creates the `NotificationManager` and calls `UpdateWeaponMenu`/`UpdateSquadMenu`, which install `WeaponMenu` and
`SquadMenu`. The five unset player fields are therefore **one unit**: `none` for one predicts `none` for the other
four.

The chain has exactly one engine-side entry: `StargateHUD.PostNetHUDSetup` resolves the game class from
`GameReplicationInfo.GameClass` and calls `SetupHUDFor` -> `SetupInteractionsFor`; its only caller is
`StargateHUD.Timer`, armed by `SetTimer(1.0, True)` in `StargateHUD.PostNetBeginPlay`. Nothing in that chain reads
`CurrentGameProfile` — the profile is read by `GameInfo.InitGame` (from the travel URL's option, and dropped unless
the profile is a ladder game) and by `areCheatsEnabled` in `CheatManager`, which only decides whether a refusal is
messaged to the client. **So the checkpoint load this entry asked for would not have discriminated**, and the
measurement it named is retired.

What remains is whether the HUD's `PostNetBeginPlay` route ran at all. The `--fields` walk on the HUD (`0x05bc6a00`)
names 8 fields over 7 classes and neither object the two routines spawn (`MyFont`, `SGInsetCamera`), which is
consistent with "it did not" but is not proof: a pointer is named only when its target carries an inventory table.
**What would settle it** is one breakpoint: `UInteractionMaster::AddInteraction` is reached only from these seven
sites, so a `drive.py --watch` on it during an `M00` load either fires (the setup ran and the class string did not
resolve) or never does (the route is dead in this boot, and no map will show those five fields). Reading
`bPostHudSetupCompleted` off the HUD instead needs a property offset the dump does not carry.

**The breakpoint this entry asks for has to be a widened pattern (measured 2026-11-07).** The first attempt armed the
package's own bytes and found **0 copies** of all five functions in a 128 MiB dump — and a second dump, from a boot
that *did* load `M00`, also holds no 8-byte prefix of any of them, so that zero was never the failed boot it was
blamed on. The guest's copy widens **every compact index operand to a four-byte slot** (`b8 2a` in
`StargateHUD.DrawOrderTarget` is `a0 1e 26 01` in the guest; its `07 cd 00` jump is unchanged), so
`tools/uscript-dis.py --hex-bytes` emits `??` where an index was and `drive.py --step=brk=` matches it as any byte.
On that model `Timer`, `PostNetBeginPlay` and `DrawOrderTarget` each occur exactly once in the loaded dump
(`0x01573140`, `0x017d8dc0`, `0x019bf600`). What would still settle the route: the same boot with those patterns and
`drive.py --brk-freeze` (the VM stopped across the dump and the arm), then `Timer` firing or not.

**That breakpoint would read the loader, not the route (measured 2026-11-07), so it cannot settle this entry.** With
the parser fixed, one `M00` boot armed the five HUD-setup functions plus a `DrawHUD` control and every arm fired --
**all six from one reader**, `eip 0x0003990f` (`+0x2f` into the slot-11 walker `0x000398e0`), identical `esp`, same
return address `0x00039420`, inside 6.2 s. That is a loop over a class's functions during the load (the serialiser
validating scripts), not the interpreter reaching them in call order; `DrawHUD` is read from `0x00040900` instead,
which is what makes the two readers distinguishable. **What would settle it** is an effect of the route rather than a
byte the loader also reads: a breakpoint on `UInteractionMaster::AddInteraction` (only the seven `AddInteraction`
sites reach it), an exec breakpoint filtered on the reader's `eip`, or the HUD-side property the setup writes, whose
offset the package does not carry.

**The first half of that is now measured: both readers of the route are load passes (2026-11-07).** Keeping the
read watchpoints armed shows each of the five functions plus the second `PostNetBeginPlay` copy read exactly twice,
0.1 s apart, by `0x0003990f` and `0x00058ad4`, in the walker's order -- `AddInteraction` before `Timer` and before
`SetupInteractionsFor`, the reverse of the call chain. The wait was cut at the stop cap, so whether the route runs
*after* the load is still open: the same arms with `--brk-stops=40` either show a third read (the interpreter's
`0x48ce0`/`0x48ce8` pair, which `DrawHUD` hits about five times a second) or show none through gameplay, and the
latter is the cause of the five `none` fields this entry is about.

**Answered, and the route runs: five of the six armed copies are read a third time by the interpreter (2026-11-07).**
With `--brk-stops=40` the two load passes repeat and then, 2-3 s after them, **five of the six copies** are read from
`0x00048ce0`/`0x00048ce8` -- inside `UObject::ProcessInternal` (`0x00048bf0`), the same pair that reads `DrawHUD`
every frame -- so the five HUD-setup functions do execute (`SetupInteractionsFor` t+17.8 s, `AddInteraction` t+18.0 s
and twenty-two more reads, eleven alternating pairs, by t+20.4 s, `PostNetBeginPlay` second copy t+18.2 s, `Timer`
t+18.9 s, `PostNetHUDSetup` t+19.0 s). The sixth, the first `PostNetBeginPlay` copy, spent its reads on three load
passes and is a fact about that copy rather than a miss. Two corrections follow. **A `Z3` read watchpoint on a script
function *can* witness execution**, contrary to the previous paragraph, as long as the reader `eip` is checked:
`ProcessInternal` is distinguishable from the loader's walker.
And **the documented chain is still not the order that runs** (`SetupInteractionsFor` and `AddInteraction` execute
before `Timer` and `PostNetHUDSetup`), so the armed copies are not all the HUD's own functions -- the same five names
exist in more than one class. The five `none` player fields are therefore an *effect* question, not a dead-route one:
whether `SetupInteractionsFor`'s write reached `GameHudPtr` when it executed. **What would settle it** is (a) which
export owns each armed copy -- a dump-side walk of the object array for a `UFunction` whose script pointer is the
copy's linear address, no boot needed -- and (b) a `--fields` read of `GameHudPtr` from a dump taken *after* t+19 s of
an `M00` load, where the route has demonstrably run. **The declaration is an object outered to the class, so the field read has a route (measured 2026-11-08).** The class
object's `+0x24` is the *metaclass*, so `fields.py --object <class object> --prop-name X` was reading `Class ->
State -> Struct -> Field -> Object`; a class object is now read as its own struct and prints the real chain
(`StargatePlayer` -> `UnrealPlayer` -> `PlayerController` -> `Controller` -> `Actor` -> `Object`). That chain holds
**no** `GameHudPtr` dword in the class object's bytes even though `inventory/class_properties.csv` says the class
declares one, so a declaration is a `UProperty` object in `GObjObjects` whose `Outer` is the class -- `--prop-name`
now answers from one `Outer` pass and takes a comma-separated list. **What would settle it:** one gameplay boot with
`--object 0x00e47800 --instances --prop-name GameHudPtr,commandInterfacePtr,NotificationManager,Pawn`, one array pass
for the four slots on the row whose own `Class` is `StargatePlayer`. Detail: `docs/XEMU.md`.


**The copy's owner is a loader record, not an object field (measured 2026-11-07).** `tools/xemu/owner.py` walks
`GObjObjects` in a dump and looks for the dword that names an armed copy: 9,403 objects reached in `brk6`'s 128 MiB
(27,444 slots hold pointers that do not translate), `Outer` measured at header `+0x18` (it names a `Class` for 300 of
300 sampled `Function` objects), and **none of the six copies is a field of any reached object** -- each is the third
word of a 24-byte loader record, with a kind, an index, two lengths and an offset around it (`docs/XEMU.md`). So
"which export owns this copy" is not answered by finding the owning object, and the copy is not addressable as a
function's own code pointer from the array either. A `UObject`'s `Name` is an `FName` index, and this dump has no
name table to resolve it with: no `(Data, Num, Max)` triple over the whole 128 MiB parses as a name-pointer array,
and no dword names the UTF-16 class-name strings in it. **What would settle it:** locate `GNames` in a live guest --
a `.data` shape scan like `objects.py --find`, validated by resolving the `Name` of an object whose class the class
tables already name -- then a record's index names the function and an object's `Name` names its class. Until then
U15's five `none` player fields stay unexplained at the class level.

**`GNames` is located, and a record's index names its function (measured 2026-11-07).** The name array is
`0x006be0d8` in a live guest -- `data=0x01f30000 num=34,800 max=37,732`, positional (slot 0 `None`, 1
`ByteProperty`, 2 `IntProperty`, 100 `Begin`), immediately after the `Initialized` dword at `0x006be0c8` -- and
`tools/xemu/names.py` reads it. So the loader record's `(kind, index)` pair resolves: the seven measured copies come
back as `Timer` (308), `PostNetBeginPlay` (2014), `PostNetHUDSetup` (17040), `SetupInteractionsFor` (2757),
`AddInteraction` (6823) and `DrawHUD` (2427), plus the instructive one -- index 357 names **`PostBeginPlay`**, not
`PostNetBeginPlay`, so the second copy of that pattern is a different function with the same bytecode shape. A
copy's identity is measured now, not inferred. The shape scan itself is a **negative**: 4,496 `(Data, Num, Max)`
triples in `.data` pass the shape and only `GObjObjects` resolves to a real pointer array, because 21 of the name
array's first 64 slot pointers fail to read back (`odd hex length`) and a pointer-array prefilter counts them as
nulls. **The object side is measured too (2026-11-07): `UObject::Name` is `+0x20` and `UObject::Class` `+0x24`.**
`names.py --at 0x006be0d8 --verify` finds the class pointer without assuming a layout -- a `UClass` object's own
vtable is the `Class` table, so the header dword pointing at one *is* `Class`, and `+0x24` does that for 400 of 400
sampled objects -- then reads `Name` as the class object's dword that resolves, through `GNames`, to the class name
the instance's vtable already carries (`+0x20`, 260 of 400 objects with a named vtable, no disagreement; `Outer` stays
`+0x18`). What that buys U15 is the class-level read the entry asked for and the vtable route cannot give:
`GameHud extends Interaction` carries `Interaction`'s table, so no table names a *script* class, while every object's
`Class` pointer reaches a `UClass` object whose `Name` is that script class. `names.py --census` is that walk
(class histogram, `--grep` for one name); it has not been run over a full array yet, so the five `none` player fields
still need one census against a boot that has run the HUD route, and the effect question in the paragraph above is
unchanged.

**The census says the channel is set: `GameHud` and `NotificationManager` exist, above 128 MiB (measured 2026-11-07).**
One loaded-`M00` boot (`census1`) walked with `names.py --census` against a live stub reads `48,646` array entries into
**371** named classes -- and 2,835 of those entries are at or above `0x08000000`, the physical bound every dump-based
read in this project uses. The player's missing objects are all in that top slice: `GameHud` **`0x09332100`** (its class
default is `0x0682ab00`), `NotificationManager` **`0x096dc340`**, `PlayerProfile` `0x08a75040`, `PlayerStats`
`0x0977b900`, `SGPlayerInput` `0x09675500`, `StargateTeamHUD` `0x08af0a00`, and the 10 `TeamPlayerReplicationInfo`.

So the earlier reading -- "the player names no `GameHud`, so `GameHudPtr` is `none` in this state" -- is **the bound, not
the state**: that `--fields` walk ran over the 128 MiB `pmemsave`, and these objects are outside it. `AddNotification`
and `SetSubtitle` had a sink on this level. What remains open is the draw path (`GameHud.SetNotifications`) and the
frame, not an absent object.

Two smaller results: `SGInteraction` has **32** objects here, against the 19 an `Interaction` vtable count reports
(a `Class`-pointer read is the only one that can tell them apart), and the live HUD object is `StargateTeamHUD`, not the
`StargateHUD` an earlier dump-based read named.

Five classes stayed unlabeled for a mechanical reason, and the fix names them (measured 2026-11-07): their
`FNameEntry` blocks are the last allocation on a mapped page (`0x95ffc0`, `0x9affc0`), so 64 bytes read back and the
fixed 206-byte request ran into an **unmapped** page and failed whole. `names.py` now reads the entry one page at a
time and parses the prefix; index 5 is **`ObjectProperty`** (5,867 objects) and index 103 is **`Function`** (8,623),
and a re-run census names 376 classes with no unreadable row.

**The HUD's text windows are live, and the empty-argument guard is in the shipped script (measured 2026-11-07).** A
live field read (`tools/xemu/fields.py`) over the loaded-`M00` boot puts `GameHud` at `0x09352100` (class object
`0x01886c00`) and finds **36** pointer/array fields in its first 288 bytes, among them three `UITextBox` objects at
`+0x050`, `+0x054` and `+0x058` -- the order `StargateGame/GameHud.uc` declares `DialogueWindow`,
`NotificationWindow` and `InteractionWindow` -- plus the `StaticMesh` `HUD_Notifywindow` at `+0xd4`. So the draw
object the notification would use exists on this level; the question is what it holds. `GameHud.uc:1034`
(`SetNotifications`) replaces an **empty** argument with a fixed 27-character placeholder and then calls
`NotificationWindow.DisplayTextBox`, so the two candidate causes are now separable by one read: the placeholder means
the caller passed `""`, a message length means the text arrives and the *draw* drops it. **What would settle it** is
that read -- `NotificationWindow`'s `Text` `FString` length over the same boot, no new external data and no new
instrument.

Tooling: `names.py --census` now takes `--csv PATH` (every row, so one 4-minute walk answers any class question),
a comma list for `--grep`, and `--addresses`; and the census uses `OBJECT_HI = 0x10000000` for the object array, with
`objects.py`'s 128 MiB bound left alone for the dump readers.

**The notification's text is in memory and on the frame, so that half of the question is closed (measured
2026-11-08).** `UProperty::Offset` is calibrated (the dword at property `+0x48`; `docs/NATIVE_PROPERTIES.md` §10), so
the windows can be named by *property* instead of by slot order: on the live row `0x09362100`, `NotificationWindow`'s
`Offset 0x54` is the `UITextBox` `0x097c6e00`, and `UIWidget.DisplayText` (`StrProperty` `0x019c2450`, `Offset 0x394`)
holds `'New Objective : Open the door for the doctor'` — 45 characters, not the 27-character
`NO NOTIFICATION TEXT SET!!!!` that `SetNotifications` substitutes for an empty argument. The same boot's frame
(`02-mission.png`) draws the identical line at the bottom of the instruction panel, so the text arrives, the field
holds it, and the draw path renders it. `DialogueWindow` (`'General, would you mind getting the door for me sir?'`,
53) and `InteractionWindow` (`'default'`, 8) read at the same offset. What stays open in this entry is the
`History[16]` command-line read and the effect question above; "the HUD window draws nothing" is retired.

**The typed line lands in the console's `TypedStr`, and the frame is not a witness for it (measured 2026-11-08).** One
`Tab`, one `spc` and `h i s t` on a stock-disc `M00` boot (`plr3`, stub `12370`) leave `' hist'` in the console object
`0x02344b00` at `+0x044` (an `FString` pair with `count=6`, `objects.py --fstrings`), while `05-typed.png` is
**byte-identical** to `04-tab.png` (PIL `ImageChops` bbox `None`). The band `console-line.py` reports as `prompt`
(56 cyan px, 64x32 at `+34+209`) is already there before a character is sent, and the image's own
`System/Default.ini` says `Console=Engine.Console`, which declares no `PostRender` -- so on a loaded `M00` that verdict
is a false positive and the input question is a memory question. The console is one hop from the player
(`InteractionMaster` `0x02406720` at player `+0x0c0`, the console pointer nowhere in the player's first `0x1400` bytes),
and the diff-against-default route is closed for this class: `--instances` on `0x00dcea00` finds exactly one object
whose class is `XboxClient` -- the live row -- so there is no second row to compare. **Measured 2026-11-08: the field block answers it, and the frame is a witness after all.** `vp1` typed ` hist` on a
stock-disc `M00`, dumped, sent `ret` and dumped again: the console object (`0x02641b00` in this boot -- `plr3`'s
`0x02344b00` holds unrelated heap here, so the address is per-boot) carries `History[0] ' hist'` with `TypedStr` empty and
`HistoryTop/Bot/Cur` `0 -> 1` / `-1 -> 0` / `0 -> 1`, `bTyping 0`, against a pre-dump that holds the line and an empty
`History` (`console-state.py --receipt hist` exits 0 and calls the pre-dump `open for typing, line kept`); both dumps
hold exactly one object on the `Console` table, so the control and the receipt are one object 20 s apart. And the drawn
band does track the console -- 0 cyan px at `04-tab`, 52 px reading `(> hist_` at `05-typed`, 0 px one second after
`ret` -- so "the frame is a false positive" holds only for `plr3`'s pair, where the band was already 56 px
before a character was sent. `Engine.Console` carries no `PostRender` row in `inventory/function_flags.csv`
either, so the "no `PostRender`, therefore no picture" inference is retired: the engine draws it and the
swap's tell is the pre-filled `Say `. **Measured 2026-11-08: the draw is `Engine.HUD.PostRender`, not the console.**
`Engine/HUD.uc:299` declares `simulated event PostRender( canvas Canvas )` and one branch of it (lines 424-425) reads
`if ((PlayerConsole != None) && PlayerConsole.bTyping) DrawTypingPrompt(Canvas, PlayerConsole.TypedStr, PlayerConsole.TypedStrPos);`.
`DrawTypingPrompt` (line 629) sets `C.DrawColor = ConsoleColor`, positions by `ConsoleMessagePosX/Y` and draws
`"(>"@Left(Text, Pos)$chr(4)$Eval(Pos < Len(Text), Mid(Text, Pos), "_")` -- so the prompt is the two-byte literal `"(>"`
joined by `@` (which is why the earlier scan for the byte pair `(> ` found nothing in any package or in the image), the
caret is `chr(4)`, and the trailing `_` appears only when the cursor sits at the end of the line. `PlayerConsole` is
`HUD`'s own `var() Console` (line 27), linked in `LinkActors` from `PlayerOwner.Player.Console` (line 683), and
`StargateHUD`, `GoauldConsoleHud` and `ReplicatorHUD` all extend `HUD` and none of them overrides `PostRender`, so every
HUD class in this build reaches that one draw. **The console class cannot be the source**: a class table carries native
dispatch only (`inventory/class_virtual_overrides.csv`). `Console` (`0x0050cb80`) and `Interaction` (`0x0050c880`) are
both 36 slots and agree on every index except slot 3 -- the per-class slot that is a different function in all 492
tables -- although `Console.uc` re-declares five of Interaction's functions (`Initialized`, `KeyType`, `KeyEvent`,
`Message`, `NotifyLevelChange`, three of them `event`s), and `Interaction`'s `PreRender`/`PostRender` slots are two-instruction stubs (`c2 04 00`). **`vamap.py`
is not needed for this read**: the tables are image `.rdata`, so `tools/class-overrides.py --class Console` reads both
from `default.xbe` with no boot; the earlier attempt translated nothing because it read a *physical* RAM dump at a
virtual address. Reproduce the boot half with `tools/xemu/console-receipt.sh OUTDIR [COMMAND]`.

**The font and the clip are measured, so the draw path has no unknown left (2026-11-08).** `GetConsoleFont` is
script, not native: `Engine/HUD.uc:847` reads `OverrideConsoleFontName`/`ConsoleFontSize` and `StargateHUD` re-declares
it to return `GetSmallFontFor(C)`, which on this disc ends on `UWindowFontsTex.TahomaB30` (override branch) or
`Engine.DefaultFont` (base branch) -- both shipped, so the canvas font is never `None`. The position is
`ConsoleMessagePosX/Y * HudCanvasScale * Size + (1-HudCanvasScale)/2 * Size`, which at 640x480 is X 16 and Y 468 - YL:
inside the frame for any glyph shorter than 468 px. The body passes no clip rectangle at all -- `DrawTextClipped` clips
to the canvas' own `ClipX/ClipY`. `tools/hud-console-font.py` (`make hud-console-font`) is the whole chain and
`inventory/hud_console_font.csv` its artifact: no boot and no breakpoint needed.

**The sink read is gated on the player object's class and on possession, both measured without a boot (2026-11-08).**
`findcls.py --csv`'s class column is each object's own `Class` pointer, so the two level-shaped censuses
(`ghud1`/`ghud2`: 41,265 names, 48,646 array entries) answer what #244 could only caveat: the guest's player object,
`PlayerController0` (index 35,783, `0x01c31000`), is a **stock `PlayerController`** (`0x00d9ae00`), and neither census
holds a `StargatePlayer` or a `Pawn` row. The three slots the console's sink was expected to live in are declared on
`StargatePlayer`, so on such a row they are not fields -- `tools/xemu/sink-slots.py` now checks each slot's declaring
class against the row's `UStruct::Super` chain and prints `n/a` instead of a neighbouring allocation's dword, and
`--class-from PlayerController0` reads the row class off the guest rather than assuming it. **What would settle the
sink:** a boot whose `PlayerController0` carries a `Pawn` (`--expect Pawn=live`) -- the state in which a
`StargatePlayer` controller, and therefore a live `GameHud` / `NotificationManager` / command interface, exists at all.

**The message channels are live, so the remaining cause is a guard, not a null (`sink13`, measured 2026-11-08).** On a
loaded `M00` the player row `0x08842800` holds `NotificationManager` `0x0968c340`, `GameHudPtr` `0x09322100`
(`GameHud`), `commandInterfacePtr` `0x096ff230` (`CommandInterface`) and `Pawn` `0x089e0000` -- four non-null objects,
three named by their own `UObject::Name` (`docs/XEMU.md`). So `StargateHUD`'s `Say`/`AddNotification` path has a sink
to send to, and the `NotificationWindow` on that HUD is measurably drawing text it is given; what is left is which
guard on the console's own path refuses the message (`DisplayMessages`' commented-out `AddTextMessage`, or the
`SetNotifications` condition), not a missing object.

**The blocker was the instrument twice, and the boot that was left never started the game (measured 2026-11-08).**
`hud-text.py` bounded its `--watch` by its *process* clock, so a boot that resolves its `GameHud` 300+ s in printed
a baseline and ended the watch before its first poll -- the boxes were never observed while the commands ran; the
loop now measures its own window and `--selftest` fails if the old early exit returns. `hud-say.sh`'s watcher
deadline was then too short twice (300 s, then 420 s) and now derives from the whole sequence
(`boot + settle + 90 s + 15 s per command`). What the two boots measured instead is a boot that never started: the
window owned the X focus (`the emulator owns the focus after 0s`), eleven saved frames were the *same* 8,021-byte
PNG -- a black 1,280x960 field with one green dot, no menu and no error dialog -- and `GNames` read no plausible
table in 84 polls over 420 s with 0 polls that could not read it at all (a menu boot reads 34,800, a level
41,265). Either the game never started or the stub answered a zero window for seven minutes; the frozen frames and
the reads agree, which points at the boot. So `say`'s sink is still unmeasured, and the next measurement's problem
is the launch: `missions.sh` produced real, differing frames on the same desktop two hours earlier and differs from
`hud-say.sh` in its step list (`docs/HUD_TEXT.md`).

**The panel is out of the way and the boxes stay empty (measured 2026-11-09, `hudm1`).** After `--post` the harness
presses the pad's `A` once more and measures the effect with two shots (40,532 / 34,096 differing pixels); the frame
after it is the lab with the "Press the X button to open the door / A Continue" panel gone, so M00's modal no longer
explains a silent `say`. The level's `GameHud` `0x09312100` (row `0x08842800`, outer `M00`) held the intro dialogue
(counts 14, 35, 33, 50, 56, 53) and the game's own `New Objective : Open the door for the doctor` banner (count 45 at
480.4 s), then all three window slots read `0` at 677.7-678.5 s, and no box ever held `sg1txt1`, `sg1txt2`, `sg1txt3`
or `sg1txt4`. The same boot retired the reader's 300 s page-cache deadline: `hudf2` died at 479 s with two commands
still untyped and the report still printed ABSENT, so `--deadline` now scales with the sequence and a report that
finds that line prints UNREAD. **What would settle it now:** the submit receipt -- `Console.KeyType` copies
`TypedStr` into `History[HistoryTop]` before clearing the line, so a `History[16]` read after the last command (a
different instrument from the `--watch-key=ret` store watchpoint named above) says whether the commands were
executed; if they were, what is left is the `SetSubtitle`/`SetNotifications` guard, not the input.

**Every console route missed on one boot, and the walk's key was the instrument (measured 2026-11-09, `hudsay3`).** On a
loaded `M00` the level's row `0x08822800` resolved (object 47,885 of 48,494, outer `M00`) with
`+0x1008 -> GameHud 0x092e2100`, and seven box changes came off it -- the intro's turns, then the game's own
`New Objective : Open the door for the doctor` -- so the sink read is live and the frames repainted (42,959 / 32,704
px across the dismissal, against 0 / 0 on `hudsay2`). All three console routes still missed: the row's
`InteractionMaster` (`+0xc0`) read **null**; the HUD's `PlayerConsole` (`+0x398`) read `0x00050967`, a number and
not an address; and a whole-array walk of **48,646** objects read **zero** `Console` objects in 347 page reads /
215.1 s, so both markers printed `UNMEASURED`. The walk is the instrument: it screened `UObject::Class` (`+0x24`)
against `0x0050cb80`, which is the `Console` **class table** in `.rdata`, while a table is the object's **first**
dword (`hud-link.py` measured the typed-into `Console` opening `00 50 cb 80 ...`) and `+0x24` holds the `UClass`
*object* (`ghud1` census: `275,0x00d48a00,Class,Console`; instance `36148,0x02344b00,Console,Console`). The `+0xc0`
slot is `Client`'s, measured on the `XboxClient` object `0x01fb9bc0` (`plr1`, and `ghud1`'s census names the same
address on a second level boot), so a level row's null there says nothing about a console. `sink.rows_holding`
screens both header dwords and `hud-text.py --console-client ADDR` reads `InteractionMaster` from the object that
owns it; `hudsay3`'s zero is therefore void as evidence about the console. **What would settle it:** the same
`hud-say.sh` run with the fixed walk (or `--console-client=0x01fb9bc0`) -- `RECEIPT ... IN HISTORY` or
`NOT IN HISTORY` is the submit verdict, and only then is the `SetSubtitle`/`SetNotifications` guard the next
question.

**There is no guard left in the sink chain, so a marker that drew nothing never reached it (measured 2026-11-09, no
boot).** `tools/hud-messages.py --sink-callers` counts the call sites of every sink over all **2,317** classes in the
shipped `ScriptText`: `GameHud.SetNotifications` (`GameHud:1034`) has exactly **one** caller,
`NotificationManager.DisplayMessages` (`NotificationManager:40`); that has exactly **one**, `StargateHUD.DisplayMessages`
(`StargateHUD:1316`), which is the engine's dispatch because `Hud.PostRender` (`Hud:299`) calls `DisplayMessages(Canvas)`.
`GameHud.DisplayTextBox` writes `DialogueWindow`, `SetNotifications` writes `NotificationWindow`, `SetInteractionText`
writes `InteractionWindow`. The only conditions on the path are `GH == None`, `DeltaTime <= 0.0`, the head-of-queue
`MessageLife <= 0.0` test and the `NotificationLifeTime` eviction -- configured to **4.0 s**
(`System/tweak/Misc/StargateHUD.ini:216`) -- and `SetNotifications` substitutes `NO NOTIFICATION TEXT SET!!!!` for an
empty string rather than dropping it, then draws with duration **0**. Both windows were measurably live on `hudsay3`'s
level: `NotificationWindow` held the game's own `New Objective : Complete fitness Examination` (count 45) and, at
479.3 s, `New Objective : Open the door for the doctor`; `DialogueWindow` held the intro's turns. So `SetSubtitle`'s and
`SetNotifications`' guards are **retired as the cause** of the silent markers, and what is left is the edge a console
command has to cross: `StargateHUD`'s `exec function AddNotification` (`StargateHUD:277`) -> `DisplayNotification` ->
`StargatePlayer.AddNotification` -> `NotificationManager.AddNotification` (9 call sites in the tree), and for `say` the
engine's `PlayerController.TeamMessage` -> `myHUD.Message` -> `SetSubtitle`. **What would settle it:** the submit
receipt -- `Console.History[16]` after the last command (`hud-say.sh --receipt`, with `--console-client=0x01fb9bc0` or
the fixed walk). `IN HISTORY` puts the string in the queue and makes the 4 s lifetime the suspect; `NOT IN HISTORY`
means the exec edge never ran, which is the console's submit rather than any HUD guard.


**The client route reaches the `Console`, and the object it reaches is the class default (measured 2026-11-09,
`hudsay6`).** One `hud-say.sh` boot with `--console-client=0x01fb9bc0` loaded `M00` (name table 40,427 at 281.8 s),
resolved the level's row `0x087c2800` (object 47,885 of 48,494, outer `M00`) with `+0x1008 -> GameHud 0x09322100`,
read six box changes off it (the intro's turns, then the game's own `New Objective : Open the door for the doctor`
at 480.5 s) and dismissed the tutorial panel (42,083 px, 3.42%) -- so the boot was live -- and the receipt's client
route then read a `Console` in **4.3 s with 0 array walks**: the client's `InteractionMaster` `0x02406720` holds it
at `+0x30`. The object is at **`0x02344b00`**, the address `docs/XEMU.md` records as the **class default** on two
earlier boots, and its fields are the shipped defaults (`HistoryTop 0`, `bTyping 0`, `TypedStr` empty, 0 populated
slots), so both markers printed `NOT IN HISTORY` -- a true statement about the default and no statement about the
keys. The slot's class screen cannot separate the two, because the default is of that class, and the frames cannot
either: the marker shot is 0.7 s after `ret`, and a submit clears `TypedStr` and closes the console, so a successful
submit also leaves a blank frame (measured: `06-dismissed -> 041` = 314 px, 0 cyan pixels on both marker shots).
`hud-text.py` now tests the discriminator structurally -- `is_class_default()` reads `UObject::Outer` (`+0x18`) and
compares the outer's first dword with the `Package` class table (`0x004de088`) -- refuses the client route's default
object in favour of the array walk, prints the outer on the first-sight line, and answers `UNMEASURED` when every
object it read is a default. **What would settle it:** the same boot with that instrument. If the walk finds a second
`Console` with a non-`Package` outer, `IN HISTORY` / `NOT IN HISTORY` is the submit verdict; if it finds only the
default, the live console is outside `GObjObjects` and the read has to move to the master's other slots, since the
one that answered names a default rather than the instance.

**The master's block is seven pointers, and the census was reading its own text (measured 2026-11-09, no boot).**
`hudq1`'s census printed **27** rows for the `InteractionMaster` block and **20 named no class** -- the block's own
UTF-16 (`0x007c0020` is `" |"`, `0x00410020` is `" A"`) plus `0x0050cc68`, a dword inside the `Console` class table --
so `master_slots()` now refuses a target that names no class and prints the count (`7 object pointer(s) ... 20
dword(s) that name no class (the block's own text, not slots)`). The seven are `+0x08` an `ObjectProperty`
(`CriticalBreathIn`), `+0x18` a `Package`, `+0x24` the `InteractionMaster` **class object**, and `+0x28`..`+0x34` the
`XboxClient`/`GUIController`/`Console`/`UIXInteraction` defaults -- and **every one of them has a `Package` outer,
the block's own `+0x18` included**, so "a `Package`: the class default" separates nothing in this block (it also
fires on a class object, whose outer is a package); the census now prints the outer's class name beside it. The
contradiction is narrowed, not closed: `class-defaults.py … --class Console` reads Console's five defaults
(`HistoryBot -1`, `TimePerDemo 300`, `TimeTooIdle 60`, `TimeBeforeReboot 5`, `bRequiresTick True` -- the one bool is
`Interaction`'s) and none of its own, so a `Console` default's `bTyping` byte must be 0, and the 3 that object read is
not a default value. The census row `36148,0x02344b00,Console,Console` cannot decide it either: a live console
created by the viewport is also named `Console`. **What would settle it:** one boot, `--console-client` and the
receipt, reading the `bTyping` **byte** before `Tab`, after `Tab`, after the first key and after `ret` --
`0 -> 2|3 -> 1 -> 0` is a packed bool byte (`bIgnoreKeys` is declared next to `bTyping` and swallows the first
keypress), while `0 -> 1` keeps it a plain field and puts the contradiction back on `+0x18`.

**A title screen has no live console (measured 2026-11-09, `hudq3`, `hudq4`).** The client's `InteractionMaster`
`0x02406720` holds the same seven pointers at the title as on a level boot and its `+0x30` is the `Console` **class
default** (`0x02344b00`, outer a `Package`), and a 400 s `--trace` across `Tab`, `a` and `ret` -- all three delivered
(`gkey -> ok`) -- shows the slot and the byte unmoved (`bTyping 0`, `TypedStr` empty, `HistoryTop 0`). So the four-state
`bTyping` curve has to be measured on a loaded level, not at the title, and `hudq1`'s `bTyping 3` (same address, level
boot) is not reproducible at the title. **What would settle it:** the same trace on a level boot, bound to the console the
HUD's `+0x398` names once it is non-null.

## U16. Why `QUICK SELECT MAP` seemed to stop at `M15B` -- closed: it holds 73, and every campaign entry loads

**Answered: there was no truncation.** The list holds **73** entries -- every `.unr` on the disc -- and the "first 31
campaign maps and nothing after them" reading came from a fifth page that held a single item (`docs/XEMU.md`,
corrected 2026-11-05). The trail below is kept because each step removed one candidate.

**Narrowed (2026-11-04):** the entries come from `GUIController.GetMapList`, a `native` function
(`GUI/GUIController.uc:430`), so both the enumeration and the cap are in the XBE -- there is no ini or UnrealScript
table to read or extend.

**The routine is found, and it has no cap (2026-11-05).** `UGUIController::execGetMapList` is `0x002fe5f0`, reached from
the binder name `intUGUIControllerexecGetMapList` (`0x00534a4a`) and its one xref from the log format
`[VL:GetMapList]:%s` (`0x00538d28` -> site `0x002fe7e4`). Measured in the body: it builds `*.%s` from the `MapExt`
global, walks the engine's enumeration source, and adds one list item per hit; `Filter` is stepped and never read, so the
filter box is inert by construction; and no comparison against a constant bound exists anywhere in its 1,256 bytes, so
the truncation is **not** a loop limit in this routine.

**Where a prefix appeared to come from (2026-11-05; superseded by the count at the end of this entry).** `Maps/` holds 73 `.unr`, the XDVDFS directory walk is ASCII order, and
index 40 is `M15B.unr` / 41 is `M15C.unr`: the list is the first 41 names of the disc's own order. A filter drops from
the middle; a fill that stops early leaves a prefix. The enumeration source global (`0x005fbee4`) resolves, over the GDB
stub in a booted guest, to a struct whose `+0x7c`/`+0x11c` arrays are the 8 `[Core.System] Paths` globs from
`System/Default.ini:49-56` -- so the list is filled from the path globs and the file cache behind them.

**What the read actually shows (2026-11-05, correcting the first attempt).** The virtual read *does* work at the title --
`.text` and the `MapExt` global read correctly at every stage, and a caller only sees zeros because the stub raises
`odd hex length from stub` on roughly every other read and a swallowed exception looks like a zero; retrying on a fresh
connection fixes it. With that fixed, `0x005fbee4` still resolves to an object whose only arrays are the two 8-entry
`Paths` copies, so it is **not** the file cache: the routine iterates the path globs and the names come from the callee
at `0x00036cc0`. **The callee, measured (2026-11-05):** `0x36cc0`, `0x36ce0` and `0x36c90` are `_wcsstr`, `_wcscat` and
`_vsnwprintf` -- CRT, not the enumeration. The `*.unr` match is a literal *substring* test on each `Paths` glob, so the
routine collects paths, and the map names arrive from one 4-argument virtual call at `0x2fe806`
(`[[0x005bf514] + 0x30]`) whose result it appends to its own array; `0x300410` (called first) is the widget's array
clear. **The file layer is cleared, and the page holds the full set (2026-11-05).** The call is `[[0x005bf514] + 0x30]` in the
double-dereference sense (`mov 0x5bf514,%ecx; mov (%ecx),%edx; call *0x30(%edx)`), and the pointer at `0x005bf514` is
rewritten at runtime: the image's own chain ends in a 22-byte stub (`0x00034570`) that returns an empty `TArray`, so
resolving it from the file alone answers with a no-op. At the title the object's table is `0x004c8db8`
(`FFileManagerGeneric`, named from `0x000246d0` and the `FFileManagerGeneric.h` assert literal at `0x004c8b40`) and
slot 12 is **`0x00024e70`**, a `FindFirstFile`/`FindNextFile` loop that skips `.`/`..` and directories and has **no
bound**; at the call's return (breakpoint `0x2fe809`) it hands back **73** names in directory order. `GetMapList` sorts
them (`0x000f8ab0`) and appends every one -- the controller's array at `this+0x27c` reads `count=73 max=76` after the
page opens (breakpoint `0x2fe8e0`). There is no cap to patch, and no map needs a save or a `Travel` call to reach.

**And the load half is closed (2026-11-14).** Those 30 maps were not unreachable, only untried: `tools/xemu/missions.sh`
presses the d-pad once per index and selects, and indices 41-70 all loaded (`inventory/map_loads.csv`, 61 of 61
campaign entries; `docs/MAP_LOADS.md`), as do the page's last two entries. So the console's refusal of `open` (#147)
costs nothing here: the list is the route, and it needs no save, no checkpoint and no `Travel` call.

## U17 -- which compiler can write, and read, version 130 / licensee 4

**Measured, and it narrows the question (2026-11-09, `docs/COMPILER.md`).** A UE2 compiler now runs here: Epic's
UE2 Runtime build 2226, under Wine, emits **version 126 / licensee 0** packages from source. Pointed at this build's
packages it stops in `UStruct`'s default-property expression reader -- `Bad expr token 03` in `SerializeExpr` on
`Core.Object` -- before it parses a line of script. So the gap is the **token grammar**, not a version guard: no stock
compiler from any public UE2.5 release can consume these packages, and patching the version constant cannot close it.

**What would settle it.** Two things, and the first is a question about data rather than code:

1. whether the privately held 2006 studio tree contains the UnrealScript compiler's *sources* -- the toolchain that
   wrote these packages is the only compiler guaranteed to agree with them;
2. failing that, a front end written here against the measured format (`docs/BYTECODE.md`, PLAN 3.7), which does not
   depend on data this repository may not carry.

The deciding test is the same either way: one trivial class compiled and byte-compared against the shipped package,
i.e. L1 by the mapping tiers in `AGENTS.md`, with PLAN 3.8's comparator for the tiers above it.

**2026-11-12: the field widths are measured from the writers, and the 9-byte unit is named.** A cooked
package is a saving archive, so `FUN_000637e0` writes every `TArray` count as an `FCompactIndex`, not a dword;
`FUN_0003d900` streams a 12-byte record as one object reference plus two dwords (9 bytes when the reference is one
byte), which is exactly the stride-9 unit this entry's residue had measured without an owner; `TArray_FName_Serialize`'s
elements go through the archive's *name* method, so the two tail arrays are `TArray<FName>` and not `n x 4` dwords;
and `UState::Serialize` (`0x000394c0`) writes 8 + 8 + 2 + 4 bytes before `UClass`'s five dwords -- 22 bytes the
field table did not carry. The forward walk with all of that (`tools/class-record-fields.py`, artifact
`inventory/class_record_fields.csv`) ends on the block start for **0 of 2,209** located classes and runs off the
payload for **1,038**, explaining a median **47** bytes of a 91-byte middle. So the widths are settled and the
field set is not: what would settle the 545 is the writer that produced the per-class body between these fields
and the defaults block, and the record's own `+0x4d0` array is now known to be a streamed 9-byte record rather
than a fixed table. Numbers: `docs/NATIVE_VM.md`, *The record's field widths are compact, and a 12-byte record is
nine*; `docs/CLASS_DEFAULTS.md`, *The tail's widths are named*.
**2026-11-28: the 22 bytes are `UState`'s header.** The four fields `UState::Serialize` writes between the script and
`UClass`'s own fields are `ProbeMask`, `IgnoreMask`, `LabelTableOffset` and `StateFlags` -- the order and width the
reader for a version-130 package decodes, and the order `tools/state-members.py` read out of the writer's call sites.
Three of them are the class-level defaults on all 1,156 closing rows (all ones, `0xffff`, zero); `ProbeMask` is a
property of the family (1,004 of 1,021 rows carry their family's modal value) and its bits index a map that includes
the inherited functions (2,541 bits land at or beyond the class's own `Function` exports); and the dword after the
header is `ClassFlags`, whose bits 0, 3, 8, 9, 12, 13 and 14 the class's own declaration names -- `abstract`,
`transient`, `noexport`, `placeable`/`notplaceable`, `editinlinenew`, `collapsecategories`, `exportstructs`. Numbers:
`docs/NATIVE_VM.md`, *The 22 bytes are `UState`'s header, and `ClassFlags`'s bits are the declaration's*;
`inventory/class_record_front_fields.csv`.
**2026-11-12: the middle is measured -- a record array found by its period, and a tail that is not one
grammar.** `tools/class-record-middle.py` locates the 9-byte record array by its *period* (a run of >=3 identical
units whose reference byte varies) on **536 of 2,204** classes -- median 5 units, max 269 -- against **13** in a
same-length window taken from the block start, so the array is really in the middle and its count field is not where
the field table looks. The leftover after the walk is `mixed` on 1,037 of 1,166, with `dwords` 44, `records` 27,
`compact` 7, `zero` 4, and its commonest size, 20 bytes (190 classes), is the five-dword group's own width, so the
545 are not moved by adding a field in front of the block. The offset sweep lands 80 (3.6%) in the documented order
and 618 (28.0%) with the dword group moved after the arrays, but 360 of the 618 sit in the 367 classes whose middle
is exactly 88 bytes, so the sweep is recorded as a negative rather than as evidence for an ordering.
**2026-11-13: the record region's field map comes from the destructor, and it moves the array in front of
`+0x4d0` from `+0x4c0` to `+0x4c4`.** `UClass`'s three constructors zero the region one dword at a time and each
skips a different set of dwords, so no boundary survives in a store map; `UClass`'s destructor (`0x3dbd0`) destroys
eight members by address, at `+0x4b8`, `+0x4c4`, `+0x4d0`, `+0x4dc`, `+0x4e8`, `+0x4f4`, `+0x500` and `+0x514`, with
destructors `0x3d7a0`, `0x3d850`, `0x3da40`, `0x1c750` (three members), `0x1aa30` and `0x1b310`. The first three are
one `TArray` destructor template instantiated for three element types, and each serves exactly one member in the
image. Corpus-wide the same instrument places 765 members on 493 destructors (`inventory/class_member_map.csv`).
**What would settle the tail's owner** is now narrower and needs no new data: it is a member *after* `+0x4d0` that
`UClass::Serialize` does not write, i.e. one of `+0x4e8` (`0x1aa30`), `+0x500` (`0x1c750`) or `+0x514` (`0x1b310`) --
read the element loop inside `0x1aa30` and `0x1b310` past the shared template prologue, and a 12-byte element freed
through an object-reference destructor names it.

**2026-11-13 (third): the archive's name slot writes one compact field per element, and the middle's count of 2 is
decided by that width.** `tools/archive-slots.py` (`make archive-slots`, `inventory/archive_slots.csv`, `--check`
with no dump) finds the archive object by the version pair every payload carries (130 at `+4`, licensee 4 at
`+0xc`): **six** constructors store it beside a vtable, so the pin alone names nothing, and the one table whose
`+0x18` and `+0x1c` slots are *different* functions is `0x004d40d0`. There `+0x14` is `0x000ea7f0` (`ret 8`, a no-op
`Preload`), `+0x18` is `0x00038bc0` (one compact field, through the proxied table's reference half `[eax+0x24]`), and
`+0x1c` is `0x00038bf0` (one compact field, through its name half `[eax+0x20]`). An `FName` on disk is therefore one
1-5 byte index and an array of `n` names spans at most `1 + 5n` bytes -- which supersedes this entry's "two compact
indices per element" everywhere it appears. Re-reading the record's gap with that width
(`tools/class-record-gap.py`) closes on **3 of 549** against a control of **14**, and the arithmetic bound is what
settles the disputed middle: a name array of the middle's own leading count fits on **14 of 414** parsed rows and on
**2 of 325** of the count-2 middles (median 27 bytes, bound 11), so the middle is not that array and its 20 bytes are
two twelve-byte records of `3+3+3` and `2+8`.

**2026-11-13 (second): every placed member's element width is measured, and it excludes one candidate for the
tail.** The `TArray` destructor template varies in exactly one instruction -- the `PUSH imm32` range-destroy argument
that is the element size: `Class`'s three adjacent arrays are 8 (`+0x4b8`), 4 (`+0x4c4`) and 12 (`+0x4d0`, the record
array, matching `FUN_0003d900`'s stride), the shared `0x1c750` is 4 (`FName`), and the array inherited into `+0x4e8`
is 1 byte per element. `inventory/class_member_dtors.csv` carries the width for all 93 template destructors of the
199. **What would settle the tail's owner** is therefore no longer three candidates: a 4-byte element cannot hold a
value and a reference, so `+0x4c4` is out and `+0x4b8` (8-byte elements) is the remaining `TArray` of the group that
can. What would settle it is the code that indexes `+0x4b8` at a stride of eight, or the writer that fills it.

**2026-11-13 (fourth): the middle's field order is the writer's, and 19-21 bytes in front of its array are not
in any writer the body names.** `UClass::Serialize`'s call order puts the `+0x4b0`/`+0x4b4` pair *after* both
arrays, and the two slots (`0x00038bc0`, `0x00038bf0`) are one `FCompactIndex` each -- they differ only in the proxy
map they consult (`[eax+0x24]` for an object, `[eax+0x20]` for a name), so no width can tell the two encodings apart.
Walking that order from `prefix_end + 42` closes **0 of 2,204** located classes; walking it from `+19` closes on
**732** (and `+20` on 518, `+21` on 232), with the array's count at 2, the reference one byte and inside the tables,
and the config name a valid index on every one of them; controls -- pair in front, adjacent name arrays, last array
dropped -- close on 167, 33 and 37 classes at any of 32 offsets. `tools/class-record-order.py` (`make
class-record-order`, `inventory/class_record_order.csv`) is the instrument. **What would settle the 19** is the body
of `UStruct::Serialize` (`0x000392b0`) after the third reference the prefix page ends at: the writers it calls
should sum to 19-21 bytes, and one of them is likely the compact that makes the width vary. Depth:
`docs/NATIVE_VM.md`, *The middle's field order is the writer's*.

**Related, and still open:** whether the 545 withheld `defaultproperties` blocks in `docs/CLASS_DEFAULTS.md` are the
same `SerializeExpr` stream. A tag stream would not parse package imports as property names, and that residue does;
`UStruct::Serialize` at `0x000392b0` is the reader that would decide it.

**2026-11-12: the reader is `UClass`'s, and it is read -- the residue is a start problem, not a grammar one.**
`UClass::Serialize` (`0x0003a800`) is the function that decides this entry's open half, and `UStruct::Serialize` is
not: the defaults are a `UClass` field (`+0x4e8`/`+0x4ec`/`+0x4f0`), read by vtable **+0x98** = `0x0003bdc0` into a
buffer sized by `GetPropertiesSize()` (+0x88 = `0x0003d520`) and asserted `Defaults.Num()==GetPropertiesSize()`
(`UnClass.cpp:0x454`/`0x459`, `UnClass.h:0x235`). So the 545 withheld blocks are not a `SerializeExpr`-versus-tag
question: the reader reads tagged properties, the stream carries no length, and the record in front of it ends in two
named `TArray` fields (12-byte and 4-byte elements) that a forward scan lands inside. Depth: `docs/NATIVE_VM.md`,
*`UClass::Serialize`*, and `docs/CLASS_DEFAULTS.md`'s *What the 545 withheld classes are*.
**2026-11-12: reading the payload backwards is measured, and it does not relocate the 545.** `tools/class-tail.py`
reads the four fields `UClass::Serialize` writes before the defaults from the block's side, on the 1,664 starts whose
block accounts for itself as the control. The field in front of a start is a plausible 32-bit count on **1** of them,
three empty fields on **0**, and a one-byte compact count walks back cleanly on **636 of 1,664** at scattered
offsets -- so the stream's tail cannot be walked from the block end in the order the object's own table gives. The
540 withheld candidates differ in the way "start inside a table" predicts (69 periodic against 1,664's 1), and
walking those runs back relocates exactly **1**. A bytecode walk over the same windows is refused too -- a clean run
ends exactly on a start for **5 of 1,664** control payloads at most 26 bytes long, and the epilogue `04 0b 47` in
none -- so the record's tail is neither a tag stream nor script, and the field widths in `UStruct::Serialize`'s body
(`0x000392b0`) are what is left. Numbers: `docs/CLASS_DEFAULTS.md`, *The bytes in front of a block start, measured*.
`0x000392b0`) are what is left. Numbers: `docs/CLASS_DEFAULTS.md`, *The bytes in front of a block start, measured*.

**2026-11-12: the prefix is measured, and the tail field list is closed with a control.** `tools/class-prefix.py`
(`make class-prefix`, `--check` in `make ci`, artifact `inventory/class_prefixes.csv`) decodes the record's opening
with `UStruct::Serialize`'s own order over all 2,319 class payloads: a **compact** index at offset 0 equals the
export's `super` on 2,319/2,319 (1 byte on 1,451, 2 on 868, never 4), the field after it is one `00` byte on
2,319/2,319 — a null object reference, since an `FName` there could not be `NAME_None` — and the third field names the
class's own `TextBuffer` export on 2,319/2,319. The prefix is therefore three references in 3-6 bytes, and
`FriendlyName`, the source line and the text position are not in the cooked stream, which is why the field list the
bytecode attempt used validated on none of 3,931 functions: encoding was never the problem, the field *set* was.
`UClass::Serialize`'s tail list is not in the record either — walking it from every offset lands exactly on the block
start for 191 of 2,209 located classes against 184 of 2,209 for the same walk aimed 8 bytes short, i.e. chance, at 124
distinct offsets. What remains for the 545 is the middle itself (median 91 bytes, p90 394): not the prefix, not that
field list, not a tag stream read backwards and not bytecode. Numbers: `docs/NATIVE_VM.md`, *The class record's
prefix*; `docs/CLASS_DEFAULTS.md`, the section above.

**2026-11-12: the run's head is not there, and the null says so.** The previous note read the record array's
element by its period on 536 of 2,204 classes and recorded that "the count field in front of it has not been
found". `tools/class-record-run.py` (`make class-record-run`, `--check` in `make ci`, artifact
`inventory/class_record_run.csv`) asks that question with a null beside every answer: a compact count equal to the
run's unit count ends within six bytes in front of it on **16 of 536** (3.0%) while the same test at every other
byte position of the same middles answers **9,675 of 268,834** (3.6%) — expected 19, observed 16, so the head is at
chance — a raw 4-byte count is there on **none**, and a count equal to the whole array's element count at a 9-byte
lattice point up to 40 units back lands on 184 (34.3%) where 41 attempts over a 3.6% background should land on about
78%, i.e. below chance rather than above. So the array is not head-located by a fixed 9-byte step count, and the
reading that survives is the writer's own: an object reference is a compact index of **1 to 5 bytes**
(`FUN_0003d900`, archive vtable `+0x18`), so the array's earlier elements need not be 9 bytes wide and its head sits
in front of a *variable*-stride lattice. **What would settle it:** a walk back from the run that decodes each
preceding element as one compact reference plus two dwords (9-13 bytes per element, chosen by the reference's own
length) and accepts a head only where the count there equals the elements it walked — with the same walk aimed at a
shifted start as the control, because a chain of variable steps is cheap to fit. Numbers: `docs/NATIVE_VM.md`, *The
run has no head*; `docs/CLASS_DEFAULTS.md`, *The array's head is not in front of its run*.

**2026-11-12: the walk back finds the record's widths and still no count.** `tools/class-record-walkback.py`
(`make class-record-walkback`, `--check` in `make ci`, artifact `inventory/class_record_walkback.csv`) walks back
from the 9-byte run's first element boundary at the widths its writer uses -- one compact reference of 1-5 bytes
plus two dwords, an element taken only where its reference names an object the package's tables hold, a head
accepted only where a compact count ends *exactly* at the boundary and equals the elements walked plus the run's
units. The body is real: **242 of 536** classes walk at least one element back and **24** walk eight or more (11 on
`AmbientCreatures.HerdAnimal`) against **52 and 0** for the same walk aimed one byte off. The head is not: **1 of
536** (0.2%) against **3 of 536** (0.6%) for the null, with 15 more matching the arithmetic 1-5 bytes early. And the
dword the run repeats is a small integer, not a reference -- resolving it names `Pawn` (43), `Canvas` (28),
`UWindowCheckbox` (24), i.e. the first entries of each package's table (a one-byte index cannot name more than 63
objects), and on one package it lands on `bDeleteMe`, a `BoolProperty`. So the run is a stretch inside a
variable-stride body and the array's count is not at the end of it. **What would settle it:** the writer that
allocates the array -- `FUN_0003d900`'s caller, whose `push count; call operator new` pair and `TArray` head say
where the count is written -- or a reading in which the body is not a `TArray` but a run terminated by a sentinel,
as `UClass`'s defaults are. Numbers: `docs/NATIVE_VM.md`, *The walk back continues the record's own widths*;
`docs/CLASS_DEFAULTS.md`, *The elements continue past the run*.

**2026-11-12: the count question is answered from the caller, and the array is read where it sits.** The walk-back
note asked for `FUN_0003d900`'s caller and its `push count; call operator new` pair. There is no such caller:
`tools/call-census.py --target 0x3d900 --names` finds **one** `E8` site in the 6.2 MB image, `0x3a8a6` inside
`UClass::Serialize` (`0x0003a800`), which passes the archive and the class object's own member at `+0x4d0` (with
`+0x4dc` going to the `TArray_FName_Serialize` call at `0x3a8af`, and `+0x4f4` to the one at `0x3a904` on version > `0x62`).
`FUN_0003d900` writes that member in place through `FUN_000637e0` on its `Num` word -- a compact index whenever
either archive flag is set -- and then one element per unit. So the count is the array's **first field**, written
by the function that writes the elements, and the reading in which it is a field of the record *before* the body is
dead: there is no allocation to hang it on. Measured from the bytes at the position the writer implies
(`prefix_end + 42` = prefix + `UState`'s 22 bytes + five dwords), `tools/class-record-array.py`
(`inventory/class_record_array.csv`, 2,204 rows) parses the array on **549** classes (24.9%) -- against **36** of
those 549 when the dword group is moved after the array and **0** when the walk is aimed one byte late -- but only
**3** of the 549 walk on to land exactly on the defaults start. The rest stop short by a mode of exactly **20**
bytes (190 classes; 22 on 59, 21 on 31), the dword group's own width, so the field between the array's tail and
the block start is 20 bytes wide and the 545 withheld blocks are still one field away. **What would settle it:**
that 20-byte field's writer -- `UClass::Serialize`'s own body between the `+0x4f4` call and the defaults branch,
read with `ExportAt.java` at `0x0003a800` and paired with the 190 classes whose residue is exactly 20 -- or a
version-gated field above `+0x4f4` in the class object that the current field table does not carry. Numbers:
`docs/NATIVE_VM.md`, *The array's count is its own first field, and its writer has one caller*;
`docs/CLASS_DEFAULTS.md`, *The array's head is at +42 and the bytes after it are one field, not a walk*.

**2026-11-12: the field between the array and the block does not exist, so U17 is about the array's own end.** This
entry's "what would settle it" named `UClass::Serialize`'s body between the `+0x4f4` call and the defaults branch.
That body is `ADD ESP,0x8` and `MOV EAX,[EBP+0x10]` -- no field, with the `0x63` version gate at `0x3a8f6` the last
one in the function -- so the record's field list is complete and the gap can only be the three fields the writer
already has: a name array, the 8-byte config `FName`, a name array. `inventory/class_record_array.csv`'s `gap`
column measures that gap from the array's *bare* tail: 27 bytes on 188 of 549 classes (29 on 61, 28 on 30, 30 on 9;
the earlier 20-byte mode is this gap minus the 7 bytes its `k=2` name-array walk had consumed), 13 classes where the
walk runs past the block start, and **0** where the writer's remaining fields close it. Two controls: the defaults
property stream parses from the block start to the payload's last byte on 543 of 551 (65 from the array's tail --
chance), so the block start is not what is off, and the array aimed one byte later parses on 0 classes, so the head
at `prefix_end + 42` is not either. **What would settle it:** the array's element span from its writer --
`FUN_0003d900`'s per-element loop, which says how wide an element is and whether `FUN_000637e0` counts elements or
something smaller -- or the config `FName`'s name index as an anchor: it must resolve in the package's own name
table, so locating it in each gap splits the gap into the writer's own fields and says which side is short.
Numbers: `docs/NATIVE_VM.md`, *After the last name array the body writes nothing, so the gap belongs to the array*;
`docs/CLASS_DEFAULTS.md`, *The 20 bytes are not a field, and the writer's body is why*.

**2026-11-12: the element span is measured, and it moves the array's head rather than the gap.** This entry's "what
would settle it" named `FUN_0003d900`'s per-element loop. Read, it scales both `TArray` words by twelve and writes
each element in three calls -- the reference through vtable `+0x18`, then two raw dwords through `0x00037110` and
`0x000370e0` -- so a record is twelve bytes in memory and `ref + 8` on disk, and no element is 27 bytes wide.
Restarting that grammar at the array's bare tail closes the record exactly on **291 of 386** classes (75.4%, against
76 of 10,384 for the same grammar elsewhere in the following 40 bytes), and **all 291** are classes whose parse at
`prefix_end + 42` is all-null records (336 of 549 are) while none of the second parses is. So the residue is not
after the array: the `prefix_end + 42` position holds a member shaped like the array with null references, and the
array begins at its tail. **What would settle it:** that member's own writer -- it is not in `UClass::Serialize`'s
body, which calls `0x3d900` once, so it is a `TArray` the class's constructor fills, 19 bytes on the zone family (a
count of 2 and eighteen zero bytes) -- plus the disk width of one `FName` through vtable `+0x1c`, which sizes the two
name arrays that end every gap. Numbers: `docs/NATIVE_VM.md`, *The element is twelve bytes in memory and nine to
thirteen on disk* and *The bytes at the array's own tail parse as the same array again*;
`inventory/class_record_element.csv` (549 rows).

**2026-11-12: the last bytes are a value/reference pair list, and it is package-constant on five of seven packages.**
`tools/class-record-tail.py` reads the 6-to-9-byte gap end on the 291 closing records (`inventory/class_record_tail.csv`)
as a compact count (3 on 219, 2 on 6) plus that many (compact, compact) pairs, ending exactly on the block start on 219
with **0 of 225** when the same grammar starts one to three bytes later. The middle pair's second value is negative on
219 of 225 and takes four distinct values across the whole corpus -- one per package (-6, -3, -4, -7) -- and every first
value resolves in the package's own name table, so the pair is a value and a *reference*, not the two `FName` indices
this entry's name-array reading assumed. The tail is also byte-identical across all 51 `Stargateeffects` classes, all 6
`StargateGame`, 123 of 149 `Sharpeffects`, 5 of 6 `Engine` and 7 of 12 `GamePlay`, so on five of the seven packages it is
package-level content and not class data; `StargateContent` (48 distinct over 61) and `StargateVehicles` (6 over 6) vary
per class. **What would settle it:** parse the defaults property stream from `block_start - width` on those 291 classes
and ask whether it accounts for the payload to its last byte, as the stream already does from `block_start` on 543 of
551 -- a stream that also parses from the earlier position would make the pair list the first tag of the defaults block
and not a field of the record, and one that parses only from `block_start` leaves a field nothing in `UClass::Serialize`
writes. Numbers: `docs/NATIVE_VM.md`, *The tail's elements are a value and a reference*; `docs/CLASS_DEFAULTS.md`,
*The bytes after the array are a pair list*.

**2026-11-12 (second measurement): the tag side answers it, and the pair list is in the record.** `class-record-tail.py`
`--sweep` now runs the property-tag parser from both positions with the same rule (terminates on `None`, declared names
only, ends exactly on the payload's last byte): the stream closes on **291 of 291** classes from `block_start` and on
**67 of 291** from `block_start - width`. The block start is confirmed from the tag side, the pair list is the record's
own bytes, and the record's field list is complete only if something outside `UClass::Serialize`'s two callees writes
them -- which is the residual this entry now carries. Numbers: `inventory/class_record_tail.csv` (`def_exact`,
`earlier_exact`); `docs/CLASS_DEFAULTS.md`, *The pair list is not the defaults stream's first tag*.

**2026-11-13 (third): the `+0x4b8` census finds two readers that index it at eight, and neither is a
`Class`.** `tools/member-access-census.py` sweeps all 14,973 placed bodies and takes every memory
operand whose `disp32` is `0x4b8` at an exact instruction boundary: **17 sites in 15 functions** -- 9
loads, 2 `lea` (the two destructors), 6 stores -- with 36 stack forms counted apart. Three loads index
at stride 4, **two at stride 8**, four pass the value on. The stride-8 pair: `0x0010b719`
(`Engine_UnChan`) reads element+0 as an object pointer and element+4 as an integer (`imul`), the
(reference, value) shape the tail parser reports; `0x00358c4a` (`FUN_00358bb6`) reads the same eight
bytes as two 16-bit fields. Neither object is one the destructor map places a member at `+0x4b8` for
(`Class` 8-byte, `GameReplicationInfo` 4-byte), and on a `Class` the array is only destroyed and
zero-filled -- `UClass::Serialize` has no access and nothing indexes it at any stride. So an array
nothing reads cannot produce the identity pair list, while the width argument that made it the tail's
candidate stands, unowned. **What would settle it:** the same census at `+0x4c4` and `+0x4d0` (which
of the three arrays a `Class` is read through at all), and the same census with each base register's
origin followed, so the two stride-8 objects are typed rather than assumed. Numbers:
`docs/NATIVE_VM.md`, *Every `+0x4b8` access in the image, and the two that index it at eight*.

**2026-11-13 (fourth): the group of three is censused together, and `+0x4b8` is the one array no
`Class` code names.** `member-access-census.py --disp 0x4b8 --disp 0x4c4 --disp 0x4d0` gives **61
sites**: 29 at `+0x4c4` (8 loads, 16 `lea`, 5 stores) and 15 at `+0x4d0` (3 loads, 7 `lea`, 5 stores)
beside the 17 already measured. `Class`'s own region initialiser `0x3a670` (table slot 10) takes
`+0x4c4`'s and `+0x4d0`'s addresses and passes `push 0x4` and `push 0xc` to the same helper, and
`UClass::Serialize` takes `+0x4d0`'s address at `0x3a89e` -- so the record array's writer is reached
by address, which is why no site at these displacements indexes what it loads. No `Class` function
takes `+0x4b8`'s address at all: it is zero-filled inline by three constructors and destroyed, and
nothing else. The displacement is also shared by seven other classes at `+0x4c4` (`Pawn` at six
slots, `Controller@30`, `SparkEmitter@47`) and three at `+0x4d0` (`xEmitter@35`, `Controller@52`,
`PlayerController@52`), so a displacement is not a member. **What would settle the tail:** the body of
`FUN_0003d900` past its element loop -- the writer is handed the record array's address from
`UClass::Serialize`, so whatever writes the 3 x 9-byte tail after that loop is in the same function
and not in a member of the class. Numbers: `docs/NATIVE_VM.md`, *The group of three, and the one array
no `Class` code names*.

**2026-11-13 (fifth): the array writer's body is read to its end, and the members behind the array cannot be the
tail's.** `FUN_0003d900` is **306 bytes** with two loops -- the archive's two directions of one array -- and no code
after either of them: both exit into the same epilogue (`0x3d9d6`, `0x3da2b`) and the next body in the symbol map,
`0x3da40`, is the record array's own destructor. So the previous "what would settle it" is answered negatively: the
writer does not produce the `3 x 9`-byte pair list. The four members behind the array are censused over the whole
image (`inventory/member_access_census.csv`, 217 sites over seven displacements): `+0x4e8` 105 (95 of them loads;
the defaults buffer -- its destructor `0x1aa30` is the template's Empty path with no element loop, so it holds
bytes), `+0x4f4` 22, `+0x500` 12 and `+0x514` 17, whose map entry `0x1b310` is a reset/constructor shape (zero
`Num`/`Max`, `PUSH 2`, then `0x1a920`) shared by 328 members rather than a per-element destroy. A byte buffer, two
4-byte name arrays and a 2-byte string member cannot hold a (reference, value) pair. **What would settle the tail**
is therefore its own grammar, which needs no new data: the config name at `+0x4b4` is read as an index through
archive `+0x18` and a number through `+0x1c`, and the tail's (compact, compact) pairs with a negative second term are
that same two-field shape -- parse each pair as one `FName` and ask whether the leading compact value is the pair
count or the first name's index. Numbers: `docs/NATIVE_VM.md`, *The array writer is 306 bytes, and the four members
behind it are arrays*.

**2026-11-13 (third): the tail's grammar is a count and three (name, reference) pairs, and neither field is an
`FName`.** The previous "what would settle it" asked whether the leading compact value is the pair count or the
first name's index. It is the count: the bare-`FName` reading closes **0 of the 219** three-pair tails, and the
count-leading parse closes all 219 exactly. Each pair's second value fits the archive's reference encoding (0 null,
`-v-1` import, `v-1` export) on **225 of 225** parsed tails, and the negative one names the same import --
`Class.Object`, i.e. `Core.Object` -- on **219 of 225**, where the same test one import earlier scatters over five
targets (123 `Class.Emitter`, 52 `Package.Core`, 26 `Class.Pawn`, 12 `Class.Actor`, 6 others). So the four spellings
of that term are one object at four import-table positions, and an `FName`'s unsigned number cannot be it. The first
values classify as the package's own name, `Core` and `System` on 189 rows, which is why a package's classes share
one tail. **What would settle the tail's owner** is now its writer: the tail is written once per package, and
`UClass::Serialize`'s only per-class writers after the record array are the two name-array calls at `0x3a8af` and
`0x3a904`, so the body between the second of those and the defaults branch is the read. Numbers:
`docs/CLASS_DEFAULTS.md`, *The tail's leading value is a count, and each pair's second field is a reference*;
`inventory/class_record_tail.csv`.

**2026-11-13 (fourth): the list is the record's last field, and the reader says so without a boot.** `0x0003a800`'s
listing gives the field order in the reader: `+0x4d0` records (`0x3a8a6`), `+0x4dc` names (`0x3a8af`), the config
name written by **two** virtual calls on adjacent members (`+0x18` on `+0x4b0`, then `+0x1c` on `+0x4b4`,
`0x3a8c2`-`0x3a8d9`, version >= `0x3e`), then `+0x4f4`'s names (`0x3a904`, version >= `0x63`), then the defaults
buffer (`0x3a96d`: `Num=0`, `Max=GetPropertiesSize()`, `CALL 0x55ed0`). Nothing is written between the `+0x4f4`
call and the defaults, so the 6-to-9-byte list is that array -- a count of 3 and three two-byte elements -- and not
an unowned tail; `inventory/class_record_element.csv`'s `second_end` is not a field boundary. **What would settle
the rest** is two reads and no new data: the split of the constant 20-byte middle between the `+0x4dc` array and the
8-byte config name, and what the archive's `+0x18`/`+0x1c` pair actually writes, since one `FName` takes both calls
and the element's second value is signed. Numbers: `docs/NATIVE_VM.md`, *The reader writes nothing between the last
field and the defaults, so the list is a field*.

**2026-11-13: the gap is an array, not three fields, and the empty-list test does not fire.** This entry's
remaining question was the split of the 20 bytes in front of the list. Measured (`inventory/class_record_gap.csv`,
549 classes): a **second array of `FUN_0003d900`'s grammar** parses at the located array's tail on 361 classes,
20 bytes at the median (20 on 260), two records on 321 with reference widths `2+1` on 258, references inside the
object tables on 355, and the same grammar one to eight bytes later parses 811 times but lands on the defaults
start **once**. So the 20 bytes are count + a ten-byte and a nine-byte record, and the eight bytes the "name array
plus config `FName`" reading assigns to the config are a record's second dword: **0 of 355** are a name index and a
counter <= 64 (the second int32's median magnitude is 1.34e9). The falsifier -- a class whose `+0x4f4` array is
empty carries no list -- does not fire: 7 rows carry no list field, 7 carry a single byte holding `0x02`/`0x03`, and
the list closes the record on 219. **What would settle what U17 now asks** (which member the second array is) is a
comparison of the two arrays' reference lists per class: identical values mean one array written twice, disjoint
values mean two members -- both ends are already in the artifact, so it is a column, not a boot. Numbers:
`docs/NATIVE_VM.md`, *The 20-byte middle is a second record array, and the config name is not in it*;
`docs/CLASS_DEFAULTS.md`, *The 27-byte gap is an array and a list*.

**2026-11-13 (fifth): the second array is a different member, and it is a class-reference list.** The test this
entry named -- identical reference lists mean one array written twice, disjoint ones mean two members -- is measured
on 361 classes (`inventory/class_record_gap.csv`): **0** identical in order, **0** holding the same values
reordered, **0** identical byte spans, **333** with no reference in common and 28 sharing one to ten. So the two
arrays are not the same list, and the count matching on 319 rows makes them parallel rather than copied. Their
contents separate them further: the second array's references are **93.5% exports of class `Class`** (738 of 789
resolvable) and 94.4% of its imports, against 4.0% of the corpus's exports, while the first array is 80.3% classes
padded with 735 nulls. **What would settle it now** is the writer: the reader `0x0003a800` calls the record writer
`FUN_0003d900` once (`0x3a8a6`) and the pair writer `TArray_FName_Serialize` twice (`0x3a8af`, `0x3a904`), so a 20-byte
two-record array at the tail is not packed by that body -- a census of the `0x3d900` call sites and the member
displacement each one passes names the offset the second array occupies without a boot. Numbers:
`docs/NATIVE_VM.md`, *The second array is a different member, not `+0x4d0` written twice*.

**2026-11-13 (sixth): the record writer has one call site in the whole image, and it is handed `+0x4d0`.** A call
census (`tools/record-writer-calls.py`, `inventory/record_writer_calls.csv`) scans the executable sections for
`E8 rel32` into the two record writers and decodes back to the instruction that wrote the pushed argument's
register. `FUN_0003d900` -- the 12-byte-record writer -- has **one** call site (`0x3a8a6`, member `+0x4d0`), so a
second array of that element grammar is packed by nothing anywhere in this build, and the "second member packed
elsewhere" reading is dead. `TArray_FName_Serialize` (name array, archive slot `+0x1c` per element) has seven: `+0x4f4`
(`0x3a904`), `+0x70` (`0x500a1`), `+0x2ec`/`+0x2f8` (one function at `0x22d53f`), two whose single pushed argument is
the archive the previous call returned (`0x3a8af` after `0x3d900`, `0x172fe4` after `0x172fe0`), and one from the
stack (`0x66a93`). No site in the image is handed `+0x4dc`, which is the offset the previous block gave the reader's
second call. **What would settle the 20-byte middle now** is what `0x3a8af` invokes with one argument: whether
`TArray_FName_Serialize` has a one-argument entry reachable there, or the reader's field order is off by one call. Numbers:
`docs/NATIVE_VM.md`, *Only one call site writes the record array, and the reader's second call is not a member*.

**2026-11-13 (seventh): the reader's second call *is* handed a member, staged under the previous call's pushes.**
This entry's question was whether `0x3a8af` invokes a one-argument entry of `TArray_FName_Serialize` or the field order is off
by one call; it is neither. The reader emits `LEA EDX,[ESI+0x4dc]; PUSH EDX` at `0x3a897`, before the `+0x4d0`/`EBP`
pair, `FUN_0003d900` is handed two arguments and pops neither, and the `ADD ESP,0x8` at `0x3a8ab` skips exactly those
two -- so `+0x4dc` is still on the stack when `0x3d160` runs and the call is handed `(archive, &+0x4dc)`. The frame
is measured rather than read off the nearest pushes: `tools/record-writer-calls.py` now stack-accounts each site (the
arity from the caller's own `add esp,imm`, the arguments from the topmost dwords of the window, the leftovers
reported per site as staged), and the eight sites answer `record` 1 site / 2 args (leaving `+0x4dc` staged) and
`pairs` 7 sites / 2 args on six. So nothing was missing the `+0x4dc` push; the census's window started after it.
The consequence is that the 20-byte middle is the `+0x4dc` name array's stream -- `0x3d160`'s element is a name
write of one or two bytes through archive slot `+0x1c` -- and not a second array of twelve-byte records. **What would
settle that** needs no new data: parse each class's middle as a count followed by that many archive names and ask
whether it closes on the same 361 classes the twelve-byte parse claims; one of the two grammars accounting for the
bytes to their last one is the field's shape. Numbers: `inventory/record_writer_calls.csv` (`args`, `staged`,
`staged_member`); `docs/NATIVE_VM.md`, the section formerly titled *Only one call site writes the record array, and
the reader's second call is not a member*.

**2026-11-13 (eighth): the reader's field order does not account for the gap either.** The seventh entry named the
middle's writer (`TArray_FName_Serialize`, handed `+0x4dc` at `0x3a8af`) and proposed reading the middle as that writer's own
stream. Measured on all 549 located classes (`tools/class-record-gap.py`, `inventory/class_record_gap.csv`, `nm_*`
columns): the three-part reading -- `+0x4dc` names as a compact count plus compact pairs, the config name as two
compact fields, `+0x4f4` names again, the last ending exactly on the defaults start -- closes on **0 of 549**, and
the shifted-start control closes on 15, so the model is wrong rather than the position. The middle read as a
count-plus-pairs list *alone* parses on 408 of 549 but consumes a median of 6 bytes and leaves 21, matching the
leading count of the twelve-byte array rather than a field. Both grammars therefore fit the bytes and neither fits
the position. **What would settle it** is the writer's reservation rather than another grammar: `TArray_FName_Serialize`
reserves `count*4` through archive slot `+0x14` and then calls `+0x1c` once per element, so a name element carries a
4-byte proxy in memory -- read the middle's leading byte against that, and the count that the two grammars disagree
about (2 for the twelve-byte parse) becomes decidable. Numbers: `docs/NATIVE_VM.md`, *The gap does not decompose in
the reader's own field order either*.

**2026-11-13 (sixth): the `+0x4c4` array has no writer, so the middle is not its stream.** The previous note
left `+0x4c4` -- the 4-byte-element `TArray` between the 8-byte one and the record array -- as the candidate
for the bytes the name parse leaves. The test is its head, not another grammar: data `+0x4c4`, count `+0x4c8`,
max `+0x4cc`, and a writer must write the count or the max. `inventory/class_array_head_census.csv` (70 sites,
`make class-array-head`) finds that on a `Class` **all nine stores into the head are the three constructors' dword
zero-fills**, each writing every head dword with a zeroed register, and no site writes a non-zero count or max; the single
dword store at the displacement (`0x001fd005`) is another class's scalar field, whose body never touches
`+0x4c8`/`+0x4cc`. No site indexes any of the three at any stride, and on a `Class` the only two sites at all
are the region initialiser (`0x3a675`, `push 0x4; call 0x1b846`) and the destructor (`0x3dc60` -> `0x3d850`).
So the member is initialised empty, destroyed empty and never appended, and a stream of it would be `1 + 4n`
bytes (5/9/13/17/21) where the middle is 27, 20 or 23. **What would settle what U17 asks now** is the
`+0x4b0`/`+0x4b4` pair -- the config `FName` the reader writes as two dwords at `0x3a8c2`/`0x3a8d9` -- which
has never been censused: with the twelve-byte array, the compact pairs, the name array and now the 4-byte
array eliminated, the config pair is the last field in the record without a store map. Numbers:
`docs/NATIVE_VM.md`, *The array at +0x4c4 is initialised and destroyed, and no body fills it*.

**2026-11-13 (ninth): the pair is a class reference and a name, and the image names the first itself.** The
sixth entry left `+0x4b0`/`+0x4b4` as the last field of the record with no store map.
`tools/member-access-census.py --disp 0x4b0 --disp 0x4b4` (`inventory/class_config_pair_census.csv`,
`make class-config-pair`) returns 534 sites at `+0x4b0` and 20 at `+0x4b4`, and only three and five of them
belong to a `Class`: 494 of the 534 are one instruction shape, `mov [eax+0x4b0],ecx`, one per function across
493 functions, and the two sampled bodies (`0x2ca80`, `0x317100`) install a lazily created global rather than
write a member of their own. The dword at `+0x4b0` is `ClassWithin`: `0x397b0` loads it, tests it for null
and calls the assert printer with the expression string `ClassWithin` at `UnClass.cpp:1000`. The dword at
`+0x4b4` is the config name, and it is **one** dword: the full constructor installs an argument there
(`0x3b065`, `ret 0x34`), the reader writes it through the archive's name slot `+0x1c` (`0x3a8d0`), and below
version `0x3e` it is `FName(L"System")` first dword (`0x3a8de`..`0x3a8f0`, `UnName.cpp`). So the middle
between the two name arrays is a **reference followed by a name**, not a count plus two name indices -- which
is the assumption every grammar over those bytes has made, and why none of them closed. **What would settle
the middle now** is the reference slot's own encoding applied to the middle's first compact value: it is read
by the archive's `+0x18` (the reference method, measured as one compact field on the element writer by
`tools/archive-slots.py`), so a parse has to try that width where every earlier attempt tried a name index.
Numbers: `docs/NATIVE_VM.md`, *The pair at +0x4b0/+0x4b4 is a class reference and a name, and the image names
the first*.

**2026-11-13 (tenth): the gap is three to five compact values in front of sixteen zero bytes.** The ninth entry left
the array's head 19 to 21 bytes past the field table's own sum and attributed the difference to
`UStruct::Serialize`. `tools/class-record-order.py --gap-sweep` reads those bytes on all 1,626 closing classes
(`inventory/class_record_gap.csv`, `make class-record-gap-front`): the gap is 19/20/21 bytes on 732/518/232 of them,
its **last sixteen bytes are zero on 1,481 of the 1,482**, its last non-zero byte is never past index 3, and the three
to five bytes in front of that run **all parse as `FCompactIndex`** (95 distinct fronts, none overrunning). So the
arithmetic closes at `prefix_end + 42 + 3..5 + 16 = prefix_end + 61..63` and the 1-3 byte spread is the front's
width, not a mis-measured array.

Two things are still open, and they are one question. The sixteen zero bytes are exactly the width of the four dwords
`UStruct::Serialize` writes at `+0x5c`/`+0x58`/`+0x54`/script-size and are zero on every cooked class, but the body
writes them before `UState`'s 22 bytes rather than after the five dwords, so either they are that tail and the writer
order is not the stream's order here, or the tail is absent from the cooked stream as `FriendlyName`, the line and the
text position already are. And the compact run in front of them is written by no body in `0x38dc0`/`0x392b0`/
`0x394c0`/`0x3a800`.

**What would settle it.** A live `UClass` from a link, read at `+0x5c`, `+0x58`, `+0x54` and `+0x4c`: if the tail is
in the stream those members are non-zero on a class with a source line. Statically, the front's values are in the
artifact beside each class's own table sizes, so the naming test is a query: three to five bytes cannot be a count
plus elements, so the candidates are one `FName` plus one or two references, or one reference plus one `FName`.

**2026-11-28 (eleventh): the middle's tail is a two-record array anchored on the closing group, and the front
is a skeleton, not a stream.** This entry's tenth note left two questions: the meaning of the sixteen zero bytes,
and the naming test for the 3-5 compact bytes in front of them. Anchored on the group `class-tail-run.py` parses at
`last_unit + 8`, the array's head is found where its element walk ends **exactly** on that group start: **1,185 of
2,139** classes, one head on 1,120, and **0 of 2,139** for the same walk aimed two bytes past -- so the count is in
the stream and the array holds **2 records** (1,184), with reference widths `2+1` on 718. The front read as a
property block closes on the head on **0 of 1,185** (a `None` at the first byte on 865, tags that stop 43-60 bytes
short on the rest), so it is not the defaults stream twice. A per-offset census over 1,180 fronts puts the sixteen
zero bytes at offsets **45-60**, of which **47-60 are zero on every class**, and finds two eight-byte `0xff` runs
(7-14, 27-36) and a varying five-byte head (0-4). **What would settle the front** is a comparison of its first five
bytes against the five dwords `UClass::Serialize` writes at `+0x498`..`+0x4ac`: if the front is that group, its own
read order is `UState`'s 22 bytes then those 20, and the record carries no other field before the array. Numbers:
`docs/NATIVE_VM.md`, *The middle's tail is a two-record array, and the count is in front of it*;
`inventory/class_record_group_anchor.csv`.

**2026-11-28 (twelfth): the front's first five bytes are the class's own `FriendlyName`, and the sixteen zero bytes
at its end are `UClass`'s four cleared dwords.** The eleventh note's question was whether the five-byte head is the
five dwords at `+0x498`..`+0x4ac`. It is not: walking the writer's order (`UStruct::Serialize` `0x000392b0`, then
`UState::Serialize` `0x000394c0`, then `UClass::Serialize` `0x0003a800`) from the prefix's script reference gives one
compact, then an `FName` that is **the class's own export-name index on 1,185 of 1,185** anchored fronts -- a value
read from the package's export table, so a parse cannot produce it by accident -- then `+0x5c` = 0, `+0x58`/`+0x54` =
`-1`/`-1` (1,141 of the 1,156 closing rows; the other 15 carry a small pair, the shape of a source line and text
position), a script length of **0 on every row**, 8 + 8 + 2 + 4 state bytes (`+0x80` varies, `+0x88` is eight `0xff`,
`+0x94` two, `+0x90` zero), the `+0x498` flags dword, and `+0x4a0`..`+0x4ac`'s **sixteen zeros**. The walk ends
**exactly** on the array's head on **1,156 of 1,185 (97.6%)**, against **0 of 1,185** for the same walk aimed at the
head, and 893 of the 1,185 fronts hold no other closing offset at all. So the two `0xff` runs are state
(`+0x58`/`+0x54`, then `+0x88`/`+0x94`), not markers; the "3-5 compact run" the gap census measured is the flags
dword, whose high bytes are zero (55 distinct values, **every one carrying the compiler bits `0x12`**); and both
earlier attributions to `UStruct::Serialize`'s four dwords are one group early. Numbers:
`docs/NATIVE_VM.md`, *The front is the writer's field list, twice over*; `inventory/class_record_front_fields.csv`.
**What is still open** is the compact before the `FriendlyName` (1-3 bytes, null on 865 of 1,156, 290 distinct
values), the 8-byte `+0x80` field (47 values), and the 29 rows the walk does not close on.

**2026-11-28 (thirteenth): the record closes from the prefix's end, and the head-less 954's fault is the closing
run's unit, not the array.** The twelfth note left the 29 non-closing fronts and the 954 head-less as open. Walking
the writer's order from the prefix with **no tail anchor** -- the front's fields, then `FUN_0003d900`'s array at the
front's end, then `class-tail-run.py`'s group at the array's end, the group closing **exactly** on the defaults
block -- closes **1,228 of 2,204** located records, and the front's second field is the class's own export-name index
on **2,204 of 2,204** (the twelfth note measured 1,185, only the group-anchored ones). Controls: the same chain one
byte later closes 281, the group aimed two bytes past the array parses 0, and the array taken at the front's modal
61 bytes closes 792. **236 of the 954 head-less classes close**, and 234 of those carry `no-parse` from the tail:
their arrays hold **3 to 8 records** (not the anchored population's 2) and the tail's group start lies *inside* the
array, at `array_end - group_start` = 9, 18, 1, 36, 10, 27, 54, 45, 19, 30, 46, 28, 20, 40 -- the array's own
9-byte element stride, and one byte into one -- so the last-unit scan latches onto a unit the element bodies carry.
The 65 two-head classes resolve to the first head on **63**; the other two fail at the array itself, so the walk
picks neither there. **What is still open** is the 1-3 byte join on the 29 (a compact-shaped value, `035291`,
`085694`, ...), a **nonzero script length read on 62 rows** (13 to 1,715 bytes) that none of them closes, and the
array's element bound: 1..8 is the anchored grammar's own, and 16/64/256 lift the closure to 1,336/1,544/1,593 while
the one-byte-late control rises to 348/476/509 in step, so a bigger bound is not a measurement of the count. Numbers:
`docs/NATIVE_VM.md`, *The record closes from the prefix's end: front, array, group, and the fault behind the
head-less 954*; `inventory/class_record_chain.csv`.

**2026-11-28 (fourteenth): the 279 are not a parse failure -- the located block start sits inside the closing group,
and the array's count runs to 49.** The thirteenth note left the array's element bound and the 62 nonzero script
lengths open. Offering the group's own end as the block (`class-defaults.py`'s committed geometry, taken at the
array's end, with a tag stream required to open on that end) closes **188 of the 279**, moves the block by **3, 4, 5,
6, 7, 8 or 9 bytes** -- the same distances the defaults chooser measured for its 373 moved starts -- and names the
reason the located start was early: its first "tag" is a **package-level** name (`System`, `Core`, `Lighting`,
`Engine`), which no class can declare, while the group's end opens exactly one real property. **71** group ends open
an empty stream (no witness, left open) and **20** rows have no group at the array's end. The count bound is measured
at **9 to 49** rather than bounded: **466** rows hold more than 8 records and on **372** of them the group ends
exactly on the located start and begins exactly at the array's end; the bound is now 512 and closures go **1,228 ->
1,600 + 243**, with the one-byte-late control **281 -> 509** (which is why the join, not the bound, is the evidence).
The fourth front field is **not** a script length: of the 62 rows that read nonzero, 8 ship `TextBuffer` bytes and the
field equals that size on none. **What is still open** is the 71 empty group ends, the 20 rows with no group, the 175
whose array now overruns the block, the 1-3 byte join on the 29, and those 62 fronts -- which are the function-rich
base classes, where the field is a count of something the record does not name yet. Numbers: `docs/NATIVE_VM.md`,
*The closing group is real on the 279, and the located block start sits inside it*; `inventory/class_record_chain.csv`.

**Corrected the same day: this entry's populations were one run behind its own artifact.** The CSV committed with it
carried **346** straddled rows (243 closing on a one-tag stream, 103 on an empty one) and **27** with no group, not
279 / 259 / 188 / 71 / 20; the commit message carried 346 and 243. The fifteenth entry below re-derives them.

**2026-11-28 (fifteenth): the block is sometimes the stream's only byte, and the residues are located-start
populations.** The 71 empty group ends are not empty in the sense the fourteenth entry meant: on all **103** the byte
at the group's end is **`00`**, that byte is the defaults stream's `None`, and the payload ends immediately after it
-- so the block is **one byte and empty**, and the reader's `>= 1`-tag floor was the only thing refusing it. The
chain now closes **1,600 + 243 + 103 = 1,946 of 2,204 (88.3%)**, the block's `length` and the **0** bytes after it are
recorded per row (`witness_len`, `block_tail`; 0 on all 346), and the defaults census agrees: **102 of the 103** read
`defaults = 0` and **64** of them are rows of `inventory/class_defaults_silent.csv`'s 196 zero-fraction starts. The
**27** without a committed group are a located-start population -- **11** end exactly on the located start, a
zero-length group the candidate filter's `e > block` cannot represent at all, and their stream there opens on
`System`/`Core`/`SGenericType`, the same end-witness names. The **29** 1-3 byte joins are the **head's**, not a field
the walk skipped: the head parses as an array on **29 of 29** (count 2 on 28) while the walk's own end answers 3-161
or refuses, so the join is a 1-3 byte **front field the grammar does not read**, its last byte always `>= 0x40`
(`035291`, `085694`, `0644`, `0976`, `1043`, `4f`, `40`) and not one compact forward from its first byte -- naming it
is the next read. **What is still open**: that field, the 175 array overruns, the 27 (zero-length and 3-byte groups),
and the 62 nonzero fourth fields. Numbers: `docs/NATIVE_VM.md`, *The closing group is real on the 373, and the block it
opens is sometimes the stream's only byte*; `inventory/class_record_chain.csv` (`witness_len`, `block_tail`,
`block_first_pkg`, `head_count`, `array_block_gap`).

**2026-11-28 (eighteenth): the array's count is its payload's capacity, and the last eleven stores were behind it.**
The chain's count bound had been a sample of the anchored rows (8, then 512) and the seven rows it refused are the
build's **largest** classes -- `Engine.PlayerController` holds **1,454** elements, `StargateGame.BotEnemy` 1,259,
`BotSG` 618, `Engine.GameInfo` 610, `StoryModeGame` 585, `SGMenuInteraction` 578, `StargatePlayer` 578,
`UDebugBlueLookAndFeel` 564, `UWindowWin95LookAndFeel` 514 -- and every one walks to a group that ends exactly on the
located block with the stride identity intact. The bound is now the payload's own arithmetic: an element is a compact
reference at its narrowest (one byte) plus eight bytes of body, so a count that cannot fit in the bytes behind it is
refused on structure, and the corpus's closest row keeps one element of slack. That closes all nine, and it also
carries the stores: **62 of 62** rows with a script field now locate their store (0.777 to 0.857 of the field, median
0.837, every one shorter, class flags carrying `0x12` on all 62), because the array at a tail-witnessed head could not
be walked while the count was over the constant. `Engine.PlayerController` is not an exception to the store rule --
its 13,012-byte middle is that record array, and its store is 310 of its 399 field. The chain goes
**2,178 -> 2,196 of 2,204 (99.6%)**: 1,660 on the located block, 294 on the group's own end, 242 on an empty block.
**What is still open** is eight rows with no script field, and their cause is a count rather than a grammar: six end
their array at a group whose reference is 3, 7, 132 or 384 (384 on three Engine parser classes, a value only the
export table can hold) and two have a located start that opens on the package name `Core`, i.e. the defaults
chooser's start is a name-table parse there. **What would settle them** is that chooser's own instrument -- a tag
walk from the array's end that decides whether the four fields are being read at the right offset -- and, for the
stored encoding itself, the walker at `0x398e0` driven with an archive in load mode. Depth: `docs/NATIVE_VM.md`,
*The array's count is its payload's capacity, and the last eleven stores were behind it*;
`inventory/class_record_chain.csv` (`count`, `count_slack`, `store_head`, `store_hits`, `script_store`).

**2026-11-28 (seventeenth): the 62 nonzero fourth fields are stores, and the store ends where the front's own tail
is.** The 62 rows whose fourth front field read 14 to 1,652 bytes were the largest refusal on the class-record chain,
and the field is not a byte count of what the record stores: on the 51 rows where the store's end can be located the
record holds **0.786 to 0.857 of it** (median 0.837), and every one of the 51 is shorter than its field. The end is
found by the front's own 42-byte tail -- `+0x80`, eight `0xff`, two `0xff`, four zeros, the class flags carrying
`0x12`, sixteen zeros -- followed by an array that closes on the located block: exactly one such place exists in each
of the 51 payloads, and **0** anywhere else in the same payloads, so the joint is the anchor rather than a fit.
`UStruct::Serialize` (`0x392b0`) says why: the loading branch empties the script array and preallocates
`size + 3*size/8 + 4` bytes **before** the token walk, i.e. the stored stream is expanded into a buffer larger than
the field. The chain goes **2,127 -> 2,178 of 2,204 (98.8%)**; the 11 refusals are named in the artifact.
**What would settle the encoding** is the walker at `0x398e0` driven with an archive in load mode (it reads the stored
tokens and writes the expanded ones, so one decompiled iteration names the encoding), or the `'G'` marker's role on a
script that already ends with it. Depth: `docs/NATIVE_VM.md`, *The 62 rows that carry a script*.

**2026-11-28 (sixteenth): the overruns were the located start inside the record, and the chain closes 2,127 of
2,204.** The fifteenth note left the 175 array overruns, the 27 no-group rows, the 1-3 byte join and the 62 nonzero
fourth fields open. The overruns were an artefact of the bound: the element walk was given the located block as its
stop, so a start that sits *inside* the record cut it off. Walked to the payload instead, the array ends, the group
follows, and its own end opens a block on **164 of the 175** -- **125** of those on the stream's `None` that ends the
payload, `block_tail` 0 on all 164 -- against **0 of 172** for the same forward read aimed two bytes later. The same
forward read (a group that begins a byte or two *before* the array's end is in `group_intervals` under a start the
`q == array_end` join will not accept, `UWindow.UWindowList`'s `(1221, 1229)`) closes **17 of the 27** no-group rows.
The chain closes **1,600 + 290 + 237 = 2,127 of 2,204 (96.5%)**. The 1-3 byte join is not a field: the 29 rows close
from the **front's own end** on **24**, so the anchored head is a second head fitted one to three bytes late, not a
byte run between the front and the array. And the fourth front field is a length -- the null (`nolen_chain`, the same
record with the field read as absent) closes **0** of the 62 and turns 15 `count 0` refusals into 37, so those records
break at the array's own head. **What is still open**: the 15 `count 0` and 18 reference-outside arrays where the 62
fronts stop, the 2 whose unbound walk refuses, the 6 whose forward group's reference the import table cannot hold
(0, +3, +7, +132, +384), and the 8 payloads whose array count latches early (41 to 5,348 bytes short of the located
start). Numbers: `docs/NATIVE_VM.md`, *The located start inside the array: the record closes from the array's own
end*; `inventory/class_record_chain.csv` (`array_past_block`, `past_group_len`, `past_group_ref`, `ctl_fwd`,
`fwd_group`, `nolen_chain`).

**2026-11-28 (nineteenth): the eight rows were one field read in one half, and the field is the class's
`ClassWithin`.** The eighteenth note named the residue as six groups whose reference was 3, 7, 132 or 384 and two
located starts that open on the package name `Core`. The reference is one object index in the archive's encoding,
written negative for an import and **positive and 1-based for an object the package exports itself**, so
`committed_group`'s `ref < 0` test was reading half of the field. Read at the array's end -- the one position the
walk knows without the field -- the export half is there on **15 of 2,204** located classes, and every one names a
`Class` export; the class's own shipped header agrees on **15 of 15** (eleven declare a `within` and it is that
class -- `CheatManager`, `PlayerInput`, `AdminBase`, `Admin`, `XBoxPlayerInput` -> `PlayerController`;
`AIMsgManager` -> `Controller`; `StreamTag` -> `Stream`; the four playlist parsers -> `StreamPlaylistManager` -- and
the four `Core` classes that declare none name `Object`), which names the field as `ClassWithin`. The six refused
rows close (five on an empty block, one on the group's end); the two `Core` rows are the same field read one
position early -- their array's end *is* the located start, so the located start is the group's first byte and the
group past it ends on the empty block. The chain closes **2,204 of 2,204** with **0** rows outside those eight
changed, and the three controls are identical before and after (one byte later 524, the group aimed two bytes past
the array 0, the array at the modal front 805). The chooser's guard keeps the import half deliberately: the two-half
test is a witness at a known position, not a filter over a scan, and on `Engine.XBoxPlayerInput` the widened scan's
intervals `121..127` and `122..127` swallow that class's own published start at 123. **What was still open** was the wire encoding of the stored
script tokens; the twentieth note settles it -- `0x398e0` reads and writes both forms, and the field is the
widening on 62 of 62. Numbers: `docs/NATIVE_VM.md`, *The group's reference is written in whichever half of the field names the
class*; `inventory/class_record_chain.csv` (`group_ref`, `group_ref_kind`, `group_object`).


**2026-11-28 (twenty-first): the chooser and the record are one witness on 1,955 starts, and four classes moved onto
the record's own group end.** The twentieth note closed the script stream, so the record's field set was complete; what
was left of the thread was the chooser's side of the join, and the record is now the instrument for it.
`tools/class-defaults-chain-join.py` (`inventory/class_defaults_chain_join.csv`, 2,204 rows, no dump) joins the
published `block_start` to the chain's `group_end`: the two walks share no grammar, so an agreement is a second
witness. **1,955 of the 1,960 starts published on record-closed classes are exactly the group end** (0 one byte
before, 0 one after, 0 two after -- the group end is not a target a scan lands on), **244 publish nothing** where the
group's end is the defaults stream's `None` alone (the class ships no defaults: the withheld ledger's question
answered), and **5 disagree**, each an early start on an empty-block record -- exactly the ledger's
`type-contradiction` five (`Engine.ArmorPickup` by 166, `IpDrv.ClientBeaconReceiver` 17, `IpDrv.MasterServerClient`
14, `GamePlay.SP_Timer` and `StargateMenus.MultiplayerMapFileList` 8). The record's end opens a one-tag block on 291
rows and two or more tags on 4 (`GUI.MenuItemOverlay`, the two `StargateMenus` menu pages, `SelectTeamPage`).

The chooser's own rule moved four classes onto that end. Its end-witness pass read `outermost(parses)`, and on three
classes the *outer* committed parse is the invented one over the writer's group (`ZatGun_Weak` `82..92` over
`87..96`; `ZatGun_JaffaCaptain`, `HighlightStaticMeshActor` likewise), so the group's end never reached the candidate
set and the start was a parse of the record's own bytes (75, 93, 78). `Engine.PlaylistParserBase` adds the export half
(reference 384, positive and inside `Engine`'s export table, refused by `committed_group` at scan scale). Both changes
are gated on the **end** witness -- the parse's end opens a block the class declares that tiles the payload -- so the
refusal set still keeps the import half (on `Engine.XBoxPlayerInput` the export half's intervals `121..127` and
`122..127` swallow the real start at 123). Result: 75/93/78/108 -> 96/96/96/127, four one-tag blocks (`AmmoName`
twice, `bStatic`, `SpecialChars`), 0 lost, 0 gained, `fully_declared` unchanged at 1,664; the renderer goes 1,982 ->
**1,986** blocks (1,981 clean), the withheld ledger 342 -> 338 rows, `single-declared` 313 -> **317**, `empty-block`
334 -> **331**. **What is still open** is the 4 zero-fraction starts that are not empty-block rows, and whether a
one-tag block is complete for its class (no byte test decides it; the floor keeps withholding the verdict). Numbers:
`docs/CLASS_DEFAULTS.md`, *The record's group end is the chooser's second witness on 1,955 starts* and
`docs/NATIVE_VM.md`, the section of the same name; `inventory/class_defaults_chain_join.csv`,
`inventory/class_defaults_per_class.csv`, `inventory/class_defaults_emit_classes.csv`.

**2026-11-28 (twentieth): the stored encoding is the executed stream with its references compact, and the field is
that widening on 62 of 62.** The nineteenth note left the wire encoding of the stored script tokens open, with the
walker at `0x398e0` as the instrument. The two bodies were already on disk: `UStruct::Serialize` (`0x392b0`) keeps
the script at `+0x48`/`+0x4c`/`+0x50`, writes the length and then walks the stream one token at a time through the
struct's vtable slot `+0xa0` -- `FFrame::Step` (`0x398e0`) -- whose dispatcher writes each token's bytes back through
the archive and, for the operand kinds that are pointers in memory, through the archive's reference slot `+0x18` or
its name slot `+0x1c` (one compact index) while advancing the in-memory cursor by four. Saving appends `0x47`
(`EndOfScript`) when the last byte is not already one and counts it; loading empties the array, sets `Num` to the
field and reserves `Num * 11/8 + 4` before the walk. So nothing is compressed: the stored stream is the executed
stream with a four-byte slot standing where one compact index sits. Measured (`tools/class-script-expand.py`,
`inventory/class_script_expand.csv`): walking the stored stream with `inventory/opcode_table.csv` and adding
`4 - width` per compact operand equals the front's fourth field on **62 of 62** rows -- stored 12 to 1,374 bytes
against a field of 14 to 1,652, **371** compact operands (97 one byte, 274 two), `0x47` the last stored byte on
**62 of 62**, and the loader's reserve exceeds the widening on all 62 (6 bytes at its tightest, 345 at its widest).
No row carries a three-, four- or five-byte operand, so the widening's upper end rests on `FCompactIndex`'s own
encoding rather than on this corpus. **This closes U17's last count**: the record's field set, its widths, its
defaults block and now its script stream are all accounted for by the writers. Numbers: `docs/NATIVE_VM.md`, *The
stored script is the executed script, with its references compact*; `inventory/class_script_expand.csv`.


**2026-11-29 (twenty-first): the mask indexes a 58-entry map the payload does not carry, and the short fronts'
residue is a field.** The 22-byte state header's only per-class field is `ProbeMask`, and no row of the 1,185
anchored fronts carries a bit above 57 -- so the map it indexes holds at most 58 entries, while the same classes own
0 to 19 `Function` declarations and inherit 214 to 1,021, which makes the index space neither list. (The previous
entry's 2,541 "bits at or beyond the class's own `Function` exports" is a statement about how empty the own list is,
not about inheritance.) Resolving every set bit against the four index spaces the packages carry
(`tools/class-record-front.py`; `inventory/class_record_front_fields.csv`'s `chain_len`, `probe_bit_max`,
`probe_names`, `probe_own_names`) leaves the ancestor chain as the only one that behaves like a map: 31 of 31 mask
values that occur twice or more resolve to a single name-set under it, against 26 of 31 (mean 1.45 name-sets) for the
class's own declarations and 2.26 for the chain sorted by name. That consistency is circular -- the value is
inherited, so every carrier shares the prefix its bits fall in, and any inherited-prefix-first order reproduces it --
and `UState::FuncMap` arrives at version 160 while this build is 130, so the compiler's table is not serialized.
**What would settle a bit** is the code that reads the eight bytes at `+0x80` (`UState::Serialize` is `0x394c0`; a
reader takes the index from the map it tests, so its operand names the table), or a version-130 licensee-4 compiler
that emits the mask.
The 25 short fronts' 1-3 byte residue is decided the other way, by arithmetic rather than by another guess. Read as
the record array's own head (a compact count then at least nine bytes per element) it ends **12 to 678 bytes past**
the group's start on 21 of the 25 rows, and its own compact run ends exactly **one byte past** the anchor's head on
**25 of 25** (against 0 of 25 for the equal-length window one window earlier), so the boundary sits inside a value
that begins in the residue and the field list is one byte short there rather than the head being late. **What would
settle what the bytes are**: which of the record's variable-width values is 1-3 bytes wider on those 25 classes. The
`UClass::Serialize` listing rules its own body out -- `UState`'s 22 bytes at `0x3a822`, the four dwords at
`+0x4a0`..`+0x4ac` through `0x370e0` (`0x3a874`-`0x3a88f`), then the array at `+0x4d0` with its count at `+0x4dc`
(`0x3a897`-`0x3a8a6`), nothing between them -- so the candidates are the `Children` compact, the `FriendlyName` and
the script field, each read from the archive's own writers (`0x394c0`, `0x392b0`). Numbers:
`docs/NATIVE_VM.md`, *The 22 bytes are `UState`'s header, and `ClassFlags`'s bits are the declaration's*.

**2026-11-29 (twenty-second): the residue is not in a variable-width value, and the mask's reader names no bit.**
Two of the questions above were answered against ground truths rather than against another grammar. (1) The front
carries `ClassFlags`, `0x12`-stamped on every class of the build (`FUN_0003af60` `or`s both compiler bits at
registration), so a field read one to three bytes wider *before* the flags loses the stamp: on the 25 short rows the
stamp holds on **25 of 25** and the `FriendlyName` is the class's export index on **25 of 25**, which refutes
`Children`, `FriendlyName` and the script as the wider value and puts the residue after `+0x4ac`.
(2) `tools/state-mask-readers.py` decodes every operand at `+0x80`..`+0x97` in the image: 5,006 sites, 50 functions
naming all four mask dwords, exactly one combining them -- `FUN_00048e90` computes
`(Old->ProbeMask | New->ProbeMask) & New->IgnoreMask` as two dword halves and stores the pair at `+0x20`/`+0x24` --
and **no dword or qword immediate test of either mask anywhere**, so no reader names a bit and the index space stays
the compiler's. **What would settle a bit now** is the population instrument: for each of the 58 positions, the
classes where a child's mask sets a bit its parent's does not, against those classes' own `Function` declarations in
that ancestor chain -- the bit is named if one declaration kind separates the population. **What would settle the
residue** is the array writer's own head: `0x3d160` reserves `count*4` through archive slot `+0x14` (`0x3d177`) and
writes elements through `+0x1c`, where the anchor reads a one-byte compact count, so the head has to be re-derived
from that writer rather than from the group walk. Numbers: `inventory/state_mask_readers.csv`,
`inventory/class_record_front_fields.csv` (`flags_stamp`), `docs/NATIVE_VM.md` *The residue is not in a
variable-width value, and not before the flags* and *The code combines the two masks and names no bit*.

**2026-11-29 (twenty-third): the residue is the array's count and first reference, and one bit of fourteen has a
declaration.** Both questions the previous entry left are answered from the writer and from the population. (1) The
record array's count goes through the archive's index codec (`FUN_000637e0`, called from `FUN_0003d900` and
`TArray_FName_Serialize`), so it is one byte below 64 and two above; the reservation is `Num*0xc` at `0x3d91e` (`0x3d177`'s `count*4` is
`TArray_FName_Serialize`'s other array). A
reference is one to three bytes (max 2 on 1,008 of 1,181 fronts, 3 on 111), so an element is **9 to 13** bytes and
the "at least nine" bound that refuted this head was a lower bound. Walked from the field list's own end, the array
plus the closing group lands exactly on the block start on **998 of 1,185** rows and on **14 of the 25** short ones;
the anchor's head sits inside the count or the first reference on **24 of 25** of those (the four one-byte residues
are the four counts that need two bytes: 143, 145, 161, 128), and on seven more the array ends *at* the located
block start, so the group is what is missing there. `UWindowPulldownMenuItem`'s 98-byte residue stays open.
(2) The mask's population instrument
(`tools/state-mask-population.py`, `inventory/state_mask_population.csv`) finds 14 bits with a newly-setting
population, four of them carried by every such class, three of those one family (bits 18/32/35 = the `State`
`AssociatedTouch` on six physics volumes) and one a position of its own (**bit 46 = `IsLinkedToActor`**, 4 of 4 new,
11 of 760 other). No bit's population is covered by one declaration otherwise: bit 6 `Trigger` 9 of 15, bit 8
`PlayerSpeech` 10 of 17, bit 57 `PostBeginPlay` 6 of 23, and the `own` space names **0 of 13**. **What would settle
a bit completely** is the label table a `State` carries (the version-130 build has no `FuncMap`), or a compiler of
this version that emits the mask. Numbers: `docs/NATIVE_VM.md`, *The residue is the array's count and its first
reference, and the anchor is what is late* and *Every mask position has a population, and one of fourteen has a
declaration of its own*.

**2026-11-29 (twenty-fourth): the closing group starts at the array's end, and the last residue was the array.**
Both items the previous entry left open close here. (1) Anchored at the array's end, `walk_group` (the four fields
with no required end) parses a group on **1,181 of 1,181** walkable fronts, with a negative reference inside the
import table on **1,177**, and on **998** the group ends exactly on the located block start -- the same 998 the
anchored parse counted, so the two readings agree where both can speak and the free walk states the other 183. The
51 rows whose array ends *at* the located start are the locator sitting on the group: it starts there and ends on
the payload's terminator on 38, so nothing is missing on them; the three outliers (`HerdAnimal` by 137,
`UWindowPulldownMenuItem` by 12, `LinkedGateEventHorizon` by 1) are locator starts *inside* the array. The null moves
the anchor and not the grammar: one byte later 177, one byte earlier 1, +2..+9 0-1. (2) `UWindowPulldownMenuItem`'s
98-byte residue is the record array's own first 98 bytes -- count 18, nine-byte elements whose references name
classes 15 = itself, 2 = `UWindowList` and 26 = `UWindowPulldownMenu` sixteen times -- and the group at `+229`
(eight bytes, reference -9) ends at `+236`, one byte before the payload's end. The front there was never short: the
field list ends where the writer's array begins, and both the locator's start and the anchor's head are inside it.
**What U17 still holds open** is the label table that would name a mask bit (`FuncMap` arrives at version 160 and
this build is 130), which is the mask thread's next instrument and no longer this one's. Numbers:
`docs/NATIVE_VM.md`, *The closing group starts at the array's end on 1,181 of 1,181* and *`UWindowPulldownMenuItem`'s
98-byte residue is the array's own first 98 bytes*; `inventory/class_record_front_fields.csv` (71 columns).

**2026-11-29 (twenty-fifth): the `ignores` clause is the label table, and it names ten positions.** The question the
previous three entries held open -- what the eight bytes at `+0x80`/`+0x88` are indexed by -- is answered without
`FuncMap`: a state may write `ignores Trigger, Timer;`, and the compiler clears exactly those positions, so the shipped
text's **230** clauses are labelled examples. `tools/state-mask-labels.py` joins each clause to its record through
`inventory/state_code.csv` and `inventory/class_record_front_fields.csv` and solves the table by strict implication --
every row that clears a bit has to name its label, the sets are pruned and the pass repeated to a fixed point. **208**
of the clauses are state-level and all 208 join a state record; the other 22 are a default-state clause on a bot or
pawn class (`BotBase`, `JaffaBotHeavy`, `StargatePawn`, ...) whose record the front walk never reaches, so they neither
confirm nor refute anything *(corrected by the twenty-sixth entry: they are capital-`State` blocks the reader missed,
and every clause in the tree joins a record)*. The text ships some classes twice, so the 208 join to **104 distinct (class, state,
name-set, mask) rows over 30 classes in 7 packages** -- deduplicated within a class, never across classes. Ten
positions are named: **6 `Trigger`, 7 `UnTrigger`, 8 `Timer`, 12 `PhysicsVolumeChange`, 15 `Bump`, 40 `SeePlayer`,
41 `EnemyNotVisible`, 42 `HearNoise`, 48 `NotifyBump`, 53 `NotifyHitWall`**, with carriers from 3 rows to **69**
(`HearNoise`, 14 classes, 4 packages); the 26 rows that clear 41 never name `SeePlayer`, which is what makes the rule
a filter rather than a guess. Four name-sets never separate and are published as groups, not assigned: 9/10
`{HitWall, Falling}` (15 rows), 30 (two rows, four names), 49/51 `{NotifyHeadVolumeChange, NotifyPhysicsVolumeChange}`
(27) and 52 `{NotifyHeadVolumeChange, NotifyLanded, NotifyPhysicsVolumeChange}` (13). The other mask confirms one
independently -- the same rule over `ProbeMask` against the functions a state declares names **bit 7 = `UnTrigger`** on
14 rows over 9 classes in 4 packages, plus 15 `Bump` and 37 `PlayerTick` -- and 75 of the 104 rows are explained
exactly while **28 of the 45** names the clauses use carry no position.
**What would name the rest** is a state that ignores one member of a co-ignored pair (none ships) or the compiler's own
table (`FuncMap`, version 160). **What U17 holds open now** is those 28 names and the positions no clause's carrier
reaches; the mask's bytes themselves are fully accounted for. Numbers: `inventory/state_mask_labels.csv`,
`docs/NATIVE_VM.md`, *The `ignores` clause is the mask's label table*.

**2026-11-29 (twenty-sixth): the "default-state" residue was a spelling, and three positions came out of it.** The
twenty-fifth entry's 22 orphaned clauses were never class-level. `tools/state-mask-labels.py`'s span reader matched only
the lowercase `state`, and eleven classes -- `Bird`, `Pawn`, `UnrealPawn`, `TransientAmbientPawn`, `BotBase`,
`BotEnemy`, `BotLite`, `BotRep`, `Controller`, `KeyPickup`, `Pickup` -- spell the keyword **`State`** in 16
clause-carrying blocks (112 of the tree's 1,108 blocks). Their bodies landed at the class's top level, where the clause
joined only a class-level record whose `IgnoreMask` is all ones. Folded (`(?i:state)`, with a lookahead so `stateTime`
is not a state), **every one of the 242 clauses is state-level and joins a state record, and 0 classes declare
`ignores` outside a block**: the join moves from 104 rows over 30 classes to **121 over 36**, 75 rows explained exactly
to **87**, and 45 names on a row to **49**. Three positions are the difference: `HitWall` and `Falling` separate (bits
**9** and **10**) on one carrier -- `UnrealPawn.FeigningDeath` clears 9 and 15 and its clause names `Bump`, `HitWall`
and not `Falling` -- `Touch` is named at **13** on three rows over two classes in two packages (`KeyPickup.Sleeping`,
`Pickup.Sleeping`, `Pickup.WaitingForMatch`, each clause naming it alone), and the probe side gains the same bodies'
declarations (bit 11 `{BeginState}` 5/5/3 -> 11/11/5, bit 18 3/3/2 -> 7/7/4). The 28 names that carry no position are
now rows of the artifact, split by cause: **19** have a candidate position another name already holds (their carriers
are a subset of the coarser name's) and **9** share no cleared bit at all. **What U17 holds open** is unchanged in
kind -- a state that ignores one member of a co-ignored pair (none ships) or `FuncMap` (version 160). The position
space is now partitioned in the artifact: **13 named, 7 held by a group, 44 that no clause's carrier reaches**, and the
declaration-side population (`inventory/state_mask_population.csv`, read by `--cross`) agrees on three of the four
positions it can see. The switch reader `tools/text-switches.py` has the same case blind spot on 108 blocks and is the
switch thread's fix. Numbers: `inventory/state_mask_labels.csv` (63 rows), `docs/NATIVE_VM.md`, *The `ignores` clause
is the mask's label table*.


## U18. What a `delegate` property's default value is — closed: it is `{object, name}`, and three of the 42 were a locator offset

**Observed.** Three class-level values do not render, and they are one property in three classes:
`__OnXControllerEvent__Delegate` (declared `delegate<OnXControllerEvent>`), the first property of its block in
`GUI.MenuItemOverlay`, `StargateMenus.ExtrasPage` and `StargateMenus.CreditsPage`. Each slot is a whole block's worth
of evidence rather than a per-class one: the blocks continue cleanly after the tag and end on the payload's last
byte (trailer 0), so the tag's extent is the format's.

**Measured** (`tools/defaults-residue.py`, `make defaults-residue`, `inventory/defaults_residue.csv`):

| class | type byte | decoded type | size | first index | tiles as indices |
|---|---|---|---:|---:|---|
| `GUI.MenuItemOverlay` | `0x50` | type 0 `Invalid`, size class 5 | 110 | 6 | 97 indices over 110 bytes |
| `StargateMenus.ExtrasPage` | `0xbf` | type 15 `FixedArray`, index flag | 12 | 3 | 10 indices over 12 bytes |
| `StargateMenus.CreditsPage` | `0xbf` | type 15 `FixedArray`, index flag | 12 | 3 | 10 indices over 12 bytes |

**Why it is not rendered.** The tag map this reader uses (UELib's, 0-15: `Invalid` ... `FixedArray`) has no
delegate type, so a delegate's default is not described by the tag grammar. The renderer therefore typed these three
by their nibble -- `String` in most classes, `Invalid` in one, `FixedArray` in two -- and read the bytes as text,
which they are not.

**Measured -- a delegate default is `{object, function}`** (`tools/delegate-defaults.py`, `make delegate-defaults`,
`inventory/delegate_defaults.csv`): 42 class-level delegate values across the 18 packages, and **39 of them tile
exactly as two UE1/UE2 compact indices** (bit 7 the sign, bit 6 "one more byte"):

| index | reading |
|---|---|
| first | a signed **object reference** -- negative indexes the import table, positive the export table, 0 is `Class` |
| second | the **FName index** of the bound function |

All 39 resolve the object to **the class's own export** and the name to **a function that the class or one of its
ancestors declares**, so the shipped default for a delegate is "this class handles it itself": `GUILabelButton` binds
`InternalOnKeyEvent` and `InternalOnXControllerEvent`, `MainMenu` binds `MapKeyEvent`, `SGPageBase` binds
`MyKeyEvent`. The value's **width is the object index's width** -- one byte for export 2 (`SGPageBase`,
`RightLockingPanel`), two for export 107 and up -- which is why the same property is 2 bytes in one class and 3 in
another, under two different tag bytes (`0x17` and `0x57`: same type nibble 7, different size class). Nothing in the
value is delegate-specific beyond that pair: no table, no arity, no state reference.

**The three above are not delegate values of that shape, and the tag offset is only the first one's problem.**
Their first two indices resolve to no declared function, and their widths are outside the band a decoded value
occupies: every one of the 39 is 2, 3 or 4 bytes (the object index's width plus the name's), while these are 110 and
12. `tools/defaults-blockstart.py` (`make defaults-blockstart`, `inventory/delegate_blockstart.csv`) then measured
what the shape could not:

* `GUI.MenuItemOverlay`'s 110 bytes tile as **twelve whole streamed record units** plus two spare bytes -- U17's
  unit, a compact object reference plus two dwords, nine bytes at width 1, which no decoded value is long enough to
  hold even once. The block re-read **ten record units** (90 bytes) later opens on the same property name, carries
  the same tag byte, and reads the same 110 bytes again, so the tag is inside the record array at both starts and no
  start within 160 bytes yields a pair. This row is a **locator** result: the class's delegate default is not
  recoverable by re-locating its block.
* `StargateMenus.ExtrasPage` and `CreditsPage` are a genuine tag: their one-byte-later start names nothing, so 83 is
  the only start whose tags name declared properties. Their 12 bytes are one record unit plus three spare, so the
  record test does not apply, and the two classes differ in exactly one of the twelve.

**What would settle the two menu pages.** Not another start within the block: the tag's extent is pinned by the
property after it (`TitleString`) and by the payload's last byte. What settles it is the reader of the *value* for
this property class -- `UDelegateProperty`'s own serialiser rather than the slot-11 body inherited from the common
base -- or a second package from the same build that ships the same property with a value short enough to be read
directly.

**The writer route is closed at slot 11.** `DelegateProperty`'s class table is `0x004e16a8`
(`inventory/class_constructors.csv`) and its slot 11 is `0x00077f70` -- **byte-identical in shape** to
`StructProperty`'s slot 11 at `0x00079660`: `push [esp+0xc]`, `call 0x77630`, `add esi,0x6c`, `push esi`,
`call [eax+0x18]`, `ret 4`. Two different property classes cannot share a per-class value serialiser, so that slot is
inherited from a common base and is not the delegate reader; the payload measurement above is what answers this, not
another vtable round.

**2026-11-13 (tenth): the tiling test is calibrated, and it does not place the tag.** The entry above rested on
`GUI.MenuItemOverlay`'s 110 bytes tiling as twelve streamed record units. `tools/defaults-blockstart.py --census`
(`make defaults-blockstart-census`, `inventory/defaults_blockstart_census.csv`) asks that question of every block the
locator settles -- **2,209** classes, 16,788 properties -- and the answer is a base rate: **159 of the 181** blocks
whose first value is at least two units wide tile at their own start (87.8%), and the same grammar started 1-4 bytes
into the same region tiles **151/149/147/153 of 181** (82-85%). This class's value tiles as 12 units at its own start
and **12, 12, 12, 12** at the four controls, so the count is a property of the bytes, not of the position. The
alt-start half of that entry is base-rate-common too: **154 of 159** tiling blocks have a later clean start. What
survives is the re-read -- same property name, same tag byte, same 110-byte value 90 bytes on, 11 properties against
20 -- together with the width argument, so the row stays a locator result and the two menu pages stay open. **What
would settle whether any block start in the corpus sits inside the record array** is the array's own head rather than
a tiled value: the count and the `+0x4d0` member from `UClass::Serialize` (`docs/NATIVE_VM.md`) checked against the
located start, a bound the tiling test does not have. Numbers: `docs/CLASS_DEFAULTS.md`, *The record-unit test has an
88% base rate, so it does not locate a block start*.


**2026-11-13 (eleventh): the array's element keeps two raw dwords, so the 20-byte residue is not an element width.**
The route the tenth entry left -- read the writer for the element's widths -- is closed, and it corrects the
reason that entry gave. `FUN_0003d900` passes **three** fields per element to the archive's `+0x18` slot
(`element+0`, `+4`, `+8`, pushed at `0x3d9a3`-`0x3d9b0`), so a three-compact-field element was a live hypothesis.
`tools/class-record-element-fields.py` (`make class-record-element-fields`,
`inventory/class_record_element_fields.csv`) ran it on the 395 classes the shipped walk read at `k=2`: 364 complete,
**0** land on the block start, 363 stop short of the one-reference walk (past it: 1), the span between the two walks
is **17 bytes on 293** of them (18 on 21, 16 on 9) rather than six bytes per element, and the three-field element
reads a median **3.00** bytes against the shipped model's 9. The second and third dwords are raw, the 9-byte element
stands, and what the array's tail leaves in front of the block start -- 20 bytes past the two name arrays, 27 bare --
is still neither the writer's fields nor an element width. **What would settle what U18 asks now** is that residue
read against `UStruct::Serialize`'s own tail (`0x000392b0`), which is where the prefix came from, rather than another
element grammar.

**2026-11-13 (twelfth, corrected the same day): the array's head sits after the sixteen zero bytes, and there
its end is the block start.** The tenth entry left the array's head as the test the tiling census could not be -- the
count checked against the located start, a bound a tiled value cannot give. The first attempt read it at
`prefix_end + 42` and credited 297 heads with a uniform 20-byte margin; that margin was the front. The page's gap
census had already measured the array 19-21 bytes later, after sixteen zero bytes and a 3-5 byte compact front, and
`tools/class-record-bound.py --position` now joins the two readings: the compact value at `prefix + 42 + gap_len`
equals the census's `arr_count` on **1,626 of 1,626** classes, while the value at `+42` is a front value (and equals
the census's first front value on all 234 credited rows that have a census row -- the numbers coincided because `2` is
the commonest small value in both). Read after the zero run, the same credit test admits **4** classes, and on all four
the record ends exactly on the block start: `Engine.PlayerInput` (count 15, ends 217 = block), `Engine.AIMsgManager`
(204, 1,912 = block), `Engine.AdminBase` (69, 724 = block), `Engine.XBoxPlayerInput` (5, 123 = block). **This settles
what the entry asked, in the stronger form** -- where the head can be credited the record's end *is* the block start,
so no located start sits inside the array and there is no residue between them -- and it corrects the first attempt's
claim that a 20-byte gap sat between the two. What it does not explain is unchanged: the two menu pages'
12-byte values, for which the routes remain `UDelegateProperty`'s own value serialiser (not the slot-11 body inherited
from the common base) or a second package from the same build that ships the property with a value short enough to read
directly. Independent of all of it: **32** located rows leave fewer than 42 bytes between prefix and block, which
`UClass::Serialize`'s unconditional fields forbid, so those locator rows are wrong whatever the array's position is.
**2026-11-13 (thirteenth): the 32 starts the record forbids are all at their payload's end, and 24 of them are empty
blocks.** The twelfth entry left **32** located rows that put the defaults block closer to the prefix than
`UClass::Serialize`'s unconditional 42 bytes allow, and called those rows wrong without locating anything better.
`tools/class-record-room.py` makes the locator cheap: a block is a run of tagged properties, so every offset where one
parses and ends at the payload's end is a candidate (`class-defaults.py`'s own `candidates()`, which also bounds the
trailer at 64 bytes), and the record's room bounds the candidate from below. The candidates are not scarce -- **8 to 14
per payload**, median 9 -- so only a tag that names a property the class declares counts, and the 32 declare 5 to 586
names. That leaves **8** re-located and **24** with no declared tag anywhere in the payload:

| verdict | rows | start | room | trailer |
|---|---:|---|---:|---:|
| `Engine.SubAction*` (4) | 4 | 97 | 91 | 0 |
| `KBSJoint`, `HaakenMK2Weapon_Bot`, `P90Torch`, `AttachedDeathGliderTurretController` | 4 | 69/68/68/75 | 63/63/63/70 | 21/24/25/14 |
| empty block at the payload's last byte | 24 | payload - 1 | 90-102 | 0 |

The four `SubAction` classes are the clean ones: their walk start is **8** (room 2) on a two-property parse whose first
tag is `Desc`, and the only candidate that clears the record is a single `Desc` tag at room 91 that tiles the payload
exactly, its value being the string the payload ends on (`FOV`, `Shake`, `Scene Speed`, `Trigger`). That is the locator
finding the same tag the walk found and the record then rejecting the walk's *position* -- the first case here where
the room filter changed an answer rather than a column. The four with tails stop at a tag that begins at a clearing
start and do not tile the payload, so their starts are located and their blocks are not. The 24 name no declared
property in any of their 7-13 parses and their last byte is the `None` terminator, which is an empty block at room
90-102; seven of them are `*VoicePack` classes that `inventory/voice_sets.csv` marks `silent`, the same payloads
`docs/systems/AUDIO.md` calls the class record alone on 16 of 25 packs. **What is still open** is two things, and both
are the tail: whether the four tails are a second table after a single tag, and whether the 24 carry a bare terminator
or a one-tag block whose name the cooked stream does not declare. The route is `class-defaults.py`'s
`single_declared_block` against a class whose single declared property is known from its script text.

**2026-11-13 (fourteenth): the record's own tail settles the four re-located starts, and leaves the 24 as a
negative.** The thirteenth entry asked whether the four tails are a tag followed by a second table and whether the 24
carry a bare terminator, and named the route `class-defaults.py`'s `single_declared_block` against a class whose one
declared property is known from its script text. That route works, and it supplies the control the thirteen entries
were missing: `Engine.SubActionCameraShake`, `SubActionFOV`, `SubActionSceneSpeed` and `SubActionTrigger` each declare
one property and set it, so the single declared tag that tiles the payload is the block, at start **97** on all four.
Reading forward from the record's last streamed field, every one of the 32 payloads ends in a run of units
(`<name index> 01 00 00 00 <4 bytes>`) and a short closing run -- `02 01 02 83 03 00` on the anchors, with the block
immediately after it -- and corpus wide a located block start sits **6 to 9** bytes past the last unit's flag dword on
**1,180 of 2,204** rows (mode 7 with 449; 59.8% within 12), so the closing run is the record's and not the block's.
That refutes all four re-located starts: `KBSJoint` 69, `HaakenMK2Weapon_Bot` 68 and `P90Torch` 68 are one byte before
a unit's flag dword and `AttachedDeathGliderTurretController` 75 is inside one, and the parse accepted them by reading
the dword as a property value (`bHidden`, `FidgetAnims`, `RunMovementAnims`, `KParams`). **What it does not settle is
the 24**, and it settles them only as a negative: no single declared tag tiles any of their payloads anywhere, the
same test that finds all four anchors, so the payload carries no tag the class declares -- which is compatible with an
empty block but does not show there is no tag syntax inside the closing run. **What is still open** is therefore the
closing run's own grammar: its count and index bytes on the payloads whose block is a known tag, joined against
`inventory/class_record_gap.csv`'s array counts, which would say whether those six bytes are the tail of the
version-gated `+0x4f4` name array or a field of its own.

**2026-11-13 (fifteenth): the closing run is the writers whole group, and the six bytes are a names array, an
import reference, a config name and an empty list.** The fourteenth entry deferred the run's grammar and named a
join against `inventory/class_record_gap.csv`'s array counts. `UClass::Serialize` fixes the order -- `+0x4dc` as
names, `+0x4b0` through slot `+0x18`, `+0x4b4` through slot `+0x1c`, then `+0x4f4` as names when the archive
version is at least 99 -- and `inventory/archive_slots.csv` measures both slots as one compact field, so
`tools/class-tail-run.py` parses exactly that group and requires the parse to end on the block start. It holds on
**953 of the 1,318** rows whose run is at most twelve bytes (72.3%), and on 984 of the 2,139 located rows overall.
The byte that defeated every earlier reading is the reference: compact `83` is **-3**, and the field is negative on
981 of 984 parses with every magnitude inside the import table -- an import-side reference. The `+0x4f4` array is
**empty on 801 of 984** classes. **What the join settles, negatively**, is the census: `class_record_gap.csv` says
`nm_mid_count = 2` on all 294 overlapping rows while this tool reads 3 or 4, so that column is measuring a
position inside the record's unit stream and its `nm_*` block needs re-deriving before it is quoted.
**What is still open** is that re-derivation: join each row's `last_unit + 8` to the census's `array_end` and, if
it lands inside a unit, recompute the census from the group above. Nothing here needs a boot or a decompile.

**2026-11-13 (sixteenth): the census's array tail is a unit body, and the counts to quote are the groups.** The
fifteenth entry left the `nm_*` re-derivation open and named the join -- each row's `last_unit + 8` against the
census's `array_end`. On the **545** rows both artifacts carry the tail is at the group's start on **none**: before
the record's last unit on 402 (mode -12 on 262), past the block start on 93, inside the closing run on 49, exactly
on the block on 1. On the 294 rows that are before the last unit and parse here, the census reads
`nm_mid_count = 2` on all 294 with `nm_shape = open` on all 294, and its `nm_exact` closes on **0 of the 330**
overlapping parses, so that block describes the record's unit stream and not its arrays. Re-derived at the group
start the same rows read 3 names on 217, 4 on 69 (2 on 6, 5 on 2), a config name inside the name table on
**294 of 294**, and an empty `+0x4f4` list on 280 (6 on 10, 4 on 4). **What is still open** in the closing run is
nothing: its grammar is measured from both sides and `make class-tail-run` prints the join. What is outside this
entry is the 93 rows whose located array lies inside the defaults block -- the locator's question, not the run's.
Nothing here needs a boot or a decompile.

**2026-11-13 (seventeenth): the 95 overshoots are not fixed by another head, so the head census is no discriminator.**
The sixteenth entry named the rows whose located array lies inside the defaults buffer, and proposed reading the
locator's candidate list on them. Measured (`tools/class-record-overshoot.py`, `inventory/class_record_overshoot.csv`):
**95 of the 549** located rows end past the block start (17.3%; mode 105-109 bytes, deepest 281, median 30.4% of
the payload), and a free head closes exactly on the block start on **55** of them against **316 of 454** (69.6%) on
the rows that land correctly. The overshoot rows carry a head *less* often than the control, so the candidate list is
a property of the payload rather than a discriminator, and "the locator should prefer another head" is refused.
Where a head exists on an overshoot row it is at `prefix + 61` (32 rows) or `+62` (14), count 2 on 33, two name tails
on 35, references in range on 50 of 55 -- the same shape as on the correct rows. The record side carries 93 of the
95 and parses the closing group on 36, and there the 6-byte run ends on the block start, so the block is confirmed
from the record exactly where the located array overshoots it. **What is still open** is what to do on the 40 rows
where no head closes either: none of the three witnesses (the documented array end, a free head, the record's
group) is available there, so the test is the defaults stream -- `tools/class-defaults.py`'s tag parse from
`block_start`, which closes on 543 of 551 -- and whether it parses on those 40 would confirm the block start without
using the record at all. Nothing here needs a boot or a decompile.

**2026-11-13 (eighteenth): the defaults stream is the witness the 40 headless rows were missing, and the block start
holds on 92 of the 95.** The seventeenth entry left the 40 rows where the located array, the head census and the
record's closing group are all silent, and named the test: the tag parse from `block_start`. Read there over all 95
rows (`tools/class-overshoot-stream.py`, `inventory/class_overshoot_stream.csv`) the stream terminates on the
payload's last byte on **37 of the 40** and on **55 of the 55** rows that do carry a head, so the block start is
confirmed without the record on 92 rows -- and the 36 rows the record confirms are exactly the 36 on which the stream
closes too, so the two witnesses never disagree. A close alone is a 33% base rate (125 of the 380 starts at
`block_start + 1 .. + 4` close as well, and 70 of the 95 rows have a closing neighbour), so the column that separates
them is the names: on the 44 rows whose class declares properties the block start names more declared tags than any
closing neighbour on 41, the same number on 3, fewer on none. **What is still open** is the three rows that stop short
-- `Engine.KBSJoint` 41 bytes, `StargateContent.CTFGateTeleporter` 49, `StargateVehicles.HoverTankPilotBot` 59, all
inside the 64-byte trailer `class-defaults.py` allows -- where the block start is plausible but not pinned to the last
byte, and `HoverTankPilotBot` is the one row no witness reaches. Settling them is the trailer's question and not
another start: parse the tag stream from each offset in `[block_start, block_start + 59]` on those three and report
whether any of them lands on the payload's last byte with declared names -- a start that does makes the trailer a
misplaced boundary, and none makes those 41-59 bytes a field the class serialises after its defaults. Nothing here
needs a boot or a decompile.

**2026-11-13 (nineteenth): the same parse on every located start says the close is the norm, so the witness is a
non-refutation and the names are the discriminator.** The eighteenth entry read the defaults stream from the block
start on the 95 overshoot rows and found 92 closing on the payload's last byte. Measured against the whole corpus
(`tools/class-overshoot-stream.py --corpus`, `inventory/class_blockstart_stream.csv`, the 2,204 rows of
`inventory/class_record_bound.csv`) that rate is ordinary: **2,113 of 2,204 (95.9%)** close, and the 91 that stop short
leave a trailer of 1-64 bytes (mode 1 on 22, 43 on 6, 41 on 5, with 44 of them in 33-64). The 95 split 451 of 454
(99.3%) where the array lands at or before the block against 92 of 95 (96.8%) past it, so the block start is
consistent with the payload everywhere and the witness confirms nothing on its own. What it does settle is that the
three short rows are not outliers: 41, 49 and 59 bytes sit inside a 44-row bucket of the corpus. The position
control is on the same order -- 3,394 of 8,816 later starts close (38.5%) -- and the name column is what separates
them: among the 919 rows whose class declares properties and whose neighbour closes, the block start names more
declared tags on 606, the same on 299 and fewer on 14 (1.5%). **What is still open** is unchanged and is the
located array, not the start: what the 95 share is the array's own tail. **What would settle the three short rows**
is still the trailer read named in the eighteenth entry -- the tag parse from each offset in
`[block_start, block_start + 59]`, looking for a start that lands on the payload's last byte with declared names.
Nothing here needs a boot or a decompile.

**2026-11-13 (twentieth): the trailer read finds no later start that names a declared property, so the short rows'
41-59 bytes are a field after the defaults and not a misplaced block start.** The eighteenth and nineteenth entries
named the test and this is it: `tools/class-overshoot-stream.py --trailer 59` reads the same property parse at every
offset in `[block_start, block_start + 59]` on the three rows that stop short
(`inventory/class_trailer_scan.csv`, 164 offsets). Later starts reach the payload's last byte on **3 of 48**
offsets on `Engine.KBSJoint` (+39, +41, +44), **0 of 56** on `StargateContent.CTFGateTeleporter` and **5 of 60** on
`StargateVehicles.HoverTankPilotBot` (+20, +38, +56, +57, +59) -- 8 of 164 (4.9%) against the 38.5% the corpus
measured at `block_start + 1..4`, so a close is *rarer* inside the trailer than at an ordinary neighbour. **Every one
of the eight names zero declared properties**: two of the three rows carry no row in `inventory/class_properties.csv`
so the name test is silent there, and on `HoverTankPilotBot` (591 declared names in the closure, 1 matched at the
block start) the closing parses resolve to `Timer`, `Engine`, `Tweak_Pawns_HoverTankPilot` and `InVal`, none a
declared property, while the block start names `Mesh` and `ControllerClass`, one of which is declared. So the block
start is not misplaced on any of the three and the trailer is a region serialised after the defaults block. **What
would settle what the region is** is the writer's own body -- `Core/0003a800_Core_UnClass.c` in
`$WORK/module-export`, read between the defaults call and the function's return for the next archive write -- or a
second class whose trailer is byte-identical (a shared constant field). Nothing here needs a boot or a decompile.


**2026-11-13 (twenty-first): the located array's tail is its head, and at the writer's head the record closes on the
block start on 1,612 of 1,612 rows.** The seventeenth to nineteenth entries left one question: what the 95 overshoot
rows share, since the block start and the payload are consistent on all of them. The answer is the walk's head.
`tools/class-record-array-head.py` (`make class-record-array-head`, `inventory/class_record_array_head.csv`) reads
the array at `prefix + 42 + gap_len` -- the position the gap-front census measured the count at -- and then parses
`UClass::Serialize`'s closing group from the array's own end. On the **1,612** located rows that carry a gap-front
row: the count equals that census's `arr_count` on **1,612**, the block start is past the array's end on **1,612**
(never inside or on an element), and the array's end plus names-ref-name-list lands exactly on the block start on
**1,612**, with every name index in range on 1,612. The residue is the group's own 6-9 bytes (median 7), and the
reference is negative on 1,604 of them. The 95 overshoot rows are inside that: 89 carry a head and all 89 close. **The
field the walk over-consumed is therefore not a field of an element** -- it is the 19-21 bytes in front of the
count: the compact front and the sixteen zero dwords, read as a count plus elements. The control that says so is the
value: the count the shipped walk reads equals the front's first value on 413 of 413 rows (and the real count on 256
of them, which is why it looked right). **What is still open** is the 592 located rows with no gap-front row, and
that is a locator question, not a grammar one: the same closure can be tested from the block side by walking back
through the group to a count. Nothing here needs a boot or a decompile.


**2026-11-13 (twenty-second): the head cannot be located from the block side where the closing group is absent, and
that is exactly the 578 rows the census is silent on.** The twenty-first entry named the test: try each start in
`[prefix + 42, prefix + 42 + 40)`, walk the element grid, and accept the head whose walk `class-tail-run`'s closing
group lands on the block start from (`tools/class-record-array-search.py`, `make class-record-array-search`,
`inventory/class_record_array_search.csv`). On the **1,626** control rows the census supplies, there is a candidate on
1,616 (99.4%), it is unique on 1,399 (86.0%), and **the census head is among the candidates on 1,612 of 1,616
(99.8%)** -- so the block side reproduces the measured position from a different direction, at offsets 19 (730), 20
(519) and 21 (233). On the **578** rows without a census head there is a candidate on **13 (2.2%)**. **The reason is
the anchor, not the search:** 521 of those 578 carry a `class_tail_run.csv` row and none of the 521 parses as
names-ref-name-list (984 of 1,618 on the control population), so no closing group precedes the block start there and
the record's field order does not reach that block at all. The 13 that do resolve sit at offset 32-34, a longer front
(`SquadAIBasic` 471 elements, `CTFFlag` 80, `GameObject` 59). **What is still open** is the other half of the same
question: the 565 blind rows need an anchor that is not the group -- the class's own element count from the property
inventory, or the block's tag stream read backwards to the last element -- and the 217 ambiguous control rows need the
grid test that separates two candidates (the earliest wins here by rule, not by measurement). Nothing here needs a
boot or a decompile.

**2026-11-13 (twenty-third): the blind rows are not a hole -- the element grid walked back from the block start locates
368 of 575.** The twenty-second entry left the 565 rows no group precedes with one anchor named and untried: the
block's own side. `tools/class-record-array-blind.py` (`make class-record-array-blind`,
`inventory/class_record_array_blind.csv`) walks the record's element grid -- a compact reference of 1-5 bytes inside the
package's tables plus two raw dwords -- back from the block start, and accepts a compact count in
`[prefix + 42, prefix + 42 + 40)` whose decode ends where the walk is and whose value is the number of elements walked.
No group is parsed. On the **1,629** rows the group parse does resolve it reproduces the gap-front census's head on
**1,569 of 1,616 (97.1%)** and the group's own head on **1,585 (97.3%)**, at start offsets 5-9 -- the group's width,
measured from the far side. On the **575** rows the group does not reach it finds a head on **429 (74.6%)**, and on
**368 (64.0%)** that head carries the sixteen zero bytes the gap-front census measured in front of the count, at
offsets 19-21 past `prefix + 42` on 363 of them. Those rows are short arrays (median count 3), which is why the group
was absent: a two- or three-element tail does not parse as names-ref-name-list. The null -- the same walk one byte past
the block start -- answers on 4.4%, so the anchor is the discriminator. **What is still open** is the **146** blind
rows with no head at all, **41** of which die at depth 0 (no in-table reference immediately in front of the tags, so no
element ends there), and the 61 whose head lacks the front and so stays a candidate; and the ten rows the census has a
head for while the group does not parse. Nothing here needs a boot or a decompile.

**2026-11-13 (twenty-fourth): the blind remainder is not a longer trailer -- widening the window buys 33 control rows
and zero blind ones.** The twenty-third entry located 368 of 575 blind rows by walking the element grid back from the
block start, starting at most 13 bytes behind it. `class-defaults.py` tolerates a 64-byte trailer, so
`tools/class-record-array-blind.py` now runs the same walk from every start in `[block_start - 40, block_start]` and
carries both answers in `inventory/class_record_array_blind.csv`. On the control the census head is reproduced on
**1,601 of 1,616 (99.1%)** against 1,569 (97.1%), the 33 gained rows are all census rows (their winning start is 14-21
bytes back, just past the group's 6-11), and the widened null -- a start past the window's own far end -- answers on
14 of 2,204 (0.6%), so the extra room fits nothing. On the blind rows the count with the sixteen-byte front is
**368 in both windows and 0 rows gain it**: the 82 extra heads the wider window finds carry no front, and the 207 blind
rows that lack the front do not gain one. **What is still open**, therefore, is not the gap but the array's own
content: the **207** blind rows whose count is not in `[prefix + 42, prefix + 42 + 40)` or whose element reference is
outside the package's tables, of which 41 have no element boundary at all immediately in front of the tags. Nothing
here needs a boot or a decompile.

**2026-11-13 (twenty-fifth): the missing count is not outside the window, and out-of-table references are not the
block -- read forward, the walk fits one byte past the tags as often as at them.** The twenty-fourth entry named two
explanations for the 207 blind rows with no sixteen-byte front, both of them bounds of the backward read: the count is
outside `[prefix + 42, prefix + 42 + 40)`, or an element reference is outside the package's tables.
`tools/class-record-array-blind.py` now also reads each row forward: every position in `[prefix + 42, block_start)` is
taken as a count, its elements are walked forward (compact reference of 1-5 bytes inside the tables plus two dwords),
and the walk is accepted when it ends on the tags within the group's 0-11 bytes; the count is read again as a raw
dword, and a third pass admits references outside the tables. The forward read answers on **1,623 of 1,629 control
rows (99.6%)** with the group parse's head among the fits on 1,529, and on **482 of 575 blind rows (83.8%)** -- but its
null, the same walk aimed one byte past the block start, fits on **2,100 of 2,204 rows (95.3%)** with mean fits per row
2.06 against 2.05 at the block (1.86 against 1.76 blind), so the 482 are chance fits and the read locates nothing. On
the 146 rows the backward walk finds nothing at all, the forward read's 54 answers are matched by its null on 65 (mean
0.71 against 0.90). Admitting out-of-table references gains 5 blind rows and 1,626 of 1,629 control rows fit without
admitting any, so the tables were never the constraint; the raw-dword count answers on 33 blind rows against a 59.9%
null. The defaults block is not in doubt either: it reaches its `None` terminator on all 2,204 rows (median 34 bytes,
4 properties) and closes on the payload's last byte on 2,113 (485 of the 575 blind ones). **What is still open** is
therefore neither the window nor the tables: on the 207 rows no count-plus-grid exists at *any* position in the gap,
so the record's extent has to come from a bound that is not a payload fit -- the writer side, `UStruct::Serialize`
(`0x000392b0`) and `UClass::Serialize` (`0x0003a800`), which is the same route U17 left open. Nothing here needs a
boot or a decompile.

**2026-11-13 (twenty-sixth): the 3-5 byte front is not a name, a property tag or an object reference -- every reading
it passes is a small integer's base rate.** The gap-front census left one question: which field the compact run in
front of the sixteen zero bytes is. `tools/class-record-front.py` tests four readings on all 1,490 gap rows that carry
a front, each against three same-length controls. Every value is a valid name index on 1,484 (99.6%) -- and on 1,484
for the same window one byte later, so the reading has no power. Every value is a valid object reference (with `0` as
null) on 5,457 of 5,468 (99.8%), and on 5,468 of 5,468 one byte later: the control is *better*. The one reading that
can fail, whether the first value names a `Property` export of the class itself, answers on **1 of 1,490** against 0,
1 and 0 for the controls, so the front is not a property tag. And **1,479 of 1,490 fronts contain no value that
needed more than one byte**, so every value is 0-63 and cannot be a name or export index above 63 -- which is most of
both tables -- while the only field `UStruct::Serialize` (`0x000392b0`) names between its second reference and the
record's four zero dwords is `FriendlyName`, an `FName` of two compacts: 8 fronts are two values and the rest are three
to five, so the front is a field wider than the one the writer puts there.

**Settled 2026-11-13 (`tools/class-record-open-front.py`): the front is a record field.** The population that decides
it is the 578 located rows the walk does not close on, which carry no gap-census row by construction -- so nothing
found there can be the walk's offset. The same 3-5 value + sixteen-zero-byte shape is at `prefix + 42` on **515 of
them (89.1%)**, with the same width range (19/20/21) and zero run as the population this test reproduces the census on
(1,607 of 1,626 closing rows, exact census length on 1,473 of 1,607), against a local base rate of **0.000** for the
same test at 24 offsets just past the head in the same payload. From that head the element walk lands within 9 bytes
of the block start on 245 of the 515, so the open rows fail after the head, not at it.

**Settled 2026-11-13 (twenty-seventh): the 1-9 bytes the element grid stops short on are the closing group, and the
block start sits inside it.** `tools/class-record-open-tail.py` parses `UClass::Serialize`'s four closing fields from
the element end with no required end: it closes on **245 of the 245** rows that stop 1-9 bytes short, on 475 of 475
walked open rows, and on the closing population it ends exactly on the located block start on **1,596 of 1,603
(99.6%)** -- so the free parse reproduces the anchored one. On the open rows the group's end lies 2-10 bytes **past**
the located start (never at it, never short of it): the start falls inside the group's names array. The property
stream names the block: on the 245 the located start's first tag is a package or class name read as a tag and is
fully declared on **2 of 245 (0.8%)**, while the group's end opens a declared property and is fully declared on **126
of 207** non-empty streams (60.9%). The unanchored parse alone is not the evidence -- it also fires at 3 of 12
neighbouring offsets -- the pair is.

**What is still open** is the front's identity -- the writer-side read (`UStruct::Serialize`, `0x000392b0`, between
its second reference and the four zero dwords) is still the route, and the compact-versus-`FName` question is
unchanged -- plus the block-start chooser itself: it
picks a start inside the group on 243 of the 245, so every count that reads `class_defaults_per_class.csv`'s
`block_start` as the record's boundary is 2-10 bytes early on those rows. Rejecting a candidate that falls inside a
committed closing group is the next measurement, and the group's start and end are now per-row committed. Nothing here
needs a boot or a decompile.

**Answered 2026-11-13 (twenty-eighth): 42 of those 63 are not shapeless, their head sits 10-48 bytes later.**
`tools/class-record-no-shape.py` scans `prefix + 42 - 16 .. + 48` with the same shape test: 21 of the 63 answer nowhere
in that window, and 42 answer at a distant offset (`k` = 11 on 11 rows, 20 on 7, 10 and 40 on 4 each, the rest 12-48),
from which the element walk lands 0-9 bytes before the located block start on 35 of them (residue median 7, within 3 on
only 3). The control refuses the easy reading twice: the 515 rows whose shape is at `prefix + 42` also fire at
`k` = -1/+1/-2/-3 (515/510/492/457), the front's leading zeros merging into the run, so rows are compared by count
position; and 188 of those 515 carry some hit at `|k| > 4`, so distance alone is not evidence. The 21 that answer
nowhere, and the reason the head sits later on the 42, are what stays open -- the writer side (`UStruct::Serialize`,
`0x000392b0`) is still the route.

**Answered 2026-11-13 (twenty-ninth): the chooser's start is inside the group, and refusing it recovers 281
blocks.** `tools/class-blockstart-guard.py` makes the closing group a rule in the chooser and re-runs it: a candidate
start that a committed group **covers** is refused, and a committed group's **end** joins the candidate set. On the
2,190 readable rows of `class_defaults_per_class.csv` the guard fires on **297 (13.6%)** and **252 move**; the refused
starts had a mean declared fraction of **0.364** (fully declared on 13 of 297) against **0.919** (fully on 231 of
252) at the start the guard leaves. 224 of the moved rows are answered by the group's end -- many of them
**one-property** blocks the two-property floor withholds -- and 28 by another parsed block; 45 rows are refused with
no replacement. On the 245 open rows the previous entry named, the guard refuses **245 of 245**, moves 216, lands 206
exactly on the group's end and takes fully-declared from **2 to 206**. Over the population, fully declared moves from
**1,655 to 1,936 of 2,190 (75.6% to 88.4%)**, 62 of them from the group-end candidate alone on cleared rows. The
controls hold: joined to `class_record_open_tail.csv`'s element-side `overlap`, the guard refuses **282 of 481** rows
whose group ends past the start (58.6%) and **10 of 1,596** whose group ends on it (0.6%), and the commitment test --
a group's reference must be negative, as the archive's reference slot writes imports -- holds on **297 of 297**
covering groups, which is what keeps zero padding from covering every start. The chooser reproduces the shipped start
on **2,188 of 2,190** (`Engine.Speech` and `StargateGame.CTFFlagMesh` are one chooser version behind), so a movement
is the guard's.

**What is still open.** The guard's start is a separate artifact: `class_defaults_per_class.csv` still carries the old
start and five artifacts and pages downstream of it would move, so switching the chooser is its own change. The **45**
refusals with no replacement (`Engine` 17, `UWindow` 10, `StargateGame` 7, `GamePlay` 6, `Fire` 4, `UnrealEd` 1) are
the next measurement: on them every parsed candidate is inside a group, and the free group parse looks like it
over-reads (`Engine.SavedMove`: group at 347, ends at 359 of a 360-byte payload, leaving no block), which the anchored
parse -- every index in range and the list ending at or before the block -- would show.

**Answered 2026-11-13 (thirtieth): the 45 refusals with no replacement are an empty defaults block, not an
over-read.** `tools/class-group-stop.py` reads the property tag stream from the closing group's end on the 297 rows
`class_blockstart_guard.csv` refuses and on a control: **234** of the 297 open a block that runs to the payload's last
byte (fully declared on 224 of 241 non-empty streams, mean 0.929), **55** open an **empty** block, 6 overrun after a
tag or two, 1 stops short and 1 group ends on the payload's last byte. Split by the guard's own verdict: of the 252
rows it **moved**, a block opens on 232; of the **45** it refused with no replacement, a block opens on only **9** and
**36 are empty**, and on **36 of 45 the group ends within a byte of the payload** -- those classes set no defaults
after their record, so there is no start to find and the refusal stands. The control is the instrument: on the
**1,586** rows whose group end is the located block start by two witnesses (`class_record_open_tail.csv`'s
`overlap == 0`), the same reader opens a block to the payload end on **1,586 of 1,586**, fully declared (mean 1.000,
`Emitters` first on 185), so the 19% that open nothing on the refused rows is the payload's shape and not the reader's.

**What is still open.** Thirteen refused rows are not accounted for by an empty block at the payload's end: 6 parse
nothing at the group end with 4-10 bytes after it, 7 open an empty block with 2-459 bytes still after it (274, 296 and
459 among them), and `StargateVehicles.HoverCraftFixedGun` opens one tag with 108 bytes left. And `class_defaults_per_class.csv` still carries the pre-guard
start, so the 234 rows this page puts a block at the group's end are still read 2-10 bytes early by every count
downstream of that artifact: switching the chooser and re-running the five artifacts that read it (`class_defaults_emit`,
`class_defaults_coverage`, `class-defaults.py --coverage`, `docs/CLASS_DEFAULTS.md`, `docs/STATUS.md`) is the change
this leaves.

**Answered 2026-11-13 (thirty-first): the 13 refused rows split 7 with a boundary 3, 4 or 11 bytes past the group and
6 with no block at all.** `tools/class-group-after-scan.py` reads the tag stream from every offset in
`[group_end, group_end + 12)` on those 13. Offset 0 answers on **0 of 13**; some offset answers on **7** --
`Engine.Weapon` at **k=3** (34 tags, all declared, 271 bytes to the payload end), the two `ZatGun_*` rows at **k=4**
(one tag, `AmmoName`) and all four FORMATION rows at **k=11** (47/32/21/7 tags, `offset` first). The six that answer
nowhere (`Engine.Admin`, `Engine.AvoidMarker`, `Engine.ProceduralSound`, `Engine.SoundGroup`,
`StargateContent.DecipheringTrigger`, `StargateContent.HackingPanel`) leave only 2-6 bytes after the group and read as
empty, short, undeclared or unreadable at all twelve offsets, so they carry no defaults block at all. The missing width
is 3 on `Weapon` (its three bytes plus the group's last are `00 00 80 3f`, a float 1.0) and the same eleven bytes on
all four FORMATION rows, so it is a class-family field plus the group's optional tail, not one constant. The control
makes the hit mean something: on the **1,586** rows whose group end is the located block start by two witnesses offset
0 answers on **1,586 of 1,586** and the widest reading picks it on **1,586 of 1,586**, while **1,180 (74.4%)** of them
also answer at a second offset -- 1,888 extra answers -- so a bare "some offset answers" is a 100% base rate.

**What is still open.** `class_defaults_per_class.csv` still carries the pre-guard start, and the chooser does not yet
read the 3, 4 and 11 byte offsets: switching it and re-running the five artifacts downstream (`class_defaults_emit`,
`class_defaults_coverage`, `class-defaults.py --coverage`, `docs/CLASS_DEFAULTS.md`, `docs/STATUS.md`) is the change
those seven rows and the 234 moved ones leave. `StargateVehicles.HoverCraftFixedGun` (one tag, 108 bytes left) is the
one refused row that opens a block and stops short, and the six rows with no block should be recorded as having no
defaults rather than refused.

**Answered 2026-11-13 (thirty-second): the chooser carries the group rule, and its recovered block is one tag.**
`tools/class-defaults.py` now refuses a candidate start a committed closing group covers, takes the group's end as a
start, and takes the offsets in `[end, end + 12)` when that end opens an empty block. **373 of 2,319** starts move
(+4 on 100, +3 on 83, +7 on 16, +89 on 4), and the reference test had to be corrected first: an `FCompactIndex` is
five bytes, so a parse can carry -13,555,990,527, and of the **1,654** control groups that end on the shipped start
**1,653** are inside the import count (median 6, largest 42) while **18 rows' only covers are outside it** (`Engine`
holds 120 imports). The recovered blocks are **one property each on 316 rows** (0 before), so the two-property floor
withholds the verdict and the head-line moves from 1,664 to **1,663 fully declared**, 110 -> **122 with no block**,
`single-declared` 263 -> 288 of 656. **What is still open.** Whether a declared tag that tiles the payload's tail from
a group's end is a block or a table tail -- the floor says it is undecidable without a tag walk past the group or one
stock `ucc` build -- and the 58 rows that move without their declared fraction changing (22 start to start).

**Answered 2026-11-13 (thirty-third): the 58 moves are the group's own bytes, and 14 of their replacements sit in front
of the group.** `tools/class-defaults-moved.py` recomputes the pre-rule choice and places both starts against the
committed groups: all **58** pre-rule starts sat inside a committed group, so the refusal is the only cause -- **22** to
a different start and **36** to no block, all 36 at fraction 0. The new starts are **36** with none, **14 before the
payload's first group** (naming nothing the class declares; on **11 of the 14** the first tag is a package name such as
`Core` or `Gameplay`, a name-table entry that cannot be a property tag), **5** in the 12-byte window past a group's end
and **3** exactly on one. The "past the payload's last byte" option the previous entry named is empty by construction:
`candidates()` drops any start whose parse overshoots the payload. **212** of the 1,663 published blocks still name no
declared property, so `defaults = 1` on them is not evidence of a block. **What is still open.** Whether those 212 keep
`defaults = 1`; the settling floor is the trailer-0 witness `guarded()` computes into `kept` and then discards -- **16
of the 1,972** refused rows publish a nonzero-trailer start because of it.

**Answered 2026-11-13 (thirty-fourth): the chooser's trailer floor is in force, and it withdraws 16 starts that named
nothing.** `guarded()` now applies its "a candidate must run to the payload's last byte once the guard refused
something" floor to the list it returns; it had been built as `kept` and dropped, with the return re-filtering the
unfiltered `cands`. Chosen starts **2,197 -> 2,181**, classes with no block **122 -> 138**, published blocks naming no
declared property **212 -> 196**, fully declared unchanged at **1,663** (all 16 were fraction-0 parses); coverage
ambiguous 354 -> **291**, compile readiness 1,823 with `no-defaults-block` 91 -> **105**. The unchanged-fraction
population grows 58 -> **61** (block losses 36 -> 52, start moves 22 -> 9) and none of the 61's new starts leaves a byte
behind. **What is still open.** The **196** zero-fraction blocks: no byte test settles them, it needs a tag-grammar walk
past the group over those payloads or one stock `ucc` build of a class whose block is a single declared tag.

**Answered 2026-11-14 (thirty-fifth): the 196 read names that are not properties, and no offset of their payloads
names one.** `tools/class-defaults-silent.py` (`make class-defaults-silent`, `inventory/class_defaults_silent.csv`)
walks the locator's grammar from each of the 196 published zero-fraction starts and classifies every tag against the
corpus. **120** of the 196 parses run to the payload's last byte and **76** stop on a `None` name with **1..62** bytes
left (median 41). Of the **440** tags read, **374 (85.0%)** name no property of any class -- **166** plain names,
**127** package names, **68** `Function` and **13** `Class` exports -- and **125 of the 196 (63.8%)** read a package
name, which cannot be a property tag at all; the remaining **66** tags are property names of *another* class. Walking
every offset of every payload, a `>= 2`-tag parse to the payload's end opens at **0-18** offsets (median 3, a median
2% of the payload) and **none** of those parses names a declared property: `best_declared = 0` on all 196, so the
locator missed no block and there is no reading of these bytes that names one. **What is still open.** The label
itself: `defaults = 1` still stands on all 196 while the names support none of them, and withholding it is a rule in
`choose()`/`guarded()` (a parse that names no property of the class anywhere in the payload is not a start) plus the
five downstream artifacts.

**Answered 2026-11-14 (thirty-sixth): the label is withheld from the 196, and the block count is 1,985.**
`tools/class-defaults.py` refuses a chosen start whose parse names none of the class's declared properties
(`all_packages()`, and the same rule in `coverage()`), withholding the start rather than moving it. Blocks
**2,181 -> 1,985**, classes with no block **138 -> 334**, fully declared unchanged at **1,663** (all 196 parsed zero
declared names), ambiguous **291 -> 197**; `class_defaults_misses.csv` explains the 196 as `empty-block`
(135 -> **331**) with `incomplete` falling 200 -> **4**, and compile readiness keeps **1,823** while its blockers move
to `no-defaults-block` 249 / `defaults-ambiguous` 247. **What is still open.** `tools/defaults-emit.py` still locates
class blocks with its own path and still reports 2,209 blocks and 15,518 rendered properties, so the renderer is the
one artifact that has not moved with the label.

**Answered 2026-11-14 (thirty-seventh): the renderer withholds the same label, and its residue is the 87 the group
guard accounts for.** `tools/defaults-emit.py` now locates through `choose_scored()`, the same named-property
floor, on both of its paths (`block_of` for a class, `block_for_export` for an `editinline` subobject), and
`--explain` reports the shape as `no block: the chosen parse names no declared property`. Blocks
**2,209 -> 1,898**, `dirty_properties` **1,267 -> 491** (the 311 withheld parses held 776), and nothing that
renders moves: clean blocks **1,664**, properties **15,521**, rendered **15,518**, subobjects 1,313 / 15,798 /
15,790. The renderer is still **87 blocks short** of `class-defaults.py` (1,898 against 1,985), and the new
`--reconcile` mode shows every row of the gap is a class the guard touches -- **63** renderer-withheld /
locator-block, **25** no-candidate / block, **52** withheld / no-block, **1** block / no-block
(`Engine.PSBumpBSP`) -- with the same start on both paths for **1,663** of the 2,319 classes and the locator's
start the later one on all **234** that disagree. **What is still open.** Whether the renderer should choose from
`guarded()`'s candidates as the locator does: that is the 87, and it changes which blocks render rather than what
one holds.

**Answered 2026-11-14 (thirty-eighth): the renderer should not take the guard, because the guard adds 88 one-tag
blocks.** `tools/defaults-emit.py --reconcile` now classifies the rows where the two locate paths disagree about
having a block: the **88** blocks `guarded()` would add are **all fully declared and all one property each** (88
properties in all), and the **1** it would remove is `Engine.PSBumpBSP`'s two-property block. Adopting the guard
would take the renderer from **1,664** fully-declared blocks to **1,751**, every addition being the single-tag
shape the locator's two-property floor refuses a verdict on (`single-declared`, 288 rows). The renderer carries no
such floor, so it would publish all 88 on one name each. **What is still open.** A tag walk past the group end for
those 88 starts -- what the single tag names and whether a second follows -- since that is the witness that would
make a one-tag start emittable; and `Engine.PSBumpBSP`'s two-property block, which the guard's trailer floor
withdraws while the renderer emits it.

**Answered 2026-11-14 (thirty-ninth): a one-tag start is witnessed on 88 of 88, so what withholds the 88 is the
verdict rule and not the bytes.** `tools/class-defaults-silent.py --gained` walks the tag grammar from the 88 starts
`guarded()` would add and from the 288 one-tag starts the locator already publishes, into
`inventory/class_defaults_single.csv`. On all 88 the block is one property tag naming a declared property whose type
the property record allows, with **0 bytes** after the terminating `None` (so no second tag can follow), one or two
committed groups ending exactly on the start and none covering it, and **no** later offset of the payload opening a
`>= 2`-tag parse of declared names that ends on the last byte. The control reads the same way (287 of 288; the odd
one, `Engine.PlaylistParserBase`, is a two-tag block with no group end, so it is not a one-tag start), and the two
paths choose the same start on **88 of 88** -- the locator has published these blocks all along. **What is still
open, and it is a decision rather than a measurement:** publish one-property blocks (1,664 -> 1,751 fully declared)
or keep `MIN_PROPERTIES = 2`; nothing in the bytes separates the 88 from the 288. `Engine.PSBumpBSP`'s two-property
block stays open as before: the guard's trailer floor withdraws it while the renderer emits it.

**Answered 2026-11-14 (fortieth): the cover rule was counting a group parse that begins inside another, and fixing
that closes the cross-tab.** `Engine.PSBumpBSP` was the last `block / no-block` row: the renderer's two-property
block at start 100 was refused because a committed group parse at 99..108 covered it, and that parse begins one byte
inside the record's own tail run `89..100` (`class_tail_run.csv`: names {1,2}, reference -3, config `System`, list
{7,66,66}, ending exactly on the start). `tools/class-defaults.py` now keeps only **outermost** parses
(`group_parses()` + `outermost()`) for the candidate filter and the group-end offers, while the trailer floor still
triggers on any parse. Measured: the cross-tab's `block / no-block` arm 1 -> **0**, the block gap 87 -> **85**, both
paths agreeing on 1,670 starts (1,663), blocks **1,983**, fully declared **1,664 (71.8%)**, and three one-tag starts
withdrawn at nested group ends (`ZatGun_Weak`, `ZatGun_JaffaCaptain`, `HighlightStaticMeshActor`) plus six starts
moved one property earlier that still tile their payloads. **What is still open:** whether the 86 remaining one-tag
starts should be published as blocks (1,664 -> 1,750 fully declared) -- the witness is measured (all 86 name a
declared property, agree on type, end on the payload and sit on a group boundary), and the only thing withholding
them is `MIN_PROPERTIES = 2`. The shipped text cannot settle it: **two** classes of 2,319 keep a `defaultproperties`
block in `ScriptText` (`Core.Locale`, `GUI.SGVertScrollBar`) and neither is in the population.

**2026-11-15 (forty-first): the census reads the writer's group too, and the re-derivation it asked for is a column.**
The sixteenth entry named the re-derivation -- join each row's `last_unit + 8` to the census's `array_end` -- and
left it as a hand join. It is measured in the artifact now: `tools/class-record-gap.py` locates the closing group
from `inventory/class_tail_run.csv` (`last_unit` plus one element body, eight bytes) and reads the same four fields
there in 22 `gr_*` columns beside the unchanged `nm_*` block. On the **373** rows that carry a group the `+0x4dc`
count is **3 on 228, 4 on 73, 2 on 43** (12 on 4, 5 on 3); the parse closes on the defaults start on **332**; the
config name (the group's second field) is inside the name table on 332, and the reference (its first) is inside the
object tables and **negative on 332 of 332**; the `+0x4f4` list is empty on **316**. The census's own start closes on
**0** of those 373 rows and reads a middle count of 2 on 303, which is the position and not the record. Two controls:
the count read at `last_unit + 8` equals `class_tail_run.csv`'s `names_count` on **332 of 332** parses (two tools,
one position), and the **44** columns the census carried before are reproduced unchanged on all 549 rows, so every
`nm_*` number the earlier entries quote stands as a measurement of where this tool starts. **What this does not
reach** is the question U18 opened with: the two menu pages' 12-byte values, whose routes remain
`UDelegateProperty`'s own value serialiser (not the slot-11 body it shares with `StructProperty`) or a second
package from the same build that ships the property with a value short enough to read directly.

**2026-11-15: the writer route is measured -- a delegate's value is an object then a name, and there is no third field.**
`docs/NATIVE_PROPERTIES.md` §3 had the walk at `0x0003bdc0` calling `+0x94` for "per-element serialization".
Measured, `+0x94` is a **two-argument comparison**: the walk calls it once (`0x0003c340`), with two addresses, and
branches on its `bool`, and all 14 per-class bodies are `cmp`/`sete` shapes that call nothing. The per-class value
reader is one slot further, `+0xa0`, which `FixedArrayProperty` proves by calling `[Inner+0xa0]` once per element
(`0x00078a56`). `DelegateProperty`'s own body there (`0x00077f00`, 30 bytes) calls the archive's `[+0x18]` on the
value and `[+0x1c]` on the value `+4` -- exactly `ObjectProperty`'s whole serialiser (`0x00078660`) followed by
`NameProperty`'s (`0x00078840`). So the value is `{object, FName}` in that order, which is what the 39 decoded values
already tiled; the writer has no third field to offer, so the three residues' only remaining route is the second one
this entry names -- a package from the same build that ships the property with a value short enough to read directly.
Census: `inventory/property_serialisers.csv` (`make property-serialisers`).

**2026-11-15 (forty-second): the second route is empty, and the residue's tag is not a delegate tag.** The entry
above left the two menu pages to "a package from the same build that ships the property with a value short enough
to read directly". `tools/delegate-value-census.py` (`inventory/delegate_value_census.csv`) measures the whole
population such a package would have to come from: 2,319 classes hold **5,533** declared delegate slots (delegate
properties are inherited), **42** of them ship a value, and the **12** classes that ship
`__OnXControllerEvent__Delegate` split **nine** that decode as `{object, name}` at 2-3 bytes against the three
residues -- so no class in the build ships the property at a readable width the shipped tool has not already read.
The residue's *tag* is then measured against the corpus: of 16,012 tags in the 1,898 located blocks, exactly
**three** carry type nibble 15, all with size class 3 (12 bytes) and an array-index byte, and one of the three is
`Engine.TriggeredProjector.DrawType` -- an enum byte property, a kind that cannot hold 12 bytes there. So the
type-15 shape is a tag-stream mis-split and not a delegate type, and the two menu pages are its only other
instances. Their twelve bytes tile as **ten** indices whose first resolves to an export that is not the class
(`object_self` = no on both rows), so no reading of them is a `{object, name}` pair. **What this leaves** is the
record-to-block boundary in those two payloads, which `inventory/class_tail_run.csv` already calls `no-parse` -- a
tag-grammar question, not a delegate one, so U18's own question is answered as far as the build can answer it.

**2026-11-15 (forty-third): the two menu pages' block starts ten bytes later, and it sets `TempLB`, not a delegate.**
The entry above refuted the type-15 tag and left the record-to-block boundary open. `tools/delegate-value-census.py`
now tries every start inside each residue's first tag and keeps the ones whose block ends on the payload's end and
names only declared properties (`kind` = `residue-start`): six survive across the three residues, and the one that
opens on a property the class *itself* declares is the block. For `ExtrasPage` and `CreditsPage` that is **+10**, and
it reads `TempLB` -- `var automated GUILabel TempLB;`, the only property either class declares -- bound to
`GUILabel'cTempLB'` (exports 1642 and 1641, a template object per class), then the inherited `TitleString`; two
properties, ending on the payload's last byte. `GUI.MenuItemOverlay`'s own-first start is **+108**, opening on
`img_Overlay` (`GUIImage'OverlayMain'`) and reading 20 properties where the located start reads 20 that include the
type-0 tag and drop `img_Overlay`. So neither menu page ships a delegate default at all: U18's question is answered by
showing there is nothing there to read, and the residue was a locator offset rather than a value width. **What this
leaves** is the locator itself -- `class-defaults.py`'s `choose_scored` prefers a start that swallows the record's last
bytes on these three rows -- which is a change to the candidate rule, not to a value grammar.

**2026-11-15 (fifteenth): the chooser takes the own-first tie-break, and the entry closes with nothing left to read.**
The note above left the locator: `choose_scored` preferred the start that swallowed the record's last bytes on those
three rows. `tools/class-defaults.py`'s `choose()` now scores the class's **own** declarations after the number of
tags (fraction, type agreement, count, own names, trailer), which moves **four** rows in the whole corpus --
`GUI.MenuItemOverlay` 460 -> 568, `StargateMenus.SelectTeamPage` 119 -> 161, `StargateMenus.ExtrasPage` and
`StargateMenus.CreditsPage` 83 -> 93 -- and no others: a probe over the 2,182 class exports the locator sees ranks
the candidates three ways (own before the fraction, own before the count, own only among fraction ties) and all
three move the same four, so the narrowest ships. `inventory/class_defaults_per_class.csv` keeps 2,319 classes,
1,983 blocks and 1,664 fully declared; `inventory/class_defaults_emit.csv` renders **15,521 of 15,521** properties
(was 15,518) and 15,813 of 15,821 subobject properties (was 15,790). `inventory/delegate_value_census.csv` is where
the entry ends: **39** delegate slots ship a value, all **39** decode as `{object, name}`, the type-15 tag count is
**1** (`Engine.TriggeredProjector.DrawType`, the enum-property control), and `residue_starts` is **0** -- so the two
menu pages ship no delegate default, and there is no tag grammar left in the build that this entry was about.
`tools/class-defaults.py --check` drives the tie-break from synthetic candidate lists and fails on the pre-rule
chooser. Depth: `docs/CLASS_DEFAULTS.md`, *The block opens on a class's own declaration*.


**2026-11-19 (forty-fourth): the renderer takes the guard, because the block it was writing was the record's own
bytes.** The thirty-eighth entry above answered "should not" on a block count; this one reverses it on what the
unguarded chooser actually emits. `tools/defaults-emit.py` now chooses class blocks from `cd.guarded()`'s
candidates (`pick_both()` ranks both sets from one candidate walk; `--unguarded` reproduces the old artifact byte
for byte as the control). Measured: clean blocks **1,664 -> 1,977**, properties in emitted blocks **15,521 ->
15,834**, subobject references **1,339 -> 1,697** and their properties **16,065 -> 17,089**; blocks chosen
**1,898 -> 1,983**; withheld-for-an-undeclared-name **234 -> 7**; chosen parse naming no declared property
**311 -> 199**; no candidate **110 -> 137**. The 234 withheld split into the guard's **227** moved starts (all now
clean, **194** of them previously parsing a start inside the record's closing group), **6** parses the class still
does not account for, and **1** lost block (`StargateGame.HighlightStaticMeshActor`, the trailer floor). The 86
gained come from 61 `no-declared-name` and 25 `none`. 1,664 + 227 + 86 = 1,977 and no clean class regresses. The
one-tag verdict is unchanged: `class_defaults_misses.csv` still calls the 313 `single-declared`. The new
per-class artifact `inventory/class_defaults_emit_classes.csv` (2,319 rows) is gated against
`class_defaults_per_class.csv` -- same start on every class, dump-free in `--check` -- so the renderer/locator gap
(85 blocks) is now zero by check. Depth: `docs/CLASS_DEFAULTS.md`, *The emitter takes the guard*.

**2026-11-19 (forty-fifth): the 342 withheld classes have a reason each, and 179 read one byte per name.**
`--explain` described the *unguarded* candidate list, so its buckets were not the ledger's; it now walks
`pick_both`'s guarded set -- the pick `render_class` takes -- and writes `inventory/class_defaults_withheld.csv`
(`make defaults-withheld`): one row per withheld class with the reason, which parse the row describes, and the tag
shape that settles it. The ledger is exactly the locator's **336** classes with no block plus the **6** whose parse
names a declared property (`199` name no declared property, `137` have no candidate, and every locator no-block
class is present), and `--check` without the dump refuses a ledger that differs from
`inventory/class_defaults_emit_classes.csv` in population or status. Of the 342, **179** read nothing but 1-byte
tags -- the width of a compact index, never of a `Name`/`Vector`/`Class` value -- and **85** hold no parse on
either list. Five of the six partial rows are the same five `inventory/class_defaults_misses.csv` calls
`type-contradiction`. The status table gains the renderer's own scope beside the locator's: **1,977 of 2,319
(85.25%)** emitted against **1,664 (71.76%)** fully declared, and the difference is the 313 one-tag blocks the
floor still refuses a verdict on -- the question that stays open is unchanged and still needs the compile loop.
Depth: `docs/CLASS_DEFAULTS.md`, *The 342 withheld classes get a reason*.


## U19. What a `State` payload's code region ends on -- answered: a `LabelTable` on the None name, the `0x47` marker, then a 22-byte record whose WORD is the table's offset in the *widened* code

**Observed.** `tools/state-code.py` (PLAN 3.10, `docs/systems/AI.md`) walks a `State` export's payload as code and
once reported **522 of 552** walks ending before the container's terminator, so their code length and arm count
were a floor.

**The table's entry shape, measured twice.** A `LabelTable` (`0x0c`) entry is an **archive compact name index**
then a 4-byte code offset, and the table ends on the **None name** (a zero index). A fixed 2-byte name refused on
545 of the 552 payloads; reading the terminator as a zero *offset* then stopped one entry early whenever a label sat
at the code's first byte (offset 0), and a fixed-width name also drifted by a byte whenever an index was one byte --
which is why the leftover record came out at 27 *and* 28 bytes.

**The end is the container's, not a search result.** A state payload is `<header><script><0x47><22-byte record>`:
the script's last byte is the `0x47` ('G') marker `UStruct::Serialize` (`0x392b0`) appends on save, and
`UState::Serialize` (`0x394c0`, which calls `0x392b0` and is itself called from `UFunction::Serialize`) then writes
`ProbeMask` and `IgnoreMask` as two QWORDs, then a WORD and a DWORD -- its three writers (`0x371d0`, `0x37080`,
`0x370e0`) push 8, 2 and 4 bytes. Census: **553 of 553** payloads decode such a record; `IgnoreMask` is all ones in
**443**, `ProbeMask` is 0 in **58**, and `StateFlags` is 0 in **451**, 1 in **33**, 2 in **61**.

**Measured, with the end anchoring the walk.** **166** payloads carry code -- **29,859** of the payload bytes over
**11,885** tokens, **610** `JumpIfNot` exactly -- and **387** carry none: they are 47-52 bytes, a header plus the
record, and every one of those records reads `LabelTableOffset = 0xffff`, i.e. no table and therefore no code and
no code pointer at all. What the 387 *are* is a class-tree question, and the committed tree answers it: **100** of
them are a state an ancestor class declares by the same name -- of which only **25** have an ancestor that carries
the table, so the code is inherited there -- and **287** name a state no ancestor declares, i.e. a state whose body
compiled to nothing. The old count of 174 included 13 "tables" that were the record's own bytes read
as a token stream.

**The field is answered: it is an offset in the loader's code, not in the file's.** `LabelTableOffset` counts the
label table's first entry in the code *as the loader rebuilds it in memory*, where every compact `index` operand
takes four bytes -- so the three file-space framings (stored offset, widened length, `table_end - field`) could
never match, and the "60 of 166 below the code's byte count" that killed them was the space, not the field. Taken
that way it fits **166 of 166** anchored payloads exactly (`tools/state-code.py`, `table_w + 1 == label_offset`),
and it is `0xffff` in all 387 without a table. Because the widened offset depends on the start, the field also
**pins the start**: the start it chooses is the only one that leaves no `LocalVariable` token in the stream, so the
**543** such tokens the old most-tokens rule kept across the 166 payloads were the header's tail. That re-anchoring
is what makes the code's own offsets consistent -- **863 of 863** jump operands land on a token start in the widened
code, against 758 of 835 under the old starts -- and it is a second, independent witness to the widening rule that
the dword at `name_end + 12` had been the only check on.

**The function half is measured too, and it closes the same way.** `tools/jump-census.py` now tests the fourth
reading as well: **23,778 of 23,778** `Jump`/`JumpIfNot` operands over the 6,127 `Function` scripts that carry one
land on a widened token start, against a guest chance level of 33.49% and a file chance level of 45.22% over the same
scripts (the file readings -- absolute 23.11%, unsigned 13.69%, signed 13.69% -- are kept as the control). The
`--sizefield` residue is **empty** (11,687 of 11,687, this table's own four rows were a front read two bytes late),
and the one-slot differences in guest copies are the model's over-widening, not the operand's. So the only thing
this entry still owns is the space: *which* operands widen is a per-slot property the file states only through the
widened length, and both tools rebuild it from that one field. `--cross-check` holds the two artifacts to each other
row for row, which is what makes an empty residue a claim rather than a silence.

**Two residues this entry used to carry are now named rather than left.** The 4,216 unreachable statements are not
"dead source": 4,109 follow a `Return` and 107 an unconditional `Jump`, 3,226 of the unreachable `Return`s follow
another `Return` (the compiler's implicit return after an explicit one), and 89 are an `IteratorNext` a loop-exit
`Jump` lands past. And a `State` payload's label table is readable: **326** entries over 166 tables, every entry's
offset a widened token start, every name index resolving, and every label the state's own text spells present in the
table (**0** text labels without an entry) -- so a `Goto('Label')` keeps its name in a state even though it keeps
none in a `Function`.

**The table's runtime consumer, read out of the image (2026-11-18).** `docs/systems/STATE_NATIVES.md` reads the
six bodies that spend this table: `GotoState` (`native(113)`), `EX_GotoLabel` (`gnatives[13]`, `0x0d`), the two
queries, and the two helpers every one of the 492 class tables carries at slots 13 and 14. One lookup serves
both call paths -- `0x46f00` at slot `+0x38` -- and it walks the state chain, so an inherited state's label
resolves; a hit writes the code pointer to the state's code base plus the entry's offset, a **miss clears the
code pointer**, which is why a `GotoState('X','NoSuchLabel')` enters X and runs none of it. The entry shape
this page measured from the payload (a compact name index then a 4-byte offset, 8 bytes per entry, ending on
the None name) is the shape the lookup steps (`add eax,0x8`, a zero-name terminator, the `+0x94` WORD as the
table's offset into the state's own `+0x48` code base). The call with no label jumps to FName **100**, which the
engine fixes at build time -- whose spelling needs a GNames read at slot 100 of `0x006be0d8` in a live guest,
the one instrument this entry still owes. `inventory/state_natives.csv` carries every claim with its
instruction.

**Reproduce.** `make state-code` (one read of the 18 packages' export tables; no boot, no Ghidra). `make state-natives SG1_DUMP=...` for the runtime half.

## U20. The two switch censuses join arm by arm -- answered: the key was the classifier, and the seven bounds fill in

**Observed.** `inventory/switch_operands.csv` counts a switch's arms by scanning the top-level tokens forward and
stopping at the next `Switch`, and `inventory/jump_branches.csv` follows each `Case` operand's chain, which is
`execSwitch`'s own reading. The scan is a scan, so its seven `nested-switch` rows were a lower bound while the chain
is exact everywhere (**193** of the 200 lists end on their `0xffff` terminator, **0** end with no list at all).

**What blocked the join was the key.** The scan keyed a site by the export's **immediate outer**, the chain by the
class it walks to: `UWindow.u`'s four `KeyEvent` exports are two class-owned (`WindowConsole.KeyEvent`,
`UWindowRootWindow.KeyEvent`) and two state-declared (`WindowConsole.UWindow.KeyEvent`,
`UWindowRootWindow.UWindows.KeyEvent`), so the immediate-outer key filed the state bodies under `UWindow` and
`UWindows` -- names that read as classes -- while the owning-class key merged each pair into one slot, and the two
files answered **2** functions for one and **1** for the other. Both artifacts carry `path`
(`uscript-dis.export_path()`) now, and `tools/switch-join.py` joins them on `package`+`path`.

**Measured.** The join is complete: **200** sites over **174** functions against **200** lists, **193** agree on the
arm count, **4** are lower bounds the chain fills (**+12** arms: `UDebugMenuBar.MenuItemSelected` 1->7,
`UWindowConsoleClientWindow.Notify` 1->3, `UWindowRootWindow.UWindows.KeyEvent` 1->3,
`WindowConsole.UWindow.KeyEvent` 1->3), **3** lower bounds the chain confirms were already whole
(`UDebugMapListCW.Notify`, `UDebugVideoClient.Notify`, `WindowConsole.KeyEvent` -- a single-case switch whose nested
switch sits in the arm's body), and **0** disagree, **0** unpaired. The scan's **832** arms plus those **12** equal
the chain's **844** exactly, so no site's count moved for any other reason.

**What to read.** Take an arm count from `inventory/switch_join.csv`'s `chain` column (equivalently
`jump_branches.csv`'s list size minus its terminator); the census's `cases` column is exact except on a
`nested-switch` row, and the join names those.

**Reproduce.** `python3 tools/switch-join.py -o inventory/switch_join.csv --write-doc docs/BYTECODE.md` -- no dump,
the two committed censuses are its only input; `--check` re-derives the join, byte-compares the artifact and fails on
a `differ` or `unpaired` row or on a broken arm identity.
## U21. Where a `Case`'s arm body ends, and where the `switch` itself ends -- answered: the chain's next case, the offset the breaks agree on, and the source's own labels

**Observed.** `inventory/switch_join.csv` settles how many arms a list has, and `inventory/jump_graph.csv` settles
where a jump lands, but nothing in the corpus said **which statements belong to one arm**: a `Case` token carries its
own value expression as a child and the arm's code follows it with no marker at either end, so the only rule available
was "up to the next `Case` token" -- which a nested switch breaks, since its cases are `Case` tokens inside the arm.

**Measured.** `tools/switch-arms.py` (`make switch-arms`; `inventory/switch_arms.csv`, one row per arm, per `default:`
body and per list) walks the same 11,687 payloads the jump graph does and takes the boundary from the chain: an arm is
the statements between its `Case` and the **next `Case` of the same list**, and the `0xffff` terminator case's own body
is the `default:` arm. **200** lists hold **844** arms with **2,919** statements and **200** `default:` bodies with
**145**; **18** bodies carry a `Switch` of their own, which is exactly the population a forward scan would cut short.

**There is no compiler prefix in front of an arm.** The first reading assumed a `JumpIfNot` "guard" the compiler emitted
at the head of every arm; it held for 16 of `Engine`'s 272 arms. `PlayerProfile.SetCategoryVolume` opens `case 'Music':`
with `JumpIfNot { NotEqual_FloatFloat }` and its shipped text spells that arm as `if (MusicVolume != NewVolume) {...}`,
while `TestInfo.TestSwitch` opens `case 0:` with a bare `Assert` -- the first statement of an arm is the source's, so
the body starts at the case token and **110** arms happen to open with an `if`.

**How an arm leaves, and where the switch ends.** **628** arms end in a `Jump` that lands on their list's end (a
`break`), **0** in a `Jump` that lands elsewhere (a `continue`), **2** in a `Jump` whose target is *behind* it -- a
loop's own back edge, so the arm runs on into the next case's code once the loop ends -- **164** in a `Return`, **2**
stop with no jump in the middle of a list (so they run into the next case's code) and **8** stop as their list's last
arm (so they run into the `default:` body). Because the `break` jumps of a list all land on one offset in **169** of
**200** lists, that offset is the switch's own end and it bounds the `default:` arm; **0** lists split across two
offsets and **29** carry no `break` at all, so their extent stops at the script's end rather than at a measured one.
One `Return` operand arrives as a trailing token of its own (`Return` then `LocalVariable bResult`), so the arm's
last *statement* is the `Return` and the operand is put back before the exit is read -- the two
`InsertInPlaylist` arms.

**What to read.** An arm runs from just after its `Case` to the next case of its list -- never to the next `Case`
token, and never to its `break`. Its exit kind is a column (`end`), and the switch's end is its list row's `end`
(every `break` of the list lands there). The **844** arms are the join's own total and the **40** empty arms are
`jump_branches.csv`'s `empty_arm` row, which `--check` asserts without the dump.

**Reproduce.** `make switch-arms` (one read of the 18 packages, 1.9 s; no boot, no Ghidra), then
`python3 tools/switch-arms.py --check --check-doc docs/BYTECODE.md` from the two committed censuses alone.

**One negative, so the next session does not spend a run on it.** The `// End:0x3E` / `// End:0x97` comments that sit
in `~/sg1/work/UnrealScript` next to a `case` and a `break` read like the compiler's own offsets for exactly these
extents, but they are not the build's: the shipped `ScriptText` of `PlayerProfile` carries **0** of them, so they are
Sg1Tool's decompiler output. An offset oracle has to come from the text's own `case` bodies, not from that tree.

**Answered from the source, arm by arm (2026-11-17).** The "offset oracle has to come from the text's own `case`
bodies" line is now measured rather than named. The arm census carries each `Case` token's own value expression
(`label_kind`/`label`: **417** `ByteConst`, **189** compact int, **143** `StringConst`, **36** `NameConst`, **59** an
expression), and `tools/text-switches.py` (`make text-switches`, `inventory/text_switches.csv`) reads the shipped
source's switches against it: **848** `case` labels in the text against **844** arms, **133** of **136** classes
exact, **323** arms matched by value and **464** by position (symbolic constants only, counted apart), **772** of
**787** matched arms leaving the way the token stream says, and **38** of the **40** shared `case A: case B:` bodies
spelled with no body. The **12** arms that stop with no jump are the question this entry left open and they split:
**eight** end their source case with no `break`/`return` too -- the fallthrough is the source's, so a decompiler must
render it as running into the next case's statements -- and **two** (`StreamPlaylistManager.InsertInPlaylist` arms 1
and 2) the note read as a text/bytes divergence where the source **returns** (both readings are corrected below).

**Answered: the last fifteen were four reader defects, and no arm disagrees (2026-11-17, second read).** The
per-function diff the previous note asked for was run, and it settled every one of them without a single case of
"text the package did not compile". The two readers each had two defects:

* **the text side's last statement** was cut on a `;` or a `:` *inside a string literal* -- `return ".m3u;.pls;.b4s";`
  and `return "Quicksave: Current";` -- which is six arms (`StreamBase.ConvertToFileType` three,
  `SavedGameInfo.GetTypeString` three). The cut is searched in the literal-blanked buffer now;
* **the text side's label list was flat**, so an arm whose body opens a nested `switch` ended at that switch's first
  inner case and its own `break` read as a fallthrough: five arms (`UWindowConsoleClientWindow.Notify` three, and
  `UDebugMenuBar`/`UDebugMapListCW`/`UDebugVideoClient`'s `Notify` one each). A label belongs to its innermost
  `switch`, and the join is per **site** -- twelve functions carry more than one `switch`;
* **the text census was case-sensitive** on `switch`, while UnrealScript folds keyword case and this build spells
  `Switch(Role)` in `Actor.DisplayDebug`: nine `switch` keywords and five functions' label groups were invisible, so
  `text_switch` was 191 and is 200;
* **the arm census read a loop's back edge as a `continue`** (`elsewhere`): `StreamPlaylist.HandleDebugExec`'s
  `scripttags` arm jumps 150 -> 118 and `StreamPlaylistManager.HandleDebugExec`'s `lists` arm 250 -> 188, both
  *inside their own body*, so those arms run a `for` loop and do not leave by that jump. The census has a `loop`
  kind now;
* and **the `InsertInPlaylist` pair is not a text/bytes divergence**: those arms' last two tokens are `Return` then
  `LocalVariable bResult` -- the return's operand, which `dis_parse` hands over as a sibling -- so the arm ends on
  its `Return` exactly as the source says. The previous note's "two arms are a divergence" is withdrawn.

**Measured after the corrections:** **789** of the **844** arms find a `case` label in their function's text (**323**
by value, **466** by position inside an all-symbolic block, **55** by neither), and **789 of 789** leave the way the
source says -- `break` to `break;`, `return` to `return`, a loop's back edge to a `for (...)` body, the shared
`case A: case B:` body to an empty case (**38** of 40). The break-less arms are **10** (2 into the next case's code,
8 into the `default:` body) and **8** of them end their source case with no `break`/`return` as well. What is left is
not a disagreement but a limit: the **466** positional pairings rest on an inferred label order, and the **55**
unmatched arms have no exit comparison at all. `--check` on both tools is dump-free, and the page's block is rendered
from the artifact by `--check-doc`.

**Answered: the join is closed, 844 of 844 arms, and the last eight were five readings (2026-11-28).** The residue
this entry left -- 8 arms with no label and 5 exits disagreeing -- was not a population of text the package did not
compile. Each one was a reading the join had not made: a `case` label folds through the enum its **own class**
declares (`TriggeredScript`'s `ETriggerType` is re-declared by another class at different ordinals; the bare
`SG1_TEALC`/`SG1_JACKSON` are `InteractionType` members in `CommandInterface`, where the class declares that enum
beside `TranslationUser`), a label inside a **dead build-guard part** is not a label of this build
(`SGMenuInteraction.KeyEvent`'s `#ifdefPS2` `IK_Tab`, `WeaponZoomInteraction.KeyEvent`'s `IK_Joy1`), a **`state`
body's** function is a second body the bytecode names apart (`WindowConsole.KeyEvent` 3 arms,
`WindowConsole.UWindow.KeyEvent` 14), a **block comment nests** in this text (`TeamVoicePack`'s commented-out
`PlayerSpeech`, 24 labels in 6 classes), and an **expression-valued arm** pairs with the one symbolic label its list
has left (`case ConsoleHotKey:`, 2 arms, counted as positional). The artifact now reads **844** `case` labels for
**844** arms, **136 of 136** classes exact, **0** unmatched, **844 of 844** exits agreeing, **0** ambiguous members,
and the tool's `--check` self-test holds each new rule on a synthetic body (a nested comment, a guarded label, two
class tables for one enum, two `state` bodies, a directive-only case body) without the dump.

## U22. The `else` census agrees with 99.0% of the functions that carry an `else` -- answered: the guards, the empty blocks and the landing rules close the text-ahead side, the 26 arms left are block-bodied `continue`s placed per function, and the 3 `other` sites are an `else`'s own body

**Observed.** `tools/text-branches.py` counts a class's live `else` keywords and pairs them with
`inventory/jump_branches.csv`'s arms per class: **881** of the **967** joined classes agree on the count
(**91.1%**), 49 spell more and 37 fewer. A class agrees only when every function in it does, so the figure falls
with a class's size and says nothing about *which* function it misses -- and the page read the **989**-term
surplus as "the shape of a class whose shipped text is a different revision", which a per-class count cannot
establish.

**Measured.** The same join one level down (`--functions`, `inventory/text_branch_functions.csv`) pairs each
function's own body with its own arms and `JumpIfNot` tokens. **5,736** functions are on both sides: the `else`
count is equal on **5,655** (**98.6%**), but **3,668** of those have no `else` on either side, so on the
**2,068** that carry one at all the agreement is **1,987 (96.1%)** -- **59** functions short of the record
(**89** arms), **13** ahead (**17** keywords) and **9** with no arm at all. The **881** agreeing classes are
exact on **all 3,631** of their functions, so their net of zero is no near-miss at all rather than a population
of texts from another revision. The condition-term model is exact on **5,634 (98.2%)** functions against 84.8%
of classes, and the operator test is clean where the operators are: **96.8%** exact with `&&`/`||` in the
function, **99.0%** without -- a class-level version of that test lumps every function of a class with one `&&`
anywhere.

**226 of the 315 shortfall arms were a loop `break`, and the `else` rule could not tell.** An `if`/`else` and an
`if (X) { ...; break; }` both compile to `JumpIfNot <else>` + `<then>` + `Jump <end>`, so the arm census read a
then-arm that leaves its own loop as an else the text does not spell. `tools/jump-branches.py` now asks two
questions of the region the trailing `Jump` skips and files either as a `leave`: does it hold a backward `Jump`
whose test begins at or before the condition (a `for`/`while` back edge, **170** arms), or does the `Jump` land
on the `IteratorPop` statement itself (a `foreach`, which has no `Jump` back edge, **56** arms)? Both rules were
accepted on the join rather than by eye: **0** of the 5,613 functions whose `else` count already agreed contain
an arm either rule reclassifies, and **0** of the 13 surplus functions do, so neither rule moves a population
that was already right. The shortfall falls from 315 arms in 229 functions to **89 arms in 59**, and the class
count from 122 fewer to **37**.

**The 709-term surplus is a population sum (re-read 2026-11-28).** **773** of the terms sit in state code outside
every function body (the class count adds them to the functions' own), **-64** are inside the joined functions'
bodies (net of 0 functions ahead and 56 behind), and the branch census leaves **0** `JumpIfNot` tokens without a
row: 773 - 64 - 0 = 709. The **11** that used to sit in that subtraction were the empty then-arms, which
`tools/jump-branches.py` now writes as rows (`site_rows`, one row per resolved token, `rows` = `jumpifnot` =
**17,469**); they left the in-body net and the subtraction in the same step, which is why the class-level surplus is
the same number either way. The page sentence that read the surplus as a class whose text did not compile is
corrected in place.

**What is not a join hole (re-read 2026-11-28: all of it).** **31** of the **31** text-only bodies (a body the
record has no jump for at all) sit inside an `#ifdef...#endif` guard -- this build's PS2 branch, which the package
never compiled. `#ifdefPS2` spells the directive with no space, so a `#ifdef\b` pattern finds none of them, which is
why the first reading called them functions the join had lost. The three that were a join question
(`C4Mission._DrawScorch`, `C4Prop._DrawScorch`, `Ammo.UsedBy`) were bodies whose only `JumpIfNot` is an empty
then-arm: the jump lands on the statement immediately after it, so the arm census opened no arm and the branch
artifact dropped the row. With that row written the three pair with their own record and read `agree` on both
counts, `text_only_live` is **0**, and no text-only body carries an arm the join failed to place.

**What it does not settle: the `continue` arm, which is the same two tokens as an empty then-arm.** The 89 arms
that remain are `if (X) continue;` -- a then-arm that is a single `Jump` onto the loop's own increment, which is
token-for-token what `if (X) {}` over an `else` emits. `MasterServerGameStats.Logf` is that second shape in this
corpus (its then-block is a comment), so the shape cannot be reclassified from the stream at all: **66** of the
89 look like the `continue`, and the only reading that separates them is the shipped text's own `else` count,
which is the other half of this join rather than an independent arbiter. What is left is therefore a limit of
the stream, measured, and not a revision question: the earlier "more arms than the text spells" population was
the arm census's own reading, not the text's.

**And the text's guards are what the one-sided population was (measured 2026-11-17).** The 13 surplus functions
(**17** keywords) were never a revision question: the text carries the source's own build guards, and
`tools/text-branches.py` evaluates them now. With `XBox` and `DEBUG` defined and `PS2`/`PC` not -- the set the
join *selects*, because it is the only one of eight that breaks no function that agreed on the raw count --
**62** of the corpus's own `else` keywords sit in a part this build never compiled, and four more sit in an
`else { }` block, which has nothing to skip and so no arm. Excluding both, the per-function agreement is **5,677
of the 5,736** (**99.0%**), **2,000 of the 2,059** functions that carry an `else` at all (**97.1%**), **0**
functions spell more `else` than the record has arms, **0** spell one in a body with no arm, and the **59**
remaining are all the record's -- of which **56** have a gap no larger than the body's own `continue` count and
**3** do not (`GameInfo.ParseLoadingHint`, `GUIComponent.MenuStateChange`, `CommandInterface.TestTraceActors`,
named because a `continue` does not explain them). The text-only population resolves the same way: **31** of the
**34** bodies carry no compiled branch text, and the remaining 3 are named in `docs/BYTECODE.md`. What this does
*not* settle is unchanged and now bounded by a count rather than a shape: 59 arms of a `continue`-vs-empty-then
ambiguity, which no stream reading separates.

**The class-level `more` population is the state code, and its arms are in the `State` payloads (measured
2026-11-17).** The remaining one-sided class count (**34** classes spell more `else` than their `Function` arms)
was never a text revision: **252** of the keywords sit outside every function body, in `state` blocks -- the
population `tools/text-branches.py`'s `fn_state` counts and the per-function artifact cannot see. The branch
census walks `Function` exports only (`tools/jump-census.py` skips every other class), so those keywords had no
arms to be compared with. `tools/state-code.py` now classifies each state's own jump graph with
`tools/jump-branches.py`'s rule, mapping the widened operands back to payload offsets: the **166** walked states
carry **610** `JumpIfNot`, and they split into **252** `else` arms and **358** straight `if`s with **0** empty,
**0** leave and **0** expression -- and on the **120** states whose text block and walk both exist, the text's
`else` count equals the arm count on **all 120**. So the class figure is a scope mismatch, not a disagreement:
read at the scope both sides are counted on (in-body keywords against `Function` arms), **928 of 967** classes
agree (**95.97%**), **0** spell more and **39** fewer (`verdict_fn` in `inventory/text_branches.csv`); the four
of the old 34 that stay short are the function-level `continue` gap, not state code.

**Three more loop shapes moved out of the `else` population, and the join accepted all three (measured
2026-11-17).** The 89 remaining shortfall arms were called a `continue`-versus-empty-then ambiguity; two of the
three functions named as beyond a `continue` were instead shapes the `leave` rule could not see. A `break` out of
a **`do…until`** (`GameInfo.ParseLoadingHint`, 2 arms) skips a body whose only back edge is the bottom test, a
`JumpIfNot` rather than a `Jump`; a `break` out of a **`switch`** (`GUIComponent.MenuStateChange`, 1 arm) leaves
the switch and reaches no loop test at all -- its landing is the statement right after the case list's `0xffff`
terminator; and a `continue` onto a `for`'s increment (`Engine.TestInfo`'s two test functions) lands past the
trailing `Jump`'s target, where the back edge begins rather than inside what the arm skips. All three are now
`leave` rules, and each was tested as the others were: **0** functions whose `else` count already agreed with its
text contain an arm any of them reclassifies, and **0** of the 22 the guards explain do. The `else` arms go
**3,821 -> 3,816**, `leave` **226 -> 231**, the shortfall **89 arms in 59 functions -> 84 in 55**, and the one
function still beyond its `continue` count is `CommandInterface.TestTraceActors` (2 against a gap of 3).

**The last arm a `continue` could not explain was two landings, and the shortfall is 26 arms in 21 functions
(measured 2026-11-18).** `CommandInterface.TestTraceActors` was the one row whose gap (3) exceeded its `continue`
count (2), and it was the census's reading rather than the text: the body spells 7 `else`, 2 `continue` and 2
`break`, the census read 10 arms, and three of them are `continue` sites -- `01f4` and `0288` land on the loop's
increment block (`02d3`, an `AddAdd_Int`) rather than on the back edge, and `0213` reads as an else only because
the last statement before its target is the *nested* `if (!bAimedAtHitObject) continue;`'s `Jump`. Two rules close
it, both scored on the join (0 arms moved in any of the 5,681 functions whose count already agreed, 0 in the 22
the guards explain): a then-block never reaches past its own else (1 arm), and a single-`Jump` then-arm that lands
on a `for`'s increment block is a `continue` (57 arms). `else` **3,816 -> 3,758**, `leave` **231 -> 289**, the
shortfall **84 arms in 55 functions -> 26 in 21** with **0** functions beyond their `continue` count, class
agreement **915 of 967** (**94.6%**), function agreement **5,715 of 5,736** (**99.6%**, and **99.0%** of the
2,041 that carry an `else` at all).

**The 26 arms are placed on the statements they belong to (measured 2026-11-18, and the entry is answered).**
`if (X) { …; continue; }` is the shape the landing rules cannot read, because their test is that the then-arm *is*
the single `Jump`; a block-bodied continue writes that `Jump` at the end of a longer arm, so the arm reads as an
`else` the text does not spell. `tools/text-branches.py` now splits every compiled `continue` in a body by its
then-block -- **bare** (the whole then-block, 63 of the corpus's 95), **block** (statements in front of it, 29) or
**other** (not a then-block's last statement, 3) -- and pairs the block count with the shortfall per body in
`inventory/text_branch_functions.csv`'s `continue_place` column: **18** of the **21** short bodies carry exactly
one block-bodied continue per arm (`BotBase.setnextenemy` 3/3, `TransportRings.ringsmove` 2/2), **2** carry one
site more than arms (`B4SParser.parselines` 2/3, `StargateVoicePack.getsquadnumspeeches` 2/3 -- that site's own
arm reads as an `if`, its `Jump` landing on the jump's own target), and **1** carries none
(`CoopPlayerPanel.timer`, an `else if` chain whose header arm the text spells with one `else` keyword). So the
residue is placed rather than bounded: the 26 arms are 26 `continue` statements, and no function spells an `else`
the record has no arm for. What is left is a spelling question the stream cannot answer -- where the skipped region
is the loop body's tail, `if (X) { …; continue; } B;` and `if (X) { …; } else { B; }` are the same program -- which
is why the text is the only oracle and why the join is quoted per function.

**The three `other` sites are an `else` arm's whole body, and no `switch` arm carries a `continue` (measured
2026-11-18).** The bucket with no name was not "a loop body's own or a `switch` arm's": `tools/text-branches.py
--continue-sites` (`inventory/continue_sites.csv`, one row per site: package, class, function, declaration, offset,
line, then-block form, construct, enclosing loop) names all **95** `continue` statements, and the three `other` are
`else continue;` twice in `AccessControl.checkippolicy` (lines 413 and 452) and `else { continue; }` once in
`VoiceSelector.searchvoices` (line 113) -- each the whole body of an `else` arm inside a `for`. `if (X) y; else
continue;` compiles exactly as `if (X) y; else z;` does, so the arm is the else's and no then-arm opens: that is why
the count never moved the shortfall. The construct column has no `switch-arm` row at all, and the join is confirmed
from the bytes and from the text: `inventory/text_switches.csv`'s new `text_continue` column is empty on all **789**
matched arms, the block census (`switch_continue`) finds **0** `continue` statements inside any `switch` block in the
shipped text -- `default:` bodies included -- and the arm census's `elsewhere` row (an arm leaving by a jump landing
off its list's end, i.e. a `continue`) is **0** of 844. The two functions whose `continue`s sit next to a `switch`
(`GUIMultiComponent.mapcontrols`, `CommandInterface.executescriptcommand`) have them outside every block. So a
`switch` is opaque to `continue` in this build, and the lower-bound question the previous session left open is
answered at zero rather than argued.

**Reproduce.** `make text-branches` (needs the dump) writes both artifacts and both generated blocks;
`make continue-sites` writes the site artifact; `python3 tools/text-branches.py --check-functions` re-derives the
five per-class identities, the two corpus counts and the `continue` split (four counts of one regex, and the
`continue_place` verdict recomputed from two of them), and `--check-continue-sites` holds the site artifact to the
per-body counts (every bare/block site inside a then-block, no `other` one, every site inside a loop, offsets
increasing) -- both from the committed files with no dump, and both run in `make ci`.

## U23. A text declaration names an operator by its symbol, the build names the record by the composed name — answered: the composed name is the export for 2 of 2 bodies, and five name-keyed censuses read it

**Status.** **Answered 2026-11-18**, no boot: the composed name *is* the export of the same class for **both**
bodies, so the join was name-keyed after all — what was missing was the name, on the text side, and one spelling of
it in the shared composition rule.

**Observed (as the entry stood).** `tools/class-text-bodies.py`'s rule reads the operator family's spellings — a
priority in parentheses (`operator(24)`) and a **symbol** as the declared name (`==`, `$=`, `>>>`) — so the two `==`
bodies `Engine.MaplistRecord` writes are declarations with bodies (**49** and **347** bytes) instead of code inside
no declaration at all (`docs/PACKAGE_SCRIPT_TEXT.md`). What they could not do is join the stream: the bytecode side
keys a function by the name the package exports, and `Engine.u` exports those two bodies as
`EqualEqual_KeyValuePairKeyValuePair` (**69**-byte payload) and `EqualEqual_MapItemMapItem` (**182**) — the
compiler's own composed names, the same transform `tools/native-operators.py`'s `compose()` already implements for
the 97 `native` operators. The text said `==`, the record said `EqualEqual_MapItemMapItem`, and the join is
name-keyed, so `inventory/text_branch_functions.csv` held one text-only row with **6** condition terms and no
record.

**What would settle it.** Compose the record name from the declaration's operand types — they are in the text,
`( MapItem A, MapItem B )` — and make every join that keys a function by name read it: `text-branches`' function
join, `text-switches`' arm keys, `text-stubs`' export lookup, and the graph's own script identification. The
measurement that says the rule is right is that the composed name is an export of the same class for **both**
bodies, and that the branch census's own record names the condition terms the text spells.

**Measured.** `declared_name()` in `tools/class-text-bodies.py` reads the parameter list of a declaration whose
keyword is `operator`/`preoperator`/`postoperator` and calls `tools/native-operators.py`'s `compose()` — one rule
for the 97 `native` records and the two bodies, so the two censuses cannot spell a record differently — falling
back to the declared spelling when the symbol or a type is unmeasured. Both compose, and both composed names are
`Function` exports of `Engine.MaplistRecord` (`inventory/class_text_bodies.csv`'s `operator_composed` = **2 of 2**;
the row keeps the declared symbol in its `keys` column and the page prints both).

* **One defect in the shared rule, found by the second body.** `compose()` title-cased a type the table does not
  name, and a **qualified** operand reaches it as `GameInfo.KeyValuePair` — `title()` spells that
  `Gameinfo.Keyvaluepair`, which `Engine.u` does not export. `suffix()` takes the last dotted segment and then the
  table's suffix (or the spelling the declaration used), so the keyed overload composes
  `EqualEqual_KeyValuePairKeyValuePair`. The control is the population that already worked: over the 97 `native`
  declarations **no composed name moves** (every operand type of theirs is in the table), so this is a correction
  and not a change of rule.
* **What the joins say.** `inventory/text_branch_functions.csv`: the text-only row is gone — `Engine.MaplistRecord.
  EqualEqual_MapItemMapItem` is **6** condition terms against **6** `JumpIfNot` (4 `if` + 2 `for` in the text, 5
  `if` + 1 `leave` in the record) with `term_verdict` **agree**; `both` **5,736 → 5,737**, text-only **35 → 34**,
  record-side functions **5,737 → 5,738**. `terms_outside` stays **773** — the six terms were already inside a
  body, so what the composition buys is the record side of the row, not a term moving between buckets (the entry's
  earlier phrasing on that point is corrected here).
* **The corpus totals.** `inventory/jump_branches.csv`: `JumpIfNot` **17,463 → 17,469**, `if` arms **13,405 →
  13,410**, `leave` **289 → 290**, `else` **3,758** and empty arms **11** unchanged (the operator body has no
  `else` arm), scripts with a branch **6,095 → 6,096**, `Jump` tokens **6,173 → 6,176**. `inventory/text_branches.csv`:
  classes whose term count is exact **835 → 836** of 967 (**86.3% → 86.5%**), the `&&`/`||` ones exact **422 → 423**,
  and the class-level surplus **715 → 709** — the six terms the class text already spelled and the record now shows.
* **The graph needed its own rule, because the *code header* keeps the source's spelling.** A `Function` payload's
  header names the declaration as the source wrote it (`==`) while the export carries the composed name, so
  `tools/jump-graph.py`'s `last == exp["name"]` guard refused the body. The exception is keyed on the tail's own
  `FunctionFlags` word (`Operator` `0x1000`, the word `tools/function-flags.py` reads) **and** on the header being a
  symbol, so it cannot widen to a function whose header merely disagrees with its export. **27** operator records
  pass that test over the eighteen packages — the **2** compiled `Engine.MaplistRecord` bodies and **25** `native`
  operator records — and only **1** of the 27 carries a jump, which the census keeps apart (`operator_headers`
  **27**, `operator_jumps` **1**) so a record count is never quoted as a population of branches.
* **What the graph gained.** `inventory/jump_graph.csv`: edges **23,778 → 23,787**, scripts with a jump **6,127 →
  6,128**, statements **96,193 → 96,283**, reachable **91,977 → 92,065** (95.62% either way), unreachable **4,216 →
  4,218**. The walked body is the 150-byte `EqualEqual_MapItemMapItem`: **19** nodes, **9** jumps (**6** `JumpIfNot`
  + **3** `Jump`) over **18** statements. The other compiled body, `EqualEqual_KeyValuePairKeyValuePair`, walks with
  **3** nodes and **0** jumps, and the 25 `native` stubs carry none either, so neither adds an edge or a branch row —
  which is why the count moved by nine edges and one script-with-a-jump, not by 27 scripts.
* **Two readers, one rule.** `tools/jump-census.py` identifies payloads independently of the graph and `make ci`
  cross-checks the two artifacts; left alone it answered 23,778 against the graph's 23,787 and the gate failed on
  eight keys. It now applies the same flag-and-symbol exception, so the cross-check keeps testing the corpus rather
  than the difference between two rules.
* **The joins with nothing to move are recorded as such.** `text-switches` keys its arms by the same composed name
  and **no artifact row moves** (neither operator body holds a `switch`); `text-stubs` resolves the two bodies as
  their class's export instead of naming no export; `inventory/break_sites.csv`'s row becomes
  `Engine.MaplistRecord.equalequal_mapitemmapitem`, still the one `break` in a `for`.

**Residual.** The composition is only as good as the declaration's parameter list: a symbol or an operand type the
tables do not name keeps the declared spelling (measured: none of the 99 text+native declarations). The other
direction — a *bodied* declaration that names no export at all — is not this entry's and is not measured here; the
stub census's body-side counterpart is named in the PLAN note as the next read.

## U24. A state header has five spellings and the four readers of it disagreed — answered: one rule reads 554 blocks, and every reader in the tree now takes it

**Status.** **Answered 2026-11-18**, no boot. The scope detector was the half that was wrong, not the export
walk: the packages' `State` -> `Function` chain already carried the records, and a declaration written inside a
block the reader missed was keyed to the class's own level, where no `Function` of that name exists.

**Observed (as the entry stood).** `inventory/text_stubs.csv` counted **292** bodied declarations its
`export_resolver` answered nothing for (`body_no_export`), concentrated in `Engine.Mover` (**24**),
`StargateGame.BotEnemy` (**20**) and `Engine.PlayerController` (**14**), and a sample read as state members
(`AmbientCreatures.HerdAnimal.Trigger`, `BeginState`, `NotifyLanded`) that the rule placed at class level.

**The measurement.** Over the same **2,319** class texts the four state-header readers read **424**
(`text-stubs`' own `state Name {` pattern), **457** (`ai-states`, also `ai-state-body`, `state-exports`; `auto`
but no parentheses and no modifier word), **526** (`uscript-dis`; a brace required in one run after the name -- so every `state X extends Y` header read
as no block at all, and five of the 526 name nothing)
and **554** blocks under one rule that accepts every spelling the corpus uses. All **554** brace-match with the
`{` on the header's line or the next one, which is the control that separates headers from statements: a
prefix-only pattern also matches `stateTime += DeltaTime` and then takes the next brace it finds, which is how a
first cut of this rule read 589.

**What it moved.** `inventory/text_stubs.csv`: `body_no_export` **292 -> 38**, and every one of the 38 is written
inside a preprocessor block this build does not compile (`#ifdef pc` **21**, `#ifdefPS2` **17**; **5** of them in
a state block, the rest at class level), so no live text declares a body with no record behind it. The same rule
settles the class-over-state preference the page documented: stubs naming no export **11 -> 0**, state-owned stubs
**227 -> 254**, class-owned **668 -> 652**, and the **12** mirror-case rows that read a state's declaration with
the class's body are gone (bodied stubs **15 -> 3**), because a state's bodyless declaration now takes the
state's own empty script. `inventory/class_text_bodies.csv`: `state_declarations` **251 -> 278** (over the classes
that ship a comment), distinct state names **290 -> 317**, state labels **61 -> 63**.

**The AI census was the second reader substituted, and it changes a published claim.** `tools/ai-states.py` carried
the 457-block copy (an `auto` prefix, an optional numeric `state(n)`, and a case-sensitive `state` whose brace had
to be on the header's line), and everything AI read through it: `ai-state-body.py` walked its spans and
`state-exports.py` diffed its names. Keyed on `class-text-bodies.state_declarations` the controller tree reads
**165 states over 36 classes**, not 151 over 32 -- `BotEnemy` **41**, `BotRep` 4, `BotBase` 5, `BotLite` 5,
`ScriptedController` 2, exactly the class record's counts -- with **237** labels (216), **203** sleeps (189) and
**115** class-level `GotoState` calls (127, because fourteen dispatch sites are inside a state after all).
`docs/systems/AI.md`'s "four names declared by no class's text" (`GetInFormation`, `MoveInFormation`, `TakePoint`,
`WaitingForFormation`) and "four whole classes only on the export side" (`Birds`, `CirclingBirds`,
`MigratingBirds`, `TransientAmbientCreature`) were both the capital `State` spelling: they are declared.
`inventory/state_exports.csv` flips direction -- **0** states declared by no text (was 14), **7** exports carrying
no function child -- and a new `exported` column keeps the two directions apart, because the entry's own "6 names a
text declares and no export carries" turned out to be those childless exports mislabelled, not missing objects.
`ai_state_bodies.csv` gains the 14 bodies (**1,533** own statements against 2,619 in 628 overrides), and
`state_entry.csv`'s text-side census rows move with it (151 -> 165 states, 107 in-state sites).

**The last three copies are substituted, and each moved a number it owned.** `tools/text-branches.py`'s `STATE`
read **513** blocks of the same 2,319 texts (it wanted `state` at a line's start, one optional `auto`, and the name
on the header's own line; 516 raw, three of them declarations a comment disables) and now reads **554** through the
rule, with that pattern kept as a control column (`state_blocks_local`). Its `else` buckets do **not** move --
`fn_state` 252, `fn_state_label` 118, `fn_state_nested` 134 -- because the **41** recovered blocks carry no `else`,
which is what makes the old shortfall a loss of *shape* and not of keywords. `tools/state-code.py` called the same
pattern for its per-state text join and moves with it: joined states whose text spells label code **120 -> 125**
(`Engine.Mover`'s `BumpButton`, `TriggerAdvance`, `TriggerControl`, `TriggerPound`, `TriggerToggle`), their
keywords **843 -> 862**, `arm_join_states` **120 -> 125** with `arm_join_equal` still **125** (every joined state
spells exactly the arms its payload compiles), label-table entries the text spells **146 -> 159**, and states with
a walk and no label keyword **37 -> 41**. `tools/uscript-dis.py`'s copy read **526** runs (**518** of them
brace-matched a block under the old `state_spans`, five naming nothing) -- and the `{`-in-one-run rule is why the two
"declared twice" anchor keys existed at all: `Engine.Mover.SelfTriggered` and
`StargateContent.HaakenWeaponShield.IsReady` are each declared class-level *and* again inside
`state() TriggerOpenTimed extends OpenTimedMover` / `state Downed extends Idle`, headers that pattern could not
read, so the state's copy was keyed at class level and the key was dropped as a duplicate. With the rule the
anchor reads **471 anchored payloads, all at +16 and all walking, 83 state-owned, 0 doubled**, against
**466 / 466 / 80 / 2** for the local pattern (docs/BYTECODE.md's *five rules* paragraph carries the pair).

**No reader shapes the header itself now.** The last copy was `tools/console-commands.py`'s `STATE_RE` (a line
scanner: `auto`/`simulated`/`final` only, a state closing on a column-0 `}`) attributing `exec function`
declarations in the extracted tree; it reads `state_declarations` on the **packages** and its state halves moved
from 37 declarations over 16 scopes to **58 over 26** (`inventory/console_commands.csv`: 363 declarations, 47
scopes, 494 rows). The substitution's larger finding was the corpus: the tree is a reconstruction that reflows and
drops declarations, and it also hides the `exec final function` spelling -- 15 commands the artifact used to file as
"`Exec` with no declaration".
`tools/decompiler-gaps.py`'s `states` pattern is **not** a copy of this rule -- it counts the reconstruction under
`$WORK`, a different corpus, so it is a control on the decompiler, not a reader of the packages. A declaration that
sits in a live block and still names no export is now a population of zero, so the next question is not a scope
one.

**Answered for the last reader: `text-switches` also took the one rule (2026-11-29).** The switch census carried its
own plain, case-sensitive `state Name {` pattern and read **429** of the same **554** blocks over the same 2,319 class
texts, so **1,318 -> 1,695** function bodies were attributed to a state; the 125 it missed split (overlapping) into
**56** spelling `State`, **34** opening with `state()`, **36** carrying an `extends` clause and **15** a modifier its
`auto`-only prefix did not cover. The reader now calls `state_blocks` and keeps its own pattern beside it as a census
row (`state_blocks` / `state_blocks_local`), so a regression to a private copy is a number in the artifact rather than
a silent re-count. No arm row moved: the switch join already keyed on the body, and only two bodies carry a state in
their bytecode path. The same walk corrected the switch count itself -- **312** `switch` tokens against **200**
statements, because **111** tokens name or compare the `int Switch` parameter and one is `AdminBase`'s
`exec function Switch( string URL )`; `docs/BYTECODE.md`'s switch section carries the correction and the two
`StargateMenus` pages whose case list is a block comment.

## U25. Where a state's own `GotoState` and `GotoLabel` calls live — answered: in the `State` payload, the entry census was walking `Function` exports only, and the label jumps join the text to the site

**Status.** **Answered 2026-11-18**, no boot. The entry census (`tools/state-entry.py`) walked `Function` payloads
and nothing else, so a `GotoState` written in a state's label block was invisible to it and `GotoLabel` (`0x0d`) read
as a token the build never emits. Both are in the state's own `State` export payload, whose walk
`tools/state-code.py` anchors on the payload's 22-byte record; the census reads both export kinds now and tags every
row with its `scope`.

**Observed (as the entry stood).** Over the 36 classes `inventory/ai_states.csv` measures, the text spelled **107**
in-state and **115** class-level `GotoState` calls against the bytecode's **86** and **120**, so the text read 6-16%
ahead and "the bytecode is the floor" was a claim about direction only. A previous run's uncommitted scan of the same
texts answered **219** where the census answered **222**, and the per-class diffs had both signs.

**The measurement.** A `State` payload is `<header><script><LabelTable><0x47><22-byte record>`; of the corpus's
**553** `State` exports **166** carry a label table and walk (`LabelTableOffset` != `0xffff`), and they hold **256**
`GotoState`-family tokens: **60** `GotoState` and **196** `GotoLabel`. So the corpus carries **1,067** sites rather
than 811 (**811** in `Function` payloads, **256** in state code), and the `GotoLabel` population is real --
**0** in any `Function` payload, **196** in state code, naming **36** distinct labels. The label token the branch
census had to count as a zero (`tools/jump-census.py`, which also walks `Function` exports) is the state code's.

The gap closes per place rather than per class. In the 36 AI classes the build carries **111** in-state entries
(**86** in a function the state declares, **25** in the state's own code) against the text's **107**, and **120**
class-level against the text's **119** (**115** literal, **4** computed). The text-ahead reading was the unwalked
half, not dead text: 86 against 107 reads as a surplus, 111 against 107 is a deficit of four.

**What it settles, and the residue.** **35 of 36** classes agree to the site; the one that does not is `BotScarab`
(**-1**), whose bytecode carries `DoBury` -> `GotoState('Buried')` in a function the shipped text does not declare.
The previous run's per-class diffs of both signs were `class_gotos` summed down the state rows (`BotEnemy`'s 40
class-level calls repeat on each of its 41 state rows and total 1,640); read once per class the deltas are one. The
**219** is withdrawn rather than carried: the same 36 masked texts measure **222** literal calls, **230** `GotoState`
tokens, **218** literal and **226** tokens with the null-name form set aside, **0** inside a preprocessor block this
build does not compile, and **11** qualified on another object -- so the scan that answered 219 differs from the
census in a way its own definition, which did not survive, hid.

**The labels' own join.** Answered in the same run, once `ai_states.csv` spelled the names instead of counting them
(`gotos_label_names` for the labels a state's `Goto('name')` calls name, `label_names` for the ones its body
declares): of the **165** states the text census measures, **101** spell a label jump and the build carries **183**
`GotoLabel` sites in exactly those states -- the text's **183** calls against the build's **183** sites -- and
**101 of 101** name the same labels as often as the text does, per state and per label. The **13** other sites were
states outside the `AIController` subtree (the guns' `NormalFire`, an engine `Mover`, a `Pickup`, `WillowWhisp`, the
ambient pawns) and they are joined now: the class carrying a site has its own `ScriptText` read for that state, so
**12** of them join (**12** calls against **12** sites) and the thirteenth, `Mover.TriggerPound`, is a divergence --
its text spells the `Open:` label and leaves through `GotoState` with no `Goto`, while its code jumps back to
`Open`. A jump's operand is a name the runtime can resolve: **196 of 196** land on an entry of their own state's
`LabelTable`; the table's entry point is the first byte of code in all **166** tables, `Begin` in **143** and the
source's statement name in the other **23**, with **6** tables carrying two names on that byte -- and **103** of the
**196** jumps name their own state's entry point, a loop back to the top. The entry-label half --
`GotoState('X','Label')`, **111** sites -- resolves through the class chain and then through the target state's own
`Super` for **103** of the **105** that name a literal state: the **4** timed `Mover` states are records whose
`Super` is `OpenTimedMover`, which owns the table, so their `Open` entry resolves one state over. The two that do
not are mechanisms, not residue: **1** call is spelled on another object (`Controller.GotoState('Wandering',
'KeepGoing')`, whose label belongs to the receiver's state) and **1** names a state no chain carries (`GameInfo`'s
`Dead`, whose `MPStart` label belongs to a state `GameInfo`'s own text never declares and no package exports).
State-level inheritance is a population, not a case: of the **387** record-only `State` exports **52** name a
`Super` state and **24** reach a table through it, which the class tree alone cannot show -- the text spells one of
them (`BotSG.InvisibleRest extends RestFormation`).

**The residue is named, and none of it needed a boot (same run).** Both entry labels that did not resolve are naming
problems rather than missing code. `GameInfo.StartMatch`'s `P.GotoState('Dead','MPStart')` sits in its
`NetMode != NM_Standalone` branch, so the state it enters is the receiver's: `Engine.Controller.Dead` **is**
exported -- a 50-byte `State` payload whose record reads `LabelTableOffset = 0xffff`, no table -- and its shipped
text is a bare block (`ignores` plus `PawnDied` and `ServerReStartPlayer`), so `MPStart` appears nowhere among the
**2,319** class texts except as this operand, while being an entry of `Engine`'s own name table. The compiler had no
label to emit, so the label never reached a table and the runtime lookup has a state and no entry name. The other
site is the same rule applied to a receiver parameter
(`TransientAmbientPawn.Wandering`'s `Controller.GotoState('Wandering','KeepGoing')`; the controller's `Wandering`
carries `Begin` alone). The one *text* divergence this entry recorded -- `Mover.TriggerPound` -- was a reader gap:
its text spells `goto 'Open';`, the parenless form of the same `GotoLabel` (`0x0d`), which is **1** of the corpus's
**2,319** class texts against **201** parenthesised `Goto('x')` calls; counting both spellings makes the join
**114 of 114** joined states and **196 of 196** jumps. `inventory/state_entry.csv` now names the six tables whose
first byte carries two label names (`alias` rows), the two unresolved entry labels (`nocode`/`absent` rows) and the
bare spelling (`text_label_bare`). **What is still open:** what the native `Object.GotoState` (`native(113)`, slot
`0x71`) does when the state is found and the label is not -- warn and land on the entry point, or refuse the
transition. That is a runtime-semantics question and it changes no number here.

## U26. The one index the state machine compares is `Auto`, not a hole -- and the 876 nulls are addressed by no state code

**Observed.** `tools/gname-seed.py` (`inventory/gname_seed.csv`, `make gname-seed`) reads every `FNameEntry` the
image creates before any package loads, from the seed routine `FName::StaticInit` (`0x5c080`): **325** names, every
one carrying its index as an immediate, in **32** contiguous runs between index **0** (`None`) and **1200**
(`ForceCleanUp`). The append routine they are handed to (`0x5be10`) grows `GNames` (`0x006be0d8`) to cover the index,
**zeroes every slot it skipped** and refuses to overwrite an occupied slot (it logs through `0x4db690` instead), so
the **876** holes in that range are the build's own shape rather than a decode artefact.

**What the reserve settles, and where it is used.** Three slots are load-bearing for the state machine
(`docs/systems/STATE_NATIVES.md`, *The names*): **100** is `Begin` -- the default entry label `execGotoState` loads
at `0x487af` -- and **317**/**316** are `EndState`/`BeginState`, the events `state_set` fires before and after its
switch (`0x48f73`, `0x49073`). The reserve also explains why `True`/`False`/`Self` (105/106/104) need no package:
they are seeded. The corpus side is closed with it: of the **615** one-argument literal `GotoState` sites, **215**
enter a state whose chain's table carries `Begin`, **0** enter a table whose entry byte carries another name and
**400** enter a state whose chain carries no table at all -- so no shipped site can observe the 23 non-`Begin`
tables being entered bare.

**The index the setter compares is a name: 690 is `Auto`.** `execGotoState` compares its evaluated argument against
**`0x2b2`** twice (`0x4880d`, `0x488d1`) and `state_set` twice (`0x48ec9`, `0x48f43`), and the reserve files slot
**690** as **`Auto`**, seeded by the store at `0x5e938` -- the only instruction in `.text` that carries the immediate
and is not a compare (`tools/state-members.py`, `inventory/state_members.csv`, the `sentinel` rows). So the constant
is the auto state's own name, and the setter's next move agrees with it: it walks the chain for the state whose flag
byte has bit **`0x2`** set (`mov cl,[eax+0x90]`, `test cl,0x2`). The earlier reading in this entry -- "690 is either
a hole, and the sentinel is a value that never names a state, or a name a package load put there" -- was wrong on
both counts: it is in the reserve, inside run 18 (`671-714`, `Intrinsic` .. `Delegate`), and no package is involved.

**What is still open.** The other **876** nulls: nothing in the state machine addresses one, and the image carries no
headers, so whether a generated `enum` left them (the runs look like one enum each) or the build reserved them for
content that was cut is not decidable here. A live read of `GNames` slot in a hole beside a seeded slot, in the same
boot, would say what a package load does with the range -- it changes no number in the state page.

**Status.** Answered for the index the shipped state code addresses (`Auto`); open for the 876 nulls behind it.

## U27. A page's widgets are rows, a panel's are a second file, and the twelve container panels hold one tag

**Observed.** `tools/ui-menu-flow.py` reads the `Begin Object` blocks out of the `defaults-emit` tree
(`inventory/menu_flow.csv`, `kind=component`; `make ui-menu-flow`): **135 components over 46 of the 59 pages**,
**130 declared once by the page that uses them and 5 restatements** of an inherited widget under a narrower
class -- `chPN` as `ChapterSelectionPanel` on `SinglePlayerChapterSelect`, as `MapSelectionPanel` on
`MultiplayerMapSelect` and `QuickLoadMapTempPage`, and as `MultiplayerServerPanel` then
`XBoxLiveServerSelectionPanel` on the server-select chain, plus `cTitle` as `GUILabel` on `InGameScoreboard`
where `SGPageBase` declares an `SGLabel` -- in **31 widget classes**. Position is data too:
**102** components state all four `Win*` values, the other **25** state none and take theirs from the widget
class's own defaults (`GUI.GUIButton`, `GUI.GUILabel`, ...), and **none** is left without one anywhere on its
chain.

**The layout is a tree, and its second level is a different file.** A page's block places a panel; the panel's
contents are the panel class's own defaults (`kind=subcomponent`, `depth=2`), and a child class can declare
blocks in turn (`depth=3`: `GUIVertScrollBar` states its zone, two buttons and a grip). Of the 31 widget
classes, **12 declare 28 children over 14 classes**, **7 are widgets whose block declares no children**, and
**12 have no emitted block at all**. That last group is not a decode gap: each of the twelve has a **one-tag
block** that begins exactly where its record's closing group ends and ends on the payload's last byte, and the
tag names a child object the panel's own class owns -- `ChapterSelectionPanel` → `ChapterList=ChapterList'chList'`,
`CharacterSelectionPanel` → `CharList=CharacterSelectionList'cList'`, `CoopPlayerPanel` →
`PlayerListBox=GUIMultiColumnListBox'cPlayers'`, `GameModeSelectionPanel` → `GameModeList'cList'`, `ProfilePanel`
→ `ProfileList'cList'`, `SelectPawnPanel`/`SelectTeamPanel` → `SGListBox'cListBox'`, `XBoxLiveServerSelectionPanel`
→ `XBoxLiveServerSelectionListBox'cServer'`, `GUIListBox` → `GUIVertList'theList'`, `RightLockingMenuPanel` →
`HintLB=GUILabel'cHint'`, `FullSlidingPanel` → `Background`; `MultiplayerServerPanel`'s block is **empty**. The
emitter wrote no file for them before it took the guard (2026-11-19 entry below), because its class-level
locator ranked a three-tag parse *inside* the record's closing group above the block at the group's end -- the ranking `inventory/class_defaults_misses.csv` used to
report as nine `type-contradiction` rows and now reports as `single-declared`, one property each.

**The widgets a page names inside a panel are the page's own subobjects, and all 140 bindings resolve.** A page
binds each widget twice: the `Begin Object ... Name=` block and a property pointing at it
(`MenuPanel=RightLockingMenuPanel'cPanel'`, `MyComponents(0)=GUIButton'cContinueBN'`). The array form points
*into* the panel's block, but the object it names is an export whose Outer is the **page** class, with its own
block and its own four `Win*` values. `defaults-emit` followed only the class-level reference list, so those
widgets were never in the tree and read as `binding` rows inside "refused" panels. Following the subobject's own
block one level further places **21 more blocks and 244 more properties** (all in `StargateMenus`), and the flow
table's 114 components became 135 with **0 dangling bindings**.

**What `Win*` is relative to is now answered at the data level.** The base `GUIComponent` states **2 of the
four** (`WinWidth`, `WinHeight`) and the panel classes state none, so a panel *is* its parent's whole box; and
**13 of the 18** nested children that state a rectangle run past the unit square on one axis, so nothing clamps
the range. **12 widget classes are used by more than one page, 5 of them placed at more than one page-side
rectangle, while the children's numbers are one set** -- one defaults block per class cannot encode a screen
position. The values are offsets inside the parent's box, and the screen position is their composition down
the chain.

**Answered: the composition is `owner.Actual + v * owner's extent`, and 2 is where pixels begin.** The eight
conversions are in `GUIComponent`'s own class table at slots 35-42 (`0x00536648`), not behind their exec thunks
(each thunk tail-calls `[opcode*4 + 0x6313e8]`, an opcode-route table, so it names no slot). `tools/ui-layout-native.py`
writes `inventory/ui_layout_native.csv`: per slot, the `Win*` field it substitutes at the `-1.0f` sentinel
(`0x004daba0`), the `|v| < 2.0` band (`0x004d21c0`), the type byte (`BoundingType` `+0x95` for position,
`ScalingType` `+0x96` for size), the `+0x7c` convert bit, and the owner slots it calls. Slots 35-38 are `Actual*`
and answer pixels (`ActualLeft = owner.ActualLeft + v * owner.ActualWidth`); slots 39-42 are `Relative*` and
divide instead (`(v - owner.ActualLeft) / owner.ActualWidth`), so the two families are inverses of one mapping.
An axis is parent-relative only where its type is 1/3 or 2/3 (x/width, y/height) *and* the convert bit is set;
`GUIComponent` states `SCALE_None`, so the default is the screen and a screen-space axis scales by
`ResX`/`ResY` (`+0x218`/`+0x21c`). Above the band the value is used as it stands -- `GUIPage`'s own block places
every page at `(38, 28)` `564x424` -- and `RelativeHeight` (`0x002f8a30`) tests the width's convert bit
(`f7 46 7c 00 00 80 00` at `0x002f8a7c`) where `ActualHeight` tests the height's. Two routes: (1) `GUIComponent`'s
own body -- its vtable slot is in the class table -- is the cheaper read and needs no boot; (2) the frame
instrument 7.2 already uses: boot to one options page, capture with `tools/xemu/frame-diff.py`, rebuild that
page's package with one `WinTop` changed by 0.05 and read whether the frame differs in that widget's rectangle
and nowhere else. The twelve one-tag panel files are no longer a guess: `tools/defaults-locator-guard.py` runs the emitter's
chooser and `class-defaults.py`'s record-group rule over the same candidates and writes the difference
(`inventory/defaults_locator_guard.csv`, 314 rows). Under the rule **313** classes publish a start the emitter
has none for — 227 move one, 86 had none — **all 313 end on the payload's last byte** and **all 313 hold exactly
one tag**; 194 of the 227 unguarded starts sat *inside* the record's closing group, so the block the emitter
writes today for those is a parse of the record's own bytes. One class loses its block. Eleven of the twelve
panels are in that 313 (`MultiplayerServerPanel`'s block is empty, so no rule gives it one), and each one's tag
is now in the page's table (`HintLB=GUILabel`, `PlayerListBox=GUIMultiColumnListBox`, ...). What stays a policy
call is the *verdict*, not the measurement: a one-tag block is below `MIN_PROPERTIES`, so the rule publishes the
start and withholds "fully declared" — that is `docs/systems/UI.md`'s measured trade, and it is the same call
`MIN_PROPERTIES` records.

**2026-11-19: the emitter publishes eleven of the twelve, and the tree places their lists.** The entry above left
only the *policy* of publishing a one-tag block open. `tools/defaults-emit.py` now chooses from the guard's
candidates, and all eleven panels with a non-empty block are `clean` in `inventory/class_defaults_emit_classes.csv`
-- one tag each, at the group's end, 0 bytes left (`GUIListBox` 139 `group-end`, `RightLockingMenuPanel` 155,
`CharacterSelectionPanel` 92, `ProfilePanel` 132, `ChapterSelectionPanel` 123, `GameModeSelectionPanel` 103,
`SelectPawnPanel` 148, `FullSlidingPanel` 92 (the one *gained*), `SelectTeamPanel` 238, `CoopPlayerPanel` 573,
`XBoxLiveServerSelectionPanel` 92). `MultiplayerServerPanel`'s block stays empty, so it is the one panel with no
file. The subobject walk now follows each panel's child pointer, which is where the tree's +358 references come
from; `StargateMenus` classes the emitter refuses fall **32 -> 5**.

**Status.** Answered, both halves: the data level (parent-relative and unclamped, every binding placed) and
the native composition (`inventory/ui_layout_native.csv`, eight conversions; `inventory/ui_layout_values.csv`,
1,697 blocks over 159 classes with their bands and their per-axis space, in `docs/systems/UI.md`'s
`ui-layout` block). The twelve panel blocks are measured as one-tag group-end blocks with their tags, and the policy is
taken: the emitter publishes eleven of them (2026-11-19 entry above). What a boot could still add is the frame control -- one page rebuilt
with a `WinTop` changed by 0.05 -- which is a check on the formula, not an unknown. The rows a list draws inside
its own box are U28.

## U28. A list's row is a native rectangle and a script body -- answered: three placements, an empty cell table, and one list class nothing names

**Observed.** `tools/ui-list-rows.py` (`make ui-list-rows`, `inventory/ui_list_rows.csv`) reads the drawing code a
list hands each item. A page's `Begin Object` block places the list; what the row *says* is the `GUIListBase`
delegate `OnDrawItem`, and the corpus carries it as **6 `MyOnDrawItem` declarations** over `StargateMenus` with
**6 wirings**, **1 of them commented out**. The five live bodies draw **15 columns**.

**The row's rectangle is not in the corpus.** `GUI.GUIListBase` is a `native` class, and the delegate's own
declaration states the contract: the floats are *"the pos/dimension of the item to be drawn"* and the bool return is
*"Return true to shortcircuit the native DrawItem"*. So a body's return value is the row's visible difference:
**2** bodies return **true** and the native item draw is skipped (`CoopPlayerPanel`, `ServerList`), **3** return
**false** and paint over it (`ObjectivesPanel`, `SelectTeamPanel`, `ServerSelectionListBox`). The `true` bodies
that state a background stroke it themselves; `ServerList` states only a *selection* rectangle, so its unselected
rows are whatever the native draw leaves.

**Three placements, and only one is relative to the row.** A cell-table call (`GetCellLeftWidth`) places **9**
columns, a screen fraction (`Canvas.ClipX * f`) places **6**, and a row fraction (`W/2`) places **2** -- both of
those in the commented body. The screen-fraction columns are the interesting ones: `ServerSelectionListBox` places
its three at 0.015/0.31, 0.01/0.28 and 0.01/0.09 of `Canvas.ClipX`, and `SelectTeamPanel` at 0.01/0.22 and
0.01/0.05, so neither list box's columns move when its own rectangle does.

**The cell table is empty, so the cell-placed columns have no width.** `GUIMultiColumnList.InitializeColumns`
computes `ColumnWidths[i] = ActualWidth() * Columns[i].Percentage`, and `Columns` reaches a list only through
`GUIMultiColumnListBox.InitBaseList`'s `if ( Columns.Length > 0 ) List.Columns = Columns`. **0 of 1,664** emitted
defaults blocks state `Columns`, and **3 of the 3** classes that *can* state it -- the descendants of the two
declarers, `GUIMultiColumnList`, `GUIMultiColumnListBox` and `ServerList` -- are in that tree, so this is not a
population the emitter refused. `GetCellLeftWidth` therefore answers `Width = 0` for all **9** cell-placed columns,
and each of them starts at the list's `ClientBounds[0]` plus whatever row `X` the caller adds. The header reads the same array -- `GUIMultiColumnListBox.InitBaseList` sets
`Header.MyList = List` -- and its own block states only `SizingCol=-1`, `ClickingCol=-1`, `bAcceptsInput=True` and
`StyleName=NoBackground`, so no heading text and no click target are set either.

**The row height is native, and no menu list writes one.** `ItemHeight`, `ItemWidth` and `ItemsPerPage` are
`var(List)` on `GUIListBase` (*"subclass should set in PreDraw"*, *"is set natively"*). The corpus's writes are
`moListEditBox` (its own height), `UPreviewMapListClient` (25), `GUIListBase`'s own `ItemsPerPage = 0` reset and
the stock `UWindow` widgets (15, a pulldown's look-and-feel value, `W`), which draw their rows in script -- which is
why they can state one.

**Where each list reaches the screen repeats the page thread's three-way split.** Four body classes are placed by
a `Begin Object` block (`CoopPlayerPanel` in `WaitingForPlayers`, `SelectTeamPanel` in `SelectTeamPage`,
`ServerSelectionListBox` in `ServerSelectionPanel`, and the commented `SavedGameList` in `SaveGamePanel`);
`ObjectivesPanel` is created from a **string** (`InGameInfoPanel.InitComponent`'s
`TabControl.AddTab(" OBJECTIVES ", "StargateMenus.ObjectivesPanel", , "Show Objectives")`); and **`ServerList` is
named by nothing the corpus states** -- no emitted block, no string in any of the 18 packages, and no `.ini` key
(the 32 `StargateMenus` classes whose block the emitter refuses are outside the block scan) -- so its five
cell-placed columns never draw, which is also what the empty cell table would do to them.

**Answered in the image (2026-11-18).** `tools/ui-list-native.py` derives the chain: the cached `FName` index for
`OnDrawItem` is `0x007b8144`, one body loads it (`0x00300ee0`), and its callers are the row loops -- `GUIVertList`
slot 31 (`0x00301de0`) and `GUIHorzList` slot 31 (`0x00302370`), which `GUIMultiColumnList` inherits unchanged. The
row is `(ClientBounds[0], ClientBounds[1] + interItemGutter/2, (int)(ClientBounds[2]-ClientBounds[0]), ItemHeight)`
with a pitch of `ItemHeight + interItemGutter`. `ItemHeight` is *measured* each frame by `PreDraw` (`0x003013c0`):
the item style's `TextSize` height plus its top/bottom border offsets plus `ItemPadding`, after which
`ItemsPerPage` is counted by stepping that pitch down the client rect (capped at 1000). The item draw the delegate
shortcircuits is `GUIListBase`'s only added slot, 58 (`0x00301c30`). Object offsets: `Top` `+0x258`, `Index`
`+0x25c`, `ItemsPerPage` `+0x260`, `ItemHeight` `+0x264`, `ItemWidth` `+0x268`, `interItemGutter` `+0x26c`,
`ItemPadding` `+0x270`.

**`ServerList`'s missing wiring is answered, and it is not missing.** `GUIMultiColumnListBox.InitComponent` builds
its list from `AddControl(DefaultListClass)`, and the box's own defaultproperties state
`DefaultListClass="GUI.GUIMultiColumnList"` -- the base class states the string, in a class the defaults emitter
refuses. Every multi-column list in the game is therefore a plain `GUIMultiColumnList`, a page's subclass is never
instantiated by a box, and `StargateMenus.ServerList` has no route to the screen at all.

**The zero-width cell, answered from the routine (2026-11-19).** `GUIStyles.DrawText` is `native final` with token
0, so it has no table slot; the stock item draw reaches it at two sites (`0x00301d7e` and `0x00301dd3`, `0x55` apart)
and the routine is `0x002ff790`. Its whole suppression logic is four compares against the canvas clip rect: `X`
against the clip's right edge (`+0x44`), `X+W` against its left (`+0x3c`), `Y` against the bottom (`+0x48`) and
`Y+H` against the top (`+0x40`). The width appears in **one** of those sums and in the rect handed to the canvas's
text virtual (`+0xc4`); nothing compares it with zero. A zero-width cell is therefore not shortcircuited -- it is
culled only when its anchor lies outside the clip rect, and otherwise goes to the canvas as a degenerate rectangle.
The routine also indexes the style's font array (`+0xb0`) with the style byte and saves/restores five canvas fields
around the draw. So the answer to "nothing or a clipped glyph" is: the style layer paints, and the canvas's own
glyph loop decides; that last step is the only part left for a boot.

**The box branch is a second tree (2026-11-19).** `GUIListBoxBase` extends `GUIMultiComponent`, not `GUIListBase`,
and `GUIMultiComponent`'s `PreDraw` (`0x002fab10`) draws exactly one item per frame through *its* slot 58 --
`0x2f8bc0` on the component, `0x003015b0` as `GUIListBoxBase` overrides it, `0x00301890` again on
`GUIMultiColumnListBox`. None of the 252 slot bodies in that tree loads the `OnDrawItem` index or calls the
dispatcher, so a delegate declared on a box class never runs; every shipped wiring instead targets the `List`
property, which is `GUIListBox`'s `GUIVertList`, i.e. the list tree. Ten box-typed widgets over six pages is what
the corpus places (`GUIListBox` five times on `InGameScoreboard`, `GUIScrollTextBox`/`SGScrollTextBox` on
`HintScreen` and `TextGameInfo`, `MapFileList`, `SavedGameList` and `ServerSelectionListBox` as page-owned
subclasses), and the box classes add no draw of their own: `GUIListBox` and `GUIScrollTextBox` differ from
`GUIListBoxBase` in slot 3 alone.

**The empty rect, answered at the canvas (2026-11-19).** The `+0xc4` the style layer dispatches is `Canvas`'s
slot 49 (`0x00101490`): it copies the string, zeroes the cursor, measures through slot 40 (`0x00103c30`), installs
the call's rect as the canvas clip — origin `+0x3c`/`+0x40`, extent `+0x44`/`+0x48`, written as `right - left` and
`bottom - top` and restored afterwards — and runs the glyph pass through slot 41 (`0x00103d40`, which calls
`0x001036e0`). That loop culls each glyph whose anchor is past the clip's extent (or whose own right/bottom is at or
below zero), trims one that runs past to `(extent - glyph) / scale`, and hands the quad to the tile path
(`0x00103400`), which carries no float compare at all. With an extent of 0 the first glyph (X = 0 in the clip's
frame) becomes a quad of width 0 and every later glyph is culled, so **an empty cell paints nothing** — the last
step of the zero-width cell needed no boot. `GUIMultiColumnListBox`'s item draw reaches the styled text at two sites
`0x55` apart (`0x00301d7e` on the cell style `+0x254` with the item's column array, `0x00301dd3` on the list's own
`+0x58`), and the first computes the width it passes as a subtraction, so a zero-width cell arrives as a literal 0.

**Status.** Answered: the row rectangle, `ItemHeight`'s source, the stock item draw, `ServerList`'s placement, the
zero-width cell at the style layer and at the canvas glyph loop, and the box branch's own item draw.

## U29. Which class revision wrote the five `EndType` tags in `M02A` and `M14A`

**Measured 2026-11-19.** The map-action census parses every placed action's property block and refuses a statement
whose name the class chain does not declare (`docs/MAP_ACTION_PARAMETERS.md`). After the declared-name re-location
moved the eight blocks that were a start picked too early, **five statements remain refused, and all five are the
same tag**: `EndType`, on `ACTION_SetIMusic`, in two maps (`M02A` one, `M14A` four).

The tag is real data, not a parse defect: `EndType` is a declared property of `Engine.IMusicActor` (`UByteProperty`,
enum `LevelInfo.EIMusicEndType`), `ACTION_SetIMusic`'s chain declares exactly four names and none of them is it, the
tag sits last in a block whose other names are all declared, its value is a one-byte enum index, and the same
class's other placements in the same two maps read back as exactly those four names. So the block start is right and
the placement carries a property the shipped `GamePlay.u` does not declare -- which is what a placement saved
against a class revision with one more property looks like, because a map's objects keep the tags they were saved
with while the class definition ships separately.

**Answered — the name, the placement, and the engine's path (2026-11-19).** `tools/tag-origin.py` walks every
`System/*.u` name table with its class texts and every `Maps/*.unr` table:

* **`GamePlay.u` cannot hold the name at all.** `EndType` is absent from its 1,201-name table and no class text
  in the package spells it, so no class that package ships can declare the property or read it. The name is in
  `Engine`'s table at index 5959, declared by `Engine.IMusicActor`, and spelled by three of `Engine`'s class
  texts (`IMusicActor`, `IMusicController`, `PlayerController`). The action's own text never refers to an end
  type: `ACTION_SetIMusic.InitActionFor` calls only `IMusicController.RequestState` and
  `RequestStartActorTag`, and the end type is set on the other path, `PlayerController.ClientSetIMusicState`
  → `IMusicController.SetMusicEndType`, which no `ACTION_SetIMusic` placement reaches — so the shipped class
  has no code for the property, and it was neither renamed nor folded into `NewState`.
* **The two maps are the only other holders.** Exactly 2 of 73 map packages hold `EndType` in their own table,
  and they are the two that state the tag (`M02A`, `M14A`). A map can only write a name its own table holds,
  so the tag was saved against a revision that declared the property — which is why the class definition can
  drop it without breaking the placement.
* **The engine skips it, and the object survives.** The tag walk `0x0003bdc0` searches the object's property
  list, logs `Property %s of %s not found` (the string at `0x4d4c14`, pushed at `0x3beb1`), takes the shared
  refusal handler at `0x3c155`, logs `Skipping %i bytes of type %i` (`0x4d4a20`, pushed at `0x3c187`) unless
  the name is `XLevel`, reads the tag's `Size` bytes one at a time (`0x37040` in the loop at `0x3c19a`) and
  re-enters the tag loop at `0x3be40` (`docs/NATIVE_PROPERTIES.md` §4). All five tags are a `Byte` of size 1
  reading `IMEND_ONESHOT`, `LevelInfo.EIMusicEndType`'s second member, and each block refuses no other name
  (`others_refused=0`), so the placement's other four parameters still apply and only the end-type intent is
  lost.

**Status.** Answered: the tag is a property the shipped `GamePlay.u` has no name for, written by the two maps
that state it; all five values are `IMEND_ONESHOT`; and the engine's unknown-name path is measured, so the
leftover costs the tag and not the object. `inventory/tag_origin.csv` is the artifact and
`docs/MAP_ACTION_PARAMETERS.md` renders it; the revision itself cannot be named further, because the tag is
its only trace in the build.

## U30. The two `Cubemap` exports hold a nine-property block with a one-byte tail -- answered

**Measured 2026-11-19 (the second reading).** Both 57-byte payloads hold a tagged block that terminates at
`None` on byte **56**, and the export carries **one zero byte after it** (`0x00`). The exact-end rule a start
had to satisfy therefore refused the only real start.

**The six-fold table is `Faces`, and it is an array.** `6e 03` (238 in `M07A`, `41 04` = 257 in `M07B`) is the
property name `Faces`; `0x15` is `Object` at the two-byte size class; `95 0n` is the array index 1..5 -- the
first entry carries none because zero is the implicit default -- and each value is a compact **object**
reference, not a name index: `M07A`'s six faces are `M07_Water_GenRef_Cube_00..04_temp` plus `_00` again,
`M07B`'s `M07_Water_Palace_Cube_00..04_temp` plus `_00`. The block then names `Palette` (an `Object`) and
`InternalTime` twice (an `Int` pair), all three declared by `Texture`, which `Cubemap` sits under -- so the
payload is a texture's block plus the class's own `Faces` array, nine properties in 56 bytes.

**Why the earlier reading could not see it.** `M07A`'s prefix happened to hold a second candidate that ended
at 57 -- a parse of `PhysicsVolume`(Struct, 16) + `TypeEnd`(FixedArray, 1) at byte 32 -- so the writer took it
and the struct census carried the word `Tag`; `M07B`'s prefix held no candidate at all, so its export was not
written. Neither payload's *values* could refuse the `M07A` parse (`TypeEnd` is unshaped and `PhysicsVolume`'s
tail has nothing checkable), which is why this needed a start rule.

**Status.** Answered, in the locator and not in a one-off: `prop-stream.padded_block()` reads a block at the
export's first byte when it ends at `None` with at most one zero byte after it, `map-to-t3d.locate()` passes
`pad_tail=1`, and it is consulted only when no exact-end block passes the value test. Both `Cubemap`s now
read nine properties each, `M07B`'s export is written for the first time (121,394 -> 121,395 actors), the
`Tag` row is gone from `t3d_structs.csv` (12 names, every one declared), and `inventory/t3d_coverage.csv`'s
`padded_blocks` column pins the population at these two -- one in `M07A`, one in `M07B` -- which `--check`
fails on if a third appears or either loses it.

## U31. A `StaticMeshInstance` record's own fields -- answered

**Measured 2026-11-19.** The record is `[compact export index][compact length][bytes][dword flag]`, and the flag
is **0 or 1**; nothing about the 790 payloads the earlier reading left over was a second body shape, their
records simply end on 0.

**The field widths are the archive's overloads, read from the body that calls them.** `TArray_FStaticMeshLightInfo_Serialize` -- the
record array `UStaticMeshInstance::Serialize` (`0x0024b5f0`) hands `this+0x28` to -- preloads `count * 0x14` and
writes each element's three members in order: `+0` through the archive slot at `+0x18` (`FUN_000637e0`, the
`FCompactIndex` writer, called with the member's address), `+4` as a `TArray<BYTE>` (`TArray_unsignedchar_Serialize`: preload,
compact count, then `Ar.Serialize(data, count)` through the raw slot at `+4`), and `+0x10` as a raw dword
(`FUN_00037110`, slot `+4`, length 4). `4 + 12 + 4` is the 0x14 the preload sizes, so the three members are the
20 bytes and no fourth field exists between them.

**The corpus is the second measurement.** Accepting both flag values closes **33,509 of 33,509** payloads and
counts **466,858 records**, 10,582 of them carrying 0 (all in `DM-Tomb`'s neighbourhood). All 466,858 records'
first field lands in the map's own export table and **466,435 (99.91%)** name a light (`Light` 404,667,
`Sunlight` 35,210, `Spotlight` 25,998, `Emitter` 531, `TriggerLight` 29; 423 name an `InterpolationPoint`,
`PathNode` or `LookTarget`), so a palette export is the level's baked per-light lighting rather than a mesh's
colours alone.

**Status.** Answered in the tool, not in a page sentence: `map-to-t3d.smi_tail` accepts both flag values and
returns the record count, the flag-0 count and every reference; `inventory/t3d_coverage.csv` carries
`palette_records`, `palette_records_flag0`, `palette_refs`, `palette_ref_light` and `palette_ref_other`, and
`--check` fails when a payload stops closing, when a record's first field leaves the export table, or when the
non-light share passes one percent. `docs/T3D.md` has the section.

## U32. The `Level` trailer's tail is a URL, a `Model` and a time; the palette head dword is per map

**Question.** Two runs of bytes were read to their extent and not to their meaning: (1) the `StaticMeshInstance`
instance record's dword, in **2..10** on all 33,509 payloads (30,450 read 2), after the colour array; (2) the
`Level` export's trailer, five `FString`s and **32 bytes** (31 in one map).

**Answered 2026-11-19 (the trailer).** The 32 bytes are a `FURL`, a **compact export reference** and the level's
saved time. `7777` and `1` are the same pair on all 73 maps (`Port`, `Valid`); the reference resolves to an export
whose class is `Model` on **73 of 73** maps and which is the package's **largest** `Model` export on **73 of 73**
-- so it is the level's own `Model`, and a `Model` at random would satisfy neither half. The float after it equals
that map's own `LevelInfo.TimeSeconds` on **73 of 73** (59.005 on `M02A`, 1,605.09 on `DM-LostCity`). The field
that looked like a two-byte value of 883..21,101 matching nothing was a u16 misreading: as a compact index it is
**27..5,293**, encodes in two bytes on 72 maps and one byte on `Entry` (its reference is 27), and that width
alone is why `Entry`'s trailer is 31 bytes and its float sits at byte 9. Eighteen zero bytes follow the float on
every map (1,314 total), so the trailer is `[five strings][7777][1][compact Model][float TimeSeconds][18 x 0]`.

**The record's middle member is a mask.** The `TArray<BYTE>` between a record's light index and its flag is exactly
`ceil(colours/8)` bytes on **466,858 of 466,858** records (13,989,855 mask bytes), one bit per colour entry, and
the last byte's spare bits are padding set on 43,126 records -- so a record is one light and the colours it bakes.
The 423 records that do not name a light name exactly three classes, and all three are invisible placement actors:
`InterpolationPoint` 292, `PathNode` 96, `LookTarget` 35. `docs/T3D.md` has the sections; `--check` fails on a
fourth class.

**(1) is bounded, not named: the head dword is one value per map.** The census now carries each map's histogram
(`palette_heads`): **59 of 73 maps carry a single value** and the corpus takes nine values (2 on 30,450 payloads,
then 4 on 899, 10 on 728, 6 on 620, 3 on 606, 7 on 132, 9 on 41, 8 on 28, 5 on 5). The 13 maps with a second value
scatter it through the export table in 1..112 runs (never one block), and `M00` alone carries 6, 7, 8, 9 and 10.
Every count a payload carries was already refuted (records, colours, mask bytes, non-empty masks, distinct lights,
the largest mask, the bits masks use, flag-0 records) and a value constant across a map cannot be any of them, so
the dword is a mark the bake wrote per map and re-wrote for the payloads it re-baked.

**Its place is settled (2026-11-19).** The dword is `+0x18` of a 0x1c-byte class object -- `[+0x00 vtable
0x5181a8][+0x04 TArray<FColor>][+0x10 QWORD id][+0x18 dword]`, constructed by `0x001f7620` -- which
`UStaticMeshInstance::Serialize` (`0x0024b5f0`) writes at `this+0x34` for a package version of 0x70 or more, ahead
of the 20-byte record array at `this+0x28`. 206 payloads carry no record at all and still carry the dword, so the
two members are separable in the bytes and the census pins it (`palette_empty`). **The old-version writer route is
answered, and it cannot name the field:** `TArray_FRawColorStream_Serialize` (`0x24f160`) writes an *array* of the same 0x1c-byte records
(`count * 0x1c`, element constructor `0x001f7620`, element writer `FRawColorStream_Serialize`), so a payload this image wrote
would put the member in exactly the same place. **The sweep route is measured dead:** `FieldReaders.java` records
the base register, and of 3,447 accesses to `+0x4c` in 1,229 functions, keeping only object bases and requiring a
second class member on the same register still leaves 374 functions -- that offset is generic UObject ground, not
class evidence.

**The trailer's tail is closed, not just bounded (2026-12-01).** After the `FURL` frame the 24 bytes are the
compact `Model` reference, the float and **18 zero bytes**: every one of the 73 map rows satisfies
`trailer length == 8 + reference width + 4 + zeros`, and `tools/map-to-t3d.py --check` now fails a row that does
not. So there is no field past the float to name -- the earlier "16 zero bytes and six that vary, whose middle four
read as a float in 0..12,282" counted the reference and the float into the zero run and then again as varying
bytes, and the 12,282 is `M16A`'s own `TimeSeconds`.

**The slot-1 route is measured empty (2026-12-01).** The caller search this entry named is done and has no member.
`tools/vcall-dispatch.py --disp 0x4` counts **302** `call [reg+0x4]` sites in `.text` (105 `eax`, 161 `edx`, 34
`ecx`, one each `ebp`/`edi`; 140 inside a named body), and `tools/vcall-receiver.py --sites` reads the receiver at
each one, agreeing with the independent decoder on all 302: **266** dispatch on an object's own head, **5** on a
field of another object (`+0x4`, `+0x2c` twice, `+0x10`, `+0x14c`), 27 on a stack local, 4 on an array element.
**None** loads its receiver from `+0x34`. A vtable census cannot substitute: exactly **one** `.text` instruction
names the record's vtable `0x5181a8` -- the constructor's store at `0x001f7628` inside `0x001f7620` -- so a
consumer that is simply handed `&record` leaves no static trace at all.

**Route for what is left.** A guest breakpoint on the accessor `0x001f24b0` (`return *(int *)(this + 0x18)`):
`tools/vcall-stops.py` already turns a breakpoint record into caller/receiver rows, and the record's frames are
seeded by `0x001f7620`, so a read of the dword happens on the first `StaticMeshInstance` a map loads.

## U33. The terrain body's members are named -- answered

**Question.** `docs/T3D.md`'s terrain section read a `TerrainInfo`'s record member by member, and left three of
them counted but unnamed: (1) the two members between the per-vertex records and the tail; (2) the 24-byte
per-vertex record's two three-float vectors; (3) the float in the tail, `4.0` on `M02A`, `4.571` on `CTF-Abydos`
and `2.667` on `LostCity`. It also left the four largest terrains' "twice as many positions per sector vertex"
unexplained.

**Measured 2026-11-19.** All four are settled, and the first one was a framing error: there is no 24-byte tail.

(1) **The two members are 48 bytes each, and they are a frame and its inverse.** `this+0x1358` and
`this+0x1388` are 0x30 = 48 bytes apart, `FUN_0021f140` writes twelve four-byte values (`param+0x00` ..
`param+0x2c`), and `FUN_00264220` builds the pair: twelve floats from `this+0x154`/`+0x158`/`+0x15c` and
`this+0x3ec`/`+0x3f0`/`+0x3f4`, copied to `this+0x1358`, and `FUN_000541f0`'s inverse of them at `this+5000`
(`0x1388`). The layout is `[tx][ty][tz][sx][0][0][0][sy][0][0][0][sz]`; the inverse is reciprocal on each scale
and `-t*s` on each offset on **66 of 66** exports (`frame_inverse` in `tools/map-to-t3d.py` is that test, and it
is a gate). `ATerrainInfo_UpdateVertices` consumes the forward frame as `world = (grid - t) * s`, with the z scale world units
per height sample from `Engine_UnTerrain(col, row)`.

(2) **The 24-byte record is two triangle normals.** `TArray_Size24_Serialize` (`0x277ec0`) is the array writer (`Preload(count*0x18,
max*0x18)`, compact count, `FUN_00263c10` per element) and `FUN_00263c10` is six four-byte writes. `ATerrainInfo_UpdateVertices`
fills both vectors per vertex: the normalised cross product (`FUN_001cb420`) of the vertex's two triangle
neighbourhoods, stored at `index-1`'s first and second vectors. A flat terrain's records are therefore two
`(0,0,1)`s, a rough one's differ, and a degenerate cross product is stored as `(0,0,0)`.

(3) **The "tail float" is the inverse frame's z scale, and the tail is two ints.** The dwords the earlier reading
called `[0][0][0][float]` are the second frame's fourth vector, `(0, 0, 1/sz)` -- `4.571` on `CTF-Abydos` is
`1/0.2188`. The tail is `this+0x1334` and `this+0x1338`: the vertex grid's width and height, which
`ATerrainInfo_UpdateVertices` indexes the position array with (`[+0x1334] * row + col`) and sizes it to. So the frame is 48 + 48
and the tail 8, not 80 + 24; both readings close on 66 of 66 exports and only the code separates them.

(4) **The four large terrains do not share one doubling.** The vertex spacing is the frame's x scale on 65 of 66
exports and half of it on `CTF-Abydos` 217 (the doubled-resolution case, where `FUN_00264220` shifts the
translation by half the grid). The vertex grid is twice the grid dwords on four exports (`CTF-Abydos` 217 and
246, both `LostCity`) and equal on the other 62, `DM-WorstCaseScenario` included -- so of the four the earlier
section named, one halves the cell size, two double the vertex grid, and one does neither.

**Routes for what is left.** None here. The neighbours of this area are `U32`'s two fields (the palette dword's
reader and the `Level` trailer's 24 bytes), which stay counted.

## U34. The game's DirectSound device is a virtual of `XBoxAudioSubsystem` — answered (2026-11-20)

**Question.** 345 methods of the SDK's audio stack are read and **0 of them carries a string**, and
`inventory/module_export_census.csv` holds none of their addresses: which engine or game body creates the
game's own DirectSound object, and is it a `CDirectSound` at all?

**Answered 2026-11-19.** `_DirectSoundCreate@12` has exactly **four** call sites, and one of them is the
answer. Three are the voice modes' own `DSoundInitialize` virtuals (`CVoiceMailMode`, `CVoiceChatMode`,
`CLoopbackMode` — each mode creates its own device, so the image holds more than one `CDirectSound` by
design). The fourth is `0x0002fd90`, in `FUN_0002fd70`, a body **nothing calls directly**: its address
appears exactly once in the image, at `0x004d2274`, inside `XBoxAudioSubsystem`'s class table `0x004d21f8`
at **slot 31 of 55** (dispatch offset `+0x7c`). The body's 272 bytes call `_DirectSoundCreate`, then
`_XAudioDownloadEffectsImage@16`, then seven XboxAudio bodies (`0x0002cfd0`, `0x0002c800` twice,
`0x00032040`, `0x0002e900`, `0x00057440`, `0x00055ed0`) — device bring-up, not a getter. Two more slots of
the same table carry the rest of the path: `+0xc8` (slot 50, `0x0002e210`) calls
`_XWaveFileCreateMediaObject@12`, then `_DirectSoundCreateStream@8`, then `_CreateThread` (a WAV on its own
stream thread), and `+0x88` (slot 34, `0x0002feb0`) is the per-frame pump that calls `_DirectSoundDoWork`.
So the device is a virtual method of the game's audio subsystem — not a UE2 export, not one of the library
methods, and not findable by a dword scan for the create call.

**Residual, narrowed 2026-11-19.** The slot is not a name, but the module no longer holds the candidates.
The `call [reg+0x7c]` census (`tools/xboxaudio-chain.py`, boundary-validated, `inventory/xboxaudio_chain.csv`)
is **115 sites and none of them is inside the `XboxAudio` module**: 27 in `Engine`, 13 in `Core`, one each in
`XboxDrv` (`XboxDrv_XboxViewport`) and `Gui`, and 72 in bodies the map does not name. **17** of the 115
dispatch the per-frame pump (`+0x88`) from the same body, which is the set a device-creation caller would be
in. So the device virtual is reached from engine code, not from the module. The `push`-back trace that
sentence asked for is measured below.

**Measured 2026-11-20, the receivers are read and the field is named by the script.** The 115 sites go through
U8's receiver instrument (`tools/vcall-receiver.py --from-census`, `inventory/audio_slot_receivers.csv`) and a
typing join (`tools/audio-slot-typing.py`, `inventory/audio_slot_typing.csv`): **106 are calls** and 9 are
displacement bytes of another instruction. Where the receiver is the function's own `this`, the dispatch goes
through the vtable of the class whose table holds that body, which types **24** sites — and **0** of the 24
installs the device body at slot 31. The device (`0x0002fd70`) is installed at exactly one slot entry in the
image, `XBoxAudioSubsystem` slot 31, and the pump (`0x0002feb0`) at one, slot 34 of the same table;
`AudioSubsystem`'s own table installs `0x000e3e30` and `Engine_UnAudio` there, so both are fork overrides. The
two-displacement coincidence is not evidence: 9 of the 17 `+0x88` siblings sit in `GameEngine` bodies whose own
slot 31 is the shared one-byte `ret`.

**What types the field is the script.** The corpus's 2,319 class texts hold three subsystem-typed variables, all
in `Engine` (`Engine.u` 13, 17, 21): `Audio : audiosubsystem`, `GS : GSSubsystem`, `Voice : voicesubsystem`
(`inventory/audio_owner_declarations.csv`). So the pointer the engine dispatches the device through is a declared
`AudioSubsystem` whose run-time class is `XBoxAudioSubsystem`, which is why the displacement is `+0x7c` and why
the body it reaches is the fork's and not `UEngine`'s.

**What is left, answered 2026-11-20.** The field's byte offset is in neither the property stream nor the class
text, but it does not need a guest pass: `audio_engine_init.csv` reads it off the body that *writes* it —
`UEngine_InitAudio` stores the new subsystem at **`+0x34`** of the engine (`0x001213ba`) and
dispatches slot 31 on that object immediately (`0x001213c4`) — and the slot census then answers the negative:
**none** of the 115 `call [reg+0x7c]` sites loads its receiver from a field at `+0x34`. So the device is
created once, on the object the init already holds, and is never reached again through `Engine.Audio`; the 31
field-origin sites that stayed untyped are not that pointer. `tools/xemu/field-objects.py` would still type
them, and it is no longer on the critical path.

**The counters are registered, not incremented (2026-11-20).** The eight handles the device body registers
were said here to be incremented by "the two `Core` bodies" that reference the same block; `tools/stat-registry.py`
(`inventory/stat_registry.csv`) reads all three registering bodies and refutes it. `0x00253950` (10,539 B) makes
**145** registrations over 22 groups, `0x002b0770` (4,294 B) makes **59** in one group (`Hardware`) and
`XboxAudio_RegisterCounters` makes **8** in group `Audio`; every one has the same shape (two wide literals, two
`FString`s, `0x2530f0` with the registry in `ecx`, handle stored in a field) and **none of the three does any
`add`/`inc`/`sub` on a `[reg+disp]` stat field**. Which method increments an audio handle is still open; that it
is not a `Core` initializer is measured.

**The voice modes answer the poll, and they are read (2026-11-20).** `tools/xvoice-modes.py` /
`inventory/xvoice_mode_vtables.csv`: four 27-slot vtables (`0x00540570`, `0x005405e0`, `0x00540658`,
`0x005406c8`) installed in four zero-filled singletons in `.data`, `DSoundInitialize` non-virtual and called
from each mode's own `AdditionalInitialize`, and the method artifacts for all five mode classes (44 methods).

**Status.** `tools/xdk-entry-callers.py` and `inventory/xdk_entry_callers.csv` (11 sites over the three
`_DirectSound*` entry points); the account is `docs/NATIVE_NOTES.md`, "Who calls the three audio entry
points", and the counts moved in `docs/systems/AUDIO.md`. The module's own chain is
`tools/xboxaudio-chain.py` / `inventory/xboxaudio_chain.csv` (**31 bodies, all 31 named**, all 31 placed in
`XboxAudio`) — `docs/NATIVE_NOTES.md`, "The module chain". The chain's five virtuals are slots 31 (`+0x7c`,
device), 32 (`+0x80`, device setter), 34 (`+0x88`, pump), 50 (`+0xc8`, file stream) and 52 (`+0xd0`,
next stream) of `XBoxAudioSubsystem`'s table `0x004d21f8`; the `+0x80` site in the init goes to a *different*
class's table (`XHVVoiceSubsystem`, `0x004d2ad8`), which is why a displacement never types a call.

## U35. The three idle audio counters and the missing `PlaySound` open were one scan filter — answered (2026-11-20)

**Question.** `inventory/stat_scope_uses.csv` classified every site that indexes the engine's cycle-scope array
(`0x7b5dfc`) by the source of its index, and three of `XBoxAudioSubsystem`'s eight registered ids (`+0x194`,
`+0x198`, `+0x1a4`) were indexed by nothing in the image, while the `PlaySound` scope had a close at
`0x0002f9f4` and no open anywhere in the census.

**Answer: the census read a quarter of the references, and the quarter was its alignment filter.** The scan kept
only 4-byte-aligned dwords; the `A1`/`A3` form of `mov eax,ds:<abs>` writes its immediate one byte past the
opcode, so of the **410** references the code sections hold, exactly **106** were candidates — the committed
artifact to the site. With every byte offset a candidate, each one proved against an instruction boundary and the
inline operand form (`inc DWORD PTR [eax+ecx*4]`) taught to the index reader, the module's own sites come back:

- `PlaySound`'s scope is opened at `0x0002f1d9` and closed twice, on mutually exclusive exits: `0x0002f447` is
  the not-found exit (`cmp ebp,0xffffffff; jne 0x2f476` skips it) and `0x0002f9f4` the normal one;
- `+0x194` is `PlaySound`'s **count**, `inc` by 1 at `0x0002f205`, two instructions after the close of its cycle
  partner — so the duplicated name is a (cycles, count) pair, and the same holds for `Occlusion`;
- `+0x198` is `Occlusion`'s count (`inc` by 1 at `0x00030eb2`);
- `+0x1a4` is `StoppedSounds`, `inc` by 1 at `0x0002d415` in `XboxAudio_StopStreamingSound`.

All eight ids are used. The census now reports 409 sites over 97 bodies, 69 of them in a map gap, one candidate
reported `not-a-boundary` (`0x002b8497`) rather than counted, and 24 sites with no resolved index source.

**What would settle the remainder.** The 24 unread sites are the residue, and they are a different population
from the one this entry named: their index arrives in a register written before a `call` (so the trace stops by
design) or through a stack slot the frame reuses. Typing them needs the callee's clobber set at each site, not a
wider window — and none of them can be an audio id, because every audio id is a field of the subsystem and all
eight are accounted for above.


## U36. Two symbol-map rows around the audio play path were wrong -- answered: the map has a boundary-repair path

**Observed.** The `PlaySound` scope close at `0x0002f9f4` is attributed to a row named `Core_UnTemplate` with
module `Core`, at `0x0002f820`, 518 bytes. That row is a slice of the body the map starts at `0x0002f13c`
(`XboxAudio_XboxAudioSubsystem`, 1,764 bytes, ending exactly at `0x0002f820`), which continues to `ret 0x30` at
`0x0002fa23`: `0x0002f820` is the function's **assert block** (`push 0x287; push 0x4fa478; push 0x4fa83c; call
0x58a30`), reached by fall-through from `jge 0x2f837`, and the split gives it a name and a module that belong to
nothing. Second, the pump's row (`0x0002feb0`, slot 34, 5,277 bytes) **stops 19 bytes short of its own closing
store** at `0x00031360`: a reader that disassembles exactly the row's size sees `add edx,eax` (the timestamp) and
never the `mov DWORD PTR [ecx],edx`, which is why `Update`'s close first read as `read only`.

**Why it matters.** Any per-body census inherits both: the split puts audio code in `Core` (the module census
counts it there), and a short size silently truncates the last instructions of a body — this census now reads 48
bytes past every declared size to work around it, which is a workaround, not a repair.

**Answered 2026-11-20: the map has a boundary-repair path of its own.** `symbols/xbe_boundaries.csv` holds
one reviewed row per repair and `tools/symbol-boundaries.py` applies it to `symbols/xbox_functions.csv` without a
Ghidra round (`make boundaries`; `--check` runs in `make ci` through the tool contract, so a re-import that undoes
a repair is red). Three verbs: `resize` (a measured end), `drop` (interior code of the row the `target` names) and
`add` (a body the map has no row for). Each is validated against the map — a `drop` must land strictly inside its
target's repaired span, a repair may not create an overlap with the next row, an `add` may not land inside a row —
and every `function_size` in `symbols/xbe_overrides.csv` must agree with the repaired map, which is the column
that file carried and nothing read.

The two rows this entry named are repaired there (fold `0x0002f820` into `0x0002f13c`, 2,282 bytes; resize
`0x0002feb0` to 5,327, end `0x3137f`), the split `Core_UnTemplate` row is gone from the `Core` census bucket, and
the audio census reads each body's declared size again. **Removing its 48-byte workaround found nine more rows of
the same class** — eight ended inside the array load or `rdtsc` pair of a scope close (`0x0012c850`,
`0x0015a200`, `0x00199350`, `0x001e9a30`, `0x001ee690`, `0x002b7560`, `0x002bc350` and the pump) — all resized
from their own closing `ret`. Eleven rows in total. The gaps it walked held four more bodies with no row --
`0x0002fa30`, `0x0015a660`, `0x001ea250` (all rows now) and `0x002b7aa0`, which is a row as of U39's fourth
residual. `0x0002fa30` still has no name: it is slot 33 of `XBoxAudioSubsystem`'s table `0x004d21f8`,
between `SetSoundDevice` and the pump, and it walks the `[this+0xd8]` array calling `XboxAudio_FlushSounds`.

## U37. The map's 75 jump thunks spelled their target by address -- answered: the row's own instruction names it

**Observed.** 75 rows of `symbols/xbox_functions.csv` are 2, 5 or 6 bytes -- a transfer of control, not a body --
and every one of them was named `thunk_FUN_<address>`: the target *by address*. That name survives only as long as
the target has no name of its own, and by 2026-11-20 46 of those targets did (`_wcslen`, `?Render@CLiveEngine@...`,
`_XcSHAUpdate@12`, ...), so the map was spelling a number where the build had a name. `module-export-census --check`
had been reporting exactly that symptom for three rows (`rethunked`: the export header says `_wcslen`, the map says
`thunk_FUN_003e67ed`) and the census note carried it as "a naming pass (4.2), not a census edit".

**Why it matters.** The map is the project's naming evidence: every census that buckets names by prefix
(`docs/MODULE_CENSUS.md` counts `thunk_*`, `docs/LIBRARIES.md` counts them per library section) reads these 75 rows,
and a debugger loading `symbols/xbox.sym.o` sees `thunk_FUN_003e67ed` where the function is `_wcslen`. It is also
the one class of row where the name is *derivable* from the code, with no naming evidence to gather.

**Answered 2026-11-20: `tools/thunk-targets.py` decodes the row and the rule follows.** `inventory/thunk_targets.csv`
(75 rows) reads each row's first instruction -- `e9 rel32` (72), `eb rel8` (2) or `ff 25 disp32` (1) -- resolves the
pointer slot of the indirect one, follows a chain of thunks to its terminal hop, and records the name the target
already has. **46 land on a named body** (34 C++-mangled XDK methods: 14 `UIXNamespace`, 8 `XHVNamespace`, 3 `CXo`,
3 `D3D`; 3 `_X…`/`_x…`; 9 CRT/other) and are renamed `thunk_<target>` -- a `rename` verb in
`symbols/xbe_boundaries.csv`, which is where a map repair lives that must survive a re-import. The other 29 keep
`thunk_FUN_<address>` because their target is still `FUN_*`: carrying the name across the jump is what a thunk
tells you, and inventing one for the target is not.

**What the bytes corrected on the way.** One row is a chain, not a jump to a body: `0x0007e4f0` is `jmp 0x0033e788`,
which is `jmp 0x00343fae`, which is `jmp dword ptr [0x004c6cc4]` -- the artifact records the terminal hop and the hop
count, so the chain resolves instead of pointing at another stub. And `0x003978d0` is not a direct jump at all: it
is `jmp dword ptr [0x005ccae8]`, an entry in the image's own pointer table, whose four neighbours
(`0x003d8db0`, `0x003d8e50`, `0x003d8dc0`, `0x003d8e70`) are four more entries -- the image has no import list
(`docs/IMPORTS.md`), so this is the closest thing it has to one.

**What would settle the rest.** Nothing in this entry: the 29 rows that still carry an address are waiting on the
target, not on the thunk. Naming a `FUN_*` target renames its thunks on the next `make thunk-targets`, and
`--check` fails until it does, which is what keeps the two in step.

### U37, second pass (2026-11-20): 28 rows are left, one target got a name, and the other 26 are classified

The 29 rows that kept `thunk_FUN_<address>` are now 28, because `0x003e9a38` turned out to be the CRT's `exp`
dispatch stub and earned `_exp` from the entry it hands `__cintrindisp1` (see **U38** for its `sinh` sibling).

For the rest, "the target has no name" is now a *measured* statement about the target and not a lack of effort:
`inventory/thunk_targets.csv` records a `target_kind` and the instruction it was read from, and
`docs/SYMBOLS.md` prints the table. Of the 26 distinct targets, **21 are real bodies** and five are compiler
furniture that never had a name in the source:

| shape | target | why it cannot be named |
|---|---|---|
| chain hop | `0x00343fae` | it is itself `jmp dword ptr [0x004c6cc4]`; the chain's terminal is the body |
| virtual-dispatch trampoline | `0x000624f0` | `mov eax,[ecx]; jmp [eax+0x20]` — the slot, not the function |
| `this`-adjustor | `0x00398b50` | it rewrites `this` and tail-jumps; the body it reaches is `FUN_003e3ce0` |
| vtable installer | `0x001d4d10` | `mov dword ptr [ecx], 0x516fa8; ret` — a constructor with nothing else in it |
| one-call forwarder | `0x003d8db0` | `push arg; call 0x003c8a22; pop; ret 4` — the callee is where the identity is |

The 21 bodies include the five 82-byte `DSOUND` wrappers (`0x0049ff29`, `0x004a0372`, `0x004a03c4`, `0x004a0416`,
`0x004a0e0a`): all five call `?DirectSoundEnterCriticalSection@@YGHXZ`, test `[0x004bd190]`, make one more call
and exit, and all five are `no counterpart` in `dsound.lib` in `inventory/xdk_lib_residue.csv`. **What would settle
them** is a different instrument than this entry's: a breakpoint on `[0x004bd190]` (or a stack capture at the
inner call) that names the API each one wraps, since no library name exists to match.

**What this corrected.** A byte scan for `FF 5x` anywhere in a body calls a real body a forwarder whenever it makes
a virtual call in its middle; the rule now reads the operation immediately before the `ret`, which finds the one
real forwarder and nothing else. The artifact's `--check` refuses a furniture kind with no evidence and a `body`
with evidence, so the classification cannot rot silently.

## U38. The CRT's `sinh` stub is in the image and the map has no row for it -- measured: 0x003e9994, ten bytes, inside a 54-byte gap

**Observed.** `tools/crt-dispatch-names.py` finds **two** `mov edx, <entry>; jmp __cintrindisp1` stubs in `.text`,
not one. `0x003e9a38` passes the entry whose length-prefixed name is `exp` and is a map row (`_exp` after this
bundle); `0x003e9994` passes the entry named `sinh` and **no map row starts at it**. The bytes say it is a body:
`ba da d3 5c 00` (`mov edx, 0x005cd3da`) then `e9 <rel32>` onto `__cintrindisp1`, ten bytes exactly, and the row
before it (`__ui64toa`, `0x003e995f`, 27 bytes) ends at `0x003e997a` while the row after (`__aullrem`,
`0x003e99b0`) starts 54 bytes later.

**Why it matters.** The map is the project's function census: every count that reads it (`docs/STATUS.md`'s
naming percentage, `inventory/xbe_functions_by_module.csv`, the module split) is short by this body, and a
debugger cannot break on a `sinh` call site. It is also the one place where the *reason* a row is missing is
fully measured — the body is not a boundary error, not an interior block, just a function nothing references:
no `E8`/`E9` in the image targets it and no data section holds its address.

**What would settle it.** An `add` row in `symbols/xbe_boundaries.csv` paired with a creation row in
`symbols/xbe_overrides.csv` (`_sinh`, 10 bytes, evidence: the dispatch entry `0x005cd3da` carries
`04 "sinh"`), then a fresh import and a re-export to prove the census still reconciles. It is deliberately not
in the symbols bundle that measured it: an `add` moves the map's function count from 14,973 and every artifact
downstream of it, which is the boundary thread's (U36) work, while a `rename` moves no edge.

## U39. The rows that stop short are resized, and the six split natives are rows (residuals settled)

**Observed.** `tools/native-census.py --emit-boundaries` wrote the repair row for every registration body the
map lacked, and refused **six** of the 274: a map row starts *inside* the extent the disassembler accepted for
the native's body, so an `add` there would overlap it. Every one is the defect U36 folded out of the audio body.

| native body | size the `add` carries | the row inside it | that row's bytes |
|---|---|---|---|
| `0x00048ab0` | 107 → `0x48b1b` | `0x48aed` `Core_UnClass`, 46 | `push 0x235; push 0x4d3198; push 0x4d3170; call appAssertFailed` |
| `0x000a6570` | 274 → `0xa6682` | `0xa661e` `Engine_KScript`, 89 | `push 0x3ae; push 0x4e7828; push 0x4e8514; call` |
| `0x000a6690` | 197 → `0xa6755` | `0xa6732` `FUN_000a6732`, 35 | not an assert: `mov ecx,edx; mov edx,[esp+0x10]; shl edx,4` |
| `0x001135a0` | 212 → `0x113674` | `0x1135cd` `Engine_UnController`, 167 | `push 0x174; push 0x4fbcb8; push 0x4fbd94; call` |
| `0x00218350` | 401 → `0x2184e1` | `0x21848b` `Core_UnClass`, 177 | `push 0x235; push 0x4d3198; push 0x4d3170; call` |
| `0x00295820` | **92** → `0x29587c` | `0x29584b` `Engine_UStreamInterface`, 36 | `push 0x1bb; push 0x5220c0; push 0x523180; call` |

**Settled: the pairing is a verb, and all six are rows.** `tools/symbol-boundaries.py` resolves `drop` after
every `add`, so a drop's target may be an `add` in the same file (validated strictly inside the added span), and
an `add` may enclose a row the same file drops. The file now carries six `add`/`drop` pairs and the map has
**883 of 883** registration bodies. The last row's earlier reading of 348 was the `extent` column beside an end
address that says 92 (`0x29587c - 0x295820`); the add carries the 92 its own close measures.

**Settled: the 40 rows that stop short are a decode, and 39 of them are resized.** The `extent` column's
fallback stopped at the first `cc cc` and could read a *neighbour's* close — `0x00041000` declares 33 bytes on
a 144-byte body and the island said 437. `native_census.csv` now carries `sweep`/`sweep_closes`/`sweep_refused`:
a linear decode from the body's start that accepts an end only where a complete instruction closes on an
unconditional terminator, at the `cc cc` pad or exactly at the next row. It reproduces the map's own size on
**789** of the 877 rows, finds **40** that stop short, and refuses **48** with a reason. Growth is refused when a
complete close already sits between the declaration and the body's own end, so the 39 resizes are code the
declaration cut rather than a cold tail adopted — that count is 0 on this population, and `0x00046330` (which
shares its tail with `0x000463f0`) is the one row the rule withholds.

**Residual 1 (settled): `0x00260aa0` needed no second repair.** Its own `ret 8` ends at 95 and a single `0xcc`
separates it from a stray three-byte `ret 4`, so the 99-byte reading walked through padding. The sweep now stops
at the `int3` and the row agrees with its own declaration -- a file that allows one repair per address needed no
exception, and the `add`'s 95 was right.

**Residual 2 (settled): the 48 refusals were four *tail* shapes, not 48 unreadable bodies.** A body's closing
terminator is followed by something, and what it is decides the end: `pad` (`0xcc` fill of any length, and the
pad **ends** the reading because what follows it is another body), `edge`, `align` (`8b ff`, `90`, `0f 1f..`) or
`table` (dwords that all name an offset inside the body -- a `switch`'s case table), or a concatenation. The old
rule required a two-byte `cc cc` run, so it walked through the single `int3` that 39 rows end on and desynchronised
in the two dispatchers whose case tables sit behind their closing jump. The population is now **882** agreeing and **1** refused
(`0x00046330`, sharing its tail with `0x000463f0`). Growth is refused where the declaration already ends on a
terminator (ten rows, 5 to 81 bytes each), so the eight resizes are rows whose declaration was cut
mid-instruction. **Four of them are false splits and are rows plus folds now**: `0x00041d70` (32 → 130, dropping
`0x00041d90`), `0x000470c0` (235 → 293, dropping the `Core_UnClass` assert block at `0x00047109`), `0x001c6940`
(181 → 236, dropping `Core_UnTemplate` at `0x001c6996`) and `0x0020ff00` (371 → 454, dropping `0x00210073`),
whose start is a second 12-dword `rep movsd` inside the same body.

**Residual 3 (settled): the `extent` column is gone, and the decode is the only extent.** The three columns
(`extent`, `extent_source`, `extent_closes`) carried a second reading -- Ghidra's `body_bytes` where it closed,
else the island walk -- and they disagreed with `sweep` on nine rows, every one of them the island's answer
being a *neighbour's* close (`0x00041000` 437 on a 144-byte body, `0x00321e30` 3,732 on 1,808). Re-emitting the
274 creation rows settles the residual's premise before the columns are dropped: **all 274 adds already carry
the decode's size** (0 differ), so the unification moved no row -- it retired two readings that agreed where it
mattered and could not both have been right where they did not. `native-census --check` now refuses a committed
row whose decode closes past its declared size, so a resize the repair file has not written is red instead of
prose, and `--emit-boundaries` on the committed pair prints **0 add(s), 0 drop(s), 0 resize(s)** -- the control
that the file carries every repair the census earns.

**Residual 4 (settled): `0x002b7aa0` is a row.** It sits in the gap after `0x002b7560` (whose row ends at
`0x2b7a96`) and is a `switch` over D3D error codes (`0x88760826`, `0x8876081c`, ...) that names each code: 24
cases, each pushing a `.rdata` literal -- `D3DERR_WRONGTEXTUREFORMAT`, `D3DERR_OUTOFVIDEOMEMORY`, ...
`D3D_OK`, `D3DERR_INVALIDCALL` and `%08X` -- and building the string through `FString`'s constructor. **564
bytes**, closing on a `ret` at `0x2b7cd4`, with the body's own tables behind it: a 12-dword jump table (entries
`0x2b7b69`, `0x2b7b79`, ...), then a 65-byte table of slot numbers ending `05 05 05 03 04`, then the 11-byte
`int3` run at `0x2b7d45` that ends the body. The byte table is why three runs could not close it: the reader
that knew dwords desynchronised *inside* the second table and swallowed the pad's first byte, so a decode that
ran on into `0x2b7d50` (a VM state-stack body, `PopState stack underflow`) measured 2,151, and the island walk
stopped at 677. Nothing in the image calls it -- no `E8`, no dword reference at any alignment -- so the name is
`FUN_002b7aa0`: the literals name the D3D errors it reports, not a caller. The repair is the `add` plus the
creation row, both printed by `native-census --gap-add 0x002b7aa0 --name FUN_002b7aa0`.


## U40. The map's `.text` gaps hold 1,451 decodable bodies, and 399 of them nothing names

**Answered since (2026-11-22, the size that runs too long).** The gap walk measures a body that stops
short; the mirror shape is a map row whose declared size crosses the next row's start, and the second
body is the map's. `tools/symbol-extents.py` resizes such a row down to its own last terminator when only
fill follows it: **9 rows, 1,832 bytes given back**, map 4,265,132 -> 4,263,513 bytes, and **1 refusal**
(`0x00410045`, no close in front of the next row). The artifact is the only record of those resizes, so
its carry list has to name the `over` verdict -- without it a re-measurement drops the family and reports
`over 0` while `--check` stays green.

**Observed.** `tools/gap-heads.py` (`inventory/gap_heads.csv`) censuses every gap in
`symbols/xbox_functions.csv`'s coverage of `.text`. After this bundle's 595 adds the gaps are **11,070
holding 611,132 bytes** (14.5% of the section) and the rule finds **1,527 heads, 1,451 decoding (1,249
bodies, 202 islands)** covering 205,901 bytes. The controls are in the same artifact: the same rule finds
**0 bodies** in 3.3 MB of data sections, passes on 9,218 of the map's own 12,917 rows (71.4%), and the
pointer channel's base rate is 1.4% for a random gap byte against 30.4% for a map row's start, so it is a
floor. A dword outside `.text` names **369** of them, **277** in a class-table slot (269 of those in the
250 tables no registration names), a `68` push 651, a branch 46; **399** are named by nothing.

**Answered since the first entry (2026-11-20).** *The fill-less boundary*: a run reads its own relative
branches, so a terminator whose successor no branch targets is a boundary -- **154 bodies end at a split**
and 215 openings stay merged because a branch rejoins them. *The split rule needed the jump table*: a
`switch` reaches its case blocks through `jmp [reg*4+<table>]`, which no relative read sees, and the table is
inline in `.text` as consecutive addresses (**144 runs, 1,510 entries**). Over the map's own rows the relative
rule read **59 rows as two bodies**, and **348 of their 385 openings (90%) are table entries** -- so the
previous entry's "a `resize` plus an `add` repairs them" was wrong for 58 of the 59: they are one body each,
and a `resize` would cut a function at its own case block. The same channel names **0 of the gap population's
154 split heads**, which is what makes those splits bodies; the 13 it did name merged back (172 -> 159 splits
before the adds). Of the 9 rows still cut once the table is read, **8 open on something nothing names** and
stay whole; the ninth, `0x0014c260`, is a 3-byte `ret 4` that `IMusicActor`'s table names at slot 123, and the
row was resized around it (`IMusicActor_vt123`), replacing an earlier resize that had extended the row to 179
bytes through its own `ret 8`. *The 600-body block*: `family` names it -- 590 register-once thunks and 5
`_atexit` registrations -- and **all 595 are rows now**, named `static_init_<item>` / `dtor_<destructor>` from
the only thing each names. *The adds*: 537 slot-named bodies plus these 595 take the map from 15,241 to
**16,374 functions**. *The module attribution*: 265 of the 538 `<Class>_vt<slot>` rows now carry their class's
module (`Engine` 156, `stargategame` 40, `Gui` 24, ...) through `inventory/classes.csv`; the other 273 name
classes no shipped package declares. *The declaration walk's add*: the 701 slot-sitting heads are 224 declared, 40 a member's method, 423 an interface's, 7 an unnamed table's and 4 conflicts; 243 of them -- 211 declared over 119 classes, 32 member methods, 25,433 bytes -- are map rows now, each named after its declarer, and the 13 declared bodies left are the ones whose decode never closes. The gap census falls to 2,607 heads, and the artifact keeps one `add` row per body as its receipt, so the add is checked against the map with no dump.

**Why it matters.** U38's `sinh` stub is one member of what is left, and its "no `E8`/`E9` and no dword names
it" is the shape of the 399, not an exception. 277 of the bodies sit in a table slot the map still has no row
for, and 269 of those are in tables no registration names -- so a debugger cannot break on them and no name
can be built for them yet. The reading rules themselves are now measured rather than assumed: a boundary
needs a channel that does *not* name it, and the channels include the `.text` jump tables.

**Answered since (2026-11-20, the class-side half).** The 250 tables no registration names are now counted
whole -- the 232 `inventory/native_vtable_shared.csv` prefixes plus the 18 mapped tables the class map leaves
proposed -- and their installer's own call sites are read (`tools/class-table-installers.py`): **39** are
stored by a class constructor, which *bounds* each to an ancestor of that class and cannot name it (a ctor
installs its parent's table before its own), **209** are stored only by bodies no class names, and **2** by no
store at all. The 273 `<Class>_vt<slot>` rows are attributed: all **68** classes no shipped `.u` declares have a
registration site, every class's sites agree, and the body that carries the site is one translation unit of
`Engine` (39), `Core` (19), `IpDrv` (5), `XboxAudio` (2), `XboxDrv` (2) or `D3DDrv` (1) --
`inventory/native_class_packages.csv`, read by `tools/module-split.py` and `tools/native-summary.py`. What is
left of this entry is the naming half for the 39 bounded and 209 plain-only tables, and the 399 bodies.

**Answered since (2026-11-20, where those stores write).** The installer census's `install` is a
`mov [reg(+disp)], <imm32>`, which says what the store is and nothing about the field it writes, so
`tools/class-table-store-fields.py` decodes the operand over all 724 tables
`inventory/native_vtable_reach.csv` censuses. The 474 tables the registration path names are **all**
written at `[reg]` and none only into a member, which is the control the rest is read against; of the 250
nothing names, **189 are written into an object slot at least once, 49 into a member field** (`+0x28` in
24, `+0x2c` in 8, `+0xb8` in 6, `+0x64` in 2, and nine more offsets) **and 23 have no object-field store
at all** -- 20 only at `[esp+disp]`/`[ebp+disp]`, 3 into nothing a `C7 /0` store carries. So **36 of the
39 constructor-bounded tables are a member's table and not a class's**: the `at-least-<base>` bound is a
bound on the class that owns the member, and for 38 of the 49 member tables a constructor names that owner
(`SkeletalMesh` 5, `ControlChannel` 2, `XboxViewport` 2, `TextBuffer` 2, `PackageMapLevel` 2,
`TcpipConnection` 2, ...). The `base-store-ancestor` reading of a constructor's stores therefore holds
only for the 12 bounded tables that have a `[reg]` store (3 slot-only, 9 both). Two consequences: U40's
"269 gap bodies in a class-table slot" is a count of slots *in these tables*, and a member table's slots
are a member's methods rather than 269 class virtual methods; and the naming half of the 49 is a member
name with a known owner, not a class-table question.

**Answered since (2026-11-20, what the member tables hold).** `tools/class-member-tables.py` reads the 49
tables the member stores point at and censuses their slots (`inventory/class_member_tables.csv`). The
control is the class table: **all 492 class tables the class-map census covers share one slot-0 body**
(`0x00062650`) and **none of the 49 member tables carries it** -- their 49 slot-0 values are 36 distinct
bodies -- so a member table is not a class's dispatch table by its contents, not only by its store's form.
**292 slots resolve to 115 distinct bodies: 111 are stubs of 8 bytes or less, 24 are `__purecall`, 82 land
on bodies the function map does not cover and only 12 carry a real name**, so the methods of these
interfaces are mostly the compiler's default implementation. **25 of the 49 fall into 7 families**, and the
widest is the one the interface's slots describe: the 22-slot table `0x004c7860` -- written at `[reg]` by 21
bodies no class names, and at `[+0xb8]` by `LinkerLoad`, `LinkerSave`, `LinkerLoadGame` and `LinkerSaveGame`,
whose four tables differ from it in 8 or 10 slots but whose **Load pair and Save pair each differ from their
sibling at exactly one slot (0)**. The 8-slot family `0x004fc35c` (6 tables, `DemoPlayPendingLevel`,
`Level`, `NetPendingLevel`) is a **four-rung implementation ladder**: 8, 7, 6 and 0 `__purecall` slots, each
rung implementing exactly the slots the one below leaves abstract, and the implemented slots resolve to
`6=Engine_UnPenLev` and `7=ULevelBase_NotifyProgress`. `PackageMapLevel`, `TcpipConnection`, `TcpipConnectionXbox` and
`DemoRecConnection` embed the *same* one- and two-slot tables at `[+0x2c]` and `[+0x28]`. So the 269 gap
bodies that sit in a member table's slot are an interface object's methods: they are named from the member
(the owner class and the field offset, both known) and never as a class's virtual method.

**Answered since (2026-11-20, the installer census and the installer's shape).** The installer census read
`symbols/xbox_functions.csv`'s size column as hex, and it is a byte count in decimal: a short body's span
then ran past its own end and the store of the body next door was credited to it. Read at the right base
**12 rows lose an installer and three verdicts move -- 39/209/2 becomes 38/208/4** -- and all **42 mangled
C++ names** the evidence carried (the UIX screen constructors, `Core_UnObjBas`, `dtor_Movie`) disappear:
none of the 250 is installed by a body with a C++ symbol. `tools/class-table-installer-shape.py` then reads
every installer body with the ctor/dtor signatures `tools/class-ctors.py` uses. The control is the named
population: 982 of its 990 installer bodies carry a `ctor_`/`dtor_` symbol and the shape rule agrees with
that class on **978 (99.6%)**. Of the 208 plain-only tables, 347 installer bodies split **192 return `this`
/ 106 install before any call / 49 neither**, and **226 of the bodies install exactly one table** (a
self-install: the table is that object's own dispatch table inside a class no package registers). By table:
**97 are installed only by a constructor-shaped body, 29 only by a destructor-shaped one, 56 by both and 26
by bodies the rule reads as neither**. The destructor shape is a shape, not a proof: of its 106 bodies only
2 return `this` through a frame slot, so 104 carry the shape an initializer that installs the table into an
object it was handed also has -- the artifact names them rather than calling their tables destructor-only
truths. The 49 member tables are labelled in the same pass (32 of 49 `<Class>_member_<field>`, one declared
in a shared ancestor).

**Answered since (2026-11-20, what the constructors carry).** `tools/class-ctor-evidence.py` reads the
installer bodies once more and records the three channels a constructor offers beside its store
(`inventory/class_ctor_evidence.csv`, one row per table of the 724). *Literals*: 26 of the 990 bodies
behind the 474 named tables push a printable UTF-16 string, 16 of those tables push a class name and
**none pushes its own class**; the two `ini:` literals name the class that declares the config property
(`DemoPlayPendingLevel` -> `ini:Engine.Engine.DemoRecordingDevice`), so the channel is closed for naming
and open for layout -- 70 of the 246 nameless tables push a literal, 5 of them an `ini:` section that does
name a class (`0x004c93c4`, `0x004c93c8` and `0x004c93d0` are the two objects the `Canvas`/`Input` sections
belong to, `0x004fc610` the demo recording device's table, `0x005139f4` the network device's) and the rest
are field defaults (`Z:\Cache`, `D:\`, `new`, `Official.ini`). *Callees*: 169 of the 246 call a named
`Core_*`/`Engine_*` body and 31 signatures are shared by two or more tables -- the widest, 33 tables, call
only `__allmul` -- so a signature places a table in a subsystem and never names it. *Parents*: a table's own
installer is the body whose last store is that table, and its first call through the null-check thunk is the
parent's constructor; on the named population that is the script `super` 167 times, a further ancestor 211
times and a class with no script chain 53 times, **never a stranger**, and only 55 of the 246 nameless tables
get an edge (9 of them climb to a named class). The 4 tables with no installer body are not tables:
`0x004f70a0` is 2 dwords at the tail of the 44-dword run `I3DL2Listener`'s table heads, `0x005181dc` 3 dwords
into a 6-dword interface table, `0x0053f7c4` 21 dwords into a run of 2-mod-4 in-function offsets (an
exception-scope table, not a vtable) and `0x005172ec` a 27-dword run after the UTF-16 string `mesh!!`; none
has a store site inside a body of the map.

**Answered since (2026-11-20, who calls the installer).** `tools/class-installer-callers.py` reads the other
end of the edge over all **724** tables -- including the **228** the mapped census never sees -- by scanning
`.text` for the `E8` sites that target an installer body and naming the enclosing body from the symbol map
(`inventory/class_installer_callers.csv`). **688 of the 724 installers are called directly** (471 of the 474
named, 37 of the 38 at-least and 180 of the 208 plain-only, 19 of those only from a body inside a map gap --
corrected in the next entry); the control is that of the 103 named tables whose callers carry a
`ctor_`/`dtor_` class symbol, the deepest common ancestor of those classes is the table's class or one of its
descendants on **101**. **45 of the 246 nameless tables are built inside a class's own constructor**: 22 by a
group of sibling classes (so the table is the base their constructors and destructors reset to -- `Level`/
`NetPendingLevel`, `TcpipConnection*`, `VertexStream*`, `RenderDevice`, `Channel`'s four subclasses, the two
property-factory families), and 23 by one class that already owns a different table at another address
(`Texture` 18 slots, `D3DRenderDevice` 65, `XboxViewport` 1/2/56, `StaticMesh` 9/9/2, `SkeletalMesh` 2, …), a
second array that class's constructor writes -- 11 of the 23 into a member field, so the store-field census
is the discriminator and the 12 written only at `[reg]` are the residue. The **per-body read U40 asked for
on the 29 destructor-shaped and 26 unclassified tables is now measured from the callers**: 10 carry named
`dtor_` callers and every one of those is a group of **sibling destructors** that reset the pointer to this
table before calling their own base's (`AudioSubsystem`+`Input`, the material family, `CameraEffect`'s eleven
screen classes, `D3DRenderDevice`+`NullRenderDevice`, the two download classes, the buffer pair, the
`VertexStream` family), so a destructor-shaped installer is a base destructor and the table it stores is the
base's vtable, not a table whose constructor went missing. The rest of the 58 are 28 called only from bodies with no
class symbol, 7 from a body inside a map gap, 5 with no `E8` caller and 8 with no installer body.

**Answered since (2026-11-20, whose object the store writes).** `tools/class-store-provenance.py`
resolves, for every store of the same 724 tables, the *base register* inside the storing body and the
`ecx` every `E8` into that body passes (`inventory/class_store_provenance.csv`): the thiscall prologue's
`mov esi,ecx` makes the store's base the callee's own object, a `lea ecx,[esi+0x60]` at a call site makes
it the address of one of the caller's members, a frame slot makes it a temporary, and an absolute operand
makes it a `.data` singleton. The control is the 474 named tables: **345 are installed with the caller's
own `this` and 100 with a base level's** -- a level writes its own table and calls the next level's with
the same object -- and 29 are mixed because one class is constructed both as a member and as a temporary.
**The twelve tables written only at `[reg]` are not a second array of the owner's object**: five resolve
to a base level (`0x004c93d0`, `0x004c94b0`, `0x004d2400`, `0x004d34d8`, `0x004d3af0`, which are exactly
the `parent_va` of `XboxViewport`, `XboxClient`, `XHVVoiceSubsystem`, `ObjectExporterT3D` and
`TextBufferFactory` in `inventory/class_table_parent_edges.csv`), four to the address of a caller's member
(`0x0051bc20` at `+0x14`/`+0x184`, `0x0051bc4c` at `+0x78`/`+0x7c`, `0x0051d80c` at `+0xc0`, `0x0052bbf8`
at `+0x4754`), one to an allocation and two to a mix; on the six second tables that have both channels in
the image the store's `[reg+disp]` and the caller's `lea` agree on the offset **6 of 6**. Of the 250
nameless tables, **29 are a caller's own object, 39 a base level, 13 a member's address, 27 a frame slot,
33 an allocation and 5 a global**, and the 20 `frame-only` tables split 4/2/2/1/6/5 across those
(four frame slots, two allocations, two globals, one own object, six mixed, five with no direct caller),
so a spilled address is a table installed into an object this read can name, not a table nothing installs.
The five globals are singletons: `0x005174a8` into `0x7ab9e8`/`0x7aba2c`, `0x00517588` into
`0x7ab9d8`/`0x7aba1c`, `0x0053a194` into `0x7b9360`, each behind a one-shot flag (`0x7ab9f8`, `0x7b936c`),
and two more are only ever passed a global's address. The register-carried install (`mov reg,<table>` then
`mov [reg2(+disp)],reg`) is real but rare -- **1 of 724** tables, and that one also has an immediate store
-- so the immediate census is not missing a population.

**Answered since (2026-11-20, the receiver out of arithmetic).** `tools/class-receiver-reads.py` reads the
same store sites one instruction deeper over exactly the two residues above -- the 109 `mixed` and the 21
`no-direct-call` rows -- into `inventory/class_receiver_reads.csv` (130 rows). **21 of the 109 mixed tables
construct their object in place inside a dynamic array**: `mov eax,[esi]` (the array's data pointer),
`imul edi,edi,<size>` or `shl edi,<n>`, `add edi,eax`, `mov ecx,edi`, so `ecx` is the new element itself
and the stride is its size -- seven strides, 0x4 (10 tables), 0x138 (4, the `SkeletalMesh` member
tables), 0x1c (3) and one each of 0x6c, 0xb0, 0x4c and 0x20. **The array is always a local of the caller
body**: all 21 load the data pointer out of a frame slot (4 of them, the `SkeletalMesh` group, also through
a pointer a frame slot spilled), `0x0051faa0` also reads one at `this+0x1438` and `0x00517ff0` one out of
a global at `0x7b940c`, so the element belongs to a `TArray` the unnamed body keeps on its own stack and
naming it is naming that body. **3 are a fixed object in `.data`** -- `0x0051707c` -> `0x7b53c8`,
`0x0052352c` -> `0x7b74c0`, and `0x00518080`'s single installer `0x001f4450` is handed **16 distinct
objects** (`0x6e7a48`, `0x7ab94c`, `0x7ab96c`, `0x7ab98c`, ..., `0x7b5cf8`), so it is the batch constructor
of a family of module singletons -- **10 are the pointer stored in a field** (the field itself is reached
with `lea` and was already read as that field), and **72 a class built both as a member and as a
temporary**, which is a fact about their callers rather than a gap. **1 stays unresolved, and the other two are read.** `0x00564da4` and `0x00564dbc` were never receivers: the
table is written into a frame slot of the installer body itself, and the caller's `ecx` is `0x17`, a value the
body is handed -- `deep()` already refused it as a receiver and `kind()` counted it as the residue, which is
fixed. `0x0051b0cc` is read at the instruction and left as the artifact's one unresolved row: its five store
sites are one loop (`mov ecx,[esi]` / `test` / `call [edx+4]`, the element's destructor; `mov eax,[esi]` /
`test` / `mov [eax],0x51b0cc` / `push eax` / `call [edx+8]`, `operator delete` / `mov [esi],0`), so the table
is written into the object a `TArray` element points at as it is destroyed and freed -- the element is a
pointer (the `shl eax,2` one instruction earlier is the stride the walk reports as 1) and the class the table
belongs to is the element's, which nothing in the image names.

**A temporary now has a size, and the size is the class's registered one.** The receiver of an
installation into a fresh object is read as `new(<arg>:<callee>)` -- the immediate pushed before the call
that returns it -- and joined against `inventory/class_registrations.csv` it agrees with the class's
`object_size` on **11 of 11** tables a registration names (`0x004d0480` 0x4fb4, `0x004d05e0` 0x4fc8,
`0x004fcc08` 0x4f90, ...), which is what makes it a size for the tables no registration names.

**9 of the 21 callerless installers are reached, and the channel names the reader.** 6 by a class-table
slot -- three of them slot 39 of the emitter's own table, so `0x0051d300`, `0x0051d444` and `0x0052086c`
install `SparkEmitter`, `SpriteEmitter` and `TrailEmitter`'s base table from that class's own virtual
method, and `0x004d0d80`/`0x004f7070` from slot 30 and 36 of `0x005045e0`/`0x004d1f88` -- 1 by an `E9` tail
jump (`0x004eaf68`, from `0x000bd578`) and 4 by a dword that holds the body (three in the section named
`DOLBY` under `0x0051a810`, one in `.rdata` for `0x00523008`). **One** of the twelve (`0x00518120`) is pointed at by nothing
that the image carries -- it is the only one of the 21 whose installer the reachability fixpoint also finds
unreferenced -- and the other eleven are called, ten of them from a body inside a map gap. "Nothing
instantiates it" therefore holds for one table, not for twelve.

**A store form the two older censuses misread, found and fixed in this read.** `C7 84 24 <disp32>
<imm32>` is an **eleven-byte** store -- a frame slot past `disp8` -- and both
`tools/class-table-store-fields.py` and `tools/class-store-provenance.py` computed its immediate at the
ten-byte offset, so they read the displacement's last byte and lost the table. The form occurs **1,038**
times in `.text` and **6** of those stores carry one of the 724 tables; read at its own length it gains
stores on four tables (`0x004c7860` 38 to 41, `0x0051707c` 1 to 2, `0x00517e88` 1 to 2, `0x00564dbc` 2 to
3), moves `0x00564dbc` from `own-object` to `mixed` -- the 109th mixed row, and one of the 3 unresolved
here -- and leaves every one of the 724 store-form verdicts unchanged. All three tools now read each form
at its own length and pin the `disp8` SIB, the `disp32` SIB and the absolute form in their selftests.

**Answered since (2026-11-20, what the unnamed tables are).** `tools/class-plain-tables.py` reads the
250 tables' *contents* instead of their stores (`inventory/class_plain_tables.csv`, 250 rows). **18 carry
the class-table prefix** -- the three bodies (`0x00062650`, `0x00062660`, `0x00062670`) that all 474 named
tables start with and none of the 49 member tables does -- and the other **232 are interface vtables**, the
same kind of object as a member table's at a receiver that is the object's own slot. The split is not this
tool's alone: `inventory/native_vtable_shared.csv` lists exactly those 232 as the tables that share no
prefix with any class table. **The 18 are the native ladders' heads.** 17 are the `parent_va` of named
classes -- the thirteen `*Property` classes under `0x004d17a8`, `Const`/`Enum`/`Struct` and the property
table under `0x004d1468`, `AudioSubsystem`/`Input` under `0x004c78c0`, the four channel classes under
`0x004fa390`, `NetPendingLevel`/`DemoPlayPendingLevel` under `0x004fc588` and `Level` under `0x004fc4f0`,
`D3DRenderDevice`/`NullRenderDevice` under `0x004eaea8`, the five vertex-stream classes under `0x005178d8`
and `TcpNetDriver`/`TcpNetDriverXbox`/`DemoRecDriver` under `0x004d0318` -- and the five base levels the
previous entry left open are five of them. That is also why no registration site names them: a site names
the table its own class's constructor stores last, and these are the rungs *above* the classes whose
destroyers reach them. **18 of the 232 interfaces are named by their own slots**: the map's masked-symbol
matches against `uix.lib`/`xvoice.lib`/`xonline.lib` put one class's methods in two or more slots, so
`0x0053f9ec` is `CUIPlugin`'s vtable, `0x00540484`/`0x005404bc` are `CEncoderXMO`'s, `0x0053f808` is
`CVoiceMailPseudoFeature`'s, `0x0053f8a0` `CPlayersFeature`'s and so on -- the first names this population
has had. The channel reaches **none** of the 49 member tables (1 of their 292 slots carries a class scope, and
one slot cannot name a table), so a member's interface *type* stays open while its own name does not,
and 214 of the 232 interfaces carry no mangled class at all.

**Answered since (2026-11-20, four of the 18 heads earn names).** The heads' slot bodies name the file they
assert in (`inventory/class_slot_tokens.csv`), and `tools/class-table-names.py`'s `slot-file-token` rule turns
that vote into a class for the four whose file is a family the image already resolves: `0x004d0318`
`NetDriver`, `0x004d03c8` `NetConnection`, `0x004fa390` `Channel` and `0x004c93d0` `Viewport` -- 474 to 478
named of 492. The file-to-class step is the one stated literal; every other condition is measured, and each
can refuse the name: the class must be a literal some registration site pushes, that site must install no
table of its own (it throws the shared default constructor `0x00034650`, so this is exactly the class the
registration path cannot name), every *named* table carrying the same file must be at least as long and have
an object at least as large (490 of 490 measured rungs are monotone), and no shorter unnamed table may carry
the file -- that one would be the better head. **The 14 that remain carry `UnObj` alone**, the token on all
492 tables, so this route has no vote for them at all: the object root `0x004c78c0` and the property head
`0x004d17a8` stay unnamed for that reason and would need a channel other than their slots.


**Answered in part (2026-11-20, what the 232 interfaces are to each other).** The question in front of the
naming one -- *which of these tables are the same interface* -- has an answer the image does give.
`tools/class-interface-shapes.py` reads the 232 slot vectors (`inventory/class_interface_shapes.csv`, 232
rows) with `class-member-tables.py`'s kin rule unchanged: the 232 tables are **216** distinct vectors
(**27** repeat another's vector exactly, a per-translation-unit copy), the rule joins **137** into families
of two or more and leaves **95** alone, **132** families in all. The largest is **31** tables of 22 slots
held at `0xb8` by `LinkerLoad`, `LinkerSave`, `LinkerLoadGame` and `LinkerSaveGame` plus 27 anonymous tables
whose objects run from `0x58` to `0x8064` bytes -- one archive interface with per-class overrides; the
second is **10** tables of 9 slots, three of them exact twins, and two of its members are the tables this
entry already reads as `SparkEmitter`/`SpriteEmitter`/`TrailEmitter`'s base, so it is the emitter
hierarchy's interface. The roles are disjoint and there are only two: **18** tables named by a slot's masked
class scope, **49** held by a named member field (`LinkerLoad,LinkerSave@0xb8`), **165** with neither -- and
**no family holds both a named and an unnamed table** (0 of 132), so a slot-symbol name does not propagate
down a family. **The 49 member tables are 49 of the 232**: all 49 `table_va`s are rows of
`class_plain_tables.csv`, so the member population is not a neighbouring one, and what separates the two is
the store -- a member field or the object's own slot. A member's *type* is therefore the shape plus the
family (`LinkerLoad` and `LinkerSave` hold one table at one offset), not a name this population lacks.

**What would settle the rest.** Naming the 18 is a class-record question, not a body question: their
ladders, slot counts and children are read, so what is missing is a name source for header-declared engine
classes -- the static initialiser that writes the class record's name field -- and `docs/NATIVE_CLASS_TREE.md`
is where those initialisers are censused. **Two of the routes this entry named are now measured and gone
(2026-11-20).** The runtime read is not one: an object's `+0x24` gives its `UClass` and the class's `+0x20`
its `FName`, but **0 of the 18 appear in either booted read** -- `inventory/live_class_tables.csv` names
179 tables at the title screen and `live_class_tables_m00.csv` 189 with M00 loaded, every one of them
already named -- and the base rate is why that settles nothing about them: **285 of the 474 named tables
are absent from both**, because only a class whose default object is constructed is in the array. And the
**slot-body read is a file, not a class**: the map names a body after the assert path it inlines
(`Engine_UnChan`), and `tools/class-slot-tokens.py` tallies that vote per table
(`inventory/class_slot_tokens.csv`). Four heads carry a token no other table carries except their own
named descendants -- `0x004d0318` `UnNetDrv` (`TcpNetDriver`/`TcpNetDriverXbox`/`DemoRecDriver`),
`0x004d03c8` `UnConn` (`TcpipConnection`/`TcpipConnectionXbox`/`DemoRecConnection`), `0x004fa390` `UnChan`
(`ControlChannel`/`FileChannel`/`VoiceChannel`/`ActorChannel`) and `0x004c93d0` `UnCamera`
(`XboxViewport`, one slot above it) -- and each shares its slot count with those children, so the head is
the level they extend: `NetDriver`, `NetConnection`, `Channel`, `Viewport`. Only **13 of the 474 named
tables** carry a token that starts with their own class name, so the token corroborates a ladder and does
not name a class; writing those four in needs a token-to-class rule in `tools/class-table-names.py`. The UE2.5 reading of the ladders (`UField`, `UProperty`,
`USubsystem`, `UChannel`, `ULevel`/`UPendingLevel`, `URenderDevice`, `UVertexStream`) is a reading of the
shipped hierarchy and not a measurement: the image carries no name string for any of them. For the 165 anonymous
interfaces the name is the *body's* -- a slot body no symbol names cannot name the interface it
implements -- so the per-body read is the same one the 399 bodies need, and it is owed one table per family
rather than one per table; the 49 member-held ones already carry their name from the field. The 49 member tables keep their per-member naming pass (the member's own name is built from
its field). The 12 installers nothing points at are candidates for the dead-code question
`tools/native-unreachable.py` owns.

**Answered since (2026-11-20, the rungs and the families).** Two residues of this entry now have a size and a
control. The 88 edges into the 24 unnamed heads are the override census those classes never had
(`tools/class-ladder-rungs.py`, `inventory/class_ladder_rungs.csv`): 490 edges read, **353 `extends`, 123
`identical`, 14 `shorter`**, and the 372 script-linked edges the read reaches reproduce
`class_virtual_overrides.csv` exactly once that file is regenerated -- the committed copy was diffing three
texture classes against `Texture`'s table instead of `WaterTexture`'s. **13 of the 14 `shorter` rows are two
over-read extents**, `0x004c7c78` (32 slots, not 34) and `0x00521f80` (at most 31, not 34), whose surplus
dwords are not function starts (they sit inside `CLiveEngine::SeparateTextAndIcons`,
`ASN1Dec_KERB_AP_REPLY` and `Core_UnMath`), so the rungs are the cheapest test of a class table's real
length. The per-body read the family census owed is **89 representatives over 135 tables**, not 165 tables:
30 of the 165 anonymous tables sit in a family a slot symbol or a member field already names. The 27 exact
repeats are **per-class, not per-translation-unit** -- 3 groups hold two or more owner classes, 3 one class's
name beside a table whose owner is unread, and 5 groups (11 tables) carry no class.

**Answered since (2026-11-21, what the 89 representatives hold).** `tools/class-interface-behaviour.py` reads
every slot of the 232 interface tables (`inventory/class_interface_behaviour.csv`, 232 rows and a census row):
**165 hold a body the map decodes (657 slots), 151 call something, 48 own only a gap head and 19 hold no body
at all.** On the 89 owed representatives the split is **56 with a mapped body, 26 that own only a gap head
U40 already decodes, and 7 that are the compiler's defaults** -- so the per-body read is 56 bodies, not 89,
and the 26 are an add on the map's existing route. The channel that was hoped to name the 56 does not: of the
14 tables carrying both a callee file and the slot's own assert token, **0 agree and 14 disagree**, because a
callee file is the file of the code a slot *calls* (`UnTemplate` on 7 representatives, `UnClass`,
`D3DResource`, zlib), and **none of the 52 tables whose slot bodies push a printable literal pushes a source
path**, so the map's `<Module>_<File>` token is not the pushed assert string of this build. The interface
slots hold **342 bodies outside the function map over 257 distinct gap heads -- 213 in exactly one table and
44 shared by two or more -- 42 of the shared at the same slot index and 2 across indices -- and those are U40's slot-named bodies, not the 399 that
nothing names. What is left of this entry: the 56 mapped representatives' reads, the extent rule, the 399
bodies, and a name for an interface from a member field or a caller rather than from its own slots.

**Answered since (2026-11-21, who builds the interface object).** The two channels this entry left -- a
member field that holds the object and a caller whose class is known -- are one join, and
`tools/class-interface-installers.py` reads it from the store sites the provenance census already measured
(`inventory/class_interface_installers.csv`, 232 rows and a census). **36 of the 232 tables are stored inside
a class constructor** -- and **35 of those are the member tables the field already names**, so that channel
is the member-field channel read from the code side and names nothing new; the one anonymous table it
reaches is `0x0051d830` (9 slots) in StaticMesh's constructor. **19 more are stored by a body a constructor
calls, 11 of them anonymous and 7 owed representatives**, and the `ecx` the constructor loads before the
call places the object: `this+0x4754` for `0x0052bbf8` in D3DRenderDevice, `+0x184` in VertMesh, `+0x7c` in
SkeletalMeshInstance, `+0x34` in StaticMesh/StaticMeshInstance, `+0x94`/`+0xdc`/`+0xf8` in
StaticMesh/TerrainSector, and a nested member for `0x0051ffd8` (Texture) and `0x00520248` (Cubemap). **That
names a class and an offset, not the interface**: the field gets a name in the `Linker_member_0xb8`
convention and the interface at it stays anonymous. **172 tables stay `unnamed-holder` (149 of them
anonymous) because the store body and every caller install no class table**, and 4 anonymous tables have no
store site in the provenance census at all. The remaining residue of this entry: an interface's own *name*,
the 4 no-site tables' locator extent, the 26 gap-head representatives' add, and the 2 shared heads whose two
slot indices differ.

**Answered since (2026-11-21, what a body says about its own file).** The per-body naming route this
entry ends on has now been read at the body instead of at the map row, over all 1,451 gap heads and every body
the map has (`tools/gap-body-files.py`, `inventory/gap_body_files.csv`). **The map's `<Module>_<File>` names are
the build's own assert references**: of the 1,321 bodies whose name is such a token, 1,282 hold a code site
whose dword is the assert path of that file, **0** hold a different file's and 39 hold none -- an exact control,
not a rate. The reference is a *pushed address* (the `imm32` of a `68` push, never a printable literal), which
is why the printable-literal read found no source path in any of the 52 tables it tested. **Of the 1,249
gap-head bodies, 1 holds such a site**: `0x0007e3b0`, 65 bytes, two pushes of `UnVcWin32.cpp`, so the body
earns `Core_UnVcWin32` (the add is not in that bundle: a map row moves five artefacts). 43 hold a printable
string -- a subsystem, never a class -- 457 call a body the map names (23 distinct callee files, `Core_UnTemplate`
19 of them) and 1,161 hold none of the three. **The interface representatives' 150 gap heads are 109 bodies and
41 that are not** (36 jump-table islands of 3-6 bytes and 5 that never close), so the 161 gap slots over-count
the methods they hold by 41; of the 109, 0 hold an assert path, 2 a string and 61 a call into a named body. The
per-body read therefore cannot name an interface, and what is left of this entry is the 56 mapped
representatives' reads, the 399 bodies, and a name from a member field or a caller.


**Answered since (2026-11-21, every page states the population the last round measured).** The registration
population moved to **478 named of 492** and **246 unnamed** (37 a class constructor bounds, 205 stored only
by bodies no class names, 4 with no store) when the slot-file-token ladder named `0x004c93d0` `Viewport`,
`0x004d0318` `NetDriver`, `0x004d03c8` `NetConnection` and `0x004fa390` `Channel`; the pages that still
quoted the pre-round 474/250/208/38 -- this page's `U40` siblings, `docs/systems/CLASS_REGISTRATION.md`'s
hand-written paragraphs, `docs/NATIVE_CLASSES.md`, `docs/NATIVE_CLASS_TREE.md`, `docs/SYMBOLS.md` -- now
carry the blocks' numbers, and the generated blocks agree with their prose. Four consequences the round did
not itself state: the class tables `class-plain-tables.py` reads fall from 18 to **14** (232 interfaces
unchanged, 214 of them unnamed); `0x0007e3b0`'s add moves five artifacts and is still not in; the
`class-interface-behaviour` representative list is **55 mapped + 26 gap-head + 7 default** after the family
merge (the `56` in the paragraph above is that round's 89-representative reading); and the gap-heads census,
regenerated against the same map, moves **277 -> 279** bodies in a table slot, **269 -> 264** in the 246
tables no registration names, and **7 -> 12** tables whose slot body carries a class name, because eight
gap rows now sit in a slot of a table the round named. What was left of this entry: the 55 mapped representatives' reads, the `Core_UnVcWin32` add, and the
399 bodies nothing names.

**Answered since (2026-11-21, the gap census's one assert-named body is a map row).** `0x0007e3b0` is a row:
65 bytes, `Core_UnVcWin32`, the fourth body of that file's family in the map (`0x0007e360` 37, `0x0007e390` 32,
`0x0007f4e0` 183), created by an `add` in `symbols/xbe_boundaries.csv` plus the `symbols/xbe_overrides.csv`
creation row it needs. The assert path the body pushes (`UnVcWin32.cpp` at `0x0007e3be` and `0x0007e3dd`) is the
name's evidence, not a family guess. The map is **16,375 functions / 16,853 symbols**; the gap-head census falls
1,451 -> **1,450** heads and its assert channel 1 -> **0**, because the one hit is the row; the module plan moves
one Core function (3,309 -> 3,310) and the status pair 8,319/16,374 -> 8,320/16,375. **The 399 bodies named by
nothing are 398.** What is left of this entry: the 55 mapped representatives' reads and the 398 bodies.
**Answered since (2026-11-21, the unreachable census caught up and its named count was wrong).** The census was
1,402 map bodies and 2,599 names behind: re-run against the 16,375-body map it reads **3,773 dead of 19,617**
(was 3,779 of 19,507) in **426 runs**, and 8 addresses leave the dead set because the map no longer has a row there
while 2 enter (this bundle's `0x0007e3b0` and `0x003e9994` `_sinh`). Its `named` count was reading the padding
rows' `-` as a name -- the old 799 was 673 nameless padding rows plus 126 named map bodies -- so counted over map
rows it is **2,702**, and **2,550 of those are shipped-library symbols**, 78 `<Module>_<File>` tokens and 74 other
identifiers: the dead population is mostly statically linked library code, not game code the linker kept. The
attribution artifact was a one-row patch and its full re-run moves **1,968 of 16,375** rows (7,370 labelled,
1,943 asserted, 538 new seeds); `native_class_packages.csv`, `class_interface_installers.csv` and
`class_installer_callers.csv` re-run byte-identical, so no verdict moved with them.

**Answered since (2026-11-21, the head rule's two tests apart -- and the openings it never named).** The
rule's recall was one number (9,218 of 12,918 rows, 71.4%); separated, the map's own rows say **9,218 pass
both tests, 1,528 have the fill but an opening neither table names, 1,753 have the opening but no fill in
front, and 419 have neither**. The boundary half is not a hole in the rule: **1,851 of the 2,172 no-fill rows
stand behind a terminator**, which is exactly the split arm's evidence, so a body behind code is found when
its opening is one the prologue test accepts. The prologue half was the real miss, and twelve openings were
admitted to it after measuring each one's two counts (map rows it opens against pad-bounded data openings it
matches): `a1 <imm32>` 841/8, `self-return` (`8b c1`) 85/0, `8b 41 <disp8>` 82/0, `global-load-ecx` 77/0,
`fpu-arg` 73/0, `getter-disp32` 47/0, `sse-load` 48/0, `zero-return` 42/1, `add-reg-imm8` 26/0, `push-arg`
25/0, `global-load-edx` 21/0, `bare-ret` 20/0 -- while `a3 <imm32>`, the shape that looked like `a1`'s
mirror, opens **0 rows against 7 data openings** and is refused. The census moves **1,526 -> 2,850 heads,
1,248 -> 2,362 bodies, 205,836 -> 296,532 bytes (34.0% -> 49.0% of the gap bytes)**, **807 named by no channel**
(398 -> 807), and the bodies sitting in a class-table slot move **279 -> 701** (122 tables class-named
against 12). The section's 56-item interface representative list is unaffected: its 26 gap-head
representatives were already heads. **PR #808's claim that the three unlisted interface constructors open "a
prologue the census does classify (`mov-eax`, 185 heads)" was wrong**: they open `8b c1`, which the shared
table has never named (`b8` is `mov eax,imm32`), and all three are heads now at 24, 106 and 17 bytes --
`0x000e1700`, `0x001df4f0`, `0x00200600`. What is left of this entry is the 26 gap-head representatives' add
and the bodies no channel names.

**Answered since (2026-11-21, the table's own bytes and the defaults read as bodies).** Three of this
entry's last residues are now read to their end. **The RTTI channel is shut for every table, with the
image's own control**: `tools/class-interface-rtti.py` reads `vftable[-1]` as an MSVC
`RTTICompleteObjectLocator` for all 724 tables (232 interface, 492 class) and **0 of them carry one** --
353 have a zero dword, 371 a mapped pointer that is not a locator -- while the image's four decorated names
(`.?AVexception@@`, `.?AVlogic_error@std@@`, `.?AVlength_error@std@@`, `.?AVout_of_range@std@@`) are the
control: two hosts pass the whole chain and two are refused on the signature, and no dword in the image
holds any host, so RTTI was emitted for the CRT's throw types and never for a class table. **The 327
default slots are 27 bodies in eight shapes**: 116 slots are one 3-byte `xor eax,eax; ret`, 38 the
`__purecall` handler, and the rest return `this` (2 bodies), a field of `this` (3), a field pair (1), a
constant (6, the values 1/2/4/8/24), `-1` (1) or nothing (7 bare returns) -- so an unoverridden interface
method is defined behaviour, and the 7 representatives that owe no read hold 42 slots that are 33
`__purecall` and 9 addresses outside the map, i.e. interfaces nothing implements rather than code the map
has not read. **The four tables "nothing installs" are installed by their own constructors**: each store is
a `mov [<reg>+disp], imm32` into the object's dword 0, three in constructors no map row and no gap head
starts (17, 24 and 106 bytes, all opening `mov eax,ecx`) and one in a 73-byte `push-imm` gap head, and the
24-byte one leaves the fresh-object sentinel `0xdeaddead` at `+0x5c`. What is left of this entry: the 55
mapped representatives' *slot vectors* as an index (their bodies are read, and no channel in them names an
interface), the 26 gap-head representatives' add, and the 398 bodies named by nothing.

**Answered since (2026-11-21, who declares a slot body).** The census's slot channel records **one** table per head -- the first
dword outside `.text` that resolved into a slot -- and a body a class declares sits at the same index in
every descendant table that does not override it (**489 tables for the widest of the 701 bodies**), so the
recorded table is a first hit, not a declaration. `tools/class-slot-declarers.py` reads all 724 tables (492
class, 232 interface; `inventory/class_slot_declarers.csv`) and walks each table's class up the **measured
parent edges** (`inventory/class_table_parent_edges.csv`): the declarer is the highest table whose slot at
that index still holds the body. The 701 slot bodies split **224 declared exactly, 7 declared by an unnamed
table (`0x004fcfe0` 3, `0x004d34d8`, `0x004d3af0`, `0x004c94b0`, `0x004fc588`), 4 two-independent-
declarations, 40 a member table's method, 3 that neither a class name nor a parent edge reaches, and 423 an
interface's method**. The declared 224 are 21,613 bytes over 129 classes. **The control is the map's own
names: 531 of the 538 `<Class>_vt<slot>` rows agree with the walk, and 7 name a class that inherits the
body** -- `GameEngine_vt33`/`_vt54`/`_vt55` (Engine's), `XboxViewport_vt51`/`_vt54` (Viewport's),
`TcpipConnection_vt39` (NetConnection's) and `StrProperty_vt41` (an unnamed table's, `0x004d17a8`). Over the
census's own 221 slot names, 219 agree and 0 disagree. **Walking the parent edge rather than the class name
is what turned the last seven answers over**: Engine's slots 34-37 and 45-47 are past `Subsystem`'s 31-slot
table and are Engine's own, where a name-based walk stopped at `Subsystem` and could only say "at or above
Engine". Five bodies the pointer channel named but no class did gain a class declarer (`0x0001db40`
`LodMeshInstance` vt42, `0x000bd360` `MeshInstance` vt86, `0x000bd380` `LodMeshInstance` vt91, `0x00167f50`
`MeshInstance` vt76, `0x002c12a0` `NetPendingLevel` vt31); twenty bodies sit at two or more slot indices,
which no single name carries. **The 26 gap-head representatives are in the 423** -- none is a class
declaration, so their add is settled as blocked on an *interface* name, not on a read. And the 701 slot
bodies are disjoint from the **807** bodies named by nothing (counted over the 2,749 decoded bodies, not the
2,850 heads): a slot is a reference and those 807 have none, so the two residues are separate work.

**Answered since (2026-11-21, what stops the walk's 35 residue bodies).** The declarer walk above leaves 35
bodies under a reason rather than a name, and `tools/declarer-residue.py` reads each reason against the image
with objdump as the instruction reader (`inventory/declarer_residue.csv`, 35 body rows and a census), because
the gap census's shape decoder is itself under test. **All 13 undecoded declarations close.** Four are cut by
an out-of-line `check()` block -- the row above opens `push line; push file; push function; call 0x0058a30`
behind no padding and the body branches over it (`0x0002f120` XBoxAudioSubsystem vt36, `0x00032480`
XHVVoiceSubsystem vt32, `0x00155cf0` Level vt47, `0x00173700` MeshEmitter vt39), so the gap ends inside the
body; three close past a map row that is not a `check()` block; four cross an inline jump table, which a
linear read cannot bound; and two close before the row above and are addable as measured -- `0x00078ae0`
FixedArrayProperty vt42 at **157 bytes** and `0x0007be00` StructProperty vt43 at **1,173 bytes**, neither
span holding a map row. **The 4 conflicts are the linker's identical-code folding**: a 1-byte `ret`, a 4-byte
`mov eax,[ecx+0x38]; ret` and a 21-byte getter pair, each held at two or more slot indices of classes that are
neither ancestor nor descendant, against the map's own **105 duplicate groups over 805 bodies** as the
control, so the page's "not decided here" is decided. **The 18 named by nothing** split into 8 member bodies
in three unlabelled member tables (`0x0051724c` field `0x38`, `0x0053f7f0` and `0x0053f888` field `0x8`) and
10 declarations on 7 class tables no registration names -- whose children the registration does name
(`ObjectExporterT3D`, `TextBufferFactory`, `XboxClient`, `ChannelDownload`/`HTTPDownload`,
`DemoPlayPendingLevel`/`NetPendingLevel`, the property classes, `IndexBuffer`/`SkinVertexBuffer`) -- so the
name needs an owner for a field or a class for a parent table, and the five parents that could be guessed are
in neither `Core.u`'s nor `Engine.u`'s `ScriptText`.

**Answered since (2026-11-21, three of the 13 were the census's own refusal).** The declarer residue's 13
undecoded declarations were read with `objdump` in the entry above; three of them turn out to be bodies the
census's *decoder* refused, not bodies without an end, so they are now in the map: `0x00078ae0`
(`FixedArrayProperty_vt42`, 157 bytes), `0x0007bc10` (`StructProperty_vt42`, 461) and `0x0007be00`
(`StructProperty_vt43`, 1,173). Two rules were missing. The `0x66` operand-size prefix was skipped and every
immediate then read as `imm32`, so `66 c7 06 28 00` consumed seven bytes instead of five and `66 3d 30 00`
six instead of four; `vcall-receiver.decode` now reads the prefix for the arith-immediate group, `A9`,
`B8-BF`, `68`, `81`, `C7`, `69` and `F7 /0|/1`, and the map's own `.text` rows are the control (decode-to-size
12,355 -> 12,410, no-close 778 -> 739). The tail rule did not know MSVC's `lea r,[r+0]` alignment nop, so
`0x0007bc10` read through its own case table and through the next class's body: one 1,669-byte body where the
class tables declare two. `native-census._align_at` reads modrm mod 01/10 with reg == rm and a zero
displacement as the nop it is, and the pair now reads 461 + 1,173. **The control over the data sections had
to be corrected for the same reason**: the null population's DSOUND arm is code (the map places 427 rows in
that segment), so its 0 was a decoder artifact and stands at 403 bodies now; only `.rdata` (0 of 216 runs) and
`.data` (0 of 13) are a null population. What is left of this entry: the 26 gap-head representatives' add,
the 807 bodies named by nothing, the 4 bodies a `check()` block cuts in half (a row of their own inside the
function, so one contiguous map row cannot carry them), the 3 that close past an ordinary row and the 3 that
cross an inline jump table.
**Answered since (2026-11-21, the declared residue closes).** Two rules finished the walk's 13
undecoded declarations. A map row inside a declared body's measured span that no direct `call`/`jmp`
site and no class slot holds is **interior code**, not a function -- an assert block, a block entry the
body's stream flows into, or bytes that are not an instruction boundary of that stream -- and
`symbol-boundaries.py`'s `add`+`drop` pairing is the repair, so 7 bodies were added at their declared
start with their measured end and 8 fragments folded into them (4 `check()` blocks, 2 block entries, 2
addresses Ghidra started off the stream). A switch's own dword table (`jmp *disp(,%reg,4)`) is laid
behind the function's last instruction, so a terminator whose successor is that table bounds the body
with no pad run after it -- Mover 419 bytes, D3DRenderDevice 83, GUIController 1601, where a linear read
had closed inside the next class's body. The map is 16,620 rows / 4,223,304 bytes over 16,621 / 4,217,715,
the gap census 2,599 -> 2,591 heads, the declarer census 459 -> 449, and **0 declared bodies remain**.
What is left of this entry: the 8 member bodies in three unlabelled member tables, the 10 declarations on
7 class tables no registration names, the 4 linker-folded bodies, the 424 interface-only bodies and the
807 bodies no channel names.

**Answered since (2026-11-21, the member tables' owner is the class whose constructor stores them).** The two
store censuses looked for an UnrealScript class around each store body, and the three member tables this entry
left unowned hold UIX/XMO interfaces whose class is in no package. The storing body's own symbol is the
channel: `??0CVoiceMailPseudoFeature@UIXNamespace@@QAE@XZ` and `??1CVoiceMailPseudoFeature@@UAE@XZ` both store
`0x0053f7f0` at `[this+0x8]`, `??0`/`??1CPlayersFeature` store `0x0053f888` at `[this+0x8]`, so both censuses
merge a `cpp_ctors()` map into the ctor roster and the member census labels 40 of 49 (35). The six member
bodies those two tables held are map rows now (`<member>_vt<slot>`, 6 adds, map 16,633 -> 16,639 rows), the
declarer residue is 12 -> 6 bodies, and the installer census reads 65 ctor-holder / 147 unnamed-holder
(36 / 172). `0x0051724c` stays unowned with its reason measured: its two store bodies are `FUN_` bodies.
What is left of this entry: the 2 bodies in `0x0051724c`, the 4 linker folds, the 424 interface-only bodies
and the 807 bodies no channel names.

**Answered since (2026-11-21, the callers' nearest common ancestor is a lower bound, and the parent edge names
two tables).** The nine caller-split tables this entry kept as "a table those classes share higher up" are
measured (`tools/class-table-lca.py`, `inventory/class_table_lca.csv`). The control: of the 120 split
tables the class map already names, the callers' nearest common ancestor is that class in 77 and one of its
descendants in 43 -- never an unrelated class -- so the NCA is a lower bound and names a table only where the
callers span branches. The 7 named split tables all agree with the map. The two unnamed ones are
`0x004d1468` = `Field` (35 slots; `Const`, `Enum` and `Struct` call its installer and all three say `Field`)
and `0x004fc4f0` = `LevelBase` (30 slots, from its child `Level`). The second name also answers this entry's
`parent-unnamed` row on `0x004fc588`: `PendingLevel`'s installer calls `LevelBase`'s, two of the three
callers of that table are `PendingLevel`'s subclasses and cannot descend from `LevelBase`, so the store is a
*member* construction and `PendingLevel`'s `Super` stays `Object`. The member census's two `coincident` rows
read the same way now: their owners' only common ancestor is the root, and `+0x28` is where a subclass's
first instance field begins, so the offsets collide by layout rather than declaring one field.
What is left of this entry: the class-map cascade for those two names (the declarer walk that names the
bodies their slots hold), the 2 bodies in `0x0051724c`, the 4 linker folds, the 424 interface-only bodies and
the 807 bodies no channel names.

**Answered since (2026-11-21, the class map closes at 492 of 492, and the two channels stop scoring their
own answers).** The three tables this entry left unnamed are named, and the rule that names them is an
equation the image writes on both sides: a class's installer calls its parent's constructor before it stores
its own table, so the first table-storing call of class C stores the table of `Super(C)`
(`table(Super(C)) = parent_va(C)`). Over the **123** tables a child edge reaches, the **120** the map
already named are reproduced **120 of 120** with 0 disagreements, and the three it did not are
`0x004c9348` = **`Player`** (from `NetConnection` and `Viewport`), `0x004d1468` = **`Field`** (from `Const`,
`Enum`, `Property`, `Struct`) and `0x004fc4f0` = **`LevelBase`** (from `Level`). `PendingLevel`'s store of
`0x004fc4f0` is excluded, not counted: its class object says `Super = Object`, whose table is
`0x004dd2a8`, so the call constructs a *member*. Both naming channels now read the class map with their own
rows blanked (`name_rule=child-parent-edge`, `name_rule=child-super`), which is what makes their artifacts
reproducible -- before it, a fresh run of the naming census named 478 of 492 and silently dropped the 11
child-super rows -- and the six artifacts reproduce byte for byte over three rounds. Map 489 -> **492 of 492
named, 3 -> 0 `no-registration`**; `symbols/xbox.map` gains `Vtbl_Player`, `Vtbl_Field` and
`Vtbl_LevelBase` at size 0 (a class no package declares has no script record).
What is left of this entry: the 2 bodies in `0x0051724c`, the 4 linker folds, the 424 interface-only bodies
and the 807 bodies no channel names.
**Answered since (2026-11-21, the interface's own name is a library symbol, not an image one).** Every
channel this entry ended on reads the *image*, and six of them are shut (the assert token, the callee's
file, the pushed literal, the slot body's own file, the RTTI locator, the ctor symbol on a `FUN_` store
body). `tools/interface-lib-names.py` reads the seventh, which is not in the image at all: a slot's body
carries `inventory/xdk_lib_names.csv`'s mangled symbol from the supplied `uix`/`xvoice` libraries, and the
class in that symbol is the class the method belongs to, so a table's named slots are a vote for the class
it dispatches. **144 of the 2,519 interface slots point at a body a supplied library names** and **53** of those
symbols carry a class, and a strict majority of the classed slots names **12 tables** -- `CUIPlugin` on 7 of 7, `CPlayersFeature` 5,
`CLogonFeature` 4, `CFeatureContext` 4, `CVoiceMailPseudoFeature` 3, `CPopupScreen` 3 (twice),
`CNotificationScreen` 2, `CAlertFeature` 3, `CFriendsScreen` 3, `CFriendsFeature` 2, `CLogonScreen` 3 --
while **9 `thin`** (one named slot, kept apart rather than named), **1 `split`** and **210** with no
library slot are reported as such. The control is a label the image already gave: of the **20** tables a
`??0`/`??1` symbol on the store body had labelled, the vote reproduces the class on **18** and disagrees on
**2**, and both disagreements are the rule rather than noise -- `0x0053f874` holds `CPopupScreen`'s
methods but is installed by `CPlayersContextScreen`'s ctor at `this+0x107c`, and `0x0053f6d8` is installed
by *two* ctors -- so the vote names the class that **declares the methods**, a lower bound on the table's
class, and the family chain decides whether it is also the table's. The 492 class tables score 0 votes: **69** of
their slots reach a library body too, and none of those symbols carries a class (they are the CRT's stubs
and `__purecall`), which is the channel's floor rather than its ceiling. What is left of this entry: the 12 names' add (a `<Class>_vt<slot>` row claims the table *is* that
class's, which the family chain has to settle), the 2 bodies in `0x0051724c`, the 4 linker folds, the
interface-only bodies (the declarer census reads **391 heads -- 385 interface-only, 4 conflict, 2 member**,
not the 424 this entry's earlier rounds quoted) and the 807 bodies no channel names.

**Answered since (2026-11-21, the interface's name reaches the 21 bodies its slots declare).** The add the
previous round left is made, and what settled it is that a *body*'s name needs less than a *table*'s:
`inventory/class_plain_tables.csv` now carries the vote's class on the row (`class_name`, `name_rule`,
`placement`), and its vocabulary reads the function map rather than the library artifact, so **20 tables are
named where the library channel named 12** (`0x00540464` `CQueueXMO` on 5 of 5 classed slots, `0x00540484`
`CEncoderXMO` 8 of 8, `0x0053f8f4` `CPlayersScreen` 4 of 4, `0x00540520` `CDecoderXMO` 4 of 6) -- **17
`own`** (the class's own constructor stores the table) and **3 `other-ctor`** (`0x005404bc` `CEncoderXMO`'s
methods under `COneToOneEncoder`'s ctor and `0x00540520` under `COneToOneDecoder`'s, a derived class's table
at offset 0 whose named slots are its base's, and `0x0053f874` `CPopupScreen`'s stored at `this+0x107c` of
`CPlayersContextScreen`). `tools/class-slot-declarers.py` reads that name where no class table holds the body
and pays it when every table that holds the body holds it at the same index: **21 bodies earn
`<Class>_vt<slot>` -- 450 bytes, map 16,713 -> 16,734 rows, gap census 2,497 -> 2,476 heads, declarer heads
391 -> 370** -- and **5 are refused as an inherited method** (`0x003312ea` at slot 7 of all five feature
tables, `0x00331309`/`0x00331311`/`0x0033131c` at 15/16/18 of four, `0x003472e9` at slot 3 of `CEncoderXMO`'s
and `COneToOneEncoder`'s tables) because one index under several classes is their base's method and no table
in the image is that base's. What is left of this entry: the 2 bodies in `0x0051724c`, the 4 linker folds,
the **359** interface-only bodies no name reaches, the 5 inherited, and the 807 bodies no channel names.

**Answered since (2026-11-21, the per-body read at instruction boundaries).** The block on
`docs/systems/CLASS_REGISTRATION.md` read two of its three channels as a 4-byte-aligned dword in the image,
which is how a pointer in a table looks and not how a reference in code looks, so the string channel was reading
**41** of the gap bodies where an operand read finds **104** (41 both, 63 only at an instruction, 0 only at an
aligned dword) and **1,744** of the map's 16,734 where it finds **3,154**. The 63 begin with the CRT's file and
memory layer (`ReadFile beyond EOF`, `ReadFile failed`, `FMallocError::Init`, `[XBOX-EXCEPTION] Filtered!!`), so
part of what nothing names is not game code. The assert channel is unchanged (**0** in the gaps, 1,336 of the
map's bodies as an operand against 1,337 by any offset), and the callee channel's `E8` byte scan is measured
exact: 688 bodies either way in the gaps, and 12,383 against 12,379 on the map. The census's 2,476 heads are
2,088 bodies and 310 islands with **78** left (42 the decoder never closes, 36 that close on nothing), which the
artifact now counts -- its `unclosed` column had been structurally zero because the loader dropped those rows
first. Two name channels are measured and refused with a number: a `Class::Method` literal reaches 2 gap bodies
and 3 of the map's 3 with a part-agreeing name but only 5 of `inventory/body_names.csv`'s 6,147 exported bodies,
and a build path inside a literal reaches 4 gap bodies while the map's control is 10 of 36 agreeing, because a
header path is the file the inlined code came from and not the body's own. What is left of this entry: the 2
bodies in `0x0051724c`, the 4 linker folds, the **359** interface-only bodies no name reaches, the 5 inherited,
and the **807** bodies no channel names.

**Answered since (2026-11-21, the residue is 686 bodies and the channel that found them is inside `.text`).** The
count this entry has carried for five rounds ("807 named by no channel", 814 in the artifact) was subtracting a
whole-head channel count from a decoded-head population: the 13 `undecoded`/`no-close` heads that carry a channel
of their own were counted as named while not being in the population, so `unnamed` read 814 against 827 read off
the artifact's own rows. The census now counts every channel over the decoded population and the residue is
**686 bodies (120,339 bytes) and 141 islands**, of 2,398 decoded heads named 1,571 by a channel
(`tools/gap-heads.py`, `inventory/gap_heads.csv`, `docs/SYMBOLS.md`). The four channels all point *into* a head
from outside the code, and one of them -- the dword -- was read only **outside `.text`**, which is where a pointer
in a table lives and not where a body whose address is taken is spelled. Read inside the section, with `objdump`
deciding whether a site is an operand or a data word and the function map's extents deciding the owner,
**146 of the 686 are referenced** (142 by an operand, 7 by a table word) against a control of **378 of the map's
16,734 rows** (2.3%) and a random-gap-byte base rate of 23 of 2,000. The families (`tools/gap-body-families.py`,
`inventory/gap_body_families.csv`): `operand-in-row` 140 (51,742 bytes), `operand-in-head` 2, `table-in-row` 3,
`table-in-gap` 1 and **540 silent** (61,299 bytes). **199 are one generated walker** -- `mov eax,ds:<global>`, walk
the `{UTF-16 name, handler}` pairs the global holds -- over **93 tables and 1,071 entries whose keys are the
engine's intrinsic names** (`intAAIControllerexecWaitToSeeEnemy`, `intABotBaseexecCoverActors`); every table states
exactly one class, so a walker's class is derivable even though 113 of the 199 copies are named by nothing.
**95 are stored into global function-pointer slots** and 65 of those slots are consecutive dwords
(`0x00630e20`..`0x00630f20`, one 65-entry static array past the file-backed `.data`). The literal-path channel is
refused for a measured reason rather than a count: **all 36** map bodies that push a build path push an `Inc\*.h`
path and **none** a `Src\*.cpp` one, and the four gap bodies are headers too, so the channel places where the
header's stem matches (10 of 36) and names nothing. The family is also **nameable**: the keys are
`int[AU]<Class>exec<Func>` (the read had spelled `intA` and so dropped 65 copies' class), and over both halves all
93 tables state one class (87 distinct, none stating two), so **all 199 copies take `<Class>_lookup`** -- 112
numbered by ascending address, no base name colliding with a symbol the map carries (`derived_name` in
`inventory/gap_body_families.csv`). What is left of this entry: the add itself (writing those 199 names into
`symbols/xbox_functions.csv`), the 65 array entries, the 540 silent bodies, the 2 bodies in `0x0051724c`, the 4
linker folds and the 359 interface-only bodies.

**Answered since (2026-11-21, the add is made and the residue re-read is 487 bodies).** The add was an insert,
not a column write: a gap head has no row in the map, so `--apply-symbols` wrote **199 rows** at the census's
own address and size (module empty -- a class is not a translation unit) and left every existing line of
`symbols/xbox_functions.csv` verbatim. Measured: **map 16,734 -> 16,933 rows, 4,236,686 -> 4,252,208 bytes**,
published map **17,425 symbols**; native naming **8,683 -> 8,882** of 16,933 (**51.89% -> 52.45%**) with module
attribution fixed at 7,767 (**46.41% -> 45.87%**, because a class says nothing about a unit). The add also
proves what the families were: the store that installs a walker copy into a global slot *is* the operand that
references it, so **86 of the 95 slot installs and 86 of the 146 `.text`-referenced bodies were the walkers
themselves** -- 65 of them the consecutive run at `0x00630e20`..`0x00630f20` -- and one body read three ways was
three families. The census re-read over the post-add map (2,277 heads / 1,889 bodies / 310 islands, the same 78
refused) leaves **487 bodies (104,817 bytes) and 141 islands**: 427 silent (52,485), 54 `operand-in-row`
(45,034), 2 `operand-in-head`, 3 `table-in-row`, 1 `table-in-gap` and 9 global-slot stores, 3 of them a run at
`0x005ccb1c`..`0x005ccb24`. The derivation survives the population as `inventory/gap_walker_names.csv` (199
rows) and `--check-symbols` gates it in `make ci`: a recorded name that leaves the map, or an address the map
holds under another name or size, fails. What is left of this entry: the 9 slot stores, the 65 array entries
(the array's meaning is still not in the image), the 427 silent bodies, the 2 bodies in `0x0051724c`, the 4
linker folds and the 359 interface-only bodies.

**Answered since (2026-11-21, the slot channel read at the store).** The 9 slot stores are one installer's run
and the 65 array entries are one body's stores, so neither channel was ever a list of unrelated bodies. Read at
the *store* (`tools/global-slot-stores.py`, `inventory/global_slot_stores.csv`), the two windows hold **91 slots,
79 stores and 309 candidates that spell a slot's address without writing it** (all of them `call [slot]`, which
is why an occurrence count over-reads). The 9 are **11 stores in a 100-byte run** inside `0x0008ded0`, the Karma
init body, into `0x005ccadc`..`0x005ccb34`, and **all 11 replace a file-backed default** -- the two the census
could not see (`0x000ad970`, `0x000ad9b0`) are already map rows. The 3-entry run at `0x005ccb1c` is three of a
**42-entry table** (`0x005ccadc`..`0x005ccb80`, 35 distinct, the seven entries at `0x005ccb1c`..`0x005ccb37`
repeated at `0x005ccb38`..`0x005ccb53`), it is the **MathEngine runtime's callback table** rather than a class
table -- `0x000ad900` and `0x000ad950` say so in their own literals (`MePoolMallocReset() not implemented`,
`MePoolMallocDestroy(): %d structs still allocated`), and three of the nine forward into the engine allocator
vtable `0x004c882c` through `ds:0x005bf510` -- so the `int[AU]<Class>exec<Func>` grammar has no key for it.
The 65 array entries are **68 `c7 05` stores by `0x00012620`** (`Core_UnObjBas`) into `0x00630e20`..`0x00630f2c`;
the array is **past the file-backed `.data`**, which is why no value is in the image, and **67 of the 68 values
are the `<Class>_lookup` walkers** this entry named while the 68th (`0x00011600`) is an address inside one of
them (`BotEnemy_lookup + 0x50`). Two bodies take the name their own literal states (`MePoolMallocReset`,
`MePoolMallocDestroy`), gated in `make ci` by `--check-symbols`; the census re-read over the post-name map reads
**485 bodies (104,764 bytes) and 141 islands with the slot channel down from 9 stores to 7**. What is left of
this entry: the 7 callback bodies the table names by no literal, the 427 silent bodies, the 2 bodies in
`0x0051724c`, the 4 linker folds and the 359 interface-only bodies.


**Answered since (2026-11-21, the last fourteen bodies read at their own instructions).** The three named
populations are one shape each, not fourteen missing names (`tools/residue-bodies.py`,
`inventory/residue_bodies.csv`, 14 rows, 274 bytes, 7 kinds). *The 2 in `0x0051724c`* are accessors of the
object that table is the vtable of: `0x001dfe40` returns the 64-bit id pair at `+0x8`/`+0xc`,
`0x001df4e0` returns `+0x10`, and the two constructors mint that id as `__allmul` of the counter at
`0x005fe168` by 256 plus 225 -- so the table is a class vtable seen from two constructors and the `+0x38`
store is an embedded sub-object, not an interface parked in a field. *The 7 Karma callbacks* are one
memory library's method table: four dispatch through `ds:0x005bf510` at `+0x0`/`+0x4`/`+0x8` with the
context `ds:0x006f7bf0+0x15018` first (one of them zero-filling after its allocate), and three are one
descriptor's methods (an init writing `+0x0`=2, `+0x4`=0 and three fields, and two getters reading `+0x4`
and `+0xc`-`+0x4`). *The 5 inherited* bodies are COM defaults: three return `E_NOTIMPL` with 0, 4 and 11
argument dwords, two write the caller's out pointer. The literal channel's control is the two bodies an
earlier round named from their own literal, and the same read finds it in **2 of 2**. What is left of this
entry: the 427 silent bodies, the 4 linker folds (identical-code folds -- one body serving unrelated
classes, so there is no single owner) and the 359 interface-only bodies no name reaches.

**Answered since (2026-11-21, the two interface verdicts read at the table, and the one class with two
parents).** The declarer walk's `359` (`interface`) and `5` (`inherited-interface`) bodies are now read at
their **holders**, not at their bodies: `tools/interface-slot-bodies.py` indexes all 232 interface tables from
the image's own slot dwords (`inventory/interface_slot_bodies.csv`) and **301 are one table's own method, 5
are one table emitted twice (identical slot tuples), 58 are one implementation under 2-6 tables that differ
elsewhere, and 0 sits in a class table** -- the holder control reproduces the census's `tables`/`indices` for
all 364 rows, so **the declarer walk missed none of them** and the residue is the interface's own missing
name, not a declarer's. 244 of the 364 are bodies (80 stubs, 34 constant returns, 3 `E_NOTIMPL`, 3 bare
`ret`s), so the population is not defaults; 138 of the 232 tables hold one of them. The five a named
interface inherits are **two shared bases**: slots 7/15/16/18 of `CAlertFeature`, `CPlayersFeature`,
`CFriendsFeature` and `CLogonFeature` (`CVoiceMailPseudoFeature` holds slot 7's only), and slot 3 of two
`CEncoderXMO` and two `CDecoderXMO` tables. And the page's `PendingLevel` question is answered:
`tools/class-parent-relations.py` joins the class object's `+0x28` `Super` store against the installer's call
over all 492 class tables (`inventory/class_parent_relations.csv`) -- **489 agree, 1 differs, 2 have no
native edge (`Object`, `GameInfo`)** -- and the call the page named, `0x0011bf20`, is `LevelBase`'s installer
(it stores `0x4fc4f0` at `[this]` at `0x0011bf3d` and calls `Object`'s at `0x63ee0`), called by
`PendingLevel`'s installer at `0x0011c0a1` and by `Level`'s at `0x00163181`, whose `Super` is `LevelBase` and
is the control. The `Super` field is the *script* parent and the installer's call is the *native* base: two
relations, one class in 490 where they differ. What is left of this entry: the interface's own name for the 212
anonymous tables (the slot vocabulary names 20), the 4 folds, and the 427 silent bodies.

**Answered since (2026-11-21, the 427 read at their own bytes, and the entry closes).** Nothing in the image
references them, so this round reads what they *are* rather than what names them (`tools/silent-bodies.py`,
`inventory/silent_bodies.csv`, 427 rows). The reach negative has its control: the address of **none** of the 427
occurs anywhere outside `.text`, against **5,125 of 16,935** map rows (30.3%); and the section-relative `switch`
channel -- the one that would survive every absolute scan -- resolves **21** of them against 497 map rows (2.9%),
with **0** of the 21 in a run of three consecutive entries resolving into one function, so the hits are the base
rate and not a table. The population splits **16 continuations / 74 copies / 337 unique**. A *continuation* is an
unpadded head whose predecessor's last instruction is not a terminator: the extents are one function's code and
the map's size stops early -- 9 of the 16 end the row on an epilogue sequence and open on its `ret`, and
`FUN_002a002a` is a 20-byte row whose continuation runs 4,501 bytes. A *copy* is the same bytes at another
address, and the 20 groups are one float3 operator set: dot 16, subtract 9, scale 8, cross 8, add-scaled 7,
zero-init 8, normalize 4, plus two virtual-slot wrappers and one 16-dword struct copy -- a `static` inline in a
header compiled once per object file and inlined at every call site, which is the same relation the four declarer
folds are and the reason identical bytes appear under unrelated classes. The 337 *unique* bodies are
helper-shaped (`arg-load` 124, `push-reg` 84): 176 of them call a body the map names, 251 call none, and 32 push
an assert literal (`[LIPSinc]: LIPSincShutdownEditor`, `Unpopulated box!`) that places the subsystem and never the
function. The 16 short rows are **not** corrected by this read -- that moves 6,394 bytes of extents and every
artifact cut from them, so it is a bundle of its own.

**Closed, and why nothing is left.** The interface's own name -- the entry's other residue -- is the library
channel's negative measured above (12 of the 232 tables named from the supplied libraries' symbols, 10 reported
`thin`/`split`, 210 with no vote because their slots are game code), and the 4 folds are the copy relation this
round measures over the gap as well as the map. What remains of U40 is the 16-row extent correction, which is a
map-size change and not an open question.

**Answered since (2026-11-21, the extents corrected, and the entry closes for good).** The 16 short rows
were the silent subset of a **313-row** family: every `.text` row that stops on an instruction which is not
a terminator and leaves a tail that closes before the next boundary (`tools/symbol-extents.py`,
`inventory/symbol_extents.csv`). **85** are closed by a gap head at the row's end and **228** by a decode
from the row's own end into fill (2,005 bytes); the null -- the same rule over 955 fixed data-section
addresses -- fires twice. The 313 resizes are rows in `symbols/xbe_boundaries.csv`, the map holds them
(16,935 functions, 4,260,865 bytes), and `gap_heads`, `gap_body_families`, `gap_body_files` and
`silent_bodies` are regenerated on the corrected map in the same commit -- the silent population is **410**
and holds no continuation. What that leaves is not U40: 7 rows the map already split from their continuation
(a `drop` review), 97 tails that do not close before the next row, and 303 sizes that land mid-instruction.


**Answered since (2026-11-21, the mid-instruction sizes are boundaries after all).** For the 303 rows whose
size cuts an instruction the size is a byte count and not a boundary, so the map was not short by an unknown
amount: decoding across the cut (the instruction that contains `end - 1`) lands on a terminator in 8 and on a
close with only fill behind it in 246, and 254 rows repair (2,276 bytes). The tail rule that refused 97 rows
now accepts the two closes it was reading as refusals -- a first terminator followed by a pad of two or more
`0xcc` (28 rows) and a first terminator that is a `jmp` with only fill behind it (5 rows) -- and calls the 4
rows that end where a pad begins `bounded`. What remains is one question, not two: **13 rows are a body the map
split in two** (7 at the row own end, 6 only visible once the cut instruction is completed), each a `drop`
repair whose review is whether the second body is interior code, and no rule in this tool can supply it.

**Answered since (2026-11-21, the close read three ways, and the split review is a rule that refuses).** A `ret`
with code behind it was the refusal that kept 60 tails open; the code behind a close is not the body's own code, so
it is now read three ways -- alignment filler (**12 rows**), a body's own opening (**7**) or the same frame the
close's body built, i.e. the shared epilogue an early return jumps into (**3**, and the body runs on to the next
close) -- which repairs **22 rows and 339 bytes** and leaves **38** refused. The 6 rows objdump could not decode at
all were heads shorter than their own first instruction, not unreadable rows: read across the cut they join the cut
family (**254 -> 280**, 2,276 -> 2,627 bytes) and `undecoded` is **0**. The split question is answered as a measured
zero rather than a review: `tools/symbol-extents.py` reads forward from a fragment's own head to the close that ends
the body, and of the **14** splits **11** have neither a measured prologue nor a name to start from, while the three
that do refuse for a stated reason (an unconditional `jmp` with code behind it, which a branch inside the body looks
like too; and a map row inside the span whose head opens a body). The map holds the result (16,935 functions,
4,264,156 bytes) and the walk that measures it is **66 s** instead of twelve minutes, one objdump pass per 512 bytes.
What is left of the entry is 38 refused tails and those 14 splits, each named with its reason in
`inventory/symbol_extents.csv`.

**Answered since (2026-11-22, the tail read past its window, and the fragment in a hole the map never
entered).** Two residue rows were one defect: a read that stops short of the close it is looking for. The tail
was decoded inside a fixed 256-byte window, so `0x003b0ef0` (77 bytes in the map, 693 bytes of body behind it)
reached no terminator and was reported as having no close; read to the next map row in 512-byte chunks it
closes on `ret` at `0x003b11f1` -- **77 -> 770** -- and the same horizon settles `0x00303030` **1 -> 121**. A
`jmp` whose target is a **loop back-edge** into the run (behind the jump, not in front of it) was the second
half: `0x003b1137` -> `0x003b0f73` is that row's own loop top, and reading it as an exit refused the row even
once the window reached its close. A hole the map never entered holds **more than one** body, so the
gap-opening holder rule cannot find a fragment's holder -- the `0x004100xx` fragments sit 15,704 bytes into a
hole whose opening is a 10-byte `jmp` thunk (`0x0040c2c8`). The holder is the body on the **nearest pad behind
the fragment**: `0x00410010`, 89 bytes, closing on `ret` at `0x00410068` with a 7-byte `int3` pad behind it,
and its span drops the nine map rows inside it, which is the cluster's two `no-boundary` splits, its
`no-close` tail and its over-long row in one `add`. What is left of U40 is 3 tails that close and then run
into code the rule cannot attribute (`0x003b7ae0`, `0x003ef88b`, `0x003ea9a0`), 3 `short` rows of the same
shape and 2 splits that refuse as `body-inside` because a map row inside the span is called.

**Answered since (2026-11-22, the code behind a close read by what it is).** The four families left above were
one question -- what the code *after* the first terminator is -- and three readings settle it. A run behind the
close that reads the **row's own frame** and ends on a terminator within one instruction of the **next map row**
is that body's own code, so the row ends there: `0x003ee8ec` 2,983 -> **3,037** and `__input` 2,896 -> **3,193**.
An epilogue that opens with the x87 work restoring a float return value (`fstp st(0)`; `fld [esp+0x10]`) before
its pops is still the body's own, so `0x003e5010` 566 -> **582**. A run of **consecutive dwords that land inside
`.text`** is a switch's dispatch table, so the close in front of it bounds the row: `0x003b7ae0` 8,177 ->
**8,180**. The mnemonic route for the last one was measured and dropped -- 867 `movs` and 675 `stos` sit inside
real bodies of this map, MSVC's inline `memcpy`/`memset` -- and the pointer reading's control is the map itself:
43 of the 16,909 rows are followed by a run of three or more code addresses at their own end, every one of them
already closed on a terminator. What a run may **not** be is a new entry, so a call from outside the row or a
funclet's `mov esp,[ebp-0x18]` refuses, which is why `?CallCatchBlock` stays `short`; and a refusal now reports
the re-read's reason rather than the reason of the read it replaced, which is what made `0x003ea9a0` read as "a
`jmp` opens the tail" for three runs. What is left of U40 is 4 rows, each named with its reason in
`inventory/symbol_extents.csv`: two splits (`0x002c4f10`/`0x002c4f1c` carry the **same** name, so the map split
one symbol and the refusal is a registration slot, not a call; `0x003ee1ea` is a 7-byte row whose successor uses
a frame it does not build), `0x003ea9a0`, whose successor's 6 bytes are the next row's prologue (the map's row at
`0x003eaa4d` starts 6 bytes late), and the funclet at `0x003eaac1`.

## U41. `array<T>` has four opcodes and no `Add`, and the text's `.Add(` rows are `GUIList.Add` -- answered

**Observed.** The front end refused 120 bodies whose source spells an array method (`Paths.Remove(0, Paths.Length);`,
`msgReceived.Insert(Idx, 1);`), and an earlier read of the page called those names the reconstruction's own
invention, "because UnrealScript has no array methods". That was wrong, and the refusal was the emitter's.

**Measured.** `inventory/opcode_table.csv` carries exactly four array tokens: `0x10` `DynamicArrayElement`, `0x37`
`DynamicArrayLength`, `0x40` `DynamicArrayInsert` and `0x41` `DynamicArrayRemove` -- the two method tokens are
`expr,expr,expr`. UELib's `DynArrayFind`, `DynArrayFindStruct`, `DynArraySort`, `DynArrayAdd`, `DynArrayAddItem`,
`DynArrayRemoveItem`, `DynArrayInsertItem` and `DynArrayEmpty` are names for later builds; this one gives 0x48..0x5f
to the walker's bad-token case, so no source spelling of `Add`/`Find`/`Sort`/`Empty` can have compiled to an opcode.
The four shipped shapes are `41 <array> <index> <count>` (`Paths.Remove(0, Paths.Length)` = `41 01 6f 09 25 37 01 6f
09`), `40 <array> <index> <count>` (`msgReceived.Insert(Idx, 1)` = `40 01 7e 03 00 60 30 26`), `0f 37 <array> <value>`
(`Profiles.Length = 0;` = `0f 37 01 7d 01 25`) and `0f <array> <array>` (`SongArray = Songs;`). Version 130 is below
UELib's `EndTokenAppendedToArrayTokenIntrinsics` (649) and below its skip-word version, so neither a skip word nor an
ending `16` is written. An array read as a **member** is a `Context` whose size byte is 0 (`MyList.Elements.Length` is
`37 19 01 28 05 00 00 01 ...`), which is what `PROP_SIZE["array"]` now carries.

**What settled the `.Add(` rows.** They are not arrays: `List.Add(...)` on a `GUIList`/`GUIListBase` control, a
declared method of a class the walk cannot name as the receiver, and the residue's 11 rows are all that shape.

**Closed since (corrected 2026-12-21).** Both shapes this paragraph named are modelled now: the emitter
reproduces **11,689 of 11,689** walked bodies byte-identically with **0 residue rows**
(`inventory/uscript_emit.csv`, `inventory/emit_differ.csv`), so no *an element of an array the artifacts do
not type* refusal and no unmodelled `A.Length;` statement remains on the shipped corpus. The sentence was
stale; constructs with no shipped body are U52's question.

## U42. A struct field's record when a package declares the struct name twice -- answered: the declaring class decides

**Observed.** `struct_props` was keyed on the `(struct, member)` pair the source spells, and the pair is not unique in
one package: `Engine.u` nests `Orientation` inside both `SceneManager` (struct export 3940) and `MatObject` (5935), so
`LookAtActorTag` has two records, **4800** (MatObject's copy) and **10624** (SceneManager's), and
`SceneManager.ResolveActorsInActions` names 4800. A plain assignment kept the last export and the body differed;
keeping the first made it emit, which was an approximation -- the index is not the rule.

**Answered.** The table now holds **every** record a pair names with the class that nests it (a struct export's own
`outer`), and the emitter resolves the pair through the chain of the class that declares the struct-typed **property**
-- `_declaring_class`, then `_struct_record` -- nearest ancestor first, the package's export order after. The body's
own class is deliberately not a witness: `SceneManager`'s read is declared on `SubActionOrientation`, which nests no
`Orientation`, and the package names the *MatObject* copy, so a body-class vote made that body differ. It is the
rule's control. Result: `StargateVehicle.PostNetBeginPlay` and `StargateWeaponEmplacement.PostNetBeginPlay` emit
byte-identically, the corpus goes 10,740 -> **10,764 modelled, all identical**, and `SceneManager` stays identical.

**Measured.** `tools/struct-records.py` (`inventory/struct_field_records.csv`, `make struct-records`) reads every
`StructMember` node in the dump, rebuilds the same key from the record pair the emitter uses -- an export's `outer`,
an import's `package` field -- and classifies the node by which record the package named: **5,128 nodes, 5,119** whose
key holds one record, **6** that name the lowest index of two, **3** that name a later one, **3,318** that name a
record the package only **imports** (an inherited struct field is an import). A duplicate key also carries its
**witness** -- the copy nested in the body's own class (`own`, **6** nodes), an inherited copy (`ancestor`, **0**), or
neither (`order`, **3**) -- so the rule's reach is quoted, not assumed.

**The nine nodes, named.** Six are `DriverWeaponStruct`: `StargateVehicle` (struct 6601) and its subclass
`StargateWeaponEmplacement` (5975) each declare one, and each `PostNetBeginPlay` reads **its own** copy's
`WeaponClass`/`WeaponBone` -- 4360/6597 for the parent, 4692/5974 for the child. The copies' fields are not in the
same relative order (4360 < 4692 for `WeaponClass`, 5974 < 6597 for `WeaponBone`), which is why the index reads as
`lowest` on one field and `later` on the other. The other three are `SceneManager.ResolveActorsInActions`'s
`CamOrientation.LookAtActorTag`/`LookAtActor`, the `order` witness above: no witness names a copy, the compiler's own
fallback was the package order, and the walk reproduces it.

**Not settled.** A struct-typed receiver reached through a **chain** (`A.B.C` where `B` is the struct-typed property)
answers no declaring class -- `_declaring_class` claims only a bare name or an array element -- so it takes the
package order. That is correct for every node in this corpus (three of three) and is a stated limit, not a rule.

## U43. An `int` pair at a `float` site: the expectation travels down the left spine -- answered, and the last differ row went with it

**Answered 2026-11-28.** The site's expectation reaches a **mixed** pair's `float` side: at an `int` site a side of
`+ - * /` is asked at `int`, and takes the `(int, int)` row when it has one, only where the other side already is
`int`. `CylinderBuilder.Build`'s `((i+1)%Sides)*2+(1-j)/2+Sides*2` is that shape and now models byte-identically;
the bound is the *other* side being `int`, measured by the formulation that asked both sides and lost
`HUD.DisplayMessages` (11,685 -> 11,685, one gained one lost). Whole corpus **11,685 -> 11,686, 0 lost, 0 newly
differing, residue 0 rows**. `--check`'s P45 pins the row, the `float`-site control and the `_operand` round trip.
Still open, and not this entry: the retired declaration-keyed mixed-pair branch (unchanged, still `False`).

**Measured 2026-11-27, second round.** The site's expected type reaches the **left** child (`_left_expects`, one
predicate asked at three places), and below a **mixed** pair it reaches further than the pair itself: the promoted
`int` side is retyped whole when the *other* side is a plain value, and cast whole when that side is a **call**.
Scored per body against `origin/main`'s own run: **11,443 -> 11,444 modelled, gained 1, lost 0, newly differing 0,
later refusals 0**, residue 235 -> 234, the differ census **2 -> 1**.

| witness | before | now |
|---|---|---|
| `UPreviewMapListClient.Paint` (`C.SetPos((WinWidth/2)-(xl/2), 120 + 5 + yl)`) | 522 vs 525, `jump distance` | identical |
| `Chip.BeginState` / `Chip.HitWall` / `RepChip.BeginState` (`200000 * 2 * FRand() - 200000`) | identical | identical (the control) |
| `CylinderBuilder.Build` | 391 vs 377 | **still differing** |

**The formulation that failed, and why the fixture did not catch it.** The first half of this round keyed the rule on the
pair that promoted the subtree being both-`int`, and added a fixture (P16) that reproduced `Paint`'s bytes. The full
corpus scored **11,432 with 13 bodies lost**, all `an emitted body that differs` (three builders four bytes short, seven
`EqualEqual_IntInt` rows, one other); the narrowed rewrite scored **11,443 -> 11,443, gained 0, lost 0, both artifacts
byte-identical to `origin/main`** -- a rule that fires only in the fixture. The tell is in the fixture itself: P16's
right operand is `Pofs`, an **`int`** property, while `Paint` declares `local float xl, yl`. A check fixture has to
carry the *real* operand kinds, or it measures a branch the corpus does not use. P17 (a `float` property) is that
fixture, and it fails if the promoted-subtree branch is removed.

**The discriminator is the other operand, not the operator.** `Paint`'s `120 + 5 + yl` ships
`ae ae 1e 0000f042 39 3f 2c 05 16 <IntToFloat yl> 16` -- the inner pair retyped at `float`, its leading literal a
`FloatConst` and the second an `IntConstByte` behind `IntToFloat` -- while `Chip.BeginState`'s
`200000 * 2 * FRand()` ships `Multiply_FloatFloat(IntToFloat(Multiply_IntInt(200000, 2)), FRand())`, the `int` product
cast as a whole. Same operator, same association, opposite treatment: the difference is that the right operand is a
**call** in the second. `_has_call_leaf(right)` is the switch, and it is the predicate P15 already asserts.

**What is left.** `CylinderBuilder.Build` (391 vs 377) is not this pair: its 14 bytes are inside the `sin(...)`
argument, where the package keeps `Add_IntInt(Multiply_IntInt(<int>, 2), Divide_IntInt(...))` and converts one factor
(`PrimitiveCast 44`) while the walk retypes the pair. That leaf is an **`int` cast of a `float` expression**, which is
not a literal, so the expectation should stop there the way it stops at a read. **What would settle it:** a bound on
that leaf shape, scored with the same acceptance test (differ 0, none lost) -- the last body left in the differ set.

**The `int` `%`, measured and refuted (2026-11-27, third round).** The location named above is wrong and so was the
shape: the 14 bytes are in `CylinderBuilder.Build`, not in `BuildCylinder`'s `sin(...)` (that expression emits
identically and always did), and the leaf is a **`%`**, in the third argument of the second `Poly4i`:
`((i+1)%Sides)*2+(1-j)/2`. The image installs exactly one `%` -- `Percent_FloatFloat` (173) over two floats -- so the
node the walk already wrote is right (`39 44 ad 39 3f ... 39 3f ... 16`); what is wrong is the **type it reports to the
pair above it**, which `_operator_types` takes from the row's declaration (`float`). The obvious rule -- an `int % int`
is an `int` value, because the compiler narrows the float row with `FloatToInt` -- was implemented in `_type_of` and
scored; it is **refuted**, and the numbers are the reason not to try it again in that form:

| run | modelled | gained | lost | differ |
|---|---|---|---|---|
| `origin/main` | 11,444 | -- | -- | 1 |
| `_type_of` answers `int` for an `int % int` | 11,437 | 1 | **8** | 10 |

The one gain is the body this entry is about (`CylinderBuilder.Build` leaves the differ set); the eight losses are
`ConeBuilder.Build`, `ConeBuilder.BuildCone`, `CylinderBuilder.BuildCylinder`,
`GRENADE.CalcGrenadeLanding`, `GoauldConsoleHud.DrawHUD`, `ReplicatorHUD.DrawHUD`, `StargateHUD.DrawHUD` and
`VirtualKeyboardPanel.constructKeyboard`, and the differ census goes 1 -> 10 (three `jump distance` rows and seven
`EqualEqual_IntInt` opcode rows). **Why it cannot be a global type rule:** in those bodies the `%` sits inside a pair
the *site* promotes, and there the arithmetic above it really is float -- the same modulo is an `int` value in one
context and part of a float chain in another, so the bound is the **site**, not the operator. What would settle it: a
typing rule that is asked only where the pair above is not being promoted (the `_promote_tree`/`_assign` path already
carries that flag), scored with the usual acceptance test -- differ 0, none lost -- and with
`CylinderBuilder.BuildCylinder` in the control set, since it is one of the eight this formulation lost.

## U44. Five emitter rows name `Viewport` and `ObjectProperty`, and no package declares any of them -- answered: they are native property tables, not a packaging gap

Seven of the front end's 38 remaining refusals fail on a **member** of one of three type words:
`Viewport.Actor`/`Viewport.Window` (`WindowConsole.LaunchUWindow`, `TournamentConsole.LaunchUWindow`,
`GUIController.GetPlayerController`, `WindowConsole.Tick`), `FileManager` (`PlaylistParserBase.Import`,
`M3UParser.Import`) and `ObjectProperty.Name` (`ListObjectPropsCommandlet.Main`). The standing reading was that
`class_properties.csv` lacks their rows and a packaging re-run would supply them.

**Measured 2026-11-27: no shipped package holds those records, and a re-run cannot make one.** A walk of all 18
`System/*.u` finds **zero `Class` exports** named any of the three. `ObjectProperty` is *imported* by all 18
packages, `Viewport` by 6, and `FileManager` by **none** -- the packages spell that one only as a **property type
word** (`CacheManager.FileManager` is a `UPointerProperty`, `StreamInteraction.FileManager` and
`StreamPlaylistManager.FileManager` are `UObjectProperty`s). The two classes that do have an image row are
module-native (`inventory/native_class_packages.csv`: `ObjectProperty,Core,0x0007cca9,Core_UnProp,...`,
`Viewport,Engine,0x000f92c9,Engine_UnCamera,...`), so their property records live in the **XBE's native property
table**, which this project has not read.

**What would settle it.** The native property table in `default.xbe` (a per-class record run, above the 492 packed
class tables), or a use-site census that reads each of the seven bodies' *next* node and takes the member's type from
it. Neither is a packaging question, so the emitter's residue should stop being described as one.

**Corrected 2026-11-27: it is five rows, not seven, and the two `FileManager` rows were never a member gap at all.** The
`FileManager` sites refused on the *declaration*: `var() editinline editconst noexport StreamInterface FileManager;`
parsed as *type `noexport`, name `StreamInterface`* because the modifier list lacked `noexport` (with `globalconfig`,
`cache`, `deprecated`, `edfindable`, `editinlinenotify` -- six words the two-copy tree spells), so `FileManager` lost the
`StreamInterface` class its `within` class declares. `PlaylistParserBase.Import` and `M3UParser.Import` now emit
byte-identically, and the residual set is the five rows above (`Viewport.Actor`/`.Window` on four bodies, and
`ObjectProperty.Name` on `ListObjectPropsCommandlet.Main`). The measurement stands for those five: no shipped package
exports either class, both are module-native, and the answer is the XBE's native property table or a use-site census.

**Closed 2026-11-27: neither, and no XBE read is needed -- the packages' own import tables are the evidence.** A
`Class` a package **imports** is a class for that package even when no shipped package exports it (`UWindow.u` carries
`viewport <- Class <- Core`; all 18 carry `objectproperty <- Class <- Core`), so `score()` now unions that per-package
import set into `class_names`, and a native member whose record has no declared type word takes its own name when the
package also imports that name as a `Class` (`Viewport.Actor` is a `UObjectProperty`, and the package imports `actor`
twice -- as that property and as the `Class`). Scored per body over the whole corpus: **11,671 -> 11,674 modelled,
none lost, nothing newly differing, residue 15 -> 12**. Two of the five rows model byte-identically
(`GUIController.GetPlayerController`, `ListObjectPropsCommandlet.Main`) and three refuse one node **later**, not at
the member: `WindowConsole.LaunchUWindow`/`TournamentConsole.LaunchUWindow` at a callee no class the corpus ships
declares (`SetPause`, `ClientTravel`) and `WindowConsole.Tick` at the operator table (`levelinfo != <unknown>`). The
member gap this entry described is closed; what remains on those bodies belongs to the callee-declaration family.
* **The header run is named (2026-11-28).** `tools/header-run.py` measures the four dwords between `FriendlyName`
  and the script over all 18 packages: the dword behind `UStruct::Serialize`'s `Ar.Ver() >= 0x77` gate (live at
  version 130, **zero on 12,360 of 12,360**), a (line, character offset) pair pointing at the function's **body**
  (**10,967 of 11,477** agree exactly once the class text is cut at its first `class `/`//` token), and the script's
  in-memory size. What would sharpen the pair is a *declaration*-position question rather than a start: the shipped
  text is a floor here too, so a compiler-written `Line`/`TextPos` for a function whose body the shipped text has
  lost is the one row family that cannot be checked from the packages alone.


## U45. Five front-end artifacts had no generator -- answered: each has a target that states its tree

**Observed (2026-11-28).** `docs/ARTIFACTS.md` listed seven artifacts whose row read *"no target runs it"*:
`delegate_value_census.csv`, `emit_receiver_join.csv`, `gap_lib_names.csv`, `uscript_calls.csv`,
`uscript_decls_residue.csv`, `uscript_signatures.csv` and `xdk_lib_residue.csv`. Two of them (`gap_lib_names`,
`xdk_lib_residue`) read XDK `.lib` archives that are not in the repo and cannot be rebuilt from a clone at all. The
other five are dump- or tree-side, and none of the five reproduced: `uscript_decls.csv` predated its own parser,
`uscript_calls.csv` was one operator behind, and `emit_receiver_join.csv` was *unbuildable* rather than stale.

**Answered (2026-11-28): every one of the five has a target, and the target states the tree and the de-duplication
rule it assumes.**

* **The tree was the missing input, not the parser.** `make uscript-tree` extracts `$(WORK)/scripts-dedup` from the
  packages with `pkg-script-text.py --tree` in 2 s -- one `<Package>/<Class>.uc` per class, 2,319 files. The extracted
  corpus holds every class **twice** (a flat `<Class>.uc` and a `<Package>/<Class>.uc`, 4,637 files for 2,319
  classes), which is why the older figures read 20,292 signatures declarations for 10,147 and 19,142 call bodies for
  9,572: those were the two-copy tree, not the population. `make uscript-decls`, `make uscript-signatures` and
  `make uscript-calls` walk the one-copy tree, and the artifacts' `file` column is that tree-relative path.
* **The regeneration is a measurement, not a re-baseline.** `uscript_decls.csv` is 2,319 rows whose class column is
  **identical to the committed copy on every row** -- what changes is the `file` column (bare name to tree-relative
  path) and the order, not the reading; `uscript_signatures.csv` is 10,147 rows, 687 joined and
  **687 of 687** parameter slots; `uscript_calls.csv` is 9,572 body rows with recall unchanged at **14,428 of 14,442
  (99.90%)**. `uscript_decls_residue.csv` is **byte-identical** to the committed copy -- 113 names, same order -- which
  is the control: the walk changed and the reading did not.
* **Which tree you read is visible in the class column.** Over `$WORK/UnrealScript` (the reconstruction) 47 rows differ
  from the committed artifact's class spelling, 40 of them case only; over the package-built tree **none** does. The
  earlier note's 207-row count is superseded by that pair -- the artifact was not older than the parser, the
  reconstructed tree spells a class the way its own source did.
* **The writers sort, because the walk does not.** `os.walk` yields directories in filesystem order, so an unsorted
  artifact is a fresh permutation on every run and cannot be quoted as a control. All three now sort their rows by
  their own key; two consecutive `make` runs over the same dump have the same md5.
* **`uscript_calls.csv`'s `ops` column moved for a lexer reason, not a scoring one.** The 246 rows carrying a `~` were
  the older lexer splitting `~=` into two tokens; `~=` is one operator, is now recorded as one, and `ComplementEqual`
  maps to `~=` in the operator table. No recorded target in this corpus carries that prefix, so recall is untouched --
  the column's `~` rows were a tokenisation artefact of the run that wrote them.
* **`make receiver-join` produces the input it was missing.** `receiver-join.py` needs the **emitter's** residue
  (`reason`, `member`, `receiver`, `why`), whose rows carry emitted and shipped bytes and therefore can never be
  committed; the target runs `uscript-emit.py` into `$(WORK)` with `--residue-out` and joins that run, reading that
  run's emit table too so both halves come from one score.
* **`make delegate-value-census` moved its artifact, because the locator it reads changed under it.** `block_of` takes
  its guard by default now, and the guarded start does not read the class record's front bytes as tags: 1,898 -> **1,986**
  blocks (classes with no located block 21 -> **10**), 16,012 -> **15,853** tags, 439 -> **100** unplaced slots. The
  corpus's only type-15 tag went with them -- the row `docs/CLASS_DEFAULTS.md` had already called a tag-stream
  mis-split, so its disappearance confirms that reading from the other side, and the three passages quoting the
  old figures are corrected with the artifact in the same commit.

**What still has no generator.** `gap_lib_names.csv` and `xdk_lib_residue.csv` read XDK `.lib` archives (PLAN 4.2's
`XDK_LIBS`) that are not in the repo. Both are named on `docs/ARTIFACTS.md`'s page; neither can be made reproducible
from a clone.

**The rule this leaves.** A committed CSV's target has to state the tree and the de-duplication rule it assumes, and
its writer has to sort, or "regenerated" is a fresh measurement every time and the artifact can never be the control
its own page quotes it as.

**2026-12-01: the one operand whose unit is now measured is the `assert`'s, and it is the source line.** The pair
this entry is about is `(line, character position)` in the class text; a body's `assert` writes a uint16 that could
have been either. Three edits settle its unit on `IpDrv/UdpGamespyQuery.PreBeginPlay`: a line inserted inside the
body moves it +1, twelve characters inserted on the assert's own line leave it unchanged, and a line inserted before
the class declaration moves it +1 again -- so it counts lines from the top of the class text and nothing else
(`tools/uscript-operand.py`, `inventory/assert_operand.csv`, `docs/L1_READINESS.md`). That makes the *line* half of
this entry's pair the one the compiler reads for an operand; which side moved in the 19 spans is still open, and
the residue's floor statement above is unchanged.


## U47. Which file the class-config chain reads -- answered: one file, the object's own class name

**The question.** 2.5aa measured where the shipped content put each ancestor's section: **1,323 of the 1,938
inherited keys sit in the ancestor's own `Tweak_` file**, 982 of them in no other file, so "the loop names
each ancestor's own file" was the rule a rebuild had to match.

**Answered 2026-11-29 (2.5ac).** The loader is `UObject::LoadConfig`, `FUN_0006a260` (5,479 bytes,
`ret 0x1c`). Its working arguments are measured at their use sites: arg1 `bCreateIfMissing` (`0x6a2ea`),
arg2 the class whose config is loaded (`0x6a314`, defaulted in the prologue from `[obj+0x24]`), arg3 the
filename (`0x6aad1`; zero falls back to `[class+0x4b4]`, the class record's `ConfigName`). Whichever value
it settles on is pushed to the cache's slot-3 read at `0x6b622`.

`tools/loadconfig-entries.py` and `inventory/loadconfig_entries.csv` enumerate the whole entry population:
**14 `E8` sites** -- five are the body's own recursion, nine are callers outside it -- and no dword anywhere
in the image holds `0x6a260`, so there is no table, vtable or thunk-pool entry to miss. Every site's seven
arguments are decoded:

* **the recursion passes arg3 = 0 at all five of its sites**, so a `Super` walk recomputes the section and
  the filename from the same object's class and only the property list changes;
* **four external entries name a file**: `0x6c0e7` is the saving body reloading the name it composed at
  `0x6bb4a`; `0x6c57c` passes a caller buffer inside `0x6c100`, whose own preamble composes the same
  `[class+0x4b4]` name at `0x6c1ae`; `0x6d449` and `0x1bf8ab` pass `0x4c85ac`, the zero-dword constant the
  class record's `ConfigName` itself falls back to;
* **five pass none.**

**What it settles.** The file a class reads is its own `ConfigName`, so the 1,323 ancestor-file keys are not
read by this build. The section is composed from the object's name and its class's, so the corpus's two
wrong-package sections (`StargateContent.StargatePawn` for a `StargateGame` class and the reverse for
`StargateWeaponPickup`) can never be the section of those classes: they are content typos, not a lookup
path, and their 298 keys are dead. The port's inheritance rule is therefore the port's behavior -- the 670
inherited keys that would tune a decoded default are the observable difference if a build with another
loader appears.

**Answered 2026-11-29 (2.5ad) -- the last entry names the same file.** The body behind `0x6c57c` is
`UObject::ClearConfig` (`FUN_0006c100`, 1,282 bytes, two arguments, five `E8` entries and no dword
anywhere holding its address). It composes the section `Name.Class` and the `.ini` name from the class
record's `ConfigName` (`0x6c1ae`, `0x6c331`), prints both in its own debug line (`0x4df038`), clears the
section through cache slot 8 or one key through slots 7 and 14, and re-enters `LoadConfig` with the name
it composed. So this is the fourth entry that names a file and it names the object's own: the clear path
cannot reach an ancestor's `.ini` either.

**Slot 14, named.** The earlier reading ("the buffer is filled by slot 14 inside a loop") was wrong:
`FConfigCacheIni_Flush` is called once, with the `.ini` name, and walks the cache's 0x30-byte file records
comparing their names with `__wcsicmp` (and with a candidate built from the record name split at its
`.`), dropping the match -- a per-file eviction of the parsed record, which is what makes the following
`LoadConfig` re-read the file. Its entry population is `inventory/clearconfig_entries.csv`: two script
natives (`execClearConfig` `0x4bac0`, the static native 0 at `0x4bbc0`) and three arms of one
`UnClass.cpp` body (`0x6cf30`) that clears a class's default object under
`Defaults.Num()==GetPropertiesSize()`.

**What is left.** Not the file question, which is now closed from both ends. A runtime read of
`(section, filename)` at `0x6b622` is still the only way to see a level apply the loader (2.5x), and a
future build needs both censuses before its loader is assumed to behave the same way.

**Answered 2026-11-29 (2.5x) -- the runtime read, one mission load.** `tools/xemu/bp-fstrings.py` breaks on the
slot-3 call itself and decodes its arguments: 33 `(section, file)` pairs over one boot, and **29 read a file the
class's record `ConfigName` composes to**, so the rule holds on a live level and not only in the corpus.
`System`/`User` (19 pairs) and `\Profiles\DefaultProfile\DefaultProfile.sgp` are the profile and written arms,
live. `Engine.HUD` reads `Tweak_Misc_StargateHUD` where its record names another file, and `GUI.GUIComponent`
reads the chapter-list file -- the two rows `inventory/loadconfig_runtime.csv` marks `differ`.

**What is left.** Nothing on the file question: the static censuses and one live mission load agree. A
future build still needs both censuses before its loader is assumed to behave the same way.

## U46. The shipped `ScriptText` is not the source the compiler read — answered: it is, on 11,687 of 11,687 rows

**Revised 2026-11-29: the text is the source the compiler read, over all but 19 rows.** Two reader defects, not a
revision of the sources, produced almost the whole of the residue below. The class text starts where the
`TextBuffer` export's length field says it does (`<9 zero bytes><compact index length><text><NUL>`, exact on 2,319
of 2,319 `ScriptText` exports), and the token search that stood in for it began **51 classes' texts** inside a
`/* ... */` banner (38), after blank lines or a leading space or tab (10), after a `#ifdefPC`/`#exec` prologue (2)
or after `Class BotScarab` (1) -- a head loss reads as one constant delta on every row of a class, which is the
`head` shape; and a body opening on `#ifndefPS2`/`#ifdefPS2` put the anchor on the `#` where the compiler's word
named the first statement past it (**58 rows in 22 classes**). Corrected: the pair reproduces the payload to the
character and the line on **11,668 of 11,687** anchored rows, the line word is exact on **11,687 of 11,687**, the
profile's `const_chars` is **0**, and the residue is **19 rows in 17 classes** (`inventory/header_run_residue.csv`,
one row per change point). The 19 are one declaration's span each, and the compiled code holds no statement the
text does not spell: `STAFFWEAPON.PlaySelect` and `HaakenMK1Weapon.PlaySelect` compile to a single
`Super.PlaySelect()` call (7-byte scripts) against texts carrying an `#ifdefPS2` precache block, and
`StargateWeapon.TweenWeaponAnim` to one `return TweenAnim(...)`. So what differs is text the compiler read but did
not compile as code, inside spans that hold a commented-out declaration (342 characters) and an `#ifdefPS2` block
(340) around a 295-character step -- neither block is the whole step. The largest remaining row is
`StargateHUD.PlayMovieDirectFS`, **574 characters / 33 lines**, whose text ends at a comment banner after that
function rather than at a statement: a truncated tail, with `GateEventHorizon` and `SemektetAttachment` the other
two. Both routes to the direction question below now apply to 19 spans instead of 269.

**Observed (2026-11-29).** A `Function` payload's `w1`/`w2` pair names a position in the class text: a declaration's
body's first statement, or -- for the stub the compiler writes per `ignores` entry -- the character after the name.
The rule that finds it from the shipped `ScriptText` reproduces the pair to the character and the line on **11,417 of
11,686** anchored rows, and the **269 rows in 72 classes** that remain are the measured difference between the text
and the compiled source: `d_char` up to **585** characters and `d_line` up to **34** lines, **70** of the rows within
four characters. **How the old outlier went is the lesson:** the 96,153-character / 3,503-line
`Engine.PlayerController` residue and the 92,706-character `BotSG` one were 88 rows whose declaration had been picked
by shape precedence (a `strict` declaration of the same name elsewhere in the class) while the position the pair
names is an `ignores` entry inside a state. They were not a shorter revision of the class.

**What the per-class profile says.** `inventory/header_run_profile.csv` (`tools/header-run.py --profile`, generated
from the row artifact with no dump) puts each class's samples in text order and counts the characters between them:
**4,056,310** characters sit between two exact samples, 78,431 between two samples off by the same constant, and
103,383 across a change point, over the 1,201 classes whose text holds a measured position. The shapes: 1,129
`clean`, 27 `head` (one constant offset at every sample -- the class head differs and the rest of the text
reproduces), 3 `tail` (the text ends early, 585 characters / 34 lines in `StargateHUD` after `PlayMovieDirectFS`)
and 42 `interior`. **The text is not a prefix of the compiled source:** 23 of the 42 interior classes are a single
pulse -- the delta rises at one declaration and returns at a later one -- so the difference is one stretch of the
class, and `max_step_after` names the declaration it follows (`HaakenMK1Weapon` 323 characters longer after
`GetFireStart`, `ShieldEffect` 212 after `SetColour`, `PlayerController` 52 shorter after `DualServerMove`).

**What this rules out.** A counting rule: 11,417 rows land on the character and the line under one rule, and block
comments and `#exec` directives were already measured as negatives with their controls. The remaining difference is
text, and no class's delta is a whole-file shift -- the spans that agree say so.

**What would settle the direction.** Which side moved is not recoverable from one build. Two routes: (1) a second
shipped build of the same packages (a demo, a regional revision, the PC port) -- the same rule run on its text and
payloads would show whether the text or the compile is the earlier one; (2) a class whose source is also published
(an SDK or an UnrealScript reference tree) -- then the surviving text can be dated against it. Until one exists, the
profile's span counts are the floor statement: the shipped text is confirmed to the character over 4,056,310
characters and differs only in the stretches the class rows name, so a reconstruction that trusts the text is wrong
by exactly those spans.

**2026-11-30: the pair is a position the writer moves, and the 19 are text, not a rule failure.** The repack stage
needed to know whether a `Function`'s `w1`/`w2` survives a class text that changes length, so it derives the pair
itself (`tools/uscript-package.py --refresh-pairs`) and counts its agreement with the shipped pair: **11,668
exact, 19 differ**, the same 19 above, reached by a second tool from the payload side instead of the text side.
The writer leaves those 19 as shipped, because their class text does not change there and rewriting a pair the
text does not justify would be inventing a difference. When the text *does* change the pair follows it: prepending
seven characters and one newline to `PlayerController`'s text moved **486 of its 487 function pairs by exactly
seven characters and one line**, and the single exception is `DualServerMove` — already recorded above as 52
characters / 2 lines off. So a compile loop that edits a class recomputes the pair per declaration and does not
need to search for it; the search (`candidates`/`pick`) is only how a shipped pair is *identified* among a
class's same-named declarations.

**2026-11-30, later: the text the pair names is a payload the writer writes, so the text buffer U46 assumed was
missing exists.** `tools/uscript-package.py --text-dir` writes every class's `ScriptText` from the extracted tree
(next to the function bodies) and reproduces the shipped payload on **2,319 of 2,319** classes, 18 of 18 packages
still byte-identical. The tree is the payload text as **UTF-8 of every byte**: 2,278 files are byte-identical and
41 differ only because a `©` (0xA9) is spelled `C2 A9`; decoding and encoding latin-1 is exact on all 2,319, which
is the whole of the transform the earlier note called "the extracted `.uc` tree is not the compiler's text
buffer". An edit now moves the text payload, the body and the pair together — `MainMenu`'s `"Build: "` →
`"Build: X"` makes the class text one character longer, the function payload 81 → 82, the text payload one byte
longer (file 285,884 → 285,886), and of the class's two function pairs one is unmoved (the edit is inside that
body) while the declaration after the edit moves by exactly one character. The pair rule still refuses a class
whose candidate list changes shape *for one name* (a name declared in two states), which is the one edit shape
not measured here. None of this changes U46's own question — *which side moved* — which is still about the 19
spans in 17 classes and still needs a second build or a published source tree to settle.

**2026-11-30, later still: a declaration removed from the text moves the pair and the table together.**
`tools/uscript-package.py --drop PACKAGE/CLASS.FUNCTION` cuts one declaration out of a class text, writes the
class's `ScriptText` from the shorter text and drops the `Function` export and its payload — the export-set edit
the note above called "not measured". `StargateMenus/SinglePlayerNewGame.DoNo` (the package's last export, an
override its base still declares): text 623 → 578 characters, exports 1,809 → 1,808, file 285,884 → 285,782,
**333 of 333** remaining bodies written from the emitter, 0 refused, same sha256 on a second run. The three
declarations after the cut are recomputed and move by **exactly the cut (-45 characters, -5 lines)**, the one
before it does not move, and the class's four remaining exports are exactly the four declarations its text
carries. So the pair is a *position* in a text whose declaration set moved, and the "shape changes" refusal is
about a name with two candidate declarations, not about a text whose overall declaration list changed.
**2026-11-30, the other direction measured: the front is not undecoded, and an add restores the shipped file.**
The five values in front of the name were read in U13's eighth and ninth sessions and never joined to a writer;
`tools/uscript-front.py` joins them (`inventory/export_front.csv`, 15,522 rows, `docs/COMPILE.md`). A function's
front is `[0][Super][Next][0][Children][FriendlyName]` with `v0`/`v3` zero on all 12,359 function fronts, `Super`
zero/import/in-package-override 6,727/3,226/2,406, and `Next` a member of the same outer on 11,576 -- 10,512 of
those a function, **every one at a lower text position**, so the chain is the class in reverse declaration order.
A class's front is `[Super][0][ScriptText][Children][FriendlyName]` (2,316 of 2,316, the `ScriptText` export
third) and the fourth value is the member chain's head (1,374 carry one).

`tools/uscript-package.py --add PACKAGE/CLASS.FUNCTION` therefore *writes* a record: the declaration goes into
the class text in front of an anchor, the export record is appended, and the payload is built from those rules --
`Super` from the same-named in-package ancestor, `Next` from the bracket in descending `TextPos`, `Children` 0,
the name index the table carries, the record's `Flags` 0x70004, the `FunctionFlags` word from the declaration's
modifiers, the pair from the text and the size from the body. Measured both ways (`make package-add`,
`inventory/package_add.csv`): **drop then add is the shipped `StargateMenus.u` byte for byte** (285,782 ->
285,884, sha256 `773c6f97…` both) and **add then drop is the dropped file**. The drop was also taught to *unlink*:
the shipped drop run had left `LoadMap.Next` pointing at the record it removed (1809 with 1,808 exports), and it
now points at that record's successor (1213).

**What stays open here.** A body the corpus does not carry is still the emitter's (the writer takes one as `--body`
and refuses otherwise), and the `FunctionFlags` word's rule is exact on 8,684 of 9,099 declarations. The name table's
flags word is no longer open: over all **37,094** names in the eighteen packages it takes three values -- `0x70010` on
**35,612** (96.0%), `0x4070010` on 1,229 and `0x4070410` on 253 -- and the two rarer words add two bits above the same
low ones on names this build does not own (the 253 are the seeded type and package names, including `None` at index 0;
the 1,229 are names an ancestor package owns and this one imports), so a declaration's appended entry takes `0x70010`
(`inventory/name_flags.csv`, `tools/name-flags.py`). An add therefore writes a name the table did not carry, and a drop
takes that entry back when it is the table's **last** one and no record and no class **text** still names it -- a
payload front is not a name reference (its values are object references), which is the reading that made the first
version of the rule refuse every drop. `--roundtrip-new` is the measurement: `SinglePlayerNewGame.DoNothingB` with a
`--body` of `040b47` adds a 1,017th name and a 1,810th export and dropping it again returns the shipped
`StargateMenus.u`, sha256 `773c6f97…`, byte for byte. A **middle** removal is measured too (2026-11-30, #1108): the
records after the cut renumber in all three spellings (signed `class`/`super`, plain-int `outer`, payload-front
values) and the read-back compares the two tables at name level with the record deleted. A declaration that **owns
exports** is measured too (2026-11-30): a function's parameters and its return value are records of their own whose
`outer` is the function -- 9,335 of the 12,472 `Function` exports own one, 24,508 records between them
(`inventory/function_children.csv`) -- so the cut takes the whole `outer` chain and shifts the table **once**
against the removed set. `SGPageBase.InitComponent` loses exports 5, 762 and 765 and every one of the 1,806
survivors names the same object it named before, with the other 16 packages byte-identical as the control
(`make package-cascade`, `inventory/package_cascade.csv`). The inverse is measured (2026-12-01): `--add`
writes the declaration's parameters and its return value from the payload shape, the flag word and the type
reference `inventory/property_record.csv` joins over 22,086 records, and five of seven declarations drop and add
back byte for byte (`inventory/package_children.csv`, `docs/COMPILE.md`). The cross-package case that was refused by name is written too (`SGPageBase.ChangeHint`,
`docs/COMPILE.md`). What was still open at that point was the body's `local` records -- written in the paragraph
below -- and a declaration whose re-insertion point the class text does not reproduce (`InGameMenu.ButtonClick`). **2026-12-01: the `local` records are the writer's, and the census is why.** `tools/uscript-locals.py`
(`make local-records`, `inventory/local_records.csv`, `--check` in `make ci`) joins every `Function`'s shipped
`Children` chain to the declaration its class text spells: **6,428 `local` records over 2,940 functions**, and four
rules score on all of them -- the chain is the parameters, then `ReturnValue`, then the locals in declaration order
(**2,938 of 2,940** functions chain exactly so; the two that do not are `BotSG.PawnIsInPain` and
`StargateWeaponAttachment.ThirdPersonEffects`), the kind is the declared type's property class, the word is the
**type's** word with no Parm bit (**not** zero, as the earlier reading had it: `0x400000` on 453 records -- `string`,
`array<...>`, structs holding one -- and `0x4000008` on the 50 GUI-class ones), and `ArrayDim` is the `[n]` the name
carries, resolved through the class's own `const` when the bracket is an expression (`float filter[MaxFilterEntries]`
is 4). The word is scored against the parameter census where the key exists (**183** of **361** keys) and against
this census's own rows where it does not (**178** keys, none with two words, `inventory/local_words.csv`), so the
table cannot simply agree with itself. Three kind rules came out of the join that a parameter-only census could never
show: an **enum name is a `ByteProperty`**, a **dotted `Package.Type`** resolves on the part after the dot, and **only
a type record answers** -- `Engine` carries a `FloatProperty` named `Volume` beside the class, which typed a `Volume`
local by whichever record came first. And an `#ifdefPS2` arm is **text, not code**: `Weapon.RenderOverlays`'s
`local vector NewScale3D` is not a record, seven locals over the corpus sit in arms the build did not compile, so
`signature_of` reads the declaration through `active_arms`, which blanks an inactive arm in place (positions kept, so
the pair rule still names the right character). `--add` writes all four fields: `CurrentProfilePanel.SetProfile` (3
locals), `CoopPlayerPanel.AddPlayer` (1) and `InGameScoreboard.MyOnPreDraw` (4) each drop and add back byte for byte
(`285,884` both ways). Two sampled declarations still differ -- `InGameInfoPanel.Update` and `CoopPlayerPanel.Timer` --
and it is not a local's record: every local row matches, and both are declarations whose shipped `Children` chain is
not in the text's order, so the next instrument is the pair/insertion point of the `Function` itself.

A declaration **other
records override** is no longer refused: the overrides take the dropped
record's own `super`, in the record and in the front, and `make package-superdrop` measures both spellings of that
value (0 and an import, `inventory/package_superdrop*.csv`, `docs/COMPILE.md`).

**2026-12-01, the insertion point, and the last two rows are not one question.** The paragraph above called
`InGameInfoPanel.Update` and `CoopPlayerPanel.Timer` "the pair/insertion point of the `Function` itself"; measured,
they split. `InGameInfoPanel.Update` was the insertion anchor: `--add` put the re-inserted declaration in front of
the *next declaration*, and a 209-character comment banner separates that declaration from the cut, so the class
text, the pair and the payload's header dword all moved. The cut's own offset is the anchor now
(`declaration_text` returns it, `--before` accepts `@OFFSET`, `--roundtrip` passes it) and the row closes byte for
byte; `InGameMenu.ButtonClick` is the same shape with an 84-character banner and closes too. `CoopPlayerPanel.Timer`
is not a text or pair question at all: its text, pair and local records are the shipped bytes, and three
member-chain `Next` values rotate -- `Timer` 1356 -> 1367, `AddPlayer` 1359 -> 1356, `MyOnDrawItem` 1367 -> 1359
(shipped -> added). The drop's relink key for that row was `(StatusLB, AddPlayer, Function, 2)` and the package has no
export named `StatusLB` -- which was the clue, not a state/class boundary problem: the drop resolved the relinked
member's **owner** as `pkg.exports[target["outer"] - 1]`, a list index into `pkg.exports` *after* the cascade had been
filtered out of it, and five of the eight records that cascade removes (the `event`'s seven locals) sit **below** the
class at export 394, so the index read export 399 instead. Names are now captured before the filter (`owner_map`),
and **twelve of twelve** sampled declarations close byte for byte (`inventory/package_children.csv`,
`docs/COMPILE.md`) -- this row was never a state/class link, so nothing about it stays open.

**2026-12-01: the 19 spans are not text, and there is no difference left to attribute.** The question this entry
has carried -- *which side moved* -- assumed the shipped pair names a declaration's `{`, and every residue row was
read as a class whose text is not the compiler's. It names the position of the body's first **compiled statement**,
and three shapes look like one without being it: an `#ifdefPS2`/`#ifdefPC` arm at the body's head (its own
statements are text in this build, which compiled the XBox arms), a `local` declaration split over two lines (the
anchor landed on the continuation), and a `const` inside a body. `tools/header-run.py`'s `anchor()` blanks an arm
the build did not compile and skips a `local` or a `const` to its `;`; the pair is then exact on **11,687 of
11,687** anchored rows, `inventory/header_run_residue.csv` holds **no change point**, and the profile's 1,201
classes are all `clean` over **4,238,626** characters of text. The writer reaches the same answer from the payload
side (`--refresh-pairs`: 11,687 of 11,687, 18 of 18 packages byte-identical), so both tools are one rule, and its
`--check` drives three synthetic bodies -- one per shape -- because a gate that only re-reads a CSV cannot see it
regress. So the answer to "which side moved" is **nothing**: on the shipped text the compiler's position and the
text's own position are the same character on every row, and a pair the text cannot justify is a writer bug on this
rule rather than an unknown. What stays open is only the shape no rule can place -- a class text that is *not* the
one the build compiled -- and no shipped file carries one.

**2026-12-14: a name the text spells twice is separated by its state, and all 11,687 rows are placed from the
text.** `tools/header-run.py`'s `derive()` takes the positions the class text names and returns the one the
export's pair holds, separated by what the text has: one position (`only` 9,703), the export's own state body
(`state` 1,983, braced or brace-less), and a scripted export beside an `ignores` stub (`scripted` 1); **no
`hint` row is left**. The four rows that used to fall back to the shipped pair -- `Engine.Weapon.GetErrorVec`,
`Engine.Weapon.GetFireStart`, `HitEffectManager.SetupFade`, `HitEffectManager.Update` -- are not a delegate shape:
each carries a second declaration inside an `#ifdefPS2` arm the build did not compile, whose phantom anchor landed
in the next function's body. `compiler_text()` blanks comments and inactive arms in place before matching (every
offset kept), and a scripted export's pair cannot name a bodyless declaration (`;` before any `{`) either.
`inventory/header_run_ties.csv` names all 1,984 tied rows (603 names in 115 classes) with the state and shape at
each position, and `tools/uscript-package.py --refresh-pairs` calls the same `derive()` with the export's own state
and no shipped pair (a text it cannot place is refused instead of read off the old payload), so the 18 packages
written on the shipped tree remain byte-identical (11,687 of 11,687 pairs exact, 0 differ, 0 refused). **2026-12-14:
a declaration nested in a state is placed and edited by its state.** The declaration edits take
`PACKAGE/CLASS.STATE.FUNCTION` (`--drop`, `--add`, `--roundtrip`), the state's own record owns the export
(`Outer` = the `State` export, front slot 4 its member-chain head, the state then class chain for `Super`), and
`make package-statedecl` (`inventory/package_statedecl.csv`) round-trips **ten of ten** sampled state declarations
over seven packages byte for byte — three of them a name the class also declares at class level, which is the shape
the earlier `len(spots) != 1` refusal named. The one-position check still refuses a *new* declaration whose name
the text spells more than once unless the spec names its state; a new state declaration whose body the corpus does
not carry is measured with `--body` in the note below. What the round trip needed beyond the state walk: a front's length is its kind's (5 for
a `Class`, 6 for a `Function`/`State`/`Struct`; 8 of the 15,522 shipped named fronts carry an earlier value equal
to the name index), a relinked predecessor's `fronts_touched` index must be shifted with the renumber, and a
`ClassProperty` payload carries its metaclass then its class (`docs/COMPILE.md`).

**2026-12-14: a new declaration is written in a state, over a class name and with arguments, and the assert
operand is read on all 18 carriers.** `make package-newdecl` (`inventory/package_newdecl.csv`) round-trips three
more shapes of a declaration the corpus does not carry, each add then drop back to the shipped file byte for byte:
`AmbientCreatures/FishBase.Flopping.DoNothingB` (`--roundtrip-new` names the state, the writer anchors the
declaration at the end of that state's body with `state_anchor`, its record's `Outer` the `State` export; name
313 -> 314 -> 313, 73,342 -> 73,438 -> 73,342 bytes), `GUI/ExtendedConsole.ConsoleVisible.ConsoleToggle` (a *new*
state declaration overriding a name the class also spells -- the writer separates the positions by the state the
spec names, no name appended, 3,682 -> 3,683 -> 3,682 exports), and `StargateMenus/SinglePlayerNewGame.DoStuff(int
Count, string Tag)` with `local float Scale` (four exports and three appended names; its drop needed `pop_name_tail`,
a tail **run** of unreferenced names bounded by the `name_floor` the round trip passes -- one name per parameter
and local follows the function's own, so the old single-last-entry rule left the file 35 bytes long; 1,019 ->
1,016 names, 1,813 -> 1,809 exports, 285,884 bytes both ways). And the operand the invariance section carries is
measured per row rather than on one carrier: `tools/uscript-operand.py --carriers` compiles all 18 bodies
`inventory/edit_invariance.csv` counts as differing under the same three edits and reads each of their **100**
`Assert` operands (`0x09`, table pattern `bytes:2,expr`) off the parsed token tree -- every operand moves by the
lines the case inserted above it (1 at the head, 0 for the 12-space edit, and under the body edit one per carrier
body opening before it in its class file), with 0 bytes outside an operand moving
(`inventory/assert_operand.csv`, 72 rows). The page's "17 of the 18 spell an assert and `UdpGamespyQuery.PreBeginPlay`
does not" was a count that had not read the source: all 18 do, that body's last statement included
(`docs/L1_READINESS.md`).

**2026-12-15: the 112 operator declarations are placed by the same rule, so the writer's pair count is 12,472.**
An operator declaration is spelled in the class text by its **symbol** while its export carries the compiler's
composed record name (`EqualEqual_MapItemMapItem`), so `candidates()` had no spelling for it and the writer
carried those 112 payloads. `tools/header-run.py` gains an **operator shape**: it reads the declaration at the
head of its line, names the record through `native-operators.py`'s `compose()`, and anchors it like any other --
the `;` of a `native` declaration (110 of the 112) or the body's first statement (the two scripted `==` of
`Engine.MaplistRecord`). The pair is exact on all **112 of 112**, the writer's count moves **12,360 -> 12,472
of 12,472** (0 differ, 0 refused) with the 18 packages still byte-identical, and `header_run.csv` is unchanged:
its census derives only `status == ok`, so the 11,687 anchored scripted rows and the `docs/BYTECODE.md` block
reproduce byte for byte. `docs/UNKNOWNS.md` U56 records the payload half.

## U48. 1,030 classes are named by no content, no script and no reachable default — measured, and narrowed to 174

**Answered (2026-11-29): the defaults channel is real, and it is 144 classes of the residue.** `CUT_CONTENT.md`
named the mechanism it could not measure — a class reached only through a *default property* — and left the
question open because defaults values are game data this repository does not publish. The values stay unpublished;
the *classes* they name do not have to. `tools/defaults-refs.py` observes `tools/defaults-emit.py`'s renderer and
commits `inventory/defaults_refs.csv`, a class-to-class graph of **2,085 rows over 5,201 values** in which a
`class'X'` value is an edge from the class carrying it to `X`; 891 values name **496 distinct classes, all of them
declared in the tree**. `tools/class-reach.py` takes the closure from the content-reached classes over those edges:
**190 more classes are reached** (135 at one hop, 43 at two, 9 at three, 3 at four), so the invisible residue falls
**1,174 → 1,030 (50.6% → 44.4%)** and "reached by content" rises **553 → 743 (23.8% → 32.0%)**.

**What is still open, and its shape.** 174 of the 1,030 are named by a class literal whose carrier is itself
unreached (204 values; the carriers are 124 `unreferenced` and 19 `code-referenced` classes). That is the frontier:
each of those classes is one reachable carrier away from a label, and the carrier's own label is a question about
*the carrier*, not about the class named. The residue's composition is counted and is not a native-stub list:
**none of the 1,030 is `native_only`** and 117 have subclasses, so they are script classes that nothing in the dump
builds, names in code, or hands out from a reached class's defaults.

**What would settle the rest.** (1) The second hop: follow the 174's carriers and ask why *they* are unreached —
the depth histogram (135 → 43 → 9 → 3) says the chain dies fast, so this is one pass, not a recursion. (2) The
native side: a class only C++ names (a `PawnClass` chosen in an engine body rather than in a defaults value) is
visible only in the image, and `symbols/xbox_functions.csv` plus the class-registration census is where such a
reference would have to appear. (3) The C++-declared classes no shipped package declares are already counted
(U40's 68 `<Class>_vt<slot>` rows) and are a disjoint question: they have no script class to reach.

**The config store, measured (2026-11-29, 2.5x + 3.4).** The values a tuning INI states for a `config`
`Class<...>` property are a class-literal store of their own, and the loader applies them: **65 values over 25
carriers name 39 classes** (`inventory/config_class_refs.csv`) once the four rules hold -- the section is the
class's own file, the key is `config` on the chain, the literal resolves, and it is the property's declared type.
**30 of the 39 were invisible to the other eight signals**, 2 of them are reached through a carrier the content
places, and 28 carry the label `config-named` (26 `Sharpeffects` `WE_*` decal / impact / explosion classes). So
the residue moves **1,030 -> 1,000** and "named by content or the script" **1,289 -> 1,319**.

What makes the channel more than naming: the shipped body that spawns the value is in the dump.
`Engine.SurfaceInfo.BulletImpact` spawns `currentSurface.BulletEmitterClass` and `BulletProjectorClass`,
`ExplosionImpact` spawns `ExplosionEmitterClass` and `ExplosionProjectorClass`, `EmitWheelEffect` spawns
`WheelEmitterClass`; **11 of the 12 keys have a spawning body** (`inventory/config_value_readers.csv`, 39 sites).
It still is not content reach: the carrier is the surface object, and the 11 surface classes are only
`code-referenced`.

The frontier is unchanged in kind and thinned by four: **173 residue classes** are named by a literal whose carrier
is itself unreached. The second hop over the defaults graph is a negative -- a carrier named by nothing stays a
carrier -- so the next instrument is another *store*, not another hop: a native-side name (the image's own class
strings) or a map-assembly reference. The text route is closed by measurement: the shipped `ScriptText` carries
**no `defaultproperties` at all** (0 of 2,319), so the compiled block is the only route to the 338 classes whose
block the emitter withholds.

## U49. One class name is declared by two packages — answered: the map's class import names the package

**Observed.** `inventory/classes.csv` holds **2,319 class records over 2,318 names**: `ACTION_ChangeVehicleStatus`
is declared by both `StargateContent` and `StargateGame`, with the same parent (`Gameplay.ScriptedAction`), the
same class flags, and 2 functions and 3 properties each. The map census records **3 placements of that name over
two maps** (`inventory/map_export_classes.csv`), and the reach census -- one row per (package, class) -- carried
those 3 twice, which was the **only** class whose placed count differed between the two artifacts
(`make map-census-compare`, `inventory/map_census_compare.csv`).

**Why it is open.** The histogram resolves an export's class reference to a *name*: the import it passes through
does name a package, but the artifact keeps the name only. Which of the two records a level places therefore
cannot be read from the committed artifacts, and neither class record distinguishes them.

**Answered (2026-12-01): the map's own import entry names the declaring package, and it is `StargateGame`.**
The premise above — that "the level states the name and not the package" — was wrong about the entry's shape: a
class reference in a `.unr` is an Import whose `ClassPackage`/`ClassName` name `Class` and whose OuterIndex is
the **package** import that declares it. `tools/ue2pkg.py` now reads that field as the signed index it is and
walks the Outer chain to the top-level object (`owner_of`, `class_owner_of`), and `tools/map-actors.py` keys its
histogram by `(package, class)`.

Measured over all 73 maps: **6,658 rows over 389 (package, class) pairs, 9 packages, 0 refusals**, and the row
count and every count are unchanged from the by-name version — so no map places two packages' classes of one
name and nothing else moved. `ACTION_ChangeVehicleStatus`'s 3 placements (2 in `M16E`, 1 in `M16F`) are all
`StargateGame`'s; `StargateContent`'s declaration is placed by no map. The two readers still agree on all 6,658
pairs.

Two consequences the artifacts now carry. `tools/class-reach.py` joins the census on the pair, so the reach
census's phantom placements are gone: `StargateContent.ACTION_ChangeVehicleStatus` goes 3 -> 0 and
`class_reach.csv`'s `placed_actors` sums to **141,793**, which reconciles as 141,793 + 34,411 - 486 = 175,718
with nothing counted twice (`docs/MAP_EXPORTS.md`, `inventory/map_census_compare.csv`). And the maps spell one
package differently from its file: **2,077 rows, 20,787 exports, import `Gameplay`, file `GamePlay.u`** — UE2
matches object names case-insensitively, so the census column carries the file's spelling and the difference is
counted in the tool's own output rather than silently joined away.

**Answered (2026-12-01, third pass): the reference census takes the same read, and it moved no label.**
`inventory/map_class_refs.csv` is now one row per (map, package, class), with `package` and `via_package` beside
`here`/`via`: **6,932 rows = 6,268 instantiated + 664 named-only over 110 (package, class) pairs** -- the same
labels over the same rows -- and **110 names**, so no map's import table holds one class name under two packages
and the column names a declarer rather than re-counting. The 19 `map-named` classes now say whose they are, and
the nine names outside the eighteen packages keep their packages instead of being filed anonymously
(`Core.Package`, `Engine.Level`, `Engine.Model`, `Engine.Polys`, `Engine.StaticMesh`, `Engine.StaticMeshInstance`,
`Engine.TerrainSector`, `Engine.ConvexVolume`, `Engine.KMeshProps`).

Two consequences. `tools/class-reach.py` joins the channel on the pair, which zeroes
`StargateContent.ACTION_ChangeVehicleStatus`'s `map_refs`/`map_placed` (2/2 -> 0/0): the declaration that is
placed is `StargateGame`'s, so no map names the content package's. And the by-name rewrite surfaced a defect in
`via`: it had been picked in set-iteration order, so 394 rows named a placed descendant the map only happened to
hold; preferring the class's own export, **6,261 of 6,268** instantiated rows name themselves and **7** go
through a descendant (`docs/MAP_EXPORTS.md`, `inventory/map_census_compare.csv`).

**Answered (2026-12-01, fourth pass): the literal's site is a property, and the store's vocabulary is eighteen
properties.** The reference census says which package a class belongs to; it cannot say *where* the reference
sits, and the page's own leftover named the 19 `map-named` classes as having "no measured carrier".
`tools/map-class-carriers.py` (`inventory/map_class_carriers.csv`, `make map-class-carriers`) walks every
located property block of all 73 maps once, decodes each `Object`/`Class` value and each `Array` that is a
count followed by exactly that many compact indices, and resolves the index against the map's own class
imports: **2,348 sites over 108 pairs carry one of the 664 named-only rows, 176 name a class the same map
places (the control), 0 name a package outside the eighteen**. **660 rows of 664 are carried, 108 of 110 pairs,
and 19 of 19 `map-named` classes** — `StargateVehicles.APC` is in a `BlockingVolume`'s `BlockedClasses`, the
corpus's largest carrier (786 sites, 22 classes, 30 maps) and the only one that arrives as an array. The two
pairs left (`HummveeInteriorSeat`, `HummveeMachineGun` in `M04B`/`M16F`) are a vehicle's own subobjects, named
by nothing in a located block, an array element or an import Outer. The render is `--check-doc`ed against
`docs/MAP_EXPORTS.md`, so the counts above are the artifact's.

## U50. The defaults stream writer closes 1,981 of 1,981 blocks, with nothing refused and nothing differing

**Updated 2026-12-18:** the readiness split now equals this ledger's 1,981 `clean` blocks
(`inventory/compile_readiness.csv`: 1,981 `read`, 331 `empty`, 7 `no-block`, 0 `not-applicable`; see
`docs/COMPILE.md`, *The readiness closure walks packages*).

**Measured (2026-11-30).** `tools/uscript-defaults.py` compiles **1,981 of 1,981** located blocks from the merged
tree's rendered `defaultproperties` and re-encodes **1,986 of 1,986** from their own parse (15,853 tags, 0
differing). The 451 blocks this entry opened with were **four grammars, not one**, and all four are now written -- the 661 refusing properties:

* an array whose element names a **class** (`array<export editinline ParticleEmitter>`, `array<VoiceSet>`,
  `array<Material>`) is an array of **object references**: one compact index per element, resolved through the
  export whose outer is the compiling class (300 properties);
* an array whose element names a **struct** is `[count][one tagged block per element]`, each element ending at its
  own `None` — the rule `tools/map-to-t3d.py`'s `decode_struct_elements` already measures on level payloads (23);
* a struct's value is a **tagged block** whose field tag types come from the *declared* member types in
  `inventory/struct_members.csv`, and a fixed-size array of a struct is that tag per element with the index in its
  info byte (146 + 106);
* `None` is a reference like any other and its index is 0 (21).

Separately, the **FString length prefix is a compact index** (the name-index codec without the sign bit, counting
the text plus its NUL), not the `0x8000`-flagged two-byte form a UE1 reader expects: all **22** prefixes in the
located blocks that reach the second form read as `size - 2`. Correcting the reader and the writer took the
differing blocks from 13 to **2**.

**Answered (2026-11-30, second pass): the delegate is a name in the text, and the last float was a precision bug.**
The text path then compiled **1,978 of 1,986** blocks byte for byte, with **1 differ** and **2 refused**.

* **The delegate's 20 blocks close by printing the name the tag carries.** A delegate default is `{object, name}`:
  the class whose function handles the event, then that function. All **39** of the corpus's delegate tags bind
  the class to a function it declares (`__OnWatch__Delegate` -> `BeingWatched`, `__OnXControllerEvent__Delegate` ->
  `InternalOnXControllerEvent`), so the renderer now prints that function's name instead of the two indices as a
  quoted byte echo, and the encoder writes `write_index(class export) + write_index(name)`. That also closes **4 of
  the 5** `line-shape` blocks, which were the same echo: the byte string contained a `"` or a newline and broke
  the rendered line, not the grammar.
* **The float is the shortest decimal that repacks to the same `float32`.** `round(v, 6)` printed fewer digits than
  the value needs: `0.5859375` (the rotator's `00 00 16 3f`) became `0.585938`, which is `08 00 16 3f` -- one
  float32 step and one byte in the block. `format_float` now widens the significant digits until
  `struct.pack("<f", float(text))` matches, so `1.0` stays `1.0` and every awkward value keeps the digits it needs.
  `GamePlay.LavaVolume.ViewFog` was exactly this, and it closes.

**Answered (2026-11-30, third pass): the three leftovers had three different causes, and none was a grammar.**

* **`Engine.TexModifier` was a directive body, not a block choice.** `ETexCoordSrc` carries `#ifndefPS2`/`#endif`
  lines, and the enum table was the raw comma split of the body, so the last element read as `#endif` followed by
  the next name: the renderer wrote `TexCoordSource=#endif` and a second line. Seven of the corpus's 224 enum bodies
  carry such a branch (two with an `#ifdefPS2` alternate list), so the body is folded at this build's values --
  `XBOX` defined, `PS2` not -- which makes `ETexCoordSrc` 17 elements with `TCS_NoChange` at 16, the shipped byte.
* **`Engine.Brush`'s `Scale.SheerAxis` was a census gap.** `Core.Object` declares it as
  `var() config enum ESheerAxis { ... } SheerAxis;`: the `var` line ends at the body's `{`, and the member reader
  only matched a declaration whose name precedes the `;`. It now reads the name after the closing brace; two members
  come from the corpus's 59 `var ... enum` declarations (`Scale.SheerAxis`, `MaterialPassItem.ShaderOutputBlending`),
  813 -> **815**.
* **`StargateVehicles.GoauldKillerDroid` was two objects of one spelling, not a duplicate name index.**
  `Sound'AlkeshBomber.TakeHit'` and `Sound'GoauldDrone.TakeHit'` are separate imports whose *class* package is
  `Engine`; naming the class package rendered both as `Sound'Engine.TakeHit'`, so `View.ref` could only reach the
  first. The path now names the import's **Outer** -- a package or a class -- and the writer keys on the same owner.
  773 object tags in 407 located blocks carry such an Outer; 406 of those blocks had one candidate, which is why
  only this one differed.

## U51. A roster's `Members` array is object references, and the pawn chain closes

**Question.** `docs/systems/SQUADS.md` read `array<export editinline RosterEntry> Members` as "one count byte and
then two bytes per member", recorded the two-byte values as **allocated serial numbers** (30,309, then 30,317 …
30,320, 30,573 … 30,588), checked them against the package's 6,970 names ("all out of range") and left the
question "what table do they index" open. Six sessions of that reading treated a count as a count and a
reference as an identifier.

**Answered 2026-12-01: the two bytes are one compact index.** `0x7665` is 30,309 read as a little-endian u16 and
**7,589** through the index codec, and 7,589 is an export named `SquadMember0` whose class is `Roster_Anubis` and
whose `Outer` is `SQUAD_Anubis`'s own `Class` export. The whole population agrees: **137 members over 65
rosters, every index an export, every export owned by its roster's class, every row named `SquadMember<n>`** with
`n` the member's position (`inventory/squad_members.csv`, `tools/squad-rosters.py`). The old values looked
"consecutive, increasing by one" because the low byte of a two-byte compact index increments with the index —
a property of the encoding, not of an identifier space. The `n`-th member's *class* (`Roster_<Pawn>`) carries
`PawnClass`, so `roster -> member -> pawn class` resolves with **0 refusals** and names **53** pawn classes; the
earlier "not object references, because a reference would carry the entry's own data" inverted the format: an
export *reference* is an index, and the entry's data is the export's payload.

**Two siblings went with it.** (1) The seven rosters recorded as "inventoried in `classes.csv` but with no
`Class` export" are **`StargateVehicles`** classes — `inventory/classes.csv` already said so, and the reader was
opening `StargateContent.u` only; with the declaring package taken from the census all **65 of 65** read and the
seven name their vehicle pawns. (2) The spawner's `SuggestedSquadScript` names: **619 distinct** `TSS_*`/`AI_*`
names over 61 maps, and a scan of all 18 packages' name tables finds **none** of them — the control,
`SQUAD_Anubis`, is in `StargateContent.u`'s table — and none of the six `System/*.ini` files carries one either
(`inventory/squad_script_names.csv`). So that name resolves to nothing in the build; the property that does join a
spawner to a roster is its `Squad` object reference, which points at a placed `SQUAD_*` actor in the same map.

**Answered with it (2026-12-01, second pass): the map-side join, the roster population and the start slots.**
`IntelligentSpawner.Squad` is an `export editinline SquadRoster` reference, and in the maps it names a placed
actor of the roster class itself (`Squad=SQUAD_SGC'SQUAD_SGC1'`, `M00`): **820 references over 62 maps**,
807 from `IntelligentSpawner` and 13 from `HaakenPod`, every one resolving to an export of the same package
whose class and name the value predicts (**0 refusals**), naming **39 of the roster classes**
(`tools/map-squads.py`, `inventory/map_squads.csv`). Seven spawner exports name no roster at all
(`inventory/map_squad_residue.csv`): one `IntelligentSpawner` (`M04B`) — the `Squad == none` case whose class
body warns "Can't spawn anything so commiting suicide" — four `ScriptedSpawner`s and two `FishSpawner`s,
which are other classes rather than broken spawners. The population is **66, not 65**: `SQUAD_GoauldGrahamCoulder`
extends `SQUAD_GrahamCoulder` and is named by two of `M18D`'s spawners, so a one-level subclass rule missed a
roster a map uses; its member inherits `PawnClass` from `Roster_GrahamCoulder` (**138 members**, 53 pawn
classes). The start half of the question is `PlayerStart.RosterNumber`: 201 of the 425 placed starts carry it,
the values are the four slots only (0: 51, 1: 50, 2: 50, 3: 50) and 50 maps carry a full 0..3 set;
`StoryModeGame.RatePlayerStart` rates a slot match `2*Score` and a mismatch `1`, so a tagged start is reserved
to the player whose roster entry carries that number (`inventory/map_player_starts.csv`).

The map's copy of a roster is also where a mission is authored, not just instantiated: **891 placed
`SQUAD_*` actors** (820 named by a spawner, 71 by nothing), **816 of them overriding `Members`** and the
three presets, `DeathEvent` and `CombatEvent` per placement (571/516/454/412), with **1,156 member
archetypes** of their own — 305 carrying a payload (presets, `PlayerName` 93, `AdditionalEquipment` 42,
`FavoriteWeapon` 27, `FaceType` 19, `Health` 18) and **16 that swap the member's `PawnClass`**
(`inventory/map_rosters.csv`, `inventory/map_roster_members.csv`). **None of the 1,156 sets `RosterNumber`**:
the number is `UnrealTeamInfo`'s `Roster[i].RosterNumber = i`, so the earlier note that "the placed
`RosterEntry` actors carry 0..3" was reading the class archetypes, not the maps.

**Answered: the preset classes' own defaults, and three of the fourteen ship none.** `tools/order-presets.py`
(`make order-presets`, `inventory/order_presets.csv`, `inventory/order_preset_sites.csv`) reads all 14 preset
classes (6 `MoveOrder`, 5 `ShootOrder`, 3 `EngagementOrder`): **11 publish a defaults block** and 8 of those
hold a single tag, which is the preset's whole statement about itself (five `MoveOrder` presets set a knob
they declare, the two `EngagementOrder` ones one inherited bool). **Three publish none** --
`MOVE_ORDER_Charge`, `SHOOT_ORDER_Continuous` and `ENGAGE_ORDER_WaitUntilDamaged` -- and the control is per
class: every offset of each payload parses (157, 94 and 96) and no parse names a declared property, so there is
no block to relocate. The three abstract bases are the same shape -- **one block between them** (`MoveOrder`
publishes a single tag, `ShootOrder` and `EngagementOrder` none), so the family is 12 blocks over 17 classes and
the inherited numbers are not authored in these packages. The three with none differ in code instead: **26 functions over the 14, all 26 overrides, 0 new**, and
`MOVE_ORDER_Charge` -- the only `MoveOrder` a roster names (`SQUAD_Haaken_Warrior`) -- is one of the three. Who
carries a preset is **21 properties over 10 classes**, the three declared twice (`SquadRoster` and
`RosterEntry` both extend `Object`), besides the map's per-placement override. The values themselves are
content and stay out of the repository.

**Answered 2026-12-01 (third pass): the map side names all fourteen, and a third of those name a target.**
`tools/map-presets.py` (`make map-presets`, `inventory/map_presets.csv`, `inventory/map_preset_census.csv`)
resolves every preset tag on a placed object to the archetype it names: **1,933 tags over 61 maps, 1,922
resolved** to an export of the map whose class and name the value predicts, **10 object references to `None`**
(a placement clearing the preset its class gives it) and **1 non-object tag** on a `StaticMeshInstance`, whose
block the locator took from the wrong start. Every archetype is named once (1,922 references over 1,922
distinct `(map, export)` pairs). All **14** preset classes are named by a placement, against 3 by the class
defaults; the carriers are 1,499 placed rosters, 383 per-pawn member archetypes, 38 placed
`ACTION_SetBotMoveMode` actors and 12 placed `RosterEntry`s. **183 of the 1,922 archetypes carry a block** and
set seven property names -- `TargetTag` 128, `MaxCoverRange` 85, `RandomShotsPerBurst` 50, `bForceFire` 50,
`bCancelIfUnreachable` 38, `AllowedRadius` 30, `MoveDuration` 9 -- so the per-placement edit is a target before
it is a number: **117 of the 128 `TargetTag`s name a placed actor of the same map** (99 `PathNode`, 7
`CoverInfo`, 6 `StaticMeshActor`, 4 `LookTarget`, 1 `RoadPathNode`). `MOVE_ORDER_Charge`, the one preset with no
class block, is authored only on the placement (5 of its 220 archetypes set properties). Values are content and
are not written.


## U52. A construct the corpus never spells has no byte oracle — measured: 18 constructs, 13 refused by name, one emits, and the 15 declared operator rows compile to their token

**Question.** `docs/COMPILE.md`'s compile stage compiles every body the shipped corpus walks (11,689 of 11,689
byte-identical), so a *new* shape — a construct no shipped body spells — is the one case with no shipped bytes to
score against. `docs/PATH.md`'s critical-path item 2 asked what the front end does with one.

**Measured (2026-12-14).** `tools/uscript-constructs.py` (`make uscript-constructs`,
`inventory/uscript_constructs.csv`) counts the lexer's own tables (`tools/uscript-lex.py`'s keywords and operators,
plus the one statement *shape* with no token of its own — a bare nested block, `{` after `;`, `{` or `}`) over the
2,319-class tree, with twelve spelled constructs as controls (they count: `+=` 835, `$=` 53, `switch` 337, `goto`
196, `assert` 100, `do`/`until` 9 each), and then asks `tools/uscript-emit.py` about every zero-witness construct
through one synthetic `Probe` class:

| the corpus never spells | count | what the front end answers |
|---|---:|---|
| `%=` `&=` `|=` `^=` `<<=` `>>=` `**=` (compound assignment, no operator row) | 7 | refused, naming its own operator |
| `~~` `?` `#` `->` `...` (expression operators with no row) | 5 | refused, naming the expression (`~~ Health`, `B ? 1 : 2`) |
| `not` (keyword) | 1 | refused, naming the expression (`not B`) |
| bare nested block `{ ... }` | 1 | **emits** (`{ Health = 1; }` is `0f 01 6e 04 26 04 0b 47`, shape `block`) |
| `public`, `repnotify` | 2 | read as a modifier; the function is declared with its `int` return |
| `expands`, `returns` | 2 | **read as the return type** (`expands.int`) — the modifier falls into the type slot; **2026-12-14: fixed, all four are read as modifiers** now that `MODIFIERS` lists the two keywords (`inventory/uscript_constructs.csv` reads `declared`, `rettype 'int'`, and `--check` holds all four) |

No probe crashed. The seven compound spellings used to refuse as *a call the statement walk cannot bound*, a
message that named a receiver; the walk now raises at `_compound`'s decline naming the operator, and `--check` holds
all seven plus a `Health += 3;` control.

**What would settle an emitted byte.** Nothing on this disc: a construct with no shipped body has no oracle, and a
rule's output on it is reachability, not verification. The two routes are a compiler (the `ucc` of `docs/COMPILE.md`
3.6) or a boot that exercises the path — the nested block's shape `block` is the one emitted answer a boot could
test, in the runtime stream's instrument.

**2026-12-14: a declaration with no record is a different gap, and it is closed (U54).** A declaration the corpus
does not carry was `--add`'s own input for its body because the emitter walks a package's `Function` exports; the
writer now gives the record a placeholder trailer first and compiles the body from the text. That is a construct
the corpus spells with no shipped body; a construct with no *witness* is still this entry's question.

**2026-12-14, later: the refusals are the engine's own limit, and the rows it declares are composed.** Two readings
close whether a refusal is a front-end gap. `inventory/uscript_constructs.csv` gains an `engine_rows` column: each
token-bearing spelling is looked up in `inventory/native_operators.csv` (the 110 operator declarations
`Core.Object`'s own class text writes), and **all 13 refused spellings are 0 rows** — the engine declares no
function to call — while the spelled controls read rows (`+=` 5, `$=` 1, `<<` 2, `>>>` 1, `~=` 2, `**` 1). So those
13 are the language's limit, not a missing parser rule. The other half is `tools/uscript-operator-rows.py` (`make
operator-rows`, `inventory/uscript_operator_rows.csv`): 107 of the 110 declarations carry a `native(N)` token; the
disassembler's site census (`inventory/native_opcodes.csv`) finds a site for **92** and none for **15**, and the
front end composes a node for every one of the 107 — its head the row's own token on **107 of 107**, the 92
witnessed rows the control group and the 15 unwitnessed the population (`@=` is spelled once in the tree, in its
own declaration; the `color` `+`, `-` and `float color` rows are never dispatched). `--check` re-probes all 107
rows, so a rule change fails the gate naming the row. The three tokenless declarations (`ClockwiseFrom`,
`Multiply_StrStr`, `MultiplyEqual_StrStr`) write the `FinalFunction` on the operator's own record (`1c` + index) once
the record is imported; only `ClockwiseFrom_IntInt` has an import in the eighteen packages (`GamePlay.u`, 261), the
two string rows have none. **What is still open** is
unchanged in kind: whether the
compiler would write the same bytes for a construct with no shipped body (no oracle — a `ucc` or a boot), and a
*type pair* the declaration table lacks, since the census is keyed on declared rows.

**2026-12-15: the type-pair residue is measured, and it is a rule rather than a gap.** The clause left open above
-- "a *type pair* the declaration table lacks, since the census is keyed on declared rows" -- is the pair the walk
types, not a row the engine declares. `tools/uscript-emit.py --op-pairs` records every operator node the emitting
path resolves (typed pair, row answered, token, branch; one record per emitted node, taken in `_emit_operator`), and
`tools/uscript-operator-pairs.py` (`make operator-pairs`, `inventory/uscript_operator_pairs.csv`, `--check` in
`make ci`) joins that census to a probe of every `(symbol, pair)` over ten types: **43,724 nodes over the 11,689
bodies, 499 typed pairs, 32,560 on a pair the declaration table holds and 11,164 on one it does not** -- every one
answered by a declared row through a named rule (`numeric` for byte/class, `int-promoted`, `string-cast`,
`compound-target`, `byte-compound`, `float-site`, `promote-both`). The 36 `untyped` nodes are the struct comparisons
(`==`/`!=` over `color`, `ipaddr`, `mapitem`, `voiceref`, `gameinfo.keyvaluepair`), compiled through the struct path
(`StructCmpEq` or a class-declared operator record) rather than an operator row. The probe answers the other
direction: 3,300 cells, 738 resolve and 2,562 have no row and no rule -- a refusal by name, the same limit
`uscript-constructs.py` records for an unwitnessed spelling. The census closes against `inventory/native_opcodes.csv`
in both directions: the 80 declared binary rows with a site are all selected, `ClockwiseFrom` is the one tokenless
row selected, and the 16 never selected are rows with no site. **What is still open** is unchanged: no byte oracle
for a pair the corpus does not spell (a `ucc` or a boot).

## U53. A middle removal's payload references — answered: the property tail and the defaults stream are both decoded

`--drop` from the middle of an export table moves every later record, and three kinds of bytes *inside* the
surviving payloads name an export by the same 1-based compact index:

* **Function bodies** — every object-record operand (`0x00`/`0x01`/`0x02` local/instance/default variable, `0x13`
  `MetaClassCast`, `0x1c` `FinalFunction`, `0x20` `ObjectConst`, `0x29` `NativeParm`, `0x2e` `DynamicCast`,
  `0x32`/`0x33` `StructCmpEq`/`Ne`, `0x36` `StructMember`, and the **first** operand of `0x43` `DelegateFunction`);
  the name-table operands (`0x1b` `VirtualFunction`, `0x21` `NameConst`, `0x38` `GlobalFunction`, `0x44`
  `DelegateProperty`, `0x43`'s second operand) do not move. Measured: `1b 47`'s operand is name 71 `SetVisibility`
  in StargateMenus, `1c 05` is export 5 `InitComponent`, and `38 50 06` is name 400 `VehicleCeaseFire` — not export
  400 (`IntProperty i`). `tools/uscript-dis.py`'s `object_ref_spans`/`rewrite_refs` encodes this; a width change
  re-encodes the operand and the script's size dword is recomputed.
* **Property payloads** — after the front, `ArrayDim` and `PropertyFlags` come a compact **Category** name index
  (the name a `var(X)` declaration spells, `0` when it spells none), then a two-byte field only when
  `PropertyFlags & 0x20` (the Net flag) is set, then the kind's type reference(s): `ArrayProperty`'s `Inner`,
  `StructProperty`'s struct, `ByteProperty`'s enum, `ObjectProperty`'s class, `ClassProperty`'s metaclass then
  class, `DelegateProperty`'s function, none for the primitive kinds. Measured over all **11,462 class-level
  property records** in the 18 packages (`property_tail()`): 3,876 carry a non-zero Category, 318 the net field, and
  every record has the reference count its kind predicts (0/1/2, **0 unread**). The old read took `pay[end + 8]` for
  a `0x00` separator, so every class-level property with a category (163 of StargateMenus's 252) was counted unread
  and its type reference left stale.
* **Class payload defaults streams** — the rewrite used `prop-stream.find_block` (the map-actor locator, 64-byte
  window, no declared-name test) on a class payload and agreed with the located defaults start on **none** of
  StargateMenus's 98 classes (63 other starts, 33 none, 2 with no located block). It now locates with
  `defaults-emit.block_of`, the declared-property locator: **1,986** blocks (the 1,981 `read` classes plus
  five `no-block` classes whose located parse is a coincidence; the 333 classes without one are 331 `empty`
  and 2 `no-block`). **Corrected 2026-12-18:** the state split this sentence first carried (1,197 read, 85
  not-applicable, 246 empty) came from a closure walk that stopped after one hop; the located-block count
  1,986 and its 2,311 object references are unchanged (`docs/COMPILE.md`, *The readiness closure walks
  packages*). Those blocks carry **2,311** object references: `Object`/`Class` tags at top level and in struct fields,
  and the elements of **513 array tags**, walked by the declared inner type (`inventory/class_properties.csv`'s
  `friendly_type`): 301 object, 10 `Class<X>`, 103 `name`, 27 `string`, 27 atomic struct, 4 primitive, 29
  tagged-struct (element blocks walked recursively).
* **A caller reference**: a surviving body whose object operand still names the removed record is refused by the
  caller's name (`VirtualKeyboardPanel.UpdateKeyboard` is a `final function` called from two bodies); an
  override's `Super.F()` call is remapped to the removed declaration's own `super`, which is the same record its
  remapped `super` field names (23 overrides of `SGPageBase.InitComponent`).

`verify_ref_identity` resolves every surviving operand through the shipped and written tables and requires the same
object (name + record kind): 1,659 body operands in 333 bodies, 46 property records and 155 defaults references on
`StargateMenus/XBoxLiveFindGameMenu.Timer`; 2,771/76/155 on the `SGPageBase.InitComponent` cascade; 601/34/153 on
`QuestionPage.DoYes`; 309/31/100 on `RightLockingMenuPanel.Timer`; 223/0/8 (11 references checked) on
`AmbientCreatures/TransientAmbientCreature.PickDestination` (`docs/COMPILE.md`). A width-changing reference is
refused rather than patched in place (the tag's own size field would need re-encoding).

**2026-12-14: the 28 nested array tags are read now, and the residual is 0.** An `Array` tag inside a struct names
no element type; its declared member's does (`inventory/struct_members.csv`, `interpcurve.points` is
`array<interpcurvepoint>`), so `_walk_defaults_refs` carries the struct type down (`pr["struct"]`, or the array's
own inner element type) and reads a nested array by that member's declared type. The same instrument over all
1,986 located blocks finds **2,311** object references and **0** unread array tags — 28 with the struct member
types switched off: 12 in `StargateVehicles`'s four `InterpCurve` defaults (`QuadBike`, `Jeep`, `Hummvee`, `APC`,
three each) and 16 inside `Engine.TextToSpeechAlias`'s `array<SpeechReplacement>` elements (`MatchWords`). Nothing
else is counted: `property payload(s) unread 0`, and `defaults block(s) unread` is the classes with no defaults
stream (4 in StargateMenus, 2 in AmbientCreatures); the drop artifacts reproduce byte for byte.

**2026-12-15: the list above stops at `Class` exports.** A default subobject's own payload is a property
block too, the renumber did not walk it, and U55 measures and closes that: 167 blocks / 187 references over the 18
packages, six blocks stale on the StargateMenus mid-removal before the fix.


**2026-12-15 (second): a *compiled* defaults stream is in the shipped numbering too.** `--defaults-dir` streams are
written against the shipped export table and are spliced after `renumber_after_removal`, which walks the shipped
stream, so a drop above a reference left the compiled one stale. `shift_defaults_refs` shifts the spliced stream
with the same rule (`v - count(gone < v)`) and refuses a width change or a reference to a removed record; on the
`SGPageBase.InitComponent` drop **155** compiled references moved, and the read-back verified they name the same
object.

**2026-12-15 (third): the change loop edits a default now.** `tools/build.sh --default-edit
PACKAGE/CLASS.PROPERTY=VALUE` compiles that class's block with the line rewritten (`tools/uscript-defaults.py
--edits-file`) and splices the stream, and the shift above runs on the edited stream too (3 references moved on a
stream edited beside the `XBoxLiveFindGameMenu.Timer` drop, beside the 155 shipped ones). A `Begin Object`
subobject's default is edited by naming its block (`PACKAGE/CLASS.SUBOBJECT.PROPERTY=VALUE`): the lines parser
keeps each block per subobject and the stream writer compiles it too (U57), so a selected subobject is written and
a misspelt property or unknown subobject is refused `edit-property-absent` (exit 1) rather than written unchanged;
an `--edit` file carrying a `defaultproperties` block compiles from that block (`U64`, `docs/COMPILE.md`).

## U54. A declaration the corpus does not carry had no body the emitter could compile — answered: the record is built first, with a placeholder

**Question.** `tools/uscript-package.py --add` writes every structural field of a new declaration's record, and its
body was an input (`--body HEX`): the emitter walks a package's `Function` exports, and a declaration the package
does not export yet has none. Compiling the body before the record exists is not an option either: a declaration's
parameters and locals are exports `--add` creates, and a body names them by their one-based compact indices.

**Measured (2026-12-14).** `--compile-tree TREE` (default `--text-dir`) runs the two passes: the record is written
with the bare trailer `04 0b 47`, that one package goes to a temporary `System/`, `tools/uscript-emit.py --only PKG`
runs over it against the tree, and the row that differs from the placeholder (or the identical row when the body is
the stub) is the body the real pass writes. Four bodies over `StargateMenus/SinglePlayerNewGame` compile and each
round-trips add -> drop to the shipped `StargateMenus.u` byte for byte (`inventory/package_newdecl.csv`, eight rows,
`body_from=emitted`): `DoAnswer` `return 42;` -> `042c2a040b47`; `DoSum(int Count)` (parameter read and write) ->
`0f00531c9200531c26160400531c040b47`; `DoCheck(int Count)` with `assert(Count > 0)` -> `092b009700531c25160400531c040b47`
(the uint16 operand **43** is the new declaration's own line in the text); `DoLocal(int Count)` with a local, a float
literal and an `if` -> 34 bytes. `tools/build.sh --add` carries the same path from its source tree, so a declaration
an `--edit` adds needs no `--body`.

**What it does not settle.** A *construct* the corpus never spells (U52) still has no byte oracle; the bodies here
use constructs the corpus spells. And a package with an added record has been read back, not booted — the disc is
the runtime stream's instrument.

## U55. A middle removal left every default subobject's property block pointing at the wrong record — answered: the block is walked (measured 2026-12-15)

**Question.** `renumber_after_removal` rewrites the record references inside every surviving `Function` body, every
property record's type references and every `Class` export's defaults stream. A class's **default subobjects** are
exports of their own kind (`GUIButton`'s `cPanel`, `RosterEntry`, a `VoiceSet`), their payloads are property blocks
too, and an `Object`/`Class` tag or an object-reference array element in one is a compact record index like any
defaults tag. Nothing walked them.

**Measured (2026-12-15).** On `StargateMenus/XBoxLiveFindGameMenu.Timer` (export 1069, its two cascade records at
119 and 186) the written package's six `cPanel` blocks carried **26 references** -- 14 in
`RightLockingMenuPanel.MyComponents`, 12 in `FullSlidingPanel.MyComponents` -- and every one named a neighbouring
export: `OptionsEditProfile.cPanel`'s `cControls` read `GUIEditBox:TextEditBox` where the shipped block names
`GUIButton:cControls`, `MainMenu.cPanel`'s `cContinueBN` read `Class:LoadGameMenu`, and each array's later elements
shifted with it. The tool printed success and `verify_ref_identity` passed, because its payload half also stopped at
`Class` exports. Over the 18 packages the population is **2,498** subobject exports, **1,409** placed by the scored
subobject locator (`defaults-emit.block_for_export`) and **1,401** it vouches for (`clean`), of which **167** blocks
hold **187** references (`inventory/subobject_refs.csv`: StargateContent 134, all `RosterEntry.PawnClass`;
StargateMenus 26; UWindow 14 and UDebugMenu 13, all `Texture.Palette`). **1,067** are not placed or not vouched for
(mostly `Const`/`Enum`/`PointerProperty` exports that carry no block) and **30** are over the **8,192-byte** bound
the walk imposes -- the locator scans every offset of a payload, so UPreview's 87-350 KB `Texture` exports never
finish under it. *(Both residues were measured the same day; see the update below.)*

**Answered.** `renumber_after_removal` walks those blocks with the writer's own `_walk_defaults_refs` against the
subobject's class (`prop_meta_for(kind, ...)`) and rewrites each hit with the same `shift()`, refusing a reference
whose compact width would change and counting what it does not walk (`subobject_unread`, `subobject_large`);
`verify_ref_identity` compares the same blocks at name level keyed by `export_path`, which is the check that bites
-- **six** problems on the pre-fix output, **0** on the rebuilt one, **155 blocks / 26 references** verified beside
333 bodies / 4,294 operands / 155 defaults refs. `make subobject-refs` writes the census and `--check` in
`make ci` validates its arithmetic and drives the walker over a synthetic block (`docs/COMPILE.md`).

**Updated (2026-12-15, later): the unread residue is 769 and the 8,192-byte bound is retired.**
`uscript-package.subobject_block` replaces `block_for_export` in the renumber, the verifier and the census: it
**prefilters** candidate starts on a compact index naming a declared property (the 2,468 exports under the old bound
give the same clean set and every same start as the unfiltered scan; `UPreview.iMapListBk`'s 349,734 bytes go from
never finishing to **0.09 s**, 15 candidate starts), and it accepts a **whole-payload one-tag block** (start 0, ends
on the last byte, every tag declared, no type contradicted) -- the shape **180** of the unread exports have: 62
`Roster_*` `PlayerName` strings, 50 `MultiLayerSound.layeredSounds` arrays, 36 `VoiceSet.VDesc` structs, 18
`__OnActivate__Delegate` strings, 7 `SGInteraction.DisplayText` and 7 more. **None of the 180 carries an object
reference**, so the renumber moved no byte and the census's 167 blocks / 187 references are unchanged. The bound is a
1 MiB safety guard now: the 30 exports it withheld were scanned -- **29** admit no candidate, one (`iMapListBk`) a
two-tag parse the locator does not vouch for. The census reads **2,498** exports: **1,401** clean, **180** one-tag,
**148** empty (a lone `\x00` terminator), **769** unread, **0** over the guard; `--explain` buckets the 769 into
nine kinds, **641** of them kinds whose class closure declares no property at all (`Const` 368, `Enum` 222,
`PointerProperty` 44, `VertMesh` 4, `StaticMesh` 2, `Font` 1), plus 63 `Palette`, 63 `Texture` and 2 `Sound`
payloads the parse rejects as not clean. `docs/COMPILE.md` has the section.

**What it does not settle.** A reference inside a block the locator does not place or vouch for (769 after the
update above, 641 of them kinds that declare no property) is left alone by a drop, and a package whose subobject
block was rewritten has been read back, not booted -- the disc is the runtime stream's instrument.


## U56. The 112 operator declarations were the last payloads a whole-package writer copied — answered: they are written (measured 2026-12-15)

**Question.** `docs/COMPILE.md`'s stage 6 writes every `Function` payload from the emitter or from the native
relay rule except **112 operator declarations**, whose six-value front's sixth value names the operator **symbol**
(`==`) and not the export's composed record name (`EqualEqual_IntInt`); those were copied verbatim, so "a whole
package is regenerated" was 12,360 of 12,472 payloads.

**Measured.** `tools/uscript-dis.py`'s `place_payload()` already places all 112 (it accepts the symbol front when
the `Operator`/`PreOperator` flags are set) and `relay_body()` reproduces **110** of them -- the `native` operator
rows of `Core.Object` (104) and `Engine` (6). The other **2** are scripted bodies `Engine.MaplistRecord` declares
as `static final operator(24) bool ==` over `GameInfo.KeyValuePair` and over `MapItem` -- 23 and 89 bytes; the
emitter now reads operator declarations too (`functions_of()` composes the record name through
`native-operators.py`'s `compose()` and steps over the priority group `(24)`) and compiles both byte-identically.
The writer accepts the placed symbol-front shape: `relays` 673 -> **783**, `emitted` 11,687 -> **11,689** (a new
`operator_bodies` column counts the 2), `carried` 112 -> **0**, and all 18 packages remain the shipped bytes
(`inventory/package_emit.csv`, `make package-emit`). Their class-text pair is placed by the same rule through
`tools/header-run.py`'s operator shape (U46), so `pairs_exact` moves 12,360 -> **12,472 of 12,472**.
`tools/package-carried.py`'s join splits the census's `operator` status into relays and the 2 scripted bodies:
783 + 2 + 0 = 673 scriptless + 112 operator.

**What it does not settle.** Nothing here is booted: the 18 packages are the shipped bytes, so the change is
that no payload is copied rather than a behavioural diff; a disc built from a regenerated `System/` remains the
runtime stream's instrument.

## U57. A class's default subobjects were rendered, not compiled — answered: all 1,697 blocks compile from the same text

**Question.** `tools/uscript-defaults.py` compiled a class's `defaultproperties` stream on **1,981 of 1,981** blocks
and `docs/COMPILE.md` called the defaults writer closed, but the tree also renders **1,697 `Begin Object` blocks**
for a class's default subobjects (each a separate export whose payload is its own property block), and nothing
compiled them: `--default-edit` named a subobject's line and was refused `edit-property-absent`. The `U55` census
already showed the payloads exist; what was missing was the text-to-stream rule and the splice.

**Measured (2026-12-15).** `tools/uscript-defaults.py` now parses the class's `defaultproperties` into its
class-level lines and a `(subobject name, lines)` list (`text_blocks`), pairs each block with the export whose
`outer` is the class (`pkg.name(e["name"]) == Name`, `e["outer"] == class_index + 1`), and compiles it with the
subobject's own class as the declaration closure and its own export as the delegate subject. Over the 18 packages
all **1,697 of 1,697 compile byte-identically**, 0 differing, 0 refused, 0 missing (`inventory/defaults_write.csv`
gains `subobjects,sub_exact,sub_differ,sub_refused,sub_missing,...`; the generated block in `docs/COMPILE.md`
renders the totals). Four rendering gaps had to close, and each is a measured fix rather than a rule change:

* **180 one-tag whole-payload blocks were rendered empty.** `defaults-emit.block_for_export` used the
  two-property candidate floor, which withholds a payload that is one declared tag from byte 0 to the end --
  the shape `uscript-package.subobject_block` already vouches for (`U55`). `block_for_export` now accepts the
  whole-payload one-tag rule (start 0, terminator on the last byte, every tag declared and uncontradicted), and
  the renderer's subobject properties move 17,089 -> **17,269** (17,269 rendered).
* **8 `BeamEndPoints` arrays were unrendered.** Each element is a `ParticleBeamEndPoint` whose `offset` is a
  `RangeVector` of three `Range`s -- two nested tagged structs -- and both renderer depth guards stopped at
  3/4; raising them to 8 renders all eight arrays without moving any class-level count.
* **Fixed-array scalar lines dropped their element index.** `render_subobject` wrote `KInertiaTensor=3.0` three
  times instead of `KInertiaTensor=3.0`, `(3)=5.0`, `(5)=5.0`; `render_class` already printed `array_index`, the
  subobject path did not. The compiler writes the three tags (`KarmaParamsRBFull`) byte-identically.
* **Dotted struct-member enum types were not resolved.** `declared_id` looked up `actor.emsgtone` whole where the
  enum table keys `EMsgTone`, refusing 298 `VoiceDesc`-carrying blocks `member-type-actor.emsgtone`; the lookup now
  uses the tail after the last dot and all 298 compile.

**The delegate owner is a rule the text carries.** The 194 delegate values in subobject blocks split 155 binding
the subobject's own export and 39 binding the container class; checking `inventory/function_flags.csv` + the
class's `super` chain for the handler shows the 39 are exactly the blocks whose subobject class closure does not
declare the handler (`delegate_owner`). Object references inside a subobject block resolve duplicates against the
**container class** (`View.ref_outer`; `QuestionPage.cPanel.MyComponents` -> `cYesButton`), which is a different
context from the delegate's subject.

**Splicing and the change loop.** `--write-dir` writes `subobjects.csv`
(`package,class,subobject,start,length,shipped_length,stream,sha256`), and `--defaults-dir` splices each stream at
its block start and resizes the subobject export's payload when its length changes. On the shipped tree
`StargateMenus` (93 class + 176 subobject streams) rebuilds byte-identical. `--default-edit
PACKAGE/CLASS.SUBOBJECT.PROPERTY=VALUE` now edits one: `StargateMenus/InGameMenu.cExitBN.Caption="Return to Main
Menu X"` compiles the block 114 -> **116** bytes, moves `StargateMenus.u` 285,884 -> **285,886**, and leaves one
payload differing (that subobject export; `inventory/package_defaults_edit.csv` has the row). The model is
`uscript-defaults.py --check` drives a one-tag block, the dotted enum member type, the delegate self/container
choice and the `ref_outer` duplicate.

**What it does not settle.** Nothing boots: the edited subobject package is input to the runtime stream's disc.
The 769 exports `U55` counts as unread are not `Begin Object` blocks in the tree (641 are kinds whose class closure
declares no property) and are outside this count; 148 of the 1,697 blocks are empty (a lone `\x00` terminator),
which compiles to that byte and is counted in the 1,697.


## U58. A default the class's block does not spell had no line to edit — answered: the edit adds the line (measured 2026-12-15)

**Question.** The rendered `defaultproperties` block is the shipped tag stream, so a class that inherits a property
and never overrode it has no line for it: `--default-edit` refused that edit `edit-property-absent` and the change
loop could only rewrite a value the block already carried, and a class whose block is empty could not gain one.

**Measured (2026-12-15).** `tools/uscript-defaults.py`'s `apply_edit` appends `Name=value` at the end of the
block's line list when the block does not spell the property at all; `compile_text` writes the tags in line order,
so the new tag lands last. The shipped blocks follow the class's own declaration order: of the **465** blocks
carrying two or more tags for properties the class itself declares, 389 resolve every tag name to a `var` line of
the class's text and **387** are in that declaration order (`Engine.xWeatherEffect` and `Engine.ColorModifier`
differ). Two refusals stay: a property the block carries only as an indexed element is still `edit-property-absent`
(and `compile_text`'s synthetic case holds it), and a name the class closure does not declare is refused
`undeclared` by the compiler, so `--default-edit IpDrv/MasterServerUplink.NoSuchProp=1` still fails
`defaults-streams` (`refused undeclared`).

`StargateMenus/SaveGamePanel.bIsSave=True` -- a declared `UBoolProperty` the class's block does not spell --
compiles the stream 28 -> **32** bytes and moves `StargateMenus.u` 285,884 -> **285,888** (sha
`14e2ab7e84264ebc` when the tag was appended last; `77beb3c96fc66946` at its declaration rank, below), one
payload differs, the block reads back as the compiled stream at the payload end
(`inventory/package_defaults_edit.csv`, a fifth row; `make package-defaults-edit`). Through
`tools/build.sh --target hybrid --emit --default-edit 'StargateMenus/SaveGamePanel.bIsSave=True'` every stage is
PASS with **17 identical + 1 expected edit** and the same sha (`docs/COMPILE.md`); `uscript-defaults.py --check`
drives the append on an empty block, the appended tag compiled last, the indexed refusal and the `undeclared`
refusal with no dump.

**What it does not settle.** Nothing boots: the edited package is the disc experiment's input. The tag was
appended last here, not placed in the class's declaration order, because the text the compiler is handed is the
block's line list and a hand-added `defaultproperties` line goes at the end -- superseded by the update below.

**Updated (2026-12-15, later): the added line is placed at its declaration rank, an indexed element is editable,
and a class with no block gains one.** Three shapes remained, and each has its own refusal in the code above:

* **Declaration order.** `apply_edit` now inserts an added line where the class chain declares the property
  (`declaration_order` over the tree `var` lines with the emitter's own `VAR_DECL_MOD`, derived-first).
  `uscript-defaults.py SYSTEM --tree TREE --order-stats` scores the rule against the shipped blocks: of 1,986
  located blocks, 317 are one-tag, 188 repeat a property name and 881 carry a tag name that resolves to no `var`
  line; of the **600** whose every tag resolves, **591 ascend** the derived-first order and 9 do not. The
  `SaveGamePanel.bIsSave` row still moves the stream 28 -> 32 bytes, now with the new `Bool` tag **second** (after
  the class's own `SavedGames`, ahead of the inherited `bTabStop`/`StyleName`): sha `77beb3c96fc66946`, file
  285,884 -> 285,888.
* **Indexed element.** `--default-edit PACKAGE/CLASS[.SUBOBJECT].PROPERTY(INDEX)=VALUE` rewrites one element line
  (`Months(3)=April`); a block with no such index is refused `edit-index-absent` and a plain `PROPERTY` edit of an
  indexed-only line stays `edit-property-absent`. `StargateVehicles/AlkeshBomber.KParams0.KInertiaTensor(3)=5.5`
  compiles the subobject block 66 -> 66 bytes, file 498,874 unchanged (sha `d38a7a9ae6417d13`), one payload differs.
* **A class with no block.** 333 classes meet no `block_of` block at all (196 `no-declared-name`, 137 `no-block`).
  An edit on one compiles the block from its tree text (usually empty) and the manifest names `start` at the
  payload's end with `shipped_length` 0, so `uscript-package.py --defaults-dir` appends it: `UWindow/UWindowList.
  CompareCount=3` writes an 8-byte stream (`73 11 22 03 00 00 00 00`), file 652,275 -> 652,283 (sha
  `974726ea4a1a59fe`), and `block_of` locates the block again on the written package. `Core.Locale` is not a
  limit but an empty class in this build: its 17 `var` declarations and its `defaultproperties` block sit inside
  the class text's `/* ... */` block (`inventory/class_text_comments.csv`: `body-in-comment`, `live_vars` 0,
  `comment_vars` 17, `comment_defaults` 1; all 53 body-in-comment classes read live_vars 0 / record_properties 0
  against 214 of 227 live-body classes), so `Months(3)` has no property to name and `undeclared` is correct.

`inventory/package_defaults_edit.csv` carries all **seven** rows (the fifth's sha moved to
`77beb3c96fc66946`), `docs/COMPILE.md` has the section and table, and `uscript-defaults.py --check` holds the
append, the rank insertion, the indexed rewrite and all three refusals with no dump. Nothing boots; the edited
packages are the disc experiment's input.

**Updated (2026-12-15, later): the declaration-order scan reads class-level `var` lines only, and the change
loop's four edits compose.** The rank rule an added line is placed by had been scored 591 of 600 by a scan that
counted three things it should not: a repeated name took its **last** rank (`name.lower() not in order` against a
mixed-case list appended duplicates, and the rank dict kept the last index -- `Engine.Canvas`'s `Z` at 11 and
78); the type pattern missed every template (`Class<FractalTexture>`, `array<string>`, 438 var lines); and a
`var` inside a `struct` or function body is a field or local, not a class property (`GameInfo.uc`'s struct
`MaxPlayers` at line 59 outranked the class's own at 158). `class_var_names` now blanks comments and string
literals in place and takes depth-0 lines with a template-aware pattern (`VAR_DECL`), and `declaration_order`
dedupes lowercased: of 1,986 located blocks, **1,185 scored, 1,185 ascending, 0 out of order** (296 unresolved,
317 one-tag, 188 repeating a name) -- 591 -> 599 with the dedupe, 600 -> 1,148 scored with templates, 1,185 with
the depth filter. `insert_by_declaration` keeps the first occurrence, `make package-defaults-edit` reproduces
all seven rows byte-identically (the `SaveGamePanel.bIsSave` tag still second, `77beb3c96fc66946`), and
`uscript-defaults.py --check` drives the scan and a duplicated order name with no dump. Beside it, a run naming
`--edit`, `--drop`, `--add` and `--default-edit` at once failed stage 6 `1808 records read back, 1806 survived
the drop`: `verify_identity` did not count the records an `--add` appends. With `added` (`st["add_rows"]`) the
combined `tools/build.sh --target hybrid --emit` run passes every stage, manifest **17 identical + 1 expected
edit**, `StargateMenus.u` 285,884 -> 285,137 bytes (sha `a5a514927f69363b`), a repeat build the same sha256;
`identity_mismatch` is the synthetic check. `docs/COMPILE.md` carries both sections. Nothing boots.

## U59. A State payload's own class-text pair was never refreshed — answered: the text names it, 553 of 553

**Observed.** A `State` export's payload carries `(0, Line, TextPos, ScriptStorageSize)` after its six-value front,
the same header a `Function` has, and U46's pair work (`--refresh-pairs`, `--shift`, the change loop) covered
`Function` exports only: prepending `// p\n` to `AmbientCreatures.TransientAmbientPawn` moved 17 `Function` pairs
and left both `State` payloads byte-identical (Dying 184/3620, Wandering 148/2881 unchanged), so an edit that moves
a state's declaration would leave its record naming the old position.

**The rule.** The pair names the position where the state's own label code begins: the first label or statement
after the declarations at the state's own scope (a `function`/`event`/`ignores`/`var` declaration is skipped with
its body), or the state's closing brace when it declares nothing at its own scope. The text is the compiler's
(`header-run.compiler_text`: comments and inactive `#ifdef` arms blanked in place) and a state header may carry
`extends Parent` before its brace (`auto State Swimming extends Wandering`). Measured over the 18 packages:
**553 of 553** payloads derive their shipped `(line, character)` from the class text this way
(`header-run.state_derive`, `--check`'s synthetic cases: labelled code, a statement first, no own code, a
brace-less body, an inactive `#ifdefPS2` arm and `extends`). The split joins U19's census to the unit: **166**
name the first token of the state's own code — the same 166 payloads `inventory/state_code.csv` walks a code
region for — and **387** the state's closing brace (the 387 whose `LabelTableOffset` is `0xffff`); one is
brace-less (`BotEnemy.FindAir`).

**What the writer does now.** `tools/uscript-package.py` refreshes a State payload's pair in `--refresh-pairs`,
`--text-dir`, `--shift`, `--drop` and `--add` beside the `Function` pairs: the shipped tree is 18 of 18 packages
byte-identical with `inventory/package_emit.csv` reading `state_pairs_exact` 553, `differ` 0, `absent` 0; the
`--shift` moves both states of `TransientAmbientPawn` by exactly the inserted text (Dying 184/3620 -> 185/3625,
Wandering 148/2881 -> 149/2886; "moved by exactly the text's length 2, otherwise 0") and leaves the package's nine
other states unmoved. The state's own code was carried at that point (the payload's size dword stayed the shipped
one); **the next step is closed in U60: the emitter compiles all 553 State scripts to the shipped bytes and the
writer splices them** (`docs/COMPILE.md`). Nothing boots.

## U60. A State export's own code block was not compiled — answered: the emitter compiles 553 of 553 scripts to the shipped bytes (measured 2026-12-16)

**Observed.** A `State` export carries a second code region of its own beside its `Function` children: the statements
at state scope under its labels (`Dead:` / `Sleep(5);`), plus its own `(0, Line, TextPos, ScriptStorageSize)` header,
a `LabelTable` and the 22-byte `UState` record. `tools/uscript-emit.py` walked `Function` exports only, so the change
loop's `--edit` of `Sleep(5);` -> `Sleep(6);` in `AmbientCreatures.TransientAmbientPawn`'s `Dying` state built with
every stage PASS and only the `ScriptText` payload differing — the `State` payload stayed byte-identical. The writer
then refused any such edit by name (`uncompiled_edit_problem`).

**The rules the corpus pins, measured on all 553 State scripts.** A label occupies a position in the code and writes
no bytes; `Goto('Label')` is `0d 21 <name index>`; an explicit `Stop;` is `08`, and the compiler appends its own
`Stop` even after one (three corpus states end `08 08`). It pads the code with `0x0b` `Nothing` bytes until the **widened** script length (code + label
table) is a multiple of four; the `LabelTable` (`0c`) then holds one entry per label in **reverse declaration order**
— a compact name index and a 4-byte widened code offset — and ends on the None name with offset `0xffff`. The record's
`LabelTableOffset` is the widened position of the table's first entry (`0xffff` when the state has no labels), and
the header's `ScriptStorageSize` is the widened script length including the `0x47` marker. A state with no labels
carries no table (`08 47`). A call may omit trailing arguments, required or optional, and writes nothing for them:
`BotEnemy.Mellee`'s state code calls `PickDestination()` over `function PickDestination(bool bNoCharge)` and ships
`1b 32 16`, the rule that had refused 22 State scripts. The 553 scripts split **166** with label code and **387**
bare `08 47`.

**What the tools do now.** `tools/uscript-emit.py` extracts each state's own tokens from the class text
(`state_code_of`, skipping `ignores`, `var`, and `function`/`event` declarations with their modifiers) and compiles
them with `emit_state_code`, writing `state_code_emit.csv` beside `uscript_emit.csv`: **553 identical, 0 differ,
0 refused** (`inventory/state_code_emit.csv`, written by `make l1-ready`). `tools/uscript-package.py` reads that
artifact (`emit_state_codes`) and splices each script into its `State` payload — header size dword, script, and the
record's `LabelTableOffset` — beside the class-text pair, so the shipped tree is **18 of 18 packages byte-identical**;
under a `--drop` it shifts state-script object references with the same rule as function bodies. The change loop gate
no longer refuses a state code-block edit when the State-code artifact is present (`state_ok`), while function
headers are still refused by name (`var`/`struct`/`enum` edits compile in the later sections). Measured through `tools/build.sh --target hybrid --emit`:
`AmbientCreatures/TransientAmbientPawn` `Dying` `Sleep(5);` -> `Sleep(6);` passes every stage with
`AmbientCreatures.u` 73,342 -> 73,342 bytes, one `State` payload differing at the literal (`1e 0000a040` ->
`1e 0000c040`) and `ScriptText` with it. `uscript-emit.py --check` drives the synthetic label/table/padding case and
its artifact check; `docs/COMPILE.md`, `docs/REBUILD.md` and `docs/L1_READINESS.md` carry the numbers.

**What is still open.** Nothing boots this edited package — it is the disc experiment's input (`docs/UNKNOWNS.md`
U54's whole-package boot question); and a `Goto` to a label a state does not declare is refused rather than
compiled. No game data is written here.

## U61. A class-level `var` declaration's record fields were not a rule — answered: the modifiers, the category and the editable bit agree on 11,416 of 11,416

The change loop refused every edit to a `var` line because the writer had no rule for the property record it
belongs to. `tools/uscript-vars.py` (`make class-var-records`, `inventory/class_var_records.csv`, `--check` in
`make ci`) parses the class text's depth-0 `var` declarations (active `#ifdef` arms only, comments and strings
blanked) and matches them to the class's property records: **11,416 of 11,496** matched over the 18 packages —
the text's 11,416 parsed declarations all parse (0 problems). The residue is named, not a gap: **80**
`DelegateProperty` records the text declares no `var` for are the compiler's own holders, one per `delegate`
declaration (`delegate OnThing();` or `delegate bool OnClick(GUIComponent Sender);` makes
`__<Name>__Delegate`); the **34** `pointer` declarations carry `PointerProperty` records of their own and
match too (the census's record filter, `PROPERTY_KINDS`, did not list that kind — corrected 2026-12-16: the
earlier reading of 11,382 of 11,462 called them recordless, and the same flag/category rule holds on all
34). Three declaration shapes the line scan used to skip are read:
**56** inline `enum`s and **2** inline `struct`s spelled in a brace block (`var(Display) enum ERenderStyle {
STY_None, ... } Style;` — the statement ends at its `;` outside the braces; a `var` inside the struct is at
depth 1 and skipped) and **7** declarations whose keyword is `Var`.

The fields are a rule:

* `PropertyFlags` carries the OR of the declaration's modifier bits (`MOD_BITS`: `config` `0x4000`,
  `globalconfig` `0x44000`, `const` `0x2`, `localized` `0x8000`, `transient` `0x2000`, `native` `0x1000`,
  `editconst` `0x20000`, `editconstarray` `0x40`, `noexport` `0x800000`, `cache` `0x1000000`,
  `deprecated` `0x20000000`, `travel` `0x10000`, `export` `0x8`, `editinline` `0x04000000`,
  `editinlinenotify` `0x44000000` (implies `editinline`; `GUIMultiComponent.Controls` `0x44400001`),
  `editinlineuse` `0x14000000`, `input` `0x4`, `automated` `0xc0000000`, `edfindable` `0x8000000`;
  `private`/`protected`/`public` none) — **0 of 11,416** records miss a bit their declaration spells;
* the editable bit `0x1` is set exactly when the record carries a Category, and the Category index is the
  class's own name for `var()` or `automated`, the spelled name for `var(X)`, `0` for a bare `var` —
  **0 disagreements**;
* the residual bits (`residual_bits`) are the type's word and the class's `replication` block: `0x20` for a
  property a `reliable`/`unreliable if` entry names, `0x80000` for one in the `persistent` statement, and the
  `editinline` bit `automated` implies.

`tools/uscript-package.py` imports the same parser and rule table so an `--edit` may change a class-level
`var`'s modifiers or `var(X)` category — a capital-`Var` declaration or one with an inline `enum`/`struct`
included — and the writer rewrites the record (flags word, category index re-encoded and name appended if
absent; type-reference bytes and replication bits carried): dropping `localized` from
`StargateMenus/SGPageBase.TitleString` writes flags `0x408000` -> `0x400000`, file 285,884 -> **285,874**;
adding `var(Display)` writes flags `0x408001`, category index 680, payload 13 -> 14 bytes, file **285,894**;
dropping `editinlinenotify` from `GUI/GUIMultiComponent.Controls` writes `0x44400001` -> `0x00400001`, file
658,290 -> **658,273**; `Engine/Trigger`'s inline-enum `var() enum ETriggerType { ... } TriggerType;` ->
`var(Collision) ...` writes the category index 4 -> 12, file 3,090,635 -> **3,090,644** (each **17 identical +
1 expected edit**, `docs/COMPILE.md`). Adding/removing a `var`, changing its type or dimension, a modifier the
table does not fit, and an edit to an inline `struct`'s name or members (that block is a `Struct` export
of its own) are refused by name. **Updated 2026-12-16:** an enum declaration's member list — top-level or
inline on a `var` — now compiles into its `Enum` export payload (**222 of 222** scored, `U62`), and a `struct`
declaration's modifier words and member fields compile into its `Struct` export and its members' records
(`U63`). **Updated later (2026-12-16):** the kind rule strips the `enum`/`struct` type keyword and reads
`pointer` (**11,415 of 11,416** class-level records, the exception `Engine.LevelInfo.EventCache`, which the
writer refuses); a **primitive** type change compiles for a class `var` and a struct member
(`U70`'s "a `var`'s type change stays an `--edit` refusal" is superseded for the six primitive types); and a
`var` statement declaring several names drops one declarator (the other names kept). **What remains open:** an enum or struct **name** compiles as a rename
(`U62`/`U63`, updated 2026-12-16), a struct's member set now compiles (updated 2026-12-16, the section
below), and nothing boots the edited package. **Updated 2026-12-16 (type names):**
a **named reference type change** (object, class, struct, enum) and an `array<X>` element type change now
compile for a class `var` and a struct member (`docs/COMPILE.md`: `UWindowRootWindow.FocusedWindow` object,
`TcpLink.AcceptClass` class, `TcpLink.RemoteAddr` struct, `QueryData.QueryType` enum, `TcpLink.SendFIFO`
`array<byte>` -> `array<int>`); **updated later 2026-12-16:** every scalar type change (primitive, named,
pointer) and a scalar <-> `array<>` change compile for a class `var` and a struct member, while a delegate
type change stays refused. **Updated 2026-12-16 (later):** a struct's member set (add or remove a member of a
named or inline `struct` by `--edit`) compiles -- a member record appended and linked at its declaration
position, or cut through the middle-drop renumber (`docs/COMPILE.md`, `IpDrv.u` 83,120 -> 83,190 for an added
`int` member and -> 83,069 for a removed `string` member); a member that declares an inline `enum` is
built with its `Enum` export and one that declares an inline `struct` since 2026-12-17 (`docs/COMPILE.md`).

**Updated 2026-12-17:** a delegate declaration's type change compiles (its `DelegateProperty` record resolves the delegate's `Function` export through the owning class chain, `delegate_function_ref`; `docs/COMPILE.md`).

## U62. A class text's `enum` declaration was refused — answered: it compiles to its `Enum` export payload, 222 of 222 (measured 2026-12-16)

**Observed.** `tools/uscript-package.py`'s change loop compiled function bodies, a `State` payload's own
code and a `var` line's property record, but every enum block was text carried from the shipped package and
an edit to one was refused by name; 222 `Enum` exports in the 18 packages carry a payload no rule had scored.

**The rule (measured).** `tools/uscript-enums.py` (`make enum-exports`, `inventory/enum_exports.csv`,
`--check` in `make ci`) parses each class text's enum declarations (`parse_enum_decls`, compiler arms only,
comments and strings blanked in place) and matches them to the `Enum` export their owning class carries
(walking the export's Outer chain to the nearest `Class` — two enums are owned by an inline `Struct`):
**222 of 222** match, including 56 inline `var enum`s and a capital `Enum` (`TeamScriptedSequence`'s
`ETeamGoalType`). The payload is `[0][0][Next][count]` then `count` compact **name** indices in declaration
order (`Next` the member-chain link; four values then entries). **A name's case is the name table's**:
`PlayType` spells `PLAY3D` and ships `Play3D`, `AlkeshSubPart` spells `ALKESH_Cockpit` and ships
`Alkesh_cockpit` (220 exact, 2 case-folded).

**The writer.** `tools/uscript-package.py` imports the parser (`apply_enum_edits`, `enum_edit_problem`): an
`--edit` to an existing enum's member list rewrites that `Enum` export payload — `Next` carried, count
recomputed, existing names resolved case-insensitively, a new entry's spelling appended with `NAME_FLAGS`,
the export resized — and `rebuild_package` now moves the header's `name_count` (0x0c) whenever a name was
appended even with no table edit. Measured through `tools/build.sh --target hybrid --emit --edit`:
`IpDrv/TcpLink`'s `var enum ELinkState` gaining `STATE_EnumProbe` passes every stage in 30 s,
`IpDrv.u` 83,120 -> **83,202** bytes, `ELinkState` export 244 payload 22 -> 24 bytes (`[0][0][0][10]` + index
445), names 445 -> **446**, manifest **17 identical + 1 expected edit**, `inventory/enum_exports.csv`
agreeing on the written package; `--keep-size` refuses on the class text's growth (3,603 -> 3,660 bytes).
Adding an enum declaration and a struct's member set were refused then (both compile later in this entry and in U63; `--drop PACKAGE/CLASS.enum:NAME` removes one -- the paragraph below). **What remains
open:** a struct's member set (a record-set edit), and nothing boots the edited package — the disc
experiment belongs to the runtime stream. **Updated 2026-12-16:** a struct's modifier words, existing
member records and `extends` base compile (`U63`, `docs/COMPILE.md`). **Updated 2026-12-16: a declaration's
name is a rename.** `enum_renames`/`struct_renames` pair the declaration lists positionally, the record's
`name` moves (with the struct's front `FriendlyName` and its members' `var()` Categories), a `var` type line
that follows the rename is admitted, and a leaving name at the table tail is popped when unreferenced.
Measured: `IpDrv/InternetLink` `ELineMode` -> `ELineModeX` (83,120 -> 83,138 bytes) and
`IpDrv/MasterServerUplink` `MD5UpdateData` -> `MD5UpdateDataX` (83,120 -> 83,143) each build every stage
PASS and rename back to the shipped `IpDrv.u` byte for byte; the census reads the new names `agree`.

**Updated 2026-12-16: a standalone `enum` declaration drops.** `--drop PACKAGE/CLASS.enum:NAME` cuts the `enum NAME { ... };` block from the class text (`drop_enum_declaration`; an inline `enum` on a `var` line is that record's, refused here) and takes its `Enum` export -- a member of the class chain, outer the `Class` export like the inline ones -- into the cascade, relinking and renumbering like a `var` drop; a record that still names the export keeps it, refused by name, and `enum_edit_problem(old, new, allowed=...)` admits the removal through `enum_spec` (`enum:` beside `var:`/`delegate:`). `enum_spans` now ends on the block's `;` so the gate's outside-a-body comparison sees no leftover token. Measured through `tools/build.sh --target hybrid --emit --drop IpDrv/MasterServerUplink.enum:EServerToMaster`: export 430 cut, `IpDrv.u` 83,120 -> **82,932**, exports 534 -> **533**, text 4,301 -> **4,146** characters, 166 export fields / 93 payload fronts renumbered with 0 body operands moved, 77 pairs exact / 0 differ, every stage PASS, manifest 17 identical + 1 expected edit; nothing boots. **Updated 2026-12-16: a standalone `enum` declaration is added back.** `--add
PACKAGE/CLASS.enum:NAME=FILE` inserts the `enum NAME { ... };` block into the class text (`--tree-add`), appends
the class's `Enum` export and its `[0][0][Next][count][entry indices]` payload (entries looked up case-insensitively
or appended with `NAME_FLAGS`), and links it at its declaration position among the class's enums; `--roundtrip`
closes byte for byte on `IpDrv/MasterServerUplink.enum:EServerToMaster`, `EMasterToServer` and `EHeartbeatType`,
and `tools/build.sh --target hybrid --emit --add ...enum:EProbe` gives `IpDrv.u` 83,120 -> **83,211** bytes, exports
534 -> **535**, names 445 -> **448**, every stage PASS and 17 identical + 1 expected edit; nothing boots.
**Still open:** a middle removal from the name table (a struct's member set compiles since 2026-12-16, U63; **updated 2026-12-17:** a nested inline `struct` member written on one line compiles too -- `parse_class_vars` matches a depth-0 `var` on any line, the census reproduces 11,416 of 11,416 rows byte for byte, and `--edit IpDrv/MasterServerClient` with `var() struct ProbeOne { var int A; var() struct ProbeNest { var int C; } Deep; } ProbeField;` on one line gives `IpDrv.u` 83,120 -> 83,483, exports 534 -> 540; every stage PASS, 17 identical + 1 expected edit, `docs/COMPILE.md`).

**Updated 2026-12-17:** the tail of the name table an `--edit` removal releases is popped when the name is a token the edit removed and nothing names it (`pop_names_removed`), so an add-then-remove round trip is byte-identical (`IpDrv.u` 83,120 -> 83,186 -> 83,120, sha `669c831b...`); a **middle** entry still stays refused, because it would renumber every later name index. A class rename compiles (U77).

## U63. A class text's `struct` declaration was refused — answered: 178 of 178 exports and 854 of 854 member records agree (measured 2026-12-16)

**Observed.** The change loop compiled function bodies, a `State` payload's own code, a class `var`'s record
and an `enum`'s members, and carried every `struct` block from the shipped package: a `Struct` export's
payload and its members' property records were written by nothing.

**The rule (measured).** `tools/uscript-structs.py` (`make struct-exports`, `inventory/struct_exports.csv`,
`--check` in `make ci`) parses the class text's struct declarations (top-level or inline on a `var`, the
modifier words before the name, an `extends` base, each member through `uscript-vars.parse_class_vars`) and
scores all **178** `Struct` exports: the payload is a six-value front
`[0][Super][Next][0][Children][FriendlyName]` then a 16-byte tail — a little-endian `StructFlags` dword and 12
zero bytes — and `StructFlags` is the declaration's modifier bits (`native` 0x1, `export` 0x2, `init` 0x8),
**178 of 178** agreeing (`()` 124, `native` 37, `native export` 9, `native init` 8). A struct's members are
property records whose outer is the `Struct` export: **854 declared members, 854 records**, name sets equal on
178 of 178, record kind = `property_kind()` on 854 of 854, and the class `var` field rule holds (0 missing
modifier bits, 0 editable-bit disagreements, 363 of 363 Categories agreeing — the Category for `var()` is the
**struct's own name**). A `var pointer` member is a `PointerProperty` record: the kind `PROPERTY_KINDS` omits,
which is also why U61's class-level census reported the 34 class `pointer` vars as recordless — corrected
there now (11,416 of 11,496).

**The writer.** `tools/uscript-package.py` (`struct_edit_problem`, `apply_struct_edits`) compiles an `--edit`
to a struct's modifier words into the `StructFlags` dword and to an existing member's modifiers/category into
that member's record; a struct's or a member's set, a member's type or dimension, the `extends` base and
an unfitted modifier word are refused by name (a struct's **name** compiles as a rename, below). Measured through `tools/build.sh --target hybrid --emit --edit
StargateGame/StargateVehicle=…`: `struct native export DriverWeaponStruct` -> `struct native`, `WeaponBone`
gaining `editconst`, `WeaponClass` `var(Display)` — every stage PASS, `StructFlags` 3 -> 1, member flags
0x80001 -> 0xa0001, Category index 482 -> 287, `StargateGame.u` 3,031,678 -> **3,031,688**, manifest **17
identical + 1 expected edit**, and the census over the written package reads **178 of 178**. **Updated
2026-12-16:** a struct's `extends` base now compiles into its `Super` (record `super` and payload front slot
1, resolved by name to one `Struct` export or import): `Core/Object`'s `Plane extends Vector` -> `extends Box`
builds every stage PASS, `Core.u` 79,165 -> 79,164, `Plane` `super` 71 beside `Box` 0, and an unknown base is
refused by name (`docs/COMPILE.md`). **What remains open:** a struct's member set is still refused (a record-set edit,
`--add`/`--drop`'s job), and nothing boots the edited package — the disc experiment belongs to the runtime
stream. **Updated 2026-12-16: a struct's name compiles as a rename.** `struct_renames` pairs the declaration
list positionally, `apply_struct_edits` moves the record's `name` and the payload front's slot 5
(`FriendlyName`) to the new name index and re-encodes every member record whose `var()` Category names the
struct, and a `var`/member type line that follows the rename is admitted (`uscript-vars.type_renamed`).
Measured: `IpDrv/MasterServerUplink` `MD5UpdateData` -> `MD5UpdateDataX` builds every stage PASS, `IpDrv.u`
83,120 -> 83,143 bytes, census agrees with 3 categories, and renaming back restores the shipped sha.
**Updated 2026-12-17: a struct member's own inline `enum` is exported with the member.** `apply_struct_edits`
appends the `Enum` export (outer the `Struct` export, linked in the struct's `Children` chain as predecessor ->
enum -> member) before the member's `ByteProperty` and moves it into the cut cascade on removal; the gate admits
the inline-enum add/remove and still refuses an inline-`struct` member. Measured: adding `var() enum EProbeMode
{ PM_A, PM_B } ProbeMode;` to `IpDrv/MasterServerClient`'s `QueryData` gives `IpDrv.u` 83,120 -> **83,281**,
exports 534 -> 536, names 445 -> 449, chain `Key -> Value -> QueryType -> EProbeMode -> ProbeMode -> 0`;
removing `Core/Object`'s `Scale.SheerAxis` (with inline `ESheerAxis`) gives `Core.u` 79,165 -> **78,957**,
exports 906 -> 904, chain `Scale -> SheerRate -> 0`. Both every stage PASS, 17 identical + 1 expected edit,
nothing boots (`docs/COMPILE.md`). **Updated 2026-12-17: a standalone `struct` declaration drops and adds with its member records.** `--drop
PACKAGE/CLASS.struct:NAME` cuts the declaration, removes the `Struct` export and its outer cascade (member
records, an `array` `Inner`), relinks and renumbers, and refuses a struct another record still names; `--add
PACKAGE/CLASS.struct:NAME=FILE` writes it through `add_struct_export`. `--roundtrip` closes byte for byte on
`Core/Object`'s `BoundingVolume` (`extends Box`, 79,165 -> 79,029 -> 79,165) and `ObjectArray` (`array<object>`,
79,165 -> 79,009 -> 79,165); `InterpCurve` refuses on three `StructProperty` type references; the `--add
Core/Object.struct:ProbeStruct=FILE` build is 79,165 -> **79,342** (exports 906 -> 909). The gate admits the set
change only when `struct:NAME` names it, and `struct_spans` includes the trailing `;`. Still refused: a struct
named by another record; an inline-`struct` member compiles since 2026-12-17 (update below). Nothing boots
(`docs/COMPILE.md`).

**Updated 2026-12-17:** a member that declares an inline `struct` compiles too -- `apply_struct_edits` writes
the inner `Struct` export and its member records on add and cuts them with the member on removal
(`IpDrv/MasterServerClient` `QueryData` gains `ProbeField`, `IpDrv.u` 83,120 -> 83,370, exports 534 -> 538,
chain `QueryType -> ProbeInner -> ProbeField`; removal from the written package restores 534 exports, 83,162
bytes with the appended names left). A struct named by another record is still refused. **Updated later
2026-12-17:** a member of that inner struct that is itself an `array<>` is exported with its `Inner` record
(`IpDrv/MasterServerClient` `QueryData` with `ProbeInner { var int A; var array<int> B; }`: `IpDrv.u` 83,120
-> 83,402, exports 534 -> 538, export 538 `B` `IntProperty` outer 537, `docs/COMPILE.md`); **Updated later 2026-12-17:** a member of the inner struct that is itself a nested inline `struct` or a
`delegate<X>` compiles with the member (`_inline_struct_specs` recurses; `IpDrv/MasterServerClient` `QueryData`
with `ProbeInner { var int A; var() struct ProbeDeep { var int C; } Deep; var delegate<OnQueryFinished> Cb; }`:
`IpDrv.u` 83,120 -> 83,584, exports 534 -> 541; `docs/COMPILE.md`).

**Updated 2026-12-17:** the add-then-remove round trip is now byte-identical: the three names the inline struct appended pop off the table's tail (`pop_names_removed`) and the carried scriptless `Function` pairs move with the text, giving `IpDrv.u` 83,120 byte for byte (U77, `docs/COMPILE.md`).

## U64. A class's `defaultproperties` block could not be edited through `--edit` — answered: the block compiles from the source file (measured 2026-12-16)

**Observed.** `tools/build.sh --edit PACKAGE/CLASS=FILE` replaced a class's source before stage 4 merged the
rendered `defaultproperties` block over it, and stage 6 wrote the unmerged text into `ScriptText`; a FILE that
carried a block was therefore wrong in both halves (the merge dropped its values and the block landed in the
`ScriptText` payload, `IpDrv.u` 83,120 -> 83,261 bytes in the first try). The pipeline refused such a file by
name and offered only `--default-edit PACKAGE/CLASS.PROPERTY=VALUE`, one line at a time.

**The rule.** A class source splits at its last `defaultproperties` head: the exact prefix before that line is
the `ScriptText` payload's text (the shipped payload never carries a block for 2,317 of 2,319 classes; the two
that do, `GUI.SGVertScrollBar` and `Core.Locale`, keep the block in their text), and the block is the class's
`defaultproperties` source (`uscript-defaults.split_source`; the block's class lines replace the rendered
block, and a `Begin Object` subobject block the file spells replaces that subobject's rendered lines).

**What the tools do now.** `tools/uscript-defaults.py --split-edit-source SRC BASE BLOCK` performs the split for
`tools/build.sh --edit` (BASE goes to the pre-merge tree, BLOCK to `--block-edits-file` stage 4b);
`uscript-defaults.py --block-edit PACKAGE.CLASS=BLOCKFILE` / `--block-edits-file` compile the block instead of
the rendered one and refuse a block edit that writes no stream. Measured through
`tools/build.sh --target hybrid --emit --edit`: `IpDrv/MasterServerUplink`'s block with
`MSUPropText="Advertise Server X"` gives `IpDrv.u` 83,120 -> **83,122**, sha `6aad968f...`, `texts_changed` 0,
manifest **17 identical + 1 expected edit**; `StargateMenus/InGameMenu`'s block with
`cExitBN.Caption="Return to Main Menu X"` gives 285,884 -> **285,886**, sha `e7590034...`, subobject stream
114 -> 116 — both the exact shas the same edits produce through `--default-edit`. `uscript-defaults.py --check`
drives the split, its idempotence and block-edit parsing. **What remains open:** nothing boots; a block edit
cannot add or remove a subobject export (that is a record-set edit), and the `ScriptText` of the two classes
that ship a block keeps the edited block verbatim.

## U65. A declaration that carries modifier words was invisible to the change-loop gate — answered: the gate reads it, and its modifier words are a `FunctionFlags` field (measured 2026-12-16)

**Observed.** `tools/uscript-package.py`'s gate (`_decl_info`) built its declaration spans from
`uscript-dis.py`'s `_SRC_FUNC` regex and required the first code token after the match's start to be
`function`/`event`. That regex opens on the declaration's modifier run, so the first token is `simulated`, `final`,
`native`, ... and the match was skipped: **3,679 of 12,062** declarations over **502 classes** had no span. A
body edit inside one was refused as *text outside any function/event body* (measured on
`IpDrv/MasterServerUplink.Tick`, `10.0` -> `20.0`), and nothing in a modifier word could be compiled.

**The rule.** `_decl_info` walks the match's leading modifier words (`_MOD_TOKENS`, the cutter's own list) to
the keyword; the span starts at the declaration's first token, and a header is
`(name, tokens, modifier words, has_body)`. Every modifier word the gate admits is in the measured
`FunctionFlags` table (`function-flags-rule.py`), and `--check` asserts that (and that `abstract function` --
a word outside the cutter's list -- is still refused as outside a body).

**The modifier edit.** `declaration_word(mods, kind, has_body, shipped & 0xC0)` -- the `Net`/`NetReliable` pair
carried from the shipped word, since a `replication { }` block is not a compiled region of this loop --
reproduces the shipped dword on **9,683 of 9,683** declarations the class text spells (`inventory/function_flags.csv`;
3,101 carry a modifier word; `function-flags-rule.py`'s own 9,659/9,683 re-derived the pair and missed 24
ancestor entries). `rebuild_package` writes the new word at the payload's last four bytes and refuses a
modifier edit whose shipped word is not the rule's. Measured: `IpDrv/MasterServerUplink.Tick`
`simulated function Tick` -> `function Tick` builds every stage PASS, flags `0x00020102` -> `0x00020002`,
`IpDrv.u` 83,120 -> 83,110 bytes.

**The dimension edit.** A class-level `var`'s `[n]` is the record's `ArrayDim` (four bytes after the three-value
front): `inventory/class_var_records.csv` gains `dim` and `dim_ok` and reads **11,415 of 11,416** `yes` (an empty
`[]` is 1; the one `unresolved` is `StaffWeaponProjectile.NormalSpawnSound`'s `[MAX_SPAWN_SOUNDS]`, a const its
class text does not spell). `var_edit_problem` admits the dimension and `apply_var_edits` writes it:
`var localized string MSUPropText[MSUPROPNUM]` -> `[4]` builds every stage PASS, `ArrayDim` 2 -> 4, payload 13
bytes both ways, `IpDrv.u` 83,120 -> 83,111 bytes.

**What remains open.** Nothing boots. **Updated 2026-12-16:** a struct member's `[n]`, a `[Const]` an ancestor
class declares and a `replication { }` block now compile (U66, U67); a declaration whose modifier is outside
the cutter's list still stays refused by name (`docs/COMPILE.md`).

## U66. A declaration's `[n]` read only its own class text — answered: an ancestor's `const` resolves it, and a struct member's `[n]` compiles (measured 2026-12-16)

**Observed.** `resolve_dim` searched only the class text, so `StargateContent.StaffWeaponProjectile.NormalSpawnSound`'s
`[MAX_SPAWN_SOUNDS]` was `unresolved` in `inventory/class_var_records.csv` (11,415 of 11,416 `dim_ok`; the const
is `Engine.Projectile`'s `const MAX_SPAWN_SOUNDS = 3;`, an ancestor across a package boundary), and a struct
member's `[n]` was refused by `struct_edit_problem` with a type change.

**The rule.** `resolve_dim(value, text, extra)` reads the class's own `const`s then its ancestors'
(`ancestor_texts`: the super chain through `function-flags-rule._parent`, across packages);
`inventory/class_var_records.csv` reads **11,416 of 11,416** `dim_ok` (the one row `unresolved` -> `yes`),
`inventory/struct_exports.csv` gains `dim_total`/`dim_ok` at **854 of 854** member records, and
`struct_edit_problem`/`apply_struct_edits` accept a member's `[n]` and write the record's `ArrayDim` (the old
value validated against the old text). Built: `StaffWeaponProjectile` `[MAX_SPAWN_SOUNDS]` -> `[4]`
(`StargateContent.u` 1,743,988 -> 1,743,973; ArrayDim 3 -> 4) and `Engine/Interaction` `XUID[12]` -> `[16]`
(`PlayerRungData.XUID` ArrayDim 16, same length) each PASS, manifest 16 identical + 2 expected edits. **What
remains open:** a `[Const]` neither the class nor an ancestor declares is still refused; nothing boots.

## U67. A `replication { }` block is a compiled region, and a function's `Net` bit is not — the `RepOffset` has no rule -- answered: `RepOffset` is the entry's condition offset in the class's own `Script` (measured 2026-12-16)

**Observed.** The change-loop gate read a `replication { }` block and a `persistent` statement as text outside
any body, so no edit to either compiled; the shipped `FunctionFlags` word was read at `end-4` for every
function, which read a Net function's `RepOffset` as half its word (247 payloads).

**The rule.** `tools/uscript-replication.py` (`make replication-blocks`, `inventory/replication_blocks.csv`,
`--check` in `make ci`) scores 152 classes: an entry names a function (`Net` 0x40, `reliable` adds `NetReliable`
0x80), an entry names a property (`0x20`), the `persistent` statement names a property (`0x80000`) --
**5,247 of 5,247** function pairs (own class, else the nearest ancestor across a package boundary), **318 of
318** and **705 of 705** property bits, 522 entry names each a declared function or property. The text is lexer-
masked (a `replication` word in a comment or string is not a block; a name behind `//` is not in a list) and
arm-filtered. `flags_offset_from_end` reads the word at `end-6` for a 9-byte Net tail (or a no-epilogue payload
whose Net bit is set) and `end-4` otherwise. The writer compiles: `apply_replication_edits` rewrites property
bits (shipped bits validated against the old text), the body loop writes `NetReliable` from the new text and a
modifier edit on a replicated function compiles too. Built: `Engine/Controller` `reliable` -> `unreliable` on
`ServerReStartPlayer` gives `0x000200c2` -> `0x00020042`, `Engine.u` 3,090,635 -> 3,090,637; `Engine/LevelInfo`'s
first entry losing `Pauser` clears its record's `0x20`, `Engine.u` 3,090,635 -> 3,090,627; a change to a
function's **`Net`** bit is refused by name.

**What remains open.** A Net function's 9-byte tail is `[header][size][script]["G"][3][FunctionFlags u32][RepOffset u16]`
and a non-Net one's is 7 bytes, so flipping the Net bit adds or drops two bytes whose value is not a function of
the declaration: over the 337 shipped Net payloads `RepOffset` reads `0xffff` 138 times, `0` 17, 118 34, 320 24,
307 19 and other offsets otherwise. What would settle it: the compiler-side writer of `RepOffset` (or its
consumer in the replication channel) read from the image, and a rule that reproduces those 337 values. Nothing
boots the edited packages.

**2026-12-16: answered.** The consumer `0x00219290` walks a `Function`'s `Super` chain (`+0x28`) to the
base-most override, calls the owning `UClass`'s `Script` buffer (`+0x48`) plus `RepOffset`, and dispatches the
first opcode through `GNatives` to evaluate the replication condition -- so `RepOffset` is a byte offset into
the class's **expanded** `Script`. That `Script` is the concatenation of one compiled expression per `if` entry
of the class's `replication { }` block, in source order, plus the `0x47` marker (`UStruct::Serialize` widens
every compact index operand to a four-byte slot in memory; `tools/class-script-expand.py` scored that widening
on the same classes). `tools/uscript-repconditions.py` (`make rep-conditions`, `inventory/rep_conditions.csv`,
`--check` in `make ci`) scores 81 classes with a replication entry or replicated function: **63** carry `if`
conditions, **62** have a `Script` located in `inventory/class_record_chain.csv` and all 62 expand exactly to
the declared length with one condition start per `if` entry (the one unlocated is `Engine.Powerups`, which owns
no Net function; there are **0** conditional-less entries in the corpus). Of the **342** Net `Function` records,
**204** are base class-level declarations and every one equals the expanded start of the condition of the
entry naming it (**204 of 204**, e.g. `Engine.Weapon`'s third condition at 48 and `PlayerController`'s 16
distinct starts); the **26** class-level `0xffff` records are overrides of an ancestor declaration and the
**112** state-nested ones carry `0xffff` too -- the consumer reads the base declaration's field. The writer
compiles a **`Net` flip** when the condition list is unchanged: adding `CanFire` to `Engine/Weapon`'s
`reliable if (Role<ROLE_Authority)` entry writes `FunctionFlags` 0x00020002 -> 0x000200c2, `RepOffset` 48,
payload 89 -> 91, `Engine.u` 3,090,635 -> 3,090,646 (every stage PASS, 17 identical + 1 expected edit), and
adding `CreateFlipTrigger` to `StargateCar`'s one condition gives `RepOffset` 0 and 498,874 -> 498,895; removing
`ClientBulletImpact` from `Engine/Weapon`'s reliable entry drops the 2-byte tail (77 -> 75, flags 0x000201c2 ->
0x00020102, `Engine.u` 3,090,635 -> 3,090,613). **What
remains open:** a changed, added or removed **condition** expression would need its compiled bytes in the
class's `Script` and is refused by name (`docs/COMPILE.md`), and nothing boots the edited packages.

**Updated 2026-12-17:** a changed condition expression at an unchanged count of `if` entries compiles:
`tools/uscript-emit.py` emits `inventory/class_script_emit.csv` (63 classes, 156 conditions, 62 of 62
located byte-identical, `Engine.Powerups` unlocated) and `tools/uscript-package.py` splices it into the
Class payload, moving every `RepOffset` and `0x20` condition field (`Engine/Actor` declared 1,652 -> 1,663,
49 fields and one `RepOffset` +11; `docs/COMPILE.md`). **Updated 2026-12-17 (later):** an entry added or
removed compiles too -- `align_conditions` pairs the conditional entries by the names they list,
`apply_class_script_edits` moves the surviving `RepOffset`/`0x20` fields to the compiled starts and
`apply_replication_edits` inserts, moves or drops the two-byte condition field (`Engine/Weapon` 3,090,635 ->
3,090,689 with a new first condition, -> 3,090,497 with the first entry removed, -> 3,090,653 with a name
added to an existing entry; `StargateGame/GravCrane`'s second entry removed gives 3,031,678 -> 3,031,515 with
the four `ServerGravMove*` functions' Net pair and `RepOffset` 24 dropped; `docs/COMPILE.md`). **Updated 2026-12-17:** a class declaration's modelled modifier word (`abstract`,
`noexport`, `perobjectconfig`, `exportstructs`) writes the `ClassFlags` dword beside the Script
(`rewrite_class_flags`; 2,204 of 2,204 located records carry its sixteen-zero witness, 62 of 62 agree with
`store_flags`; `Engine/LevelInfo` +`noexport` gives 0x4000836 -> 0x4000936, `Engine.u` 3,090,635 -> 3,090,644);
**Updated later 2026-12-17:** the inherited class modifier words compile too -- own bits are `abstract`, `noexport`, `nativereplication` 0x800, `exportstructs`, `cacheexempt` 0x800000 and `hidedropdown` 0x400000, and inherited bits follow the nearest declaration in the class chain (own first then ancestors, a negating word clears): `native` 0x12, `transient` 0x8, `dontcollapsecategories` 0x40, `placeable` 0x200 (`notplaceable` clears), `perobjectconfig` 0x400, `editinlinenew` 0x1000 (`noteditinlinenew` clears), `collapsecategories` 0x2000 (`dontcollapsecategories` clears), `allowsavegame` 0x4000000 (`dontsavegame` clears), `forcecleanup` 0x8000000. The rule reproduces `ClassFlags & 0xCC07F5B` on **2,204 of 2,204** located records (`tools/uscript-classflags.py`, `inventory/class_flags_rule.csv`, 0 bad); the sixteen-zero witness places the dword on the **115 of 2,319** classes `class_record_chain.csv` does not locate (115 of 115 unique, `inventory/class_decl_words.csv`); and builds wrote it: `Engine/LevelInfo` +`transient` 0x4000836 -> 0x400083E, `Engine/TexModifier` -`noteditinlinenew` 0x2012 -> 0x3012, unlocated `Engine/CacheManager` +`editinlinenew` 0x11A -> 0x111A (every stage PASS, 17 identical + 1 expected edit). `instanced` and `safereplace` write their inherited bits since the updates below; `extends`/`within` compile since U74's last update (`config(...)`, `hidecategories(...)` and `showcategories(...)` compile into the record's closing group, U74, `docs/COMPILE.md`).

**Updated 2026-12-17 (later):** `Engine.Powerups`, the one class whose record `inventory/class_record_chain.csv`
did not place (U67's own "unlocated" row), is located through `class_prefixes.csv`'s `prefix_end` and
`class_group_rule.csv`'s closing-group `stop`: the chain covers all 2,319 classes and Powerups carries
`script_len` 36 / `script_store` 29 at payload offset 25 (`store_head` 91). `class_script_emit.csv` reads **63 of
63 identical** (was 62 + 1 unlocated) and `rep_conditions.csv` **318 of 318 agree, 0 unlocated** (was 315 + 3);
`Role==ROLE_Authority` -> `!=` and a longer `&& bHidden` condition build through `tools/build.sh --target hybrid
--emit --edit` (manifest 17 identical + 1 expected edit; `docs/COMPILE.md`, `docs/L1_READINESS.md`).

## U68. A declaration's signature was refused — answered: the parameter, return and local records are a scored rule, and a same-arity signature edit compiles (measured 2026-12-16)

**Observed.** `uncompiled_edit_problem` compared the header tokens (keyword through the parameter list) and
refused every function declaration whose **signature** changed ("a declaration is written by --drop/--add, not by
editing its signature"). Nothing said what a parameter, return or local record *is*, so no writer could rebuild
one.

**The rule.** `tools/uscript-signature-records.py` (`make signature-records`, `inventory/signature_records.csv`,
`--check` in `make ci`) walks every `Function`'s `Children` chain against the class text: the chain is the
parameters, then `ReturnValue`, then the locals; a parameter's `PropertyFlags` is the type's word OR 0x80 OR one
bit per modifier word (out 0x100, optional 0x10, const 0x1, **coerce 0x800**); a return value's is the word OR
0x580; a local's is the word alone; `ArrayDim` is the resolved `[n]`; the reference is `type_reference` except
for `ArrayProperty`, whose reference is the compiler's `Inner` record (same name, `Outer` = the array record,
class = the element's property class). Corpus: **21,126** records over **10,148** functions (10,135 chain),
kind 21,081, dim 21,081, flags 21,079, ref 20,970 + 111 inner, **2** differ, 45 chain (13 functions). Three
fixes: coerce 97 of the 107 old misses; a `ByteProperty` writes its reference even when 0 (308 records);
`type_reference` filters an import by its class and a bare `class` is `class<Object>`; `load_type_words` never
read its `local_words.csv` supplement (`if path is None` after `path` was rebound).

**The writer.** `uncompiled_edit_problem` admits a header change at the same parameter count and return-value
presence; `apply_signature_edits` validates each changed record against the old declaration's rule and rebuilds
it (name index appended, record class moved on a kind change, flags/dim written, reference carried or
re-resolved). Measured on `IpDrv/InternetLink`: `int GetLastError()` -> `byte` 83,120 -> 83,122; `coerce string
Str` -> 83,127; `IpAddr Arg` -> `IpAddr Thing` -> 83,134; `string Str` -> `name Str` -> 83,118; every stage PASS,
manifest 17 identical + 1 expected edit.

**Updated 2026-12-16: three of the four shapes are answered.** (1) A **state-nested declaration's** signature
compiles: the lookup is `declaration_export` with the declaration's own state (`Outer` = the `State` export);
`AmbientCreatures.TransientAmbientPawn` state `Wandering`'s `Landed(vector)` -> `float` builds 73,342 -> 73,340. (2) An
**`array<X>` -> `array<Y>`** element type rewrites the `Inner` record beside the array (`inner_record` /
`element_spec`: class = the element's property class, `PropertyFlags` = the element's type word, `ArrayDim` 1,
reference = the element's `type_reference`), validated against the old element's rule first; the census scores
that rule on the **111** Inner records (`inventory/signature_records.csv` columns `inner_kind`,
`inner_flags`, `inner_ok`): **110 agree** and the exception is this census's own `differ` row
(`GUI.GUIController.GetMutatorList`, a package-qualified struct name the word table keys by the struct's own
name). `VirtualKeyboardPanel.constructKeyboard(array<GUIButton>)` -> `array<GUILabel>` builds 285,884 ->
285,883. (3) A **parameter added or a return value gained** appends the child record at the export table's end
and relinks the `Children` chain; `DestroyAll(int N)` builds 73,342 -> 73,383, `function int MakePermanent()`
73,342 -> 73,375, both plus a state parameter added 73,435.

**Answered 2026-12-16 (`docs/UNKNOWNS.md` U69).** A record-set removal now compiles: the child record (and
any `outer` descendant, such as an `array<X>`'s `Inner`) is cut and the table renumbered by
`renumber_after_removal`, the same middle drop's pass (`AmbientCreatures/TransientAmbientPawn` `MoveTimeTo()`,
exports 367 -> 366, 73,342 -> 73,294 bytes). A record-set addition beside a renamed or reordered sibling pairs
by `align_specs` and compiles (`Engine/GameProfile.CanChangeTeam`, exports 17,980 -> 17,981), and a scalar <->
`array<>` change writes the `Inner` record or drops it with the cut (`Engine/Controller.GetDebugLocation`,
`Engine/MaplistManagerBase.AddList`). What stays refused is named in U69; several cuts in one package compile since 2026-12-16 (`book["cuts"]`) and
a cut beside `--drop`/`--add` composes since 2026-12-17.

## U69. A function's `Children` chain is an export-table record set, and an `array<X>`'s `Inner` record moves with it — answered: the cut is the middle drop's renumber and `Inner` is appended or dropped (measured 2026-12-16)

**Observed.** `apply_signature_edits` rewrote a declaration's existing child records by name/position; it
refused a record-set removal, an addition beside a rename/reorder, and a scalar <-> `array<>` change (the last
left by a `{scalar} -> array<>` refusal and by an `array<> -> scalar` rewrite that leaked the old `Inner`
record). A function's children are ordinary exports (`9,335 of 12,472` functions own one, `24,508` records), and
an `ArrayProperty` record's reference names the `Inner` record beside it (`inner_record`).

**The rule.** `align_specs` pairs old and new `sig_child_specs` (equal counts pair by position, otherwise a
score-DP pairs by name: identical 3, same name 2), so an addition beside a renamed or reordered sibling pairs
what survives. Removed records (the unpaired old specs plus any `outer` descendant) are cut in one pass by
`renumber_after_removal` after the `Children` chain is relinked (`Function` front slot 4, each record's
`Next`), so every surviving front and body operand is shifted and verified by `verify_identity` /
`verify_ref_identity` (with the run's own rewritten rows named in `changed`/`edited_funcs`). A scalar ->
`array<X>` appends an `Inner` record (class/word/reference from `element_spec`, `Outer` = the array record,
same name, `ArrayDim` 1) and an `array<X>` -> scalar drops the old `Inner` after validating it against the
element's rule; the relayout takes the new export count whenever the table grew or shrank
(`len(pkg.exports) != export_count0`), which the name-count test alone missed when the appended `Inner` reused
an existing name. Built through `tools/build.sh --target hybrid --emit --edit` (every stage PASS, manifest 17
identical + 1 expected edit, nothing boots): removal 73,342 -> 73,294 (367 -> 366 exports); add-beside-reorder
3,090,635 -> 3,090,717 (17,980 -> 17,981 exports, names 10,406 -> 10,408); scalar -> array 3,090,635 ->
3,090,674 (Inner appended at export 17,981); array -> scalar 3,090,635 -> 3,090,597 (exports 17,980 -> 17,979).

**What remains open.** Several cuts in one package now compile (`book["cuts"]`), and a struct member removal
beside a signature cut compiles (measured 2026-12-16, `IpDrv.u` 83,120 -> 82,998; an emitted body that
differs from the shipped one is skipped by `verify_ref_identity` through `body_edited_funcs`); a cut beside
`--drop`/`--add` composes since 2026-12-17 (`note_drop_cascade`, measured on `IpDrv` in `docs/COMPILE.md`);
nothing boots the edited packages (the disc experiment belongs to the runtime stream).

## U70. A class-level `var` declaration is a property record, and the change loop edits the set both ways — answered: `PACKAGE/CLASS.var:NAME` on `--drop`/`--add` (measured 2026-12-16)

**The question.** An `--edit` could move an existing `var`'s modifiers, category and `[n]` into its record and
refused a `var` added or removed with "a declaration's set is written by `--add`/`--drop`" — but `--add`/`--drop`
took a `Function` spec only, so a class's `var` list had no writer: the property record set was the one
declaration edit the change loop could neither do nor name a tool for.

**The answer.** A class-level `var` is a property record (`PROPERTY_KINDS` / `PointerProperty`) whose `outer` is
the class export and whose front is `[0][0][Next]`, sitting in the class's `Children` chain in a contiguous
property run after the states and functions and in declaration order (a `delegate` holder closes the run). The
writer spells it `PACKAGE/CLASS.var:NAME` (the `var:` prefix keeps it apart from a same-named `Function`) and:

* `--drop` removes the record and its `outer` descendants (an `array<X>`'s `Inner` record), cuts the whole
  `var ... ;` statement from the class text, relinks the predecessor (the `Class` front's slot 3 is the head;
  a property's / `Enum`'s / `Const`'s `Next` is front value 2, a named front's slot 2 the same link --
  `member_next` reads all three, and an operator `Function`'s sixth front value is its symbol's name index so the
  named read refuses it), then renumbers and verifies as a function drop does (`verify_identity`,
  `verify_ref_identity`);
* `--add` builds the record from `tools/uscript-vars.py`'s rule: kind and type reference from the type,
  `ArrayDim` from `[n]` (resolved through the class and its ancestors), `PropertyFlags` = the type's word OR the
  modifier bits OR the editable bit and Category, the name's index (appended when absent), the `Inner` record of
  an `array<X>`, and its chain place by declaration text position; the statement goes in at the class body's end
  (`class_body_anchor`: the closing brace line, or the end of the text for the classes that carry none).
  `--before @OFFSET` is the inverse of the cut, which is what the round trip uses.

**Measured.** `--roundtrip` closes byte for byte (drop -> add == shipped, add -> drop == dropped) on **8 of 10**
sampled declarations over `IpDrv` and `AmbientCreatures` (bool at the head and object in the middle of the run, a
`string` and a `config int` with a Category, a `globalconfig int`, `array<byte>` with its `Inner`,
`array<class<Pawn>>[8]`, `class<...>` array). Through `tools/build.sh --target hybrid --emit`, every stage PASS,
manifest **17 identical + 1 expected edit**: `--drop IpDrv/TcpLink.var:SendFIFO` 534 -> 532 exports, `IpDrv.u`
83,120 -> **83,029**; `--add IpDrv/UdpGamespyQuery.var:ProbeCounter=decl` 83,120 -> **83,193**. Two writer bugs
fell out: `relocate_records` (`--at`) left property **tail** references alone (an array's `Inner` reference lives
there, not in the front) and a relaxed intermediate's tails are still in the shipped numbering, so the tail pass
runs only for the records the add appended there; and a `(kind, type)` key the type-word census has no row for
takes the kind's modal word only where that word is uniform (`ArrayProperty`/`StrProperty`, 0x400000) and a
struct type is refused by name instead of written with a 0 word.

**What it does not settle.** Nothing boots. An inline `struct` `var` is added now (the update below; a `var`
a `replication { }` entry or the `persistent` list names is written too -- U71; a `var` whose block sets it and
an inline `enum`/`struct` `var` drop too -- U72). **Updated 2026-12-16:** a `var` statement declaring several names (`var int A, B;`, **280**
statements / **805** declarations) now drops one declarator while keeping the others (`--drop
UWindow/UWindowDialogControl.var:MinHeight` gives text 2,831 -> **2,820** and `UWindow.u` 652,275 -> **652,235**,
715 pairs exact, **17 identical + 1 expected edit**); and a **primitive** type change (`byte`/`int`/`bool`/
`float`/`string`/`name`, the rule scored on **7,483 of 7,484** class-level and **598 of 598** struct-member
records) compiles for a class `var` and a struct member (`IpDrv/UdpLink` and `IpDrv/InternetLink` each
83,120 -> **83,122**, **17 identical + 1 expected edit**). **Updated 2026-12-16:** a named reference type
change (object/class/struct/enum) and an `array<X>` element type change now compile for a class `var` and a
struct member (`docs/COMPILE.md`: `UWindowRootWindow.FocusedWindow` object, `TcpLink.AcceptClass` class,
`TcpLink.RemoteAddr` struct, `QueryData.QueryType` enum, `TcpLink.SendFIFO` `array<byte>` -> `array<int>`);
**Updated later 2026-12-16:** every scalar type change (primitive, named, pointer) and a scalar <-> `array<>`
change compile (both directions append or cut the `Inner` record), while a delegate type change stayed refused **until 2026-12-17:** `delegate<X>` -> `delegate<Y>` and an
`array<delegate<X>>` element change now rewrite the `DelegateProperty`'s reference to the new delegate
`Function` export (`delegate_function_ref`; the 80 of 80 shipped holders score the rule;
`Engine/StreamPlaylist` `--add ...var:ProbeDelegate` gives `Engine.u` 3,090,635 -> 3,090,737;
`docs/COMPILE.md`). The `array<QueryData>` add asks the struct-closure type-word rule (`inventory/struct_type_words.csv`,
1,006 of 1,006) and builds (`docs/COMPILE.md`), and an inline `struct` `var` adds back with its `Struct`
export and member records.


## U71. A replicated property's two-byte field is its entry's condition start, and a `var` a `replication { }` entry names drops and adds — answered: `net_property_offset`, 315 of 318 agree (measured 2026-12-16)

**Observed.** U70's writer refused a `var` a `replication { }` entry names, because a `0x20` property record
carries a two-byte field between its Category and its type reference(s) that no rule read; and the `Net`-flip
writer refused a declaration that overrides an ancestor, because the base declaration carries the `RepOffset`
(U67).

**The rule.** That two-byte field is the expanded start of the `if` condition of the entry naming the property
-- the same expanded condition offsets `RepOffset` uses. `tools/uscript-repconditions.py`
(`inventory/rep_conditions.csv` gains `net_props` / `net_prop_agree` / `net_prop_differ` /
`net_prop_unlocated`) scores **318** class-level property records carrying `0x20` over 56 classes: **315
agree**, **0 differ**, **3 unlocated** (`Engine.Powerups`, whose class record the chain does not place); on every
agreeing row the property is named by one conditional entry. `net_property_offset` resolves the offset for the
writer, and a `Net` flip on a declaration that overrides an ancestor writes `0xffff` (all 26 shipped overriding
Net functions carry the sentinel).

**The writer.** `tools/uscript-package.py`: `--drop PACKAGE/CLASS.var:NAME` also cuts the name from the class's
`replication { }` entry comma list and its `persistent` list (`drop_replication_name`, over the lexer-masked,
arm-filtered text so a name in a comment is not a list); an unconditional entry whose last name goes is cut
whole with its line, and a sole name beside an `if` condition is refused by name -- cutting it would drop a
condition from the class's `Script`. `--add ...var:NAME=DECL` writes the `0x20` bit and the field from the
entry's condition start, refusing a name no single `if` entry resolves or a class whose script is not located.
The property-run placement now ends at the first non-property member (`Enum`/`Const`/`Struct`) after the run, so
a `var` declared past every property goes in front of it (the `ProgressTrigger` walk had reached an `Enum` front
with no name and failed the relink).

**Measured** through `tools/build.sh --target hybrid --emit` (every stage PASS, manifest **17 identical + 1
expected edit**, nothing boots): `--edit StargateGame/GravCrane` (+`var byte GravProbe;`, also in the second
`if` entry) `--add ...var:GravProbe` gives `StargateGame.u` 3,031,678 -> **3,031,759**, exports 13,425 ->
**13,426**, record 15 bytes, field **24** (`starts [0, 24]`), 3,257 pairs exact; `--edit
StargateGame/ProgressTrigger` (+`var byte ProbeState;`, also in the second entry) `--add ...var:ProbeState`
gives 3,031,678 -> **3,031,762**, record 16 bytes, field **13** (`starts [0, 13]`), chain
`ProgressLoopStartTime -> 13,426 -> Enum 4,570`, 3,261 pairs exact; `--edit StargateGame/GravCraneConsole`
(adding `PostBeginPlay` to the existing `reliable if` entry) gives 3,031,678 -> **3,031,695**, payload 255 ->
**257**, `FunctionFlags` 0x00020102 -> **0x000201c2**, `RepOffset` **0xffff**, 3,258 pairs exact; `--drop
Engine/Pawn.var:HitFxTicker` cuts export 11,373, text 102,468 -> **102,419** chars, `Engine.u` 3,090,635 ->
**3,090,554**, exports 17,980 -> **17,979**, 3,153 pairs exact; `--drop
StargateGame/StargatePawn.var:LastIdleAnim` cuts export 11,291, text 146,798 -> **146,759** chars,
`StargateGame.u` 3,031,678 -> **3,031,609**, exports 13,425 -> **13,424**, 3,029 pairs exact. Refused by name:
`--drop StargateGame/GravCraneConsole.var:Crane` (sole name beside its `if` condition) and `--drop
StargateGame/GravCrane.var:bLifterActive` (`ToggleGravBeam` still reads export 5849).

**What remains open.** A changed, added or removed condition expression is still refused by name (its `Script`
bytes are not compiled here); an inline `struct` `var` stays refused; nothing boots the edited packages (the
disc experiment belongs to the runtime stream). **Updated 2026-12-16 (later):** several signature-record
removal cuts in one package now compile (`AmbientCreatures`, two classes, `docs/COMPILE.md`; `book["cuts"]`
counts them), a cut beside `--drop`/`--add` composes since 2026-12-17. **Updated 2026-12-16 (U72/U73):** a `var` whose
`defaultproperties` block sets it, an inline `enum` `var` and a `delegate` declaration now drop. **Updated
later:** a `replication { }` / `persistent` name a drop cut is restored by the round trip's add from the exact
slice and offset, and each relinked predecessor's `link_keys` entry carries the removed member's `kind:name`,
so `Engine/Actor.var:LightType` (inline enum + replicated) round-trips byte for byte.

**Updated 2026-12-17:** a changed, added or removed replication condition compiles into the class `Script` (62 located classes, 156 conditions; an entry added or removed too, `align_conditions` pairs surviving entries) and an inline `struct` `var` is added back; nothing boots (`docs/COMPILE.md`).

## U72. A dropped `var`'s defaults tag and inline `Enum` export were not dropped -- answered: the tag by an `@DROP` edit, the enum in the cascade (measured 2026-12-16)

`--drop PKG/CLASS.var:NAME` refused a `var` whose class `defaultproperties` block set it ("a compiler writes no
tag for a declaration that is gone") and refused an inline `enum` at the enum gate. Answered: `tools/build.sh`
emits `Pkg.Class.Property=@DROP` for a dropped var the merged block names (stage 4b cuts the line, plain or
indexed, in `tools/uscript-defaults.py`'s `apply_edit`), the writer requires that defaults stream and re-reads
the spliced block to fail if a tag still names the property; an inline `enum`'s `Enum` export (the export the
record's `ByteProperty` reference names, a member of the class chain) joins the cascade and is refused when
another record still names it. Measured: `Editor/BrushBuilder.var:ToolTip` `Editor.u` 457,514 -> 457,427 (block
35 -> 15 bytes); `Engine/TexEnvMap.var:EnvMapType` `Engine.u` 3,090,635 -> 3,090,408 (exports 17,980 -> 17,978,
`ETexEnvMapType` exports 1 -> 0). **What remains open:** a middle removal from the name table is still refused. **Updated later 2026-12-16:** a
`var` added back with a default value writes its tag when the run also passes `--default-edit` for it -- the
defaults compiler types the new property from the merged tree (`tree_var_meta`) and gives its name a pending
index (`pending.csv`), the writer checking the index its own append landed on (`UWindow.u` 652,275 -> 652,337);
a non-scalar default was not built. **Updated 2026-12-16:** a non-scalar default for an added `var` now
compiles (`string`, `bool`, `float`, `Vector`, `Range`, `name`, object, class and enum defaults; the pending
counter spans the package across classes and `append_pending_names` places the writer's appends at the recorded
indices; `UWindow.u` 652,422 with two classes, 652,590 with four non-scalars, `StargateGame` 3,031,766/3,031,760),
while a new `name` value, a struct type name the package never spells and an array element line for a new property
stay refused. An inline `enum` `var` is added back with its `Enum`
export and round-trips byte for byte, and an inline `struct` `var` is added back with its `Struct` export and
member records: `IpDrv/ClientBeaconReceiver.var:Beacons` 83,120 -> 82,845 -> 83,120 and
`Engine/TestInfo.var:ST` 3,090,635 -> 3,090,353 -> 3,090,635, drop->add and add->drop identical
(`docs/COMPILE.md`). **Updated 2026-12-17:** a new `name` default value now takes a pending index beside the
added property's name (`ProbeNewName,1388` / `ProbeFreshName,1389`, `UWindow.u` 652,275 -> **652,371**) and an
array element line for a new array property inserts `PROPERTY(0)=VALUE` at declaration rank
(`IpDrv/MasterServerUplink.var:ProbeArr` + `ProbeArr(0)=3`: 83,120 -> **83,229**); a struct type name the package
never spells stays refused. **Updated 2026-12-17:** a struct type name the package never spelled (`Range` in
`UWindow`) and an `array<int>` on a package with no `ArrayProperty` import now compile by appending the import
row (`docs/COMPILE.md`).

**Updated 2026-12-17 (later):** a middle name-table removal stays refused while the tail an edit releases now pops (`pop_names_removed`, U77); the struct type name the package never spelled compiles through the appended import row (`docs/COMPILE.md`).

## U73. A `delegate` declaration is two class-chain records -- answered: `--drop PKG/CLASS.delegate:NAME` drops the `Function` and its holder (measured 2026-12-16)

A `delegate` declaration makes the compiler write a callable `Function` (with its parameter and return records)
and a `__<Name>__Delegate` `DelegateProperty`, both members of the class chain; the declaration was refused by
the drop and its text span sat outside the gate. Answered: `delegate_spec`, `drop_delegate_declaration` and the
gate's allowed-span mask; the drop takes both records and the function's children in one cascade. Measured:
`GUI/GUIComponent.delegate:OnArrival` `GUI.u` 658,290 -> 658,085, exports 3,682 -> 3,678, class children
243 -> 241. **What remains open:** a delegate a `var delegate<X>` record names (refused by name) and a delegate
declaration carrying a body. **Updated 2026-12-16: a bodyless `delegate` declaration is added back.**
`--add PACKAGE/CLASS.delegate:NAME=FILE` inserts the declaration, appends the `Function` (front
`[0][0][Next][0][Children][Name]`, pair `(line, offset of the ';')`, body `04 0b 47`, `FunctionFlags` `0x120000`,
`Super` 0, plus its parameter and `ReturnValue` records) and the `__<Name>__Delegate` `DelegateProperty` (flags
`0x400000`, type reference the Function export) at its declaration positions in the chain. `--roundtrip` closes
byte for byte on `Engine/StreamPlaylist.delegate:OnPlaylistChanged` (3,090,635 -> 3,090,518 -> 3,090,635),
`GUI/GUIComponent.delegate:OnClick` (658,290 -> 658,107 -> 658,290) and `OnDeActivate` (658,290 -> 658,132 ->
658,290); `tools/build.sh --target hybrid --emit --add GUI/GUIComponent.delegate:OnProbe` gives `GUI.u` 658,290 ->
**658,498** bytes, every stage PASS, 17 identical + 1 expected edit; nothing boots. Both adds also exposed the
drops' chain relink (`chain_successors` before the cascade is popped) and the missing `Enum`/`Const`/
`PointerProperty` fronts in `renumber_after_removal`/`relocate_records`, now fixed (`docs/COMPILE.md`). **Updated later:** a body-bearing delegate declaration is added back too (the
emitter's body, `FunctionFlags` `0x120002`, its pair the first body token):
`Engine/PlayerController.delegate:DialogStreamFinishDelegate`, `GUI/GUIComponent.delegate:OnKeyType` and
`GetHoverControl` round-trip byte for byte. **Updated 2026-12-17:** a `var delegate<X>` record's type
reference resolves to the delegate's `Function` export (`delegate_function_ref`), so such a property is added
(`--add ...var:NAME`) and retyped like any other reference; the drop of the delegate declaration still refuses
while a `var delegate<X>` record references its `Function`.

**Updated 2026-12-17:** a delegate type change compiles and the delegate-typed property's record resolves its `Function` export (`delegate_function_ref`); the drop refusal while a `var delegate<X>` record names the Function stays (no shipped class text spells `var delegate<X>`, `docs/COMPILE.md`).

## U74. A class declaration's `config(NAME)`, `hidecategories(...)` and `showcategories(...)` were refused — answered: the class record's closing group carries `ConfigName` and the categories list (measured 2026-12-17)

`UClass::Serialize`'s closing group after the class record's array is a names array, one reference, the
class's `ConfigName` name index and a second names array (`tools/class-tail-run.py`, `inventory/class_tail_run.csv`;
984 of 2,139 class records parse it, at `last_unit + 8` .. `block_start`). `tools/uscript-classgroup.py
--census` (`make class-group`, `inventory/class_group_rule.csv`, `--check` in `make ci`) scores the three
fields against the class's own `ScriptText` declaration on those 984 rows:

* the declared `config(NAME)` equals the record's `ConfigName` case-insensitively on **164 of 164** classes
  that declare it (the record spells the name table's case: `config(user)` -> `User`);
* the second names array follows `class_categories` on **984 of 984** -- root-first ancestors, an own
  `showcategories(...)` removes a name, an own `hidecategories(...)` appends (duplicates kept); 39 classes
  declare `hidecategories` and 6 `showcategories`, all inherited/negated as the rule says;
* the reference is `Within`: the `Object` import/export on all 984, 0 classes declaring `within` are among
  them.

The writer (`apply_class_group_edits`, `parse_class_group`, `class_group_bytes`, `class_group_tables`,
`class_group_name_index` in `tools/uscript-package.py`) now admits the three words in `uncompiled_edit_problem`
and rewrites the group in place after checking the shipped bytes against the old declaration. Measured
(`tools/build.sh --target hybrid --emit --edit`, every stage PASS, manifest 17 identical + 1 expected edit,
nothing boots): `Engine/Player` `config(User)` -> `config(System)` 3,090,635 -> 3,090,636 and ->
`config(ProbeCfg)` 3,090,635 -> 3,090,654 (names 10,406 -> 10,407); `Engine/Sound`
`hidecategories(Object)` -> `hidecategories(Object,Lighting)` 3,090,635 -> 3,090,645; `Engine/FinalBlend`
`showcategories(Material)` -> `showcategories(Object)` 3,090,635 -> 3,090,634. `ClassFlags` is not written:
the 407 classes declaring `config(...)` split 406/1 on bit 0x4 while 1,155 non-declaring classes also carry
it. **What remains open:** the 662 classes whose closing group is not located (427 with a run the rule does
not place, 235 with none) refuse these edits by name; a fresh name is appended as the declaration spells it
lowercased; an `extends` change was refused here (`dependsOn(...)` and a `within X` change compiled at that point; both
an `extends` change and a `dependsOn` outside the chain compile in the update at the end of this entry). Also measured: a raw latin-1 `--edit` file
reads through `tree_texts`' latin-1 fallback (`Engine/CacheManager` +`editinlinenew`, 3,090,635 -> 3,090,650,
`ClassFlags` 0x11A -> 0x111A).

**Updated 2026-12-17:** the declaration rule also locates the group on **673 of the 1,152 `no-parse` runs**
(1,657 of 2,319 located; 0 ambiguous), and `class_config_expected` (nearest `config(NAME)` in the class chain,
else `System`) is the rule for the classes declaring none (`ConfigName` agreement **1,657 of 1,657**; 348
declare a `config(NAME)` word and agree case-insensitively), so **adding or removing a `config(...)` word
compiles** (measured: `Engine/Player` -`config(User)` 3,090,635 -> 3,090,619; declaration-rule rows
`Engine/PlayerInput` `config(User)` -> `config(System)` 3,090,636 and `Engine/LevelInfo` +`config(ProbeCfg)`
3,090,670, names 10,406 -> 10,407). `safereplace`/`instanced` are modelled; see U75.



**Updated again 2026-12-17 (dependency array, `within`, `dependsOn`):** the closing group's first names array
is the deduplicated ancestor package chain, own package first (`class_dependencies`): **1,657 of 1,657**
located rows (`deps_ok` column; order included), and `within_inherited` records the nearest ancestor's
declared `within` (7 class texts declare one). `Within` edits compile: `Engine/LevelInfo` +`within Actor`
moves the group ref `-3 (Object)` -> `2 (Actor)` at an unchanged 868-byte payload (`Engine.u` 3,090,635 ->
3,090,648, manifest 17 identical + 1 expected edit); removing `within PlayerController` from `PlayerInput`
is refused by the emitter because its bodies lose the outer class's members (stage 6 FAIL). `dependsOn(...)`
compiles when every named class's package is already in the chain: `Engine/Mutator` `DependsOn(GameInfo)` ->
`DependsOn(CacheManager)` gives 3,090,643 (text only); `DependsOn(SGPlayerInput)` was refused at that point
(`stargategame` outside `Engine`'s chain; it appends the package in the update below). `extends` changes
compile in the update below.

**Updated again 2026-12-17 (all 2,319 located):** the last 662 classes locate by two stops, each still
checked against the four declaration rules: `defaults-start` (324 -- the block start
`inventory/class_defaults_per_class.csv` publishes, where `class_record_bound.csv`'s stop fell 3-19 bytes
short) and `payload-terminator` (338 -- no defaults buffer: the class payload ends on the single `00`
tag-block terminator and the group ends one byte before it; the 331 `empty-block` misses plus all 7
`contradicted` classes, so those 7 were a defaults start on a payload with no block). The artifact is
**2,319 rows** (984 tail-run, 673 declaration-rule, 324 defaults-start, 338 payload-terminator), 0
`no-parse`, `ConfigName` 407 of 407 declaring classes and categories / `Within` / dependencies 2,319 of
2,319. Measured through `tools/build.sh --target hybrid --emit --edit` (every stage PASS, manifest 17
identical + 1 expected edit, nothing boots): `Engine/AnimNotify` `hidecategories(Object)` ->
`hidecategories(Object,Lighting)` (payload-terminator) `Engine.u` 3,090,635 -> 3,090,645 (class payload
96 -> 97, text 247 -> 256); one build with `Engine/PlayerStats` `config(Stats)` -> `config(User)` and
`Engine/Material` `hidecategories(Object)` -> `hidecategories(Object,Lighting)` (both defaults-start) and
`Engine/StreamTag` `within Stream` -> `within StreamBase` (payload-terminator) gives 3,090,648 (4 payloads
resized, 36 pairs moved by the text's length). `config`/`hidecategories`/`showcategories`/`within` edits now
compile on all 2,319; `extends` and a `dependsOn` target outside the chain compile in the update below.

**Updated again 2026-12-17 (fresh-category name and cross-package `within`, both through a build):** a fresh
category name is appended and lands in the record's list: `Engine/Sound` `hidecategories(Object)` ->
`hidecategories(Object,ProbeCat)` appends the name (`probecat`, names 10,406 -> 10,407), grows the list
`Object` -> `Object probecat`, the group 7 -> 10 bytes and the class payload 108 -> 111 (`Engine.u`
3,090,635 -> 3,090,661; its `ScriptText` 1,563 -> 1,572; every other payload byte-identical, 3,842 pairs
exact, manifest 17 identical + 1 expected edit). A `within` target in another package the edited package
neither imports nor names appends both import rows: `Engine/AnimNotify_DestroyEffect` +`within StargatePlayer`
(`StargateGame`) appends names `stargategame`, `StargatePlayer` (10,406 -> 10,408) and imports 120 -> 122 (a
`Package` row outer 0 and a `Class` row outer -121), moves the group ref -3 (`Object`) -> **-122**
(`StargatePlayer`), group 7 -> 8 bytes, class payload 103 -> 104, `ScriptText` 203 -> 225 (+22), `Engine.u`
3,090,635 -> 3,090,718; every other payload byte-identical, 3,842 pairs exact, manifest 17 identical + 1
expected edit. Both were deterministic across two runs; nothing boots. `extends` was the one refused
class-declaration edit then; it compiles in the update below.


**Updated again 2026-12-17 (`extends`, a `dependsOn` outside the chain, and the closing-group cascade):**
a class declaration's `extends` now compiles into the record `super` and the `Class` payload front's slot 0
(measured: both agree on all 2,310 non-root classes, 0 mismatches; a base in another package appends its
`Package`/`Class` import pair and shifts the `ClassFlags` dword / closing-group offsets by the front's width
change), and `plan_class_edits` diffs `class_group_expect_v` / `class_flag_expected` between the shipped
chain and the chain with each edit's declaration substituted so every descendant whose inherited
`ConfigName`, categories, `Within`, dependency array or `ClassFlags` moves is rewritten from
`--group-cascade` / `--flag-cascade` rows (`--super-edits` gives stage 5 the new ancestor walk for bodies).
A `dependsOn(...)` target outside the chain appends its package to the dependency array (a writer's rule; no
shipped class measures one, and a target declared in two packages with neither in the chain is refused by
name). Measured through `tools/build.sh --target hybrid --emit --edit` (every stage PASS, nothing boots):
`Engine/AnimNotify_DestroyEffect` `extends AnimNotify` -> `extends Actor` gives `Engine.u` 3,090,635 ->
**3,090,627**, `super` 374 -> **2**, class payload 103 -> 101, categories `Object` -> [], exactly 2 payloads
differing; the same class -> `extends StargatePlayer` gives names 10,406 -> **10,409**, imports 120 ->
**122**, `super` **-122**, deps `Engine stargategame Core`, `ConfigName` `System` ->
**`Tweak_Misc_StargatePlayer`**, `Engine.u` -> **3,090,734**, the same sha256 on three runs
(`749bf6799b7c7d03...`); `Engine/PlayerController` `DependsOn(Interactions)` -> `DependsOn(StargatePlayer)`
gives names 10,406 -> **10,407**, deps `Engine Core` -> `Engine Core stargategame`, class payload 14,205 ->
14,208, 512 Function and 19 State pairs moved, `Engine.u` -> **3,090,658**; `Engine/GameInfo`
`config(Tweak_MP_GameModes)` -> `config(ProbeGameCfg)` cascades its `ConfigName` to its **8** `StargateGame`
descendants (`StargateGame.u` 3,031,678 -> **3,031,696**, names 8,029 -> 8,030, exactly 8 Class payloads
differ; `Engine.u` -> **3,090,648**; manifest **16 identical + 2 expected edits**), and `Engine/PlayerStats`
`config(Stats)` -> `config(User)` now rewrites its descendant `PlayerStatCache` to `User` as well (`Engine.u`
3,090,634). Remaining refused: a middle removal from the name table (an appended tail name an `--edit` removal releases
now pops, U77), a `dependsOn` target in two packages with neither in the chain; a class rename compiles and
an add-then-remove returns the shipped package byte for byte (U77, measured 2026-12-17).

## U75. An inherited class modifier word's change -- answered: the rule reproduces 2,204 of 2,204 and the cascade is written (measured 2026-12-17)

`safereplace` 0x40 and `instanced` 0x200000 are inherited `ClassFlags` words (`Engine.Texture`'s 12-class
subtree and `GUI.GUI`'s 236-class subtree carry them; the mask is 0xCE07F5B and the rule agrees on 2,204 of
2,204 located records), and `dontcollapsecategories` is only `collapsecategories`'s negation (clears 0x2000)
because its one declaring class also declares `safereplace`. An inherited word's change moves every descendant
that does not spell the word itself, across packages: `Engine.Texture` 11 (4 `Engine`, 7 `Fire`),
`Engine.TexModifier` 1 (`TexMatrix`), `GUI.GUI` 235 (138 `GUI`, 97 `StargateMenus`). The writer rewrites only
the edited class's dword and `--only` compiles only its package, so `changed_flag_descendants` enumerates the
moved descendants and `apply_class_flag_edits` refuses such an edit by name (`Engine/Texture` -`safereplace`
fails stage 6 `repack` rc=1 naming 11 descendants in engine, fire). **What was open at this point:** the cascade itself
(rewriting the affected packages' dwords in the same build) and an `extends` change, both written below
(`within X` and `dependsOn(...)` compile since U74's last update). The `Engine.TexModifier` -`noteditinlinenew` build that opened
`TexMatrix`'s expectation gap is corrected in `docs/COMPILE.md`. An edit of an **own** word (e.g.
`abstract`) or a change to a word a descendant spells itself moves nothing and still compiles.


**Updated 2026-12-17:** `within X` and `dependsOn(...)` class declaration edits compile (U74's last update);
the cascade and an `extends` change compiled in the updates below.

**Updated again 2026-12-17 (the cascade is written):** `tools/uscript-package.py --flag-cascade-plan
PACKAGE/CLASS=FILE` runs `changed_flag_descendants` against the edit file's declaration and the shipped
`mods` (`inventory/class_decl_words.csv`), prints the moved descendants' packages and writes their
`(old_bits, new_bits)` rows (`--flag-cascade-out`); `tools/build.sh` adds those packages to the touched /
`--only` set and the expected-diff list and passes `--flag-cascade` to stage 6, where `rebuild_package`
rewrites each descendant's `ClassFlags` dword at its `flags_pos` (bits outside `CLASS_FLAG_MASK` preserved)
after checking the shipped dword against `old_bits`. `apply_class_flag_edits` accepts a moved descendant only
when the plan carries its exact bit pair and still refuses without the plan; `--check` drives the plan, the
CSV loader and the own-bit empty case on a synthetic chain. Measured through `tools/build.sh --target hybrid
--emit --edit Engine/Texture=...` (`-safereplace`; every stage PASS, manifest **16 identical + 2 expected
edits**, nothing boots): the plan names `Engine Fire` and 11 rows; `Engine.u` 3,090,635 -> 3,090,621
(`Texture` 0x152 -> 0x112, 4 Engine descendants moved), `Fire.u` 15,474 -> 15,474 bytes (7 Fire descendants
moved); the built-vs-shipped diff is exactly the 12 Class payloads plus `Texture`'s `ScriptText`, and all 11
descendants read back at their `new_bits`. `GUI.GUI` -`instanced` (235 descendants) is measured through a
build in the update below. **What remained open at that point:** an `extends` change and a `dependsOn` target in a package outside the
chain (U74); both compile in U74's last update.

**Updated again 2026-12-17 (`GUI.GUI` -`instanced` through a build):** removing `instanced` from `GUI/GUI`'s
declaration runs the cascade plan over **235** descendants (138 `GUI`, 97 `StargateMenus`) and the build
(`tools/build.sh --target hybrid --emit --edit`; every stage PASS, manifest **16 identical + 2 expected
edits**, deterministic across two runs, nothing boots) rewrites `GUI.GUI` `ClassFlags` 0x201013 -> **0x1013**
(unchanged 92-byte payload), **139** Class payloads in `GUI.u` (the class + 138 descendants) and **97** in
`StargateMenus.u` (0x200000 cleared; descendants 0x201012 -> 0x1012). `GUI.u` 658,290 -> **658,278** (-12, the
removed line; its 5 class-level Functions after it shift line -1 and pair -12; 795 pairs exact / 0 differ),
`StargateMenus.u` 285,884 -> **285,884** bytes; the built-vs-shipped diff is exactly the 139 + 97 Class
payloads, the 5 Functions and `GUI`'s `ScriptText`. `extends` compiles in U74's last update.

**Updated 2026-12-17 (later):** the class record chain now places all 2,319 classes (the 115 it lacked are read from `class_prefixes.csv`'s `prefix_end` and `class_group_rule.csv`'s closing-group `stop`), so the modifier-word rule and the sixteen-zero witness cover **2,319 of 2,319** located records (`class_decl_words.csv` every `flags_ok` yes, witness unique 2,319; `docs/COMPILE.md`, U67).

## U76. Which Epic build the engine was cut from, and what `ENGINE_VERSION` 4236 counts — answered: 3236 or just after, before 3270; 4236 is most likely 3236 + 1000 (measured 2026-12-18)

**The question.** The start-up log site `0x0005ac42` pushes `4236`, `130` and `4` into `Version: %i (%i.%i)`
(`inventory/engine_lineage.csv`). Epic's published UE2 and UE2.5 builds end at 3369, so 4236 is not one of them. The page
used to bracket the drop at 3323 or later, from UnrealWiki's feature dates.

**The answer.** Seven consecutive Windows patches of UT2004 were compared with the game (`tools/lineage-build-bracket.py`,
`inventory/lineage_build_bracket.csv`, `docs/ENGINE_LINEAGE.md` §3). The game has 9 of the 16 strings and 37 of the 50 package
names 3236 added, and nothing 3236 removed. It has 0 of the 22 strings 3270 added. So the drop contains 3236 and not 3270.
The old bracket is withdrawn: the library it was dated by ships in the 3204 patch already.

**What stays inferred.** That 4236 is 3236 plus a licensee offset of 1,000: the arithmetic fits and no source states it. The
drop may also be an unpublished build between the two patches.

**Package versions.** The `.u` files of 3236 and 3270 are version 127, and those of 3323 to 3355 are 128. The game's are 128 / 4
(`UPreview.u`) and 130 / 4 (the other seventeen). A drop that wrote 127 makes both steps Perception's own, which
is an inference from the bracket.

## U77. A class declaration's name, the name-table tail and a carried scriptless pair — answered: a class rename compiles and an edit round trip is byte-identical (measured 2026-12-17)

**The question.** The change loop refused a class rename, a middle removal from the name table stayed refused,
and an add-then-remove round trip left the appended names in the table (the inline-`struct` row stood 42 bytes
above the shipped `IpDrv.u` with 448 names) and, once the names were popped, two carried `Function` payloads
kept the edited line's text position.

**The answer.** `tools/uscript-package.py`'s `apply_class_name_edits` writes the export record's `name` index
and the fifth (last) value of the Class payload front `[Super][0][ScriptText][Children][Name]`; the new
spelling reuses a name-table entry or is appended with the **old entry's flags word** (`Fire` class names read
`0x4070010`, not the modal `0x70010`), and another class's text or an import row naming the old spelling
refuses the rename by name. `pop_names_removed` pops the table's tail while each entry is a token the edit
removed from the class text and `name_unreferenced` still agrees nothing records, imports or texts it (pending
defaults names never appear in the text and are never candidates); only the tail can go -- a middle entry
would renumber every later name index and stays refused. The carried branch of the Function loop now rewrites
the `(line, character)` pair from the new text for the `scriptless` payloads a `--drop`/cut carries (their
`place_payload` path is disabled by `dropped_set`).

| measurement (`tools/build.sh --target hybrid --emit --edit`, every stage PASS, nothing boots) | result |
|---|---|
| `Fire/IceTexture` `class IceTexture` -> `class IceTextureX` | `Fire.u` 15,474 -> **15,495**, names 173 -> **174**, export 81 name index 19 -> **173**, Class payload 92 -> **93**, 2 payloads differ (`Class` 81, `ScriptText` 11), manifest 17 identical + 1 expected edit |
| renamed back against the built file as base | **15,474**, sha256 `df7a73d4...` = the shipped `Fire.u` byte for byte |
| `IpDrv/MasterServerClient` `QueryData` +`var() int ProbeZed;` then removed on the built file | 83,120 -> **83,186** (names 446, exports 535) -> **83,120** (names 445, exports 534), sha256 `669c831b...` = the shipped `IpDrv.u` byte for byte |
| `IpDrv` `Stop` / `LaunchAutoUpdate` pair after the round trip | (76, 1373) / (77, 1410) -> the shipped (75, 1351) / (76, 1388) |

**What stays refused.** A middle name-table removal, and cross-package importers or texts that name a renamed
class (the 18 packages import only `Core`, `Engine` and `Gameplay`, measured, so `Fire` and `IpDrv` classes
have no importer). `docs/COMPILE.md` and `docs/L1_READINESS.md` carry the tables and the `--check` fixtures.

**2026-12-17: a middle name-table removal compiles.** `tools/uscript-package.py`'s `collect_name_sites` walks every
name-index site a package carries (tables, fronts, property Categories, class closing groups, `Enum` entries,
defaults tags/struct names/`Name` array elements, stored-script name operands, state label tables; **228,443
sites over the 18 packages, 0 unread**), and `prune_names` removes the unreferenced names a drop or edit
released wherever they sit, shifting every later name index through that walk. Measured through
`tools/build.sh --target hybrid --emit` (every stage PASS, manifest 17 identical + 1 expected edit, nothing
boots): the inline-struct member add-then-remove round trip returns the shipped `IpDrv.u` **byte for byte**
(83,120 bytes, sha256 `669c831b...`); `--drop IpDrv/TcpLink.var:SendFIFO` gives 83,120 -> **83,014** (removed
name index 283, 381 export name indices moved); removing `MD5UpdateData.Guid` by `--edit` gives 83,120 ->
**83,061** (index 233 removed, a defaults tag 248 -> 247). What still stays refused: a shift that would change a
compact index's width, and cross-package importers or texts of a renamed class. `docs/COMPILE.md`'s closing
section and `docs/L1_READINESS.md` carry the tables.


**2026-12-17: a class rename cascades to an importing package that names it only in an import row.** Another
package that imports the class holds the old spelling in its own name table (the class import's `name` field).
`tools/uscript-package.py`'s `plan_rename_cascade` (`--rename-cascade-plan`, in `tools/build.sh`'s plan step)
and `apply_import_renames` (`--rename-cascade`, stage 6) replace that entry in place when the importer's class
texts never spell the identifier and the import row is the entry's only site: **99 of 503** foreign
class-import targets (394 refused for an importer text that spells it, 10 for 2-15 other sites on the entry).
Measured through `tools/build.sh --target hybrid --emit --edit Sharpeffects/SE_HOL_BurnLoop=FILE`: every stage
PASS, manifest 16 identical + 2 expected edits, `StargateContent.u` 1,743,988 -> 1,743,989 (index 3649 renamed
in place, imports and payloads identical, every export offset +1), `Sharpeffects.u` 365,841 -> 365,864, two runs
the same sha256; `Engine.Actor` refused naming 12 importer packages. Still refused: an importer text that spells
the old identifier (text rewrite + compiled name operands), and the renamed package keeps its old name entry
(the prune walk cannot key a renamed class's closing group). `docs/COMPILE.md`'s closing section carries the
tables.


**2026-12-17 (later): an importer's class text that spells the class is rewritten, and the old name entry is
pruned.** `rewrite_rename_text` (through `tools/uscript-lex.py`) rewrites `ident` tokens equal to the old
spelling and `quoted` tokens (`class'Old'`, `IsA('Old')`) in the importer's class texts; double-quoted strings
are refused (`rename_stray_strings`, 27 importer-target pairs) and another name-index site refuses (363
pairs); `apply_import_text_rewrites` writes the text payload and feeds `new_texts` so pairs rederive, while
the in-place import rename keeps compiled name indices resolving. `plan_rename_cascade` refuses an owner
package whose own other class text names the class (`Fire.FractalTexture`: its three subclasses).
`class_group_alias` lets `collect_name_sites` key a renamed class's closing group, so the old name entry is
pruned, and `prune_names` refreshes the recorded `written` bodies and `defaults_written` streams it shifted
(the read-back previously rejected a shifted stored-script operand and two shifted defaults streams).
`class_name_alias` makes the renamed package's own body and text lookups use its shipped class name.
Measured (`tools/build.sh --target hybrid --emit --edit UWindow/UWindowListBox=$WORK/ren/UWindowListBoxX.uc`,
every stage PASS, manifest 15 identical + 3 expected, two runs the same sha256): `UWindow.u` 652,275 ->
**652,277** (names 1388 -> 1388, old index 438 removed, export 218), `UDebugMenu.u` 402,839 -> **402,841**
(`extends UWindowListBox;` -> `extends UWindowListBoxX;`), `UPreview.u` 734,635 -> **734,639** (var, cast and
quoted literal); `Sharpeffects/SE_HOL_BurnLoop` -> `SE_HOL_BurnLoopX` now gives `Sharpeffects.u` 365,841 ->
**365,843** (old entry at 349 gone, new at 855) with `StargateContent.u` 1,743,989 unchanged. Census: 503
targets, 452 importer-target pairs spell in tokens (3,363 tokens), 334 targets spell, **110 newly writable**
of 181 writable. Still refused: an owner's other class text, a double-quoted string, another name-index site,
a width-changing shift, `Engine.Actor`. `docs/COMPILE.md` carries the tables and the `--check` fixtures;
nothing boots.


**2026-12-17 (later): an owner package rewrites its own other class texts on a rename, and a width-crossing
prune keeps the entry.** `plan_rename_cascade` writes an owner row (`package == owner`) when the renamed
class's own package's other texts spell it and they rewrite cleanly (`rewrite_rename_text`; a double-quoted
string naming the class refuses, 87 import targets); `apply_import_text_rewrites` rewrites the owner's other
texts at stage 6 and leaves the renamed class's own text as the edit wrote it; `apply_class_name_edits`
admits them (`allow_text_rewrite`). `prune_names` now keeps a candidate whose removal would move a later name
index across a compact-index width boundary (63/64, 8191/8192) instead of refusing the whole prune
(`name_prune_kept_width`). Measured: `Fire/FractalTexture` -> `FractalTextureX` gives `Fire.u` 15,474 ->
**15,502** (old entry 27 kept -- a site holds 64; `FractalTextureX` at 173; the three subclass texts
rewritten) and `Editor.u` 457,514 -> **457,516**; two runs the same sha256; renaming back returns the
shipped **15,474** / **457,514** bytes (`df7a73d4...`, `b2c2608b...`); `Editor/BrushBuilder` -> `BrushBuilderX`
(owner row only) gives 457,514 -> **457,547** with 10 subclass texts rewritten. Census: 2,319 classes, 866
own-package other texts name a class, **801** rewriteable; of 503 import targets **383** are writable (was
181; 202 newly), 363 still refused for another name-index site, 87 for an owner string, 27 for an importer
string. `docs/COMPILE.md` carries the tables and `--check` fixtures; nothing boots.


**2026-12-18 (later): string literals are left alone and a shared name index is split into class references
and an append.** A double-quoted string is a NUL-terminated `str` operand in the shipped script bytecode
(`tools/uscript-dis.py` `_spans_with_op`), not a name-table entry, and a compiler leaves strings alone, so
`rename_stray_strings` no longer blocks an owner or importer rename (the `--check` fixture `log("Probe")` is
admitted with the string unchanged). `split_import_name_sites` classifies the sites naming an importer's
class entry: the class import row's `name` and another import row's `class` field whose `class_package` is
the owner are **class references** and are renamed in place when they are every site (`Engine.Combiner`:
`Engine.u` 3,090,635 -> 3,090,635, `StargateGame.u` 3,031,678 -> 3,031,690, manifest 16 + 2); an export
name, category, closing-group value, defaults tag, script operand or an import `name` of another class is
**unrelated**. When unrelated sites share the entry and the importer text never spells the old identifier,
the writer appends or reuses the new spelling and moves only the class references (`GUI.GUI` ->
`GUIClassTmpX`: `GUI.u` 658,290 -> 658,131, `StargateMenus.u` 285,884 -> 285,903, append mode, 16 + 2;
`GamePlay.SP_Trigger` -> `SP_TriggerTmpX`: `GamePlay.u` 334,722 -> 334,670, `StargateContent.u` 1,743,988
-> 1,744,012, 16 + 2); every build PASS, nothing boots, two runs the same sha256. Census: 503 foreign
class-import targets, **430 writable** (428 in place, 2 append), 73 refused for a shared name index whose
importer text spells the old identifier (`Engine.Actor` among them); a width-crossing prune still keeps the
entry. `docs/COMPILE.md` carries the tables and `--check` fixtures.


**2026-12-18 (later): a shared name index whose importing text spells the old identifier compiles too.**
The refusal was a token-classification gap, not a format one: `tools/uscript-package.py`'s
`_class_ref_marks` marks only class references in a text (a type in `var`/`local`/parameter/return,
`array<X>`/`class<X>`, `extends`/`within`, a one-argument cast by the emitter's own arity rule, `class'X'`,
`X'Name'`, `X.default`/`X.static`) and `rewrite_rename_text` rewrites only those; member accesses,
same-spelled variables/members/calls, quoted state/name strings, inline enum/struct names and comments or
strings stay as written. An owner package that shares its own class's old name entry now appends the class's
new entry and leaves the old one for the other export/import, recording it as a prune candidate. The census
(`tools/rename-cascade-census.py`, `inventory/rename_cascade_census.csv`: **503 targets, 0 refused -- 428
inplace, 28 append, 47 mixed**; 75 targets share an entry, 9,545 class tokens rewritten beside 9,298
unrelated tokens, 52 owner packages share the old entry; corrected below: 170 when payload and group
sites count) replaces the 430/73 split. Measured through
`tools/build.sh --target hybrid --emit --edit` (every stage PASS, manifest 16 identical + 2 expected,
nothing boots): `Engine/Speech` -> `SpeechX` (`Engine.u` 3,090,635 -> 3,090,651, `StargateGame.u` 3,031,678
-> 3,031,717), `Engine/AmbientSound` -> `AmbientSoundX` (`Engine.u` 3,090,635 -> 3,090,657, `GamePlay.u`
334,722 -> 334,750) and the mixed `Engine/SVehicle` -> `SVehicleX` (`Engine.u` 3,090,635 -> 3,090,656,
`StargateGame.u` 3,031,678 -> 3,031,700, `StargateVehicles.u` 498,874 -> 498,875; manifest 16 identical + 2
expected, 3 expected on SVehicle). The prune still keeps a name entry whose removal would change a compact


**2026-12-18 (later): 30 of the 503 imports name a class the owner does not export, the width residue is
171 targets, and Engine.Actor builds.**`tools/rename-cascade-census.py`'s `hit` lookup showed **30 of the
503 targets** name a `Class` the owner package carries no export of -- Core's 21 native class names
(`ArrayProperty`, `BoolProperty`, `Class`, `Enum`, `State`, `Struct`, `TextBuffer` ...) and Engine's 9
(`Font`, `Level`, `Mesh`, `MeshAnimation`, `Model`, `NetConnection`, `StaticMesh`, `VertMesh`, `Viewport`),
all of them `Class` imports whose import row was planned writable before; they are now `refused:no-export`,
so the census reads **503 targets, 473 writable (406 inplace, 26 append, 41 mixed), 30 refused**. It also
records `old_index` (the owner's name index for the class) and `width_cross` (1 when removing that entry
would change a site's compact-index width): **171 targets** carry a width-crossing old entry, **124** of
them with no other site naming it (the entries `prune_names` keeps, `name_prune_kept_width`; corrected
below: 122 shared, 49 clean). `Engine/Actor`
-- the refusal every earlier section named (12 importers, 852 class tokens, 129 Engine texts, its name entry
shared) -- builds through `tools/build.sh --target hybrid --emit --edit` (every stage PASS, manifest 5
identical + 13 expected, nothing boots). The census is still the planner's admission, not a build of each
target.
index width, and a census row is the planner's admission, not a build of each target.


**2026-12-18 (later): three more rename cells build, both blind spots of the census fixed.** A built
`StargateGame/TransportRings` -> `TransportRingsX` rename (`StargateGame.u` 3,031,678 -> **3,031,705**, names
8,029 -> **8,030**) kept the old name entry 342 for seven property-Category payload sites in the owner
package (`Height`, `SpawnRoster`, `bEnabled`, `bEmergeFromGround`, `SpawnScript`, `TeamIndex`, `ToggleTag`)
and appended `TransportRingsX` at 8,029, although `owner_shared` read 0 and `width_cross` 0. `_owner_shared`
now counts every site in the owner's `collect_name_sites` walk except the renamed `Class` export's own
`name` field and its own Class-front value (`--check` has four fixtures): **owner_shared 170 (was 52; 118
targets flip 0 -> 1)**; of the 171 width-crossing targets **122** are also shared and **49** have no other
site naming the old entry (the clean width-only bucket is 49, not 124; the previous note's 47 of 171 is
122). A new `owner_decl` column ties each row to the owner's declaration: `export` on all 473 writable rows;
the 30 refused split **25** with an owner `Class` import row (Core's 17 native classes, Engine's 8:
`Font`, `Level`, `Mesh`, `MeshAnimation`, `Model`, `NetConnection`, `StaticMesh`, `Viewport`) and **5**
named in neither table (Core `DelegateProperty`, `Package`, `Property`, `State`; Engine `VertMesh`).
Three renames in one `tools/build.sh --target hybrid --emit` run (`Engine/MapList`, `Engine/PathNode`,
`StargateGame/TransportRings`) pass every stage, manifest **14 identical + 4 expected**: `Engine.u`
3,090,635 -> **3,090,684** (names 10,406 -> 10,408; old MapList 1665 kept for `Function MapList`, MapListX
10,406; PathNode 5,215 kept, PathNodeX 10,407), `StargateVehicles.u` 498,874 -> **498,919** (names 1,848 ->
1,850; old PathNode 1,773 and TransportRings 1,199 kept for their `ObjectProperty` exports; new entries
1,848 and 1,849), `StargateContent.u` 1,743,988 -> **1,743,991** (names 6,970 unchanged; entry 4,207 renamed
in place); nothing boots. Ten of the 473 writable targets are built across the page's sections.


**2026-12-18 (later): all eleven census cells build, and the 30 refused targets refuse through the planner.**
`tools/rename-cascade-census.py --check` prints the eleven `(width_cross, owner_shared, mode)` cells of the
473 writable rows (251 `0/0/inplace`, 2 `0/0/append`, 1 `0/0/mixed`, 41 `0/1/inplace`, 1 `0/1/append`, 6
`0/1/mixed`, 44 `1/0/inplace`, 5 `1/0/mixed`, 70 `1/1/inplace`, 23 `1/1/append`, 29 `1/1/mixed`) and fails a
writable row whose `width_cross`/`owner_shared` is outside 0/1. One `tools/build.sh --target hybrid --emit
--edit` build per unbuilt cell (every stage PASS, nothing boots): `GamePlay/Drowned` -> `DrownedX`
(`0/0/append`; `GamePlay.u` 334,722 -> 334,724, `StargateGame.u` 3,031,678 -> 3,031,693; 16 identical + 2
expected), `Stargateeffects/BloodHit` -> `BloodHitX` (`0/0/mixed`; `Stargateeffects.u` 131,482 -> 131,484,
`StargateContent.u` 1,743,988 -> 1,743,989, `StargateGame.u` 3,031,678 -> 3,031,693, `StargateVehicles.u`
498,874 -> 498,875; 14 identical + 4 expected), `StargateMenus/InGameScoreboard` -> `InGameScoreboardX`
(`0/1/append`; `StargateMenus.u` 285,884 -> 285,908, `StargateGame.u` 3,031,678 -> 3,031,703; 16 identical +
2 expected) and `GamePlay/TriggerLight` -> `TriggerLightX` (`0/1/inplace`; `GamePlay.u` 334,722 -> 334,742,
`StargateContent.u` 1,743,988 -> 1,743,990; 16 identical + 2 expected); all four repeated with the same
sha256s. The 30 `refused:no-export` targets (25 `owner_decl` `import`, 5 `none`) handed to `plan_class_edits`
(the call `tools/build.sh`'s `--flag-cascade-plan` makes) all 30 raise `<pkg>/<class> names no shipped
class in inventory/class_decl_words.csv`; none is admitted. Fourteen of the 473 writable targets are built
across the page's sections now; the census is still the planner's admission.

**2026-12-18 (later): the planner admits every census target, row for row.** `tools/rename-cascade-census.py
--plan-sweep` (`make rename-cascade-plan`, `inventory/rename_cascade_plan.csv`, `--check` in `make ci`) hands
all 503 census targets to the build's own plan step with a real declaration edit: **473 of 473 writable
targets admitted**, planned mode, importer count and owner-text count equal to the census row on **503 of 503**
rows; **30 of 30 refused** raise at `plan_class_edits` naming `no shipped class in inventory/class_decl_words.csv`.
None of the 30 names is a `Class` export in any package (`inventory/classes.csv`, 0 of 30); 25 sit as owner
`Class` import rows with `package=-1`/`outer=-1` (engine-native names), 5 in neither table. The planner caches
its per-package name-site walk and class texts and pre-filters importer texts, so a full sweep is ~2 minutes.
The census is now an admission the planner actually makes; 14 of the 473 built end to end remain the built
subset.


**2026-12-18 (later): every census target is applied by the writer, not only planned.** The plan sweep admitted
473 of 473 writable targets but only fourteen had been built end to end. `tools/rename-cascade-census.py
--apply-sweep` (`make rename-cascade-apply`, `inventory/rename_cascade_apply.csv`, tied to the census row for row
by `--check` in `make ci`) runs the plan step then the stage-6 writer for every census row on a private copy of
the shipped text tree with that class declaration renamed (`class Old` -> `class OldX`): **473 of 473 writable
targets applied** (406 inplace, 26 append, 41 mixed), **1,300 packages written and changed**, every written
package re-parsed with the same export count as the shipped file, the owner exporting a `Class` named `OldX` and
every importer carrying a `Class` import row named `OldX` (`owner_ok`/`importers_ok` on all 473); the 30
`refused:no-export` rows raise at the plan step (`names no shipped class in inventory/class_decl_words.csv`) and
apply nothing. Byte totals over the 1,300 package writes: 1,928,554,056 -> 1,928,576,806. Three of the fourteen
end-to-end builds were re-derived from the sweep's own inputs and reproduce the same sha256s. Nothing boots; the
written packages are the disc experiment's input, and the sweep is a writer run per target, not a
`tools/build.sh` run (`docs/COMPILE.md` closing section).


**2026-12-20: an unshared class name renames in place, and a prune crossing a compact width narrows the
site.** The `Fire/IceTexture` row above (`15,474 -> 15,495`, names `173 -> 174`, Class payload `92 -> 93`)
and the `Fire/WetTexture` 15,495 line in `docs/COMPILE.md` were produced while `collect_name_sites` could not
locate the renamed class's closing group (`name_prune_unread: class-group 1`): the rename had grown the Class
payload front by one byte and `apply_class_name_edits` did not record `_front_delta`, so `prune_names` skipped
the package and the old entry stayed -- the earlier text attributed the keep to the width rule. Corrected:
`apply_class_name_edits` records the front delta, `prune_names` re-encodes a site that narrows across a 6-bit
boundary (64, 8192, ...) one byte shorter and re-lays the payload/defaults (`name_prune_width_shrunk`;
`--keep-payload-sizes` keeps the entry, `name_prune_kept_width`), and a class rename whose old entry nothing
else in the package names renames that entry **in place** (same index, same front, `names_renamed`) rather
than appending and pruning. Measured (`tools/build.sh --target hybrid --emit`, two edits, manifest 13
identical + 5 expected, repeat same sha256s): `Fire/WetTexture -> WetTextureX` gives `Fire.u` 15,474 ->
**15,476** (names 173 -> 173, `WetTextureX` at 22, only `ScriptText` resized 500 -> 501) and `Editor.u`
457,514 -> **457,515**; `Engine/PathNode -> PathNodeX` gives `Engine.u` 3,090,635 -> **3,090,640** (names
10,406 -> 10,406, `PathNodeX` at 5,215, four owner texts +1), `StargateGame.u` 3,031,678 -> **3,031,681**
and `StargateVehicles.u` 498,874 -> **498,892**. The round trip is still byte-identical: renaming
`Fire/WetTextureX` back against the built packages returns `Fire.u` **15,474** sha256 `df7a73d4857dd21e...`
and `Editor.u` **457,514** sha256 `b2c2608b5ab47f65...`, the shipped files. A shared or already-present
spelling still appends and releases the old entry; the census's `width_cross` now means the 171 targets whose
old entry sits where removal narrows a site.


**2026-12-21 (a rename back through `tools/build.sh` compiles, and the emitter reads a rebuilt base's class chain).**
A rename back is an edit on a class the shipped census does not name (`Engine/PathNodeX`), so the plan refused it
(`names no shipped class in inventory/class_decl_words.csv`) and the emitter refused two importer bodies that spell
the new name (`SGFormation.GetViewPointFor`, `GoauldDroneBot.NearestPathNode`) -- the receiver's ancestor walk
stopped at a class with no `classes.csv` row. `_edited_chain` reads the old declaration from the base System's own
text, and `_supplement_rows`/`_chain_supplement` add a chain row for a `Class` export the census does not name from
the export record's own `super` (0 rows on the shipped dump; `_CHAIN_EXTRA` survives the second `_chain()` call
`_all_class_names()` makes). Measured: the reverse build on the 2026-12-20 base gives every stage PASS, 7,222 bodies
walked with 0 not modelled and 0 refused, and **18 of 18 packages byte-identical to the shipped dump**
(`docs/COMPILE.md`, `docs/L1_READINESS.md`). A census-less class whose modifier words change still plans no
descendant cascade. *(Answered in the closing entry U78: the plan and writer read the base System's own class state.)*


## U78. A rebuilt base's renamed class leaves the cascade chain — answered: the plan's old state is the base System's own class texts

**Observed.** After a class rename (`Engine/PathNode` -> `PathNodeX`), a second round edit on the rebuilt base
names `Engine/PathNodeX`, which `inventory/class_decl_words.csv` and `inventory/classes.csv` do not carry. A
modifier-word change on it planned no descendant cascade (the planner walked the census chain to the shipped
`PathNode` spelling) and stage 6 refused its own dword (`the class record carries no located ClassFlags dword`).

**Answered (2026-12-21).** `tools/uscript-package.py`'s `_system_class_state(system)` reads every base
`Class` export's text through the same `class_declaration` rule and `_resolve_base_sup` links bases like
`class_base_key`; `plan_class_edits` uses it as the old state under `--dump`, and `apply_class_flag_edits`
scores a census-less class on it and locates the flags dword by the sixteen-zero witness. `--base-state SYSTEM`
reports the comparison: the shipped dump agrees with the census on **2,319 of 2,319** classes (0 differing in
words, within or super), the 2026-12-20 rebuilt base on 2,317 shared with 2 base-only, 2 census-only and 3
`super` differences. `Engine/PathNodeX` dropping `placeable` builds every stage PASS on that base (manifest 17
identical + 1 expected, `Engine.u` 3,090,640 -> 3,090,362, the three descendant dwords `0x216 -> 0x16`), the
rename back still gives 18 of 18 packages byte-identical to the shipped dump, and `make rename-cascade-plan`
reproduces byte-identically (`503 targets, 473 admitted, 503 agree`).

**What stays open.** A closing-group edit (`config(...)`, `hidecategories`, `within`, `extends`) on a
census-less class still refuses: `class_group_rule.csv` start/stop are census-keyed and no base-side group
locator exists yet (`docs/COMPILE.md` closing section).

**2026-12-21 addendum: the closing group is located on the base payload and the two builds run.** The
refusal above is answered. `tools/uscript-package.py` parses the closing group forward (self-delimiting),
locates it on a payload by the declaration rule (`locate_class_group_decl`), and reads the old state from the
base System's own class texts (`_system_class_state`) in the plan, `apply_class_group_edits` and
`apply_group_cascade`; `--base-groups SYSTEM` scores it: **2,319 of 2,319** classes located uniquely on the
shipped dump with their span equal to `inventory/class_group_rule.csv` (0 ambiguous, 0 unlocated), and 2,319
of 2,319 on the 2026-12-20 rebuilt base (census 2,317 agree, 0 differ, 2 census-absent). `PathNodeX`
`config(ProbeCfg)` + `hidecategories(ProbeCat)` builds every stage PASS (manifest 16 identical + 2 expected;
`Engine.u` 3,090,640 -> 3,090,735, `StargateContent.u` 1,743,988 -> 1,744,019), `extends Actor` builds
(3,090,615 / 1,743,980), and removing the words on the first output as the base returns the groups and every
non-text payload to the base bytes (`docs/COMPILE.md`). **2026-12-21 (later): those three residuals are closed.** A rewritten closing group records the name
entries it stops carrying as `prune_names` candidates (`_release_group_names`), the writer records the group
span it located for a class the census does not name (`class_group_spans`; `collect_name_sites` falls back to
it and then to the base System's declaration rule), and the old dependency array is the chain plus the old
declaration's `dependsOn` packages, so dropping the word drops the package. The removal round trip returns
`Engine.u` **3,090,640** (`00176954...`) and `StargateContent.u` **1,743,988** (`e0cb6bc4...`) -- the 2026-12-20
base byte for byte, names 10,408 -> 10,406 / 6,972 -> 6,970. `within Actor` on `Engine/PathNodeX` builds
(`Engine.u` 3,090,655, 4 cascade rows) and `dependsOn(GUIPage)` builds (`Engine.u` 3,090,673, `gui`
appended to the dependency array); each reverse returns the base bytes (`docs/COMPILE.md`).

**2026-12-21 (later): a rename composes with a closing-group, modifier and body edit in one run, and a
rebuilt base's renamed class is read through its shipped spelling.** On `IpDrv` (`tools/build.sh --target
hybrid --emit --edit`, every stage PASS, nothing boots): `UdpLink` -> `UdpLinkX` + `config(SGProbeCfg)` gives
`IpDrv.u` 83,120 -> **83,189** (`1cc9d812...`, 4 `cfg=sgprobecfg` cascade rows), + drop `native` gives
**83,136** (`1191fed8...`, 0 flag rows -- `InternetLink` re-supplies the word), and `UdpBeacon` -> `UdpBeaconX`
+ a longer log string in `BeginPlay` gives **83,159** (`0f694e81...`, pairs 99 exact / 0 differ / 12
shifted). `extends Actor` on `UdpLink` is refused at stage 5 for five descendant bodies that call the
`InternetLink` native the new base drops. Removing the config word on the 83,189 output as the base returns
the rename-only control byte for byte (**83,145** `3bd8e224...`), `sgprobecfg` pruned. That removal first
refused two descendant bodies: the tree carries `UdpLinkX.uc`, the emitter keyed text declarations by the
file stem while the census chain walked `udplink`, so `BindPort` (declared in the renamed class) lost its
return type. `tools/uscript-emit.py`'s `_rename_alias_rows` derives current -> shipped aliases from the base's
export records and `_alias_source_rows`/`_scope` apply them (0 rows on the shipped dump); the round trip then
writes 83 of 83 bodies, 0 refused. `docs/COMPILE.md` carries the tables.


**2026-12-21 (later): a second rename on a rebuilt base and a rename composed with every change-loop
flag.** The rename-back build above was one round of renames through the pipeline; the change loop's next
round is measured too. On the rename-only `IpDrv.u` (83,145, sha `3bd8e224...`) as the base,
`--edit IpDrv/UdpLinkX=UdpLinkY` gives `IpDrv.u` 83,145 sha `5f8b085f...` every stage PASS (14 ScriptText
payloads written, 5 changed, 0 payloads resized, pairs 64 exact / 0 differ), and renaming `UdpLinkX` back
to the shipped `UdpLink` returns **83,120** sha `669c831b...`, the shipped `IpDrv.u` byte for byte. A
rename also composes in one run with the three other change-loop flags: `--default-edit`
(`IpDrv/MasterServerUplink.MSUPropText='"Advertise Server X"'` -> 83,147 `fed11f8e...`), `--add`
(`IpDrv/UdpGamespyQuery.var:ProbeCounter=decl` -> 83,217 `bba129bd...`) and `--drop`
(`IpDrv/TcpLink.var:SendFIFO` -> 83,039 `2c7c5d0d...`), and across packages (`Fire/WetTexture` ->
`WetTextureX` with an `Editor` default edit -> `Fire.u` 15,476, `Editor.u` 457,508; with
`--drop Editor/BrushBuilder.var:ToolTip` -> `Editor.u` 457,428). The drop composition first failed the
drop's identity checks on the rename's own rows and then on the body map key (`body udplink.class.bindport
did not survive the drop`); `tools/uscript-package.py` records the run's `renamed_classes` map and reads
the written name table back through `_undo_renames` in `verify_identity` and `verify_ref_identity`, with a
`--check` fixture. `docs/COMPILE.md` carries the tables.


**2026-12-21 (later): a base change that drops a used ancestor refuses at the plan, and a body refusal names
the emitter's reason.** `extends Actor` on `IpDrv/UdpLink` was the residual refused at stage 5 by symptom.
`tools/uscript-package.py`'s `base_drop_dependents` now scores the drop in `run_flag_cascade_plan` (exit 2
before any emit): `IpDrv/UdpLink extends Actor` names 5 declarations over 7 descendant rows
(`ipdrv.internetlink`'s `ipaddrtostring`/`gamespygamename`/`gamespyvalidate`/`resolve`, `engine.internetinfo`'s
`getbeacontext`), while a chain-preserving base change (`IpDrv/TcpLink extends UdpLink`) still builds every stage
PASS (`IpDrv.u` 83,120 -> 83,113 sha `b7dd15be...`, two runs equal). `emit_residue_reasons` puts the emitter's
own `reason`/`why` on each `no emitted body` problem line (note cut 200 -> 400), and `tools/build.sh` prints the
planner's FAIL line it used to capture and drop. `docs/COMPILE.md` carries the tables.


## U79. A class text's `const` declaration is a `Const` export payload, and a value edit moves the payload and the bodies that substitute it -- answered (measured 2026-12-21)

**Observed.** The change loop refused an edit to a `const NAME = RHS;` declaration as "the edit changes text
outside any function/event body", and no writer rule read the owning class's `Const` export. The declaration
is a compiled record and the emitter substitutes its value at every use, so a value edit has to move both
the record and the bodies that read it.

**Measured (2026-12-21).** `tools/uscript-consts.py` (`make const-exports`, `inventory/const_exports.csv`,
`--check` in `make ci`) reads const declarations from the compiler's text (comments and inactive `#ifdef`
arms blanked) and scores every `Const` export: the payload is
`[0][0][Next][compact length][raw right-hand side][NUL]`, and the string is the declaration's right-hand
side **verbatim** between `=` and `;` -- leading whitespace included (`const QBTN_Ok=1;` carries `1`,
`const RF_Public       = 0x00000004;` carries ` 0x00000004`). **368 exports, 368 active declarations, 368
agree**; nine other `const` lines in the texts are eight commented-out declarations in
`GUI.MenuItemOverlay` and `Engine.PlayerInput`'s `MAX_BUTTONBINDINGS` inside an `#ifdefPC` arm.

**Answered.** `tools/uscript-package.py`'s `uc.const_edit_problem` masks the declaration span out of the
outside-a-body check and admits a value change only to a literal the emitter substitutes (`_consts_of`'s
number, quoted string or `vect`/`rot` constructor); an added or removed declaration is refused as a
record-set edit. `apply_const_edits` rewrites the payload after checking `Next` and the old text, resizing
and re-laying when the value's length moves (`--keep-payload-sizes` refuses a resize), and
`apply_var_edits` now triggers on a resolved-dimension change so a class-level `var ... [NAME]` gets its
new `ArrayDim`. `_const_admissible` limits the edit to a self-contained const: no other class in the
package or any other package's class text spells the name (a class declaring its own same-named const is
skipped) and every `[...]` use is inside a class-level `var` declaration -- **212 of 368** consts qualify
(160 referenced in their own class, 52 unreferenced there), **156** refuse (127 spelled elsewhere, 29 a
dimension outside a class-level `var`).

*Superseded in the closing paragraph: a parameter/local `ArrayDim` is rewritten and a mention resolves by
its nearest declarer -- **287 of 368** admitted, 81 refused.*

| measurement (`tools/build.sh --target hybrid --emit --edit`, every stage PASS, nothing boots) | result |
|---|---|
| `IpDrv/MasterServerUplink` `const MSUPROPNUM = 2;` -> `300` | `IpDrv.u` 83,120 -> **83,124** (`76343ae7...`), 12 exports differ: `Const` payload 8 -> 10, two `StrProperty` `ArrayDim` 2 -> 300, `ScriptText` 4,313 -> 4,315, 8 `Function` `TextPos` pairs +2; manifest 17 identical + 1 expected |
| reverse (`300` -> `2`) on that output | 83,120 sha `669c831b...`, the shipped file byte for byte |
| `Stargateeffects/RingTransportEmitter` `const DEFAULT_HEIGHT = 5000.0;` -> `25000.0` | `Stargateeffects.u` 131,482 -> **131,484** (`ea02f50a...`), 4 exports differ: `Const` payload 12 -> 13, `ScriptText` +1, `Initiate` and `Timer` recompiled with the new float; manifest 17 identical + 1 expected |
| reverse (`25000.0` -> `5000.0`) | 131,482 sha `d7dad2fa...`, the shipped file byte for byte |
| `GamePlay/PuzzleTrigger` `MAX_CORRECT_MOVER = 5` -> `6` | repack FAIL naming the dimension outside a class-level `var` |
| `StargateMenus/InGameScoreboard` `NumRows = 10` -> `11` | repack FAIL naming `Engine.u:xWeatherEffect` as the other package class that spells it |

**What stays open.** A const spelled in another class needs a cascade (refused, not written wrong); a
parameter/local/struct-member dimension needs those records rewritten (refused); adding or removing a const
declaration is a record-set edit; an expression-valued const has no byte oracle and the emitter does not
substitute it (refused); nothing boots -- a disc built from the written packages is the runtime stream's
instrument.

**2026-12-21, later: the parameter/local dimension is rewritten, a body bracket is the emitter's, and a
mention resolves to its nearest declarer -- 287 of 368 consts admitted.** Over the 368 `Const` exports,
**41** carry a `[...]` outside a class-level `var`: 36 only in a body expression, 2 body+`var`, 3 in a
function signature and a `var` (`Engine.XBoxPlayerInput.MaxFilterEntries`,
`StargateGame.TeamDeathMatch.NUMTEAMS`, `StargateVehicles.AlkeshBomber.ALKESH_NUMENGINES`), 0 in a
struct-member declaration. Of the 127 mentioned consts, 81 have a mentioner whose `Super` chain resolves
the name to the edited class and 46 resolve to another class's same-named const or to no const at all.
`tools/uscript-package.py`'s `apply_const_dim_edits` compares old/new `sig_child_specs` for a declaration
whose text is unchanged and rewrites the child record's `ArrayDim` only where it moved
(`_const_specs_dim_only`, `_const_sig_spans`); `_const_nearest_declarer` / `_const_nearest_index` walk the
mentioner's chain across packages (`ffr._parent`, nearest declaration first, as the emitter's `cst` is
built) from the shared `_const_sys_index`. `_const_admissible` is **212 -> 287 admitted of 368**, and the
81 refusals are every one a descendant mention. Measured (`tools/build.sh --target hybrid --emit --edit`,
every stage PASS, nothing boots): `StargateMenus/InGameScoreboard` `NumRows = 10 -> 11` (was refused by
`Engine.u:xWeatherEffect`; its chain resolves the name to no const) gives `StargateMenus.u` 285,884 sha
`de0ae1b4...` (3 exports: `FillList` `2c 0a -> 2c 0b`, `Const` `"10" -> "11"`, `ScriptText`), `Engine.u`
identical, reverse returns the shipped `773c6f97...`; `StargateMenus/VirtualKeyboardPanel` `kShift = 1 -> 2`
gives 4 exports with `KeyboardOnClick` 374 -> 375 and `ShiftKey` 42 -> 43; `StargateVehicles/AlkeshBomber`
`ALKESH_NUMENGINES = 4 -> 5` gives sha `d4903863...` twice (`Engines`, `EngineBone`, the local
`EngineRelativeRotation` `ArrayDim` 4 -> 5), reverse returns the shipped `e7a9540e...`;
`Engine/XBoxPlayerInput` `MaxFilterEntries = 4 -> 5` gives `Engine.u` sha `355a2150...` (both parameter
`filter` records, 2 vars, `FilterOutput` body; 3,842 payloads, 0 refused).

**What stays open here.** A const a descendant's chain resolves (81 exports) still refuses -- that cascade
is not written; adding or removing a `const` declaration is a record-set edit (`--add`/`--drop`); an
expression-valued const has no byte oracle; the struct-member dimension refusal has no shipped instance;
nothing boots -- a disc built from the written packages is the runtime stream's instrument.
*(Corrected below: the cascade and the `const` declaration edit are written; the expression-valued const is
0 of 368.)*

**Answered further (2026-12-21).** The 81 consts with a resolved descendant mention are **243** mentioner
(const, class) rows over 10 packages (78 same-package, 165 cross-package): **572 body** sites, **1 var
dimension** (`StargateContent.StaffWeaponProjectile.NormalSpawnSound[MAX_SPAWN_SOUNDS]` on
`Engine.Projectile.MAX_SPAWN_SOUNDS`), 0 parameter/local, 0 struct-member, 0 const value. The cascade is
written (`--const-cascade-plan PACKAGE/CLASS=FILE` writes `const-cascade.csv`, `tools/build.sh` adds the
mentioner packages to `--only`, `--const-cascade` admits the planned mention and rewrites a `var_dim` row's
`ArrayDim`): `Engine/Projectile` `MAX_SPAWN_SOUNDS = 3 -> 4` builds every stage PASS with manifest 16
identical + 2 expected -- `Engine.u` 3,090,635 sha `93043c5f...` (Const payload ` 3 -> 4`, `SpawnSound` dim
3 -> 4, `PostBeginPlay` `2c 03 -> 2c 04`, `ScriptText`) and cascade package `StargateContent.u` 1,743,988
sha `c2b5db85...` (`NormalSpawnSound` dim 3 -> 4, `PlayNormalSpawnSound` `2c 03 -> 2c 04`), nothing boots.
`--drop`/`--add PACKAGE/CLASS.const:NAME` are the declaration edits: the `Const` export record's `Flags` is
**0x70000 on 368 of 368** (every `Enum`/`Struct`/`Function`/`State` record is 0x70004), the payload
`[0][0][Next][length][raw right-hand side][NUL]`, the chain order descending (62 of 62 classes with two or
more). `--roundtrip` closes byte for byte for the 1 of 368 consts whose name is the name table's tail
(`UWindow/UWindowWin95LookAndFeel.const:BRSIZEBORDER`, 652,275 -> 652,204 -> 652,275); for a mid-table name
the drop prunes the released entry where it sits and the add appends it at the tail (0 payloads differ, 84 of
445 name rows for `IpDrv.MasterServerUplink.const:MSUPROPNUM`) -- the same rotation the `enum` round trip now
shows (`EServerToMaster`, 121 of 445 rows), which the earlier note had quoted as byte-identical before the
prune-everywhere rule. **What stays open:** expression-valued consts (0 of 368), struct-member and
parameter/local dimension mentions (0), a cascade composed with a rename in one run, and a boot. *(Answered in U80 below: nine builds compose
the cascade with a rename and with a second edit; the cascade class lookup, a drop's source text and
`exports_after` were the three defects.)*

## U80. A change loop that edits and cuts the same class in one run, and a cascade row whose class the run renamed -- answered (measured 2026-12-21)

**Observed.** Composing the const cascade with the other change-loop flags exposed three writer refusals: a
const cascade row naming a mentioner class the same run renamed (`the const cascade names class
staffweaponprojectile, the package declares none`), `--drop` on a class an `--edit` also names (`the tree's
text and the derived text differ; a drop cuts exactly one declaration`), and a drop + add on one class
(`17980 exports after the rebuild, wrote 17979`); a second drop on one class refused the same way.

**Measured (2026-12-21).** Nine builds through `tools/build.sh --target hybrid --emit` (every stage PASS,
nothing boots; cascade edit `Engine/Projectile` `MAX_SPAWN_SOUNDS = 3 -> 4` unless named): two const edits in
one run (`Stargateeffects/RingTransportEmitter` `DEFAULT_HEIGHT` -> 25000.0) give 3 expected / 15 identical and
the single-edit shas `93043c5f` / `c2b5db85` / `ea02f50a`; both consts in one class `124edbdc`; cascade + a
rename of the const's own class (`Projectile` -> `ProjectileX`) 5 expected / 13 identical, `Engine.u`
`98eb3c7d`; cascade + a rename cascade (`SE_HOL_BurnLoop` -> `SE_HOL_BurnLoopX`) `StargateContent.u`
`d0e1b54d`; cascade + a rename of the mentioner class `StargateContent.u` `1,743,994` `3d52ad91`; cascade +
`--default-edit` + `--drop Engine/Projectile.var:TossZ` `Engine.u` 3,090,579 `9f058544` and `StargateContent.u`
`a85586a3`; cascade + `--add Engine/Projectile.var:ProbeCounter` `Engine.u` 3,090,708 `a58d3aee`; two drops on
one class `Engine.u` 3,090,520 `c4d3bdaf` (exports 17,980 -> 17,978); drop + add on one class `Engine.u`
3,090,652 `8e8327c0` (exports 17,980 -> 17,980, `ProbeCounter` written, `TossZ` cut).

**Answered.** `cascade_class_export(pkg, cc, st)` matches a cascade row's shipped class spelling through
`st["class_name_alias"]` (written by `apply_class_name_edits`) for the flag, group and const lookups;
`tree_derived(old_text, tree_text, derive)` cuts the tree's own text for all six drop paths (`var`,
`delegate`, `enum`, `struct`, `const`, `function`) when the tree is an `--edit` or the text a previous drop
left, and takes an already-cut tree as the final text beside the cut the shipped text derives; `exports_after`
is re-recorded whenever a table edit (`dropped or added`) ran. Controls under the final tool: the two-const
build reproduces `93043c5f` / `c2b5db85` / `ea02f50a` and the rename build `93043c5f` / `3d52ad91`.
`docs/COMPILE.md` carries the build table and `tools/uscript-package.py --check` the synthetic fixtures.

**What stays open.** Nothing boots (the disc experiment is the runtime stream's instrument); a flag or group
cascade through a same-run rename has no build (synthetic fixture only); a rename that appends a shared name
entry as the cascade row's own class is not measured; a `--drop` of the const's own declaration beside its
value edit is not measured; expression-valued consts (0 of 368), struct-member and parameter/local dimension
cascade rows (0) stay refused by name.


**2026-12-21 (later): a cascade row on a class the run renames, a shared-name append, and a const drop beside
its value edit.** `plan_class_edits` skipped every `k in edited` when making cascade rows, so a descendant the
same run renames with its declaration unchanged got none. Pre-fix, dropping `noteditinlinenew` from
`Engine/TexModifier` while renaming `Engine/TexMatrix` refused at repack ("the inherited-word cascade is not
written"), and adding `config(SGProbeCfg)` `hidecategories(SGProbeCat)` to `Engine/Armor` while renaming
`Engine/Shield` passed with Shield's closing group stale (`cfg='System'`, payload 149, sha `92551b76...`) while
its eight descendants got `sgprobecfg`. `cascade_rows_for` now keeps the row for an edited class whose own
declaration fields (words, `Within`, base) are unchanged and emits none for one whose declaration moves
(own writer path). A shared-name append rename grows the Class payload front (Engine names 10,406 -> 10,407,
`ShieldX` at 10,406; `ClassFlags` at 49 + 1 = 50): `class_front_delta` records the delta and the cascade loops
use it (`cascade_flags_pos`; `class_group_pos(..., delta=)`), where they passed 0. Builds (`tools/build.sh
--target hybrid --emit`, every stage PASS, nothing boots): flag ancestor-renamed `Engine.u` 3,090,645
`dec1490d...`, `StargateGame.u` 3,031,679 `16cfe16d...`; flag edited-descendant renamed in place `Engine.u`
3,090,620 `1a911033...` (repeated); flag append `Engine.u` 3,090,670 `9476b36a...` (flags `0x6000036 ->
0x6000076`), `StargateContent.u` 1,744,003 `dc497908...`, `StargateGame.u` 3,031,701 `ff3cb496...`; group
ancestor-renamed `Engine.u` 3,090,782 `6f0cc5a0...`; group append `Engine.u` 3,090,748 `3e95a994...`
(ShieldX payload 149 -> 154, `cfg=sgprobecfg` `cats=sgprobecat`), `StargateContent.u` 1,744,021 `c718885f...`,
`StargateGame.u` 3,031,746 `ad735738...`. Const: `ALKESH_NUMSUBPARTS = 10 -> 12` with `--drop ...const:ALKESH_NUMSUBPARTS`
gives `StargateVehicles.u` 498,792 `a4834e59...`, equal to the drop-only control. Adding `native` to `Engine/Armor`
moves no descendant (`Core.Object` declares it). **Still open:** a class both a cascade row and changing its
own declaration fields; expression-valued consts and struct-member/dimension rows (0 in corpus); nothing boots.


**2026-12-21 (later): the own-path composition is written.** A class that both gets a cascade row and moves
its own declaration fields lifts from `cascade_rows_for` to the two own writers (`apply_class_flag_edits`,
`apply_class_group_edits`), which read the run's edited declarations (`--decl-edits-out`/`--decl-edits`,
`decl_edit_tables`); `changed_flag_descendants` takes `words_new`/`over`. Pre-fix the flag composition
(`Engine/TexModifier` drops `noteditinlinenew`, `Engine/TexMatrix` adds `safereplace`) refused at repack
(`the inherited-word cascade is not written`) and the group composition (`config(SGProbeCfg)`
`hidecategories(SGProbeCat)` + `within Actor`) passed with `TexMatrix` left at `cfg='System'`
`cats=['Object','Material']` (`Engine.u` 3,090,782 sha `731f57dd...`); post-fix `Engine.u` 3,090,630 sha
`5bfb62dd...` (`TexMatrix` 0x3052), 3,090,787 sha `8471f399...` (`cfg=sgprobecfg`), and the cross-axis run
3,090,782 sha `1e132da2...` (repeated). **Still open:** a mid-table name's round trip rotates the name table;
expression-valued consts and struct-member/dimension cascade rows (0 in corpus); nothing boots.


## U82. Whether the game runs from a whole set of rebuilt packages -- answered (measured 2026-12-22)

**Observed.** The first disc with three edited packages died at the splash screen. The same disc with only `Engine.u`
edited died too; `StargateMenus.u` and `StargateGame.u` alone did not kill it.

**Measured.** `Engine.u` has nine textures. A texture's mips are lazy arrays, each with the file position of its own end,
and the writer moved them without rewriting it. With the positions rewritten the same edits run
(`docs/PACKAGE_WRITER.md`, `inventory/lazy_arrays.csv`, `docs/REBUILD.md`).

**Still open.** 37 of 3,679 static meshes do not fit the rule, all in asset packages, and the arrays of a skeletal mesh are
not read. The writer refuses to move both.

## U83. Why `M00` runs out of memory when it is played, and whether the shipped disc does too -- open (measured 2026-12-24)

**Observed.** On a rebuilt disc, `M00` died about 7 minutes into the map with `Ran out of virtual memory` in the log. Unmapped memory
was 15.2 MB at the start and 0.4 MB in the last dump before the end, and most of the growth is contiguous memory
(`docs/REBUILD.md`).

**What speaks against the rebuild as the cause.** At the start of the map the shipped disc has 15.3 MB unmapped and holds
the same number of objects. That compares only the start: the shipped disc has not been played that long.

**The shipped disc loses memory in the same region.** I moved O'Neill about with a scripted pad on the shipped disc, once for 9 minutes and
once for 24, with a dump each minute. He did not get past the first rooms:

| shipped disc, `M00` | unmapped | contiguous pages |
|---|---:|---:|
| start | 15.2 MB | 4,574 |
| after 3 minutes, second walk | 15.1 MB | 4,602 |
| after 7 minutes | 12.8 MB | 5,158 |
| after 24 minutes | 12.6 MB | 5,159 |

- **It follows what is drawn, not the time.** For the last 16 minutes, among things already seen, it stayed within 0.2 MB. Standing still for
  three minutes cost nothing.
- **Textures are a part of it.** In the first walk 2.3 MB went in one minute. New in the contiguous region were 2.7 MB of textures by their full
  size, 1.3 MB of it Teal'c's head and 0.7 MB Carter's. No texture found at the start was missing at the end.
- **In the recording that died** 4.6 to 5.1 MB of new textures and meshes can be named that way. The region grew by 13 MB, so most of it is not
  explained.

**It is not a leak.** `tools/xemu/graphics-blocks.py --map M00` splits the graphics memory into the blocks the game asked for and names them. The
last dump before the end holds 1,346 blocks, 30.1 MB. The other one, 81 seconds before it, holds 28.8 MB:

| what | MB before | MB last | how it is known |
|---|---:|---:|---|
| textures | 12.7 | 13.5 | 287 are in a block to the last byte of a mip; 4.0 MB of them are loaded without their largest one or two |
| screens | 5.9 | 5.9 | blocks of 300 and 600 pages |
| arrays of meshes | 1.9 | 1.9 | vertices, coordinates and tangents, byte for byte |
| light of the map | 1.3 | 1.3 | a colour a vertex, the same as in a `StaticMeshInstance` of `M00` |
| other colours | 0.5 | 0.5 | mostly all white or all black |
| posed models | 1.1 | 1.6 | coordinates of a character model at a steady distance; the points are moved by the game |
| commands for the graphics card | 1.0 | 1.0 | the pair that starts a batch of them |
| no name | 4.4 | 4.4 | |

- **Nothing is there again and again.** Blocks with the content of another block come to 0.07 MB, and textures in more than one block to 0.12 MB.
- **What was found is on the shipped disc.** The samples were looked for in the shipped files. That disc had rebuilt scripts and shipped assets.
- **Large ones.** The training rooms use at least nine pictures of 256 KB each, most of them without compression.
- **The last megabyte.** In the 81 seconds between the two dumps kept 1.5 MB came in and 0.2 MB went. 0.8 MB of the new are the pictures of the menu and a font, so a menu was opened then.

So `M00` most likely needs more than the 15.2 MB it starts with, on any disc. That is a conclusion from one recording of a rebuilt disc, and 4.4 MB
in it have no name. Those did not grow in the last 81 seconds: textures and posed models did, by 0.8 and 0.5 MB.

**What would settle it.** The mission played to the firing range on the shipped disc with the same recording. A script that walks blindly does
not get there. Whether the emulator is a part of it is open too.

## U84. How a `MeshAnimation` of this build is stored -- answered (measured 2026-12-23)

**Answer.** `tools/animation-export.py` reads all 133 sets to their last byte, 3,003 sequences, and four meshes were drawn moving with them. Package
versions 129 and 130 add a flag, a bone list and a name behind the sequences; one set uses them (`docs/ASSETS.md`). What the engine does
with the named mesh is still open.

## U85. Which other readers end a property block at name 0 -- answered (measured 2026-12-24)

**Answer.** Seven did: `prop-stream.py`, `checkpoint-set.py`, `class-defaults.py`, `class-defaults-promoted.py`, `defaults-blockstart.py`,
`defaults-emit.py` and `tag-encode.py`. All end at the name `None` now. In all 18 script packages and 73 maps that name is number 0. It
stands elsewhere in 107 of 170 `.utx`, 6 of 83 `.ukx`, 4 of 55 `.uax` and one of nine `.sgs` files, and one `.uax` has no names.

**The checkpoint.** In `C_M12A_Mission 12 - Checkpoint 1.sgs` name 0 is `Vector`. The value census had read **none** of its 218 blocks.

**The start of a block is stored.** That file showed a second fault: its blocks were found a few bytes early. An object whose export has the flag
`0x02000000` is saved with its state frame in front: node, state node, 8 bytes of probe mask, 4 of latent action, and a code offset when
there is a node. Of the 81,398 such objects in the maps and checkpoints 81,332 read to their last byte from the end of that frame, all with
possible types and values, and 66 have native data behind the block. The "prefix record" of `docs/T3D.md` is this frame with an untouched
probe mask. `find_block` reads it when it gets the export's flags.

| `inventory/value_layouts.csv`, `tag_encodings.csv` | before | after |
|---|---:|---:|
| tags of a type no property has | 26,257 | 787 |
| blocks the writer's rules refuse | 377 | 40 |
| tags in the nine checkpoints | 18,084 | 19,080 |

19,080 is what `Sg1Tool save` reads, so the two readers no longer disagree. The map tools were right before: they pass the object's
class, and their start is the frame's end in every map.

## U81. A relocated table's records carried a packed offset, and a mid-table name round trip rotated the table -- answered (measured 2026-12-22)

**Observed.** A drop-then-add round trip of a mid-table `const`/`enum` differed by the name table's rotation
(84 of 445 rows for `IpDrv/MasterServerUplink.const:MSUPROPNUM`), and the add build's placement walk read
`Core.u`'s `SimpleCommandlet` and `HelloWorldCommandlet` defaults blocks as unread.

**Measured.** `tools/pkg-write.py`'s `relayout_blobs` takes `offsets` (the seed) and `record_order`; the `at`
branch of `rebuild_package` no longer writes packed record-order offsets onto `pkg.exports` (after an
insertion they named other exports' bytes, so `pkg.data[e["offset"]..]` was the wrong slice). `renumber_names`
restores the shipped name order and renumbers every name-index site in both directions (`--roundtrip` passes
the shipped table); `set_front_soft` reads an operator `Function`'s front raw when relinking
(`Core/Object.const:Pi`'s predecessor is an operator declaration). Rows and the re-based-under-edited-ancestor
build are in `docs/COMPILE.md`.

**Still open.** `Core/Object.const:Pi` differs both ways after its drop passes; `Core/Object.enum:ESheerAxis`
has no row (drop refused); a full 590-name round-trip sweep has not been run; nothing boots (the runtime
stream's disc experiment).

**Addendum (measured 2026-12-22).** `Core/Object.const:Pi` now round-trips both ways (79,165 -> 79,077 ->
79,165): `relocate_records` and `renumber_after_removal` read a named front at its kind's length, so an
operator `Function`'s sixth value (its symbol's name index) is read raw (`front_any`) and only
`Super`/`Next`/`Children` move with the table. `Core/Object.enum:ESheerAxis` 62 and
`Engine.MultiPassMaterial.enum:EOutputBlending` 5948 are `Enum` exports whose `Outer` is a `Struct` the class
declares (2 of 222); the locator now resolves them through the class's `Struct` children and the drop takes
that owner (head slot 4), and both refuse by the `ByteProperty` that names them as its type (`SheerAxis`,
`ShaderOutputBlending`), which keeps the enum -- not "carries no Enum export". The `DoNo` difference was not a
writer defect: `$WORK/full-emit` (2026-12-15) carried one residue body (`MainMenu.InitComponent`), a fresh
emit has 0 residue rows and `DoNo` closes (285,884 -> 285,782 -> 285,884); `run_roundtrip` now names the emit
dir's differing bodies (`emit_differing_bodies`). Still not run: a full 590-declaration sweep -- the 311
declarations of `Engine.u` and `StargateGame.u` cost 75 s and 184 s per spec one writer run at a time.
Nothing boots.


**Addendum (measured 2026-12-22, the sweep closes on the corpus).** `tools/uscript-package-sweep.py`
(`make package-roundtrip-all`, `inventory/package_roundtrip_all.csv`, `--check` and `--check-doc` in `make ci`)
ran the full sweep: **590 declarations, 392 closed, 198 refused, 0 differ** -- **368 of 368 `const`s** and
**24 of 222 `enum`s** close byte for byte both ways. The 198 enums refuse in exactly two families: **144** are
named by a `ByteProperty` whose type reference is the enum (`Core/Object.ESheerAxis` and
`Engine/MultiPassMaterial.EOutputBlending` are two of them: both struct-owned), and **54** are declared inline
on a `var`, which answers "drop the `var` instead". A `ByteProperty` reference is a type-reference cascade the
writer does not write yet -- the drop would leave a declaration spelling a removed enum -- and the 54 inline
ones are the `var`'s own. The cost that had stopped the sweep was `header-run.py`'s `shapes()` scanning each
class text once per exported name (140 s of 194 s in a profile); the per-text index `_shape_index` takes one
`Engine.u` spec from 161.6 s to 28.3 s and the whole 590 run is 12 min 11 s on eight workers. `docs/COMPILE.md`
carries the table and the equivalence control (6,845 class-function pairs, 0 differences). Nothing boots.

## U86. Why the game stops when a profile is created -- open (measured 2026-12-26)

**Observed.** `Single Player`, then Y (`Create New`), a one-letter name and `Done`: the screen goes to "Please insert an Xbox disc". That was so in
one run on the shipped disc (name `0`) and in two on a rebuilt one (names `0` and `a`), so the rebuild is not the cause. `Done` with an empty name does not
stop it; it opens `CREATE NEW PROFILE`.

**What works instead.** `Continue` opens the map list without a profile, and `M00` loads from there (`docs/PLAYING.md`).

**Open.** Where it stops: no log or memory was kept. All runs were in xemu 0.8.141 with one hard disk image, so another image or real hardware may differ.
