# Class defaults: read from the packages, emitted back as `defaultproperties`

The roster link `map → spawner → squad script → roster` ends in a class default, and the compile loop (3.6)
needs defaults as an input. Two halves were needed: a reader that locates the block and names its properties,
and a renderer that turns each value back into the UnrealScript a compiler consumes.

    python3 tools/class-defaults.py DUMP/System --class SGOrder           # reader: names, types, values
    python3 tools/defaults-emit.py  DUMP/System --sweep -o inventory      # renderer: coverage artifact
    python3 tools/defaults-emit.py  DUMP/System --emit $WORK/defaults     # one .uc snippet per class
    python3 tools/defaults-emit.py  DUMP/System --merge $WORK/source-tree # or into the extracted tree
    python3 tools/defaults-emit.py  DUMP/System --verify                  # against the shipped text blocks

Values are game content. Neither tool prints a value unless asked (`--show`, `--walk`), `--emit`/`--merge` write
under `$WORK`, and what this repository carries is the count of what rendered: `inventory/class_defaults_emit.csv`.

## Reading: three defects, all fixed

| defect | symptom | fix |
|---|---|---|
| `Str` (type 13) read as a name index | `Description` decoded as the *name* `BeginState` | read it as an FString: `size` bytes of text |
| block required to end exactly at the export end | 73 of 306 `StargateGame` classes had "no block" | allow a bounded trailer (≤ 64 bytes) after the terminator |
| super chain followed within the package only | inherited properties invisible, so correct blocks looked undeclared (18 of 306 "fully declared") | follow `inventory/classes.csv`'s super map, which is cross-package |

Two more came out of rendering the values, and both were invisible while only names were read:

* **The FString's length prefix counts the terminating NUL**, and the NUL itself is only stored when the declared
  size has room for it. Decoding from the length byte made `Description` print as `\x0cEmpty Order` — the value
  was right, one byte too early. `tools/prop-stream.py` now has one `read_fstring` for it, which the T3D path uses
  too.
* **An imported object reference was rendered with its two names swapped.** The import entry stores
  `ClassPackage`, `Class` and `ObjectName`; `resolve_ref` printed the class package where the class belongs, so a
  texture came out as `icon_mission'Engine'`. It resolved, so it looked decoded. Now
  `Texture'Engine.icon_mission'` — the form the game's own T3D writer emits and the shipped source uses.

## Coverage, all 18 packages

`inventory/class_defaults_coverage.csv` has the per-package rows (`make defaults-coverage`; `--coverage` in
`tools/class-defaults.py` reproduces the committed file byte for byte, which it did not have a generator for
before this change):

| | classes | blocks found | every property declared |
|---|---:|---:|---:|
| `StargateContent` | 567 | 521 | **457** |
| `Engine` | 367 | 267 | 194 |
| `StargateGame` | 306 | 242 | 195 |
| `GamePlay` | 262 | 236 | 182 |
| `Sharpeffects` | 158 | 156 | **156** |
| `GUI` | 148 | 142 | 132 |
| `StargateVehicles` | 142 | 136 | 124 |
| `StargateMenus` | 98 | 94 | 66 |
| `UWindow` | 78 | 33 | 12 |
| others (9 packages) | 193 | 158 | 145 |
| **total** | **2,319** | **1,986** | **1,664 (71.8%)** |

### The scan window was the biggest single defect

The locator used to search the first **512 bytes** of an export for the block. A class export carries its record
(script tables, super, package dependencies) *before* its defaults, and the record of every base class is longer
than that, so the classes with the most defaults were exactly the ones reported as having none:
`Actor` (record 2,451 bytes), `Pawn` (3,992), `PlayerController` (13,665), `GameInfo` (5,682), `Weapon` (2,580).
Scanning the whole payload recovers **114 classes**, takes blocks found from 2,084 to **2,209**, fully-declared
blocks from 1,552 to **1,666**, and classes with no block from 235 down to **110** — and the recovered set is the
inheritance spine of the whole tree, which is why the emitted property count jumps from 13,307 to 15,491. (Those are
the values of that change; the current ones are 1,664 and 15,521, because two blocks were later withheld for
contradicting their own property record — see "The locator scores names first and tag types second" — and the last
three of those properties were recovered by the own-first tie-break in the closing section.)

Since that measurement the chooser has taken the record's closing group as a rule (`docs/NATIVE_VM.md`, *The chooser
takes the group's end*), and the witness floor (`docs/NATIVE_VM.md`, *The witness floor the chooser computed is in
force*) withdrew 16 starts that left bytes behind. **The totals below are rendered from the two committed artifacts**
-- `python3 tools/class-defaults.py --write-doc` rewrites the block and `--check` (in `make ci`) fails when the page and
the files disagree, so a count here cannot drift from the run that produced it:

<!-- generated:defaults-totals -->
**1,664 of the 2,319 classes are fully declared (71.8%), 655 are not, and 333 of those have no block at all**
-- `inventory/class_defaults_per_class.csv` and `inventory/class_defaults_misses.csv`, rendered by
`python3 tools/class-defaults.py --write-doc`
<!-- /generated:defaults-totals -->

The reason table's counts are gated the same way: `--check` reads the rows and compares each against
`class_defaults_misses.csv`. Its last column is prose and stays hand-written.

Where it still fails:

* `UWindow` (12 of 78) and `Fire` (0 of 7) are the worst. `UWindow`'s classes are engine-heavy GUI types whose
  declared properties mostly come from `GUI`/`Core` parents; `Fire`'s are fractals with almost no declared
  properties, so "every property declared" is the wrong test there — they may well be correct blocks scored
  harshly.
* **336 classes have no usable block, and the trailer bound is not why.** `make defaults-misses`
  (`tools/class-defaults.py --misses`, `inventory/class_defaults_misses.csv`, `--check-misses` in `make ci`) classifies
  every one of the 655 classes that are not fully declared, against the committed per-class artifact:

  | reason | classes | what it means |
  |---|---:|---|
  | `empty-block` | 331 | the payload parses a valid **empty** block, and no offset anywhere yields a parse holding two of the class's properties -- *The 334 payloads with no start name the record's own references* above measures what they hold instead |
  | `single-declared` | 317 | the payload's tail is a one-property block whose name the class declares, and no parse holds two declared names -- the floor-of-one measurement below |
  | `type-contradiction` | 5 | a block was chosen whose names are declared, but at least one tag's type the declared kind cannot carry (below) |
  | `incomplete` | 0 | a block was chosen, but it holds names the class does not declare -- the tie below |
  | `single-property` | 1 | only one-property blocks parse |
  | `trailer-over-64` | 1 | one class is rejected by the 64-byte bound |
  | `no-block-parses` | 0 | every class parses *something* |

  `single-declared` is new and it is a *reason*, not a located block: the `property` column names the tag a
  floor of one would have promoted the class on, and the tag is usually the payload's own tail rather than its
  block. This count moved 285 -> 313 when `--misses` was routed through the chooser's own guarded candidate set, and
  313 -> 317 when the chooser's end witness read every committed parse of both reference halves instead of the
  outermost import-half ones (three classes whose writer's group an overlapping spurious parse had covered, and
  `Engine.PlaylistParserBase`, whose group carries the export half); each of the four is a one-tag block on the
  record's own group end. The older sections below quote 334 and 313/314 as the numbers of their own runs:
  the one-tag block that begins where a record's closing group ends, and that `class_defaults_per_class.csv` had
  already published a `block_start` for, was invisible to the unguarded re-derivation there, so 25 rows were
  reported as `type-contradiction` and 4 as `incomplete` on a parse *inside* the group. The twelve container
  panels (`RightLockingMenuPanel`, `ChapterSelectionPanel`, `GUIListBox`, ...) are of this shape: each block is
  exactly one tag, naming a child object its own class owns. Nine of the 317 name `VoiceSets` — the nine packs that set the `array<VoiceSet>` — and
  `tools/voice-sets.py` reads that same array independently, so *those* rows are a real one-property block. `ActionString` is the tag for **53** of them, which
  is a menu-table tail shared across classes, and `VoicePack` itself would be "fully declared" on `LifeSpan` out of
  a 108-byte payload that holds no `defaultproperties` at all. The `empty-block` and `type-contradiction`
  rows that also end in a declared one-tag parse keep their reasons: an empty block parses at offset 0, so those
  payloads do hold a block-shaped structure the single tag does not explain, and a contradicting block is a
  different finding.

  That reading is superseded. Asking the stronger question, *does any parse hold a property this class declares*,
  answers 0 or 1 for every class with no block (281 at 0 and 53 at 1 among the 334 `empty-block` rows of that run), so
  no block being truncated and raising the bound recovers nothing: the `< 2` and `<= 64` guards are innocent. What
  the 334 did hold is measured above -- not a tag stream, but the record's own references -- and whether a record accounts for
  each payload whole (153 are inside the 100-byte window where it can, 181 are not) is what stays open.
* **Dropping the two-property floor was measured, and it is why the guard is two.** A floor of one promotes **320**
  classes to "fully declared" (1,664 → **1,984** of 2,319), and every one of those verdicts rests on a single tag.
  That tag is not evidence that a block was found: **1,477 of the 1,664** classes whose block is *already* located
  carry the same shape — a one-tag parse of a declared property ending exactly on the payload's last byte
  (**1,778 of 2,319** payloads do), because the last tag of any real block, read from its own start, is that. The
  promotions are also wrong where the payload is known: `ActionString` is the single tag for **53** of the 320,
  `VoicePack` would be "fully declared" on `LifeSpan` out of a 108-byte payload, and for **19** classes the promoted
  tag *replaces* a two-property candidate that names **two** declared names, because the score's declared fraction
  (1/1 against 2/3) outranks the count. A false block is worse than a miss — it would emit wrong defaults where the
  compiler would otherwise leave the class alone — so the floor stays at two and `single-declared` names the residue.
  Reproduce with `python3 tools/class-defaults.py --packages DUMP/System --floor 1 -o $WORK/floor1`, which
  reports 1,984 fully declared against the committed 1,664.
* 430 classes are ambiguous — ties between blocks with equally declared names (`UWindow` alone is 45 of them),
  broken by preferring the longer block and then the smaller trailer, which is a rule of thumb, not a proof.

## Emitting: 15,518 of 15,521 properties render, plus 1,313 subobjects

`inventory/class_defaults_emit.csv`, per package, over the **fully-declared blocks only**:

| package | classes | blocks | properties | rendered | | subobjects |
|---|---:|---:|---:|---:|---:|---:|
| `StargateContent` | 567 | 457 | 5,009 | 5,009 | 100.0% | 350 |
| `Engine` | 367 | 195 | 1,822 | 1,822 | 100.0% | 9 |
| `StargateGame` | 306 | 195 | 1,753 | 1,753 | 100.0% | 89 |
| `GamePlay` | 262 | 182 | 1,656 | 1,656 | 100.0% | 0 |
| `StargateVehicles` | 142 | 124 | 1,559 | 1,559 | 100.0% | 41 |
| `GUI` | 148 | 132 | 1,152 | 1,151 | 99.9% | 46 |
| `Sharpeffects` | 158 | 156 | 1,101 | 1,101 | 100.0% | 467 |
| `UDebugMenu` | 38 | 31 | 384 | 384 | 100.0% | 0 |
| `Stargateeffects` | 77 | 69 | 367 | 367 | 100.0% | 172 |
| others (9 packages) | 254 | 123 | 718 | 716 | 99.7% | 139 |
| **total** | **2,319** | **1,664** | **15,521** | **15,518** | **99.98%** | **1,313** |

That table is the state of this measurement; the current artifacts read **15,838 of 15,838** properties (100.00%)
and **17,269 of 17,269** subobject properties over 1,697 references — the 180 whole-payload one-tag blocks and
eight nested `RangeVector` arrays now rendered as well (`docs/COMPILE.md`, U57) — because the own-first tie-break
in the closing section recovers three residue values and one inline object.

`blocks` is the fully-declared count, because only those render. The renderer settles **1,898** blocks in all:
the 1,664 above plus **234** whose parse does not account for itself, whose **491** properties are withheld;
**311** further classes are counted as no block at all, because their chosen parse names none of the class's
declared properties -- the same floor `tools/class-defaults.py` publishes as 1,983 blocks.

What renders, and what each rendering was checked against:

| type | count | rendered as |
|---|---:|---|
| `Float` / `Int` / `Bool` | 7,627 (3,778 / 1,322 / 2,527) | `1.0`, `-1`, `True` |
| `Name` / `Str` / `String` | 3,548 (1,785 / 1,763) | bare when the text is identifier-shaped, quoted when it holds a space or punctuation |
| `Object` / `Class` | 1,670 | `Class'Name'` inside the package, `Class'Package.Name'` across one |
| `Struct(Vector/Rotator/Color/Plane)` | 919 | `(X=..,Y=..,Z=..)`, `(Pitch=..,Yaw=..,Roll=..)`, `(R=..,G=..,B=..,A=..)` |
| `Byte` | 1,052 | an enum element name where the enum can be resolved (771 of them), the number otherwise |
| `Array` | 485 properties, 1,518 elements | one line per element: `DiallingSounds(0)=Sound'Engine.DHD1'`, and inline inside a struct: `Points=((InVal=0.0,OutVal=1.0),…)` |
| other structs | 219 properties | a nested tagged block: `(MeshName=..,FaceTextureName=..,MeshSectionIndex=5)` |

Arrays and the remaining structs are decoded from **UELib's own defaults deserialiser**
(`tools/uelib/src/Core/Classes/UDefaultProperty.cs`, pinned in `tools/versions.lock`) instead of from the bytes,
which is the difference between a guess and a reader: an array is a **compact-index count followed by that many
untagged elements**, their width coming from the *inner* type the property record names (`array<Sound>` — and
`inventory/class_properties.csv` already carries that name), and a struct that is not one of the four atomic
layouts is a **nested tagged block**, `Field=value` pairs terminated by `None`.

**An array of structs is one nested tagged block *per element*, and that is what the last two sessions got wrong.**
The reader treated the whole value region as a single tagged struct, so `array<FaceInformation>` could only decode
when the count was 1: each element ends at its own `None`, and requiring the *region* to end there made every
multi-element array a refusal. Elements are now decoded one at a time — `render_tagged_struct(…, exact=False)` returns
the offset after the element's terminator — and the array loop still has to land exactly on the tag's declared size,
so a wrong element type is a **refusal** and not a short element. The same change closes `InterpCurve`, whose
`Points` member is an array of tagged structs:

    WheelLongFrictionFunc=(Points=((InVal=0.0,OutVal=0.0),(InVal=100.0,OutVal=1.0),(InVal=200.0,OutVal=0.7)))
    Face(0)=(MeshName=sg1_anim.Tokra_Generic,FaceTextureName=TokraTex.Generic_Tokra_Face_01_S,MeshSectionIndex=2)

**An array inside a struct is written inline and positionally** — `Points=((InVal=..),(InVal=..))` — because
`UDefaultProperty` renders arrays that way under its `WithinStruct` flag; only the top level of a
`defaultproperties` block gets `Name(i)=` lines. That also meant the nested form needed the *array* path to return a
formatted string rather than its top-level `(index, text)` pairs, which is what had been printing a Python list.

**A nested array has no metadata here, so its element type comes from the tag stream.** `inventory/class_properties.csv`
covers *class-owned* properties only, so `InterpCurve.Points` names no inner type anywhere in this repository. The
elements of a struct array are tagged, i.e. self-describing, so the attempt is still a read — the tiling test is what
turns a wrong guess into a refusal — and the field names it produces (`InVal`, `OutVal`) are consistent across all
twelve instances.

Every array decode has to tile its own value region exactly — count and element widths must land on the tag's
declared size — so a wrong inner type is a **refusal**, not a short element. That is what turns a guess into 485
decoded and 1 refused, and it is also what caught the defects below.

