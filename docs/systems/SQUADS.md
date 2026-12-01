# Squad rosters: the member list is references, the pawn chain closes, and every spawner names one

`docs/systems/AI.md` ends its chain at "the roster is a class default". The defaults reader
(`tools/class-defaults.py`) resolves those blocks, so this is the roster data itself — and the last hop of the
chain, which this page used to call a run of serial numbers, is a run of **object references**. The map side
is the other half: a spawner names a placed roster actor through its `Squad` property, so a map's encounters
resolve to their pawns without the game running.

    python3 tools/squad-rosters.py DUMP/System -o inventory   # 66 rows + 138 members + 619 spawner names
    python3 tools/squad-rosters.py DUMP/System --class SQUAD_Anubis --walk
    python3 tools/squad-rosters.py --check                    # the committed artifacts, no dump
    python3 tools/squad-rosters.py --check-doc docs/systems/SQUADS.md

    python3 tools/map-squads.py DUMP/Maps -o inventory        # the map-side join + player starts
    python3 tools/map-squads.py --check
    python3 tools/map-squads.py --check-doc docs/systems/SQUADS.md

## What a roster class contains

`SquadRoster` is a `StargateGame` class with **66 subclasses**: **58 in `StargateContent`**, **7 in
`StargateVehicles`** and **one that extends another roster** (`SQUAD_GoauldGrahamCoulder`, below). Its
declared properties are the AI vocabulary a squad is authored with: `RosterString`, `PawnTag`, `SquadTag`,
`Members`, the three order presets (`MovePreset`, `ShootPreset`, `EngagementPreset`), `CombatEvent`,
`DeathEvent`, `bAllowMoraleFailure`, `bCanLeaveTurrets`, `bCanUseTurrets`.

**All 66 read**, 58 at block offset `+0x5D` and 8 (the vehicle classes and the derived roster) at `+0x5F` — a
uniform result that is itself the check: a locator gone wrong would scatter the offsets. Each reads
`RosterString` (authoring prose, longest 39 characters), `PawnTag` and `Members`.

<!-- generated:squad-rosters -->
| | |
|---|---:|
| `SQUAD_*` classes | 66 |
| defaults block read | **66** |
| with a `PawnTag` | 66 |
| total members | **138** |
| rosters holding more than one | 15 |
| member classes | 57 |
| pawn classes named | **53** |
| members whose class names no `PawnClass` | 0 |

The largest rosters: `SQUAD_Jaffa_Full_Patrol` 16, `SQUAD_Scarab` 7, `SQUAD_Replicator` 7, `SQUAD_Jaffa_Patrol` 7, `SQUAD_JaffaSerpentM_Patrol` 6, `SQUAD_JaffaSerpentL_Patrol` 6.

Every one of the 138 members resolves to an export named `SquadMember<n>` whose outer is its roster's own `Class` export, and the member's class carries the `PawnClass` default: **53 pawn classes** across the corpus.
<!-- /generated:squad-rosters -->

`PawnTag` is authoring metadata, not a unique key: `Dropturret` is shared by three rosters,
`SQUAD_Extrenite_Quad` by two, and both `JaffaSerpentL_Patrol` and `JaffaSerpentL_Single` by two each. The class
name is the key; the tag is what the designer called it.

## A roster can extend another roster

The population was read as "the classes whose *super* is `SquadRoster`", which is 65. `classes.csv` declares
one more that reaches the root one level down: **`SQUAD_GoauldGrahamCoulder` extends `SQUAD_GrahamCoulder`**,
and two of `M18D`'s spawners name exactly that class. It is a roster in its own right — its own defaults block
at `+0x5F`, its own `RosterString` ("Goauld Graham Coulder Roster"), `PawnTag` and one member,
`Roster_GoauldGrahamCoulder`.

Its member names **no `PawnClass` of its own**: `Roster_GoauldGrahamCoulder` extends `Roster_GrahamCoulder`,
which is where `StargateContent.GrahamCoulder` is set. Reading only the member class's own block reported a
member with no pawn; the lookup now walks the class chain, so the roster resolves like its parent — same pawn,
different roster string. `squad-rosters.py --check` now refuses a roster with no row by walking `classes.csv`
to the root, which is the gate that would have caught this in the first place.

