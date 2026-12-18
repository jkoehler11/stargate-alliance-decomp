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

### The drift rows, attributed to a stock line

`drift` asks whether the *stock trees* disagree, so it says nothing about the fork. `tools/stock-decl-lineage.py`
asks the fork's side of the same question (`inventory/stock_decl_lineage.csv`): for each of the 298 classes the
diff table does not call `same`, which stock line's declaration set -- the same `(kind, name)` read, `super`
included -- equals the fork's.

| the fork's declarations equal | drift rows | what it means |
|---|---:|---|
| both UT2004 builds (3339 and 3374) | **47** | the lines disagree with each other; the fork is on the UT2004 side, so the row is not a fork edit |
| the 126 runtime only | **7** | the fork is on the older lineage for this class |
| the union of the 126 and 3374 sets | **1** | `UnrealEd.SkelPrefsEditProps`, whose `super` is 126's too |
| no stock line | **70** | the fork's own revision, or a line none of these trees carries |

The seven `126-line` rows are `Engine.ObjectPool`, `Engine.VolumeTimer` and five `GamePlay` actions and triggers
(`ACTION_DestroyActor`, `ACTION_SetHidden`, `BlockedPath`, `RockingSkyZoneInfo`, `TriggeredCondition`): the older
lineage has members of theirs that UT2004 dropped and the fork keeps -- object pooling, a `VolumeTimer`'s
`A`/`V`/`TimerFrequency`, `PostBeginPlay` on two of the actions. Three of the 47 UT2004-line rows (`Engine.Admin`,
`Engine.KVehicle`, `Engine.KVehicleFactory`) also carry their UT2004 `super`.

**The 70 `none` rows are where the fork's own revision sits, and the artifact names it.** 57 of them carry at
least one declaration no stock line has -- **857** in total, concentrated in `Engine.Pawn` (136),
`Engine.PlayerController` (120), `Engine.Actor` (83), `Engine.Weapon` (63) and `Engine.Controller` (49).
`Core.Object`'s additions are the 2005 log surface (`ClearLogFilter`, `ListLogFilters`, `MarkForSaveGame`,
`PadString`, `struct LiveUser`), `Engine.Actor`'s are the `MSGT_*`/`MSGC_*` message constants, and
`Editor.EditorEngine`'s are editor switches (`UseOldInterface`, `UseClassicMoveActors`, `DontUseArcball`). The
shape was read here as a build newer than UT2004's. That reading is withdrawn: the engine was cut at 3236, older than
both UT2004 trees above (`docs/ENGINE_LINEAGE.md` §3), and `docs/systems/FORK_BODIES.md` compares with that build. All 39 `fork` rows land in `none`, which
is the control: a class the stocks agree on and the fork differs from cannot equal a line.

`inventory/stock_decl_lineage_names.csv` carries the 3,096 declarations that decide these verdicts, each with its
presence in the fork and in 3374, 3339 and 126, so a row's verdict can be re-read without the trees. `--check`
reconciles the class rows against the diff table and the declaration rows against the class rows, with no dump.

## The type surface: 34 of 4,067 shared properties change type

Every table above compares declaration **names**, so a property that keeps its name and changes its type is `same`
to all of them -- and a type change is exactly what the compile loop's first error was. `tools/stock-type-diff.py`
reads the same `ScriptText` on both sides at type level: every `var` and every struct member, each side's type as
its own text spells it plus the property class the compiler would emit (`byte Data[1024]` is a
`FixedArrayProperty`, `array<pointer<class FOctreeNode*>>` an `ArrayProperty`).

    make stock-type-diff          # the dump and the three stock trees

**Of the 553 classes a shared package carries on both sides, 4,067 properties are declared by both and 4,034 are
the same type.** 33 differ over 25 classes -- `Engine` 24, `IpDrv` 5, `Fire` 3, `Editor` 1, `UnrealEd` 1 -- and one
of 514 struct members differs. 37 of those classes have no class in the 3374 primary and are read against 126.

| change | rows | what it is |
|---|---:|---|
| `pointer-target` | 14 | stock spells `pointer<class FCacheFileManager*>`; the fork spells `pointer` |
| `IntProperty->PointerProperty` | 7 | stock `var pointer X;` against the fork's `var const int X;` |
| `ObjectProperty->PointerProperty` | 3 | the fork names the object type, stock a typed pointer |
| `object-class` | 5 | a different class for the same property (`material` against `texture`) |
| `fixed-array` | 2 | `sound ImpactSound[MAX_IMPACT_SOUNDS]` against a scalar `sound` |
| `ByteProperty->ObjectProperty` | 1 | `byte Data[1024]` against a `SoundData` |
| `NameProperty->ByteProperty` | 1 | `WeaponAttachment.FiringMode`: `name` against `byte` |
| `StructProperty->FloatProperty` | 1 | `AnimNotify_Sound.Volume`: `Range` against `float` |

