# The fork's script surface

PLAN 4.8 asks what Perception changed against stock Unreal Engine 2.5. On the script side that question
has an exact answer: a class whose `super` lives in a stock package (`Engine`, `Core`, `GamePlay`, `GUI`,
`UWindow`, …) is a place where the fork attaches to the engine. There are **503** such classes, against
**83** distinct stock base classes.

    python3 tools/fork-surface.py            # tables, from the committed class table
    python3 tools/fork-surface.py -o inventory   # + inventory/fork_surface.csv

Source: `inventory/classes.csv` (2,319 classes with `super`, package of super, function and property
counts). This is a class-graph measurement — it says where the fork hooks in, not what the code does.
Behaviour needs the script bodies, which stay outside this repository (AGENTS.md).

## Where the fork attaches

| fork package | classes | functions | properties |
|---|---:|---:|---:|
| `StargateGame` | 165 | 1,243 | 1,779 |
| `Sharpeffects` | 130 | 25 | 74 |
| `StargateContent` | 83 | 348 | 455 |
| `Stargateeffects` | 60 | 34 | 27 |
| `UDebugMenu` | 38 | 155 | 474 |
| `StargateMenus` | 24 | 124 | 109 |
| `StargateVehicles` | 3 | 12 | 26 |
| **total** | **503** | **1,941** | **2,944** |

`StargateGame` carries the gameplay logic: 165 classes holding 1,243 of the 1,941 functions. The two
effects packages together hold 190 classes but only 59 functions — they are class labels for emitters,
not code.

## Which engine classes were touched

| stock base | package | fork subclasses |
|---|---|---:|
| `Emitter` | Engine | 200 |
| `Actor` | Engine | 58 |
| `UWindowPageWindow` | UWindow | 23 |
| `Surface` | Engine | 21 |
| `Pawn` | Engine | 12 |
| `direction` | Engine | 10 |
| `Info` | Engine | 10 |
| `Object` | Core | 10 |
| `Triggers` | Engine | 9 |
| `GUIPage` | GUI | 9 |
| `CameraEffect` | Engine | 8 |
| `SGListBox` | GUI | 7 |
| `StaticMeshActor` | Engine | 6 |
| `Trigger` | Engine | 5 |
| `Interaction` | Engine | 5 |

The shape is what a licensed fork looks like: the engine's extension points (`Emitter`, `Actor`,
`Pawn`, `Info`, `Trigger`, `Surface`) are subclassed, and 200 of the 503 classes are effect emitters.

## Most of the surface is data, not code

| what an insertion class does | classes |
|---|---:|
| adds properties | 237 |
| adds nothing — no functions, no properties | 230 |
| carries native (ucpp) functions | 6 |

Nearly half the insertion classes are **renames that only carry defaults**: `CarpetSurface`,
`ConcreteSurface`, `DirtSurface`, `FabricSurface` and 17 other `Surface` subclasses each declare zero
functions and zero properties — they exist to swap materials. The same is true of much of
`Sharpeffects`.

That matters for effort estimates: the part of the fork that needs *script* reproduction is the 237
classes with added state, and the part that needs *native* reproduction is only these six:

| class | native functions | total functions |
|---|---:|---:|
| `SGOrder` | 4 | 10 |
| `Electrocutor` | 2 | 3 |
| `FarClipChange` | 2 | 3 |
| `SGFontInfo` | 1 | 11 |
| `ShadowManager` | 1 | 3 |
| `StargateHUD` | 1 | 57 |

## Cross-references

* The checkpoint system's writer is `AutosaveCheckpoint`, a `Trigger` subclass in `StargateGame` — one of
  the 5 `Trigger` insertions, and the class behind `docs/systems/CHECKPOINTS.md`.
* Weapons attach through a single layer: `StargateWeapon`, `StargateProjectile`, `StargateWeaponPickup`,
  `StargateWeaponAttachment`, `StargateStationaryWeapon` (all in `StargateGame`), with the concrete guns
  (`P90Prototype`, `PistolPrototype`, …) subclassing those in `StargateContent`.
* `SGOrder` is the one native-heaviest insertion class (4 of 10 functions native) — the natural first
  target for the 4.9 native reconstruction, since its script half cannot execute without the C++ half.

## Correction: the package name is not the discriminator

