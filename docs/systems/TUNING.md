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

A section is read for an object of *that* class, so it has to name one. Six of the 337 occurrences name a class
the 2,319-class table does not carry under the prefix they use:

* **four name no class at all** — `StargateGame.JaffaKreeHealthRegen`, `StargateContent.SGC_Elevator`,
  `StargateMP.SL_ShieldGenerator` and `StargateMP.SystemLordGame` (`StargateMP` is not one of the 18 shipped
  packages, so both of its sections are foreign);
* **two name a class that exists under another package** — `StargateContent.StargatePawn` is a
  `StargateGame` class and `StargateGame.StargateWeaponPickup` a `StargateContent` one, so the path a class is
  looked up by does not match the class.

Both are the same failure: the section's *path* is its key, so a wrong prefix is a dead section even when the
class is right there in the tree. The other 331 resolve. Five sections are headers with no key line at all
(`Stargatecontent.BotScarab`, `Stargategame.StargateVehicleSound` and three more), so the corpus also carries
empty stubs.

## Which keys the loader can apply

UE2 copies a key into a property only when the class chain declares that property `config` — `CPF_Config`,
`0x4000`, in `inventory/class_properties.csv` — so the corpus splits three ways:

* **2,439 keys name a `CPF_Config` property on the class's chain.** These are the ones with a mechanism.
* **21 name a property that exists but is not `config`.** Declared, never loaded: the key is inert no matter
  what it says.
* **65 name no property at all on the chain** — 34 distinct names, headed by `weaponleadlag` on 28 weapon
  classes. No shipped class declares it, so all 28 are inert; a tuning sheet that had the field name wrong
  would be indistinguishable from one whose property was cut.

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
field of its own (`tools/class-record-open-tail.py` reads the closing group), which is the next instrument for
that gap.

Taken together, the placement result is the corpus's own evidence about the loader: if sections were only read
from the class's own config file, 29 sections and every key on them would be dead, and the inheritance surface
would be unreachable by construction. The corpus is laid out as if sections are looked up *corpus-wide* — the
same reading the port's inheritance claim implies.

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

## What would settle the loader question

Two reads, both named rather than guessed:

1. **The section lookup.** `0x00287d0` composes the `Tweak_` path and `0x0028a13` takes the file-manager's
   negative branch (`docs/systems/CHECKPOINTS.md`); the section test itself — whether the loader resolves a
   section by the object's class path against one file or against the whole corpus — is inside that routine's
   reader, and it decides the 29 misplaced sections and the 1,938 inherited keys at once.
2. **The `ConfigName` a class record carries**, for the 15 classes whose declaration has no `config(...)` but
   whose record sets `0x4:Config`. `tools/class-record-open-tail.py` already parses that closing group.

## Artifacts

| artifact | rows | what a row is |
|---|---:|---|
| `inventory/tweak_sections.csv` | one per section occurrence | file, line, section, resolution, key split, duplicate conflicts, the class's config file and flag |
| `inventory/tweak_keys.csv` | one per (class, key, index) | the declaration it reaches, its `config` flag, and how it relates to the decoded default |
| `inventory/tweak_summary.csv` | one row per metric | the totals the block above renders |

`--check` reconciles the three with each other and with the block — the section rows' key lines against the key
rows' occurrences, every verdict against its declared set, the summary against what the rows recompute — so a
half-regenerated or hand-edited artifact fails the gate without a dump.
