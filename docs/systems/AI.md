# AI: state machines, a thin order vocabulary, and spawner-driven enemies

PLAN 8.3 lists AI (`AIScript`/`AIMsgManager`) as a system to write up. Measured from the class graph, the
system has three separable parts: a bot controller tree that carries almost all of the behaviour as
UnrealScript **states**, a small order vocabulary that is native at its base, and an enemy population that
is spawned rather than placed.

    python3 tools/class-graph.py --root AIController --root AIMessage --root Order -o inventory

Output: `inventory/class_graph.csv` (61 classes with states, functions, natives, properties, map placement
and checkpoint instances). Reads committed CSVs only.

## The tree

| root | subclasses | states | functions | native |
|---|---:|---:|---:|---:|
| `AIController` | 45 | 165 | 758 | 5 |
| `BotBase` (a subtree of the above) | 26 | 137 | 558 | 4 |
| `AIMessage` | 4 | 0 | 26 | 0 |
| `Order` | 12 | 0 | 17 | 4 |

The core of it is one class: **`BotEnemy` holds 41 states, 168 functions and 92 properties** on its own.
Next by state count are `AlkeshBomberBot` 13, `BotSG` 10, `ReetouBot` 9, `TeltakBot` 8, `PteroBossBot` 7.
`BotBase` above it has 5 states and `ScriptedController` (GamePlay) 2, so the chain is
`ScriptedController` → `BotBase` → `BotEnemy` → 26 concrete bots, with behaviour accumulating in states
rather than in functions: 165 states against 758 functions across the tree, and the count per class tracks
"how many distinct combat behaviours" far better than the function count does.

Two branches sit outside the bot tree: the turret controllers (`GoaAutoTurretController` and MK2, 5 states
each, with `AirborneTurretController` and the attached Alkesh/DeathGlider/mothership variants below them)
and the ambient creatures (`TransientAmbientCreature`, 1 state).

## Squads talk in three messages

`AIMessage` has exactly four subclasses in the whole game: the base `AIMSG_Stargate` (10 functions) and
`AIMSG_Cloak`, `AIMSG_ConcentrateFire`, `AIMSG_TakeCover`. So squad coordination is a vocabulary of three
behaviours — cloak, concentrate fire, take cover — over an `AIMsgManager` that dispatches them. That is a
small, tractable surface for the rebuild compared with the controller tree.

## Orders are mostly data

`Order` (Engine) has 12 subclasses: `SGOrder` and eleven `SGOrder*` leaves.

| class | functions | properties | native |
|---|---:|---:|---:|
| `SGOrder` | 10 | 22 | 4 |
| `SGOrderAttack` | 1 | 0 | 0 |
| `SGOrderGoto` | 2 | 0 | 0 |
| `SGOrderHold` | 2 | 0 | 0 |
| `SGOrderFollow` / `OpenFire` | 1 | 0 | 0 |
| `SGOrderDecypher` / `Engineer` / `HoldFire` / `Mission` / `TakePoint` / `Use` | 0 | 0 | 0 |

Eleven of the twelve add two functions or fewer, and six add none at all: the order vocabulary is
parameterised at `SGOrder`, and the leaves exist to be named. `SGOrder` is also the one class in the tree
where a large share of the behaviour is native (4 of 10), which is why it is the 4.9 first target —
`docs/systems/UCPP_NATIVES.md` measures why those natives are not visible in the class table.

## Enemies are spawned, not placed

No AI class is placed in any of the 73 maps: `placed_in_maps` is zero for all 45 controller classes. **What the
map does name is the encounter script that spawns them.** With the T3D written and its references resolved
(`docs/T3D.md`), `IntelligentSpawner` actors carry a `SuggestedSquadScript` pointing at a class —
`AI_Jaffa_Horus_Med_single`, `AI_Jaffa_Horus_Med_Obs`, `Jaffa_Enc5`, `TSS_7A_B_Jaffa_01` — and 61 of the 73
maps carry such names (601 distinct scripts, `inventory/squad_scripts.csv`). So the chain is
`map → spawner → squad script → its default roster → bot classes`, with the first two links measured. This
supersedes the earlier claim in this file that the question was not answerable from the `.unr` at all, and the
later one that the roster's members were serial numbers: they are **object references**. All 66 `SQUAD_*`
`SquadRoster` subclasses decode (58 in `StargateContent`, 7 in `StargateVehicles`, 1 that extends another
roster; `docs/systems/SQUADS.md`, `inventory/squad_rosters.csv`) and hold **138 members**. `Members` is a
count and one compact index per member, each landing on a `SquadMember<n>` export owned by the roster's own
`Class` export, and the member's class (`Roster_<Pawn>`) carries `PawnClass` — so
`map -> spawner -> squad script -> roster -> member -> pawn class` ends on **53 pawn classes** with no hop
missing (`inventory/squad_members.csv`). The map side is measured too: `SuggestedSquadScript`'s `TSS_*` names
match **no shipped package** (0 of 619, `inventory/squad_script_names.csv`), while the spawner's `Squad`
object property names a placed `SQUAD_*` actor in its own map — **820 references over 62 maps, 39 of the 66
roster classes, none refused** (`tools/map-squads.py`, `inventory/map_squads.csv`) — so a mission's spawner
reaches its pawn classes from the `.unr` alone.

They
appear in shipped checkpoints instead — `BotSG` 890 instances, `JaffaBotLight` 324, `ScriptedController` 70,
`AlkeshBomberBot` 18, `AttachedAlkeshTurretController` 18 — and the agent that puts them there is
`IntelligentSpawner`, which the checkpoint schema shows at 1,860 instances
(`docs/systems/CHECKPOINTS.md`).

That has a practical consequence for 5.2 and the rebuild: a mission's map file does not tell you which
enemies it has. The population lives in spawner configuration plus checkpoint state, so "which bots does
mission 7 use" is not answerable from the `.unr` alone.

## What the states do

The premise this page closed on -- that the state bodies are only in an extracted tree -- is wrong in one
direction: every class ships its own `ScriptText`, the original UnrealScript source, as a `TextBuffer` export
(`docs/PACKAGE_SCRIPT_TEXT.md`), and a `state` block is part of that text. So the state machines are readable
from the packages themselves, and `tools/ai-states.py` reads them with no boot, no decompiler and no compiler.

    python3 tools/ai-states.py --system DUMP/System -o inventory/ai_states.csv

Output: `inventory/ai_states.csv`, one row per state the tree's text declares, with its labels, the functions it
overrides, its `GotoState`/`Goto` targets and its latent `Sleep`s; the tables below are generated from it.
**165 states over 36 classes**, and the export table agrees with it name for name: **165 `UState` exports** for
those classes, every one of them declared by a text, **158** carrying function children and **7** carrying none.