## The member list is a count and one reference per member

`Members` is declared `array<export editinline RosterEntry>`, and the payload is a **count and then one compact
index per member** — the same object-reference encoding every other `Array` of objects in this format uses.
Each index resolves to an export named `SquadMember<n>` whose outer is the roster's own `Class` export, so the
member and its roster are one object tree:

| roster | members | exports | class |
|---|---:|---|---|
| `SQUAD_Anubis` | 1 | 7589 | `Roster_Anubis` |
| `SQUAD_ExtreniteChild` | 4 | 7597–7600 | `Roster_ExtreniteChild` |
| `SQUAD_Jaffa_Full_Patrol` | 16 | 7661–7676 | `Roster_JaffaSerpentL` |
| `SQUAD_Teltak_Single` | 1 | 2543 | `Roster_Teltak` |

**The earlier reading decoded the two bytes as a little-endian u16.** `0x7665` is 30,309 that way and **7,589**
as the index codec reads it, and 7,589 is `SquadMember0` of `SQUAD_Anubis` — an export owned by the roster's
own `Class` export. The old numbers were consecutive because the *low byte* of a two-byte index increments with
the index, which is exactly what a serial number would do; nothing in the build indexes by them, which the
earlier note recorded as "what table they index is not established" (`docs/UNKNOWNS.md` U51). There is no table:
they index the package.

## The pawn chain closes

A member's *class* is a `Roster_<Pawn>` class (`Roster_Anubis`, `Roster_JaffaSerpentL`, …), and that class
carries the `PawnClass` default. So `roster → member → member class → PawnClass` resolves entirely from the
package:

```
SQUAD_Jaffa_Full_Patrol.Members(0..15) -> 16 x Roster_JaffaSerpentL -> PawnClass = StargateContent.JaffaSerpentL
SQUAD_Teltak_Single.Members(0)         -> Roster_Teltak             -> PawnClass = StargateVehicles.Teltak
```

**Every one of the members resolves to an export, and every member class names a `PawnClass`** — 0 refusals over
the corpus. The pawn classes are 53 distinct classes across 138 members, and each one is a class
`inventory/classes.csv` declares (`Anubis` under `NPC`, `JaffaSerpentL` under `JaffaBase`, `Thor` under
`StargatePawn`).

## The seven vehicle rosters are `StargateVehicles` classes

`SQUAD_Alkesh_Bomber_Single`, `SQUAD_DeathGlider_Single`, `SQUAD_Goauld_Drone_Single`,
`SQUAD_Goauld_Killer_Droid_Single`, `SQUAD_HoverTankPilots`, `SQUAD_HoverTank_Single` and `SQUAD_Teltak_Single`
were recorded here as classes "inventoried in `classes.csv` but with no `Class` export", guessed to be defined
in a map. `inventory/classes.csv` already named their package: **`StargateVehicles`**, and the reader was
looking in `StargateContent.u` only. With the package taken from the census, all seven read at the same rule and
name their vehicle pawns (`AlkeshBomber`, `DeathGlider`, `GoauldDrone`, `GoauldKillerDroid`, `HoverTank`,
`Teltak`).

## Order presets: the rosters say which preset, the preset class says how

15 of the 66 rosters set an order preset, and every value is an **inline object** whose class is the preset:

| preset | rosters |
|---|---:|
| `Gameplay.ENGAGE_ORDER_ShootOnSight` | 13 |
| `Gameplay.SHOOT_ORDER_Burst` | 1 |
| `Gameplay.MOVE_ORDER_Charge` + `SHOOT_ORDER_Burst` | 1 |

`MOVE_ORDER_*`, `SHOOT_ORDER_*` and `ENGAGE_ORDER_*` are the `MoveOrder`, `ShootOrder` and `EngagementOrder`
classes `RosterEntry` declares, so the preset's *numbers* (its own defaults) are the next layer — named here,
not read.

## The spawner's `SuggestedSquadScript` name resolves to nothing in the build