The dominant family is not a game change at all: **24 of the 34 rows are a native pointer whose C++ target only
the stock text names.** The fork's text writes `var protected const native pointer FileManager;` where 3374 writes
`var pointer<class FCacheFileManager*> FileManager;`, and writes `var const int ConstraintsVtbl;` where 3374 writes
`var pointer ConstraintsVtbl;`. Both sides compile the property to a pointer in the first case; in the second the
fork's declaration is an `IntProperty` and the stock's a `PointerProperty`, which is the one place the two builds'
compiled property classes have to disagree. Twelve rows are real type changes at the declaration level:

| class | property | fork | stock | change |
|---|---|---|---|---|
| `WeaponAttachment` | `FiringMode` | `name` | `byte` | property class |
| `AnimNotify_Sound` | `Volume` | `Range` | `float` | property class |
| `Projectile` | `ImpactSound`, `SpawnSound` | `sound[..]` | `sound` | fixed array |
| `Sound` | `Data` | `byte[1024]` | `SoundData` | property class |
| `LiftCenter` | `RecommendedTrigger` | `actor` | `trigger` | class |
| `ParticleEmitter` | `Texture` | `material` | `texture` | class |
| `Vehicle` | `VehicleIcon` | `material` | `SVehicleIcon` | class |
| `ParticleMaterial` | `BitmapMaterial` (var and struct member) | `material` | `BitmapMaterial` | class |

Four of the five `object-class` rows widen the fork's property to a base (`material` for `texture`, `actor` for
`trigger`), so they are the fork accepting more than stock, not less.

**The two compile-loop properties are answered, and neither is a declaration change.** The 3374 run's first type
error was `GravCranePowerEmitter.uc(12): Can't convert 'StrProperty' to 'NameProperty'` on
`BeamEmitter(Emitters[0]).BeamEndPoints[i].ActorTag = name(Tag$i)`; `inventory/stock_type_probes.csv` reads
`ActorTag` as a `name` in **all four** trees (fork, 3374, 3339, 126), so the declarations agree and the error is the
3374 compiler's own conversion rule for `name(<string expression>)`, not a member the fork renamed. The 126
runtime's error, `Unrecognized member 'Opacity' in class 'ParticleEmitter'`, reads `Opacity` as a `float` in the
fork and in both UT2004 trees and **absent** from 126 -- a member the older lineage does not carry, which is what
"the 126 runtime is older than the fork's base for that member" means when it is measured instead of asserted.

**The compiled property table is the control on the text read, and it agrees.** `inventory/class_properties.csv`
is the fork's own record of every property's class, so each text-derived class can be checked against the package:
of the **4,067** shared properties, **3,966 agree**, and the 101 that do not are all explained by what text cannot
say -- **64** a bare enum name that only the package resolves to a `ByteProperty`, **29** a native struct name the
fork spells as an object type (`ActorRenderDataPtr`, compiled `StructProperty`), **8** a fixed array whose class is
its element's (below). **0 are unexplained**, and `--check` fails on one that is. Three of the 34 rows carry that
`native-struct` note; the rest are text and compiled class agreeing.

A fixed array is worth spelling out because it is a text-level fact in this build: `byte Data[1024]` compiles to a
single `UByteProperty` whose dimension is recorded beside the class (`inventory/value_layouts.csv` serialises "the
Inner's rule ArrayDim times"), so `fixed-array` is a row this diff can see and the property record cannot. The
`array<...>` form is an `ArrayProperty` on both sides of the record and the text, and neither form was counted as a
type change before this measurement.

**Two properties the text cannot decide, and how they are handled.** Where one class's text declares one name twice
with two different types (an `#ifdef` pair the build guard does not remove), the text cannot say which is compiled;
such a property is counted in `vars_ambiguous_text` rather than joined. The count here is **0**, so every row above
is a single declaration on each side.

**What this does not claim.** The type is what each side's text *spells*; a canonical spelling is not a compiled
record, and the 24 pointer rows show how far apart the two texts' spelling habits are. The rows say nothing about
what any property does, and a property only one side declares is the name-level table's row, not this one's. The
script-side diff is still declaration-level: a body's behaviour is 3.6's.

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
lineage and **1,563** have no stock twin of any lineage checked so far -- a number the whole-tree scan
below cuts to **1,513**, because 50 of them are named by a stock package of another name. The rows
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

## Every stock package, by class name

The same-package join can only see a class that kept its package. `tools/stock-twin-scan.py` drops that
assumption: it reads every class export of all **81 stock packages** in the three trees (35 + 35 + 11) and joins
the fork's 2,319 class names to them, case-folded, so `Gameplay` and `GamePlay` are one package
(`inventory/stock_twin_scan.csv`).

| the class name is declared by | classes | of which |
|---|---:|---|
| a stock package of the same name | **624** | 553 of the shared seven, 71 of `GUI` (126) |
| only a differently named stock package | **50** | listed below |
| no stock package | **1,645** | 1,513 of the eleven, 132 of the shared seven |

The 50 are the fork's relocated stock classes, by package: **38 `StargateGame`** -> `UnrealGame` 32 (`UnrealPawn`,
`UnrealPlayer`, `TeamAI`, `DeathMatch`, `CTFGame`, `CTFFlag`, `GameObject`, `TriggeredObjective`, ...),
`XInterface` 3 (`DrawOpBase`, `DrawOpImage`, `DrawOpText`), `XWeapons` 2 (`ShieldEffect`, `LimitationVolume`),
`XEffects` 1 (`DirtImpact`); **7 `StargateContent`** -> `XWeapons` 4 (`GRENADE`, `SNIPERRIFLE`, `GrenadeAmmo`,
`SniperRiflePickup`), `GamePlay` 1 (`ACTION_Jump`), `XPickups` 1 (`ShieldPickup`), `UnrealGame` 1
(`TeamVoicePack`); **3 `GUI`** -> `XInterface` (`GUISectionBackground`, `PropertyManagerBase`, `moSlider`);
**2 `StargateMenus`** -> `RTInterface` (`MainMenu`, `QuitPage`).