What is left over, all counted per block in the CSV: **0 arrays**, **0 structs** and **3** properties carrying a
value this reader does not render — 0.02% of the class-level block contents, down from 0.26% three changes ago. All
three are the same property, `__OnXControllerEvent__Delegate`, in `GUI.MenuItemOverlay`, `StargateMenus.ExtrasPage`
and `StargateMenus.CreditsPage`; the array has rendered since, and the section below measures what its last field is.
A delegate's default is not written by the tag grammar, so the type-agreement check below deliberately leaves
`UDelegateProperty` unconstrained and these three stay counted rather than explained away.

### The struct array renders, and the last three values are one delegate property

`Engine.TextToSpeechAlias.Aliases` was the last array that did not tile: `array<SpeechReplacement>`, 511 bytes,
16 elements. The elements were never the problem — each one is a nested tag stream of its own (`MatchWords`,
`ReplaceWord`, terminated by `None`) and the per-element walk that fixed `FaceInformation` decodes all 16, ending
exactly on the region's last byte. What refused was `MatchWords`: an array *inside* a struct, whose inner type is in
no file here (`inventory/class_properties.csv` covers class-owned properties only), so the element walk started it as
a tagged struct and its first field refused. `tools/defaults-emit.py` now falls back — only after that refusal, so no
block that rendered before this change can move — to a count followed by that many FStrings, and accepts it only when
the elements land exactly on the value's last byte. All 16 close:

    Aliases(0)=(MatchWords=(gg),ReplaceWord="good game")
    Aliases(1)=(MatchWords=(rofl,rotfl,rotflmao),ReplaceWord="rolls on floor laughing!")

Rendered goes **15,517 -> 15,518 of 15,521 (99.98%)**, array elements **1,502 -> 1,518**, and the only package that
moves is `Engine` (1,821 -> 1,822); `make defaults-emit` reproduces every other row of the artifact byte for byte.

**The last three values are one property.** `tools/defaults-residue.py` (`make defaults-residue`,
`inventory/defaults_residue.csv`, whose `--check` is a synthetic self-test) reports the *shape* of every value the
renderer refuses: the tag's type byte and size class, the type `class_properties.csv` declares, the width of the
value's first compact index, whether the value tiles as indices, the `count x width` layouts that divide an array,
and how many tagged struct elements fit. All three rows are `__OnXControllerEvent__Delegate`, declared
`delegate<OnXControllerEvent>`, and it is the **first property of its block** in each class:

| class | tag type | size | block | what follows the tag |
|---|---|---:|---|---|
| `GUI.MenuItemOverlay` | `0x50`: type 0 `Invalid`, size class 5 | 110 B | 269 B, 20 properties | 19 properties — 2 object refs, 4 structs, 10 floats, 2 bools, a `String` |
| `StargateMenus.ExtrasPage` | `0xbf`: type 15 `FixedArray`, index flag | 12 B | 27 B, 2 properties | `TitleString` |
| `StargateMenus.CreditsPage` | `0xbf`: type 15 `FixedArray`, index flag | 12 B | 28 B, 2 properties | `TitleString` |

Two things are measured rather than assumed: the blocks continue cleanly *after* these tags and end on the payload's
last byte (a zero trailer in all three), so the extents belong to the format and are not a locator overshoot; and the
tag map this reader uses (UELib's, 0-15) has **no delegate type**, so the value is not written by the tag grammar at
all — which is what `UDelegateProperty`'s exemption in the type check below already assumed. **All three rows turned
out to be locator offsets, and no value is left** (2026-11-16). Read from every offset inside the first tag, the block
that opens on a property the class *itself* declares is **ten bytes later** on both menu pages — `TempLB`, the one
property each of them declares, bound to a `GUILabel` template, then the inherited `TitleString` — and **108 bytes
later** on `GUI.MenuItemOverlay`, where it opens on `img_Overlay` (`docs/UNKNOWNS.md` U18, *the two menu pages' block
starts ten bytes later*). The chooser's own-first tie-break ships that reading and moves four rows in the whole
corpus. So the residue was a block start inside the record, not a value width, and `tools/defaults-residue.py` is a
corpus census now: it re-renders every value of every clean block and refuses **0 of 15,521**.

### The locator scores names first and tag types second

A name score cannot tell a class's block from a parse that starts inside the record in front of it. `KConeLimit`'s
chosen candidate held all four declared names and typed `CollisionHeight` (a `Float` property) as a 16-byte `Float`
and `PhysicsVolume` (an `Object`) as a `Float` — pairings a real tag stream never produces. `tools/class-defaults.py`
now counts, per candidate, how many tags carry a type the class's own property record forbids (`TYPE_AGREEMENT`), and
`choose()` sorts on that **after** the declared-name fraction:

    score = (declared fraction, bad == 0, property count, -trailer)

The map is measured rather than assumed. A `Class<X>` property serialises as an **object reference** in this build —
734 tags in otherwise-clean blocks carry type `Object` for a `UClassProperty` — so `UClassProperty` accepts
`{Class, Object}`; taking the tag type to be `Class` alone demoted **419** clean blocks and cost 3,800 properties.
`UDelegateProperty` and `UPointerProperty` stay unconstrained: the engine writes a delegate's default rather than the
tag grammar, and a pointer carries no value in the block.

Measured on the dump: the residue goes **11 → 4** values, clean blocks **1,666 → 1,664** (two classes are withheld
rather than emitting a block that contradicts their own record: `StargateMenus.SelectPawnPanel`,
`StargateMenus.SelectTeamPanel`), properties **15,530 → 15,521** (the nine impossible tags are gone) and rendered
**15,517 (99.97%)** — the six classes named in the previous note are down to one array and three delegate tags (the array has
rendered since: the section below measures it).

**Ranking type agreement *first* promotes nothing, and the figure this paragraph used to quote is not that rule.**
Putting `bad == 0` at the head of the tuple leaves the corpus exactly where the shipped ordering does:
`tools/class-defaults-promoted.py` (`make class-defaults-promoted`, `inventory/class_defaults_promoted.csv`) runs
both orderings over the same candidate list and gets **1,664 clean blocks and 15,521 properties under either, 0
promoted of 2,319 classes** — and its control is the shipped locator's own two figures to the unit (1,664 and
15,521 from `inventory/class_defaults_per_class.csv`), so the agreement is the measurement's and not a
re-implementation's.

The reason is the ordering's shape, not this dump: a clean class is one whose every tag names a declared property and
contradicts none, i.e. a declared fraction of **1.0** with `bad == 0`, and `choose()` already sorts `bad == 0` ahead
of the count, so the same candidate wins under both orders. The reorder does move **four** starts, and each is a
shift inside one desynchronised stream rather than a shorter block: `GamePlay.SP_Timer` 132 -> 133,
`IpDrv.MasterServerClient` 87 -> 88 and `IpDrv.ClientBeaconReceiver` 102 -> 105 each drop the safe parse's first tag
(`bBlockPlayers`, `Class`, `bAlwaysTick`) and read the next byte as a tag name — `System`, `Lighting`, `Init`, names
of *packages* and of a function, never of properties — while `Engine.ArmorPickup` moves 159 bytes to
`Range`/`Core` at 227 of a 235-byte payload. On all four the safe parse names no declared property either, which is
why the class is withheld at all: the rule moves from one junk alignment to another, one byte over.

**Why `bad == 0` cannot mean "agrees": `contradictions()` counts only the tags whose name the class declares.** A
parse that names *only* undeclared names — a package, a function, a state — has nothing to contradict, so it scores
`bad == 0` and the type test calls that the agreement. On the four rows above the candidate the type rule prefers
opens on a name that is not a property at all -- a package (`System`, `Lighting`) or a function (`Init`).

An earlier note in this page quoted **535 promoted classes, 2,201 of 2,319, 16,764 properties, 272 unrendered
values** for this variant. No ordering of `(fraction, bad, count, own, trailer)` produces that, and the weaker
predicate that might — `bad == 0` with at least one declared name and no fraction requirement — selects
**1,665 classes and 15,523 properties**, one class more than the shipped rule rather than 537; the figure is
withdrawn here rather than carried.

**The withheld starts are one-tag blocks, and the type map refuses five tags out of 330.**
`tools/class-defaults-contradictions.py` (`make class-defaults-contradictions`,
`inventory/class_defaults_contradictions.csv`) reads the block at every start the locator publishes and withholds the
verdict on — **319 of the 655 withheld classes** (the other 336 have no start at all) — and joins each tag's name to
the class's declared kind through `class_properties.csv`, counting the tags `TYPE_AGREEMENT` refuses:

* **330 tags, 319 of them naming a declared property, over 313 starts that hold exactly one tag** and six that hold
  two or more. The population is therefore what the two-property floor withholds (`single-declared`), not a set of
  blocks refused on their types: there is no block here for a type correction to recover.
* **Five tags are refused, and they are five different (kind, type) pairs, one tag each**: `UBoolProperty` read as
  `Byte` (`SP_Timer.bBlockPlayers`), as `Class` (`ClientBeaconReceiver.bAlwaysTick`) and as `Invalid`
  (`ArmorPickup.bDirectional`), `UClassProperty` read as `Vector` (`MasterServerClient.Class`) and
  `UFloatProperty` read as `String` (`MultiplayerMapFileList.WinLeft`). A pair the map had wrong would cluster --
  that is how `UClassProperty`/`Object` was found, 734 tags in otherwise-clean blocks. Five singletons do not: each
  of these five blocks is a read of something that is not a tag stream, which is the conclusion the section above
  reaches from the other side (the four starts the type-first order moves are shifts inside one parse as well).

## Subobjects: 1,317 `Begin Object` blocks

An `editinline` property or array element does not point at a class or a texture: it points at an **export whose
outer is the class being described** — a subobject the compiler expects to be declared inside the same
`defaultproperties`, before the assignment that names it:

    Begin Object Class=SpriteEmitter Name=SpriteEmitter0
        ... that subobject's own defaults, 12 to 40 properties ...
    End Object
    Emitters(0)=SpriteEmitter'SpriteEmitter0'

The emitter renders those blocks recursively, using the same locator on the subobject's own export: **1,697
subobjects carrying 17,269 properties, all 17,269 rendered** (after the one-tag, nested-struct and index fixes in
`docs/COMPILE.md`), so a class's defaults are 15,838 + 17,269 = **33,107 rendered properties** in total. Subobjects gained the most from the array fix (15,010 → 15,802, before the
type check withheld a few blocks): a particle system's own defaults are full of struct arrays. Without the declaration a reference names an object the compiler has never
seen; that is why they are part of this pass and not a cosmetic extra.

**A correction.** The previous PR reported these 270 arrays as "`editinline` arrays whose elements are serialised
inline object *instances*, a stream this reader does not parse". That was wrong twice: `editinline` is a *flag in
the property's type string* (`array<export editinline ParticleEmitter>` — two flags, and stripping one left
`editinline ParticleEmitter` as a "type"), and the elements are ordinary compact object references. Nothing about
the byte format was missing; a string-stripping bug was reported as a format gap. The count is in this table, and
the earlier claim should not be quoted.

## What the 545 withheld classes are, measured

`tools/defaults-emit.py --explain` reports the residue without printing values. Three outcomes per class:

| outcome | classes | payload median | p90 | under 256 bytes |
|---|---:|---:|---:|---:|
| block accounts for itself (emitted) | 1,664 | 159 B | 570 B | 1,245 |
| candidate that does not account for itself (withheld) | 545 | 112 B | 279 B | 476 |
| no candidate at all | 110 | 103 B | 270 B | 98 |

Of the 545, **228 have exactly one unaccounted name and 317 have two or more**; there are 1,016 unaccounted name
slots in total, and **30 of them have no unaccounted name at all — their block contradicts its own property
record instead** (see the type-agreement section). The unaccounted names are dominated by **package names** —
`Core` 251, `System` 189, `Engine` 73, `Lighting` 69 — followed by names that are struct *fields* elsewhere in the
tree (`Range` 31, `Subject` 25, `LightColor` 18, `Movement` 14, `GenericType` 13, `Type` 11). Package names cannot be property names, which is the useful part:
a candidate that parses a package name as a property is reading a record, not a tag stream. The plausible reading
is that these payloads hold a small table (the bytes between the names are hash-like 4-byte values that repeat
across classes: `b31d40ff`, `2c08ad6c`, `5911e68c`) and that the class sets no defaults at all — but the same
signature could also be a struct block belonging to a component table, so it is **not** settled.

**The record's tail has an owner now (2026-11-12).** `UClass::Serialize` (`0x0003a800`) is read in
`docs/NATIVE_VM.md`: after `UStruct`'s fields it writes a `TArray` of 12-byte records at `+0x4d0` and two
`TArray<dword>`s at `+0x4dc` and (version > `0x62`) `+0x4f4`, and only then the defaults, which a vtable slot reads
into a buffer sized from the class's own `GetPropertiesSize()`. So the "small table (the bytes between the names are
hash-like 4-byte values that repeat across classes: `b31d40ff`, `2c08ad6c`, `5911e68c`)" above is the record's own
arrays, not a component table belonging to the defaults: a scan that starts inside one reads an array element as a
name index and the next byte as a tag type, which is exactly what "a candidate that parses a package name as a
property" looks like. Each class's record length is still not measured, so this does not relocate the 545 by itself --
but it fixes the direction: the block is the last thing in the payload and ends on the payload's last byte
(`inventory/class_records.csv`'s `last_byte` is `00` for all 2,319 class exports), so it is read **backwards** from
that terminator, not forwards from a candidate start.


Three explanations have been tested and rejected, which is why the residue stays labelled rather than explained:

* **the 64-byte trailer bound** — relaxing it to 4,096 bytes recovers **2** classes and 4 properties;
* **missing property metadata** — `inventory/class_properties.csv` covers **all 11,493** class-owned property
  exports in the dump (0 missing), so an unaccounted name is not a property we failed to inventory;
* **payload size** — clean payloads are also small (median 159 bytes, minimum 100), so a small payload is not a
  class without defaults.

What would settle it: the reader of that table in the XBE (the same route `docs/NATIVE_PROPERTIES.md` took for the
tag format), or a class whose defaults are known from the shipped text. The shipped text cannot help — it retains a
`defaultproperties` block for only two classes, and neither agrees with its package (below).

## Where a class payload stops being a record

`--misses` calls a class `empty-block` when the payload parses a valid *empty* block somewhere and no offset anywhere
carries two of the class's declared properties — a reason and not a measurement: the payload may be a record and
nothing else, or a record followed by a stream the locator failed to read. The first clause holds for *every* class
payload (each ends in `00`, so an empty parse at the last byte is free — see below), which leaves the second as the
real content of the reason. `tools/class-record.py` splits the two with two indices that come out of the package's own
export table, so neither rests on a guessed field order:

* **`Super` is the record's first field, as a compact index.** Each export row carries its own `super`, and the value
  the payload opens with must be that number (`-n` = import `n`, positive = export). It agrees on **2,319 of 2,319**
  class exports — one counterexample would sink the claim, and there is none.
* **`ScriptText` follows it**, as one compact index pointing at the `TextBuffer` export outered to that class. The cook
  strips the field chain (`Children` is 0) but keeps the script text, so the buffer is exactly one export away: found
  at **+2 for 1,451** classes and **+3 for 868** — immediately after `Super` (one or two bytes) and the zero `Children`
  byte — for **2,319 of 2,319**.

The record's *end* is measured, not derived. Where the locator found a block, that block's start **is** the record's
length. The length tracks the class's size — the correlation with the number of `Function` exports the class owns is
**0.80** over 2,189 blocks (none: **92-byte** median; 1–5: **123**; 6–20: **288**; 21–60: **670**; more than sixty:
**3,410**), and with its `Property` exports **0.67** over the same blocks. That is a correlation and not an identity:
nothing here decodes the record's body, so it says the record grows with the class and not that a field per function
sits in it.

| measure | value |
|---|---|
| class exports | 2,319 |
| a block located (`located`) | 2,209 |
| record lengths (blocks starting at byte ≥ 4) | 2,189: 8 .. 13,665 bytes, median 96, p90 401 |
| modal record | 92 bytes, 357 blocks (431 distinct lengths) |
| records at or below 100 bytes | 1,254 of 2,189 (57%) |
| candidates starting inside the prefix | 20 (5 at byte 0, 15 at byte 1) |

Those 20 are not record lengths — a candidate that starts at byte 0 or 1 begins inside `Super`/`Children`, so it is
reading the record's own prefix as a tag stream, which is the `empty-block`-at-offset-0 shape the section above names.
Keeping them apart is what makes the rest of the distribution a record length.

The payload's shape then follows from its length: `located` (a block was found), `record-only` (no block, and the
payload is short enough that a record alone accounts for every byte) and `long-no-block` (no block, and bytes after
the record are unexplained). Joining the shapes against `inventory/class_defaults_misses.csv`'s reasons moves nothing
but the bucket it explains:

| reason | shape | classes |
|---|---|---:|
| `empty-block` | `record-only` | **50** |
| `empty-block` | `long-no-block` | **59** |
| `single-property` | `long-no-block` | 1 |
| `incomplete` | `located` | 252 |
| `single-declared` | `located` | 263 |
| `type-contradiction` | `located` | 30 |

**The 50 `record-only` payloads are 81–100 bytes** — inside the record-length distribution, and inside the range where
1,254 located classes *do* have a block after their record. For these fifty no candidate accounts for the bytes after
the record, so "this class sets no defaults" is a reading of the payload rather than a parse failure. Their four-byte
tails are the record's own and dominated by `83 03 00 00` (28 of 50), `89 06 00 00` (4) and `03 03 00 00` (3).
**The 59 `long-no-block` payloads are 101–1,396 bytes (median 125)**: a record accounts for the front of each and the
remainder is still a locator miss. That is the residue, and it is 59 of the 109 `empty-block` rows rather than all of
them.

The shortest way to close it would be to read each payload's last byte as the terminator of a zero-tag stream, which
would put the record at `payload-1` bytes on all 109 (80–1,395, median 102; the 50 `record-only` 80–99, median 94,
the 59 `long-no-block` 100–1,395, median 121). **Measured over the whole corpus, that is not available.** Every one
of the 2,319 class payloads ends in `00`, and a one-byte empty tag stream — a name index of 0 — parses at `payload-1`
on 2,319 of 2,319, *including the 2,209 whose record end a located block already fixes at a much earlier byte*. A
predicate that holds on every payload in the population cannot locate an end: it is the trailing zero, not a record
boundary. `inventory/class_records.csv`
therefore carries `last_byte` and `empty_at_end` beside `block_start` and `shape`, so the control sits on every row
where the true end is known, and a later session can read the saturation instead of re-deriving the guess.