Measured while writing `docs/systems/UI.md`: `SGListBox` and its seven subclasses live **inside `GUI`**, and
`StargateMenus` has exactly one class whose name starts with `SG`. The fork therefore added classes to
stock-named packages, which makes the 503 insertion points a **lower bound** rather than a count, and rules
out both "package starts with `Stargate`" and "class starts with `SG`" as ways to separate stock from fork.
The stock table this needed is measured below: of the 685 classes in the seven packages the three stock trees share,
**134 have no stock class in any of them; another 70 have a 126 twin but no 3374 twin**.

## The stock table, measured

The gap this page ended on was a stock UE2.5 class table. UT2004's packages ship their own `ScriptText`
(`docs/PACKAGE_SCRIPT_TEXT.md`), and the UE2 Runtime 126/0 tree ships it too, so the table can be read from
them:

    python3 tools/stock-decl-diff.py --dump $(SYSTEM_DIR) \
        --stock 3374=$(WORK)/ut2004/patch/System \
        --stock 3339=$(WORK)/ut2004/server3339/ut-server/System \
        --stock 126=$(HOME)/sg1/tools/ue2rt/x/System -o inventory

`126` is the older UE2 Runtime 2226 tree; the first stock (3374) is the diff base. Seven packages exist under
the same name in all three trees -- `Core`, `Editor`, `Engine`, `Fire`, `GamePlay`, `IpDrv`, `UnrealEd` -- and
they hold **685 of the fork's 2,319 classes**. Of those:

| verdict | classes | meaning |
|---|---:|---|
| identical declarations (3374 base) | **329** | the class is stock, unchanged against the 3374 primary |
| forked (3374 base) | **27** | differs from the 3374 primary; the present stock trees agree |
| version drift | **125** | the stock trees disagree; the fork relation is unresolved |
| no stock class | **134** | no class in any of the three trees |
| secondary 126 row | **70** | no 3374 class; 58 same + 12 fork against 126 |

`inventory/stock_decl_diff.csv` has one row per class (per-kind counts, ours/stock/added/removed);
`inventory/stock_decl_names.csv` has the **125** declarations behind the **39 fork rows** (27 primary + 12
secondary), by name and side; `inventory/stock_decl_summary.csv` has the totals and `secondary_rows=70`.

| kind | added | removed |
|---|---:|---:|
| `var` | 68 | 9 |
| `function` | 38 | 7 |
| `native function` | 1 | 0 |
| `struct` | 0 | 1 |
| `enum` | 1 | 0 |
| `const` | 0 | 0 |
| `state` | 0 | 0 |
| **total** | **108** | **17** |

Of the 39 fork rows, **27 are primary** (`Engine` 24, `GamePlay` 3) and **12 are secondary 126** (`GamePlay`
12: eleven `ACTION_*` classes plus `Ambushpoint`). The 125 drift rows are `Engine` 95, `GamePlay` 14, `IpDrv`
9, `UnrealEd` 4, `Editor` 2, `Core` 1; the 134 no-stock are `Engine` 83, `GamePlay` 49, `UnrealEd` 2. The
large `Weapon`/`Pawn` differences are in the drift bucket, not clean fork changes; do not cite them as fork
edits.

**What the drift bucket measured.** The 3339 and 3374 texts are byte-identical, so with only those two trees
`drift` is 0. The 126/0 lineage differs; adding it moves **125 rows to `drift`** and **70 rows to the
secondary bucket** (58 same, 12 fork). The **27 primary fork rows** are the clean fork changes; the **125
drift rows** are stock-lineage disagreements and stay unresolved. The 12 secondary forks are against 126 only,
not against UT2004. The 126 `GUI` package also gives a partial twin (71 of 148, 38 same / 33 fork; 77
no-stock), but `GUI` is not in the 3374 primary table.

## The 126/0 lineage: it ships the text, and it splits the drift

The UE2 Runtime 2226 (126/0) ships `TextBuffer` text: the run parses **606 classes**, all with the text index
at **9**; the six packages counted carry 633 exports (Core 7, Engine 266, GUI 123, Gameplay 214, Editor 16,
Fire 7), so 27 are not parsed by the run. The package spelling is folded (`Gameplay` -> `GamePlay`); a class
absent from the 3374 primary but present in 126 is now a **secondary row** compared against 126 instead of
being dropped as no-text.

