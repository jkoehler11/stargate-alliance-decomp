# Names from the engine's own lineage (PLAN 4.8)

Status: **measured** (2026-12-18). Artifacts: `inventory/lineage_vtable_names.csv`, `inventory/lineage_vtable_control.csv`.
Tool: `tools/lineage-vtable-names.py` (`make lineage-vtable-names`; `--check` and `--check-doc` in `make ci`).

`docs/ENGINE_LINEAGE.md` §6 finds one public source of C++ names for this engine: the export tables of Epic's own
Windows DLLs. This page is the first run against them. It uses the UE2 Runtime 2226 `Core.dll` and `Engine.dll`, the
older 126 line from 2003. Class tables name virtual methods, and three more rules below name natives,
destructors and functions no table holds.

## Why tables and not bodies

The two builds share a compiler generation, but their bodies do not compare byte for byte. `execPlayAnim` shows why:
the image uses SSE where the DLL uses integer moves, reads `GNatives` directly where the DLL goes through an import,
and schedules the same statements in another order. A class table does not have that problem. Its order is the
declaration order of the virtual methods, so it survives the compiler, and the DLLs export the tables by name.

The fork's tables are the stock ones with methods inserted: `UObject` has 30 slots here against 26, `AActor` 123
against 99. The work is finding where the insertions are.

## Method

1. Each class that has a table on both sides is aligned over the slots it adds to its nearest common ancestor.
2. A pair of slots scores on the bytes `ret N` pops (the size of the argument list, fixed by the calling
   convention), on the shape and instruction count of the two bodies, and on which descendants override the slot.
3. The alignment is a three-state pair HMM, so each pair has a posterior, and a pair under **0.99** is refused.
4. Descendants inherit the map. An override in a class only the fork has is named `<Class>_<method>`, because the slot
   says which method it overrides.

A name from this page is **inferred**. It says which method a body implements. It does not say that the body is stock,
and it claims no matching tier. Each override row's evidence starts with `inferred:`.

## Result

<!-- generated:lineage-vtable-names -->
| verdict | bodies |
|---|---:|
| named | 656 |
| refused: stock slot not exported | 500 |
| slot placeholder in the map | 462 |
| already named | 74 |
| refused: posterior | 44 |
| refused: folded across methods | 19 |
| refused: folded across classes | 6 |
| refused: thunk | 5 |
| not in the function map | 4 |
| refused: name claimed twice | 2 |
| refused: literal disagrees | 1 |
| **all rows** | **1773** |

| kind of named body | bodies |
|---|---:|
| stock method | 495 |
| fork-class override | 140 |
| fork override | 21 |

| alignment shifted by | literal agrees | literal disagrees |
|---:|---:|---:|
| 0 | 99 | 1 |
| -2 | 0 | 100 |
| -1 | 0 | 100 |
| 1 | 0 | 95 |
| 2 | 0 | 86 |
<!-- /generated:lineage-vtable-names -->

## How the names were checked

- **String literals, held out.** The score never reads them. Where a literal sits in exactly one body on each side,
  the aligned pair either agrees with it or it does not. The table's last block is that test, with the same
  question asked of the alignment shifted by one and two slots as the control.
- **The one disagreement** is `UVertMeshInstance::GetFrame`. Its literal sits in `USkeletalMeshInstance::GetFrame` on
  the stock side, so it is refused rather than explained.
- **`AActor::PlayAnim`** was traced to slot 108 from its executor in `docs/systems/NATIVE_BODY.md`. The alignment puts
  it at slot 108 too, at a posterior under the threshold, so the rule refuses a name that is known to be right.
- **`AActor::NotifyAnimEnd`** is the name given to `0x000c4b50`. `inventory/animation_event_sites.csv` had already
  found the `AnimEnd` event site inside that body.

## Registered natives, destructors and unique literals

Tool: `tools/lineage-body-names.py` (`make lineage-body-names`), artifact `inventory/lineage_function_names.csv`.

- **A native's registration record names its body.** The record pairs `int<Class>exec<Function>` with an address
  (`inventory/native_targets.csv`, `docs/SYMBOLS.md`). The map had never taken those names, only the dispatch-table ones.
  These rows are stated by the image, so their evidence starts with `registered:` and not `inferred:`.
- **Slot 3 is the deleting destructor** in every class table. Its scalar shape calls the class's destructor, tests the
  flag and frees, so the slot names two bodies: `deleting_dtor_<Class>` and the `dtor_<Class>` it calls. This rule
  needs no stock binary. Its control is the callees that already had a name, which must be `dtor_` plus the same class.
  The vector-shaped bodies are refused by shape; the map calls them `<Class>_vt3`.
- **A literal in exactly one body on each side** pairs an image body with a DLL function. The control is the names other
  evidence gives: the aligned virtual methods and the registered natives. A pair is refused when the instruction counts differ by more than 2.5 times, because a literal can travel with an
  inlined callee.

