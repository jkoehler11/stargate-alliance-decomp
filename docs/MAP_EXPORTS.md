# What a map contains, straight from its export table

PLAN 5.2 wants a T3D dump of every map so mission structure can be indexed. The export table turns out to
answer the most-asked part of that question without T3D, without a property reader, and without UELib: a
`.unr` is a package, and its level actors are exports, so "which classes does this map place, and how many"
is a histogram.

    python3 tools/map-actors.py DUMP/Maps              # every map
    python3 tools/map-actors.py DUMP/Maps/M02A.unr     # one

Output: `inventory/map_export_classes.csv` — 6,658 rows of (map, package, class, count), the package being the
one the map's own class import names — and, from the same run, `inventory/maps.csv`, one row per map with its
size, export count, actor count, distinct class count and five largest classes.

## All 73 maps parse

| | |
|---|---:|
| maps parsed | **73 of 73** |
| distinct export classes across all maps | **389** |
| rows in `map_export_classes.csv` | **6,658** |
| exports across the corpus | **194,190** |

Largest classes across the corpus: `StaticMeshInstance` 33,509, `StaticMeshActor` 32,193, `ReachSpec` 30,539,
`Model` 8,901, `Polys` 8,901, `PathNode` 8,600, `Light` 8,370, `Brush` 7,383. A campaign map runs 850 exports
(`M16C`) to 5,078 (`M00`); the multiplayer maps sit at the top (`SGCTF-AbydosVsSGC` 5,430 exports, 1,440
`StaticMeshInstance`).

## This is an independent check on the existing map inventory

`inventory/map_actors.csv` was produced through UELib. The two readings of the same 73 maps are compared row by
row by `tools/map-census-compare.py` (`make map-census-compare`, `inventory/map_census_compare.csv`), and the
block below is generated from the committed artifacts, so it cannot outlive them:

<!-- generated:map-census-compare -->
**The two readers agree on every one of the 6,658 (map, class) pairs over 389 classes, and all 73 maps' rows reconcile with their own totals.**

| | |
|---|---:|
| maps | 73 |
| exports (`maps.csv`) | 194,190 |
| placed actor-class instances | 175,718 |
| structural exports | 18,472 |
| (map, class) rows | 6,658 |
| distinct classes | 389 |
| rows the two readers disagree on | 0 |
| maps whose rows sum to their export count | 73 of 73 |
| reference-census rows: instantiated / named-only | 6,268 / 664 |
| named-only (package, class) pairs | 110 (110 class names) |
| of those, a name the same map instantiates under another package | 0 |
| instantiated rows naming a placed descendant (`via`) | 7 |
| of those, a pair whose class no map exports | 7 |
| class pairs a map names and no map places | 103 |

| the reach join | |
|---|---:|
| classes both censuses place | 377, with 0 differing count(s) |
| the histogram counts and the tree does not declare | 5 (StaticMeshInstance 33,509, TerrainSector 765, Package 83, KMeshProps 49, ConvexVolume 5) |
| the reach census counts and the histogram calls structural | 3 (Texture 411, LevelSummary 73, Sound 2) |
| placed instances: histogram / reach | 175,718 / 141,793 |
| class names two packages declare (rows - names) | 1 (ACTION_ChangeVehicleStatus) |
| placements of `ACTION_ChangeVehicleStatus`, by the package the map names | StargateContent 0, StargateGame 3 |
<!-- /generated:map-census-compare -->
**The comparison is a standing one because it has already failed once, and the page had kept the failure.** The
first run (2026-10-25) matched **256 of 389** totals and this reader was consistently a little low — `ReachSpec`
29,665 against 30,539, `SpriteEmitter` 2,711 against 2,854, `Mover` 1,255 against 1,268 — and `M21A` alone was
short 1,540 exports whose class index did not resolve. The cause was a rule in `tools/ue2pkg.py`, not in the
map: the length in front of a name-table entry is a **compact index**, not a byte, and the two maps that carry a
63-character name (`M17D`, `M21A`) went one byte out of step and lost every name after it. With the rule fixed
(`64e1b69`) `M17D`'s 988 and `M21A`'s 1,540 unnamed exports resolve, the table goes 6,478 -> 6,658 rows with no
`?` rows left, and **the two readers agree on every pair** — which is the stronger claim, and the one this page
now carries.