The 70 secondary rows are 61 `GamePlay` (49 same + 12 fork), 5 `Engine` same, 2 `Core` same, 2 `IpDrv` same.
The 12 forks are the GamePlay `ACTION_*` classes plus `Ambushpoint`. The 126 `GUI` partial twin is measured with
a 126-primary run, not this table: 71 of the fork's 148 GUI classes (38 same, 33 fork), 77 no-stock.

`make stock-decl-diff` now reads the 126 tree as a third `--stock`; the committed artifacts are this table.
`stock_decl_summary.csv` carries `secondary_rows=70`.

## The eleven packages with no 3374 twin

The table above covers the seven packages that exist under the same name in all
three trees (685 classes). The other **eleven packages have no 3374 row at all**:
**1,634 classes — 70.5% of the fork's 2,319**.

| package | classes | functions | native functions | states | properties |
|---|---:|---:|---:|---:|---:|
| `StargateContent` | 567 | 1165 | 0 | 202 | 1076 |
| `StargateGame` | 306 | 2427 | 17 | 159 | 2656 |
| `Sharpeffects` | 158 | 33 | 0 | 2 | 120 |
| `GUI` | 148 | 795 | 81 | 1 | 659 |
| `StargateVehicles` | 142 | 400 | 4 | 62 | 455 |
| `StargateMenus` | 98 | 334 | 0 | 0 | 252 |
| `UWindow` | 78 | 723 | 0 | 2 | 558 |
| `Stargateeffects` | 77 | 46 | 0 | 6 | 32 |
| `UDebugMenu` | 38 | 155 | 0 | 1 | 474 |
| `AmbientCreatures` | 18 | 63 | 0 | 11 | 46 |
| `UPreview` | 4 | 11 | 2 | 1 | 20 |
| **total** | **1634** | **6152** | **104** | **447** | **6348** |

The 126/0 lineage gives `GUI` a partial twin — 71 of its 148 classes (38 same,
33 fork; 77 no-stock), so 71 of these 1,634 have a stock declaration in the older
lineage and **1,563** have no stock twin of any lineage checked so far. The rows
are in `inventory/stock_decl_gui.csv` (148 rows; `stock_decl_gui_names.csv`
holds the 716 declarations); `make stock-decl-gui` regenerates them.

Two groups:

* **Engine-side, no UT2004 twin:** `GUI` 148, `UWindow` 78, `UDebugMenu` 38,
  `AmbientCreatures` 18, `UPreview` 4 — **286 classes** (1,747 functions, 83
  native functions, 16 states, 1,757 properties). UT2004 ships `GUI2K4`, not
  `GUI`, and has no `UWindow`/`UDebugMenu`/`UPreview`/`AmbientCreatures` package.
* **Fork packages:** `StargateContent` 567, `StargateGame` 306, `Sharpeffects`
  158, `StargateVehicles` 142, `StargateMenus` 98, `Stargateeffects` 77 —
  **1,348 classes** (4,405 functions, 21 native functions, 431 states, 4,591
  properties).

`stock_decl_diff.csv` has no row for any of these classes: the 4.8x table can
compare only **685 of 2,319 classes (29.5%)**, and its 204 `no-stock` rows are a
different bucket — classes inside a shared package whose name has no stock class.
For the eleven packages there is no stock declaration to diff; the 2005
`ScriptText` and the shipped bytecode are the only oracle. The engine-lineage
second tree (126/0) would only help the seven shared packages and cannot give
these eleven a stock twin.

The counts are sums of `inventory/classes.csv`'s `functions`,
`native_functions`, `states` and `properties` by `package`; the shared set is the
`packages_shared` row of `inventory/stock_decl_summary.csv`.

## Not measured

* What any of these classes do. The bodies are the script decompilation (`$WORK/UnrealScript`), which by
  policy is not committed.
* The C++ side of the fork beyond ucpp natives. Only native declarations show up in the class table;
  changes inside stock engine functions are invisible to this measurement and belong to 4.8's native half.
* The fork's own 2005 engine revision. The 126/0 lineage splits UT2004-versus-2005 drift, but it is not
  Perception's fork lineage; a difference that is neither stock nor clean fork remains unresolved in the
  125 drift rows.