<!-- generated:lineage-body-names -->
| rule | verdict | bodies |
|---|---|---:|
| destructor | named | 453 |
| destructor | refused: not the scalar shape | 62 |
| literal | refused: two bodies point at the function | 213 |
| literal | named | 135 |
| literal | already named | 106 |
| literal | refused: no exported name | 60 |
| literal | named by its registration | 35 |
| literal | refused: instruction counts differ | 33 |
| literal | refused: literals point at two functions | 3 |
| literal | refused: another rule disagrees | 1 |
| registration | named | 605 |
| registration | already named | 278 |

| control | agree | disagree |
|---|---:|---:|
| destructor | 406 | 0 |
| literal | 122 | 1 |
<!-- /generated:lineage-body-names -->

## A second reference: UT2004 3369

`tools/lineage-ut2004-names.py` (`make lineage-ut2004-names`) runs the class-table alignment and the unique-literal rule
against the Windows DLLs of UT2004 patch 3369. The image is the UT2004 code base (`docs/ENGINE_LINEAGE.md`), so this
reference has what UE2 Runtime 2226 lacks: vehicles, the LIPSinc runtime, the map cache and the GUI classes.

The source is Epic's free patch `ut2004-winpatch3369.exe` (13,323,776 bytes, SHA-256
`9786e8e0f7c4227a4d74ecedfb71500a1f16a2db8ccbc04a923ec0cd2642952e`,
[Unreal Archive](https://unrealarchive.org/unreal-tournament-2004/patches-updates/patches/patch-7-3369/index.html)). It is a
zip with an installer in front, so `7z x` unpacks it and nothing has to run. No file from it is in this repository.

These DLLs are a release link: there is no jump table, but every exported function starts on a 16-byte boundary and has an
address of its own, so no stock name is ambiguous.

**The two references check each other.** A body that both name must get the same name, or it is refused. In the class tables
they differ on 5 bodies, all 3 to 5 bytes long and shared by several methods, which the folding rule refuses anyway.

<!-- generated:lineage-ut2004-names -->
| rule | verdict | bodies |
|---|---|---:|
| class table | named | 783 |
| class table | slot placeholder in the map | 549 |
| class table | refused: stock slot not exported | 494 |
| class table | already named | 92 |
| class table | refused: posterior | 41 |
| class table | refused: folded across methods | 21 |
| class table | refused: folded across classes | 6 |
| class table | refused: name claimed twice | 6 |
| class table | refused: thunk | 5 |
| class table | not in the function map | 4 |
| literal | refused: no exported name | 406 |
| literal | named | 206 |
| literal | already named | 147 |
| literal | named by its registration | 88 |
| literal | refused: instruction counts differ | 31 |
| literal | refused: name claimed twice | 6 |
| literal | refused: two bodies point at the function | 6 |
| literal | refused: literals point at two functions | 2 |
| literal | refused: another rule disagrees | 1 |
| literal | refused: the references disagree | 1 |

| control | agree | disagree |
|---|---:|---:|
| class table: the same body against UE2 Runtime 2226 | 1218 | 5 |
| literal: the same body against UE2 Runtime 2226 | 309 | 3 |
| literal: the 2226 class tables or a registration record | 189 | 1 |
| class table: literals, alignment shifted by 0 | 139 | 0 |
| class table: literals, alignment shifted by -2 | 0 | 139 |
| class table: literals, alignment shifted by -1 | 0 | 139 |
| class table: literals, alignment shifted by 1 | 0 | 131 |
| class table: literals, alignment shifted by 2 | 0 | 122 |
<!-- /generated:lineage-ut2004-names -->

## Functions without an export: their exception labels

Most engine functions end in a handler that passes their own `Class::Method` to `appUnwindf`, and the Windows DLLs keep it. So a
stock function that is not exported can still be named. `tools/lineage-label-names.py` (`make lineage-label-names`) gives those
names to the unique-literal rule, for 3236 and 3369, and adds the renderer (`D3DDrv`).

The control is the exports, where label and name are both known. Labels that another function shares, or that repeat an
export's name, are refused. The labels that still miss are mostly near spellings by Epic's programmers (`Shrink` for
`ShrinkLevel`), so a name from this rule can be slightly off.

<!-- generated:lineage-label-names -->
| verdict | bodies |
|---|---:|
| already named | 1 |
| refused: literals point at two functions | 1 |
| refused: name already used | 1 |

| build | functions named only by a label | exports whose label is their name | exports whose label is not |
|---|---:|---:|---:|
| 3236 | 53 | 2059 | 66 |
| 3369 | 53 | 2057 | 78 |
<!-- /generated:lineage-label-names -->

## Functions the map lacked

The class tables also point at functions the map had no row for, mostly because nothing calls them directly.
`tools/lineage-map-adds.py` (`make lineage-map-adds`) measures such a body and adds it under its stock name.

It also reads the render interface. The game's table at `0x0052bbf8` belongs to no registered class, so its 65 slots were
unnamed. UT2004's `D3DDrv.dll` has the same table, and its methods carry labels. The slots are paired by unique strings and by the
render-state numbers each method uses. **Every state number is one higher in the game than in 3236**, so Perception's renderer has
one more cached state before the first of them. No other shift pairs a single method.

Where a run between two pairs has as many slots on both sides, its slots are paired by position.

<!-- generated:lineage-map-adds -->
| table | verdict | bodies |
|---|---|---:|
| class table | added | 112 |
| class table | refused: inside another body | 3 |
| class table | refused: the end is not certain | 1 |
| render interface | added | 12 |
| render interface | named in the map | 3 |
| render interface | already named | 2 |
| render interface | refused: no label | 1 |
| render interface | refused: two methods in the stock body | 1 |

| control | count |
|---|---:|
| state numbers shifted by -2 | 0 |
| state numbers shifted by -1 | 0 |
| state numbers shifted by +0 | 0 |
| state numbers shifted by +1 | 7 |
| state numbers shifted by +2 | 0 |
| state numbers shifted by +3 | 0 |
| mapped bodies measured, same size | 14876 |
| mapped bodies measured, other size | 53 |
| mapped bodies left undecided | 1980 |

| slot | slot in 3236 | paired by | method | address |
|---:|---:|---|---|---|
| 0 | 0 | string | `FD3DRenderInterface_PushState` | `0x002b5b10` |
| 1 | 1 | string | `FD3DRenderInterface_PopState` | `0x002b7d50` |
| 2 | 2 | string | `FD3DRenderInterface_SetRenderTarget` | `0x002b8310` |
| 12 | 5 | string | `UD3DRenderDevice_PushHit` | `0x002b8780` |
| 13 | 7 | state numbers | `FD3DRenderInterface_SetCullMode` | `0x002b5450` |
| 16 | 8 | state numbers | `FD3DRenderInterface_SetAmbientLight` | `0x002b54d0` |
| 17 | 9 | state numbers | `FD3DRenderInterface_EnableLighting` | `0x002b9cc0` |
| 18 | 10 | position | `FD3DRenderInterface_SetLight` | `0x002b6390` |
| 19 | 11 | state numbers | `FD3DRenderInterface_SetNPatchTesselation` | `0x002b6ac0` |
| 20 | 12 | state numbers | `FD3DRenderInterface_SetDistanceFog` | `0x002b6b20` |
| 21 | 13 | state numbers | `FD3DRenderInterface_SetGlobalColor` | `0x002b5550` |
| 29 | 16 | state numbers | `FD3DRenderInterface_SetStencilOp` | `0x002b5680` |
| 31 | 18 | position | `FD3DRenderInterface_SetZBias` | `0x002b6c60` |
| 32 | 19 | string | `FD3DRenderInterface_SetVertexStreams` | `0x002b6cc0` |
| 33 | 20 | position | `FD3DRenderInterface_SetDynamicStream` | `0x002b6f70` |
| 34 | 21 | position | `FD3DRenderInterface_SetIndexBuffer` | `0x002b71e0` |
| 35 | 22 | position | `FD3DRenderInterface_SetDynamicIndexBuffer` | `0x002b73a0` |
| 36 | 23 | string | `FD3DRenderInterface_DrawPrimitive` | `0x002b7560` |
<!-- /generated:lineage-map-adds -->

## What the class macros make

`IMPLEMENT_CLASS` writes the same functions for every native class, and the class templates (`Cast<T>` and others) are copied
per class. `tools/class-macro-names.py` (`make class-macro-names`) names them all from one source: the function that builds the
class object passes the C++ name of the class. The name is passed without its first letter, but that letter (`A` or `U`) still stands in front of it.
A callback or template gets its class from the one such function it reaches.

UT2004 3236 has `StaticClass`, `InternalConstructor`, `StaticConstructor` and `operator new` under these names. It builds its class
objects at start-up, so it has no `GetPrivateStaticClass` and no `InitializePrivateStaticClass`. The game builds them on first use, as later
engines do, and the two names are theirs ([UE4](https://docs.unrealengine.com/4.27/API/Runtime/CoreUObject/UObject/InitializePrivateStaticClass/index.html)).

A body with a source label such as `Engine_UnActor` keeps it, because the module attribution reads it. Its real name is in
`inventory/class_macro_names.csv`.

<!-- generated:class-macro-names -->
| function | added to the map | named | has a source label | has another name | refused |
|---|---:|---:|---:|---:|---:|
| `Class_GetPrivateStaticClass` | 0 | 0 | 453 | 40 | 0 |
| `Class_InitializePrivateStaticClass` | 0 | 493 | 0 | 0 | 0 |
| `Class_InternalConstructor` | 467 | 0 | 0 | 0 | 0 |
| `Class_StaticConstructor` | 29 | 3 | 0 | 0 | 1 |
| `ctor_Class` | 0 | 0 | 1 | 464 | 0 |
| `Class_StaticClass` | 0 | 76 | 0 | 3 | 0 |
| `Cast_Class` | 0 | 118 | 0 | 0 | 0 |
| `CastChecked_Class` | 0 | 18 | 0 | 0 | 0 |
| `ConstructObject_Class` | 0 | 0 | 47 | 0 | 0 |
| `FindObjectChecked_Class` | 0 | 2 | 0 | 0 | 0 |
| `ctor_TObjectIterator_Class` | 0 | 0 | 18 | 0 | 0 |
| `Class_new_TCHAR` | 0 | 14 | 0 | 0 | 0 |
| `Class_new_FName` | 0 | 9 | 0 | 0 | 0 |
| **all** | 496 | 733 | 519 | 507 | 1 |

| control | right | wrong | unknown |
|---|---:|---:|---:|
| class name and its first letter, against 3236's exports | 355 | 0 | 138 |
| class of a class pointer, against inventory/class_super_edges.csv | 492 | 0 | 1 |
| constructor behind InternalConstructor, against the name it has from its class table | 464 | 0 | 1 |
| InternalConstructor tests its argument and goes to one constructor | 467 | 0 | 0 |
<!-- /generated:class-macro-names -->

## Overrides of a named method

The alignment above names an override when the stock DLL gives the slot a name. Many base methods got their names later, from
exception labels and from the Linux and Mac clients, and their overrides kept placeholders: slot 35 of every actor is `Tick`, but
the map still said `xProcMesh_vt35`.

`tools/slot-override-names.py` closes that. A *family* is one slot of the highest class that has it, with every class below. All
its bodies are one method, so a body with a name is a witness for the others. A body the linker folded into several slots or
unrelated classes is no witness and gets no name. Names from this tool, and the overrides the alignment named, are no witnesses
either. The control asks every witness's name of the other witnesses of its family.

<!-- generated:slot-override-names -->
| verdict | functions |
|---|---:|
| control: right | 619 |
| named | 361 |
<!-- /generated:slot-override-names -->

The first run found a wrong name in the map: `UGameEngine_Serialize` was on `0x00135700`, which shares a string with the stock
method. That function logs `MatchViewportsToActors`, and the Mac client has a private function of that name. It is corrected in
`tools/linux-name-match.py`, and the body the table holds at slot 11, `0x00132240`, has the name now.

`docs/STATUS.md` counts a placeholder such as `DeathGlider_vt124` as a name, so its share does not move when one gets its real name.

## Plain C++ classes

A class such as `FCollisionOctree` is no `UObject`, so nothing registers its table and the DLLs export none of its methods. The Mac
client of build 3236 has a symbol for every class table, and each slot leads to a named function. GCC keeps two destructors in a table
where the Xbox compiler keeps one. After that the order is the same, except for overloads, which are refused.

`tools/plain-class-names.py` takes a table of the image for the table of a class when both have the same number of slots and either a
constructor named after the class stores it, or a body in it has the method's name in that slot. One contradiction refuses the table.

A body that several tables share gets a name when it is in the same slot of all of them and the Mac says one of them inherits it: every
link class shares `FTcpLink_Send`. A body only one table holds never gets the name of a base class, because the game overrides the method there.

Many tables have nothing the rule can start from: no constructor and no method with a name. For 97 of them I found the class by reading, and
`READ` in the tool holds each with its reason. Usually a function with a name makes the object: `UNetConnection::ReceivedPacket` makes an
`FInBunch`. A run checks that the same function still stores the table, and takes the slots from the Mac. Some of the classes are not in
UT2004's clients, and take their slots from elsewhere:

* `FFileManagerXbox`, `FFileManagerLinear` and `FMallocWindows` are named after the header their methods assert in. The linear manager writes the
  files a map loads into one `.lin` file, or reads them back from it. The Xbox build still has the Windows allocator.
* `FReaderSaveLinear` and `FReaderLoadLinear` are named after the label they are allocated with. So is `FArchiveCompressedFileReader`, which reads
  blocks through `z_uncompress`; its label is `CompressedFileReader` and the full name is mine.

* The tasks of Xbox Live (`SessionQueryTask`, `StatsReadTask` and twelve more, over `XboxLiveOnlineTask`) hand their own name to their
  constructor. Slot 2 is `Finished`, the name six of them log. `SessionQueryTask_Finshed` and `SessionStartTask_Finsh` are spelt as in the log.
  Slot 1 continues the task and slot 3 takes a result code; nothing names them.
* `FParticleVertexStream_FBeamVertex` and its three sisters are templates, which only the Linux client has.
* `FShadowBitmapRenderInterface` and `FNullRenderInterface` have 61 and 62 slots here, and 31 on the Mac. Their slots come from
  `FD3DRenderInterface`, whose methods the map knew from their profiler labels. The shadow interface passes each call to the same slot of the
  interface behind it, which bears the order out.

`ALSO` in the tool holds more constructors and callers of these classes, and `SECOND` the tables of a `UObject`'s other bases: `FExec`,
`FOutputDevice` and `FNetworkNotify`. A body another `UObject` table holds too is refused there; it caught `UDemoPlayPendingLevel_NotifySendingFile`,
which the linker merged with a method of the mesh instances.

Where a class has overloads, the name ends in the type of the argument: `FZoneInfo_Visible_FBox`, `UNetConnection_Serialize_TCHAR`. The two
`operator<<` of an archive are `_op_ls_UObject` (slot 6) and `_op_ls_FName` (slot 7). The Xbox compiler puts overloads in reverse order, and
`FPropertyTag_FArchiveCountSize` shows it: slot 6 asks `MapObject` and slot 7 `MapName`.

I read the short bodies of these tables too. `ULinkerLoad_Tell`, `_TotalSize`, `_Seek` and `_Serialize` each call the same slot of the file
reader behind the linker, and `FFileManagerXbox_CompareFileTimes` calls `stat` twice.

The control is small, because few of these methods had a name. A second look does not use the rule: I read the short bodies. The seven
`FStaticTexture` getters return the texture's `USize`, `VSize`, mip count, `Format`, `UClampMode` and `VClampMode` and the texture itself, and
seven `FStaticCubemap` methods make a texture of a face and call the same slot of its table.

<!-- generated:plain-class-names -->
| verdict | functions |
|---|---:|
| added | 268 |
| control: right | 39 |
| named | 228 |
| refused: an overload | 1 |
| refused: another table holds the body | 71 |
| refused: the end is not certain | 3 |
| refused: the name is taken | 1 |

| class | table | found by | named | added to the map |
|---|---|---|---:|---:|
| `FArchive` | `0x004c7860` | reading | 8 | 1 |
| `FArchive` | `0x004c7860` | structor | 8 | 1 |
| `FArchiveCompressedFileReader` | `0x004c8410` | reading | 4 | 1 |
| `FArchiveCompressedFileReader` | `0x004c8410` | structor | 4 | 1 |
| `FArchiveFileReader` | `0x004c84d0` | reading | 4 | 2 |
| `FArchiveFileReader` | `0x004c84d0` | structor | 4 | 2 |
| `FFileManagerLinear` | `0x004c85b0` | reading | 2 | 6 |
| `FMallocWindows` | `0x004c882c` | reading | 6 | 1 |
| `FFileManagerXbox` | `0x004c8db8` | reading | 10 | 3 |
| `FBitWriter` | `0x004c9038` | reading | 5 | 0 |
| `FBitWriter` | `0x004c9038` | slot 1 3 | 5 | 0 |
| `UPlayer` | `0x004c9338` | FExec | 1 | 0 |
| `UViewport` | `0x004c93c8` | FOutputDevice | 1 | 0 |
| `UXboxViewport` | `0x004c960c` | FExec | 1 | 0 |
| `FViewportRenderTarget` | `0x004c96fc` | reading | 1 | 3 |
| `FViewportRenderTarget` | `0x004c96fc` | structor | 1 | 3 |
| `FOutBunch` | `0x004c9738` | reading | 4 | 1 |
| `FOutBunch` | `0x004c9738` | structor | 4 | 1 |
| `FArchiveFileWriter` | `0x004c9858` | slot 15 | 4 | 1 |
| `FArchiveFileWriter` | `0x004c9858` | structor | 4 | 1 |
| `FReaderSaveLinear` | `0x004c9a98` | reading | 2 | 4 |
| `FReaderSaveLinear` | `0x004c9a98` | structor | 2 | 4 |
| `FReaderLoadLinear` | `0x004c9b50` | reading | 5 | 1 |
| `FReaderLoadLinear` | `0x004c9b50` | structor | 5 | 1 |
| `UNetConnection` | `0x004d03bc` | FOutputDevice | 1 | 0 |
| `UTcpNetDriverXbox` | `0x004d0688` | FExec | 1 | 0 |
| `FFileManagerArc` | `0x004d0d80` | slot 0 1 12 | 0 | 3 |
| `FFileManagerArc_FFileReaderArc` | `0x004d0de8` | reading | 0 | 1 |
| `FConfigCacheIni` | `0x004d0ec8` | reading | 6 | 14 |
| `FConfigCacheIni` | `0x004d0ec8` | slot 4 13 | 6 | 14 |
| `FBufferWriter` | `0x004d3118` | reading | 1 | 3 |
| `FBufferWriter` | `0x004d3118` | structor | 1 | 3 |
| `FBufferArchive` | `0x004d3248` | reading | 2 | 0 |
| `FBufferArchive` | `0x004d3248` | structor | 2 | 0 |
| `FBitReader` | `0x004d3ba0` | reading | 4 | 2 |
| `FBitReader` | `0x004d3ba0` | structor | 4 | 2 |
| `FPropertyTag_FArchiveCountSize` | `0x004d40d0` | reading | 1 | 3 |
| `FPropertyTag_FArchiveCountSize` | `0x004d40d0` | structor | 1 | 3 |
| `ULinkerLoad` | `0x004da720` | reading | 3 | 4 |
| `ULinkerSave` | `0x004da850` | reading | 4 | 4 |
| `ULinkerSaveGame` | `0x004da970` | reading | 0 | 1 |
| `ULinkerLoadGame` | `0x004daa48` | reading | 0 | 1 |
| `FArchiveCountMem` | `0x004dd250` | reading | 1 | 1 |
| `FArchiveCountMem` | `0x004dd250` | structor | 1 | 1 |
| `FArchiveShowReferences` | `0x004dd488` | reading | 1 | 1 |
| `FArchiveShowReferences` | `0x004dd488` | structor | 1 | 1 |
| `FArchiveFindCulprit` | `0x004dd4e0` | reading | 1 | 1 |
| `FArchiveFindCulprit` | `0x004dd4e0` | structor | 1 | 1 |
| `FArchiveSaveTagExports` | `0x004dd538` | reading | 2 | 0 |
| `UObject` | `0x004dd538` | reading | 2 | 0 |
| `FArchiveSaveTagImports` | `0x004dd640` | reading | 1 | 0 |
| `FArchiveListRefs` | `0x004ddd50` | reading | 3 | 1 |
| `FArchiveListRefs` | `0x004ddd50` | structor | 3 | 1 |
| `UTextBuffer` | `0x004ddf70` | FOutputDevice | 1 | 0 |
| `FArchiveTagUsed` | `0x004de3c0` | reading | 4 | 1 |
| `FArchiveTagUsed` | `0x004de3c0` | structor | 4 | 1 |
| `FArchiveTraceRoute` | `0x004de558` | reading | 2 | 0 |
| `FArchiveTraceRoute` | `0x004de558` | structor | 2 | 0 |
| `FWeatherQuadStream` | `0x004e3520` | reading | 1 | 1 |
| `FWeatherQuadStream` | `0x004e3520` | structor | 1 | 1 |
| `FNullRenderInterface` | `0x004eaf68` | reading | 1 | 0 |
| `FCollisionHash` | `0x004ebb00` | slot 3 | 5 | 7 |
| `FCollisionHash` | `0x004ebb00` | structor | 5 | 7 |
| `FParticleVertexStream_FBeamVertex` | `0x004f7690` | structor | 1 | 0 |
| `FInBunch` | `0x004f7868` | reading | 4 | 1 |
| `FInBunch` | `0x004f7868` | structor | 4 | 1 |
| `ULevelBase` | `0x004fc4cc` | FNetworkNotify | 1 | 0 |
| `UDemoPlayPendingLevel` | `0x004fc610` | FNetworkNotify | 1 | 0 |
| `AFluidSurfaceInfo` | `0x00507bb8` | reading | 3 | 3 |
| `FDynamicActor` | `0x00507bb8` | reading | 3 | 3 |
| `FFluidSurfaceVertexStream` | `0x00507bb8` | reading | 3 | 3 |
| `FFluidSurfaceVertexStream` | `0x00507bb8` | structor | 3 | 3 |
| `FFluidSurfaceIndexBuffer` | `0x00507c7c` | reading | 1 | 2 |
| `FFluidSurfaceIndexBuffer` | `0x00507c7c` | structor | 1 | 2 |
| `ULevel` | `0x0050e88c` | FNetworkNotify | 0 | 1 |
| `FBspVertexStream` | `0x00510e6c` | reading | 1 | 5 |
| `FBspVertexStream` | `0x00510e6c` | structor | 1 | 5 |
| `FStaticLightMapTexture` | `0x00510eb8` | reading | 2 | 5 |
| `FStaticLightMapTexture` | `0x00510eb8` | structor | 2 | 5 |
| `FLightMapTexture` | `0x00510f00` | reading | 3 | 1 |
| `FLightMapTexture` | `0x00510f00` | structor | 3 | 1 |
| `UNetPendingLevel` | `0x005139f4` | FNetworkNotify | 4 | 0 |
| `FSceneNode` | `0x00516fa8` | reading | 3 | 0 |
| `FSceneNode` | `0x00516fa8` | structor | 3 | 0 |
| `FLevelSceneNode` | `0x00516fd4` | reading | 3 | 0 |
| `FLevelSceneNode` | `0x00516fd4` | slot 2 | 3 | 0 |
| `FLevelSceneNode` | `0x00516fd4` | structor | 3 | 0 |
| `FMirrorSceneNode` | `0x0051700c` | reading | 4 | 0 |
| `FMirrorSceneNode` | `0x0051700c` | structor | 4 | 0 |
| `FWarpZoneSceneNode` | `0x00517044` | structor | 1 | 0 |
| `FSpriteVertexStream` | `0x0051707c` | reading | 0 | 4 |
| `FSkySceneNode` | `0x005170a8` | structor | 1 | 0 |
| `FCameraSceneNode` | `0x005170f4` | slot 2 | 2 | 0 |
| `FCameraSceneNode` | `0x005170f4` | structor | 2 | 0 |
| `FActorSceneNode` | `0x005171b4` | reading | 1 | 0 |
| `FCompositeVertexStream` | `0x00517214` | reading | 0 | 2 |
| `FCompositeIndexBuffer` | `0x00517238` | reading | 1 | 0 |
| `FStaticMeshBatch` | `0x00517260` | reading | 2 | 2 |
| `FStaticMeshBatchVertexStream` | `0x00517260` | reading | 2 | 2 |
| `FStaticMeshBatchVertexStream` | `0x00517260` | structor | 2 | 2 |
| `FSortedStaticMeshBatchIndexBuffer` | `0x005172ec` | reading | 0 | 2 |
| `FBspIndexBuffer` | `0x00517430` | reading | 1 | 2 |
| `FBspIndexBuffer` | `0x00517430` | structor | 1 | 2 |
| `FBspLightVertexStream` | `0x00517444` | reading | 1 | 3 |
| `FBspLightVertexStream` | `0x00517444` | structor | 1 | 3 |
| `FBspLinearLightAttenuationTexture` | `0x005174a8` | reading | 0 | 1 |
| `FBspQuadraticLightAttenuationTexture` | `0x00517588` | reading | 0 | 1 |
| `FVertexPool` | `0x00517778` | constructor | 5 | 0 |
| `FSortedIndexBuffer` | `0x00517e88` | slot 3 | 0 | 2 |
| `FSolidColorTexture` | `0x00518080` | constructor | 0 | 12 |
| `FAuxRenderTarget` | `0x005180c8` | reading | 0 | 9 |
| `FRawIndexBuffer` | `0x00518104` | constructor | 1 | 6 |
| `FLineBatcher` | `0x00518160` | reading | 1 | 7 |
| `FLineBatcher` | `0x00518160` | structor | 1 | 7 |
| `FCanvasUtil` | `0x00518184` | reading | 1 | 7 |
| `FCanvasUtil` | `0x00518184` | structor | 1 | 7 |
| `FRawColorStream` | `0x005181a8` | constructor | 0 | 7 |
| `FZoneInfo` | `0x005181dc` | reading | 3 | 1 |
| `FZoneInfo` | `0x005181dc` | structor | 3 | 1 |
| `FScriptedPortalSceneNode` | `0x0051a27c` | structor | 1 | 0 |
| `FScriptedRenderTarget` | `0x0051a3c4` | reading | 1 | 3 |
| `FScriptedRenderTarget` | `0x0051a3c4` | structor | 1 | 3 |
| `FShadowBitmapRenderInterface` | `0x0051a810` | reading | 1 | 23 |
| `FShadowBitmapRenderInterface` | `0x0051a810` | structor | 1 | 23 |
| `FShadowSceneNode` | `0x0051a9e4` | reading | 1 | 1 |
| `FShadowSceneNode` | `0x0051a9e4` | structor | 1 | 1 |
| `FAnimMeshVertexStream` | `0x0051bc20` | constructor | 0 | 6 |
| `FSkinVertexStream` | `0x0051bc4c` | reading | 2 | 4 |
| `FSkinVertexStream` | `0x0051bc4c` | structor | 2 | 4 |
| `FParticleVertexStream_FSparkVertex` | `0x0051d238` | structor | 1 | 0 |
| `FSparkVertexStream` | `0x0051d300` | slot 7 | 0 | 1 |
| `FParticleVertexStream_FSpriteParticleVertex` | `0x0051d37c` | reading | 1 | 2 |
| `FParticleVertexStream_FSpriteParticleVertex` | `0x0051d37c` | structor | 1 | 2 |
| `FSpriteParticleVertexStream` | `0x0051d444` | reading | 0 | 2 |
| `FStaticMeshVertexStream` | `0x0051d7c4` | reading | 1 | 1 |
| `FStaticMeshVertexStream` | `0x0051d7c4` | structor | 1 | 1 |
| `FStaticMeshUVStream` | `0x0051d7e8` | reading | 1 | 4 |
| `FStaticMeshUVStream` | `0x0051d7e8` | structor | 1 | 4 |
| `FStaticMeshColorStream` | `0x0051d830` | reading | 0 | 1 |
| `FTerrainIndexBuffer` | `0x0051f6d8` | reading | 0 | 2 |
| `FTerrainWireframeIndexBuffer` | `0x0051f6ec` | reading | 0 | 2 |
| `FDynamicTerrainProjector` | `0x0051f700` | reading | 1 | 1 |
| `FTerrainVertexStream` | `0x0051faa0` | reading | 1 | 3 |
| `FTerrainVertexStream` | `0x0051faa0` | structor | 1 | 3 |
| `FStaticTexture` | `0x0051ffd8` | slot 14 15 | 1 | 10 |
| `FStaticCubemap` | `0x00520248` | constructor | 0 | 10 |
| `FTrailIndexBuffer` | `0x0052075c` | slot 3 | 0 | 1 |
| `FParticleVertexStream_FTrailVertex` | `0x005207a4` | structor | 1 | 0 |
| `FTrailVertexStream` | `0x0052086c` | reading | 0 | 2 |
| `FDynVertStream` | `0x00523340` | reading | 1 | 2 |
| `FDynVertStream` | `0x00523340` | structor | 1 | 2 |
| `FProjectorCubeMapFace` | `0x00523490` | reading | 1 | 0 |
| `FProjectorCubeMap` | `0x0052352c` | reading | 1 | 2 |
| `FProjectorCubeMap` | `0x0052352c` | structor | 1 | 2 |
| `FD3DRenderInterface` | `0x0052bbf8` | reading | 3 | 0 |
| `FUdpLink` | `0x0052cefc` | slot 3 4 | 2 | 2 |
| `FArchiveUdpReader` | `0x0052d1a0` | reading | 2 | 1 |
| `FArchiveUdpReader` | `0x0052d1a0` | structor | 2 | 1 |
| `FTcpLink` | `0x0052d3e8` | slot 10 11 12 15 | 2 | 10 |
| `FArchiveTcpWriter` | `0x0052d498` | reading | 4 | 0 |
| `FArchiveTcpWriter` | `0x0052d498` | structor | 4 | 0 |
| `FArchiveUdpWriter` | `0x0052d528` | reading | 4 | 2 |
| `FArchiveUdpWriter` | `0x0052d528` | structor | 4 | 2 |
| `FArchiveTcpReader` | `0x0052d7d0` | reading | 4 | 3 |
| `FArchiveTcpReader` | `0x0052d7d0` | structor | 4 | 3 |
| `FMasterServerClientLink` | `0x0052e0c8` | slot 18 19 22 24 | 1 | 2 |
| `FServerQueryLink` | `0x0052eb78` | slot 4 6 | 1 | 0 |
| `FNATHeartbeatLink` | `0x0052ef14` | reading | 2 | 0 |
| `FNATHeartbeatLink` | `0x0052ef14` | structor | 2 | 0 |
| `FServerQueryInterface` | `0x0052ef34` | structor | 1 | 0 |
| `FServerLANInterface` | `0x0052ef54` | reading | 2 | 0 |
| `FServerLANInterface` | `0x0052ef54` | structor | 2 | 0 |
| `FMasterServerUplinkLink` | `0x0052f1c0` | slot 18 19 22 | 1 | 3 |
| `SessionQueryTask` | `0x0053d5c8` | structor | 1 | 0 |
| `SessionStartTask` | `0x0053d5fc` | reading | 1 | 1 |
| `SessionStartTask` | `0x0053d5fc` | structor | 1 | 1 |
| `SessionEndTask` | `0x0053d630` | reading | 1 | 1 |
| `SessionEndTask` | `0x0053d630` | structor | 1 | 1 |
| `QuickMatchQueryTask` | `0x0053d660` | structor | 1 | 0 |
| `OptiMatchQueryTask` | `0x0053d698` | reading | 2 | 0 |
| `OptiMatchQueryTask` | `0x0053d698` | structor | 2 | 0 |
| `RetrieveExtraInfoTask` | `0x0053d6fc` | reading | 2 | 0 |
| `RetrieveExtraInfoTask` | `0x0053d6fc` | structor | 2 | 0 |
| `StatsWriteTask` | `0x0053d70c` | reading | 2 | 0 |
| `StatsWriteTask` | `0x0053d70c` | structor | 2 | 0 |
| `StatsReadTask` | `0x0053d73c` | structor | 1 | 0 |
| `StatsEnumerateTask` | `0x0053d768` | structor | 1 | 0 |
| `StatsResetTask` | `0x0053d7a0` | structor | 1 | 0 |
| `StatsLadderWriteTask` | `0x0053d7fc` | reading | 4 | 0 |
| `StatsLadderWriteTask` | `0x0053d7fc` | structor | 4 | 0 |
| `MuteListQueryTask` | `0x0053d80c` | reading | 2 | 0 |
| `MuteListQueryTask` | `0x0053d80c` | structor | 2 | 0 |
| `StatsQueryTask` | `0x0053e3dc` | reading | 4 | 0 |
| `StatsQueryTask` | `0x0053e3dc` | structor | 4 | 0 |
| `StatsLadderReadTask` | `0x0053ec54` | reading | 3 | 1 |
| `StatsLadderReadTask` | `0x0053ec54` | structor | 3 | 1 |
<!-- /generated:plain-class-names -->

Tables with fewer slots than the Mac's are left out. A table with more lines up as far as its last known method, which names three methods of
`FFileManagerArc` and two destructors. The scene nodes have a new slot in the middle, before
`GetViewFrustum`: that one returns a volume and is at 10, not 9, and `FLevelSceneNode_FilterActor` is at 11, not 10. For the scene nodes in `READ`
the slot is taken into account; `FShadowSceneNode` then overrides `FilterAttachment`, as on the Mac.

## What the verdicts mean

- `slot placeholder in the map`: the map already calls the body `<Class>_vt<slot>`. The row carries the method's name,
  but this run does not rename it, because other artifacts derive a class and a slot from that spelling.
- `already named`: the map has another name, usually the source file an assert gave it (`Engine_UnTerrain`).
- `refused: stock slot not exported`: mostly slot 3, the deleting destructor, which the DLLs do not export.
- `refused: folded across ...`: the linker merged identical bodies, so one address implements several methods.
- `not in the function map`: a table points at code the map has no row for.

## What is not measured

- **Non-virtual functions that share no unique literal.** Pairing the calls of two matched bodies in order was tried on
  bodies with equal call counts. It agreed with a known name on 12 of 17 callees, so it names nothing.
- **Whether any named body is stock.** That needs a comparison per body (`docs/systems/NATIVE_BODY.md`).

Reproduce:

```sh
make lineage-vtable-names SG1_DUMP=<dump root> UE2RT=<unpacked UE2 Runtime 2226>            # artifacts and this page
make lineage-vtable-names SG1_DUMP=<dump root> UE2RT=<unpacked UE2 Runtime 2226> APPLY=1    # and the names
make lineage-ut2004-names SG1_DUMP=<dump root> UT2004=<unpacked patch>/UT2004-Patch APPLY=1
make slot-override-names SG1_DUMP=<dump root> APPLY=1
make plain-class-names SG1_DUMP=<dump root> UT2004_LINUX=<folder of mac3236> APPLY=1
```