What would settle the 59: a start rule that does not require the tags to reach the payload's last byte, or the runtime
reader of the trailing table (`docs/NATIVE_PROPERTIES.md`'s route for the tag format). What would falsify the 50: a
class among them whose payload decodes as a record shorter than its length, which would put unexplained bytes behind a
short record — nothing here decodes the record's body, so that check is open.

### The start rule is measured, and it says the residue holds no multi-tag block

`tools/class-record.py` now also anchors a block **on its tags alone**: a start is an offset past the record prefix
where a tag's name index resolves to a property the class or an ancestor declares, and a clean parse runs from there
with no invented name. Nothing in the test reads the payload's last byte, which is what the residue asked for. A real
block's every suffix parses too, so the candidate with the most properties is its front.

The rule is scored against the 2,209 located block starts rather than trusted: it anchors **2,030 of the 2,319**
payloads and reproduces **1,658 of the 2,209** located starts (75.1%). The miss is not a parse failure: the four
sampled (`Core.Time`, `Engine.Material`, `Engine.SavedMove`, `AmbientCreatures.AmbientCreature`) have a located start
whose tags decode to `Core`, `System`, `<` and `Lighting` — package and operator names, not properties — so those
starts are a shape the tag rule does not confirm, and the 75.1% is agreement with the locator and not a correctness
bound. Either way the rule cannot replace the end boundary, and the doc keeps the locator.

**Both numbers moved when the ancestor walk was repaired.** A class's declared names are its own properties plus every
ancestor's, and that walk is keyed on `(package, class)` while `inventory/classes.csv` spells one package two ways:
`package_of_super` says `Gameplay` where the file (and the row's own `package` column) says `GamePlay`, 70 rows deep.
Each of those steps landed on a key nothing holds, so a chain crossing into `GamePlay.u` stopped one link early and a
`StargateGame.BotBase` descendant never saw `Controller`'s or `Actor`'s properties. Folding the spelling (`tools/
class-record.py`, `fold_super_pkg`) adds **371 anchor starts over 67 payloads** — `StargateContent`'s bots under
`BotBase` most of all (`ReetouBot` 28 -> 38, `JaffaBotHeavy` 9 -> 11), plus two payloads that had none at all
(`ACTION_SquadMoveToPlayer`, `AlarmLight`) — and takes the rule's agreement from 1,628 to 1,658. The same cut chain in
the call table is measured in `docs/BYTECODE.md`.

Applied to the residue it is decisive in the other direction:

| shape | no anchor | one tagged property | two or more tags |
|---|---:|---:|---:|
| `long-no-block` (60; 59 of them `empty-block`) | **26** | **34** (14 end on the payload's last byte, 20 with a 30–478-byte trailer) | **0** |
| `record-only` (50) | **45** | **5** (3 trailer ≤64) | **0** |

**Not one of the 60 `long-no-block` payloads holds a block of two or more tags.** A rule that ignores the payload's
end therefore finds nothing the locator could have missed there: the payload's tail is either a single named tag or
no tag of the class at all. The 14 whose single tag ends exactly on the last byte are the same shape the
`single-declared` reason already carries (263 classes), where one tag cannot be told from a table tail; the 20 with a
trailer hold a tag followed by 30–478 bytes that no tag stream explains; the 26 name no declared property anywhere in
the payload, so their tail is record body by elimination — the payload shape, not the locator, is what is left.

`inventory/class_records.csv` gains `anchor_starts`, `anchor_start`, `anchor_props` and `anchor_trailer` on all 2,319
rows, `--report` prints the four counts above, and `--check` covers the rule on a hand-built two-tag payload (a class
that declares nothing claims no start).

### The located start opens with a property tag on 1,692 of the 2,209 payloads

The same declared-name table reads the locator's own `block_start` as a tag, which every "located" count in this page
rests on: **1,692 of the 2,209 located starts carry the name of a property the class declares, and 517 carry something
else** — a package (`System` 121, `Core` 89, `Engine` 41), a state (`Lighting` 38), a struct (`Range` 29), a class
(`Gameplay` 15) or a function (`GetMeshName` 5). A tagged property's name is a property, so those 517 starts are not
property blocks; they are the payload's own footer read as one. `Engine.Material` is the sample: its 118-byte payload's
"block" is the last nine bytes, parsing as `System` + `DefaultMaterial`, and the four neighbouring offsets parse to the
same end with `Core`, `Engine`, `Object` and `?` instead — a block whose every byte is in question.

The split against the reasons is exact and is the finding: **all 263 `single-declared` rows and all 252 `incomplete`
rows are among the 517** (the rest: 2 of the 30 `type-contradiction`, and the three classes this page calls fully
declared are no longer in it — the ancestor fold above made their first tag a declared name). So
those two reasons do not mean "a block the renderer could not match" — their input is a parse of record bytes, and the
`--verify` gaps this page records for them are the renderer being right about a block that is not there.

`inventory/class_records.csv` gains `block_first_name` and `block_first_declared` beside `anchor_*`, `--report` prints
the 1,692 / 517 split, the six names behind it and the per-reason breakdown, and `--check` covers the read with a
declared name, a non-property name and an offset past the payload.

### The 334 payloads with no start name the record's own references

`empty-block` says only what the locator did *not* find, so `tools/class-defaults-nostream.py`
(`make class-defaults-nostream`, `inventory/class_defaults_nostream.csv`) reads the same payloads as tag streams at
every offset and asks what the names it yields are:

| measure | value |
|---|---:|
| classes / payload bytes | 334 / 61,873 |
| valid parses / tags read | 10,686 / 12,928 |
| the most declared names any single parse holds: **0** | **281** |
| the same, **1** | **53** |
| payload at or below the record window (100 B) | 153 (181 longer) |

A property block is *all* declared property names by construction, so its share would sit near 100%; the best parse of
each payload instead names the package's own references. Over 778 names, against each package's name table:

| kind | the payloads | the name table |
|---|---:|---:|
| a property of some class | 129 (16.6%) | 36.5% |
| a class | 116 (14.9%) | 8.1% |
| a function | 114 (14.7%) | 18.1% |
| a package | 91 (11.7%) | **0.1%** |
| a state | 1 | 1.0% |
| none of those | 327 (42.0%) | 36.2% |

**Package names at 155 times their base rate, classes at 1.8 times, declared properties at half** is the record
showing through: a class record carries references to the imports it extends, the classes it names and the functions it
declares, which is what a reader standing inside it decodes as tags. The samples say the same: `UWindow.UWindowWindow`
opens on `Core;Engine;System`, `Engine.CheatManager` yields six function names (`Timer`, `AltFire`, `PostBeginPlay`),
`StargateGame.BotRep` on `Min;Engine;Tweak_Misc_BotEnemy`.

Both directions are controlled, because a scan that finds a block only where the answer is already known proves
nothing: the same sweep finds the published start among the two-declared parses on **42 of 42** of the classes whose
block is fully declared, and resolves **284 of 285** `single-declared` classes at exactly one declared name. The 285th,
`Engine.JumpDest`, has a two-declared parse elsewhere in its payload -- the one-tag label records the start the locator
published, not a property of the whole payload. So the 281 zeros are the payload's shape, not the reader's blindness.

The 53 that hold one declared name hold it as a record byte that happens to decode to one, not a block: `HerdAnimal`'s
sits at **offset 5 of 1,365** with 1,353 bytes after it, and only 5 of the 53 leave the payload's last byte to a
one-tag parse -- the shape `single_declared_block()` already refuses on type. **What this settles** is which rule
withholds these classes: the two-property floor withholds the 285 one-tag ones, and these 334 have no start for a
floor, a map correction or a type map to promote -- what is left for them is the record's end, and the tag grammar
cannot fix it (the earlier section's saturation: every payload ends in `00`, so a one-byte empty parse is free
everywhere). **What it does not settle** is whether a record accounts for each payload whole; 153 are inside the
window where one can, and the other 181 still have bytes no parse explains -- now measured below, where the record's closing group ends on the payload's terminator and no defaults buffer follows it.

## The bytes in front of a block start, measured

`tools/class-tail.py` reads the four fields `UClass::Serialize` writes *before* the defaults (`docs/NATIVE_VM.md`)
from the other side: for every candidate start it records what sits at `start-1`, `start-12`, `start-4`, and whether
the bytes before it repeat at a fixed stride. The control is the 1,664 starts whose block accounts for itself; the
residue is the 540 candidates that do not (`inventory/class_tails.csv`, `--report`).

| measure | control (1,664) | residue (540) |
|---|---:|---:|
| the last four bytes are a plausible 32-bit `TArray` count | **1** | 47 |
| the twelve bytes before the start are all zero | **0** | 4 |
| the byte before the start is `00` | **1,328** (79.8%) | 47 (top byte `04`, 59) |
| the four bytes before the start repeat at a stride of 4..24 | **1** | 69 (stride 9: 41) |
| the tail arrays decode backwards with compact counts | 636 | 105 |
| a clean bytecode walk ends exactly on the start | 5 (longest 26 B) | 11 (longest 35 B) |
| the payload carries the script epilogue `04 0b 47` | 0 | 0 |

Three readings, and the first two are negatives about the route the previous note proposed:

* **The field in front of a block start is not a 32-bit count, and not three empty fields.** A `TArray<dword>` count
  read as a little-endian dword at `start-4` is plausible on **one** of 1,664 known-good starts, and twelve zero
  bytes (two empty counts plus an empty `FName` number) occur on none of them. Whatever the record's tail is, it does
  not end in the shape "read a count, skip its elements" that a backward walk needs to take its first step.
* **Compact counts do not rescue it.** Reading each count as a one-byte index -- which 79.8% of the control's
  starts invite, since `00` in front of a start is exactly what an empty array looks like -- walks back cleanly on
  only **636 of 1,664** control starts, and where it lands is scattered (offsets 50, 62, 52, 63, 384 in the top
  five), not at a record boundary. The order in `UClass::Serialize`'s table is a property of the *object*, and the
  stream does not agree with it byte for byte: the fields are there, their encodings are not the ones a walk from
  the block end can assume.
* **The residue's starts sit inside fixed-size runs, and walking those runs back relocates nothing.** 69 of the 540
  residue starts are preceded by a repeating 4-byte unit (stride 9 in 41 of them) against 1 of 1,664 control starts,
  which is the measured form of "the candidate began inside a table rather than at its end". But re-parsing at every
  offset the run reaches -- keeping only a parse that ends on the payload's last byte, invents no name and names at
  least one declared property -- finds a better start for **one** residue class, and finds one for one control class
  too, so the rule has no discriminating power.

* **Nor is the tail bytecode, and that closes the forward route the same way.** Walking every window that ends on a
  known-good start with the image's own operand table (`tools/uscript-dis.py`, opcodes `0x48..0x5f` and the
  walker's bad-token case refused) finds a clean run ending exactly on the start for **5 of 1,664** control payloads,
  longest 26 bytes -- the length a two-token false positive would give -- and the script epilogue `04 0b 47` occurs in
  **none** of them. That is what `docs/BYTECODE.md` predicts from the other side: a class export carries its script
  *text* reference, and the bytecode lives in each `Function` export, so the class record's tail is neither a tag
  stream nor a script.

So the 545 withheld blocks are not relocated by reading the payload backwards, and the residue's periodicity says why:
their payloads are a record whose tail is a table of fixed-size entries, and a tag-stream reader cannot find the seam
from the block end because there is no tag stream there to end at. Both encodings a stream-side guess could offer --
counts and elements, or a token walk -- are now measured and refused on the control, so what is left is the record's
own field widths: `UStruct::Serialize`'s body (`0x000392b0`) is where the prefix's encodings come from, and every
candidate for the tail's 9-byte unit is a guess until that body is read.

### The tail's widths are named, and the list is still short of the record

Three writers give the record's field widths (`docs/NATIVE_VM.md`, *The record's field widths are compact*): a
`TArray` count is an `FCompactIndex` in a cooked package (`FUN_000637e0`), the 12-byte-record array streams one
object reference plus two dwords per record (`FUN_0003d900`), and the two "dword" arrays are `TArray<FName>` whose
elements go through the archive's name method (`TArray_FName_Serialize`). **The stride-9 unit this page measured in the
residue is one of those streamed records** -- a one-byte reference and two dwords, the first repeating -- so the
"fixed-size table the candidate started inside" reading is not needed to explain it.

`tools/class-record-fields.py` walks the list with those widths from the prefix's end on all 2,209 located classes:
**0** ends on the block start, **1,038** run off the payload, and the walk explains a median **47** bytes of a
91-byte middle, leaving **42** before the block. So the widths are settled and the field *set* is not; the 545
stay withheld for the same reason as before, with one fewer unknown in the record.

### The middle is a record array and a mixed tail, and neither closes the 545

`tools/class-record-middle.py` reads the window between the measured prefix's end and the block start on all 2,204
located classes and labels it, so "what is in front of a block start" has a census rather than another candidate
field list (`inventory/class_record_middle.csv`; depth in `docs/NATIVE_VM.md`, *The stride-9 array is in the
middle*):

| measure | value |
|---|---|
| a stride-9 run of >=3 identical units in the middle | **536 of 2,204** (24.3%), median 5 units, max 269 (2,421 bytes) |
| the same search on the block itself (control) | **13** (0.6%) |
| leftover after the documented walk: `mixed` | 1,037 of 1,166, median 42 bytes, commonest size 20 on 190 classes |
| ... `dwords` / `records` / `compact` / `zero` | 44 / 27 / 7 / 4 |
| ... `overshoot` (the walk ends past the block) | 47 |
| the fit sweep in the documented order | 80 land (3.6%); control at +8: 46 (2.1%) |
| the fit sweep with the five dwords after the arrays | 618 (28.0%); control 74 (3.4%), but 360 of the 618 are classes with an 88-byte middle |

Two consequences for the 545 withheld blocks. The record's tail holds the 9-byte record array on a quarter of the
classes, and it can be found by its *period*, so an instrument that reads that array no longer needs the count
field. And no field added in front of the block can close the walk, because the leftover's commonest size -- 20
bytes -- is the five-dword group's own width. What remains is the window's grammar per class, not one more field of
`UClass::Serialize`.

### The array's head is not in front of its run

`tools/class-record-run.py` reads the window in front of that run rather than around the block
(`inventory/class_record_run.csv`, depth in `docs/NATIVE_VM.md`, *The run has no head*):
a compact count equal to the run's unit count ends within six bytes in front of it on **16 of 536** (3.0%), while
the same test at every other byte position of the same middles answers **9,675 of 268,834** (3.6%) -- expected 19,
observed 16, so the run's head is at chance. A raw 4-byte count is in front of it on **none**, and a count equal to
the whole array's element count at any 9-byte lattice point up to 40 units back lands on 184 classes (34.3%) where a
41-point sweep over a 3.6% background should land on about 78%: below chance, not above. Because the writer stores
each record's reference as a compact index of **1 to 5 bytes**, the array's earlier elements need not be 9 bytes
wide, so a variable-stride walk back -- not another field in front of the block -- is what a head search needs next.

What sits either side of the run is measured too: **131** bytes in front of it (`mixed` on 499 of 536) and **58**
behind it (modes 5, 4 and 49). The repeating dword is one small index-shaped byte in a zero dword on **431 of 536**
(import-shaped on 227, positive on 204), so the period is a value repeating at a 9-byte stride rather than a
pointer.

### The elements continue past the run, and the count is not at the end of them

`tools/class-record-walkback.py` walks the class record's 9-byte run backwards at the widths its writer uses -- one
compact reference of 1-5 bytes plus two dwords per element, an element taken only where its reference names an
object the package has. Two numbers come out, and they point in opposite directions:

* **the body is real.** 242 of the 536 classes with a run walk at least one element back and 24 walk eight or more
  (eleven on `AmbientCreatures.HerdAnimal`), against 52 and 0 for the same walk aimed one byte off the boundary. So
  the run is a stretch *inside* a variable-stride body, not the body's front.
* **the count is still not there.** A compact count equal to the elements walked plus the run's units, ending
  exactly at the boundary the walk reached, exists on **1 of 536** classes -- against **3 of 536** for the null.
  The array whose elements these are therefore does not carry its count at the end of them, which is why five
  searches from the block's side, the payload's side and now the elements' side have all refused.

The 545 withheld blocks are untouched by this: the walk says where the record's element grammar continues, not where
the defaults start. The caller that was this page's next instrument is measured and it is `UClass::Serialize`
(`0x3a8a6`, handed `+0x4d0`); the array the middle does carry is anchored instead on the closing group -- two
records, ending exactly on the group's start on 1,185 of 2,139 classes, with its count in the stream in front of it
(`docs/NATIVE_VM.md`, *The middle's tail is a two-record array, and the count is in front of it*).

### What the record writes in front of the block, now that the prefix is measured

`tools/class-prefix.py` decodes the record's opening with `UStruct::Serialize`'s own field order and scores it against
the package's export table on all 2,319 class payloads (`inventory/class_prefixes.csv`): a compact index at offset 0
equals the export's `super` **2,319 / 2,319**, the field after it is a single `00` byte on **2,319 / 2,319** (a null
object reference — an `FName` there could not be `NAME_None`, which the reader asserts), and the third field names the
class's own `TextBuffer` export on **2,319 / 2,319**. The reference is **1 or 2 bytes, never 4**, and the prefix ends
between offset 3 and 6. So the record's front is three references, and the fields the body writes between them —
`FriendlyName`, the source line, the text position — are not in the cooked stream at all.

The `UClass` tail's field list is not in the record either, with a control: scanning every offset for five dwords, a
count plus 12-byte records, a config `FName` and two count-plus-4-byte arrays lands exactly on the block start for
**191 of 2,209** located classes and **184 of 2,209** when the same walk is aimed eight bytes short — a coincidence
rate, spread over 124 distinct offsets. The middle between the prefix and the block is 91 bytes at the median (p90
394, max 13,660), and 15 located starts fall *inside* the prefix (offset 1), which are the locator's own false
positives rather than a record shape.


### The array's head is at +42 and the bytes after it are one field, not a walk

`tools/class-record-array.py` reads the record's `+0x4d0` array where its writer puts it. `UClass::Serialize`
(`0x0003a800`) is the array writer's only caller -- a direct-call census finds one `E8` site for `0x0003d900` in
the whole image, `0x3a8a6` -- and `FUN_0003d900` writes the member in place, count first (`FUN_000637e0` on `Num`,
a compact index whenever either archive flag is set), so there is no allocating caller and the count is the
array's own first field. With the prefix, `UState`'s 22 bytes and the five dwords in front of it, the head is at
`prefix_end + 42` on all 2,204 located classes: the array parses there on **549** (24.9%), against **36** of those
549 when the dword group is moved after it and **0** when the walk is aimed one byte late. That is the documented
field order confirming itself from the bytes.

What it does not do is reach the block start: **3** of the 549 land exactly, and the rest stop short by a
distribution whose mode is exactly **20** bytes -- the five-dword group's width -- on 190 classes (22 on 59, 21 on
31). A missing name array would leave 2-3 bytes and a wrong array start would leave 42, so the 20 bytes are the
next field after the tail, and they are what stands between the record's field list and the 545 withheld
`defaultproperties` blocks. The stride-9 run the three preceding notes measured sits inside this array's element
span on only 98 of 536 classes; on `AmbientCreatures.HerdAnimal` the array is 22 one-byte-referenced records
ending at offset 246, and the run it was read from starts at 952.
The 20 bytes that paragraph leaves are the array's own end, not a field (below).

**The 20 bytes are not a field, and the writer's body is why (2026-11-12).** `UClass::Serialize` between the second
name array's call (`0x3a904`) and the defaults branch (`0x3a90c`) is four bytes of stack cleanup and the branch
itself: the `0x63` version gate at `0x3a8f6` is the last one in the function and it guards only the `+0x4f4` array,
so nothing is written behind it. The fields the writer does write there -- a name array, the 8-byte config `FName`,
a name array -- close the gap on **0 of 549** classes; measured from the array's *bare* tail the gap is 27 bytes on
188 of them (the 20 above is that gap minus the 7 bytes the two-name-array walk had already consumed), 29 on 61 and
28 on 30, and on 13 classes the walk runs *past* the defaults start. So the residue is the array's own end -- its
element span -- and not a field after it.


Numbers: `docs/NATIVE_VM.md`, *The array's count is its own first field, and its writer has one caller*;
`inventory/class_record_array.csv`.
## The shipped text is not an oracle for defaults
### The bytes after the array are a pair list, and on five packages it is the same bytes

The gap between the located array's tail and a class's defaults start is 27 bytes at the median, and the last 6 to 9 of
them are a **pair list**: `tools/class-record-tail.py` reads 291 closing records and 225 of them as a compact count (3 on
219, 2 on 6) plus that many `(compact, compact)` pairs, ending exactly on the block start on 219 with a control of **0 of
225** when the same grammar starts one to three bytes later (`inventory/class_record_tail.csv`).

**And the archive's name slot writes one field, not two, which closes that reading from the other side.** `0x38bf0`
(vtable `0x4d40d0`+0x1c) converts an `FName` to a single index through its proxied name table and writes it as **one**
compact field (`tools/archive-slots.py`), so an element is 1-5 bytes and a name index is unsigned -- bit 7 of a leading
byte is the sign. A seven-byte tail holding three names would need three two-byte indices, and its bytes instead read
as a count of three plus three `(small value, negative reference)` pairs, which is what `class_record_tail.csv`
records. The pair list is therefore not the two `TArray<FName>`s under either width, and the field list in front of it
is still open.

The second value of the middle pair is negative on **219 of 225** and only four distinct values occur across the corpus,
one per package (-6 on 149 classes, -3 on 52, -4 on 12, -7 on 6). An `FName` number is an unsigned duplicate counter, so
the signed term is a reference, and the pair list is not the two `TArray<FName>`s `docs/NATIVE_VM.md` used to name here.

**What it costs the gap argument.** The tail is byte-identical across all 51 `Stargateeffects` rows, all 6
`StargateGame`, 123 of 149 `Sharpeffects`, 5 of 6 `Engine` and 7 of 12 `GamePlay` -- and it varies per class on
`StargateContent` (48 distinct tails over 61) and `StargateVehicles` (6 over 6). So on five of the seven packages the
record's last bytes carry package-level content rather than the class's own fields, and a grammar that closes all 291
says nothing about the 545 withheld blocks: their start is still open, and the tail is not the byte range that decides
it. What is left is which object writes the pair list at all -- nothing inside `UClass::Serialize` does, and the two
callees at `0x3a8a6` / `0x3a8af` write `+0x4d0`'s records and `+0x4dc`'s names, neither of which can be the negative
term.

**The pair list is not the defaults stream's first tag, and the tag side says so on all 291.** `class-record-tail.py`
also runs the property-tag parser (`tools/prop-stream.py`, the one `class-defaults.py` locates blocks with) from both
positions, requiring the stream to terminate on `None` with only declared names and end exactly on the payload's last
byte: from `block_start` it closes on **291 of 291** classes, and from `block_start - width` on **67 of 291**. So the
block start these measurements were built on is confirmed from the tag side a second time, and the 6-to-9 bytes in
front of it belong to the record. 67 is not zero, which is why the boundary rule alone is not enough to place a block;
requiring the *same* rule at the earlier position is what separates them.

### The tail's leading value is a count, and each pair's second field is a reference

The named next measurement was to parse each pair as one `FName` "and ask whether the leading compact value is the
pair count or the first name's index". Both halves are measured on the 291 records that close
(`inventory/class_record_tail.csv`; `fname_exact`, `refs`, `neg_target`, `names_kind`):

- **The leading value is the count.** Read the other way -- the leading value as the first name's index and the rest
  as a bare `(index, number)` sequence -- the tail closes on **0 of the 219** three-pair tails. It closes on the six
  two-pair tails only because their byte count is even (6 and 8 bytes are three and four two-byte names), and even
  there the reading leaves a negative number, which an `FName` cannot hold. A seven-byte tail is three two-byte
  names and one byte over, so the count-leading parse is the only one that consumes the bytes it is given.
- **The second field is a reference, and the negative one names the same object in every package.** Each pair's
  second value fits `ue2pkg.class_name_of`'s encoding -- 0 null, negative import `-v-1`, positive export `v-1` -- on
  **225 of 225** parsed tails. The negative one names **one import**, `Class.Object` (the import of `Core.Object`),
  on **219 of 225** rows; the same test aimed one import earlier scatters over five targets (123 `Class.Emitter`,
  52 `Package.Core`, 26 `Class.Pawn`, 12 `Class.Actor`, 6 others). So the four spellings measured above (-6 on 149,
  -3 on 52, -4 on 12, -7 on 6) are **one object at four import-table positions**: the per-package constant is
  positional, not a value.
- **The three first values are the package, `Core` and `System`.** Classified as tokens rather than strings (no name
  of the package's own content enters the artifact), the rows split `pkg;Core;System` **189**, `pkg;Core;other`
  **18** (17 `StargateContent`, 1 `StargateVehicles` -- the third value is a per-class name there),
  `other;Core;System` **12** (all `GamePlay`, whose name-table spelling is `Gameplay`, not the file stem) and
  `pkg;?` **6** (`Engine`'s two-pair tails, whose first value is outside the name table). So the tail is
  package-level content, which is what the hash groups above measured from the other side.

The tail is therefore a compact count and three (name, reference) pairs, and neither field is an `FName`: an
`FName`'s second field is an unsigned number, and this one is signed and resolves. What is still open is not the
grammar but the **owner** -- the destructor places no member in the record region that can hold a (reference,
value) pair, and the tail is identical across every class of five of the seven packages, so its writer runs once
per package rather than once per class.

**Where the list sits, from the reader's own listing.** `0x0003a800` writes nothing between the last field it reads
(`+0x4f4`'s name array, version-gated at `0x63`, `0x3a8f6`-`0x3a904`) and the defaults buffer (`0x3a96d`), so the
6-to-9-byte list is that array and not bytes left over before the block: the count of 3 is its element count and the
three two-byte elements are its elements. The 20-byte middle behind it is the `+0x4dc` array plus two separate fields, not one 8-byte `FName`: `+0x4b0`
is the class reference `ClassWithin` (the image's own assert at `0x397b0` names it) and `+0x4b4` is the
config name, each one compact field through a different archive slot (`+0x18` for the reference, `+0x1c` for
the name). That is the correction the pair census made; depth in `docs/NATIVE_VM.md`, *The pair at
+0x4b0/+0x4b4 is a class reference and a name, and the image names the first*. Depth: `docs/NATIVE_VM.md`, *The reader writes nothing between the last field
and the defaults, so the list is a field*.


## The shipped text is not an oracle for defaults

`--verify` compares the renderer against the `defaultproperties` blocks the shipped script still carries. It finds
two, and neither agrees:

| class | properties in the shipped text | emitted from the package | matched | differ |
|---|---:|---:|---:|---:|
| `Core.Locale` | 50 | 0 | 0 | 0 |
| `GUI.SGVertScrollBar` | 13 | 2 | 1 | 1 |

`Locale`'s class export stores no defaults block at all. `SGVertScrollBar` stores two of the thirteen its text
lists; `RenderWeight` matches exactly (50.0) and `WinWidth` does not — the text says `0.02`, the package stores
`20.0`, and the bytes there are an exact float either way (`00 00 a0 41`). Three explanations fit: the embedded
text is a later revision than the compiled defaults, the packaging dropped assignments it considered redundant,
or the two are in different units. **The first is the measured one** (2026-11-15, `tools/class-text-comments.py`,
`docs/PACKAGE_SCRIPT_TEXT.md` *The text carries a commented-out revision of some classes*): both blocks sit inside
a `/* ... */`, and both classes are two of the **39** classes whose live text is the declaration alone — the
commented copy is a *different variant* of the class (`GUI.SGVertScrollBar`'s is declared `native` with a
`cpptext` block, which the live declaration is not), so the package compiled a class whose defaults the text does
not describe. `--verify` prints the status per row now (`in-comment=yes` on both), and `Locale`'s "no block in
the package" is what a class that declares no property must have. `WinWidth` is therefore not a renderer defect.
What follows does not depend on which: **the packages are the authority for a rebuild**, and the shipped text
cannot validate this renderer. The renderer's evidence is
therefore structural — every value comes from the same tag/decoder the map T3D pass uses, which is checked against
73 maps — plus the property-name agreement the coverage table already measures.

## A class reference names the package it lives in, not its metaclass

The emitter used to write a foreign class reference as `class'Core.<Name>'`, and `Core` is exactly what an
import's `class_package` field holds for a **class**: it is the package of the *metaclass* (`Class` lives in
`Core`), not of the class. The class's own package is the import's Outer, a signed index this reader already
had. Measured 2026-11-11 over the whole dump: of **885 emitted class references, 183 named a package the class
is not in** before the fix and **2** after -- both the same case difference (`Gameplay` in the name table,
`GamePlay` in `inventory/classes.csv`).

`render_ref` now takes the package from `outer_package()`, which resolves the signed Outer and accepts a name
only when that object really is a `Package`; a nested object falls back to the old field, which is right for
it. `tools/weapon-links.py` is the consumer that scores it: all 219 distinct class references the weapon tree
names resolve in `inventory/classes.csv`, and the emitted text now agrees with that table on all 315 edges.

## Wiring defaults into the source tree

`make extract-script` writes 2,319 classes as `$WORK/source-tree/<Package>/<Class>.uc`, and only 15 of them carry a
`defaultproperties` block. `make defaults-tree` runs the emitter over that tree and appends each block where the
compiler expects it — end of class — replacing any block already there, so re-running is idempotent. The result is
one tree with text and defaults for **1,552 of 2,319 classes (67%)**: the shape 3.6 needs, short of the classes
whose block could not be located or does not account for itself.

## A delegate's default is `{object, function}`, not a string

The class-level values the renderer refuses are delegates, and a delegate is written in the tag stream as two compact
indices rather than as text (`tools/delegate-defaults.py`, `make delegate-defaults`,
`inventory/delegate_defaults.csv`):

* the **first** is a signed object reference in the package's own convention (negative = import table, positive =
  export table, 0 = `Class`);
* the **second** is the **FName index** of the bound function.

Of the dump's 42 class-level delegate values, **39** tile exactly as that pair, **all 39** point at the class's own
export, and **all 39** name a function that the class or an ancestor declares -- the shipped default is always "this
class handles its own event". The width differs per class only because the export index does: 2 bytes where the class
is export 2, 3 bytes where it is export 107 or higher, under tag bytes `0x17` and `0x57` (same type nibble, different
size class). The three that do not tile -- `GUI.MenuItemOverlay` and the two `StargateMenus` menu pages -- are the
`defaults-residue` rows, and their `{first, second}` pair names no declared function, so they are a tag-offset
question, and the next sections measure it: **all three are misplaced block starts** — the two menu pages' blocks open
ten bytes later on `TempLB` and the overlay's 108 bytes later on `img_Overlay`, so no class in the build ships this
property at a width the reader has not already read (`docs/UNKNOWNS.md` U18).

The source form these values come from is the familiar one: the shipped text writes
`OnXControllerEvent=cFriends.InternalOnXControllerEvent`, i.e. the same object-and-function pair, resolved at load.

**The writer compiles that pair now, and the renderer writes the label instead of the bytes.** `tools/defaults-emit.py`
used to render a delegate's value as its raw bytes echoed into a string (`__OnWatch__Delegate="\x02$"`), which is
also what broke five classes' rendered lines when the echo held a `"` or a newline; it renders the **handler's name**
(`__OnWatch__Delegate=BeingWatched`), and `tools/uscript-defaults.py` encodes it as `write_index(class export) +
write_index(handler name)`, which reproduces the shipped tag on **25 of the 26 delegate blocks** the writer used to
refuse (the 26th was the line the broken echo produced). 155 of the 194 delegate values inside `Begin Object` blocks
bind the subobject they sit in and 39 bind the container class; both are rendered, and a value that binds neither is
an unrendered line rather than an echo.

## The three residue tags: one sits in the record array, two are real tags

`tools/defaults-blockstart.py` (`make defaults-blockstart`, `inventory/delegate_blockstart.csv`) reads each of the
42 delegate values against its own block a second time and reports what the value shape cannot: where the tag sits
inside the block, how many whole **streamed record units** tile the value region (U17's unit: a compact object
reference plus two dwords, nine bytes at reference width 1, as `FUN_0003d900` streams it), and -- for a tag that is
its block's *first* property, the only case where a different block start moves it -- the earliest later start whose
block also parses clean and closes on the payload's last byte.

* **A decoded delegate is 2, 3 or 4 bytes, and every one of the 39 is inside that band.** That is the object
  index's width plus the name's, and it is the discriminator the shape test did not name: the residues are 110 and
  12 bytes, 27x and 3x the widest value that decodes.
* **`GUI.MenuItemOverlay`'s 110 bytes are twelve whole record units and two spare bytes** (108 of 110 consumed).
  No decoded value tiles as even one unit, because none is nine bytes long. Twelve records of the
  class record's own streamed element look like the record array rather than a default -- but the next
  section measures that test's base rate and finds it at 88% wherever it starts, so the tiling alone does
  not place the tag.
* **Moving the start does not recover it.** Five of the 42 tags are their block's first property and all five have a
  second start that also closes on the payload's last byte; for this class that start is exactly **ten record units**
  further on (90 bytes) and it opens on **the same property name** -- with the same tag byte and the same 110-byte
  value, its block holding 11 properties against the located one's 20. The tag is inside the record array at both
  starts, and no start within 160 bytes yields a `{object, name}` pair, so this row is a **locator** result and not a
  delegate one: the class's delegate default is not recoverable by re-locating its block.
* **The two menu pages are a genuine tag, and their value is still open.** Their second start is one byte further
  on and its first tag names nothing (`?`), so `83` is the only start whose tags name declared properties -- their
  tag offset is not in doubt. Their 12 bytes are one record unit plus three spare, so the record test does not
  explain them either: the residue stays open, narrowed to ten compact indices over twelve bytes, not a
  `{object, name}` pair, with `ExtrasPage` and `CreditsPage` differing in exactly one of the twelve.
* **No residue carries a delegate type nibble.** The 39 all sit on nibble 7 (`0x17`, `0x27`, `0x57` -- one type,
  three size classes), while the residues are `0x50` (type 0 `Invalid`) and `0xbf` (type 15 `FixedArray`). A tag
  type outside nibble 7 is therefore the first test, and the record tiling is what separates "the block start is
  wrong" from "the value is unknown".

## The record-unit test has an 88% base rate, so it does not locate a block start

`tools/defaults-blockstart.py --census` (`make defaults-blockstart-census`,
`inventory/defaults_blockstart_census.csv`) asks the section above's question of the whole corpus instead of the three
residues: for each of the **2,209** classes whose block the locator settles, does the block's first value tile as
whole streamed record units -- and does the same grammar started 1, 2, 3 or 4 bytes into the same region tile just as
often?

* **It tiles almost always, and wherever it starts.** 181 of the 2,209 blocks have a first value at least two units
  wide, and **159 of those (87.8%)** tile as two or more whole units with less than one unit spare. The control --
  the same grammar one to four bytes into the same value region -- tiles **151 / 149 / 147 / 153 of the same 181**
  (82-85%). Tiling is a property of the width, not of the position: a record unit opens on a compact index, which any
  small byte satisfies, and then skips its two dwords whole.
* **`GUI.MenuItemOverlay`'s twelve units are what a shifted start gives anyway.** Its value tiles as 12 units at its
  own start and as **12, 12, 12, 12** at the four controls (`ctrl_units` in the CSV), so "twelve record units" says
  nothing about where the block starts. The row's second feature is common too: of the 159 blocks that tile, **154**
  also have a later start whose block parses clean and closes on the payload's last byte, so a second clean start is
  not evidence either.
* **What is left of the row is the re-read.** The start 90 bytes later opens on the same property name, the same tag
  byte and the same 110-byte value, with 11 properties against 20 -- a repeat that no shifted control reproduces. The
  width argument (110 bytes is 27x the widest value that decodes as `{object, name}`) is unchanged, and the two menu
  pages' 12 bytes still are not a pair. So the delegate default stays unrecovered, but for the width reason and the
  re-read, not because the value "is the record array".
* **No block in the corpus is shown to be mislocated by this test.** That is a negative about the instrument: a start
  cannot be separated from its neighbours by tiling, so an in-array failure cannot be counted this way at all. A test
  that could would have to read the **array's own head** -- the count and the member `UClass::Serialize` puts at
  `+0x4d0`, which `docs/NATIVE_VM.md` already measures -- rather than the bytes a candidate start happens to open on.

## Not measured

* ~~**Whether the 535 promoted blocks are real.**~~ **Answered, and there are none**
  (`tools/class-defaults-promoted.py`, `inventory/class_defaults_promoted.csv`): the type-first ordering is clean on
  the same 1,664 blocks and 15,521 properties as the shipped one -- **0 promoted of 2,319** -- and on the four starts
  it does move the shorter candidate is a one-byte shift of the same desynchronised parse (`GamePlay.SP_Timer`,
  `IpDrv.MasterServerClient`, `IpDrv.ClientBeaconReceiver`) or a 159-byte jump into junk (`Engine.ArmorPickup`). The
  question this bullet asked -- whether the shorter block is *complete* -- has no promoted population to ask it of;
  what the audit did find is that `bad == 0` is satisfied by a parse naming *only* undeclared names, because
  `contradictions()` counts the class's declared names alone.
* ~~**Whether the three residue classes set that delegate.**~~ **Answered** (`docs/UNKNOWNS.md` U18): the value
  layout is an object reference plus a function name, and those three rows are locator offsets — the two menu pages'
  blocks open ten bytes later on `TempLB` and the overlay's 108 bytes later on `img_Overlay`, so none of them ships a
  delegate default and `tools/defaults-residue.py`'s corpus census refuses **0 of 15,521** values.
* ~~**The 545 withheld blocks.**~~ **Answered, and the record is the witness** (`tools/class-defaults-chain-join.py`,
  `inventory/class_defaults_chain_join.csv`): on the 2,204 classes whose record closes, the published start **is** the
  record's group end on 1,955 and the record's end opens an empty block on 249 -- 244 of those publish nothing, so
  "this class sets no defaults" is the record's own reading rather than a missing parse. The five that still disagree
  are the ledger's `type-contradiction` five, each an early start on an empty-block record. A component table would
  have to sit between the group's end and the payload's terminator, and the recordend census leaves no room for one:
  331 of 331 close on the terminator with 0 residue bytes.
* **Whether a compiler accepts the output.** Nothing here has been through `ucc`: the text is shaped like the
  shipped source (verified character by character on the two blocks above that do agree), not compiled. 3.6 is
  where that gets tested.
* ~~**The roster itself.**~~ **Measured** (`docs/MAP_NAME_VALUES.md`): `SuggestedSquadScript` is a declared
  `UNameProperty` on `IntelligentSpawner` (`inventory/class_properties.csv`), and all 630 squad-script pairs in
  `inventory/squad_scripts.csv` are property *values* in the map that names them -- so the roster is data on
  the spawner that names it. Nothing here needs the `Level` export this bullet blamed, and `docs/MAP_NAME_VALUES.md`
  counts the whole shape: 13,329 of the 249,426 distinct name-table entries the 73 maps need exist only because a
  property names them.

### The 27-byte gap is an array and a list, and the 20 bytes are the array

`inventory/class_record_gap.csv` (`tools/class-record-gap.py`, `--check` in `make ci`) splits the gap the field
walk leaves on the 549 located classes. The gap is 27 bytes on 188 of them, and it decomposes as a **second array
of `FUN_0003d900`'s own grammar** -- 361 of 549 classes hold one, 20 bytes at the median and 20 on 260, two records
on 321, references resolving on 355 -- followed by the **count-plus-pairs list**, which closes the record exactly
on 219. The control that makes the position mean something: the same grammar a byte later parses 811 times and
lands on the defaults start once. `docs/NATIVE_VM.md` (*The 20-byte middle is a second record array*) carries the
table and the refutation of the config-`FName` reading of the 8 bytes in front of the list.

The middle's **owner** is named since -- the reader is handed `+0x4dc` at `0x3a8af`, staged under the record
writer's own call (`docs/NATIVE_VM.md`, *Only one call site writes the record array, and its reader stages the second
member under that call*) -- but its shape is not: this CSV's twelve-byte parse fits 361 classes and the writer's own
compact-pair grammar fits 408, and neither closes the gap at its position (0 of 549). `nm_*` in
`inventory/class_record_gap.csv` carries both readings side by side.

**The middle's other candidate array has no writer.** The 4-byte-element `TArray` at `+0x4c4` -- the group's
middle member, between the 8-byte one and the record array -- is initialised empty and destroyed empty, and all
nine stores into its head are the three constructors' dword zero-fills
(`inventory/class_array_head_census.csv`, `docs/NATIVE_VM.md`, *The array at +0x4c4 is initialised and destroyed,
and no body fills it*). So the 27-byte gap is not its stream either: the gap stays a located array plus a
count-plus-pairs list, with one end still unexplained.


* ~~**Whether the reader is usable on a real content family.**~~ **Measured, and three of the family ship
  nothing** (`tools/order-presets.py`, `inventory/order_presets.csv`): the build's 14 order presets
  (`MOVE_ORDER_*`, `SHOOT_ORDER_*`, `ENGAGE_ORDER_*`) are its smallest blocks, and the reader settles all 14 --
  11 publish a block (8 of them one tag) and the 3 that publish none are `empty-block` records with the control
  re-derived per class: every offset of the payload parses and none names a declared property. Read the same
  way, the three abstract bases ship **one block between them**, so the family is 12 blocks over 17 classes. Values are
  content and are not written; `docs/systems/SQUADS.md` carries the property names, the counts and the 21
  properties that declare a preset. The placement side is measured too (`tools/map-presets.py`): **1,933 tags
  over 61 maps name all 14 presets**, 183 named archetypes carry a block and set only seven property names, and
  117 of the 128 `TargetTag`s name a placed actor of the same map -- so what a mission authors is mostly
  *where*, and the numbers stay in the class.

## The 196 zero-fraction starts read a tag stream that names no property

`inventory/class_defaults_per_class.csv` publishes a start for **2,181** classes, and **196** of those starts parse a
block naming **none** of the class's declared properties (`declared_fraction = 0`). The bytes cannot settle those rows
-- they are ordinary package bytes -- so `tools/class-defaults-silent.py` (`make class-defaults-silent`,
`inventory/class_defaults_silent.csv`, 196 rows over 16 packages) walks the locator's own grammar from the published
start and classifies every tag it reads, then walks **every** offset of the payload to ask whether a declared block
exists anywhere in it.

* **Where the grammar stops.** **120** of the 196 parses run to the payload's last byte, and **76** terminate on a
  `None` name with **1..62** bytes left (median 41) -- on those 76 the start is not even an end witness: the parse
  ends and the payload continues past it. Every payload here is a class export of 90..3,679 bytes (median ~97), the
  shape this page already calls `record-only`.
* **What the tags name.** The 196 parses read **440** tags, and **374 of them (85.0%) name no property of any class
  at all**: **166** are plain name-table entries (a state, a variable, a label), **127** are **package** names,
  **68** are `Function` exports and **13** `Class` exports of the same package. The remaining **66** are real
  property names -- of *another* class. **125 of the 196 (63.8%)** read a package name somewhere in the parse, and a
  package name can never be a property tag: a class's block names its own or an inherited property. The first tag
  splits **88** plain name, **49** `Function`, **48** another class's property, **6** `Class`, **5** `package`.
* **No declared block exists at any offset.** The same grammar started at every byte of every payload opens a
  `>= 2`-tag parse that ends on the payload's last byte at **0-18** offsets (median **3**; 53 payloads have none at
  all) -- a **median 2%** of the payload, at most 9% -- and **not one of those parses names a declared property**
  (`n_declared = 0` and `best_declared = 0` on all 196). So the locator did not miss a block: no reading of these
  bytes names a property of the class. The 62 rows whose parse does read a property name read one another class
  declares (`StargateGame.StargateArmor` opens `elsewhere, package`), which a block of this class cannot set.
* **And on 64 of the 196 the record says there is no block at all.** `tools/class-record-chain.py` walks the
  class record front -> array -> group and offers the group's own end as the block; on **103** classes that end
  carries the defaults stream's `None` alone -- one `00` byte that ends the payload, with **0** bytes after it -- so
  the block is **empty** and zero tags is the correct reading rather than the grammar's permissiveness. **64 of the
  103 are rows of this table** (`inventory/class_defaults_silent.csv`), which settles them in the direction measured
  above -- no declared block exists at any offset because there is no block at all -- and the page's open question
  narrows to the **132** rows whose record has not been walked to an empty block. The record's reading is not a
  retreat to "no block": on the same rows the group begins exactly at the array's end and ends exactly on the single
  `00`, and the byte count after the block is 0 on all 103 and on all 243 one-tag closes beside them. Numbers:
  `docs/NATIVE_VM.md`, *The closing group is real on the 373, and the block it opens is sometimes the stream's only
  byte*.
* **What that means for the label.** `defaults = 1` on these 196 is the grammar's permissiveness plus an end
  witness, not a located block -- and on 76 of them not even that. `--check` covers the four shapes that keep the
  reading honest: a `Function` tag is not a property, an early `None` keeps its byte count, a declared block deeper in
  the payload is counted and clears it, and a class that declares nothing is reported rather than called a false
  start.


## The label is withheld from the 196, and the block count is 1,985

The measurement above says the 196 published zero-fraction starts read a tag stream naming no property of the class,
at any offset of the payload. `tools/class-defaults.py` now withholds the label on exactly that shape: in
`all_packages()` a chosen candidate whose parse names **none** of the class's declared properties is not a block --
the start is withheld rather than moved -- and `coverage()` applies the same rule so its rollup agrees with
`class_defaults_per_class.csv`.

* **Blocks 2,181 -> 1,985**, classes with no block **138 -> 334**, and **fully declared unchanged at 1,663 (71.7%)**:
  all 196 parsed zero declared names, so no verdict could move. Ambiguous falls **291 -> 197**, because 94 of the 196
  were also the second candidate of an `ambiguous` row.
* **`class_defaults_misses.csv` explains them with `empty-block` (135 -> 331)**, which is `diagnose()`'s reading of a
  payload that parses a valid empty block and carries no two declared properties anywhere in it; `incomplete` falls
  **200 -> 4**, since those rows were the published ones. The explained total stays 656.
* **Compile readiness keeps 1,823 ready (78.6%)** and its blockers change shape: `no-defaults-block` 105 -> **249**,
  `defaults-ambiguous` 405 -> **247**. `docs/COMPILE.md`, `compile_readiness.csv` and the per-package table are
  regenerated in the same change, and the coverage table above now matches its artifact -- it had still carried the
  pre-group-guard 2,209 / 1,664.
* **The rule is driven by `--check`**: a payload whose chosen parse names no declared property claims no start.

**Not aligned yet.** `tools/defaults-emit.py` locates class blocks on its own path and still counts 2,209 blocks, so
the renderer's totals in `inventory/class_defaults_emit.csv` predate this withholding. Aligning the renderer with the
withheld label -- and re-measuring the 15,518 rendered properties it reports -- is the next measurement.

## The renderer withholds the same label, and its residue is the 87 the group guard accounts for

The `Not aligned yet` paragraph above is closed by this. `tools/defaults-emit.py` locates a class block with its
own path, so the withholding had to be made there in its own right: `choose_scored()` wraps `cd.choose` in the
same floor -- a chosen parse that names none of the class's declared properties is not a block -- and both locate
paths use it, `block_of` for a class and `block_for_export` for an `editinline` subobject, where the declared set
is the subobject's class chain. A withheld block is not counted and its properties are not counted as withheld
values, which is the reading `class-defaults.py` publishes.

* **Blocks 2,209 -> 1,898**, `dirty_properties` **1,267 -> 491**: the **311** withheld parses held 776
  properties, so nothing that renders moves -- clean blocks **1,664**, properties **15,521**, rendered
  **15,518 (99.98%)**, subobjects 1,313 / 15,798 / 15,790, and `--verify` on the two shipped blocks is unchanged
  (1 matched, 1 differ, 61 shipped-only). In `inventory/class_defaults_emit.csv` only the `blocks` and
  `dirty_properties` columns change, which is the proof that this is a label and not a decode.
* **`--explain` reports the shape as its own outcome**, `no block: the chosen parse names no declared property`:
  **311** blocks, payloads median **106** bytes against 159 for the emitted ones and 270 of the 311 under 256
  bytes -- the same short `record-only` payloads the locator's 196 are, and the residue the file has carried since
  the first render.
* **The 311 is not the locator's 196, and `--reconcile` measures why.** `class-defaults.py` chooses from
  `guarded()`'s candidates (a start inside the front of the record refused, a `group-end` replacement taken) and
  the renderer chooses from the raw candidate set. Per class export the two paths read:

| renderer | locator | classes |
|---|---|---:|
| block | block | 1,897 |
| no-declared-name | no-declared-name | 196 |
| no-candidate | no-block | 85 |
| no-declared-name | block | 63 |
| no-declared-name | no-block | 52 |
| no-candidate | block | 25 |
| block | no-block | 1 |

  Blocks **1,898** against **1,985**, so the renderer is **87 short** and every row of the gap is a class the
  guard touches. Both paths take the **same start on 1,663** of the 2,319 classes; on the **234** where both
  settle a block at different starts the locator's is the later one every time, so the guard moves a start
  forward rather than either path misreading it. The one row where the guard removes a block the renderer emits
  is **`Engine.PSBumpBSP`**, the class whose declared fraction the trailer floor already withdrew from
  `class_defaults_per_class.csv`.

Two consequences. What the renderer emits is untouched -- the same properties, arrays, structs and subobjects,
byte for byte -- so the two artifacts now disagree about *blocks* only (1,898 against 1,985), not about what a
block holds. And what is left is not a label question: giving the renderer `guarded()`'s candidate set changes
which blocks render, so it needs the same five downstream artifacts re-measured on its own.

The **2,209** quoted in the record-length and prefix sections above is the pre-withholding population: 196 of
those starts are no block in both artifacts now, which is the only place the two changes meet.

## Taking the guard would trade one two-property block for 88 one-tag blocks

`--reconcile` answers the question the section above leaves open -- whether `tools/defaults-emit.py` should choose
from `guarded()`'s candidates as the locator does. On this evidence it should not. The mode now classifies the rows
where the two paths disagree about having a block at all:

* **The guard would add 88 blocks, and every one is fully declared and holds exactly one property** -- 88
  properties in all, one per block.
* **It would remove one block: `Engine.PSBumpBSP`'s, which holds two.**

So adopting the guard would move the renderer from 1,664 fully-declared blocks to **1,751**, and all 88 additions
are the single-tag shape the locator's two-property floor refuses to call a block (`single-declared`, 288 rows of
`class_defaults_misses.csv`): a tag at a group's end where a table tail and a block read the same bytes. The
renderer carries no floor on the verdict -- it emits a one-tag clean block when the class accounts for it, one of
its 1,664 -- so it would emit all 88 on the strength of a single name, and would give up the one block in the
population that holds two.

