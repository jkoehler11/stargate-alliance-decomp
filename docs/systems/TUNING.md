# The tuning corpus

`System/tweak/` is the game's content-side tuning: **137 INI files** whose sections are *class paths*
(`[StargateGame.BotEnemy]`), not file names. `System/tweak/Misc/BotEnemy.ini` holds `[Stargategame.BotEnemy]`
and `System/tweak/Pawns/Carter.ini` holds `[Stargatecontent.Carter]`, so the corpus is a table of classes to
keys, and the file a section sits in is a second, independent fact about it.

That makes it measurable in three directions with the class table and nothing else: whether a section names a
class that exists where it says, whether a key names a property the loader can apply (`CPF_Config`), and how
much of the corpus is only reachable through an ancestor's section. This page is that measurement (PLAN 2.5x).

    python3 tools/tweak-census.py --dump $(SG1_DUMP)/System -o inventory
    python3 tools/tweak-census.py --check          # artifacts and this block, no dump
    make tweak-census

Values are game content and are never written. Every row is a name, a count or a verdict, and the comparison
against the decoded class defaults publishes only *whether* a tuned value equals the decoded one.

<!-- generated:tuning -->
| | count | |
|---|---:|---|
| INI files | 137 |  |
| section headers | 337 | 327 distinct names, 328 byte-distinct spellings |
| classes named | 324 | a section is a class path, not a file name |
|   resolved to the class's own package | 331 | live section |
|   package prefix names another package | 2 | names nothing |
|   no such class | 4 | dead section |
| empty sections | 5 | header, no key line |
| names occurring more than once | 8 | 10 occurrences disagree on a value |
| key lines | 2670 | 2566 distinct (key, index) pairs once a section's repeats collapse |
| keys a class's own section sets | 2525 | distinct (class, key, index) |
|   naming a `config` property | 2439 | `CPF_Config` on the chain: the loader can apply them |
|   naming a declared, non-config property | 21 | declared, never loaded |
|   naming no property at all | 65 | inert |
|   array-element keys | 95 | `Key[0]` and friends |
| **only an ancestor's section carries** | | |
| keys on that surface | 1938 | reachable only through the inheritance rule |
|   naming a `config` property | 1841 | the part of it the loader can apply |
|   naming no property | 88 | inert even if the rule holds |
| classes an ancestor section feeds | 180 | the inheritance rule's population |
| sections in the class's own config file | 308 | the file the class reads |
| sections in another class's file | 6 | read only if sections are looked up corpus-wide |
| classes declaring another config name | 4 | e.g. `config(User)` |
| classes declaring no `config(...)` | 15 | no file name to open |
| class record with `0x4:Config` | 333 | the flag the loader tests |
|   flagged but naming no `config(...)` | 15 | flag set, file name missing |
| | | |
| **own keys against the decoded class defaults** | | |
| same | 434 | restate the decoded default |
| differs | 1015 | tune it |
| no_default | 839 | name a property the chain decodes no default for |
| no_block | 22 | name a property on a chain with no located defaults block |
| uncompared | 213 | carry a shape out of scope (struct, array, object) |
| conflict | 2 | disagree between duplicate occurrences |
| | | |
| **inherited keys against the same defaults** | | |
| same | 735 | inherited keys that would restate the decoded default |
| differs | 670 | inherited keys that would tune it |
| no_default | 466 | inherited keys that would name a property the chain decodes no default for |
| no_block | 0 | inherited keys that would name a property on a chain with no located defaults block |
| uncompared | 67 | inherited keys that would carry a shape out of scope (struct, array, object) |
| conflict | 0 | inherited keys that would disagree between duplicate occurrences |
<!-- /generated:tuning -->

## The corpus, counted

`docs/EXTERNAL_REDIAL.md` carried the first count of this directory from a directory listing: 338 headers, 328
unique sections. Re-read through a parser the numbers are **337 section occurrences over 327 names**: the
byte-distinct headers number 328 because one section is spelled two ways, and the header count was one high.
Names are case-insensitive in UnrealScript, so `[Stargatevehicles.Teltak]` and `[StargateVehicles.Teltak]` are
one section, and every lookup on this page goes through the class table's own spelling.

Ten occurrences repeat a name: `Engine.Vehicle` and `Engine.Pawn` three times each and six more names twice.
Eight of those are harmless repeats, but **five names disagree with themselves** — `StargateContent.Tealc` is
spread over `Pawns/Tealc.ini` and `Pawns/Thor.ini`, `StargateContent.HaakenBot` over two leader files — and two
of those conflicts are on a key that is itself `CPF_Config` (`HaakenBot.ShieldCoverDamageRatio`,
`HaakenWeaponShield.Health`). Those two are the only places in the corpus where the value a class ends up with
depends on which file the loader reads last.

## Which sections are live

A section is read for an object of *that* class, so it has to name one. **328 of the 337 occurrences resolve to a
class under the prefix they use**; the other nine do not, and since the class table is keyed by package and class
they split two ways (`tools/tweak-loader.py`'s `misnamed` verdict, measured 2026-11-29):

* **four name no class at all** — `StargateGame.JaffaKreeHealthRegen`, `StargateContent.SGC_Elevator`,
  `StargateMP.SL_ShieldGenerator` and `StargateMP.SystemLordGame` (`StargateMP` is not one of the 18 shipped
  packages, so both of its sections are foreign);
* **five name a class that exists under another package** — the three `StargateContent.AttachedDeathGlider*`
  sections (the classes are `StargateVehicles`), `StargateContent.StargatePawn` (a `StargateGame` class) and
  `StargateGame.StargateWeaponPickup` (a `StargateContent` one).

Both are the same failure: the section's *path* is its key, so a wrong prefix is a dead section even when the
class is right there in the tree. The home lookup makes that concrete for the five: their class's own name
composes to a file — `Vehicles/DeathGlider.ini` for the three turret sections, `weapons/stargateweapon.ini` for
the pickup — but none of those files is where its section can be found under the name the object asks for.
`[StargateGame.StargateWeaponPickup]` is the sharp case: it sits in **exactly** the file its class composes to
and is still dead, which is the direct proof that the readable test is the section's name and not file
membership. Five sections are headers with no key line at all (`Stargatecontent.BotScarab`,
`Stargategame.StargateVehicleSound` and three more), so the corpus also carries empty stubs.

## Which keys the loader can apply

UE2 copies a key into a property only when the class chain declares that property `config` — `CPF_Config`,
`0x4000`, in `inventory/class_properties.csv` — so the corpus splits three ways:

* **2,439 keys name a `CPF_Config` property on the class's chain.** These are the ones with a mechanism.
* **21 name a property that exists but is not `config`.** Declared, never loaded: the key is inert no matter
  what it says.
* **65 name no property at all on the chain** — 34 distinct names, headed by `weaponleadlag` on 28 weapon
  classes. No shipped class declares it, so all 28 are inert; a tuning sheet that had the field name wrong
  would be indistinguishable from one whose property was cut.

## Which tuning values name a class (measured 2026-11-29)

A `Class<...>` property makes a tuning value a **class literal**, and the classes named that way are the ones the
loader hands to the engine to instantiate: a surface's `BulletEmitterClass`, `BulletProjectorClass`,
`ExplosionEmitterClass` and `ExplosionProjectorClass` are the effect classes a bullet impact spawns, and the
surface's own file is where the corpus sets them per material. `tools/config-class-refs.py` censuses that surface
and `inventory/config_class_refs.csv` carries it, with one row per applied value.

Four rules decide whether a value is applied, and the tool reads each one out of a committed artifact:

* the section is the **class's own file** (`tweak_sections.csv`, `file_match=match`) — the loader looks a section
  up inside one parsed file, so a section sitting in another class's file is never applied;
* the key is a **`config`** property on that class's chain (`tweak_keys.csv`, `config=yes`) — the `0x4000` flag
  is what makes the loader copy a value at all;
* the literal resolves to a class the tree ships (`inventory/classes.csv`);
* the literal is the property's **declared type** or a subclass of it (`Class<Emitter>` for an emitter key,
  `array< Class<DamageType> >` for `DisabledDamageTypes`), so the value is storable rather than the wrong shape.