**A map's own row is the second witness, and it reconciles on all 73.** `maps.csv` writes each map's export
count, its actor count and its distinct class count from the same export table, and the histogram has to
reproduce all three: the rows sum to `exports` (73 of 73), the row count equals `distinct_classes` (73 of 73),
and the rows carrying one of the twelve structural class names (`Level`, `Model`, `Polys`, `LevelSummary`,
`None`, `Sound`, `Texture`, `StaticMesh`, `MeshAnimation`, `Material`, `ScriptStruct`, `Class`) sum to
`exports - actor_exports` (73 of 73). So "actor count" is a definition rather than a second reading: **18,472
of the 194,190 exports are level structure and 175,718 are placed actor-class instances.**

**The cut-content census counts the same placements and reconciles to the instance.** `inventory/class_reach.csv`'s
`placed_actors` sums to **141,793** against this table's 175,718, and the difference is two named populations: the
five classes the 18 packages do not declare (`StaticMeshInstance` 33,509, `TerrainSector` 765, `Package` 83,
`KMeshProps` 49, `ConvexVolume` 5 — **34,411** instances the reach census has no row for) and the three names the
reach census counts as placed and this exporter calls structural (`Texture` 411, `LevelSummary` 73, `Sound` 2 —
**486**): 141,793 + 34,411 - 486 = 175,718, with nothing counted twice. On the 377 classes both tables place, every
count is identical.

**A map names the package its class comes from, so the one ambiguous name is not ambiguous any more (U49).**
`ACTION_ChangeVehicleStatus` is declared by both `StargateContent` and `StargateGame`, and a histogram keyed by
name could not say which one a level places — it carried the class's **3** placements (2 in `M16E`, 1 in
`M16F`) on both reach rows. The answer is in the map's own import entry: an export's class reference is an
import whose `ClassPackage`/`ClassName` name `Class` and whose OuterIndex is the package import, so the walk
`export -> class import -> outer` lands on `StargateGame` in both maps and on `StargateContent` in neither. All
three placements are `StargateGame`'s, `StargateContent`'s row is 0, and the census column is where the fact
lives (`inventory/map_export_classes.csv`, 6,658 rows of `map, package, class, count`).

**The reference census carries the column, and its `via` was not a function of the map (U49).** Keying
`map_class_refs.csv` by `(map, package, class)` adds `package` and `via_package` and leaves every `here` label
where it was: 6,932 rows, 6,268 instantiated, 664 named-only over 110 pairs — and 110 names, so no map's import
table files one class name under two packages, and **0** named-only rows are a name the same map instantiates
under another package. What the column buys is a declarer for every row, the nine names outside the eighteen
packages included (`Core.Package`, `Engine.Level`, `Engine.Model`, `Engine.Polys`, `Engine.StaticMesh`,
`Engine.StaticMeshInstance`, `Engine.TerrainSector`, `Engine.ConvexVolume`, `Engine.KMeshProps`), which are
reported with their package rather than dropped.

Re-reading the class hierarchy as pairs also exposed a defect in `via`: it had been chosen in set-iteration
order, so a map that placed both a class and one of its subclasses could file either as the carrier. **394 rows'
`via` changed**; with the rewrite, `via` is the class itself whenever the map exports one — **6,261 of the 6,268**
instantiated rows, up from 5,870 — and otherwise the first placed descendant alphabetically, which is **7 rows**,
all of them classes no map exports. The old artifact said 398 rows instantiate a subclass; the export tables say
7. A reader that took that column for a count of "placed through a descendant" was reading the map's set order.

## What this does and does not give 5.2