That also corrects the reading of the 87. The renderer's deficit against the locator is **not** blocks it is
missing: it is 88 one-tag starts the guard supplies plus the one two-property block the guard's own trailer floor
withdrew. What the renderer still lacks is a witness for a one-tag start, not a candidate set.

## A one-tag start has the witness, and it is the same byte the locator already publishes

The section above leaves one question open -- what a one-tag start would have to show to be a block rather than a
table tail -- and `tools/class-defaults-silent.py --gained` (`make class-defaults-single`,
`inventory/class_defaults_single.csv`, 376 rows) measures it on both populations at once: the **88** starts
`guarded()` would add, and the **288** one-tag starts the locator already publishes (`single-declared` in
`class_defaults_misses.csv`) as the control.

* **Every one of the 88 is one declared tag and nothing else.** One property, **0 bytes** after the terminating
  `None` name, and a wire type the class's own property record allows -- 0 contradictions on 88 of 88.
* **The start is a group boundary on its left.** One or two committed groups end exactly on the start (two on 45
  rows, one on 43) and none covers it, so its first byte cannot be a byte inside the record's closing group.
* **No alternative reading of the same bytes exists.** No later offset of any of the 88 payloads opens a `>= 2`-tag
  parse of declared names that ends on the payload's last byte (`alt2 = 0` on all 88), and no second tag can follow
  the terminator because the terminator is the payload's last byte.