`inventory/squad_scripts.csv` carries **619 distinct** `TSS_*`/`AI_*` names over the 61 maps whose spawners set
the property — 721 spawner rows between them. **None of the 18 packages names any of them**: a scan of every
`System/*.u` name table finds **0** of the 619, and none of the six `System/*.ini` files does either — the
control is that `SQUAD_Anubis` is in `StargateContent.u`'s name table, so the scan reads the right tables.
`inventory/squad_script_names.csv` is that census.

So the spawner-side name and the roster class are two name spaces, and the property that does join them is the
spawner's own **`Squad` object reference**, which points at a placed `SQUAD_*` actor in the same map
(`Squad=SQUAD_SGC'SQUAD_SGC1'` in `M00`).

## The map-side join: every spawner names a placed roster

`IntelligentSpawner.Squad` is declared `var() export editinline SquadRoster Squad`, and in a map it carries an
object reference whose value is a placed actor of the roster class itself. `tools/map-squads.py` reads that tag
on every export of the 73 maps and refuses a reference until three things agree: the compact index resolves to
an export of the *same* package, that export's class is the class the value names, and its name is that class
plus a serial (`SQUAD_SGC1`). A read that lost a byte lands on some other export and fails all three.

<!-- generated:map-squads -->
| | |
|---|---:|
| maps with a roster reference | 62 |
| references (one placed roster each) | **820** |
| `IntelligentSpawner` | 807 |
| other carrier classes | 13 |
| roster classes named | 39 of 66 |
| most-named roster | `SQUAD_JaffaHorusL_Single` 107 |
| placed roster actors | 891 |
| named by a spawner | 820 |
| overriding `Members` | 816 |
| member archetypes | 1156 |
| archetypes with their own payload | 305 |
| ... overriding `PawnClass` | 16 |
| spawner exports naming no roster | 7 |
| placed `PlayerStart`s | 425 |
| with a `RosterNumber` tag | 201 |

`RosterNumber` values among the tagged starts: 0 51, 1 50, 2 50, 3 50.
<!-- /generated:map-squads -->

The join is one name space over the whole campaign: **39 of the 66 roster classes** are placed by some map, and
the four that carry the most encounters are `SQUAD_JaffaHorusL_Single` (107 references),
`SQUAD_JaffaSerpentL_Single` (103), `SQUAD_JaffaJackalM_Single` (90) and `SQUAD_Haaken` (76). A placed
`SQUAD_*` actor serves exactly one spawner: all 820 `(map, actor)` pairs are distinct, so the roster actor is
the spawner's own copy, not a shared instance.

**Two classes name a roster, not one.** 13 `HaakenPod` actors in `M21A`, `M21B` and `M21D` carry both `Squad`
and `SuggestedSquadScript`, each pointing at a `SQUAD_Haaken` actor of its own — a pod is a spawner the class
name does not say so.

**Seven spawner exports name no roster** (`inventory/map_squad_residue.csv`): the one `IntelligentSpawner` in
`M04B`, four `ScriptedSpawner`s (`M04B` ×3, `M16A`) and the two `FishSpawner`s (`M17B`, `M18B`). The last six
are other classes — a `ScriptedSpawner` runs `Actions`, a `FishSpawner` places ambience — and only the
`IntelligentSpawner` is the case `IntelligentSpawner.SpawnNewSquad` warns about: `if(Squad == none)
Warn(string(self) @ "No Squad Information! Can't spawn anything so commiting suicide.")`. So **807 of the 808
`IntelligentSpawner`s in the build name a roster, and one cannot spawn.**

## A placed roster is a copy, and the member archetypes are the mission's edits

The class defaults are a template; the map's copy is the unit. **891 placed `SQUAD_*` actors** exist across
the 73 maps, **820 of them named by a spawner** (the other 71 are placed and referenced by nothing the
`.unr` records as a `Squad`). **816 override `Members`**, and the overrides are the authored surface, in
this order of frequency: `Members` 816, `EngagementPreset` 571, `MovePreset` 516, `DeathEvent` 454,
`ShootPreset` 412, `PawnTag` 294, `CombatEvent` 228, `bAllowMoraleFailure` 195, `bCanUseTurrets` 97,
`SquadTag` 48 — so a mission does not inherit a class's order presets or death event, it sets them.

