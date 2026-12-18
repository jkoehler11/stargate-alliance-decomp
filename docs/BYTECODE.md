# The bytecode tables, read from the engine's own script walker

`PLAN.md` 3.7 asks for a disassembler and a comparator. The comparator needs a compiler (3.6); the disassembler
needs one thing: how many operand bytes each opcode has. That answer is in the image, not in a UE2 document — the
engine validates a script by walking it token by token and asserting `"Script serialization mismatch: Got %i,
expected %i"`, so the walk is the format. This page is that walk, transcribed, and it is generated from
`inventory/opcode_table.csv`.

    make opcode-table                                  # needs the dump; rewrites the CSV
    python3 tools/opcode-table.py --show               # the group table, printed
    python3 tools/opcode-table.py --check              # what `make ci` runs, no image needed
    python3 tools/uscript-dis.py --hex 040b47          # the disassembler that consumes it

## Two tables, not one

The walker is `0x000398e0` (1,373 bytes, `UnClass.cpp`) — the vtable `+0xa0` slot of `Struct`, `Function` and
`Class` (`docs/NATIVE_VM.md`). After reading one opcode byte it dispatches through **both** of these:

    0x000399f7  movzx ebp,BYTE PTR [ebp+0x39ec0]     ; opcode -> group   (72 bytes, opcodes 0x00..0x47)
    0x000399fe  jmp   DWORD PTR [ebp*4+0x39e44]      ; group  -> handler (31 entries)

* the **jump table** at `0x39e44` has **31 entries**, every target inside the walker (`0x399a7..0x39e38`);
* the **byte map** at `0x39ec0` covers **opcodes `0x00..0x47`** and its 72 values are all `< 31` — every opcode
  names a group, every group is named at least once. The two tables are adjacent: `0x39e44 + 31*4 == 0x39ec0`.

**This corrects the previous reading.** `inventory/opcode_dispatch.csv` (PR #88) reported "31 opcodes, `0x00..0x1e`,
one handler each", found by reading the jump table and stopping at the first entry that left the walker. The count of
31 was right — it is the count of *groups* — but the indices in that file are group numbers, not opcodes: opcode
`0x47` is group 5, and group 30 alone covers eleven opcodes, all of which the walker rejects. Reading the table as
opcode-indexed makes `0x1f..0x47` look unmapped when they are exactly what the byte map is for.

Above `0x47` there is no table entry, so the walker's two range checks handle everything else:

| opcodes | rule |
|---|---|
| `0x00..0x47` | through the byte map and the jump table |
| `0x48..0x5f` | the bad-token group (`cmp ebp,0x47` / `ja` before the table lookup) |
| `0x60..0x6f` | one operand byte, then a nested walk until `0x16` (EX_EndFunctionParms) |
| `0x70..0xff` | no operand byte, then the same nested walk |

## The groups

| group | handler | opcodes | operand stream | UELib token |
|---|---|---|---|---|
| 0 | `0x00039c0e` | 00 01 02 20 29 | `bytes:4` | LocalVariable, InstanceVariable, DefaultVariable, ObjectConst, NativeParm |
| 1 | `0x00039dec` | 04 | `expr` | Return |
| 2 | `0x00039d12` | 05 | `bytes:1,expr` | Switch |
| 3 | `0x00039a14` | 06 | `bytes:2` | Jump |
| 4 | `0x00039cce` | 07 | `bytes:2,expr` | JumpIfNot |
| 5 | `0x00039e38` | 08 0b 16 17 25 26 27 28 2a 2d 30 31 47 | `—` | Stop, Nothing, EndFunctionParms, Self, IntZero, IntOne, True, False, NoObject, BoolVariable, IteratorPop, IteratorNext, EndOfScript |
| 6 | `0x00039d98` | 09 18 | `bytes:2,expr` | Assert, Skip |
| 7 | `0x00039d26` | 0a | `case` | Case |
| 8 | `0x00039d4e` | 0c | `labeltable` | LabelTable |
| 9 | `0x000399a7` | 0d 0e 37 | `expr` | GotoLabel, EatString, DynamicArrayLength |
| 10 | `0x00039b55` | 0f 10 14 1a 45 | `expr,expr` | Let, DynamicArrayElement, LetBool, ArrayElement, LetDelegate |
| 11 | `0x00039b3d` | 11 | `expr,expr,expr,expr` | New |
| 12 | `0x00039af0` | 12 19 | `expr,bytes:3,expr` | ClassContext, Context |
| 13 | `0x00039de1` | 13 2e 36 | `bytes:4,expr` | MetaClassCast, DynamicCast, StructMember |
| 14 | `0x00039a9b` | 1b 38 | `bytes:4,parms` | VirtualFunction, GlobalFunction |
| 15 | `0x00039a70` | 1c | `bytes:4,parms` | FinalFunction |
| 16 | `0x00039b79` | 1d | `bytes:4` | IntConst |
| 17 | `0x00039b96` | 1e | `bytes:4` | FloatConst |
| 18 | `0x00039bb3` | 1f | `str` | StringConst |
| 19 | `0x00039e04` | 21 44 | `bytes:4` | NameConst, DelegateProperty |
| 20 | `0x00039c29` | 22 | `bytes:12` | RotationConst |
| 21 | `0x00039c6e` | 23 | `bytes:12` | VectorConst |
| 22 | `0x00039cb3` | 24 2c | `bytes:1` | ByteConst, IntConstByte |
| 23 | `0x00039ce4` | 2f | `expr,bytes:2` | Iterator |
| 24 | `0x00039dc1` | 32 33 | `bytes:4,expr,expr` | StructCmpEq, StructCmpNe |
| 25 | `0x00039be0` | 34 | `utf16` | UnicodeStringConst |
| 26 | `0x00039a05` | 39 | `bytes:1,expr` | PrimitiveCast |
| 27 | `0x00039b49` | 40 41 | `expr,expr,expr` | DynamicArrayInsert, DynamicArrayRemove |
| 28 | `0x00039a1a` | 42 | `bytes:13` | DebugInfo |
| 29 | `0x00039ac1` | 43 | `bytes:4,expr` | DelegateFunction |
| 30 | `0x00039e1f` | 03 15 2b 35 3a 3b 3c 3d 3e 3f 46 | `bad-token` | BadToken, LineNumber, RangeConst, ReturnNothing, DelegateCmpEq, DelegateCmpNe, DelegateFunctionCmpEq, DelegateFunctionCmpNe, EmptyDelegate |

Eleven of the 72 mapped opcodes land on group 30, the handler that logs `"Bad expr token %02x"` and returns, and 24
more (`0x48..0x5f`) reach it by range: **35 of 256 opcodes are refused**. Group 5 is the other extreme: thirteen
opcodes with no operands at all, handled by a bare `return` of the opcode.

## How a pattern was read

Each group's pattern is transcribed from its own handler body, and the handler address is in the CSV so the
instructions can be re-read (`ExportAt.java` or any disassembler on the image). Two things carry the widths:

* the **archive primitives** the handler calls — `0x00037040` writes one byte, `0x00037080` two, `0x00037110` four
  (`docs/NATIVE_VM.md`), `0x00037170` a float32; references go through archive vtable `+0x18` (object) and `+0x1c`
  (name), each consuming four bytes of the script;
* the **position increments** on the walk's own cursor (`[esi]`/`esi`), which is what the disassembler copies.

The cursor walks the object's script buffer — `+0x48` bytes, `+0x4c` length — which is the same pair the interpreter
executes, so these advances are the stored bytecode's operand widths and not a property of some other encoding.

Three terminators are part of the format and are encoded as pattern items rather than plain counts: a parameter list
ends at `0x16`, a case list ends at a `0xffff` value, and a label table ends on the None name (a zero name index). Strings are
NUL-terminated (ANSI for `0x1f`, UTF-16 for `0x34`), so their length is data, not a field.

## Cross-check against the reference reader

`tools/uelib` (pinned `8236c39`) states the same mapping independently, for the whole UE2 family
(`src/Branch/DefaultEngineBranch.cs::BuildTokenMap`), and the two agree on most of the table. The agreements worth
naming, because they were not used to build it: `0x11 New` has **four** children (UELib's `NewToken` reads Outer,
Name, Flags, Class), `0x2f Iterator` is an expression then a code offset (**the wide position of the `IteratorPop`** -- the operand follows the iterator's call, and a `foreach`'s `break` is a `Jump` to the same word: `Pickup.CheckTouching`'s `2f 61 33 20 01 00 70 3d 16 1c 00`), `0x42 DebugInfo` is three int32s then a
byte, `0x40`/`0x41` are three children each, and `0x47 EndOfScript` has none — which is why every payload's epilogue
ends with it.

The disagreements are the interesting part, and they are all the same shape: tokens UELib knows and this build's
walker refuses.

| opcode | UELib (UE2 path) | this image |
|---|---|---|
| `0x15` | `LineNumber` — "attested in UE2 builds … but not in any UE1 or UE2.5 builds" | rejected: no line-number token |
| `0x35` | `RangeConst`, only when `Build == UE2` | rejected, so this build is not that generation |
| `0x3a` | `ReturnNothing` | rejected — and its payloads end `04 0b 47`, not `3a` |
| `0x3b..0x3f` | `DelegateCmpEq`, `DelegateCmpNe`, `DelegateFunctionCmpEq`, `DelegateFunctionCmpNe`, `EmptyDelegate` | all rejected: the walker has no delegate tokens |
| `0x46` | `BadToken` | rejected too |

So the table describes a UE2.5-era build without delegates and without per-line debug tokens — which is consistent
with the payload epilogue below and is the first *format-level* statement about which branch of the compiler
produced these packages.

## The disassembler

`tools/uscript-dis.py` applies the CSV and prints the token tree. It refuses rather than guessing: an opcode the
walk would reject, a string that is not NUL-terminated, a parameter list that never reaches `0x16`, or an operand
that runs off the end all end the run with the offset and the reason, the same way the walker's own assert would.

    $ python3 tools/uscript-dis.py --hex 040b47
    0000  Return                                        2 byte(s)
      0001  Nothing                                       1 byte(s)
    0002  EndOfScript                                   1 byte(s)
    2 token(s), 3 byte(s)

That three-byte stream is not a contrived example: it is the tail of most shipped functions (see U13 below), which is
why it is the first self-test. `make ci` runs `--selftest` — eleven streams that must split and four that must be
refused — so a change to the table that breaks a width fails the gate instead of silently disagreeing with the
engine.

## The payload's tail, from `UFunction::Serialize`

`UFunction::Serialize` is `0x00039f10` (283 bytes), and its whole serialized tail is readable from the body. It calls
`UStruct::Serialize` first (`0x000392b0`), then writes, **version-gated on the archive version field**:

| in the payload | field | gate |
|---|---|---|
| `u16` | `+0x84` (the native token) | always |
| `u8` | `+0x88` (operator precedence) | always |
| `u32` | `+0x80` — `FunctionFlags` | always |
| `u16` | `+0x86` — `RepOffset` | only when `FunctionFlags & 0x40` (Net) |

and the build's version is **130**, so the three gates written as `if (Arch.Version < 0x40) write …` — `paramsSize`
(`+0x8a`), `paramsCount` (`+0x89`) and `returnValueOffset` (`+0x8c`) — **never fire**: those fields are *computed at
load* by walking the `Children` chain (the loop at the end of the body), not stored. That is why a `UFunction`
payload here ends in **7 bytes**, or **9** for a network function, and it is the same gate UELib's reader applies
(`PackageObjectLegacyVersion.Release64 = 64`), so its field list agrees with the image for this build.

Measured over `Engine.u`'s 3,842 `Function` payloads (`python3 tools/uscript-dis.py --payloads System/Engine.u`):

* the script's epilogue — `04 0b` (`Return`, `Nothing`) plus `47`, the `'G'` marker `UStruct::Serialize` appends to
  a script it stores uncompressed — sits at `payload_end-10..end-8` in **3,197** payloads, and in **0** of those is
  the `Net` flag set;
* it sits at `payload_end-12..end-10` in **201**, and in **all 201** the `Net` flag *is* set, i.e. the two extra
  bytes are exactly the `RepOffset` the body writes;
* **444** payloads carry the epilogue at neither position (next section);
* `FunctionFlags` at `payload_end-4` equals `inventory/natives.csv`'s `function_flags` for **439 of the 444**
  exports joinable by (class, function) — the field is identified by content, not by position alone.

**And every field in the tail is now checked by content, not just by position.** `--payloads` takes a dump
directory and compares the `u16` at `payload_end-7` (`payload_end-9` when `Net`) with the index the *script*
declares (`native(1234)`), from `inventory/natives.csv`'s `native_token`: over all 18 packages (12,472 `Function`
payloads, 797 joinable) the token equals the declared index in **791**, 5 carry a token where the script declares
none and 1 the other way — **0 disagree in both**. `FunctionFlags` matches in **790 of 797**. That is what makes
`u16` `NativeToken` + `u8` `OperPrecedence` a measurement rather than a reading of the body: the value is the same
number in two unrelated places.

    $ python3 tools/uscript-dis.py --payloads System      # per package, then the corpus totals
    package                fn   join  flags  token   tr7   tr9  none    hdr  size16 walk16  sized
    ...
    TOTAL               12472    797    790    791 11379   337   756  11687     672   1975    674

The epilogue counts move slightly with the corpus: **11,379** payloads carry it 7 bytes from the end, **337** 9
because they are Net functions, and **756** carry it at neither position. That last population was a reading
-- "the native/scriptless functions" -- until `tools/function-no-script.py` asked each payload for its own
`FunctionFlags`: every one of the 756 is accounted for there, and the block below is that measurement rather
than a join against a name list. What the tail does *not* give is where the script
starts, because the header in front of it serialises object references and a name whose widths differ per payload.

<!-- generated:function-no-script -->
**The scriptless population is the native one, and the payload says so itself**: 783 of the 785 payloads `uscript-dis.locate()` places no script in set `FUNC_Native` in their own tail's `FunctionFlags`, 672 are bound to a native body by `inventory/native_bodies.csv`, and the 113 with no body row are the operator natives (`104 in Core, 8 in Engine, 1 in StargateGame`) whose names the source never spells as functions.

The 2 that do not set it are `Operator` (`0x1000`) payloads without the native bit -- a compiled operator body, which `uscript-dis.locate()` refuses because its sixth front value names the operator symbol (`==`) rather than the export's name.

112 of the 785 carry `Operator` (`0x1000`) in the same word, so the body-less population (113 rows) and the operator bit name the same set to within 1 row -- the cross-check that the split is the operators, not an artifact of the body map.

| measure | answer |
|---|---|
| `Function` payloads over 16 packages | **12472** |
| with no located script epilogue (`uscript-dis.locate()` refuses them) | **785** (6.3%) |
| of those, `FUNC_Native` set in the tail's `FunctionFlags` | **783 of 785** |
| of those, bound to a native body by `inventory/native_bodies.csv` | **672** |
| bodied natives whose own flags lack the native bit | **0** |

The flag words the scriptless population ends with, most common first:

| `FunctionFlags` | payloads | bits |
|---|---|---|
| `0x00020401` | 376 | 0x1:Final;0x400:Native;0x20000:Public; |
| `0x00020400` | 118 | 0x400:Native;0x20000:Public; |
| `0x00023401` | 101 | 0x1:Final;0x400:Native;0x1000:Operator;0x2000:Static;0x20000:Public; |
| `0x00022401` | 80 | 0x1:Final;0x400:Native;0x2000:Static;0x20000:Public; |
| `0x00022501` | 24 | 0x1:Final;0x100:Simulated;0x400:Native;0x2000:Static;0x20000:Public; |
| `0x00020501` | 17 | 0x1:Final;0x100:Simulated;0x400:Native;0x20000:Public; |
| `0x00020405` | 15 | 0x1:Final;0x4:Iterator;0x400:Native;0x20000:Public; |
| `0x00020500` | 15 | 0x100:Simulated;0x400:Native;0x20000:Public; |
| `0x00020409` | 10 | 0x1:Final;0x8:Latent;0x400:Native;0x20000:Public; |
| `0x00023411` | 9 | 0x1:Final;0x10:PreOperator;0x400:Native;0x1000:Operator;0x2000:Static;0x20000:Public; |
| `0x00020c00` | 5 | 0x400:Native;0x800:Event;0x20000:Public; |
| `0x00022400` | 3 | 0x400:Native;0x2000:Static;0x20000:Public; |
| `0x00040401` | 3 | 0x1:Final;0x400:Native;0x40000:Private; |
| `0x00023003` | 2 | 0x1:Final;0x1000:Operator;0x2000:Static;0x20000:Public;0x2:unknown; |
| `0x00040cc0` | 2 | 0x40:Net;0x80:NetReliable;0x400:Native;0x800:Event;0x40000:Private; |
| `0x00020d40` | 1 | 0x40:Net;0x100:Simulated;0x400:Native;0x800:Event;0x20000:Public; |
| `0x00020cc0` | 1 | 0x40:Net;0x80:NetReliable;0x400:Native;0x800:Event;0x20000:Public; |
| `0x00020c40` | 1 | 0x40:Net;0x400:Native;0x800:Event;0x20000:Public; |
| `0x00020c01` | 1 | 0x1:Final;0x400:Native;0x800:Event;0x20000:Public; |
| `0x00022405` | 1 | 0x1:Final;0x4:Iterator;0x400:Native;0x2000:Static;0x20000:Public; |

Per package:

| package | payloads | no epilogue | native bit | in native bodies |
|---|---|---|---|---|
| `AmbientCreatures` | 97 | 0 | 0 | 0 |
| `Core` | 214 | 195 | 195 | 91 |
| `Editor` | 37 | 14 | 14 | 14 |
| `Engine` | 3842 | 446 | 444 | 438 |
| `GUI` | 800 | 81 | 81 | 81 |
| `GamePlay` | 382 | 0 | 0 | 0 |
| `IpDrv` | 111 | 28 | 28 | 28 |
| `Sharpeffects` | 40 | 0 | 0 | 0 |
| `StargateContent` | 1834 | 0 | 0 | 0 |
| `StargateGame` | 3273 | 17 | 17 | 16 |
| `StargateMenus` | 334 | 0 | 0 | 0 |
| `StargateVehicles` | 549 | 4 | 4 | 4 |
| `Stargateeffects` | 58 | 0 | 0 | 0 |
| `UDebugMenu` | 157 | 0 | 0 | 0 |
| `UPreview` | 13 | 0 | 0 | 0 |
| `UWindow` | 731 | 0 | 0 | 0 |

**1 package(s) hold a payload with no located script whose own flags omit the native bit** -- `Engine` (2 of its 446 without the native bit) -- and 2 of those 2 are `Operator` payloads without the native bit (a compiled body whose front names the symbol, which `locate()` refuses at the front), so the flag does not contradict the split.

Census: corpus 16 package(s) with Function exports.
<!-- /generated:function-no-script -->

## Where the script starts, anchored on the shipped source

The start is `name_end + 16`, and the two readings that used to support it are weaker than they read. `--start-scan`
walks from **every** delta between `name_end+8` and `name_end+40` and counts the ones whose walk lands exactly on the
epilogue: over `Engine.u` the clean share is **99.3% at +14, 99.2% at +16, 87.1% at +11, 79.3% at +13** and still 73%
at +30 — most opcodes are one byte, so a garbage stream consumes the payload exactly and "the walk reaches the
epilogue" is true almost wherever it starts. That reading therefore counts the opcode table's coverage; it does not
locate the script, and the same is true of any count of payloads that "walk from +16" (3,328 of them).

The anchor that discriminates is content. A `Function` export's class ships its `ScriptText`, so a body whose
first statement is `return true;`, `return false;`, `return;`, `return 0;` or `return 1;` fixes its first opcode
bytes. `--start-anchor` walks no tokens: it asks which `name_end + delta` in `+lo..+hi` carries those bytes, and only
then whether the walk from there reaches the epilogue.

**Five rules decide the bytes, and all are load-bearing (measured 2026-11-12).** The first is *which body* the
payload is: a `Function` export names its owner only through its `Outer`, so the anchor is keyed by
(class, function) — and, when that owner is a `State`, by (class, state, function), because a state's body is its
own and the class-level declaration is not evidence for it. That second case is reachable: the class's `ScriptText`
carries the `state <name> { ... }` block, and reading it anchors **83** state-owned payloads, all 83 at +16 and
all 83 walking. Keyed by the function name alone, by contrast, one class's `Destroyed` declaration anchored every
same-named export in the package — `Engine.u` alone exports it from dozens of classes — and those payloads were then
searched for bytes their own source never contained: that mispairing, not the header, is what an earlier pass counted
as 422 unmatched payloads. The third rule is the declaration's **return type**, which chooses the literal: a function
declared with no return type writes `return <expr>;` as a bare `Return Nothing` (`04 0b`, the value dropped — 69 of
the 104 payloads a type-blind table missed), a `float` function writes `04 1e` plus the float (`04 1e 00 00 80 3f`
for `return 1;`), a `byte` function `04 24` plus the byte, and only `bool`/`int` bodies reach `04 25`/`04 26` for 0/1
and `04 27`/`04 28` for true/false. A return type with no measured rule (`vector`, `rotator`, a struct, an array) is
left unanchored rather than guessed, so the denominator stays honest. The fourth is that **a state's body is not part
of the class-level text, and reading it as one is what the last twelve residues were.** The class-level pass ran the
declaration regex over the whole `ScriptText`, which also matches every function declared inside a `state { … }`
block. When the class's own declaration is not an anchor — `Engine.u`'s `Weapon.IsFiring` is `return ((Instigator !=
None) && …)` — the *state's* `return true;` became the class-level expectation, and the class-owned export was then
searched for bytes only the state's body contains. Blanking the state spans before that pass (same length, newlines
kept, so every offset stays valid for `first_statement_kind`) is what fixes it, and the spans are
`class-text-bodies.state_declarations`' — the one header rule (UNKNOWNS U24). It reads **554** state blocks on this
build where the pattern the tool used to carry read **526**: that pattern wanted the `{` immediately after the name,
so every `state X extends Y` header was invisible, and a function declared inside one was read a second time at class
level. The corpus now measures **471 anchored payloads, all 471 at +16 and all 471 walking, 83 state-owned, 0
declarations dropped as doubled**, against **466 / 466 / 80 / 2** for the local pattern — and the two it dropped are
named, because a key dropped as doubled loses its payload: `Engine.Mover.SelfTriggered`, declared class-level and
again inside `state() TriggerOpenTimed extends OpenTimedMover`, and
`StargateContent.HaakenWeaponShield.IsReady`, class-level and again inside `state Downed extends Idle`. Two of the
five payloads the rule recovers are those two exports, which the local read never anchored at all; the other three
are state-owned bodies in a block it could not see.

The fifth rule closes the population: **a declaration with no body is not an anchor, and its payload is a prediction.**
82 declarations are `native` or state-implemented stubs — `function bool CanMultiJump();`, whose body lives in a state
or in native code — and since the body finder takes the first `{` after the parameter list, each was paired with the
*next* function's body. That pairing is also what kept the last four residues alive: the borrowed literal never
matched, while the payload's `04 0b 47` is exactly what a bodiless declaration compiles to. Excluding the stub and
checking its payload instead gives **82 of 82 empty**, and it removes 74 payloads that had been counted as anchored on
a borrowed `return;` — the `04 0b` anchored opcodes fall from 81 to 11. A key declared both `native` and with a body
(`Weapon.GetErrorVec`, `Weapon.GetFireStart`) is filed under the bodied declaration, the only one that could have
produced a script; a key declared twice *with* bodies is still dropped rather than guessed.

**An `if (` or `assert (` anchor is invalid and this tool no longer takes one.** This compiler evaluates the
condition first and emits the conditional jump behind it, so `07`/`09` are not the body's first byte; with those two
patterns in the list the anchored population was 2,474 payloads and **597 of the 716 that matched at no delta did not
carry the expected byte anywhere in the payload** — the signature of a wrong anchor, not of a wrong header (a later
run measured 31 payloads with the byte one byte *before* the name's end, i.e. inside the header's own encoded part).

    $ python3 tools/uscript-dis.py --start-anchor System --lists 20
    System: 466 anchored payloads (ScriptText fixes the first opcode) of 466 with a located epilogue
      anchored opcodes: {'0428': 232, '0427': 186, '0425': 19, '040b': 11, '041e00000000': 10,
                         '042400': 6, '041e0000803f': 1, '0426': 1}
      by owner: 386 class function(s), 80 owned by a State
      not anchored: 2 declaration(s) made twice under one key, 0 whose return type has no measured rule,
                    82 with no body at all
      a declaration with no body must compile empty: 82 such payloads, 82 empty, 0 carrying a script
          +16   466 /  466   466 walk   <- the fixed run start_report assumes
          +18    10 /  466    10 walk
      peak delta +16 with 466 of 466 anchored payloads and 466 clean walks
      state-owned only: 80 anchored, 80 at +16 (80 walk), no match at any delta: 0
      no delta matched: 0; the same bytes at payload offset 0: 0
      dword at name_end+12 minus the script's length, over the payloads whose start is +16: {0: 464, 14: 1, 18: 1}
        equal in 464 of 466 (99.6%), and never negative: yes
      dropped, declared twice under one key (2):
        Engine.u     mover.selftriggered  x2  bool/true
        StargateContent.u haakenweaponshield.isready  x2  bool/false

**466 of 466** anchored payloads carry the expected bytes exactly at `name_end+16`, and **all 466** walk from there to
the epilogue; **no** payload carries them at no delta, **none** at payload offset 0, and `+18` is the only other delta
(10 second occurrences of the same bytes, not starts). A wrong start does not survive this test, because the bytes have
to be the ones the source wrote *and* the literal the declaration's own return type predicts.

What is off the population is named rather than smoothed, because a count is not actionable and the names are one read
away: `--lists N` prints each row with the bytes its declaration fixed, the bytes it carries at +16, whether those walk,
the dword at `name_end+12` against the script's length — and the three groups that are excluded instead of anchored.

**2** declarations are made twice with bodies in one class (`Mover.SelfTriggered`, `HaakenWeaponShield.IsReady`) and
are dropped rather than guessed. **82** have no body at all: `native` declarations and `function Foo();` stubs whose
implementation lives in a state, which is why their payload is an empty script — and that is checked, not assumed
(**82 of 82 empty, 0 carrying a script**). The four "empty body" payloads an earlier pass listed as a residue are in
this group, and their `04 0b 47` was the compiler being right. The dword at `name_end+12` is the script's length in
**464 of the 466** rows whose start is +16 (residues 14 and 18) — a statement about the trivial `return` bodies this
population is made of: corpus-wide the same dword is *larger* than the script far more often than it is equal, so
the field is equal here only because these bodies have no operand to widen -- it is identified below, "The dword
before the script is its size in memory".

**Every declaration in the corpus is accounted for, and the missing literal rules are not exercised.** The tool
prints the accounting beside the peak delta: **466 anchored, 2 declared twice under one key, 82 with no body, and 0
unanchored payloads carrying a script** (`--start-anchor System --lists 100`). The last of those lines exists for this
claim — a row there is a declaration whose return type has no rule *and* whose payload holds a script, i.e. a literal
to measure — and it is empty over all 16 packages that ship bytecode. So the `vector`/`rotator`/`struct`/`array`
literal encodings an earlier note named as the next rule are not needed for any shipped body: the declarations that
named those types are bodiless stubs (`Weapon.UpdateLeadLag` `rotator/zero`, `VoiceChatReplicationInfo`'s
`GetChannels`/`GetPublicChannels`/`GetPlayerChannels` `array<voicechatroom>/false`, its
`GetPublicChannelCount`/`GetPlayerChannelCount` `int/false`, `BotEnemy.SquadCoverRequest` `esquadcover/false`), and
the tenth row, `vector/zero`, appears in neither residue. A rule measured from those bodies would have been measured
from nothing, which is why the check to run before measuring one is **count the population that would exercise it**.

## The dword before the script is its size in memory (U13, 2026-11-12)

`python3 tools/uscript-dis.py --sizefield System` closes the fourth word of the fixed run. It is **the script's size
with every compact index operand widened to four bytes**, i.e. `len(script) + sum(4 - width)` over the script's own
index operands:

    System: 11687 payload(s) with a located epilogue, 11608 walked
      dword@name_end+12 == the script with every index widened to 4 bytes: 11565 of 11608 (99.63%)
      dword@name_end+12 == the stored script length: 2141 of 11608 (18.44%)

The reading is not a guess about the field but a consequence of a measured one: the loader widens exactly those
operands on the way into memory (the note above `operand_spans`: `StargateHUD.DrawOrderTarget`'s log call is `b8 2a`
in the package and `a0 1e 26 01` in the guest), so a size the compiler wrote *before* that widening is larger than
the stored script by three bytes per one-byte index and two per two-byte one. That is why the difference tracks the
script's index widths rather than its length — and why the anchored population's trivial `return` bodies, which have
no operands to widen at all, are exactly where the two coincide (464 of the 466).