* **The control reads identically.** 287 of the 288 published one-tag starts are the same shape -- 0 type
  contradictions, 0 bytes left, 0 two-tag alternatives, a group end on 287. The 288th,
  `Engine.PlaylistParserBase`, reads two tags from its published start and has no group end there, so it is not a
  one-tag start at all.
* **And the two paths name the same byte on all 88.** Every class the guard adds is also a `single-declared` row,
  and the guard's start equals the published start on **88 of 88**.

So the 87-block gap is not a candidate-set question. The locator published these starts all along; the renderer does
not see them because it does not choose from `guarded()`, and the bytes satisfy every witness this project has for a
block: a declared name, an agreeing type, a group boundary on the left, the payload's last byte on the right, and no
second reading anywhere in the payload. What separates them from the 1,664 published blocks is the **verdict rule**
(`MIN_PROPERTIES = 2`), not a byte test -- a one-tag start is withheld because promoting one tag was measured to turn
320 misses into "fully declared", which is a head-line policy rather than evidence that these bytes are a table tail.

The one thing the walk cannot settle is whether a one-property block is **complete** for its class: no byte test can,
and *The shipped text is not an oracle for defaults* above is why the answer does not come from the class text
either. So taking the witness is a decision, not a measurement: it would move the renderer from 1,664 fully-declared
blocks to **1,751** and the locator's head-line with it. That decision is U18's next question; this page records the
evidence, not the verdict.

Two repairs the mode forced, both of them artifacts of the label change: `--sweep` selected its population from
`class_defaults_per_class.csv`, and since the label was withheld those 196 starts are `no block` there -- so the
sweep had started writing a header-only file over a 196-row artifact. It now falls back to the artifact's own starts
(which reproduce byte for byte) and refuses to write when the population is empty. And `--gained` resolves `--dump`
as the game directory, the same way `--sweep` does.

## A group parse that begins inside another is not a field, and the cover rule was counting one

The two sections above were measured before the rule this one adds. `Engine.PSBumpBSP` was the single row the
`--reconcile` cross-tab left in its `block / no-block` arm: the renderer emits two declared properties at start 100,
and the guard refused the start because a committed group parse at **99..108** covered it. That parse begins one
byte inside the record's own tail run -- `class_tail_run.csv` measures `89..100`, names {1,2}, reference -3 (an
import), config `System`, list {7,66,66}, and it ends exactly on the shipped start 100. Two parses cannot both be
the writer's, and the one that starts inside a field is the reading that invented itself.

So `tools/class-defaults.py` now asks `group_parses()` for every committed parse and keeps only the **outermost**
ones (`outermost()`): a parse whose start lies inside another committed group's span is dropped. `guarded()` filters
candidates and offers group ends from that set, but still triggers the trailer floor on *any* parse, because a
byte range that reads two ways is exactly the reason the floor exists -- filtering the floor's trigger on the same
list also lifted it on six classes whose start then moved earlier to carry one more declared name and leave bytes
behind (`FORMATION_*`, `TeamTeleporter`, `HoverCraftFixedGun`).

What moved, measured on the regenerated artifacts:

* **`Engine.PSBumpBSP` is a block on both paths**: 2 properties at start 100, tiling the payload, fully declared.
  It is no longer in `class_defaults_misses.csv` at all.
* **The cross-tab's `renderer block / locator no-block` arm is empty** (1 -> 0), and the renderer/locator block gap
  is **85** (87), with the two paths agreeing on the start for **1,670** classes (1,663).
* **Three one-tag starts are withdrawn**, all at nested group ends and all `single-declared`: `ZatGun_Weak`,
  `ZatGun_JaffaCaptain` and `StargateGame.HighlightStaticMeshActor`, whose row is now `empty-block`.
* **Six starts move earlier by exactly one declared property and still tile the payload** (trailer 0 on all six):
  `FORMATION_Wedge` 124 -> 107 (47 -> 48 properties), `FORMATION_SingleFileSpreadOut` (21 -> 22),
  `FORMATION_HaakenPod` (7 -> 8), `FORMATION_2Column` (32 -> 33), `TeamTeleporter` 183 -> 176 (5 -> 6) and
  `HoverCraftFixedGun` 291 -> 275 (11 -> 12).
* **The totals**: blocks **1,985 -> 1,983**, fully declared **1,663 -> 1,664** (71.7% -> 71.8%), no block
  **334 -> 336**, misses **656 -> 655** (`single-declared` 288 -> 285, `empty-block` 331 -> 334, `single-property`
  2 -> 1), and `Engine`'s coverage row 267 -> 268 blocks. Compile readiness moves with them: **1,824 of 2,319 ready (78.7%)**, `no-defaults-block` 249 -> 250 and
  `defaults-ambiguous` 247 -> 245, with `read` (a block whose every property the class declares) 954 -> 955.

Read as history, the two sections above now say 88 where the current artifacts say **86** one-tag starts, and name
`Engine.PSBumpBSP` as the block the guard withdraws where the current row is `StargateGame.HighlightStaticMeshActor`.
Both are the same rule doing its job: the parses that made those starts had begun inside another group.

## A delegate default ships 42 times, and the residue's tag is not a delegate tag

`tools/delegate-defaults.py` reads the delegate values the located blocks carry, and U18 left the three it cannot
read -- `GUI.MenuItemOverlay`, `StargateMenus.ExtrasPage`, `StargateMenus.CreditsPage` -- to a second route: a
package from the same build that ships the same property with a value short enough to read directly.
`tools/delegate-value-census.py` measures whether that route has a member at all, and then reads the residue's
*tag* against the corpus instead of against the delegate grammar. Artifact:
`inventory/delegate_value_census.csv`, whose `kind` column separates the three populations (`value`, `tag15`,
`census`); `--check` is a dump-free synthetic self-test and writes nothing.