Each member the placed roster owns is its own archetype in the map (a `Roster_<Pawn>` export): **1,156 of
them**, of which **305 carry a payload of their own** and 851 inherit everything. What they set is the
per-pawn edit: `MovePreset` 137, `ShootPreset` 132, `DeathEvent` 95, `PlayerName` 93, `PawnTag` 91,
`EngagementPreset` 63, `AdditionalEquipment` 42, `bUseRequiredEquipment` 34, then the alertness ladder
(`Suspicious`/`Alert`/`Relaxed` sight and hearing), `FavoriteWeapon` 27, `FaceType` 19, `Health` 18 — and
**16 swap the pawn class itself**, e.g. a `Roster_JaffaSerpentH` archetype carrying
`PawnClass=Class'Core.JaffaSerpentM'` in `M10A`. So a mission can re-arm, rename, re-face, re-tune and
*re-type* a squad member without a new roster class: `inventory/map_rosters.csv` and
`inventory/map_roster_members.csv` are that census.

**None of the 1,156 placed member archetypes sets `RosterNumber`.** The number is not authored on the map
side at all; it is the roster's index, assigned by `UnrealTeamInfo` (`Roster[i].RosterNumber = i`) and
carried by the class's own `RosterEntry` defaults (`inventory/squad_members.csv`).
## Player starts: `RosterNumber` reserves a start for a squad slot

The other half of the map side is where a *player* enters. `PlayerStart.RosterNumber` is declared
`var() int RosterNumber;  // prefered Roster Number when spawning -1 for none`, and 201 of the 425 placed
player starts carry it (the rest keep the class default `-1`). The values are the four slots and nothing else —
0: 51, 1: 50, 2: 50, 3: 50 — and they are placed in sets: **50 maps carry a full 0, 1, 2, 3 set**, `M17A`
carries two of each (eight tagged starts), and `M15B` carries slot 0 alone.

The rule is `StoryModeGame.RatePlayerStart` (shipped `ScriptText`, `StargateGame.u`):

```
if( P.RosterNumber >= 0 )
{
    if( P.RosterNumber == Player.RosterNumber )
        return 2*Score;      // a slot match wins the rating outright
    else
        return 1;            // a start reserved for another slot is refused
}
```