The machine is a park-and-dispatch design, not a chain. Fourteen states are `auto` -- the state a controller is in
when it spawns -- and eight of the fourteen are called `Waiting` (the turret's is `Idle`, `HerdAnimal`'s `grazing`,
the birds' `Wandering`/`Circling`/`Migrating`). From there the decision layer is the class's own *functions*, not its
states: **115 `GotoState` calls sit outside every state body**, in `WhatToDoNext`, `SetEnemy` and the timers, which
is why the in-degree table is dominated by a handful of states that most of the tree can be pushed into.

Cover combat is the largest behaviour in the game's AI: `BotEnemy.ShootFromCover` is 475 lines with 19 function
overrides, `CoveredAttack` 446 with ten latent sleeps, against a median state of 58 lines. `BotEnemy` alone holds
41 states, 210 overrides and 71 labels. `ScriptedController.Scripting` (496 lines) is the biggest state in the
tree and the most-named one -- the mission-scripting state every scripted bot hands control back to.

Two findings change how the rest of this page should be read.

* **The text and the export table agree on the machine, and the old floor was the reader's.** This page used to
  open on "five classes carry more `UState` exports than their text declares" (`BotEnemy` 36/41, `BotRep` 2/4,
  `BotBase` 4/5, `BotLite` 4/5, `ScriptedController` 1/2) and "four names are declared by no class's text anywhere
  in the corpus" (`GetInFormation`, `MoveInFormation`, `TakePoint`, `WaitingForFormation`). Both were the reader's:
  those five classes spell the states `State TakePoint`, with a capital, and `tools/ai-states.py` carried a
  case-sensitive pattern -- one of five header spellings the corpus uses (`state() Name`, `state(0) Name`, a
  modifier word, a capital `State`, a qualified `extends`). Read through `class-text-bodies.state_blocks`
  (UNKNOWNS U24) the text declares **165** states over **36** classes, and the five classes read **41/41**,
  **4/4**, **5/5**, **5/5** and **2/2**. The four "declared nowhere" names are declared, and `BotEnemy`'s own
  decision code dispatches to states its text writes out in full. Four whole classes (`Birds`, `CirclingBirds`,
  `MigratingBirds`, `TransientAmbientCreature`) were absent from the census for the same reason, their
  `State Wandering` / `State Circling` / `State Migrating` headers.
* **A subclass that redeclares an inherited state name gets a second state.** `AlkeshBomberBot` declares its own
  `Scripting` and `Waiting`; every `GotoState('Scripting')` in the tree resolves to `ScriptedController`'s, so the
  bomber's two are entered by nothing this read can see. A state name is not a key until it is resolved along the
  `super` chain (and folded for case: `HerdAnimal` declares `grazing`, its own dispatcher says `Grazing`), which
  is what the tool does before it counts an edge.

<!-- generated:ai-states -->
**165 states over 36 classes: 22 declare a literal `GotoState`, 4 a dynamic one, 237 labels, 203 latent sleeps; the classes' own functions add 116 `GotoState` calls outside every state, 4 of them computed.**
| class | states in text | states in record | labels | `GotoState` |
|---|---:|---:|---:|---:|
| `AirborneTurretController` | 1 | 1 | 0 | 0 |
| `AlkeshBomberBot` | 13 | 13 | 21 | 5 |
| `Birds` | 1 | 1 | 0 | 0 |
| `BotBase` | 5 | 5 | 3 | 5 |
| `BotEnemy` | 41 | 41 | 71 | 22 |
| `BotGoauld` | 1 | 1 | 0 | 0 |
| `BotGuide` | 3 | 3 | 3 | 0 |
| `BotLite` | 5 | 5 | 5 | 7 |
| `BotRep` | 4 | 4 | 8 | 4 |
| `BotSG` | 10 | 10 | 19 | 5 |
| `BotScarab` | 2 | 2 | 5 | 5 |
| `CirclingBirds` | 1 | 1 | 1 | 0 |
| `DeathGliderBot` | 5 | 5 | 9 | 1 |
| `ExtreniteAutoTurretController` | 3 | 3 | 0 | 4 |
| `GoaAutoTurretController` | 5 | 5 | 0 | 6 |
| `GoaAutoTurretMK2Controller` | 5 | 5 | 1 | 6 |
| `GoauldDroneBot` | 4 | 4 | 7 | 3 |
| `GoauldKillerDroidBot` | 2 | 2 | 0 | 1 |
| `HaakenBot` | 2 | 2 | 4 | 0 |
| `HaakenLeaderBot` | 1 | 1 | 2 | 0 |
| `HerdAnimal` | 2 | 2 | 7 | 2 |
| `HoverTankPilotBot` | 1 | 1 | 1 | 0 |
| `JaffaBotHeavy` | 4 | 4 | 8 | 6 |
| `JaffaBotLight` | 3 | 3 | 6 | 3 |
| `JaffaBotMedium` | 2 | 2 | 3 | 2 |
| `MigratingBirds` | 1 | 1 | 1 | 0 |
| `MindControlledBot` | 1 | 1 | 2 | 0 |
| `PteroBossBot` | 7 | 7 | 10 | 4 |
| `PteroBot` | 3 | 3 | 5 | 0 |
| `ReetouBot` | 9 | 9 | 15 | 0 |
| `ReetouProtectorBot` | 2 | 2 | 1 | 0 |
| `ScriptedController` | 2 | 2 | 3 | 6 |
| `ScriptedTriggerController` | 1 | 1 | 1 | 3 |
| `SuperSoldierBot` | 4 | 4 | 2 | 2 |
| `TeltakBot` | 8 | 8 | 12 | 5 |
| `TransientAmbientCreature` | 1 | 1 | 1 | 0 |

States by in-degree — how many states or class dispatchers name each one with a literal `GotoState`, each counted where the state is declared (a subclass naming an inherited state counts on the ancestor):

| state | declared by | in-degree | named from |
|---|---|---:|---|
| `Scripting` | `BotEnemy` | 6 | `BotEnemy`, `BotSG` |
| `Broken` | `ScriptedController` | 5 | `BotBase`, `BotEnemy`, `BotLite`, `ScriptedController` … |
| `Hunt` | `BotEnemy` | 5 | `BotEnemy`, `JaffaBotLight`, `JaffaBotMedium` |
| `Waiting` | `BotEnemy` | 5 | `BotEnemy`, `JaffaBotHeavy`, `SuperSoldierBot` |
| `StaggeredAssist` | `BotEnemy` | 4 | `BotEnemy`, `BotRep`, `BotSG`, `SuperSoldierBot` |
| `Buried` | `BotScarab` | 3 | `BotScarab` |
| `Open` | `GoaAutoTurretController` | 3 | `ExtreniteAutoTurretController`, `GoaAutoTurretController` |
| `ChasePlayer` | `SuperSoldierBot` | 2 | `SuperSoldierBot` |
| `Close` | `GoaAutoTurretController` | 2 | `ExtreniteAutoTurretController`, `GoaAutoTurretController` |
| `CloseIdle` | `GoaAutoTurretController` | 2 | `GoaAutoTurretController` |
| `ConcentrateFire` | `BotSG` | 2 | `BotSG` |
| `CoveredAttack` | `BotEnemy` | 2 | `BotEnemy` |

`GotoState` targets that are no state of the calling class's chain — engine states, and names a subclass hands to an ancestor's state through a different entry: `GameEnded` ×2, `Invulnerable` ×2, `PlayerWalking` ×1, `Surfaced` ×1.

34 of 165 states neither name another state nor are named by a literal `GotoState` from either side (e.g. `Shoot`, `Chasing`, `GroundAttack`, `Scripting`, `Waiting`, `Wandering`) — a state a native body or a `GotoState` with a computed argument enters, which is the part of the machine this read cannot see.

Every class's text declares exactly the states its class record counts.
<!-- /generated:ai-states -->

34 of the 165 states are neither named by a literal `GotoState` nor name one. They are entered by a computed
target or from a native body, and that is the residue this reading leaves -- the same shape as the rest of this
page: a count is measurable, an entry point sometimes is not.

### Seven state exports carry no code at all

With the two censuses agreeing on names, the residue is a narrower question: **7 state exports carry no function
child** -- `ReetouBot`'s `Ambush`, `Berserk` and `Ranged`, `BotSG`'s `CoveredAttack` and `Waiting`,
`HoverTankPilotBot`'s `TroopDrop` and `TransientAmbientCreature`'s `Wandering`. A `UState`'s body is the `Function`
exports whose `Outer` is the state, and these seven have none: either a subclass redeclares an inherited state and
changes only an entry point, or the behaviour is native. `TransientAmbientCreature.Wandering` is the extreme case --
a state with nothing behind it at all. What a state's *overrides* compile is the other population, and reading it
is a per-export question `tools/state-exports.py` answers; a body that does not exist is not a miss, it is the
answer.

    python3 tools/state-exports.py --system DUMP/System -o inventory/state_exports.csv

Output: `inventory/state_exports.csv`, one row per state export **and** one row for every state a text declares
that no export carries, so neither side can hide a disagreement by being the only one counted. `bytes` sums the
function exports' serial sizes (a payload, not a script: what a body does still needs `tools/uscript-dis.py`).

<!-- generated:state-exports -->
**158 state exports over 36 classes; 0 are declared by no class text, 0 are declared by a text with no export behind them, and 7 exports carry no child.**

| class | state | functions | other children | bytes | callees the text cannot show |
|---|---|---:|---:|---:|---|

Exported with no function child: `TransientAmbientCreature.Wandering`, `ReetouBot.Ambush`, `ReetouBot.Berserk`, `ReetouBot.Ranged`, `BotSG.CoveredAttack`, `BotSG.Waiting`, `HoverTankPilotBot.TroopDrop`.
<!-- /generated:state-exports -->

**None of the 14 "declared by no class text" exports survived the corrected read, and the 7 that carry no function
are a different population** -- a text declares every state the packages export, and 7 exports are objects with no
code behind them. The four names the old census called "declared nowhere" (`GetInFormation`, `MoveInFormation`,
`TakePoint`, `WaitingForFormation`) are declared by `BotEnemy`'s own text as `State ...`, alongside `BotBase`,
`BotLite` and `BotRep`'s `Scripting` and formation states.

The four whole classes that appeared **only** on the export side -- `Birds` (`Wandering`), `CirclingBirds`
(`Circling`), `MigratingBirds` (`Migrating`) and `TransientAmbientCreature` (`Wandering`) -- were never outside the
census: their headers are the capital `State` spelling, and the text read has them now, with their labels and
sleeps. `TransientAmbientCreature.Wandering` is still the one export in the set with nothing to read: no function
child, no payload.

The residue is no longer symmetric, and the page's earlier sentence about it was a mislabel rather than a
measurement: it said **6 names a text declares and no export carries** (`ReetouBot`'s `Ambush`, `Berserk` and
`Ranged`, `HoverTankPilotBot`'s `TroopDrop`, `BotSG`'s `CoveredAttack`/`Waiting`), and those six are State exports
with no function child -- the same seven above. The artifact's `exported` column now separates the two directions,
so a name with no object cannot hide behind a childless one. The class record's `states` column sums to **165** over
these 36 classes and the packages carry **165** `State` exports: the record counts declarations, and for this tree
the two are the same number, which they were not when the text read was 151.

## What the bodies do

`tools/ai-states.py` counts a state's labels, overrides, `GotoState` targets and sleeps. The bodies are readable
too: every class ships its own source, and `tools/ai-state-body.py` walks one body's statement tree -- blocks,
labels, simple statements -- and keeps only the *kind* of each node and the identifiers it calls. A 475-line body
becomes a one-page outline, and only counts and callee names are written, so the code never enters the repo.

    python3 tools/ai-state-body.py --system DUMP/System -o inventory/ai_state_bodies.csv
    python3 tools/ai-state-body.py --system DUMP/System --outline BotEnemy.ShootFromCover

Output: `inventory/ai_state_bodies.csv`, one row per state. Two columns carry the finding: `stmts` counts the
state's **own** statements and `override_stmts` the ones inside a `function`/`event` it overrides -- an override
is a handler the engine calls, not a step the state runs, and folding the two together would make a state that
only declares `SetEnemy` read as busy. `sleep_seconds` sums literal `Sleep` arguments only: 96 of the tree's 203
sleeps take a computed one and add nothing to it.

<!-- generated:ai-state-bodies -->
**165 bodies hold 1533 simple statements (2619 more inside overrides), 203 sleeps (66.4 s of literal wait) and 294 dispatch calls; 4 loop, and 60 run to completion in one tick with no `Sleep` and no `Finish`/`Wait` call.**

| class | state | stmts | overrides | if | loop | sleeps | sleep s | calls | `GotoState` | top callees |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `BotEnemy` | `CoveredAttack` | 67 | 7 | 47 | 0 | 10 | 0 | 131 | 1 | `Sleep:10`, `CoverInfo:8`, `WhatToDoNext:8`, `FRand:7` |
| `BotSG` | `CoveredAttack` | 58 | 0 | 16 | 0 | 7 | 0 | 70 | 0 | `Sleep:7`, `WhatToDoNext:7`, `Goto:6`, `log:5` |
| `BotSG` | `RestFormation` | 51 | 10 | 46 | 0 | 6 | 0.35 | 121 | 2 | `log:8`, `Pawn:7`, `ShouldCrouch:7`, `Goto:6` |
| `ScriptedController` | `Scripting` | 39 | 19 | 42 | 0 | 1 | 2 | 127 | 6 | `CompleteAction:8`, `Log:7`, `DrawText:6`, `GotoState:6` |
| `BotEnemy` | `Suspicious` | 32 | 6 | 27 | 0 | 6 | 4.2 | 56 | 0 | `Goto:6`, `Sleep:6`, `ShouldCrouch:5`, `StargatePawn:4` |
| `JaffaBotHeavy` | `MelleeCharge` | 28 | 8 | 8 | 0 | 3 | 5.1 | 49 | 4 | `Goto:4`, `GotoState:4`, `JaffaBase:4`, `FinishMelleeChargeAttack:3` |
| `BotEnemy` | `CoveredMove` | 26 | 6 | 10 | 0 | 4 | 0.6 | 43 | 0 | `Sleep:4`, `StopFastRun:4`, `DoCoveredFire:3`, `FireWeaponAt:3` |
| `BotSG` | `ConcentrateFire` | 26 | 4 | 17 | 0 | 4 | 0.1 | 57 | 1 | `Sleep:4`, `SquadAISG:4`, `FRand:3`, `log:3` |
| `BotSG` | `TacticalMove` | 26 | 8 | 19 | 0 | 3 | 0.22 | 79 | 1 | `FRand:10`, `vect:6`, `FMax:4`, `StopFiring:4` |
| `JaffaBotLight` | `Sniper` | 26 | 7 | 14 | 0 | 3 | 1.5 | 58 | 1 | `Enable:6`, `Disable:4`, `FireWeaponAt:4`, `LineOfSightTo:4` |
| `BotEnemy` | `GetInFormation` | 24 | 5 | 11 | 0 | 3 | 1.2 | 35 | 1 | `Goto:6`, `Sleep:3`, `FaceSquadRotation:2`, `PointReachable:2` |
| `BotEnemy` | `ActivateAlarm` | 23 | 3 | 10 | 0 | 3 | 1.5 | 35 | 0 | `GetUserPosition:5`, `WhatToDoNext:5`, `Goto:3`, `Sleep:3` |
| `BotEnemy` | `InteractUseObject` | 23 | 1 | 7 | 0 | 2 | 1.5 | 25 | 0 | `Goto:4`, `WhatToDoNext:4`, `Log:3`, `sleep:3` |
| `BotEnemy` | `CoveredHide` | 22 | 4 | 15 | 0 | 3 | 0.1 | 59 | 1 | `Enable:6`, `MustHoldFire:4`, `FireWeaponAt:3`, `Goto:3` |
| `BotGuide` | `ReturnToPlayer` | 22 | 1 | 12 | 0 | 4 | 2 | 46 | 0 | `ACTION_SGWaitForPlayer:9`, `GetMyPlayer:6`, `Sleep:4`, `WhatToDoNext:4` |
<!-- /generated:ai-state-bodies -->

### The code is in the overrides, not in the state body

The 165 bodies hold **1,533 own statements against 2,619 inside 628 overrides** -- 1.7x as much handler code as
state code. 32 states have no own statements at all (a set of overrides plus a label), and 40 neither dispatch
(`GotoState`) nor jump to a label, so their successor is decided entirely outside them.

The idiom is a **short body that sets fields, takes one action and hands off**, not a script with a loop: the
whole tree's state bodies contain **four `while`/`for` statements and zero `switch`**, against 1,585
assignments and 693 `if` headers, and a state repeats by `Goto('Begin')` (183 label jumps) or by being
re-entered, not by iterating. 60 of the 165 run to completion in one tick -- no `Sleep` and no `Finish`/`Wait`
call -- which is what makes the dispatch layer, rather than the bodies, the thing a rebuild has to get right.

### The state's own code is a `State` export's payload

`docs/BYTECODE.md` counts the `else` keywords a state body spells at its own statement level
(`fn_state_label`, **118**) beside the arms `inventory/jump_branches.csv` carries, and the two never met: that
census walks **`Function` exports only** (`tools/jump-census.py` skips every export whose class is not
`Function`), and a state's label block is not one of those. It is an export of the class **`State`**, and the
payload is the compiled label code -- the literals the block spells are in it (`BotEnemy.Suspicious`'s payload
carries `STUCK IN Suspicious!`, which the text places after that state's `Begin:`), it walks as a token stream
with this tree's own disassembler, and it ends on a **`LabelTable`** token (`0x0c`) -- the token
`tools/jump-census.py` reports as absent from all 11,687 `Function` scripts. The build does not emit no label
tables: it emits one per state that has labels, in the one container the census skips.

That settles what the last note left open. The bots' label code is neither a revision the package did not
compile nor a count attributed elsewhere -- it is compiled, in the `State` export, and `BotSG.CoveredAttack`
is the extreme case: a 157-line body whose `State` record carries **zero function children** and over a
kilobyte of its own code, so a census that reads only functions sees nothing there at all. What a state's
*overrides* compile is a second, separate population (`inventory/state_exports.csv`), and the two are read
together here.

The region is anchored rather than guessed: a state payload is `<header><script><0x47><22-byte record>`, so a
walk counts as the state's code only when its label table ends exactly 23 bytes before the payload does and the
byte there is the `0x47` marker `UStruct::Serialize` (`0x392b0`) appends to a script on save. The 22 bytes after
the marker are `UState::Serialize`'s own record (`0x394c0`: `ProbeMask` and `IgnoreMask` as QWORDs, then a WORD
and a DWORD -- the writers it calls push 8, 2 and 4), so the code's end is a container fact rather than a search
result: the earlier version anchored on the longest walk and accepted 13 tables that were the record's own bytes.
The start is the record's too. Its third field, `LabelTableOffset`, is the label table's first entry **in the
loader's code** -- the code as the loader rebuilds it in memory, every compact index operand widened back to four
bytes -- which is why no framing of the stored script ever matched it: it equals that widened offset in **166 of
166** anchored payloads and reads `0xffff` in all **387** that carry no table at all. Since the widened offset
depends on where the walk begins, the field also names the start, and the starts it picks leave **no**
`LocalVariable` token in the stream: the **543** such tokens the old most-tokens start kept across the 166 payloads
were the header's tail, and the code's **863** jump operands then land on a token start in the widened code
(758 of 835 did under the old starts). The widening rule itself is the loader's, so this is a second witness to
it beside the size dword at `name_end + 12`.

<!-- generated:state-code -->
**All 553 `State` payloads end with `UState`'s 22-byte record, 166 of them carry code, and the record is what anchors it at both ends.** The 387 payloads with no script are a header and the record whose `LabelTableOffset` is `0xffff` -- no table, no code pointer at all -- and 100 of them are a state an ancestor class declares by the same name (25 of those ancestors carry the table, so the code is inherited), while 287 name a state no ancestor declares. Where there is a table the field is that table's first entry in the **loader's** code (every compact index operand widened back to four bytes), exact in **166 of 166** payloads (0 fit none at all and keep the most-tokens fallback). Because the widened offset depends on where the walk starts, the field names the start too: it chose **166** of the 166 walks, and they begin **1,694 bytes** past the first offset of the payload that tiles -- the 543 `LocalVariable` tokens the most-tokens start kept are the header's tail, and **no** state's code keeps one. The code's own jump operands live in the same space, so with that start **863 of 863** land on a token start in the widened code. The walks carry 29,859 bytes and 11,885 tokens of the state's own label block, `JumpIfNot` 610. The table those walks end on is the state's **label map**, and it is readable: **326** entries over 166 tables, every one of them a token start in the widened code (**326**), every name index resolving (**326**), and the last entry at the code's first byte in **166** tables -- so a `Goto('Label')` in a `State` does keep its name, and the runtime can look it up (the `Function` half has no table at all). Against the state's own text, **159** entries besides `Begin` are labels that state spells and **8** are not, while **0** labels the text spells have no entry -- so the table is a superset of the text, and all 166 joined states are covered: the extra entries are the labels whose code lives in a state override.

The entry point is a name, not a convention: the last table entry sits at the code's first byte, so it is where the runtime starts a state entered without an entry label, and the source calls it `Begin` in **143** of the 166 tables and something else in **23** (a `Mover`'s `Open`/`Close`, a gun state's `Refire`, the state's own name) -- which is why `tools/state-entry.py` resolves an entry label by name instead of assuming `Begin`. The 387 record-only states split three ways: **100** a state an ancestor class declares by the same name, **1** a state no ancestor declares whose own text `extends` a sibling state that carries the table (code inherited one state over, which the class tree cannot show), and **286** neither.