**The route is empty, and this is the whole population of it.** A delegate property is inherited, so the
declaration count is not the value count: 2,319 classes hold **5,533** declared delegate slots (a class and each of
its ancestors), of which **39 ship a value** in a located block, **5,394** are inherited but unset, and **100** sit
in the **10** classes whose block the locator does not place (the guarded locator's reading; the 42 / 5,052 / 439
figures this paragraph carried were the unguarded start's). The 39 all live in two packages, `GUI` and
`StargateMenus`, and **39** of them are the `{object, name}` pair, every one binding the class to itself and to a
function it declares. `__OnXControllerEvent__Delegate`, the property both this page and U18 turn on, ships in
**12** classes: **nine** decode at 2-3 bytes and **three** are the residue. No class is left in the build that
ships the property at a width the reader can read directly, so the second route has no member.

**The residue's tag is not a delegate tag, and an enum property is the control.** Every tag in the 1,986 located
blocks was typed: 15,853 tags, of which **39** are delegate-named, every one of type 7 -- the type this build's
delegate tags land on -- and **none** carries type nibble 15, UELib's `FixedArray`. The unguarded block start this
page was first written against read **three** tags of that shape, all with size class 3 (a fixed 12 bytes) and an
array-index byte, and one of them was `Engine.TriggeredProjector.DrawType`, an enum byte property (`property kind
UByteProperty`), a kind that cannot hold 12 bytes there. Three tags of one shape where one sits on a property that
cannot carry the value: the shape is a **tag-stream mis-split**, not a delegate type, and the two menu pages are
its only other instances. The guarded start -- `block_of`'s default now -- does not read that front as tags at all,
so all three are gone, and the control row's disappearance is the mis-split reading confirmed from the other side.

Their twelve bytes then have no reading as a binding. They tile as **ten** compact indices
(`03 07 08 06 90 0a 00 67 03 15 6a 19`; the same ten in both classes but for one byte -- 1642 in `ExtrasPage`,
1641 in `CreditsPage`), and the first index resolves to an export that is **not the class** (`object_self` = no on
both rows), so the value's own first field says it is not a delegate binding whatever the tag meant.

**What stays open is not a delegate question.** A delegate default is `{object, name}` and the build ships nothing
else of that shape; what remains is where the boundary between the class record's tail and the defaults block runs
in these two payloads, and `inventory/class_tail_run.csv` already records both classes as `no-parse` -- the same
statement from the record side.

## The two menu pages' block starts ten bytes later, and it names their own `TempLB`

The section above refutes the type-15 tag and leaves one question: where the class record's tail ends and the
defaults block begins in those two payloads. `tools/delegate-value-census.py` now answers it for every residue it
finds (`kind` = `residue-start`): every start after the residue's first tag, inside that tag's span, is read and kept
when its block ends on the payload's end and names only properties the class declares; `size` on those rows is the
start's offset from the located one.

Six starts survive across the three residues, and the discriminator is whose declaration the block opens on:

| class | offset | first property | verdict | object |
|---|---:|---|---|---|
| `StargateMenus.ExtrasPage` | +10 | `TempLB` | own-first | `GUILabel'cTempLB'` |
| `StargateMenus.ExtrasPage` | +11 | `WinLeft` | inherited-first | `GUILabel'cTempLB'` |
| `StargateMenus.CreditsPage` | +10 | `TempLB` | own-first | `GUILabel'cTempLB'` |
| `StargateMenus.CreditsPage` | +11 | `WinLeft` | inherited-first | `GUILabel'cTempLB'` |
| `GUI.MenuItemOverlay` | +90 | `__OnXControllerEvent__Delegate` | inherited-first | 11 properties |
| `GUI.MenuItemOverlay` | +108 | `img_Overlay` | own-first | `GUIImage'OverlayMain'` |

**The own-first start is the class's own block, and it is the whole of what these classes set.** `ExtrasPage` and
`CreditsPage` each declare exactly one property -- `var automated GUILabel TempLB;` in their own `ScriptText` -- and
both surviving starts that open on it read `TempLB` bound to a `GUILabel` export named `cTempLB` (1642 and 1641, a
template object per class), then the inherited `TitleString` ("Extras", "Credits"): two properties, ending on the
payload's last byte. `GUI.MenuItemOverlay`'s +108 start opens on `img_Overlay` (`GUIImage'OverlayMain'`, a property the
class itself declares) and reads 20 properties where the located start reads 20 that include the type-0 tag and drop
`img_Overlay`.

**So the two menu pages ship no delegate default at all.** At the +10 start there is no
`__OnXControllerEvent__Delegate` tag in the block: the 12 bytes the located start read are the record's last ten bytes
followed by the five that are `TempLB`'s tag and its object, and both blocks read without any type-15 tag. The residue
was a locator offset, not a value width -- and the delegate question U18 opened is answered by showing that neither
class has a delegate default to read.

## The block opens on a class's own declaration, and all 15,521 properties render

The section above settled *which* start is the block on the two menu pages and left the locator alone: the shipped
chooser still preferred the early one, so `class_defaults_per_class.csv` still published 83 and 460. `choose()` now
takes the class's **own** declarations as a term -- the set from `inventory/class_properties.csv`'s `class` column,
not the ancestor closure -- and the score is the declared fraction, then tag-type agreement, then the count of tags,
then how many of them the class itself declares, then the smallest trailer. The term sits after the count on
purpose: a longer parse that names no own property still wins, so the rule can only separate two parses that read
the same number of tags to the payload's end.

**Four rows move, and the corpus cannot tell the three orderings apart.** A probe recomputed `candidates()` and the
group guard for all **2,182** class exports the locator sees and ranked them three ways: the own count before the
declared fraction, before the count (what ships), and only among candidates that tie on fraction and type agreement.
All three move the same **four** rows, so the narrowest was taken -- it is the one that cannot disturb a row where
the parses differ in length.

| class | start before | start after | first tag before | first tag after |
|---|---:|---:|---|---|
| `GUI.MenuItemOverlay` | 460 | 568 | `__OnXControllerEvent__Delegate` (type 0, 110 bytes) | `img_Overlay` -> `GUIImage'OverlayMain'` |
| `StargateMenus.SelectTeamPage` | 119 | 161 | `Hint` (type `String`, 43 bytes) | `SelTeamPanel` (object reference) |
| `StargateMenus.ExtrasPage` | 83 | 93 | `__OnXControllerEvent__Delegate` (type 15, 12 bytes) | `TempLB` -> `GUILabel'cTempLB'` |
| `StargateMenus.CreditsPage` | 83 | 93 | `__OnXControllerEvent__Delegate` (type 15, 12 bytes) | `TempLB` -> `GUILabel'cTempLB'` |

Each moved start keeps every term the old one had -- the same declared fraction (1.0), no contradicting tag type,
the same tag count, and a trailer of 0 -- so the earlier start was only ever winning on being earlier, and it won by
reading a residue as the block's first tag: 110 bytes as a type-0 `Invalid`, 12 as a type-15 `FixedArray`, and on
`SelectTeamPage` 43 bytes as a `String` that swallowed `SelTeamPanel`, `SelectBN` and `SelectedTeamIndex` and then
named `Hint` a second time in the same block. The own-first start reads those three tags where they are.

**Nothing else moves, and the totals are unchanged**: 2,319 classes, **1,983** blocks, **1,664** fully declared
and **336** with no block -- the same numbers as before the rule, because this is a locator change and not a
coverage one. `inventory/class_defaults_coverage.csv`,
`class_defaults_moved.csv` and `class_defaults_silent.csv` regenerate byte-identically.

**The values behind the residue were the whole of the rendering gap.** `inventory/class_defaults_emit.csv` gains
**three** rendered properties (15,518 -> **15,521 of 15,521**, 100.00%) and, because `img_Overlay`'s value is an
inline object, **five** more subobject references whose **23** properties all render (15,790 -> **15,813 of
15,821**); `GUI` and `StargateMenus` now render every property their blocks carry. The delegate census closes
with them: **39** delegate slots ship a value (was 42), **39 of 39** decode as `{object, name}`, the type-15 tag
count falls from 3 to **1** -- `Engine.TriggeredProjector.DrawType`, the enum property that cannot hold 12 bytes and
is the control, not a delegate -- and, once the guarded start became `block_of`'s default, to **0**; the census's
`residue_starts` falls from 6 to **0**.
`inventory/defaults_residue.csv` keeps no rows for the two menu pages, and `inventory/delegate_blockstart.csv`
drops the six residue-start rows. U18's delegate question is answered in the same commit: there is no delegate
default in those classes to read, and no residue left in the build.

**The gate is synthetic and it fails on the pre-rule chooser.** `tools/class-defaults.py --check` (dump-free, writes
nothing, driven by `make ci`'s `tool-check-contract`) drives five candidate lists: the two-menu-pages shape (the
later start that names the class's own property wins a count tie), the same list without an own set (the earlier
start wins, which is what the old code did), a longer parse that names no own property (it still wins, so the term
is not leading the count), a start with an own name that leaves a declared property out (the fraction still leads),
and a tag type the record contradicts (agreement still leads). Reverting the one score line makes the first
assertion fail with *the start opening on a class's own property wins a count tie*.

**One artifact is stale and is not this change's.** `inventory/class_blockstart_guard.csv` is a snapshot of the
chooser, and a run of its own tool at the pre-change tree already rewrites **621** of its ~1,984 rows (395
inserted, 621 deleted: the shipped start is no longer reproduced on most rows), so the four rows this rule moves
would be invisible inside that regeneration. The page keeps the committed artifact and the stale rows stay named
here rather than mixed into this diff; regenerating it is its own measurement.

## The record ends on the payload's terminator, so the 334 ship no defaults buffer

The previous section left one question open and named it precisely: of the 334 classes withheld as `empty-block`,
153 sit inside the 100-byte window a class record alone can account for and **181 do not**, so the open half is where
the record *ends*, and the tag grammar cannot answer it -- every payload ends in `00`, so a one-byte empty parse is
free at every offset. The record's end is measurable without first knowing the record's length, because
`UClass::Serialize` closes with a group of four fields (a compact-counted names array, a reference, a name and a
second names array, `tools/class-tail-run.py`) and on the located population that group's last byte **is** the
defaults block's first byte. A payload that holds a record and nothing else must therefore have that group end
exactly on its own terminator.

`tools/class-defaults-recordend.py` (`make class-defaults-recordend`, `inventory/class_defaults_recordend.csv`, 331
rows and a census) parses that group at **every** offset of every payload the ledger calls `empty-block`, with no
required end --
every index inside the name table, both arrays empty refused -- and compares the ends it reaches with the payload's
own terminator (its last byte, which the artifact carries as `anchor`). The located population is read the same way
with the published block start as the anchor (`class_record_bound.csv`), which is the same question with a known
answer.

**All 331 close the group exactly on the terminator**: 153 of 153 inside the record window and 178 of 178 beyond it
(the first run of this measurement read 331 of 334 and 178 of 181; the three short ones are the block the next
section reads). The record's last field is the payload's last record byte,
so no defaults buffer follows it -- these classes ship the empty block's single `00` and nothing else, which is what
`empty-block` said. The record's own length is measured for the first time on this population: **80 to 3,678 bytes,
median 102, p90 292**, so the long half is long *records*, not a defaults buffer no parse reached.

**The base rate is what makes 331 a reading.** A group ends on **5.0% of a payload's offsets** (median 5.2%), so a
terminator match by chance would be a handful of classes, not 331; and the same parse anchored on the located
population's block start finds its group on **1,665 of 2,200** (75.7%). The shape of what it finds is the writer's, at
the control's own rate: **275 of the 331** name nothing but packages and **294** name the class's own package with a
reference inside the import table (the control: 1,429 package-shaped of 1,665, 1,468 own-package-and-import).

**The three payloads that had bytes after the record are the first blocks this page could name.**
`StargateContent.ZatGun_JaffaCaptain` and `.ZatGun_Weak` (102 bytes, the group ending at 96) and
`StargateGame.HighlightStaticMeshActor` (101, ending at 96) left 5, 5 and 4 bytes between the record and the
terminator -- **14 bytes in the whole population**, the `residue` column of that run, now empty on all 331 rows. The
next section reads them: each is a one-tag defaults block (`AmmoName` twice, `bStatic`) that the chooser publishes at
the record's own end.

**Where the locator's own start falls is inside the record.** Of the 243 payloads that carry a published block start,
**68** publish exactly the closing group's first byte -- `UWindow.UWindowWindow`'s 3,671 of 3,679 is one, its seven
group bytes plus the terminator reading as an eight-byte tag block -- and another **128** publish a byte 1 to 340
earlier (median 13), where the record's own bytes form a tag-shaped run that ends on the terminator. That is the
shape the previous section saw from the other side, when it read the payload's best parse as package and function
references rather than properties.

**What this settles**: no floor, name-map or type correction can promote these classes, because there is no defaults
buffer in their payloads to promote -- the withholding is correct on the bytes, and the 181 are not a shorter version
of the 655. **What it does not settle**: whether any of them *should* declare defaults. The shipped text is not an
oracle for that question on this build (see the section above), so a zero here is a property of what the package
carries, not a claim about the class's intent.

## The record's group end is the chooser's second witness on 1,955 starts

`tools/class-defaults-chain-join.py` (`make class-defaults-chain-join`, `inventory/class_defaults_chain_join.csv`,
2,204 rows) joins the start `class_defaults_per_class.csv` publishes to the `group_end`
`inventory/class_record_chain.csv` walks to. The two walks share no grammar: the chooser scans every offset for a tag
stream whose names the class declares, the record walk reads the front, the array and the four-field closing group
and never reads a property tag. So a start both name has two independent witnesses, and the join is what turns that
into a count rather than a claim.

**1,955 of the 1,960 starts published on record-closed classes are exactly the group end (99.7%)**; of all 1,986
published starts it is 1,955, the other 26 being classes whose record does not close. The 249 classes that are not an
agreement split two ways: **244 publish nothing** where the group's end is the defaults stream's `None` alone -- the
empty block the section above measured, which the record turns from a miss into a reading -- and **5 disagree**, each
a start before the record's group on a payload whose record ends on that `None`: `Engine.ArmorPickup` by 166 bytes,
`IpDrv.ClientBeaconReceiver` by 17, `IpDrv.MasterServerClient` by 14, and `GamePlay.SP_Timer` /
`StargateMenus.MultiplayerMapFileList` by 8. Every one of the five is a row of the withheld ledger's
`type-contradiction` rows, and the record's answer to "why is this parse not a block" is the ledger's: the bytes are
the record's own.

**The control is the distance.** 1,955 starts sit on the group end, **0** one byte before it, **0** one byte after it
and **0** two bytes after it: the group end is not somewhere a scan lands by chance. What the record's end opens is
the other half of the reading -- an empty block on **249** rows, a one-tag block on **291**, and two or more tags on
**4**. The four with tags are the classes this page has already named from the other side: `GUI.MenuItemOverlay` (20
tags, `img_Overlay`), `StargateMenus.CreditsPage` and `.ExtrasPage` (2, `TempLB`) and `.SelectTeamPage` (6,
`SelTeamPanel`).

**Four classes moved onto it, and the rule that moved them is the end witness's, not the reference's.** The chooser's
end-witness pass read `outermost(parses)` -- the committed groups after the rule that drops a parse beginning inside
another. On three classes the *outer* parse is the invented one and the writer's group is inside it
(`StargateContent.ZatGun_Weak` parses at `82..92` over the record's `87..96`; likewise `ZatGun_JaffaCaptain` and
`StargateGame.HighlightStaticMeshActor`), so the group's end never reached the candidate set and the published start
was a parse of the record's own bytes -- 75, 93 and 78, naming `Subject`, `Tweak_Weapons_*`, and `FontArrayNames` /
`Engine` / `System`. The pass now reads **every** committed parse, and `Engine.PlaylistParserBase` adds the second
half: its group at `120..127` carries reference 384, positive and inside `Engine`'s export table (the export half of
the field), which `committed_group` refuses at scan scale. Both halves are admitted **only where the parse's end
opens a block the class declares that tiles the payload** -- the end is the witness, the reference is not. That is
also why the refusal set keeps the import half alone: on `Engine.XBoxPlayerInput` the export half's intervals
`121..127` and `122..127` swallow the class's real start at 123, and refusing on both halves costs 26 blocks
elsewhere. The four moves are 75 / 93 / 78 / 108 -> 96 / 96 / 96 / 127, every one a one-tag block at the record's own
end (`AmmoName` twice, `bStatic`, `SpecialChars`); 0 starts are lost, 0 gained, and `fully_declared` stays at 1,664
because a one-tag block is `single-declared` under the floor.

**And the 196 zero-fraction starts are the same empty block.** `inventory/class_defaults_silent.csv` measures 196
starts that name none of the class's declared properties; **192** of them are rows the record calls an empty block,
so that section's open half ("the 132 whose record has not been walked to an empty block") is now **4**, not 132: the
grammar's permissive one-byte parse is the record's terminator on nearly the whole population.

**The 115 classes the record does not close keep the tag grammar alone.** They are in
`class_defaults_per_class.csv` and not in the chain; 26 publish a start, and nothing here moves them. **Updated 2026-12-17:** the chain now closes all 2,319 classes (`class_prefixes.csv` prefix + `class_group_rule.csv` stop for the 115); `class_defaults_chain_join.csv` reads 2,319 rows -- agree 1,981, empty-block 244, withheld 89, disagree 5 -- so no class keeps the tag grammar alone.

## The emitter takes the guard, and the file it gains is the block at the record's end

`tools/defaults-emit.py` now chooses class blocks from `cd.guarded()`'s candidates, the chooser
`tools/class-defaults.py` publishes, after the two sections above argued the other way on a block count. What
decided it is not a preference between one-tag and two-tag blocks: it is what the unguarded chooser was writing on
the classes where it *did* have a parse.