**Gives:** per-map actor-class presence and counts, for all 73 maps, today. That is enough to answer "does
this mission use `JaffaBotLight`", "how many `PathNode`s", "which maps place vehicles" — the questions the
content and cut-content documents keep asking. The placements are the seed population of
`inventory/class_reach.csv`: 380 script classes are placed in at least one map.

**Does not give:** actor *properties*. Position, rotation, tag, spawner configuration, level-script actions —
all of that is in each actor's serialised property stream, which is the next reader. So the T3D dump is still
the goal for mission structure; this just means the class-level census no longer waits for it.

## A class a map names and never places is named by a property (measured 2026-12-01)

The import table keeps the *fact* of a class literal and not its site. `tools/map-class-carriers.py`
(`inventory/map_class_carriers.csv`, `make map-class-carriers`) reads the site: it walks every located property
block of all 73 maps once and decodes each `Object`/`Class` value — and each `Array` whose bytes are a count
followed by exactly that many compact indices — against the map's own class imports, then joins the result to
the `named-only` rows. The block below is generated from the artifact, so it cannot outlive it.

<!-- generated:map-class-carriers -->
**660 of the 664 (map, class) rows a map names and never places are named by a placed actor's property -- 2,348 property sites over 108 classes -- and the property says what the class is for.**

The remaining **4 rows over 2 (package, class) pairs** name nothing the located property blocks carry; they are the pairs whose literal sits in a block this reader did not locate (57,500 of 194,190 exports carry no readable block), in an array or struct value it does not descend into, or in a native payload.

| measure | answer |
|---|---|
| maps read | **73** |
| named-only (map, class) rows | **664** |
| -- distinct (package, class) pairs | **110** |
| -- carried by a property value | **660** rows / **108** pairs |
| -- held only by another import's Outer or an export's class/super | **0** |
| -- named by nothing the tables or the payload show | **4** |
| property sites naming a named-only class | **2,348** |
| -- a scalar `Object`/`Class` value | **1,466** |
| -- an `Array` element (count + compact indices) | **882** |
| `Array` values whose bytes are not that shape (not scanned) | **4,573** |
| distinct (package, class) pairs a property names | **108** |
| distinct properties that carry one | **18** |
| class literals over all three arms | **2,524** |
| -- naming a class the same map places (control) | **176** |
| -- naming a named-only class | **2,348** |
| -- naming a package outside the eighteen | **0** |
| object references that are not class literals (the second control) | **417,468** |
| exports with no readable property block | **57,500** of 194,190 |
| classes the reach census calls `map-named`, carried by a property here | **19 of 19** |

### The class each property names