**The `else` keywords a state body spells are the arms its payload compiles.** The branch census's category rule (`tools/jump-branches.py`'s `classify`, which is what reads a `Function` script) run over each state's own statements splits its **610** `JumpIfNot` into **252** `else` arms, **358** conditional jumps over a straight arm, **0** empty then-arms, **0** that leave their own loop or `switch`, and **0** condition sub-jumps. Against the text: **125** states carry both a readable label block and a walk, and **125 of those 125** spell exactly the `else` arms their payload carries -- no state disagrees. That is the same **252** keywords `docs/BYTECODE.md` counts *outside every function body*, which is what the class-level `more` verdict compared against `Function`-only arms: `tools/jump-census.py` walks `Function` exports and never a `State`, so the class count was missing this half. Read here, the population is the state code, arm for arm.

| measure | value |
|---|---|
| `State` exports read | 553 |
| payload bytes | 57,297 |
| payloads that walk to the container's end / a header and the record only | 166 / 387 |
| records whose `LabelTableOffset` is `0xffff` (no table, no code) | 387 |
| ... a state an ancestor declares / that ancestor carries the table / no ancestor state | 100 / 25 / 287 |
| ... of the last, code inherited from a sibling state its text `extends` | 1 |
| code bytes / tokens | 29,859 / 11,885 |
| `JumpIfNot` / `Jump` | 610 / 253 |
| ... `else` arms they compile / states whose text spells exactly them | 252 / 125 |
| `LabelTable` tokens, in states / in `Function` payloads | 166 / 0 |
| label-table entries / on a widened token start / named | 326 / 326 / 326 |
| ... tables whose last entry is the code's first byte | 166 |
| ... entry point named `Begin` / named something else | 143 / 23 |
| ... entries the state's text spells / does not (besides `Begin`) / text labels with no entry | 159 / 8 / 0 |
| `StringConst` tokens | 147 |
| decodable 22-byte records / scripts ending on the `0x47` marker | 553 / 166 |
| records with `IgnoreMask` all ones / `ProbeMask` 0 | 443 / 58 |
| `StateFlags` 0 / 1 / 2 / other | 451 / 33 / 61 / 8 |
| field = the table's first entry in the widened code / no start fits / unmeasured | 166 / 0 / 0 |
| walks whose start the record chose / bytes past the first tiling offset | 166 / 1,694 |
| `LocalVariable` tokens in the chosen code / at the most-tokens start | 0 / 543 |
| jump operands on a widened token start | 863 / 863 |
| states whose text spells label code | 125 |
| ... keywords / `else` / `else` at the statement level | 862 / 252 / 118 |
| ... with a walk / their `JumpIfNot` / their keywords | 125 / 610 / 862 |
| ... equal counts | 35 |
| states with a walk and no label keyword (overrides only) | 41 |

