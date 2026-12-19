# Vehicles: a big package, a small vehicle tree, and most of it is mounted weapons

`StargateVehicles` is 498,874 bytes and 142 classes — but only about a tenth of those classes are
vehicles. Measured from the class graph, the tree under the engine's `Vehicle` base is 44 classes with
**17 states and 260 functions between them**, and 13 of those 44 are empty shells.

    python3 tools/class-graph.py --root Vehicle -o inventory

Output: `inventory/class_graph.csv` (44 `Vehicle`-rooted classes with states, functions, natives,
properties, map placement and checkpoint instances). Reads committed CSVs only.

## The tree

| level | classes | notes |
|---|---:|---|
| `Vehicle` (Engine) | 1 | base |
| `SVehicle` (Engine) | 1 | Karma-physics sibling, the fork's actual base |
| `StargateVehicle` (StargateGame) | 1 | 33 functions, 33 properties — the fork's vehicle layer |
| `StargateCar` (StargateVehicles) | 1 | 14 functions, 77 properties |
| `StargateHover` | 1 | 11 functions, 46 properties |
| `StargateCopter` | 1 | 12 functions, 36 properties |
| concrete vehicles | 10 | below those four |
| seats, turret mounts, emplacements, consoles | 13 | **zero** states, zero functions |

Totals: 44 classes, 17 states, 260 functions, 7 native.

Concretely: `Hummvee` and `APC` and `Jeep` and `QuadBike` under `StargateCar`; `HoverCraft` → `HoverTank`
and `Semektet` under `StargateHover`; `AlkeshBomber` and `Teltak` under `StargateCopter`; and `DeathGlider`
directly under `StargateVehicle`.

## Behaviour is a rounding error

17 states across the whole tree. The only classes with a real state machine are `HoverCraft` (5 states,
6 functions) and `Semektet` (5 states, 5 functions); everything else is 0–2 states. The most functions sit
in the two fork bases — `StargateVehicle` 33, `StargateWeaponEmplacement` 24 — and in `DeathGlider` 19 and
`AlkeshBomber` 18.

That is the opposite shape from the AI (`docs/systems/AI.md`: 165 states, 758 functions). Vehicles are
engine-physics-driven: the script sets up a `SVehicle` and its properties (`StargateCar` alone carries 77)
and the behaviour lives in the Karma/physics path, which is native. **7 natives in the tree**, and the fork
bases hold them.

## What the package is actually made of

| super | classes in `StargateVehicles` |
|---|---:|
| `StargateWeapon` | 13 |
| `StargateAmmo` | 12 |
| `StargateDamageType` | 10 |
| `StargateProjectile` | 10 |
| `RosterEntry` | 7 |
| `SquadRoster` | 7 |
| `VehicleTurret` | 6 |
| `StargateVehicleSeat` | 5 |

142 classes, 400 functions, 62 states. So the package named "Vehicles" is mostly **vehicle-mounted
weaponry**: guns, ammo, damage types and projectiles for the turrets, plus rosters. Anyone estimating
vehicle work from the package size would be off by a factor of ten.

## Vehicles are placed; enemies are not

This is the sharpest contrast with the AI:

| class | placed in maps | instances in checkpoints |
|---|---:|---:|
| `StaffCannon` | 21 | 139 |
| `DeathGlider` | 12 | 0 |
| `Hummvee` | 9 | 134 |
| `M60TurretEmplacement` | 8 | 0 |
| `AlkeshBomber` | 6 | 38 |
| `Semektet` | 1 | 0 |

Six vehicle classes appear in map files, and two of them (`Hummvee`, `AlkeshBomber`) also appear in
checkpoints. `HummveeInteriorSeat` is saved 246 times and `HummveeMachineGun` 136 — seats and mounted guns
are persisted per vehicle instance, which is what a mid-mission save of an occupied vehicle looks like.

So the T3D dump (5.2) *will* answer "which vehicles does this mission have" — unlike "which bots", which
lives in the spawner.

## How the vehicles drive

