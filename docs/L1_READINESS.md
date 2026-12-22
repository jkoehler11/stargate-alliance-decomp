# How far each class is from compiling clean (L1)

`docs/STATUS.md`'s compile row is the emitter's own set from 2026-12-15 — `classes whose bodies compile to the
shipped bytes (L1)`, **1,200 of 1,200** classes that carry a body (`inventory/l1_ready.csv`); the page used to
leave L1 at `--` because nothing measured compilation, and the row's source line states what the number is
(reproduction, not a boot). What *is* measured is the distance the emitter itself reports: `tools/uscript-emit.py` decides every body in the dump — modelled byte-identically, or
refused with a reason — and `tools/l1-ready.py` joins its two outputs per class into `inventory/l1_ready.csv`. The
block below is generated from that artifact (and the two joins beside it) by `tools/l1-ready.py --write-doc`, and
`make ci` fails when it drifts from it.

<!-- BEGIN l1-ready -->
**Every walked body is modelled, and every modelled body is the package's own bytes: 11,689 of 11,689** (`inventory/uscript_emit.csv`; the `emit_differ.csv` census reads 0 differing and the residue from the same run is empty). **1,200 classes carry a body and all 1,200 are fully covered**, so the emitter's verdict is no longer what stands between a class and a rebuild.

| set | classes | bodies |
|---|---:|---:|
| **fully covered today** -- every body modelled, so nothing in the emitter blocks them | **1,200** | 11,689 |
| **one refusal away** -- a single body stands between the class and coverage | **0** | 0 |
| the rest | 0 | 0 |

**The class side of the same join** (`inventory/classes.csv`, 2,319 class rows): **1118 rows carry no body at all**, and none of them declares a non-native function, so nothing that has a body is missing from the walk.

**1 bod in this walk is compiled from a declaration recovered from the body's own bytes**, not from the class text (`BotScarab.DoBury`; `decl=recovered` in `inventory/uscript_emit.csv`). The class's file stops before the function, so the reading comes from its bytecode and the evidence is the emitter's own output: the emitted bytes equal the shipped ones. The recovery is an **input** (`symbols/recovered_decls.csv`), keyed by class and function, so a plain run reproduces the artifact and a wrong declaration shows up as a differing body rather than as a silent skip.
<!-- END l1-ready -->

## What the distance is now

Every class that carries a body is **fully covered**, and no body is refused, so what stands between a class and a
rebuild is no longer an unmodelled family of statements — it is the changed-body experiment below. The wall this page
used to name (nested blocks, two-statement bodies, control flow) was crossed one family at a time, and each family was
extended until *every* body in it matched rather than until most did; the refusal histogram is empty rather than small.

Two things the number is **not**. It is not a compiler score: a modelled body is the package's own bytes, so a fully
covered class regenerates as the shipped file. And it is a body count over the classes the corpus spells — with one
exception, now covered: `BotScarab.DoBury` had **no source text at all** because its class file is a fragment, and it
is modelled from a declaration recovered from the body's own bytes (`symbols/recovered_decls.csv`, `decl=recovered`
in the artifact). The evidence for that one is not a reading of the text — there is none — but the emitter's own
output: the emitted bytes equal the shipped ones, and a wrong declaration would surface as a differing body rather
than as a silent skip.

The block's class-side count is of **table rows**, not names: `ACTION_ChangeVehicleStatus` ships in two packages under
one name, so 1,201 rows meet the walk's 1,200 class names. The classes the block does not count are the ones with no
non-native function and no state body — there is nothing in them to emit.

## Reproduction is not compilation

Three measurements bound what the sets above prove, and the boundary matters more than the count:

1. **Every modelled body is byte-identical to the shipped package** — the `differ` column of `inventory/uscript_emit.csv`
   is zero on every row, and the whole-corpus run's own census (`inventory/emit_differ.csv`) reads zero differing.
   The emitter supplies the bytes; it does not copy them.
2. **Every package rebuilds byte for byte.** `tools/pkg-write.py --rebuild` reports **18 of 18**, each with *100% of
   bytes accounted for, 0 gaps*: header, name/import/export tables and every payload explain the whole file, so no
   region has to be invented by a writer.
3. **Every class that has a body has all of it modelled** (`inventory/l1_ready.csv`, joined to `inventory/classes.csv`
   in the generated block above).

Put together, a class in that set can be regenerated end to end today and the result is the shipped file. That is
*reproduction*, not compilation — which is exactly where the remaining risk sits.

### What has not been exercised