so a tagged start is only ever taken by the player whose slot matches, and an untagged one is open to anybody.
The number is the roster entry's index: `RosterEntry` declares `var int RosterNumber; //index in current
Roster`, `UnrealTeamInfo` sets `Roster[i].RosterNumber = i`, and the story game hands it to the controller with
`NewPlayer.SetPawnClass(InClass, ChosenRoster.PlayerName, ChosenRoster.RosterNumber)`. `TeamAI` then splits the
bots with it: with `Level.bSplitCoop` the entry numbered `1` leads the first squad and any `>= 2` goes to the
second (`AddHumanSquad` splits at `>= 2` / `== 0` otherwise).

## Regenerating these numbers

`make squad-rosters` writes `inventory/squad_rosters.csv` (66 rows), `inventory/squad_members.csv` (138 rows)
and `inventory/squad_script_names.csv` (619 rows) from `DUMP/System`, and `--check` holds all three without a
dump: one row per member index in order, every member named `SquadMember<n>`, every member class a `Roster_*`,
every member a pawn class, each roster's `member_classes`/`pawn_classes` equal to its own member rows, and
every class in `classes.csv` whose chain reaches `SquadRoster` present as a row.

`make map-squads` writes five artifacts from `DUMP/Maps`: `inventory/map_squads.csv` (820 rows),
`inventory/map_squad_residue.csv` (7), `inventory/map_rosters.csv` (891), `inventory/map_roster_members.csv`
(1,156) and `inventory/map_player_starts.csv` (425). `--check` joins them without a dump — every roster a map
names is a row of the roster census, its member/pawn columns are that row's, every reference lands on a placed
roster row of the same class, a member's index run is `0..n-1` and matches its roster's count, no actor is both
a reference and a residue, and a start's `source` agrees with its number. Both blocks are rendered from the
artifacts (`--check-doc` in `make ci`).

## The preset classes: eleven blocks, and three that ship none

The 14 classes behind those names are three families under three abstract bases, and the base carries the
plumbing while each preset carries its knobs (`inventory/class_properties.csv`):

| base | declares | subclasses |
|---|---|---:|
| `MoveOrder` | `MoveDuration`, `TargetActor`, `TargetTag`, `bCancelIfUnreachable`, `bTargetSearched` | 6 |
| `ShootOrder` | `ShotsPerBurst`, `bAllowSuppressionFire`, `bForceFire` | 5 |
| `EngagementOrder` | `bCanAttack`, `bCanInvestigate` | 3 |

All three bases are `Abstract` and `EditInlineNew|CollapseCategories`, and each preset is
`EditInlineNew|CollapseCategories` -- a preset is authored as an inline subobject, which is exactly the shape a
roster's preset value has. The six `MoveOrder` presets and their base also carry class flag `0x8000000`, which
is 13 classes in the whole build besides four `AIMSG_*`s and `AIMessage` -- the one mask
`docs/systems/CHECKPOINTS.md`'s legend still leaves unnamed.

Read at their own records, **eleven of the fourteen publish a defaults block and three publish none**
(`tools/order-presets.py`, `make order-presets`, `inventory/order_presets.csv`). Eight of the eleven hold a
single tag, and for five `MoveOrder` presets that tag is the knob the class itself declares
(`MaxCoverRange`, `AllowedRadius`, `bStopWhenHidden`); the two `EngagementOrder` presets set one bool their
base declares (`bCanAttack`, `bCanInvestigate`), and `SHOOT_ORDER_Single` sets the inherited `ShotsPerBurst`.
The three blocks with more than one tag are `SHOOT_ORDER_Burst` (2), `SHOOT_ORDER_Charge` (2) and
`SHOOT_ORDER_Snipe` (3).

**The three with no block at all are `MOVE_ORDER_Charge`, `SHOOT_ORDER_Continuous` and
`ENGAGE_ORDER_WaitUntilDamaged`, and the control is per class rather than the locator's own refusal:** every
offset of each payload parses (157, 94 and 96 offsets) and the most declared property names any of those
parses holds is **0** -- so there is no block anywhere in the payload to relocate, which is the shape
`inventory/class_defaults_misses.csv` calls `empty-block`. They inherit every number and state how they differ
in code: over the fourteen, **26 functions** are declared and **all 26 override a function the base chain
declares, none is new**. `MOVE_ORDER_Charge` -- the only `MoveOrder` any roster names -- is one of the three:
its four overrides (`ShouldUseCover`, `GetMaxDistToTarget`, `GetTargetActor`, `GetTargetDestination`) are its
whole identity, and it sets nothing.

**The bases are not where the numbers live either.** Read at their own records, the three abstract bases ship
**one block between them**: `MoveOrder` publishes a single tag (`bCancelIfUnreachable`), and `ShootOrder` and
`EngagementOrder` publish none -- no offset of their 93- and 94-byte payloads names a property they declare. So
over the family as a whole (17 classes: 14 presets and 3 bases) there are **12 blocks and 5 that ship none**,
and a preset that ships nothing inherits a chain whose only authored default in `GamePlay.u` is that one bool.
That is why the values here are properties and not numbers: for six of the seventeen classes there is no
number in the package to quote.

**Who carries a preset: 21 properties over 10 classes, and the three are declared twice.** `SquadRoster` and
`RosterEntry` both extend `Object` and *each* declares `MovePreset`, `ShootPreset` and `EngagementPreset`
(`StargateGame`), so a squad class and a squad member entry have their own slots -- besides the map's
per-placement override (571/516/412 above). `ACTION_SetBotMoveMode` and `ACTION_SetBotShootMode` take one as an
argument, `BotBase`/`BotSG` hold one per mode, `SquadAIBasic`/`SquadAISG` hold the orders they switch to, and
`CoverInfo` carries one inside a struct (`inventory/order_preset_sites.csv`). At class level only three of the
fourteen are ever named: `ENGAGE_ORDER_ShootOnSight` by 13 rosters, `SHOOT_ORDER_Burst` by 2, `MOVE_ORDER_Charge`
by 1.

The map side names all fourteen (below); the class table is the template, not the whole picture.

The values themselves are content and are not written here; the table is the property names, the count of a
preset's own against its inherited ones, and who names it.

<!-- generated:order-presets -->
| preset | sets | own | rosters |
|---|---|---:|---:|
| `ENGAGE_ORDER_Investigate` | bCanInvestigate | 0 | 0 |
| `ENGAGE_ORDER_ShootOnSight` | bCanAttack | 0 | 13 |
| `ENGAGE_ORDER_WaitUntilDamaged` | *no block* | - | 0 |
| `MOVE_ORDER_Advance` | MaxCoverRange | 1 | 0 |
| `MOVE_ORDER_Charge` | *no block* | - | 1 |
| `MOVE_ORDER_Fallback` | MaxCoverRange | 1 | 0 |
| `MOVE_ORDER_Flee` | bStopWhenHidden | 1 | 0 |
| `MOVE_ORDER_HoldPosition` | AllowedRadius | 1 | 0 |
| `MOVE_ORDER_MaintainCover` | MaxCoverRange | 1 | 0 |
| `SHOOT_ORDER_Burst` | RandomShotsPerBurst, ShotsPerBurst | 1 | 2 |
| `SHOOT_ORDER_Charge` | bChargeFire, ShotsPerBurst | 1 | 0 |
| `SHOOT_ORDER_Continuous` | *no block* | - | 0 |
| `SHOOT_ORDER_Single` | ShotsPerBurst | 0 | 0 |
| `SHOOT_ORDER_Snipe` | RandomShotsPerBurst, DesiredWeaponCharge, ShotsPerBurst | 2 | 0 |
<!-- /generated:order-presets -->

## The map side: every placement names its preset, and a third of those name a target

The class-side table says what each preset *is*. This is what a mission *does* with it: `tools/map-presets.py`
(`make map-presets`, `inventory/map_presets.csv`, `inventory/map_preset_census.csv`) walks the 73 maps and
resolves every `MovePreset`/`ShootPreset`/`EngagementPreset` tag on a placed object to the archetype it names --
**1,933 tags over 61 of the 73 maps**, of which **1,922 resolve** to an export of the map itself whose class is
the class the value names and whose name is that class plus a serial (`MOVE_ORDER_MaintainCover'MOVE_ORDER_MaintainCover1'`).
A reference is counted only when all three hold, so a read that lost a byte lands on some other export and fails
them. **Each archetype belongs to one carrier** -- 1,922 references over 1,922 distinct `(map, export)` pairs --
so the placement owns its copy rather than sharing a tuned one.

**All fourteen are named by a placement, against three by the class defaults.** `ENGAGE_ORDER_ShootOnSight`
leads (606 tags over 57 maps), then `SHOOT_ORDER_Burst` 357 over 45, `MOVE_ORDER_MaintainCover` 296 over 49,
`MOVE_ORDER_Charge` 220 over 39 and `MOVE_ORDER_HoldPosition` 131 over 33; the two rarest are
`MOVE_ORDER_Flee` and `MOVE_ORDER_Fallback`, one placement each. So the variety the class side does not show is
authored here: the class default is a template that names one of three, and the mission picks from all fourteen.

**The carriers are four populations, and one of them is not a roster.** 1,499 tags sit on the placed roster
actors themselves (571 `EngagementPreset` + 516 `MovePreset` + 412 `ShootPreset`, exactly the roster census's
own override counts), **383 on the per-pawn member archetypes** (the archetype a roster's `Members` entry owns,
which is where a sniper's order is differentiated), **38 on placed `ACTION_SetBotMoveMode` actors** and 12 on
placed `RosterEntry` archetypes.

**The placement adds a target before it adds a number.** 1,739 of the 1,922 archetypes carry **no property block
at all** -- they exist to name a preset -- and the 183 that do set only seven property names: `TargetTag` 128,
`MaxCoverRange` 85, `RandomShotsPerBurst` 50, `bForceFire` 50, `bCancelIfUnreachable` 38, `AllowedRadius` 30,
`MoveDuration` 9. Every `TargetTag` is on a `MovePreset` archetype, and **117 of the 128 name a placed actor of
the same map**: 99 a `PathNode`, 7 a `CoverInfo`, 6 a `StaticMeshActor`, 4 a `LookTarget`, 1 a `RoadPathNode`.
The other 11 name nothing placed in their map (seven maps contribute them). So a mission's "hold this position"
is a preset class plus a reference to a navigation point, not a tuned float -- and the numbers a rebuild has to
carry for a preset are mostly in the class, while the placement carries the *where*.

**The one class with no block at all is authored only on the placement.** `MOVE_ORDER_Charge` publishes no
defaults block anywhere in its payload (above), and five of its 220 placed archetypes set properties
(`TargetTag`, `bCancelIfUnreachable`, `MoveDuration`): for that class the map is the only place a value exists.

**Ten tags say `None`, and that is a statement, not a missing value.** An object reference to `None` clears the
preset the class would give the placement: `M19D`'s three `Roster_JaffaJackalSniper` archetypes clear both their
shoot and engagement order, `M10B`/`M10C`'s `Roster_JaffaSerpentH` clear `ShootPreset` (three tags) and
`M17D`'s sniper archetype clears `EngagementPreset`. One further tag is not a preset at all --
`M14B`'s `StaticMeshInstance729` reports a `MovePreset` of type `Byte`, which is a property block the locator took
from the wrong start on a class this reader does not model (its native prefix), and it is counted as
`not-object` rather than as a preset.

The values are content and are not written here: the artifacts carry property names, classes and counts only.
`--check` joins both files against `order_presets.csv` (every named class is one the class side declares, in the
family its property belongs to, and every payload name is one the class's chain declares) and against
`map_rosters.csv` (the placed-roster half must be its own per-property override counts), and re-groups the
census from the per-tag rows so the two cannot drift.

<!-- generated:map-presets -->
| property | preset | overrides | cleared | maps | payload archetypes | targets |
|---|---|---:|---:|---:|---:|---:|
| `MovePreset` | `MOVE_ORDER_Advance` | 61 | 0 | 19 | 11 | 4/8 |
| `MovePreset` | `MOVE_ORDER_Charge` | 220 | 0 | 39 | 5 | 3/5 |
| `MovePreset` | `MOVE_ORDER_Fallback` | 1 | 0 | 1 | 0 | - |
| `MovePreset` | `MOVE_ORDER_Flee` | 1 | 0 | 1 | 1 | 1/1 |
| `MovePreset` | `MOVE_ORDER_HoldPosition` | 131 | 0 | 33 | 33 | 32/33 |
| `MovePreset` | `MOVE_ORDER_MaintainCover` | 296 | 0 | 49 | 83 | 77/81 |
| `ShootPreset` | *(none)* | 0 | 6 | 0 | 0 | - |
| `ShootPreset` | `SHOOT_ORDER_Burst` | 357 | 0 | 45 | 50 | - |
| `ShootPreset` | `SHOOT_ORDER_Charge` | 107 | 0 | 27 | 0 | - |
| `ShootPreset` | `SHOOT_ORDER_Continuous` | 40 | 0 | 23 | 0 | - |
| `ShootPreset` | `SHOOT_ORDER_Single` | 8 | 0 | 5 | 0 | - |
| `ShootPreset` | `SHOOT_ORDER_Snipe` | 56 | 0 | 14 | 0 | - |
| `EngagementPreset` | *(none)* | 0 | 4 | 0 | 0 | - |
| `EngagementPreset` | `ENGAGE_ORDER_Investigate` | 36 | 0 | 14 | 0 | - |
| `EngagementPreset` | `ENGAGE_ORDER_ShootOnSight` | 606 | 0 | 57 | 0 | - |
| `EngagementPreset` | `ENGAGE_ORDER_WaitUntilDamaged` | 2 | 0 | 2 | 0 | - |
<!-- /generated:map-presets -->