**Perception built its vehicles on Epic's from UT2004's Onslaught.** The C++ and the scripts say so separately: for each of the four
native classes, the Onslaught class with the most property names in common is also the one whose `UpdateVehicle` uses the most of the same
fields. `tools/vehicle-origin.py` (`make vehicle-origin`) measures both against UT2004 3236 and writes
`inventory/vehicle_native_origin.csv` and `inventory/vehicle_native_functions.csv`.

* **`StargateCar` is `ONSWheeledCraft`**: engine torque curve, gears, engine braking, limited-slip differential and tyre friction.
  `UpdateVehicle` uses 23 of Epic's fields and one other, a fixed steering angle in place of a curve over speed. Epic's steering
  in the air, jump charging and stunt points are not there. Gear changes wait for a clutch time, which Epic's do not.
* **`StargateHover` is `ONSTreadCraft`, Epic's hover tank, and not the hover bike its name suggests.** It can also strafe, and
  it plays idle, thrust, brake and banking animations from the drive code.
* **`StargateCopter` is `ONSChopperCraft`**, without Epic's random buffeting and with the height above the ground.
  It turns to its controller's desired rotation, where Epic's follows the driver's view.
* **`DeathGlider` is `ONSChopperCraft` too, and not `ONSPlaneCraft`**: the glider flies as a helicopter, not on wings with lift and drag. Its `UpdateVehicle` uses
  the most fields of its own, 19 of 40: a stall turn, a preferred minimum height, its enemy and its move target.

The copter and Epic's hover bike are near each other as well (21 fields to 24), so the copter's margin is small.
`moveToward`, which the AI drives with, is `AVehicle`'s own in the car and the glider, 24 and 25 of 26 fields, with additions.

The rule for single functions matches bodies by fields alone, without looking at names. Functions whose name the method tables
establish test it. A new name must also take the same number of argument bytes as the stock function.

<!-- generated:vehicle-origin -->
| class | compared | closest | shared | of own | of its | next | shared |
|---|---|---|---:|---:|---:|---|---:|
| `DeathGlider` | properties declared | `ONSChopperCraft` | 23 | 50 | 36 | `ONSHoverCraft` | 21 |
| `DeathGlider` | fields in UpdateVehicle | `ONSChopperCraft` | 21 | 40 | 34 | `ONSHoverCraft` | 19 |
| `StargateCar` | properties declared | `ONSWheeledCraft` | 54 | 77 | 113 | `ONSChopperCraft` | 4 |
| `StargateCar` | fields in UpdateVehicle | `ONSWheeledCraft` | 23 | 24 | 37 | `ONSPlaneCraft` | 0 |
| `StargateCopter` | properties declared | `ONSChopperCraft` | 29 | 36 | 36 | `ONSHoverCraft` | 25 |
| `StargateCopter` | fields in UpdateVehicle | `ONSChopperCraft` | 24 | 29 | 34 | `ONSHoverCraft` | 21 |
| `StargateHover` | properties declared | `ONSTreadCraft` | 20 | 46 | 30 | `ONSHoverCraft` | 10 |
| `StargateHover` | fields in UpdateVehicle | `ONSTreadCraft` | 13 | 27 | 18 | `ONSHoverCraft` | 6 |

The rule for single functions finds 22 pairs. On the functions with an established name it is right 14 times and wrong 0 times; 6 are new and 2 refused.