The literal has to be a live value, not text: a key commented out with `//` or a value behind a `;` comment is
skipped, and both shapes exist here. What the rules remove is as useful as what they keep: the two non-`config`
keys are `AlkeshBombProjectile`'s `ProjectileEmitterClass` and `ExplosionEmitterClass` (declared on
`StargateContent.StaffCannonProjectile` without `0x4000`, so the section writes values nothing loads), one
literal (`sharpeffects.WE_GrenadeExplosion_wood`) names no class in the tree, and `StaffWeaponAttachment`'s
`ShellClass` sits in a section whose class declares no `config(...)` name at all — the same 15-section population
the section test above measures.

**Who reads the value** is the other half, and it is shipped script rather than a reading: `Engine.SurfaceInfo`
spawns `currentSurface.BulletEmitterClass` in `BulletImpact`, `BulletProjectorClass` in the same body,
`ExplosionEmitterClass` and `ExplosionProjectorClass` in `ExplosionImpact`, and `WheelEmitterClass` in
`EmitWheelEffect`. `tools/config-class-refs.py --readers` walks the same `ScriptText` the front end walks and
writes `inventory/config_value_readers.csv` — one row per (key, body), marked `spawn` when the body passes the
value to `Spawn`, `load` when it goes through `DynamicLoadObject`, `read` otherwise. **11 of the corpus's 12
keys have at least one spawning body** -- the twelfth, `DisabledDamageTypes`, is an array of damage types the
damage path consults rather than spawns -- and the vehicle, weapon and C4 sections are read the same way
(`Engine.Vehicle.TakeDamage` and `CheckExplode` on both explosive actor classes, `StargateWeapon.TraceFire` and
`SNIPERRIFLE.TraceFire` for `TracerProjectileClass`). So a value's class is not merely named by the dump: the
body that spawns it ships with the dump, and only the carrier's own reach decides whether the body ever runs.

<!-- generated:config-class-refs -->
**65 class values in the tuning corpus name 39 classes, and the loader applies every one of them: the key is `config` on the class's chain, the section is the class's own file, and the literal is the property's declared type.**

| metric | value | |
|---|---:|---|
| literal lines | 69 | `class'X'` in a key's value over the whole `System` INI/INT text |
| refs | 65 | rows: one applied value per class literal |
| distinct targets | 39 | classes named as a value |
| distinct carriers | 25 | classes whose section names one |
| files | 20 | tuning files carrying a row |
| sections | 25 | sections carrying a row |
| keys | 12 | distinct property names |

| property | values | the type it must be |
|---|---:|---|
| `bulletemitterclass` | 14 | `Class<Emitter>` |
| `explosionemitterclass` | 14 | `Class<Emitter>` |
| `bulletprojectorclass` | 12 | `Class<Projector>` |
| `explosionprojectorclass` | 10 | `Class<Projector>` |
| `disableddamagetypes` | 3 | `array< Class<DamageType> >` |
| `tracerprojectileclass` | 3 | `Class<Actor>` |
| `wheelemitterclass` | 2 | `Class<Emitter>` |
| `finalloopemitterclass` | 2 | `Class<Emitter>` |
| `shellclass` | 2 | `Class<Emitter>` |
| `healthregenclass` | 1 | `Class<HealthRegenerator>` |
| `controllerclass` | 1 | `Class<AIController>` |
| `muzzleemitterclass` | 1 | `Class<Emitter>` |

| carrier | values | file |
|---|---:|---|
| `DirtSurface` | 5 | `Surfaces/DirtSurface.ini` |
| `GrassSurface` | 5 | `Surfaces/GrassSurface.ini` |
| `CarpetSurface` | 4 | `Surfaces/CarpetSurface.ini` |
| `defaultsurface` | 4 | `Surfaces/DefaultSurface.ini` |
| `GlassSurface` | 4 | `Surfaces/GlassSurface.ini` |
| `MetalSurface` | 4 | `Surfaces/MetalSurface.ini` |
| `RockSurface` | 4 | `Surfaces/RockSurface.ini` |
| `SandSurface` | 4 | `Surfaces/SandSurface.ini` |
| `SnowSurface` | 4 | `Surfaces/SnowSurface.ini` |
| `WoodSurface` | 3 | `Surfaces/WoodSurface.ini` |
| `AlkeshCockpit` | 3 | `Vehicles/AlkeshBomber.ini` |
| `AlkeshEngine` | 3 | `Vehicles/AlkeshBomber.ini` |
| `PipeSurface` | 2 | `Surfaces/PipeSurface.ini` |
| `VentSurface` | 2 | `Surfaces/VentSurface.ini` |
| `WaterSurface` | 2 | `Surfaces/WaterSurface.ini` |
| `AlkeshBomber` | 2 | `Vehicles/AlkeshBomber.ini` |
| `PistolAttachment` | 2 | `Weapons/Pistol.ini` |
| `SG1Pawn` | 1 | `Pawns/SG1.ini` |
| `FleshSurface` | 1 | `Surfaces/FleshSurface.ini` |
| `AlkeshUnderHull` | 1 | `Vehicles/AlkeshBomber.ini` |
| `C4Prop` | 1 | `Weapons/C4Weapon.ini` |
| `AttachmentP90Weap` | 1 | `Weapons/P90.ini` |
| `P90Prototype` | 1 | `Weapons/P90.ini` |
| `PistolPrototype` | 1 | `Weapons/Pistol.ini` |
| `SNIPERRIFLE` | 1 | `Weapons/SniperRifle.ini` |

| property | spawning bodies | references | the body that spawns it |
|---|---:|---:|---|
| `ControllerClass` | 12 | 17 | `AIScript.SpawnControllerFor` |
| `ExplosionEmitterClass` | 9 | 9 | `SurfaceInfo.ExplosionImpact` |
| `FinalLoopEmitterClass` | 2 | 2 | `SE_AdvExplosiveMeshActor.CheckExplode` |
| `TracerProjectileClass` | 2 | 2 | `SNIPERRIFLE.TraceFire` |
| `BulletEmitterClass` | 1 | 1 | `SurfaceInfo.BulletImpact` |
| `BulletProjectorClass` | 1 | 1 | `SurfaceInfo.BulletImpact` |
| `ExplosionProjectorClass` | 1 | 1 | `SurfaceInfo.ExplosionImpact` |
| `HealthRegenClass` | 1 | 3 | `GameInfo.AskForHealthRegenClass` |
| `MuzzleEmitterClass` | 1 | 1 | `StargateWeaponAttachment.InitFor` |
| `ShellClass` | 1 | 1 | `StargateWeaponAttachment.PostNetBeginPlay` |
| `WheelEmitterClass` | 1 | 1 | `SurfaceInfo.EmitWheelEffect` |

The classes it names:

| class | package | values |
|---|---|---:|
| `WE_GrenadeDecal_Default` | `Sharpeffects` | 7 |
| `WE_BulletDecal_Default` | `Sharpeffects` | 6 |
| `WE_GrenadeExplosion_Default` | `Sharpeffects` | 3 |
| `SGDamageRifle` | `StargateContent` | 3 |
| `SE_BulletTracerProjectile` | `StargateContent` | 3 |
| `WE_BulletHit_Grass` | `Sharpeffects` | 2 |
| `WE_BulletDecal_Grass` | `Sharpeffects` | 2 |
| `WE_GrenadeExplosion_Grass` | `Sharpeffects` | 2 |
| `WE_BulletHit_Default` | `Sharpeffects` | 2 |
| `SE_DirtWheel` | `Sharpeffects` | 2 |
| `WE_BulletHit_Metal` | `Sharpeffects` | 2 |
| `ExplosiveCrateEmitterC` | `Stargateeffects` | 2 |
| `TorchFire` | `Stargateeffects` | 2 |
| `P90Shells` | `Stargateeffects` | 2 |
| `HealthRegenerator` | `StargateGame` | 1 |
| `WE_GrenadeDecal_Grass` | `Sharpeffects` | 1 |
| `WE_BulletHit_Dirt` | `Sharpeffects` | 1 |
| `WE_BulletDecal_Dirt` | `Sharpeffects` | 1 |
| `WE_GrenadeExplosion_Dirt` | `Sharpeffects` | 1 |
| `WE_BulletHit_Flesh` | `Sharpeffects` | 1 |
| `WE_GrenadeExplosion_Metal` | `Sharpeffects` | 1 |
| `WE_BulletHit_Pipe` | `Sharpeffects` | 1 |
| `WE_BulletHit_Rock` | `Sharpeffects` | 1 |
| `WE_BulletDecal_Rock` | `Sharpeffects` | 1 |
| `WE_GrenadeExplosion_Rock` | `Sharpeffects` | 1 |
| `WE_GrenadeDecal_Rock` | `Sharpeffects` | 1 |
| `WE_BulletHit_Sand` | `Sharpeffects` | 1 |
| `WE_GrenadeExplosion_Sand` | `Sharpeffects` | 1 |
| `WE_BulletHit_Snow` | `Sharpeffects` | 1 |
| `WE_GrenadeExplosion_Snow` | `Sharpeffects` | 1 |
| `MetalImpact` | `StargateGame` | 1 |
| `SGPock` | `Stargateeffects` | 1 |
| `WE_BulletHit_Water` | `Sharpeffects` | 1 |
| `WE_BulletDecal_Wood` | `Sharpeffects` | 1 |
| `WE_GrenadeDecal_Wood` | `Sharpeffects` | 1 |
| `AlkeshBomberBot` | `StargateVehicles` | 1 |
| `AlkeshExplosionEmitter` | `Stargateeffects` | 1 |
| `ExplosiveExplosionEmitter` | `Stargateeffects` | 1 |
| `SE_3rd_PistolMuzzleEmitter` | `Sharpeffects` | 1 |
<!-- /generated:config-class-refs -->

`make config-class-refs` regenerates the artifact and the block; `--check` reconciles every row's rules without
the dump and `--check-doc` compares the block.

## The inheritance surface

The port reports that the 2005 engine gave a class the keys of its ancestors' sections for every key its own
section omitted, and that UT2004 only did so when the parent happened to load first. **That rule is not measured
here.** What is measured is its population: **1,938 keys across 180 of the 324 classes** are carried only by an
ancestor's section — 1,841 of them `CPF_Config` properties, 88 naming nothing. 91 classes draw on one ancestor
section, 88 on two or three and one on four, and three classes set *every* key they use through an ancestor.
The largest surface is `StargatePlayer` with 51 inherited keys, then `CTFGame` and `TeamDeathMatch` with 36
each, and `Carter` and `Jackson` with 35.

If the rule does not hold, those 1,938 keys are simply not read. The comparison against the decoded defaults
says which of them would be *observable*: of the 1,938, **670 would tune** the value the class already has and
**735 would restate** it, 466 name a property the chain decodes no explicit default for, and 67 carry a
struct/array shape the comparison cannot judge. The 670 are the cheapest falsification target in the corpus: a
class whose own section is empty and whose ancestor section carries a tuned value is a behaviour difference
between reading the corpus corpus-wide and reading it per class.

## Where a section sits, and why it matters

The class's `config(...)` name is the file it reads: the loader composes `D:\System\` with the name's
underscores rewritten as separators (`docs/systems/CHECKPOINTS.md`), so `config(Tweak_Misc_StargateHUD)` opens
`System/tweak/Misc/StargateHUD.ini`. **308 of the 337 sections sit in their own class's file.** The rest do
not:

* **6 sit in another class's file** — `Stargatevehicles.AlkeshBomb` in `Vehicles/AlkeshBomber.ini`,
  `Stargatecontent.Tealc` in `Pawns/Thor.ini`, two `HaakenWeapon*` sections in `Weapons/HaakenWeaponBot.ini`;
* **15 names a class that declares no `config(...)` at all** (`Engine.Vehicle`, the four game-mode classes,
  `StargateVehicleSound`, …), so there is no file name for the loader to compose;
* **4 name a class with a non-`Tweak_` config name** — the two `Engine` classes carry `config(User)` and their
  sections live in a tweak file: `[Engine.Pawn]` and `[Engine.Vehicle]` are read from `Default.ini`/`DefUser.ini`
  by the stock path, not from `System/tweak`.

The class record agrees with the declaration on almost all of them: **333 of the 337 sections' classes carry
`0x4:Config`**. The 15 flagged-but-nameless classes are the one disagreement — the record says the loader should
ask them for an ini and the declaration gives it no name to ask for — and the class record carries a `ConfigName`
field of its own (`tools/class-record-open-tail.py` reads the closing group), which `tools/class-config-name.py`
has since read (below): 375 names agree with the declaration to the letter, none differ, and the field names
seven of the flagged-but-nameless classes -- so the disagreement is a missing *declaration*, not a missing name.

Taken together, the placement result is a fact about the corpus, not yet about the loader. **The loader has since
been read (below): it looks a section up inside one parsed file, so a misplaced section is not rescued by being
corpus-wide -- it is dead unless some class's name opens the file it sits in.** That moves the question onto the
names (each ancestor's own `config(...)`, and the record's `ConfigName` for the classes whose declaration has
none), not onto a corpus-wide search.

## Tuned against the decoded defaults

Each key's value was compared with the class chain's decoded default (`tools/class-defaults.py`'s locator,
`read_block(..., True)`), canonicalised by the declared property type: floats compared exactly, ints and bools
as values, names case-insensitively, strings and object references by name. Of the 2,525 keys a class's own
section sets:

* **1,015 tune the class** — the ini's value differs from the decoded default;
* **434 restate it** — the ini writes the value the class already has;
* **839 have no explicit default on the chain** (the property is zero-initialised and no class overrides it),
  and **22 sit on a chain with no located defaults block**, so there is nothing to compare against;
* **213 carry a shape out of scope** (structs, vectors and array elements), and **2** are the duplicate-file
  conflicts above.

The restatement figure is the useful one for reconstruction: 434 keys are redundantly written, which is what a
shipped tweak file looks like when it was produced by dumping a class's defaults and editing a handful.

## The loader's section test (measured 2026-11-29)

The question the placement census left -- one file per class, or a corpus-wide search -- is answered by the
reader's own code, and it answers **one file**. Four bodies, all read from the image:

* **`FUN_000287d0` is the reader**, and its argument is a *name*, not a path. It appends `.ini` when the name
  does not already end in a dot (`0x28841`), then takes one of three arms: `System`/`User` (case-insensitive,
  `0x28853`/`0x2888c`) are prefixed with a member string (`+0x24`, the profile directory `CHECKPOINTS.md`
  measured); a name carrying `_` whose first six characters are `Tweak_` (`0x288c5`-`0x288f2`) is prefixed with
  the literal `D:\System\` (`0x4d0ff8`, one site, `0x288fb`) and every `_` is rewritten to `\`; **any other name
  is used as written**, relative to the process's working directory. The corpus's names are `Tweak_...` or
  `User`, so its files are exactly `D:\System\Tweak\<dir>\<name>.ini`.
* **The parse result is cached per composed path.** `FUN_00028a80` hashes the name into the cache at `[this+4]`
  (0x30-byte records) and returns the record for a name already parsed (`0x289c1`); a miss creates the record
  (`FUN_00029400`, `0x28a36`) and parses into it (`FConfigFile_Read`, `0x28a54`).
* **The sections live inside that file's record.** The parser hashes each `[section]` header into the record's
  own table (`TMap_FString_FConfigSection_Find`, 0x24-byte section records of name plus a 0x1c-byte key/value list), so the cache's
  outer key is the file and the inner key is the section -- one file's sections are never in another's record.
* **The query path reads one file and searches only it.** `FConfigCacheIni_GetString(file, section, out)` calls the reader
  for the one name it was handed (`0x2982a`) and then looks the section up in *that* returned record
  (`0x29852` -> `TMap_FString_FConfigSection_Find`). There is no walk over the cache's other files, so the lookup cannot be
  corpus-wide: **a section is visible only inside the file it was parsed from**, which is the file its class's
  name composes to.

The file-existence gate is not a second answer to this. When the reader's second argument is 0 it asks the file
manager singleton `[0x005bf514]` for slot `+0x0c` (`0x28a13`) and skips the parse on a negative answer; that slot
is `-1`-answering in the *static* error table (`0x000341e0`), but the live table `0x004c8db8` overrides it with
`FFileManagerXbox_FileSize` (818 bytes), so `CHECKPOINTS.md`'s "why a `Tweak_` ini is never found" is a statement about the
fallback object, not about the tuning reader.

**Why an address census finds no caller, and what that means for the next read.** The cache is reached through a
slot, not through an address: the object at `[0x005fbed4]` runs on a **21-entry vtable at `0x004d0ec8`**, installed
by its own constructors (`mov [esi],0x4d0ec8` at `0x27c63` and at `0x2a1cf`, the latter then calling slot 14), every
entry inside one code block (`0x27c90`–`0x2a180`). Slot 4 is `FConfigCacheIni_GetString` -- the five-argument query above -- and
slot 13 is its sibling `FConfigCacheIni_SetString`, which calls the reader and the section lookup directly. So the class-config
path reaches this family as `call [cache+0x10]`, an `E8` census answers "no direct caller" for a body that has one,
and the loop that walks `Super` will be found by the slot it calls, not by an address scan -- the same lesson
`GNatives` taught, one table over.

**What that does to the corpus.** The join is one row per section occurrence, and it moves the page's earlier
inference: the 1,938 inherited keys are not evidence of a corpus-wide search. They are reachable only through
each ancestor's *own* name -- the ancestor's file has to be the one its section sits in, which the corpus does
supply for the great majority of sections. Measured against the declarations:

<!-- generated:tweak-loader -->
| | count | |
|---|---:|---|
| section occurrences | 337 | the census's own population |
| the class's name composes to that section's file | 313 | reachable whatever the file order |
| the class reads a different file | 12 | the section is dead unless its own file is the one named |
| the section names a class of another package | 5 | the path is the key, so the row is dead |
| the class declares no `config(...)` | 3 | no file name to compose |
| the section names no class | 4 | no object to load it |
| keys on an own-file section | 2501 | applied when that class loads its file |
| keys on a section outside its class's file | 24 | not applied through that class |
| INI files carrying a section | 134 | |
| files no class's name composes to | 3 | never opened by the tuning reader |
| sections in those files | 5 | |
| name arms | tweak 323, profile 6, written 0, none 8 | `Tweak_`, `System`/`User`, other, none |

| file | section | verdict |
|---|---|---|
| `MP/GameModes.ini` | `StargateMP.SL_ShieldGenerator` | no_class |
| `MP/GameModes.ini` | `StargateMP.SystemLordGame` | no_class |
| `Misc/Elevator.ini` | `Stargatecontent.SGC_Elevator` | no_class |
| `Misc/JaffaKreeHealthRegen.ini` | `StargateGame.JaffaKreeHealthRegen` | no_class |
| `Misc/PlayerController.ini` | `Engine.Controller` | other |
| `Pawns/HaakenLeader.ini` | `Stargatecontent.HaakenBot` | other |
| `Pawns/StargatePawn.ini` | `Stargatecontent.StargatePawn` | misnamed |
| `Pawns/Thor.ini` | `Stargatecontent.Tealc` | other |
| `Vehicles/APC.ini` | `Engine.Pawn` | other |
| `Vehicles/APC.ini` | `Engine.Vehicle` | no_name |
| `Vehicles/AlkeshBomber.ini` | `Stargatevehicles.AlkeshBomb` | other |
| `Vehicles/Hummvee.ini` | `Engine.Pawn` | other |
| `Vehicles/Hummvee.ini` | `Engine.Vehicle` | no_name |
| `Vehicles/Hummvee.ini` | `Stargategame.StargateVehicleSound` | other |
| `Vehicles/WarHawk.ini` | `Engine.Pawn` | other |
| `Vehicles/WarHawk.ini` | `Engine.Vehicle` | no_name |
| `Weapons/AttachedDeathGliderTurretGun.ini` | `StargateContent.AttachedDeathGliderTurret` | misnamed |
| `Weapons/AttachedDeathGliderTurretGun.ini` | `StargateContent.AttachedDeathGliderTurretGun` | misnamed |
| `Weapons/AttachedDeathGliderTurretGun.ini` | `Stargatecontent.AttachedDeathGliderTurretGunProjectile` | misnamed |
| `Weapons/HaakenWeaponBot.ini` | `StargateContent.HaakenMK2Weapon` | other |
| `Weapons/HaakenWeaponBot.ini` | `StargateContent.HaakenWeaponShield` | other |
| `Weapons/ReetouMelee.ini` | `Stargatecontent.ReetouMeleeAmmo` | other |
| `Weapons/StaffWeapon.ini` | `Stargatecontent.StaffWeaponAttachment` | other |
| `Weapons/StargateWeapon.ini` | `StargateGame.StargateWeaponPickup` | misnamed |
<!-- /generated:tweak-loader -->

The tool is `tools/tweak-loader.py`; `--check` reconciles the rows, their composed paths and this block without
the dump.

## The class record's `ConfigName`

The one disagreement between the record and the declaration is the classes whose record sets `0x4:Config` while
their `ScriptText` declares no `config(...)`: 15 section occurrences over 13 classes. The closing group after
the record's units carries the name (`tools/class-tail-run.py`'s `cfg_name`, `class-record-open-tail.py`'s
group), and `tools/class-config-name.py` joins it to the package name table. It reads the field on **2,083
classes**: 375 agree with the declaration to the letter, none differ, and the rest are classes that declare
nothing -- the engine's own `System`/`User` names, or a `Tweak_` file. On the corpus's flagged-but-nameless
population it names seven:

* **five game-mode classes read `Tweak_MP_GameModes`** -- `CTFGame`, `StargateDeathMatch`, `StoryModeGame`,
  `TeamDeathMatch`, `UnrealMPGameInfo` -- exactly the file their sections sit in, which the declaration census
  had scored `no_config`;
* **`StaffWeaponAttachment` and `StargateVehicleSound` carry `System`**, the stock profile config, so their
  tweak-file sections are not read through that name.

Six of the 13 stay unread by this join, and they are not one failure. **The three `AttachedDeathGlider*`
sections only looked unread**: the class lives in `StargateVehicles`, its record name is
`Tweak_Vehicles_DeathGlider`, and `tools/tweak-loader.py`'s home lookup now scores those rows `misnamed` -- dead
by their `StargateContent` prefix, not by a missing name. **`Engine.Vehicle` (three sections) and
`StargateGame.StargatePawn`** are the two real ones: neither has an element walk for the group reader to start
from (`class_tail_run.csv` carries the pawn's group as `no-parse`), so the census has no name to quote for them.
The next instrument for those two is the element walk (`tools/class-record-array-head.py`) rather than another
read of this field.

    python3 tools/class-config-name.py --dump $(SG1_DUMP)/System -o inventory
    python3 tools/tweak-loader.py --dump $(SG1_DUMP)/System -o inventory
    python3 tools/config-class-refs.py $(SG1_DUMP)/System -o inventory
    python3 tools/tweak-inherit.py -o inventory
    python3 tools/tweak-loader.py --write-doc docs/systems/TUNING.md
    python3 tools/config-class-refs.py --write-doc docs/systems/TUNING.md
    python3 tools/tweak-inherit.py --write-doc docs/systems/TUNING.md
    python3 tools/class-config-name.py --check && python3 tools/tweak-loader.py --check \
        && python3 tools/config-class-refs.py --check && python3 tools/tweak-inherit.py --check

## Which file the class chain has to open (measured 2026-11-29)

The loader's section test is per file, and the query carries the file: `FConfigCacheIni_GetString(section, out, ?, key,
filename)` is 243 bytes, `ret 0x14`, and its body asks the reader for the one name it was handed (`0x2982a`),
looks the section up in the record it got back (`0x29852`), looks the key up inside that section (`0x29900`) and
copies the value out (`0x36c60`). So "one file per lookup" is not a property of the reader -- it is what the
*caller* names, once per call, which means a chain walk can legitimately name a different file for every
ancestor. Its only direct caller in the image is the `cache.ini` reader (`FUN_0014b430`, site `0x14b574`, the
format `%s\cache.ini` at `0x4fd210` and the section literal `Cache` at `0x4dca50`), which reads one global file
once. The class-config loop the sentence used to call unread is `UObject::LoadConfig`'s own `Super` recursion
(`FUN_0006a260`, measured below): every level of it recomputes the section and the filename from the same object,
so the loop is a single file by construction, not by a caller's choice.

What that loop must name is answerable from the corpus, because the shipped content had to be written for it.
Every (class, ancestor) pair behind the 1,938 inherited keys names two files -- the class's own, and the
ancestor's own -- and the ancestor's section sits in one of them, in both when the pair shares a family file, or
in neither:

<!-- generated:tweak-inherit -->
| | count | |
|---|---:|---|
| class/ancestor pairs carrying inherited keys | 309 | of 180 classes |
| inherited keys | 1938 | the census's 1,938-key surface |
| the section sits in the **ancestor's** own file | 147 pairs | 1323 keys, 648 tune |
| the section sits in the **class's** own file | 34 pairs | 362 keys, 121 tune |
|   `both_files` | 27 pairs | a family file answers both names -- 341 keys, 120 tune |
|   `ancestor_file` | 120 pairs | only the ancestor's name composes to it -- 982 keys, 528 tune |
|   `class_file` | 7 pairs | only the class's own name composes to it -- 21 keys, 1 tune |
|   `other_file` | 88 pairs | only a third class's file holds the section -- 296 keys |
|   `misspelled` | 67 pairs | the corpus names the class under another package -- 298 keys |
|   `absent` | 0 pairs | no section names the ancestor -- 0 keys |
| keys either name can reach | 1344 | 649 tune; the other 594 need a section no lookup of this pair sees |
| the file the loader's own body names (the class's own) | 362 | 121 tune; the body reads `[class+0x4b4]`, the class record's `ConfigName` |
| keys a file no level of that body names | 1576 | 549 tune; they sit in the ancestor's own file or a third class's |

| the pair's path name | the corpus spells it | pairs | keys |
|---|---|---:|---:|
| `StargateGame.StargatePawn` | `Stargatecontent.StargatePawn` | 46 | 277 |
| `StargateContent.StargateWeaponPickup` | `StargateGame.StargateWeaponPickup` | 21 | 21 |
<!-- /generated:tweak-inherit -->

**The ancestor's own file is the one that carries the surface: 1,323 of the 1,938 keys, 648 of them tuning a
decoded default.** The class's own file carries 362, and 341 of those are the same rows counted again --
`JaffaBase` written once in `pawns/jaffabase.ini` for nine Jaffa classes, `Engine.GameInfo` once in
`mp/gamemodes.ini` for the five game modes, and the weapon families the same way -- so a loop that names the
*ancestor* reaches them all. The 21 keys only the class's file carries are the edge the rule needs stated:
three stock `Engine` classes (`Pawn`, `Vehicle`, `Controller`) whose config name is `User`, a profile ini outside
the corpus, so a copy in the descendant's tweak file is the only place their section could go; plus one section
(`StargateContent.HaakenBot`) placed in its child's file instead of its own.

The 594 keys neither name of the pair reaches are content decisions, not parse failures. **298 name a class
under the wrong package** -- `[StargateContent.StargatePawn]` for a `StargateGame.StargatePawn`, and
`[StargateGame.StargateWeaponPickup]` for a `StargateContent.StargateWeaponPickup` -- so the path a class is
looked up by is not the path the class table gives, and `StargatePawn` alone costs 277 inherited keys over 46
classes. **296 sit only in a third class's file**: `[Engine.Pawn]` and `[Engine.Vehicle]` are written into
`Vehicles/APC.ini`, `Hummvee.ini` and `WarHawk.ini` and nowhere else, so the pawn and weapon classes that inherit
from `Engine.Pawn` see those keys only if some other class's file happens to be the one opened.

**The loop turned out to be a single recursive body, and it names the class's own file.** `UObject::LoadConfig`
(`FUN_0006a260`, 5,479 bytes, `ret 0x1c`) recurses to the class's `Super` -- "propagating call to LoadConfig()
upwards" -- but every recursion passes arg3 as zero, so the filename is recomputed from *the object's own class
`ConfigName`* (`[obj->Class + 0x4b4]`, resolved through the name table), the same field 2.5z read as the class
record's config name. So the corpus statement above is what the content needs, not what this body does: **the
loader's own file carries 362 of the 1,938 keys**, and the 1,323 in the ancestor's file are reachable only through
a filename this body does not name. Whether a caller supplies one (arg3) is the remaining read -- the five
`E8` sites into the body all pass zero, and the other callers are native/script entries -- and it is settled by a
guest breakpoint on the read call at `0x6b622`, not by another corpus join. Depth: "The cache's interface and the
loader's own body" below, and `docs/UNKNOWNS.md` U47.

    python3 tools/tweak-inherit.py -o inventory
    python3 tools/tweak-inherit.py --report
    python3 tools/tweak-inherit.py --write-doc docs/systems/TUNING.md
    python3 tools/tweak-inherit.py --check        # recomputes from the committed CSVs, no dump, writes nothing

The tool reads five committed artifacts and nothing else (`classes.csv`, `tweak_keys.csv`, `tweak_sections.csv`,
`tweak_loader.csv`, `class_config_names.csv`), so the whole table is one second in the container. `--check`
recomputes every row and the block from them, so a hand-edited or half-regenerated artifact fails the gate.

## The cache's interface and the loader's own body (measured 2026-11-29)

Every config read goes through one object: the cache at `[0x005fbed4]`, whose vtable at `0x4d0ec8` is installed
by its own constructors (`mov [esi],0x4d0ec8` at `0x27c63` and `0x2a1cf`). A virtual call is `call [reg+slot*4]`,
so no address census can list the callers -- but the interface reads out of the image: each slot's body, the byte
count its own `ret imm16` pops, and whether the body reaches the name -> record reader `FUN_000287d0`, i.e.
whether that method can open a file by name at all. A body's end is its `cc cc` pad, or the map's size where the
map has one and it ends first: two bodies can abut with no pad between them, and `0x27f20` ends at `0x27f7d` while
`0x27f80` begins at once. The map is not a safe size for the loader itself -- it splits `FUN_0006a260` at
`0x6a2ce` into a 110-byte row and a 6,098-byte one, so that body's decompile is in two files.

<!-- generated:tweak-cache -->
| slot | +disp | target | name | map size | body | args | opens a file | calls | E8 callers |
|---:|---:|---|---|---:|---:|---:|:---:|---:|---:|
| 0 | `0x00` | `0x00027d90` | `FUN_00027d90` | 0 | 209 | 4 | no | 3 | 0 |
| 1 | `0x04` | `0x00027cd0` | `FUN_00027cd0` | 0 | 89 | 4 | no | 1 | 0 |
| 2 | `0x08` | `0x00027d30` | `FUN_00027d30` | 0 | 89 | 4 | no | 1 | 0 |
| 3 | `0x0c` | `0x00027f20` | `FUN_00027f20` | 96 | 96 | 4 | no | 2 | 0 |
| 4 | `0x10` | `0x00029800` | `FUN_00029800` | 243 | 243 | 5 | yes | 8 | 1 |
| 5 | `0x14` | `0x00027ca0` | `FUN_00027ca0` | 46 | 46 | 3 | no | 1 | 0 |
| 6 | `0x18` | `0x000299a0` | `FUN_000299a0` | 0 | 357 | 4 | yes | 7 | 0 |
| 7 | `0x1c` | `0x00029b10` | `FUN_00029b10` | 0 | 229 | 4 | yes | 7 | 0 |
| 8 | `0x20` | `0x00029d80` | `FUN_00029d80` | 0 | 332 | 2 | yes | 10 | 0 |
| 9 | `0x24` | `0x00029f60` | `FUN_00029f60` | 0 | 442 | 2 | yes | 10 | 0 |
| 10 | `0x28` | `0x00027ec0` | `FUN_00027ec0` | 0 | 46 | 4 | no | 0 | 0 |
| 11 | `0x2c` | `0x00027e20` | `FUN_00027e20` | 0 | 65 | 4 | no | 1 | 0 |
| 12 | `0x30` | `0x00027e70` | `FUN_00027e70` | 0 | 70 | 4 | no | 1 | 0 |
| 13 | `0x34` | `0x00029c00` | `FUN_00029c00` | 375 | 375 | 5 | yes | 15 | 2 |
| 14 | `0x38` | `0x00028020` | `FUN_00028020` | 429 | 429 | 2 | no | 10 | 1 |
| 15 | `0x3c` | `0x000287a0` | `FUN_000287a0` | 0 | 34 | 1 | yes | 2 | 0 |
| 16 | `0x40` | `0x000297e0` | `FUN_000297e0` | 0 | 26 | 1 | yes | 1 | 0 |
| 17 | `0x44` | `0x00027ef0` | `FUN_00027ef0` | 0 | 33 | 3 | no | 2 | 0 |
| 18 | `0x48` | `0x00027c90` | `FUN_00027c90` | 0 | 10 | 0 | no | 0 | 0 |
| 19 | `0x4c` | `0x00027f80` | `FUN_00027f80` | 0 | 34 | 1 | no | 2 | 0 |
| 20 | `0x50` | `0x0002a180` | `FUN_0002a180` | 33 | 33 | 1 | no | 1 | 0 |

| | count | |
|---|---:|---|
| slots | 21 | the vtable at `0x4d0ec8` |
| reach the name -> file reader | 8 | `FUN_000287d0`, so these take a filename |
| five-argument bodies | 2 | the query's arity (`ret 0x14`) |
| no-argument bodies | 1 | `ret` / `ret 0` |
| reached by a direct `E8` call | 3 | 18 are dispatched only through the vtable |
| bodies the map has no row for | 15 | the `cc cc` pad bounds those |
<!-- /generated:tweak-cache -->

**The three methods a read uses.** Slot 4 is the per-file query 2.5y read: `FConfigCacheIni_GetString(section, key, buffer,
size, filename)`, `ret 0x14`. Slot 3 is the one the loader calls: `FUN_00027f20`, `ret 0x10`, `(section, key, out,
filename)` -- its body pushes `[ebp+0x14]` (the filename), a 0x1000-character local buffer, `[ebp+0xc]` and
`[ebp+8]` into slot 4 (`0x27f64`) and assigns the answer into the `FString` at `[ebp+0x10]`. Slot 5 is the same
read into a 2 KB block from the static scratch allocator and returns the pointer (`ret 0xc`), and slot 18 is a
ten-byte `ret` body. Eight of the 21 slots reach the reader and so can open a file; the other thirteen work on a
record they were handed. Only three slots have a direct `E8` caller -- slot 4's is the `cache.ini` reader at
`0x14b574` from 2.5aa, slot 13 has two and slot 14 one -- and the other eighteen are dispatched solely through the
vtable, which is why an address census could not find the loader.

**`UObject::LoadConfig` is `FUN_0006a260`.** The body is 5,479 bytes (`0x6a260`-`0x6ba89`), takes seven arguments
plus `this` (`ret 0x1c`), and reads one key through slot 3 at `0x6b622` as `(section, key, &value, filename)`. The
filename, when the caller supplies none (arg3 == 0), is `[obj->Class + 0x4b4]` looked up in the name table at
`0x6be0d8` -- the class record field 2.5z read, whose store is `mov [esi+0x4b4],ecx` in `0x3af60` -- except for a
named, non-default object, which takes its outer's name instead. The section is built in the same block: the
object's own name (`[obj+0x20]`) and, unless the per-object flag is set, `.` plus the class's name. The fork's two
extra arms are in the same body: "Iterating LoadConfig() to all child classes" walks the class tree (`+0x28`
chains, reloading a found class's object through `0x357d0`), and "propagating call to LoadConfig() upwards"
recurses to the `Super` -- with the object unchanged, so the section and the filename are recomputed from the same
one class at every level and only the property list that is loaded changes.

    python3 tools/tweak-cache-slots.py --xbe $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe -o inventory
    python3 tools/tweak-cache-slots.py --report
    python3 tools/tweak-cache-slots.py --write-doc docs/systems/TUNING.md
    python3 tools/tweak-cache-slots.py --check     # artifact and this block, no dump, writes nothing

## Every entry into `UObject::LoadConfig` (measured 2026-11-29)

2.5ab reported that *"the five `E8` sites into the body all pass zero"*. Scanned over the whole code
section the body has **fourteen** entries: five are its own recursion and nine are callers outside it.
Four of the nine do pass something in the filename slot, so the count and the reading it supported both
need correcting.

The body fixes the three arguments that matter. **arg1** is `bCreateIfMissing` (tested at `0x6a2ea`).
**arg2** is the class whose config is loaded (`[esp+0x220]` at `0x6a314`; the prologue defaults it from
`[obj+0x24]`, and the value is what the section name is built from). **arg3** is the filename
(`[esp+0x224]` at `0x6aad1`): when it is zero the body falls back to the class record's `ConfigName`
(`[class+0x4b4]`), and whichever value it settles on is pushed to the cache's slot-3 read at `0x6b622`.
A `dword` scan of the image finds `0x6a260` in **no table at all**, so there is no vtable, thunk-pool or
dispatch entry: the `E8` sites are the whole population.

**What it settles for the corpus.** The recursion is the only mechanism that could name a different file
per ancestor, and all five of its sites pass arg3 = 0 -- so a `Super` level cannot change the file. The
four entries that do name a file name the *same* object's file: `0x6c0e7` is the saving body reloading
the name it composed at `0x6bb4a`, `0x6c57c` is `UObject::ClearConfig` passing the `.ini` name it
composed at `0x6c331` (see the clear path below), and `0x6d449`/`0x1bf8ab` pass `0x4c85ac`, the zero-dword
constant the class record's `ConfigName` itself falls back to. **The 1,323 inherited keys that only an
ancestor's file carries stay unreachable through this loader**, so the port's inheritance rule is the
port's behavior -- and the 670 inherited keys that would tune a decoded default are the observable
difference if a build with another loader ever appears.

**The reload entry, read at last.** `0x6c57c` cost this census a row: the walk read six pushes and
stopped, because the argument run crosses a `sete` (`0x6c565`) the decoder did not know. With that
form decoded the site carries seven arguments like every other entry, arg3 is `lea [esp+0x144]` --
the stack buffer the body filled with the class record's `ConfigName` plus `.ini` -- and the count
below is 14 of 14 sites at the body's arity instead of 13.

<!-- generated:loadconfig-entries -->
| kind | site | owner | args | filename (arg3) |
|---|---|---|---:|---|
| entry | `0x00016a72` | `Core_UnObjBas+0x4452` | 7 | none (reg:ebx) |
| entry | `0x0003975a` | `Core_UnClass+0x23a` | 7 | none (reg:ebp) |
| entry | `0x0003abd7` | `Core_UnClass+0x3d7` | 7 | none (zero) |
| recursion | `0x0006a383` | `Core_UnObj+0xb5` | 7 | none (zero) |
| recursion | `0x0006a53f` | `Core_UnObj+0x271` | 7 | none (zero) |
| recursion | `0x0006a6a1` | `Core_UnObj+0x3d3` | 7 | none (zero) |
| recursion | `0x0006a831` | `Core_UnObj+0x563` | 7 | none (zero) |
| recursion | `0x0006a97d` | `Core_UnObj+0x6af` | 7 | none (zero) |
| entry | `0x0006c0e7` | `Core_UnClass+0x647` | 7 | data (reg:edx) |
| entry | `0x0006c57c` | `UObject_ClearConfig+0x47c` | 7 | stack (reg:eax) |
| entry | `0x0006ce42` | `Core_UnObj+0x5a2` | 7 | none (zero) |
| entry | `0x0006d449` | `Core_UnClass+0x519` | 7 | empty (reg:eax) |
| entry | `0x0014e45f` | `Core_UnClass+0x37f` | 7 | none (reg:ebx) |
| entry | `0x001bf8ab` | `FUN_001bf7b0+0xfb` | 7 | empty (reg:ecx) |

| | count | |
|---|---:|---|
| entries into the body | 14 | `E8` sites, the body's own recursion included |
| outside the body | 9 | callers that start a load |
| the body's own recursion | 5 | every one passes arg3 = 0 |
| sites decoding seven arguments | 14 | the body's arity (`ret 0x1c`) |
| filename slot zero | 10 | the class record's `ConfigName` decides |
| filename slot empty-string pointer | 2 | `0x4c85ac`, the constant the record falls back to |
| filename slot a data pointer | 1 | a `.rdata` string |
| filename slot a caller buffer | 1 | `[esp+..]` / `[ebp+..]` or a `lea` |
| dword references to the body | 0 | no vtable, thunk pool or dispatch table names it |
<!-- /generated:loadconfig-entries -->

    python3 tools/loadconfig-entries.py --xbe $(SG1_DUMP)/default.xbe -o inventory
    python3 tools/loadconfig-entries.py --report
    python3 tools/loadconfig-entries.py --write-doc docs/systems/TUNING.md
    python3 tools/loadconfig-entries.py --check     # artifact and this block, no dump, writes nothing

## The clear path (measured 2026-11-29)

`UObject::ClearConfig(UClass*, const TCHAR* PropName)` is `FUN_0006c100`: 1,282 bytes, two stack
arguments, five `E8` entries, and no dword anywhere in the image holding its address. Two entries are
the script natives -- `native(537) ClearConfig` (`execClearConfig`, `0x4bac0`) and the static native
`0` (`0x4bbc0`, the binder's `execStaticClearConfig`) -- and three are one `UnClass.cpp` body
(`0x6cf30`, 1,513 bytes) that clears a class's default object under
`Defaults.Num()==GetPropertiesSize()`.

**What the body does.** It composes the section `Name.Class` (the object's own name unless the
per-object flag is set) and the `.ini` name from the class record's `ConfigName`, prints both in its
own debug line (`"Clearing configuration for %s from %s"`, `0x4df038`), and then: with no property
name it calls cache slot 8 (`FUN_00029d80`) on the whole section; with one it asks slot 7
(`FUN_000299a0`) for the section's lines, finds the line the property names, hands it to `0x76e90`,
and calls slot 14 (`FConfigCacheIni_Flush`) once with the `.ini` name. Slot 14 is **not** a buffer fill: it
walks the cache's 0x30-byte file records, compares each record's name with the argument
(`__wcsicmp`) and with a second candidate built from the record name split at its `.`, and calls
`0x282c0` for each match -- a per-file eviction of the parsed record, which is what makes the
`LoadConfig` that follows re-read the file.

**Why it matters for the corpus.** The reload is the fourth entry that names a file and it names the
*same* one: a clear edits the object's own `.ini` and re-reads it, so the clear path is one more
mechanism that cannot reach an ancestor's file.

<!-- generated:clearconfig-entries -->
| kind | site | owner | args | what the site clears |
|---|---|---|---:|---|
| native | `0x0004bb6f` | `execClearConfig+0xaf` | 2 | 2-push; annotated: native 537 `ClearConfig`: class = [ebp+0x24], name = the FFrame's optional string (reg:eax, reg:ecx) |
| native | `0x0004bca8` | `Core_UnClass+0xe8` | 2 | 2-push; annotated: the static native (0) behind the binder name `execStaticClearConfig`; ecx is reloaded with the class's defaults object at 0x4bca2, after the pushes (reg:ecx, reg:edi) |
| defaults | `0x0006d18d` | `Core_UnClass+0x25d` | 2 | 2-push; annotated: UnClass.cpp defaults arm: this = [ebp+0x4e8], guarded by `Defaults.Num()==GetPropertiesSize()` (reg:ebp, reg:edi) |
| defaults | `0x0006d3a9` | `Core_UnClass+0x479` | 2 | 2-push; annotated: UnClass.cpp defaults arm, second copy in the same body (reg:ebp, reg:edi) |
| defaults | `0x0006d4e7` | `Core_UnClass+0x5b7` | 2 | 2-push, arguments inherited from the call before it; annotated: UnClass.cpp arm through 0x357d0, the object lookup the debug arms use; its two arguments are the ones the preceding call was given (reg:ebp, reg:ecx) |

| | count | |
|---|---:|---|
| entries into the body | 5 | `E8` sites, no table holds the address |
| the two script natives | 2 | native 537 `ClearConfig` and the static native (0) |
| the `UnClass.cpp` defaults arms | 3 | one body clears a class's default object |
| sites decoding both arguments | 5 | the body's arity (two stack arguments) |
| dword references to the body | 0 | no vtable, thunk pool or dispatch table names it |
<!-- /generated:clearconfig-entries -->

The script side is live: `inventory/uscript_calls.csv` carries four `ClearConfig` call sites -- two
in `Engine/MaplistManager.uc` (`initializemaplistrecords`, `removerecord`) and two in
`Engine/StreamPlaylistManager.uc` (`removeplaylistat`, `renameplaylist`) -- each on a record or a
playlist entry that carries ini-shaped state.

    python3 tools/loadconfig-entries.py --xbe $(SG1_DUMP)/default.xbe -o inventory --clear
    python3 tools/loadconfig-entries.py --write-doc docs/systems/TUNING.md --write-clear-doc
    python3 tools/loadconfig-entries.py --check     # both artifacts and both blocks, no dump

## What one mission load asks for (measured 2026-11-29)

The static half now closes from every entry, so the question left is which files a *level* asks for.
`tools/xemu/bp-fstrings.py` arms the slot-3 read at `0x6b622` and decodes its four arguments as strings; one
boot (map-list index 11, 140 s to the front end, ten d-pad presses, select, a 380 s window, 407 stops) gives the
census below. The stub reports `ESP` past the return address, so the arguments start at `[esp]` and not at
`[esp+4]` -- the first attempt read the key where the section belongs, which reads as a loader that never passes
a section at all.

<!-- generated:tweak-runtime -->
| | count | |
|---|---:|---|
| `(section, file)` pairs | 33 | one row per pair the loader asked for |
| distinct sections | 32 | the object name and class the loader composed |
| distinct files | 7 | the class `ConfigName`s a level opened |
| keys read | 388 | every key the log holds, deduplicated per pair |
| pairs whose file is the class's own | 29 | `ConfigName` composed, as the static census says |
| pairs whose file is a different one | 3 | the falsifier the static half cannot see |
| pairs with no class record | 1 | resolve no `ConfigName`, so nothing to compare |
| runs | 1 | index-11 |

| section | file | verdict | keys |
|---|---|---|---:|
| `GUI.GUIComponent` | `Tweak_Misc_ChapterList` | differ | 3 |
| `GUI.GUIComponent` | `System` | agree | 3 |
| `StargateGame.SGLoadingPageBase` | `System` | agree | 5 |
| `StargateGame.SGServerLoading` | `User` | agree | 5 |
| `Gameplay.Sunlight` | `System` | agree | 5 |
| `StargateContent.ShotgunPickup` | `Tweak_Weapons_Shotgun` | agree | 8 |
| `StargateGame.CTFBase` | `System` | agree | 5 |
| `StargateGame.RedFlagBase` | `System` | agree | 5 |
| `StargateGame.BlueFlagBase` | `System` | agree | 5 |
| `StargateContent.ZatGunPickup` | `Tweak_Weapons_ZatGun` | agree | 8 |
| `StargateContent.HealthPickup` | `System` | agree | 7 |
| `StargateContent.ShieldPickup` | `System` | agree | 7 |
| `StargateGame.CTFFlag` | `System` | unknown | 5 |
| `StargateGame.RedFlag` | `System` | agree | 5 |
| `StargateGame.BlueFlag` | `System` | agree | 5 |
| `StargateContent.ZATGUN` | `Tweak_Weapons_ZatGun` | agree | 54 |
| `StargateGame.CTFMessage` | `System` | agree | 5 |
| `StargateContent.ZatGunAmmo` | `Tweak_Weapons_ZatGun` | agree | 20 |
| `StargateContent.ZatMeleeAmmo` | `Tweak_Weapons_ZatGun` | agree | 20 |
| `StargateContent.AttachmentZatGun` | `System` | agree | 9 |
| `StargateContent.ZatPulse` | `Tweak_Weapons_ZatGun` | agree | 32 |
| `sharpeffects.SE_ZatExplosion` | `System` | agree | 5 |
| `sharpeffects.SE_ZatRayEmitter` | `System` | agree | 5 |
| `StargateContent.SGDamageZAT` | `System` | agree | 5 |
| `StargateContent.SHOTGUN` | `Tweak_Weapons_Shotgun` | agree | 54 |
| `sharpeffects.SE_ShotgunMuzzleEmitter` | `System` | agree | 5 |
| `StargateContent.ShotgunAmmo` | `Tweak_Weapons_Shotgun` | agree | 20 |
| `StargateContent.ShotgunMeleeAmmo` | `Tweak_Weapons_Shotgun` | agree | 20 |
| `StargateContent.ShotgunAttachment` | `System` | agree | 9 |
| `Stargateeffects.Pot_2_Smash` | `System` | agree | 5 |
| `Engine.PlayerProfile` | `\Profiles\DefaultProfile\DefaultProfile.sgp` | differ | 12 |
| `Engine.HUD` | `Tweak_Misc_StargateHUD` | differ | 22 |
| `StargateGame.StargateTeamHUD` | `Tweak_Misc_StargateHUD` | agree | 5 |
<!-- /generated:tweak-runtime -->

**The loader's own file wins wherever a class has a record name**, and the exceptions name the arms the static
census could only describe. `Engine.PlayerProfile` reads
`\Profiles\DefaultProfile\DefaultProfile.sgp`: a name that is not `Tweak_` is used as written, so the reader's
third arm is live at run time. `System` and `User` are the profile arm and are the files most of a level's
classes read -- their tweak-file sections stay dead exactly as the corpus says. `Engine.HUD` is the one `Tweak_`
name that disagrees with its class's record.

    python3 tools/xemu/bp-fstrings.py --port 12361 --break 0x6b622 --window 380 --stops 500 --stack-base 0 \
        --out "$WORK/tune-rt/index-11/loadconfig.csv"
    python3 tools/tweak-runtime.py --from-csv "$WORK/tune-rt/index-11/loadconfig.csv" -o inventory
    python3 tools/tweak-runtime.py --write-doc docs/systems/TUNING.md
    python3 tools/tweak-runtime.py --check        # artifact, doc block and the join, no boot, writes nothing

## Artifacts

| artifact | rows | what a row is |
|---|---:|---|
| `inventory/tweak_sections.csv` | one per section occurrence | file, line, section, resolution, key split, duplicate conflicts, the class's config file and flag |
| `inventory/tweak_keys.csv` | one per (class, key, index) | the declaration it reaches, its `config` flag, and how it relates to the decoded default |
| `inventory/tweak_summary.csv` | one row per metric | the totals the block above renders |
| `inventory/tweak_loader.csv` | one per section occurrence | the name its class declares (or its record carries), the reader's arm, the file that name composes to, and whether the section sits in it |
| `inventory/class_config_names.csv` | one per class with a readable closing group | the declared `config(...)` name beside the record's `ConfigName` field and whether they agree |
| `inventory/tweak_inherit.csv` | one per (class, ancestor) pair carrying inherited keys | both files the pair names, where the ancestor's section actually sits, and the keys it decides |
| `inventory/loadconfig_entries.csv` | one per entry into `UObject::LoadConfig` | the site, its decoded arguments, and what its filename slot holds |
| `inventory/clearconfig_entries.csv` | one per entry into `UObject::ClearConfig` | the site, its two decoded arguments, and whether it is a native or a defaults arm |
| `inventory/config_class_refs.csv` | one per applied `class'X'` value | file, section, key, the literal, the class it names, and the property that declares the type it must be |
| `inventory/config_class_refs_summary.csv` | one row per metric | the census totals, including the values the four rules removed |
| `inventory/config_value_readers.csv` | one per (key, body) | the shipped script body that spawns or reads the key, and which of the three it does |

`--check` reconciles the three with each other and with the block — the section rows' key lines against the key
rows' occurrences, every verdict against its declared set, the summary against what the rows recompute — so a
half-regenerated or hand-edited artifact fails the gate without a dump.