| class | state | payload | code | tokens | `JumpIfNot` | `Jump` | text keywords |
|---|---|---:|---:|---:|---:|---:|---:|
| `BotSG` | `RestFormation` | 1,070 | 1,020 | 352 | 17 | 12 | 29 |
| `ScriptedController` | `Scripting` | 704 | 656 | 298 | 20 | 6 | 26 |
| `BotEnemy` | `CoveredAttack` | 1,206 | 1,156 | 450 | 19 | 7 | 26 |
| `BotSG` | `CoveredAttack` | 1,191 | 1,142 | 411 | 18 | 6 | 24 |
| `BotEnemy` | `Suspicious` | 555 | 507 | 243 | 17 | 6 | 23 |
| `JaffaBotLight` | `Sniper` | 580 | 531 | 229 | 14 | 3 | 17 |
| `ReetouBot` | `Combat` | 480 | 432 | 181 | 11 | 6 | 17 |
| `BotSG` | `ConcentrateFire` | 583 | 533 | 222 | 11 | 5 | 16 |
| `BotEnemy` | `CoveredMove` | 370 | 319 | 163 | 9 | 6 | 15 |
| `ReetouBot` | `Escape` | 428 | 380 | 157 | 10 | 4 | 14 |
<!-- /generated:state-code -->