| class | maps | sites | carrier property | carrier class |
|---|---:|---:|---|---|
| `StargateContent.Tealc` | 61 | 234 | `AllowedTeamMembers`, `BlockedClasses[]`, `ClassProximityType`, `DefaultPlayerClass`, `PawnClass` | `BlockingVolume`, `RosterEntry`, `Roster_SGC` |
| `StargateContent.Jackson` | 61 | 207 | `AllowedTeamMembers`, `BlockedClasses[]`, `ClassProximityType`, `DefaultPlayerClass`, `PawnClass`, `actorClass` | `ACTION_SpawnScriptedActor`, `BlockingVolume`, `DemoSGTeamRoster` |
| `StargateContent.Carter` | 61 | 206 | `AllowedTeamMembers`, `BlockedClasses[]`, `ClassProximityType`, `DefaultPlayerClass`, `PawnClass` | `BlockingVolume`, `DemoSGTeamRoster`, `RosterEntry` |
| `StargateContent.FORMATION_SingleFileSpreadOut` | 11 | 183 | `AttackFormation`, `FormationClass`, `PatrolFormation` | `ACTION_SquadMoveInFormation`, `IntelligentSpawner` |
| `StargateContent.Oneill` | 61 | 183 | `AllowedTeamMembers`, `BlockedClasses[]`, `ClassProximityType`, `PawnClass`, `actorClass` | `ACTION_SpawnScriptedActor`, `BlockingVolume`, `RosterEntry` |
| `Sharpeffects.Barrel_Explode` | 3 | 84 | `ExplosionEmitterClass` | `SE_AdvExplosiveMeshActor` |
| `Engine.Pawn` | 8 | 72 | `BlockedClasses[]` | `BlockingVolume` |
| `Sharpeffects.M07_PotSmash_Sm` | 3 | 71 | `ExplosionEmitterClass` | `SE_AdvExplosiveMeshActor` |
| `StargateContent.FORMATION_SingleFile` | 10 | 66 | `AttackFormation`, `PatrolFormation` | `IntelligentSpawner` |
| `StargateContent.FORMATION_Wedge` | 18 | 62 | `AttackFormation`, `FormationClass`, `PatrolFormation` | `ACTION_SquadMoveInFormation`, `ACTION_SquadMoveToPlayer`, `IntelligentSpawner` |
| `StargateContent.STAFFWEAPON` | 46 | 60 | `FavoriteWeapon`, `newWeapon` | `ACTION_ChangeBotWeapon`, `ACTION_ChangeWeapon`, `RosterEntry` |
| `StargateContent.HaakenLeader` | 1 | 54 | `BlockedClasses[]` | `BlockingVolume` |
| `StargateContent.P90Prototype` | 30 | 52 | `FavoriteWeapon`, `newWeapon` | `ACTION_ChangeBotWeapon`, `ACTION_ChangeWeapon`, `RosterEntry` |
| `StargateContent.SG1Pawn` | 10 | 52 | `BlockedClasses[]` | `BlockingVolume` |
| `GamePlay.ScriptedController` | 6 | 48 | `ControllerClass` | `TeamScriptedSequence` |
| `StargateContent.SHOTGUN` | 27 | 40 | `FavoriteWeapon`, `newWeapon` | `ACTION_ChangeBotWeapon`, `ACTION_ChangeWeapon`, `RosterEntry` |
| `Sharpeffects.SE_Explosion_Blue` | 5 | 34 | `DamageEmitterClass`, `ExplosionEmitterClass` | `SE_AdvExplosiveMeshActor` |
| `StargateContent.FORMATION_2Column` | 12 | 34 | `AttackFormation`, `FormationClass`, `PatrolFormation` | `ACTION_SquadMoveInFormation`, `IntelligentSpawner` |
| `StargateVehicles.APC` | 2 | 34 | `BlockedClasses[]` | `BlockingVolume` |
| `StargateGame.FORMATION_4_Line` | 6 | 33 | `AttackFormation`, `FormationClass`, `PatrolFormation` | `ACTION_SquadMoveInFormation`, `ACTION_SquadMoveToPlayer`, `IntelligentSpawner` |

### The properties that carry a class

| property | sites | classes | maps | same property naming a *placed* class |
|---|---:|---:|---:|---:|
| `BlockedClasses[]` | 786 | 22 | 30 | 114 site(s) |
| `PawnClass` | 322 | 12 | 61 | -- |
| `ExplosionEmitterClass` | 275 | 17 | 27 | 11 site(s) |
| `PatrolFormation` | 220 | 9 | 35 | -- |
| `FavoriteWeapon` | 188 | 9 | 54 | -- |
| `AttackFormation` | 150 | 9 | 22 | -- |
| `DamageType` | 76 | 13 | 30 | -- |
| `ControllerClass` | 60 | 5 | 10 | -- |
| `newWeapon` | 55 | 10 | 19 | -- |
| `ClassProximityType` | 52 | 21 | 24 | 48 site(s) |
| `FormationClass` | 48 | 7 | 17 | -- |
| `DefaultPlayerClass` | 27 | 3 | 27 | -- |
| `actorClass` | 27 | 8 | 5 | 3 site(s) |
| `DestroyEmitter` | 23 | 3 | 8 | -- |
| `DamageEmitterClass` | 19 | 2 | 5 | -- |