| address | function | 3236 | shared | of own | of its | verdict |
|---|---|---|---:|---:|---:|---|
| `0x0030d4e0` | `ADeathGlider_PackState` | `AONSChopperCraft_PackState` | 3 | 4 | 10 | new |
| `0x0030d5b0` | `ADeathGlider_PostNetReceive` | `AONSChopperCraft_PostNetReceive` | 4 | 5 | 8 | right |
| `0x0030d810` | `ADeathGlider_rotateToward` | `AVehicle_rotateToward` | 3 | 3 | 18 | refused: name taken |
| `0x0030e310` | `ADeathGlider_Tick` | `AONSChopperCraft_Tick` | 5 | 9 | 8 | right |
| `0x0030e440` | `ADeathGlider_UpdateVehicle` | `AONSChopperCraft_UpdateVehicle` | 21 | 40 | 34 | right |
| `0x0030f020` | `ADeathGlider_moveToward` | `AVehicle_moveToward` | 25 | 27 | 26 | right |
| `0x00310cf0` | `AStargateCar_PostNetReceive` | `AONSWheeledCraft_PostNetReceive` | 6 | 6 | 10 | right |
| `0x00310df0` | `AStargateCar_ChangeGear` | `AONSWheeledCraft_ChangeGear` | 4 | 9 | 5 | new |
| `0x00310ea0` | `AStargateCar_PackState` | `AONSWheeledCraft_PackState` | 5 | 6 | 12 | new |
| `0x00311080` | `AStargateCar_UpdateVehicle` | `AONSWheeledCraft_UpdateVehicle` | 23 | 24 | 37 | right |
| `0x00311520` | `AStargateCar_Tick` | `AONSWheeledCraft_Tick` | 9 | 11 | 47 | right |
| `0x00311740` | `AStargateCar_ProcessCarInput` | `AONSWheeledCraft_ProcessCarInput` | 6 | 13 | 10 | new |
| `0x00311960` | `AStargateCar_moveToward` | `AVehicle_moveToward` | 24 | 32 | 26 | right |
| `0x00312460` | `AStargateCar_SteerVehicle` | `AVehicle_SteerVehicle` | 6 | 9 | 15 | new |
| `0x00312fb0` | `AStargateCopter_PackState` | `AONSChopperCraft_PackState` | 4 | 4 | 10 | new |
| `0x00313080` | `AStargateCopter_PostNetReceive` | `AONSChopperCraft_PostNetReceive` | 5 | 5 | 8 | right |
| `0x003131a0` | `AStargateCopter_rotateToward` | `AVehicle_rotateToward` | 3 | 3 | 18 | refused: arguments |
| `0x003132b0` | `AStargateCopter_UpdateVehicle` | `AONSChopperCraft_UpdateVehicle` | 24 | 29 | 34 | right |
| `0x00313c10` | `AStargateCopter_Tick` | `AONSChopperCraft_Tick` | 8 | 10 | 8 | right |
| `0x00314370` | `AStargateHover_Tick` | `AONSTreadCraft_Tick` | 5 | 12 | 5 | right |
| `0x003145d0` | `AStargateHover_PostNetReceive` | `AONSTreadCraft_PostNetReceive` | 3 | 4 | 7 | right |
| `0x00314690` | `AStargateHover_UpdateVehicle` | `AONSTreadCraft_UpdateVehicle` | 13 | 27 | 18 | right |
<!-- /generated:vehicle-origin -->

## Not measured

* The numbers: the physics constants a vehicle class sets, and how the forces add up inside `UpdateVehicle`.
* Which of the 7 natives belong to which virtual — `docs/systems/UCPP_NATIVES.md` measures why the class
  table does not answer that.
## Seat and turret wiring

The wiring the class graph could not show is not behaviour: it is a **default property value**.
`StargateVehicle` declares two arrays of structs, and every class that has seats tiles one tagged struct per
slot in its default property block:

    StargateGame,StargateVehicle,DriverWeapons,UArrayProperty,...,array<DriverWeaponStruct>
    StargateGame,StargateVehicle,PassengerWeapons,UArrayProperty,...,array<PassengerWeaponStruct>

`tools/vehicle-seats.py` reads those blocks out of `tools/defaults-emit.py`'s emitted tree and writes
`inventory/vehicle_seats.csv`; the table below is generated from that artifact (`make vehicle-seats`,
`--check-doc` in `make ci`), so the page cannot drift from the read.

<!-- generated:vehicle-seats -->
**25 slots over 11 classes:** empty 4, seat 10, turret 5, weapon 6.