A keyword and a `JumpIfNot` are not the same unit, so the equality the question asked for does not hold per
state and the numbers above are two measures of one body rather than a check of one against the other: a
condition term compiles one `JumpIfNot`, a short-circuit `&&`/`||` adds more inside the condition, and the text
counts the tests it spells. What the join does establish is the container: a state's code is measurable at all,
per state, and the label code the earlier censuses counted in the text has a compiled counterpart to compare
against.

**The labels a state spells are in its payload, names and all.** Every anchored walk ends on the state's own
`LabelTable`, and the table decodes entry by entry: a compact name index and the 4-byte offset its code starts at,
terminated by the None name. **326** entries over 166 tables, every offset a token start in the widened code, every
name resolving, and the last entry at the code's first byte -- the state's entry point, `Begin`. So the label names
this page quotes per state (`BotEnemy.CoveredAttack`'s `Begin`/`Move`/`FinishedAttack`/`NoCover`) are checkable
against the payload rather than read off the text: the table is a **superset** of the state's own text (**0** text
labels lack an entry), and the 8 entries the text does not spell are labels whose code lives in a state override.
That is the mechanism behind the `Goto('Begin')` in the body of `BotEnemy.ShootFromCover` below: the jump is an
offset, and the offset is the one this table names.

### `BotEnemy.ShootFromCover` -- 475 lines, 16 own statements, 19 overrides

Sixteen statements, three of them inside one `if`: `Target = Enemy`, `CheckBurning()`, `ShouldStartHacking()`;
if the state is meant to hold position and `ShouldAdvance()` agrees, fire, wait and ask `WhatToDoNext()`; then
`Sleep`, `UpdateCoverStatus()`, `SelectNextCoverState()`, `HideAction = COVEREDFIRE_NoValidCover`,
`UpdateCrouchToShoot()`, `FireWeaponAt()`, `MoveTo(...)`, `Sleep`, `WhatToDoNext()`, `Goto('Begin')`.