Three consequences, and two things not to redo:

* **It is not a locator, and there is no length field to find in front of a script.** Only 18.45% of payloads carry
  the stored length there, and the loader reads the payload's `SerialSize` anyway.
* **It is a check on an extent.** Any candidate end for a script must satisfy the identity — a second test beside
  "the walk reaches the epilogue", and the only one that does not depend on the opcode table. It is what a rebuild
  (3.8) can score a compiled script against.
* **The residue is 43 payloads of 11,608** -- it was 117 of 11,602 until the `0x43` row below was corrected, and
  that one correction took the `+4` mode with it. What remains is `-3` (14 rows, one index the loader does not
  widen), small `±1..±10` differences, and three payloads whose dword is in the millions (the header decode is
  ambiguous there, not a different field). **No single operand class explains the rest**: every pattern item's
  count per residue row is tabulated against the difference, and no class times any small coefficient fits.
  `--sizefield --lists N` names each row with the widths of its index operands for the session that wants to
  chase one.
* **`--diverge` then asks each residue row where its difference could start, and 24 of the 43 have no first
  operand.** Every span of every residue row is tried as *the* explanation -- an `index` operand the compiler did not
  widen (it moves the prediction by `-(4 - width)`) or a `fixed` operand whose bytes decode as a compact index of
  exactly its own width (it moves it by `+(4 - width)` without moving the walk). Re-run against the corrected table:
  **9 rows have exactly one such operand, 10 have several, and 24 have none anywhere in the script**
  (`index-not-widened` at ops `01` 92 sites, `00` 31, `1b` 9, `02` 3, `1c` 1; `fixed-is-index` at `39` 19, `2c` 10,
  `05` 4, `06` 2, `0a`/`07` 1 each). For the 24 the difference is accumulated over the row rather than owned by one
  operand: `-6` 4, `+5` 3, `-48`/`-4`/`-1`/`+1`/`+2`/`+4`/`+10` 1 each, `+7`/`+9` 2 each, plus the three
  million-scale rows.
* **A class of feature does not explain the rest either, and `case` values were never the `+4` mode.** The rule
  `dword - widened_length == k * count(feature)` was tested for every feature a row is made of -- 297 opcodes, operand
  widths and pattern items -- at every k 1..8 over all 11,608 walked rows: **2,376 rules, none exact**, the closest
  (`op:0d` x3) still leaving 42 rows. The `+4` rows it could not fit had **no `case` value at all**, while 58 *exact*
  rows do -- a u16 case widened to a u32 was dead rather than merely unlikely -- and the shape it kept pointing at
  (`op 43` x2) was real but counted at the wrong granularity: see the subsection below, which removes the whole mode
  with one table row.
* **The four "ambiguous header" rows are not a shifted read of the same dword.** `--diverge` also searches the
  44 bytes the header occupies for a dword equal to the prediction, at every byte offset: the three rows whose dword
  is above 10^6 (`InitializeParsers` at 11,665,408, `EnableShadows` 3,932,095, `CalcPathPoint` 7,798,660) and the
  fourth with a 261,119 difference carry **no such dword anywhere in the header** (the report prints `-` per row), so
  whatever those four payloads' `name_end+12` is, it is not this field read a few bytes off.

### The `+4` rows are one opcode's operand, measured in a guest (U13, 2026-11-12)

The rows whose dword sat four above the prediction had one thing in common that the feature census could not see,
because it counted *tokens* rather than the bytes inside one: **`0x43` `DelegateFunction`**. The table recorded its
reference as four fixed bytes (`bytes:4`), and in a guest it is **eight** -- two compact indices, each widened to a
four-byte slot. `tools/xemu/script-ram.py` is the read that settled it, on `Engine.u`'s `StreamPlaylist.AddStream`
(script 146, dword 200 against a predicted 196):

    $ python3 tools/xemu/script-ram.py RAMBIN --dump DUMP --pkg Engine.u --class StreamPlaylist --function AddStream
    Engine.u StreamPlaylist.AddStream: script 146 bytes, 25 index operand(s) by width {2: 25}
      model 196 bytes (script + 50 widening(s)); field at name_end+12 = 200, predicted 196, +4
      search: 134217728 byte(s) of RAM, 5-byte anchor; 0 copy(ies) at the model's length, 3 near miss(es)
        copy at 0x00cd84c0: 176 of 196 model byte(s) agree, then fixed of op43; epilogue at +197, so the copy is
          200 bytes (+4 the model)

* **The model matches for 176 bytes and then the copy is four longer.** The copy's first disagreement is the `0x43`
  token's reference: eight bytes in RAM where the file has four (`90 0d 42 01 d7 08 00 00` against `45 1b 7b 06`).
  Every byte after it matches the model again **shifted by exactly +4** and ends on the same epilogue, so the +4 is
  one token's operand and not an accumulation. The same copy is in three independent 128 MiB dumps -- `brk6` and
  `findtext4` at `0x00cd84c0`, `msg1` at `0x00cb84c0` (the heap shifted) -- so it is a load-time allocation, not one
  boot's leftover. **Counting tokens cannot see this**: the token sits in 82 payloads, and the rows that move are the
  ones whose two indices are both two bytes wide.
* **The file's four bytes are two compact indices**, `45 1b` (1733) and `7b 06` (443): each starts a two-byte index,
  and the compiler's own arithmetic is `146 + (4-2) + (4-2) = 200`, which is the field. The two slots in RAM do not
  hold those two numbers -- the first reads `0x01420d90`, above the image end, so a pointer, and the second `0x8d7` --
  so the loader resolves the reference as well as widening it; the **width** is what this question needed, and the
  corpus confirms it.
