# Squad rosters: the member list is references, and the pawn chain closes

`docs/systems/AI.md` ends its chain at "the roster is a class default". The defaults reader
(`tools/class-defaults.py`) resolves those blocks, so this is the roster data itself — and the last hop of the
chain, which this page used to call a run of serial numbers, is a run of **object references**.

    python3 tools/squad-rosters.py DUMP/System -o inventory   # 65 rows + 137 members + 619 spawner names
    python3 tools/squad-rosters.py DUMP/System --class SQUAD_Anubis --walk
    python3 tools/squad-rosters.py --check                    # the committed artifacts, no dump
    python3 tools/squad-rosters.py --check-doc docs/systems/SQUADS.md

## What a roster class contains

`SquadRoster` is a `StargateGame` class with **65 subclasses**: **58 in `StargateContent`** and **7 in
`StargateVehicles`**. Its declared properties are the AI vocabulary a squad is authored with: `RosterString`,
`PawnTag`, `SquadTag`, `Members`, the three order presets (`MovePreset`, `ShootPreset`, `EngagementPreset`),
`CombatEvent`, `DeathEvent`, `bAllowMoraleFailure`, `bCanLeaveTurrets`, `bCanUseTurrets`.

**All 65 read**, every one at block offset `+0x5D` (95 on the seven vehicle classes) — a uniform result that is
itself the check: a locator gone wrong would scatter the offsets. Each reads `RosterString` (authoring prose,
longest 39 characters), `PawnTag` and `Members`.

<!-- generated:squad-rosters -->
| | |
|---|---:|
| `SQUAD_*` classes | 65 |
| defaults block read | **65** |
| with a `PawnTag` | 65 |
| total members | **137** |
| rosters holding more than one | 15 |
| member classes | 56 |
| pawn classes named | **53** |
| members whose class names no `PawnClass` | 0 |

The largest rosters: `SQUAD_Jaffa_Full_Patrol` 16, `SQUAD_Scarab` 7, `SQUAD_Replicator` 7, `SQUAD_Jaffa_Patrol` 7, `SQUAD_JaffaSerpentM_Patrol` 6, `SQUAD_JaffaSerpentL_Patrol` 6.

Every one of the 137 members resolves to an export named `SquadMember<n>` whose outer is its roster's own `Class` export, and the member's class carries the `PawnClass` default: **53 pawn classes** across the corpus.
<!-- /generated:squad-rosters -->

`PawnTag` is authoring metadata, not a unique key: `Dropturret` is shared by three rosters,
`SQUAD_Extrenite_Quad` by two, and both `JaffaSerpentL_Patrol` and `JaffaSerpentL_Single` by two each. The class
name is the key; the tag is what the designer called it.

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
the corpus. The pawn classes are 53 distinct classes across 137 members, and each one is a class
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

15 of the 65 rosters set an order preset, and every value is an **inline object** whose class is the preset:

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
(`Squad=SQUAD_SGC'SQUAD_SGC1'` in `M00`). That join is the map-side instrument this page leaves next.

## Regenerating these numbers

`make squad-rosters` writes `inventory/squad_rosters.csv` (65 rows), `inventory/squad_members.csv` (137 rows)
and `inventory/squad_script_names.csv` (619 rows) from `DUMP/System`, and `--check` holds all three without a
dump: one row per member index in order, every member named `SquadMember<n>`, every member class a `Roster_*`,
every member a pawn class, and each roster's `member_classes`/`pawn_classes` equal to its own member rows. The
page's block is rendered from the two roster files (`--check-doc` in `make ci`).

## Not measured

* The preset classes' own defaults — the numbers behind `ENGAGE_ORDER_ShootOnSight`, `MOVE_ORDER_Charge` and
  `SHOOT_ORDER_Burst` (`docs/CLASS_DEFAULTS.md` is the reader; the values are content).
* The map-side join: which placed `SQUAD_*` actor each `IntelligentSpawner.Squad` names, and how many of a map's
  P-1..P-4 player starts take which roster.
* What the game does with a member's `RosterNumber` at spawn time — the placed `RosterEntry` actors carry 0..3,
  the class defaults carry none.