So one pass is: choose a cover action in a helper, fire at the current target, walk to the destination the helper
chose, wait briefly, hand control to the class-level dispatcher -- which is free to leave the state -- and
restart. There is **not one `GotoState` in the body or in any of its 19 overrides**: the state never chooses its
own successor. The behaviour is in the handlers: `Timer` (choose an attack mode or fire, then
`SelectNextCoverState` and re-arm), the four squad-cover entry points (`SquadCoverRequest`, `SquadCoverFinish`,
`AssignToCovering`, `ReleaseFromCovering`), `NotifyTakeHit`/`ReceiveWarning` accumulating
`EnemyDamageAccumulator`, `NotifyHitWall` re-aiming 96 units off the normal it hit, and `SelectNextCoverState`'s
fallback / hold-fire / `IsHealthLow` branches over `PickCoverDestination` and `PickForwardDestination`. Three
`Sleep`s totalling 0.6 s: the state waits on its timer and on its moves, not on fixed delays.

### `BotEnemy.CoveredAttack` -- 446 lines, 67 own statements, 7 overrides

`CoveredAttack` spends its code in the body instead of the handlers, and carries **four labels of its own** --
`Begin`, `Move`, `FinishedAttack`, `NoCover` -- so it is the clearest case of a state that is a small machine:
it opens with a `DoCoveredFire()`, then `Begin` aims and starts the move, `Move` decides whether the pawn has
arrived (and whether it can camp), strafes around the cover with `FindBestPathToward`, or bails to `NoCover`;
`FinishedAttack` fires, waits a random moment and hands back; `NoCover` fires, marks the hide action invalid and
asks `WhatToDoNext()`.

All ten of its sleeps take **computed** arguments -- no literal wait at all -- and `PickAttackDestination` is
where the body's 38 conditionals concentrate: it traces the enemy's perpendicular left and right at
`TACTICALMOVEDIST` (or an advanced-move distance), inverts the side when the first trace is blocked, and falls
back to standing still when both are. The seven handlers are the event surface, and one of them is the state's
only `GotoState`: `SeePlayer` re-targets through `SetEnemy`, and if it can attack it fires from where it stands
and leaves the state.

### `ScriptedController.Scripting` -- 496 lines, 39 own statements, 19 overrides

Biggest body in the tree and the one every scripted bot returns to, and it is not a behaviour loop but an
**action interpreter**. `InitForNextAction()` takes the sequence script and calls `SetActions()`, resetting
`bEventReceived`; the body then handles the fire/alt-fire flags, a `PerformSpecialMove` branch, and a three-way
goal: `MoveToGoal` (set movement physics, `WaitForLanding`, then label `KeepMoving`: `SetMoveTarget`,
`MayShootTarget`, `MoveToward`, and on a failed path find `FailedScriptPathFindCount++`, a `Sleep` and a
`GotoState`), `TurnToGoal` (`FinishRotation`, then `CompleteAction()`), or a face-and-shoot branch.

**`CompleteAction()` is the exit vocabulary**: eight calls, from `Trigger`, `Timer`, `AnimEnd`,
`LIPSincAnimEnd`, a reached destination and a finished rotation. The action therefore advances on whichever event
its `CompleteOn*` flag names, and the body's six `GotoState` calls sit in `CompleteAction`, `LeaveScripting`,
`SetMoveTarget` and the bad-path branch. Its `DisplayDebug` override draws the script's own state as text on the
HUD (`DrawText`) -- the one place in the AI tree where a state body is also a debug instrument.

### What this changes for the rebuild

The three bodies say the same thing at three scales: the state is a *frame*, and the behaviour is in the
overrides and in the class-level dispatcher that pushes the controller from outside. A port that reproduces the
165 bodies and stops would produce controllers that mostly park. That also settles the export-side question this
page used to leave open: the states a naive text read called missing (`GetInFormation`, `MoveInFormation`,
`TakePoint`, `WaitingForFormation`) are declared, and the seven exports with no function child are inherited or
native frames -- so what a rebuild loses when it drops a handler is the behaviour, not a state, which is why
`WhatToDoNext` and `SetEnemy` are worth reading before the states.

## Not measured

* What a body's expressions *resolve to*. The outline above names the callees and counts the branches, but not
  what `CanAttack()`, `PointReachable()` or a `CoverInfo` accessor answer at runtime, and 96 of the 203 sleeps
  wait on a computed duration. The first needs a boot with the decision logged per tick; the second only a named
  constant per wait.
* `AIScript` and `AIMsgManager` internals beyond their function counts (3 and 39). `AIScript` is a
  `Keypoint` actor, not the controller, so mission AI scripting is level data — a 5.2 question.
* Whether the five names a text declares and no chain exports exist in the image. `BotSG`'s `CoveredAttack` and
  `Waiting` are inherited states its text repeats, but `ReetouBot`'s three and `HoverTankPilotBot`'s `TroopDrop`
  are exported nowhere on their chain; settling it needs a name-index xref per package, since a `GotoState`
  literal naming a state does not prove the object exists.

* Whether `IntelligentSpawner` configuration is in the map, the checkpoint or both. The counts say the
  instances are in checkpoints; how the spawner was configured before the checkpoint existed is open.

## The `GotoState` sites, as the bytecode carries them

`tools/ai-states.py` reads the machine out of the text, and a text read is a floor in two directions: a call whose
argument is an expression has no name to read, and a class whose text is missing or disabled shows nothing at all.
`tools/state-entry.py` asks the same question of the payloads -- every `GotoState` token in every script that
disassembles end to end, with its target and its entry label resolved through the package's own **name table** (a
compact index into it, not an object reference) -- so the two censuses can be quoted side by side. A site lives in
one of two export kinds: a **`Function`** payload, which is a method the class or a state declares, or a **`State`**
payload, which is the state's own label-block code and needs `tools/state-code.py`'s record anchor before it can be
walked at all (**166** of the **553** states carry a label table; the other **387** have no code). Both halves are
read now, and every row's `scope` column says which one it came from.

    python3 tools/state-entry.py --system DUMP/System -o inventory/state_entry.csv

<!-- generated:state-entry -->
871 `GotoState` sites over 537 functions in 163 classes of the 11,687 scripts that walk end to end: **723** name their target with a `NameConst`, **110** name the null name (`GotoState('')`, which leaves the current state), **38** build it from an expression, **0** pass no argument at all, and **112** also pass an entry label (**1** of those computed).

Where the call sits is a second split: over the whole corpus **432** sites are inside a state and **439** are in a class-level function -- and the in-state half comes from two export kinds, **372** in a `Function` the state declares and **60** in the state's own code (its `State` payload), which this census did not walk before. Restricted to the **36** classes `inventory/ai_states.csv` measured -- the same classes read twice, so the counts are a control and not two populations -- the bytecode has **111** in-state sites (**86** in a function, **25** in state code) where the text spells **107**, and **120** class-level sites where the text spells **115** literal and **4** computed.

**35** of those **36** classes agree to the site; the ones that do not are `BotScarab` (-1).