**The control is the same property on the other arm.** A reader that only ever saw a named-only class could not tell a class literal from a name that happens to resolve; the properties above also name classes the same map *does* place (176 sites over 4 properties), so the arm a site lands on is the target's status in that map and not the property's own reading.
<!-- /generated:map-class-carriers -->
**Every `map-named` class has a carrier, and the one that looked irreducible says why the array rule was
needed.** `StargateVehicles.APC` is named in `M10C` and `M10D` and placed in neither, and no scalar property in
either map names it: it sits in a `BlockingVolume`'s `BlockedClasses`, an array of class references — the list
of pawn classes a volume refuses entry to. `BlockedClasses` is also the corpus's largest single carrier
(**786 sites over 22 classes in 30 maps**) and the only property whose class values arrive in an array, which
is why the scalar-only reading left 46 rows uncarried.

The eighteen properties are the map-assembly store's vocabulary rather than a residue, and each family has one
meaning: rosters (`PawnClass` 322, `DefaultPlayerClass` 27, `AllowedTeamMembers` 16 — the character classes a
`RosterEntry`, a `SGTeamRoster` or a `DemoSGTeamRoster` may fill), loadouts (`FavoriteWeapon` 188, `newWeapon`
55 — taken by `RosterEntry` and by `ACTION_ChangeWeapon`/`ACTION_ChangeBotWeapon`), squad shapes
(`PatrolFormation` 220, `AttackFormation` 150, `FormationClass` 48 — on `IntelligentSpawner` and
`ACTION_SquadMove*`), damage (`DamageType` 76, `ClassProximityType` 52), effects (`ExplosionEmitterClass` 275,
`DamageEmitterClass` 19, `PreExplosionEmitterClass` 3, `DestroyEmitter` 23) and spawns (`ControllerClass` 60,
`actorClass` 27, `EntryActor` 1). So a class named and never placed is a value a *placed* actor holds: a
soul for a roster, a weapon for a loadout, a shape for a squad, an effect for a prop that is about to break.

**The two pairs that stay uncarried name a vehicle's own parts.** `StargateVehicles.HummveeInteriorSeat` and
`HummveeMachineGun` are named in `M04B` and `M16F` and placed nowhere, and no property value in either map, no
array element and no import Outer names them — a Hummvee's seat and gun are its own subobjects, which live in
the vehicle's native payload or in a block this reader did not locate (57,500 of the 194,190 exports carry no
readable block). They are counted as `none` in the artifact rather than folded into a carrier.

**What this does *not* say.** A carrier names the class; it does not run it. Whether a `BlockedClasses` entry is
ever consulted, or a roster is ever spawned, is the runtime's answer, and `docs/CUT_CONTENT.md` counts these
classes as reached by shipped content on this evidence alone — the level data holds them.

## Not measured

* What the placed logic *does*. Actor properties are measured (`docs/ACTOR_PROPERTIES.md`) and so is the wiring
  that orders them (`docs/MAP_ACTION_WIRING.md`), and there is no level script to read: 0 of the 73 maps hold a
  `Function`, `State` or `TextBuffer` export (`docs/MAP_SCRIPTS.md`). The behaviour of each `ACTION_*` class is in
  its script body.
* Which package's class a map's `ACTION_ChangeVehicleStatus` export is — **measured (U49)**: the map's class
  import carries an Outer, and that is the declaring package, `StargateGame` in both maps that place it. The
  reference census takes the same read: `inventory/map_class_refs.csv` is keyed by `(map, package, class)` over
  the same 6,932 rows, so the 110 classes a map names and instantiates nowhere — the 19 `map-named` ones
  included — each name a declarer, and the nine names outside the eighteen packages keep theirs too.
* Which *site* names a named-only class — **measured**: the carrier property, over all 73 maps, in the
  section above (`inventory/map_class_carriers.csv`). What stays open is the two pairs no located block
  carries (`HummveeInteriorSeat`, `HummveeMachineGun`), and whether a carried class is ever *used*,
  which is the runtime's answer and not the package's.