* **A body that differs from the shipped bytes, in a scored corpus run.** `tools/uscript-boolflip.py` (`make
  bool-flip`, `inventory/uscript_boolflip.csv`) is that run (2026-12-15): it flips every `true`/`false` keyword
  inside every function/event body of the extracted tree that is not inside an arm this build did not compile
  (`uscript-package.active_arms`), recompiles the corpus from that text, and checks the prediction — a bool
  literal is one opcode byte (`0x27`/`0x28`), so a differing body must keep its shipped length and move only
  swapped bool bytes, and a body with no bool literal must stay the shipped bytes. **8,065 of 11,689 bodies are
  identical (the control), 3,624 differ, 0 refused; all 3,624 differing bodies are pure bool swaps (0 mismatch),
  7,864 bytes moved for 7,887 literals flipped** (`unmoved` 23 — literals in text the emitter did not compile as
  part of that body, e.g. a `#ifdefPC` arm inside `Engine.GameInfo.Login`'s active body). Differences are also
  exercised in the *change loop* described further down — an edited source compiled into a differing body,
  installed at its shipped payload size and booted — and the plain corpus run stays at 0 differing by
  construction, because it scores the shipped text.
* **A payload whose size changes.** Exercised in both directions since the field that carries the script's in-memory
  size is written with the body (`--size-field auto`): one body 50 -> 52 bytes and one 50 -> 47, each booted, each
  showing its new value on the title screen (the last section). It is no longer only `tools/l1-change.py`:
  `tools/uscript-package.py` re-lays a **whole package** with every emitted body and its size dword, and
  `tools/build.sh --emit --edit` runs an edited class through the pipeline (17 packages identical, 1 expected edit,
  deterministic across two runs — `docs/COMPILE.md`). What is still one payload at a time is the *boot*: no disc
  built from a regenerated `System/` has been run.
* **Loading a class rebuilt from a compiled body of a different length.** Measured: a payload two bytes longer and one
  three bytes shorter, each with its size field rewritten, each booting and repainting -- the last section's table.
* **An edit that changes the class's declaration set.** Built both ways and measured as a round trip rather than a
  boot: `tools/uscript-package.py --drop` removes a declaration's export, payload and text and relinks the member
  chain, `--add` writes one from the front's rules, and the two are inverses -- drop then add is the shipped
  `StargateMenus.u` byte for byte, add then drop the dropped file (`inventory/package_add.csv`, `docs/COMPILE.md`).
  A declaration the corpus does not carry is written too: its name is one entry appended, and its body is compiled
  by the emitter from the tree once its record exists (`--compile-tree`, the last section of this page). **A
  declaration that takes arguments is written too (2026-12-01):** its parameters and its return value are records of their
  own, and `--add` now builds them from the declaration with the shipped table positions, the override set and
  the member link its drop recorded -- **six of seven** declarations drop and add back byte for byte, including
  one whose base is in another package, one whose base is two levels up a chain that leaves the package, and one
  whose return is a struct (`inventory/package_children.csv`, `docs/COMPILE.md`). The one that used not to,
  `InGameMenu.ButtonClick`, now closes too: the declaration goes back at the offset the cut started
  (`--before @OFFSET`), so **seven of seven** sampled declarations drop and add back byte for byte. A **middle**
  removal is measured too: a `Function` dropped from anywhere in a table renumbers every later record and every
  reference to it (record `class`/`super`/`outer`, each payload front, and the object-record compact indices inside
  every surviving body, property record and defaults tag -- `verify_ref_identity` resolves each through both
  tables), 1,809 -> 1,806 exports on `StargateMenus/XBoxLiveFindGameMenu.Timer` with 1,659 body operands in 333
  bodies, 46 property records and 155 defaults references rewritten and all survivors naming the same object as
  before;
  a surviving body that still calls a removed record by index (`VirtualKeyboardPanel.UpdateKeyboard`) is refused
  naming the caller (`docs/COMPILE.md`). A package whose export table has gained or lost a record has not been booted.

So L1's honest statement today is: *"every class with a body regenerates identically, 18 of 18 packages re-encode with
every byte accounted for, and a class has been rebuilt from a body this project compiled -- at the shipped length, two
bytes longer and three bytes shorter -- and the title screen shows a value that body computes."* What would move that
line next is not a length at all: it is a body using a construct the shipped corpus does not exercise, which is a
front-end question rather than a loader one.

## The changed-body experiment: first attempt (2026-11-22)

The section above says the missing step is "a body that differs, assembled and loaded". That experiment was started, and
it did not finish. What it established is worth recording, because each item is a fact the next attempt starts from.

**A function's payload is not its script.** For `StargateGame.LogDropped` the 34-byte payload is a **24-byte header + the
3-byte script `04 0b 47` + a 7-byte epilogue**. `uscript-dis.locate` already states this rule (`start = name_end + 16`,
`end = n − 7`, or `n − 9` for a Net function), and any writer has to splice inside those bounds rather than replace the
payload.

**A changed script moves more than its own bytes.** Replacing those 3 bytes with 9 (`return 666;` plus the epilogue) grows
the payload 34 → 40, and the file **3031678 → 3031705**: +27 bytes, so **21 of them are not the payload**. The export table
grew because payload offsets crossed a compact-index boundary — which is exactly the circularity `pkg-write`'s docstring
warns about, and it means the header's three table offsets are not a constant shift.

**Patching the header was necessary.** The first run left the header pointing imports and exports at their original
addresses, and the reader called the result `unaligned`; writing the measured `names` / `imports` / `exports` positions back
(offsets 16, 24 and 32) is part of any writer that moves a payload.

**But the `unaligned` that survived that fix was not the writer's fault — it was the experiment's own.** `e["index"]` is
**0-based** in this reader (export 5464 carries index 5464), and the tool resolved a function by returning `i + 1`. So it
rewrote the export *after* the one it named, reported success on the size it had chosen, and left the reader to discover a
payload whose six leading indices ended on the wrong name. Correcting the base to `e["index"]` closes it:

| | |
|---|---|
| script | 3 → 9 bytes (`04 0b 47` → `04 1d 9a 02 00 00 04 0b 47`) |
| payload | 34 → 40 |
| file | 3,031,678 → 3,031,684 (**+6**, no table growth this time) |
| read back | script **exact**, every other payload **untouched** |

So the container **does** accept a changed body of a different length, and `tools/l1-change.py` reproduces that on demand.
The lesson is worth keeping: an off-by-one in a verification harness looks exactly like a broken writer, and this one was
recorded as a writer defect for a few hours.

**What is still untested is the load.** Nothing has been handed to the game: the bytes are accepted by this project's
reader, which is not the same claim as xemu accepting them. That is the next experiment, and it needs the ISO rebuilt with
the changed package rather than another parser.

> **2026-12-22:** the open experiment of this page, a disc with a whole rebuilt `System/`, has been run. The game plays from
> it: `docs/REBUILD.md`, *The game runs from rebuilt packages*. The sentences "nothing boots" below were true when written.

## The load test: the game boots with a body this project wrote (measured 2026-11-22)

Everything above is this project's reader agreeing with itself. This section is the other question — whether the game
accepts the bytes — and it does.

| | |
|---|---|
| package | `System/StargateGame.u` 3,031,684 bytes, sha256 `99029b19508bad974ef83e7cad880f762c5125a8ca17b8664517d6ae0c9a4878` |
| what changed | `StargateGame.LogDropped`, script 3 → 9 bytes, payload 34 → 40 |
| ISO | `sg1-changed.iso` 2,258,370,560 bytes, sha256 `38007f94f25aa9012698a2788a4f70f9fdba1d0f1c94aa5e5e816d6503de72d3` |
| boot | xemu, debug BIOS, reached the **title screen** — frame sha256 `727f79272889085f99bb00a826a4a119cb2f36d065f45a78c91791bb00769a44` |
| frames | two shots 25 s apart were **identical**: the title screen is static, not a crash loop |

The ISO is the same size as the original, because six extra bytes fit inside the sector padding — worth knowing before
anyone reads a matching size as "nothing changed".

**What this proves:** the game's own package loader parses a package whose payload this project wrote, at a different
length than the original, and boots to the title. **It also then freezes there and ignores input**, which the control boot
does not — so read this table as "the loader got that far", not as a working build. The matrix below is the result that
matters. That is the claim the reproduction work could not make on its own.

**What it does not prove:** that the changed function *runs*. `LogDropped` is not on the title path, so the boot exercises
the loader and not the new script. A behavioural test needs a function that fires during a boot, and a change whose effect
is visible — the next experiment, not this one.

**A note on the failure that looked like one.** The driver reported `differing pixels: 0 (threshold 200) FAIL` between the
70 s and 95 s frames. That is not the game failing to render; it is the driver assuming the screen would keep changing. A
static title screen is the success case here, and the harness reads it as a repaint failure — so the frame has to be
looked at, which is how this section exists.

The frame is not committed: it is game content (see `AGENTS.md`). The hashes above are the evidence, and the ISO and dump
copy are reproducible from `tools/xemu/build-xiso.sh` and `tools/l1-change.py`.

## Structural changes freeze the game; in-place byte edits do not (measured 2026-11-22)

Six builds, one variable at a time. "Responds" means the pad taps changed the frame (`pad=start` then `pad=a`, pixels
differing against the previous shot); "frozen" means two shots 25 s apart were byte-identical and the pad did nothing.

| build | change | file size | payload offsets | result |
|---|---|---|---|---|
| original | — | 3,031,678 | — | title, **responds** (48,350 / 74,254 px) |
| no-op rebuild | none | 3,031,678 | unchanged | **byte-identical** to the shipped package (`89d9f93c…`) |
| in-place | `QueueForceFire` `IntConst 8192 → 8193` | 3,031,678 | unchanged | title, **responds** (25,130 / 69,014 px) |
| relayout | `LogDropped` script 3 → 9 bytes | +6 | every payload after the target moves | title, then **frozen** (0 px) |
| insert | `LogDropped` script 3 → 9 bytes | +41 | payloads fixed, tables move | **frozen** |
| pair | `LogDropped` +6 **and** `FinishAlerting` −6 | **3,031,678** | payloads between the two move | **frozen** |

What the matrix says, and what it rules out:

- **Not size.** The pair build is byte-for-byte the original length and still freezes; the in-place build changes four
  bytes and passes.
- **Not content hashing.** If the game verified package digests, the in-place edit would fail too. It does not, so
  `System/Packages.md5` is not gating this.
- **Not the bytes themselves.** The no-op rebuild regenerates the package exactly, so the writer's model of the container
  is faithful when nothing moves.
- **It is structural.** The loader accepts the shipped tables and offsets and does not accept a package whose payload
  offsets or table positions differ — even when this project's reader parses the result cleanly and every other payload
  is verifiably identical.

**Consequence for L1**, stated as a constraint rather than an estimate: a recompiled package whose bodies all keep their
shipped lengths will load. A package where any body's length changes will not, until whatever the loader compares is
found. That is a narrower target than "finish the emitter", and it is the one that actually gates a bootable rebuild.

**Next**: find what the loader checks. The candidates in order of plausibility are a summary field this project does not
model, an alignment or ordering rule on the export table, and a length recorded outside the package. The instrument is
the xemu breakpoint harness, not another parser: the question is what the *game* does with the file, so the answer has to
come from the game.

**Two hygiene notes from the same run.** `cp -al dump-local dump-chg` followed by `cp new dump-chg/System/X.u` **writes
through the shared inode** — `cp` does not break a hardlink, so the "pristine" copy was silently modified and the next
experiment ran from changed bytes. Remove the target first. And a function **name is not a unique handle**: `LogDropped`
is carried by two exports and `QueueForceFire` by more than one, so `tools/l1-change.py` now takes `--index` to target
one export exactly.

## The frozen title is a fault, not an idle screen (measured 2026-11-22)

Sampling EIP for 170 s over the rebuild that "hung" gave **one distinct address in 680 samples** — the guest was not
waiting for input:

| register | value | what it means |
|---|---|---|
| `EIP` | `0x8001d1ea`, `HLT=1` | the kernel's idle loop; no game code is running |
| `CR2` | `0xfff0007b` | the last page fault was a dereference of an invalid address |
| `EFL` | `0x82` | halted with the sign flag set |

So the game **faulted** while using the rebuilt package and the kernel idled; the title still on screen is the last frame
it drew. Every earlier sentence of the form "the game ignores input" described a corpse, and the driver's
`differing pixels: 0` was reading a stopped guest, not a static screen.

## Payload offsets are the constraint (measured 2026-11-22)

One more build separates the remaining factor, and it changes the conclusion. Insert six pad bytes **before the imports
table**, patch the header's two table offsets, change nothing else: every payload keeps its offset, the file grows by 6,
and the tables move.

| build | file size | payload offsets | result |
|---|---|---|---|
| original | 3,031,678 | — | responds (48,350 / 74,254 px) |
| in-place `IntConst` edit | 3,031,678 | unchanged | responds (25,130 / 69,014 px) |
| **table shift +6, no content change** | **3,031,684** | **unchanged** | **responds (26,664 / 66,837 px)** |
| relayout (`LogDropped` +6) | 3,031,684 | every payload after target moves | fault |
| insert (payloads fixed, tables moved) | 3,031,719 | target offset jumps to end of region | fault |
| pair (+6 and −6) | 3,031,678 | payloads between the two move | fault |

The middle row is the one that matters: **a different file size and moved tables are fine**. The combinable facts are now
narrow and they agree:

- file size may change;
- the three tables may move, and their content may change;
- payload **content** may change in place;
- payload **offsets** may not.

That last one is what a length-changing body edit cannot avoid: growing one payload pushes every later payload along, and
the loader faults on a package where they have moved — even though this project's reader accepts the file and every
payload is verifiably identical.

**Consequence for L1, now a hard constraint rather than an estimate.** A recompiled package loads only if every payload
keeps its shipped offset. In this package that means a body may not change length in the middle of the file: there is no
slack inside a payload (`LogDropped` is 34 bytes = 24 header + 3 script + 7 epilogue) and no way to give one payload more
room without moving the next. Either the loader's reason is found and worked around, or the first bootable recompile is
restricted to same-length bodies — a real and useful target (the emitter already reproduces bodies exactly), but not the
general one.

**Next instrument, unchanged and now better aimed:** the fault is a dereference of `0xfff0007b`. Finding the instruction
that forms it — breakpoint on the page-fault handler, read the stack at the fault rather than after the kernel idles —
names the loader field that was read. That is a job for the debug harness, not for another parser.

## The first body from edited source that the game boots (measured 2026-11-23)

Every earlier boot used a body this project *chose*; this one used a body the **emitter produced from source it had never
seen**. The chain, with nothing hand-assembled:

| step | value |
|---|---|
| source | `Engine/GameInfo.uc` `GetDefenderNum`: `return 255;` → `return 200;` |
| emitter | `ours = 042cc8040b47`, `theirs = 042cff040b47`, verdict **`differ`** — both six bytes |
| splice | export index **16777** in `Engine.u`, same length: file 3,090,635 → **3,090,635** |
| package | `Engine.u` sha256 `9c4c07ff87429c1190f79b8d27df3f5c6bc4f3810489c9216342d06d137883d0` |
| ISO | 2,258,370,560 bytes, sha256 `3919efaf002487a45d4d662606f09acd316af9e7cb577be1f7ad66c3b319d646` |
| boot | title, then `pad=start` and `pad=a` both repaint — **6,216** and **55,854** px |

The emitter had been scored only against bodies it reproduced exactly, so "it emits bytes" and "the game accepts those
bytes" were separate claims. They are now the same claim: this is the first time a byte sequence generated from edited
source has run inside the game.

**What it proves:** a compiled body at the shipped length is accepted, and the package containing it boots and takes input.
**What it does not prove:** that the value is *observed* — `GetDefenderNum` is not on the title path, so this exercises the
loader and the script's presence, not its result. And it does not lift the length constraint: the body was chosen because
`255` and `200` share the `IntConstByte` encoding, which is exactly the property a general recompile cannot assume.

**The method it establishes** is the useful part: edit source → run the emitter → read `ours` from
`inventory/uscript_emit.csv` → splice by index at the same length → build the ISO → boot with the pad steps. That is the
loop a recompiled package will have to survive, and it now has a working example.

## Fitting a compiled body back to its shipped length (measured 2026-11-23)

The previous section's body happened to come out at six bytes. This one does not, and the difference is the whole point:
`return 0` compiles to `0425040b47` — **five** bytes, one shorter than the shipped body — which a length-changing splice
would have refused (or faulted on, if forced).

`tools/uscript-fit.py` closes that gap by using the encoding the compiler itself varies, not an invented no-op:

| step | value |
|---|---|
| source | `Engine/GameInfo.uc` `GetDefenderNum`: `return 255;` → `return 0;` |
| emitter | `ours = 0425040b47` — **5 bytes** (`04 25` = `IntZero`) |
| fitted | `042c00040b47` — **6 bytes** (`04 2c 00` = `IntConstByte 0`, same value) |
| splice | index 16777, 6 → 6: `Engine.u` 3,090,635 → **3,090,635** |
| package | sha256 `dc8da69effaabd4f394f666fd9741089ac155b214910bd961aed0d9286504d53` |
| ISO | 2,258,370,560 bytes, sha256 `013cac57a6049733e6c67eaac7e964997fa4fec1ba086507ee5e20f1e25aa97e` |
| boot | title, then both pad taps repaint — **25,334** and **68,747** px |

The same integer can be written `IntZero`/`IntOne` (2 bytes), `IntConstByte` (3) or `IntConst` (6), so a value that compiles
short can be **widened** to reach the shipped length without changing what it computes. `--check` holds five fittings and
two refusals: a value that needs more bytes than the target (`400` in six) is refused rather than approximated, because
this bytecode has no no-op to pad with and silently truncating a constant is not a fitting.

**What this proves:** the emitter's output is not required to match the shipped length by luck — the length can be met
deliberately, at the source level, and the game boots the result.
**What it does not prove:** that a body which *needs* more bytes can be made to fit. That case is the remaining wall, and it
only moves by finding what the loader dereferences (`CR2=0xfff0007b`) or by shrinking the compiled code itself.

The working loop is now three tools in order: `uscript-emit.py` (source → bytes) → `uscript-fit.py` (bytes → shipped
length) → `l1-change.py --index` (bytes → package, same length) → `build-xiso.sh` → `drive.py` with the pad steps.

## The fault address is a kernel hardware probe, not a package pointer (measured 2026-11-23)

The previous section read `CR2=0xfff0007b` as a corrupted pointer and proposed finding "the loader field that was read".
That was an over-read of the evidence. `-d int` on the emulator records the faulting instruction, and the disassembly says
something else:

```
49fe1:  f6 05 7b 00 f0 ff 80   testb $0x80,0xfff0007b
```

An absolute operand — `testb $0x80` against a **hardcoded address** — so `0xfff0007b` is not formed from package data at
all. It is an unmapped hardware window that the kernel touches on this path, and the fault is the kernel's own probe
failing, in code at `0x80049fe1`, with `EAX=1`, `ECX=0x3f8`, `EDX=0x3f9` (COM1's data and interrupt-enable ports) live in
registers. The surrounding instructions store a flag at `0x8005049e`, compare against `0x8005049c` and install
`0x8004a320` — kernel bookkeeping, not a game object.

**So the useful question is not "which loader field was read".** The guest is idle (`EIP=0x8001d1ea`, `HLT=1`) because the
game's work has stopped, and the page fault is a symptom on the way there, not necessarily the cause. The next instrument
is a breakpoint on the halt and on the kernel's exit path, to see what the game called last — not another read of the
package.

**Two measurement notes that cost time and will cost it again:**

- `pmemsave` takes **physical** addresses. The guest runs paged (`CR0` PG set, `CR3=0xf000`), so a dump of physical
  `0x80000000` is not linear `0x80000000` — the first dump disassembled to `...` (zeros) and looked like a missing kernel.
  In this build the kernel is identity-offset: linear `0x80049fe1` is physical `0x49fe1`, which is why the low-memory dump
  shows the faulting instruction.
- `xemu` merges its settings file with the command line. Passing `-machine`/`-drive` for something the config already
  defines fails with `drive with bus=0, unit=0 (index=0) exists`, and the run exits in seconds with an empty log — three
  attempts died that way before the config-only run worked. To add a QEMU flag, put the machine in the config and pass only
  the flag.

## The fault is specific to the rebuilt package (measured 2026-11-23)

The same emulator flags on both builds, 100 s each:

| ISO | log | page faults |
|---|---|---|
| original | 161,944,027 bytes | **0** |
| rebuilt (`LogDropped` 3 → 9, relaid out) | 43,213,771 bytes | **1**, at `IP=80049fe1` |

So the fault belongs to the rebuild and not to the emulator or the machine: the original never executes the instruction
that touches `0xfff0007b`.

Put together with the disassembly (`testb $0x80,0xfff0007b`, an absolute operand, COM1's ports live in registers) and the
idle end state (`EIP=0x8001d1ea`, `HLT=1`), the reading that fits all three observations is:

1. the game reaches a **fatal condition** while using the rebuilt package;
2. the kernel's error-reporting path runs, touches a device window that is unmapped here, and faults;
3. the machine ends in the idle loop, with the last frame — the title — still on screen.

That ordering matters for what to do next: **the page fault is not the bug, it is the report of the bug.** Chasing
`0xfff0007b` further would be chasing the messenger, which is why the previous section's "find the loader field" is
withdrawn rather than merely unconfirmed.

**What the next experiment has to separate** is "payload offsets changed" from "a payload's size changed", because every
build that faulted changed both. The clean test is a rebuild that moves payloads without changing any size: write the same
payloads in a different file order, update the export offsets, and leave every byte and length intact. If that faults,
offsets alone are fatal and the constraint is exactly as stated; if it boots, size is implicated after all and the
constraint is narrower than this page currently claims.

**A note on the failed attempt inside this one.** Reading the kernel stack to name the caller did not work: `ESP` was
`0xd016514c`, and the dump at physical `0x16514c` was solid `ff000000` fill, not a stack. The alias arithmetic was a guess
(`0xd0000000` treated as a flat RAM alias); the correct resolution needs the page tables (`CR3=0xf000`,
`tools/xemu/vamap.py`). Recorded so the next session starts from the page tables instead of repeating the guess.

## The constraint is a payload's size, not its offset (measured 2026-11-23)

Two builds settle it, and one of them contradicts the section above.

| build | payload sizes | payload offsets | result |
|---|---|---|---|
| in-place `IntConst` edit | unchanged | unchanged | plays (25,130 / 69,014 px) |
| **every payload shifted +4 bytes** | **unchanged** | **all 13,425 moved** | **plays (21,885 / 68,326 px)** |
| pad the tables by 6 | unchanged | unchanged | plays (26,664 / 66,837 px) |
| **valid 5-byte body spliced into a 3-byte one** | **34 → 36 bytes** | later payloads move | **faults** |
| relayout 3 → 9 | 34 → 40 | later move | faults |
| insert 3 → 9 | 34 → 40 | target jumps to the region end | faults |
| pair +6 / −6 | two payloads change | between them | faults |

The second row is decisive against the earlier claim: **moving every payload is fine**. A uniform shift changes all 13,425
offsets, leaves every byte and every size alone, and the game plays — so `docs/L1_READINESS.md`'s "payload offsets may not
move" is wrong and is retracted here.

The fourth row is decisive the other way, and it rules out the explanation I wanted: that the earlier faults were caused by
*invalid* bytecode. The body spliced there is `IgnoreTeleport`'s shipped `04 28 04 0b 47` — a real, balanced, shipped body,
not the `IntConst 666` stack imbalance I had been using. It still faults when `LogDropped`'s payload grows 34 → 36.

**So the rule is about a payload's length, not its position:** a payload may move, and a body may change in place, but a
payload's serialised size may not change. Every build that changed a size faulted; every build that did not, played.

**Why that is still unexplained, and what it is not.** The obvious candidate — a length field inside the payload header that
a writer must update — did not hold up: the dword at `+20` matches the script length for only 54 of 3,256 functions, and
the dword at `start − 4` for 561. Neither is the field. So either the length is recorded somewhere this project has not
modelled, or the loader uses the export's `size` in a way that a consistent re-layout still violates.

**What this means for a bootable recompile, unchanged in practice:** bodies must keep their shipped length. That is what
`tools/uscript-fit.py` exists for, and it is verified three times over (the `return 200` boot, the fitted `return 0` boot,
and the shipped-body test above). A compile that *needs* more bytes than the shipped body still cannot load.

## A size change survives the title and dies at the next transition (measured 2026-11-23)

The last test was built to remove every confound in the earlier ones. `IgnoreTeleport`'s body turned out to return `False`
(`0x28` is `False`, not a void token), so splicing it into a void function was the same type mismatch as `IntConst 666` had
been — my "valid body" claim was wrong too. The clean version is `04 0b 04 0b 47`: `Return Nothing`, then three dead bytes
the VM never executes. Semantically identical to the shipped `04 0b 47`, two bytes longer, same return type.

| build | payload | start | then A |
|---|---|---|---|
| original | shipped | 48,350 px | 74,254 px |
| `04 0b 04 0b 47` (**+2 bytes, dead code**) | 34 → 36 | **3,365 px — repainted** | **0 px** |
| every earlier size change (`IntConst`, `False`, relayout, insert, pair) | changed | 0 px | 0 px |

That is a different failure from the ones above it: this build **responds to the first input** and then stops changing the
screen. So a payload's size change is not rejected at load — the title still works — and the damage shows up at the next
transition, which is what a length read *later* would look like (a lazy preload, a size check on first use, or a buffer
sized from the old length).

**What this does not say:** whether the game died at the A press or is sitting on a static screen. Earlier in this page the
same `0 px` was a corpse with the last frame on screen, and only an EIP sample distinguished the two. That sample has not
been taken for this build, so the row above reports what the screen did and no more.

**Where that leaves the rule.** "A payload's size may not change" still describes every build, but it is now known to be a
*late* consequence rather than a load-time rejection, which makes the search narrower: the thing that reads the old length
runs after the title, so it can be found by breaking on the transition rather than by staring at the package format.

**The practical answer does not move:** ship same-length bodies. Every build that kept its sizes played; the fitter exists
to keep them, and it refuses what it cannot fit.

## The late failure is the same corpse (measured 2026-11-23)

The row above left one question open — whether the build that stopped repainting after `pad=a` had died or was sitting on
a static screen. Registers answer it:

| after the transition | value |
|---|---|
| `EIP` | `0x8001d1ea`, `HLT=1` |
| `CR2` | `0xfff0007b` |

That is the same end state as every size-changing build: the kernel idle loop, with the last fault against the unmapped
window. So the `04 0b 04 0b 47` build did not survive the transition and stop drawing — it **died there**, later than the
others only because the payload it changed is not touched until the first input.

**The rule is therefore unchanged and now has its timing measured:** a payload may move, a body may change in place, and a
payload whose size changes loads fine and kills the guest the first time something uses it. Everything that kept its sizes
played; everything that changed one died at the same address.

**What that means for the search**: the code that uses the old length runs between the title appearing and the first
transition, so a breakpoint there is the instrument. Nothing about the package format needs to be re-read first — the
target is now a time window, not a field.

## A halted EIP sample means idle, not dead (measured 2026-11-23)

This page has used `EIP=0x8001d1ea` with `HLT=1` as the signature of a dead guest. It is not a sufficient one. Sampling the
build whose `LogDropped` payload grew 34 → 36 returned that address for **every** sample — 500 of 500 starting at 15 s, and
300 of 300 starting at 60 s — and the same ISO then **rendered its title** in a driver run at 70 s and repainted on a pad
tap at 82 s.

The kernel idles in `HLT` while its threads wait, so a sample can land there for an instant at any time. What distinguishes
idle from dead is the **window**, not the value:

- a build that samples *exclusively* at the idle address across a window in which the original is executing real code is
  stalled or dead;
- a single halted sample, or a handful, says only that the CPU was idle when it was read.

**What this retracts**: statements on this page of the form "the guest is dead here" that rested on one register dump taken
after a known input. They were consistent with the pixel evidence, but the register evidence alone did not establish them —
and on this build it flatly contradicted the driver's own repaint count.

**What survives**: the boot matrix, because it is pixel evidence from the driver with the original as control in the same
run; and the size rule, because it does not depend on any register reading — every build that changed a payload size failed
visibly, and every build that did not played.

**Tooling note (corrected 2026-11-28)**: `tools/xemu/eip-functions.py` did **not** isolate `XDG_DATA_HOME`, so it ran
against this desktop's real `xemu.toml` and `eeprom.bin` rather than the per-run copy `drive.py` makes — and the desktop's
file binds port 1 to a physical pad, which overrode the binding the run's own TOML asked for. It now writes a private base
path, copies the EEPROM, hands SDL the pad mapping, and records the disc it booted (size + sha256) in `out/run.json`; the
last section on this page is what that settled.

## Two instruments disagree on the same ISO, and the difference is input (measured 2026-11-24)

**Retracted 2026-11-28 — the two rows are not the same disc.** The sampler row's run is `~/sg1/work/eip-tap`, whose own
TOML names `sg1-dead2.iso`; the driver row is a run on an image that plays. No sampler run on a playing disc ever read the
idle loop. The conclusion below — that a press is what the sampler lacked — is withdrawn; the last section has the
same-session measurement that replaced it.

The sampler and the driver describe the same `LogDropped` 34 → 36 build differently, and this page has now quoted each of
them against the other:

| instrument | input | what it saw |
|---|---|---|
| `drive.py` | `pad=start` at 70 s, `pad=a` at 82 s | title, then **3,365 px** repaint, then nothing |
| `eip-functions.py` | none (with or without `--vpad`) | **one** address, `0x8001d1ea` + `HLT=1`, for every sample |

The simplest reading that fits both: **a title screen waiting for a button is idle**. The kernel idles in `HLT` until an
input arrives, so a sampler that never presses anything sees the idle loop and nothing else — on this build and, in the
same window, on a build that plays. Pressing Start is what moves the guest, and that is exactly what the driver does and
the sampler does not.

`eip-functions.py` now takes `--vpad` and binds port 1 to the virtual pad, because a controller-less boot is its own
distinct failure — but the pad alone does not make its numbers comparable to a driver run. **A trace of the transition
needs a press**, which is the next instrument to build: a tap at a given second, then sampling immediately after it.

**What this means for the claims above:** the boot matrix is unaffected (pixel evidence, both builds, same run). The
register-and-EIP statements are the ones that keep failing to reproduce, and they should be read as hypotheses until the
sampler can press a button.

**A note on the cost.** Three separate wrong answers this session came from a single instrument used without a control
that exercises the same inputs: a register dump after a press, a sampler with no press, and a sampler without a pad. The
pattern is not subtle in hindsight — **any measurement of a game must supply the input the game waits for**, or it measures
the waiting.

## The tap did not fix the sampler (measured 2026-11-24)

The section above proposed a tap as the missing piece. It has now been tried, and it is not sufficient:

| attempt | result |
|---|---|
| `--vpad`, no tap | 400 of 400 samples at `8001d1ea`, `HLT=1` |
| `--vpad --tap-at 30:start --tap-at 42:a` (70 s and 82 s wall time) | **400 of 400**, unchanged |
| adding `-device usb-hub,port=1,ports=4` | emulator refused to start — `FAIL: no QMP socket`, because xemu passes that hub **itself** in every launch line and the flag was a duplicate. Reverted. |

**Retracted 2026-11-28: it is the disc.** All four idle sets in this section (`eip-a`, `eip-c`, `eip-d`, `eip-tap`)
booted `sg1-dead2.iso`, and `eip-ins` booted `sg1-ins.iso`; the driver's own run on `sg1-dead2` (`drive-dead2`) leaves
`01-press.png` and `02-menu.png` byte-identical, so the driver does not repaint there either. Both instruments agree on that
image — the page compared across discs, which is the one difference nobody wrote down.

So the sampler still reports a guest that never leaves idle on a build whose driver run repaints at 82 s. Two instruments, one
ISO, contradictory results, and the difference is not the pad, not the tap, and not the hub.

**What that leaves standing.** The pixel evidence is the evidence: a driver run presses the same buttons the game waits for,
in the same process, and sees the screen change. The EIP sampler, in this build and at these times, does not reproduce that
boot. Until it does, its numbers are not usable for locating the failure and this page should not quote them as if they were.

**What was kept anyway.** `--vpad` and `--tap-at` are correct on their own terms — a controller and a press are what this
game needs — so they stay in `tools/xemu/eip-functions.py`. They made the sampler *comparable in principle*; the thing that
makes it reproducible in practice is still unknown.

**The honest next step was taken (2026-11-28).** Both instruments ran in one session against one image: the driver
repainted **30,468 px** on the A press, and the shipped sampler read **200 samples, 153 distinct EIPs, 178 inside a named
function** — no idle loop anywhere. The contradiction was a comparison across two discs, and the last section is the
measurement.

## A class payload grown by four bytes fails the same way a script does (measured 2026-11-24)

Every size experiment on this page until now changed a **Function** payload, so "the script's own length is read" was a
live explanation. It is now dead: the same experiment on a **Class** fails identically.

| export | kind | payload | file | start tap | next step |
|---|---|---|---|---|---|
| `LogDropped` | Function | 34 → 36 | 3,031,678 → 3,031,680 | **0 px** | 3,365 px |
| `UIWidget` | **Class** | 987 → 991 | 3,031,678 → 3,031,682 | **0 px** | **3,365 px** |

Both builds render the title, both ignore the Start press, and both then produce the *same* 3,365 px on the following step —
the number a working build turns into 21,885 px and then 68,326 px. The resize went through `pkg-write.py`'s own `relayout`,
which re-places every region and re-derives the export table (13,425 exports before and after, all readable).

**What this rules out**: that the constraint lives in UnrealScript bytecode, in `ScriptEnd`, in the script-size field at
`+20`, or in anything a Function payload contains. Those are all now irrelevant to the failure.

**What it leaves**: something consumes the **size of any payload**, not the bytes inside one. Two results bracket it:

- **sizes unchanged, everything moved** (`+4` shift of all 13,425 payloads) — **plays**;
- **one size changed, everything else identical** — **fails**.

So position is free and length is not, and the difference is per-object.

**The next probe is cheap and specific**: change a payload's size by a *large* amount (say +64) on a class nothing loads at
boot, and see whether the failure is identical or later/earlier. A failure whose *timing* does not move with the size change
points at a check performed once, at load; one that moves points at a read of that object's length where the object is used.

## A valid longer body fails too, and the base was contaminated (measured 2026-11-24)

**First, a correction to the working copy.** `~/sg1/work/dump-local/System/StargateGame.u` had been replaced by the `+64`
build, because `cp -al` creates **hardlinks** and a later plain `cp` wrote *through* the link into every tree at once. Three
dump trees shared one inode. The file was restored from `~/sg1/dump-pristine/Stargate_SG-1_-_The_Alliance-2005-12-15/` and
verified against the manifest:

```
3,031,678 bytes   sha256 89d9f93c37717648f38fbefe1256038aea6476e2ff09c8efe989da2425af465c   link count 1
```

Every boot result on this page stands — each build used its own package — but any experiment built *from* `dump-local`
while it was contaminated is void, and one was re-run below. **A tree copy must `rm` the target before `cp`.**

**The clean experiment.** `LogDropped`'s shipped body is `04 0b 47` — Return, Nothing, EndFunction: a void function. It was
replaced with twelve bytes of the same shape, nine `Nothing` statements then the same return:

```
File          script 3 -> 12 bytes   payload 34 -> 43   file 3,031,678 -> 3,031,687
Result        title renders, then 0 px on the start tap, 0 px on the next step -> FAIL
```

Valid content, one size change, no invalid bytecode anywhere: it still fails, and it fails harder than the earlier `+6`
build (which at least repainted 3,365 px afterwards).

**So content validity was not the explanation either.** What remains is the size itself — with one anomaly that has to be
settled before that is written as a rule: the fitted `GetDefenderNum` body changed its export size from 5 to 6 and **booted**,
and its package did not change length. Either the size field did not actually change (unverified), or a size change absorbed
by alignment is tolerated.

**The rule this page will state until that is checked**: a size change that changes the file's length fails; one that does
not change it has not been shown to fail. The experiment that settles it is a table-only edit — raise one export's size by
one byte without touching a payload — and that is the next probe, not another body.

## The size field is load-bearing, and the last anomaly dissolves (measured 2026-11-24)

**The single-variable experiment.** One export's recorded size was raised by one byte in the export table alone — no payload
byte touched, no region moved, the file the same length, one byte different on disk:

```
UIWidget   SerialSize 987 -> 988   file 3,031,678 -> 3,031,678   bytes changed 1
Result     title renders, then 0 px / 0 px on both following steps   -- FAIL, harder than any payload edit
```

So `SerialSize` is not a hint the loader recomputes; it is consumed, and a lie about it is fatal even when nothing moves.

**The fitted-build anomaly, resolved.** `Engine.u`'s `GetDefenderNum` payload is **40 bytes**; the "5 -> 6" quoted earlier was
the *script* length inside it. The fitted body grew the script by one byte **within the payload's slack**, so no payload size
changed and the build booted. The anomaly was a units error, not a counter-example.

**The rule, now consistent with every boot on this page:**

| change | payload sizes | plays? |
|---|---|---|
| same-length in-place body | unchanged | **yes** |
| `+4` shift of all 13,425 payloads | unchanged | **yes** |
| six bytes inserted before the imports table | unchanged | **yes** |
| body compiled from source, fitted to its payload | unchanged | **yes** |
| body 3 -> 9 bytes (payload 34 -> 40) | **+6** | no |
| body 3 -> 12 bytes, valid void code (payload 34 -> 43) | **+9** | no |
| class payload 987 -> 991 | **+4** | no |
| class payload 144 -> 208 | **+64** | no |
| **size field 987 -> 988, nothing moved** | **+1, nothing else** | **no** |

**Payloads may move freely; no payload's size may change.** Every boot that played kept all 13,425 sizes; every failure
changed exactly one, and the last row shows the size is sufficient on its own.

**What that means for the compile loop**, and it is the useful part: a recompiled body must fit inside its shipped payload,
padded — which is what `tools/uscript-fit.py` does, and why `tools/l1-change.py` refusing a resize by default is the correct
default rather than a limitation. The blocker is no longer "we cannot write a package"; it is "we cannot yet write a body
that does not fit", and the fix for that is padding, not a deeper understanding of the loader.

## Padding works, and a payload has no room above its shipped script (measured 2026-11-24)

`tools/uscript-pad.py` pads a body with **`Nothing` statements** inserted immediately before the top-level `Return`, where
every preceding statement is complete. One byte each, no effect, and the insertion point comes from the grammar rather than a
guess. Its `--check` runs three paddings (to 6 bytes, to 11, and the identity) and two refusals — a shrink, and a body that
does not walk.

**What it cannot do, and the measurement that shows it.** `LogDropped`'s shipped script is 3 bytes in a 34-byte payload, so
its overhead is 31 bytes. Filling the payload with an 11-byte body was attempted through `tools/l1-change.py`:

```
FAIL l1-change: 3 bytes -> 11 bytes moves payload offsets, which faults the guest (docs/L1_READINESS.md)
```

42, not 34: the tool adds the new script to the same 31 bytes of overhead, so **a payload is exactly as large as its shipped
script plus a fixed overhead, and there is no slack in it**. "Pad to the payload's capacity" is therefore not a thing for
this function — the capacity *is* the shipped length.

**So the rule for a recompile has a second half**, and it is the half that constrains the front end:

- a recompiled body must be **no longer** than the shipped script, and
- it must be padded **back to exactly** the shipped length (the padder's job).

A body that comes out longer cannot be made to fit by padding, by moving regions, or by widening a constant *within* the
payload — those all leave the length where it was. The only two ways forward are a shorter body or a size change the guest
rejects, which makes **emitting a body that fits** the actual frontier, not writing packages.

## The compile loop closes on edited source (measured 2026-11-24)

Every earlier boot used a body this project *wrote*; this one used a body this project **compiled from source it had edited**.

**The edit** — one word, in `ACTION_DisplaySGText.uc`:

```
function bool CompleteWhenTimer()      before:  return true;
{                                               return false;   <- edited
	return true;
}
```

**What the emitter said** (`tools/uscript-emit.py --tree <edited copy> --dump …/System`):

```
shipped 0427040b47   emitted 0428040b47   "an emitted body that differs from the shipped bytes (5 vs 5)"
```

Five bytes either way: the two constants are the same width, so the edit is length-neutral by construction — and the emitter
compiled it rather than refusing it or silently reproducing the shipped bytes.

**The control that makes that trustworthy.** The edited run has *no row* for the class in `inventory/uscript_emit.csv`, which
first read as "the emitter dropped it". A comment-only edit to the same file keeps the row (1 row, `0427040b47`), so the file
is not touchy; and the edited body was in the **residue** with its verdict and both byte strings. The artifact lists identical
bodies, and a differing body goes to the residue — a filing convention, not a refusal.

**The install** (`tools/l1-change.py --class ACTION_DisplaySGText --function CompleteWhenTimer --body 0428040b47`):

```
script 5 -> 5 bytes (+0)   payload 40 -> 40   file 3,031,678 -> 3,031,678   script exact, every other payload untouched
```

**The boot**: both shot steps repainted — `01-press` 241,499 raw px and `02-menu` 744,293 raw px, the driver's filtered verdict
PASS on both. The game plays with a body that came from edited text.

**The honest scope.** `CompleteWhenTimer` is not on the title path, so this proves the *installation and loading* of a compiled
body, not that its new value is observed at runtime. The behavioural proof needs a function that runs on a reachable screen —
and that is the next experiment, not a claim this one can make.

**What is no longer in question**: editing a `.uc` file, compiling it, installing the result without changing any payload's
size, and booting the game. Every link in that chain is measured, and each of the four tools involved refuses the step it
cannot justify.

## A one-byte edit changes what the game displays (measured 2026-11-24)

The previous section ended with a caveat: a compiled body had been installed and the game booted, but nothing showed that the
change *did* anything. This closes it, on the main menu, with one byte.

**The target.** `StargateMenus.u` carries the menu's build line in two places, both found by scanning the package:

| where | what |
|---|---|
| export **1333**, `Function InitComponent`, `+51` of 81 | the **bytecode literal**: `1f 42 75 69 6c 64 3a 20 00` = `StringConst "Build: "` |
| export **1766**, `TextBuffer ScriptText`, `+300` | the **shipped source**: `BuildStampLB.Caption = "Build: "$MyController.GetBuildStamp();` |

**The edit**: `0x144e3`, `B` → `X`. One byte.

```
file 285,884 -> 285,884   bytes changed 1 (0x144e3)   payload sizes unchanged   layout untouched
```

**The observation**: the booted game's main menu displays

```
Xuild: Dec 15 2005 12:02:54
```

Read off the frame, not inferred: the same menu, the same items, the same timestamp — and the prefix the bytecode supplies now
reads `Xuild:`.

**What this proves, precisely.** A byte in a script literal inside a package reaches the screen. With the earlier result — a body
compiled from edited `.uc` source, installed without a size change, booting — the loop from **source to visible output** is
closed and each step is measured. What it does not prove is that a *compiled body* was executed here: this particular change is
a literal in already-shipped bytecode, not one the emitter produced. The two results are adjacent, not the same, and the
distinction is the next thing to close.

**Why the timing caveat from the last section does not apply.** That null result depended on comparing animated frames. This one
is a *string on a static screen*: no diffing, no statistics, no instrument that can be right for the wrong reason — the text
either says `Xuild:` or it does not.

## A compiled body from edited source reaches the screen (measured 2026-11-28)

The section above read `Xuild:` off the title by editing a literal in **already-shipped bytecode**. This one edits the
same literal in the **source**, compiles the function with `tools/uscript-emit.py`, installs the compiled body and boots
it — so the prefix on screen comes from a body this project wrote, not from a byte patched in the package.

| step | value |
|---|---|
| edit | `MainMenu.uc` line 12: `BuildStampLB.Caption = "Build: "$MyController.GetBuildStamp();` → `"Xuild: "` |
| emitter | `MainMenu.InitComponent`, 50 bytes, verdict `an emitted body that differs from the shipped bytes (50 vs 50)`; the difference is one byte, `1f 42` (`StringConst "Build: "`) → `1f 58` |
| install | `tools/l1-change.py --class MainMenu --function InitComponent`: script 50 → 50, payload 81 → 81, file 285,884 → 285,884, **one byte differing on disk** (`cmp -l` count 1) |
| disc | the dump and the same tree with that package swapped in, two XISOs of 2,258,370,560 bytes each (the size the docs table predicts) |
| observation | the modified boot's title frame reads `Xuild: Dec 15 2005 12:02:54`; the guest was executing at capture (3 EIP samples, 0 in kernel: `0x00195120 0x002b7efa 0x001eff08`) |

**Read off the frame, not inferred.** The stamp is the bottom-right line of the title; the string `Xuild: ` exists in
exactly one place — the body the emitter compiled from the edited source — so the pixels are the emitter's own output
reaching the screen. The earlier one-byte experiment could not claim that, because its literal was already in the
shipped bytecode; this one cannot be explained any other way.

**What it proves, precisely.** The whole chain is now measured end to end at a constant length: edit a `.uc` file →
compile it → fit/install it without changing any payload size → boot it → read the change on screen. What it still does
**not** prove is a compiled body at a *new* length, and it says nothing about a body the emitter produced that differs
from the shipped bytes *semantically* beyond a literal — the change here is one the emitter reproduced byte for byte
from edited text, which is the narrowest honest claim.

## A payload may grow once the header's size dword grows with it (measured 2026-11-28)

The rule on this page until now was "no payload's size may change": every build that changed one died, and the
single-variable test that raised an export's `SerialSize` by one byte -- nothing moved, nothing else changed -- died too.
What none of those builds changed is a **field inside the payload**: the Function header's own dword at `name_end + 12`,
the one `--sizefield` measures and `inventory/header_run.csv` carries as `w3`. It is not `len(script)`: it is the size the
script has **in memory**, its own length plus every compact index operand widened to four bytes
(`len + sum(4 - width)`), which `--sizefield` reads on 11,485 of 11,602 walked payloads (99.0%) and which equals the dword
on **9,741 of 9,741** payloads whose `(package, class, function)` names one row on both sides of the join
(`tools/l1-change.py --check`, from the two committed CSVs, no dump; the 963 rows that first "disagreed" were a
state function and a class function sharing a name, i.e. a duplicate-key join, not a rule failure).

`tools/l1-change.py` writes it now: `--size-field auto` (the default) recomputes the field from the new body and
**refuses** when the shipped payload's own field does not follow the rule, `--size-field keep` reproduces the old
builds as the control, and `--size-field N` writes a number.

Three builds, one variable at a time, one session, one dump, the same two taps (`pad=start`, then `pad=a`):

| build | `LogDropped` body | payload | size field | start tap | then A |
|---|---|---|---|---|---|
| control, unmodified | `04 0b 47` (3) | 34 | 3 | **6,874 px** | **64,272 px** |
| 3 -> 5 (`04 0b 04 0b 47`), field **rewritten** | 5 | 34 -> 36 | 3 -> 5 | **15,678 px** | **90,871 px** |
| the same body, field **left at 3** | 5 | 34 -> 36 | 3 | **0 px** | **0 px** |

Four bytes of header are the whole difference between the second and third rows, and the third row is the failure every
earlier size-changing build had. So the constraint was never the size itself: a payload may grow, provided the field
that describes its script grows with it. The page's rule and its consequence -- "a recompiled body must be no longer
than its shipped script" -- are **retracted** here.

**And a body the emitter compiled at a new length loads.** `MainMenu.InitComponent`'s stamp, edited at the source
(`"Build: "` -> `"Build: X"`), compiles to **51 bytes against the shipped 50** (`tools/uscript-emit.py --only
StargateMenus.u`, verdict `an emitted body that differs from the shipped bytes (51 vs 50)`, the difference one
`StringConst` byte). Installed with `--allow-resize --size-field auto`: script 50 -> 51, payload 81 -> 82, file
285,884 -> 285,885, size field 68 -> 69. The boot repaints on both taps (**3,591 px**, then **57,033 px**, guest
executing at capture), and the title's stamp reads **`Build: XDec 15 2005 12:02:54`** -- the compiled literal, at a
length no shipped body has, on screen.

**What this proves, precisely.** A payload's size may change, the field that carries its script's in-memory size is what
the loader compares, and a body the emitter produced at a new length reaches the screen. **What it does not prove:**
that the change is *behaviourally* different beyond a literal (this one is still a string), and that a body that needs
more room than its payload had is accepted by anything other than this mechanism -- the fitter and the padder stay
useful, they are no longer the only route. The pixel counts are the driver's own; the stamp is read off the frame.

**Left for the next session, and where it went.** The experiment where the guest *observes* the new value is the
section below (a body that computes `42`), and the residue of the widening rule is closed rather than transferred:
`--sizefield` reads **11,687 of 11,687 walked payloads (100.00%) with an empty residue** and `--residue-csv` writes a
header and no rows. The "117" this paragraph used to quote was the 2026-11-12 count that `docs/BYTECODE.md` had already
reduced to 43 and this page never re-read; the same superseded sentence sat in `tools/uscript-dis.py`'s
`sizefield_report` docstring, and both are corrected in this change.

## The value on the stamp is computed by the guest, at a length change in both directions (measured 2026-11-28)

The section above changed a compiled **literal**, and its body was **two bytes longer**. This one compiles an
expression, installs it twice -- once longer than the shipped body and once shorter -- and boots an unmodified control
in the same session, so the three frames are comparable:

    BuildStampLB.Caption = "Build: "$string(6*7)$"!";        # -> "Build: 42!"

`tools/uscript-dis.py --hex` reads the emitted body as six tokens: `Concat_StringString(StringConst "Build: ",
PrimitiveCast 53 (Multiply_IntInt 6 7))`, then `Concat_StringString(..., StringConst "!")`. The digits `42` are not in
the body -- `6`, `7` and the multiply are -- so the text on the screen is arithmetic the guest itself performed.

| build | `MainMenu.InitComponent` | payload | size field | file | stamp read off the title |
|---|---|---|---|---|---|
| control, unmodified `dump-local` | shipped, 50 bytes | 81 | 68 | 285,884 | `Build: Dec 15 2005 12:02:54` |
| **computed, 2 bytes longer** | **52 bytes** (`string(6*7)$"!"`) | **81 -> 83** | **68 -> 66** | 285,886 | **`Build: 42!`** |
| computed, 3 bytes shorter | 47 bytes (`string(6*7)`) | 81 -> 78 | 68 -> 61 | 285,881 | `Build: 42` |

One session, one dump tree (`~/sg1/work/dump-local`, hash-checked against the pristine dump before the run), one driver
shape (`drive.py --seconds=140 --step=shot=00-title --step=cpu=3`), and the guest executing at capture in all three
runs (0 of 3 EIP samples in the kernel). Packages: `StargateMenus.u` sha256 `f20d527b` (longer) and `aea929e3`
(shorter); ISOs 2,258,370,560 bytes each, `6d5c859f` and `bec30b8e`; title frames `d097eed2`, `c1b4ad43`, and the
control's `fafcd07c`.

Three things this adds to the section above:

* **The field is not the script's length plus a constant, and it can move against the script.** The body that is two
  bytes *longer* carries a *smaller* dword (66 against 68): it makes one call fewer, and the field counts widened index
  operands, not length. `--size-field auto` derives it from the new body in both directions and refuses when the
  shipped payload's own field does not follow the rule.
* **A shrink is accepted too.** Every boot on this page had either kept a payload's size or grown it; a payload whose
  script goes 50 -> 47 and whose field goes 68 -> 61 plays, so the rule has no preferred direction.
* **The value is observed, not its literal.** Nothing in the package spells `42`: the two `IntConst`s and the
  `Multiply_IntInt` do, and the title shows their product. The control frame from the same session is what rules out
  the stamp coming from anywhere else.

**What it does not prove:** that a construct the shipped corpus never exercises compiles -- every token here is one the
11,687 shipped bodies already use -- and that the change is *behaviourally* more than a displayed value: no branch of
the game reads it, so this is the guest computing a value, not the game acting on one.

## The instruments never disagreed: the sampler was booting a dead disc (measured 2026-11-28)

Two sections above recorded a contradiction — a sampler returning `0x8001d1ea`/`HLT=1` for every sample on a build whose
driver run repainted — and left "run both instruments in one session against the same ISO and dump both launch lines side by
side" as the next step. That is done here, and the answer is not the pad, the tap, the hub or the register read: **the two
instruments were pointed at different discs**, and one of them was pointed at images that do not play.

Three boots, one session, one image (the shipped disc's built ISO, 2,258,370,560 bytes, md5 `b4d6b1f2…`), one HDD copied per
run:

| run | instrument | what it read |
|---|---|---|
| `drv` | `drive.py --seconds=70`, `pad=start`, `wait=12`, `pad=a`, shots either side, `cpu=3` | start press **1,003 px** (under its own 2,874-px noise floor), A press **30,468 px**; 3 EIP samples, 0 in kernel |
| `smp` | `eip-functions.py` as it shipped, `--vpad --tap-at 0:start --tap-at 12:a` | **200 samples, 153 distinct EIPs, 178 inside a named function**, 8 in the kernel |
| `smpx` | the same command with a private `XDG_DATA_HOME` | **200 samples, 159 distinct, 170 inside a named function**, 14 in the kernel |

On a disc that plays, the shipped sampler sees the guest's own code — with or without the config isolation. It was never the
instrument's blindness.

**What the idle sets actually booted.** Every sampler run on this machine keeps its TOML and its `eips.txt`, so the
comparison can be re-read instead of remembered:

| run | disc it booted | samples | distinct EIP | in the kernel |
|---|---|---|---|---|
| `eip-a` | `sg1-dead2.iso` | 300 | 1 | 300 |
| `eip-c` | `sg1-dead2.iso` | 500 | 1 | 500 |
| `eip-d` | `sg1-dead2.iso` | 400 | 1 | 400 |
| `eip-tap` | `sg1-dead2.iso` | 400 | 1 | 400 |
| `eip-ins` | `sg1-ins.iso` | 680 | 1 | 680 |
| `eip-b` | the image that plays | 300 | 207 | 16 |
| `eip-early` | the image that plays | 1,200 | 585 | 322 |
| `eip-run6` | the image that plays | 240 | 180 | 12 |

**1,600 samples at one address, and every one of them from an image no driver run ever showed playing.** The driver has a
run on that same image — `drive-dead2`, on `sg1-dead2.iso` — and its `01-press.png` and `02-menu.png` are byte-identical
(md5 `03e9e892…`): the driver does not repaint there either. Two instruments, one disc, the same verdict. The page's
contradiction came from reading that verdict against a driver run on the image that plays.

**So the flags that were added for the wrong reason stay, for the right one.** `--vpad` and `--tap-at` are what a
press-driven measurement needs, but they were never the difference: three sections of this page were spent on the pad
because the sampler's own TOML had quietly lost to this desktop's config. What changed in `tools/xemu/eip-functions.py`:

- **a private base path** (`<out>/xdg`) in the child's environment, because xemu merges `$XDG_DATA_HOME/xemu/xemu/xemu.toml`
  *over* `-config_path` — measured here: the shipped sampler's own log line reads `base path:
  /home/james/.local/share/xemu/xemu/`, and with the private tree it reads `<out>/xdg/xemu/xemu/`. On this desktop that base
  file binds port 1 to a physical pad (drive.py measured the virtual pad being pushed to port 2), so without the private
  path a `--vpad` run's taps press a device the guest never sees;
- **the SDL mapping in the child's environment** (`SDL_GAMECONTROLLERCONFIG`, `SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS`), which
  `drive.py` has always passed and the sampler never did — an unmapped device is a pad nobody can press;
- **a per-run EEPROM copy** (`--eeprom`, default the shared profile image), so a run booted the EEPROM it recorded;
- **`out/run.json`**: disc path, size and sha256, the HDD's identity, the EEPROM's md5, the base path used, the TOML digest and
  the launch argv. That is the column this page needed and did not have: *which disc did this run measure*.
- **`--check`**: a dump-free self-test of the isolation, the TOML and the identity record (it fails if `XDG_DATA_HOME` is not
  under the run's out dir, or the mapping is missing from the child's environment).

**What this does not prove.** That the dead images fail for the reason the payload experiments assigned them — that is a
different question, and this measurement only says both instruments agree about them. It also says nothing about the
zero-filled-EEPROM idle in `docs/XEMU.md`: the record now carries the EEPROM md5 so that failure and a dead disc can be told
apart after the fact, which the runs on this page could not do.

## A whole package regenerated from emitted bodies is the shipped file (measured 2026-11-30)

Every result above installs **one** body into a package that is otherwise copied, so "the emitter reproduces
11,689 bodies" and "a package can be regenerated" were still separate claims. They are the same claim now:
`tools/uscript-package.py` writes every `Function` payload from the emitter's own bytes (or, for the 673
scriptless natives, as the relay its export's `Children` chain compiles to), recomputes the header dword at
`name_end + 12`, and re-lays the file with every payload's new length, and on the shipped source tree the **18 of
18** packages it writes are the shipped files, sha256 equal.

| | count |
|---|---|
| packages regenerated | **18 of 18**, each byte-identical to the shipped file |
| `Function` payloads in them | **12,472** |
| written from the emitter's output | **11,689** (2 of them scripted operator bodies) |
| written as the native relay from the export's `Children` chain (the 673 scriptless natives plus the 110 `native` operator declarations; `inventory/package_carried.csv`) | **783** |
| carried | **0** |
| payloads whose length changed | **0** — the no-op case; every size dword was still rewritten from its body |

That is the same 11,689 the corpus walk models (the 11,687 scripted bodies plus the two scripted operator bodies
`Engine.MaplistRecord` declares with `operator(24) bool ==`), plus the 783 relays the compiler's own rule gives
(the 673 scriptless natives and the 110 `native` operator declarations), so the join loses nothing: **every
`Function` payload is written and none is carried**. The 112 operator declarations were the last payloads a writer
copied, because their six-value front's sixth value names the operator **symbol** (`==`) rather than the export's
composed record name (`EqualEqual_IntInt`); `place_payload()` places them, the relay rule writes the 110 native
ones, and the emitter compiles the two scripted ones from the class text (`native-operators.py`'s `compose()`
names each record, and each body reproduces the shipped bytes).

**An edited class at a new length rebuilds inside its package.** `StargateMenus/MainMenu.uc`'s
`"Build: "` → `"Build: X"` compiles `InitComponent` to **51 bytes** against the shipped 50; the package written
from that emit has that payload 81 → 82, the file 285,884 → 285,885, **one** payload resized, the export table
re-laid, and the other 333 `Function` payloads byte-identical. The per-body boots on this page carried a length
change one at a time; this one changes a length inside a whole regenerated package, which is the shape a compile
loop produces.

**The class-text pair moves with the text, on every row (UNKNOWNS U46).** `--refresh-pairs` re-derives each
`Function`'s `w1`/`w2` — the position of the body's first **compiled** statement inside the class's `ScriptText` —
and the rule now agrees with the shipped pair on **11,687 of 11,687** anchored rows (the writer applies the
same rule to the 783 relays and the 112 operator declarations too: **12,472 of 12,472** placed payloads, an
operator declaration's pair being the `;` of a `native` declaration or the body's first statement of a scripted
one); the 19 rows this page used to
carry as a residue were the anchor's definition, not a difference between the text and the compiled source (the
section below names the three shapes). When the text changes the pair follows it, and the rows that must *not*
move are the control: prepending `abcdef\n` to `PlayerController`'s text moves **335 of its 360** class-level
`Function` pairs by exactly one line and seven characters, leaves **25** alone because they sit before the
insertion, and moves **none** by anything else. So the pair is a position, not a stored distance, and an edited
class's text length change is a recomputation and not a search.

**What it does not prove.** These are the shipped bytes, so nothing here is a behavioural change — the disc that
would read an edited package is the other stream's instrument, and **the next experiment is a boot of a disc whose
`System/` is the 18 regenerated packages** (identical, so a control) **with the edited `StargateMenus.u` swapped
in** (one payload 82 bytes and a table relaid): if that title draws, a package this project produced byte for byte
loads, which is the package-scale version of every per-body result above. It also says nothing about a class the
emitter refuses (the corpus has none) or about regenerating a class's `ScriptText` from an edited tree — at the
time the writer moved text only through `--shift`, because the extracted `.uc` tree was taken to be something other
than the compiler's text buffer; **the section below measures that and settles it**.

## The class's text is a payload the writer writes, and an edit moves text, body and pairs (measured 2026-11-30)

The section above left one payload out: a class's `ScriptText` was moved only by `--shift`, on the stated ground that
the extracted `.uc` tree "is not the compiler's text buffer". That ground was wrong by exactly one encoding step.
`tools/uscript-package.py --text-dir TREE` now writes every class's text payload from the tree and re-lays it with
the functions, and on the shipped tree the result is the shipped file on **18 of 18** packages with **2,319 of
2,319** text payloads written and **0 changed**.

**The tree file is the payload as UTF-8 of every byte.** `pkg-script-text.py --tree` decodes the payload as latin-1
and lets Python write it, which is the same convention `uscript-emit.py`'s `_string_bytes` already reads for a
string literal. So a byte-for-byte comparison of file and payload agrees on **2,278 of 2,319** classes and
disagrees on 41 — every one of them the `©` (0xA9) in an Epic copyright banner, which the file spells `C2 A9`.
Decoding the file and encoding latin-1 reproduces the payload's text on **2,319 of 2,319**, and the writer does
that, refusing a tree whose class list does not match the package's rather than writing a partial file.

**The edited case moves three things at once, and they are the three a compile loop owns.** One word in
`StargateMenus/MainMenu.uc`, `"Build: "` → `"Build: X"`:

| | shipped | edited |
|---|---|---|
| the class's text | 2,094 characters | **2,095** |
| `InitComponent`'s body | 50 bytes, payload 81 | **51 bytes, payload 82** |
| the text payload | 2,094 + field | **2,095 + field** |
| `StargateMenus.u` | 285,884 bytes | **285,886** |
| payloads resized | — | **2** (one function, one text) |
| the class's two function pairs | `InitComponent` unmoved | **one unmoved, one moved by exactly one character** |

The pair that moves is the declaration after the edit; `InitComponent`'s does not, because the edit is inside its
body and its first statement is where it was. That is the distinction the earlier `--shift` experiment could not
show — prepending text moves *every* pair — and it is what a real edit looks like. The other 333 `Function`
payloads and the other 97 class texts in the package are the shipped bytes.

**What it does not prove.** Nothing here boots: the edited package is the same disc experiment named above, now
carrying an edited *text* as well as an edited body. It said nothing about a text edit that adds or removes a
declaration; both halves are measured now — the *removal* in the section below, the *add* in the one after it (the
`Function` front's five values are `inventory/export_front.csv`), and a `Function` other records override is
remapped rather than refused (`make package-superdrop`, `docs/COMPILE.md`). It still says nothing about
`defaultproperties`, which is not in `ScriptText` at all -- that is `tools/uscript-defaults.py`'s measurement, and it
compiles **1,981 of 1,981** located blocks (the section below, `docs/COMPILE.md`).

## A declaration removed moves the export table, and the exports follow the text (measured 2026-11-30)

Every package result on this page up to here changes *payloads*: a body, a text, a defaults stream. A compile loop
also edits the declaration **set**, and that is a table edit — the export table gains or loses a record and the
header's export count follows. `tools/uscript-package.py --drop PACKAGE/CLASS.FUNCTION` writes the removal half:
`StargateMenus/SinglePlayerNewGame.DoNo`, the package's last export and an override its base still declares, leaves
**1,809 -> 1,808** exports, the class text **623 -> 578** characters, the file **285,884 -> 285,782** bytes, with
**333 of 333** remaining `Function` payloads written from the emitter, **1** payload resized (the text), **0**
refused, and the same sha256 on a second run.

**The class's exports are its declarations, both ways.** Four `Function` exports remain and four `function`
declarations are in its text (`DoYes`, `LoadMap`, `HandleParameters`, `SetURL`); `DoNo` is in neither. The three
declarations after the cut have their pairs recomputed against the shorter text and move by exactly the cut
(**-45 characters, -5 lines**), the one before it is unmoved and byte-identical, and every other payload in the
package is the shipped bytes. So the pair is a position in a text whose declaration set moved, not a distance the
writer has to search for.

**What it does not prove.** This row is the table's **last** record; a middle removal renumbers every record after
it and is measured on its own (1,809 -> 1,808 with 1,714 records moved, `docs/COMPILE.md`). The name table keeps the
dropped name (an unused entry is legal; removing it renumbers the name indices — the round trip in the next section
does take a name this project appended back), and nothing here boots: the disc experiment above is still the next
instrument, now able to carry one fewer export as well as an edited text.

## The defaults half stops being a class-wide gap (measured 2026-11-30)

The compile loop's last payload was the one a class carries in `defaultproperties`, and its writer refused 451 of
the 1,986 located blocks by *element grammar*. Read as grammars rather than counted, those 451 were three shapes and
one wrong length prefix, and `tools/uscript-defaults.py` now compiles **1,953 of 1,986** blocks from the rendered
text (was 1,519), with **2 differ** and **26 refused**:

| shape | properties | rule |
|---|---:|---|
| `array<SomeClass>` | 300 | one **object-reference index** per element, through the export whose outer is the class |
| `array<SomeStruct>` | 23 | `[count][one tagged block per element]`, each element ending at its own `None` |
| a struct value | 146 (+106 fixed arrays) | a tagged block whose field tag types come from `inventory/struct_members.csv` |
| `None` | 21 | reference index 0 |

**The `FString` prefix is a compact index**, not the `0x8000`-flagged form a UE1 reader expects: all 22 prefixes that
reach the second form read as `size - 2`, so every text of 63..127 characters had been decoding with a stray first
character and re-encoding one byte long. Fixing the reader (`tools/prop-stream.py`) and the writer together took the
differing blocks from 13 to 2, and moved no other committed artifact.

**What this changes on this page.** Nothing about a boot: no package carrying a compiled default has been played.
An edited default that compiles to a **different length** is written and read back (2026-12-14): the `Class` export
payload is resized rather than refused, and the file moves by the stream's own delta
(`tools/uscript-defaults-edit.py`, `make package-defaults-edit`, `inventory/package_defaults_edit.csv`: a longer
`Str` 211 -> 213 stream bytes and 83,120 -> 83,122 file bytes, a shorter one 211 -> 204 and 83,120 -> 83,113, one
payload differing each time, the block equal to the stream — `docs/COMPILE.md`). What a *compile loop* can hand the
runtime is the shipped bytes on the shipped tree in 1,981 of 1,986 blocks, so the disc experiment below can carry an
edited one. **The count the paragraph below was written at is older than the close above:** it says 1,953 with a
residue of delegate, float and duplicate name; the writer now compiles 1,981 of 1,981 with nothing refused.

## The defaults half closes: a delegate compiles from its handler, and nothing is refused (measured 2026-11-30)

The residue the section above named is settled, and the count moved from 1,953 to **1,981 of 1,981** with **0
refused** and **0 differ** (`inventory/defaults_write.csv`):

| what was refused | blocks | rule now |
|---|---:|---|
| a delegate property's value | 25 | the handler's **name**: `write_index(class export) + write_index(handler)`, from the label the renderer writes |
| a struct member declared with an inline enum | 1 | `var() config enum ESheerAxis { .. } SheerAxis;` — the census reads the member (`struct_members.csv` 813 -> 815) |
| a rendered line with a preprocessor tail | 1 | `Engine.TexModifier`'s `ETexCoordSource` folds to this build's branches before the enum table reads it |
| a float whose six-decimal text is another float32 | 1 | the shortest text that packs back to the same four bytes (`GamePlay.LavaVolume.ViewFog`) |
| an object reference whose Outer is a class | 1 | the path names the import's Outer, so two `TakeHit` sounds are two paths; `View.ref` keys on the same owner |

No block differs, and the last one was not a name-table ambiguity: `StargateVehicles.GoauldKillerDroid` names two
different sounds that the renderer spelled the same way, and the path now names each one's Outer.

**The seven classes this page could not account for carry no block at all.** `tools/defaults-no-block.py`
(`inventory/defaults_no_block.csv`) scans every offset of each payload for a parse that names only declared
properties, reaches a terminator and ends on the payload's last byte: **none of the seven has one**, while the same
scan recovers the block of **40 of 40** control classes at its located start. So readiness is **2,319 of 2,319** —
the payloads carry no defaults stream and a rebuild writes nothing there, which is a `no-block` state beside the
246 `empty` ones.

<!-- BEGIN edit-invariance -->
## A text-only edit: the corpus does not move, and what does is an `assert` (measured 2026-12-01)

Every score above compiles **the shipped text**, so a front end that echoed the package's own payload would
pass all of them and the corpus could not tell the two apart. `tools/uscript-invariance.py`
(`make edit-invariance`, `inventory/edit_invariance.csv`) is the first census here whose input is not the
corpus: it puts a comment -- `\t// invariance\n`, 15 bytes -- immediately after every function body's opening
brace in the extracted tree, recompiles the corpus from that text, and asks every body for the shipped bytes.

| | |
|---|---:|
| bodies edited in the tree | **11,898** over **2,319** class files, 178,470 bytes inserted |
| bodies the emitter walks from that text | **11,689**, in 16 of the 18 packages (`Fire` and `UnrealEd` carry no body) |
| byte-identical to the shipped body | **11,671** |
| differing | **18** |
| refused | **0** |

**The 18 that move all carry a text-position operand the compiler writes** (see `AccessControl.PreBeginPlay`, `Actor.Crash`, `DefaultPhysicsVolume.Destroyed`, `GameInfo.GetServerPort`, `TestInfo.OtherStatic`, `TestInfo.PostBeginPlay`, `TestInfo.TestOptionalOut`, `TestInfo.TestQ`, `TestInfo.TestStatic`, `TestInfo.TestStructBools`, `TestInfo.TestSwitch`, `TestInfo.Tick`, `UWindowList.GraftLeft`, `UWindowList.GraftRight`, `UWindowList.InsertItemBefore`, `UWindowList.LeftMost`, `UWindowList.RightMost`, `UdpGamespyQuery.PreBeginPlay`).
All 18 bodies spell at least one `assert` and carry **100** `Assert` operands between them (`TestInfo.Tick`
alone 40) — the earlier "17 of 18 and `UdpGamespyQuery.PreBeginPlay` does not" was a count that had not read
the source: that body's own last statement is `assert( OldQueryPortNumber == boundport )`, the operand at
offset 288 of its 308 bytes. What differs is that operand
-- the value the compiler writes from the text's position -- so an edit that adds a line and no statement
still moves those bytes, and a compile loop has to expect it. The emitter is not wrong here: it writes the
operand from the edited text, which is why an emitted body is the shipped one on the shipped text and a
different one on a text that adds a line above an `assert`.

Which number the operand is **is measured, and it is the class text's absolute source line** (uint16): the
section below compiles those bodies from three edits -- a line inserted inside the body, twelve characters
inserted on the assert's own line, and a line inserted before the class declaration -- and only the two that
add a line move it.

For the other 11,671 the comment is invisible, which is what a compiler must be: the parser reads the same
statements, the type tables answer the same rows, and the bytes are the shipped ones because the text said
the same thing. That is evidence a payload-copying tool could not have produced, and the only test on this
page whose input the corpus does not contain.

**The same edit through the writer.** `StargateMenus.u` written from that tree with `--text-dir` and
`--refresh-pairs`:

| | shipped | edited |
|---|---:|---:|
| the file | 285884 bytes | **290924** (+5040) |
| `Function` payloads written from the emitter | 334 | **334**, 0 carried |
| text payloads written / changed / resized | -- | **98 / 88 / 88** |
| pairs moved by the class text's whole length | -- | **87** |
| pairs that moved by something else | -- | **247** |
| pairs equal to the shipped one plus the insertions in front of them | -- | **328 of 334** |

The last row is the rule: a pair is a **position**, so a declaration's pair moves by the bytes inserted in
front of it -- 15 per body ahead of it in its class -- which is why only the 87 declarations that no
insertion precedes move by the whole class-text delta. The 6 that do not fit were the **old anchor's** residue (a
name the text declares twice, or a shipped pair that is not its declaration's position); the pair rule is now
derived from the text on 11,687 of 11,687 anchored rows, every tie row placed by its state (the pair sections
below), so a re-run of this edit is expected to read 334 of 334 -- that re-run is not part of this measurement,
and the number here is the one taken under the old anchor. **Re-run 2026-12-15: 334 of 334**, the section *The
change loop edits one package in 32 seconds* below (the first re-run read 329 of 334, and all five were
`pair_positions`' class-key suffix match, not the pair rule).

**What it does not prove.** Nothing boots: the package this edit writes is an input of the disc experiment
below, not a run. And a comment is the cheapest text-only edit; a rename or a reformat that changes a
statement's own characters is a different question, and the assert rows say the answer will depend on where
the edit lands rather than only on what it spells.
<!-- END edit-invariance -->

## The assert operand is the class text's source line (measured 2026-12-01)

The section above left one question open: the 18 bodies that move under a text-only edit carry an `assert` whose
bytecode holds `09 <uint16> <expr> 08 28` -- the opcode, a value the compiler writes from the text's position, the
expression. Three edits separate the candidates, because the three ways of counting a position move by different
amounts under them:

| case | characters before the assert | lines before it |
|---|---|---|
| `control` | 0 | 0 |
| `blank-line-in-body` -- `\n` just after the body's opening brace | +1 | +1 |
| `spaces-before-assert` -- 12 spaces on the assert's own line | **+12** | **0** |
| `blank-line-at-head` -- `\n` before the class declaration | +1 | +1 absolute, **0** inside the body |

`tools/uscript-operand.py` (`make uscript-operand`, `inventory/assert_operand.csv`) compiles
`IpDrv/UdpGamespyQuery.PreBeginPlay` -- one of the 18 -- through the project's own emitter once per case, and reads
the operand out of the emitted body:

| case | chars | lines | operand | delta | other bytes |
|---|---:|---:|---:|---:|---:|
| `control` | 0 | 0 | **58** | 0 | 0 (the shipped body, byte for byte) |
| `blank-line-in-body` | 1 | 1 | **59** | **+1** | 0 |
| `spaces-before-assert` | 12 | 0 | **58** | **0** | 0 |
| `blank-line-at-head` | 1 | 1 | **59** | **+1** | 0 |

Twelve characters on the statement's own line leave it alone, so it is not a character position; a line inserted
*before the class* moves it, so it is not a line within the body; a line inserted inside the body moves it by one.
The value is the declaration's line in the class text, counted from the top of that text, and `other bytes` is 0 on
every row -- nothing but the operand moved, so the four rows are one variable each.
**What this settles.** A compile loop that inserts or removes a line above a body which asserts changes that body's
bytes, and the change is exactly one uint16 -- not a mystery difference and not an emitter defect. **What it does
not settle here** is the other 17 carriers, which this section reads as the same rule by construction; they are
measured per row in the next section.

## Every carrier moves by the line: 18 bodies, 100 `Assert` operands, 0 other bytes (measured 2026-12-14)

`tools/uscript-operand.py --carriers` (`make uscript-operand`, `inventory/assert_operand.csv`) runs the same four
edits over **all 18** bodies `inventory/edit_invariance.csv` counts as differing (Engine 12, IpDrv 1, UWindow 5) --
72 rows -- and reads each operand off the **parsed** token tree: `inventory/opcode_table.csv` names `0x09` `Assert`
with the pattern `bytes:2,expr`, so the value is the two operand bytes at the token's own boundary rather than the
first `0x09` byte in the stream (Engine's `TestInfo.Tick` alone carries 40 asserts).

| | |
|---|---:|
| carriers | **18** (Engine 12, IpDrv 1, UWindow 5) |
| `Assert` operands over their control bodies | **100** (`Tick` 40, `TestOptionalOut` 15, `TestStructBools` 12, `PostBeginPlay` 7, `TestSwitch` 6, `TestQ` 4, `TestStatic` 3, `OtherStatic` and `AccessControl.PreBeginPlay` 2 each, the other eight 1) |
| case rows | **72** (18 x 4), **54** non-control |
| operands that did not land on the control value plus the lines inserted above them (`wrong`) | **0** |
| bytes outside an assert operand that moved (`other_bytes`) | **0** on every one of the 72 rows |

The per-row `expected` delta is the number of lines the case inserted above that carrier's assert in its own class
file, computed from the text (`expected_delta`): `blank-line-at-head` prepends one line to the file, so every carrier
moves by **1**; `spaces-before-assert` inserts 12 characters and no line, so every carrier moves by **0** and its
body is the shipped one byte for byte; `blank-line-in-body` inserts one line after **every** carrier's body brace, so
a class holding several of them sees one line per carrier above it -- the expected column reads 1..8 for
`TestInfo`'s eight carriers (4, 2, 6, 1, 5, 3, 7, 8 in the artifact's order) and 1..5 for `UWindowList`'s five
(1, 2, 5, 4, 3). Every one of the 100 operands moved by exactly that count, and nothing else in any of the 18
bodies moved.

`--check` drives the operand reader on synthetic bodies (one Assert, two Asserts, a body with none), the per-row
delta on a two-carrier class, and holds the carrier list against `inventory/edit_invariance.csv`'s per-package
`differ` counts, so a list that drifted from the census fails the gate instead of narrowing the probe.

## The pair names the body's first compiled statement, and nothing in the corpus disagrees (measured 2026-12-01)

The residue this page carried through three revisions — 269 rows, then 19 in 17 classes, up to 574 characters and
33 lines — was read as a text difference: a class whose `ScriptText` is not the source the compiler read. It is
not. What the shipped pair names is the position of the body's **first compiled statement**, and three things
that look like a statement are not one:

| shape | the row that named it | what the anchor used to land on |
|---|---|---|
| an `#ifdefPS2`/`#ifdefPC` arm at the body's head | `STAFFWEAPON.PlaySelect`, **295** characters / 10 lines | the arm's own first statement, which this build did not compile |
| a `local` declaration split over two lines | `PlayerController.DualServerMove`, **52** / 2 | the declaration's continuation line (`bJump;`) |
| a `const` declaration inside a body | `ObjectivesPanel.MyOnDrawItem`, **32** / 2 | the `const`, which declares and does not execute |

`tools/header-run.py`'s `anchor()` blanks every arm the build did not compile (`#ifdefXBox` and the `#ifndef`
forms are code; `#ifdefPS2`, `#ifdefPC` and `#ifndefXBox` are text) and skips a `local` or `const` to its `;`
instead of to the end of its line. With that, `d_char` and `d_line` are **0 on 11,687 of 11,687** anchored rows;
`inventory/header_run_residue.csv` holds **no change point**, and the profile's **1,201** classes are all `clean`,
with **4,238,626** characters of class text sitting between two exact samples (the whole population, where 4,056,310
was confirmed and 78,431 + 103,383 sat at an offset or across a step). The writer reaches the same answer from the
payload side: `tools/uscript-package.py --refresh-pairs` derives **12,472 of 12,472** pairs and writes **18 of 18**
packages byte-identical, so the compile loop's pairs are the compiler's positions rather than a search.

`--check` drives three synthetic bodies — one per shape — and the old anchor fails all three, so the rule is gated
without a dump. What this does **not** settle is U46's own question, *which side moved*, and it no longer needs to:
on the shipped text there is no difference left to attribute. A pair the text cannot justify is now a writer bug on
this rule, not an unknown.

## A name the text spells twice is separated by its state (measured 2026-12-14)

With the pair exact on every anchored row, what is left of U46 is not a difference but a **derivation**: when a
class text spells one function name at more than one position -- a class declaration plus a state override, a
delegate beside a function of the same name, a name overridden in three states -- which position does the export's
pair name? `tools/header-run.py`'s `derive()` answers it from the text itself, and the corpus scores every
anchored row against the shipped pair:

| separation | rows | what it is |
|---|---:|---|
| `only` | 9,703 | the text names one position |
| `state` | 1,983 | exactly one position sits in the export's own state body (a braced `state Foo { .. }` and a brace-less `state Foo` are both bodies) |
| `scripted` | 1 | a scripted export beside an `ignores` stub, which is a list entry and not a body |
| `hint` | 0 | the text cannot choose; the shipped pair does |

So **11,687 of 11,687 anchored rows are placed by the text with no shipped value at all**, and no `hint` row is
left. The last four were not a delegate-beside-a-function tie: `Engine.Weapon.GetErrorVec`, `Engine.Weapon.GetFireStart`,
`HitEffectManager.SetupFade` and `HitEffectManager.Update` each carry a second declaration inside an `#ifdefPS2`
arm (the build compiled the XBox arms), and a candidate matched there anchored into the next function's body.
`header-run.py`'s `compiler_text()` now blanks comments and inactive arms in place before matching (offsets kept),
which makes these four one-position rows; a scripted export's pair also cannot name a bodyless declaration (`;`
before any `{`), the same rule stated on the shape. `inventory/header_run_ties.csv` lists all **1,984** rows whose
name has more than one position (**603** names in **115** classes), each with the state and shape at every
position, so the population is a list rather than a count. `--check` drives a synthetic class whose name is
declared in a braced state, a brace-less state, at class level and inside a comment, a scripted export beside an
`ignores` stub, and a native declaration beside the scripted function, because `--ties` and the artifact cannot
supply those shapes on their own.

**The writer asks the text the same question.** `tools/uscript-package.py --refresh-pairs` used to derive a pair by
carrying the old candidate's **index** into the new text's candidate list, which refused any edit that added a
second declaration of the name (a state override) because the list's shape had changed. It now calls `derive()`
with the export's own state, so the shape-list comparison that refused an edit adding a second declaration of a
name is gone. On the shipped tree the result is the shipped file: **18 of 18 packages identical,
12,472 of 12,472 pairs exact, 0 differ, 0 refused**, and each run reports which separation named its pairs
(`only` 9,703, `state` 1,983, `scripted` 1, `hint` 0). The writer passes no shipped pair to `derive()` at all, so
a text the rule cannot place is refused rather than read off the old payload. A text that moves exercises the same path:
prepending the 17-byte comment `// shift-b probe\n` to `GUI.GUIPage` moves **24 pairs by exactly that length, 0
by anything else, 0 refused** (one text payload resized, file 658,290 -> 658,307). An edit that adds a **new**
export is measured below for a declaration nested in a `state`: `--add`/`--drop` name it
`PACKAGE/CLASS.STATE.FUNCTION`, so a state override of a name the class also declares at class level round-trips; a
new declaration whose name the text spells twice and whose anonymous position neither state nor scripted shape
separates is still refused by the one-position check.

## A declaration nested in a state drops and adds by its state (measured 2026-12-14)

`tools/uscript-package.py`'s declaration edits took `PACKAGE/CLASS.FUNCTION` and matched a `Function` export whose
`Outer` was the class, which is only a class-level declaration: **2,137 of the 12,472** `Function` exports are owned
by a `State` export (`inventory/export_front.csv`). `--drop`, `--add` and `--roundtrip` now take
`PACKAGE/CLASS.STATE.FUNCTION`; the state is the owner the new record's `Outer`, member chain (state front slot 4,
against a class's slot 3) and `Super` walk (`class-chain.resolve_super`) come from, and the text cut is narrowed to
that state's body, so a name the class spells at class level and again inside a state is cut once.

`make package-statedecl` (`inventory/package_statedecl.csv`) runs ten sampled state declarations over seven
packages: **ten of ten drop -> add to the shipped package byte for byte and add -> drop back to the dropped one**,
across four magnitudes (73,342 to 3,090,635 bytes; 2 to 8 records dropped each), three of them carrying a name the
class also declares at class level (`ExtendedConsole.ConsoleVisible.KeyEvent`, `BotEnemy.Ranged.NotifyTakeHit`,
`TeltakBot.StabiliseForTransport.HearNoise`). Three rules a rewritten front needed came out of it and each is a
`--check` fixture:

* **A front's length is its kind's**, not the first value equal to the export's own name index: 8 of the 15,522
  shipped named fronts carry an earlier value equal to the name index, and the cascade's renumber moved a `Super`
  onto its own name index (`GUIListBox` 378 -> 376 against name index 376), so the old read stopped one value in and
  left `ScriptText`/`Children` stale. Before this two of the ten samples differed from the shipped file, the
  `KeyEvent` one at exactly two payloads (`GUIListBox`, `GetObjectAtIndex`).
* **A relinked front records the index the record has after the renumber**: `fronts_touched` was keyed by the
  pre-renumber index, and `BotEnemy.Ranged`'s `EnemyNotVisible` (the dropped `NotifyTakeHit`'s predecessor) was
  refused as `the shipped size dword is 117440512` because the size dword was read at the shipped name offset.
* **A `ClassProperty` payload carries two references** -- the metaclass (the `Class` import on all 423
  function-owned `ClassProperty` records) then the class the declaration names; one reference left
  `NotifyTakeHit`'s `DamageType` parameter record one byte short.

**What it does not prove.** Everything here is static: no package this path writes has been booted. A *new* state
declaration's body is the emitter's now (`--compile-tree`: the record with the bare trailer first, then the emitter
over that one package, `inventory/package_newdecl.csv`, the next section); the constructs the front end is asked
for instead are on `docs/COMPILE.md` (`tools/uscript-constructs.py` — 18 constructs the corpus never spells, 13
refused by name, one emits). The state
`Super` walk the writer reads now reproduces **1,999 of 1,999** state-nested values: its last 35 were two text
rules -- a same-class declaration later in the class text is not visible, and a state `ignores` stub is skipped
(`docs/COMPILE.md`, *the state-nested declarations*), and `--add` passes the new declaration's text position so it
writes the value the compiler would have.

## A declaration the corpus does not carry gets its body from the emitter (measured 2026-12-14)

The emitter walks a package's `Function` exports, so a declaration `--add` creates had no body in its output and
`--body` supplied one as an input. Its parameters and locals are records `--add` creates, and a body names them by
their one-based compact indices, so the body cannot be compiled before the record exists;
`tools/uscript-package.py --compile-tree` runs the two passes -- the record with the bare trailer `04 0b 47`, the
emitter over that one package against the tree, then the real write -- and the bytes it compiled are the record's
body.

`make package-newdecl` now carries four emitter-compiled bodies over the shipped `StargateMenus.u`:
`DoAnswer` (`042c2a040b47`, a literal return, file 285,884 -> 286,024), `DoSum` (a parameter read and write, 17
bytes), `DoCheck` (`assert`, operand **43**, the new declaration's own text line) and `DoLocal` (a local, a float
literal and an `if`, 34 bytes) -- each add -> drop back to the shipped file byte for byte
(`inventory/package_newdecl.csv`, 8 rows, `body_from=emitted`), and `tools/build.sh --add` compiles the same way
from its source tree: a hybrid `--emit` run with an `--edit` and an `--add` reaches every stage PASS, the manifest
reads **17 identical + 1 expected edit**, and its `StargateMenus.u` (285,884 -> 286,024, sha `fa72b7ebb7688c77…`)
is the same `sha_added` the `DoAnswer` row records.

**What it does not prove.** The bodies are constructs the corpus already spells, so what is verified is the
mechanism, not a new construct (`docs/UNKNOWNS.md` U52); and no package with an added record has been booted -- the
disc is the runtime stream's instrument.

## The change loop edits one package in 32 seconds, and the pair rule reads 334 of 334 (measured 2026-12-15)

The 2026-12-01 edit-invariance section above left one expectation open: the comment-line edit re-run under the
current pair rule "is expected to read 334 of 334 -- that re-run is not part of this measurement". Re-run for
`StargateMenus` on today's tree (the transform over the extracted corpus, then the emitter and the writer with
`--only StargateMenus`, 17 s): **334 of 334** pair positions equal the shipped pair plus the insertions in
front of the declaration, 0 otherwise (`tools/uscript-invariance.py pair_positions`, `ins=15`).

The first run of that measurement read **329 of 334** and five rows "other". All five were the checker, not the
writer: `pair_positions` resolved the class's text with `endswith(cls)`, so `MainMenu` took `VSMainMenu`'s text
and `MapFileList` took `MultiplayerMapFileList`'s (one row, three declarations and one more each = 1 + 4). The
writer's derive already placed all 334 by the declaration's position. `class_key()` now tries the exact name,
then the case-insensitive exact name, then a unique suffix, and walks an export's outer chain to the owning
`Class` for a state declaration; `--check` drives both collisions (`MainMenu` beside `VSMainMenu`, `MapFileList`
beside `MultiplayerMapFileList`) and a class the package does not carry.

**The loop's cost.** The same edit through `tools/build.sh --edit StargateMenus/MainMenu=…` used to pay the
whole-corpus walk (524 s emit, 128 s writer, ~11 min the run). Stages 4b-6 now take `--only` for the packages the
edit names, so the run is **32 s** end to end: stage 4b compiles that package's defaults blocks in 1 s where the
corpus sweep is 27 s, stage 5 compiles the 334 bodies of that one package in 12 s, stage 6 writes it in 1 s, and
the untouched seventeen are placed from the shipped payloads through the writer's own assembly. The manifest reads **17 identical + 1 expected edit** (`StargateMenus.u` 285,884 → 285,886) and
`package-check` stays green with the edit as the named difference. The incremental output is not a cheaper
approximation: a full-emit build of the same edited tree agrees on **18 of 18 packages** (`sha256` equal,
`be637e55c4d3fda3…` for the edited one in both; `docs/COMPILE.md`, `docs/REBUILD.md`).

**What it does not prove.** Nothing boots: the edited package this path writes is the disc experiment's input,
not a run, and the edit is a literal changed at the same statement, not a new construct (`docs/UNKNOWNS.md` U52).

## A declaration edit is one flag in the change loop (measured 2026-12-15)

The change loop's `--edit` replaced a class file wholesale, and a `--drop` or `--add` also needed one spelling the
same text change: stage 6 compares the text it derives from the declaration edit with the tree's text and refuses
a disagreement. Stage 3 now applies that text half itself (`tree-edit`, `uscript-package.py --tree-drop` /
`--tree-add`), cutting with the writer's own `drop_declaration` rule and inserting a declaration file with its
newlines preserved, so a declaration edit is one flag.

| one-flag build (`tools/build.sh --target hybrid --emit`) | manifest | file |
|---|---|---|
| `--drop StargateMenus/SGPageBase.InitComponent` | 17 identical + 1 expected edit | 285,884 -> 284,991 bytes (`66d2a2a4...`), 1,809 -> 1,806 exports, 23 overrides remapped |
| `--add StargateMenus/SinglePlayerNewGame.DoAnswer=doanswer.uc` | 17 identical + 1 expected edit | 285,884 -> 286,024 bytes (`fa72b7eb...`), 334 functions |

The drop also shifts the compiled defaults streams `--defaults-dir` splices (they are produced against the shipped
export numbering): **155** references moved with the same rule `renumber_after_removal` applied to the shipped
streams, and the read-back verified 155 defaults refs name the same object. Both runs are deterministic (the drop
built the same sha256 on a repeat) and nothing boots; the disc is still the next experiment.

## A default is edited one flag in the change loop, and a whole-block `--edit` compiles (measured 2026-12-15/16)

`tools/build.sh --default-edit PACKAGE/CLASS.PROPERTY=VALUE` closes the last payload a change loop could not
edit: stage 4b compiles that class's `defaultproperties` block with the line rewritten and stage 6 splices the
stream, resizing the `Class` payload when it changes length. One `IpDrv/MasterServerUplink` string edit builds in
29 seconds and lands on the same sha `inventory/package_defaults_edit.csv` records for the tool-level round trip
(83,120 -> 83,122 for the longer value, 83,113 for the shorter, 83,120 for a same-length new value), the shipped
value is the 18-of-18 control, two packages build in one run, and beside a `--drop` the edited stream's own 3
references shift with the table (`docs/COMPILE.md`).

**A whole `defaultproperties` block in an `--edit` file compiles now (2026-12-16).** The earlier gate refused it
because the merge wrote the shipped block over the edited one (so the stream stayed 211 bytes) and the block the
edit file carried was written into the class's `ScriptText` payload (`IpDrv.u` 83,120 -> 83,261 bytes).
`tools/uscript-defaults.py --split-edit-source` now splits the file at its last block: the base text goes into
the pre-merge tree (and becomes the `ScriptText` payload, byte-identical to shipped), and the block goes to stage
4b as `--block-edits-file`, which compiles the class's lines from it and replaces any subobject block the file
spells. `IpDrv/MasterServerUplink`'s block with `MSUPropText="Advertise Server X"` builds 83,120 -> 83,122 bytes
with sha `6aad968f...` (`texts_changed` 0); `StargateMenus/InGameMenu`'s block with
`cExitBN.Caption="Return to Main Menu X"` builds 285,884 -> 285,886 with sha `e7590034...` -- both the
`--default-edit` shas, **17 identical + 1 expected edit**. An edit that writes no stream (a misspelt property or a
subobject the class text does not spell, refused `edit-property-absent`) still fails the stage instead of passing
green.

**What it does not prove.** Nothing boots; the edited package is the disc experiment's input.

## A class's default subobjects are compiled from the same text (measured 2026-12-15)

`tools/uscript-defaults.py` now compiles every `Begin Object` block in the rendered `defaultproperties` too: a
default subobject is an export of its own carrying a property-block payload. The sweep pairs **1,697** blocks with
their exports and compiles all **1,697 byte-identically**, 0 differing, 0 refused, 0 missing
(`inventory/defaults_write.csv`); the renderer changes that number needed are 180 whole-payload one-tag blocks
(rendered empty before `block_for_export` took `U55`'s rule), 8 `BeamEndPoints` arrays whose nested `RangeVector`
structs exceeded the depth guard, fixed-array scalar indices in subobject lines (`KInertiaTensor(3)=5.0`), and a
dotted enum member type (`actor.emsgtone`). A subobject's delegate binds its own export on 155 values and the
container class on 39, exactly the 39 whose handler the subobject's class chain does not declare; object references
inside a subobject block resolve duplicates against the container class (`View.ref_outer`), measured on
`QuestionPage.cPanel.MyComponents`.

`tools/uscript-package.py --defaults-dir` reads `subobjects.csv` and splices each stream at its block start, resizing
the subobject export's payload when the stream length changes: `StargateMenus` (93 class + 176 subobject streams)
rebuilds byte-identical, and `--default-edit StargateMenus/InGameMenu.cExitBN.Caption="Return to Main Menu X"`
(also the subobject row of `inventory/package_defaults_edit.csv`) compiles the block 114 -> 116 bytes and moves
`StargateMenus.u` 285,884 -> 285,886 with one payload differing. **What it does not prove:** nothing boots — the
edited subobject package is the runtime stream's disc experiment, not a run.

## A same-size change-loop build: the shape a boot has accepted (measured 2026-12-15)

`tools/uscript-package.py --keep-payload-sizes` (and `tools/build.sh --keep-size`) holds every payload at its
shipped serial size -- the conservative shape every boot on this page accepted (a payload may in fact change size
once the header's size dword is rewritten with it, the rule above). A changed body compiled shorter than its
shipped body is padded back with `Nothing` statements (`tools/uscript-pad.py`), a changed class text shorter than
its shipped text is padded back with trailing spaces, and any edit that would change a payload's size is refused
by name rather than resized. A compiled **defaults stream** has no padding form (its block ends on the payload's
last byte), so a `--default-edit` under `--keep-size` must keep its block's shipped length: a same-length value
passes (`CachePlayerCount=1`, `IpDrv.u` 83,120 -> 83,120 bytes, sha `9ac940606c3aea51…`), and a longer stream is
refused naming the stream (`a compiled defaults stream cannot be padded`).

| run | result |
|---|---|
| shipped `StargateMenus` tree, writer alone (`--only StargateMenus --keep-payload-sizes`) | 334 bodies, 98 texts, 0 resized, **byte-identical** |
| `build.sh --target hybrid --emit --keep-size --edit StargateMenus/MainMenu` (`"Build: "` -> `"B: "`) | every stage PASS; `StargateMenus.u` 285,884 -> **285,884** (sha `79be8cb480d6a3bb…`), 1,809 payloads with **0 size differences**, 1 body padded 4 bytes and 1 text padded 4 spaces, pairs shifted 2, manifest 17 identical + 1 expected edit |
| `--keep-size --default-edit IpDrv/MasterServerUplink.MSUPropText="Advertise Server X"` (stream 466 -> 468) | **FAIL** stage `repack`: `IpDrv.u: payload 43 (MasterServerUplink) changes size 466 -> 468: a compiled defaults stream cannot be padded, so the edit has to keep its block's shipped 466 bytes (a same-length value builds)` |
| `--keep-size --default-edit IpDrv/MasterServerUplink.CachePlayerCount=1` (stream 466 -> 466) | every stage PASS; `IpDrv.u` **83,120** bytes (sha `9ac940606c3aea51…`), manifest 17 identical + 1 expected edit, 0 payloads resized |
| the same edit lengthened (`"Build: XXXXX"`) | **FAIL** stage `repack`: `the edited class text is 2099 bytes, longer than the shipped 2094; --keep-payload-sizes cannot shorten a class text (docs/L1_READINESS.md)` |

The fitted package is the input the disc experiment needs — every export still has its shipped serial size, only
bytes differ — and nothing here boots it (the runtime stream's instrument).

## A state-nested body and a state declaration build; a State's own code edit is refused (measured 2026-12-15)

The change loop's `--edit` replaces one class text, and a class can carry a `State` export whose own code block
(statements at state scope under a label) is a second code region the emitter does not compile. Through
`tools/build.sh --target hybrid --emit` on `AmbientCreatures/TransientAmbientPawn`: a state-nested function body
edit (`Dying.Landed` + `Sleep(0.5);`, body 14 -> 22 bytes) passes every stage with `AmbientCreatures.u`
73,342 -> **73,365**, payload 46 -> 54, text 3,820 -> 3,835 and pairs shifted 17; `--drop
AmbientCreatures/TransientAmbientPawn.Dying.Landed` is 96 functions and **73,103** bytes (cascade 1 record
`HitNormal`, pairs shifted 16); `--add AmbientCreatures/TransientAmbientPawn.Dying.DoStateThing` is 97 functions and
**73,486** bytes with `texts_changed` 1 (fixed from a double count in the `--add` pass). A state-nested edit is
therefore the same shape a class-level body edit is — and nothing here boots. The `State` export's **own** code is
not compiled: before the gate an edit to `Dying`'s `Sleep(5);` -> `Sleep(6);` built PASS with only the `ScriptText`
payload differing and the `State` payload byte-identical. `tools/uscript-package.py` now refuses a text edit outside
a function/event body (or a declaration header, unless `--drop`/`--add` names it) by name, which also refuses an
`--edit` to a `var` line or a function signature; `docs/COMPILE.md` carries the table.

## A State payload's own pair moves with the class text (measured 2026-12-15)

A `State` export's payload carries the same `(0, Line, TextPos, ScriptStorageSize)` header a `Function` does, and
its pair names where the state's own label code begins — the first label or statement after the declarations at the
state's own scope, or the state's closing brace when it declares nothing there. `tools/header-run.py`'s
`state_derive` derives **553 of 553** states' shipped pairs from the class text (comments and inactive `#ifdef`
arms blanked; a header may spell `extends Parent`): **166** name the first token of the state's own code — the
same 166 payloads `inventory/state_code.csv` walks a code region for — and **387** the state's closing brace (the
387 whose `LabelTableOffset` is `0xffff`). Before this the writer never refreshed the pair: prepending
`// p\n` to `AmbientCreatures.TransientAmbientPawn` moved 17 `Function` pairs and left both `State` payloads
byte-identical. Now `tools/uscript-package.py` refreshes it in `--refresh-pairs`/`--text-dir`/`--shift`/`--drop`/
`--add`: the shipped tree is 18 of 18 packages byte-identical with `inventory/package_emit.csv` reading
`state_pairs_exact` 553 / `differ` 0, and the shift moves Dying 184/3620 -> 185/3625 and Wandering 148/2881 ->
149/2886 ("moved by exactly the text's length 2, otherwise 0") with the package's nine other states unmoved
(`docs/COMPILE.md`, `docs/UNKNOWNS.md` U59). The state's own code is still carried, so its size dword is the
shipped one; nothing here boots.

## A State export's own code is the emitter's bytes on 553 of 553 states (measured 2026-12-16)

A `State` export carries its own code region beside its `Function` children -- the statements at state scope under
its labels -- and `tools/uscript-emit.py` now compiles it from the class text (`state_code_of` / `emit_state_code`):
labels are positions with no bytes, `Goto('Label')` writes `0d 21 <name index>`, `Stop;` is `08`, the implicit
`Stop` ends the code, `0x0b` padding aligns the widened code to four bytes before the reverse-order `LabelTable`,
and the record's `LabelTableOffset` is the table's widened position + 1 (`0xffff` with no labels).
**553 of 553** State scripts in the 18 packages are the shipped bytes (**166** with label code, **387** the bare
`08 47` script; `inventory/state_code_emit.csv`, `--check` in `make ci`), and `tools/uscript-package.py` splices that
script into every `State` payload beside its pair, so the shipped tree stays 18 of 18 packages byte-identical.

The edit that used to be refused now builds: `AmbientCreatures/TransientAmbientPawn`'s `Dying` state `Sleep(5);` ->
`Sleep(6);` through `tools/build.sh --target hybrid --emit` passes every stage with `AmbientCreatures.u` 73,342 ->
73,342 bytes, the `State` payload differing at the literal (`1e 0000a040` -> `1e 0000c040`) and the class's
`ScriptText` with it. A function declaration's signature compiles through its own rule below (a parameter or return value added or removed included); the rest of the class text's
declarations compile through their own rules. Nothing boots -- the edited package is the disc
experiment's input.

## A class `var` declaration's modifiers compile into its property record (measured 2026-12-16)

An edit to a `var` line used to be refused by name, and the rule it needs is measured: `tools/uscript-vars.py`
(`make class-var-records`, `inventory/class_var_records.csv`, `--check` in `make ci`) reads the class text's
depth-0 `var` declarations and matches **11,317** of the **11,462** class-level property records — every
record carries the bits its modifiers spell (**0 misses**), the editable bit `0x1` is present exactly when a
Category is (**0 disagreements**) and the Category index is the class's own name for `var()`/`automated`, the
spelled name for `var(X)` and `0` for a bare `var` (**11,317 of 11,317**). The residual bits are the type's
word and the class's `replication` block (`0x20` reliable/unreliable, `0x80000` persistent).

`tools/uscript-package.py` now compiles a `var` edit's modifiers/category into the record: through
`tools/build.sh --target hybrid --emit --edit StargateMenus/SGPageBase=…`, dropping `localized` from
`var localized string TitleString;` passes every stage with record flags `0x408000` -> `0x400000` and
`StargateMenus.u` 285,884 -> **285,874**; adding `var(Display)` writes flags `0x408001`, category index 680 and
a payload **13 -> 14** bytes (**285,894**, the two-byte category index), each **17 identical + 1 expected
edit**. Adding/removing a `var`, changing its type or dimension, and a modifier whose bit is not measured are
refused by name. Nothing boots: the edited package is the disc experiment's input.

## Every class-level property record's declaration is read, and a GUI class edits (measured 2026-12-16)

`tools/uscript-vars.py`'s scan read 11,317 of the 11,462 class-level property records, and the residue was
three declaration shapes it did not parse: **56** declarations that spell an inline `enum` in a brace block
(`var(Display) enum ERenderStyle { STY_None, ... } Style;` on `Engine.Actor`) and **2** inline `struct`s
(`var struct BeaconInfo { ... } Beacons[32];` on `IpDrv.ClientBeaconReceiver`, `Engine.TestInfo.ST`), **7**
declarations whose keyword is capitalised `Var` (`StargateVehicles.AlkeshBombProjectile`'s `FearRadius`,
`FearHeight`, `BombFearspot`, `bSpawnFearSpot`, `bInBlastRadius`; `StargateGame.UnrealPawn.BloodSmudgeCount`;
`StargateGame.StaffCannonGun.TargetTexPanner`), and the **80** `DelegateProperty` records no `var` declares at
all. All four are read or accounted for now (`inventory/class_var_records.csv`, `--check` in `make ci`;
updated 2026-12-16: the 34 `pointer` declarations carry `PointerProperty` records after all, and the
census's record filter simply did not list that kind — **11,416 of 11,496** now):

* the statement ends at its `;` outside braces, the inline block's type is `enum EName` / `struct Name`, and a
  `var` inside the struct (depth 1) is skipped: the 58 records match their declarations —
  **11,416 of 11,496** matched (the 11,462 property kinds plus 34 `PointerProperty` records), 11,416
  parsed declarations, **0 parse problems**;
* the 80 records are the compiler's own holders, one per `delegate` declaration
  (`delegate OnThing();` / `delegate bool OnClick(GUIComponent Sender);` makes `__<Name>__Delegate`, the name
  being the identifier before the parameter list), checked by name and kind (`delegate_holder` 80);
* the 34 `pointer` declarations (`Core.Object.ObjectInternal`, `Engine.Sound.Handle`, ...) are matched
  too: each carries a `PointerProperty` record, the kind the census's filter omitted;
* `editinlinenotify` is fitted (`0x44000000`, implying `editinline`'s `0x04000000`): the one record that spells
  it, `GUI.GUIMultiComponent.Controls`, carries `0x44400001`, and the modifier table now has no unfitted word
  the corpus uses.

The change loop compiles those declarations too: `tools/build.sh --target hybrid --emit --edit ...` gives
**17 identical + 1 expected edit** on

* `GUI/GUIMultiComponent`, `editinlinenotify` dropped from `var(Menu) editinlinenotify array<GUIComponent>
  Controls;`: record flags `0x44400001` -> `0x00400001`, `GUI.u` 658,290 -> **658,273** (text 17 bytes shorter,
  148 `ScriptText` payloads written with 1 changed, pairs shifted 42, 800 functions / 719 emitted / 81 relays);
* `Engine/Trigger`, `var() enum ETriggerType { ... } TriggerType;` -> `var(Collision) ...`: the record's
  Category index 4 -> 12, payload 15 bytes both ways, `Engine.u` 3,090,635 -> **3,090,644** (text 9 bytes
  longer; the resized payload is the `ScriptText`), 3,842 functions, 3,398 emitted, 444 relays, 0 carried.

The GUI build first refused `moImageListMap.MapName`: that class carries **both** a `StrProperty` named
`MapName` and a `GUILabel` default subobject named `MapName`, and the subobject splice keyed on
`(container class, export name)` read the property record's payload as the 50-byte subobject block (`the
payload reads None at 1`); the splice skips `PROPERTY_KINDS` exports now and the package writes. A `var`
added/removed/retyped and a modifier the table does not fit are refused by name; an inline `enum`'s members
compile into their `Enum` export payload (updated 2026-12-16, the section below) and a `struct` block's
modifier words and member fields into its `Struct` export and its members' records (the last section). Nothing boots:
the edited packages are the disc experiment's input. `docs/UNKNOWNS.md` U61 carries the rule and the residue.

## An enum declaration's members compile into its `Enum` export payload (measured 2026-12-16)

A class text's `enum` block is an export's payload, not only text: `tools/uscript-enums.py` (`make enum-exports`,
`inventory/enum_exports.csv`, `--check` in `make ci`) scores the rule `[0][0][Next][count][entry name indices]`
against every `Enum` export the 18 packages carry — **222 of 222** agree with their owning class's
declaration (220 exact, 2 case-folded to the name table's spelling), including 56 inline `var enum`s, a
capital `Enum`, and two enums an inline `Struct` owns. `tools/uscript-package.py` compiles an `--edit` to an
existing enum's member list into that payload: `IpDrv/TcpLink`'s `var enum ELinkState` gaining
`STATE_EnumProbe` builds through `tools/build.sh --target hybrid --emit --edit` in 30 s with
`IpDrv.u` **83,120 -> 83,202** bytes, the export payload 22 -> 24 bytes, a new name appended (445 -> **446**),
manifest **17 identical + 1 expected edit**, and `inventory/enum_exports.csv` reading the edited row `agree`.
`--keep-size` refuses it earlier on the class text's growth (3,603 -> 3,660 bytes). Adding or removing an
enum declaration and renaming a declaration compile since the sections at the end of this page (a struct's member set too); nothing boots.


## A `struct` declaration's modifiers and members compile (measured 2026-12-16)

`tools/uscript-structs.py` (`make struct-exports`, `inventory/struct_exports.csv`, `--check` in `make ci`)
scores all **178** `Struct` exports of the 18 packages against their class text's `struct NAME { … }`
declarations: the export payload is a six-value front then a 16-byte tail whose little-endian `StructFlags`
dword is the declaration's modifier words (`native` 0x1, `export` 0x2, `init` 0x8) on **178 of 178**, and each
declared member is a property record (outer = the `Struct`) with the class-`var` field rule — **854 declared
members, 854 records**, 0 missing modifier bits, 0 editable-bit disagreements, 363 of 363 Categories agreeing
and 854 of 854 kinds agreeing. `tools/uscript-package.py` compiles an `--edit` to a struct's modifier words and
to an existing member's modifiers/category: `StargateGame/StargateVehicle`'s `struct native export
DriverWeaponStruct` -> `struct native`, `WeaponBone` gaining `editconst` and `WeaponClass` `var(Display)` build
with every stage PASS, `StructFlags` 3 -> 1, the member's flags 0x80001 -> 0xa0001, the Category index
482 -> 287, `StargateGame.u` 3,031,678 -> **3,031,688**, manifest **17 identical + 1 expected edit**, and the
census over the written package still reads 178 of 178. A struct's `extends` base compiles into its `Super`
(record `super` and payload front slot 1): `Core/Object`'s `struct Plane extends Vector` -> `extends Box`
builds every stage PASS, `Core.u` 79,165 -> **79,164**, `Plane` `super` 71 beside `Box` 0, and an unknown base
is refused by name (`docs/COMPILE.md`). A struct's member set compiles since the end of this page; its name and an enum's name
compile as a rename (the next section); nothing boots.
`docs/UNKNOWNS.md` U63 carries the rule and the residue.


## A declaration's name compiles into its export record (measured 2026-12-16)

An enum or struct declaration can be renamed by an `--edit` and the export record moves its name instead of
being refused. `IpDrv/InternetLink`'s `enum ELineMode` -> `enum ELineModeX` builds with every stage PASS,
`IpDrv.u` **83,120 -> 83,138** bytes, manifest 1 expected edit, and `tools/uscript-enums.py --census` over
the written package reads `ELineModeX` `agree`; `IpDrv/MasterServerUplink`'s `struct MD5UpdateData` ->
`MD5UpdateDataX` builds PASS at **83,143** bytes and its 3 member Categories move with it. Renaming either
back on the written package restores the shipped `IpDrv.u` byte for byte (sha `669c831b...`); a `var` type
line that changes only from the old type name to the new one is admitted as the rename. Also measured:
`--add PACKAGE/CLASS.STATE.FUNCTION` with a tree now passes its state to `declaration_text`, so
`AmbientCreatures/FishBase.Swimming.Landed` (the name is also class-level and in `Flopping`) builds PASS,
73,342 -> **73,520** bytes. Adding/removing a declaration, a member rename and cross-package references stay
refused/untouched; nothing boots. `docs/COMPILE.md` carries the rule and `docs/UNKNOWNS.md` U62/U63 the update.

## The gate reads a declaration that carries modifier words, and two record fields compile (measured 2026-12-16)

The change loop's gate (`tools/uscript-package.py`'s `_decl_info`) required the first token of an `_SRC_FUNC`
match to be `function`/`event`, so every declaration that opens on a modifier word was outside its own span --
**3,679 of 12,062** declarations over **502 classes** -- and a body edit inside a `simulated`/`final`/`native`
declaration was refused as text outside any body (`IpDrv/MasterServerUplink.Tick` at the previous head). The
gate reads modifier-led declarations now, a declaration's **modifier words** compile into its `FunctionFlags`
dword (`declaration_word(mods, kind, has_body, shipped & 0xC0)` reproduces the shipped dword on **9,683 of
9,683** declarations the class text spells, 3,101 of them carrying a modifier word: dropping `simulated` from
`IpDrv/MasterServerUplink.Tick` builds every stage PASS, flags `0x00020102` -> `0x00020002`, `IpDrv.u` 83,120 ->
**83,110**), and a `var`'s **`[n]`** compiles into its record's `ArrayDim` (**11,415 of 11,416** rows of
`inventory/class_var_records.csv` read `dim_ok` yes; `MSUPropText[MSUPROPNUM]` -> `[4]` builds PASS, ArrayDim
2 -> 4, `IpDrv.u` 83,120 -> **83,111**). Nothing boots: the edited packages are the disc experiment's input.

## A `[n]` resolves through the class's ancestors, and a struct member's dimension compiles (measured 2026-12-16)

`resolve_dim` searched the class's own text only, so `StargateContent.StaffWeaponProjectile.NormalSpawnSound`'s
`[MAX_SPAWN_SOUNDS]` was `unresolved` (11,415 of 11,416 `dim_ok`) -- the const is `Engine.Projectile`'s, an
ancestor across a package boundary. `ancestor_texts` walks the super chain and `resolve_dim(value, text, extra)`
reads the ancestors' `const`s after the class's own: `inventory/class_var_records.csv` reads **11,416 of 11,416**
`dim_ok`, and `inventory/struct_exports.csv` gains `dim_total`/`dim_ok` at **854 of 854** member records. The
change loop compiles a dimension edit for both: `StaffWeaponProjectile` `[MAX_SPAWN_SOUNDS]` -> `[4]` builds
every stage PASS (`StargateContent.u` 1,743,988 -> 1,743,973; ArrayDim 3 -> 4) and `Engine/Interaction`
`XUID[12]` -> `[16]` (a struct member; ArrayDim 12 -> 16, same file length). Nothing boots.

## A `replication { }` block compiles: property bits and a function's NetReliable bit (measured 2026-12-16)

`tools/uscript-replication.py` (`inventory/replication_blocks.csv`) scores 152 classes: an entry names a
function (`Net` 0x40, `reliable` + `NetReliable` 0x80), a property (`0x20`), the `persistent` statement a
property (`0x80000`) -- 5,247 of 5,247 function pairs, 318 of 318 and 705 of 705 property bits, 522 entry names.
The change loop now admits the block as a region: a property edit rewrites the `0x20`/`0x80000` bits from the
new text and a function edit writes the word at its own tail position (`end-4`, or `end-6` for a Net function,
which the old `end-4` read as half the word on 247 payloads). Built: `Engine/Controller` `reliable` ->
`unreliable` on `ServerReStartPlayer` gives `0x000200c2` -> `0x00020042` (`Engine.u` 3,090,635 -> 3,090,637);
`Engine/LevelInfo`'s first entry losing `Pauser` clears its record's `0x20` (`Engine.u` 3,090,635 -> 3,090,627).
A `replication { }` entry that flips a function's `Net` bit now compiles too: `RepOffset` is the expanded
offset of its entry's condition in the class's own `Script` (`tools/uscript-repconditions.py`,
`inventory/rep_conditions.csv`: 204 of 204 base class-level Net functions at their entry's condition start, 26
class-level overrides and 112 state-nested functions at `0xffff`, 342 records in all; `docs/COMPILE.md`). A
changed condition was refused by name because its expression bytes were not compiled (**updated
2026-12-17:** they are, section at the end of this page). A modifier edit on a
replicated function compiles as well. Nothing boots.


## A declaration's signature compiles at the same arity (measured 2026-12-16)

`tools/uscript-signature-records.py` scores every function-owned record (`Function`'s `Children` chain) against
the declaration the class text spells: **21,126** records over **10,148** functions (10,135 chain exactly),
kind 21,081, `ArrayDim` 21,081, `PropertyFlags` 21,079, type reference 20,970 `yes` + 111 `ArrayProperty`
`Inner` records, **2** rows differ and 45 are `chain` (13 functions whose shipped chain does not spell the
declaration's order). The writer (`apply_signature_edits`) compiles a parameter's type, modifier words, dimension
or name and a return type through `tools/build.sh --target hybrid --emit --edit`: `IpDrv/InternetLink`
`int GetLastError()` -> `byte` (83,120 -> 83,122; record IntProperty -> ByteProperty, ref `[0]`), `coerce string
Str` (83,120 -> 83,127; flags 0x400080 -> 0x400880), `IpAddr Arg` -> `IpAddr Thing` (83,120 -> 83,134; record
name appended), `string Str` -> `name Str` (83,120 -> 83,118; record class StrProperty -> NameProperty) -- every
stage PASS, manifest 17 identical + 1 expected edit. Three corrections came out of the census: `coerce` is 0x800
(not 0x20, `CPF_Net`), a `ByteProperty` writes its reference even when 0, and `type_reference` filters an import
by its class (two `Font` imports in StargateGame). A parameter added or removed, a return value gained or
dropped, a state declaration's signature and an `array<>` element-type change stay refused by name. Nothing
boots.

## A state-nested signature, an array's element type and a record added compile (measured 2026-12-16)

The same-arity signature rule left three shapes refused; each is now written and measured through
`tools/build.sh --target hybrid --emit --edit` on an edited class text (manifest **17 identical + 1 expected
edit**, every stage PASS, nothing boots):

* **a state-nested declaration**: its `Function` record is owned by the `State` export, resolved by
  `declaration_export` with the state the declaration sits in. `AmbientCreatures/TransientAmbientPawn` state
  `Wandering`'s `function Landed(vector HitNormal)` -> `float HitNormal`: `AmbientCreatures.u` 73,342 ->
  **73,340** (the `Vector` struct record becomes a `FloatProperty`, the text one character shorter);
* **an `array<X>` -> `array<Y>` element type**: the array record keeps its reference (the compiler's `Inner`
  record beside it) and that record is rewritten from the new element's class, word and reference
  (`inner_record`, `element_spec`); `inventory/signature_records.csv` now scores the rule on the **111** Inner
  records -- **110 agree**, the exception being the census's own `differ` row (`GUI.u
  GUIController.GetMutatorList`, a package-qualified struct name). `StargateMenus/VirtualKeyboardPanel`
  `array<GUIButton>` -> `array<GUILabel>`: `StargateMenus.u` 285,884 -> **285,883**;
* **a parameter added or a return value gained**: the child record is appended at the export table's end and
  the `Children` chain relinked (the `Function`'s front slot 4 is the head, each record's `Next` its
  successor). `function DestroyAll()` -> `DestroyAll(int N)`: 73,342 -> **73,383**; `function MakePermanent()`
  -> `function int MakePermanent()`: 73,342 -> **73,375**; both plus a state parameter (`Landed(vector, int)`)
  in one class: **73,435** with 3 payloads resized.

**Still refused.** A second class in the same package that removes a signature record is refused by name
(`docs/COMPILE.md`); a signature-record cut beside `--drop`/`--add` composes since 2026-12-17; a whole declaration
added or removed is still `--drop`/`--add`'s. `docs/UNKNOWNS.md` U67's `RepOffset` is measured in the class-script
section above (a Net flip compiles).

## A signature record is cut by the middle drop's renumber, and an `Inner` record is written or dropped (measured 2026-12-16)

The record set a function declaration owns -- parameters, return value, locals, and the `Inner` record an
`array<X>` owns beside its `ArrayProperty` record -- now compiles in every direction through
`tools/build.sh --target hybrid --emit --edit` (every stage PASS, manifest **17 identical + 1 expected edit**,
nothing boots):

| edit | result |
|---|---|
| `AmbientCreatures/TransientAmbientPawn` `MoveTimeTo(vector Destination)` -> `MoveTimeTo()` | export 245 cut, `ReturnValue` 248 -> **247**, `AmbientCreatures.u` 73,342 -> **73,294**, 367 -> **366** exports; `verify_identity` and `verify_ref_identity` pass |
| `Engine/GameProfile` `CanChangeTeam(Controller Other, int NewTeam)` -> `(int NewTeam, Controller OtherRenamed, bool bExtra)` | `NewTeam` reordered and paired, `Other` cut (17082), `OtherRenamed` + `bExtra` appended at the tail (names 10,406 -> **10,408**, exports 17,980 -> **17,981**); `Engine.u` 3,090,635 -> **3,090,717** |
| `Engine/Controller` `GetDebugLocation(int LocNum)` -> `GetDebugLocation(array<int> LocNum)` | `Inner` record appended (export **17,981**, `IntProperty`, `Outer` = array record 10,261); `Engine.u` 3,090,635 -> **3,090,674** |
| `Engine/MaplistManagerBase` `AddList(..., array<string> Maps)` -> `string Maps` | `Maps` `ArrayProperty` -> `StrProperty`, its `Inner` record cut and the table renumbered (`ReturnValue` 10,877 -> **10,876**); `Engine.u` 3,090,635 -> **3,090,597**, exports 17,980 -> **17,979** |

**What it does not prove.** Nothing boots: the edited packages are the disc experiment's input. A cut beside
`--drop`/`--add` composes since 2026-12-17 (`docs/COMPILE.md`).

## A class-level `var` declaration is added and removed (measured 2026-12-16)

A `var` declaration is a property record of the class's `Children` chain, and the change loop now edits the set
both ways with `--drop PACKAGE/CLASS.var:NAME` and `--add PACKAGE/CLASS.var:NAME=DECLFILE` (`docs/COMPILE.md`):
the record goes with the `Inner` record an `array<X>` owns, the chain relinks (a property's, `Enum`'s and
`Const`'s front is `[0][0][Next]`, a named front's slot 2 the same link), the `var ... ;` statement is cut from the
text and the table renumbers and verifies as a function drop does; `--add` builds the record from
`tools/uscript-vars.py`'s rule and places it in the chain's property run at its declaration's text position.
`tools/build.sh --target hybrid --emit`: `--drop IpDrv/TcpLink.var:SendFIFO` gives 534 -> 532 exports and
`IpDrv.u` 83,120 -> **83,029** bytes, `--add IpDrv/UdpGamespyQuery.var:ProbeCounter=file` gives 83,120 ->
**83,193**, both with every stage PASS and manifest **17 identical + 1 expected edit**; `--roundtrip` returns the
shipped file byte for byte on **8 of 10** sampled declarations (and the two refusals are by name: an inline
`struct` `var`, and an `array<>` element the type-word census has no row for). A `var` whose default the class's
block sets is refused by name (a `var` a `replication { }` entry or the `persistent` list names is written too --
section below); nothing boots.

## A property's kind and a primitive type change compile (measured 2026-12-16)

`property_kind()` now strips the `enum`/`struct` keyword a declaration may spell in front of its type (58
class-level declarations) and reads a bare `pointer` as a `PointerProperty` (34 declarations);
`inventory/class_var_records.csv` scores the rule into `kind_rule`/`kind_ok` and reads **11,415 of 11,416**
records agree (`Engine.LevelInfo.EventCache`, declared `array<Name> EventCache[64]` but written as a
`NameProperty`, is the named exception the writer refuses). The six **primitive** types (`byte`, `int`,
`bool`, `float`, `string`, `name`) are fully described by the measured record fields — kind, type word
(`0x400000` on `string`, `0` on the other five) and reference list (`[0]` on `byte`, empty on the rest) — on
**7,483 of 7,484** class-level records (`Engine.Sound.FileName`'s native transient `string` is the one word
exception) and **598 of 598** struct-member records. A primitive type change therefore compiles through
`--edit` for both a class `var` and a struct member:

| edit | result |
|---|---|
| `IpDrv/UdpLink`: `var() const int BroadcastAddr;` -> `float` | every stage PASS, `IpDrv.u` 83,120 -> **83,122**, 111 functions, 83 emitted, 103 pairs exact / 0 differ, manifest **17 identical + 1 expected edit** |
| `IpDrv/InternetLink`: struct `IpAddr`'s `var int Port;` -> `float` | every stage PASS, `IpDrv.u` 83,120 -> **83,122**, 100 pairs exact / 0 differ, **17 identical + 1 expected edit** |
| `--drop UWindow/UWindowDialogControl.var:MinHeight` from `var float MinWidth, MinHeight;` | the statement keeps `MinWidth` (`var float MinWidth;`, text 2,831 -> **2,820** characters), export 2,538 removed, 3,446 -> **3,445** exports, `UWindow.u` 652,275 -> **652,235**, 715 pairs exact / 0 differ, **17 identical + 1 expected edit** |

Any non-primitive type change (object, class, struct, enum, array, delegate, pointer) was refused by name
at this section's commit. Nothing boots the edited packages; they are the disc experiment's input.


## A `var` a `replication { }` entry names drops and adds, and the two-byte field is its condition start (measured 2026-12-16)

`tools/uscript-repconditions.py` (`inventory/rep_conditions.csv`) now reads the two-byte field a `0x20`
class-level property record carries after its Category (`net_props` / `net_prop_agree` / `net_prop_differ` /
`net_prop_unlocated`): **318** records over 56 classes, **315 agree**, **0 differ**, **3 unlocated**
(`Engine.Powerups`). **Updated 2026-12-17:** the chain places it and the census reads 318 agree, 0 differ, 0 unlocated (section at the end of this page). The change loop writes it and both directions of a `var` a `replication { }` entry or the
`persistent` list names: `--drop PACKAGE/CLASS.var:NAME` cuts the name from the entry's comma list or the
`persistent` list (refusing a sole name beside its `if` condition, which would drop a condition from the class's
`Script`), `--add ...var:NAME=DECL` writes `0x20` and the condition start; a `Net` flip on an overriding
declaration writes `0xffff`.

Measured through `tools/build.sh --target hybrid --emit` (every stage PASS, manifest **17 identical + 1 expected
edit**, nothing boots):

| edit | result |
|---|---|
| `StargateGame/GravCrane` +`var byte GravProbe;` in the class and in the second `reliable if` entry, `--add ...var:GravProbe` | `StargateGame.u` 3,031,678 -> **3,031,759**, exports 13,425 -> **13,426**, record 15 bytes, field **24** (`starts [0, 24]`), 3,257 pairs exact |
| `StargateGame/ProgressTrigger` +`var byte ProbeState;` and in the second entry, `--add ...var:ProbeState` | `StargateGame.u` 3,031,678 -> **3,031,762**, record 16 bytes, field **13** (`starts [0, 13]`), chain `ProgressLoopStartTime -> 13,426 -> Enum 4,570`, 3,261 pairs exact |
| `StargateGame/GravCraneConsole` adds `PostBeginPlay` to the existing `reliable if` entry | `StargateGame.u` 3,031,678 -> **3,031,695**, payload 255 -> **257**, `FunctionFlags` 0x00020102 -> **0x000201c2**, `RepOffset` **0xffff**, 3,258 pairs exact |
| `--drop Engine/Pawn.var:HitFxTicker` | export 11,373 cut, text 102,468 -> **102,419** chars, `Engine.u` 3,090,635 -> **3,090,554**, exports 17,980 -> **17,979**, 3,153 pairs exact |
| `--drop StargateGame/StargatePawn.var:LastIdleAnim` | export 11,291 cut, text 146,798 -> **146,759** chars, `StargateGame.u` 3,031,678 -> **3,031,609**, exports 13,425 -> **13,424**, 3,029 pairs exact |
| `--drop StargateGame/GravCraneConsole.var:Crane` | refused by name: the entry carries an `if` condition and no other name |

**What it does not prove.** Nothing boots (the edited packages are the disc experiment's input); a changed
condition expression compiles since the section at the end of this page; a `var` whose default block sets it and an inline
`enum`/`struct` `var` now drop (the sections below and at the end). The ProgressTrigger add also exposed a property-run placement bug: the walk reached an `Enum` member
(whose front has no name) and died relinking it; the walk now ends at the first non-property member after the
run.


## A dropped declaration's tags, its inline `Enum` and a `delegate`'s records go with it (measured 2026-12-16)

The change loop could drop a `var` but refused three shapes its declaration owns. Now, through
`tools/build.sh --target hybrid --emit --drop` (every stage PASS, manifest **17 identical + 1 expected
edit**, nothing boots):

| drop | result |
|---|---|
| `Editor/BrushBuilder.var:ToolTip` (the defaults block sets it) | `Editor.u` 457,514 -> **457,427**, block 35 -> 15 bytes |
| `Engine/TexEnvMap.var:EnvMapType` (inline `enum ETexEnvMapType`) | `Engine.u` 3,090,635 -> **3,090,408**, exports 17,980 -> **17,978** |
| `GUI/GUIComponent.delegate:OnArrival` | `GUI.u` 658,290 -> **658,085**, exports 3,682 -> **3,678**, class children 243 -> 241 |

The tag is dropped by a `@DROP` edit stage 4b compiles (`tools/uscript-defaults.py`), the inline enum's export
goes in the record's cascade, and the delegate's `Function` and `__<Name>__Delegate` holder go together;
`docs/COMPILE.md` carries the rules and the refusals (a body that still names a dropped export, another
declarator that still names the enum). Nothing boots.

## A standalone `enum` declaration drops and its `Enum` export goes with it (measured 2026-12-16)

`--drop PACKAGE/CLASS.enum:NAME` is now the removal half of an `enum` declaration's record-set edit: the
class text loses the `enum NAME { ... };` block, the class's `Enum` export (a member of the class chain)
leaves the table, and the chain relinks and renumbers like a `var` drop. A record that still names the export
keeps the declaration, refused by name. Measured through `tools/build.sh --target hybrid --emit`:
`IpDrv/MasterServerUplink.enum:EServerToMaster` gives export 430 cut, `IpDrv.u` 83,120 -> **82,932** bytes,
exports 534 -> **533**, text 4,301 -> **4,146** characters, 166 export fields and 93 payload fronts
renumbered with 0 body operands moved, 77 pairs exact / 0 differ, every stage PASS and manifest **17
identical + 1 expected edit**. Nothing boots: the edited package is the disc experiment's input. An `enum`
declaration was not added by `--add` then -- **updated the same day: `--add PACKAGE/CLASS.enum:NAME=FILE`
writes it (the section at the end)** -- and a middle removal from the name table compiles since the last section of `docs/COMPILE.md` (an appended tail name an `--edit` removal releases now pops).



## The other halves of the declaration drops: an `enum` and a `delegate` are written back (measured 2026-12-16)

`--add PACKAGE/CLASS.enum:NAME=FILE` inserts the `enum NAME { ... };` block into the class text, appends its
`Enum` export (`[0][0][Next][count][entry indices]`, entries existing names or appended) and links it at its
declaration position; `--add PACKAGE/CLASS.delegate:NAME=FILE` writes the `Function` (body `04 0b 47`,
`FunctionFlags` `0x120000`, parameter and return records) plus the `__<Name>__Delegate` `DelegateProperty`
referencing it, and places both in the class chain by declaration position (a delegate with a body is
refused by name). Both round-trip byte for byte with the drops: `IpDrv/MasterServerUplink.enum:EServerToMaster`,
`EMasterToServer`, `EHeartbeatType` (83,120 -> ... -> 83,120), `Engine/StreamPlaylist.delegate:OnPlaylistChanged`
(3,090,635 -> 3,090,518 -> 3,090,635), `GUI/GUIComponent.delegate:OnClick` (658,290 -> 658,107 -> 658,290) and
`OnDeActivate` (658,290 -> 658,132 -> 658,290), each drop->add and add->drop identical. Through
`tools/build.sh --target hybrid --emit --add` (every stage PASS, manifest **17 identical + 1 expected edit**,
nothing boots): `IpDrv/MasterServerUplink.enum:EProbe` gives `IpDrv.u` 83,120 -> **83,211** bytes, exports 534
-> **535**, names 445 -> **448**; `GUI/GUIComponent.delegate:OnProbe` gives `GUI.u` 658,290 -> **658,498**
bytes, exports 3,682 -> 3,686. The round trips also repaired two shared-helper defects in the drops: the
relink read each removed record's `Next` after the cascade had already been popped (`chain_successors` now
reads it before), and `renumber_after_removal`/`relocate_records` left `Enum`/`Const`/`PointerProperty` fronts
in the pre-cut numbering (they now take the three-value property front). `IpDrv/TcpLink.var:SendFIFO`'s drop
is back to 83,029 bytes and its round trip is byte-identical again.


## An inline enum `var`, a body-bearing `delegate` and a replicated `var` are added back (measured 2026-12-16)

`tools/uscript-package.py --add PACKAGE/CLASS.var:NAME=FILE` now accepts an inline `enum` declaration on the
`var` line (`var() enum E { ... } X;`): the add creates the class's `Enum` export (payload
`[0][0][Next][count][entry indices]`, linked into the member chain at its declaration position) before the
`ByteProperty` record that references it. `--add PACKAGE/CLASS.delegate:NAME=FILE` now accepts a body-bearing
`delegate`: `FunctionFlags` `0x120002` (Defined), the body is the emitter's bytes for the same key a `Function`
uses, and the pair names the body's first non-whitespace token. A drop relink now records which removed member
(`kind:name`) each predecessor linked to, and the round trip's add puts back the exact `replication { }` /
`persistent` name slices a `var` drop cut, so an inline-enum replicated `var` recovers its exact chain slots
and text.

Measured through `--roundtrip` (whole-file sha256 equal in both directions, drop->add and add->drop; nothing
boots):

| round trip | shipped -> dropped -> added | both directions |
|---|---|---|
| `Engine/Actor.var:LightType` (inline enum + replicated) | 3,090,635 -> 3,090,320 -> 3,090,635 | identical |
| `Engine/LevelInfo.var:LevelAction` (inline enum) | 3,090,635 -> 3,090,426 -> 3,090,635 | identical |
| `Engine/PlayerController.delegate:DialogStreamFinishDelegate` (body-bearing, empty body) | 3,090,635 -> 3,090,458 -> 3,090,635 | identical |
| `GUI/GUIComponent.delegate:OnKeyType` (body `return false;`) | 658,290 -> 658,015 -> 658,290 | identical |
| `GUI/GUIComponent.delegate:GetHoverControl` (body `return self;`) | 658,290 -> 658,113 -> 658,290 | identical |

Measured through `tools/build.sh --target hybrid --emit --add Engine/LevelInfo.var:LevelProbe=decl_inline_enum.uc`
(every stage PASS, manifest 17 identical + 1 expected edit, nothing boots): `Engine.u` 3,090,635 ->
**3,090,814** bytes (sha `9a54334485024c7d...`), 3,842 functions, 3,398 emitted, 444 relays, 3,811 pairs exact,
3 payloads resized, 367 texts written / 1 changed, 31 pairs shifted by the declaration added at the class
body's end. **What it does not prove.** Nothing boots (the disc experiment belongs to the runtime stream); an
inline `struct` `var` is added back in the section at the end; a body the emitter's output does not carry
(refused by name) and a middle name-table removal compiles since the last section of `docs/COMPILE.md` (an appended tail name an `--edit` removal releases now pops); a `var` added back with a default value and a
struct's member set compile since the end of this page.


## A named reference type and an `array<>` element type change compile (measured 2026-12-16)

The change loop now compiles a **named reference type change** (an object, class, struct or enum type name,
including `class<X>` and dotted names) and an **`array<X>` element type change** on a class `var` and on a
struct member (`tools/uscript-vars.py`'s `ref_type_edit` / `array_type_edit`; `tools/uscript-package.py`'s
`rewrite_ref_type` / `array_inner_rewrite`, which validate the shipped record's kind, type word and reference
list against the old type before moving the class, word and references to the new type and, for an array,
the `Inner` record's class/word/references). **Updated later 2026-12-16:** every scalar type change
(primitive, named, pointer) and a scalar <-> `array<>` change compile too (the section at the end of this
page); **updated 2026-12-17:** a delegate-type change compiles too (the section at the end).

| edit | result |
|---|---|
| `UWindow/UWindowRootWindow`: `FocusedWindow` `UWindowWindow` -> `UWindowDialogControl` | every stage PASS, `UWindow.u` 652,275 -> **652,282**, 731 functions / 731 emitted, 698 pairs exact / 0 differ, ref 1 -> **38**, manifest **17 identical + 1 expected edit** |
| `IpDrv/TcpLink`: `AcceptClass` `class<TcpLink>` -> `class<UdpLink>` | every stage PASS, `IpDrv.u` 83,120 -> **83,119**, 111 / 83 / 28, 96 pairs exact / 0 differ, refs `[-14, 114]` -> `[-14, 16]`, **17 identical + 1 expected edit** |
| `IpDrv/TcpLink`: `RemoteAddr` `IpAddr` -> `tMasterServerEntry` | every stage PASS, `IpDrv.u` 83,120 -> **83,133**, 111 / 83 / 28, 96 pairs exact / 0 differ, record 14 -> **15** bytes, ref 1 -> **173**, **17 identical + 1 expected edit** |
| `IpDrv/MasterServerClient`: struct member `QueryData.QueryType` `EQueryType` -> `ELinkMode` | every stage PASS, `IpDrv.u` 83,120 -> **83,119**, 111 / 83 / 28, 103 pairs exact / 0 differ, enum ref 259 -> **245**, **17 identical + 1 expected edit** |
| `IpDrv/TcpLink`: `SendFIFO` `Array<byte>` -> `Array<int>` | every stage PASS, `IpDrv.u` 83,120 -> **83,118**, 111 / 83 / 28, 96 pairs exact / 0 differ, Inner kind `ByteProperty` -> `IntProperty`, **17 identical + 1 expected edit** |

Nothing boots (the edited packages are the disc experiment's input); the written packages re-read with the new
type references and record classes, and the gate's fixtures drive the admissions and the remaining refusals.


## An inline `struct` `var` adds back, and a `StructProperty` word follows its closure (measured 2026-12-16)

`--add PACKAGE/CLASS.var:NAME=FILE` writes an inline `struct` declaration's `Struct` export, its member
records and the `var` record that references it, and `--roundtrip` closes byte for byte on both inline
`struct` `var`s the corpus ships: `IpDrv/ClientBeaconReceiver.var:Beacons` 83,120 -> 82,845 -> 83,120 and
`Engine/TestInfo.var:ST` 3,090,635 -> 3,090,353 -> 3,090,635 (drop->add and add->drop identical). A probe add
through `tools/build.sh --target hybrid --emit` (every stage PASS, manifest **17 identical + 1 expected
edit**) gives `UWindow.u` 652,275 -> **652,506** bytes. The `StructProperty` type word is measured over
**1,006 of 1,006** class-level records (`inventory/struct_type_words.csv`, `make struct-type-words`,
`--check` in `make ci`): `0x400000` iff the struct's closure declares a `string` or an `array<...>`. The
writer consults the same rule for a struct-typed `var`/member, a struct type change and an `array<X>`
element; `--add IpDrv/MasterServerClient.var:QueryProbe=decl_arrayquery.uc` (`var(Query) array<QueryData>
QueryProbe;`) passes every stage, `IpDrv.u` 83,120 -> **83,239**, exports 534 -> **536**, the `Inner`
`StructProperty` carrying flags **0x400000**. Nothing boots; a struct's member set and a `var` added back with
a default value compile since the end of this page; a middle name-table removal compiles since the last section of `docs/COMPILE.md` (an appended tail name an `--edit` removal releases now pops).


## Every scalar type change compiles, and a scalar <-> `array<>` writes or drops its `Inner` (measured 2026-12-16)

`tools/uscript-vars.py`'s `simple_type_text` / `type_edit` / `scalar_array_edit` and
`tools/uscript-package.py`'s `rewrite_record_type` now cover every scalar type change (primitive, named,
`pointer`, any mix), an `array<X>` element type change and a scalar <-> `array<X>` change on a class `var`
and a struct member; a scalar -> array appends the element's `Inner` record, an array -> scalar validates and
cuts it through the middle-drop renumber, and `type_flags` rewrites the `PropertyFlags` word from the
declaration's own bits. A delegate declaration type change compiles since the section at the end of this page (its `DelegateProperty` reference resolves through the owning class chain).

Measured through `tools/build.sh --target hybrid --emit --edit` (every stage PASS, manifest **17 identical +
1 expected edit**, nothing boots):

| edit | result |
|---|---|
| `IpDrv/ServerQueryClient`: `bLANQuery` bool -> `array<bool>` | `IpDrv.u` 83,120 -> **83,157**, exports 534 -> **535**, record 474 `ArrayProperty` flags `0x400000` refs `[535]`, new `Inner` 535 `BoolProperty` flags `0x0`, 111 / 83 / 28, pairs exact / 0 differ |
| `IpDrv/TcpLink`: `SendFIFO` `array<byte>` -> `byte` | `IpDrv.u` 83,120 -> **83,083**, exports 534 -> **533**, record 321 `ByteProperty` flags `0x2` refs `[0]`, `Inner` cut, 111 / 83 / 28, pairs exact / 0 differ |
| `IpDrv/MasterServerLink`: `LinkPtr` `pointer` -> `int` | `IpDrv.u` 83,120 -> **83,116**, record 416 `IntProperty` flags `0x1002` (was `PointerProperty` flags `0x3002`) |
| `IpDrv/MasterServerUplink`: `MatchID` `int` -> `TcpLink` | `IpDrv.u` 83,120 -> **83,126**, record 445 `ObjectProperty` flags `0x2` refs `[114]` |
| `IpDrv/MasterServerClient` struct `QueryData`: `Key` `string` -> `array<string>` | `IpDrv.u` 83,120 -> **83,157**, exports 534 -> **535**, record 499 `ArrayProperty` flags `0x480001` refs `[535]`, new `Inner` 535 `StrProperty` flags `0x400000` |
| `IpDrv/MasterServerClient` struct `QueryData`: `Value` `string` -> `EQueryType` | `IpDrv.u` 83,120 -> **83,126**, record 500 `ByteProperty` flags `0x80001` refs `[259]` |
| `Editor/BrushBuilder`: `VertexIndices` `array<int>` -> `int` | `Editor.u` 457,514 -> **457,477**, exports 384 -> **383**, `Inner` 308 cut and the array record becomes export 308 `IntProperty` flags `0x80000` |
| `UWindow/UWindowBase` struct `HTMLStyle`: `bCenter` bool -> `Texture` | `UWindow.u` 652,275 -> **652,279**, record 552 `ObjectProperty` flags `0x80000` refs `[-15]` (`Texture` import) |

`tools/uscript-package.py --check` drives the new rules and `tools/uscript-structs.py --check` the member
shapes; nothing boots (the edited packages are the disc experiment's input); a delegate-type change compiles
since 2026-12-17, and a struct's member set compiles since the end of this page.




## An added `var` with a default edit writes its tag (measured 2026-12-16)

`--add PACKAGE/CLASS.var:NAME` plus `--default-edit PACKAGE/CLASS.NAME=VALUE` (one `ProbeVal=7` on
`UWindow/UWindowDialogControl`) now passes every stage: `UWindow.u` 652,275 -> **652,337** bytes, manifest **17
identical + 1 expected edit**, 1 class stream written and 0 refused (`docs/COMPILE.md`). The defaults compiler
types the new property from the merged tree's `var` declaration (`tree_var_meta`), gives its name a pending
index -- `len(names) + 0 = 1388` here -- and writes `pending.csv`; the writer checks the name its own add
appended sits at that index (`pending_problem`). Read back: the tag is `ProbeVal` `Int` size 4 naming 1388,
`names[1388] == "ProbeVal"`, record 3446 `IntProperty` outer the class, name index 1388. Before the change the
same run failed at `defaults-streams` with `refused undeclared`. Nothing boots; a non-scalar default was not
built.

## A struct member is added or removed by an `--edit` (measured 2026-12-16)

A named or inline `struct` declaration's member set now compiles through `tools/build.sh --target hybrid
--emit --edit` (every stage PASS, manifest **17 identical + 1 expected edit**, nothing boots):

| edit | `IpDrv.u` |
|---|---|
| `MasterServerClient` `struct QueryData`: add `var() int ProbeField;` | 83,120 -> **83,190**, exports 534 -> 535, new export 535 `IntProperty` 12 bytes, `QueryType` record 14 -> 15 bytes (`Next` -> 535), chain `Key -> Value -> QueryType -> ProbeField -> 0` |
| `MasterServerClient` `QueryData`: add `var(ProbeCat) array<int> ProbeArr;` | 83,120 -> **83,247**, exports 534 -> 536, `ArrayProperty` flags `0x480001` -> `Inner` 536 `IntProperty` 12 bytes, names 445 -> 447 |
| `MasterServerClient` `QueryData`: remove `var() string Value;` | 83,120 -> **83,069**, exports 534 -> 533, record 500 cut, `QueryType` 501 -> 500, 77 pairs exact / 0 differ |
| `ClientBeaconReceiver` inline `struct BeaconInfo`: add `var int ProbeTag;` | 83,120 -> **83,184**, exports 534 -> 535 |

The gate refuses an added or removed member that declares an inline `enum`/`struct` and an added member with
an unfitted modifier word (`tools/uscript-structs.py --check`, `tools/uscript-package.py --check`).

## Two signature-record cuts in one package compile (measured 2026-12-16)

`FishBase.AnimEnd(int Channel)` -> `AnimEnd()` and `HerdAnimal.NotifyPhysicsVolumeChange(PhysicsVolume
NewVolume)` -> `NotifyPhysicsVolumeChange()` in one `tools/build.sh --target hybrid --emit --edit` run (two
`--edit` flags on `AmbientCreatures`, every stage PASS, manifest **17 identical + 1 expected edit**, 97 bodies
emitted, nothing boots): `AmbientCreatures.u` 73,342 -> **73,249** bytes, 3 payloads resized, 68 pairs exact /
0 differ, 7 state pairs exact. Before the change the same run failed at `repack` with `FishBase.animend:
another class in this package already removes a signature record; one removal cut per package is compiled
here`.


## Pending added names and non-scalar defaults compile (measured 2026-12-16)

Two classes in one package each adding a `var` with a default got the same pending name index under the old
per-class reset of `View.pending`: `UWindowDialogControl.ProbeText` and `UWindowBase.ProbeTwo` both named
1388, and `repack` failed `the compiled defaults stream names the added property 'ProbeTwo' at name index
1388, the written table carries 'ProbeText' there`. `View.begin_class()` keeps the counter across the package
and `append_pending_names()` appends the `pending.csv` rows at their indices before other edits; the same run
now gives `ProbeText,1388` and `ProbeTwo,1389`, `UWindow.u` 652,275 -> **652,422** bytes, every stage PASS.
Non-scalar defaults for an added `var` also build: `string` 652,275 -> **652,362**; `bool` + `float` -> **652,419**;
`Vector` + existing `name` + object `None` + `class'UWindowWindow'` -> **652,590**; `Range` (tagged struct)
3,031,678 -> **3,031,766** and enum `EScriptFollow` -> **3,031,760** on `StargateGame/GravCrane`. Still refused
by name: a struct type name the package never spells. **Updated 2026-12-17:** a new `name` value and an array
element line for a new array property compile (the two sections at the end of this page). Nothing boots.

## A struct member removal beside a signature cut in one package (measured 2026-12-16)

`IpDrv` in one run: `MasterServerClient.QueryData.Value` removed and `BufferedTCPLink.GotMatch(int MatchData)`
cut to `GotMatch()` (two call sites in `DoBufferQueueIO` updated) passes every stage, manifest **17 identical +
1 expected edit**: `IpDrv.u` 83,120 -> **82,998** bytes, 2 records cut, 83 bodies emitted, 4 payloads resized,
65 pairs exact / 18 shifted. The combination exposed that a body edit's reference operand count legitimately
changes; `st["body_edited_funcs"]` now lets `verify_ref_identity` skip emitted bodies that differ from the
shipped ones while unchanged bodies keep every operand checked. Nothing boots.

## A new `name` default and an array element line compile for an added `var` (measured 2026-12-17)

Two defaults-editor boundaries closed. `tools/uscript-defaults.py` adds the explicit edit's identifier-shaped
value to `view.pending_ok` when the name table lacks it, so a `name` default takes the next pending index beside
the added property's name (`pending.csv` rows `ProbeNewName,1388` and `ProbeFreshName,1389`); measured with
`--add UWindow/UWindowDialogControl.var:ProbeNewName --default-edit ...ProbeNewName=ProbeFreshName`: every stage
PASS, manifest 17 identical + 1 expected edit, `UWindow.u` 652,275 -> **652,371**, stream 9 -> 14 bytes, read
back name 1388/1389 and a `Name` tag value index 1389. `apply_edit` inserts `PROPERTY(0)=VALUE` at declaration
rank when the block spells no line for the property (still refusing a missing index on a property the block
spells); measured with `--add IpDrv/MasterServerUplink.var:ProbeArr --default-edit ...ProbeArr(0)=3`: every stage
PASS, `IpDrv.u` 83,120 -> **83,229**, exports 534 -> 536, array tag count 1 element 3, stream 211 -> 220 bytes.
Nothing boots.

## A struct member's inline `enum` is exported with the member (measured 2026-12-17)

A member with an inline `enum` writes or cuts its `Enum` export with the member: the export's outer is the
`Struct` export and it sits in the struct's `Children` chain, the member's `ByteProperty` references it, and a
removal takes it into the same cut cascade (`tools/uscript-package.py`'s `apply_struct_edits`;
`tools/uscript-structs.py` admits the inline-enum add/remove and still refuses an inline-`struct` member).
Measured through `tools/build.sh --target hybrid --emit --edit`: adding `var() enum EProbeMode { PM_A, PM_B }
ProbeMode;` to `IpDrv/MasterServerClient`'s `QueryData` gives `IpDrv.u` 83,120 -> **83,281**, exports 534 -> 536,
names 445 -> 449, chain `Key -> Value -> QueryType -> EProbeMode -> ProbeMode -> 0`, enum payload
`00 00 58 08 02 7d 06 7e 06`; removing `Scale`'s `SheerAxis` member (with its inline `ESheerAxis`) from
`Core/Object` gives `Core.u` 79,165 -> **78,957**, exports 906 -> 904, chain `Scale -> SheerRate -> 0`, 16 pairs
shifted, 4 payloads resized. Every stage PASS, manifest 17 identical + 1 expected edit, nothing boots.

## A standalone `struct` declaration drops and adds with its member records (measured 2026-12-17)

A `struct` declaration is a `Struct` export in the class member chain whose members are property records of
its own; `--drop PACKAGE/CLASS.struct:NAME` removes the declaration, its export and its outer descendants
(member records, `array` `Inner`, inline enums) through the renumber, and `--add PACKAGE/CLASS.struct:NAME=FILE`
writes the same records from the declaration text. Measured through `tools/build.sh --target hybrid --emit`
(every stage PASS, manifest **17 identical + 1 expected edit**, nothing boots): `--drop Core/Object.struct:ObjectArray`
gives `Core.u` 79,165 -> **79,009** bytes, exports 906 -> 903, cascade 2 records (`ArrayProperty` + `Inner`
both named `objects`), 16 pairs shifted; `--add Core/Object.struct:ProbeStruct=FILE` (`int A; float B;`) gives
79,165 -> **79,342** bytes, exports 906 -> 909, names 472 -> 473, chain `ProbeStruct` with children `A -> B`.
`--roundtrip` closes byte for byte on `Core/Object.struct:BoundingVolume` (extends `Box`) 79,165 -> 79,029 ->
79,165 and `Core/Object.struct:ObjectArray` 79,165 -> 79,009 -> 79,165; `InterpCurve` is refused (three
`StructProperty` records name it). A `struct` declared inline on a `var` is still that `var`'s drop, and the
gate only admits the set change when a `struct:NAME` spec names it. Nothing boots.


## A cut composes with `--drop`/`--add`, and a missing record-class or struct import is written (measured 2026-12-17)

`tools/uscript-package.py`'s `note_drop_cascade` maps a drop's cascade into shipped numbering through
`book["cur_to_shipped"]` (so `verify_identity` and the signature-cut map agree whichever runs first), the drop
loop rebuilds `kinds`/`names` per spec, and `book["allow_cut"]` is gone: `IpDrv` `--edit BufferedTCPLink`
(`GotMatch(int MatchData)` -> `GotMatch()`, two call sites) with `--drop TcpLink.var:SendFIFO` gives 83,120 ->
**82,957** (exports 534 -> 531, 65 pairs exact / 0 differ); the same edit with `--add UdpGamespyQuery.var:ProbeCut`
gives **83,111**; two drops (`SendFIFO`, `MasterServerUplink.enum:EServerToMaster`) give **82,841** (534 -> 531, 71
pairs exact). `ensure_import`/`record_class` append an import row at the table's end: `UWindow` `--add ...var:ProbeArrWin`
(`var() array<int> ProbeArrWin;`) gives 652,275 -> **652,412** (imports 97 -> 98 `ArrayProperty` Class Core outer
-1, names 1,388 -> 1,390, exports 3,446 -> 3,448); `--add ...var:ProbeRange` (`var() Range ProbeRange;`) with
`--default-edit ...ProbeRange=(Min=1.0,Max=2.0)` gives **652,389** (import -98 `Range` Struct Core outer -9 the
`Object` import, names -> 1,390, exports -> 3,447, the class's struct defaults block compiled). Every run: every
stage PASS, manifest 17 identical + 1 expected edit, nothing boots.


## A changed replication condition compiles into the class `Script` (measured 2026-12-17)

`inventory/class_script_emit.csv` is the emitter's third code region: **63 classes carry a conditional
`replication { }` entry (156 conditions); 62 compile byte-identically to the shipped class `Script` (declared
size equal too), the one unlocated is `Engine.Powerups`**. **Updated 2026-12-17:** all 63 compile identically (`Engine.Powerups` located by the chain fallback, section at the end of this page). `tools/uscript-package.py` splices a changed
condition expression into the Class payload and moves the `RepOffset`/`0x20` condition offsets
(`StargateGame/GameObject` `==` -> `!=`, `StargateGame.u` 3,031,678 -> 3,031,678; `Engine/Actor` a longer
condition, `Engine.u` 3,090,635 -> 3,090,657, declared size 1,652 -> 1,663, 49 property fields and one
`RepOffset` shifted by +11; every stage PASS, manifest 17 identical + 1 expected edit). Nothing boots.


## A struct member's inline `struct` compiles with the member (measured 2026-12-17)

`tools/uscript-package.py` builds an added member's inline `struct` as a `Struct` export (outer = the enclosing
`Struct` export, in its `Children` chain) with its own member records and a `StructProperty` reference from the
member, and cuts it with the member on removal; `tools/uscript-structs.py` admits the shape. Measured:
`IpDrv/MasterServerClient` struct `QueryData` gains `ProbeField` -> `IpDrv.u` 83,120 -> **83,370** (exports
534 -> 538, chain `QueryType -> ProbeInner -> ProbeField`), and its removal from the written package returns
the exports to 534 and the chain to `QueryType -> 0` (83,162, the appended names left). Every stage PASS,
manifest 17 identical + 1 expected edit; nothing boots.


## A replication condition entry is added or removed into the class `Script` (measured 2026-12-17)

`tools/uscript-replication.py`'s `align_conditions` pairs the old and new conditional entries by their name
lists and `tools/uscript-package.py` writes the class `Script` from the emitter's compiled stream at a
changed count of entries, moving every surviving `RepOffset` and `0x20` condition field to its compiled start;
`apply_replication_edits` inserts, moves or drops the two-byte field with the `0x20` bit. Measured through
`tools/build.sh --target hybrid --emit --edit` (every stage PASS, manifest 17 identical + 1 expected edit,
nothing boots): `Engine/Weapon` with a new first entry `reliable if( bNetOwner ) FireSoundCount;` gives
`Engine.u` 3,090,635 -> **3,090,689** (stored `Script` 49 -> 53 bytes, `FireSoundCount` flags 0x0 -> 0x20,
field 0, the three old fields 0 -> 6); removing the first entry gives **3,090,497** (stored `Script` 49 -> 21,
three records lose `0x20` and two bytes each); adding `FireSoundCount` to the existing first entry with no
condition change gives **3,090,653** (`Script` unchanged, field 0 inserted); removing `StargateGame/GravCrane`'s
second entry gives `StargateGame.u` 3,031,678 -> **3,031,515** (stored `Script` 41 -> 21, the four
`ServerGravMove*` functions lose the Net pair and `RepOffset` 24, payload 138 -> 136).


## A struct member's inline struct member that is an `array<>` exports its `Inner` record (measured 2026-12-17)

`IpDrv/MasterServerClient` struct `QueryData` gains
`var() struct ProbeInner { var int A; var array<int> B; } ProbeField;` -> `IpDrv.u` 83,120 -> **83,402**,
exports 534 -> 538; export 537 `B` (`ArrayProperty`, flags 0x480000) references 538 `B` (`IntProperty`, outer
537). Every stage PASS, manifest 17 identical + 1 expected edit, nothing boots.


## A delegate-typed property resolves its delegate Function, and a delegate type change compiles (measured 2026-12-17)

A `DelegateProperty` record's type reference names the delegate's `Function` export, measured on the **80 of
80** shipped records (flags `0x400000`, `ArrayDim` 1; 75 unique by name, 5 separated by the owning class's
`Super` chain). `delegate_function_ref`/`kind_ref_list`/`element_spec`/`type_word` implement the rule and
`delegate_type_edit` admits `delegate<X>` -> `delegate<Y>` (and an `array<delegate<X>>` element change).
Measured: `--add Engine/StreamPlaylist.var:ProbeDelegate` (`var delegate<OnPlaylistChanged> ProbeDelegate;`)
gives `Engine.u` 3,090,635 -> **3,090,737**, export 17,981 `DelegateProperty` flags 0x400000 reference 6067
`Function OnPlaylistChanged`; every stage PASS, manifest 17 identical + 1 expected edit. Nothing boots; no
shipped text spells a `var delegate<X>` (`docs/COMPILE.md`).


## A class declaration modifier word writes the ClassFlags dword beside the Script (measured 2026-12-17)

Over **2,204** located class records the 42-byte tail's sixteen-zero witness reads on 2,204 of 2,204 and the
`ClassFlags` dword at `tail_end - 20` equals `store_flags` on 62 of 62. `abstract` 0x1 (105 vs 0), `noexport`
0x100 (35 vs 0), `perobjectconfig` 0x400 (2 vs 0) and `exportstructs` 0x4000 (7 vs 0) follow the class's own
declaration two-sided; inheritable/unmodelled words stay refused. Measured: `--edit Engine/LevelInfo`
(`noexport` added) gives `Engine.u` 3,090,635 -> **3,090,644**, `ClassFlags` 0x4000836 -> **0x4000936**, class
payload unchanged 868 bytes; every stage PASS, manifest 17 identical + 1 expected edit. Nothing boots
(`docs/COMPILE.md`).


## An inline-struct member that is itself a nested inline struct or a delegate compiles (measured 2026-12-17)

`_inline_struct_specs` recurses and `--edit IpDrv/MasterServerClient` (`QueryData` gains
`ProbeInner { var int A; var() struct ProbeDeep { var int C; } Deep; var delegate<OnQueryFinished> Cb; }` as
`ProbeField`) gives `IpDrv.u` 83,120 -> **83,584**, exports 534 -> **541**; 535 `ProbeInner` Struct ->
`Children` 536 `A` -> 537 `ProbeDeep` Struct (`Children` 538 `C`) -> `Next` 539 `Deep` -> 540 `Cb`
`DelegateProperty` reference 272 `Function OnQueryFinished`; 541 `ProbeField` reference 535. Every stage PASS,
manifest 17 identical + 1 expected edit. Nothing boots (`docs/COMPILE.md`).


## A class declaration's inherited modifier words write their ClassFlags bits (measured 2026-12-17)

`tools/uscript-classflags.py` (`make class-flags`, `inventory/class_decl_words.csv` + `inventory/class_flags_rule.csv`,
`--check` in `make ci`) measures the class declaration modifier rule: own bits (`abstract`, `noexport`,
`nativereplication`, `exportstructs`, `cacheexempt`, `hidedropdown`) and inherited bits (the nearest declaration in
the class chain wins, a negating word clears: `native`, `transient`, `placeable`/`notplaceable`,
`editinlinenew`/`noteditinlinenew`, `collapsecategories`/`dontcollapsecategories`,
`allowsavegame`/`dontsavegame`, `forcecleanup`, `perobjectconfig`, `dontcollapsecategories`). The union mask is
0xCC07F5B and `ClassFlags & 0xCC07F5B` equals the rule on **2,204 of 2,204** located class records. The
sixteen-zero witness places the dword on the **115 of 2,319** classes `class_record_chain.csv` does not locate
(115 of 115 unique). **Updated 2026-12-17:** the chain now places all 2,319 classes, so the rule reads 2,319 of 2,319 and the witness is the control on every row (section at the end of this page). Three builds wrote it: `Engine/LevelInfo` +`transient` 0x4000836 -> 0x400083E (`Engine.u`
3,090,635 -> 3,090,645), `Engine/TexModifier` -`noteditinlinenew` 0x2012 -> 0x3012 (3,090,635 -> 3,090,616), and
the unlocated `Engine/CacheManager` +`editinlinenew` 0x11A -> 0x111A (3,090,635 -> **3,090,649**); every stage
PASS, manifest 17 identical + 1 expected edit, nothing boots (`docs/COMPILE.md`).


## A nested inline struct member declared on one line compiles (measured 2026-12-17)

`uscript-vars.parse_class_vars` now matches a depth-0 `var` on any line, not only at a line's start, so a
nested inline `struct` member written on one line reads; the class-var census still reproduces 11,416 of 11,416
rows byte for byte. Measured through `tools/build.sh --target hybrid --emit --edit IpDrv/MasterServerClient`:
`IpDrv.u` 83,120 -> **83,483**, exports 534 -> 540, names 445 -> 450; every stage PASS, manifest 17 identical + 1
expected edit, nothing boots (`docs/COMPILE.md`).


## The class record's closing group compiles `ConfigName` and the categories list (measured 2026-12-17)

`UClass::Serialize` closes a class record with a names array, a reference, the class's `ConfigName` and a
second names array. That group parses on **984** of the 2,139 rows `inventory/class_tail_run.csv` places
(`verdict` `names-ref-name-list`, `last_unit + 8` .. `block_start`); the new census
(`tools/uscript-classgroup.py --census`, `make class-group`, artifact `inventory/class_group_rule.csv`,
`--check` in `make ci`) scores three fields against the class's own declaration on those rows:

| field | rule | agreement |
|---|---|---|
| `ConfigName` | the declared `config(NAME)`, case-insensitive | **164 of 164** (those declaring it; 0 disagree) |
| categories list | `class_categories`: root-first ancestors, an own `showcategories(...)` removes, an own `hidecategories(...)` appends (duplicates kept) | **984 of 984** |
| `Within` | the declared `within X` (the `Object` import/export otherwise) | **984 of 984** (none declares `within`) |

The writer (`tools/uscript-package.py`'s `apply_class_group_edits`, `parse_class_group`,
`class_group_bytes`, `class_group_name_index`, `class_group_tables`) rewrites the group in place after
checking the shipped bytes against the old declaration: `config(User)` -> `config(System)` on
`Engine/Player` gives `Engine.u` 3,090,635 -> **3,090,636** (the group 87..94 -> 87..93, `ConfigName` `User`
-> `System`), `config(User)` -> `config(ProbeCfg)` gives **3,090,654** (names 10,406 -> 10,407, `probecfg`
appended), `Engine/Sound` `hidecategories(Object)` -> `hidecategories(Object,Lighting)` gives **3,090,645**
(list `Object` -> `Object,Lighting`), and `Engine/FinalBlend` `showcategories(Material)` ->
`showcategories(Object)` gives **3,090,634** (list `Object` -> `Material`), every stage PASS, manifest 17
identical + 1 expected edit, `ClassFlags` unchanged, nothing boots. A class with no located group is refused
by name (`Engine/GameInfo` `config(Tweak_MP_GameModes)` -> `config(User)`: stage 6 FAIL naming the class).

**What it does not prove.** Nothing boots; the classes the group does not parse (1,335 of 2,319) keep the
refusal, a `config(...)` word added or removed had no record rule, and `dependsOn`/`instanced`/`safereplace`
and `extends`/`within` changes are refused at this point (all compile in the updates below). **Updated later (2026-12-17):** the declaration rule locates the
group on 1,657 of 2,319 and `class_group_rule.csv` gains `deps_ok` (ancestor package chain, 1,657 of 1,657)
and `within_inherited`; `config(...)` add/remove, `safereplace`/`instanced`, a `within X` change and
`dependsOn(...)` compile (the sections at the end of this page); 662 classes keep the refusal at this point,
and an `extends` change and the inherited-word cascade are refused then (both written below). **Updated again (2026-12-17):** the other 662
locate too (324 `defaults-start` + 338 `payload-terminator`), so all 2,319 classes compile these edits; the
cascade is written as well (sections below); `extends` compiles in the last section.

## A raw latin-1 `--edit` file reads (measured 2026-12-17)

`tree_texts` falls back to latin-1 when a tree file is not UTF-8, so an edit file saved from the classes' own
latin-1 convention compiles: `Engine/CacheManager` from a raw latin-1 file (one byte 0xA9) with
`editinlinenew` added gives `Engine.u` 3,090,635 -> **3,090,650**, `ClassFlags` 0x11A -> 0x111A at the
unchanged 95-byte class payload, every stage PASS, nothing boots.


## A class declaration's `safereplace` and `instanced` words write their inherited `ClassFlags` bits (measured 2026-12-17)

Two class modifier words are inherited bits, measured over the 2,204 located class records
(`inventory/class_flags_rule.csv`) (**updated 2026-12-17:** all 2,319, section at the end of this page): `safereplace` 0x40 (its one declaring class, `Engine.Texture`, and all
**12** classes of its subtree -- 4 `Engine`, 7 `Fire` -- carry it), and `instanced` 0x200000 (`GUI.GUI` and
all **236** classes of its subtree -- 139 `GUI`, 97 `StargateMenus`). `dontcollapsecategories` is modelled only
as `collapsecategories`'s negation (clears 0x2000): `Engine.Texture` declares both it and `safereplace`, so a
0x40 attribution is ambiguous by measurement. The mask is **0xCE07F5B**; the rule agrees on **2,204 of 2,204**
located records (0 bad), and the census reproduces its two artifacts byte for byte (**updated 2026-12-17:** 2,319 of 2,319, last section).

Measured through `tools/build.sh --target hybrid --emit --edit` (every stage PASS, manifest 17 identical + 1
expected edit, nothing boots): `Engine/Texture` -`safereplace` gives `Engine.u` 3,090,635 -> **3,090,621**
(`ClassFlags` 0x152 -> 0x112, text 2,871 -> 2,857), and `Engine/Material` +`dontcollapsecategories` gives
**3,090,660** (`ClassFlags` 0x2112 unchanged -- the positive word is read first; text 2,240 -> 2,265, 4 pairs
moved by exactly the text's length). The Texture build moved only the edited class's dword; its 11 descendants
kept 0x40, so the writer now refuses that edit by name (the section below).

## The closing group locates on 1,657 classes and a `config(...)` word is added or removed (measured 2026-12-17)

The declaration rule (`tools/uscript-classgroup.py --census`) locates the class record's closing group on **673
more** classes (984 tail-run + 673 = **1,657** of 2,319), each span ending exactly on `block_start` with the
class's own dependency packages, `ConfigName` and categories list; 0 ambiguous. The record's `ConfigName`
follows `class_config_expected` (nearest `config(NAME)` in the chain, else `System`) on **1,657 of 1,657**, and
the categories list follows `class_categories` on **1,657 of 1,657**; 348 classes declare a `config(NAME)` word
(348 of 348 agree case-insensitively). The writer now adds or removes a `config(...)` word (moving the record's
name to the new expectation) and reads spans from the artifact's 1,657 rows.

Measured through `tools/build.sh --target hybrid --emit --edit` (every stage PASS, manifest 17 identical + 1
expected edit, nothing boots): `Engine/Player` removing `config(User)` gives `Engine.u` 3,090,635 ->
**3,090,619** (`ConfigName` `User` -> `System`, class payload 109 -> 108, text 1,630 -> 1,615);
`Engine/PlayerInput` (a declaration-rule row) `config(User)` -> `config(System)` gives **3,090,636** (payload
258 -> 257, text 12,038 -> 12,040); `Engine/LevelInfo` (a declaration-rule row declaring none) adding
`config(ProbeCfg)` gives **3,090,670** (`probecfg` appended, names 10,406 -> 10,407, class payload 868 -> 870,
text 20,385 -> 20,404, 31 pairs moved by exactly the text's length). 662 classes stayed without a located group
and refused these edits by name (**updated 2026-12-17:** all 2,319 locate, see the last section).

## An inherited modifier word's change is refused while it would move a descendant's `ClassFlags` (measured 2026-12-17)

An inherited word's change moves every descendant that does not spell the word itself, and the descendants can
be in another package (`Engine.Texture` 11: 4 `Engine`, 7 `Fire`; `Engine.TexModifier` 1: `TexMatrix`;
`GUI.GUI` 235: 138 `GUI`, 97 `StargateMenus`). The writer rewrites only the edited class and the change loop compiles
only the package the edit names, so `changed_flag_descendants` enumerates the descendants whose expectation
moves and `apply_class_flag_edits` refuses the edit by name (`Engine/Texture` -`safereplace`: 11 descendant
classes named, stage 6 FAIL). `--check` drives the helper on a synthetic chain: a descendant that spells the
word itself and an own-bit change do not move. Nothing boots; the cascade was not written in that pass
(**updated 2026-12-17:** the cascade is written -- `--flag-cascade-plan` adds the moved descendants'
packages to `--only` and `rebuild_package` rewrites their dwords; see the last section).


## The closing group's dependency array is the ancestor package chain (measured 2026-12-17)

`inventory/class_group_rule.csv` (1,657 rows) gains `deps_ok` and `within_inherited`:
`uscript-package.class_dependencies` reproduces the record's first names array -- the class's own package
then its `Super` chain's packages, deduplicated, in order -- on **1,657 of 1,657** rows. `within_inherited` is
the nearest ancestor's declared `within X` (empty when none), and the census read all 2,319 class texts for
`within` declarations: **7** declare one (3 located, 3 unlocated, 1 in `StargateGame`), and
`Engine.XBoxPlayerInput` carries the inherited `PlayerController`.

## A class declaration's `within X` change compiles into its group reference (measured 2026-12-17)

`apply_class_group_edits`/`resolve_class_ref`/`class_group_ref_name` check the shipped `Within` reference
against `within_expected`, resolve a new `within X` (or the inherited/`Object` default on removal) to this
package's `Class` export or a `Class` import, and append the package+class import rows when the package names
none. `Engine/LevelInfo` +`within Actor`: `Engine.u` 3,090,635 -> **3,090,648**, group ref **-3 (`Object`) ->
2 (`Actor`)**, payload 868 bytes unchanged, manifest **17 identical + 1 expected edit**, every stage PASS.
Removing `within PlayerController` from `Engine/PlayerInput` is refused at the emitter (bodies lose the
outer class's members: `no emitted body for PlayerInput.PlayerInput (class)` plus the `member that is not a
property` and `operator the image's table does not install` residue rows; stage 6 FAIL). Nothing boots.

## `dependsOn(...)` compiles, in or outside the chain, and an `extends` change compiles (measured 2026-12-17)

Five class texts spell `DependsOn` (6 tokens), all naming classes whose package the dependency chain already
carries. `Engine/Mutator` `DependsOn(GameInfo)` -> `DependsOn(CacheManager)` gives `Engine.u` 3,090,635 ->
**3,090,643** (text only, +8; 30 pairs moved by the text's length; no record field changed), every stage PASS,
manifest **17 identical + 1 expected edit**. `DependsOn(SGPlayerInput)` (package `stargategame` outside
`Engine`'s chain) appends `stargategame` to the dependency array since the last section. Nothing boots; an
`extends` change compiles there too.


## The closing group is located on all 2,319 classes (measured 2026-12-17)

The other 662 classes locate by two stops the declaration rule already scores: **`defaults-start`** (324 --
the block start `inventory/class_defaults_per_class.csv` publishes, where `class_record_bound.csv`'s stop
fell 3-19 bytes short) and **`payload-terminator`** (338 -- no defaults buffer: the class payload ends on
the single `00` tag-block terminator and the group ends one byte before it; the 331 `empty-block` misses
plus all 7 `contradicted` classes). `inventory/class_group_rule.csv` carries **2,319** rows (984 tail-run,
673 declaration-rule, 324 defaults-start, 338 payload-terminator), `ConfigName` 407 of 407 declaring
classes and the categories list / `Within` / dependency array on 2,319 of 2,319. Builds (every stage PASS,
manifest 17 identical + 1 expected edit, nothing boots): `Engine/AnimNotify` `hidecategories(Object)` ->
`hidecategories(Object,Lighting)` (payload-terminator) gives `Engine.u` 3,090,635 -> **3,090,645** (class
payload 96 -> 97, text 247 -> 256, 2 payloads resized); one build with `Engine/PlayerStats` `config(Stats)`
-> `config(User)`, `Engine/Material` `hidecategories(Object)` -> `hidecategories(Object,Lighting)` and
`Engine/StreamTag` `within Stream` -> `within StreamBase` gives **3,090,648** (4 payloads resized, 3,806
pairs exact, 36 moved by the text's length). A `config`/`hidecategories`/`showcategories`/`within` edit now
compiles on all 2,319 classes; `extends` compiles in the last section.


## An inherited modifier word's change cascades across packages (measured 2026-12-17)

`--flag-cascade-plan` prints the moved descendants' packages and writes their `(old_bits, new_bits)` rows;
`tools/build.sh` adds those packages to `--only` and the expected-diff list and passes `--flag-cascade` to
stage 6, where `rebuild_package` rewrites each descendant's `ClassFlags` dword (bits outside
`CLASS_FLAG_MASK` preserved). `Engine/Texture` -`safereplace` through `tools/build.sh --target hybrid --emit
--edit` (every stage PASS, manifest **16 identical + 2 expected edits**, nothing boots): plan `Engine Fire`
11 rows; `Engine.u` 3,090,635 -> **3,090,621** (`Texture` 0x152 -> 0x112, text 2,871 -> 2,857; 4 Engine
descendants moved to 0x112/0x12); `Fire.u` 15,474 -> **15,474 bytes** (same size, new sha256), 7 Class
exports moved (0x112/0x113). The built-vs-shipped diff is exactly those 12 Class payloads plus `Texture`'s
`ScriptText`. Nothing boots; `GUI.GUI`'s 235-descendant `instanced` cascade is measured through a build in
the last section; `extends` compiles in the last section.

## The three class-declaration edges a build had not exercised (measured 2026-12-17)

These close the named gaps on this page and on `docs/COMPILE.md`: `GUI.GUI` -`instanced` across `GUI` and
`StargateMenus`, a cross-package `within` target whose package import the package lacks, and a fresh
category name appended to a closing group's list.

* **`GUI.GUI` -`instanced`** (edit file from the pre-merge tree; `tools/build.sh --target hybrid --emit
  --edit`, every stage PASS, manifest **16 identical + 2 expected edits**, deterministic across two runs):
  the cascade plan prints `CASCADE GUI` / `CASCADE StargateMenus` and writes 235 descendant rows (138 GUI, 97
  StargateMenus). `GUI.u` 658,290 -> **658,278** (-12, the removed line), `StargateMenus.u` 285,884 ->
  **285,884** bytes. `GUI.GUI` `ClassFlags` 0x201013 -> **0x1013** at an unchanged 92-byte payload; **139**
  Class payloads differ in `GUI.u` (the class + 138 descendants) and **97** in `StargateMenus.u`, all with
  0x200000 cleared (0x201012 -> 0x1012 on descendants). `GUI.u`'s 5 class-level Functions after the line
  (`JoinArray`, `PadLeft`, `PadRight`, `NextToken`, `AllObjectProperties`) move their line word -1 and their
  pair -12; 795 pairs exact / 0 differ; the built-vs-shipped diff is exactly the 139 + 97 Class payloads, the
  5 Functions and `GUI`'s `ScriptText`.
* **A cross-package `within` target** (`Engine/AnimNotify_DestroyEffect` gains `within StargatePlayer`, a
  `StargateGame` class neither imported nor named in `Engine`; manifest **17 identical + 1 expected edit**):
  `ensure_class_import` appends names 10,406 -> **10,408** (`stargategame`, `StargatePlayer`) and imports 120
  -> **122** (121 `Package` outer 0, 122 `Class` outer -121); the closing group's ref -3 (`Object`) ->
  **-122** (`StargatePlayer`), group 7 -> **8** bytes, class payload 103 -> **104**, `ScriptText` 203 -> **225**
  (+22), `Engine.u` 3,090,635 -> **3,090,718**; every other payload is byte-identical, 3,842 pairs exact.
* **A fresh category name** (`Engine/Sound` `hidecategories(Object)` -> `hidecategories(Object,ProbeCat)`;
  manifest **17 identical + 1 expected edit**): names 10,406 -> **10,407** (`probecat` appended), imports and
  exports unchanged (120, 17,980); the record's list `Object` -> **`Object probecat`**, group 7 -> **10**
  bytes, class payload 108 -> **111**, `ScriptText` 1,563 -> **1,572** (+9), `Engine.u` 3,090,635 ->
  **3,090,661**; every other payload is byte-identical, 3,842 pairs exact.

**What it does not prove.** Nothing boots; the edit files must come from the pre-merge tree (a file taken from
the post-merge `source-tree` of a class that has a defaults block is split by `--split-edit-source` and its
text loses CRLF, which is a line-ending difference in the measured text rather than part of the edit — the
three runs here take `pkg-script-text.py --tree` output directly). `extends` compiles in the last section.

## `extends` and a `dependsOn` outside the chain compile, and inherited closing-group fields cascade (measured 2026-12-17)

The last refused class-declaration edit and the latent hole beside it closed together: `plan_class_edits` now
diffs the closing group and `ClassFlags` between the shipped chain and the chain with each edit's
declaration substituted, so a declaration change that moves a descendant's `ConfigName`, categories,
`Within`, dependency array or `ClassFlags` writes every moved record (`--group-cascade`, `--flag-cascade`,
`--super-edits` from `tools/build.sh`; the emitter substitutes the edited class's new base into its ancestor
walk). `apply_class_base_edits` writes the record `super` and the `Class` payload front's slot 0, appends a
`Package`/`Class` import pair for a base in another package, and shifts the `ClassFlags` dword and closing
group offsets by the front width change; a `dependsOn(...)` target outside the chain appends its package to
the dependency array.

| edit (`tools/build.sh --target hybrid --emit --edit`, every stage PASS, nothing boots) | result |
|---|---|
| `Engine/AnimNotify_DestroyEffect` `extends AnimNotify` -> `extends Actor` | `Engine.u` 3,090,635 -> **3,090,627**, `super` 374 -> **2**, class payload 103 -> 101, categories `Object` -> [], exactly 2 payloads differ (`Class`, `ScriptText`) |
| `Engine/AnimNotify_DestroyEffect` -> `extends StargatePlayer` | names 10,406 -> **10,409**, imports 120 -> **122**, `super` **-122**, deps `Engine stargategame Core`, `ConfigName` `System` -> **`Tweak_Misc_StargatePlayer`**, `Engine.u` -> **3,090,734**; three runs, same sha256 `749bf6799b7c7d03...` |
| `Engine/PlayerController` `DependsOn(Interactions)` -> `DependsOn(StargatePlayer)` | names 10,406 -> **10,407**, deps `Engine Core` -> `Engine Core stargategame`, class payload 14,205 -> 14,208, 512 Function + 19 State pairs moved, `Engine.u` -> **3,090,658** |
| `Engine/GameInfo` `config(Tweak_MP_GameModes)` -> `config(ProbeGameCfg)` | `Engine.u` 3,090,635 -> **3,090,648**; `StargateGame.u` 3,031,678 -> **3,031,696**, names 8,029 -> 8,030 (`probegamecfg`), exactly its **8** `Class` payloads differ (the `GameInfo` descendants); manifest **16 identical + 2 expected edits** |
| `Engine/PlayerStats` `config(Stats)` -> `config(User)` | `Engine.u` 3,090,635 -> **3,090,634**; `PlayerStatCache`, which inherits from `PlayerStats`, now reads `ConfigName` `User` too (the earlier build of this edit left it at `Stats`) |

`docs/COMPILE.md` carries the tables, the `--check` fixtures and the limits (a base change that leaves a body
unresolved is refused by the emitter; a middle name-table removal compiles since the last section of `docs/COMPILE.md` (an appended tail name an `--edit` removal releases now pops), a class
rename compiles, and `--add`/`--drop` of a declaration stay `--add`/`--drop`'s; the last section measures the
rename and the exact add-then-remove round trip). Nothing boots: the whole-package disc remains the runtime stream's instrument.

## The class record chain places all 2,319 classes and the last class Script compiles (measured 2026-12-17)

`inventory/class_record_chain.csv` walked 2,204 classes; the 115 `class_record_bound.csv` has no row for are now
read from `class_prefixes.csv`'s `prefix_end` (2,204 of 2,204 agree with the bound) and `class_group_rule.csv`'s
closing-group `stop` as the block start (`payload - 1` on 338 of 338 `payload-terminator` rows). All 2,319 classes
close and the 2,204 existing rows are byte-identical. 114 of the 115 carry no `Script` (`script_len` 0); the last
unlocated one, `Engine.Powerups`, has its 29 stored Script bytes at payload offset 25 (declared size 36, dword at
offset 76). The downstream census closes with it: `class_script_emit.csv` **63 of 63 identical** (was 62 + 1
unlocated), `class_script_expand.csv` 63 rows exact (was 62), `rep_conditions.csv` **318 of 318 agree, 0
unlocated** (was 315 + 3), `class_decl_words.csv` **2,319 located** (was 2,204, witness unique 2,319),
`class_flags_rule.csv` located equals classes on all 16 words, `class_defaults_chain_join.csv` 2,319 rows (agree
1,981, empty-block 244, withheld 89, disagree 5). Built through `tools/build.sh --target hybrid --emit --edit`:
`(Role==ROLE_Authority)` -> `(Role!=ROLE_Authority)` gives `Engine.u` 3,090,635 -> **3,090,635** (2 payloads
differ: the Class payload's stored Script byte `9a` -> `9b` at offset 42 and its `ScriptText`; manifest 17
identical + 1 expected edit); with `&& bHidden` the `Class` payload 331 -> **340** (declared script size 36 -> **47**,
stored 29 -> **38**), `ScriptText` 3,730 -> **3,741**, 15 Function/State pairs +11, `Engine.u` -> **3,090,655**
(17 identical + 1 expected edit). Nothing boots.


## A class rename compiles, and an edit removal returns the shipped package byte for byte (measured 2026-12-17)

`tools/uscript-package.py` writes a class declaration's new **name** into the export record and the Class
payload front's Name slot (`apply_class_name_edits`; the new name reuses a table entry or is appended with the
old entry's flags word, and the old entry pops at the table's tail). Measured through
`tools/build.sh --target hybrid --emit --edit Fire/IceTexture=FILE` (`class IceTexture` -> `class IceTextureX`;
`Fire.u` has no importer and no other text names the class): `Fire.u` 15,474 -> **15,495**, names 173 ->
**174** (`IceTextureX` flags `0x4070010`), export 81 name index 19 -> **173**, Class payload 92 -> **93**, 2
payloads differ (`Class` 81 and `ScriptText` 11), manifest **17 identical + 1 expected edit**, every stage
PASS. Renamed back against that built file as the base the package is **15,474 bytes, sha256 `df7a73d4...`**,
the shipped `Fire.u` byte for byte. A `--edit` removal also pops the unreferenced name-table **tail** it
released (`pop_names_removed`; only tokens the edit removed from the text are candidates, so pending defaults
names are never popped): `IpDrv/MasterServerClient` `QueryData` +`var() int ProbeZed;` builds `IpDrv.u`
83,120 -> **83,186** (names 446, exports 535), and removing it on the built file returns **83,120**, names 445,
exports 534, sha256 `669c831b...` = the shipped `IpDrv.u` byte for byte. The round trip exposed and the
carried-pair fix closes a latent staleness: the 28 `scriptless` `Function` payloads a `--drop`/cut carries
(their `place_payload` path is disabled by `dropped_set`) now have their `(line, character)` pair rewritten
from the new text -- `IpDrv`'s `Stop` and `LaunchAutoUpdate` move from the added line's (76, 1373)/(77, 1410)
to the shipped (75, 1351)/(76, 1388). Even after this every class that carries a body still regenerates
byte-identically (`docs/COMPILE.md` carries the tables, the `--check` fixtures and the limits: a middle
name-table removal stays refused, and cross-package importers of a renamed class are not rewritten).
Nothing boots: the edited packages are the disc experiment's input.

## A released name entry is pruned wherever it sits (measured 2026-12-17)

`tools/uscript-package.py`'s `collect_name_sites`/`prune_names` now remove the name-table entries a drop or an
edit released wherever they sit, shifting every later name index through the 228,443 sites the walk finds (0
unread over the 18 packages): an inline-struct member added and removed again gives back the shipped `IpDrv.u`
byte for byte (83,120, sha256 `669c831b...`), `SendFIFO`'s drop removes its name at index 283 and moves 381
export name indices, and removing `MD5UpdateData.Guid` removes index 233 and moves a defaults tag from 248 to
247. Nothing boots; `docs/COMPILE.md`'s closing section carries the tables and the width-change refusal.


## A class rename cascades to an importing package whose text stays silent (measured 2026-12-17)

A class rename is the declaration's own name; another package that imports the class holds the old spelling in
its own name table through the class import's `name` field. `tools/uscript-package.py`'s `plan_rename_cascade`
(`--rename-cascade-plan`, in `tools/build.sh`'s plan step) and `apply_import_renames` (`--rename-cascade`, stage
6) rewrite that entry **in place** when the importer's class texts never spell the identifier and the import
row is the entry's only site: **99 of 503** foreign class-import targets over the 18 packages (394 refused for
an importer text that spells it, 10 for 2-15 other sites on the entry). Measured through `tools/build.sh
--target hybrid --emit --edit Sharpeffects/SE_HOL_BurnLoop=FILE` (`class SE_HOL_BurnLoop` ->
`class SE_HOL_BurnLoopX`; `StargateContent` its only importer): every stage PASS, manifest **16 identical + 2
expected edits**; `StargateContent.u` 1,743,988 -> **1,743,989** bytes with one name entry changed (index 3649,
the entry's only site), imports and payloads identical and every export offset +1; `Sharpeffects.u` 365,841 ->
**365,864** (`SE_HOL_BurnLoopX` appended at index 856, old entry at 349 stays because the prune walk cannot key
a renamed class's closing group) -- **updated 2026-12-17, next section: the old entry is pruned and the file
is 365,843**; two runs give the same sha256 (`4da84416...`, `1d2a6a6d...`). `Engine.Actor`'s
rename is refused by name with 12 importer packages listed. **Updated 2026-12-18:** the census reads 473 of
503 targets writable (30 refused `no-export`) and `Engine.Actor` builds (the closing section). Nothing boots.


## A class rename rewrites the importing texts and prunes the old name entry (measured 2026-12-17)

The previous section left three things open; all three are closed. `rewrite_rename_text` (token-aware through
`uscript-lex.py`: `ident` and `quoted` tokens equal to the old spelling, comments and double-quoted strings
left) lets a rename whose importer's text spells the class compile; `apply_import_text_rewrites` writes the
rewritten `ScriptText` and feeds `new_texts` so Function/State pairs rederive. The old name entry is pruned
because `class_group_alias` keys the renamed class's closing group by its shipped spelling, and the prune's
read-back now passes because `prune_names` refreshes the recorded bodies/defaults streams it shifted. The
body and pair text lookups for the renamed package itself use its shipped class name (`class_name_alias`).

Measured through `tools/build.sh --target hybrid --emit --edit UWindow/UWindowListBox=$WORK/ren/UWindowListBoxX.uc`
(every stage PASS, manifest **15 identical + 3 expected**, nothing boots): `UWindow.u` 652,275 ->
**652,277**, names 1388 -> 1388 (old index 438 removed, `UWindowListBoxX` at 1387, export 218), 19 pairs
shifted; `UDebugMenu.u` 402,839 -> **402,841** (`extends UWindowListBox;` -> `extends UWindowListBoxX;`);
`UPreview.u` 734,635 -> **734,639** (var type, cast and quoted literal rewritten); two runs the same
sha256 (`110a34c5...`, `225804fe...`, `a7921b92...`). `Sharpeffects/SE_HOL_BurnLoop` -> `SE_HOL_BurnLoopX`
now gives `Sharpeffects.u` 365,841 -> **365,843** (old name entry at 349 gone, new at 855) and
`StargateContent.u` 1,743,989 sha `1d2a6a6d...`. Census: 503 targets, 452 importer-target pairs spell in a
token (3,363 tokens), 27 refused for a double-quoted string, 363 for another site, 275 silent; 334 targets
spell, **110 newly writable** (181 writable in all). What stays refused: another class text in the owner
package (`Fire.FractalTexture`'s three subclasses), a double-quoted string, another name-index site, a
width-changing shift, and `Engine.Actor` (12 importers). **Updated 2026-12-17:** the owner's own other class
texts are rewritten now and the prune keeps a name whose removal would cross a compact width (section at the
end of this page; `Fire.FractalTexture` builds through to 383 of 503 targets). **Updated 2026-12-18:** string
literals no longer block and a shared name index is split into class references and unrelated sites (430 of
503 targets writable; the closing section). **Updated 2026-12-18 (later):** 473 of 503 writable, 30 refused
`no-export` -- imports naming a class the owner package exports none of -- and `Engine.Actor` builds. Nothing
boots; `docs/COMPILE.md` carries the tables.

## An owner package writes its own other class texts on a class rename (measured 2026-12-17)

`plan_rename_cascade` writes an **owner row** (`package == owner`) when the renamed class's own package's
other class texts spell it, and `apply_import_text_rewrites` rewrites those texts at stage 6 through
`rewrite_rename_text` (token-aware; a double-quoted string is left alone since 2026-12-18). `apply_class_name_edits` admits
the texts it will have rewritten (`allow_text_rewrite`), the renamed class's own text stays the `--edit`'s
(the `var(Old)` categories in `Editor.BrushBuilder` are the edit's own text), and `prune_names` keeps a
candidate whose removal would move a later name index across a compact width boundary instead of refusing
(`name_prune_kept_width`) -- `Fire`'s old name entry 27 stays because one site holds 64.

Measured (`tools/build.sh --target hybrid --emit`, nothing boots): `Fire/FractalTexture` -> `FractalTextureX`
gives `Fire.u` 15,474 -> **15,502** (4 texts changed/resized, 5 payloads resized, 174 names) and `Editor.u`
457,514 -> **457,516**; two runs the same sha256 (`5c57a70c...`, `330e90da...`); renaming back against the
built files returns **15,474** / **457,514** = the shipped bytes (`df7a73d4...`, `b2c2608b...`). A rename with
no importer at all, `Editor/BrushBuilder` -> `BrushBuilderX`, gives `Editor.u` 457,514 -> **457,547** (10
subclass texts rewritten, 11 texts changed, names 299 -> 300, 33 pairs shifted). Census: 2,319 classes, 866
have an own-package other text naming them, **801** rewriteable; 503 import targets now **383** writable (202
newly), 363 refused for another name-index site, 87 for an owner string literal, 27 for an importer string.
**Updated 2026-12-18:** strings no longer block and a shared name index is split (430 of 503 writable); the
closing section carries the census and the three measured builds.


## A class rename leaves strings alone and splits a shared name index; 430 of 503 targets writable (measured 2026-12-18)

`tools/uscript-package.py`'s `plan_rename_cascade` and `apply_import_renames` now leave double-quoted
strings untouched (the shipped string is a `str` operand in the bytecode, not a name-table index) and split
an importer's name-index sites with `split_import_name_sites` into class references (renamed **in place**)
and unrelated identifiers sharing the spelling (when the importer's texts never spell the old identifier,
an **append** row writes/reuses the new spelling and moves only the class references, leaving the old entry
for the unrelated sites and recording it as a prune candidate). Census over the 18 packages: **430 of 503**
foreign class-import targets writable -- 428 in place and 2 by append (`Core.State`, `GUI.GUI`) -- with 73
refused because the shared index's importer text spells the old identifier (`Engine.Actor` among them).

Measured through `tools/build.sh --target hybrid --emit --edit` (every stage PASS, nothing boots, two runs
each with the same sha256):

| edit | result |
|---|---|
| `GamePlay/SP_Trigger` -> `SP_TriggerTmpX` (string refusal lifted) | `GamePlay.u` 334,722 -> **334,670** (`31e5ed69...`), `StargateContent.u` 1,743,988 -> **1,744,012** (`e0c9e93e...`), manifest **16 identical + 2 expected** |
| `Engine/Combiner` -> `CombinerTmpX` (the 2 shared sites are class references) | `Engine.u` 3,090,635 -> **3,090,635** (`9f5c89f7...`), `StargateGame.u` 3,031,678 -> **3,031,690** (`05396e2c...`), manifest **16 + 2** |
| `GUI/GUI` -> `GUIClassTmpX` (append mode) | `GUI.u` 658,290 -> **658,131** (`1aba6058...`), `StargateMenus.u` 285,884 -> **285,903** (`66736255...`), manifest **16 + 2** |

Nothing boots; the edited packages are the disc experiment's input.


## A shared name index rename compiles (measured 2026-12-18)

The class-rename cascade now carries the **73 targets** the previous section left refused: a name-table
entry shared with an unrelated site whose importer text also spells the class. `tools/uscript-package.py`'s
`_class_ref_marks` classifies each token by position -- types, `extends`/`within`, `array<X>`/`class<X>`, a
one-argument cast, `class'X'`, `X'Name'`, `X.default`/`X.static` are class references and rewritten; a
member access (`.X`), a same-spelled variable/parameter/member, a multi-argument or same-named one-parameter
call, a quoted state/name string and an inline enum/struct name are left alone. `apply_class_name_edits`
also lets an owner package keep its old name entry for another export or import while the class itself
appends. `tools/rename-cascade-census.py` (`inventory/rename_cascade_census.csv`) reads **503 targets --
473 writable (406 inplace, 26 append, 41 mixed), 30 refused `no-export`**, with **9,545 class tokens**
rewritten and **9,298 unrelated tokens** untouched across the importers' texts and **2,050** owner texts
carrying class references (52 owner packages share the old entry; corrected in the last section: 170
when payload and group sites are counted). **Corrected 2026-12-18 (later):** the 30
are `Class` imports' rows naming a class the owner package exports none of -- Core's 21 native class names
(`ArrayProperty`, `BoolProperty`, `Class`, `Enum`, `State`, `Struct`, `TextBuffer` ...) and Engine's 9
(`Font`, `Level`, `Mesh`, `MeshAnimation`, `Model`, `NetConnection`, `StaticMesh`, `VertMesh`, `Viewport`) --
which have no `Class` export and so no declaration to rename; the census now refuses them `no-export` and
adds `old_index` / `width_cross` (171 targets' old name entry sits where removing it crosses a compact
width, 124 with no other site naming it; corrected in the last section: 122 shared, 49 clean).

Measured through `tools/build.sh --target hybrid --emit --edit` (every stage PASS, manifest **16 identical +
2 expected**, nothing boots): `Engine/Speech` -> `SpeechX` gives `Engine.u` 3,090,635 -> **3,090,651**
(names 10,406 -> 10,407; Class export `SpeechX`, Function `Speech` kept) and `StargateGame.u` 3,031,678 ->
**3,031,717** (import 43 moved, `ObjectProperty Speech` exports kept, two texts +9 and +17 tokens);
`Engine/AmbientSound` -> `AmbientSoundX` gives `Engine.u` 3,090,635 -> **3,090,657** (export 150
`ObjectProperty AmbientSound` kept, Class 17,710 renamed) and `GamePlay.u` 334,722 -> **334,750** (import 27
moved, import 77 kept, two texts +2 and +7 tokens); `Engine/SVehicle` -> `SVehicleX` (mixed: owner rewrite,
one append importer and one in-place importer) gives `Engine.u` 3,090,635 -> **3,090,656**, `StargateGame.u`
3,031,678 -> **3,031,700** (import 194 moved, 4 texts +7 tokens) and `StargateVehicles.u` 498,874 ->
**498,875** (import 69 renamed in place, 0 text changes). The remaining tokens spelling the old identifier
in those texts are all member/variable uses. Nothing boots; the edited packages are the disc experiment's
input.


## Engine.Actor renames, the census refuses 30 no-export imports, and the width residue is 171 (measured 2026-12-18)

The class-rename census read `503 of 503 targets writable` in the section above; 30 of those `Class` imports
name a class the owner package exports none of (Core's 21 native class names -- `ArrayProperty`, `Class`,
`Enum`, `Struct`, `TextBuffer` ... -- and Engine's 9: `Font`, `Level`, `Mesh`, `MeshAnimation`, `Model`,
`NetConnection`, `StaticMesh`, `VertMesh`, `Viewport`), so there is no class declaration to rename; the
census now refuses them `no-export` and reads **503 targets, 473 writable (406 inplace, 26 append, 41
mixed), 30 refused**, with `old_index` and `width_cross` columns showing **171** targets whose old name
entry would cross a compact-index width if removed (124 of them with no other site naming it -- the entries
the prune keeps; corrected in the last section: 122 shared, 49 clean).

`Engine.Actor` renames (`tools/build.sh --target hybrid --emit --edit Engine/Actor=FILE`, every stage PASS,
manifest **5 identical + 13 expected**, nothing boots, a repeat the same eighteen sha256s):
`Engine.u` 3,090,635 -> **3,091,179**, 13
packages written (3,842 functions and 1,023 exact pairs on `Engine.u`, 2,819 shifted), 449 texts rewritten
(129 owner + 320 importer: 7 inplace and 5 append importers), 852 class tokens; `Fire/WetTexture` -> `WetTextureX` builds with the old name entry **kept** (`Fire.u` 15,474 ->
15,495, names 173 -> 174, old index 22 stays; `Editor.u` 457,514 -> 457,515) where `width_cross` is 1, and
`UWindow/UWindowListBox` (`width_cross` 0) pruned its old entry (names 1388 -> 1388). *(Superseded
2026-12-20: the `Fire/WetTexture` keep was a missing class-group row and it now renames in place --
`Fire.u` 15,474 -> 15,476, names 173 -> 173; see the closing section.)* Nothing boots; the
edited packages are the disc experiment's input.


## Three more rename cells build and owner_shared counts every owner site (measured 2026-12-18)

`tools/rename-cascade-census.py`'s `owner_shared` was defined as another export or import naming the old
entry (52 owners); `StargateGame/TransportRings` (`owner_shared` 0, `width_cross` 0) failed to prune when
built: `StargateGame.u` 3,031,678 -> **3,031,705**, names 8,029 -> **8,030**, old entry 342 kept for seven
property-Category payload sites (`Height`, `SpawnRoster`, `bEnabled`, `bEmergeFromGround`, `SpawnScript`,
`TeamIndex`, `ToggleTag`) plus its Class front, `TransportRingsX` appended at 8,029 on export 11,950. The
column now walks the owner's whole `collect_name_sites` set (table fields, payload sites, class groups)
except the renamed export's own `name` field and Class-front value: **170 owner_shared (118 flip 0 ->
1)**; of **171** width-crossing targets **122** are shared and **49** clean (`Fire/WetTexture` and
`Engine/PathNode` in the 49, `Engine/MapList` in the 122). A new `owner_decl` column splits the 30 refused
into **25** with an owner `Class` import row (Core 17, Engine 8 native classes) and **5** with no
declaration in the owner (Core `DelegateProperty`, `Package`, `Property`, `State`; Engine `VertMesh`);
`--check` ties it to `mode` and has four `_owner_shared` fixtures.

`tools/build.sh --target hybrid --emit --edit Engine/MapList=FILE --edit Engine/PathNode=FILE --edit
StargateGame/TransportRings=FILE`: every stage PASS, manifest **14 identical + 4 expected**, nothing boots.
`Engine.u` 3,090,635 -> **3,090,684** (names 10,406 -> 10,408; MapList 1665 kept for `Function MapList`,
MapListX 10,406; PathNode 5,215 kept, PathNodeX 10,407; 7 texts, 3,604 pairs exact / 238 shifted),
`StargateGame.u` 3,031,678 -> **3,031,705** (names 8,029 -> 8,030; TransportRings 342 kept, TransportRingsX
8,029; import entries 7,907/5,337 in place; 3 texts, 3,236 exact / 37 shifted), `StargateVehicles.u`
498,874 -> **498,919** (names 1,848 -> 1,850; PathNode 1,773 kept for an `ObjectProperty`, PathNodeX 1,848;
TransportRings 1,199 kept for two, TransportRingsX 1,849; 5 texts, 366 exact / 183 shifted), and
`StargateContent.u` 1,743,988 -> **1,743,991** (names 6,970 unchanged; TransportRings 4,207 renamed in
place; 1 text, 1,811 exact / 23 shifted). Nothing boots; ten of the 473 writable targets are built across
this page's sections.


## All eleven rename cells build, and the 30 refused targets refuse through the planner (measured 2026-12-18)

`tools/rename-cascade-census.py --check` now prints the eleven `(width_cross, owner_shared, mode)` cells
its 473 writable rows fall in (251 `0/0/inplace`, 2 `0/0/append`, 1 `0/0/mixed`, 41 `0/1/inplace`, 1
`0/1/append`, 6 `0/1/mixed`, 44 `1/0/inplace`, 5 `1/0/mixed`, 70 `1/1/inplace`, 23 `1/1/append`, 29
`1/1/mixed`) and fails a writable row whose `width_cross`/`owner_shared` is outside 0/1. Four cells had no
measured build; one `tools/build.sh --target hybrid --emit --edit` build per cell closes them, every stage
PASS, nothing boots, each repeated with the same sha256s:

| edit | cell | result |
|---|---|---|
| `GamePlay/Drowned` -> `DrownedX` | `0/0/append` | `GamePlay.u` 334,722 -> **334,724**, `StargateGame.u` 3,031,678 -> **3,031,693**; 16 identical + 2 expected |
| `Stargateeffects/BloodHit` -> `BloodHitX` | `0/0/mixed` | `Stargateeffects.u` 131,482 -> **131,484**, `StargateContent.u` 1,743,988 -> **1,743,989**, `StargateGame.u` 3,031,678 -> **3,031,693**, `StargateVehicles.u` 498,874 -> **498,875**; 14 identical + 4 expected |
| `StargateMenus/InGameScoreboard` -> `InGameScoreboardX` | `0/1/append` | `StargateMenus.u` 285,884 -> **285,908**, `StargateGame.u` 3,031,678 -> **3,031,703**; 16 identical + 2 expected |
| `GamePlay/TriggerLight` -> `TriggerLightX` | `0/1/inplace` | `GamePlay.u` 334,722 -> **334,742**, `StargateContent.u` 1,743,988 -> **1,743,990**; 16 identical + 2 expected |

The 30 `refused:no-export` targets (25 `owner_decl` `import`, 5 `none`) handed to `plan_class_edits` -- the
call `tools/build.sh`'s `--flag-cascade-plan` makes -- all 30 raise `<pkg>/<class> names no shipped class
in inventory/class_decl_words.csv`; none is admitted. Nothing boots: the edited packages are the disc
experiment's input, and a census row remains the planner's admission, not a build of all 473 targets.

## Every census target plans through the planner, and the 30 no-export names are engine-native (measured 2026-12-18)

`tools/rename-cascade-census.py --plan-sweep` (`make rename-cascade-plan`, artifact
`inventory/rename_cascade_plan.csv`) takes the census's 503 foreign class-import targets through the build's own
plan step instead of predicting their mode: `plan_class_edits` on a real edit file (the class text with only its
declaration's name renamed) and then `plan_rename_cascade` over the System directory. **473 of 473 writable
targets are admitted**, and the planned mode (inplace/append/mixed), importer count and owner-text count equal
the census row on **503 of 503** rows (`agree=1`) -- the census is now a measured planner admission, with the
fourteen end-to-end builds above as the built subset. The **30 `refused:no-export` targets all raise** at
`plan_class_edits` naming `no shipped class in inventory/class_decl_words.csv`; none of the 30 names is a `Class`
export in any of the 18 packages (`inventory/classes.csv`), and 25 of the 30 sit as owner `Class` import rows
with `package=-1`/`outer=-1` (the engine-native class names; 5 in neither table), so no declaration exists to
rename. The planner now caches its per-package site walk and class texts and pre-filters importer texts, so the
full sweep runs in about two minutes. Nothing boots.


## The apply sweep writes every census target and re-reads it (measured 2026-12-18)

`tools/rename-cascade-census.py --apply-sweep` (`make rename-cascade-apply`, `inventory/rename_cascade_apply.csv`)
runs the plan step and the stage-6 writer for each of the 503 census targets on a private copy of the shipped tree
with that class renamed: **473 of 473 writable targets applied** (406 inplace, 26 append, 41 mixed), 1,300 packages
written and every one re-parsed with the shipped export count, the owner's `Class` export named `OldX` and every
importer's `Class` row named `OldX`; the 30 `refused:no-export` targets raise at the plan step (the raise
`inventory/rename_cascade_plan.csv` records). Nothing boots: the written packages are the disc experiment's input
(`docs/COMPILE.md`'s closing section carries the table).


## An unshared class name renames in place and a rename back is the shipped file (measured 2026-12-20)

`tools/uscript-package.py`'s `apply_class_name_edits` now records the Class front's width delta when a
rename grows it, so `collect_name_sites` reaches the renamed class's closing group instead of skipping the
package's prune with `name_prune_unread: class-group 1`, and `prune_names` re-encodes a site that narrows
across a compact-index boundary (64, 8192, ...) one byte shorter, re-laying the payload and defaults stream
(`name_prune_width_shrunk`; `--keep-payload-sizes` still keeps the entry, `name_prune_kept_width`). An old
name entry that nothing else in the package names is renamed **in place** -- same index, same front, no
renumber and no text-independent payload resize -- while a shared or already-present spelling still appends
and releases the old entry. This supersedes the `Fire/WetTexture` 15,495 line earlier on this page.

Measured through `tools/build.sh --target hybrid --emit` (every stage PASS, nothing boots, manifest **13
identical + 5 expected**): `Fire/WetTexture` -> `WetTextureX` gives `Fire.u` 15,474 -> **15,476** (names
173 -> 173, `WetTextureX` at 22, only `ScriptText` resized 500 -> 501) and `Editor.u` 457,514 -> 457,515;
`Engine/PathNode` -> `PathNodeX` gives `Engine.u` 3,090,635 -> **3,090,640** (names 10,406 -> 10,406,
`PathNodeX` at 5,215, four owner texts +1 each), `StargateGame.u` 3,031,678 -> **3,031,681** and
`StargateVehicles.u` 498,874 -> **498,892**. Renaming `Fire/WetTextureX` back against the built packages
returns `Fire.u` **15,474** sha256 `df7a73d4857dd21e...` and `Editor.u` **457,514** sha256
`b2c2608b5ab47f65...`, the shipped files byte for byte. Nothing boots: the edited packages are the disc
experiment's input.


## A rename back compiles through the pipeline, and the emitter reads a rebuilt base's class chain (measured 2026-12-21)

The 2026-12-20 section measured a rename back for the `Fire`/`Editor` pair only, through the writer's `--text-dir`
path. On the Engine side the reverse failed twice before it closed: the plan refused a class the shipped census
(`inventory/class_decl_words.csv`) does not name (`Engine/PathNodeX`), and the emitter refused two importer bodies
(`SGFormation.GetViewPointFor`, `GoauldDroneBot.NearestPathNode`) because `PathNodeX` has no `classes.csv` row so the
ancestor walk for `P.Location` stopped at the class itself. `tools/uscript-package.py`'s `_edited_chain` now reads
the edited class's old declaration from the base System's own text, and `tools/uscript-emit.py`'s `_chain_supplement`
(merging `_CHAIN_EXTRA` in `_chain()`, because `_all_class_names()` calls `_chain()` again) adds a chain row for a
`Class` export the census does not name from the export record's own `super` (0 rows on the shipped dump).

Measured: `SG1_DUMP=$WORK/rt/base sh tools/build.sh --target hybrid --emit --edit Engine/PathNodeX=... --edit
Fire/WetTextureX=...` (base = the 2026-12-20 build's `workdir/System`) -- every stage PASS, compile `7222` bodies
`7222` identical `0 not modelled`, stage 6 `0 refused`, manifest **13 identical + 5 expected edits**, and the output
is **18 of 18 `.u` byte-identical to the shipped dump** (`Engine.u` 3,090,635 sha `05de7706...`, `StargateGame.u`
3,031,678 `89d9f93c...`, `StargateVehicles.u` 498,874 `e7a9540e...`, `Fire.u` 15,474 `df7a73d4...`, `Editor.u`
457,514 `b2c2608b...`). Nothing boots: the rebuilt packages are the disc experiment's input.

## The widest rename builds end to end: Core/Object touches all 18 packages (measured 2026-12-21)

`tools/build.sh --target hybrid --emit --edit Core/Object=FILE` (`class Object` -> `class ObjectX`) is the census's
widest target and the first build of it through the pipeline: every stage PASS, **18 expected edits**, 12,472
function payloads (11,689 written from the emitter, 0 refused), 2,319 texts (131 changed), **12,657,346 -> 12,657,677
bytes** -- the same totals `inventory/rename_cascade_apply.csv` records for that row (`Core.u` 79,165 -> 79,186,
`Engine.u` +111, `StargateGame.u` +42, `GUI.u` +37, ...).

## A modifier edit on a rebuilt base's renamed class cascades (measured 2026-12-21)

The 2026-12-21 rename-back build left one item open: a class the shipped census does not name
(`Engine/PathNodeX`) whose *modifier words* changed planned no descendant cascade, and stage 6 refused its
own `ClassFlags` dword as unlocated. `tools/uscript-package.py` now reads the plan's old state from the base
System's own class texts (`_system_class_state`, equal to the census on the shipped dump: 2,319 of 2,319
classes agree, `--base-state`) and locates a census-less class's flags dword by the sixteen-zero witness.
`Engine/PathNodeX` dropping `placeable` on the 2026-12-20 base builds with every stage PASS, manifest
**17 identical + 1 expected edit**, `Engine.u` 3,090,640 -> **3,090,362**, and the dword moves
`PathNodeX`/`FlyingPathNode`/`RoadPathNode` **0x216 -> 0x16** (the rename-back build still returns 18 of 18
packages byte-identical to the shipped dump). A closing-group edit on such a class still needs a group locator
(`docs/COMPILE.md`, closing section).

## A closing-group edit on a rebuilt base's renamed class compiles (measured 2026-12-21)

The 2026-12-21 modifier edit (`Engine/PathNodeX` dropping `placeable`) built through the pipeline; a
closing-group edit on the same census-less class stayed refused while `inventory/class_group_rule.csv`'s
spans were its only locator. `tools/uscript-package.py` now places the group on the payload by the class's own
declaration rule (`locate_class_group_decl`, self-delimiting group parse) and reads the old state from the
base System's texts (`_system_class_state`) in the planner and the writer. `--base-groups SYSTEM` scores the
locator: **2,319 of 2,319** classes located uniquely on the shipped dump with their span equal to
`inventory/class_group_rule.csv` (census 2,319 agree, 0 differ), and 2,319 of 2,319 on the 2026-12-20 rebuilt
base (census 2,317 agree, 0 differ, 2 census-absent: `PathNodeX`, `WetTextureX`).

Measured through `tools/build.sh --target hybrid --emit --edit Engine/PathNodeX=FILE` on that rebuilt base
(every stage PASS, nothing boots):

| edit | result |
|---|---|
| `config(ProbeCfg)` + `hidecategories(ProbeCat)` added | manifest **16 identical + 2 expected**; `Engine.u` 3,090,640 -> **3,090,735**, `StargateContent.u` 1,743,988 -> **1,744,019** (`ProbeCfg`/`ProbeCat` appended as `probecfg`/`probecat` names; 6 payloads differ; 8 group-cascade rows) |
| `class PathNodeX extends Actor` | manifest **16 identical + 2 expected**; `Engine.u` 3,090,640 -> **3,090,615**, `StargateContent.u` 1,743,988 -> **1,743,980**; `PathNodeX` record `super` 36 -> 2, 4 `cats` cascade rows, 6 payloads differ |
| remove the closing-group words on the first output as the base | every stage PASS; groups and every non-text payload return to the 2026-12-20 base bytes (`Engine.u` 3,090,735 -> 3,090,669, +1 byte of `ScriptText` from the edit file, and the two appended names stay unreferenced, +28/+29) *(superseded by the closing section: the removal now returns the base bytes exactly)* |

The cascade now runs before the defaults splice: a descendant group that changes length shifts the stream its
payload carries, and after the splice the read-back refused three `Engine.u` exports by name. `docs/COMPILE.md`
carries the tables and `--check` fixtures; nothing boots.


## A closing-group removal returns the base bytes, and within/dependsOn build on a census-less class (measured 2026-12-21)

The closing-group section above left the removal round trip 28/29 bytes short of the base (the two appended
names stayed in the table) and `within`/`dependsOn(...)` only wired. `tools/uscript-package.py` now records
every name index a rewritten closing group stops carrying as a prune candidate (`_release_group_names`), the
span it located for a class the census does not name (`class_group_spans`, which `collect_name_sites` falls
back to, then to the base System's declaration rule), and builds the old dependency array from the chain plus
the old declaration's `dependsOn` packages so dropping the word drops the package.

| measurement (base = the 2026-12-20 rebuilt base; every stage PASS, nothing boots) | result |
|---|---|
| remove `config(ProbeCfg)`/`hidecategories(ProbeCat)` on the closing-group output | `Engine.u` 3,090,735 -> **3,090,640** sha `00176954...`, `StargateContent.u` 1,744,019 -> **1,743,988** sha `e0cb6bc4...`; names 10,408 -> 10,406 / 6,972 -> 6,970; both the 2026-12-20 base byte for byte |
| `within Actor` on `Engine/PathNodeX` | `Engine.u` 3,090,640 -> **3,090,655** (`a410e737...`), `StargateContent.u` -> 1,743,988 (`6f52dbac...`); `ScriptText` 339 -> 354, nothing else resizes; within -> `Actor` on the class and 4 cascade rows (3 `Engine` descendants and `PteroLandingPoint`); reverse returns the base bytes |
| `dependsOn(GUIPage)` on `Engine/PathNodeX` | `Engine.u` 3,090,640 -> **3,090,673** (`ac71e8a9...`); `gui` appended (names 10,407), `PathNodeX` Class 112 -> 115, dependency array `Engine, Core, gui`; reverse returns **3,090,640** and names 10,406 |

`docs/COMPILE.md` carries the tables and the `--check` fixtures; nothing boots.


## A rename composes with other class edits in one run, and a rebuilt base's declarations read through the shipped name (measured 2026-12-21)

On `IpDrv` (one small package), `tools/build.sh --target hybrid --emit --edit` passes every stage for a class
rename in the same edit as a closing-group word (`UdpLink` -> `UdpLinkX` + `config(SGProbeCfg)`: `IpDrv.u`
83,120 -> **83,189** `1cc9d812...`, 4 group-cascade rows), a modifier drop (`native`: **83,136**
`1191fed8...`, 0 flag rows because `InternetLink` re-supplies it) and a body edit (`UdpBeacon.BeginPlay`,
**83,159** `0f694e81...`, pairs 99 exact / 0 differ / 12 shifted); `extends Actor` on the same class is refused
at stage 5, by name, for five descendant bodies that call the `InternetLink` native the new base drops. *(Updated in the last section: the plan now refuses it and names the declarations.)*

Removing the config word on that output as the base returns the rename-only file byte for byte (**83,145**
`3bd8e224...`, equal to the shipped-dump rename-only control), `sgprobecfg` pruned. That round trip first
refused two descendant bodies: a tree from a rebuilt base names the class `UdpLinkX.uc`, the emitter's text
index keyed declarations by the file stem while the census chain walks the shipped `udplink`, so an inherited
native (`BindPort`) lost its return type. The emitter now aliases current -> shipped from the base's export
records (`_rename_alias_rows`, `_alias_source_rows`, `_scope` owner matching), empty on the shipped dump;
`docs/COMPILE.md` carries the tables and the `--check` fixtures, and nothing boots.


## A class rename composes with every change-loop flag, and a second rename on a rebuilt base returns the shipped bytes (measured 2026-12-21)

The rename compositions measured earlier on `IpDrv` covered a closing-group word, a modifier and a body
edit. These are the other three change-loop flags beside a rename, a composition that spans two packages,
and a rename on a base a previous build wrote (every run `tools/build.sh --target hybrid --emit`, every
stage PASS, nothing boots; `docs/COMPILE.md` carries the table and the identity-check fixture):

* rename + default (`IpDrv/MasterServerUplink.MSUPropText='"Advertise Server X"'`): `IpDrv.u` 83,120 ->
  **83,147** (`fed11f8e...`, +2 over the 83,145 rename-only control).
* rename + drop (`IpDrv/TcpLink.var:SendFIFO`): **83,039** (`2c7c5d0d...`), exports 534 -> 532.
* rename + add (`IpDrv/UdpGamespyQuery.var:ProbeCounter=decl`, a 24-byte line): **83,217** (`bba129bd...`).
* cross-package: `Fire/WetTexture` -> `WetTextureX` with `--default-edit Editor/BrushBuilder.ToolTip='"Probe tip"'`
  gives `Fire.u` 15,476 (`c99951f9...`) and `Editor.u` 457,508 (`ad025c29...`); the same rename with
  `--drop Editor/BrushBuilder.var:ToolTip` gives `Editor.u` 457,428 (`02ead828...`).
* second rename on the rename-only base (`IpDrv/UdpLinkX` -> `UdpLinkY`): 83,145 -> **83,145**
  (`5f8b085f...`); renaming `UdpLinkX` back to the shipped `UdpLink` returns **83,120** sha
  `669c831b...`, the shipped `IpDrv.u` byte for byte.

The rename + drop first failed the drop's identity rows on the rename's own names (`record 16 is
('UdpLinkX', '-', 'E:InternetLink', '-'), was ('UdpLink', '-', 'E:InternetLink', '-')`) and then the body
half (`body udplink.class.bindport did not survive the drop`); `tools/uscript-package.py` now records the run's rename map (`renamed_classes`) and
reads the written name table back through it (`_undo_renames`) in both checks, with a `--check` fixture.


## A base change that drops a used ancestor refuses at the plan, and a body refusal names the emitter's reason (measured 2026-12-21)

The section above left `extends Actor` on `IpDrv/UdpLink` refused at stage 5 by name for five descendant
bodies. `tools/uscript-package.py`'s `base_drop_dependents` now scores the drop in the plan
(`run_flag_cascade_plan`, before any emit): the ancestors the new chain leaves, their declarations from the
packages' own export tables, the descendants' own class texts through `tools/uscript-lex.py`, a name kept only
when no ancestor of the dependent's new chain declares it. `emit_residue_reasons` puts the emitter's own
`reason`/`why` on each `no emitted body` problem line, the note cut is 400 characters (was 200) and
`tools/build.sh` prints the planner's FAIL line it used to capture into a variable and drop.

| measurement (nothing boots) | result |
|---|---|
| `IpDrv/UdpLink` `extends Actor` | before: plan admitted, compile PASS, repack FAIL with 5 bodies missing (78 emitted of 111, 1 refused); after: **plan exits 2 in 12 s** naming 5 declarations over 7 descendant rows (`ipdrv.internetlink`, `engine.internetinfo`) |
| `IpDrv/TcpLink` `extends UdpLink` (chain preserved) | every stage PASS, `IpDrv.u` 83,120 -> **83,113** sha `b7dd15be...`, 96 pairs exact / 0 differ, 0 flag and 0 group cascade rows, the same sha256 on two runs |
| `Engine/PlayerInput` without `within PlayerController` | compile PASS, repack FAIL naming the 5 missing bodies' reasons (`a member that is not a property of the receiver's class (Outer -> object, object)` ...) |

`docs/COMPILE.md` carries the tables and the `--check` fixtures; nothing boots.

## A const value edit compiles its `Const` payload, the bodies that substitute it and a class-level var's dimension (measured 2026-12-21)

A `const NAME = RHS;` declaration is a compiled record: its owning class's `Const` export payload is
`[0][0][Next][compact length][raw right-hand side][NUL]`, and the compiler substitutes the value at every
use, so a value edit moves function bodies too (`tools/uscript-consts.py`, `inventory/const_exports.csv`:
**368 exports, 368 declarations, 368 agree**, the right-hand side verbatim including its leading space).
The change loop refused such an edit as text outside any function/event body; it compiles it now when the
const is self-contained -- no other class in the package or another package spells the name, and its only
`[...]` uses are class-level `var` dimensions (**212 of 368** admitted; 127 refused for another class's
spelling, 29 for a parameter/local/struct-member or body bracket). A changed value rewrites the `Const`
payload (resizing and re-laying when its length moves), `apply_var_edits` writes a class-level `var`'s new
`ArrayDim`, and the emitter recompiles the package's bodies from the tree.

| build (`tools/build.sh --target hybrid --emit --edit`, every stage PASS, nothing boots) | result |
|---|---|
| `IpDrv/MasterServerUplink` `MSUPROPNUM = 2` -> `300` | `IpDrv.u` 83,120 -> **83,124**, 12 exports differ (`Const` payload 8 -> 10, two `StrProperty` `ArrayDim` 2 -> 300, `ScriptText` +2, 8 `Function` pairs +2), manifest 17 identical + 1 expected |
| reverse on that output (`300` -> `2`) | **83,120**, sha `669c831b...`, the shipped file byte for byte |
| `Stargateeffects/RingTransportEmitter` `DEFAULT_HEIGHT = 5000.0` -> `25000.0` | `Stargateeffects.u` 131,482 -> **131,484**, 4 exports differ (`Const` 12 -> 13, `ScriptText` +1, `Initiate`/`Timer` bodies recompiled), manifest 17 identical + 1 expected |
| reverse on that output (`25000.0` -> `5000.0`) | **131,482**, sha `d7dad2fa...`, the shipped file byte for byte |
| `GamePlay/PuzzleTrigger` `MAX_CORRECT_MOVER = 5` -> `6` | refused at repack: the const is used as a dimension outside a class-level `var` |
| `StargateMenus/InGameScoreboard` `NumRows = 10` -> `11` | refused at repack: the const is also spelled in `Engine.u:xWeatherEffect` |

**What it does not prove.** Nothing boots -- the edited packages are the disc experiment's input. A const
spelled in another class (same or another package), a parameter/local/struct-member dimension, a const
declaration added or removed, and an expression-valued const all refuse by name rather than compile.

*(Corrected in the closing section: the 212-of-368 boundary was the rule's conservatism. 287 of 368 are
admitted now -- a parameter/local `ArrayDim` is rewritten, a body bracket is the emitter's, and a mention
refuses only where its chain resolves the name to the edited class.)*

## A const edit rewrites a parameter/local dimension, admits a body subscript and resolves a mention by nearest declarer (measured 2026-12-21)

A parameter's or a local's `ArrayDim` is the declaration's `[...]` resolved through the class's and its
ancestors' consts and the declaration text does not move, so `apply_signature_edits` never saw it;
`apply_const_dim_edits` compares old/new `sig_child_specs` and rewrites the child record only where the dim
moved (`_const_specs_dim_only`). A body subscript is the emitter's (whole package recompiled). A mention
in another class refuses only when `_const_nearest_declarer`'s `Super` walk resolves the name to the
edited class -- nearest declarer first, as the emitter's `cst` is built. `_const_admissible` over the 368
`Const` exports: **212 -> 287 admitted**, 81 refused (every one a descendant mention; 41 consts carry a
bracket outside a class-level `var`: 38 body subscripts, 3 parameter/local dims, 0 struct members).

| build (`tools/build.sh --target hybrid --emit --edit`, every stage PASS, nothing boots) | result |
|---|---|
| `StargateMenus/InGameScoreboard` `NumRows = 10` -> `11` (was refused by `Engine.u:xWeatherEffect`) | `StargateMenus.u` 285,884 -> **285,884** sha `de0ae1b4...`: `FillList` `2c 0a` -> `2c 0b`, `Const` `"10"` -> `"11"`, `ScriptText`; 17 identical + 1 expected; `Engine.u` identical; reverse returns the shipped `773c6f97...` |
| `StargateMenus/VirtualKeyboardPanel` `kShift = 1` -> `2` | 4 exports: `KeyboardOnClick` 374 -> **375**, `ShiftKey` 42 -> **43**, `Const`, `ScriptText` (2 payloads resized) |
| `StargateVehicles/AlkeshBomber` `ALKESH_NUMENGINES = 4` -> `5` | sha `d4903863...` twice: `Engines`, `EngineBone` and the local `EngineRelativeRotation` `ArrayDim` 4 -> 5, 3 bodies, `Const`, `ScriptText`; reverse returns the shipped `e7a9540e...` |
| `Engine/XBoxPlayerInput` `MaxFilterEntries = 4` -> `5` | `Engine.u` 3,090,635 sha `355a2150...`: both parameter `filter` records `ArrayDim` 4 -> 5, 2 vars, `FilterOutput` body, `Const`, `ScriptText`; 3,842 payloads, 0 refused, 17 identical + 1 expected |

**What it does not prove.** Nothing boots. A descendant mention (81 exports) still refuses -- the cascade is
not written; a `const` declaration added or removed is a record-set edit (`--add`/`--drop`); an
expression-valued const has no byte oracle; no struct-member dimension exists to exercise that refusal.
*(Corrected in the closing section: the cascade is written and a `const` declaration drops and adds; the 368
values are 354 number, 13 quoted, 1 vector and 0 expression-valued.)*

## A const value cascades to a descendant, and a `const` declaration drops and adds (measured 2026-12-21)

The section above left the 81 consts a descendant's chain resolves refused and a `const` declaration
unclaimed as a record-set edit. The cascade is written (`--const-cascade-plan` / `--const-cascade`,
`tools/build.sh` adds the mentioner packages to `--only`), and `--drop`/`--add PACKAGE/CLASS.const:NAME`
are the record-set edits: the `Const` export record carries `Flags` **0x70000 on 368 of 368** (not the modal
`0x70004`: `Enum`, `Struct`, `Function` and `State` are all 0x70004) and its payload
`[0][0][Next][length][raw right-hand side][NUL]`; the class chain holds a class's `Const`s in descending
declaration order (**62 of 62** classes with two or more). Mention census: 81 of 368 consts have a resolved
descendant mention, 243 mentioner rows over 10 packages, **572 body** sites and **1 var dimension**
(`StargateContent.StaffWeaponProjectile.NormalSpawnSound[MAX_SPAWN_SOUNDS]`), 0 parameter/local, 0
struct-member; the 368 values are 354 number, 13 quoted, 1 vector, **0 expression-valued**.

| build / round trip | result |
|---|---|
| `Engine/Projectile` `MAX_SPAWN_SOUNDS = 3 -> 4` (`build.sh --target hybrid --emit --edit`) | every stage PASS, manifest **16 identical + 2 expected**: `Engine.u` 3,090,635 sha `93043c5f...` (`Const` ` 3 -> 4`, `SpawnSound` dim 3 -> 4, `PostBeginPlay` `2c 03 -> 2c 04`, `ScriptText`; 19 pairs recomputed, unmoved), cascade package `StargateContent.u` 1,743,988 sha `c2b5db85...` (`NormalSpawnSound` dim 3 -> 4, `PlayNormalSpawnSound` `2c 03 -> 2c 04`) |
| `UWindow/UWindowWin95LookAndFeel.const:BRSIZEBORDER` round trip (the one const whose name is the table tail, 1,387 of 1,388) | 652,275 -> 652,204 -> 652,275, both directions byte-identical |
| `IpDrv/MasterServerUplink.const:MSUPROPNUM` (414 of 445), `enum:EServerToMaster` (324 of 445) | 0 payloads differ; 84 / 121 of 445 name rows move (the drop prunes the mid-table entry, the add appends it at the tail) |

**What it does not prove.** Nothing boots. A mid-table name's round trip differs by the name-table rotation;
a descendant mention in a parameter/local or struct-member dimension refuses by name (0 in the corpus); an
expression-valued const is refused (0 of 368); a cascade composed with a rename or a second edit in one run
is not measured. *(Corrected in the closing section: nine builds compose the cascade with a rename and with
a second edit, and three writer defects are fixed.)*

## A const cascade composes with a rename and a second edit in one run (measured 2026-12-21)

The section above left a cascade composed with a rename or a second edit in one run unmeasured. Nine builds
through `tools/build.sh --target hybrid --emit` (every stage PASS, nothing boots; the cascade edit is
`Engine/Projectile` `MAX_SPAWN_SOUNDS = 3 -> 4` unless named otherwise) compose it, and three writer defects
the compositions exposed are fixed:

- **two const edits in one run** -- `Engine/Projectile` plus `Stargateeffects/RingTransportEmitter`
  (`DEFAULT_HEIGHT 5000.0 -> 25000.0`): 3 packages expected / 15 identical, shas `93043c5f` / `c2b5db85` /
  `ea02f50a` equal to the single-edit builds; both consts in one class (`MAX_SPAWN_SOUNDS` and
  `MAX_IMPACT_SOUNDS` to 4): `Engine.u` `124edbdc`, one cascade row;
- **cascade + rename** -- of the const's own class (`Engine/Projectile` -> `ProjectileX`, 5 packages expected,
  `Engine.u` `98eb3c7d`), of an unrelated class with an import rename cascade (`Sharpeffects/SE_HOL_BurnLoop`,
  `StargateContent.u` `d0e1b54d`), and of the mentioner class itself (`StargateContent/StaffWeaponProjectile`,
  refused first by the cascade's own class lookup and `1,743,994` `3d52ad91` after the fix);
- **cascade + `--default-edit` + `--drop`/`--add`** -- `Engine.u` 3,090,579 `9f058544` with a var drop and a
  cascade-package default edit, 3,090,708 `a58d3aee` with a var add; two drops on one class (`c4d3bdaf`), and
  a drop + add on one class (`8e8327c0`, exports 17,980 -> 17,980) each refused before the fixes.

**What it does not prove.** Nothing boots; a mid-table name's round trip still differs by the name-table
rotation; expression-valued consts and struct-member or parameter/local dimension cascade rows remain
unmeasured negatives (0 in the corpus). *(Corrected in the closing section: a flag/group cascade through a
same-run rename now builds, and a rename that appends a shared name entry as the cascade row's own class is
measured.)* The composition builds, the three fixes (`cascade_class_export`, `tree_derived`, `exports_after`)
and the control re-runs are in `docs/COMPILE.md`.


## A cascade row on a class the same run renames writes at its shifted position (measured 2026-12-21)

The change loop now writes a flag or group cascade onto a descendant the same run also renames (its
declaration unchanged), and at the position a shared-name rename moves it to. Two writer defects were found
and fixed in `tools/uscript-package.py`: `plan_class_edits` skipped every edited class when making cascade
rows (pre-fix a rename + `noteditinlinenew` drop on `Engine/TexModifier`/`Engine/TexMatrix` refused with "the
inherited-word cascade is not written", and a rename + `config/hidecategories` on `Engine/Armor`/`Engine/Shield`
passed with Shield's closing group stale at `cfg='System'`), and the cascade loops wrote at the shipped census
position while a rename that appends a shared name entry had grown the Class payload front (+1 byte). Six
builds, every stage PASS, nothing boots: the five cascade/rename builds and a `--drop` of
`StargateVehicles/AlkeshBomber.const:ALKESH_NUMSUBPARTS` beside its own value edit (498,874 -> 498,792 sha
`a4834e59...`, equal to the drop-only control). Tables in `docs/COMPILE.md`; nothing here is a boot.


## An edited ancestor's declaration reaches a descendant the same run edits (measured 2026-12-21)

The previous section's remaining composition -- a class that both receives a cascade row and moves its own
declaration fields -- is written. `tools/uscript-package.py` takes the run's edited declarations
(`--decl-edits-out`/`--decl-edits`, `decl_edit_tables`) into `apply_class_flag_edits`,
`apply_class_group_edits` and `changed_flag_descendants`, so an edited ancestor's flag or closing-group
change reaches a descendant the same run edits. Pre-fix the flag composition refused at repack (`the
inherited-word cascade is not written`) and the group composition passed with `TexMatrix` left at
`cfg='System'` `cats=['Object','Material']` (`Engine.u` 3,090,782 sha `731f57dd...`); post-fix three builds
(`Engine.u`, every stage PASS, nothing boots) write `TexMatrix` `ClassFlags` 0x3052 (`3,090,630` sha
`5bfb62dd...`) and `cfg=sgprobecfg` `within=Actor` (`3,090,787` sha `8471f399...`), the cross-axis run
`3,090,782` sha `1e132da2...` repeated. Tables and the boundary are in `docs/COMPILE.md`.


## A mid-table name round trip closes (measured 2026-12-22)

The name table is a position like every other index: `--add` appending a pruned name at the tail rotated the
table, so a declaration whose name sits mid-table differed by that rotation when dropped and added back
(`docs/COMPILE.md` carries the rows). `tools/uscript-package.py`'s `renumber_names` moves the appended entry
back to its rank, renumbering every name-index site in both directions across a compact width; `relayout_blobs`
now takes the record-order layout seed as a map instead of writing it onto `pkg.exports` (whose offsets the
defaults walk slices `pkg.data` with -- `Core.u`'s `SimpleCommandlet` and `HelloWorldCommandlet` read as
unread), and `set_front_soft` relinks a chain through an operator declaration's front. `IpDrv`'s const and
enum round trips now close byte for byte (83,120 -> 83,055 -> 83,120 and 83,120 -> 82,909 -> 83,120), as do
`Core.Object`'s `RF_Standalone`/`MaxInt`/`EDetailMode` and the tail-name `UWindow` const; a class that
re-bases under an edited ancestor (`Engine/TexMatrix` extends `Modifier`, `Engine/TexModifier` drops
`noteditinlinenew`) builds with no cascade row and `TexMatrix` at its base-only control's flags. Still open:
`Core/Object.const:Pi` and `enum:ESheerAxis` do not close (`docs/COMPILE.md`; closed in the closing section: `Pi` closes with the operator-front read and `ESheerAxis` refuses by the `ByteProperty` that names it); nothing boots.

## An operator front moves with the table, a struct enum is located, and a stale emit dir is named (measured 2026-12-22)

`tools/uscript-package.py`'s two table passes (`relocate_records`, `renumber_after_removal`) read a named
front through `front_at`, whose name check refuses an operator `Function`'s sixth front value (its **symbol**'s
name index, not the record's): `front_any` reads those raw and remaps only `Super`/`Next`/`Children`.
`Core/Object.const:Pi`'s round trip, which differed by two bytes in `Not_PreBool`'s `Next`, now closes both ways
(**79,165 -> 79,077 -> 79,165**); so does `Core/Object.enum:EDetailMode`.

The `DoNo` difference the previous section left open was the `--emit-dir` (`$WORK/full-emit`, written
2026-12-15) carrying one residue body (`stargatemenus/MainMenu.InitComponent`, an older tree's `"Build: X"`
literal), not the writer: a fresh full emit has **0 residue rows** (11,690 rows) and `DoNo` closes
(**285,884 -> 285,782 -> 285,884**). `run_roundtrip` now names the emit dir's differing bodies before its table
(`emit_differing_bodies`) and in a failing row's note.

`enum_declaration_export` now finds an `Enum` whose `Outer` is a `Struct` the class declares (2 of 222:
`Core.Object.ESheerAxis`, `Engine.MultiPassMaterial.EOutputBlending`), and the drop takes that owner with its
head slot by kind (4 for a `Struct`, 3 for a `Class`). Both refuse by the `ByteProperty` that names them as its
type (`SheerAxis`, `ShaderOutputBlending`), which keeps the enum, instead of "carries no Enum export". The
311 const/enum declarations of `Engine.u` and `StargateGame.u` were not swept: one spec costs 75 s and 184 s
(the whole 590 would be about 9 hours at one writer run per spec). Nothing boots.


## The const/enum sweep closes on the corpus, and the writer's shape scan is indexed (measured 2026-12-22)

A compile loop has to take a declaration out and put it back, and the full population of declarations the
package writer can target that way was never swept: one spec cost 75-184 s and the 311 declarations of `Engine.u`
and `StargateGame.u` alone were about 9 hours. `tools/header-run.py`'s `shapes()` was the cost -- 140 s of 194 s
in a profile, re-scanning each class text once per exported name -- and the per-text index makes one round trip
**161.6 s -> 28.3 s** (6,845 class-function pairs compare identical to the old scan, 0 differences).

The sweep (`tools/uscript-package-sweep.py`, `make package-roundtrip-all`,
`inventory/package_roundtrip_all.csv`) then runs all **590** declarations in **12 min 11 s**: **368 of 368
`const`** and **24 of 222 `enum`** declarations drop and add back byte for byte both ways, **198 enums refuse in
two families** (144 named by a `ByteProperty` type reference -- a reference cascade the writer refuses by name --
and 54 declared inline on a `var`, where the drop targets the `var`), and **0 differ**. Nothing boots; the
rebuilt packages are the disc experiment's input.