**196** of the corpus's sites are `GotoLabel` (`0x0d`), and every one of them is in state code: **0** sits in any `Function` payload, which is why the branch census could report the token as one the build never emits. They name **36** distinct labels.

The labels those jumps name are the text's own, and the join now covers the whole corpus: of the **114** states that carry a `GotoLabel` site, **101** are `ai_states.csv`'s (**183** text calls against **183** sites, **101** naming the same labels as often) and **13** sit outside that census -- the guns' `NormalFire`, a `Mover`, a pickup, a summoning loop and two ambient pawns -- where the class's own text is read for this join (**13** calls against **13** sites). **All 114 joined states** name the same labels as often as the text does; **0** state carries a jump its text does not spell, and **0** text `Goto` has no site.

| label | jumps | states | classes |
| --- | ---: | --- | --- |
| `Begin` | 109 | `ActivateAlarm`, `Ascending`, `Attacking` … | `AlkeshBomberBot`, `BotBase` |
| `DoMove` | 19 | `Attacking`, `Combat`, `Escape` … | `BotEnemy`, `BotSG` |
| `NoCover` | 6 | `CoveredAttack` | `BotEnemy`, `BotSG` |
| `KeepMoving` | 5 | `GetInFormation`, `Scripting`, `TakePoint` | `BotEnemy`, `BotRep` |
| `WaitForRefire` | 5 | `NormalFire` | `APCM60Gun`, `DeathGliderGun` |
| `DecideNext` | 4 | `Buried`, `Waiting` | `BotEnemy`, `BotRep` |
| `FaceSquad` | 4 | `GetInFormation` | `BotEnemy` |
| `Stay` | 4 | `Nesting`, `Protected` | `PteroBossBot` |
| `EndMove` | 3 | `Searching` | `AlkeshBomberBot`, `GoauldDroneBot` |
| `KeepWaiting` | 3 | `Waiting` | `AlkeshBomberBot`, `DeathGliderBot` |
| `Ascend` | 2 | `Ascending` | `AlkeshBomberBot`, `TeltakBot` |
| `Descend` | 2 | `DescendToTransportHeight` | `AlkeshBomberBot`, `TeltakBot` |

Every label jump names a label its own state's table carries: **196 of 196** operands land on an entry of that `LabelTable` and **0** names a label no table of the state carries. The walk already ends on that table, so its entries are one decode beside it rather than a second read.

**111** `GotoState` sites also pass an entry label, and it is the *target's* label: **105** of them name a literal state too, and resolved through the class chain and then through the target state's own `Super` **103** of those name an entry of that state's table (**4** of them through `Super` -- the timed `Mover` states, whose payload is a record and whose code is `OpenTimedMover`'s), **1** names a label the table does not carry, and **1** names a state no chain reaches a table for.

A record-only payload is not proof of no code. Of the **387** `State` exports whose payload is a record with no table, **52** name a `Super` state and **24** reach a table through it: the code they run is the state they inherit from, which is the mechanism `BotSG.InvisibleRest extends RestFormation` shows in the text and the export table shows for every one of them.

The entry point is a name the table carries, not a convention: **166** of the **166** tables put their entry at the first byte of code, **143** call it `Begin` and the other **23** the statement the block starts at (`Refire` ×9, `Open` ×6, `DoStrafe` ×2, `Dead` ×1, `DelayedSpawn` ×1, `DoCharge` ×1, `NeedToDodge` ×1, `Running` ×1, `TacticalTick` ×1). In **6** of them the first byte carries two names, so entering the state and jumping to its top are the same address. **103** of the **196** label jumps name their own state's entry point that way -- a jump back to the top of the block -- and the rest jump forward inside it.

The states the `GotoState` sites enter:

| target | sites | classes |
| --- | ---: | --- |
| `ClientFinishing` | 56 | `APCM60Gun`, `DeathGliderGun`, `ExtreniteWeapon` |
| `Idle` | 48 | `APCM60Gun`, `Binoculars`, `C4Weapon` |
| `DownWeapon` | 20 | `Binoculars`, `C4Weapon`, `ExtreniteWeapon` |
| `NormalFire` | 20 | `APCM60Gun`, `DeathGliderGun`, `HoverCraftFixedGun` |
| `Scripting` | 19 | `BotBase`, `BotEnemy`, `BotLite` |
| `Dead` | 16 | `Controller`, `GameInfo`, `PlayerController` |
| `PlayerWalking` | 13 | `PlayerController`, `ProgressTrigger`, `StargatePawn` |
| `Broken` | 12 | `BotBase`, `BotEnemy`, `BotLite` |
| `Active` | 11 | `HoverCraft`, `Semektet`, `StargateWeapon` |
| `Charging` | 11 | `ExtreniteWeapon`, `HANDOFLIGHT`, `HaakenMK1Weapon` |
| `Dying` | 11 | `Controller`, `FishBase`, `Fragment` |
| `Waiting` | 11 | `BotBase`, `BotEnemy`, `JaffaBase` |
| `Reloading` | 10 | `GRENADE`, `StargateWeapon`, `Weapon` |
| `Hunt` | 9 | `BotEnemy`, `BotRep`, `JaffaBotHeavy` |

The 38 computed-target sites are the population behind the page's "a state a native body or a `GotoState` with a computed argument enters": each one is a state this build can enter and the text cannot name.

<!-- /generated:state-entry -->

The `GotoLabel` count corrects what the `Function`-only walk could say. Opcode `0x0d` is in the operand table and
this census used to report that **no** walking script carried one -- a fact about its export filter, not about the
build: **196** sites carry it, every one of them in state code and **none** in a `Function` payload, and they name
**36** distinct labels. So a source `Goto('Begin')` does compile to a token, and it is the one
`tools/jump-census.py` -- which also walks `Function` exports only -- cannot see. What is still a negative is the
by-name half: `Object.GotoState` is `native(113)`, slot `0x71`, the token the entries above carry, and
`inventory/script_calls.csv` has no by-name call to `Goto` or `GotoState` at all, because both compile to opcodes
rather than to a script call. (The native side of both is read now: `docs/systems/STATE_NATIVES.md` -- the two
opcodes share one label lookup, and a label neither of them finds leaves the state with no code to run.)

The null name is the clearest case, and it is why the table has no `None` row. **109** sites name the name table's
entry 0, which every one of the eighteen packages spells `None` and which the source writes `GotoState('')` -- a call
that *leaves* the current state rather than entering one. The compiled `Actor.StartInterpolation` is exactly that
pair: `NameConst 00` in its payload, `GotoState('')` in the class's own text. The shipped text spells that form
**126** times.

The 36 AI classes used to read as a text 6-16% ahead of the build (**95** in-state and **127** class-level calls
against **86** and **120**), and that was the unwalked half rather than dead text: with the state payloads read the
build carries **111** in-state `GotoState` sites (**86** in a function the state declares, **25** in the state's own
code) against the text's **107**, and **120** class-level against the text's **119** (**115** literal, **4**
computed). The direction is the one the plan assumed -- the bytecode is the floor, and here it is four calls above
the text inside states and one above it at class level -- but the sizes are the corrected ones, and the text-ahead
reading that stood here was the census's own blind spot.