* **Correcting that one row collapses the mode.** With `0x43` as `index,index,expr`, the System directory gives
  **11,608 walked (was 11,602), 11,565 exact (was 11,485), 43 residue rows (was 117)**: ten of the eleven `+4` rows
  and the single `+8` are gone, six payloads the walker used to refuse now walk
  (`VotingReplicationInfoBase.SendCommand` and `.SendResponse`, `GUINumericEdit.EditOnChange`, and
  `ChapterSelectionPanel`/`GameModeSelectionPanel`/`ProfilePanel`'s `InternalOnChange`), and no payload got worse.
  `Engine.u` alone goes from 24 residue rows to 12.
* **The earlier feature rules were not wrong, they were counted at the wrong granularity.** `op 43` x2 was the
  *closest* of the 2,376 single-feature rules and left 70 rows, because one `DelegateFunction` adds **four** only
  when both its indices are two bytes wide. A rule over a token's *count* cannot express a rule about its *operand
  widths*, which is why the census kept pointing at `op 43` without ever fitting.

### The `-3` and `-6` rows are the same question in the other direction (U13, 2026-11-12)

With the `+4` mode gone the largest residue shape is `-3`: the dword is three *smaller* than
`len(script) + sum(4 - width)`, i.e. the model widens one operand that the guest does not. `script-ram.py` answers
these the same way, and on three rows the copy's own length is **exactly the field's number**:

    Engine.u StreamBase.ConvertToFileExtension         script 205  dword 207  predicted 210   copy at 0x00cd8b00: 208 of 210 bytes agree, epilogue at +204 -> 207 bytes
    Engine.u GameMessage.GetString                     script 400  dword 499  predicted 505   copy at 0x00d63400:  30 of 505 bytes agree, epilogue at +496 -> 499 bytes
    Engine.u TexOscillatorTriggered.Trigger            script 134  dword 174  predicted 180   copy at 0x00c2fc00: 114 of 180 bytes agree, epilogue at +171 -> 174 bytes

* **`Trigger` shows where the six bytes went, and they are two slots of one byte.** Around the disagreement the model
  has four wildcards, then `86 00`, then four more, then `39 3a`; the copy has `07 86 00 9b 39 3a` -- a **one-byte**
  slot on each side of the shared literal, i.e. `-3` twice. So the `-6` rows are two un-widened one-byte indices, and
  `-3` is one, which is what the difference distribution says without a guest (`-3` 14 rows, `-6` 4).
* **The opcode does not decide which indices widen.** In `ConvertToFileExtension` both un-widened candidates are
  `op00` `LocalVariable`, and one of that script's `LocalVariable` operands is four bytes in the copy (`6a59`) while
  the script's last one stays one byte. So "every compact index widens to four" is right for the corpus (99.63%) and
  wrong per slot: the loader's choice is not the token class, and this is the measurement that says so.
* **These rows are not a compiler-versus-loader disagreement at all.** The field counts `205 + 2 = 207`, the copy is
  207 bytes: the compiler and the loader agree, and it is the *model* that over-counts. That is the opposite of the
  `+4` rows, where the model was short and the table row was wrong -- worth keeping apart when either is quoted.

`--sizefield --lists` now names the owning class rather than the metaclass (`pkg.name(owner)`, not
`class_name_of(owner)`, which printed `Class` on all 400 rows) -- without it these three rows could not be looked up
at all, since a function name is not unique in a package.

### The field is exact in every copy found, and the gap is one or two one-byte slots (U13, 2026-11-12)

`--sizefield` left 43 residue rows. Reading them one at a time against six 128 MiB `pmemsave` images of a loaded
`M00` -- `script-ram.py --residue`, one line per row, `--slots` for the per-slot detail -- turns the shape into a
count: **13 rows have a guest copy that aligns span for span, and 10 of those copies are the field's own number.** In
every one of the 10 the difference between the model and the copy is *exactly* the slots the guest left at their file
width, so no row needs a second rule:

| package | class.function | field | narrow slot(s) |
|---|---|---:|---|
| `Engine.u` | `PlayerController.ServerJoinVoiceChannel` | 327 | 212 `op01` |
| `Engine.u` | `TexOscillatorTriggered.Trigger` | 174 | 86 `op00`, 89 `op00` |
| `Engine.u` | `TexPannerTriggered.Trigger` | 174 | 86 `op00`, 89 `op00` |
| `Engine.u` | `StreamBase.ConvertToFileExtension` | 207 | 202 `op00` |
| `Engine.u` | `LadderInfo.GetMatchInfo` | 196 | 110 `op00` |
| `GUI.u` | `GUIComponent.MenuStateChange` | 455 | 281 `op01` |
| `GUI.u` | `GUIMultiComponent.MapControls` | 952 | 507 `op02` |
| `GUI.u` | `GUIHorzList.InternalOnKeyEvent` | 222 | 135 `op00` |
| `StargateGame.u` | `WeaponZoomInteraction.KeyEvent` | 120 | 97 `op00` |
| `StargateGame.u` | `StargateWeapon.PlayFiring` | 464 | 183 `op00`, 186 `op01` |

* **13 narrow slots, every one at file width 1, and all on the three variable tokens**: `op00` `LocalVariable` 9,
  `op01` `InstanceVariable` 3, `op02` `DefaultVariable` 1. The widened slots in those same scripts are both widths
  (`2 -> 4` and `1 -> 4`), so "every compact index widens" is a corpus rule and not the loader's per-slot behaviour.
* **Neither the opcode nor the value decides.** `Trigger` has four one-byte slots: 36 and 41 (`op01`, indices 4 and
  14) are widened in the copy, 86 and 89 (`op00`, indices 7 and -27) are not. A one-byte index of 4 widens at offset
  36 of `WeaponZoomInteraction.KeyEvent` and stays at offset 202 of `ConvertToFileExtension`, so a small value is not
  the discriminator either -- the same negative the `-3` rows gave, now measured on the guest side instead of inferred
  from the field.
* **The million-scale rows are settled from the guest side.** Three of the 13 complete copies are *not* the field:
  `StreamPlaylistManager.InitializeParsers` (copy 183, field 11,665,408), `StargatePlayer.EnableShadows` (124 against
  7,798,784) and `SemektetMortarGun.CalcPathPoint` (65 against 3,932,160) -- and each copy is exactly the model's
  predicted length. So the body loads as the widening model predicts and `name_end+12` on those payloads is not this
  field at all, which is the `--diverge` "no such dword anywhere in the header" negative confirmed without another
  header scan.
* **The 30 rows that do not align are three different negatives.** Rows / complete copies / deepest alignment in
  spans, per package: `Engine.u` 12/6/212, `GUI.u` 5/3/505, `StargateGame.u` 5/3/252, `StargateVehicles.u` 1/1/36,
  `StargateMenus.u` 8/0/9, `UWindow.u` 7/0/10, `UDebugMenu.u` 2/0/5, and `GamePlay.u`, `IpDrv.u`,
  `StargateContent.u` 1/0/**0** each. The three at zero have no body of theirs in any of the six images -- not
  resident, a different negative from a divergence -- while the menu packages peak at 5-10 spans, the size of a wrong
  anchor, and `Engine.u`/`GUI.u` run hundreds of spans before stopping.
* **A seventh image, taken with the front-end menus open, moves neither number -- and the name pools say the reason is
  the anchor, not the package.** The 8 `StargateMenus.u` rows align to 9, 9, 0, 5, 5, 1, 1, 5 spans in it and the 7
  `UWindow.u` rows to 0, 10, 0, 5, 0, 0, 0: no complete copy, the same 5-10 span peak, so a menu-open image is not the
  missing witness. What it does answer is whether those bodies are there at all:
  `tools/xemu/resident-names.py RAMBIN --residue CSV` counts each row's **class name** in the image's `FNameEntry`
  pool (the wide name at `+0x0c`), and **41 of the 43 rows' class names are resident in it** -- the two that are not
  are `UDebugMenu.u`'s `UGraphParticlePage` and `UDebugMenuBar`, a package the shipped build never loads. So
  `GamePlay.u`, `IpDrv.u` and `StargateContent.u` -- the three packets this page called "not resident" -- do have
  their classes in the image, and the zero-span reading means the **anchor** found nothing, not that the body is
  missing.

* **`Actor.DisplayDebug` (+9, the largest row, 1,605 spans) stops at 212 spans, and the copy is longer there, not
  shorter.** The model and the copy agree for 455 bytes; the stop is at file offset `0x167`, an `op 1f` `str` token:

      file : 1f 70 00        1f 1f 20 52 45 4d 4f 54 45 20 52 4f 4c 45 20 00 16
      guest: 80 49 fe 00  70 00  80 49 fe 00  1f 20 52 45 4d 4f 54 45 20 52 ...

  so each of the two `op 1f` bytes of the file is four bytes in the copy -- the same value (`0x00fe4980`) both times --
  and the literal that follows is unchanged. (The literal is ` REMOTE ROLE `, `54 45`; a dump search for
  `REMOVE ROLE` finds nothing, which is how the wrong byte in the first version of this paragraph surfaced.)

  **The four bytes are a constant, and no per-token rule reproduces the copy.** Measured with the second model
  `script-ram.py` now carries (`op1f`: an `op 1f` opcode is four bytes, the literal after it unchanged, tried only
  where the strict model stops):

  * **Eight `StringConst`s sit inside the 455 bytes the strict model reproduces byte for byte** -- `TEST` (file
    0x16), ` DELETED (b` (0x5c), `ROLE ` (0xcf), `None` (0xe5), `DumbProxy` (0xfa), `SimulatedProxy` (0x114),
    `AutonomousProxy` (0x133), `Authority` (0x153) -- **and none of them is expanded.** The first two that are, are the
    pair at 0x167/0x16a, out of **83** `StringConst`s in the script.
  * **A rule keyed on the opcode desynchronises at the first literal that is not expanded**: widening every `op 1f`
    aligns 16 spans, 32 of the model's 3,486 bytes. Keying it on the preceding `0f 00` pair buys one more token
    (214 spans) and stops at the second of the two. The deciding property is **per literal**, and it is not the
    preceding token either.
  * **The four bytes are not that literal's address.** Both slots hold `0x00fe4980` -- two different literals, one
    value -- in **all six** dumps, 125 times in a 128 MiB image; `0x00fe4980` reads as zeros and pointers, not text;
    and the dword does not occur in `default.xbe` at all (0 matches), so it is a load-time heap address whose value is
    deterministic, not something the image names. `script-ram.py --slots` prints the stop and, when the second rule is
    what read the copy, every `op 1f` slot with its four bytes; `--residue` reports complete copies by rule, and the
    rule closes **0 of the 30 unaligned rows** (13 complete / 10 the field's own number, unchanged) because the wedge
    appears in exactly one of them.

  What would settle it is the handler rather than the payload: `GNatives[0x1f]` in a live table (`docs/NATIVE_VM.md`)
  decides whether the four-byte slot is read at all -- or a byte-diff over many more copies that correlates which
  literals expand inside one script.
  **The handler answers the first half of that: the four-byte slot is not read.** `GNatives[0x1f]` is
  `intUObjectexecStringConst` at `0x00047bf0` -- 69 bytes, listed in `docs/NATIVE_VM.md` from
  `tools/gnatives-body.py --slot 31`: it copies the literal at `FFrame::Code` through a `0x400`-capped helper into the
  result `FString` and then walks `Code` **one byte at a time** to the NUL. There is no count and no operand, and the
  executor reads the opcode as **one byte** (`0x48ce5` `movzx edx,[eax]`, `0x48cf5` `call [edx*4+0x6313e8]`), so at
  both stops the copy's `80 49 fe 00` is opcode `0x80` -- `GNatives[128]`, `execLeft` -- with three operand bytes
  behind it, and the literal that follows is not reachable through slot 31 from there. The `op1f` model is the right
  byte count and the wrong token: the copy holds a **replaced opcode** where the file has a one-byte one, which is also
  why the rule desynchronises at the next unexpanded literal and closes no row.



* **A content anchor places no residue row either, and it says why.** `script-ram.py --anchor-literal` derives a
  copy's start from a literal the script carries (`hit - model offset`) instead of from the model's prefix, so a
  rewritten prefix no longer hides a copy. Over the 43 residue rows against the four 128 MiB images still on disk it
  closes **0 of the 30 unaligned rows** (13 complete / 10 the field's own number, unchanged): **21 of the 30 carry no
  literal of 6+ bytes at all**, 6 of the 9 that do carry one that occurs **nowhere** in the four images -- three of the
  eight `StargateMenus.u` rows among them, so those scripts are absent rather than unmatchable -- and the three rows
  that do hit (`Actor.DisplayDebug` 45 candidate starts, `LadderInfo.UpdateLadders` 2,
  `CommandInterface.executeScriptCommand` 1) align 212/0/0 spans, exactly as far as the prefix search did. The *start*
  was never what those rows were missing.

* **Where a copy is placed, the anchor reads the script's first byte back from the guest.** `ServerJoinVoiceChannel`
  (327 bytes at `0x00d72000`) and `StargateWeapon.PlayFiring` (464 at `0x012dc700`) align **complete** from a literal,
  at the same start the prefix search found, and the 16 bytes in front of that start match the payload's header tail in
  **9 and 10 of 16 positions, never more than 2 from the right** -- so the export's header is not copied in front of
  the script, and the copy's first byte is the script's first byte: `name_end + 16`, confirmed from the guest side.
  `--anchor-literal` prints that read-back for whichever copy it places; `--residue --anchor-literal` retries every
  row the prefix could not place and prints each row's literal population and candidate-start count.

### The field is exact in all 11,687, and the last four rows were a decode that stopped one value short (2026-11-14)

The group-24 correction (the `StructCmpEq`/`StructCmpNe` operand above) left `--sizefield` four residue rows, and all
four dwords were **multiples of 65,536** -- 262,144 (`0x40000`), 3,932,160 (`0x3c0000`), 7,798,784 (`0x770000`) and
11,665,408 (`0xb20000`). That is what this field looks like when it is read **two bytes late**: the low u16 of the
read is zero and the high u16 is the size, which those four are -- 4, 60, 119 and 178.

The cause was not the format. `locate()`, the one six-value front read that `--baseline`, `--compare` and `--script`
use, requires the export's own name as the **sixth** value; these four payloads carry that name index as the fifth
*and* the sixth. `--sizefield` had kept a second copy of the decode (a loop of up to eight values stopping on the
**first** match), so on these four it stopped one value short, and both the field offset and the script start came out
two bytes early. The disassembly half had the right start, which is why the four walked while their field did not
match.

`locate()` now returns `(status, body, start, end, name_end, front)`, and `--sizefield` and `_payload_scripts` (the
`--diverge` row source) read the header through it instead of decoding it themselves. Read at the correct name end,
every one of the four is the prediction exactly:

| package | class.function | script | field at the correct name end | prediction |
|---|---|---:|---:|---:|
| `Engine.u` | `StreamPlaylistManager.InitializeParsers` | 126 | 178 | 178 |
| `StargateGame.u` | `StargatePlayer.EnableShadows` | 92 | 119 | 119 |
| `StargateVehicles.u` | `SemektetMortarGun.CalcPathPoint` | 48 | 60 | 60 |
| `UDebugMenu.u` | `UGraphParticlePage.Initialized` | 682 | 1,024 | 1,024 |

So the identity `dword@name_end+12 == len(script) + sum(4 - width)` holds on **11,687 of 11,687 payloads (100.00%)**
-- the counts above (43 rows, then 30 unaligned copies, then 13 complete) are the state before the group-24 row and
before this decode fix -- `inventory/matching_baseline.csv` regenerates **byte-identical** (the locator's own answers
never moved), and the report prints how many payloads carry the duplicated front name, so the shape is visible rather
than inferred. The lesson is the one the earlier refactor wrote down: **a second copy of a locator is a defect waiting
for the one payload shape it does not share**, and this copy survived the refactor that removed the first two.

## The shipped scripts, as disassembled

With the start at `name_end + 16` the disassembler runs on real functions rather than on hex literals:

    $ python3 tools/uscript-dis.py --script DUMP/System/Core.u Object BeginState
    Object.BeginState: payload 34 bytes, script 24..27 (3 bytes), header 24 bytes
      0000  Return                                        2 byte(s)
        0001  Nothing                                       1 byte(s)
      0002  EndOfScript                                   1 byte(s)

`--script PKG CLASS FUNCTION` prints the token tree with offsets, and `--usage` runs the whole corpus:

    $ python3 tools/uscript-dis.py --usage DUMP/System -o inventory
    11687 scripts with an epilogue, 11602 walk clean end to end
    op     name                         tokens  payloads
    0x47   EndOfScript                   11602     11602
    0x0b   Nothing                       14011     11562
    0x04   Return                        19124     11550
    0x16   EndFunctionParms              67459      8783
    0x01   InstanceVariable              67052      8215
    0x07   JumpIfNot                     17220      6038
    ...

**11,602 of the 11,687 scripted payloads walk clean end to end (99.3%)**, and the census over them covers **153
opcodes** — `inventory/opcode_usage.csv`, regenerated by `make opcode-usage`, sorted by opcode so a reader can look one
up while the console listing is sorted by use.

**What the 85 that still refuse are made of** (they were 4,022 before the operand correction): `LabelTable` (`0x0c`)
whose table does not terminate 16, then single opcodes hitting the walker's bad-token case — `0x52` 6, `0x54` 5,
`0x49` 5, `0x03` 4, `0x4c` 3, `0x2b` 3 — and 4 parameter lists ending on `0xff`. That is a per-opcode tail, not a rule,
and it is 0.7% of the corpus.

**Getting there was one table correction, not per-opcode work.** Five groups' handlers read an `int` and the table
recorded that as four fixed operand bytes; the payloads say the operand is the archive's **compact index** (bit 7 sign,
bit 6 continuation, six bits then seven per byte). With groups 0 (`LocalVariable`, `InstanceVariable`,
`DefaultVariable`, `ObjectConst`, `NativeParm`), 13 (`MetaClassCast`, `DynamicCast`, `StructMember`), 14
(`VirtualFunction`, `GlobalFunction`), 15 (`FinalFunction`) and 19 (`NameConst`, `DelegateProperty`) reading an index,
the corpus went from **3,444 to 11,602** scripts walking — +237%. The measurement that found it was per-opcode: hold
the table fixed, change one group to `index`, and count. Changing `0x03` alone, by contrast, rescues at most 75 of its
690 payloads, which is what a wrong width *there* would have looked like if the desync had been that token's fault.

## What the operands name

`--resolve` decodes every operand a rule calls an index and asks the package what the value lands on — an object (an
export or an import) or a row of the name table:

    $ python3 tools/uscript-dis.py --resolve DUMP/System
    11602 scripts walked clean; reference operands resolved against the package tables
      FinalFunction        5424 operands: Function 5424
      DynamicCast          4153 operands: Class 4153
      MetaClassCast         129 operands: Class 129
      ObjectConst          1449 operands: Class 1305, Texture 123
      InstanceVariable    67052 operands: ObjectProperty 29226, FloatProperty 9021, StructProperty 6889
      LocalVariable       58813 operands: ObjectProperty 22045, IntProperty 12373, StructProperty 7917
      StructMember         5039 operands: FloatProperty 1870, IntProperty 1556
      VirtualFunction     13398 operands: NAMES:a function in the package 10405, ObjectProperty 4370
      GlobalFunction        109 operands: NAMES:a function in the package 109
      NameConst            2849 operands: NAMES:a name 2094, ObjectProperty 936

**The same compact encoding indexes two different tables**, and only the opcode says which: the variable, cast and
final-call tokens carry an **object reference** (a `Function` 5,424 times out of 5,424, a `Class` 4,153 of 4,153, a
property for every variable token), while `VirtualFunction`, `GlobalFunction` and `NameConst` carry a **name-table
index** — 10,405 of the 13,398 virtual-call operands name a function the package declares, and all 109 global calls do.
A byte stream cannot make that distinction by width, which is why "which object a `0x13` cast names" sat unmeasured:
it is a different question per opcode, and the answer is a table.

## The opcodes above `0x5f` carry the native index itself

The table names nothing above `0x5f` (UELib stops there), so the walker only had a shape for them: `0x60..0x6f` take
one byte and then a parameter list, everything above `0x6f` a parameter list alone. That shape is a native call, and
the token *is* the native's index -- the number `GNatives` is indexed by, with no arithmetic on it:

    python3 tools/uscript-dis.py --native-calls DUMP/System -o inventory

over the same 11,687 scripts that walk clean writes `inventory/native_opcodes.csv` (205 rows:
`opcode,operand,index,sites,resolved,off_chain,param_fit,body_name,body_match,native,declared_in,declared_by,
declared_params,args,off_chain_receiver,off_chain_resolved,off_chain_untyped`), where
the index is the opcode itself below `0x100` and two bytes at or above it (`0x60 + (n >> 8)`, then the low byte), and
`body_name` is what the image's own `GNatives` record spells for the slot's body. `resolved` counts the sites whose
index a declaration on **the owning class's** super chain carries and `off_chain` the rest, while `declared_by` lists
every class whose text declares the index at all -- the column that answers "who declares this" whether or not the
caller inherits it.

* **49,100 native-call tokens**: 44,811 in the direct form over **121 opcodes**, and **4,289 in the extended form**,
  every extended site naming an index of 256 or more -- exactly where the one-byte form cannot reach (it spans
  `112..255`, which is where the declared band sits).
* **The token is the index, and the image says so twice.** For the body at the token's own `GNatives` slot, the
  image's `.data` record (`{slot, intUObjectexec<Function>}`) already carries the name: **112 of the 121 direct opcodes
  spell `exec<Function>` for the declaration at that exact index, 39,388 sites**, and the other nine differ only in
  spelling (`execConcat_StringString` where the script declares `Concat_StrStr`). Under this rule **48,210 of the
  49,100 sites name a `native()` declaration on the owning class's super chain**, against **6,953** under the
  `op - 0x70` reading this tool shipped with first and **6,351** under `op - 0x60`.
* **Arity agrees once the index is the token.** `0xe7` is slot 231 = `Object.Log` and 1,087 of its 1,207 sites pass
  **one** argument; `0x77` is slot 119 = `Object.NotEqual_ObjectObject`, 5,406 sites, every one with two; `0xe1` slot
  225 `Object.VSize` 373/373 with one; `0xc3` slot 195 `Object.FRand` 324/324 with none. The earlier reading had the
  one-argument `Log` and the two-object `NotEqual` swapped, which is why its arity never fitted.
* **There is no operator band below 96.** The first census read these tokens as slots `0..95` and reported 38,143
  sites that "name nothing": as slots `112..207` they are all declared. `op - 0x70` subtracts the same constant the
  two-byte form adds, and nothing in the build numbers natives from 0.
* **`0xfe` is `Name` equality, not rotator.** Slot 254 = `Object.EqualEqual_NameName`, 414/414 with two arguments --
  the construct is `Tag == 'Foo'`, which is why it outnumbers every other comparison in the shipped script (the
  earlier reading called it `EqualEqual_RotatorRotator`, slot 142, by the same offset).
* **What does not resolve is 890 sites, and every one is a call into another class's natives.** **48,210 of the
  49,100 sites (98.2%) name a `native()` declaration on the super chain of the class that owns the caller** -- and
  "owns" is the correction. A `Function`'s Outer is a `State` on **2,137 of this corpus's 12,472 `Function` exports**,
  a state's name is not in the super map, and a chain walked from it is the state's own name: reading the immediate
  Outer as the caller's class answered nothing for **5,516 sites** (all **4,903** direct-band misses and 613
  high-band ones). Reading the nearest enclosing export whose own class is `Class` instead resolves 48,210 and leaves
  the direct band at **44,811 of 44,811**. The 890 that remain are real calls into a class the caller does not
  inherit: `intUCanvasexecDrawText` at index 465 (**370 sites**, called from `Actor.DisplayDebug` and the classes that
  override it), `intUCanvasexecStrLen` 464 (123), `intAActorexecSpawn` 278 (54 of its 465),
  `intUPlayInfoexecAddSetting` 704 (30). All **42** of their indices are declared by exactly one class image-wide, so
  the index still names the native and `declared_by` names that class; the caller's chain was missing the declaring
  class, not the corpus the declaration. The earlier reading of that 6,406 as "extended calls into engine classes the
  script half never declares" was the lookup's own blind spot.
* **The 890 are typed by their receiver, and 874 of them land (2026-11-15).** `Canvas.DrawText` inside
  `Actor.DisplayDebug` is not a call into a class nobody declares: the receiver is a *parameter*, and the parameter's
  declaration states the class. The emitter evaluates the object before the call token, so the expression in front of
  the token is the receiver -- `receiver_type()` reads it through a `Context`/`ClassContext`, an array element or a
  cast, types a variable from its declaration (a local or parameter from the class's own `ScriptText`, a property from
  `inventory/class_properties.csv`, and an imported property from the class its own `OuterIndex` names -- the
  declaration the compiler resolved against, the same rule `--calls` applies), reads a **call result** from the
  callee's *declared return type* and a **struct member** from the `var` line in its struct's block, and asks **that**
  class's chain for the index. Measured over the same 11,687 scripts: **874 of the 890 sites (98.2%) place, across 41
  of the 42 indices** -- 465 `Canvas.DrawText` **370 of 370**, 464 `Canvas.StrLen` **123 of 123**,
  `PlayInfo.AddSetting` 704 30 of 30, `Actor.AllActors` 304 42 of 51, `Actor.DynamicActors` 313 42 of 45,
  `Actor.Spawn` 278 53 of 54, `Actor.Destroy` 279 27 of 28. **The case fold is part of the rule**: 117 of those
  placements are typed from a declaration the source spells `canvas`, and a chain walk that keeps the source's
  spelling answers nothing for them (the same defect `--calls` fixed for by-name sites).
* **The residue is 16 sites, and every one is a base class above the declarer.** Fifteen of them have a receiver typed
  `Object` -- a base *above* the declaring class, so the chain is the wrong question and the site is a dispatch, not a
  gap -- and the sixteenth is typed to a class whose chain likewise lacks the native. **The 19 sites that typed to
  nothing are typed now, each from a statement of the shipped text rather than from a vote**: five `StructMember`
  receivers are the `UIWidget` fields of `SquadItemStruct` (`NameOverlayWidget`, `FaceWidget`, `ConcFireWidget`,
  `TakeCoverWidget`, `DeathTimerWidget`) in `SquadMenu.Destroyed`, whose declared class is the `var` line inside the
  struct's block; five `FinalFunction` receivers are `PlayerOwner`/`GetPlayerOwner`, declared to return
  `playercontroller`; five `VirtualFunction` receivers are `GetSoundSource` (one declaring class, `ScriptedController`,
  returns `actor`) and `GetInstigator` (two declarers, `Engine.Vehicle` and `GamePlay.ScriptedController`, which agree
  on `pawn` -- agreement is the rule, not a majority); and four are the variables `Game` and `Level`, typed to
  `GameInfo` and `LevelInfo`. The same owner read *corrected* 28 receiver readings from `Actor` to `PlayerController`
  without moving a placement, so the histogram is more specific and no row lost a site. Index 539's two sites, which
  an earlier reading called "called with nothing in front of it", are `GetPlayerOwner()` results: the expression is a
  `Context` whose function token was the thing that typed to nothing. Controls: the site totals do not move
  (44,811 + 4,289 = 49,100, `resolved` still 48,210), and each of the seven rows the read touched gained placements
  -- 264 7->11, 278 49->53, 279 22->27, 310 3->5, 313 41->42, 539 0->2, 3970 3->4 -- with none losing one.

**What it rules out.** Both readings this page carried -- an operator token whose operand stream is not a parameter
list, and two numbering schemes meeting at 96 -- are wrong. The stream is a parameter list, and the build has one
numbering: the token is `GNatives`' own index from 112 (`Object.Concat_StrStr`) upward, and the two-byte form exists
only because one byte cannot spell 256.

### The direct band, slot by slot (measured 2026-11-15)

The band `0x70..0xff` covers natives 112..255, so every slot in it has exactly one native it can mean and three
sources that can name it. `inventory/opcode_band.csv` is one row per slot (plus a `census` row the page's numbers are
rendered from), and it is a join over committed artifacts, so it needs no dump:

    python3 tools/opcode-band.py -o inventory          # make opcode-band
    python3 tools/opcode-band.py --report

<!-- generated:opcode-band -->
The band is `0x70..0xff`, so its 144 slots cover natives 112..255 and nothing else can hide in it. Three
sources can name a slot -- the runtime `GNatives` value, the `.data` record that value's body belongs to, and
a `native(<index>)` declaration in the shipped `ScriptText` -- and **they never disagree**:

| slots | runtime + declaration | runtime only | declaration only | neither |
|---:|---:|---:|---:|---:|
| 144 | 135 | 0 | 0 | 9 |

No slot is one-sided: a key that matched on the wrong field would put the image's name and the source's on
different rows, and there are none. The **9** slots the source does not declare are the ones the image does not
implement either, in 3 run(s) of the numbering (`0xc6..0xc7`, `0xcc..0xd1`, `0xe4`):

| opcode | index | table pattern | tokens | runtime slot | `.data` record | `native()` |
|---|---:|---|---:|---|---|---|
| `0xc6` | 198 | `parms` | 0 | no | - | 0 |
| `0xc7` | 199 | `parms` | 0 | no | - | 0 |
| `0xcc` | 204 | `parms` | 0 | no | - | 0 |
| `0xcd` | 205 | `parms` | 0 | no | - | 0 |
| `0xce` | 206 | `parms` | 0 | no | - | 0 |
| `0xcf` | 207 | `parms` | 0 | no | - | 0 |
| `0xd0` | 208 | `parms` | 0 | no | - | 0 |
| `0xd1` | 209 | `parms` | 0 | no | - | 0 |
| `0xe4` | 228 | `parms` | 0 | no | - | 0 |

**121 of the 144 rows are used** -- 44,811 tokens, 9.25% of the corpus's 484,332 opcode tokens -- and the image's own
spelling of the native matches the declaration exactly on **126** rows and differs on **9** by one rule: the
C++ name writes the argument types out (`execConcat_StringString`) where `Object.uc` abbreviates them
(`Concat_StrStr`). **0** rows disagree beyond that rule.

**The guest's own slot name sides with the source, and every populated slot has a decoded body.** The
`GNatives` dump carries a name for **135 of the 135 populated slots**, and it is the *unwidened* script
spelling -- `execConcat_StrStr`, where the `.data` record spells `intUObjectexecConcat_StringString` -- so
**135 of 135 are exact, 0 spelling and 0 differ**, and the nine differences above are between the record's
composed C++ name and the source rather than between the image's two records. The body each slot points at
is a decoded function in `symbols/xbox_functions.csv` on **135 of 135** rows, **0 missing, 26,875 bytes in
total, 60 to 1497 bytes**, and the 9 holes have no slot at all -- so an unnamed row in this band is a slot the
image does not implement, not a body the map lost. That is the same control the extended band runs, read
from the other side: there the 11 one-sided indices all had bodies, here the one-sided slots are the nine
with nothing in them.
<!-- /generated:opcode-band -->

**The nine are a population the build does not have, not a hole in the control.** They sit in three runs of a
numbering that is otherwise dense — `0xc5` `AllObjects` and `0xc8` `StrCmp` both carry a runtime value, a record and a
declaration, and so do `0xcb` `NotEqual_RotatorRotator` and `0xd2` `ComplementEqual_FloatFloat` around the six-slot
run — so Perception's `Object` class skipped exactly those indices instead of renumbering around them. That is what
makes the band table's `parms` on those nine rows untestable and harmless at the same time: a rebuild compiles from
the shipped `ScriptText`, no class in it declares those indices, so the compiler has nothing to emit at them and the
untested pattern can never be exercised by a rebuild's grade. The L2 control's reach (`docs/MATCHING.md`) still
counts them as ungraded rows, and that is correct — a swap that cannot be made is not a swap that failed.

**The name join is one spelling rule, not nine disagreements.** Over the 135 slots that carry both a record and a
declaration, 126 spell the native identically and nine differ the same way: the C++ name writes the argument types
out (`intUObjectexecConcat_StringString`) where `Object.uc` abbreviates them (`Concat_StrStr`). Those are the same
nine names the native-call section above reports for the 121 *used* direct opcodes, which is the check that the
wider population did not find a new kind of difference.

## The name column is the image's own, not a token list that stops at `0x47`

The table's names came from UELib's UE2 token map, which is a list of *expression* tokens and ends at `0x47`. The
operators and natives above it had a shape and no name, so **125 of the 181 opcodes the shipped corpus uses** printed
as `op77`, `op61`, `opaf` -- and those 125 are exactly the 49,100 native-call tokens, every one of them anonymous in
the disassembly. No external list is needed there: the token *is* the `GNatives` index, and the image already carries
`intUObjectexec<Function>` for every slot it populates (`inventory/gnatives_records.csv`).
`tools/opcode-table.py` joins that record into the CSV's `name`, `source` (`record` / `record-high`) and `note`
columns, and `--check` refuses a row whose name disagrees with the record table.

<!-- generated:opcode-band-bands -->
| band | opcodes used | what names it | corpus sites |
|---|---:|---|---:|
| `0x70..0xff` | 121 of 144 | the token *is* the slot: `0x77` is slot 119 `intUObjectexecNotEqual_ObjectObject` | 44,811 |
| `0x60..0x6f` | 4 of 16 | `HighNative<n>`; with operand byte `b` the native is `(op-0x60)*256 + b`, so `0x61 0x16` is 278 `Actor.Spawn` | 4,289 |
| `0x48..0x5f` | 0 of 24 | **nothing**: the image has no `GNatives` record at any of those 24 slots | 0 |

That third row is a third independent confirmation that the walker's bad-token band is not an opcode band: it rejects `0x48..0x5f` and the image has no slot there either.

Two checks say the join is the naming rather than a plausible one, and both are by content:

* **Direct band** -- 126 of the 135 slots that carry both a record and a declaration spell the function identically, and the 9 that do not differ only in spelling: `Concat_StringString` in C++ where `Object.uc` declares `Concat_StrStr` (the nine are `Concat`, `Less`, `Greater`, `LessEqual`, `GreaterEqual`, `EqualEqual`, `NotEqual`, `ComplementEqual`, `At`). Those rows carry the declaration in their `note`.
* **High band** -- 84 distinct natives, **135 of the 138 declared** spell it identically and 3 differ only by that same rule (`intUObjectexecConcatEqual_StringString`, `intUObjectexecAtEqual_StringString`, `intUObjectexecSubtractEqual_StringString`); `python3 tools/uscript-dis.py --highnative DUMP/System` prints the same comparison, and `inventory/opcode_band_high.csv` is the artifact that holds it, so the two corroborate each other rather than duplicating a measurement.

### The extended band is measured index by index, not token by token

`(opcode - 0x60) * 256 + operand` is an **index**, so the second band's census is keyed on the native and its population is every index above 255 that any of the three sources reaches -- the 84 the corpus calls and the 65 it does not. That wider population is what makes the next table a control: a join keyed only on the called tokens could not tell whether the image agrees or has nothing to say.

| extended indices | runtime + declaration | runtime only | declaration only | neither |
|---:|---:|---:|---:|---:|
| 149 | 138 | 11 | 0 | 0 |

**All 84 indices a token calls carry the runtime value and a declaration, 138 of them with a `.data` record name as well, 0 are neither, and the 11 one-sided rows are all on the runtime side** -- so the operand byte is not a guess about the high half of the numbering. At every called index the record the *runtime* value points at spells the same `intUObjectexec<F>` the call site itself resolved (84 of 84), and the declarations agree to within the one spelling rule above.

**65 populated slots take no token at all** -- 54 of them declared, the rest the runtime's own -- and no index is declared without being populated, so nothing the shipped text declares is missing from the image: the mirror of the direct band's nine, from the other side.

**The image names 1 of the 11 one-sided slots and the shipped text declares none of them** (`intUObjectexecResetConfig` at 543), so a rebuild compiled from these packages cannot emit those tokens; the other 10 carry a runtime value whose record name the `.data` table leaves empty. Put together, they are the control on the join in both directions -- a key that matched on the wrong field would have put some of them on the *declaration* side, and 0 rows are.

| index | token | body | `.data` record | `native()` |
|---:|---|---|---|---|
| 302 | `0x61 0x2e` | `Native_302` 25 B | - | 0 |
| 333 | `0x61 0x4d` | `Native_333` 73 B | - | 0 |
| 384 | `0x61 0x80` | `Native_384` 73 B | - | 0 |
| 385 | `0x61 0x81` | `Native_385` 40 B | - | 0 |
| 501 | `0x61 0xf5` | `Native_501` 171 B | - | 0 |
| 503 | `0x61 0xf7` | `Native_503` 1778 B | - | 0 |
| 509 | `0x61 0xfd` | `Native_509` 41 B | - | 0 |
| 511 | `0x61 0xff` | `Native_511` 100 B | - | 0 |
| 528 | `0x62 0x10` | `Native_528` 102 B | - | 0 |
| 543 | `0x62 0x1f` | `UObject_execResetConfig` 245 B | intUObjectexecResetConfig | 0 |
| 561 | `0x62 0x31` | `Native_561` 41 B | - | 0 |

**None of the 11 is a hole in the image.** Every slot's body is a decoded function in `symbols/xbox_functions.csv` -- 149 of 149 mapped, 25 to 4,737 bytes, 60,211 in total -- so they are implemented and only the shipped text lacks them (the largest is 1,778 bytes). The map's `Native_<n>` label is `tools/native-names.py`'s fallback for a slot with no record name and 10 rows carry it, so it is not evidence of identity; the byte count is, and it is the one column here that does not come from the `GNatives` join.

3,399 of the 4,289 high-band sites name a declaration on **their own class's chain** -- the artifact's `resolved` column -- and the other 890 write an index whose declaration sits in a class the caller does not inherit: 890 of those sites write an index only one class declares, so the index still names the native even where the receiver's class is not the caller's. The column answers a different question from `body_name`: a call site names the body it dispatches on whether or not the caller's class declares that native, and reading the two columns as one would turn a narrower lookup into a disagreement.

**The receiver is what resolves them (measured 2026-11-15): 874 of those 890 sites name their index on the chain of the receiver expression's own class, across 41 of the 42 indices that write an off-chain site -- 16 more have a receiver typed to a class whose own chain does not declare the index, and no site is left with an expression that types to nothing.** The receiver is the expression in front of the call token, which `uscript-dis.py` types from the class's own `ScriptText`; `native_opcodes.csv`'s `off_chain_receiver`, `off_chain_resolved` and `off_chain_untyped` carry the three counts per index, and this table's `receiver`/`receiver_placed`/`receiver_untyped` columns are that read joined onto the band. Their residue, not a gap in the corpus: the `off_chain` column was a lookup that asked the caller's ancestry a question about the receiver.
<!-- /generated:opcode-band-bands -->

What the disassembler therefore prints is the operator's own name -- `AndAnd_BoolBool`, `Multiply_FloatFloat` -- and
for a `HighNative` token the callee its operand byte names:

    $ python3 tools/uscript-dis.py --hex 611616
    0000  HighNative1 (Spawn)      16                   3 byte(s)

`inventory/opcode_usage.csv` and the walk are otherwise unchanged (184 opcodes, 11,608 scripts walk clean, the same
token counts), so what moved here is names, not measurements.

**The census is regenerated and reconciled (2026-11-15), and two rows it used to carry were phantoms.** The file was
last written on 2026-11-11, three days before the table's two fixes (`Case` read its value twice; the `StructCmpEq`
reference is a compact index) changed how 87 payloads parse -- and `opcode_usage.csv` was regenerated then and the
census was not. Re-run against the same dump it gives **49,100** sites where the file said 48,422, **121** direct
opcodes where it said 120, and it holds two rows the current walk cannot produce: `0x86`'s two sites, and the two
tokens this page used to record as naming nothing (`0x67 0x08` -> native(1800), `0x6e 0x43` -> native(3651)) -- the
corpus writes **no `0x67` or `0x6e` token at all**, which `opcode_usage.csv` says from the other side by having no
row for either, so they were phantom tokens of a desynchronised parse rather than names the record table missed.
Two real rows were missing in their place (`0x8a`, `0xc4`, 1 and 3 tokens). `tools/native-opcodes-census.py`
(`make native-opcodes-check`, in `make ci`) is the gate that would have said so: it asserts the index arithmetic for
both bands and the two censuses' per-opcode counts, naming **63 disagreeing opcodes, two rows missing and three
phantom ones** on the stale pair, and agreeing on all 125 opcodes on the regenerated one.

## The calls the scripts make

`--calls` walks the corpus and records every call site, resolving each one as far as its operand rules allow:

```
    $ python3 tools/uscript-dis.py --calls DUMP/System -o inventory
```

The run's own numbers are the table below, rendered from `inventory/script_call_census.csv` (the report prints the same figures):

<!-- generated:calls-census -->
| measure | count |
|---|---:|
| packages walked | 18 |
| scripts with an epilogue | 11,687 |
| scripts the walk read to the epilogue | 11,687 |
| call sites | 19,349 |
| static sites (`FinalFunction`) | 5,561 |
| static sites whose target is a `Function` export | 5,561 |
| by-name sites (`VirtualFunction`, `GlobalFunction`) | 13,788 |
| by-name sites that name a declaring class | 13,740 |
| on the caller's own class | 5,904 |
| on an ancestor | 2,720 |
| of those, declared only by a state the class owns | 231 |
| chain rows whose package spelling the index had to fold | 70 |
| by the corpus alone (one declaring class) | 2,253 |
| names the corpus-alone group places | 909 |
| on the receiver's chain | 2,863 |
| distinct names placed on a receiver | 653 |
| distinct receiver types | 278 |
| placed because the type is spelled in another case | 51 |
| of those, declared only by a state the receiver class owns | 15 |
| decided by the receiver (several declaring descendants) | 48 |
| names the receiver decides | 15 |
| an object expression with no recorded type | 3 |
| of those, a local | 0 |
| declarations a preprocessor directive line split from its body | 4 |
| class texts carrying such a directive | 173 |
| a local the source declares in another case | 160 |
| a local typed from an ancestor's declaration | 0 |
| a receiver typed to a class whose chain declares no such name | 38 |
| distinct receiver shapes in that residue (kind, operand, type) | 1 |
| of those, placed on one declaring descendant | 0 |
| of those, a dispatch across several descendants | 38 |
| of those, a name only classes outside the subtree declare | 0 |
| of those, a name no class in the corpus declares | 0 |
| a completed value in front (a self-call or a walk that stopped) | 7 |
| typed by the import's own owner class | 450 |
| names a disagreeing import owns | 0 |
| residue rows `--lists` names | 3 |
| typed residue rows `--lists` names | 38 |

| control (`--calls --shuffle`) | shipped | shuffled |
|---|---:|---:|
| by-name sites naming a declaring class | 13,740 | 13,171 |
| on the caller's own class | 5,904 | 5,904 |
| on an ancestor | 2,720 | 2,720 |
| on the receiver's chain | 2,863 | 2,290 |
| decided by the receiver | 48 | 617 |
| an object expression with no recorded type | 3 | 306 |

**The declarations decide 569 of the 13,171 placements the shuffle keeps**: rotating every declared type onto a neighbouring name takes the by-name reading from 13,740 to 13,171, and no group the rotation cannot reach (a property import, an array element, a class literal) moves, because the shuffle never rewrites those.

**13,740 of the 13,788 by-name sites (99.7%) name a declaring class**: 8,624 on the caller's chain -- 5,904 in its own class, 2,720 an ancestor -- 2,253 by the corpus alone, 2,863 on the receiver's chain, and 48 a dispatch the receiver's static type cannot decide. The rest of the reading is in the table: 3 object expressions with no recorded type (0 of them a local), 7 a completed value in front, and 38 receivers whose own chain declares no such name.

The numbers are `inventory/script_call_census.csv` (`tools/uscript-dis.py --calls`), the artifact this block is rendered from; `make script-calls` re-runs the walk against the dump and `--calls-doc --write-doc docs/BYTECODE.md` re-renders the block from the artifact alone, so `make ci` needs no dump to prove the page still matches its census.
<!-- /generated:calls-census -->

**The census was 79 scripts behind the walk, and this block is the first the artifact carries.** The figures in the
paragraphs below were written at the 11,608-walk; the two operand fixes of 2026-11-14 -- `Case` reading its value
twice, the `StructCmpEq` reference being the archive's compact index -- took the corpus to **11,687 of 11,687**.
Re-running the same command against the same dump adds **79 scripts, 137 static edges and 418 call sites (18,931 ->
19,349)**, and moves the by-name reading to **13,740 of 13,788 (99.7%)**, against the 12,811 of 13,507 (94.8%) the
owner paragraph below records; the corpus-alone group is 2,253, the receiver's chain 2,863 and 48 sites stay a
dispatch a static receiver cannot decide. The paragraphs below are left as the runs that produced them wrote them --
they are the history of the reading, not a second census. The block above is the census, and `make ci`'s `calls-doc`
check fails when the page and `inventory/script_call_census.csv` disagree.

`--shuffle` runs the same walk with each class's declared types rotated onto a neighbouring name. It writes no call
table -- a shuffled placement is not a census row -- but it does write its own census artifact,
`inventory/script_call_shuffle.csv`, because the block above quotes the control beside the shipped reading (see
"The check is a shuffle" below).

**The residue is named, not just counted, and two of its reasons were the tool's.** `--lists N` prints every site of
the residue -- package, class, function, call name, the token in front of it, that token's own operand name and the
reason -- because a count says a reading failed and only the name says which. On the first run the 181 sites were five
shapes, and two of them were reading gaps rather than the build's:

* **70 were casts whose class the package imports.** `DynamicCast Pawn` in `StargateContent` names `Engine.Pawn`
  through the *import* table, and the cast branch consulted only the export table, so every cast of a class declared
  in another package answered "names no class". Reading the import (and requiring its kind to be `Class`) is one of
  the two changes below; all 70 place.
* **27 of the 28 untyped locals were declarations the source regex could not see.** `GUI.GUIController` declares
  `protected final event PushMenu(int Index, GUIPage NewMenu, string Param1, string Param2)`; the modifier list
  accepted `final` but not `protected` (nor `exec`), so the function was never keyed and none of its locals was
  declared. Accepting them types **27 more local receivers** (609 sites now read a local in front) and leaves **one**
  untyped local.

Together: by-name sites naming a declaring class **13,258 -> 13,356 of 13,507 (98.9%)**, sites on the receiver's chain
**2,641 -> 2,738**, the untyped-object residue **181 -> 83**, and 238 rows of `inventory/script_calls.csv` moved.

**What the remaining 83 are**, by shape: **40 array elements whose array holds a struct** (`TArray<ScriptDirection>`
in `Engine.ScriptEvent`, `TArray<PlayInfo>` in `Engine.PlayInfo`, `TArray<StreamPlaylist>`) -- an element of a struct
array is not an object, so that is a negative and not a gap; **25 struct members whose declared type is a class**
(`StargateGame.SquadMenu.PostRender`'s `FaceWidget`, `GoauldConsoleHud.DrawHUD`'s `Message`), which the struct
blocks in the class `ScriptText` settle: 24 of the 25 place and the twenty-fifth types to `BotBase`, where `Possess`
stays a dispatch; **17 call results** whose callee is an import with no return type anywhere in this corpus; and
**one local**, `Engine.InteractionMaster.AddInteraction`'s `NewInteraction`, which the class text does declare, so the
body scan still stops short of that line.

**The typed residue that is left is one declaration asked 38 times, not 38 gaps** (2026-11-17). The census counts
`a receiver typed to a class whose chain declares no such name` by *site*, and the instrument now also groups those
sites by the receiver's shape -- the expression kind, the operand it names and the class its declaration gives:
**1 shape over 38 sites**, `InstanceVariable Outer Object`. Every one of the 38 is `Outer.<call>`, in
`Engine.CheatManager` 25, `Engine.AdminBase` 11 and `Engine.PlaylistParserBase` 2, and `Outer` is one row of
`inventory/class_properties.csv`: `Core.Object.Outer`, a `UObjectProperty` carrying `Native;Const` with the friendly
type `Object`. It is the engine's own `UObject` member, declared on the root class, so every object carries it and its
runtime class is whatever contains that object -- the declaration says `Object` and the call name (`ClientMessage` 27,
then `ValidIndex`, `Save`, `ConsoleCommand`, `Possess` and seven more singletons) belongs to a class the declaration
does not name. No reading of this build's text decides it, which is the same C++-declared-property limit the 474
untyped-property imports hit; the 38 is one member of a rebuild's work, and
`inventory/script_call_census.csv`'s `typed_gap_shapes` carries the count so a later census cannot grow the residue
without growing the shapes.

**5,424 static edges, every one of them naming a `Function` export or import**, plus **13,507 dynamic call sites**
whose target is a name rather than an object. A by-name target is first resolved along the **caller's super chain, in
the package that declares each ancestor** -- the earlier census only asked its own package, which is why a parent's
function looked unresolved. **8,321 of the 13,507 (62%) name a function declared on the chain: 5,778 on the caller's
own class and 2,543 on an ancestor, 337 of those `Engine.Actor`, 246 `Engine.Pawn`, 191 `StargateGame.BotBase`, 187
`Editor.BrushBuilder`, 187 `StargateGame.BotEnemy`** -- so a by-name call is not necessarily to a script function of
this build at all, and a rebuild has to carry the ancestor's declaration too.

**The chain index was keyed on the wrong name: a state's function is the class's.** The index a chain walks was built
by a function's *outer* export, which is the `State` for anything declared inside one -- so `IsUnconscious`, declared in
`state BotUnconscious` of `StargateGame.BotEnemy`, was indexed under `BotUnconscious`, a name no super chain holds, and
the sites that call it resolved nowhere. Keying the same index by the class that owns the state (the rule this page
already states for attribution) places **223** of the chain group's sites: the own-class share rises by 197 and the
ancestor share falls by 127 -- 127 sites that named an ancestor now name the caller's own class, because the nearer
declarer is the state the caller's class owns -- for a net **+70**, and it places 8 more on the receiver's chain. The
corpus-alone group shrinks 2,332 -> **2,290** for the same reason seen from the other side (a name that could only be
placed "somewhere in the corpus" now names a class on the caller's chain). Examples: `ChooseAttackMode` and
`WhatToDoNext`, both declared in that state, resolve 6 and 11 sites to `StargateGame.BotEnemy`.

**The property imports were invisible: the tagged stream names the property class with its C++ `U`.** An import that
names a variable records the property's class as `ObjectProperty`, while `inventory/class_properties.csv` writes the
same class `UObjectProperty` (its C++ name), so an equality test between the two rejected **every** property import in
the corpus -- and inside that dead branch a `c[3]` indexed a three-field tuple, which nothing noticed because the
branch never ran. Comparing the names with the prefix stripped types **233 more receivers**, all of them imported
variables: the receiver's chain goes 1,757 -> **1,954** (569 names, 249 distinct receiver types, `Pawn` 260) and the
untyped-object-expression residue 654 -> **421** (340 not a local). What was left of the imports was a different
question -- **240 sites naming a property several packages declare with different types** (`UIWidget` 61,
`HaakenMK2Weapon` 50, `Controller` 48, `InitComponent` 20), owned by `Pawn` 33, `GUI` 30, `GUIListBox` 16,
`ScriptedController` 9 -- which the next round closed, because the import's own outer already names the owner.

**The owner settles the vote: a disagreeing import is typed by the class it names, not by the corpus.** An import's
`OuterIndex` is a negative import index, and for a property it names the class that declares the variable -- the
declaration the compiler resolved against. A corpus-wide vote between same-named properties of unrelated classes is
not a tie to break by count (`UIWidget.Type` and `GUIText.Type` are different variables), so `_receiver_reading`
prefers the owner's own record: **423 receiver readings** in the corpus come from a disagreeing import and are typed
that way (`Pawn` 177, `Actor` 57, `GUI` 57, `LevelInfo` 46, `GUIListBox` 37, `BotBase` 19, over 15 owner classes), of
which **240 were sites the chain had left unplaced** and all 240 now place -- 1,954 -> **2,194** on the receiver's
chain, by-name placement **12,571 -> 12,811 of 13,507 (94.8%)**, the unplaced residue 936 -> **696**. They land on
`Engine.Weapon` 67, `Engine.Controller` 47, `GUI.GUIListBase` 35, `Engine.GameInfo` 32, `GUI.GUIController` 30,
`StargateGame.SquadAIBasic` 8 and `GamePlay.LatentScriptedAction` 8; `CloseMenu` 17, `Add` 17, `GetAggroLevel` 10,
`TeamIDLookup` 9 and `GetPlayerController` 9 are the names they carry. **The rule is controlled where the corpus does
agree: 700 sites declare the name with one type in every package, and the owner's own class agrees in all 700 and
differs in 0** -- so preferring the owner is not a way to disagree with a consensus, it is the vote a tie was
missing. No disagreeing import remains in the residue.

**An array element is an object expression, and the caller had never asked for one.** 430 of the 469 sites with a
"completed value in front" were `A[i].Foo()`: the token in front of the call is `ArrayElement` (349) or
`DynamicArrayElement` (81), its two children are the **index and the array** (in that order, measured), and the
element's class is the array's declared element type -- `array<Pawn>` unwrapped by the same `_class_of_type` that
already accepted `array<>`. **The reading branch alone changed nothing** (the residue stayed 469): `--calls` only
asked `_receiver_reading` about a token in `OBJECT_TOKENS`, and an array element was not one, so the new branch was
never reached -- a site that types to nothing and a site nobody asked about look identical in every count. Adding the
two tokens to that set types **501 sites over 49 (token, class) pairs** (`ArrayElement/UWindowEditControl` 168,
`ArrayElement/UWindowCheckbox` 126, `UWindowLabelControl` 42) and places **390** of them: the receiver's chain
2,194 -> **2,584**, by-name placement **12,811 -> 13,201 of 13,507 (97.7%)**, the unplaced residue 696 -> **306**, and
the "completed value in front" bucket 469 -> **39**.

**What the array case exposed: a declared type carrying a struct's inlining flags is not a class.** The rule's first
run typed receivers as `export editinline Order`, `editinlinenotify GUIComponent`, `editinline StreamPlaylist` -- the
tagged type fields carry a struct's flags and `_class_of_type` took the whole string for a class name, so 21 sites were
placed on a "class" no table has. A class is one identifier, so a type with a space or an angle bracket left after the
`class<>`/`array<>` unwrapping now answers "not a class": those sites move to "declared, but not as a class" (the
untyped residue 187 -> 221 on the run before the sanitisation, 306 unplaced either way) and no placement moves.

**And a class name is matched without regard to case, which the source does not respect.** UnrealScript is
case-insensitive; the `ScriptText` writes `local pawn P;` and `Cast<inventory>(...)` while `classes.csv` says `Pawn`
and `Inventory`, so the receiver's type reached the class index as a name no key held and placed nothing -- the same
shape of bug as `class<LocalMessage>` was for the type syntax. Folding the case **places 26 more sites on the receiver's
chain** (`pawn` 14, `GameHUD` 4, `inventory` 2, `pickup` 2, `controller` 1, `vehicle` 1) and types 25 more local
receivers, so the local share of that group is 529 of 1,757.

**The caller of a site inside a `State` is the class that owns the state, and saying so moved 869 sites onto the
chain.** A state compiles into its class, so a function declared in `state Active` is `Pawn`'s function and its
self-calls resolve there; the census attributed those functions to the state's own name, where nothing declares
anything. With the class as the owner the chain group went from 7,382 to 8,251, and the number of sites with **no
expression in front of them** fell from 145 to **17** -- a self-call always has a declarer on the chain, so that
collapse is the check that the attribution is the right one rather than a lucky one.

**The chain is only the first of two lookups, and the second one does not need the receiver.** A by-name operand is an
`FName` and `ProcessEvent` finds the function by walking the *receiver's* class, so a site inside a class that does
not declare the name is not a broken site -- it is a call on another object. The corpus answers most of the rest
without knowing which object: of the **5,186** sites the chain cannot place, **2,290 (44%) across 914 names reach a
function exactly one class in the corpus declares** -- `ShouldCrouch` -> only `Engine.Pawn` 63, `AddMenuItem` ->
only `UWindow.UWindowPulldownMenu` 58, `SetPosImmediate` -> only `StargateGame.UIWidget` 51,
`GetLocalPlayerController` -> only `Engine.LevelInfo` 40, `PostAIMsg` -> only `Engine.Controller` 40 -- so whatever
the receiver is, the call can reach exactly one implementation.

**The site does carry its receiver; it is just not an operand.** `VirtualFunction` names its target and nothing else,
because the compiler has already emitted the object expression and the VM dispatches on what is on the stack: the
**expression in front of the call token** is the receiver, and in the token tree that is the previous sibling. When
that expression is a variable, a cast, a `Context` or an object literal, its **declared type** names a class -- a
class property's from `inventory/class_properties.csv`, a cast's from its target -- and the call is placed on *that*
class's chain: **1,757 sites (13%) over 547 names**, 247 distinct receiver classes, `Pawn` 138 sites,
`Controller` 101, `SquadAIBasic` 82, `UIWidget` 78, `BotBase` 64. Examples: `Engine.Touch ClientMessage()` has a
`Pawn` in front, so it lands on `Engine.Pawn`; `Engine.PlayerTick PlayerInput()` has a `PlayerInput` and lands
on `Engine.PlayerInput`; `UWindow.AddText AppendItem()` has a `UWindowDynamicTextRow`.

**A local is not a table index: it is a property record the function owns, and its type is in the source the
class ships.** The `LocalVariable` operand resolves to an export in every one of the 540 local receiver sites
in `Engine.u` (389 `ObjectProperty`, 62 `IntProperty`, 37 `StrProperty`, 23 `ClassProperty`, 9
`StructProperty`, 7 `ArrayProperty`, 6 `BoolProperty`, 4 `FloatProperty`, 3 `ByteProperty`), and that export's
**outer is the calling function** -- so the record's *name* is table fact. Its *type* is not readable from the
record: no payload offset of the 281 `ObjectProperty` locals whose source type is known names that class for
more than 30 of them (offset 4 hits 30, offset 5 hits 16, offset 3 hits 8), so the payload is not a plain
`[ArrayDim][class reference]` in this cook. What does bind the name is the `ScriptText` the class carries:
`local <Type> <Name>;` and the parameter list name the same variable, so `--calls` parses each class's source
once per package (`source_declarations`) and answers a local's type from it. That takes the untyped locals
from **628 to 81** and places **504 of the 628**, 80% of them.

**The check is a shuffle, and it is a flag: `--calls --shuffle`.** Before the walk, each class's declared types --
its `local <Type> <Name>;` lines and its declared return types, one pool -- are rotated onto the next name in
sorted order (`shuffled_source`), so the source keeps the same functions and the same set of type spellings and
loses only the binding that placed a site. The same walk then reports what survives, and it keeps its own artifact
now (`inventory/script_call_shuffle.csv`, so a control cannot overwrite the census): **13,740 of 13,788 by-name
sites name a declaring class as shipped, 13,171 (95.5%) do so shuffled**, and the receiver group **2,863 ->
2,290** -- the part that moves is the part the declarations placed. At the 18,931-site census this pair read
13,258 of 13,507 (98.2%) against 12,753 (94.4%); the figures in the rest of this section are that run's, and the
control table in the block above is the current pair. `Engine.u` alone: the receiver group **357 -> 264** and the sites whose receiver is a
typed local **117 -> 25** (-79%); the whole corpus **2,641 -> 2,123** and its typed-local front **582 -> 80**
(-86%), with the case-folded placements **33 -> 10** and the call-result placements **72 -> 18** (the 54 lost are
the ones the callee's declared return type decided). **So a local placement is the declaration doing work about
six times in seven, and 2,123 receiver placements survive a rotation because the permuted type still names
*some* class whose chain declares that name** (`ClientMessage`, `GetItemName` and `GetTitle` are on dozens of
chains) -- the control measures the evidence a declaration adds, not the whole of the reading. A local stays
untyped by construction when its class ships no `ScriptText`, when neither its class nor any ancestor has a
declaration for that name in that function, when the class declares the name with two different types, or when
the declared type is not a class at all. The names from the text are matched **without case**, because the
compiler does (`local pawn P;` is the export's `Pawn`) -- 149 sites were untyped for nothing but that.

**So 13,258 of the 13,507 (98.2%) by-name sites now name a declaring class, and the 249 that do not are a
typing gap, not a dispatch gap.** `ClientMessage` 27 sites over 3 classes, `WeaponFireAgain` 11 over 9,
`GetUIXInteraction` 10 over 2, `SetPause` 9 over 4, `GetPickupItemName` 7 over 2. Of the 249: **181 have an object
expression in front of them that names no class at all** (28 a local neither its class nor an ancestor declares,
70 a literal or cast, 40 an array element whose array's type is not a class, 25 not a variable at all, 18 a call
result the callee's own statement could not type -- **no import is among them**), **46 name a class whose chain and subtree
both declare nothing of that name**, and **22 have a completed value in front**, which is a call's return or a
receiver the walk did not reach.

**Three readings took the residue from 306 to 249, and the third one is a spelling bug.** A receiver that is a
**call result** is typed from the callee's *declared return type*, read off the class's own `ScriptText`
(`function Actor GetOwner()`), and the reading is asked at all 822 sites that front a by-name call with another
call: **72 type** (`sound` 33, `PlayerController` 22), **534 name a callee that returns nothing**, 131 one whose
Function is imported rather than in the package (its declaration is in another package), 72 a return value that is
not a class, 11 a callee whose class declares no return type for it and 2 a callee outside the caller's chain. A
local the caller's own source does not declare is looked for in an **ancestor's** `ScriptText`, which types 7. And
**a declared name is matched without case**, the way the compiler matches it: the source spells `msg`, `t`, `dir`
and the export table `Msg`, `T`, `Dir`, so `_folded` types **149 sites** whose declaration was there all along
(`Msg` 30, `t` 13, `i` 12, `Dir` 8, `Image` 7) -- the same defect that `pawn`, `class<LocalMessage>` and
`GameHUD` had. Altogether **57 sites place off the receiver** (53 with a local in front, 4 with a call result):
the receiver's chain 2,584 -> **2,641** over 624 names and 267 distinct receiver classes, the receiver-typed local
share 529 -> **582**, and the untyped local bucket 81 -> **28**. The check on the call-result rule is that only
**4** of the 57 are call results: most of those 822 sites were already placed on the caller's chain, and this
residue is nearly dry -- a fourth reading of the same packages is not where the rest of it is.

**The last of the typed residue is a dispatch, and looking below the receiver is no longer what settles it.** A
receiver whose static type is a base can hold any subclass, so after the chain the tool still looks *below* it -- but
once the chain actually crosses `GamePlay` (the case fold below) the population it was written for is gone: **36 sites**
type to a class whose chain declares no such name, all of them `Object`-typed and 25 of them `ClientMessage`. **0 place
on a descendant** and **0 name a function only classes outside the subtree declare**; the five that used to
(`GetMoveTarget` 2, `GetMyPlayer`, `TakeOver`, `SetPawnClass`) were never outside the subtree, they were behind a
chain step keyed on a package spelled `Gameplay`. What is left is the one reading no walk of these packages can
narrow: `Outer` is the root's own `var native const object`, so an `Object`-typed receiver is a dispatch over every
declaring class in the build. **No name in that residue is missing from the corpus (0)**, which is the useful
negative: the gap is which object, not which build.

**The 654 have names now, and most of them are not a script gap.** `--calls` counts a residue site by *why*
its expression typed to nothing: **473 of the 654 (before the kind fix below, which places 233 of them) reference a property no package in the corpus declares**
(`UIWidget` 80, `HaakenMK2Weapon` 59, `Instigator` 56, `Controller` 48, `Pawn` 41, `Outer` 36 -- several of
them the `Actor`/`Pawn` properties a rebuild inherits from C++), **81 a local whose class's own source has no
declaration for the name**, **70 a literal or cast that names no class**, and **30 a token that is not a
variable at all**. An import names an object in *another* package by definition, so the largest bucket is a
property declared outside the eighteen packages in `System` or declared natively: no reading of these
packages can type it, and the answer would have to come from the native property table, not from a better
walk.

**The split paid for itself by finding a spelling bug.** `_class_of_type` knew only `Class<>` and `array<>`;
UnrealScript's own source spells them lowercase (`local class<LocalMessage> M;`), so a class-typed local came
back as a class literally named `class<LocalMessage>` and placed nothing. Accepting both spellings places
**14 more sites** (the receiver group 1,718 -> 1,732, the local share 490 -> 504; the group is **1,757** after the
class-keying round above) and is why the earlier round's `typed class<LocalMessage> ...` line is gone.

**One caveat, measured: an object expression in front is evidence, not proof.** 820 of the 8,251 chain-resolved
sites (10%, measured against that group; the group is 8,321 now) would *also* be placed by the expression in front of them, because a statement that ends in an object
(`A = SomePawn; Foo();`) leaves an object-valued token next to the next call. The tool prefers the chain reading --
the conservative one for a rebuild, because it never invents a target class the caller cannot reach -- and the
ambiguity is why a `receiver:` placement is written with its receiver class in the same row: a reader can re-judge
any row individually.


**A struct member's declared class is a `var` line in the class text, and it was the last typed residue.**
`StructMember` was the one object expression the reading did not know: `FaceWidget.Update()` evaluates the struct
member and then the call, and the member's own record names the member and its Outer the struct (`FaceWidget` ->
`SquadItemStruct`, `Message` -> `HUDLocalizedMessage`) while its class says only `ObjectProperty` -- the declared
class is a `var UIWidget FaceWidget;` line inside the `struct` block of the class that declares the struct.
`source_structs` parses those blocks (a nested struct's members belong to the nested struct, and a member declared
with two types is dropped rather than guessed), the tool indexes them once over the corpus into
`{struct: {member: type}}`, and the 25 sites that read `not an object expression` now name a class: **24 place on
the receiver's chain** -- 15 `UIWidget` (`SquadMenu.PostRender`'s five widget fields: `Fade` 6 with `Initialized`,
`Update` 5, `ChangeColour` 2, `SetEnable` 2), 6 `Engine.LocalMessage` (`Message.GetOffset` in both HUDs), 2
`StargateGame.SquadAIBasic` and 1 `Engine.TeamInfo` from `MindControlCrystal.ReleaseMind` -- and the twenty-fifth
types to `BotBase`, where `Possess` stays the dispatch it always was. Naming them takes by-name placement
**13,356 -> 13,385 of 13,507 (99.1%)**, the receiver's chain **2,738 -> 2,767**, and the untyped-object residue
**83 -> 53**; `inventory/script_calls.csv` now carries 97 call sites whose receiver expression is a struct member.
Five `Engine.MaplistManager` sites go with them, because the array there is a struct member declared `array<...>`
and its element type sits behind the same block.

**Two of the twenty-five needed the import table, and twenty-three rows had read a modifier as a type.** A class
that uses a struct another class declares *imports* its members, so `Message`'s record in `GoauldConsoleHud` is an
import whose own OuterIndex is the struct `HUDLocalizedMessage` -- six sites answered "the operand names no record"
until the branch followed that field instead of the export table. And `var config UIWidget Face;` puts a modifier
where the type belongs: 23 struct members were typed literally `config` in `script_calls.csv` before the modifier
list (`config`, `globalconfig`, `editconst`, `editinline`/`editinlinenotify`, `noexport`, `travel`, `input`, ...)
was accepted. `--check` drives fourteen assertions over synthetic blocks and hand-built expressions, so the parse
and its four negatives are testable without the dump.


**A static call to another package's function is an import too, and eleven sites were waiting on it.** The
`call_result` reading took a `FinalFunction` operand for a `Function` *export* of the package being walked, so the
twelve sites whose expression in front of the call is `PlayerOwner` -- a function `UWindow` declares and this
package imports -- read "names no Function of this package". The import's own OuterIndex names the class that
declares the function, so its return type is a statement in *that* class's text: `class_pairs` names the package
and `class_source` opens it. **131 call-result sites are typed now, against 75** (77 `playercontroller`, which the
UWindow source spells lowercase and the export table does not), **eleven of the twelve place**, by-name placement
goes **13,385 -> 13,396 of 13,507 (99.2%)**, the receiver's chain **2,767 -> 2,778**, and the untyped-object
residue **53 -> 42**.

**What the 42 are, and none of them is a reading the corpus can close.** 35 arrays whose element type is a struct
(an element of a struct array is not an object: a negative), 5 receivers whose name the caller's chain does not
declare, 1 local the class text does not declare, and 1 call result whose callee -- `UnrealScriptedSequence`'s
`Trigger` -- is declared with no return type. Seven further sites name an imported function whose class the
eighteen packages do not declare at all; each of those is still placed on the caller's chain, so none of them is
in the residue.

**The last local sat behind a preprocessor directive, and the declaration was in the text all along.**
`Engine.InteractionMaster.AddInteraction` is declared *twice* in the class text -- once inside `#ifdefXBOX`
(`string InteractionName, optional Player AttachTo, optional bool bInFront`) and once inside `#ifndefXBOX`
(`string InteractionName, optional Player AttachTo`) -- and the one body both branches share starts *after* the
closing `#endif`. The declaration scan collected the parameters of both (the build declares one signature per
branch) but then stepped to the next non-space character, found `#`, and never reached the `{`, so
`local Interaction NewInteraction; local class<Interaction> NewInteractionClass;` were never keyed and the site read
"the class source does not declare it". A directive line carries no braces, so stripping the directive lines before
the parse (`_src_text`, used by the declaration, return-type and struct passes alike) reads the body: the local
types `Interaction`, `NewInteraction.Initialize` places on the receiver's chain, and **the residue goes 42 -> 41 with
no local left in it** -- by-name placement **13,396 -> 13,397 of 13,507 (99.2%)**, the receiver's chain
**2,778 -> 2,779**, "decided by the receiver" 111 -> **110**, and two rows of `inventory/script_calls.csv` move.

The population is small, and the report now names it instead of hiding it: **4 declarations over 173 class texts**
carry a directive line between the declaration and its `{`, and they are two functions each declared twice under a
guard -- `InteractionMaster.AddInteraction` and `StargatePawn.Talk`. `Talk`'s site was already placed by the
corpus-only lookup; the strip fills its `receiver_type` (`StargateHUD`) and so says *why* the call reaches
`SetSubtitle`. A hundred and seventy-three texts carry directives and 4 declarations were split by one, which is
what says this is a parse rule and not a one-off patch for a single class.

**A chained call's callee gets the corpus lookup too, and the four that remain are dispatch, not a gap.** A call
in front of a call is typed from the callee's *declared* return type, and that callee was resolved on the caller's
super chain only -- so a `Context` whose inner expression calls a name the caller does not inherit stayed untyped even
though the call table has a second, receiver-free lookup for exactly that: a name **one class in the corpus declares**
resolves there whatever the receiver is. Giving the chained callee that same last step **places one site**
(`StargatePawn.CreateShield`'s `AskForShieldClass` -> `receiver:Engine.GameInfo`) and fills `receiver_type` on three
more rows without moving their placement, so by-name placement goes **13,397 -> 13,398 of 13,507**, the receiver's
chain **2,779 -> 2,780**, and the residue **41 -> 40**. The four chained callees that stay untyped are named by the
reason string now, with their declarer count: **`GetInstigator` 2 classes, `SetSprinting` 2, `TeamIDLookup` 5**, and
one callee (`UnrealScriptedSequence`'s `Trigger`) declared with no return type. That is a *dispatch* the static text
cannot decide -- several classes declare the name and the site carries no receiver of its own -- not a reading gap,
and it is the first residue shape in the table that a rebuild has to resolve at runtime rather than at parse time.

**What the 40 are, and one shape of them is left to a decoder.** 35 arrays whose element type is a struct (an element
of a struct array is not an object: a negative), 4 chained callees several classes declare, and 1 callee declared with
no return type. `--check` drives seventeen assertions over synthetic blocks, three of them the guarded declaration: a body after an `#endif`, a directive inside a struct block, and the census row that names a split declaration.

**An array element's type carries its modifiers inside the angle brackets, and that was most of the residue.**
`array<editconst editinline Stream>`, `array<export editinline ScriptEvent>`, `array<editconst editinline direction>`:
the declaration puts the `var` modifiers *inside* the array's brackets, and `_class_of_type` unwrapped the brackets and
handed the rest on as a name -- so the element type read as a class literally called `editconst editinline Stream`,
which names nothing, and **35 array-element sites answered "the array's type names no class"** for a class that is
spelled right there. The words `var` already accepts are now stripped from a tagged type before it is unwrapped, and a
type with a space before its closing bracket (`array<class<Info> >`, which the declaration regex captured one character
short, leaving `array<class<Info>` and never unwrapping it) closes properly. **All 35 place**, by-name placement goes
**13,398 -> 13,433 of 13,507 (99.5%)**, the receiver's chain **2,780 -> 2,815**, "decided by the receiver"
109 -> 74, and the untyped-object residue **40 -> 5**. That corrects a negative this page has published twice: the
"35 struct arrays" were **class** arrays whose element type was behind the modifiers (`StreamPlaylistManager`'s
`StreamPlaylist`, `ScriptEvent`'s `direction` and `ScriptEvent`), so their elements are objects and the gap was the
reading, not the build. 154 sites carry that element class as their receiver now (527 -> 681 over 50 -> 64
(token, class) pairs), and 30 of them keep the placement they already had while gaining the `receiver_type` that says
which class the array holds (`GUIComponent` 31, `MaplistRecord` 28, `ScriptEvent` 24, `direction` 9).

**A tag can name a struct, and the tool says so instead of saying nothing.** With the modifiers off,
`array<PlaylistParser>` and `array<editconst editinline direction>` are the same shape -- one identifier -- and only the corpus separates them: `source_structs` already holds every declared struct, so a type that names one is reported as
`declared as a struct (`PlaylistParser`), not a class` rather than as an expression that names nothing, and the branch's
own reason is kept when the type is neither. Nothing places differently (no array element is left in the residue); what
moves is **157 -> 3 rows of `receiver_type` that spelled a struct** (`vector` 99, `Rotator` 41, `IpAddr` 12,
`KeyValuePair` 3, `coords` 1, `MindControlSlot` 1) -- a column that names classes no longer claims a class called
`vector`. `--check` drives **25 assertions**, eight of them new: the three modified tagged types, the nested bracket
with a space, the two struct decisions, and the reason a branch keeps when its type names nothing at all.


**A receiver the class text never shows: `Outer`, which is typed at the root.** The 54 sites whose receiver types
to a class that declares no such name are listed with their names now (`--lists` prints the typed residue, the token
in front, that token's operand and the classes below the receiver that do declare the name), and **36 of the 54 are
one property**: the bytecode's token in front of the call is `InstanceVariable Outer`. `Outer` is `Core.Object`'s own
`var native const object Outer`, so its declared type is the universal base and *every* declaring class in the corpus
is below the receiver -- the descendant lookup cannot narrow it, and the callers (`Engine.CheatManager`,
`Engine.AdminBase`, `Engine.PlaylistParserBase`) extend `Object` rather than `Actor`, so the caller's chain has
nothing to offer either. What the set is, per name, is small and now written down: `ClientMessage` 3 declarers
(`Pawn`, `PlayerController`, `Security`), `ConsoleCommand` 4, `PlayerCalcView` 3, `Possess` 5, `Save` 5,
`TriggerEvent` 3, `ClientReStart` 2, `ValidIndex` 2, and the six SG1 sight toggles 2 each
(`ActivateAstralSight`, `DeactivateAstralSight`, `ActivateScarabPussSight`, `DeactivateScarabPussSight` and their
`StargatePlayer` overrides).

**And the shipped source spells those same calls with no receiver at all, which is a fact about the text, not the
build.** `Engine.CheatManager` calls `ClientMessage(...)` bare in its `ScriptText` and declares no `ClientMessage`;
the eighteen packages declare that name in exactly `Security`, `PlayerController` and `Pawn`, none of which is on
`CheatManager`'s chain -- so the text as shipped could not have compiled, while the bytecode carries `Outer` as the
receiver of every one of those calls. For a call site the bytecode is authoritative and the extracted source is not:
a reader who types the receiver from the source line reads no receiver where the build read `Outer`.

**The 14 `BotBase` receivers all resolve now, and the names that read as "outside the subtree" were a package
spelling.** Seven place on the class's own chain (`IsUnconscious` 4, `GetAggroLevel` 3 -- both declared inside a
state, which the class owns), six as a dispatch over `BotEnemy`/`BotLite`/`BotSG`, and `SetPawnClass` on
`Engine.Controller`, where `ScriptedController` inherits it. The rows that read as declared only outside the
receiver's subtree -- `GetMoveTarget` 2 and `TakeOver` 1 on an `UnrealScriptedSequence`-typed field, `GetMyPlayer` 1
on a `Pawn` local, `SetPawnClass` 1 on a `BotBase` local -- were the same broken chain step: `UnrealScriptedSequence
extends ScriptedSequence extends AIScript` and `BotBase extends ScriptedController`, and every one of those paths
crosses into `GamePlay.u`. **None of it was a parse gap and none of it needed a receiver from a running image**, which
is what the previous reading of this residue concluded.

**The super chain was case-sensitive on the package, and 70 rows spell `GamePlay` as `Gameplay`.** `classes.csv`'s own
`package` column carries the file's spelling while `package_of_super` carries the *import's*: 70 rows, every one of
them pointing into `GamePlay.u`, say `Gameplay`. The chain index is keyed by `(package, class)`, so each of those
steps landed on a key nothing holds and the walk stopped there -- silently, because a chain that ends early looks
exactly like a class with nothing above it. Twelve distinct chain targets were unreachable that way, `ScriptedAction`
alone the super of 46 classes. Folding the package to the file's spelling in the index moves **109 rows** of
`inventory/script_calls.csv` and loses none: **92 move onto the caller's chain** (`Engine.Controller` 36,
`GamePlay.ScriptedController` 14, `Core.Object` 7, `Engine.Actor` 6, `GamePlay.ScriptedAction` 2, ...), **28 gain a
resolution they did not have** (18 onto a chain, 10 onto a receiver's), and 7 that had been guessed onto a descendant
move onto the receiver's chain instead. By-name placement goes **13,433 -> 13,461 of 13,507 (99.7%)**, the caller's
chain **8,321 -> 8,413**, the corpus-alone lookup **2,290 -> 2,234**, "decided by the receiver" **74 -> 46**, and the
untyped-object residue **5 -> 3**. The report prints the fold's own audit next to the chain line
(`70 row(s) over 1 package(s) (Gameplay->GamePlay 70), and 12 of 12 chain target(s) had no key before the fold`) so the
repair is a number on every run, not a claim in a commit message. `docs/COMPILE.md` and
`tools/compile-readiness.py` had already folded this case for ancestry; the call table was the consumer that had not.

`inventory/script_calls.csv` is the table: package, class, function, token, dispatch, target, target class,
`resolved_in` (`package`, an ancestor's `Pkg.Class`, `corpus:Pkg.Class` for the one-class lookup,
`receiver:Pkg.Class` for the receiver's chain, or `descendant:Pkg.Class` for the one class below it that declares the
name), `declaring_classes` (how many classes in the corpus declare that
name), `only_class` (that class when there is exactly one), `receiver` (`self`, `value`, or the token in front when it
can leave an object on the stack) and `receiver_type` (the class that token's declared type names) -- regenerated by
`make script-calls`. The static column is the part a reader can rely on; the dynamic column says where to look, not
what runs.

## Comparing two packages: the L2/L3 comparator

`--compare` is the comparator half of PLAN 3.8, and it needs no compiler: it takes two packages and reports, per
function, whether a rebuild is the same bytes (**L3**), the same opcode sequence (**L2**), or neither.

    $ python3 tools/uscript-dis.py --compare DUMP/System/Engine.u DUMP/System/Engine.u
    Engine.u vs Engine.u
      3842 functions in both, 0 only in the first, 0 only in the second, 446 not disassembled
      byte-identical (L3): 3396; opcode-identical (L2): 3396; mean opcode similarity: 100.00%

Comparing a package with itself is the wiring test: 3,396 of the 3,842 shared functions compare identical and the 446
that do not are the ones with no script to compare (the natives and the operator declarations). A one-byte mutation
inside an operand is then caught as what it is — **byte-identical 3,395, opcode-identical 3,396**, i.e. the opcode
sequence still matches while the bytes do not, which is exactly the distinction the three tiers exist for. (The
example read 3,821 / 469 / 3,352 until the index learned to key a state-declared function by its class path —
`docs/MATCHING.md`, *What a function is keyed by*.)

**What this leaves of 3.8** is the oracle side: to score a rebuild, something has to produce one, and that is `ucc`.
The comparator is now the part that does not wait.

## The switch operand is a width, and zero is a wide string

The `0x05` byte was the last unnamed operand on this page, and it is not a case count: it is **the number of bytes
the case comparison reads**, with **zero meaning the value is a wide string**. Two independent readings agree.

**The image's interpreter.** `GNatives` slot 5 holds the switch's own body (`0x0004ca20`, 348 bytes, `UObject_execSwitch` in
the symbol map) and it reads the operand itself instead of letting the walker hide it: one byte, then the switch
expression evaluated into a 12-byte result buffer, then per case a 16-bit offset, a case value expression into a
second buffer, and a comparison. That comparison is `FUN_00036bd0` -- `repz cmpsb` over its third argument, no
locals, a bare `ret` -- so the byte's value is a byte count. At zero the body takes the other arm, calls `__wcsicmp`
(`0x00036d00`) on the same two buffers, and only then destroys them (the two teardown calls before `ret` run **only**
when the byte is zero, which says the same thing a second way: the buffers are `FString`s exactly when the width is
zero).

**The corpus.** `make switch-operands` (`tools/uscript-dis.py --switches`; rows in `inventory/switch_operands.csv`)
walks every script that disassembles end to end and records, per `Switch` token, the byte it carries, the opcodes its
expression and its case values are built from, how many cases follow and how the list ends. The table below is
rendered from that artifact by `--switches-doc`, so it cannot drift from the census it quotes:

<!-- generated:switch-widths -->
**Every `Switch` token a clean walk reaches** -- **200** sites over **174** functions, and the operand byte carries three widths:

| width | sites | case values are built from (sites) | cases in total | per switch |
|---:|---:|---|---:|---|
| 0 | 19 | `StringConst` 19 | 143 | 2..19 |
| 1 | 118 | `ByteConst` 118, `InstanceVariable` 2 | 413 | 1..14 |
| 4 | 63 | `IntConstByte` 27, `IntOne` 23, `InstanceVariable` 20, `IntZero` 17, `NameConst` 8, `PrimitiveCast` 5 | 276 | 0..21 |

**A case value is not always a literal.** 35 of the 200 sites build at least one case value from an expression rather than a constant -- `InstanceVariable` on 22 site(s), `NameConst` on 8 site(s), `PrimitiveCast` on 5 site(s) -- so the comparison's other side is code the compiler emitted, not a value folded into the token stream.

**How each list ended:** **193** on the `0xffff` terminator, and **7** at a `Switch` that belongs to a case body, so this forward scan meets it before the list's own terminator -- `UDebugMapListCW.Notify`, `UDebugMenuBar.MenuItemSelected`, `UDebugVideoClient.Notify`, `WindowConsole.UWindow.KeyEvent`, `UWindowConsoleClientWindow.Notify`, `UWindowRootWindow.UWindows.KeyEvent`, `WindowConsole.KeyEvent`.
Those 7 rows count the arms they reach before the nested switch, so their `cases` is a lower bound; `inventory/switch_join.csv` (`tools/switch-join.py`) pairs each one with the chain its `Case` operands link -- the handler's own reading -- and fills or confirms it in the next section.

The numbers are `inventory/switch_operands.csv` (`tools/uscript-dis.py --switches`), the artifact this block is rendered from; `make switch-operands` re-runs the walk against the dump and `--switches-doc --write-doc docs/BYTECODE.md` re-renders the block from the artifact alone, so `make ci` needs no dump to prove the page still matches its census.
<!-- /generated:switch-widths -->

**An object compares at width 4, and an empty `switch` is the terminator alone.** The census above splits by site, not
by declared type, so the width an *object* takes shows up there only as one more row under `4`: `InGameMenu.ButtonClick`
writes `05 04` in front of a `LocalVariable` that holds a `GUIButton`, and its `case ExitBN:` is an `InstanceVariable`
read of an `ObjectProperty` -- a pointer is four bytes wide at the switch, the same width an int takes, and the emitter
(`tools/uscript-emit.py`) reproduces it byte for byte (16 bodies, `docs/COMPILER_FRONTEND.md`). A `switch` whose source
body is empty still ends on the `0xffff` terminator and nothing else: `ExtrasPage.ButtonClick` ships
`05 04 <Sender> 0a ff ff` and control runs from that token into the statement after the switch.

The split is the check, and it is a split by site. A wide-string switch's case values are `StringConst` on every one
of its sites, and `ByteConst` appears under the one-byte width only, while an int's cases are the compact int tokens
(`IntConstByte`, `IntZero`, `IntOne`). The width is therefore a property of the value's type as the compiler saw it,
not of the case list -- which is why the "case-count byte" reading the opcode table carried until now could not be
right: `Engine.IMusicActor.ConvertStateToTransitionType` switches on a byte with four cases and its operand is `1`,
and `UWindowHTMLTextArea.GetHexDigit` switches on a string with sixteen `StringConst` cases and its operand is `0`.

**The residue this page used to name was the walker, not the build.** Until 2026-11-17 the artifact carried **105**
sites, and seven of them ended with no case list at all (`ended=end`) -- six `UDebugMenu`/`UWindow` `*_SetupSizes`
functions and `StargateMenus.SinglePlayerTutorial.ButtonClick` -- which the page recorded as "the token this page does
not yet describe". It was a desynchronised walk: the `Case` row's pattern was `bytes:2,case`, so it consumed two fixed
bytes *and* the 2-byte case link before the value token, and every case in a stream shifted the walk two bytes
further. A switch that carries three arms therefore walked off its own list and re-entered the token stream mid
operand, where a `0x05` byte inside a field index became a "switch". That row was fixed on 2026-11-14 (`d484f98`,
"the Case row read its value twice") and this page was never re-measured against it, so the artifact went stale
rather than wrong-by-design. Three trees settle it, each run over the whole `System` directory: the artifact's own
commit (`70927c6`) reproduces the committed 105 rows **byte-identically** (`diff` empty); the tree immediately before
the `Case` fix (`d484f98^`) still yields the same 105 rows and the same seven `end` sites, differing from the committed
file in nothing but one opcode's name (`opeb` -> `Caps`); and today's tree yields **200** sites, **0** `end` rows and
the seven `nested-switch` rows the block above names. So the seven were the census's own bug, and `--switches` now
**refuses to write** an artifact carrying one, `switches_check` fails on it in `make ci`, and the block above is
generated so a page can no longer quote a census its artifact does not hold.

## The two switch censuses join, and the bound rows fill in (U20)

`inventory/switch_operands.csv` counts a switch's arms by scanning the token stream forward from each `0x05`, and
`inventory/jump_branches.csv` follows the `Case` chain each case operand links, which is `execSwitch`'s own reading
of the list. The two artifacts describe the same sites from opposite ends, and until now they could not be compared
(U20): the scan keyed a site by the export's **immediate outer**, the chain by the class it walks to, so a
state-declared body was one key in one file and two in the other. Both artifacts carry `path` now
(`uscript-dis.export_path()`, the class path with the declaring state kept in it), and `tools/switch-join.py` joins
them on `package`+`path`. The two committed CSVs are the join's only input, so neither the artifact nor its gate
needs a dump, and a `differ` or `unpaired` row fails `--check`.

<!-- generated:switch-join -->
**The two switch censuses join arm by arm.** **200** `Switch` sites over **174** functions pair with **200** case lists: **193** agree on the arm count, **4** are the forward scan's lower bounds and the `Case` chain fills them, **3** lower bound(s) the chain confirms were already whole, **0** disagree and **0** side is unpaired.

| | arms |
|---|---:|
| the forward scan counts | 832 |
| the chain adds on the filled rows | +12 |
| the chain counts | **844** |

**832 + 12 = 844 exactly**, so the 7 rows the scan could only bound are the whole of the difference between the two walks -- no site's count moved for any other reason.

| filled site | `Switch` at | forward scan | chain |
|---|---|---:|---:|
| `UDebugMenuBar.MenuItemSelected` | 0x001b | 1 | 7 |
| `UWindowConsoleClientWindow.Notify` | 0x000a | 1 | 3 |
| `UWindowRootWindow.UWindows.KeyEvent` | 0x0007 | 1 | 3 |
| `WindowConsole.UWindow.KeyEvent` | 0x0007 | 1 | 3 |

The 3 bound(s) the chain did not extend are `UDebugMapListCW.Notify`, `UDebugVideoClient.Notify`, `WindowConsole.KeyEvent`: the switch carries a single case, so the nested switch the scan met sits inside that arm's body and there was no further case to reach.

The rows are `inventory/switch_join.csv` (`tools/switch-join.py`), a dump-free join of `inventory/switch_operands.csv` with `inventory/jump_branches.csv` on `package`+`path`; `--check-doc` re-renders this block from the committed artifact, so `make ci` holds the page to it without the dump.
<!-- /generated:switch-join -->

**`UWindow.u`'s four `KeyEvent` exports are what the old key merged.** Two are class-owned
(`WindowConsole.KeyEvent`, `UWindowRootWindow.KeyEvent`) and two are declared in states
(`WindowConsole.UWindow.KeyEvent`, `UWindowRootWindow.UWindows.KeyEvent`). Keyed by the immediate outer the two state
bodies filed under `UWindow` and `UWindows` -- names that read as classes and are not -- while keyed by the owning
class each pair collapsed into one slot, which is why one artifact showed two functions where the other showed one
for four bodies. `path` separates all four and each one's site joins its own list.

**A filled arm count is the one a decompiler should read.** The scan's number is a scan: it stops at the first
`Switch` it meets inside an arm, and for three of the seven bound rows the arm it stopped in *is* the whole list, so
the chain confirms rather than extends them. The other four grow by twelve arms in total, and the scan's total plus
those twelve equals the chain's total exactly -- that identity, not the per-row verdicts alone, is what says no site
moved for any other reason.

## The arm bodies: a case's code runs to the next case of its list (2026-11-17)

A `switch` was the last construct on this page with a count but no **extent**: `inventory/switch_join.csv` says how
many arms a list has, and nothing said which statements belong to one. `tools/switch-arms.py`
(`make switch-arms`; `inventory/switch_arms.csv`, one row per arm, per `default:` body and per list) walks the same
corpus the jump graph does and measures it.

**The shape, read rather than assumed.** `Switch <width> <expression>` is followed by a chain of `Case` tokens. Each
`Case` carries its own value expression as a *child* token, so the statement stream does not show it, and the arm's
statements follow the token directly. There is **no compiler prefix in front of an arm**: the first statement of a
case is the source's own first statement, which is why `PlayerProfile.SetCategoryVolume` opens its `case 'Music':`
with the `JumpIfNot` of `if (MusicVolume != NewVolume)` and `TestInfo.TestSwitch` opens `case 0:` with an `Assert`.
The list ends on `Case 0xffff`, and **that** case's body is the `default:` arm, so a list of `n` cases carries
`n-1` testable arms plus a default.

**The boundary is the chain, not the next `Case` token.** A forward scan for the next `Case` would end an arm at a
nested switch's first case, and this corpus has such arms; the chain step skips them because a nested switch is a
list of its own, and the census counts the arms whose body carries one.

**`break` is not the only way out of an arm.** The last statement of an arm says how it leaves: a `Jump` that lands
on the list's own end is a `break`, a `Jump` that lands **behind itself** is a loop's own back edge (the arm runs on
into the next case's code once the loop ends, exactly as the source's `for (...)` body does), a `Jump` that lands
anywhere else is a `continue` (or a jump out of a loop the switch sits in), a `Return` leaves the function, and an arm
whose last statement is none of those runs straight into the next case's *test code* -- which is not its body, and is
the shape a decompiler must not merge into it. A `Return`'s operand is a token of its own, so where the operand is a
bare variable the statement stream hands it over as the arm's last *statement*; the operand is put back before the
exit is read, and this corpus has exactly two such arms.

**The switch's own end is measurable because the breaks agree.** Where every `break` of a list lands on one offset,
that offset is the switch's end: it bounds the `default:` arm and it is the target an arm's trailing `Jump` exists
for. The lists where they do not agree, and the lists with no `break` at all, are counted rather than assumed -- and
those are the ones whose extent stops at the script's end.

<!-- generated:switch-arms -->
**Every `Case` arm's body runs from its own case token to the next case of its list.** **200** case lists hold **844** testable arms carrying **2,917** statements (**1** to **58** each, mean **3.5**), and **200** `default:` bodies carry **145** more beside the `0xffff` terminator case (**0** to **58**).

| arm body | arms |
|---|---:|
| 0 (shared body) | 40 |
| 1-2 | 472 |
| 3-5 | 211 |
| 6-10 | 74 |
| 11+ | 47 |

**40** arms carry no body at all -- the source's shared `case A: case B:` body, the same population `inventory/jump_branches.csv` counts as its `empty_arm` row, so this walk and that one read one shape to one number.

**How an arm leaves is a measurement, and `break` is not the only way out.** **628** arms end in a `Jump` that lands on their list's own end (a `break`), **0** in a `Jump` that lands elsewhere (a `continue`, or out of a loop the switch sits in), **2** whose last `Jump` is a loop's own back edge -- its target is behind it, so the arm runs on into the next case's code once the loop ends -- and **164** in a `Return`. The rest stop with no jump at all: **2** run on into the *next* case's code and **8** are their list's last arm, so they run into the `default:` body instead. Neither is an arm the next case owns -- the statements after the next `Case` are that case's own body -- so a decompiler ends the arm where the chain does.

**2** arm(s) needed the return's operand put back: a `Return`'s expression is a token of its own, and where that token is a bare variable the statement stream hands it over as the arm's last *statement*. The arm ends on the `Return` -- `StreamPlaylistManager.InsertInPlaylist`'s first two arms, whose source returns `bResult`, are the whole population.

**The switch's end is where its breaks land, and the lists agree on it.** **169** of **200** lists put every `break` of every arm on one offset, so that offset is the switch's own end and it bounds the `default:` body; **0** list(s) jump to more than one target and **29** carry no `break` in their arms' last token at all. **0** of those still name an end from a `break` *inside* an arm -- one that lands past the terminator and is the only such offset -- and the rest stop at the script's end and are counted rather than assumed.

**An arm can carry a `break` and not leave by it, and that is what the last-statement column cannot see.** **2** arms hold **2** `Jump`s landing on their list's end *before* their last token (`if (x) break;` followed by more code) -- the stream half of the text's own interior breaks -- and **74** hold **146** other `Jump`s there, loop edges and a nested switch's own breaks, which is the control that says the first count is not just "every jump in a body".

**There is no compiler prefix in front of an arm, which is why the extent is the token stream and not a shape.** **110** arms open with a `JumpIfNot` and the rest open with whatever the source's first statement compiles to -- `SetCategoryVolume`'s `if (MusicVolume != NewVolume)` at the head of a case, `TestSwitch`'s `Assert` at the head of another -- so a decompiler reads the body's first statement rather than skipping a fixed one.

**An arm's test value is readable, and it is a literal on 790 of 844 arms.** The `Case` token's own value expression is a *child* of the token, so it never appears in the statement stream, but it is there: **422** arms carry a `ByteConst`, **189** a compact integer token, **143** a `StringConst` and **36** a `NameConst`, resolved here through the package's name table (`case 'Music':`); **54** carry an expression the compiler emitted instead of a folded value (`InstanceVariable`, `PrimitiveCast`). That split is `inventory/switch_operands.csv`'s per-switch census read one level down, and it is what makes the shipped source comparable with a single arm rather than with a class's total.

| label kind | arms | one arm | case value |
|---|---:|---|---|
| byte | 422 | `FractalTextureFactory.CreateMaterial` arm 1 | 0 |
| int | 189 | `PlayerController.ServerMove` arm 1 | 0 |
| string | 143 | `StreamBase.ConvertToFileType` arm 1 | mp3 |
| name | 36 | `PlayerProfile.SetCategoryVolume` arm 1 | Music |
| expr | 54 | `moListEditBox.OnScrollButtonClick` arm 1 | `InstanceVariable` |

| longest arm | arm | statements |
|---|---|---:
| `StaticMenuPane.Update` | 3 at 0x03b1 | 58 |

**18** bodies carry a `Switch` of their own, which is why the extent is the `Case` chain and not the next `Case` token in the stream: a nested switch's cases are statements of the body they sit in.

The rows are `inventory/switch_arms.csv` (`tools/switch-arms.py`), one per arm, per `default:` body and per list, with offsets in the widened (guest) code a jump operand is written in; `--check-doc` re-renders this block from the committed artifact, and `--check` holds its arm and empty-arm totals to `inventory/switch_join.csv` and `inventory/jump_branches.csv` without the dump.
<!-- /generated:switch-arms -->

**Two walks, one shape.** The arms counted here are the join's own total, and the arms with no body at all are the
`empty_arm` row of `inventory/jump_branches.csv`: the shared `case A: case B:` body, seen from the token stream by
one walk and from the `Case` chain by the other. `--check` holds both numbers dump-free, so a page can no longer
quote a count its own artifact does not hold.

**What a decompiler reads from this.** An arm begins immediately after its `Case` token and ends at the next case of
its list; its last statement decides whether it leaves by `break`, by `continue`, by `return`, or by falling into the
next case's code, and the list's end -- one offset per switch, measured from the breaks -- is where the construct
finishes and the `default:` arm stops. That is the whole of a `switch`'s extent in this build.

**No arm in this corpus carries a `continue` anywhere in its body, and that is measured, not assumed.** The block
census of the shipped text (`tools/text-switches.py`'s `switch_continue`, case arms and `default:` bodies together)
finds **0** `continue` statements inside any `switch` block, and the arm rows' own `text_continue` column is empty on
all **844** matched arms; the two functions whose `continue`s sit next to a `switch`
(`GUIMultiComponent.mapcontrols`, `CommandInterface.executescriptcommand`) have them outside every block. So a
`continue` never crosses a case boundary here, and a reader needs no rule for one: the `elsewhere` row above is the
same fact read from the bytes, where an arm that left by a `continue` jump would land off its list's end. Every
`continue` the build ships is accounted for one artifact over: `inventory/continue_sites.csv` names all **95** of
them with their then-block form and the construct that holds them.

## The source's switches, arm by arm (measured 2026-11-17)

The arm census above reads a `switch` from the bytes; every class also ships its `ScriptText`, so the same construct
has a second, independent reading. Until this session the two could not be joined, because an arm had no name: a
`Case` token carries its value as a *child* expression, which the statement stream never shows. The arm census
carries it now (`label_kind`/`label`: a `ByteConst`, a compact int token, a `StringConst`, a `NameConst` resolved
through the name table, or an expression the compiler emitted), and `tools/text-switches.py`
(`make text-switches`, `inventory/text_switches.csv`) reads the source against it -- one arm to one `case` label.

**The label counts agree to four in 844, and the statements agree to the sites.** The live text spells **200**
`switch` statements and **848** `case`; `inventory/switch_join.csv` carries **200** `Switch` sites over **174**
functions, **198** of them with a case list, and **844** testable arms. The only two statements with no list are
`StargateMenus.ExtrasPage.ButtonClick` and `StargateMenus.CreditsPage.ButtonClick`, whose entire case list sits
inside a block comment (`switch (Sender) { /* ... */ }`), so the package carries no `Case` token for them and the
chain reads 0 -- which is what a `switch` with no case *does*, not a `default:`-only list, as this page said until
2026-11-29. **136** of the **136** classes that carry both readings spell exactly as many `case` labels as their class has
`Case` tokens (the three that once read one or two *more* -- `TeamVoicePack` 8 against 6, `SGMenuInteraction` 13
against 12, `WeaponZoomInteraction` 5 against 4 -- were the dead build-guard labels and the commented-out
`PlayerSpeech`, which the census drops now; see *Two parts of the source are not labels of the build* below).

**The text census folds keyword case, and a token is not a statement.** UnrealScript folds `Switch`/`switch` and
`State`/`state`, and this build's own text spells `Switch(Role)` in `Actor.DisplayDebug`: the pattern was
case-sensitive, so **nine** `switch` statements were invisible, five functions' label groups were never found, and a
census that already knew the rule from the `State` blocks (`tools/text-branches.py`'s 55 capitalised declarations)
had it unapplied here -- **191** statements became **200**. The count then read **312** because the pattern counted
*tokens*, and **112** of this corpus's `switch` tokens are not statements at all: **111** name or compare the
`int Switch` parameter of the `ReceiveLocalizedMessage` family (`optional int Switch`, `Switch,` as an argument, and
the comparisons `if ( Switch < 7 )`), and **1** is a *function* named `Switch` -- `AdminBase`'s
`exec function Switch( string URL )`, the console command. So the corpus holds **200** `switch` statements, and exactly **one** of them is spelled without
parentheses (`CountTrigger.ChangeCount`'s `switch TriggerWhen`), not 112. A token opens a block only when it reaches
a `{` at paren depth 0 before a `;` or a `)` it did not open (`tools/text-switches.py`'s `switch_head`), and the
block census does not move with the rule: it still bounds **664** `break` statements in a `switch`, because the
**108** phantom blocks the token count opened carried no label -- though read alone (a window that holds only the
block) **28** `break`s bind to such a block, which is the reason the rule is a rule.

**A `default:` label is optional, and the corpus is the control.** Only **42** of the **198** lists spell one,
because the grammar does not require it; the `0xffff` terminator case exists in the token stream whether or not the
source writes a body for it. So `text_default` is not a count that should equal the switch count, and the census is
written to make that visible rather than to subtract it silently.

<!-- generated:text-switches -->
**The shipped source spells the switches, and on most classes it spells the same number of labels the token stream does.** **136** classes carry a readable `ScriptText` and at least one arm: **136** spell exactly as many `case` labels as their package has `Case` tokens, **0** spell more and **0** fewer, with **0** text-only and **0** bytes-only population(s) beside them.

**Corpus totals:** **200** `switch` statement head(s) and **844** `case` in the live text against **844** arm(s) and **198** terminator case(s) in `inventory/switch_arms.csv`, so the source spells a `default:` label for **42** of the **198** lists and a `case` label for **844** of the **844** arms. **200** of those heads sit inside a function body and all but **2** pair with a case list; the two that carry none are `ExtrasPage.ButtonClick` and `CreditsPage.ButtonClick`, a `switch` whose whole case list is a block comment (`switch_join.csv` reads 0 cases and 0 in the chain for both), so the package writes no `Case` for them at all. The token count is **312**: **112** of the corpus's `switch` tokens name something -- a parameter (`ReceiveLocalizedMessage(... optional int Switch ...)`), a comparison (`if ( Switch < 7 )`) or a function (`exec function Switch( string URL )`) -- and a token that reaches a `)` it did not open, a `;` before any `{`, or a declaration keyword of that `{` opens no block.

**An arm is matched by its own value, and that is what the label column in the arms census bought.** **715** of **844** arms find a `case` label with the same canonical value in their function's text; **129** more are paired **by position** -- either because every label in that list is a symbolic constant (`case MB_OK:`) with no value the corpus declares, or because the list's leftovers are one expression-valued arm (`case ConsoleHotKey:` compiles to a `Case` whose operand the VM evaluates, so the arm census reads it as `expr`/`InstanceVariable`) beside the one symbolic label the list has left. Both are a different reading from a value match and are counted apart; **0** are matched by neither -- an expression-valued case with no label beside it, or a text that is not the revision the package compiled.

**The source's symbolic labels are folded by the corpus's own enum declarations, and the declaring class's table is the authority.** **225** `enum` bodies in the class texts declare **1,642** members, **363** `case` label(s) are spelled as one of those members -- `case EInputKey.IK_Escape:` qualified or `case IST_Press:` bare -- and **29** are spelled as a hex integer (`case 0x26:`), which the integer rule reads as its value. A member's value is its declaration ordinal, so the arm's integer and the label meet as equal values; the two spellings agree where a function writes one and another writes the other: `UWindowPulldownMenu.KeyDown` spells `0x26` for the arm `WindowConsole.KeyEvent` spells `IK_Up`, and both names exist in this build's `EInputKey`. The same enum is declared again by classes that are not its owner and the declarations disagree: `TriggeredScript` declares `ETriggerType` with `TT_PlayerProximity` first, and a re-declaration without the commented-out `TT_PawnProximity` puts `TT_HumanPlayerProximity` one ordinal higher. A label folds through the table of the class that spells it, so `TT_ClassProximity` is 1 in `TriggeredScript.IsRelevant` and `SG1_TEALC` is 3 in `CommandInterface.ConvertEnumToName` (bare in a class that declares `InteractionType` beside `TranslationUser`), and **0** label(s) stay unfolded because no table places them.

**Two parts of the source are not labels of the build.** The mask reads them apart: **2** `case` label(s) sit inside a build-guard part this build never compiles (`SGMenuInteraction.KeyEvent`'s `#ifdefPS2` `IK_Tab`, `WeaponZoomInteraction.KeyEvent`'s `IK_Joy1` in the same guard); and **24** sit inside a block comment, in **6** class texts that comment out a switch -- of those, the two that a first-`*/` rule left live are `StargateContent.TeamVoicePack`'s `TAUNT` and `OTHER` cases, inside a whole disabled copy of `PlayerSpeech` whose own `ORDER` arm carries a second `/* */`, so the depth is counted (the arm count is the check: the package carries 6 arms for that switch, not 8).

**The `state` blocks come from the one header rule, and this reader's own pattern was the last copy of it.** The class texts declare **554** `state` blocks (`class-text-bodies.state_blocks`: `state Name`, `state() Name`, `state(0) Name`, `auto state Name`, `simulated state X extends P.Y` and the folded `State Name`); the plain, case-sensitive `state Name {` pattern this census carried sees **429** of them, so **377** function bodies were attributed to the class body instead of the state they sit in. The shapes it missed overlap: **56** spell `State`, **34** open with `state()` (`Engine.mover`'s `state() StandOpenTimed extends OpenTimedMover` among them), **36** carry an `extends` clause and **15** a modifier the pattern's `auto`-only prefix did not cover. Under the rule **1,695** bodies sit inside a state, against the local pattern's **1,318**, and **8** of the corpus's **200** statements fall inside one. A state's function is a second body the bytecode names apart (`WindowConsole.KeyEvent` is 3 arms and `WindowConsole.UWindow.KeyEvent` 14), so the join keys on the body: **2** joined function(s) carry a state in their path, over **26** arm(s).

**How an arm leaves agrees with the source, on the arms the text could be read for.** Of **844** matched arms, **844** leave the way the token stream says (`break` to a `break;`, `return` to a `return`, `continue` to a `continue`/`goto`, a loop's back edge to a `for`/`while` body that ends the case); the shared `case A: case B:` body is spelled with no body in **40** of them, and **10** of the arms that stop with no jump at all also end their source `case` with no `break`/`return`, **2** of the loop-back arms on a control construct.

**No arm's source body carries a `continue`, and none crosses a case boundary in this build.** The `text_continue` column of the arm rows reads each matched arm's own case body: **0** of the **844** matched arms hold one, and the block census finds **0** `continue` statement(s) inside a `switch` block at all -- **0** in a case arm, **0** in a `default:` body -- so the two functions whose `continue`s neighbour a `switch` (`GUIMultiComponent.mapcontrols`, `CommandInterface.executescriptcommand`) have theirs outside every block. The byte side says the same thing from the other direction: an arm that left by a `continue` jump would land off its list's end, and the `elsewhere` row of `inventory/switch_arms.csv` is **0**. A renderer can treat a `switch` as opaque to `continue` in this corpus.

The rows are `inventory/text_switches.csv` (`tools/text-switches.py`), one per class, per function and per matched arm; `make text-switches` re-runs the read, `--check-doc` re-renders this block from the committed artifact and `--check` holds the classifier to a synthetic stream, all without the dump.
<!-- /generated:text-switches -->

**How the arms were matched, and what the match is worth.** **715** arms find a label by **value** -- the source's
`case 'Music':` against the arm's `NameConst`, `case "mp3":` against a `StringConst`, `case 3:` against a byte or a
compact int. **129** more are paired **by position**, and only in a block whose every label is a *symbolic*
constant (`case ROLE_Authority:`, `case MB_OK:`) that the compiler folds to the arm's integer: those values cannot
be compared, so their order is the only evidence, and they are counted apart rather than folded into the value
match. **0** are matched by neither: every arm's case value names a label of its own list now, and the two
that needed the exception are named in the block above. **Twelve** functions carry more than one `Switch` (`Actor.DisplayDebug` five,
`UDebugMenuBar.MenuItemSelected` seven), so the join is done **block by block**: a function's arms are grouped by the
`site` the arm census gives them, its text is grouped into one label list per `switch` block, and each site is
matched to its own block. Matching all of a function's arms against all of its labels -- the first reading -- paired
an outer arm with the first case of the `switch` inside its own body.

**The exits agree on all 844 arms the source could be read for, and the fifteen that disagreed in the first
reading were four reader defects rather than four kinds of text.** The join said 772 of 787 before; every one of the fifteen was named and
re-read, and none of them was the source disagreeing with the compiler:

* **six** ended their source case on a `return` whose *string* carried a `;` or a `:` -- `StreamBase.ConvertToFileType`'s
  three `return ".m3u;.pls;.b4s";`-shaped arms and all three of `SavedGameInfo.GetTypeString` -- because the
  "last statement" cut was searched in the buffer that keeps literals. It is searched in the literal-blanked buffer
  now and the statement is still read from the one that keeps them;
* **five** open a **nested `switch`** as the first statement of their arm (`UWindowConsoleClientWindow.Notify` three,
  `UDebugMenuBar`/`UDebugMapListCW`/`UDebugVideoClient`'s `Notify` one each), so a flat label list ended the outer arm
  at the *inner* case: the arm's own `break` read as a fallthrough. A label now belongs to its innermost `switch`;
* **two** are the loop back edges (`StreamPlaylist.HandleDebugExec`'s `scripttags` and
  `StreamPlaylistManager.HandleDebugExec`'s `lists`): the arm's last `Jump` targets 118 from 150 and 188 from 250,
  both *inside* their own body, so the arm is running a `for` loop and does not leave by that jump. The census said
  `elsewhere` -- a `continue` -- and it says `loop` now, and the source's `for (...)` is the same reading;
* **two** are the `InsertInPlaylist` pair the previous note read as a text/bytes divergence, where the source
  **returns** and the arm looked like a fallthrough. It does not: the arm's last two tokens are `Return` then
  `LocalVariable bResult`, the operand of that return, which the parser hands over as a sibling (`Return` takes its
  expression as a following token). The arm ends on its `Return`, and there is **no** text/bytes divergence in this
  population -- the earlier claim is withdrawn.

**The break-less arms are confirmed.** **Ten** arms stop with no jump at all (**2** running into the next case's
code, **8** into the `default:` body), and **eight** of them carry a label the source spells and end their source
`case` with no `break`/`return` too, so the fallthrough is the source's and not the reader's. A decompiler therefore
renders these arms as falling into the next case's statements, and the `// End:0x` comments in
`~/sg1/work/UnrealScript` remain Sg1Tool's output rather than an oracle for it.

**What it does not settle.** The **129** positional pairings rest on an inferred label order, so their agreeing
exits corroborate the order rather than prove it, and no arm is left without an exit comparison at all; the **40**
shared `case A: case B:` bodies are spelled with no body in the source.

**The join is closed: every one of the 844 arms names a `case` label of its own list and leaves the way the source
spells it.** The previous reading placed **836** of **844** and compared **842** exits; the eight arms it could not
place and the five exits that disagreed were not text the package did not compile but five readings this page had not
made yet, each now a rule with its own evidence:

* **A label folds through the enum its own class declares.** The same enum is re-declared by classes that are not its
  owner and the declarations disagree -- `TriggeredScript` places `TT_PlayerProximity` first and a re-declaration
  without the commented-out `TT_PawnProximity` puts every later member one ordinal higher, which is why
  `TT_ClassProximity` (`TriggeredScript.IsRelevant`, arm 1) had no label and why the two bare members
  `SG1_TEALC`/`SG1_JACKSON` were "ambiguous" between `InteractionType` (3, 5) and `TranslationUser` (0, 1). A label
  now folds through the table of the class that spells it -- `CommandInterface` declares `InteractionType` itself, so
  its `ConvertEnumToName` arms 3 and 5 meet `SG1_TEALC` and `SG1_JACKSON` -- and the corpus-wide table, where a
  member must be unanimous, is only the fallback. `labels_ambiguous` is **0**.
* **A label in a build-guard part this build never compiles is not a label.** `SGMenuInteraction.KeyEvent` spells
  `case IK_T:` for the Xbox and `case IK_Tab:` for the PS2 beside it; the dead label cut the live arm's body at the
  guard, so a `break` read as a fall-through. The guard map `tools/text-branches.py` already measures (this image
  defines `XBox` and `DEBUG`) is applied to the labels now: **2** labels drop, and both arms' exits agree.
* **A `state` body's function is a second body under one name.** `WindowConsole` declares `KeyEvent` in its class
  body and again in `state UWindow`, and the bytecode names them apart (`WindowConsole.KeyEvent`, 3 arms;
  `WindowConsole.UWindow.KeyEvent`, 14). The join keyed on the function name alone and matched all 17 arms against
  one body's lists. A text span now carries the state it sits in, the arm path is read as
  `Class.State.Function`, and the two bodies are joined body to body: **2** bodies, **26** arms.
* **A block comment nests in this text.** `StargateContent.TeamVoicePack` comments out a whole copy of `PlayerSpeech`
  with `/*function PlayerSpeech(...` and that dead copy carries a `/* */` of its own, so a first-`*/` rule ends the
  outer comment early and leaves two `case` labels (`TAUNT`, `OTHER`) at file scope -- a shape no compiler turns into
  code, and one the package contradicts (6 arms for that switch, not 8). The mask counts the depth: **24** labels in
  **6** class texts are commented out and none of them is counted.
* **An expression-valued arm pairs with the one symbolic label its list has left.** `case ConsoleHotKey:` is a
  `var config byte` no enum declares, and the compiler emits its `Case` with an operand the VM evaluates, so the arm
  census reads `expr`/`InstanceVariable` and no value can meet. The list's leftovers are one such arm and one
  symbolic label, which is the same evidence the whole-list positional rule already used: **2** arms pair that way
  and are counted in `labels_by_position`, never as a value match.

What is settled is the reading: on every arm the corpus ships, the source's own `case` label says how it leaves.

## Every `break` in the shipped text, and which construct it leaves (measured 2026-11-18)

The page carried one number it could not decompose: the class artifact's `text_break` column reads **990** `break;`
statements in the live text against **628** arms that leave by a break jump, and the two are counting different
populations. `tools/text-branches.py --break-sites` (`make break-sites`; `inventory/break_sites.csv`, one row per
statement) names all 990 with the construct each one leaves, and the arms census gained the matching column on the
byte side.

**The 990 decompose exactly.** **664** leave a `switch` -- **630** inside a case arm and **34** inside a `default:`
body -- **323** leave a loop (**164** `for`, **134** `foreach`, **23** `while`, **2** `do…until`) and **3** are in no
construct at all. The arm figure is the arm census's own count one statement over: **630** arm breaks in the text
against **628** arms that leave by a `break` jump, and the two extra are the arms that carry a **second**, interior
break -- the shape this note was written to find.

**An arm's break need not be its last statement, and both readers now say which are not.** `inventory/switch_arms.csv`
gains `interior_break` (a `Jump` landing on the list's end *before* the arm's last token) and `interior_other` (any
other `Jump` there -- a loop's own edge or a nested switch's break), and the arm rows of
`inventory/text_switches.csv` gain `text_break_inner`. Measured: **2** arms carry an interior break and **2**
statements are one, on **both** readers and the same two arms -- `GUIComponent.MenuStateChange` arm 2 (`case 1`) and
`CommandInterface.GetPawn` arm 4 (`case SG_USER_CARTER`). Both arms also leave by a break at their end, which is
why the text's 630 is the stream's 628 plus these two. The control is the other interior jump: **74** arms hold
**146** of them and not one lands on the list's end, so the column is not merely "every jump in a body".

**The residue is three statements, and the fourth the previous reading carried was a reader gap.** **3** of the
990 sit outside every `function` declaration and all three are `TeamVoicePack.PlayerSpeech`'s commented-out body,
whose *nested* `/* … */` closes the outer comment early (the C rule the masker applies), leaving
`break; case 'TAUNT': …` live text that no declaration and no construct owns. The other one was an *operator*:
`MaplistRecord`'s `static final operator(24) bool == ( MapItem A, MapItem B )` writes its name as a symbol and its
priority in parentheses where a parameter list would start, so the declaration rule's identifier slot never saw the
declaration and the `break` in its body read as code inside none. `tools/class-text-bodies.py` reads both parts of
that shape now (`docs/PACKAGE_SCRIPT_TEXT.md`), so the site is a `break` inside `==` and the in-body count is **986**
of the 990. **1** sits inside a `#ifdef` part this build never compiles
(`PlayerController.SetupKeyBindings`). The census folds keyword case, and that is worth **2** of the 990: this build
spells `Break;` -- capitalised -- twice in `Engine.PlayerController`, so a case-sensitive read answers **988**.

**The operator body joins the stream by a name neither side spells the same way, and that is one text-only row.** The
two `==` bodies are **6** condition terms and **0** `JumpIfNot` tokens the branch census has a row for, so
`Engine.MaplistRecord.==` lands in `inventory/text_branch_functions.csv` as text-only and the page's text-only
population reads **35** where it read **34** -- and the six terms leave `terms_outside` (**779 -> 773**) as they move
from "outside every body" into one. It is not a disagreement about the code: the build exports the same two functions
under the compiler's own composed names, `EqualEqual_KeyValuePairKeyValuePair` (69-byte payload) and
`EqualEqual_MapItemMapItem` (182), which is exactly the name `tools/native-operators.py`'s `compose()` builds from the
symbol and its operand types -- and which `inventory/native_operators.csv` already carries for the `native` half. The
join keys a function by name, so a `==` on the text side and `EqualEqual_MapItemMapItem` on the stream side never
meet; composing the text declaration's name is the route (U23) -- and the text rule captures the operand types
now, because `tools/class-text-bodies.py`'s `declared_name` reads the parameter list and hands it to
`tools/native-operators.py`'s `compose()`. The row joins: `Engine.MaplistRecord.==` is the function row
`equalequal_mapitemmapitem` in `inventory/text_branch_functions.csv`, with **6** condition terms against **6**
`JumpIfNot` tokens, `else` 0 on both sides and verdict `agree`, and the text-only population is **34** again (the
empty then-arms took it to **31**; see *The text-only population is the guards* below).

**A `switch` may write no parentheses, and this corpus does it exactly once.** `switch TriggerWhen` is legal
(`GamePlay.CountTrigger.ChangeCount` is the site); a body census anchored on `switch (` cannot see that block at
all, so `tools/text-switches.py` matches the keyword and lets its body reader find the `{`. The earlier reading said
the form was used **112** times, which was the `int Switch` parameter counted as a keyword: the paren form and the
bare form together are **200** statements, and the block census's **664** `break` statements stand with the
statement-head rule as they did without it.

## The run between `FriendlyName` and the script: four words, measured (2026-11-28)

**Corrected 2026-11-29: the text start is a field, and a `#` line is not a statement.** Two readings under the
bullets below moved **250 of the 269 residue rows** into exact agreement, and both were the reader, not the shipped
text. (1) The class text begins where the `TextBuffer` export's own length field says it does -- `<9 zero
bytes><compact index length><text><NUL>`, accounting for the whole export on **2,319 of 2,319** `ScriptText` exports
-- and the token search this page described started **51 classes' texts in the wrong place** (inside a `/* ... */`
banner on 38, after blank lines or a leading space or tab on 10, after a `#ifdefPC`/`#exec` prologue on 2, after
`Class BotScarab`'s capitalised keyword on 1); a class that loses characters at its head reads one constant
`d_char` on every row, which is the whole `head` population this page called a different revision. (2) A body that
opens with `#ifndefPS2`/`#ifdefPS2` put the anchor on the `#` while `w2` named the first statement past the
directive, so those rows measured the directive preamble: **58 rows in 22 classes**. Then the last 19 were the
definition of "a body's first statement" rather than a difference in the text: the pair names the first statement
the compiler **compiled**, so an `#ifdefPS2`/`#ifdefPC` arm at a body's head is not one, a `local` declaration
split over two lines is not one, and a `const` inside a body is not one. `anchor()` skips the three, and the pair
is exact on **11,687 of 11,687** anchored rows -- `d_char` and `d_line` 0 on every row, and
`inventory/header_run_residue.csv` (`--residue`, dump-free) now holds **no change point**. The bullets below keep
the reasoning that produced the earlier numbers; the table under them is regenerated from the artifact.

`--start` fixed where the script begins (16 bytes past `FriendlyName`) without saying what those 16 bytes hold.
`UStruct::Serialize` (`0x000392b0`) says what: after `Super`, `Children` and `FriendlyName` (the archive's `+0x1c`
name method) it writes a dword behind the **`Ar.Ver() >= 0x77` gate**, two more dwords, and the script -- and the
build's packages are version **130**, so the gate fires and every `Function` payload carries a fixed four-dword run.

`tools/header-run.py` reads it out of every `Function` export in all 18 packages (`make header-run`,
`inventory/header_run.csv`, `--check` in `make ci`), one row per export:

* **`w0` is the gated field and it is zero in every payload that has one** -- 12,360 of 12,360. A reader that tripped
  over it would learn nothing, and the version gate (not the field) is what the four-word width comes from.
* **`w1`/`w2` are a source line and character offset**, and they point at the function's **body**, not its
  declaration: `w2` is the first character after the declaration's `{` (the column histogram peaks at 1 -- the body's
  own first line -- and `w2 - first token` is 0 on 6,269 rows). The pair reproduces against the class text cut where
  the compiler's line count started, and that is the **text start**, not the first `class `/`//` token: **52 classes
  begin with one or more blank lines before that token** (409 rows with one, 60 with two, 12 with four), the
  compiler counted them as lines, and the token strip every other tool makes swallows them -- so those classes' line
  word reads one (or two, or four) larger than the stripped text's own numbering. Walking the cut back over each
  leading `\r\n` (the artifact's `blanks` column) takes the exact count from **10,967 of 11,477** to **11,459 of
  11,572 (99.0%)**, with 405 of the 481 restored rows exact. Read against the raw buffer instead, the pair looks two
  lines early on three quarters of the corpus -- the reading this page carried before, which this measurement
  corrects. The 11 or 12 bytes in front of the text are a NUL run and a compact value whose width varies; none of
  them is a line the compiler counted, so the "two lines and ~95 bytes" this page used to blame were never there.
* **The pair names the position the text spells, and the text is a different revision wherever it does not.** Skip
  the `{`, the blank lines, the `//` and `/* */` comments and the `local` declarations and the first character left
  is the one the pair names (a declaration with no body names its `;`); an `ignores` entry is the one shape whose
  position is not a body, and the compiler records the character **after** the name there. That rule reproduces the
  payload to the character *and* the line on **11,417 of the 11,686** anchored rows, which is what makes the other
  **269 rows in 72 classes** a measurement rather than a parse: `d_char`/`d_line` record how far the shipped text
  sits from the compiled source before each position. **The pick comes before the residue, and it corrected this
  page's outlier.** 10,657 of those rows name their function at more than one position (a class declares an event and
  a state curates it out; a name is overridden in three states), and the pair -- nearest line, then nearest character
  -- chooses among them; the old shape-precedence order chose whichever shape matched first. The pick moves **88
  rows**, every one of them onto an `ignores` entry inside a state, and those 88 rows were the whole of the
  96,153-character / 3,503-line residue in `Engine.PlayerController` and the 92,706-character one in `BotSG`. With
  the pick, `PlayerController` differs **once, by 52 characters after `DualServerMove`**, and the largest residue in
  the corpus is 585 characters / 34 lines (`StargateHUD`, whose text ends short after `PlayMovieDirectFS`). **70 of
  the 269 rows are within four characters**, which is indentation rather than a different revision. The line word
  alone sees 113 of the 269, in 20 classes: those are the rows where the character delta is not a whole number of
  lines, which is why `d_char` is the wider instrument.
* **A per-class profile says which spans reproduce and which do not.** `--profile` writes
  `inventory/header_run_profile.csv`: per class, the samples in text order, the change points between them, and the
  characters between two exact samples (`exact_chars`), two samples off by the same constant (`const_chars`) or
  across a change point (`step_chars`, an upper bound on the difference). Over the **1,201** classes whose text holds
  a measured position, **4,056,310** characters are confirmed to the character, 78,431 sit at a constant offset and
  103,383 across a change point. The shapes name the finding: **1,129** classes are `clean`, **27** `head` (one
  constant offset at every sample, so the class head differs and everything after it reproduces), **3** `tail` (the
  text ends early) and **42** `interior`. The text is therefore **not a prefix of the compiled source and not a
  truncation of it**: **23** of the 42 interior classes are a single pulse -- the delta rises at one declaration and
  returns at a later one -- so the difference is one stretch of the class, and `max_step_after` names the declaration
  it follows (`HaakenMK1Weapon` 323 characters longer after `GetFireStart`, `ShieldEffect` 212 after `SetColour`,
  `PlayerController` 52 shorter after `DualServerMove`).
* **`w3` is the script's size in memory** (`--sizefield`'s field, 11,687 of 11,687): this artifact re-derives it
  from a second path as a control -- equal to the stored script on 2,141 rows and never smaller.
* The population: **12,360** payloads carry the run (11,687 scripted + 673 scriptless). The 112 operator
  declarations are refused by `locate()` because they write `PreOperator`/`Operator`/`PostOperator` names in front of
  the header (`--baseline`'s `unaligned`), and the artifact records that status rather than dropping the rows.
* **10,657 rows name the function at more than one position** (overrides and state declarations), so the artifact
  carries the candidate count (`decls`) and the position the pair picked, not an average that would hide the
  ambiguity. Both of the pair's words are needed: the line alone cannot separate two states' declarations of one
  name, and the character alone would let a long line elsewhere win -- the two orderings pick the same candidate on
  every row.
* **A declaration the tree's pattern cannot spell is still a declaration -- and an `ignores` entry is not a
  declaration at all.** The rows the strict pattern misses are **80** that spell a `delegate`, **13** that put their
  modifiers between `native(` and the keyword (`native(225) static final function float VSize(...)`) and **193**
  entries in an `ignores ...;` list, where the compiler writes a stub `Function` per ignored event. The tree's own
  pattern is untouched -- this fallback is the header's need, not a second declaration census -- and `decl_kind`
  records which shape the pair picked. The stub's position is the character after the name on 193 of 193 rows; the
  single row with no declaration anywhere is `StargateContent.BotScarab.DoBury`, whose class head is the one the
  earlier revision of this page named.

<!-- generated:header-run -->
| measure | answer |
|---|---|
| `Function` payloads carrying the run | **12472** of 12472 exports (11687 scripted, 673 scriptless; the 112 operator declarations carry it too, read without the name test) |
| `w0` == 0 | **12472 of 12472** -- the dword behind `Ar.Ver() >= 0x77`, live at version 130 and always zero |
| `w3` >= the stored script | **12472 of 12472**; equal on 2141, larger wherever the script carries a compact index operand (`w3` is the in-memory size `--sizefield` measures) |
| `w1`/`w2` are a (line, offset) pair | the line `w2` falls on is `w1` on **11687** of 11687, within two lines on **11687**; 0 above and 0 below |
| the count starts at the text start | the text begins where the `TextBuffer` export's length field says it does, so **406** rows in **41** classes open with a blank line, and the count is exact on **406** of them |
| the pair names a position the text spells | a declaration's is its body's first statement (`anchor`), an `ignores` entry's is the character after the name; both are exact (`d_char` and `d_line` 0) on **11687** of **11687** anchored rows |
| how many positions the text offers | **11687** of 11687 rows place the declaration, **10658** of them at more than one position; the pair picks the one it names (nearest line, then nearest character) |
| the `ignores` rows are the compiler's stub list | **193** `Function` exports answer to an `ignores ...;` entry, and on **193** of them the run points at the character **after** the name in that list |
| the rows it cannot place | **none** -- every anchored row's pair is the character the text names |
| what the pair confirms | over **1201** classes and 11687 samples, **4238626** characters of the class text sit between two exact samples, 0 at a constant offset and 0 across a change point |
| the residue by class shape | **1201** classes are `clean`, **0** `head` (one constant delta: the text reproduces after the head), **0** `tail` (only the last sample is off) and **0** `interior` (the delta comes and goes) |
| where the delta moves | **nowhere**: no row's pair disagrees with the position the text spells once an arm this build did not compile, a `local` and a `const` are read as declarations and not statements (`inventory/header_run_residue.csv` is empty) |
| the two words agree | `w2` falls on `w1`'s line on **every** row (11687 of 11687) once the text starts where the export says it does: the head this reader used to cut was the only thing that separated them |
| the declaration the pair picked | **11687** of 11687 scripted rows: 11401 strict, 80 `delegate`, 13 with the modifiers the pattern hides, 193 an `ignores` entry, 0 by none |
| the operator payloads' front | **112** of 112 operator payloads decode the same six-value front; the sixth value names an operator symbol (`front5`) on **112** and the export's own name on 0 |
<!-- /generated:header-run -->

## Not measured

* **Where a script starts inside a `Function` payload (U13).** The tail is solved (above), the header's encoded part
  is a fixed size, and the offset is now measured **three ways** by `python3 tools/uscript-dis.py --start System`:

  1. **The payload's floor.** An empty body still costs the epilogue and the trailer, so the smallest payload after
     `FriendlyName` is the fixed run plus 3 plus 7 — or plus 9 for a Net function. Over 12,360 payloads that floor is
     **25 bytes**, with the two spikes at **26** (1,380 payloads) and **28** (801): `16 + 3 + 7` and `16 + 3 + 9`.
     A 12-byte run would put the floor at 22, where nothing is ever seen.
  2. **How deep the walk from `name_end + 16` gets.** A wrong start desynchronises within a token or two; this one
     walks to the epilogue. (**Corrected 2026-11-12:** a walk also succeeds from almost *every* other delta — see
     "Where the script starts, anchored on the shipped source" — so this count is the opcode table's coverage and
     not a locator.) Of the payloads whose epilogue is at the 7-byte trailer position, **11,269 walk all the
     way**, 28 stop between 16 and 63 bytes, 36 between 64 and 255, 11 beyond 256 and 6 between 4 and 15 — the
     remainder is the opcode table's coverage, which the `index` correction above cut from 4,022 refusals to 81.
  3. **What the dword 16 bytes past the name is.** It is what a `ScriptStorageSize` field would carry, and it is
     **not that**: against the physical script length it is larger in **9,298** payloads and equal in **2,052**, never
     smaller. **Updated 2026-11-12:** the fourth word is identified — it is the script's size *in memory*, with
     every compact index operand widened to four bytes (`--sizefield`, "The dword before the script is its size in
     memory") — so it is larger than the stored script wherever the script has an index operand. The conclusion
     stands and for the same reason: no length field is needed there, because this one is not the stored length;
     the loader knows the payload's `SerialSize`, which fixes the script's end without reading a length.

  **So the script starts 16 bytes past `FriendlyName`, and every count in the earlier sessions can be read against
  that.** All four words of the run are named now -- the gate field, the body's (line, offset), and the size in
  memory ("The run between `FriendlyName` and the script", above) -- so what is left of the header is the residue
  and not a word: **269 rows in 72 classes** carry a character or line delta against the text (`d_char` up to 585
  characters, `d_line` up to 34 lines, 70 of the rows within four characters), and the per-class profile above says
  which spans of the text the pair confirms and which it does not -- a text-versus-source difference, not a counting
  rule, with U46 carrying what would settle the direction. The table's unnamed opcodes are the other open item: the header's encoded part is a fixed four values for a
  `Class` and five for a `Function` whatever their child count (`--header` reports the per-position classification),
  which is why the per-child `Children`-chain model this document used to propose is dead — and its +1/+2/+3
  residuals were the compact encoding's widths.
* **Operand semantics -- measured, and the receiver is read from the expression in front of the call.** What the
  reference operands *name* is measured per opcode (`--resolve`, above): objects for the variable, cast and
  final-call tokens, the name table for the virtual and global calls and `NameConst`. The `0x05` switch's byte is
  settled above (the compared value's width). By-name sites are now placed four ways: 8,321 on the caller's chain,
  2,290 by the one class in the corpus that declares the name, 2,641 on the **receiver's** chain and 6 on the one
  descendant below the receiver that declares it -- the receiver is the expression the emitter evaluated in front of
  the call, and its declared type names a class (a property's from `class_properties.csv`, an import's from the owner
  class its outer names, an array element's from its array, a local's from the class's own `ScriptText` or an
  ancestor's, and a call result's from the callee's declared return type). What is left
  is **three named rows**, not the 249-over-111 this bullet carried before the two reader fixes above: the census
  block in "The calls the scripts make" is the current count -- **3** object expressions with no recorded type,
  **38** receivers typed to a class whose chain declares no name (one shape, `Outer`, explained there), and **7**
  with a completed value in front -- and `--lists N` prints every one of them by package, class, function and
  reason; see that section for the reason split, the shuffle control and the reading ambiguity.
* **`0x60..0xff` -- measured, and not reserved.** The walker's rules for them are native calls and the token is the
  slot itself, one byte below `0x100` and two bytes at or above it: 48,422 sites, 42,056 of them naming a `native()`
  declaration on the caller's chain, and the body at each direct opcode's `GNatives` slot spelled `exec<Function>` by
  the image's own record for 111 of the 120 opcodes. The residue is 6,366 sites whose caller's chain or class the
  inventory does not carry, and the extended calls into classes the script half never declares (Canvas). Arity is
  constant per opcode and agrees with the declaration. `--native-calls`, above.
* **Compressed scripts — measured negative.** `UStruct::Serialize` appends a `'G'` marker when a script is stored
  compressed. Every one of the **2,319 `Class` payloads** was tried at five offsets after `FriendlyName`, with four
  leading-byte skips and both zlib framings, looking for an inflate that starts with a `Return` opcode or ends on the
  marker: **none decodes**. A class carries no epilogue either (2,319 of 2,319), so a class's script is not stored the
  way a function's is — this table describes the uncompressed walk, and that is the whole of it.
* ~~**Whether every shipped script walks clean.**~~ **Measured** (`make opcode-refusals`): 11,602 of 11,687 payloads
  walk clean and the **85 that do not are now rows** — package, class, function, offset, opcode and case — in
  `inventory/opcode_refusals.csv`. The engine does not assert on these, so they are the table's gaps and not the
  corpus's damage; two families account for 16 of them (below).
## The 85 refusals, one row each (measured 2026-11-09)

The section above counts the corpus and names the tail of failures in a sentence. `tools/uscript-refusals.py`
(`make opcode-refusals`, `inventory/opcode_refusals.csv`, `--check` in `make ci`) holds every payload with an
epilogue against the table and writes the row a fix needs: package, class, function, script length, the offset the
walk stopped at, the opcode there, the refusal case, and the walker's own sentence.

**11,602 scripts walk clean and 85 refuse**, which settles the "not measured" item below — it is the same 11,602/85
the payload census reported, now with rows.

| case | refusals | what stops |
|---|---:|---|
| `bad-token` | 46 | an opcode the table calls the walker's bad-token case |
| `parameter-list` | 20 | a `0x16`-terminated list that never reaches its terminator |
| `label-table` | 16 | a `0x0c` label table whose entries do not reach a zero entry |
| `operand-bytes` | 2 | an opcode with fewer operand bytes left than the table says |
| `string` | 1 | a string operand with no NUL |

| package | refusals |
|---|---:|
| `StargateMenus.u` | 27 |
| `Engine.u` | 23 |
| `StargateGame.u` | 11 |
| `UWindow.u` | 11 |
| `GUI.u` | 5 |
| `StargateContent.u`, `UDebugMenu.u` | 3 each |
| `GamePlay.u`, `IpDrv.u` | 1 each |

**They are not spread evenly through the scripts.** The median script is 168 bytes and the median refusal is at
**71% of its own script**; 40 of the 85 stop inside the last 16 bytes, none inside the last 2, and the smallest
remainder is 4. So the walk consumes most of a body and dies on a token near the end. The obvious hypothesis is
therefore that the walker's range is one token too long — **and that is wrong**: `--tail-cut` re-walks each refused
script with its last 3, 7 and 11 bytes removed and rescues **0, 0 and 4**, the four being the rows whose failing
token *is* the bytes cut. The offsets stand.

**Two families account for 16 of the 85, and one of them is a single function.** All 13 label-table refusals that
stop with exactly **11 bytes left** are `StargateMenus.u`'s `InternalOnXControllerEvent` — 13 scripts, one function,
one token shape, one fix. Its other two refusals are at different offsets, so the function is the corpus's worst
single case (15 of 85). The other family is `InternalOnChange`, three 11-byte scripts that stop at offset 5 with 6
bytes left, and there the failing byte differs between them — `0x42`, `0x49`, `0x54` — which is what a bad operand
width in the token *before* offset 5 looks like, not three separate opcode gaps.

The remaining 69 are a long tail: 45 distinct function names, no offset repeated more than three times, and the
`bad-token` rows alone spread over 37 distinct opcodes with 1–6 rows each. That is the honest shape of the residue —
a per-function tail, which is why the table correction that took the corpus from 3,444 to 11,602 was worth the
session and the last 85 are not one more such correction.

## A single table row cannot fix the 79 refusals (measured 2026-11-14)

`inventory/opcode_refusals.csv` holds **79 rows** today (85 when the section above was written) against a corpus of
**12,153 `Function` exports, 11,289 of which walk** (`docs/MATCHING.md`; 12,472 and 11,687 after the index learned
the class path and this tail closed — *What a function is keyed by*). The question the rows raise next is not
which opcode is missing but **whether the row is wrong or the stream is already off when it gets there**.
`tools/uscript-refusals.py --candidates DUMP/System` (`make refusal-candidates`) holds every other row fixed,
replaces only the pattern of the opcode the walk stopped on -- twelve candidates, `bytes:1` through `bytes:8`,
`index`, `expr`, `parms`, `labeltable` and no operand at all -- and walks every payload that stopped there again.

**36 distinct stop opcodes. On 22 of them (60 refusals) several unrelated candidates recover exactly the same
payloads**: `0x0c` `LabelTable` 15 of 16 under no operand, `bytes:5` and `bytes:6` alike; `0x03` `BadToken` 4 of 4
under no operand; `0x49` 3 of 4 under `bytes:1`, `bytes:8` and `index` alike. A width that makes a payload walk by
skipping bytes is not a rule, and the same recovery under patterns that disagree about the operand is the signature
of a stream that was already desynchronised -- any shift of it lands on the epilogue. **On 13 of them (17 refusals)
nothing recovers at all** (`0x6c`, `0x50`, `0x57`, `0x51`, `0xbf`, `0x4e`, `0x79`, `0x4d`, `0x3d`, `0x12`, `0xbe`,
`0x73`, `0x34`), which is the same negative from the other side. Exactly **one** stop opcode has a candidate with no
rival: `0x4a` under `bytes:8`, and it recovers one of that opcode's two payloads.

So the tail is not a per-opcode one: **51 of the 79 walk again under some single-row change and none of those
changes is a rule, and 17 walk again under no single-row change.** What would settle a row is an anchor *upstream*
of the stop -- the token before it, read against a copy of the script a guest holds (`tools/xemu/script-ram.py`) --
not another candidate in this table. The report prints the tie count per opcode so a future candidate is judged by
whether it has a rival rather than by how many payloads it rescues.

## The Case row read its value twice, and the refusals are 1 (measured 2026-11-14)

The section above is a tail because of a defect in one row, and group 7's own handler says which way the row is
wrong. At `0x00039d26`:

    39d26  push eax ; push edi ; call 0x37080          ; walk the token that follows
    39d2d  mov ebp,[esi] ; add ebp,2 ; mov [esi],ebp    ; the cursor advances by two
    39d3c  cmp WORD PTR [eax+ecx-2],0xffff              ; the two bytes it just passed
    39d43  je 0x39e38                                   ; 0xffff -> group 5's no-operand handler
    39d49  jmp 0x399a7                                  ; otherwise group 9's one-nested-token handler

So `EX_Case` is **one 2-byte value, then one nested token unless the value is `0xffff`** -- which is exactly what the
table's own note said and what its pattern did not: `bytes:2,case` read two fixed bytes *and* a 2-byte case value,
i.e. the value twice, and so ate the first two bytes of the token behind it. On a switch whose last case is the
`0xffff` terminator the second read landed on the bytes after it, which is where the refused walks stopped.

| reading of `0x0a` | payloads walking (of 11,687 with an epilogue) |
|---|---:|
| `bytes:2,case` (committed until this measurement) | 11,608 |
| `case` | **11,686** |
| walking only under the old row | 0 |
| walking only under the new row | 78 |
| walking under neither | 1 |

No payload walks under the old row and not the new one, so the correction is strict rather than a trade. With it
committed, `inventory/opcode_refusals.csv` goes from **79 rows to 1** -- `StargateGame.u`'s
`VoiceSelector.DiscardRecentlyUsedVoices`, a `0x5e` bad-token -- and `inventory/matching_baseline.csv`'s scripted
ceiling from 11,289 to **11,367**.

**The sixteen label-table rows were this defect, not a label table.** Every one of them recovers under the corrected
row, and in each the `0x0c` is not a token the walk reaches at all: it is an operand byte read by the token in front
of it -- in the thirteen `StargateMenus` pages a one-byte compact name index (value 12) after a `1c`
`FinalFunction`, which is the call the page makes on the way out. **Two sentences here were wrong about the table
itself, and both were a count over the wrong population.** "The 8-byte entry" came from the handler's `add
eax,8` -- but that step is the entry in the loader's **widened** buffer, where the name index is four bytes, so the
stored entry is a **compact name index plus a 4-byte offset** (five or six bytes, not eight) and the table ends on
the **None name**, not on a zero dword; and "the
shipped compiler emitted no label tables" is true only of `Function` payloads (**0 of 11,687** walking payloads
reaches a `0x0c`). A `State` payload carries one: **166** of the 553 do, **326** entries in all, and every entry is
a token start in the widened code (`tools/state-code.py`, `docs/systems/AI.md`). `0x00039d4e`'s loop is right on
its own terms; the widths were the page's, not the image's.

That also retires the "anchor upstream of the stop" question the previous section left open: the stream was not
desynchronised by a missing width, it was over-read by one row, and the anchor that settles it is the handler's own
two-byte compare.
## The last refusal was the StructCmpEq reference, and the corpus walks whole (measured 2026-11-14)

After the `Case` correction `inventory/opcode_refusals.csv` held one row, and `tools/uscript-refusals.py --context`
says the stop opcode is not the row at fault. `StargateGame.u`'s `VoiceSelector.DiscardRecentlyUsedVoices` stops at
script offset `0x3f` on `0x5e` -- a byte in the walker's bad-token band -- inside two enclosing tokens: `0x37
JumpIfNot` (`bytes:2,expr`) and `0x3a StructCmpEq` (`bytes:4,expr,expr`). Group 24 is
`StructCmpEq`/`StructCmpNe`, and its handler reads that operand **once, as a dword**:

    491eb  mov eax,[esi+0xc]      ; frame->Code
    491ee  mov ebx,[eax]          ; the operand is one dword ...
    491f0  add eax,imm            ; ... and Code advances by four
    491f4  mov [esi+0xc],eax
    491f7  mov edi,[ebx+0x40]     ; and it is *dereferenced*: a UStruct, not a value

A four-byte value cannot be dereferenced, and the file does not hold one: in `IpDrv.u`'s
`ClientBeaconReceiver.ReceivedText` those four bytes are `01 36 23 1a` (`0x1a233601`). A two-byte operand in the
file that is a four-byte slot in memory is this format's **compact index**, widened at load like every other index
operand (`--script --hex` renders it as four `??`). So group 24 is `index,expr,expr`.

| reading of group 24 | payloads walking (of 11,687 with an epilogue) |
|---|---:|
| `bytes:4,expr,expr` (committed until this measurement) | 11,686 |
| `index,expr,expr` | **11,687** |
| walking only under the old row | 0 |
| walking only under the new row | 1 |

The shipped source agrees on the shape: the body is `if( RecentlyUsed[i] == FullMatch[j] )`, a struct comparison,
so the token carries exactly two nested expressions -- `expr,expr` with no operand refuses at `0x155`, which is what
rules the no-operand reading out.

**A second field confirms the width, and the residue it left is now empty.** The dword at `name_end + 12` is the
script's size with every index operand widened to four bytes (`--sizefield`), so a correct widening rule has to
predict it: **11,687 of 11,687** payloads agree (100.00%), against 11,683 when this row landed. The four rows that
were still off -- dword values of 261,119 and up, recorded here as "not lengths at all" -- were a **read** offset,
not a format: those payloads carry the export's name as their **fifth and sixth** front value, and `--sizefield`
still had a private front decode that stopped at the first match, so it read the field two bytes early while
`locate()` (six values) had the right name end all along. `--sizefield` prints them as `the front's sixth value
repeats the export name, so the name end is the second one: 4 payload(s)`, and `residue by sign: {}` is the check
that no row is left.

With it committed the corpus has **no refusals**: `inventory/opcode_refusals.csv` is a header, 11,687 of 11,687
scripted payloads walk end to end, and `matching_baseline.csv`'s scripted ceiling is **11,368**. The rival is worth
naming rather than hiding: on this one token `bytes:2,expr,expr` closes the script as well as `index,expr,expr`, and
only the handler's dereference and the size-field agreement separate them -- `--context` prints the rival.
`--context` also reports which enclosing token a re-patterning would close the script with, so the next refusal
starts from the enclosing chain instead of from the byte where the walk stopped.


## Where a jump goes: the operand is an offset into the widened code

`tools/jump-census.py` tests the walk from the other side. A `Goto('Label')` in the source is a `Jump` in the
bytecode and the label's name is not in the payload at all -- the corpus carries **no** `LabelTable` (`0x0c`) and
**no** `GotoLabel` (`0x0d`) token in any of the 11,687 **`Function`** scripts that walk -- so a jump's 2-byte operand is the only
thing left, and it has to point at the start of an instruction.

**The token is the `State` container's own, and it is there.** A state's label block compiles into the `State`
export's payload rather than into a `Function`, and **166** of the 553 state payloads carry one: a table's entries
are an archive compact name index and a 4-byte code offset, the table ends on the **None name**, and the script
then ends on the `0x47` marker `UStruct::Serialize` appends on save. That end is what makes a walk the state's
code -- the payload is `<header><script><0x47><22-byte UState record>` -- so the anchored walks carry **29,859** of
the 57,297 state payload bytes and **610** `JumpIfNot` exactly. The other **387** payloads are 47-52 bytes: a header
and that record, whose `LabelTableOffset` is `0xffff` -- no table, so no code and no code pointer at all. **100**
of the 387 are a state an ancestor class declares by the same name and only **25** of those ancestors carry the
table, so the code is inherited in 25 and in the other 287 the body compiled to nothing -- which is why they used
to read as a residue of short "code".

**The record's WORD is where the table lives, and it is in the loader's code, not in the file's.** `LabelTableOffset`
is the label table's first entry measured in the code as the loader rebuilds it, every compact `index` operand
widened back to four bytes, so every file-space framing of it failed: it equals that widened offset in **166 of
166** anchored payloads and reads `0xffff` in the 387 with no table. The widened offset depends on where the walk
starts, so the field pins the start as well, and it is the start that leaves **no** `LocalVariable` token in the
stream: **543** of them -- all header tail -- disappear across the 166 payloads. The code's own jump operands then
land on token starts **863 of 863** (758 of 835 under the old starts), which is the same space and therefore the
control: a jump operand is an offset into the widened code, exactly as `FFrame::Code = Node->Script + operand`
(`0x00047788`) computes it. `tools/state-code.py` takes the start from the record now and keeps the most-tokens
rule only as the fallback for a payload whose field fits nothing. So "the build
never emits a label" is true of the function half and false of the state half: there **166** tables decode to
**326** entries, every entry's offset is a token start in the widened code and every name index resolves, and
**154** of them besides the implicit `Begin` are labels the state's own text spells (**0** text labels have no
entry) -- `tools/state-code.py`, `inventory/state_code.csv`, `docs/systems/AI.md`.

    python3 tools/jump-census.py --system DUMP/System -o inventory/jump_census.csv

<!-- generated:jump-census -->
**23,787 of 23,787** `Jump`/`JumpIfNot` operands (**100.00%**) equal the **guest-space offset** of a token start -- an offset into the script as the loader widens it -- over **6,128** scripts. The three file-space readings are the control, on the same sites: **absolute** 5,497 (23.11%), **unsigned relative** 3,257 (13.69%), **signed relative** 3,257 (13.69%). The chance levels are counted over those same scripts, not the whole corpus: a token start is **33.49%** of a byte in the widened layout (412,686 of 1,232,153) and **45.22%** in the file (412,686 of 912,538), so the guest reading clears chance by the whole population while every file reading lands at or below it -- the operand is written in the layout `FFrame::Code = Node->Script + operand` computes against, and the file is not that layout.

**0** operands land on the epilogue's first byte and **0** run past the script's widened length, so no edge dangles; **0** land on no token start under any of the four readings. The corpus carries **0** `LabelTable` (`0x0c`) and **0** `GotoLabel` (`0x0d`) tokens -- in `Function` payloads, where a source `Goto('Label')` therefore keeps no name: the compiler resolved it to an offset and the runtime never looks one up. A `State` payload is the other half and keeps them -- its table's entries are the state's labels, each a widened token start (`tools/state-code.py`, `docs/systems/AI.md`).


The same walk counts the switch's case list: **1,044** `Case` tokens, **844** of them a link to the next `Case` of their own list in the widened code and **200** the `0xffff` terminator, with **18** of the links skipping a case token because the list belongs to a switch inside a case body. `inventory/jump_graph.csv` writes one `case` row per link from its own walk and `--cross-check` holds the two counts together, so this is one fact measured twice rather than a file agreeing with itself.
<!-- /generated:jump-census -->

**The fourth reading is the widened code, and it is the one that holds -- in both halves.** `Jump` adds its operand
to the memory script (`FFrame::Code = Node->Script + operand`), so a file-space offset sits at chance by
construction, which is what the three control readings above measure. In the `State` payloads **863 of 863** jump
operands land on a token start in the widened code (`tools/state-code.py`, `docs/systems/AI.md`), and this census
runs the same test over the 11,687 `Function` scripts: **23,778 of 23,778**, no operand past the script's widened
length, none on the epilogue. `--cross-check` holds that count to `inventory/jump_graph.csv`, which derives the same
map in its own walk, so the two artifacts are one fact measured twice rather than one file agreeing with itself.

The two exec handlers settle what that operand is, and it is not the file's layout:

* `Jump`, slot 6, body `0x000476e0`, ends `mov edx,[esi+0x4]` / `mov eax,[edx+0x48]` / `add eax,ecx` /
  `mov [esi+0xc],eax` (`0x00047788..0x00047796`): `FFrame::Code = Node->Script + operand`.
* `JumpIfNot`, slot 7, body `0x000477a0`, reads the word first (`movzx edi,[eax]`, `add eax,2`), evaluates the
  condition, then takes the same route (`0x00047837..0x0004783f`).

`+0x48` is the object's script pointer, i.e. the buffer the loader has **already widened**, and the loader does not
adjust the operand when it widens -- which is why every file-space reading lands at or below chance. That base is not
missing: it is the size `--sizefield` already measures. The script's memory image is its file with every index
operand at four bytes and nothing else moved, so the operands are **guest-space offsets** and both tools rebuild
them from the file -- this census puts every one of them on a token start and `tools/jump-graph.py` turns the same
reading into edges (next section).

## The jump graph: an operand is the guest copy's offset

`tools/jump-graph.py` (`make jump-graph`; artifact `inventory/jump_graph.csv`, one row per edge plus per-package and
census rows) reads every `Jump`/`JumpIfNot` operand as an offset into the **widened** script the exec handler adds
it to. The whole corpus then closes: each of the 23,778 edges lands on a token the runtime can enter, in file space,
and a walk over those edges reaches 95.62% of the statements in the 6,127 scripts that carry a jump.

**The model is one this project already measured, in another reader.** `--sizefield`'s ladder established that the
dword at `name_end + 12` equals the script's file length plus `sum(4 - width)` over its index operands on 11,687 of
11,687 payloads (U13), i.e. the memory image is the file with every index operand at four bytes. A jump's own
operand is *not* one of them -- `07 cd 00` is `07 cd 00` in the copy -- so the file-space readings were always going
to miss: the offset is written in the widened coordinate space, which is why the serializer's shrinking of the index
operands moved every target the file can name. The compiler patched jumps against the layout the loader restores.

**The guest agrees copy by copy.** `tools/jump-graph.py --guest RAM` places a script in an existing `pmemsave` image
with `tools/xemu/script-ram.py`'s aligner and reads the *copy's own* token starts -- the widths the alignment found,
not the model's -- then asks where each operand lands. Over the **80** copies placed in `menu1/ram.bin` and
`xemu/findtext3/ram.bin` (40 each, the run's cap per image) the aligned guest length equals the model's on every one,
the copy's start set equals the model's on every one, and all **348** of their jump operands land on a start of the
copy (measured 2026-11-17). The guest side prints offsets and counts only;
the image stays on the desktop.

<!-- generated:jump-graph -->
**23,787 of 23,787** `Jump`/`JumpIfNot` operands (**100.00%**) equal the **guest-space offset** of a token start under the widening model, against a guest base rate of **33.49%** (412,686 of 1,232,153 widened bytes) and **5,497** (23.11%) for the same population read as a file-space absolute offset -- the operand is the offset into the buffer the exec handler adds it to, and the compiler wrote it in the layout the loader restores.

**0** operands run past the script's guest length and **0** land on no token start, so the graph has **23,787** edges over **6,128** scripts -- **22,277** forward and **1,510** backward (a loop backedge). A walk from each script's first statement over those edges and fallthrough reaches **92,065 of 96,283** statements (**95.62%**); the **11,714** `EndOfScript`/`EndFunction` terminators are left out of that count -- nothing jumps to them.

**4,218** statements are unreachable, in **4,047** runs over **3,455** scripts, and the statement in front of a run says what they are: **4,111** follow a `Return` (3,940 runs), **107** an unconditional `Jump` (107 runs), **0** anything else. **3,905** of the runs are a single statement; **3,344** statements are their script's own last one and **3,228** of the unreachable `Return`s follow another `Return` -- the compiler's implicit return after an explicit one. **3,354** are `Return` tokens and **603** `Jump`s; **92** are an `IteratorNext`, **89** of those behind a `Jump` that lands on the instruction past it (a loop exit over the iterator step).

**The 107 unreachable statements behind an unconditional `Jump` are two shapes, and the page names them now.** **89** are the loop exit's own skip: the `Jump` lands on the statement just after an `IteratorNext`, so the iterator's step has no entry and the code resumes at `IteratorPop`. **17** are the compiler's **skip-the-else** `Jump`: the then-arm ended in a jump away (`break`/`continue`/`return`), so the `Jump` that would step over the `else` arm is unreachable -- and the branch's own `JumpIfNot` lands on the statement right after it, i.e. the else arm begins there, in **17 of 17** of them. **1** is a dead `Jump` whose target is its predecessor's own target, and **0** are anything else. So none of the 107 is dead *source*: the first shape is the loop's housekeeping and the second is the `if`/`else` codegen's, and a decompiler that prints the second as unreachable code is reading its own arm pair backwards.

**1,044** `Case` tokens carry a switch's case list, and **844** of them are a link: the operand is the **guest-space offset** of the next `Case` of the *same* list, resolved in **844 of 844** (**100.00%**), and the other **200** are the `0xffff` terminator. **18** links skip a case token because the list belongs to a switch inside a case body, and **0** case(s) needed the forward scan. The chain is the handler's own reading -- `execSwitch` (`0x0004ca20`) sets `Code = Node->Script + operand`, steps one byte past the `Case` opcode and reads the next word -- and it replaces the scan this page used to assume: every script's dead set is the same size either way (4,218 statements), so the scan was not wrong, only unproven.

| package | scripts | jumps | tokens | unreachable |
| --- | ---: | ---: | ---: | ---: |
| AmbientCreatures | 54 | 185 | 586 | 17 |
| Core | 4 | 15 | 41 | 3 |
| Editor | 20 | 155 | 579 | 13 |
| Engine | 1754 | 6567 | 21329 | 804 |
| GUI | 405 | 1529 | 5070 | 230 |
| GamePlay | 192 | 654 | 2153 | 133 |
| IpDrv | 36 | 182 | 596 | 32 |
| Sharpeffects | 21 | 82 | 268 | 0 |
| StargateContent | 883 | 2764 | 9240 | 273 |
| StargateGame | 1882 | 8248 | 26102 | 884 |
| StargateMenus | 168 | 478 | 1868 | 113 |
| StargateVehicles | 233 | 720 | 2802 | 83 |
| Stargateeffects | 18 | 39 | 163 | 0 |
| UDebugMenu | 111 | 601 | 2866 | 9 |
| UPreview | 9 | 21 | 117 | 1 |
| UWindow | 338 | 1547 | 5519 | 84 |

<!-- /generated:jump-graph -->

**Three modelling decisions, each of them a measurement.** A **switch** body is not reached by a jump: `execCase`
scans forward to the next `Case` token when its value does not match, so the tool adds that scan as an edge -- without
it every switch body looked dead (18,629 of 107,880 statements in the first pass, and the three worst scripts were
`Case` runs). An **expression** is not a flow node: only statement tokens can be a jump's target, so reachability
counts those (a first version counted every child token and reported 77% of the corpus unreachable). And
**`EndOfScript`/`EndFunction`** are terminators, not statements -- nothing jumps to them -- so they are counted in
their own census row rather than as dead code.

**What the residue is: emitted housekeeping, not dead source.** The page used to call all 4,216 "the tails behind a
`return`", and the predecessor of each run is the measurement that says whether that is true. It is true of **4,109**
of them, in **3,938** runs, and **107** more sit behind an unconditional `Jump` that nothing targets -- no run is
behind anything else. The shape is the compiler's, not the source's: **3,342** are their script's own last
statement and **3,226** unreachable `Return`s follow another `Return`, i.e. the implicit return a body pays after an
explicit one, and **3,903** of the 4,045 runs are a single statement. The one shape worth naming separately is the
**89** `IteratorNext`s a loop-exit `Jump` lands just past -- an iterator step the exit path skips. So a decompiler
should not print these as dead code: what it can say is that a block has no entry, and this is the population where
that is normal. The graph is also what the earlier label question needed -- a `Goto('Label')` was resolved to one of
these offsets at compile time, and `inventory/jump_graph.csv` holds the offset it resolved to.

## What the branches are: an `else` arm, a loop `break`, a straight arm, or an empty one

`tools/jump-branches.py` (`make jump-branches`; `inventory/jump_branches.csv`) is the graph's first consumer: it
reads `inventory/jump_graph.csv`'s resolution back against the statement stream, which is what a decompiler needs
from a jump target. An `if`/`else` compiles to `JumpIfNot <else>` + `<then>` + `Jump <end>`, so the statement
immediately in front of a `JumpIfNot`'s target says whether the arm has an `else` -- the `Jump` that skips it -- and
counting that is a measurement of the build's own shape rather than a reading of the shipped text.

<!-- generated:jump-branches -->
**17,469** `JumpIfNot` tokens resolve to **3,758** branches with an `else` arm (**21.51%**), **290** whose then-arm ends by leaving its own loop -- a `break` (**1.66%**) -- **13,410** conditional jumps over a straight arm (**76.76%**) and **11** empty then-arms (**0.06%**). **9** of them jump **backward**, i.e. a loop test at the bottom of its body, and **0** name no statement at all -- a `&&`/`||` short circuit would be the only way that happens, and this build has none, so a condition's sub-jumps take the same shape as an `if` and the stream alone cannot separate them. A then-arm is -15 to 22 statements long, counted as the distance from the jump to its target -- negative for a loop test, as expected.
**The span is a row's own column, so the join places an arm without walking the stream again.** **17,469** of the **17,469** rows carry one: **6,692** arms are a single statement, **4,079** two and **1,997** three; **11** measure **zero** -- an empty then-arm, whose landing is the statement right after the jump, which is what the `empty` criterion above names -- and **9** measure **negative**, a loop test at the bottom of its body whose target is behind it (the widest, **15** statements back). The longest forward arm is **22** statements.
**A switch is a chain, and its arms are counted here too.** **200** `Switch` tokens over **174** scripts hold **200** case lists covering **1,044** of the **1,044** `Case` tokens (**0** are in no list), and a list runs **1** to **22** cases -- its last is the `0xffff` terminator, so a list of `n` carries `n-1` testable arms. **40** of those arms are **empty**, i.e. their body is the next case of their list: the source's shared `case A: case B:` body, which a decompiler must render as one arm with two values rather than as an arm that does nothing. **2** list(s) carry only the terminator, i.e. a `switch` with no case at all (`CreditsPage.ButtonClick`, `ExtrasPage.ButtonClick`); **0** `Switch` tokens are followed by a statement that is not a `Case`, which is this walk's test for a list that is not there, so no switch in this build is missing one. Both counts are rows of `inventory/jump_branches.csv`, which is the population that shape needs before it can be called a compiler defect rather than a reader's.<!-- /generated:jump-branches -->

**What that says about the build.** `else` is the minority shape: three conditional jumps in four guard a straight
arm, so a reconstruction that assumes the common `if`/`else` pattern would mislabel three arms in four, and **226**
of the arms that look like one are a loop `break` (below). Eleven empty
then-arms survive codegen (`if (x) ;`), nine conditional jumps point **backward** -- a loop test at the bottom of its
body -- and no `JumpIfNot` names a non-statement, which is the useful negative: a `&&`/`||` short circuit would be the
only source of one, so a condition's sub-jumps take exactly the shape of an `if` and the stream alone cannot separate
them. **That is a text question, and the text answers it**: `&&` and `||` add no `JumpIfNot` at all
(the last section), so both sides are evaluated and there is nothing to separate.

**A `break` compiles to the same three tokens, and 289 of this corpus's arms are one.** A then-arm that ends by
leaving its own loop emits `JumpIfNot <after>` + `<then>` + `Jump <loop end>` -- an `else` skip and a loop exit are
the same three tokens, and only what the jump skips over tells them apart. The census asks two questions of the
skipped region and takes either as a `leave`: does it hold a backward `Jump` whose test begins at or before the
condition (a `for`/`while` back edge), or does the trailing `Jump` land **on** the `IteratorPop` statement
(a `foreach`, which leaves no `Jump` back edge at all)? A `foreach` inside an else body ends the arm with
its own `IteratorPop`, which is the arm's last statement and not the jump's target, so the second rule does not
fire on it. **Both rules were validated against the text join instead of by eye**: an arm either rule calls a
`leave` never occurs in a function whose `else` count already equals its text's (0 of 5,715) and never in one of the
13 surplus functions -- which is exactly where a rule that read loop exits as else arms would show up. The two
readings are one measurement at two granularities, so the join is the falsifier a `break` rule needs.

**`if (x) ; else y` is not separable and is not claimed.** With no then-arm there is nothing to jump over, so its
bytes are identical to `if (!x) y`; the first draft of this census had an `else_empty` category, and the self-test
that "found" one was reading its own fixture rather than the encoding. The category is gone and the empty count is
`if` arms only.

**Every resolved jump is a row now, and the row carries the arm's span (measured 2026-11-28).** The artifact used to
write a row for `if`/`else`/`leave` and drop the `empty` ones, so a join reading the rows saw **11** `JumpIfNot`
tokens fewer than the graph resolved -- `text-branches` counted exactly that as `jumps_unresolved` and could only
name its two `_drawScorch` members. `site_rows()` writes one row per resolved token (`empty` and `expression`
included, `rows` = `jumpifnot` = **17,469**, asserted both at write time and by `--check-doc`), and each row gains a
`span` column: the statements between the jump and its landing, **6,692** arms one statement, **4,079** two,
**1,997** three, **11** zero (the empty then-arms) and **9** negative (a loop test at the bottom of its body, the
widest 15 statements back). The eleven empty arms are now named in the artifact by package, class, state, function,
offset and landing opcode:

| package | path | jump | lands on |
| --- | --- | ---: | --- |
| `Engine` | `Ammo.Pickup.UsedBy` | `0000` | `Return` |
| `Engine` | `PlayerController.ReplicateMove` | `0324` | `Context` |
| `Engine` | `GameInfo.StartScreenplay` | `0063` | `Context` |
| `StargateContent` | `C4Mission._DrawScorch` | `0013` | `Return` |
| `StargateContent` | `C4Prop._DrawScorch` | `0013` | `Return` |
| `StargateGame` | `GravCraneLifter.Timer` | `0040` | `JumpIfNot` |
| `StargateGame` | `GameObject.Landed` | `0016` | `Let` |
| `StargateGame` | `BotBase.NotifyKilled` | `0055` | `Jump` |
| `StargateGame` | `SquadAIBasic.TellBotToFollow` | `0127` | `Return` |
| `StargateGame` | `ReplicatorHUD.DrawHUD` | `06d3` | `VirtualFunction` |
| `StargateGame` | `VoiceSelector.IsValidTone` | `00a4` | `Return` |

Each is `JumpIfNot` whose landing is the statement **immediately** after it, so the arm holds no statement at all --
the shape a source's `if (X) ;` compiles to, and the one place a `JumpIfNot` is invisible to a reader that joins on
arms. (The earlier reading, that `_drawScorch`'s target sits *past* the body's last statement, was wrong: the body is
`Let` + `JumpIfNot` + `Return` and the landing is that `Return`.)

## The shipped source against the bytes: `else`, `&&` and `||`

The branch census above counts arms in compiled bytecode. Every class also ships its `ScriptText`, so the same
question has a second, independent answer -- what the build shipped as source -- and the two can be compared class
by class. `tools/text-branches.py` masks each class's text first (comments, then quoted literals, with a
length-preserving mask so both counts read the same offsets) and then counts the keywords and operators.

<!-- generated:text-branches -->
**The text this build compiles spells 3,984 `else`** over the 2,319 classes whose `ScriptText` parses (`62` more sit in a build guard it never compiled), against the **3,758** arms the bytecode carries: **916 of 967** classes the branch census also has agree exactly on the count (**94.7%**), **33** spell more and **18** fewer, and 1,352 more carry text with no branch at all in the bytecode -- text that declares 566 function bodies between them. Per class the source is therefore an **94.7%** oracle, and the corpus totals agree to 226 in 3,758 only because the two sides cancel.

**One `JumpIfNot` per condition term is the codegen's rule and it holds**: `if` + `while` + `for` over those 967 joined classes is **18,173** terms for **17,469** `JumpIfNot` tokens, exact on **844** classes (**87.3%**). **424** of them carry no `&&`/`||` and are exact **413** times (**97.4%**), while the **543** that do carry one are exact **431** times (**79.4%**) -- so a `&&`/`||` adds **no** jump: UnrealScript's boolean operators are strict, not short-circuit, which is why the branch census found 0 jumps naming a non-statement; the 3,686 `&&` and 1,568 `||` in this text are therefore **0** arms, and the model's 704 surplus terms sit in the 123 joined classes that are not exact -- a class-level population (the state code and the unresolved jumps below), not a per-function defect.

**The build guards are evaluated, and they are what the one-sided classes were.** The 2,319 class texts carry **726** `#if…#endif` parts, **324** of them in a branch this build does not compile -- the corpus is the Xbox image (`default.xbe`) and `XBox` and `DEBUG` are defined in it, so the `PS2` and `PC` branches are the ones it never built -- and those parts hold **62** `else` keywords plus **263** `if`, **11** `for` and **0** `while`. A further **4** keywords sit in a live block that is empty (`else { }`), which has nothing to skip and so no arm. Every count above is the compiled part: the `else` column is 3,984 against the record's 3,758 arms, and `--check-functions` holds `live + dead + empty` to each text's raw keyword count, so the split is a measurement and not a subtraction done in prose. The macro set is not assumed either: `docs/BYTECODE.md`'s guard section scores the alternatives on this join, and the number that decides between them is the functions a reading *breaks*, not the agreement it buys.

**The class count is two scopes, and the class-level `more` population is the state code.** **252** `else` keywords of those 3,984 sit outside every function body -- **252** in a `state` block and **0** outside every block -- while `inventory/jump_branches.csv` carries `Function` arms only, so a class count mixes the two. At the scope both sides are counted on -- the text's in-body keywords against the arms the record carries for those bodies -- **949 of 967** classes agree (**98.14%**), **0** spell more and **18** fewer, and `verdict_fn` in `inventory/text_branches.csv` holds that verdict per class. So the 33 classes the class-level count calls `more` are the ones whose text spells state code, not a second revision of the class: the state payloads carry those keywords as their own `else` arms, measured in `docs/systems/AI.md`.

**The `less` population's 25-arm net is a cancellation of two larger counts, and the split is by function, not by class.** Its 18 classes carry 264 `else` arms: **0** sit in a function whose name the live text does not declare at all, **26** are the shortfall inside a function it declares, and the rest are spelled exactly. Its text in turn spells 239 `else` keywords, of which **1** sit outside any function body -- 1 inside a `state` block and 0 outside every block -- and 0 in a declared body the record gives no arm. So the net of 25 is 26 missing arms against 1 keywords outside a function, and **the 916 classes that agree on the count carry the same three populations** (0 absent, 0 short, 0 outside, net +0): a net of zero is two equal mismatches, not a class whose text is the revision compiled.

**The declaration rule was still short of the grammar, in four shapes, and this census moved with it.** Declarations are counted with `class-text-bodies.py`'s rule now: the grammar's keywords and modifiers, a modifier after the keyword (`function static`), a qualified return type (`function Actor.eDoubleClickDir Foo(`), and a parameter list that starts on the line after the name -- which is how the engine's own movement API is written, so `ServerMove`, `LongClientAdjustPosition`, `CallServerMove`, `ReplicateMove` and `MoveAutonomous` are all declared in `PlayerController`'s text and their bodies were outside every function. The four-modifier rule read **9,861** of the corpus's **11,526** declarations and `#635`'s same-line rule **11,482**. **No arm is left without a declaring body, and 0 `else` keyword(s) in the whole corpus sit outside every block** (named in the table below), against the previous reading's 65 absent arms behind 8 names and 107 outside keywords.

**The state blocks are read with the one header rule, and the local pattern was short.** `class-text-bodies.state_declarations` reads every spelling the corpus uses -- `state() LeadInOutLooper` (every state in `Engine.Mover`), `state(0) Name`, a modifier word, a qualified `extends`, a capital `State` -- and brace-matches on a masked copy; it answers **554** blocks against the **513** this tool's own pattern matched, so **252** `else` keywords sit in state code. The capital spelling alone is **55** declarations across **35** classes, among them the five states (`GetInFormation`, `MoveInFormation`, `TakePoint`, `WaitingForFormation`, `Broken`) the tree once recorded as no class's text declaring.

**The keywords outside every function are state code, and the ones outside every block are prose.** The 252 `else` keywords the text spells outside a function body split **118** at a `state` body's own statement level -- the label code a state's main loop is written in -- and **134** inside a nested block of that code, across **34** classes: the game's bots and turret guns, `BotEnemy` and `BotSG` first among them. What is left outside every block is **0** keyword(s) in 0 class text(s), named in the table below, and 0 of them sit in the **0** of the 2,319 texts that begin inside a `/* ... */` comment: a front-truncated `ScriptText` reads its leading prose as code, the mirror of the tail truncation `UWindowURLTextArea` shows. So the bucket is not a reader gap -- no `else` in this corpus sits at class level.

**The class-set test moves with the rule and still does not decide the arm count.** 4 of the 18 `less` classes declare fewer functions than their record has, 12 the same number and 2 more, against 49 of 916 agreeing classes that also declare fewer (734 the same number, 133 more) -- so a function count is not what an arm count is missing. The class-level verdicts move with the same rule -- (916 agree, 33 more, 18 less, 1,352 with no branch over the joined classes) -- because a class agrees only when every function in it does; the per-function row is where the size effect that made the class figure the weaker one goes away.

| population | classes | `else` arms | in a function the text does not declare | short in a declared body | text `else` outside any function | net |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `less` | 18 | 264 | 0 | 26 | 1 | +25 |
| `agree` | 916 | 2,939 | 0 | 0 | 0 | +0 |
| `more` | 33 | 555 | 0 | 0 | 251 | -251 |

| package | joined | agree | more | less | text `else` | arms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| AmbientCreatures | 18 | 9 | 1 | 0 | 32 | 29 |
| Core | 7 | 2 | 0 | 0 | 1 | 1 |
| Editor | 16 | 12 | 0 | 0 | 12 | 12 |
| Engine | 367 | 152 | 1 | 6 | 879 | 886 |
| Fire | 7 | 0 | 0 | 0 | 0 | 0 |
| GUI | 148 | 54 | 0 | 3 | 214 | 217 |
| GamePlay | 262 | 80 | 1 | 0 | 91 | 85 |
| IpDrv | 14 | 8 | 0 | 0 | 39 | 39 |
| Sharpeffects | 158 | 6 | 0 | 0 | 11 | 11 |
| StargateContent | 567 | 183 | 12 | 0 | 535 | 479 |
| StargateGame | 306 | 187 | 5 | 7 | 1,547 | 1,437 |
| StargateMenus | 98 | 66 | 0 | 1 | 76 | 77 |
| StargateVehicles | 142 | 54 | 13 | 0 | 219 | 154 |
| Stargateeffects | 77 | 11 | 0 | 0 | 6 | 6 |
| UDebugMenu | 38 | 32 | 0 | 0 | 90 | 90 |
| UPreview | 4 | 4 | 0 | 0 | 5 | 5 |
| UWindow | 78 | 56 | 0 | 1 | 227 | 230 |
| UnrealEd | 12 | 0 | 0 | 0 | 0 | 0 |
<!-- /generated:text-branches -->

The 118 keywords at a state body's own statement level have a compiled counterpart after all, in the
`State` export's payload rather than in a `Function`; `docs/systems/AI.md` carries the per-state block
(`tools/state-code.py`, 166 payloads anchored on the container's end).

**What the comparison is worth.** The two corpora agreeing is a cancellation, not an oracle: the classes that
spell more `else` than they compile and the ones that spell fewer are each a population a rebuild has to handle
separately, and it is why the branch census stays the arm authority for a decompiler while the text is the
authority for what the author wrote.

**The no-branch population is a declaration set, not a join hole.** 1,105 of those classes are `functions=0` in
`inventory/classes.csv`, so a join over the branch census has nothing to join there rather than something it lost.

**Where the disagreement lives.** The one-sided classes cluster by package and by kind of code. `Engine` carries
41 of the 167 (4 more, 37 fewer) and `StargateGame` 50 (11/39), so the framework's text is the side that *misses*
arms the compiler emitted, while `StargateVehicles` is the one package where the text runs far ahead -- 219 `else`
against 156 arms, 13 classes more and 1 fewer -- and that is the game's bot code. `Fire` and `UnrealEd` spell no
`else` on either side at all. A rebuild that graded itself against the text would therefore be wrong exactly where
the bots are, which is the part of this build nobody else has a reference for.

**The surplus is where the terms sit, not a class whose text did not compile (corrected 2026-11-17, re-read
2026-11-28).** The 989
terms the model over-counts do sit in 147 of the 967 joined classes rather than spread across the corpus, and one
class contributes 164 of them -- but the per-function join below takes the number apart: **773** of the 709 surplus
terms are condition terms in state code, which sits outside every function body and which a class-level count adds to the
functions' own; **-64** are inside the joined functions' bodies (net of 0 functions ahead and 56 behind); and
**0** are `JumpIfNot` tokens with no branch row -- the 11 that used to sit in this sum are the empty then-arms, which
the branch artifact now writes as rows. So the earlier reading -- that a
164-term class is a class whose shipped text is a different revision -- is withdrawn: the term model is exact on
**99.0%** of the functions, and what the class count was measuring is where the terms live, not whether the text
was the one compiled. The class-level surplus is **709** either way: the 11 tokens left the in-body net and left the
subtraction in the same step, which is what a hole in one artifact looks like from the other one.

## The same join one level down: per function (measured 2026-11-17)

The class count above can only say that a class's `else` keywords and its `else` arms agree; a class of forty
functions can agree while two of them do not, and the class rate falls with the class's size. The same two
censuses join one level down, on the functions both name: `tools/text-branches.py --functions` reads each
function's own body out of the shipped `ScriptText` (`class-text-bodies.py`'s declaration rule, over the masked
buffer) and pairs it with that function's rows in `inventory/jump_branches.csv`. The output is
`inventory/text_branch_functions.csv`, one row per function -- the text's `else`/`if`/`while`/`for`/`&&`/`||` on
one side, the record's `else` arms and `JumpIfNot` tokens on the other, and the class's own verdict carried onto
every row so a disagreement has a population as well as an owner. `tools/text-branches.py --check-functions`
holds the new artifact to the class one through five identities per class and two corpus counts, and reads no
dump: a class whose `fn_arms`, `fn_absent`, `fn_short`, `fn_long` or `fn_unpaired` is not the sum of its
function rows fails the gate, which is what makes a per-function row a second reading of the same measurement
rather than a second measurement.

<!-- generated:text-branch-functions -->
**The same join one level down.** **5,772** functions carry a branch on at least one side: **5,772** the compiled text declares with a body that holds a condition, **5,741** the branch census has a `JumpIfNot` in, **5,741** both, **31** text-only and **0** record-only; **31** of the text-only bodies carry no compiled branch text at all -- every keyword they spell sits in a guard part this build never compiled -- and **0** are bodies whose compiled text has a condition the record has no jump for: the **11** bodies whose only `JumpIfNot` is an **empty** then-arm join now that the branch artifact writes that row (`Ammo.usedby`, `BotBase.notifykilled`, `C4Mission._drawscorch`, `C4Prop._drawscorch`, `GameInfo.startscreenplay`, `GameObject.landed`, `GravCraneLifter.timer`, `PlayerController.replicatemove`, `ReplicatorHUD.drawhud`, `SquadAIBasic.tellbottofollow`, `VoiceSelector.isvalidtone`), so a text-only body is a body this build did not compile (19 of the 31 sit inside a guard, which is all the old `pp` flag measured). On the **5,741** functions both sides have, the `else` count is equal on **5,720** (**99.6%**) -- 3,700 of them because neither side spells one at all, so on the **2,041** functions that have an arm or a keyword the agreement is **2,020** (**99.0%**) -- short of the record on **21**, ahead of it on **0**, and **0** spell `else` in a body the record gives no arm for at all; the condition-term model is exact on **5,685** (**99.0%**), with **0** functions ahead and **56** behind.

**Two codegen rules close the text-ahead population, and what is left is the record's.** Every function whose raw `else` count was ahead of the record, or that spelled one in a body with no arm at all -- **22** of them -- is exact once only compiled text counts: **0** still spell more than the record has arms (**0** keywords) and **0** spell one with no arm at all (**0**). Both rules are text facts, not stream readings: an `else` in a `#ifdef`/`#ifndef` part this build never compiles (**62** keywords in these bodies) never reached the compiler, and an `else` whose block is empty (**4** in these bodies) has nothing to skip, so `if (X) y; else { }` is the straight-if shape the record carries. The other direction does not move: **21** functions carry more arms than their text spells, **21** of them with a gap no larger than the body's `continue` count -- the `if (X) continue;` shape -- and **0** beyond it, listed below. The model's own falsifier is **0**: functions that agreed on the raw count and are short once only compiled text counts -- zero under this macro set, and the alternatives break 1 to 27 of them (`docs/BYTECODE.md`'s guard section).

**The shortfall is placed, one `continue` statement per arm.** Over the bodies the join shares there are **63** `if (X) continue;` (the whole then-block is the continue), **29** `if (X) { …; continue; }` (the then-block holds statements in front of it) and **3** `continue` that is not a then-block's last statement at all -- and those three are an **`else` arm's whole body**, not a switch arm's: `else continue;` twice in `AccessControl.checkippolicy` and `else { continue; }` once in `VoiceSelector.searchvoices`, each inside a `for` (`inventory/continue_sites.csv`, `tools/text-branches.py --continue-sites`). `if (X) y; else continue;` compiles exactly as `if (X) y; else z;` does, so the else is the arm and the `continue` is the statement it holds -- the mirror of a bare then-arm, which is why no arm opens here. The landing rules read the first form, because its then-arm is the single `Jump` they test; the second writes the same three tokens with a longer arm, so it is what the record's extra arms are. Of the **21** short bodies **18** carry exactly one block-bodied `continue` per arm, **2** carry one site more than arms -- that site's own arm reads as an `if`, its `Jump` landing on the jump's own target, so it is not an arm at all -- and **1** carry none, an `else if` chain's header arm, which the text spells with one `else` keyword. `continue_place` in `inventory/text_branch_functions.csv` holds the verdict per row.

**A class whose totals agree is not a class whose functions agree.** The 4,747 functions inside the classes whose own `else` count agrees split **4,747** exact / 0 short / 0 ahead / 0 with no arm; inside the `less` classes the 426 functions split 405 / 21 / 0 / 0, and inside the `more` classes the 568 functions split 568 / 0 / 0 / 0. So a class-level agreement is a function-level cancellation on **0** of its functions, and a class-level disagreement is one the text spells away on **21** of the `less` functions and **0** of the `more` ones -- the opposite of the same number, in the opposite population.

**The operator rule is per function, where the operators are.** Of the 5,741 functions both sides have a branch in, **2,059** carry `&&` or `||` in their text and are exact on the term count **2,027** times (**98.4%**); the **3,682** that carry neither are exact **3,658** times (**99.3%**). A class-level version of this test cannot say that, because a class with one `&&` anywhere is lumped with every function in it that has none.

**The class-level term surplus is three populations, and a function's own count is none of them.** The live text declares **17,406** condition terms inside a function body against the **17,469** `JumpIfNot` tokens the record carries there (**-63** more terms than jumps, net of the 0 functions ahead and 56 behind), while **767** terms sit outside every function body -- state code, which a class-level count adds to a function's own -- and the branch census leaves **0** tokens without a branch row -- an empty then-arm is a row, so the record and the join hold one population. So the class-level surplus of **704** is 767 outside a body + -63 inside one - 0 unresolved: a population sum, not a per-function defect.

| class verdict | functions | `else` agree | short | ahead | no arm |
| --- | ---: | ---: | ---: | ---: | ---: |
| `agree` | 4,747 | 4,747 | 0 | 0 | 0 |
| `more` | 568 | 568 | 0 | 0 | 0 |
| `less` | 426 | 405 | 21 | 0 | 0 |

| function | text `else` | arms | terms | `JumpIfNot` |
| --- | ---: | ---: | ---: | ---: |
| `BotBase.setnextenemy` | 8 | 11 | 22 | 22 |
| `B4SParser.parselines` | 0 | 2 | 8 | 8 |
| `StargateVoicePack.getsquadnumspeeches` | 0 | 2 | 5 | 5 |
| `TransportRings.ringsmove` | 5 | 7 | 11 | 11 |
| `AIMsgManager.getfreeaimsg` | 0 | 1 | 4 | 4 |
| `MaplistManager.initializeactivelists` | 0 | 1 | 4 | 4 |
| `MaplistManager.initializemaplistrecords` | 0 | 1 | 5 | 5 |
| `PLSParser.parselines` | 0 | 1 | 5 | 5 |

| function | text `else` | arms | dead `else` | verdict |
| --- | ---: | ---: | ---: | --- |
<!-- /generated:text-branch-functions -->

**The class figure is a size effect, and the per-function row is the oracle a rebuild can use.** A class
agrees only when every function in it does, so **94.6%** of the classes against **99.6%** of the functions --
**99.0%** of the 2,041 that carry an `else` at all -- are one measurement at two granularities. The rows say
which function: the **915** classes that agree on the count are exact on **all 4,737** of their functions, so at
function level their net of zero is no near-miss at all (two of the three that used to be here,
`ReetouDevice.addsprayedpawn` and `UnrealPawn.isinloadout`, were loop exits the arm census had counted as else
arms).
The disagreement is **one-sided and it is the record's**: **21** functions carry more `else` arms than their text
spells (**26** arms) against **0** the other way once the guards and the empty blocks are out of the count
(below), and the shortfall is `Engine` and `StargateGame` (7 functions each), then `GUI` (3), `UWindow` (3, all
`UWindowTabControlTabArea`) and `StargateMenus` (1) -- the framework's and the game's own code, where the shipped
text is the side that misses arms the compiler emitted.

**The text-only population is the guards, and none of it is a join question now.** **31** of the bodies the
record has no jump for at all carry **no compiled branch text**: every `if`/`else` they spell sits in an
`#ifdef`/`#ifndef` part this build never compiled, so their compiled body has no condition for a jump to test.
The three that used to be a join question are the empty then-arms, and the branch artifact writes their row:
`C4Mission._DrawScorch` and `C4Prop._DrawScorch` compile to `Let` + `JumpIfNot` + `Return` where the jump lands on
the `Return` immediately after it -- an arm of zero statements, so the arm census opened nothing on it and the
artifact dropped its row (they are two of its 11 `jumps_unresolved` tokens) -- and `Ammo.UsedBy` names a function
`Engine.u` declares on `Actor`, `Pickup`, `Vehicle` and four trigger classes but **not** on `Ammo`, whose compiled
body is that same empty-arm shape (`JumpIfNot` then `Return`). All three now pair with their record row and read
`agree` on both counts; `text_only_live` is **0**, and the join's `jumps_unresolved` is **0** -- every `JumpIfNot`
the graph resolved is a row the per-function join can see, which is what `--check-functions` requires rather than
reports.

**The shortfall is the `continue` arm, and the two landings it could not see were the last of it.** The **21**
functions that carry more arms than their text spells (**26** arms) are the record's side of this join, and every
one of them has a gap no larger than the body's own `continue` count: `if (X) continue;` compiles to the same
three tokens as an `if`/`else` (a `JumpIfNot` over a then-arm that ends in a `Jump` past the target), and
`if (X) {}` over a real `else` compiles to them too -- `MasterServerGameStats.Logf` is that shape in this corpus,
an empty then-block whose body is a comment. So the shape is read from where the trailing `Jump` lands, and two
landings the rule could not see are now read. An arm is a `leave` when its then-block holds a **nested**
`JumpIfNot` aimed at or past the target it sits inside -- a then-arm never reaches past its own else, so the
`Jump` at its end belongs to the nested arm (`CommandInterface.TestTraceActors`'s `if
(InteractionAppliesToPlayer(…)) { …; if (!bAimedAtHitObject) continue; }`, 1 arm) -- and when the arm's single
`Jump` lands on a **`for`'s increment block**, where the statement after the landing is the back edge rather than
the landing itself (57 arms, `if (X) continue;` at the top of a `for` body). Each landing was scored on the join
before it shipped: **0** of the **5,681** functions whose `else` count already agreed carries an arm either rule
reclassifies, and **0** of the 22 the guards explain does. The `else` arms go **3,816 -> 3,758**, `leave`
**231 -> 289**, the shortfall **84 arms in 55 functions -> 26 in 21**, and **0** functions exceed their `continue`
count. The other direction reads **0**: no function in the corpus spells an `else` the record has no arm for,
once the guards (**62** keywords in a part this build never compiled) and the **4** empty `else { }` blocks are
out of the count. That is what a rebuild grades against: function by function, **99.0%** of the bodies that carry
an `else` at all agree exactly.

**The 26 arms that remain are placed, and they are the block-bodied `continue`.** The landing rules read
`if (X) continue;` because its then-arm is the single `Jump` they test; `if (X) { …; continue; }` writes the same
three tokens with a longer arm, so it reads as an `else` the text does not spell -- and that is what every one of
the 26 is. `tools/text-branches.py` now splits the **95** `continue` statements in these bodies into **63** bare
(the whole then-block is the continue), **29** block-bodied (statements in front of it) and **3** that are not a
then-block's last statement at all, and `inventory/text_branch_functions.csv`'s `continue_place` column pairs the
two counts per short body: **18** of the **21** carry exactly one block-bodied `continue` per arm (`BotBase.
setnextenemy` 3/3, `TransportRings.ringsmove` 2/2), so the arm names the statement it belongs to;
**2** (`B4SParser.parselines` 2/3, `StargateVoicePack.getsquadnumspeeches` 2/3) carry one site more than arms --
that site's own arm is read as an `if`, its `Jump` landing on the jump's own target (`B4SParser`'s `<entry` block,
`00d0`); and **1** (`CoopPlayerPanel.timer`) carries none, because its arm is an `else if` chain's header and the
text spells the chain with one `else` keyword. The two spellings are not merely similar: where the skipped region
is the loop body's tail, `if (X) { …; continue; } B;` and `if (X) { …; } else { B; }` are the same program, so no
stream reading can separate them and the text is the only oracle for which one the source wrote. That is why the
residue is placed rather than closed: **0** of the corpus's functions spell an `else` the record has no arm for,
and the 26 arms are 26 `continue` statements.

## The build guards: the macro set, and how it was chosen (measured 2026-11-17)

The shipped `ScriptText` carries the source's own preprocessor branches, and a keyword inside one this build did
not compile is not text the bytecode should answer to. `tools/text-branches.py` evaluates them now:
`guard_map()` walks `#ifdef…#endif` (and `#else`, which this corpus never spells) as a stack, and every keyword is
either **compiled**, in a part no enclosing branch of this build compiles, or in a block that is empty.

**The directive spellings are eight, and the guard has no space after the directive name.** The 2,319 texts carry
`#ifndefPS2` 322, `#ifdefPS2` 221, `#ifdefPC` 82, `#ifdefXBox` 58, `#ifdefXBOX` 19, `#ifndefXBOX` 18,
`#ifdefDEBUG` 3 and `#ifndefXBox` 1, with a matching `#endif` for every one (`#exec` 240 times is a directive, not
a guard, and no text ends at a nonzero depth). `#ifdefPS2` spells the directive and the macro as one word, so a
`#ifdef\b` pattern finds none of them -- which is why the first reading of the text-only bodies called them a join
hole.

**The macro set is chosen by the join, not by the image name.** The join is the only oracle here, so each candidate
set was scored on the per-function `else` count, and the number that decides is the functions a set **breaks** --
the ones that agreed on the raw count and are not exact once only compiled text is counted -- beside the ones it
fixes:

| macros defined | `else` agree | short | surplus | unpaired | breaks | fixes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `XBox` + `DEBUG` | 5,715 | 21 | 0 | 0 | **0** | 22 |
| `XBox` | 5,714 | 22 | 0 | 0 | 1 | 22 |
| `XBox` + `PC` | 5,713 | 22 | 1 | 0 | 1 | 21 |
| `PC` | 5,707 | 29 | 0 | 0 | 8 | 22 |
| nothing | 5,706 | 30 | 0 | 0 | 8 | 21 |
| `XBox`, case-sensitive | 5,706 | 30 | 0 | 0 | 8 | 21 |
| `XBox` + `PS2` | 5,685 | 41 | 3 | 7 | 20 | 12 |
| `PS2` | 5,677 | 49 | 3 | 7 | 27 | 11 |

`XBox` + `DEBUG` is the only set that breaks nothing, and it is the one the artifact records. Two things follow
that a reading of the image name alone would not give: **`DEBUG` is defined in the shipped build** (one function,
`Weapon.DisplayDebug`, is the whole difference between the first two rows -- its body wraps the `else` pairs in
`#ifdefDEBUG` and the record has the arms), and **macro names are case-folded** (`#ifdefXBOX` read
case-sensitively breaks the same 8 functions as defining nothing, so the preprocessor folds it; that is why the
artifact's `BUILD_DEFINED` is lower-case).

**An `else` with an empty block is not an arm either, and that is a text fact rather than a stream reading.**
`if (X) y; else { }` has nothing to skip, so the compiler emits the straight-if shape and the record has no arm.
The corpus spells exactly **4** of them -- `GUIImageList.setIndex`, `SG1AIMsgCenter.IsInCombatMode`'s
`SG1AIMsgManager` sibling, `C4Weapon.OutOfAmmo` and `HandOfLight.Fire` -- and they are the last four one-sided
rows: with them out of the count, **0** functions spell an `else` the record has no arm for.

**What the artifacts carry, and the gate that holds it.** `inventory/text_branches.csv` gains `dead_else`,
`dead_terms`, `else_empty`, `guards`, `guard_dead`, `fn_else`, `fn_dead_else` and `fn_lost`, and its census gains
the ten totals (`dead_else` 62, `dead_if` 263, `dead_for` 11, `dead_while` 0, `dead_terms` 281, `else_empty` 4,
`guards` 724, `guard_dead` 322, `classes_guarded` 186, `fn_dead_else` 62, `fn_lost` 0);
`inventory/text_branch_functions.csv` gains `text_else_dead`, `text_else_empty`, `text_terms_dead`,
`text_continue` and its own totals. The `else`/`if`/`while`/`for` columns of both now mean **the compiled part**,
so every verdict in the two blocks above is on text the package actually built. `--check-functions` holds
`live + dead + empty` to each class's raw keyword count, a class's `fn_else`/`fn_dead_else` to the sums of its
function rows, and the corpus `dead_else` to `fn_dead_else` + `fn_lost`; the tool asserts the same identity per
class while it writes. `--check` adds the guard-map cases to the self-test (a `#ifdefPS2` part dead, an
`#ifndefPS2` part live, an `#else` flipping), so a reader that gets the polarity backwards fails the gate rather
than producing a confident artifact: that is exactly how the first version of this read regressed 20 functions
that agreed.

