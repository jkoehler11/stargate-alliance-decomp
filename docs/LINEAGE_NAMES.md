# Names from the engine's own lineage (PLAN 4.8)

Status: **measured** (2026-12-18). Artifacts: `inventory/lineage_vtable_names.csv`, `inventory/lineage_vtable_control.csv`.
Tool: `tools/lineage-vtable-names.py` (`make lineage-vtable-names`; `--check` and `--check-doc` in `make ci`).

`docs/ENGINE_LINEAGE.md` §6 finds one public source of C++ names for this engine: the export tables of Epic's own
Windows DLLs. This page is the first run against them. It uses the UE2 Runtime 2226 `Core.dll` and `Engine.dll`, the
older 126 line from 2003, and it names **virtual methods only**.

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
| named | 558 |
| refused: stock slot not exported | 500 |
| slot placeholder in the map | 462 |
| not in the function map | 100 |
| already named | 74 |
| refused: posterior | 46 |
| refused: folded across methods | 19 |
| refused: folded across classes | 6 |
| refused: thunk | 5 |
| refused: name claimed twice | 2 |
| refused: literal disagrees | 1 |
| **all rows** | **1773** |

| kind of named body | bodies |
|---|---:|
| stock method | 430 |
| fork-class override | 107 |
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

## What the verdicts mean

- `slot placeholder in the map`: the map already calls the body `<Class>_vt<slot>`. The row carries the method's name,
  but this run does not rename it, because other artifacts derive a class and a slot from that spelling.
- `already named`: the map has another name, usually the source file an assert gave it (`Engine_UnTerrain`).
- `refused: stock slot not exported`: mostly slot 3, the deleting destructor, which the DLLs do not export.
- `refused: folded across ...`: the linker merged identical bodies, so one address implements several methods.
- `not in the function map`: a table points at code the map has no row for.

## What is not measured

- **Non-virtual functions.** Nothing here reaches them. The DLLs export those names too, and literals and call edges
  from the bodies named here are the next channel.
- **UT2004 3369 for Windows**, which is this build's own line. A closer table should leave fewer insertions to place.
  It is also what U76 needs.
- **Whether any named body is stock.** That needs a comparison per body (`docs/systems/NATIVE_BODY.md`).

Reproduce:

```sh
make lineage-vtable-names SG1_DUMP=<dump root> UE2RT=<unpacked UE2 Runtime 2226>            # artifacts and this page
make lineage-vtable-names SG1_DUMP=<dump root> UE2RT=<unpacked UE2 Runtime 2226> APPLY=1    # and the names
```