### The label join: every jump names a label its own table holds

The `GotoLabel` census and the text turn out to be the same population, and they agree to the label.
`inventory/ai_states.csv` spells the labels a state's `Goto('name')` calls name (`gotos_label_names`) beside the
labels its body declares (`label_names`), so the join is a read off two artifacts rather than a second pass over the
text: over the **165** states that census measures, **101** spell a label jump and the build carries **183**
`GotoLabel` sites in exactly those states -- **183** calls against **183** sites -- and all **101** name the same
labels as often as the text does.

The other **13** sites are in **13** states outside that census, and they are joined now, not only counted: the
class that carries a site has its own `ScriptText` read for that state, so the same comparison runs on it. Seven
are the `NormalFire` jump every gun and turret class makes (`WaitForRefire`, or `Begin` in `HoverCraftTurretGun`
and `SemektetMortarGun`), and the rest are one engine `Mover` state, a `Pickup`'s `Respawn`, a `ReetouDevice`
summoning loop, `WillowWhisp.Pathing` and the two ambient pawns -- **13** text calls against **13** sites. The
thirteenth, `Mover.TriggerPound`, read as a divergence for one run because the reader knew one spelling of a label
jump: its text says `goto 'Open';` without parentheses, its code jumps to `Open`, and the two compile to the same
`GotoLabel` (`0x0d`). **That bare spelling is the corpus's only one -- 1 against 201 `Goto('x')` calls over 2,319
class texts** (`text_label_bare` in the census above) -- so the join is **114 of 114** joined states and **196 of
196** jumps: no state's text spells a jump the build does not carry, and no build site lacks a text half.

A jump's operand is not a dangling name: all **196** land on an entry of their own state's `LabelTable` -- the same
decode the walk above already ends on, so the check costs one table read -- and **0** name a label no table of that
state holds.

The entry point is a name too, and it is the table's *first byte of code* in all **166** tables, not a convention:
`Begin` in **143** of them, and in the other **23** whatever the source called the statement it starts at
(`Refire` ×9, `Open` ×6, `DoStrafe` ×2, then `Dead`, `DelayedSpawn`, `DoCharge`, `NeedToDodge`, `Running` and
`TacticalTick` once each), which is why the entry-label join below resolves by name instead of assuming `Begin`.
**6** tables put *two* names on that first byte, because the block spells two labels at its top and the compiler
emits both: `Begin` and `Turn` in `HaakenBot.ShieldCover`, `Begin` and `DoMove` in
`HaakenLeaderBot.SeizeMindControl`, `MindControlledBot.MindControlGuard`, `PteroBot.Landing` and
`DeathGliderBot.Searching`, and `Begin` and `Firing` in `AlkeshBomberBot.CarpetBombing` (the `alias` rows of
`inventory/state_entry.csv`), so entering a state and jumping back to its top can be the same address -- and
**103** of the **196** jumps do exactly that: they name their own state's entry point, a loop back to the top of
the block, while the other 93 jump forward inside it.

`GotoState` also takes an entry label -- `GotoState('Mellee', 'ContinueCharge')` -- and it belongs to the *target*
state, not the caller's. **111** sites pass one, **105** of those name their state with a `NameConst` too, and
resolved through the class chain (`inventory/classes.csv`) and then through the target state's own `Super`, **103**
of those name an entry of that state's table. The exceptions are two mechanisms rather than one residue:

* **4** are the timed `Mover` states, and they are not a residue at all. Their payloads are 22-byte records, but the
  `State` export's `Super` field names `OpenTimedMover` -- the sibling state that owns the `Open`/`Close` table --
  so the `Open` entry resolves one state over, which is UE2's state-level inheritance and is in the export table
  rather than in any text.
* **1** names a label the target's table does not have: `TransientAmbientPawn.Wandering`'s
  `Controller.GotoState('Wandering','KeepGoing')` is spelled on *another object*, so the `Wandering` whose label it
  needs is the controller's, and the class's own state of that name carries `Begin` alone.
* **1** is the receiver rule one step further out: `GameInfo.StartMatch` spells `P.GotoState('Dead','MPStart')`
  inside its `NetMode != NM_Standalone` branch, so the state it enters is the receiver's -- `Engine.Controller.Dead`,
  which **is** exported: a 50-byte `State` payload whose record reads `LabelTableOffset = 0xffff`, i.e. no table at
  all. Its shipped text is a bare block (`ignores` plus `PawnDied` and `ServerReStartPlayer`), so `MPStart` is
  spelled nowhere in the corpus except this operand (**1** of **2,319** class texts, and that one is the call site)
  while it is an entry of `Engine`'s name table. The compiler had no label to emit, so the runtime lookup has a state
  and no entry name: a stock UE2 multiplayer label kept by the caller after the state it named was reduced to its
  functions -- and the branch it sits in is one the standalone build never runs.

That state-level link is the population, not the exception: of the **387** `State` exports whose payload is a record
with no table, **52** name a `Super` state and **24** reach a table through it. So a record-only payload is not
proof that a state has no code -- it can be one state over, which the text shows once (`BotSG.InvisibleRest`
extends `RestFormation`) and the export table shows for twenty-four.

### Two melee bodies, and what "activate forced melee" would have been

A previous note left two of the AI override names open -- `ActivateForceMelee` and `DeActivateForceMelee` -- because
a word match against the family's declarations cannot separate `force` and `melee` from the corpus's common
vocabulary. The read that settles them is the body, and both bodies are in the sites above:

* `BotEnemy.DoMellee()` takes **no parameters**, and its whole 19-byte script is
  `if (GetStateName() != 'Mellee') GotoState('Mellee')`: entering the state *is* the function, and nothing in it
  tests a flag.
* The name is shared and its target is not: `SuperSoldierBot.DoMellee` Gotostates `ChasePlayer`, `BotSG.DoMellee`
  `TacticalMove`, each with one argument. A `DoMellee` is therefore "enter this class's melee-adjacent state", not
  one state the family agrees on.
* `JaffaBotLight.DoMeleeAttack(Actor Target)` takes one **Actor** and returns `bool`, and carries **no `GotoState`
  at all** -- `JaffaBotLight`'s two sites are `DoSniper` and `Sniper.NotifyTakeHit`. It fires at the target when the
  enemy pawn or the target is missing, measures the distance between them, returns early when the enemy cannot be
  reached or the target is out of range, and swings through `DoMelleeSwing(distance)` from inside the state it is
  already in.

So a "forced melee" **flag** has no counterpart in this build. The capability does: an unconditional, zero-argument
state entry (`DoMellee`), followed by distance-gated swinging in the state it entered. That is a weaker statement
than `dropped` and a stronger one than a word match -- the API's *names* are absent from every name table, and its
*behaviour* is a state entry with nothing left to force.