So of the eleven packages' 1,634 classes, **1,513 appear in no stock package of any name**, and the 50 are exactly
the difference from the 1,563 this page carried. `UWindow` (78), `UDebugMenu` (38), `AmbientCreatures` (18),
`UPreview` (4) and the fork's own three content packages (`Sharpeffects` 158, `StargateVehicles` 142,
`Stargateeffects` 77) declare nothing any stock tree carries.

Two cross-checks fall out of the artifacts. The shared seven's 132 twinless classes are 134 in the diff table: the
two extra rows are `GamePlay.ACTION_ChangeTeam` and `GamePlay.counter`, whose 126 class export exists but whose
`ScriptText` does not parse, which is why the declaration table cannot compare them. The 50 are resolved below:
**11 are copies and 39 are fork classes that reuse the name**.

## The 50 relocated classes: 11 copies, 39 forks

`tools/stock-decl-relocated.py` joins each of the 50 names from the twin scan to the stock class it shares a name
with and compares the declaration sets with the same `(kind, name)` rule as the 4.8x diff. It writes
`inventory/stock_decl_relocated.csv` (50 rows), `inventory/stock_decl_relocated_names.csv` (919 declaration rows)
and `inventory/stock_decl_relocated_summary.csv`.

| fork package | classes | same | fork | stock target(s) |
|---|---:|---:|---:|---|
| `StargateGame` | 38 | 10 | 28 | `UnrealGame` 32, `XInterface` 3, `XWeapons` 2, `XEffects` 1 |
| `StargateContent` | 7 | 0 | 7 | `XWeapons` 4, `GamePlay` 1, `XPickups` 1, `UnrealGame` 1 |
| `GUI` | 3 | 1 | 2 | `XInterface` 3 |
| `StargateMenus` | 2 | 0 | 2 | `RTInterface` 2 |
| **total** | **50** | **11** | **39** | |

The 50 carry **746 declarations**. Against the primary 3374 namesake there are **291 fork-only** declarations and
**658 stock-only**; the per-line names artifact has **919** differing rows (276 `fork-add`, 643 `fork-drop`). The
39 forks are not shallow renames: `StargateGame.UnrealPawn` has 60 declarations, 26 fork-only and 17 stock-only;
`TeamAI` 38, 17/25; `StargateContent.GRENADE` 61, 60/17; `GUI.GUISectionBackground` 1, 2/30;
`StargateContent.TeamVoicePack` 50, 2/42; `StargateGame.CTFFlag` 20, 0/1. The 11 copies are
`StargateGame.CTFMessage` (19), `GameObject` (40), `DrawOpImage` (8), `DrawOpText` (6), `KeyInventory` (3),
`KeyPickup` (2), `SayMessagePlus` (5), `SnipingVolume` (3), `StartupMessage` (6), `TeamSayMessagePlus` (2) and
`GUI.PropertyManagerBase` (1).

So `StargateGame.UnrealPawn` is **not** a copy of `UnrealGame.UnrealPawn`: it is a fork class that reuses the name.
The 50 relocated names are 11 copies and 39 forks, not 50 copies. `--check` reconciles the population against the
twin scan and the 919 names against the class rows without a dump or a write.

| artifact | rows | what a row is |
|---|---:|---|
| `inventory/stock_decl_relocated.csv` | 50 | one relocated class, its target package, present lines, verdict and counts |
| `inventory/stock_decl_relocated_names.csv` | 919 | one differing declaration, its presence over the fork and the stock lines |
| `inventory/stock_decl_relocated_summary.csv` | 14 | the totals this section renders |

## Not measured

* What any of these classes do. The bodies are the script decompilation (`$WORK/UnrealScript`), which by
  policy is not committed.
* The C++ side of the fork beyond ucpp natives. Only native declarations show up in the class table;
  changes inside stock engine functions are invisible to this measurement and belong to 4.8's native half.
* The fork's own 2005 engine revision. The drift rows are attributed (47 on the UT2004 line, 7 on the 126
  line, 1 the union, 70 on no line), but "on no line" is not "Perception's": it is also what a later UE2.5
  build than 3374 would look like, and no tree here dates those 857 declarations.
* The native body of a relocated class. The diff is declaration-only and reads the stock `ScriptText`; a native-only
  namesake would be `no-stock-text` rather than a copy.