| class | slot | # | pawn | attach | role |
|---|---|---:|---|---|---|
| `GoaDropTurret` | driver | 0 | `GoaDropTurretGun` | none | weapon |
| `StaffCannon` | driver | 0 | `StaffCannonGun` | named | weapon |
| `APC` | passenger | 0 | `APCM60Turret` | named | turret |
| `APC` | passenger | 1 | `APCInteriorSeat` | named | seat |
| `APC` | passenger | 2 | `APCInteriorSeat` | named | seat |
| `APC` | passenger | 3 | `APCInteriorSeat` | named | seat |
| `GoauldTurretEmplacement` | driver | 0 | `GoauldTurretEmplacementGun` | none | weapon |
| `HoverCraft` | driver | 0 | `HoverCraftFixedGun` | named | weapon |
| `HoverCraft` | passenger | 0 | `HoverCraftTurretGunPawn` | named | turret |
| `HoverCraft` | passenger | 1 | `HoverCraftPortSeat` | named | seat |
| `HoverCraft` | passenger | 2 | `HoverCraftStarboardSeat` | named | seat |
| `HoverTank` | driver | 0 | — | none | empty |
| `HoverTank` | passenger | 0 | `HoverTankTurret` | named | turret |
| `HoverTank` | passenger | 1 | — | none | empty |
| `HoverTank` | passenger | 2 | — | none | empty |
| `Hummvee` | passenger | 0 | `HummveeMachineGun` | named | turret |
| `Hummvee` | passenger | 1 | `HummveeInteriorSeat` | named | seat |
| `Hummvee` | passenger | 2 | `HummveeInteriorSeat` | named | seat |
| `M60TurretEmplacement` | driver | 0 | `M60TurretGun` | none | weapon |
| `QuadBike` | passenger | 0 | `QuadBikeSeat` | named | seat |
| `Semektet` | driver | 0 | — | named | empty |
| `Semektet` | passenger | 0 | `SemektetMortarTurret` | named | turret |
| `Semektet` | passenger | 1 | `HummveeInteriorSeat` | named | seat |
| `Semektet` | passenger | 2 | `HummveeInteriorSeat` | named | seat |
| `TempleTurretEmplacement` | driver | 0 | `TempleTurretGun` | none | weapon |

Concrete vehicles under `StargateVehicle` with no slot row at all — an unset array is an empty array, and the property is declared once on the base: `AlkeshBomber`, `DeathGlider`, `Jeep`, `Teltak`.
<!-- /generated:vehicle-seats -->

Four things the table says that the class graph could not:

* **A driver slot can be a gun, and then there is no seat.** Six slots carry a weapon on the driver: five
  emplacements (`StaffCannon`, `GoaDropTurret`, `GoauldTurretEmplacement`, `M60TurretEmplacement`,
  `TempleTurretEmplacement`), each with no passenger slot at all, and `HoverCraft`'s fixed gun — the only real
  vehicle here with a driver weapon. Every other gun in the table is a passenger slot.
* **The two structs do not spell their pawn field the same way.** A `DriverWeaponStruct` element carries
  `WeaponClass`, a `PassengerWeaponStruct` element carries `WeaponPawnClass`. A reader that looks for one name
  returns half the wiring, which is the failure `--check` drives on purpose.
* **The role comes from the super chain, and a seat pawn does not name its vehicle.** The five turret slots
  reach `VehicleTurret` and the ten seats are five `StargateVehicleSeat` classes — and `Semektet`'s two rear
  seats are `HummveeInteriorSeat`, a pawn shared across vehicles, so the array a slot sits in is what says
  which vehicle it belongs to. Six turret pawns in the tree (`HummveeTurretRear`, `…RearLeft`, `…RearRight`,
  `SemektetStaffTurret`, `…StaffTurretLeft`, `…StaffTurretRight`) are never named by a slot array at all.
* **`attach` is whether a slot names a bone, never which one.** 18 slots name one and 7 do not; the bone's
  name is a property value, i.e. game data, so it stays out of the artifact (AGENTS.md).