**One scan, both choosers.** `pick_both()` walks the candidates once and ranks two sets -- the guarded list and the
untouched one -- so the artifact states the trade per class instead of a second sweep. `--unguarded` selects the
old set and reproduces the artifact of the commit before this change byte for byte (1,898 blocks, 1,664 clean,
15,521 properties), which is the control the table below is measured against.

| | before (unguarded) | after (guarded) |
|---|---|---|
| class blocks chosen | 1,898 | 1,986 |
| clean blocks emitted | 1,664 | **1,981** |
| withheld, the class does not account for the parse | 234 | 7 |
| chosen parse names no declared property | 311 | 199 |
| no candidate | 110 | 137 |
| properties in emitted blocks | 15,521 | 15,838 |
| subobject references rendered | 1,339 | 1,697 |
| inline properties (of them rendered) | 16,065 (16,057) | 17,089 (17,081) |

The "after" column is the run of the section above the emitter one: 1,983 and 1,977 were this adoption's own numbers,
and the four classes the record's group end gave back (`ZatGun_Weak`, `ZatGun_JaffaCaptain`,
`HighlightStaticMeshActor`, `PlaylistParserBase`) make it 1,986 and 1,981 with four more properties.

**The 227 that move were all withheld, and their replacement is one tag.** The 234 classes the old chooser withheld
split three ways: **227** are the guard's moved starts, **6** keep a parse the class does not account for
(`Engine.PlaylistParserBase`, `Engine.ArmorPickup`, `GamePlay.SP_Timer`, `IpDrv.ClientBeaconReceiver`,
`IpDrv.MasterServerClient`, `StargateMenus.MultiplayerMapFileList`), and **1** loses its block
(`StargateGame.HighlightStaticMeshActor`, whose unguarded start sits inside the record's group and whose replacement the
trailer floor withdrew -- the record's own end gave it a one-tag block back in the section above). The 86 gained come from **61** classes whose chosen parse named no
declared property and **25** with no candidate at all. Every one of the 313 publishes a start with exactly one tag,
ending on the payload's last byte. The arithmetic closes: 1,664 + 227 + 86 = 1,977, and no class that was clean
stops being clean.

**What the old chooser emitted for those 227 was the record's own bytes.** On **194** of the 227 moved classes the
unguarded start sits inside the record's closing group (`inventory/defaults_locator_guard.csv`'s `from_covered`
column), so the parse it ranked best *was* the record's last field read as property tags. That is what turned the
policy question into a defect: a start inside a committed record field is not a defaults block under any floor.
The other 33 moved to a different block-shaped start the guard leaves.

**What the adoption costs, named.** 199 classes still get no file for naming no declared property, 137 have no
candidate, and 6 hold a parse the class does not account for (17 properties withheld, against 491 before). The one
class that lost a two-property block -- `HighlightStaticMeshActor` -- carries a one-tag block at the record's own end
now. Whether a one-tag block is *complete* for its class stays unmeasured, and no byte test can decide it:
`class_defaults_misses.csv` still calls each of the 317 `single-declared`, which is the verdict rule's honest answer,
not the emitter's.

**The per-class artifact, and the gate.** `--sweep -o inventory` now also writes
`inventory/class_defaults_emit_classes.csv` (2,319 rows: status, start, the start's origin in the guard's candidate
set -- `candidate` 1,670 / `group-end` 313 -- the tag count, the one-tag bit, and where the unguarded chooser put
its start). `--check` without the dump reads it against `class_defaults_per_class.csv` and requires the emitter's
start to be the locator's on **every** class -- the renderer was 85 blocks short of the locator before this change,
and that gap is now zero by gate. Corrupting one row's start makes the check fail naming the class
(`StargateMenus.RightLockingMenuPanel: locator start '155', emitter start '999'`), so the gate bites.

**The only value oracle the build ships is unchanged.** `--verify` reads the two `defaultproperties` sections the
script text retains (`Core.Locale`, 50 shipped properties, and `GUI.SGVertScrollBar`, 13): 1 matched, 1 differ, 61
shipped-only, both inside a block comment, exactly the counts this page quoted before the change. Neither class is
among the 313 (`Locale` has no candidate; `SGVertScrollBar`'s two-property start is the same on both choosers), so
the adoption moves no value the one oracle can check.

**What the tree gains.** Eleven of the twelve container panels now have a file -- the one-tag child pointer at
their record's end -- and `GUIListBox`, `CoopPlayerPanel` and the rest place their list from it. The emitter's
subobject walk follows those references, so the rendered tree grows by **358 references and 1,024 inline
properties** with no new decode: the panels' children were already exports with readable blocks.
`MultiplayerServerPanel`'s block is empty, so no rule gives it one.

## The 342 withheld classes get a reason, and 179 read one byte per name

`--explain` answers why a class is not emitted, and until now it answered at the wrong scope: it walked the
**unguarded** candidate list and printed payload sizes, so its buckets did not describe the ledger they explain --
the guard had already moved starts on 228 classes, and 227 of those are classes this mode counted differently.
It now walks `pick_both`'s guarded set, the same pick `render_class` takes, and writes one row per withheld class
(`inventory/class_defaults_withheld.csv`, `make defaults-withheld`): the reason, **which parse the row describes**,
and the tag shape that settles it. `--check` without the dump refuses a ledger whose rows are not exactly the
classes `inventory/class_defaults_emit_classes.csv` does not call clean, with the same status on each, so the two
artifacts cannot drift apart; that is the gate this PR adds, and corrupting one row's status makes it fail naming
the class.

`parse` matters because a withheld class has up to three readings: the pick the ledger withheld (`chosen`), the best
parse its own candidate set still holds after the floor refused it (`candidate`), and a parse only the *unguarded*
list holds (`unguarded`) -- the reading the older mode reported. A `none` row holds no parse on either list.

<!-- generated:defaults-withheld -->
| reason | classes | parse the row describes | what it says |
|---|---:|---|---|
| `partial` | 5 | chosen 5 | one tag names a declared property and the rest name nothing the class's chain declares |
| `names-no-declared-property` | 196 | candidate 196 | the best parse names none of the class's properties |
| `no-candidate` | 137 | none 85, unguarded 52 | no offset parses two tags to the payload's last byte |

| class | tags | declared | undeclared | one-byte undeclared | trailer | the declared tag | its kind | its type | type agrees | the first tag | its type |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|---|
| `Engine.ArmorPickup` | 2 | 1 | 1 | 0 | 12 | `bDirectional` | UBoolProperty | Invalid | **no** | `ConsoleCommand` | Name |
| `GamePlay.SP_Timer` | 2 | 1 | 1 | 1 | 0 | `bBlockPlayers` | UBoolProperty | Byte | **no** | `bBlockPlayers` | Byte |
| `IpDrv.ClientBeaconReceiver` | 5 | 1 | 4 | 4 | 0 | `bAlwaysTick` | UBoolProperty | Class | **no** | `bAlwaysTick` | Class |
| `IpDrv.MasterServerClient` | 4 | 1 | 3 | 3 | 0 | `Class` | UClassProperty | Vector | **no** | `Class` | Vector |
| `StargateMenus.MultiplayerMapFileList` | 2 | 1 | 1 | 0 | 0 | `WinLeft` | UFloatProperty | String | **no** | `WinLeft` | String |

| reading | classes |
|---|---:|
| every tag in the parse is one byte wide | 179 |
| no parse at all, on either candidate list | 85 |
| a parse only the unguarded list holds | 52 |

338 withheld: the locator's 333 classes with no block (`inventory/class_defaults_per_class.csv`) plus the 5 whose parse names a declared property, and every class with no block is here -- `inventory/class_defaults_withheld.csv`, written by `python3 tools/defaults-emit.py --explain -o inventory` and rendered here by `--explain-doc`.
<!-- /generated:defaults-withheld -->

**The ledger is the locator's no-block population plus six.** Every class the locator reports with no block
(`inventory/class_defaults_per_class.csv`, `defaults=0`) is here, and the only rows it does not report are the six
whose parse names a declared property and leaves the rest unaccounted for -- a candidate the two-property floor
calls `type-contradiction` five times and `single-property` once (`inventory/class_defaults_misses.csv`). So the
emitter and the locator withhold the same classes; they differ in what they call the reason, and both are now
stated instead of counted.

**The six are one shape, and it is not a block.** Each of them carries exactly one tag whose name the class's chain
declares, and every other tag names something no class in that chain declares:

* **Five of the six carry a declared tag whose type its kind forbids** -- a `Bool` typed `Byte`, another typed
  `Class`, a `Float` typed `String`, a `Class` typed `Vector`, and a `Bool` typed `Invalid`. Those are exactly the
  five rows `inventory/class_defaults_misses.csv` calls `type-contradiction`; the sixth,
  `Engine.PlaylistParserBase`, types its declared `SpecialChars` as an `Array`, which agrees, and the parse is
  withheld because of the undeclared tag in front of it instead.
* **The undeclared side is where the bytes are wrong.** `Engine.ArmorPickup` reads `ConsoleCommand` as a 147-byte
  `Name` and leaves a 12-byte trailer; `Engine.PlaylistParserBase` reads `DT_VerticalSprite` as a 16-byte `Byte` and
  tiles exactly. A 147- or 16-byte value under a `Name` or `Byte` tag is not a length this reader decodes anywhere
  else in the corpus.
* **The other four read one byte per name**: `GamePlay.SP_Timer` ends on `Core` (one byte, typed `Float`),
  `StargateMenus.MultiplayerMapFileList` on `Core` (two bytes, `Invalid`), and `IpDrv.ClientBeaconReceiver` /
  `IpDrv.MasterServerClient` read three or four more one-byte tags named `Lighting`, `Movement`, `LightColor` and
  `Class`. Those are the class record's own reference words -- a package, a class and three record fields -- read
  as tag names, which is the same residue `inventory/class_defaults_nostream.csv` measures from the other side.

**And that width is the whole population's tell.** Of the 342 rows, the ones whose every tag is one byte wide are
the majority of each reason: 127 of the 199 that name no declared property, 49 of the 137 with no candidate, and 3
of the 6. A one-byte tag naming an undeclared name is the shape of a compact index, not of a property value: a
value is one byte only for a `Byte` or a `Bool`, and those tags carry their own type nibble. So the parse in these
rows is reading the record's pair list -- which is why no floor, no guard and no type map recovers a block from
them, and why the ledger says `no block` rather than `unrendered`.

**The renderer's own scope is now a row on the status table.** `class defaults decoded` counts the locator's
`fully_declared` population, which is the floor-of-two verdict: 1,664 of 2,319. The renderer emits **1,977**
blocks, because a one-tag block is emitted when the class accounts for it and the locator's floor refuses a verdict
on 313 of them. Two scopes, two rows -- the second is `defaults blocks emitted (renderer)` in `docs/STATUS.md`,
cited to `inventory/class_defaults_emit_classes.csv`. Neither row is a correction of the other: the difference is
exactly the one-tag population, whose completeness is the question `MIN_PROPERTIES` still leaves open.

## What the values name: the defaults channel into class reach

A rendered block is also a reference graph, and that graph is a content channel `docs/CUT_CONTENT.md` needs: a
`class'X'` value is instantiated whenever the class carrying it is, and a map never spells it. `tools/defaults-refs.py`
reads those values out of the same blocks this renderer emits -- it imports this tool's locator, guard and value
decoder and observes `render_ref`, so the population is exactly the `clean` rows of
`inventory/class_defaults_emit_classes.csv` (**1,981** of 2,319) and no block is located twice or differently --
and writes `inventory/defaults_refs.csv`.

The artifact aggregates the graph and nothing else: `source_package, source_class, scope, kind, target_package,
target_class, refs`. No property value and no object name is written, because a target is the *class* a value names,
which `inventory/classes.csv` already carries. Measured on this build:

* **2,085 rows over 5,201 values**: **891** in 760 rows are `class-literal` (`class'X'`), naming **496 distinct
  classes -- every one of them declared in the tree**, which is what says the references resolve and not just parse;
  the other 1,325 rows are `object` values, where the class reached is the *value's* class (`Texture'..'` names
  `Texture`) and the target is a resource rather than an instance, so `tools/class-reach.py` does not treat them as
  edges.
* **293 rows are inside a `Begin Object` block** (`scope=subobject`): the value is a subobject's default state, but
  it is still instantiated with the class, so the reach closure accepts both scopes.
* The mean carrier is small and the outliers are the interesting ones: **`JaffaHorusL` 43, `Replicator` 33,
  `Oneill` 32, `BloodHit` 31, `Carter` 31, `BotGuide` 17** -- the AI and character classes are handed out by
  defaults, which is the same statement `docs/systems/AI.md` makes from the map side ("no AI controller is placed").

`tools/class-reach.py` turns this into **190 more reached classes** (144 that were `unreferenced`, 40
`code-referenced`, 6 `type-referenced`), 135 of them at one hop, and `docs/CUT_CONTENT.md` carries the resulting
table. The check that keeps it honest is dump-free: every source class must still be a `clean` block in the emit
census and no package the census counts zero object values for may carry rows.

    python3 tools/defaults-refs.py DUMP/System -o inventory   # writes inventory/defaults_refs.csv
    python3 tools/defaults-refs.py --check                    # what `make ci` runs


## A delegate is a name in the text, and a float needs its digits

Two rules close the writer's residue from 26 blocks to **2**, and the text path now compiles **1,978 of 1,986**
located blocks byte for byte (identity re-encode stays 1,986 of 1,986).

**A delegate default is `{object, name}` and the text carries the name.** `prop-stream` types the tag as a two-byte
String, so the renderer had been writing the two compact indices as a quoted byte echo (`"\x02\x24"`), which the
writer could only refuse -- and in **4** of the 5 blocks that echo also broke the rendered line, because the bytes
contain a `"` or a newline. The tag is the class whose function handles the event plus that function, and all **39**
delegate tags in the corpus bind the class to a function it declares: `__OnWatch__Delegate=BeingWatched`,
`__OnXControllerEvent__Delegate=InternalOnXControllerEvent`. The renderer now prints the handler's name and the
writer emits `write_index(class export) + write_index(function name)`, which closes those 20 blocks and the four
line-shape ones with them.

**A float must be printed at the shortest precision that repacks to the same `float32`.** `round(v, 6)` is not that
decimal: `0.5859375` (a rotator's `00 00 16 3f`) became `0.585938`, which is `08 00 16 3f` -- one float32 step away
and a byte in the diff (`GamePlay.LavaVolume.ViewFog`). `format_float` now widens the significant digits until
`struct.pack("<f", float(text))` matches, so `1.0` stays `1.0` and values like `0.5859375`, `0.1953125` keep exactly
the digits they need.

**What was left was two blocks and one row, none of them an element grammar, and all three are closed:** the
enum table folds this build's preprocessor branches (`Engine.TexModifier`), the member census reads an inline
`enum` (`Engine.Brush`), and an object reference names its Outer (`StargateVehicles.GoauldKillerDroid`). The text
path compiles **1,981 of 1,981** located blocks byte for byte, **0 differ**, **0 refused**.

    make defaults-write     # inventory/defaults_write.csv and docs/COMPILE.md's generated block

## The last row: an object reference names its Outer

The one block that differed was not a duplicate name index. `StargateVehicles.GoauldKillerDroid` sets
`TakeHitSound` twice and the shipped values are `Sound'AlkeshBomber.TakeHit'` and `Sound'GoauldDrone.TakeHit'`:
**two imports of one spelling** whose *class* package is `Engine` (the Sound class lives there; the sounds are
subobjects of two class exports of this package). The renderer spelled the class package for an object reference,
so both rendered as `Sound'Engine.TakeHit'`, the text lost which object each tag meant, and `View.ref` could only
reach the first -- the name table was never ambiguous.

`outer_object()` names the import's Outer and only falls back to the class package when there is none, and
`View.ref` keys its import table on that same owner. **773** object tags in **407** located blocks carry an Outer
that is not the class package; 406 of those blocks had a single candidate under the old key, which is why the
spelling had never mattered before and why this was the only block that differed.

