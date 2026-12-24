# Stargate SG-1: The Alliance — decompilation project
#
# The game dump is never part of this repo. Point SG1_DUMP at your own copy:
#   make verify-dump SG1_DUMP=/path/to/dump
# game-derived output lives here, outside the repo
SG1_DUMP ?= $(HOME)/sg1/dump
# the game directory, and the package directory every package-side target reads; both were appended inline in
# some targets and left undefined in others (`make pkg-rebuild` with no SYSTEM_DIR ran the writer on "")
GAME_DIR   ?= $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15
SYSTEM_DIR ?= $(GAME_DIR)/System
# the map directory: five targets passed $(MAPS_DIR) while nothing defined it, so every one of them ran
# the tool on an empty path
MAPS_DIR   ?= $(GAME_DIR)/Maps
WORK     ?= $(HOME)/sg1/work
# Stock UE2.5 trees for the declaration diff (PLAN 4.8x). Paths only: a stock install is never an input.
STOCK_3374 ?= $(WORK)/ut2004/patch/System
STOCK_3339 ?= $(WORK)/ut2004/server3339/ut-server/System
STOCK_126 ?= $(HOME)/sg1/tools/ue2rt/x/System
# The XDK static libraries a supplied set brings (PLAN 4.2, U9). Never committed: it is a path, not an input.
XDK_LIBS ?= $(HOME)/sg1/work/xdk/libs-all
# UE Viewer (PLAN 5.1). Built from source: the project's prebuilt Linux archive is a 404 and its
# committed binary is 32-bit, so `make assets` takes the binary built from tag ue4.27.
UMODEL   ?= $(HOME)/tools/umodel/umodel
GHIDRA_HOME ?= $(HOME)/tools/ghidra/ghidra_12.2_PUBLIC
PYTHON   ?= python3
VA       ?= 0x53f770
RESIZE_BYTES ?= 64
UE2RT    ?= $(HOME)/tools/ue2rt/x
# the privately held reference decompile, only the token map needs it
ORACLE_DIR ?=
DOTNET   ?= dotnet
TOOL     := tools/Sg1Tool/bin/Release/net10.0/Sg1Tool.dll

.PHONY:asset-rebuild material-round-trip mesh-round-trip asset-move animation-round-trip sound-round-trip texture-round-trip animations textures rebuild-match lazy-arrays rebuild-boot defaults-withheld client-neighbours template-names array-names slot-override-names plain-class-names game-names linux-names event-stub-names renderer-names shader-names squad-rosters map-squads ui-menu-flow ui-list-rows ui-list-native ui-layout-native defaults-locator-guard body-name library-bodies defaults-misses compile-readiness-doc campaign-matrix content-census dialogue-index property-types token-map game-modules package-check package-check-code package-check-pairs package-check-quick package-check-emit karma-runtime module-split gnatives-writes gnatives-stubs gnatives-name-stubs native-channels savegame-paths console-commands hud-messages hud-text interaction-setup maps-parse artifact-hashes versions class-reach defaults-refs rebuild rebuild-hybrid rebuild-full serialize-slots opcode-table opcode-table-check payload-tail function-flags lipsinc-index lipsinc-frames lipsinc-parse lipsinc-tracks lipsinc-keys lipsinc-groups lipsinc-sampler lipsinc-sampler-ops lipsinc-weights lipsinc-bones lipsinc-bone-owners lipsinc-runtime lipsinc-formats opcode-refusals native-reconcile native-bodies native-census native-operators native-table opcode-usage defaults-emit defaults-tree defaults-coverage defaults-per-class help pkg-verify pkg-rebuild pkg-rebuild-all pkg-layout pkg-resize verify-dump manifest inventory natives call-census formats decompile oracle-diff ghidra class-tables class-overrides class-names symbols libraries assert-residual status checkpoints checkpoint-refs load-binding fork-surface stock-decl-diff stock-decl-lineage stock-twin-scan tweak-census class-config-name tweak-loader ucpp-vtables release-notes class-graph package-names nightly ci check clean ue2rt-probe sgs-profile argc-pass sgs-write module-attribution module-lists module-census body-read class-ctors class-table-parents registration-sites gnatives-records gnatives-mission map-loads vehicle-seats voice-packs voice-sets voice-descs class-records weapon-links weapon-effective native-opcodes switch-operands switch-join switch-arms vcall-field-owner class-table-residual live-class-tables live-class-tables-m00 class-scripttext-ref vcall-dispatch field-objects native-vtable ai-states ai-state-body state-exports class-tail class-prefix class-record-fields class-record-middle class-record-run class-record-walkback class-record-array class-record-element-fields class-record-element class-record-tail class-record-gap record-writer-calls archive-slots class-member-map member-access-census class-array-head class-config-pair member-assert-names class-record-order class-record-gap-front class-record-bound defaults-residue delegate-defaults defaults-blockstart defaults-blockstart-census class-record-room class-tail-units class-tail-run class-record-overshoot class-overshoot-stream class-record-array-head class-record-array-search class-record-array-blind class-record-front class-record-open-front class-record-open-tail class-record-no-shape class-blockstart-guard class-group-stop class-group-after-scan class-defaults-moved class-defaults-silent class-defaults-single matching-baseline refusal-candidates map-frames checkpoint-loads save-path-compose path-literals fmgr-dispatch fmgr-live-object fmgr-installs linker-purge class-flag-word class-flag-readers class-flag-stores native-unreachable class-ctor-base class-ctor-receivers class-registrations class-size-sources class-orphan-tables class-table-installers class-table-store-fields native-class-packages native-island native-island-gaps class-table-parent-edge class-name-pair class-tree-edges class-table-reconcile lipsinc-pack-keys lipsinc-globs function-no-script map-script action-wiring event-wiring event-targets action-order action-reach action-defects class-text-comments native-count-closure native-record-check native-fill cast-dispatch opcode-pairs opcode-band native-opcodes-check actor-prefix-anchor actor-prefix-record actor-prefix-kind actor-prefix-middle property-serialisers map-name-values class-defaults-contradictions class-defaults-nostream class-defaults-recordend decompiler-operators decompiler-notfix decompiler-operator-regions class-text-bodies state-entry jump-census jump-graph jump-branches text-branches continue-sites text-stubs state-code text-switches break-sites state-natives gname-seed state-members action-parameters action-relocation tag-origin tag-encodings value-layouts value-layouts-doc xdk-entry-callers xboxaudio-chain audio-slot-receivers audio-slot-typing audio-engine-init audio-runtime xvoice-modes stat-registry stat-scope-uses boundaries thunk-targets crt-dispatch-names gap-heads class-member-tables class-table-installer-shape class-ctor-evidence class-store-provenance class-receiver-reads class-plain-tables class-interface-shapes class-ladder-rungs class-interface-families class-slot-tokens class-interface-tokens class-interface-behaviour class-interface-installers gap-body-files class-interface-rtti interface-lib-names class-interface-residue class-slot-declarers declarer-residue class-table-lca gap-body-families gap-body-names global-slot-stores residue-bodies interface-slot-bodies class-parent-relations silent-bodies symbol-extents context-size struct-records struct-widths class-record-group-anchor class-script-expand class-record-chain class-defaults-chain-join l1-ready uscript-tree uscript-decls uscript-signatures uscript-calls receiver-join delegate-value-census state-mask-readers state-mask-population state-mask-labels tweak-inherit tweak-cache-slots loadconfig-entries config-class-refs class-native-roster map-class-refs stock-type-diff class-slot-census gate-operands savegame-events gate-field-owners checkpoint-schema checkpoint-defaults checkpoint-map-baseline package-emit checkpoint-residue loadgame-refusals loadgame-loader loadgame-resolver savegame-writer loadgame-readpath map-census-compare defaults-write defaults-no-block package-drop loadgame-filetable package-add function-front checkpoint-arms package-newdecl package-midremove package-superdrop package-cascade function-children name-flags loadgame-endload function-flags-rule package-order compile-manifest compile-manifest-doc edit-invariance map-class-carriers property-record property-children class-chain uscript-operand order-presets map-presets vcall-dispatch-doc vcall-receiver-doc vcall-field-owner-doc vcall-provenance-doc vcall-docs class-tree-docs class-tree-vintages package-statedecl uscript-constructs package-carried package-defaults-edit operator-rows operator-pairs subobject-refs bool-flip class-var-records enum-exports struct-exports replication-blocks signature-records rep-conditions struct-type-words engine-lineage lineage-vtable-names lineage-body-names lineage-ut2004-names lineage-label-names lineage-map-adds class-macro-names lineage-build-bracket stock-body-diff stock-native-diff class-layout stock-field-diff stock-logic-match save-marking vehicle-origin vehicle-forces rename-cascade-apply

help:
	@echo "targets:"
	@echo "  verify-dump   check the dump against inventory/manifest.sha256"
	@echo "  pristine-dump make a read-only copy of the dump and verify the copy"
	@echo "  manifest      regenerate inventory/manifest.sha256"
	@echo "  inventory     regenerate every inventory/*.csv from the dump"
	@echo "  decompile     reconstruct UnrealScript into $(WORK)/UnrealScript (never committed)"
	@echo "  oracle-diff   compare against the private 2006 source (set ORACLE_DIR)"
	@echo "  formats       catalogue custom formats; dump the checkpoint property schema"
	@echo "  call-census   direct callers of one function from the Ghidra export (needs ghidra)"
	@echo "  ghidra        import default.xbe, carve sections, auto-analyse, name from asserts"
	@echo "  class-tables  find the per-class code-pointer tables and ProcessEvent's slot"
	@echo "  class-slot-census  which body holds one table slot, by class (the load's +0x10)"
	@echo "  class-overrides  which slots each class replaces relative to its parent (needs the dump)"
	@echo "  class-names   name those tables from the build's class registrations (needs capstone)"
	@echo "  symbols       emit symbols/xbox.map and the assembler form a debugger loads"
	@echo "  boundaries    apply the reviewed body-boundary repairs to symbols/xbox_functions.csv (no dump)"
	@echo "  thunk-targets where each jump thunk goes, the name that follows, and the target's shape (needs the dump)"
	@echo "  crt-dispatch-names the CRT intrinsic stubs, named from the dispatch entry they hand __cintrindisp1 (needs the dump)"
	@echo "  libraries     list the libraries the XBE was linked against (PLAN 2.6)"
	@echo "  squad-rosters  read every SQUAD_* roster class (needs the dump)"
	@echo "  map-squads     the map-side roster join and the player-start slots (needs the dump)"
	@echo "  order-presets  the 14 order-preset classes: their own defaults, their overrides, who carries one (needs the dump)"
	@echo "  map-presets    every map's preset tags: which preset class each name, and what the placement adds (needs the dump)"
	@echo "  pkg-verify    re-encode every package's tables and diff against the original"
	@echo "  pkg-rebuild   rebuild whole packages from header + tables + payloads and diff"
	@echo "  pkg-rebuild-all  the same over .u, .sgs and .unr — every container kind the build ships"
	@echo "  pkg-layout    census of where each region sits in a package"
	@echo "  pkg-resize    re-lay every package with one payload resized and round-trip it"
	@echo "  compile-readiness  per-class check of what a rebuild would have (3.6 inputs)"
	@echo "  map-census    regenerate the map-side census CSVs (needs the dump)"
	@echo "  actor-prefix-anchor  locate each block by tag type, not by extent (needs the dump)"
	@echo "  actor-prefix-record  read the prefix record in front of a block (needs the dump)"
	@echo "  actor-prefix-kind    which classes carry the record: their super chain (needs the dump)"
	@echo "  actor-prefix-middle  the four bytes between the 0xff fill and the closing -1 (needs the dump)"
	@echo "  package-census  regenerate the four package-side census CSVs (needs the dump)"
	@echo "  inventory-index  index every committed artifact and what regenerates it"
	@echo "  l1-ready      the whole emit cascade: corpus score, differ census, per-class join, L1 page (needs the dump)"
	@echo "  uscript-tree  build the one-copy source tree the three stage-2 censuses walk (needs the dump)"
	@echo "  uscript-decls  stage 2a: declarations scored against inventory/classes.csv (needs the tree)"
	@echo "  uscript-signatures  stage 2b: signatures against the package function records (needs the tree)"
	@echo "  uscript-calls  stage 2c: recorded call sites found in the source (needs the tree)"
	@echo "  package-emit   6.1 stage 5-6: every body and every class text written, the package re-laid (needs the dump)"
	@echo "  package-drop   6.1: one declaration removed -- its export and payload go, the table's count follows (needs the dump)"
	@echo "  package-add    6.1: one declaration added -- text, export, payload and member chain; drop/add are inverses (needs the dump)"
	@echo "  package-newdecl  6.1: a declaration the corpus does not carry -- the emitter compiles its body from the tree, an appended name entry, added then dropped (needs the dump)"
	@echo "  package-midremove  6.1: a Function dropped from the middle of the table -- every later record renumbered (needs the dump)"
	@echo "  package-superdrop  6.1: a Function other records override dropped -- every override remapped to its parent (needs the dump)"
	@echo "  package-cascade  6.1: a Function that owns records (its parameters) dropped -- the records go with it, the table renumbered once (needs the dump)"
	@echo "  package-order  6.3: the writer run three ways (two hash seeds, a reverse-order tree) -- the packages have to be the same bytes (needs the dump)"
	@echo "  package-roundtrip-all  6.1/U81: every const and enum declaration dropped and added back through the writer -- 590, 392 close, 198 refuse by two rules (needs the dump)"
	@echo "  property-record  6.1: every function-owned property record in the corpus, joined to the declaration the class text spells (needs the dump)"
	@echo "  class-var-records  the `var` line -> PropertyFlags/Category/ArrayDim rule, 11,416 of 11,496 matched and dim_ok 11,416 of 11,416 (needs the dump)"
	@echo "  enum-exports    the `Enum` export payload [0][0][Next][count][entries] against the class text declaration, 222 of 222 (needs the dump)"
	@echo "  const-exports   the Const export payload [0][0][Next][len]text[NUL] against the class text declaration, 368 of 368 (needs the dump)"
	@echo "  struct-exports  the `Struct` export: six-value front, StructFlags (native/export/init), one property record per member, 178 of 178, dimensions 854 of 854 (needs the dump)"
	@echo "  struct-type-words  the StructProperty type word: 0x400000 iff the struct's closure holds a string or array, 1,006 of 1,006 (no dump)"
	@echo "  class-flags class-group     a class declaration's modifier words -> the ClassFlags dword (own and inherited bits, nearest declaration wins), 2,319 of 2,319, flags position on every class (the chain locates all 2,319; no dump for --check)"
	@echo "  class-group     the class record closing group: ConfigName, categories list, Within, dependency packages against the declaration (1,657 located classes, no dump for --check)"
	@echo "  replication-blocks  a class text's `replication { }` and `persistent` list -> property 0x20/0x80000 and the Net/NetReliable pair, 152 classes (needs the dump)"
	@echo "  rep-conditions  a class's own Script is its compiled replication conditions, and a Net function's RepOffset is an expanded offset in it; 342 Net functions (needs the dump)"
	@echo "  signature-records  a function declaration's parameter, return and local records: the Children chain rule, 21,126 records, 2 differ, 45 chain (needs the dump)"
	@echo "  package-children 6.1: drop a declaration and add it back with its parameter records -- the package must be the shipped file (needs the dump)"
	@echo "  package-statedecl 6.1: a declaration nested in a state drops and adds back -- the state chain and its records (needs the dump)"
	@echo "  class-chain    6.1: the super chain across packages -- what a declaration overrides, scored against the corpus (needs the dump)"
	@echo "  uscript-operand    the assert operand, on an edit that moves lines and one that moves only columns (needs the dump)"
	@echo "  compile-manifest  the four writers joined per class: what a rebuild would write, and the first thing that stops it (no dump)"
	@echo "  engine-lineage   which Epic engine the build forked: version stamp, UT2004 markers, setup files (needs the dump; UE2RT=... adds the DLL exports)"
	@echo "  lineage-vtable-names  name virtual methods by aligning class tables with the UE2 Runtime DLLs' exports (needs the dump and UE2RT=...; APPLY=1 renames)"
	@echo "  lineage-body-names  name destructors from slot 3 and functions from literals unique on both sides (needs the dump and UE2RT=...; APPLY=1 renames)"
	@echo "  lineage-ut2004-names  the same rules against the UT2004 3369 Windows patch (needs the dump and UT2004=<unpacked patch>; APPLY=1 renames)"
	@echo "  lineage-label-names  name functions by the exception labels of the UT2004 DLLs (needs the dump and UT2004_PATCHES=...; APPLY=1 renames)"
	@echo "  class-macro-names name what the class macros make for every native class (needs the dump and UT2004_PATCHES=...; APPLY=1 applies)"
	@echo "  shader-names      name the renderer's shader constructors by the game's own enums (needs the dump and UT2004_PATCHES=...; APPLY=1 applies)"
	@echo "  renderer-names    check the hand-read names of the renderer against the image (needs the dump and UT2004_PATCHES=...; APPLY=1 applies)"
	@echo "  event-stub-names  name the functions that call a script event (needs the dump and UT2004_PATCHES=...; APPLY=1 applies)"
	@echo "  game-names       name the last functions of the game modules, read by hand (needs the dump; APPLY=1 applies)"
	@echo "  client-neighbours name functions by the callers, callees and strings they share with the Linux client (after linux-names; needs the dump and UT2004_LINUX=...; APPLY=1 applies)"
	@echo "  plain-class-names name methods of plain C++ classes from the Mac client's class tables (needs the dump and UT2004_LINUX=...; APPLY=1 applies)"
	@echo "  slot-override-names name the overrides of a named method from the class tables (needs the dump; APPLY=1 applies)"
	@echo "  array-names       name the copies of the TArray methods by running them (needs the dump and EMU_PYTHON=<python with unicorn>; APPLY=1 applies)"
	@echo "  template-names    name the other template methods and the functions of array elements (after linux-names and array-names; needs the dump; APPLY=1 applies)"
	@echo "  linux-names       name functions from the symbols of the Linux clients (needs the dump and UT2004_LINUX=...; APPLY=1 applies)"
	@echo "  lineage-map-adds  add functions a stock method table names and the map lacks (needs the dump and UT2004_PATCHES=...; APPLY=1 adds)"
	@echo "  lineage-build-bracket  which UT2004 patch the engine was cut from (needs the dump and UT2004_PATCHES=<folder of w<build>/UT2004-Patch>)"
	@echo "  stock-body-diff  every engine script function against UT2004 3236 (needs the dump, UT2004_PATCHES=... and STOCK_126=...)"
	@echo "  stock-native-diff  the paired C++ functions against UT2004 3236, by their constants (needs the dump and UT2004_PATCHES=...)"
	@echo "  class-layout     the memory offset of every class property, checked against the registered class sizes (needs the dump)"
	@echo "  stock-field-diff  the paired C++ functions against UT2004 3236, by the fields they use (needs the dump and UT2004_PATCHES=...)"
	@echo "  stock-logic-match  which paired C++ functions do the same as in UT2004 3236, path by path (needs the dump and UT2004_PATCHES=...; APPLY=1 renames)"
	@echo "  save-marking  what a checkpoint holds: where the engine marks an object, what the archive leaves out (needs the dump)"
	@echo "  vehicle-origin   which Onslaught class each native vehicle class comes from (needs the dump and UT2004_PATCHES=...; APPLY=1 renames)"
	@echo "  vehicle-forces   the force formulas of the native vehicles, checked by running the code (needs the dump, UT2004_PATCHES=... and EMU_PYTHON=<python with unicorn>)"
	@echo "  uscript-constructs the constructs the corpus never spells, counted, and what the emitter answers for each (needs the tree)"
	@echo "  operator-rows    the operator rows the engine declares and the corpus never dispatches, and what the emitter writes for each (needs the tree)"
	@echo "  operator-pairs   the type pairs the operator table holds and the pairs it lacks, with the rule the emitter used (needs the tree)"
	@echo "  subobject-refs   the default-subobject payload blocks and the object references they carry (needs the dump)"
	@echo "  package-carried the 785 Function payloads a whole-package emit carries: scriptless + operator, joined to the census (no dump)"
	@echo "  rename-cascade-census  the 503 foreign class-import targets: modes, shared sites, class vs other text tokens (needs the dump)"
	@echo "  rename-cascade-plan     the build's plan step over all 503 census targets: admission, mode, agree (needs the dump)"
	@echo "  rename-cascade-apply    plan and repack every census target: packages written, re-parsed and name-checked (needs the dump)"
	@echo "  package-defaults-edit an edited default at a new stream length: compiled, spliced, re-laid and read back (needs the dump)"
	@echo "  edit-invariance  a text-only edit (a comment in every body) recompiled over the corpus: every body has to stay the shipped bytes (needs the dump)"
	@echo "  bool-flip  every bool literal in a function body flipped and the corpus recompiled: each differing byte must be a bool swap the source predicts (needs the dump)"
	@echo "  function-children  what a Function export owns: the records a declaration's removal takes with it (needs the dump)"
	@echo "  name-flags    the name table's flags word, measured over every name in the 18 packages (needs the dump)"
	@echo "  function-flags-rule  the FunctionFlags word a declaration writes, derived and scored (needs the dump)"
	@echo "  function-front the front of an export's payload, resolved: what a writer invents a record from (needs the dump)"
	@echo "  defaults-write 6.1 stage 5b: every class's defaultproperties compiled to its binary property stream (needs the dump)"
	@echo "  defaults-no-block  is there a defaults block anywhere in the seven contradicted payloads? (needs the dump)"
	@echo "  receiver-join  the emitter residue joined to the corpus declarations (needs the dump, ~7 min)"
	@echo "  delegate-value-census  every located defaults block's delegate slots and tag types (needs the dump)"
	@echo "  status        regenerate the progress table in README.md and docs/STATUS.md"
	@echo "  checkpoints   roll the .sgs schema up per class (PLAN 8.3, checkpoint system)"
	@echo "  checkpoint-refs  how a checkpoint's object references resolve: an index into its own tables, and whether the export order is a construction order"
	@echo "  load-binding     what the load path asks for: calls, slots, named globals and literals, from the image"
	@echo "  sgs-profile   reconcile the profile's [Saved Games] index with the checkpoints on disc"
	@echo "  argc-pass     read a native's arity, calling convention and call sites (VA=0x0006f4b0)"
	@echo "  gate-field-owners  whose +0x548 the field sites read, from the class tables"
	@echo "  checkpoint-schema  what a checkpoint writes against what each class declares"
	@echo "  checkpoint-defaults  whether a checkpoint writes the delta against its class default"
	@echo "  checkpoint-map-baseline  the map's own block for a checkpoint's actor: baseline, nulls, order"
	@echo "  checkpoint-residue  where a checkpoint's 1,112 map-less objects are constructed (needs the dump)"
	@echo "  loadgame-refusals  every string the console load route pushes, and which stage each marks (needs the dump)"
	@echo "  loadgame-loader  the loader body as basic blocks: its calls, its literals and the one call that decides (needs the dump)"
	@echo "  loadgame-readpath  the loader's direct-call reach: which body can open a file, and which cannot (needs the dump)"
	@echo "  loadgame-resolver  the name resolver behind the object load: its blocks, its 31 arms, and the split rule (needs the dump)"
	@echo "  loadgame-filetable  the file search behind it: the wrapper's flag word, the System\\ root, and the disc census (needs the dump)"
	@echo "  loadgame-endload  the pass the load ends in: the batch counter, the pending list and the preload walk (needs the dump)"
	@echo "  savegame-writer  the save writer's name grammar and its serializer call, with the arity (needs the dump)"
	@echo "  sgs-write     rebuild a checkpoint package and add its [Saved Games] row (needs the dump)"
	@echo "  checkpoint-set  rewrite one tag value in a checkpoint and prove the diff is that value (needs the dump)"
	@echo "  fork-surface  list every class the fork inserts onto a stock UE2.5 base (PLAN 4.8)"
	@echo "  stock-decl-diff  diff the fork against stock UE2.5 script text (PLAN 4.8x)"
	@echo "  stock-type-diff  diff the *types* the fork and stock declare (PLAN 4.8x)"
	@echo "  stock-decl-gui  the 126-primary GUI table (PLAN 4.8x)"
	@echo "  stock-decl-lineage  which stock line the fork is on, per drift class (PLAN 4.8x)"
	@echo "  stock-decl-relocated  the 50 relocated classes, declaration by declaration (PLAN 4.8x)"
	@echo "  stock-twin-scan  every stock package that declares a fork class name (PLAN 4.8x)"
	@echo "  mission-anchors  resolve the 7.4x mission-matrix anchors"
	@echo "  tweak-census  census System/tweak: sections, key reach, inheritance, defaults (PLAN 2.5x)"
	@echo "  class-config-name  the class record's ConfigName against the declared config(...) (PLAN 2.5z)"
	@echo "  tweak-loader  which file each section's class name composes to, per the reader (PLAN 2.5y)"
	@echo "  tweak-inherit which file each ancestor's section sits in, per inherited key (PLAN 2.5aa)"
	@echo "  tweak-cache-slots  the config cache vtable: 21 slots, arities, who opens a file (PLAN 2.5ab)"
	@echo "  loadconfig-entries  every entry into LoadConfig and into ClearConfig, with the arguments each supplies (PLAN 2.5ac, 2.5ad)"
	@echo "  config-class-refs  the class values a config Class<...> key names, and the four rules a value must pass (PLAN 5.6)"

	@echo "  ucpp-vtables  resolve the class tables of the six ucpp-native classes (PLAN 4.7)"
	@echo "  release-notes generate the body for a milestone release (MILESTONE=a..f)"
	@echo "  class-graph   walk the subclass tree under a root (ROOT=BotBase) with states and usage"
	@echo "  ai-states     read every AI controller state out of the shipped text into inventory/ai_states.csv"
	@echo "  ai-state-body walk each AI state body as a statement tree into inventory/ai_state_bodies.csv"
	@echo "  state-exports every AI state export and the states no class text declares"
	@echo "  state-entry read every GotoState/GotoLabel out of the function and state payloads"
	@echo "  jump-census measure what a Jump operand is against the token starts"
	@echo "  jump-graph  read the operands in the widened layout and emit the graph"
	@echo "  jump-branches read the graph back: else arms, straight arms, empty arms"
	@echo "  text-branches the live source against the bytes: else arms, && and ||, per class and per function"
	@echo "  continue-sites   name every continue statement: its then-block form, its construct and its loop"
	@echo "  break-sites      name every break statement: the construct it leaves, and whether it is an arm's interior one"
	@echo "  state-code   where a state's own code lives: the State export's payload"
	@echo "  state-natives the runtime half: GotoState/Goto/IsInState bodies and the label map (STATE_NATIVES.md)"
	@echo "  gname-seed the names the image reserves: FName 100 `Begin` and the 316/317 events (STATE_NATIVES.md)"
	@echo "  state-members the members the image prints (`StateFrame`, `Script`) and the record's field order"
	@echo "  text-stubs           a declaration without a body: its shape, owner and compiled script"
	@echo "  package-names parse every .u header and name table (PLAN 5.2/4.7 prerequisite)"
	@echo "  nightly       run the dump-free gate plus every dump-side check, one summary per run (PLAN 7.5)"
	@echo "  pkg-exports   list a class's exports and their sizes from a package (PKG=... CLASS=...)"
	@echo "  extract-script write every class's shipped source into $WORK (never the repo)"
	@echo "  ue2rt-probe   can a UE2 compiler read this build? (docs/COMPILER.md)"
	@echo "  map-actors    histogram every .unr's export classes (PLAN 5.2, class-level)"
	@echo "  map-census-compare  the two map readers against each other, maps.csv and the reach join (no dump)"
	@echo "  sfx-index     count the Sound exports in every .uax (PLAN 5.3)"
	@echo "  prop-stream   read one map export's property block (MAP=... EXPORT=...)"
	@echo "  t3d           write every map's actors as T3D into \$$WORK/extracted/maps (PLAN 5.2)"
	@echo "  t3d-values-doc  render docs/T3D.md's array/struct census from the two artifacts"
	@echo "  class-defaults read one class's default properties (PKG=... CLASS=...)"
	@echo "  defaults-emit  render every class's defaultproperties block (PLAN 3.5, needs the dump; writes the per-class chooser too)"
	@echo "  defaults-withheld  why each class the renderer withholds has no block: one row per class (needs the dump)"
	@echo "  defaults-coverage  roll the defaults locator up per package (needs the dump)"
	@echo "  defaults-per-class per-class defaults rows: block size, declared fraction (needs the dump)"
	@echo "  class-records where a class payload stops being a record (needs the dump)"
	@echo "  class-record-run  the stride-9 record array's head: is a count in front of it (needs the dump)"
	@echo "  class-record-group-anchor  the two-record array anchored on the closing group (needs the dump)"
	@echo "  class-record-chain   the record walked front, array, group from the prefix alone, and what closes (needs the dump)"
	@echo "  class-script-expand  the record's script field is the stored stream plus four bytes per compact operand (needs the dump)"
	@echo "  class-record-walkback  walk back from the run at the record's own widths (needs the dump)"
	@echo "  class-record-array     read the record array at the writer's position: head, tail, residue (needs the dump)"
	@echo "  class-record-array-head  the same array at the writer's head, and the record closed from it (needs the dump)"
	@echo "  class-record-array-search  the head located from the block side, with the gap census as the control (needs the dump)"
	@echo "  class-record-array-blind  the head located by walking the element grid back from the block start, no group (needs the dump)"
	@echo "  class-record-element-fields  three compact fields per element, against the shipped walk (needs the dump)"
	@echo "  class-record-element   restart the array grammar at its own tail: element span, second parse, control"
	@echo "  class-record-tail      the bytes after the array: a count of name/reference pairs, and its per-package share"
	@echo "  class-record-gap       split the gap after the array: a second class-reference array, then the list, and re-read it at the writer's closing group"
	@echo "  class-record-order     where the middle's writers put its fields: the offset sweep and the pair's position (needs the dump)"
	@echo "  class-record-gap-front what the 19-21 bytes in front of the array hold: a compact front and sixteen zero bytes (needs the dump)"
	@echo "  class-record-bound    the array head after the sixteen zero bytes, as a bound on the block start (needs the dump)"
	@echo "  class-record-open-front the gap shape at prefix+42 on the 578 rows whose walk does not close (needs the dump)"
	@echo "  class-record-open-tail  the closing group read from the element end where the block start is inside it (needs the dump)"
	@echo "  class-record-no-shape   the 63 open rows with no shape at prefix+42, scanned for a later head (needs the dump)"
	@echo "  class-blockstart-guard  the block-start chooser refusing a start inside the closing group (needs the dump)"
	@echo "  class-group-stop        what opens at the closing group end, on the rows the chooser refuses (needs the dump)"
	@echo "  class-group-after-scan  which offset past the closing group opens the block, on the 13 rows nothing opens at its end (needs the dump)"
	@echo "  class-defaults-moved   where the starts that move without naming more sit against the closing group: 58 rows, 36 to no block (needs the dump)"
	@echo "  class-defaults-silent  the 196 zero-fraction starts: 374 of 440 tags name no property, and no offset of those payloads holds a declared block (needs the dump)"
	@echo "  class-defaults-single  the guard adds 88 one-tag starts and the locator publishes 288: both walk as one declared tag with nothing after it (needs the dump)"
	@echo "  class-defaults-promoted  both orderings over the same candidates: 0 promoted of 2,319, and the 4 starts the type rule moves are shifts inside one parse (needs the dump)"
	@echo "  class-defaults-contradictions  every published start on a withheld class: 313 of 319 hold one tag, and 5 tags of 330 contradict their declared kind (needs the dump)"
	@echo "  class-defaults-nostream  the 334 classes with no start: 281 hold not one declared property name, and their payloads name packages 155x their base rate (needs the dump)"
	@echo "  class-defaults-chain-join  the published start against the record's closing group: 1,981 of 2,319 agree, 244 are empty blocks, 5 disagree, 89 withheld (no dump)"
	@echo "  class-defaults-recordend  the 334 with no start: the record closing group ends on the payload terminator on 331 of 334, so no defaults buffer follows (needs the dump)"
	@echo "  class-record-front    the 3-5 byte front against four readings and three controls, the same front read in the writer's field order, and the state header and class flags it carries (needs the dump)"
	@echo "  state-mask-readers    every operand at `UState`'s mask block in the image: the one site that combines"
	@echo "                        `ProbeMask` with `IgnoreMask`, and the bit no reader names (needs the dump)"
	@echo "  state-mask-population  per ProbeMask bit: the classes that set it and their parent does not, against the"
	@echo "                        declarations they carry -- one bit of 14 separates (needs the dump)"
	@echo "  state-mask-labels     the ignores clause as the mask's label table: ten positions named by implication,"
	@echo "                        four co-ignored name-sets, and the other mask naming one of them (no dump)"
	@echo "  class-record-room     the 32 impossible block starts, re-located by the record fields (needs the dump)"
	@echo "  class-tail-units      the record tail's units, and whether the 32 claims start inside one (needs the dump)"
	@echo "  class-tail-run        the run after the last unit: names, an import reference, a name, a list; where the census starts"
	@echo "  class-record-overshoot  the arrays that end past the block start, against the locator head census"
	@echo "  class-overshoot-stream  the defaults stream read from the block start, on the rows the head census is silent on, and at every offset inside a short row's trailer"
	@echo "  archive-slots          the archive's vtable and one compact field per FName, measured from its slots"
	@echo "  record-writer-calls    every call into the record and name writers, and the member each is handed"
	@echo "  xdk-entry-callers      who calls an XDK entry point, and how each caller body is itself reached"
	@echo "  xboxaudio-chain how the audio module's unnamed bodies are reached, from their own call edges"
	@echo "  audio-slot-receivers  what loads the receiver at each audio slot-31 dispatch site"
	@echo "  audio-slot-typing     which class each of those receivers belongs to, and its own slot 31"
	@echo "  audio-engine-init     the body that reads the AudioDevice key, builds the subsystem and dispatches the device slot"
	@echo "  audio-runtime         what the audio subsystem does per frame: the pump, its gates, the file path, the counters"
	@echo "  xvoice-modes          the four voice-mode classes: vtable slots, static object, device-create call"
	@echo "  stat-registry         the stat registrations the engine, renderer and audio module make at init"
	@echo "  stat-scope-uses       which sites index the cycle-scope array with one of the audio ids"
	@echo "  class-member-map       where a class's members begin, read from its destructor's lea/call chain"
	@echo "  member-access-census  every access to a member displacement, and the stride it indexes at"
	@echo "  class-array-head      the three head dwords of the Class +0x4c4 array, and who writes them"
	@echo "  class-config-pair     the Class +0x4b0/+0x4b4 pair: the class reference and the config name"
	@echo "  member-assert-names   the member displacements the image names in its own assert expressions"
	@echo "  class-reach   every class vs the content that instantiates it (PLAN 5.6, no dump needed)"
	@echo "  class-native-roster  which classes the image compiles, from its own C++ type strings (needs the dump)"
	@echo "  map-class-refs       classes a map names but never instantiates (needs the dump)"
	@echo "  defaults-refs the classes a defaults block names, as a graph (PLAN 3.4, needs the dump)"
	@echo "  native-reconcile  script native() declarations vs the native records (PLAN 3.9, needs the dump)"
	@echo "  native-bodies mark every native body in the extracted tree + the cross-link table (PLAN 3.9, needs the dump)"
	@echo "  native-census which of the registration table's body addresses are function starts (PLAN 3.9, needs the image)"
	@echo "  native-operators which record each operator declaration composes (PLAN 3.9, needs the dump)"
	@echo "  rebuild       run the rebuild pipeline stage by stage (PLAN 6.1; needs the dump)"
	@echo "  serialize-slots  every class's Serialize override from its class table (PLAN 3.7; needs the dump)"
	@echo "  opcode-table  the walker's opcode map and per-group operand rules (PLAN 3.7; needs the dump)"
	@echo "  opcode-table-check  validate the committed table with no image (what make ci runs)"
	@echo "  opcode-usage  which opcodes the shipped scripts that walk clean actually use (needs the dump)"
	@echo "  switch-operands  what a 0x05 switch's operand byte is: the width of the value it compares"
	@echo "  switch-join      the two switch censuses joined arm by arm (dump-free)"
	@echo "  switch-arms      where a Case's arm body ends: its next case, its break and the switch end"
	@echo "  text-switches    the source's switch/case labels against the bytecode's arms, arm by arm"
	@echo "  script-calls  every call site in the corpus, static or by name (needs the dump)"
	@echo "  decompiler-gaps  the reconstruction against the shipped source, per class (needs both trees)"
	@echo "  decompiler-operators  the negation and its position, against the shipped source (needs both trees)"
	@echo "  decompiler-operator-regions  which text region the operator deficit sits in (needs the dump and a tree)"
	@echo "  decompiler-notfix  write the reconstruction with every postfix negation moved in front (needs the tree)"
	@echo "  payload-tail  every Function payload's tail, checked against its script (docs/BYTECODE.md; needs the dump)"
	@echo "  rebuild-hybrid  our scripts + original assets: 18 assembled packages, a manifest, a missions list (PLAN 6.4)"
	@echo "  rebuild-full    + compile/repack/check/boot, which report SKIP with their reason"
	@echo "  function-flags  every function's FunctionFlags from its export payload (docs/systems/NETWORK.md; needs the dump)"
	@echo "  lipsinc-index  the LIPSinc .map phonemes and .lad containers (docs/formats/lipsinc-lad.md; needs the dump)"
	@echo "  lipsinc-frames the .lad body as frames of one 32-byte record per channel (needs the dump)"
	@echo "  lipsinc-parse  the whole .lad replayed in the loader's order, every byte accounted for (needs the dump)"
	@echo "  lipsinc-tracks the .lad body past the pose frames: named clips, then a track table (needs the dump)"
	@echo "  lipsinc-keys   each track's key block: 26 groups of (time, value) keys (needs the dump)"
	@echo "  lipsinc-groups the 26 groups as a slot table: weights vs signed values, redundant pairs (needs the dump)"
	@echo "  opcode-refusals the 85 scripts the bytecode walker still refuses, one row each (needs the packages)"
	@echo "  matching-baseline per package, the functions a rebuild must match and the ones the comparator can grade"
	@echo "  opcode-pairs  every opcode swap the table permits, what it does to the walk, and the L2 control reach"
	@echo "  opcode-band   both bands: 0x70..0xff slot by slot, 0x60..0x6f index by index: runtime value, record, declaration (no dump)"
	@echo "  native-opcodes-check  the native-call census against the opcode census: two counts of the same tokens (no dump)"
	@echo "  refusal-candidates which single table row would recover the most refused scripts (one variable at a time)"
	@echo "  lipsinc-sampler  what the runtime answers where a curve has no keys: hold, not extrapolation (needs the dump)"
	@echo "  lipsinc-weights  which slots the consumer applies: a non-zero value, and 65.5% of them are zero (needs the dump)"
	@echo "  lipsinc-sampler-ops  the two sampler bodies: what memory they read, and the one f64 they write (needs the dump)"
	@echo "  lipsinc-pack-keys  the clip directory inside each .lad, and the voice names it keys (needs the dump)"
	@echo "  lipsinc-bones  the channel table as an ordered bone list, and the pose record's angle (needs the dump)"
	@echo "  lipsinc-bone-owners  which packages declare each .lad channel name as a bone (needs the dump)"
	@echo "  lipsinc-runtime  the LIPSinc support functions, from their own log strings (needs the dump)"
	@echo "  lipsinc-formats  which body reads which LIPSinc file, and whether anything reaches it (needs the dump)"
	@echo "  lipsinc-globs  which path each LIPSinc .lad find expands against, and whether one reaches the root (needs the dump)"
	@echo "  function-no-script  which Function payloads carry no script epilogue, and whether every one is native (needs the dump)"
	@echo "  map-script          whether any map carries compiled script, and which actors carry a level's logic (needs the dump)"
	@echo "  action-wiring       which sequence's Actions array runs which placed action, and which actions run nowhere"
	@echo "  event-wiring        which event names a map's actors fire and which its sequences wait on"
	@echo "  event-targets       which actor an event name lands on, and whether that arms its sequence"
	@echo "  action-order        the order inside an Actions array, and the five classes that move it"
	@echo "  action-paths        the paths an Actions array allows, and what each branch reads"
	@echo "  map-name-values    what a map name table is made of: objects, values, vocabulary"
	@echo "  map-class-carriers which property a map uses to name a class it never places"
	@echo "  action-reach        whether the placement that fires a name is itself reached"
	@echo "  ui-menu-flow       which page opens which, the dead links, and which HUD a class names (UI.md)"
	@echo "  ui-list-rows       a list row's columns: the cell table, the screen and the row (UI.md)"
	@echo "  ui-list-native     a list row's slot: the delegate chain, the rect and ItemHeight (UI.md)"
	@echo "  ui-layout-native   what a Win* value is relative to: the eight conversions and the corpus (UI.md)"
	@echo "  defaults-locator-guard  the emitter's locator against the record-group rule, per class (UI.md)"
	@echo "  action-defects      the branch placements their own data does not decide"
	@echo "  action-parameters  every parameter a placed action carries, and the three defaults that decide a run"
	@echo "  tag-origin         where a refused tag name lives, and the five values of one"
	@echo "  tag-encodings      re-encode every shipped property tag and census the value widths"
	@echo "  value-layouts      decode every shipped value by its class own rule and census the misses"
	@echo "  action-relocation  the candidate census behind refusing a block whose names its class does not declare"
	@echo "  class-text-comments  the classes whose whole body sits inside a block comment"
	@echo "  class-text-bodies    what a disabled function body weighs, and its live twin"
	@echo "  native-count-closure  the two native counts, closed per package by identity (dump-free)"
	@echo "  native-record-check  every natives.csv row against the record own token and flags"
	@echo "  native-fill           the body array and the two tables its installers fill"
	@echo "  cast-dispatch    the byte that selects a conversion, and which slots the scripts emit"
	@echo "  campaign-matrix  missions x maps x speech x music x chapters (dump-free: reads committed CSVs)"
	@echo "  content-census   which game classes are placed in a map (needs the dump and WORK/UnrealScript)"
	@echo "  dialogue-index   speech lines per mission, from the Speech/ WAV names (needs the dump)"
	@echo "  property-types   UnProp property-type census from ExportAt output (needs WORK/native)"
	@echo "  token-map        the bytecode token map calibrated against the private tree (needs ORACLE_DIR)"
	@echo "  game-modules     per-module function counts from a native index (needs WORK/native)"
	@echo "  package-check    the Packages.md5 check objects (needs the dump)"
	@echo "  package-check-code  the functions that read the check file, from the image (needs the dump)"
	@echo "  package-check-pairs  pair each check record with the package its GUID names (needs the dump)"
	@echo "  package-check-quick  reproduce every check record's quick digest from header + names (needs the dump)"
	@echo "  package-check-emit  write a Packages.md5 of our own, and reproduce the shipped one byte for byte (needs the dump)"
	@echo "  savegame-paths   the save/load call sites, read from the shipped ScriptText (needs the dump)"
	@echo "  gate-operands    the three operands of Actor's +0x10 gate, censused at every site (needs the dump)"
	@echo "  savegame-events  which classes declare LoadSaveGameInfo / PostLoadSavedGame (needs the scripts-dedup tree)"
	@echo "  console-commands the console's exec-function surface, from the scripts and the binary's Exec flag"
	@echo "  interaction-setup  every Interaction the game installs on the player, and the routine that does it"
	@echo "  karma-runtime    the Karma (ragdoll physics) functions, from their own strings (needs the dump)"
	@echo "  module-split     per-function module attribution, the per-module export plan (dump-free)"
	@echo "  gnatives-writes  the GNatives slots the image writes itself, and the value in each (needs the dump)"
	@echo "  gnatives-records  the storeless slots, named by the {name, body} record that carries the body (needs the dump)"
	@echo "  gnatives-stubs    the storeless slots, from the stub that pushes its own slot index (needs the dump)"
	@echo "  gnatives-name-stubs  the stubs that push -1: the name-registered natives (needs the dump)"
	@echo "  gnatives-mission  the diff between the menu-time GNatives dump and one taken after a mission loads"
	@echo "  native-channels  which channel registers each index-less native: stub, record, store or nothing"
	@echo "  module-lists     one address list per module for ExportAt.java, under $(WORK)"
	@echo "  module-attribution  which translation unit an unnamed function belongs to, by address locality"
	@echo "  class-ctors     every class constructor and destructor, from the class table each installs"
	@echo "  class-ctor-base  the base constructor each class table store actually calls, from the last call before it"
	@echo "  class-ctor-receivers  which class each multi-store body belongs to, by the route that reaches it"
	@echo "  class-registrations  every class registration site, its class literal and the table its thunk lands on"
	@echo "  class-size-sources  which artifacts carry the object size, and whether they are one read"
	@echo "  class-orphan-tables  the store sites of the 24 tables no registration reaches, and what calls them"
	@echo "  native-island  the thunk hole between FUN_003f28b0 and FUN_003f6d70, read stub by stub"
	@echo "  native-island-gaps  the 61 other-gap tail jumps, read for a caller"
	@echo "  gap-heads  every head the pad-before + prologue rule finds in the map gaps, and what names it"
	@echo "  class-table-parent-edge  each table's parent, from its installer base-constructor call"
	@echo "  class-table-lca         what the callers of a table's installer share: their nearest common ancestor"
	@echo "  class-name-pair  pair an unpaired registration literal to a class table, from the tree"
	@echo "  class-tree-edges  the subclass relation the constructors encode, and the count block on its page"
	@echo "  class-table-reconcile  both booted class-table reads scored against the literal artifact"
	@echo "  class-table-parents  name a class table from the callers of the function that installs it"
	@echo "  class-table-store-fields  where a class table's stores write: [reg], a member, a stack slot"
	@echo "  class-store-provenance    who the store's pointer is: this, a member, a frame slot, a global"
	@echo "  class-receiver-reads     the receiver an arithmetic ecx names: an array element, a static, a size"
	@echo "  class-member-tables      what a member table holds: its slots, shapes and families"
	@echo "  class-plain-tables       what an unnamed table is: a class table or an interface"
	@echo "  class-slot-tokens        the .cpp file each class table's slot bodies assert in"
	@echo "  class-interface-tokens  the interface vtables' assert-file vote (no name channel)"
	@echo "  class-interface-behaviour  what the interface slots hold: bodies, callees and literals"
	@echo "  class-interface-installers  which class builds an interface object, and the owed representatives per slot"
	@echo "  class-interface-rtti       is there RTTI on a table? the COL channel, with a control"
	@echo "  interface-lib-names        which interface tables the supplied libraries' own symbols name"
	@echo "  class-slot-declarers       who declares a gap body that sits in a table slot, and the name it earns"
	@echo "  declarer-residue           what stops the walk's 35 residue bodies: a check() block, a fold, or no name"
	@echo "  class-interface-residue    the default bodies read, and the four tables nothing stores"
	@echo "  gap-body-files           what a gap head says about itself: assert path, string, call and name literal, at instruction boundaries"
	@echo "  gap-body-families        what the bodies nothing names are families of, read against the .text-internal reference channel"
	@echo "  gap-body-names           write the walker names that census derives into symbols/xbox_functions.csv (no dump)"
	@echo "  global-slot-stores       who installs each global function pointer slot, and what it holds (dump)"
	@echo "  residue-bodies           the thread's last unnamed bodies, read one at a time (dump)"
	@echo "  interface-slot-bodies    the 364 interface-held bodies at their slot index: a table's own, a copy, or one method several share (dump)"
	@echo "  silent-bodies            the 427 bodies nothing names, read at their own bytes: a row's tail, a copy, or nothing (dump)"
	@echo "  symbol-extents           the extents the map stops short of, from every row and its last instruction (dump)"
	@echo "  class-parent-relations   the class object's Super against the installer's call: the script parent and the native base (no dump)"
	@echo "  class-interface-shapes   which of the 232 interfaces are the same one, and which have a name"
	@echo "  class-ladder-rungs       the 493 measured parent edges as rungs: what a child repeats, replaces, adds"
	@echo "  class-interface-families one read per interface family: the representatives the per-body read owes"
	@echo "  class-table-installer-shape  whether the body that installs a nameless table is a ctor or dtor"
	@echo "  class-ctor-evidence      the literals, callees and parent of every table's installer body"
	@echo "  class-installer-callers  who calls each table's installer body, over all 724 tables"
	@echo "  registration-sites  every class-constructor call site and the class literal it pushes (needs the dump)"
	@echo "  module-census    what the exported bodies are: section, fan-in, literals (needs the dump and the export)"
	@echo "  body-read        exported bodies of D3DDrv and XboxDrv: translation unit, literals, callee modules, slots (needs the export)"
	@echo "  library-bodies   the library sections' own evidence: strings, source paths, RTTI, direct calls (needs the dump)"
	@echo "  body-name        which bodies name themselves from their own literals or a byte-identical twin (needs the export)"
	@echo "  defaults-misses  why each class has no fully declared defaults block (needs the dump)"
	@echo "  defaults-residue the values the defaults renderer refuses, as shape rows (needs the dump)"
	@echo "  delegate-defaults a delegate default decoded as {object, function} (needs the dump)"
	@echo "  defaults-blockstart where a delegate tag sits, and whether its value is a record run (needs the dump)"
	@echo "  defaults-blockstart-census every located block start tested against a shifted control (needs the dump)"
	@echo "  property-serialisers which vtable slot serialises a property value, and a delegate pair (needs the dump)"
	@echo "  maps-parse       map summary from the package headers (needs the dump and Sg1Tool)"
	@echo "  artifact-hashes  the expected SHA-256 of every committed artifact (checked in make ci)"
	@echo "  versions         check tools/versions.lock against this machine (--strict to fail on a mismatch)"
	@echo "  assert-residual  classify the assert sites that are still in no function (needs asserts.tsv)"
	@echo "  hud-console-font  which font the console's input line is drawn in (needs the dump; no boot)"
	@echo "  hud-messages     which HUD class draws which message, from the scripts (needs the dump; no boot)"
	@echo "  hud-text         read the HUD's three text boxes over a live stub (needs a boot: tools/xemu/hud-text.py)"
	@echo "  map-frames       read each PASS row's post-load frame: the HUD corner, into inventory/map_frames.csv"
	@echo "  checkpoint-loads load a shipped .sgs inside its own level and read whether play resumes"
	@echo "  checkpoint-arms  every committed breakpoint set, one copy of its bytes at its own site (needs the dump)"
	@echo "  save-path-compose which path the checkpoint loader composes, and where the shipped .sgs are"
	@echo "  path-literals    every path-shaped literal in the image, and the slots of the file manager table"
	@echo "  fmgr-dispatch    which slots of that table the image calls, and what each body answers"
	@echo "  fmgr-live-object which object the global holds: the singleton row, its table, and every access"
	@echo "  fmgr-installs    every store to that global, the frame slot it points at, and the phase each belongs to"
	@echo "  linker-purge     what the array the file-manager purge walks holds, and why its per-element cast is an identity"
	@echo "  class-flag-word  the class flag word the purge's byte gates, its inherit mask and every bit the packages carry"
	@echo "  class-flag-readers  what each class-flag bit's readers do with the answer"
	@echo "  class-flag-stores   every write to the class flag word, where its value comes from, and who can call it"
	@echo "  native-unreachable bodies no byte of the image points at, and the copy of the class ctors"
	@echo "  vehicle-seats    read the seat/turret wiring out of the default properties into inventory/vehicle_seats.csv"
	@echo "  voice-packs      which pack each class under StargatePawn speaks with, into inventory/voice_packs.csv"
	@echo "  voice-sets       how many voices each pack holds, into inventory/voice_sets.csv"
	@echo "  voice-descs     what a per-sound VoiceDesc holds, into inventory/voice_descs.csv"
	@echo "  weapon-links    which class each weapon-tree class names in its defaults, into inventory/weapon_links.csv"
	@echo "  weapon-effective  the same graph resolved through the class chain, into inventory/weapon_effective.csv"
	@echo "  native-opcodes  the slots the native-call opcodes above 0x5f carry, into inventory/native_opcodes.csv"
	@echo "  native-binder    the names the binder resolves index-less natives from (needs the dump; no boot)"
	@echo "  native-table     each of those names' body address, from the image's own registration table (needs the dump; no boot)"
	@echo "  ci            the checks that need no game data (committed CSVs, symbol map, generated docs)"
	@echo "  check         verify-dump + inventory drift check"

verify-dump:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/make-manifest.py "$(SG1_DUMP)" \
		-o inventory/manifest.sha256 --check

# PLAN 1.5's software half: copy the manifest's roots to a read-only tree and verify the copy. The
# chmod is the point -- a tree nobody can write to cannot drift, and verify-dump after the copy proves
# the copy is of the same bytes the manifest was made from.
PRISTINE_DUMP ?= $(HOME)/sg1/dump-pristine
pristine-dump:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@mkdir -p "$(PRISTINE_DUMP)"
	@chmod -R u+w "$(PRISTINE_DUMP)" 2>/dev/null || true
	@rsync -a --delete "$(SG1_DUMP)/README.txt" "$(PRISTINE_DUMP)/"
	@rsync -a --delete "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15" "$(PRISTINE_DUMP)/"
	@chmod -R a-w "$(PRISTINE_DUMP)"
	@$(MAKE) --no-print-directory verify-dump SG1_DUMP="$(PRISTINE_DUMP)"
	@echo "pristine copy at $(PRISTINE_DUMP): read-only, verified against inventory/manifest.sha256"

manifest:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/make-manifest.py "$(SG1_DUMP)" -o inventory/manifest.sha256

inventory:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/file-stats.py "$(SG1_DUMP)" -o inventory
	@$(DOTNET) run --project tools/Sg1Tool -c Release -- \
		inventory --dump "$(SG1_DUMP)" --out inventory
	@$(PYTHON) tools/xbe.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" \
		asserts -o inventory
	@$(PYTHON) tools/gen-inventory-doc.py

decompile:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@$(DOTNET) run --project tools/Sg1Tool -c Release -- \
		decompile --dump "$(SG1_DUMP)" --out "$(WORK)/UnrealScript"
	@$(PYTHON) tools/token-gaps.py "$(WORK)/UnrealScript"

# Native track: needs Ghidra (GHIDRA_HOME) and a JDK 25 on JAVA_HOME (or under $HOME/tools/jdk-*).
# Writes build/ghidra/, symbols/xbox_functions.csv and inventory/xbe_block_seeds.csv. The analysis also
# seeds functions for code that nothing calls directly (tools/ghidra/ghidra_scripts/SeedGaps.java),
# which is the only way the VM's own routines get analysed at all (docs/NATIVE_VM.md). Block seeds are
# promoted blocks rather than function entries and are listed there so nothing mistakes them for one.
# Run `make ghidra`, then `make natives`, then `make ghidra` again: the dispatch table can only be
# located against a finished analysis, and naming its targets is a post-script of the next import.
ghidra:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@GHIDRA_HOME="$(GHIDRA_HOME)" sh tools/ghidra/run-analysis.sh "$(SG1_DUMP)" "$(GHIDRA_HOME)"

# GNatives: locate the dispatch table from the VM's own assert text, and name the indices the
# packages declare. There is no index -> address map: the table has no bytes in the file.
# The runtime dump is taken from the emulator (docs/XEMU.md) and never committed: it is guest memory.
# What gets committed is inventory/gnatives_slots.csv, the derived index -> address map.
natives:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@test -f "$(WORK)/gnatives/runtime.bin" || { \
		echo "no runtime dump at $(WORK)/gnatives/runtime.bin -- see docs/XEMU.md"; exit 2; }
	@$(PYTHON) tools/gnatives.py \
		"$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory \
		--runtime "$(WORK)/gnatives/runtime.bin"
	@$(PYTHON) tools/native-names.py --natives inventory/natives.csv -o inventory \
		--slots inventory/gnatives_slots.csv --symbols-out symbols/xbe_dispatch.csv

# U7's static half: the GNatives slots the image writes itself and the value each store carries. No boot and
# no Ghidra -- it reads the store instructions, resolves each value through the pointer table they load from,
# and reconciles the result with the runtime dump in inventory/gnatives_slots.csv.
gnatives-writes:
	@test -f "$(GAME_DIR)/default.xbe" || { echo "no default.xbe under $(GAME_DIR)"; exit 2; }
	@$(PYTHON) tools/gnatives-writes.py --xbe "$(GAME_DIR)/default.xbe" -o inventory
	@echo "wrote inventory/gnatives_write_sites.csv"

# U7's other half: a slot `gnatives-writes` cannot see is not a slot without evidence. Every native body also
# sits in a `{pool name, body}` record in .data, so pairing the live slots with those records names the blind
# ones (docs/NATIVE_VM.md). Reads the image and two committed CSVs; no boot.
gnatives-records:
	@test -f "$(GAME_DIR)/default.xbe" || { echo "no default.xbe under $(GAME_DIR)"; exit 2; }
	@$(PYTHON) tools/gnatives-records.py --xbe "$(GAME_DIR)/default.xbe" -o inventory

# U7's third shape: each of the 123 storeless slots has its own registration stub in .text -- `push &body;
# push <index>; call 0x46c60` -- and the registrar does the `mov [eax*4+0x6313e8], edx` a store scan cannot see.
# Reads the image and two committed CSVs; no boot, no Ghidra.
gnatives-stubs:
	@test -f "$(GAME_DIR)/default.xbe" || { echo "no default.xbe under $(GAME_DIR)"; exit 2; }
	@$(PYTHON) tools/gnatives-stubs.py --xbe "$(GAME_DIR)/default.xbe" -o inventory

# The same stub shape with `push -1` instead of an index: the name-registered natives. The registrar returns for -1,
# so these 467 bodies reach no slot at the main menu; each one carries a `{name, body}` record.
gnatives-name-stubs:
	@test -f "$(GAME_DIR)/default.xbe" || { echo "no default.xbe under $(GAME_DIR)"; exit 2; }
	@$(PYTHON) tools/gnatives-name-stubs.py --xbe "$(GAME_DIR)/default.xbe" -o inventory

# The menu-time side of the diff is the committed map, not a scratch dump: `$WORK/gnatives/runtime.bin` is pruned
# with the rest of a run's scratch, and the map carries the same index -> address pairs. Point MENU_BASELINE at a
# raw 16 KB dump only to compare two boots.
MENU_BASELINE ?= inventory/gnatives_slots.csv
MISSION_DUMP  ?= $(WORK)/mission-gnatives/index-10/gnatives.bin

# U7's second snapshot: the same 16 KB table read out of a guest that has a mission loaded (the first was taken
# at the main menu). Both dumps stay under $(WORK) -- they are guest memory -- and only the diff is committed:
# which slots the mission brought in, and through which channel the image registers them. Produce the second
# dump with `tools/xemu/gnatives-mission.sh 10` (one boot, M00); this target then reads both.
gnatives-mission:
	@test -f "$(GAME_DIR)/default.xbe" || { echo "no default.xbe under $(GAME_DIR)"; exit 2; }
	@test -f "$(MENU_BASELINE)" || { echo "no menu baseline at $(MENU_BASELINE)"; exit 2; }
	@test -f "$(MISSION_DUMP)" || { \
		echo "no mission dump at $(MISSION_DUMP) -- run tools/xemu/gnatives-mission.sh 10 first"; exit 2; }
	@$(PYTHON) tools/gnatives-mission.py "$(GAME_DIR)/default.xbe" \
		--menu "$(MENU_BASELINE)" --mission "$(MISSION_DUMP)" -o inventory

# Which channel registers each of the 523 index-less `native` declarations: a `push -1` stub, the `{name, body}`
# record the name lookup binds from, or the class's store-registered slots. The 56 with no stub resolve as 41
# `Object` records and 15 declarations in packages the image does not carry (docs/NATIVE_VM.md).
native-channels:
	@test -f "$(GAME_DIR)/default.xbe" || { echo "no default.xbe under $(GAME_DIR)"; exit 2; }
	@$(PYTHON) tools/native-channels.py --xbe "$(GAME_DIR)/default.xbe" -o inventory

# Where each class object is built: every `E8 rel32` in the executable sections whose target is the class
# constructor `FUN_0003af60`, and the class literal each site pushes. No boot and no Ghidra. The class table
# names 466 of these sites and is the check on the scan, not its input (docs/NATIVE_CLASSES.md).
registration-sites:
	@test -f "$(GAME_DIR)/default.xbe" || { echo "no default.xbe under $(GAME_DIR)"; exit 2; }
	@$(PYTHON) tools/registration-sites.py "$(GAME_DIR)/default.xbe" -o inventory/registration_sites.csv
	@echo "wrote inventory/registration_sites.csv"

# Who calls a function: the call graph from `make ghidra`, keyed by address or final name.
call-census:
	@test -d build/ghidra/evidence || { echo "build/ghidra/evidence missing -- run 'make ghidra'"; exit 2; }
	@$(PYTHON) tools/call-census.py --target "$(TARGET)"

# Custom formats: counts from the manifest, containers from the dump, checkpoint schemas via Sg1Tool.
formats:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/formats.py --manifest inventory/manifest.sha256 --samples "$(SG1_DUMP)" -o inventory
	@sh tools/sgs-dump.sh "$(SG1_DUMP)" "$(WORK)/sgs"
	@$(PYTHON) tools/sgs-schema.py "$(WORK)/sgs" -o inventory/sgs_schema.csv

# The checkpoint index lives in the profile, not in the package: `[Saved Games]` maps a file name to the
# description the menu shows, so a rebuilt checkpoint needs a row here as well as a file on disc.
sgs-profile:
	@prof="$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System/Profiles/DefaultProfile/DefaultProfile.sgp"; \
	test -f "$$prof" || { echo "no profile at $$prof (SG1_DUMP=$(SG1_DUMP))"; exit 2; }; \
	$(PYTHON) tools/sgs-profile.py "$$prof"

# A native's arity is in the code, not in the package: the frame slots it reads name the last argument,
# `ret imm16` says who removes them, and its call sites say how many dwords were pushed. This is the
# number a rebuilt caller needs, and `--check` keeps the decoder honest without the dump.
argc-pass:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }; \
	$(PYTHON) tools/argc-pass.py --va $(or $(VA),0x0006f4b0) \
		--dump "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15"

# A displacement is not a field. `class_virtual_overrides.csv` names the class that installs each body,
# so a body with a row is a virtual method of those classes and their deepest common ancestor bounds
# where the field can be declared. Committed CSVs only: no dump, no decompile.
gate-field-owners:
	@$(PYTHON) tools/gate-field-owners.py -o inventory

# The writer's rule starts from both sides: the tags the nine checkpoints carry and the properties
# their classes declare, joined through the class chain. The corpus's own instance total is the control.
checkpoint-schema:
	@$(PYTHON) tools/checkpoint-schema-coverage.py -o inventory

# The writer's rule, tested per tag: every property a checkpoint writes against the value its class would carry
# with no tag, plus the order of the block against the class's own defaults-block order (docs/systems/CHECKPOINTS.md).
checkpoint-defaults:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/checkpoint-defaults-join.py --dump "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15" -o inventory
	@$(PYTHON) tools/checkpoint-defaults-join.py --write-doc docs/systems/CHECKPOINTS.md

# The same rule against the *second* witness: the `.unr`'s own block for each matched actor, which is the placed
# value, plus the maps as a control corpus for the delta rule and the block order they reproduce exactly
# (docs/systems/CHECKPOINTS.md, *The map's block for the same actor*). Reads every map, so it takes ~2 minutes.
checkpoint-map-baseline:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/checkpoint-map-baseline.py --dump "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15" -o inventory
	@$(PYTHON) tools/checkpoint-map-baseline.py --write-doc docs/systems/CHECKPOINTS.md

# Where the 1,112 exports a checkpoint's map does not hold are constructed. Three inputs: the nine files and their
# seven maps, the packages' own ScriptText, and the rendered `defaultproperties` tree -- the last two into $WORK,
# because both are game-derived. The census reads the class's name in five forms (a `class'X'` literal, a
# `"Pkg.X"` string, a class-valued defaults property, a declared property type, an ini section) and the tag inside
# the file that points at the object.
# The console route's stages, read out of the image: whichever of these literals a boot's breakpoints saw is
# the route's trace, and the first one missing names the refusal. `--check` (in `make ci`) validates the
# committed artifact and the page's block without the dump.
loadgame-refusals:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/loadgame-refusals.py --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory
	@echo "wrote inventory/loadgame_refusals.csv"
	@$(PYTHON) tools/loadgame-refusals.py --write-doc docs/systems/CHECKPOINTS.md

# The loader's interior, read as basic blocks: every terminator and target, every call, every pushed literal, and
# the one call whose null return is the FAILED branch. `--check` (in `make ci`) validates the committed artifact and
# the page's block without the dump.
loadgame-loader:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/loadgame-loader.py --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory
	@echo "wrote inventory/loadgame_loader_blocks.csv"
	@$(PYTHON) tools/loadgame-loader.py --write-doc docs/systems/CHECKPOINTS.md

# The loader's read, as edges: every direct call within four steps of the loader, the site and caller each body is
# entered by, its E8 caller count, the dwords that point at it, and any file-or-package literal it pushes. `--check`
# (in `make ci`) validates the committed artifact's chains and the page's block without the dump.
loadgame-readpath:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/loadgame-readpath.py --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory
	@echo "wrote inventory/loadgame_readpath.csv"
	@$(PYTHON) tools/loadgame-readpath.py --write-doc docs/systems/CHECKPOINTS.md

# The name resolver behind the loader's object load, as basic blocks with a verified arm table, plus the split
# rule applied to the nine shipped checkpoints. `--check` (in `make ci`) validates both artifacts and the page's
# block without the dump; `--names` alone needs no dump at all.
loadgame-resolver:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/loadgame-resolver.py --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory
	@echo "wrote inventory/loadgame_resolver_blocks.csv"
	@echo "wrote inventory/checkpoint_names.csv"
	@$(PYTHON) tools/loadgame-resolver.py --write-doc docs/systems/CHECKPOINTS.md

# What the object load asks the file table for: the wrapper's forced flag word, the file body that answers each
# refusal, and the search it makes (`System\<name>*`) tested against the disc. `--check` and `--check-doc` run in
# `make ci` without the dump.
loadgame-filetable:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/loadgame-filetable.py --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" --dump "$(SG1_DUMP)" -o inventory
	@echo "wrote inventory/loadgame_filetable_blocks.csv"
	@echo "wrote inventory/loadgame_file_search.csv"
	@$(PYTHON) tools/loadgame-filetable.py --write-doc docs/systems/CHECKPOINTS.md

# The pass a load ends in: `UObject::EndLoad` as basic blocks, with its batch counter, its pending list and the
# preload walk each verified against the instruction at its site. `--check` and `--check-doc` run in `make ci`
# without the dump.
loadgame-endload:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/loadgame-endload.py --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory
	@echo "wrote inventory/loadgame_endload_blocks.csv"
	@$(PYTHON) tools/loadgame-endload.py --write-doc docs/systems/CHECKPOINTS.md

# The save writer's pushed literals and the serializer call's arity: seven words pushed, four cleaned, a callee
# whose three returns are all plain `ret`s. `--check` (in `make ci`) validates the committed artifact and the page's
# block without the dump.
savegame-writer:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/savegame-writer.py --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory
	@echo "wrote inventory/savegame_writer.csv"
	@$(PYTHON) tools/savegame-writer.py --write-doc docs/formats/sgs-checkpoint.md

checkpoint-residue:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/pkg-script-text.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" --tree --all --write "$(WORK)/residue/scripts"
	@$(PYTHON) tools/defaults-emit.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" --emit "$(WORK)/residue/defaults"
	@$(PYTHON) tools/checkpoint-residue.py --dump "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15" --scripts "$(WORK)/residue/scripts" --defaults "$(WORK)/residue/defaults" -o inventory
	@$(PYTHON) tools/checkpoint-residue.py --write-doc docs/systems/CHECKPOINTS.md

# The write side of a checkpoint is two artefacts, so this target writes both and then reads them back: the
# package is rebuilt from the parsed model, the `[Saved Games]` row goes into a copy of the profile. It reports
# where a rebuild stops rather than guessing, and exits 1 only when a file parses and still rebuilds differently.
sgs-write:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }; \
	$(PYTHON) tools/sgs-write.py --dump "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15" \
		--out "$(WORK)/sgs-write"

# The acceptance half of PLAN 6.4: write the minimal checkpoint that is not the shipped one -- one tag's value,
# moved to something the game would not produce -- and prove the writer's rebuild differs in exactly that value.
# The rewritten file is what `tools/xemu/iso-overlay.sh` puts on a disc and `tools/xemu/checkpoint-load.sh` loads;
# the defaults are the M02B save the load runs already use, with the player name the HUD draws.
SET_FILE     ?= C_M02B_Secondsymbol.sgs
SET_EXPORT   ?= TeamPlayerReplicationInfo33
SET_PROPERTY ?= PlayerName
SET_VALUE    ?= ZZRULE17
checkpoint-set:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/checkpoint-set.py --dump "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15" \
		--file "$(SET_FILE)" --export "$(SET_EXPORT)" --property "$(SET_PROPERTY)" --value "$(SET_VALUE)" \
		--out "$(WORK)/checkpoint-set"

# A boot's arm set is bytes, and a pattern that occurs twice arms the wrong site: the stub reports the first hit
# and spends the label, so the site the row names never stops and the run reads as a silent branch. This reads
# every committed set under tools/xemu/arms/ and answers, from the image alone, whether each pattern occurs once
# and at its own VA -- before a boot is spent on it.
checkpoint-arms:
	@$(PYTHON) tools/xemu/checkpoint-arms.py --dump "$(SG1_DUMP)" -o inventory/checkpoint_arms.csv
	@$(PYTHON) tools/xemu/checkpoint-arms.py --write-doc docs/systems/CHECKPOINTS.md

# Needs the privately held 2006 Classes tree; deliberately not part of `make inventory`.
oracle-diff:
	@test -n "$(ORACLE_DIR)" || { echo "set ORACLE_DIR=/path/to/private/Classes (never committed)"; exit 2; }
	@$(PYTHON) tools/oracle-diff.py --oracle "$(ORACLE_DIR)" --src "$(WORK)/UnrealScript" -o inventory

# Everything CI can check without the dump: CSV shapes, the function and symbol maps, and that the
# generated docs reproduce. AGENTS.md forbids CI from downloading the game, so this is the whole of the
# per-commit gate; the dump-side checks stay in `make check` and `make ghidra`.
ci:
	@$(PYTHON) tools/ci.py
	@$(PYTHON) tools/texture-export.py --check
	@$(PYTHON) tools/animation-export.py --check
	@$(PYTHON) tools/texture-import.py --check
	@$(PYTHON) tools/sound-import.py --check
	@$(PYTHON) tools/gltf_read.py
	@$(PYTHON) tools/mesh_data.py --check
	@$(PYTHON) tools/mesh-export.py --check
	@$(PYTHON) tools/mesh-import.py --check
	@$(PYTHON) tools/skeletal-mesh.py --check
	@$(PYTHON) tools/vert-mesh.py --check
	@$(PYTHON) tools/shape_data.py --check
	@$(PYTHON) tools/material-files.py --check
	@$(PYTHON) tools/asset-rebuild.py --check
	@$(PYTHON) tools/old-scripts.py --check
	@$(PYTHON) tools/animation-import.py --check
	@$(PYTHON) tools/asset-fallback.py --check
	@$(PYTHON) tools/array-read-width.py --check-doc docs/COMPILER_FRONTEND.md
	@$(PYTHON) tools/context-size.py --check-doc docs/COMPILER_FRONTEND.md
	@$(PYTHON) tools/struct-records.py --check-doc docs/COMPILER_FRONTEND.md
	@$(PYTHON) tools/struct-widths.py --check-doc docs/COMPILER_FRONTEND.md
	@$(PYTHON) tools/emit-differ.py --check-doc docs/COMPILER_FRONTEND.md
	@$(PYTHON) tools/l1-ready.py --check-doc docs/L1_READINESS.md
	@$(PYTHON) tools/uscript-package.py --check-doc docs/COMPILE.md
	@$(PYTHON) tools/uscript-constructs.py --check-doc docs/COMPILE.md
	@$(PYTHON) tools/uscript-package-sweep.py --check-doc docs/COMPILE.md
	@$(PYTHON) tools/engine-lineage.py --check-doc docs/ENGINE_LINEAGE.md
	@$(PYTHON) tools/lineage-vtable-names.py --check
	@$(PYTHON) tools/lineage-vtable-names.py --check-doc docs/LINEAGE_NAMES.md
	@$(PYTHON) tools/lineage-body-names.py --check
	@$(PYTHON) tools/lineage-body-names.py --check-doc docs/LINEAGE_NAMES.md
	@$(PYTHON) tools/lineage-ut2004-names.py --check
	@$(PYTHON) tools/lineage-ut2004-names.py --check-doc docs/LINEAGE_NAMES.md
	@$(PYTHON) tools/lineage-label-names.py --check
	@$(PYTHON) tools/lineage-label-names.py --check-doc docs/LINEAGE_NAMES.md
	@$(PYTHON) tools/lineage-map-adds.py --check
	@$(PYTHON) tools/lineage-map-adds.py --check-doc docs/LINEAGE_NAMES.md
	@$(PYTHON) tools/class-macro-names.py --check
	@$(PYTHON) tools/class-macro-names.py --check-doc docs/LINEAGE_NAMES.md
	@$(PYTHON) tools/shader-names.py --check
	@$(PYTHON) tools/shader-names.py --check-doc docs/systems/RENDERER.md
	@$(PYTHON) tools/renderer-names.py --check
	@$(PYTHON) tools/renderer-names.py --check-doc docs/systems/RENDERER.md
	@$(PYTHON) tools/event-stub-names.py --check
	@$(PYTHON) tools/event-stub-names.py --check-doc docs/NATIVE_NOTES.md
	@$(PYTHON) tools/source_labels.py --check
	@$(PYTHON) tools/game-names.py --check
	@$(PYTHON) tools/game-names.py --check-doc
	@$(PYTHON) tools/plain-class-names.py --check
	@$(PYTHON) tools/plain-class-names.py --check-doc
	@$(PYTHON) tools/slot-override-names.py --check
	@$(PYTHON) tools/slot-override-names.py --check-doc
	@$(PYTHON) tools/array-names.py --check
	@$(PYTHON) tools/array-names.py --check-doc
	@$(PYTHON) tools/template-names.py --check
	@$(PYTHON) tools/template-names.py --check-doc
	@$(PYTHON) tools/client-neighbours.py --check
	@$(PYTHON) tools/client-neighbours.py --check-doc
	@$(PYTHON) tools/linux-name-match.py --check
	@$(PYTHON) tools/linux-name-match.py --check-doc
	@$(PYTHON) tools/lineage-build-bracket.py --check
	@$(PYTHON) tools/lineage-build-bracket.py --check-doc docs/ENGINE_LINEAGE.md
	@$(PYTHON) tools/stock-body-diff.py --check
	@$(PYTHON) tools/stock-body-diff.py --check-doc docs/systems/FORK_BODIES.md
	@$(PYTHON) tools/stock-native-diff.py --check
	@$(PYTHON) tools/stock-native-diff.py --check-doc docs/systems/FORK_NATIVE.md
	@$(PYTHON) tools/class-layout.py --check
	@$(PYTHON) tools/class-layout.py --check-doc docs/CLASS_LAYOUT.md
	@$(PYTHON) tools/stock-field-diff.py --check
	@$(PYTHON) tools/stock-field-diff.py --check-doc docs/systems/FORK_NATIVE.md
	@$(PYTHON) tools/stock-logic-match.py --check
	@$(PYTHON) tools/stock-logic-match.py --check-doc docs/systems/FORK_NATIVE.md
	@$(PYTHON) tools/save-marking.py --check
	@$(PYTHON) tools/save-marking.py --check-doc docs/systems/CHECKPOINTS.md
	@$(PYTHON) tools/vehicle-origin.py --check
	@$(PYTHON) tools/vehicle-origin.py --check-doc docs/systems/VEHICLES.md
	@$(PYTHON) tools/vehicle-forces.py --check
	@$(PYTHON) tools/vehicle-forces.py --check-doc docs/systems/VEHICLES.md
	@$(PYTHON) tools/uscript-operator-rows.py --check-doc docs/COMPILE.md
	@$(PYTHON) tools/uscript-operator-pairs.py --check-doc docs/COMPILE.md
	@$(PYTHON) tools/uscript-subobj-refs.py --check-doc docs/COMPILE.md
	@$(PYTHON) tools/uscript-locals.py --check
	@$(PYTHON) tools/uscript-locals.py --check-doc docs/COMPILE.md
	@$(PYTHON) tools/package-order.py --check
	@$(PYTHON) tools/compile-manifest.py --check
	@$(PYTHON) tools/compile-manifest.py --check-doc docs/COMPILE.md
	@$(PYTHON) tools/name-flags.py --check
	@$(PYTHON) tools/squad-rosters.py --check
	@$(PYTHON) tools/squad-rosters.py --check-doc docs/systems/SQUADS.md
	@$(PYTHON) tools/map-squads.py --check
	@$(PYTHON) tools/map-squads.py --check-doc docs/systems/SQUADS.md
	@$(PYTHON) tools/order-presets.py --check
	@$(PYTHON) tools/order-presets.py --check-doc docs/systems/SQUADS.md
	@$(PYTHON) tools/map-presets.py --check
	@$(PYTHON) tools/map-presets.py --check-doc docs/systems/SQUADS.md
	@$(PYTHON) tools/function-flags-rule.py --check
	@$(PYTHON) tools/lipsinc-sampler-ops.py --check-doc docs/formats/lipsinc-lad.md
	@$(PYTHON) tools/lipsinc-pack-keys.py --check-doc docs/formats/lipsinc-lad.md
	@$(PYTHON) tools/lipsinc-globs.py --check-doc docs/formats/lipsinc-lad.md
	@$(PYTHON) tools/xemu/map-loads.py --check-doc docs/MAP_LOADS.md
	@$(PYTHON) tools/xemu/map-frame.py --check-doc docs/MAP_FRAMES.md
	@$(PYTHON) tools/console-commands.py --check-doc docs/XEMU.md
	@$(PYTHON) tools/xemu/checkpoint-load.py --check-doc docs/systems/CHECKPOINTS.md
	@$(PYTHON) tools/save-path-compose.py --check-doc docs/systems/CHECKPOINTS.md
	@$(PYTHON) tools/path-literals.py --check-doc docs/systems/CHECKPOINTS.md
	@$(PYTHON) tools/fmgr-dispatch.py --check-doc docs/systems/CHECKPOINTS.md
	@$(PYTHON) tools/fmgr-live-object.py --check-doc docs/systems/CHECKPOINTS.md
	@$(PYTHON) tools/fmgr-installs.py --check-doc docs/systems/CHECKPOINTS.md
	@$(PYTHON) tools/linker-purge.py --check-doc docs/systems/CHECKPOINTS.md
	@$(PYTHON) tools/checkpoint-defaults-join.py --check-doc docs/systems/CHECKPOINTS.md
	@$(PYTHON) tools/checkpoint-map-baseline.py --check-doc docs/systems/CHECKPOINTS.md
	@$(PYTHON) tools/checkpoint-residue.py --check-doc docs/systems/CHECKPOINTS.md
	@$(PYTHON) tools/loadgame-refusals.py --check
	@$(PYTHON) tools/loadgame-refusals.py --check-doc docs/systems/CHECKPOINTS.md
	@$(PYTHON) tools/loadgame-loader.py --check
	@$(PYTHON) tools/loadgame-loader.py --check-doc docs/systems/CHECKPOINTS.md
	@$(PYTHON) tools/loadgame-resolver.py --check
	@$(PYTHON) tools/loadgame-resolver.py --check-doc docs/systems/CHECKPOINTS.md
	@$(PYTHON) tools/loadgame-filetable.py --check
	@$(PYTHON) tools/loadgame-filetable.py --check-doc docs/systems/CHECKPOINTS.md
	@$(PYTHON) tools/loadgame-endload.py --check
	@$(PYTHON) tools/loadgame-endload.py --check-doc docs/systems/CHECKPOINTS.md
	@$(PYTHON) tools/savegame-writer.py --check
	@$(PYTHON) tools/savegame-writer.py --check-doc docs/formats/sgs-checkpoint.md
	@$(PYTHON) tools/loadgame-readpath.py --check
	@$(PYTHON) tools/loadgame-readpath.py --check-doc docs/systems/CHECKPOINTS.md
	@$(PYTHON) tools/class-flag-word.py --check-doc docs/systems/CHECKPOINTS.md
	@$(PYTHON) tools/class-flag-readers.py --check-doc docs/systems/CHECKPOINTS.md
	@$(PYTHON) tools/class-flag-stores.py --check-doc docs/systems/CHECKPOINTS.md
	@$(PYTHON) tools/native-unreachable.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/class-ctor-base.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/class-registrations.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/class-super-edges.py --check
	@$(PYTHON) tools/class-super-edges.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/class-table-lca.py --check
	@$(PYTHON) tools/class-table-lca.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/class-size-sources.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/class-orphan-tables.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/class-table-installers.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/class-table-store-fields.py --check
	@$(PYTHON) tools/class-table-store-fields.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/class-member-tables.py --check
	@$(PYTHON) tools/class-member-tables.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/class-plain-tables.py --check
	@$(PYTHON) tools/class-plain-tables.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/class-slot-tokens.py --check
	@$(PYTHON) tools/class-slot-tokens.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/class-interface-shapes.py --check
	@$(PYTHON) tools/class-interface-shapes.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/class-ladder-rungs.py --check
	@$(PYTHON) tools/class-ladder-rungs.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/class-interface-families.py --check
	@$(PYTHON) tools/class-interface-families.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/class-table-installer-shape.py --check
	@$(PYTHON) tools/class-table-installer-shape.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/class-ctor-evidence.py --check
	@$(PYTHON) tools/class-ctor-evidence.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/class-installer-callers.py --check
	@$(PYTHON) tools/class-installer-callers.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/class-store-provenance.py --check
	@$(PYTHON) tools/class-store-provenance.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/class-receiver-reads.py --check
	@$(PYTHON) tools/class-receiver-reads.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/native-class-packages.py --check-doc docs/NATIVE_CLASS_TREE.md
	@$(PYTHON) tools/native-island.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/native-island-gaps.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/gap-heads.py --check
	@$(PYTHON) tools/class-slot-declarers.py --check
	@$(PYTHON) tools/class-slot-declarers.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/declarer-residue.py --check
	@$(PYTHON) tools/declarer-residue.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/vehicle-seats.py --check-doc docs/systems/VEHICLES.md
	@$(PYTHON) tools/ai-states.py --check-doc docs/systems/AI.md
	@$(PYTHON) tools/ai-state-body.py --check-doc docs/systems/AI.md
	@$(PYTHON) tools/state-exports.py --check-doc docs/systems/AI.md
	@$(PYTHON) tools/state-entry.py --check-doc docs/systems/AI.md
	@$(PYTHON) tools/state-code.py --check-doc docs/systems/AI.md
	@$(PYTHON) tools/state-natives.py --check
	@$(PYTHON) tools/state-natives.py --check-doc docs/systems/STATE_NATIVES.md
	@$(PYTHON) tools/gname-seed.py --check
	@$(PYTHON) tools/gname-seed.py --check-doc docs/systems/STATE_NATIVES.md
	@$(PYTHON) tools/state-members.py --check
	@$(PYTHON) tools/state-members.py --check-doc docs/systems/STATE_NATIVES.md
	@$(PYTHON) tools/state-mask-labels.py --check-doc docs/NATIVE_VM.md
	@$(PYTHON) tools/jump-census.py --check-doc docs/BYTECODE.md
	@$(PYTHON) tools/jump-census.py --cross-check
	@$(PYTHON) tools/jump-graph.py --check-doc docs/BYTECODE.md
	@$(PYTHON) tools/jump-branches.py --check-doc docs/BYTECODE.md
	@$(PYTHON) tools/switch-join.py --check
	@$(PYTHON) tools/switch-join.py --check-doc docs/BYTECODE.md
	@$(PYTHON) tools/switch-arms.py --check
	@$(PYTHON) tools/switch-arms.py --check-doc docs/BYTECODE.md
	@$(PYTHON) tools/text-switches.py --check
	@$(PYTHON) tools/text-switches.py --check-doc docs/BYTECODE.md
	@$(PYTHON) tools/text-branches.py --check-doc docs/BYTECODE.md
	@$(PYTHON) tools/text-branches.py --check-functions
	@$(PYTHON) tools/text-branches.py --check-continue-sites
	@$(PYTHON) tools/text-branches.py --check-break-sites
	@$(PYTHON) tools/text-stubs.py --check-doc docs/PACKAGE_SCRIPT_TEXT.md
	@$(PYTHON) tools/voice-packs.py --check-doc docs/systems/AUDIO.md
	@$(PYTHON) tools/voice-sets.py --check-doc docs/systems/AUDIO.md
	@$(PYTHON) tools/voice-descs.py --check-doc docs/systems/AUDIO.md
	@$(PYTHON) tools/weapon-links.py --check-doc docs/systems/WEAPONS.md
	@$(PYTHON) tools/class-tree-edges.py --check-doc docs/NATIVE_CLASS_TREE.md
	@$(PYTHON) tools/class-table-parents.py --check-doc docs/NATIVE_CLASS_TREE.md
	@$(PYTHON) tools/class-interface-tokens.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/class-interface-behaviour.py --check
	@$(PYTHON) tools/class-interface-behaviour.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/class-interface-installers.py --check
	@$(PYTHON) tools/class-interface-installers.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/class-interface-rtti.py --check
	@$(PYTHON) tools/class-interface-rtti.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/interface-lib-names.py --check
	@$(PYTHON) tools/interface-lib-names.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/class-interface-residue.py --check
	@$(PYTHON) tools/class-interface-residue.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/gap-body-files.py --check
	@$(PYTHON) tools/gap-body-files.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/gap-body-families.py --check
	@$(PYTHON) tools/gap-body-families.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/gap-body-families.py --check-symbols
	@$(PYTHON) tools/global-slot-stores.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/global-slot-stores.py --check-symbols
	@$(PYTHON) tools/residue-bodies.py --check
	@$(PYTHON) tools/residue-bodies.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/interface-slot-bodies.py --check
	@$(PYTHON) tools/interface-slot-bodies.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/class-parent-relations.py --check
	@$(PYTHON) tools/class-parent-relations.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/silent-bodies.py --check
	@$(PYTHON) tools/silent-bodies.py --check-doc docs/systems/CLASS_REGISTRATION.md
	@$(PYTHON) tools/symbol-extents.py --check
	@$(PYTHON) tools/symbol-extents.py --check-doc docs/SYMBOLS.md
	@$(PYTHON) tools/class-table-reconcile.py --check-doc docs/NATIVE_CLASS_TREE.md
	@$(PYTHON) tools/vcall-dispatch.py --check-doc docs/NATIVE_CLASS_TREE.md
	@$(PYTHON) tools/vcall-receiver.py --check-doc docs/NATIVE_CLASS_TREE.md
	@$(PYTHON) tools/vcall-field-owner.py --check-doc docs/NATIVE_CLASS_TREE.md
	@$(PYTHON) tools/vcall-provenance.py --check
	@$(PYTHON) tools/vcall-provenance.py --check-doc docs/NATIVE_CLASS_TREE.md
	@$(PYTHON) tools/class-tree-docs.py --check-doc
	@$(PYTHON) tools/class-tree-vintages.py --check
	@$(PYTHON) tools/ui-menu-flow.py --check
	@$(PYTHON) tools/ui-menu-flow.py --check-doc docs/systems/UI.md
	@$(PYTHON) tools/ui-list-rows.py --check
	@$(PYTHON) tools/ui-list-rows.py --check-doc docs/systems/UI.md
	@$(PYTHON) tools/ui-list-native.py --check
	@$(PYTHON) tools/ui-list-native.py --check-doc docs/systems/UI.md
	@$(PYTHON) tools/ui-layout-native.py --check
	@$(PYTHON) tools/ui-layout-native.py --check-doc docs/systems/UI.md
	@$(PYTHON) tools/defaults-locator-guard.py --check
	@$(PYTHON) tools/action-wiring.py --check-doc docs/MAP_ACTION_WIRING.md
	@$(PYTHON) tools/event-wiring.py --check-doc docs/MAP_EVENT_WIRING.md
	@$(PYTHON) tools/event-targets.py --check-doc docs/MAP_EVENT_TARGETS.md
	@$(PYTHON) tools/action-order.py --check-doc docs/MAP_ACTION_ORDER.md
	@$(PYTHON) tools/action-paths.py --check-doc docs/MAP_ACTION_PATHS.md
	@$(PYTHON) tools/action-reach.py --check-doc docs/MAP_ACTION_REACH.md
	@$(PYTHON) tools/action-defects.py --check-doc docs/MAP_ACTION_DEFECTS.md
	@$(PYTHON) tools/action-parameters.py --check-doc docs/MAP_ACTION_PARAMETERS.md
	@$(PYTHON) tools/tag-origin.py --check-doc docs/MAP_ACTION_PARAMETERS.md
	@$(PYTHON) tools/tag-encode.py --check-doc docs/NATIVE_PROPERTIES.md
	@sh -n tools/build.sh && echo "ok   build-pipeline: tools/build.sh parses"
	@$(PYTHON) -m py_compile tools/xemu/mem.py tools/xemu/bootcheck.py tools/xemu/drive.py \
		tools/xemu/console-line.py tools/xemu/map-index.py tools/xemu/frame-diff.py \
		tools/xemu/objects.py tools/xemu/ramscan.py tools/xemu/vamap.py tools/xemu/console-state.py \
		tools/xemu/owner.py tools/xemu/names.py tools/xemu/fields.py tools/xemu/hud-link.py \
		tools/xemu/map-loads.py tools/xemu/checkpoint-load.py \
		&& echo "ok   xemu-tools: mem.py, bootcheck.py, drive.py, console-line.py, map-index.py, frame-diff.py, objects.py ramscan.py, vamap.py, console-state.py, owner.py, names.py, fields.py, hud-link.py and map-loads.py compile"
	@$(PYTHON) tools/xemu/ramscan.py --selftest
	@$(PYTHON) tools/xemu/hud-link.py --selftest
	@$(PYTHON) tools/xemu/map-loads.py --check
	@$(PYTHON) tools/xemu/checkpoint-load.py --check
	@$(PYTHON) tools/save-path-compose.py --check
	@$(PYTHON) tools/path-literals.py --check
	@$(PYTHON) tools/fmgr-dispatch.py --check
	@$(PYTHON) tools/fmgr-live-object.py --check
	@$(PYTHON) tools/fmgr-installs.py --check
	@$(PYTHON) tools/linker-purge.py --check
	@$(PYTHON) tools/class-flag-word.py --check
	@$(PYTHON) tools/class-flag-readers.py --check
	@$(PYTHON) tools/class-flag-stores.py --check
	@$(PYTHON) tools/xemu/mem.py --selftest
	@$(PYTHON) tools/xemu/console-state.py --selftest
	@$(PYTHON) tools/xemu/owner.py --selftest
	@$(PYTHON) tools/xemu/names.py --selftest
	@$(PYTHON) tools/xemu/fields.py --selftest
	@$(PYTHON) tools/xemu/sink-slots.py --selftest
	@$(PYTHON) -m py_compile tools/xemu/hud-text.py && echo "ok   hud-text: tools/xemu/hud-text.py compiles"
	@$(PYTHON) tools/xemu/hud-text.py --selftest
	@sh -n tools/xemu/hud-say.sh && echo "ok   hud-say: tools/xemu/hud-say.sh parses"
	@$(PYTHON) -m py_compile tools/xemu/qmp-caps.py && echo "ok   qmp-caps: tools/xemu/qmp-caps.py compiles"
	@$(PYTHON) tools/xemu/qmp-caps.py --selftest
	@$(PYTHON) tools/xemu/drive.py --selftest
	@$(PYTHON) -m py_compile tools/lad-scan.py && echo "ok   lad-scan: tools/lad-scan.py compiles"
	@$(PYTHON) -m py_compile tools/hud-console-font.py && echo "ok   hud-console-font: tools/hud-console-font.py compiles"
	@$(PYTHON) tools/hud-console-font.py --selftest
	@$(PYTHON) -m py_compile tools/hud-messages.py && echo "ok   hud-messages: tools/hud-messages.py compiles"
	@$(PYTHON) tools/hud-messages.py --selftest
	@$(PYTHON) -m py_compile tools/native-binder.py && echo "ok   native-binder: tools/native-binder.py compiles"
	@$(PYTHON) tools/native-binder.py --selftest
	@$(PYTHON) -m py_compile tools/native-table.py && echo "ok   native-table: tools/native-table.py compiles"
	@$(PYTHON) tools/native-table.py --check
	@$(PYTHON) -m py_compile tools/native-reconcile.py && echo "ok   native-reconcile: tools/native-reconcile.py compiles"
	@$(PYTHON) tools/native-reconcile.py --selftest
	@$(PYTHON) -m py_compile tools/native-mark.py && echo "ok   native-mark: tools/native-mark.py compiles"
	@$(PYTHON) tools/native-mark.py --selftest
	@$(PYTHON) tools/native-mark.py --check
	@$(PYTHON) -m py_compile tools/native-census.py && echo "ok   native-census: tools/native-census.py compiles"
	@$(PYTHON) tools/native-census.py --selftest
	@$(PYTHON) tools/native-census.py --check
	@$(PYTHON) -m py_compile tools/native-operators.py && echo "ok   native-operators: tools/native-operators.py compiles"
	@$(PYTHON) tools/native-operators.py --selftest
	@$(PYTHON) tools/native-operators.py --check
	@$(PYTHON) -m py_compile tools/map-list-order.py && echo "ok   map-list-order: tools/map-list-order.py compiles"
	@$(PYTHON) tools/map-list-order.py --selftest
	@$(PYTHON) tools/defaults-refs.py --check
	@$(PYTHON) tools/config-class-refs.py --check
	@$(PYTHON) tools/config-class-refs.py --check-doc docs/systems/TUNING.md
	@$(PYTHON) tools/class-reach.py --check
	@$(PYTHON) -m py_compile tools/pkg-script-text.py && echo "ok   pkg-script-text: tools/pkg-script-text.py compiles"
	@$(PYTHON) tools/pkg-script-text.py --selftest
	@$(PYTHON) tools/pkg-write.py --selftest
	@$(PYTHON) tools/lazy-arrays.py --check
	@$(PYTHON) tools/rebuild-match.py --check
	@$(PYTHON) tools/xemu/loaded-map.py --selftest
	@$(PYTHON) tools/xemu/rebuild-boot.py --check
	@$(PYTHON) tools/xemu/graphics-blocks.py --check
	@$(PYTHON) tools/thunk-targets.py --check
	@$(PYTHON) tools/mission-anchors.py --check
	@$(PYTHON) tools/inventory-index.py --check
	@$(PYTHON) tools/status.py --check
	@$(PYTHON) tools/status.py --selftest

check: verify-dump
	@echo "dump ok; run 'make inventory' and commit if anything drifted"

clean:
	rm -rf tools/Sg1Tool/bin tools/Sg1Tool/obj build/out

# Where ProcessEvent is dispatched from: the per-class tables of code pointers in .rdata and the
# slot that holds it (docs/NATIVE_VM.md, docs/UNKNOWNS.md U8). Reads the image only.
class-tables:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/class-tables.py \
		"$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory

# Which body occupies one slot of every class table, joined to the class and its parent -- the read
# that named the load's dispatch slot (docs/systems/CHECKPOINTS.md). Reads the image and the
# committed table artifacts; needs no boot.
class-slot-census:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/class-slot-census.py \
		"$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory

# Which class owns each table, and every class's object size, from the whole registration-site census
# (docs/systems/CLASS_REGISTRATION.md). Decodes with objdump; needs no python package.
class-names:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/class-table-names.py \
		"$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory

# Which assert sites are still in no function, and whether the bytes there are code or a dword in a
# data table (docs/UNKNOWNS.md U8). Reads the image and the committed map, writes
# inventory/xbe_assert_residual.csv. Needs the assert scan from a `make ghidra` run.
ASSERT_TSV ?= build/ghidra/asserts.tsv
assert-residual:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@test -f "$(ASSERT_TSV)" || { echo "no $(ASSERT_TSV) -- run 'make ghidra' first"; exit 2; }
	@$(PYTHON) tools/assert-residual.py \
		"$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory \
		--functions symbols/xbox_functions.csv --asserts "$(ASSERT_TSV)"

# The published symbol map (PLAN 4.10, docs/SYMBOLS.md). xbox.map is committed; the assembler form is
# regenerated and stays out of git.
symbols:
	@$(PYTHON) tools/make-symbols.py $(if $(SG1_DUMP),--xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe") -o symbols
	@as --32 -o symbols/xbox.sym.o symbols/xbox.sym.s
	@echo "load it: gdb -batch -ex \"symbol-file symbols/xbox.sym.o\""

# Body boundaries the map's own analysis got wrong, applied from reviewed evidence (U36): a body Ghidra
# split at an assert block, one it stopped short of, and one it never made. `--check` (run by `make ci`
# through the tool contract) fails when the committed csv does not carry them, so a re-import that undoes
# a repair is red instead of silently reverting the map.
boundaries:
	@$(PYTHON) tools/symbol-boundaries.py --apply
	@echo "repaired symbols/xbox_functions.csv from symbols/xbe_boundaries.csv; re-run \`make symbols\`"

# Where the map's jump thunks actually go. 75 rows of symbols/xbox_functions.csv are 2, 5 or 6 bytes that
# transfer control (`e9 rel32`, `eb rel8`, `ff 25 disp32`), and the map named each after its target *by
# address*. This decodes each one, follows a chain to its terminal hop, and records the name its target
# earns -- which `symbols/xbe_boundaries.csv` then applies as `rename` rows. `--check` is dump-free and in
# `make ci`, so a re-import that reverts a name is red.
thunk-targets:
	@test -f "$(GAME_DIR)/default.xbe" || { echo "no default.xbe under $(GAME_DIR)"; exit 2; }
	@$(PYTHON) tools/thunk-targets.py --xbe "$(GAME_DIR)/default.xbe" -o inventory --write-doc docs/SYMBOLS.md
	@echo "wrote inventory/thunk_targets.csv and the generated block on docs/SYMBOLS.md"
	@echo "  --check reconciles it with the map without the dump, --emit-boundaries prints the rename rows"

# The CRT's single-argument transcendental intrinsics compile to ten bytes that hand a table entry to
# __cintrindisp1, and the entry carries the name -- so the stub is named from the build's own data.
# `--check` is dump-free and in `make ci`; a stub no map row starts at is reported as a boundary gap in
# inventory/crt_dispatch_stubs.csv rather than dropped, because creating a row moves the map's counts.
crt-dispatch-names:
	@test -f "$(GAME_DIR)/default.xbe" || { echo "no default.xbe under $(GAME_DIR)"; exit 2; }
	@$(PYTHON) tools/crt-dispatch-names.py --xbe "$(GAME_DIR)/default.xbe" -o inventory
	@echo "wrote inventory/crt_dispatch_stubs.csv"
	@echo "  --check reconciles it with the map without the dump, --emit-boundaries prints the rename rows"

# Names the library sections from a locally supplied set of static libraries (PLAN 4.2, U9).
# A linked copy of a COFF member differs only where the linker patched an operand, so masking the
# member's relocation offsets on both sides leaves a byte-exact body -- the libraries are the database,
# and they stay outside this tree. --apply folds the names into the override file and the function map.
xdk-lib-names:
	@test -f "$(GAME_DIR)/default.xbe" || { echo "no default.xbe under $(GAME_DIR)"; exit 2; }
	@test -d "$(XDK_LIBS)" || { echo "no library directory at $(XDK_LIBS) -- set XDK_LIBS to the XDK's xbox/lib"; exit 2; }
	@$(PYTHON) tools/xdk-lib-match.py --libs "$(XDK_LIBS)" --xbe "$(GAME_DIR)/default.xbe" \
		--functions symbols/xbox_functions.csv -o inventory/xdk_lib_names.csv --apply
	@$(PYTHON) tools/native-summary.py --symbols symbols/xbox_functions.csv --overrides symbols/xbe_overrides.csv -o inventory/
	@$(PYTHON) tools/make-symbols.py $(if $(SG1_DUMP),--xbe "$(GAME_DIR)/default.xbe") -o symbols
	@echo "wrote inventory/xdk_lib_names.csv and the names it earned"

# Which shipped shader programs are referenced, and through which wrapper/dispatcher (Phase 6).
shader-programs:
	@test -f "$(GAME_DIR)/default.xbe" || { echo "no default.xbe under $(GAME_DIR)"; exit 2; }
	@$(PYTHON) tools/shader-program-refs.py --xbe "$(GAME_DIR)/default.xbe" -o inventory/shader_programs.csv

# The Karma ragdoll assets and what each one defines (PLAN 5.5; XML, counts only).
ragdolls:
	@test -d "$(GAME_DIR)/Resources" || { echo "no Resources/ under $(GAME_DIR)"; exit 2; }
	@$(PYTHON) tools/ragdoll-census.py --dump "$(GAME_DIR)" -o inventory/ragdoll_assets.csv

# The pixel dispatcher's id -> shader table, read from its own switch tables (Phase 6).
pixel-shader-ids:
	@test -f "$(GAME_DIR)/default.xbe" || { echo "no default.xbe under $(GAME_DIR)"; exit 2; }
	@$(PYTHON) tools/pixel-shader-ids.py --xbe "$(GAME_DIR)/default.xbe" -o inventory/pixel_shader_ids.csv

# Per-method evidence: callees from REL32, literals from DIR32, library attribution from the
# archive member (PLAN 4.9). Needs the libraries and the dump. With no CLASS it regenerates every
# reading the tool knows, which is what the committed artifacts are.
native-method-notes:
	@$(PYTHON) tools/native-method-notes.py $(if $(CLASS),--class "$(CLASS)",) --libs "$(XDK_LIBS)" \
		--xbe "$(GAME_DIR)/default.xbe"

# Group the named library code by C++ class, from the mangled names (PLAN 4.9)
native-code-classes:
	@$(PYTHON) tools/native-code-classes.py -o inventory/native_code_classes.csv

# Name what the masked-body pass cannot reach: a matched function's calls name their targets
# (PLAN 4.2). --apply folds the names into the override file and the function map.
xdk-call-names:
	@test -d "$(XDK_LIBS)" || { echo "no library directory at $(XDK_LIBS) -- set XDK_LIBS"; exit 2; }
	@test -f "$(GAME_DIR)/default.xbe" || { echo "no default.xbe under $(GAME_DIR)"; exit 2; }
	@$(PYTHON) tools/xdk-call-names.py --libs "$(XDK_LIBS)" --xbe "$(GAME_DIR)/default.xbe" \
		-o inventory/xdk_call_names.csv --apply
	@$(PYTHON) tools/native-summary.py --symbols symbols/xbox_functions.csv --overrides symbols/xbe_overrides.csv -o inventory/
	@$(PYTHON) tools/make-symbols.py $(if $(SG1_DUMP),--xbe "$(GAME_DIR)/default.xbe") -o symbols
	@echo "wrote inventory/xdk_call_names.csv and the names it earned"

# The asset export (PLAN 5.1): umodel over every shipped .utx/.usx/.ukx/.uax package. The exported
# data is game data and lands under $WORK; what is committed is the census (inventory/assets.csv,
# inventory/asset_classes.csv) and docs/ASSETS.md, which is generated from it.
assets:
	@test -d "$(GAME_DIR)" || { echo "no game directory at $(GAME_DIR)"; exit 2; }
	@test -x "$(UMODEL)" || { echo "no umodel at $(UMODEL) -- build it from UEViewer tag ue4.27"; exit 2; }
	@$(PYTHON) tools/asset-export.py --dump "$(GAME_DIR)" --out "$(WORK)/extracted/assets" \
		--umodel "$(UMODEL)" -o inventory --doc docs/ASSETS.md

# Every texture read by this project itself; the images go nowhere unless --out is given.
textures:
	@$(PYTHON) tools/texture-export.py --dump "$(GAME_DIR)" --inventory inventory/texture_export.csv

# Every animation set read by this project itself; no files are written unless --out is given.
animations:
	@$(PYTHON) tools/animation-export.py --dump "$(GAME_DIR)" --inventory inventory/animation_export.csv

# Every texture out and in again; the packages have to come back byte for byte.
texture-round-trip:
	@$(PYTHON) tools/texture-import.py --dump "$(GAME_DIR)" --round-trip

# Every sound package built again from its parts, and once more with one sound grown.
sound-round-trip:
	@$(PYTHON) tools/sound-import.py --dump "$(GAME_DIR)" --round-trip

# Export the 133 animation sets and import them again.
animation-round-trip:
	@$(PYTHON) tools/animation-import.py --dump "$(GAME_DIR)" --round-trip

# Read and write every mesh, then build every static mesh and character model again from its exported file.
mesh-round-trip:
	@$(PYTHON) tools/mesh_data.py --dump "$(GAME_DIR)"
	@$(PYTHON) tools/mesh-import.py --dump "$(GAME_DIR)" --round-trip
	@$(PYTHON) tools/skeletal-mesh.py --dump "$(GAME_DIR)" --round-trip
	@$(PYTHON) tools/vert-mesh.py --dump "$(GAME_DIR)" --round-trip

# Move every object of every asset package and read them again.
# Every material, font, palette, physics shape and brush as a JSON file and back; the objects have to come back byte for byte.
material-round-trip:
	@$(PYTHON) tools/material-files.py --dump "$(GAME_DIR)" --round-trip

# Every asset package built from its exported files (`make rebuild-boot` with ASSETS= puts them on a disc).
asset-rebuild:
	@$(PYTHON) tools/asset-rebuild.py --dump "$(GAME_DIR)" --out "$(WORK)/asset-rebuilt" -o inventory

asset-move:
	@$(PYTHON) tools/asset-move.py --dump "$(GAME_DIR)"

# The libraries the image was linked against (PLAN 2.6, docs/IMPORTS.md). Reads the header only.
libraries:
	@test -f "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" || \
		{ echo "no default.xbe under $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/xbe-libraries.py \
		"$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory

# The squad rosters, their members and the spawner names (docs/systems/SQUADS.md). Needs the dump; the
# `--check` and `--check-doc` halves are `make ci` lines, so an artifact that moves fails the gate until it
# is regenerated.
squad-rosters:
	@$(PYTHON) tools/squad-rosters.py "$(SYSTEM_DIR)" -o inventory --scripts
	@echo "wrote inventory/squad_rosters.csv, inventory/squad_members.csv, inventory/squad_script_names.csv"

# The map-side join (docs/systems/SQUADS.md): which placed `SQUAD_*` actor every spawner names, the spawners
# that name none, and every player start's `RosterNumber` slot. Reads the maps; no boot, no image.
map-squads:
	@$(PYTHON) tools/map-squads.py "$(MAPS_DIR)" -o inventory
	@echo "wrote inventory/map_squads.csv, inventory/map_squad_residue.csv, inventory/map_player_starts.csv"

# The order presets (docs/systems/SQUADS.md): each `*_ORDER_*` class's own defaults block, the functions it
# declares against its base's, and the properties that hold one. Reads the packages; no boot, no image.
order-presets:
	@$(PYTHON) tools/order-presets.py "$(SYSTEM_DIR)" -o inventory
	@echo "wrote inventory/order_presets.csv, inventory/order_preset_sites.csv"

map-presets:
	@$(PYTHON) tools/map-presets.py "$(MAPS_DIR)" -o inventory
	@echo "wrote inventory/map_presets.csv, inventory/map_preset_census.csv"

pkg-verify:
	@$(PYTHON) tools/pkg-write.py "$(SYSTEM_DIR)"

pkg-rebuild:
	@$(PYTHON) tools/pkg-write.py "$(SYSTEM_DIR)" --rebuild

# The same writer over every package kind the build ships: game packages (.u), checkpoints (.sgs) and maps (.unr).
# A container claim that only covers one extension is a claim about that extension, not about the writer.
pkg-rebuild-all:
	@test -d "$(SYSTEM_DIR)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/pkg-write.py "$(SYSTEM_DIR)" --rebuild | tail -2
	@$(PYTHON) tools/pkg-write.py "$(GAME_DIR)/System/Profiles/DefaultProfile" --rebuild --ext .sgs | tail -2
	@$(PYTHON) tools/pkg-write.py "$(GAME_DIR)/Maps" --rebuild --ext .unr | tail -2

# The payloads that name file positions of their own (textures, sounds, meshes): the writer has to find every one.
# A build's packages against the shipped ones, function by function: BUILT is the System/ a `make rebuild-hybrid` wrote.
rebuild-match:
	@test -d "$(BUILT)" || { echo "give BUILT=<run>/workdir/System"; exit 2; }
	@$(PYTHON) tools/rebuild-match.py --built "$(BUILT)" --shipped "$(GAME_DIR)/System" -o inventory

lazy-arrays:
	@$(PYTHON) tools/lazy-arrays.py "$(GAME_DIR)" -o inventory

# A disc with the packages of a rebuild, one boot for each map (`MAPS=10-70` is the campaign, about four minutes a map).
rebuild-boot:
	@test -n "$(REBUILT)" -a -n "$(ISO)" || { echo "rebuild-boot: pass REBUILT=<System directory> ISO=<disc image> BIOS= HDD= EEPROM= [MAPS=10] [JOBS=1]" >&2; exit 2; }
	@$(PYTHON) tools/xemu/rebuild-boot.py --iso "$(ISO)" --system "$(REBUILT)" --bios "$(BIOS)" --hdd "$(HDD)" \
		--eeprom "$(EEPROM)" --work "$(WORK)/rebuild-boot" $(if $(ASSETS),--assets "$(ASSETS)") --maps "$(or $(MAPS),10)" --jobs "$(or $(JOBS),1)" -o inventory

pkg-layout:
	@$(PYTHON) tools/pkg-write.py "$(SYSTEM_DIR)" --layout --write inventory
	@echo "wrote inventory/package_layout.csv"

# One payload resized by RESIZE_BYTES on five sampled exports per package, then shrunk back: the round trip is what
# proves the relayout, since a table diff cannot see a region in the wrong place. Measured artifact only.
pkg-resize:
	@$(PYTHON) tools/pkg-write.py "$(SYSTEM_DIR)" --resize $(RESIZE_BYTES) --write inventory
	@echo "wrote inventory/package_relayout.csv (the resized packages themselves stay out of the repo)"

compile-readiness:
	@$(PYTHON) tools/compile-readiness.py -o inventory
compile-readiness-doc:
	@$(PYTHON) tools/compile-readiness.py --write-doc docs/COMPILE.md
	@echo "regenerated the tables in docs/COMPILE.md"

# The four writers joined at class granularity (`docs/COMPILE.md` *The manifest a compile loop reads*): a class
# whose declared script functions have no emitted body, a defaults state outside the four, a flags word the rule
# misses or a class missing from the readiness table all fail `--check`, and the failure names the class.
compile-manifest:
	@$(PYTHON) tools/compile-manifest.py -o inventory/compile_manifest.csv
	@echo "wrote inventory/compile_manifest.csv"
compile-manifest-doc:
	@$(PYTHON) tools/compile-manifest.py --write-doc docs/COMPILE.md
	@echo "regenerated the compile-manifest table in docs/COMPILE.md"

map-census:
	@$(PYTHON) tools/map-census.py "$(MAPS_DIR)" -o inventory
	@echo "wrote inventory/squad_scripts.csv (map, squad_script, spawners)"

# The extent locator takes the earliest parse, and a misparse's leading tag decodes as type 0 (`Invalid`), so the
# block's start is decided by the tag's type instead. Reads the maps; no boot, no image.
actor-prefix-anchor:
	@$(PYTHON) tools/actor-prefix-anchor.py "$(MAPS_DIR)" -o inventory

# The prefix in front of a block is a record -- the class index twice, eight 0xff bytes, four bytes and a closing
# -1 -- so its length is 2*w+13 and the start is predicted rather than rejected. Reads the maps; no boot.
actor-prefix-record:
	@$(PYTHON) tools/actor-prefix-record.py "$(MAPS_DIR)" -o inventory

# The record marks an actor: join each map export's class to classes.csv's super chain and the 34% that carry no
# front fall out as the classes whose chain never reaches Actor. Reads the maps; no boot.
actor-prefix-kind:
	@$(PYTHON) tools/actor-prefix-kind.py "$(MAPS_DIR)" -o inventory

# The record's four middle bytes are a vocabulary of 1,010 values and every reading that would make them a
# reference is refused against a same-band control. Reads the maps; no boot.
actor-prefix-middle:
	@$(PYTHON) tools/actor-prefix-middle.py "$(MAPS_DIR)" -o inventory

package-census:
	@$(PYTHON) tools/package-census.py "$(SYSTEM_DIR)" -o inventory

inventory-index:
	@$(PYTHON) tools/inventory-index.py

status:
	@$(PYTHON) tools/status.py

# Per-class picture of what a checkpoint persists (docs/systems/CHECKPOINTS.md). Reads the committed
# schema only, so it needs no dump.
checkpoints:
	@$(PYTHON) tools/checkpoint-report.py -o inventory

# How a checkpoint's object references resolve: every `ObjectProperty` value is a compact index into the
# file's own export/import tables, and the exports that occur in the mission's map carry the same class
# there (docs/systems/CHECKPOINTS.md), and whether the export order is a construction order (checkpoint_order.csv).
# The census needs the dump; the page renders from the CSVs.
checkpoint-refs:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/checkpoint-refs.py --dump "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15" -o inventory
	@$(PYTHON) tools/checkpoint-refs.py --write-doc docs/systems/CHECKPOINTS.md

# What the load path asks for, read from the image rather than a decompile: the loader's own calls, slots,
# globals and literals, plus the engine's 290 startup FNames paired to their globals (PLAN 5.4,
# docs/systems/CHECKPOINTS.md). LOAD_BODIES is the loader, the exec that calls it, its two file-manager
# neighbours, the package open it makes, the by-name lookup it calls and the slot diagnostic it validates with.
LOAD_BODIES ?= 0x00134d40,0x00149370,0x001347d0,0x00134960,0x00073660,0x00062ff0,0x00063cb0
load-binding:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/load-binding.py --dump "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15" --fname-table --bodies $(LOAD_BODIES) -o inventory
	@$(PYTHON) tools/load-binding.py --write-doc docs/systems/CHECKPOINTS.md

# The fork's script surface: fork classes whose super is a stock engine class (docs/systems/FORK_SURFACE.md).
fork-surface:
	@$(PYTHON) tools/fork-surface.py -o inventory

# The declaration-level diff against stock UE2.5, read from UT2004's shipped script text (PLAN 4.8x,
# docs/systems/FORK_SURFACE.md). The stock trees are paths, never inputs: point them at your own copy.
stock-decl-diff:
	@$(PYTHON) tools/stock-decl-diff.py --dump "$(SYSTEM_DIR)" \
		--stock 3374="$(STOCK_3374)" --stock 3339="$(STOCK_3339)" \
		--stock 126="$(STOCK_126)" -o inventory

# The type-level half of the same diff: a property that keeps its name and changes its type is `same`
# to stock-decl-diff, and that is the change the compile loop actually trips on.
stock-type-diff:
	@$(PYTHON) tools/stock-type-diff.py --dump "$(SYSTEM_DIR)" \
		--stock 3374="$(STOCK_3374)" --stock 3339="$(STOCK_3339)" \
		--stock 126="$(STOCK_126)" -o inventory

.PHONY: stock-decl-gui checkpoint-defaults
stock-decl-gui:
	@$(PYTHON) tools/stock-decl-gui.py --dump "$(SYSTEM_DIR)" --stock 126="$(STOCK_126)" -o inventory

# Which stock line the fork's declarations equal, for every class the diff does not call `same`
# (inventory/stock_decl_lineage*.csv, docs/systems/FORK_SURFACE.md). Reads the same three trees.
.PHONY: stock-decl-lineage checkpoint-defaults
stock-decl-lineage:
	@$(PYTHON) tools/stock-decl-lineage.py --dump "$(SYSTEM_DIR)" \
		--stock 3374="$(STOCK_3374)" --stock 3339="$(STOCK_3339)" \
		--stock 126="$(STOCK_126)" -o inventory

.PHONY: stock-decl-relocated checkpoint-defaults
stock-decl-relocated:
	@$(PYTHON) tools/stock-decl-relocated.py --dump "$(SYSTEM_DIR)" \
		--stock 3374="$(STOCK_3374)" --stock 3339="$(STOCK_3339)" \
		--stock 126="$(STOCK_126)" -o inventory

# Every class export of every stock package, joined to the fork's class names (inventory/stock_twin_scan.csv).
# Header reads only: no ScriptText, no declaration parse.
.PHONY: stock-twin-scan checkpoint-defaults
stock-twin-scan:
	@$(PYTHON) tools/stock-twin-scan.py --stock 3374="$(STOCK_3374)" --stock 3339="$(STOCK_3339)" \
		--stock 126="$(STOCK_126)" -o inventory

.PHONY: mission-anchors checkpoint-defaults
mission-anchors:
	@$(PYTHON) tools/mission-anchors.py --write

# The 7.4y script witnesses: each `script unit` acceptance clause resolved to the shipped construct that
# implements it (inventory/mission_assertions.csv, docs/REGRESSION.md). Reads ScriptText from the packages,
# so it needs the dump; `--check` reconciles the artifact and the page without one.
.PHONY: mission-driver checkpoint-defaults checkpoint-set
mission-driver:
	@$(PYTHON) tools/mission-driver.py --dump "$(SYSTEM_DIR)" --write \
		-o inventory/mission_assertions.csv --write-doc

# The tuning corpus: 137 INIs under System/tweak whose sections are class paths (PLAN 2.5x,
# docs/systems/TUNING.md). Reads the packages for the decoded defaults, so it needs the dump; `--check`
# reconciles the committed artifacts without one.
tweak-census:
	@$(PYTHON) tools/tweak-census.py --dump "$(SYSTEM_DIR)" -o inventory
	@$(PYTHON) tools/tweak-census.py --write-doc

class-config-name:
	@$(PYTHON) tools/class-config-name.py --dump "$(SYSTEM_DIR)" -o inventory

tweak-loader:
	@$(PYTHON) tools/tweak-loader.py --dump "$(SYSTEM_DIR)" -o inventory
	@$(PYTHON) tools/tweak-loader.py --write-doc

# The class values a `config` `Class<...>` key names: the four rules (own-file section, config key, resolved
# literal, declared type) over the tuning corpus (docs/systems/TUNING.md, docs/CUT_CONTENT.md, PLAN 5.6).
config-class-refs:
	@$(PYTHON) tools/config-class-refs.py --dump "$(SYSTEM_DIR)" -o inventory
	@$(PYTHON) tools/config-class-refs.py --readers "$(SYSTEM_DIR)" -o inventory
	@$(PYTHON) tools/config-class-refs.py --write-doc docs/systems/TUNING.md

# The inheritance surface against the two files a chain walk could name -- no dump: five committed CSVs and
# arithmetic (docs/systems/TUNING.md, PLAN 2.5aa).
tweak-inherit:
	@$(PYTHON) tools/tweak-inherit.py -o inventory
	@$(PYTHON) tools/tweak-inherit.py --write-doc

# The config cache's 21-slot vtable: each body's own arity and whether it opens a file by name
# (docs/systems/TUNING.md, PLAN 2.5ab). Needs the image; `--check` reads the artifact and the page.
tweak-cache-slots:
	@$(PYTHON) tools/tweak-cache-slots.py --xbe "$(GAME_DIR)/default.xbe" -o inventory
	@$(PYTHON) tools/tweak-cache-slots.py --write-doc

# Every entry into UObject::LoadConfig and the filename each supplies: the body's own recursion, the
# nine callers outside it, and the four sites that name a file (docs/systems/TUNING.md, PLAN 2.5ac).
loadconfig-entries:
	@$(PYTHON) tools/loadconfig-entries.py --xbe "$(GAME_DIR)/default.xbe" -o inventory --clear
	@$(PYTHON) tools/loadconfig-entries.py --write-doc --write-clear-doc

# Vtable slots of the six classes that declare ucpp natives (docs/systems/UCPP_NATIVES.md). Needs the dump.
ucpp-vtables:
	@$(PYTHON) tools/ucpp-vtables.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory

# Generated release notes for a PLAN 8.4 milestone (docs/RELEASES.md).
release-notes:
	@$(PYTHON) tools/release-notes.py --milestone "$(or $(MILESTONE),a)"

# Subclass tree under a root, with states and content usage (docs/systems/AI.md, VEHICLES.md).
class-graph:
	@$(PYTHON) tools/class-graph.py --root "$(or $(ROOT),BotBase)" -o inventory

# Header + name table of every shipped package (docs/PACKAGE_READER.md). Needs the dump.
package-names:
	@$(PYTHON) tools/ue2pkg.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System"

# Nightly regression: the checks CI cannot run (docs/REGRESSION.md).
nightly:
	@sh tools/nightly.sh

# Can a UE2 compiler read this build? Drives Wine on an unpacked runtime; writes only under $WORK (docs/COMPILER.md).
# Which Epic engine the build forked (docs/ENGINE_LINEAGE.md): the start-up version stamp, the UT2004 markers, the
# D:\uc.xbe site and Epic's setup files. Reads the dump only; an unpacked UE2RT (docs/COMPILER.md) adds the public DLLs' exports.
engine-lineage:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/engine-lineage.py --dump "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15" \
		$(if $(wildcard $(UE2RT)/System/Core.dll),--runtime "$(UE2RT)") -o inventory/engine_lineage.csv --write-doc docs/ENGINE_LINEAGE.md

# PLAN 4.8 / docs/LINEAGE_NAMES.md: the public UE2 Runtime DLLs export their C++ names, and a class table's order
# survives the compiler. APPLY=1 appends symbols/xbe_overrides.csv and renames FUN_* rows in the function map.
lineage-vtable-names:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@test -f "$(UE2RT)/System/Engine.dll" || { echo "no UE2 Runtime under $(UE2RT) -- pass UE2RT=<unpacked 2226>"; exit 2; }
	@$(PYTHON) tools/lineage-vtable-names.py --xbe "$(GAME_DIR)/default.xbe" --runtime "$(UE2RT)/System" \
		-o inventory/lineage_vtable_names.csv --control inventory/lineage_vtable_control.csv \
		--write-doc docs/LINEAGE_NAMES.md $(if $(APPLY),--apply)

# The same page's other two rules. Runs after lineage-vtable-names, whose rows are one of its controls.
lineage-body-names:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@test -f "$(UE2RT)/System/Engine.dll" || { echo "no UE2 Runtime under $(UE2RT) -- pass UE2RT=<unpacked 2226>"; exit 2; }
	@$(PYTHON) tools/lineage-body-names.py --xbe "$(GAME_DIR)/default.xbe" --runtime "$(UE2RT)/System" \
		-o inventory/lineage_function_names.csv --write-doc docs/LINEAGE_NAMES.md $(if $(APPLY),--apply)

# The same rules against a nearer stock build. Runs last: the two artifacts above are its controls.
lineage-ut2004-names:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@test -f "$(UT2004)/System/XInterface.dll" || { echo "no UT2004 patch under $(UT2004) -- pass UT2004=<unpacked ut2004-winpatch3369.exe>/UT2004-Patch"; exit 2; }
	@$(PYTHON) tools/lineage-ut2004-names.py --xbe "$(GAME_DIR)/default.xbe" --runtime "$(UT2004)/System" \
		-o inventory/lineage_ut2004_names.csv --control inventory/lineage_ut2004_control.csv \
		--write-doc docs/LINEAGE_NAMES.md $(if $(APPLY),--apply)

# Which patch the engine was cut from: what each of seven consecutive patches added and removed (U76).
lineage-build-bracket:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@test -d "$(UT2004_PATCHES)/w3236" || { echo "no patches under $(UT2004_PATCHES) -- pass UT2004_PATCHES=<folder of w<build>/UT2004-Patch>"; exit 2; }
	@$(PYTHON) tools/lineage-build-bracket.py --xbe "$(GAME_DIR)/default.xbe" --system "$(SYSTEM_DIR)" \
		--patches "$(UT2004_PATCHES)" -o inventory/lineage_build_bracket.csv --write-doc docs/ENGINE_LINEAGE.md

# The engine's scripts against the build they were cut from; the other builds are the control on that choice.
stock-body-diff:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@test -d "$(UT2004_PATCHES)/w3236" || { echo "no patches under $(UT2004_PATCHES) -- pass UT2004_PATCHES=<folder of w<build>/UT2004-Patch>"; exit 2; }
	@test -f "$(STOCK_126)/Engine.u" || { echo "no UE2 Runtime packages under $(STOCK_126) -- pass STOCK_126=<its System folder>"; exit 2; }
	@$(PYTHON) tools/stock-body-diff.py --dump "$(SYSTEM_DIR)" \
		$(foreach v,3204 3236 3270 3323 3339 3355 3369,--build $(v)="$(UT2004_PATCHES)/w$(v)/UT2004-Patch/System") \
		--build 126="$(STOCK_126)" -o inventory --write-doc docs/systems/FORK_BODIES.md

# The paired C++ functions against the same build, by strings, floats and integers a compiler keeps.
stock-native-diff:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@test -d "$(UT2004_PATCHES)/w3236" || { echo "no patches under $(UT2004_PATCHES) -- pass UT2004_PATCHES=<folder of w<build>/UT2004-Patch>"; exit 2; }
	@$(PYTHON) tools/stock-native-diff.py --xbe "$(GAME_DIR)/default.xbe" \
		$(foreach v,3204 3236 3270 3323 3339 3355 3369,--build $(v)="$(UT2004_PATCHES)/w$(v)/UT2004-Patch/System") \
		-o inventory --write-doc docs/systems/FORK_NATIVE.md

# Stock functions without an export, named by the label their exception handler carries.
lineage-label-names:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@test -d "$(UT2004_PATCHES)/w3236" || { echo "no patches under $(UT2004_PATCHES) -- pass UT2004_PATCHES=<folder of w<build>/UT2004-Patch>"; exit 2; }
	@$(PYTHON) tools/lineage-label-names.py --xbe "$(GAME_DIR)/default.xbe" \
		$(foreach v,3236 3369,--build $(v)="$(UT2004_PATCHES)/w$(v)/UT2004-Patch/System") --write-doc $(if $(APPLY),--apply)

# Bodies that a class table or the render interface names and the function map has no row for.
lineage-map-adds:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@test -d "$(UT2004_PATCHES)/w3236" || { echo "no patches under $(UT2004_PATCHES) -- pass UT2004_PATCHES=<folder of w<build>/UT2004-Patch>"; exit 2; }
	@$(PYTHON) tools/lineage-map-adds.py --xbe "$(GAME_DIR)/default.xbe" \
		--build 3236="$(UT2004_PATCHES)/w3236/UT2004-Patch/System" --write-doc $(if $(APPLY),--apply)

# What IMPLEMENT_CLASS and the class templates make, one set per native class.
class-macro-names:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@test -d "$(UT2004_PATCHES)/w3236" || { echo "no patches under $(UT2004_PATCHES) -- pass UT2004_PATCHES=<folder of w<build>/UT2004-Patch>"; exit 2; }
	@$(PYTHON) tools/class-macro-names.py --xbe "$(GAME_DIR)/default.xbe" \
		--build 3236="$(UT2004_PATCHES)/w3236/UT2004-Patch/System" --write-doc $(if $(APPLY),--apply)

# The shader each renderer constructor compiles, by the game's own enums.
shader-names:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@test -d "$(UT2004_PATCHES)/w3236" || { echo "no patches under $(UT2004_PATCHES) -- pass UT2004_PATCHES=<folder of w<build>/UT2004-Patch>"; exit 2; }
	@$(PYTHON) tools/shader-names.py --xbe "$(GAME_DIR)/default.xbe" \
		--build 3236="$(UT2004_PATCHES)/w3236/UT2004-Patch/System" --write-doc $(if $(APPLY),--apply)

# Names from the symbols of the Linux clients of UT2004, matched across compilers (docs/LINUX_NAMES.md).
UT2004_LINUX ?= $(HOME)/sg1/tools/ut2004linux
linux-names:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@test -d "$(UT2004_LINUX)/lnx3236" || { echo "no Linux patches under $(UT2004_LINUX) -- pass UT2004_LINUX=<folder of lnx<build>/UT2004-Patch>"; exit 2; }
	@$(PYTHON) tools/linux-name-match.py --xbe "$(GAME_DIR)/default.xbe" --client 3236="$(UT2004_LINUX)/lnx3236/UT2004-Patch/System/ut2004-bin" \
		--client 3204="$(UT2004_LINUX)/lnx3204/UT2004-Patch/System/ut2004-bin" \
		--client mac="$(UT2004_LINUX)/mac3236/ut2004patch/new/System/ut2004-bin" --write-doc $(if $(APPLY),--apply)

# The same callers, callees and strings as a function of the Linux client. Run after linux-names.
client-neighbours:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@test -d "$(UT2004_LINUX)/lnx3236" || { echo "no Linux patches under $(UT2004_LINUX) -- pass UT2004_LINUX=<folder of lnx<build>/UT2004-Patch>"; exit 2; }
	@$(PYTHON) tools/client-neighbours.py --xbe "$(GAME_DIR)/default.xbe" --client "$(UT2004_LINUX)/lnx3236/UT2004-Patch/System/ut2004-bin" \
		--write-doc $(if $(APPLY),--apply)

# The copies of the TArray methods, named by what they do in an emulator. Element types come from linux-names.
array-names:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@$(EMU_PYTHON) -c "import unicorn" || { echo "unicorn is missing -- pip install unicorn, or pass EMU_PYTHON=<python that has it>"; exit 2; }
	@$(EMU_PYTHON) tools/array-names.py --xbe "$(GAME_DIR)/default.xbe" --write-doc $(if $(APPLY),--apply)

# The other methods of the templates, and the functions of the elements. Run after linux-names and array-names.
template-names:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/template-names.py --xbe "$(GAME_DIR)/default.xbe" --write-doc $(if $(APPLY),--apply)

# The methods of plain C++ classes, named by the slot of the class table in the Mac client of UT2004 3236.
plain-class-names:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@test -d "$(UT2004_LINUX)/mac3236" || { echo "no Mac patch under $(UT2004_LINUX) -- pass UT2004_LINUX=<folder of mac3236/ut2004patch>"; exit 2; }
	@$(PYTHON) tools/plain-class-names.py --xbe "$(GAME_DIR)/default.xbe" \
		--mac "$(UT2004_LINUX)/mac3236/ut2004patch/new/System/ut2004-bin" --write-doc $(if $(APPLY),--apply)

# The last unnamed functions of the game modules, read by hand, with facts a run checks against the image.
game-names:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/game-names.py --xbe "$(GAME_DIR)/default.xbe" --write-doc $(if $(APPLY),--apply)

# Overrides of a named method, named by the slot of the class table (docs/LINEAGE_NAMES.md).
slot-override-names:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/slot-override-names.py --xbe "$(GAME_DIR)/default.xbe" --write-doc $(if $(APPLY),--apply)

# The functions that call a script event, named by the event.
event-stub-names:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@test -d "$(UT2004_PATCHES)/w3236" || { echo "no patches under $(UT2004_PATCHES) -- pass UT2004_PATCHES=<folder of w<build>/UT2004-Patch>"; exit 2; }
	@$(PYTHON) tools/event-stub-names.py --xbe "$(GAME_DIR)/default.xbe" --system "$(GAME_DIR)/System" \
		--build 3236="$(UT2004_PATCHES)/w3236/UT2004-Patch/System" --write-doc $(if $(APPLY),--apply)

# The renderer's own functions, read by hand, with facts a run checks against the image.
renderer-names:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@test -d "$(UT2004_PATCHES)/w3236" || { echo "no patches under $(UT2004_PATCHES) -- pass UT2004_PATCHES=<folder of w<build>/UT2004-Patch>"; exit 2; }
	@$(PYTHON) tools/renderer-names.py --xbe "$(GAME_DIR)/default.xbe" \
		--build 3236="$(UT2004_PATCHES)/w3236/UT2004-Patch/System" --write-doc $(if $(APPLY),--apply)

# The offset of every class property. The sizes the image registers are the control.
class-layout:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/class-layout.py --system "$(GAME_DIR)/System" -o inventory --write-doc docs/CLASS_LAYOUT.md

# The object fields each paired function uses, here and in 3236. Run after stock-native-diff, whose pairs it reads.
stock-field-diff:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@test -d "$(UT2004_PATCHES)/w3236" || { echo "no patches under $(UT2004_PATCHES) -- pass UT2004_PATCHES=<folder of w<build>/UT2004-Patch>"; exit 2; }
	@$(PYTHON) tools/stock-field-diff.py --xbe "$(GAME_DIR)/default.xbe" --system "$(GAME_DIR)/System" \
		$(foreach v,3204 3236 3270 3369,--build $(v)="$(UT2004_PATCHES)/w$(v)/UT2004-Patch/System") \
		-o inventory --write-doc docs/systems/FORK_NATIVE.md

# The native vehicle classes against UT2004's Onslaught.dll.
vehicle-origin:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@test -d "$(UT2004_PATCHES)/w3236" || { echo "no patches under $(UT2004_PATCHES) -- pass UT2004_PATCHES=<folder of w<build>/UT2004-Patch>"; exit 2; }
	@$(PYTHON) tools/vehicle-origin.py --xbe "$(GAME_DIR)/default.xbe" --system "$(GAME_DIR)/System" \
		--build "$(UT2004_PATCHES)/w3236/UT2004-Patch/System" -o inventory --write-doc docs/systems/VEHICLES.md $(if $(APPLY),--apply)

# The vehicles' UpdateVehicle bodies in an emulator, against the formulas. EMU_PYTHON: an interpreter with the unicorn package.
EMU_PYTHON ?= $(PYTHON)
vehicle-forces:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@test -d "$(UT2004_PATCHES)/w3236" || { echo "no patches under $(UT2004_PATCHES) -- pass UT2004_PATCHES=<folder of w<build>/UT2004-Patch>"; exit 2; }
	@$(EMU_PYTHON) -c "import unicorn" || { echo "unicorn is missing -- pip install unicorn, or pass EMU_PYTHON=<python that has it>"; exit 2; }
	@$(EMU_PYTHON) tools/vehicle-forces.py --xbe "$(GAME_DIR)/default.xbe" --system "$(GAME_DIR)/System" \
		--build "$(UT2004_PATCHES)/w3236/UT2004-Patch/System" -o inventory --write-doc docs/systems/VEHICLES.md

# Both bodies over symbols. Run after stock-native-diff and stock-field-diff; after APPLY=1 run all three again.
stock-logic-match:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@test -d "$(UT2004_PATCHES)/w3236" || { echo "no patches under $(UT2004_PATCHES) -- pass UT2004_PATCHES=<folder of w<build>/UT2004-Patch>"; exit 2; }
	@$(PYTHON) tools/stock-logic-match.py --xbe "$(GAME_DIR)/default.xbe" --system "$(GAME_DIR)/System" \
		--build "$(UT2004_PATCHES)/w3236/UT2004-Patch/System" -o inventory --write-doc docs/systems/FORK_NATIVE.md $(if $(APPLY),--apply)

save-marking:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/save-marking.py --xbe "$(GAME_DIR)/default.xbe" --system "$(GAME_DIR)/System" -o inventory --write-doc docs/systems/CHECKPOINTS.md

ue2rt-probe:
	@$(PYTHON) tools/ue2rt-probe.py --runtime "$(UE2RT)" --work "$(or $(WORK),work)/ue2rt" $(if $(SG1_DUMP),--dump "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15")

# One class's exports (names, kinds, sizes) straight from a package (docs/PACKAGE_SCRIPT_TEXT.md).
pkg-exports:
	@$(PYTHON) tools/pkg-exports.py "$(PKG)" --class "$(CLASS)"

# Every class's shipped source into $WORK (docs/PACKAGE_SCRIPT_TEXT.md). Game-derived: never commit it.
extract-script:
	@$(PYTHON) tools/pkg-script-text.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" \
		--tree --write "$(or $(WORK),work)/source-tree" -o inventory

# Per-map actor-class counts from the export table (docs/MAP_EXPORTS.md). Needs the dump.
map-actors:
	@$(PYTHON) tools/map-actors.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/Maps" -o inventory

map-census-compare:
	@$(PYTHON) tools/map-census-compare.py --sweep -o inventory
	@$(PYTHON) tools/map-census-compare.py --write-doc docs/MAP_EXPORTS.md

# Sound effects inside the .uax packages (PLAN 5.3). Needs the dump.
sfx-index:
	@$(PYTHON) tools/sfx-index.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/Sounds" -o inventory

# One export's property block, or a class sweep (docs/ACTOR_PROPERTIES.md).
prop-stream:
	@$(PYTHON) tools/prop-stream.py "$(MAP)" $(if $(CLASS),--class "$(CLASS)" --scan,--export $(EXPORT))

# Every map's actors as T3D, into $WORK (docs/T3D.md). Game content: never committed.
t3d:
	@$(PYTHON) tools/map-to-t3d.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/Maps" \
		--out "$(or $(WORK),work)/extracted/maps" --stats inventory/t3d_coverage.csv \
		--values inventory/t3d_values.csv --structs inventory/t3d_structs.csv \
		--arrays inventory/t3d_arrays.csv
	@echo "wrote inventory/t3d_arrays.csv (element type, arrays, records, widths)"

# docs/T3D.md's array/struct census block, rendered from the two artifacts `make t3d` writes.
t3d-values-doc:
	@$(PYTHON) tools/map-to-t3d.py --write-doc

# One class's default properties (docs/CLASS_DEFAULTS.md).
class-defaults:
	@$(PYTHON) tools/class-defaults.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" --class "$(CLASS)"

# Every class's defaults, rendered back to UnrealScript (docs/CLASS_DEFAULTS.md). Needs the dump, so this is a
# nightly/local check rather than a `make ci` one; `make defaults-tree` is what the compile loop consumes.
# Both artifacts: the per-package rollup and the per-class chooser (`class_defaults_emit_classes.csv`,
# 2,319 rows -- status, start, the start's origin in the guard's candidate set, and where the pre-guard
# chooser put its start). `--unguarded` is the comparison, not the build.
defaults-emit:
	@$(PYTHON) tools/defaults-emit.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" --sweep -o inventory
	@echo "wrote inventory/class_defaults_emit.csv and inventory/class_defaults_emit_classes.csv"

# Every class a shipped defaults block names in a class'X' value (PLAN 3.4, docs/CUT_CONTENT.md): the content
# channel a map cannot spell. Reads the blocks with defaults-emit's own locator and decoder (imported, not
# re-implemented), so it needs the dump; --check reconciles the committed graph without one.
defaults-refs:
	@$(PYTHON) tools/defaults-refs.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" -o inventory

# The rebuild pipeline, one stage at a time (docs/REBUILD.md, PLAN 6.1). Needs the dump; the compiler stages
# report SKIP with their reason rather than pretending.
rebuild:
	@tools/build.sh

# The two build targets (PLAN 6.4, docs/REBUILD.md). `hybrid` places the packages it carries and proves them with a
# manifest; `full` runs every stage and reports the blocked ones with a reason. Both need the dump.
rebuild-hybrid:
	@tools/build.sh --target hybrid

rebuild-full:
	@tools/build.sh --target full

# The locator's own census, and the per-class rows behind it (docs/CLASS_DEFAULTS.md). Both artifacts existed
# without a generator; these targets are what `make inventory-index` now resolves them to.
# Why each class the renderer does not emit has no block: one row per withheld class with the parse it reads
# (docs/CLASS_DEFAULTS.md). The page's block is rendered from it by `--explain-doc` and checked by `make ci`.
defaults-withheld:
	@$(PYTHON) tools/defaults-emit.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" --explain -o inventory
	@$(PYTHON) tools/defaults-emit.py --explain-doc
	@echo "wrote inventory/class_defaults_withheld.csv and docs/CLASS_DEFAULTS.md"

defaults-coverage:
	@$(PYTHON) tools/class-defaults.py --coverage "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" -o inventory
	@echo "wrote inventory/class_defaults_coverage.csv"

defaults-per-class:
	@$(PYTHON) tools/class-defaults.py --packages "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" -o inventory
	@echo "wrote inventory/class_defaults_per_class.csv"

# Where a class export stops being a record, and what the payload after it is (docs/CLASS_DEFAULTS.md). Two anchors
# from the export table place the record's prefix on all 2,319 classes; the block the locator found is the record's
# end, so the 109 "no block" rows split into 50 records with no stream and 59 payloads still unexplained. The two
# trailing-byte columns are a control, not an instrument: every class payload ends in 00, so a tail byte locates no end.
class-records:
	@$(PYTHON) tools/class-record.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" --sweep -o inventory
	@$(PYTHON) tools/class-record.py --report -o inventory
	@echo "wrote inventory/class_records.csv"

# Native declarations in the shipped script against inventory/natives.csv (docs/NATIVE_CLASSES.md, PLAN 3.9).
# Writes three artifacts: the class-by-class reconciliation, the per-record token basis and the residual verdicts.
native-reconcile:
	@$(PYTHON) tools/native-reconcile.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" -o inventory
	@echo "wrote inventory/native_reconcile.csv, inventory/native_tokens.csv and inventory/native_residual.csv"

# Mark every native body in the extracted script tree and write the cross-link table (PLAN 3.9,
# docs/NATIVE_CLASSES.md). The tree is game-derived and goes to $(WORK); what is committed is the table,
# whose `marker` column is the exact line written above each declaration.
native-bodies:
	@$(PYTHON) tools/native-mark.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" -o inventory \
		--tree "$(WORK)/UnrealScript-marked"
	@echo "wrote inventory/native_bodies.csv and $(WORK)/UnrealScript-marked"

# Which record each `operator` declaration composes, and whether the registration table has it
# (docs/NATIVE_CLASSES.md, PLAN 3.9). Reads the shipped text, so it needs the dump.
native-operators:
	@$(PYTHON) tools/native-operators.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" -o inventory
	@echo "wrote inventory/native_operators.csv"

# Which of the registration table's body addresses are function starts, and what the call-graph census is
# short by (docs/NATIVE_CLASSES.md, PLAN 3.9). The image half needs default.xbe; the disassembler verdicts come
# from tools/ghidra/ghidra_scripts/NativeCensus.java and are carried over from the committed table when absent.
native-census:
	@$(PYTHON) tools/native-census.py --dump "$(SG1_DUMP)" --verdicts "$(WORK)/native-census/verdicts.csv" -o inventory
	@echo "wrote inventory/native_census.csv"

# Which classes override Serialize, and where the code is (docs/NATIVE_VM.md, PLAN 3.7). Needs the image.
class-overrides:
	@$(PYTHON) tools/class-overrides.py --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory

serialize-slots:
	@$(PYTHON) tools/class-serialize-slots.py --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory
	@echo "wrote inventory/class_serialize_slots.csv"

# The script walker's opcode map and per-group operand rules (docs/BYTECODE.md, PLAN 3.7). Needs the image.
opcode-table:
	@$(PYTHON) tools/opcode-table.py --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory
	@echo "wrote inventory/opcode_table.csv"

# The LIPSinc support module in the image, one row per function with the log string that names it.
# PLAN 3.5: the reconstruction against the shipped source, per class. Both trees are game-derived and live under $WORK.
SOURCE_TREE ?= $(WORK)/source-tree
DECOMPILED_TREE ?= $(WORK)/UnrealScript
decompiler-gaps:
	@test -d "$(SOURCE_TREE)" || { echo "decompiler-gaps: no source tree (make extract-script SOURCE_TREE=...)" >&2; exit 2; }
	@$(PYTHON) tools/decompiler-gaps.py "$(SOURCE_TREE)" "$(DECOMPILED_TREE)" -o inventory

decompiler-operators:
	@test -d "$(SOURCE_TREE)" || { echo "decompiler-operators: no source tree (make extract-script SOURCE_TREE=...)" >&2; exit 2; }
	@$(PYTHON) tools/decompiler-operators.py "$(SOURCE_TREE)" "$(DECOMPILED_TREE)" -o inventory

decompiler-notfix:
	@test -d "$(DECOMPILED_TREE)" || { echo "decompiler-notfix: no reconstruction (make decompile DECOMPILED_TREE=...)" >&2; exit 2; }
	@$(PYTHON) tools/decompiler-notfix.py "$(DECOMPILED_TREE)" "$(WORK)/UnrealScript-fixed" -o inventory

decompiler-operator-regions:
	@test -d "$(DECOMPILED_TREE)" || { echo "decompiler-operator-regions: no reconstruction (make decompile DECOMPILED_TREE=...)" >&2; exit 2; }
	@$(PYTHON) tools/decompiler-operator-regions.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" "$(DECOMPILED_TREE)" -o inventory

script-calls:
	@$(PYTHON) tools/uscript-dis.py --calls "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" -o inventory

class-refs:
	@$(PYTHON) tools/uscript-dis.py --class-refs "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" -o inventory

opcode-usage:
	@$(PYTHON) tools/uscript-dis.py --usage "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" -o inventory

# PLAN 3.8's L2 reach: every opcode swap the table permits, what each one does to the walk, and the opcodes this
# build leaves without a partner (docs/MATCHING.md). Needs the packages; the page's block then re-renders from the
# artifact alone (`--pairs-doc --check-doc`).
opcode-pairs:
	@$(PYTHON) tools/uscript-dis.py --opcode-pairs "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" -o inventory
	@$(PYTHON) tools/uscript-dis.py --pairs-doc --write-doc docs/MATCHING.md
	@echo "wrote inventory/opcode_pairs.csv, docs/MATCHING.md"

# The direct opcode band, slot by slot (docs/BYTECODE.md): the runtime GNatives value, the `.data` record and the
# `native(<index>)` declaration for each of the 144 slots, plus the tokens each one carries. A join over committed
# artifacts, so it needs no dump and `make ci` can re-render the page from the CSV alone.
opcode-band:
	@$(PYTHON) tools/opcode-band.py -o inventory
	@$(PYTHON) tools/opcode-band.py --write-doc docs/BYTECODE.md
	@echo "wrote inventory/opcode_band.csv, inventory/opcode_band_high.csv, docs/BYTECODE.md"

# The native-call census and the opcode census count the same tokens through two passes of one walker, so they must
# agree opcode by opcode; a census written from an older table cannot agree with a usage file from a newer one.
native-opcodes-check:
	@$(PYTHON) tools/native-opcodes-census.py

switch-operands:
	@$(PYTHON) tools/uscript-dis.py --switches "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" -o inventory
	@echo "wrote inventory/switch_operands.csv"

# The two switch censuses joined arm by arm (U20): the forward scan's arm count against the `Case` chain's list size,
# keyed by the export's path in both artifacts. Both inputs are committed CSVs, so this target and its gate need no
# dump -- `--check` re-derives the join and fails on a window either walk disagrees on.
switch-join:
	@$(PYTHON) tools/switch-join.py -o inventory/switch_join.csv --write-doc docs/BYTECODE.md
	@echo "wrote inventory/switch_join.csv"

# Where a `Case`'s arm body ends (PLAN 3.7): the next case of its own list, how the arm leaves (break,
# continue, return, or into the next case's test code) and the switch's own end, measured from where the
# breaks land. One read of the 18 packages; the gate is dump-free.
switch-arms:
	@$(PYTHON) tools/switch-arms.py --system "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" -o inventory/switch_arms.csv --write-doc docs/BYTECODE.md
	@echo "wrote inventory/switch_arms.csv"

# The source's `switch` against the bytes' (PLAN 3.7): `switch`/`case`/`default`/`break` counts, one arm per
# `case` label matched by its own value (or, where the source spells a symbolic constant, by position), and the
# arm's exit read from the source's own last statement. Needs the arms census above; the gate is dump-free.
text-switches:
	@$(PYTHON) tools/text-switches.py --system "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" -o inventory/text_switches.csv --write-doc docs/BYTECODE.md
	@echo "wrote inventory/text_switches.csv"

lipsinc-runtime:
	@$(PYTHON) tools/image-strings.py --topic lipsinc --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory
	@echo "wrote inventory/lipsinc_runtime.csv"

# Which body reads which LIPSinc file (obsolete .LBP, .LTF, the .map writer, the two .lad globs) and whether anything
# in the image can enter it -- a text reader nothing calls is the authoring side, not a second load path.
lipsinc-formats:
	@$(PYTHON) tools/image-strings.py --topic lipsinc-formats --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory
	@echo "wrote inventory/lipsinc_formats.csv"

# The LIPSinc lip-sync directory: the text phoneme maps and the .lad containers (docs/formats/lipsinc-lad.md).
lipsinc-index:
	@$(PYTHON) tools/lipsinc-index.py --dir "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System/LIPSincData" -o inventory
	@echo "wrote inventory/lipsinc_files.csv, inventory/lipsinc_phonemes.csv, inventory/lipsinc_lad.csv"

# The .lad body's frames: 20 frames of one 32-byte record per channel under a 5-byte header (docs/formats/lipsinc-lad.md).
lipsinc-frames:
	@$(PYTHON) tools/lad-frames.py --dir "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System/LIPSincData" -o inventory
	@echo "wrote inventory/lipsinc_frames.csv"

# The whole `.lad` replayed in the order the loader (`FUN_000bce40`) serialises it: header, channel table,
# pose block, clips, tracks, tail. Every byte has to be consumed (docs/formats/lipsinc-lad.md, U4).
lipsinc-parse:
	@$(PYTHON) tools/lad-parse.py --dir "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System/LIPSincData" -o inventory
	@echo "wrote inventory/lipsinc_parse.csv"

# The .lad body past the pose frames: a clip section, then a track table of <Map>.<Animation> records
# (docs/formats/lipsinc-lad.md).
lipsinc-tracks:
	@$(PYTHON) tools/lad-tracks.py --dir "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System/LIPSincData" -o inventory
	@echo "wrote inventory/lipsinc_tracks.csv"

# Each track's key block: 26 groups of (time, value) keys (docs/formats/lipsinc-lad.md, U4).
lipsinc-keys:
	@$(PYTHON) tools/lad-keys.py --dir "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System/LIPSincData" -o inventory
	@echo "wrote inventory/lipsinc_keys.csv"

# The 26 groups measured against each other: 19 weight slots, 7 signed ones, and the pairs that repeat
# (docs/formats/lipsinc-lad.md, U4).
# Which memory the two sampler bodies touch, and which of it they write (docs/formats/lipsinc-lad.md, U4):
# the curve evaluator reads keys and spills nothing but its own frame, and the sampler writes one f64 per
# channel into a caller-owned array. Needs the dump and the committed symbol map.
lipsinc-sampler-ops:
	@$(PYTHON) tools/lipsinc-sampler-ops.py "$(GAME_DIR)/default.xbe" -o inventory
	@$(PYTHON) tools/lipsinc-sampler-ops.py --write-doc docs/formats/lipsinc-lad.md

# The key directory inside every .lad: a clip name and its group-prefixed twin, joined against
# the shipped speech files and sound packages (docs/formats/lipsinc-lad.md, U4). Needs the dump.
lipsinc-pack-keys:
	@$(PYTHON) tools/lipsinc-pack-keys.py --dump "$(GAME_DIR)" -o inventory
	@$(PYTHON) tools/lipsinc-pack-keys.py --write-doc docs/formats/lipsinc-lad.md

# Which path each `.lad` find is expanded against: both initialisers name the `Controllers` directory,
# and no literal in the image names one at the `LIPSincData` root (docs/formats/lipsinc-lad.md, U4).
lipsinc-globs:
	@$(PYTHON) tools/lipsinc-globs.py --xbe "$(GAME_DIR)/default.xbe" -o inventory
	@$(PYTHON) tools/lipsinc-globs.py --write-doc docs/formats/lipsinc-lad.md

# The 756 `Function` payloads with no script epilogue, classified by the flag word their own tail ends
# with rather than by a name list (docs/BYTECODE.md, *The payload's tail*).
function-no-script:
	@$(PYTHON) tools/function-no-script.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" --sweep -o inventory
	@$(PYTHON) tools/function-no-script.py --write-doc docs/BYTECODE.md

# Whether a map carries compiled script at all -- and, since none does, the placed actors that carry a level's
# logic instead (docs/MAP_SCRIPTS.md).
map-script:
	@$(PYTHON) tools/map-script.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/Maps" --sweep -o inventory
	@$(PYTHON) tools/map-script.py --write-doc docs/MAP_SCRIPTS.md

# Which sequence runs which action: every Actions array decoded and resolved against its own map's export table
# (docs/MAP_ACTION_WIRING.md).
action-wiring:
	@$(PYTHON) tools/action-wiring.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/Maps" --sweep -o inventory
	@$(PYTHON) tools/action-wiring.py --write-doc docs/MAP_ACTION_WIRING.md

# The outer edge of the same graph: the event names a map's actors fire joined to the names its sequences wait on
# (docs/MAP_EVENT_WIRING.md).
event-wiring:
	@$(PYTHON) tools/event-wiring.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/Maps" --sweep -o inventory
	@$(PYTHON) tools/event-wiring.py --write-doc docs/MAP_EVENT_WIRING.md

map-name-values:
	@$(PYTHON) tools/map-name-values.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/Maps" --sweep -o inventory
	@$(PYTHON) tools/map-name-values.py --write-doc docs/MAP_NAME_VALUES.md

map-class-carriers:
	@$(PYTHON) tools/map-class-carriers.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/Maps" --sweep -o inventory
	@$(PYTHON) tools/map-class-carriers.py --write-doc docs/MAP_EXPORTS.md

# The second hop: an event name resolves through Tag to an actor, and that actor's Actions array is what runs
# (docs/MAP_EVENT_TARGETS.md).
action-order:
	@$(PYTHON) tools/action-order.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15" --sweep -o inventory
	@$(PYTHON) tools/action-order.py --write-doc docs/MAP_ACTION_ORDER.md

action-paths:
	@$(PYTHON) tools/action-paths.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15" --sweep -o inventory
	@$(PYTHON) tools/action-paths.py --write-doc docs/MAP_ACTION_PATHS.md
action-reach:
	@$(PYTHON) tools/action-reach.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15" --sweep -o inventory
	@$(PYTHON) tools/action-reach.py --write-doc docs/MAP_ACTION_REACH.md
action-defects:
	@$(PYTHON) tools/action-defects.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15" --sweep -o inventory
	@$(PYTHON) tools/action-defects.py --write-doc docs/MAP_ACTION_DEFECTS.md

action-parameters:
	@$(PYTHON) tools/action-parameters.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15" --sweep -o inventory
	@$(PYTHON) tools/action-parameters.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15" --relocate -o inventory
	@$(PYTHON) tools/action-parameters.py --write-doc docs/MAP_ACTION_PARAMETERS.md

action-relocation:
	@$(PYTHON) tools/action-parameters.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15" --relocate -o inventory

# A placement can state a property no class the shipped package declares: the name's origin is the package's
# own name table, and the engine's tagged reader skips an unknown tag by its size (docs/NATIVE_PROPERTIES.md).
tag-origin:
	@$(PYTHON) tools/tag-origin.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15" --sweep -o inventory
	@$(PYTHON) tools/tag-origin.py --write-doc docs/MAP_ACTION_PARAMETERS.md

tag-encodings:
	@$(PYTHON) tools/tag-encode.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15" --sweep -o inventory
	@$(PYTHON) tools/tag-encode.py --write-doc docs/NATIVE_PROPERTIES.md

tag-encodings-doc:
	@$(PYTHON) tools/tag-encode.py --check-doc docs/NATIVE_PROPERTIES.md

# The value half: each property class's `SerializeItem` dispatches its own reader, so every shipped
# value is decoded by that rule and has to consume exactly the `Size` its tag declares.
value-layouts:
	@$(PYTHON) tools/value-layouts.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15" --sweep -o inventory
	@$(PYTHON) tools/value-layouts.py --write-doc docs/NATIVE_PROPERTIES.md

value-layouts-doc:
	@$(PYTHON) tools/value-layouts.py --check-doc docs/NATIVE_PROPERTIES.md

# The UI's flow is a string graph: a config root, literal OpenMenu targets, and the compiled `ButtonMenus`
# defaults (docs/systems/UI.md).  The defaults half needs the tree `defaults-emit --emit` renders first.
ui-menu-flow:
	@$(PYTHON) tools/defaults-emit.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" --emit $(HOME)/sg1/work/ui-def
	@$(PYTHON) tools/ui-menu-flow.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15" --defaults $(HOME)/sg1/work/ui-def --sweep -o inventory
	@$(PYTHON) tools/ui-menu-flow.py --write-doc docs/systems/UI.md

# A list's row is a native rectangle and a script body: the columns come from a cell table, the screen or the
# row, and the cell table needs the same defaults tree the flow's page-level half does.
ui-list-rows:
	@$(PYTHON) tools/ui-list-rows.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15" --defaults $(HOME)/sg1/work/ui-def --sweep -o inventory
	@$(PYTHON) tools/ui-list-rows.py --write-doc docs/systems/UI.md

ui-list-native:
	@$(PYTHON) tools/ui-list-native.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15" -o inventory
	@$(PYTHON) tools/ui-list-native.py --write-doc docs/systems/UI.md

# What a `Win*` value is relative to: the eight conversions in GUIComponent's class table, and every emitted
# block's four values banded against them.  The values half needs the same defaults tree the flow's half does.
ui-layout-native:
	@$(PYTHON) tools/ui-layout-native.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15" --defaults $(HOME)/sg1/work/ui-def -o inventory
	@$(PYTHON) tools/ui-layout-native.py --write-doc docs/systems/UI.md

defaults-locator-guard:
	@$(PYTHON) tools/defaults-locator-guard.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" -o inventory
	@$(PYTHON) tools/defaults-locator-guard.py --report

class-text-comments:
	@$(PYTHON) tools/class-text-comments.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" --sweep -o inventory
	@$(PYTHON) tools/class-text-comments.py --write-doc docs/PACKAGE_SCRIPT_TEXT.md

class-text-bodies:
	@$(PYTHON) tools/class-text-bodies.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" --sweep -o inventory
	@$(PYTHON) tools/class-text-bodies.py --write-doc docs/PACKAGE_SCRIPT_TEXT.md

native-count-closure:
	@$(PYTHON) tools/native-count-closure.py -o inventory
	@$(PYTHON) tools/native-count-closure.py --write-doc docs/PACKAGE_SCRIPT_TEXT.md

native-record-check:
	@$(PYTHON) tools/native-record-check.py --packages "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" -o inventory


native-fill:
	@$(PYTHON) tools/native-fill-tables.py --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory
	@echo "wrote inventory/native_fill_tables.csv"

cast-dispatch:
	@$(PYTHON) tools/cast-dispatch.py --xbe "$(GAME_DIR)/default.xbe" --system "$(SYSTEM_DIR)" -o inventory
	@echo "wrote inventory/cast_operands.csv"

event-targets:
	@$(PYTHON) tools/event-targets.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/Maps" --sweep -o inventory
	@$(PYTHON) tools/event-targets.py --write-doc docs/MAP_EVENT_TARGETS.md

lipsinc-groups:
	@$(PYTHON) tools/lad-groups.py --dir "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System/LIPSincData" -o inventory
	@echo "wrote inventory/lipsinc_groups.csv"

# What the sampler answers at a time a curve does not cover: the hold at both ends, the smoothstep
# between keys and the 2^-51 snap (docs/formats/lipsinc-runtime.md, U4).
lipsinc-sampler:
	@$(PYTHON) tools/lad-sampler.py --dir "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System/LIPSincData" -o inventory
	@echo "wrote inventory/lipsinc_sampler.csv"

# Which slots the consumer applies: a record is sampled at tick 0 and the pose builder runs only on a
# non-zero value, so the count is the corpus's gate (docs/formats/lipsinc-runtime.md, U4).
lipsinc-weights:
	@$(PYTHON) tools/lad-weights.py --dir "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System/LIPSincData" -o inventory
	@echo "wrote inventory/lipsinc_weights.csv"

# The channel table as an ordered bone list, and the pose record's eighth word as an angle
# (docs/formats/lipsinc-lad.md, U4).
lipsinc-bones:
	@$(PYTHON) tools/lad-bones.py --dir "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System/LIPSincData" -o inventory
	@echo "wrote inventory/lipsinc_bones.csv"

# Which packages name each `.lad` channel as a bone (docs/formats/lipsinc-runtime.md).
lipsinc-bone-owners:
	@$(PYTHON) tools/lad-bone-owners.py --dump "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15" -o inventory
	@echo "wrote inventory/lipsinc_bone_owners.csv"

# Every script the bytecode walker still refuses, with the offset, the opcode and the case (docs/BYTECODE.md).
opcode-refusals:
	@$(PYTHON) tools/uscript-refusals.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" -o inventory
	@echo "wrote inventory/opcode_refusals.csv"

# PLAN 3.8's scoreboard: per package, the denominator a rebuild is scored against and the negatives with names
# (docs/MATCHING.md). Needs the packages; the page's block is then rendered from the artifact alone.
# The 16 bytes `UStruct::Serialize` writes between `FriendlyName` and the script, over every Function export
# (docs/BYTECODE.md, "The run between FriendlyName and the script"). Needs the packages; `--check` does not.
header-run:
	@$(PYTHON) tools/header-run.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" -o inventory
	@$(PYTHON) tools/header-run.py --profile -o inventory
	@$(PYTHON) tools/header-run.py --residue -o inventory
	@$(PYTHON) tools/header-run.py --write-doc docs/BYTECODE.md
	@echo "wrote inventory/header_run.csv, inventory/header_run_profile.csv, inventory/header_run_residue.csv, docs/BYTECODE.md"

matching-baseline:
	@$(PYTHON) tools/uscript-dis.py --baseline "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" -o inventory
	@$(PYTHON) tools/uscript-dis.py --write-doc docs/MATCHING.md
	@echo "wrote inventory/matching_baseline.csv, docs/MATCHING.md"

# Which single table row would recover the most refusals? One variable at a time, on the opcode the walk stopped
# on (docs/BYTECODE.md). Prints only; needs the packages.
refusal-candidates:
	@$(PYTHON) tools/uscript-refusals.py --candidates "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System"

# Every function's FunctionFlags, read from its export payload (docs/systems/NETWORK.md). Needs the packages.
function-flags:
	@$(PYTHON) tools/function-flags.py --packages "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" -o inventory
	@echo "wrote inventory/function_flags.csv"

# The same table's consistency, and the disassembler that consumes it. Committed files only.
# The `Function` payload's tail: `NativeToken` and `FunctionFlags` against the script's own declarations, over
# every package (docs/BYTECODE.md, docs/UNKNOWNS.md U13). Needs the dump, so it is not a `make ci` gate.
payload-tail:
	@$(PYTHON) tools/uscript-dis.py --payloads "$(SYSTEM_DIR)"

opcode-table-check:
	@$(PYTHON) tools/opcode-table.py --check
	@$(PYTHON) tools/uscript-dis.py --selftest

# Every class against the content that instantiates it (docs/CUT_CONTENT.md, PLAN 5.6). Committed CSVs only.
class-reach:
	@$(PYTHON) tools/class-reach.py -o inventory
	@echo "wrote inventory/class_reach.csv"

# Two of the eleven stores the class-reach census reads (docs/CUT_CONTENT.md): the image's own C++ class names,
# and a map's import table where no export of that map instantiates the class. Each needs the dump; the census
# itself stays dump-free and reads the two committed artifacts.
class-native-roster:
	@$(PYTHON) tools/class-native-roster.py --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory
	@echo "wrote inventory/class_native_roster.csv"

map-class-refs:
	@$(PYTHON) tools/map-class-refs.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/Maps" -o inventory
	@echo "wrote inventory/map_class_refs.csv"

# The same pass, written into the extracted source tree so 3.6 has one tree with text and defaults.
defaults-tree:
	@$(PYTHON) tools/defaults-emit.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" \
		--emit "$(WORK)/defaults" --merge "$(WORK)/source-tree"

# --- artifact stages that had no target -------------------------------------------------------------------------
# docs/ARTIFACTS.md audits this: an artifact no command regenerates cannot be checked, so it drifts silently.

# Dump-free: reads four committed inventory CSVs and writes a fifth, so `make ci` insists it reproduces.
campaign-matrix:
	@$(PYTHON) tools/campaign-matrix.py -o inventory
	@echo "wrote inventory/campaign_matrix.csv"

# Dump-side: the placed-class census needs the map actor tables and the decompiled scripts.
content-census:
	@SG1_DUMP="$(SG1_DUMP)" $(PYTHON) tools/content-census.py --src "$(WORK)/UnrealScript" -o inventory
	@echo "wrote inventory/content_census.csv"

dialogue-index:
	@$(PYTHON) tools/dialogue-index.py "$(SG1_DUMP)" -o inventory
	@echo "wrote inventory/dialogue_by_mission.csv"

# The property census reads ExportAt output, which only a Ghidra run produces.
property-types:
	@$(PYTHON) tools/property-map.py --exports "$(WORK)/native" -o inventory
	@echo "wrote inventory/property_types.csv"

# Calibrated against the privately held reference decompile: without it, stop rather than publish a guess.
token-map:
	@if [ -z "$(ORACLE_DIR)" ]; then echo "token-map: set ORACLE_DIR to the reference decompile" >&2; exit 2; fi
	@$(PYTHON) tools/token-calibrate.py --oracle "$(ORACLE_DIR)" --src "$(WORK)/UnrealScript" -o inventory
	@echo "wrote inventory/token_map.csv"

game-modules:
	@$(PYTHON) tools/game-modules.py --index "$(WORK)/native/functions.csv" -o inventory/xbe_game_modules.csv
	@echo "wrote inventory/xbe_game_modules.csv"

package-check:
	@$(PYTHON) tools/package-check.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" -o inventory
	@echo "wrote inventory/package_check.csv"

# The .NET-side artifact: same dump, different reader.
maps-parse: $(TOOL)
	@$(DOTNET) $(TOOL) maps --dump "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15" -o inventory
	@echo "wrote inventory/map_parse.csv"

# The expected hashes of every committed artifact (PLAN 8.1). Run after regenerating anything; `make ci` verifies
# the manifest against the files, which is what catches an artifact edited by hand instead of regenerated.
# PLAN 3.6 L1: the emit cascade in one command. No make target used to regenerate the emitter's artifacts, so
# `docs/ARTIFACTS.md` listed them as "no target runs it" and every bundle re-ran the steps by hand -- which is how a
# stale `uscript_emit.csv` shipped beside a fresh `emit_differ.csv` twice. Order matters: the emitter's run, then the
# differ census and its page block, then the per-class join and its page block, then the status table (it reads
# `l1_ready.csv`), then the artifact index and its hashes.
l1-ready:
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15)"; exit 2; }
	@mkdir -p "$(WORK)/residue-l1"
	@$(PYTHON) tools/uscript-emit.py --tree "$(WORK)/scripts-all" --dump "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" -o inventory --residue-out "$(WORK)/residue-l1"
	@$(PYTHON) tools/emit-differ.py --residue "$(WORK)/residue-l1/residue.csv" -o inventory
	@$(PYTHON) tools/emit-differ.py --write-doc docs/COMPILER_FRONTEND.md
	@$(PYTHON) tools/l1-ready.py --emit inventory/uscript_emit.csv --residue "$(WORK)/residue-l1/residue.csv" -o inventory
	@$(PYTHON) tools/l1-ready.py --write-doc docs/L1_READINESS.md
	@$(PYTHON) tools/status.py
	@$(PYTHON) tools/inventory-index.py
	@$(PYTHON) tools/artifact-hashes.py
	@$(PYTHON) tools/inventory-index.py
	@echo "wrote inventory/uscript_emit.csv, state_code_emit.csv, emit_differ.csv, l1_ready.csv and both page blocks"

# --- the front end's stage-2 censuses ---------------------------------------------------------------
# PLAN 3.6 / docs/UNKNOWNS.md U45: these artifacts had a writer and no target, so `docs/ARTIFACTS.md` called them
# "no target runs it" and nothing in `make ci` compared them with what the tool would write today. Each target
# states the tree it assumes and the de-duplication rule that goes with it. The extracted corpus holds every class
# **twice** (a flat `<Class>.uc` and a `<Package>/<Class>.uc`, 4,637 files for 2,319 classes), and every stage that
# walks files counted a class twice: signatures read 20,292 declarations for 10,147, call bodies 19,142 for 9,572.
# So `uscript-tree` builds the one-copy tree from the packages themselves (2 s, one `<Package>/<Class>.uc` per
# class) and the three stages walk that; the `file` column is then `<Package>/<Class>.uc` by construction.
uscript-tree:
	@$(PYTHON) tools/pkg-script-text.py "$(SYSTEM_DIR)" --tree --write "$(WORK)/scripts-dedup"

# 2a: one row per class, scored against inventory/classes.csv. `--residue` joins the declared names against the
# package's own exports, which needs the packages, so it rides on the same call.
uscript-decls: uscript-tree
	@$(PYTHON) tools/uscript-decls.py --tree "$(WORK)/scripts-dedup" --residue --dump "$(SYSTEM_DIR)" -o inventory
	@echo "wrote inventory/uscript_decls.csv, inventory/uscript_decls_residue.csv"

# 2b: one row per declaration, joined to inventory/natives.csv's parameter_count.
uscript-signatures: uscript-tree
	@$(PYTHON) tools/uscript-signatures.py --tree "$(WORK)/scripts-dedup" -o inventory
	@echo "wrote inventory/uscript_signatures.csv"

# 2c: one row per function body, scored for recall against inventory/script_calls.csv.
uscript-calls: uscript-tree
	@$(PYTHON) tools/uscript-calls.py --tree "$(WORK)/scripts-dedup" --calls inventory/script_calls.csv -o inventory
	@echo "wrote inventory/uscript_calls.csv"

# 6.1's stage 5-6 join: every Function payload in a package written from the emitter's own bytes, and every
# `ScriptText` payload from the same (unmerged) source tree. `EMIT` is an `uscript-emit.py -o` directory; when it is
# not there the target makes one from the deduped tree (the ~8-minute walk over the corpus). On shipped source the
# result is the shipped file, which is what the artifact's `identical` column records (`--refresh-pairs` also
# re-derives the class-text pair and counts where it disagrees: 11,668/19).
EMIT ?= $(WORK)/emit
SWEEP_WORKERS ?= 8
package-emit: uscript-tree
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@test -d "$(EMIT)" || $(PYTHON) tools/uscript-emit.py --tree "$(WORK)/scripts-dedup" --dump "$(SYSTEM_DIR)" -o "$(EMIT)" --residue-out "$(EMIT)/res"
	@$(PYTHON) tools/uscript-package.py --dump "$(SYSTEM_DIR)" --emit-dir "$(EMIT)" --write "$(WORK)/rebuilt" --text-dir "$(WORK)/scripts-dedup" --csv inventory/package_emit.csv --refresh-pairs
	@$(PYTHON) tools/uscript-package.py --write-doc docs/COMPILE.md
	@echo "wrote inventory/package_emit.csv and $(WORK)/rebuilt"

# 6.3's question is not "do two runs agree" -- they do, because both see the same order. It is whether the writer's
# output is a function of its input or of the order it is read: the tree's directory order, and Python's hash seed,
# are the two things a run inherits from its environment. `make package-order` runs `tools/uscript-package.py` three
# ways over the same packages -- seeds 0 and 31337 on the tree, then seed 0 on a copy of the tree whose class files
# were created in **reverse** listing order -- and every package has to be the same bytes each time. It is a
# measurement of the writer, not of a compiler: no `ucc` run exists to say which name order it would have chosen.
package-order:
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@test -d "$(EMIT)" || $(PYTHON) tools/uscript-emit.py --tree "$(WORK)/scripts-dedup" --dump "$(SYSTEM_DIR)" -o "$(EMIT)" --residue-out "$(EMIT)/res"
	@$(PYTHON) tools/package-order.py --dump "$(SYSTEM_DIR)" --emit-dir "$(EMIT)" --text-dir "$(WORK)/scripts-dedup" \
		--work "$(WORK)/package-order" -o inventory/package_order.csv
	@echo "wrote inventory/package_order.csv"

# 6.1/U81's declaration round trip over the whole population: every `const` and `enum` the two censuses name
# (368 + 222 = 590), each dropped and added back through `tools/uscript-package.py --roundtrip`, in chunks of
# specs on parallel processes with `--only` each package. The writer's shape scan is indexed
# (`header-run._shape_index`), so one spec is ~20-30 s and the 590 run is ~12 minutes on 8 workers; `--check`
# validates the artifact against the two censuses without the dump, and `--check-doc` holds this page to it.
.PHONY: package-roundtrip-all
package-roundtrip-all:
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@test -d "$(EMIT)" || $(PYTHON) tools/uscript-emit.py --tree "$(WORK)/scripts-dedup" --dump "$(SYSTEM_DIR)" -o "$(EMIT)" --residue-out "$(EMIT)/res"
	@$(PYTHON) tools/uscript-package-sweep.py --dump "$(SYSTEM_DIR)" --emit-dir "$(EMIT)" --workers $(SWEEP_WORKERS) \
		-o inventory/package_roundtrip_all.csv
	@$(PYTHON) tools/uscript-package-sweep.py --write-doc docs/COMPILE.md
	@echo "wrote inventory/package_roundtrip_all.csv and the block in docs/COMPILE.md"

# A compile loop's cheapest edit is one that must not move a byte of bytecode: a comment. `make edit-invariance`
# inserts one at the start of every body in the extracted tree, recompiles the corpus from that text, and requires
# every body to be the shipped one (`inventory/edit_invariance.csv`, `docs/L1_READINESS.md`). That is the first
# census here whose input is *not* the shipped text, so an emitter that echoed the package's own payload would fail
# it -- the corpus run cannot tell the two apart, because its text is the text the bytes were compiled from. The
# same run writes the edited `StargateMenus.u`: one text payload resized, every body unchanged, the pairs recomputed
# against the longer text.
edit-invariance:
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@test -d "$(WORK)/scripts-dedup" || { echo "no $(WORK)/scripts-dedup: run make uscript-tree first"; exit 2; }
	@$(PYTHON) tools/uscript-invariance.py --tree "$(WORK)/scripts-dedup" --dump "$(SYSTEM_DIR)" \
		--work "$(WORK)/invariance" -o inventory
	@echo "wrote inventory/edit_invariance.csv"
	@echo "  --check validates the transform without the dump (tool-check-contract)"

# The first corpus run whose text betrays the shipped bytes: flip every `true`/`false` inside every body and
# recompile. A bool literal is one opcode byte (`0x27`/`0x28`), so each differing body must keep its shipped
# length and move only the swapped bytes, in source order, and every body with no bool literal must stay the
# shipped bytes (`inventory/uscript_boolflip.csv`, `docs/COMPILE.md`, `docs/L1_READINESS.md`).
bool-flip:
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@test -d "$(WORK)/scripts-dedup" || { echo "no $(WORK)/scripts-dedup: run make uscript-tree first"; exit 2; }
	@$(PYTHON) tools/uscript-boolflip.py --tree "$(WORK)/scripts-dedup" --dump "$(SYSTEM_DIR)" \
		--work "$(WORK)/boolflip" -o inventory
	@echo "wrote inventory/uscript_boolflip.csv"
	@echo "  --check validates the transform, the prediction and the artifact without the dump (tool-check-contract)"

# 6.1's declaration half: an edit that *removes* a declaration. The class's text loses the block, its `Function`
# export and payload go away, and the export table's count in the header follows -- the drop is applied to the
# table's **last** record only, because indices are positions and removing one from the middle renumbers the rest.
# `DROP` is the case: `StargateMenus/SinglePlayerNewGame.DoNo` is that package's last export and an override whose
# base still declares it, so the source is one a compiler would compile to one fewer export.
DROP ?= StargateMenus/SinglePlayerNewGame.DoNo
package-drop: uscript-tree
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@test -d "$(EMIT)" || $(PYTHON) tools/uscript-emit.py --tree "$(WORK)/scripts-dedup" --dump "$(SYSTEM_DIR)" -o "$(EMIT)" --residue-out "$(EMIT)/res"
	@pkg=$$(echo "$(DROP)" | cut -d/ -f1); $(PYTHON) tools/uscript-package.py --package "$(SYSTEM_DIR)/$$pkg.u" \
		--emit-dir "$(EMIT)" --write "$(WORK)/drop" --csv inventory/package_drop.csv --drop "$(DROP)"
	@echo "wrote inventory/package_drop.csv and $(WORK)/drop"

# 6.1's removal half, from **anywhere** in the table. A record's indices are positions, so one dropped from the
# middle renumbers every record after it: the export table's `class`/`super`/`outer` fields, every payload front
# that names an export, and the object-record compact indices **inside** every surviving payload move down with it
# (`renumber_after_removal`: bodies, property type references and defaults tags; `verify_ref_identity` resolves each
# one through both tables and requires the same object), and the read-back compares the two tables at name level
# with the removed record deleted (`verify_identity`). `MID` is a `Function` no other record names and no body
# references -- 119 of StargateMenus's 334 functions are, and the ones other records *override* are a second target
# below (`package-superdrop`), because an override's `super` is remapped to the dropped record's own rather than
# refused. A declaration other bodies still call by record (`VirtualKeyboardPanel.UpdateKeyboard` is a `final
# function` called from two bodies) is **refused by the caller's name** instead of leaving a stale operand.
MID ?= StargateMenus/XBoxLiveFindGameMenu.Timer
package-midremove: uscript-tree
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@test -d "$(EMIT)" || $(PYTHON) tools/uscript-emit.py --tree "$(WORK)/scripts-dedup" --dump "$(SYSTEM_DIR)" -o "$(EMIT)" --residue-out "$(EMIT)/res"
	@pkg=$$(echo "$(MID)" | cut -d/ -f1); $(PYTHON) tools/uscript-package.py --package "$(SYSTEM_DIR)/$$pkg.u" \
		--emit-dir "$(EMIT)" --write "$(WORK)/midremove" --drop "$(MID)"
	@echo "wrote $(WORK)/midremove"

# 6.1: a declaration other records **override**. The cut used to be refused by name for these (`super` would
# dangle); now the records that overrode it take *its* `super`, which is the link the compiler writes for an
# override of a grandparent, in both the record table and the record's front (two copies of one field, and a
# compact index's width can change -- so the size dword's own offset moves with the front). Two cases, because the
# value being remapped is spelled two ways: `--superdrop` is an in-package `super` of 0 (`QuestionPage.DoYes`, 2
# records) and `--superdrop-import` is an import (`RightLockingMenuPanel.Timer`, super -122 -> I:Timer).
SUPERDROP ?= StargateMenus/QuestionPage.DoYes
SUPERDROP_IMPORT ?= StargateMenus/RightLockingMenuPanel.Timer
package-superdrop: uscript-tree
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@test -d "$(EMIT)" || $(PYTHON) tools/uscript-emit.py --tree "$(WORK)/scripts-dedup" --dump "$(SYSTEM_DIR)" -o "$(EMIT)" --residue-out "$(EMIT)/res"
	@pkg=$$(echo "$(SUPERDROP)" | cut -d/ -f1); $(PYTHON) tools/uscript-package.py --package "$(SYSTEM_DIR)/$$pkg.u" \
		--emit-dir "$(EMIT)" --write "$(WORK)/superdrop" --csv inventory/package_superdrop.csv --drop "$(SUPERDROP)"
	@pkg=$$(echo "$(SUPERDROP_IMPORT)" | cut -d/ -f1); $(PYTHON) tools/uscript-package.py --package "$(SYSTEM_DIR)/$$pkg.u" \
		--emit-dir "$(EMIT)" --write "$(WORK)/superdrop-import" --csv inventory/package_superdrop_import.csv \
		--drop "$(SUPERDROP_IMPORT)"
	@echo "wrote inventory/package_superdrop.csv, inventory/package_superdrop_import.csv and $(WORK)/superdrop*"

# A declaration that takes arguments owns records: a `Function`'s parameters and its return value are exports of
# their own whose `outer` is the function (`inventory/function_children.csv`: 9,335 of the 12,472 `Function` exports
# own one, 24,508 records between them), and they are not adjacent -- `SGPageBase.InitComponent` is export 5 and its
# two parameters are 762 and 765. The cut takes them in one pass with the declaration and renumbers the table once
# (`renumber_after_removal` shifts a set), so a *parameterised* function can be dropped, which the writer used to
# refuse by name. Two cases, because the record set differs: two scattered object parameters on a declaration that
# 23 records override, and a struct return value beside an object parameter. The run writes **all 18** packages, so
# the artifact doubles as the control: 16 identical, 2 edited (`docs/COMPILE.md`).
CASCADE ?= StargateMenus/SGPageBase.InitComponent
CASCADE2 ?= AmbientCreatures/TransientAmbientCreature.PickDestination
package-cascade: uscript-tree
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@test -d "$(EMIT)" || $(PYTHON) tools/uscript-emit.py --tree "$(WORK)/scripts-dedup" --dump "$(SYSTEM_DIR)" -o "$(EMIT)" --residue-out "$(EMIT)/res"
	@$(PYTHON) tools/uscript-package.py --dump "$(SYSTEM_DIR)" --emit-dir "$(EMIT)" --write "$(WORK)/cascade" \
		--csv inventory/package_cascade.csv --drop "$(CASCADE)" --drop "$(CASCADE2)"
	@echo "wrote inventory/package_cascade.csv and $(WORK)/cascade"

# The cascade's population, from the shipped tables: what a `Function` export owns, per package (`--check` in
# `make ci` answers it without the dump).
function-children:
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@$(PYTHON) tools/function-children.py --system "$(SYSTEM_DIR)" -o inventory/function_children.csv

# The record a declaration's parameter, return value or local **is**: a census of every function-owned property
# record in the corpus, joined to the declaration the class text spells -- the payload shape (`[0][0][Next]` +
# `ArrayDim` + `PropertyFlags` + the type reference), the flag word each modifier sets, and the type each reference
# names (`inventory/property_record.csv`, `docs/COMPILE.md`). The writer reads its `(kind, type)` words from this
# artifact, so it is an input as well as a measurement; `--check` answers without the dump.
property-record:
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@$(PYTHON) tools/property-record.py --dump "$(SYSTEM_DIR)" -o inventory --csv inventory/property_record.csv

class-var-records:
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@$(PYTHON) tools/uscript-vars.py --census "$(SYSTEM_DIR)" -o inventory

# A class text's `enum NAME { A, B }` compiles into the owning class's `Enum` export payload: `[0][0][Next][count]`
# then one compact name index per entry, 222 of 222 enums over the 18 packages (`--check` in `make ci` answers
# without the dump).
enum-exports:
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@$(PYTHON) tools/uscript-enums.py --census "$(SYSTEM_DIR)" -o inventory


# A class text's `const NAME = RHS;` declaration compiles into the owning class's `Const` export payload:
# `[0][0][Next][len]` then the declaration's raw right-hand side and a NUL, 368 of 368 over the 18 packages
# (`--check` in `make ci` answers without the dump). The writer compiles a value edit whose value is a
# literal the front end substitutes (`docs/COMPILE.md`).
.PHONY: const-exports
const-exports:
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@$(PYTHON) tools/uscript-consts.py --census "$(SYSTEM_DIR)" -o inventory

# A class text's `struct NAME { var ...; }` block is a `Struct` export whose payload is a six-value front
# `[0][Super][Next][0][Children][FriendlyName]` then a 16-byte tail: the `StructFlags` dword (`native` 0x1,
# `export` 0x2, `init` 0x8) and 12 zero bytes, plus one property record per declared member (outer = the
# Struct). 178 of 178 struct exports and 854 of 854 members agree with the declaration (`--check` in `make ci`
# answers without the dump).
struct-exports:
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@$(PYTHON) tools/uscript-structs.py --census "$(SYSTEM_DIR)" -o inventory

# The `StructProperty` type word: `0x400000` when the struct's own or nested members declare a `string`
# or an `array<...>`, 0 otherwise -- 1,006 of 1,006 class-level records (`inventory/struct_type_words.csv`,
# `--check` in `make ci` recomputes it from committed CSVs, no dump).
struct-type-words:
	@$(PYTHON) tools/uscript-structs.py --type-words -o inventory
	@echo "wrote inventory/struct_type_words.csv"

# A class text's `replication { }` block and `persistent` statement are a rule over two record kinds: a function
# named by an entry takes the `Net` 0x40 (+ `NetReliable` 0x80 for `reliable`), a property 0x20, and a property in
# the `persistent` list 0x80000. 152 classes, 522 entry names, 5,247 of 5,247 function pairs, 318 of 318 and 705 of
# 705 property bits agree (`--check` in `make ci` answers without the dump).
replication-blocks:
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@$(PYTHON) tools/uscript-replication.py --census "$(SYSTEM_DIR)" -o inventory
	@echo "wrote inventory/replication_blocks.csv"

# A class's own `Script` serializes the compiled `replication { }` condition expressions: one expression per `if`
# entry in source order plus the `0x47` marker. A Net function's `RepOffset` is the expanded offset of its
# entry's condition (each compact index operand is a four-byte slot in memory), carried on the base declaration
# while overrides and state-nested functions carry 0xffff. 62 located class scripts expand to the declared
# length, 204 base class-level Net functions equal their entry's offset, 26 overrides and 112 state-nested
# functions carry 0xffff (`inventory/rep_conditions.csv`; `--check` in `make ci` answers without the dump).
rep-conditions:
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@$(PYTHON) tools/uscript-repconditions.py --census "$(SYSTEM_DIR)" -o inventory
	@echo "wrote inventory/rep_conditions.csv"

# A function declaration's parameters, return value and locals are records of their own: the `Children` chain's
# rule (kind, `PropertyFlags` with the modifier bits -- `coerce` 0x800, a `ByteProperty` always writing its
# reference, `ArrayDim`, the type reference or an array's `Inner` record) scored against the class text.
# `apply_signature_edits` writes a same-arity signature edit from the same rule (`--check` in `make ci` without the
# dump).
signature-records:
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@$(PYTHON) tools/uscript-signature-records.py --census "$(SYSTEM_DIR)" -o inventory/signature_records.csv --write-doc docs/COMPILE.md
	@echo "wrote inventory/signature_records.csv and the block in docs/COMPILE.md"

# 6.1's declaration set, closed in the other direction: `--drop` removes a declaration *and* the records it owns, so
# `--add` has to write them too, or the package declares a function whose arguments no record declares. Twelve
# declarations, each a drop and an add with the shipped table positions, overrides and predecessor link: drop->add
# must give the shipped package back byte for byte -- the insert anchor is the offset the cut started, not the next
# declaration's name -- and add->drop the dropped one (`inventory/package_children.csv`).
CHILDREN ?= StargateMenus/SGPageBase.InitComponent AmbientCreatures/TransientAmbientCreature.PickDestination \
	StargateMenus/SGPageBase.ButtonClick StargateMenus/InGameMenu.ButtonClick \
	StargateMenus/OptionsEditBase.SaveSettings StargateMenus/VirtualKeyboardPanel.UpdateKeyboard \
	StargateMenus/SGPageBase.ChangeHint StargateMenus/CurrentProfilePanel.SetProfile \
	StargateMenus/CoopPlayerPanel.AddPlayer StargateMenus/InGameScoreboard.MyOnPreDraw \
	StargateMenus/InGameInfoPanel.Update StargateMenus/CoopPlayerPanel.Timer
package-children: uscript-tree
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@test -d "$(EMIT)" || $(PYTHON) tools/uscript-emit.py --tree "$(WORK)/scripts-dedup" --dump "$(SYSTEM_DIR)" -o "$(EMIT)" --residue-out "$(EMIT)/res"
	@$(PYTHON) tools/uscript-package.py --dump "$(SYSTEM_DIR)" --emit-dir "$(EMIT)" $(foreach c,$(CHILDREN),--roundtrip $(c)) \
		--csv inventory/package_children.csv
	@echo "wrote inventory/package_children.csv"

# The same round trip for a declaration nested in a `state` body: its record's `Outer` is the `State` export, the
# state front's slot 4 is its children head, and a name the class also declares at class level is separated by the
# state the spec names (`PACKAGE/CLASS.STATE.FUNCTION`). The CSV carries the `state` column.
STATEDECL ?= AmbientCreatures/FishBase.Flopping.Landed Engine/PlayerController.Spectating.Fire \
	Engine/Mover.BumpOpenTimed.Bump GUI/ExtendedConsole.ConsoleVisible.KeyEvent \
	GamePlay/ScriptedController.Scripting.UpdateRotation StargateContent/HaakenLeaderBot.SeizeMindControl.NotifyKilled \
	StargateContent/GoauldShield.Activated.Lower StargateGame/BotEnemy.MoveInFormation.DetermineFollowLocation \
	StargateGame/BotEnemy.Ranged.NotifyTakeHit StargateVehicles/TeltakBot.StabiliseForTransport.HearNoise
package-statedecl: uscript-tree
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@test -d "$(EMIT)" || $(PYTHON) tools/uscript-emit.py --tree "$(WORK)/scripts-dedup" --dump "$(SYSTEM_DIR)" -o "$(EMIT)" --residue-out "$(EMIT)/res"
	@$(PYTHON) tools/uscript-package.py --dump "$(SYSTEM_DIR)" --emit-dir "$(EMIT)" --roundtrip-state \
		$(foreach c,$(STATEDECL),--roundtrip $(c)) --csv inventory/package_statedecl.csv
	@echo "wrote inventory/package_statedecl.csv"

# The class chain: a `Class` record's `Super` is an export here or an **import** from another package, and the
# import's outer is the package that declares it -- so a class's ancestry can leave the file at the first hop, and
# a writer that walks only its own export table stops there (`SGPageBase.ChangeHint` overrides `GUIPanel.ChangeHint`
# one level above its parent `GUIPage`). One walk writes both censuses and the writer reads the same function, so
# the score in `inventory/super_rule.csv` is the rule `--add` applies.
class-chain:
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@$(PYTHON) tools/class-chain.py --dump "$(SYSTEM_DIR)" -o inventory

# What number an `assert`'s operand is, on all 18 carriers of the family. Three edits separate the candidates:
# one that adds a line inside the body, one that adds twelve characters on the assert's own line, and one that adds
# a line at the top of the class text (absolute line +1, body-relative line 0). `--carriers` walks every body
# `inventory/edit_invariance.csv` counts as differing (Engine 12, IpDrv 1, UWindow 5) and reads each `Assert`
# token's operand off the parsed token tree -- 100 operands, each checked for its own delta. The artifact is the
# table; `docs/L1_READINESS.md` reads it. `OPCLASS` narrows a run to one carrier (a debug aid: the artifact it
# writes is partial and must not be committed).
OPCLASS ?=
uscript-operand: uscript-tree
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@$(PYTHON) tools/uscript-operand.py --tree "$(WORK)/scripts-dedup" --dump "$(SYSTEM_DIR)" \
		$(if $(OPCLASS),--class $(OPCLASS),--carriers) --work "$(WORK)/operand" -o inventory

# 6.1's last open item on `docs/PATH.md`'s critical path: the constructs the corpus never spells. The tool counts
# `tools/uscript-lex.py`'s keyword and operator tables over the deduplicated tree (twelve spelled constructs ride
# along as controls) plus the one statement shape with no token of its own (a bare nested block), then asks
# `tools/uscript-emit.py` each zero-witness construct on a synthetic `Probe` class and records the answer -- a
# refusal and its reason, or bytes (`inventory/uscript_constructs.csv`, `docs/COMPILE.md`). No dump is read.
uscript-constructs: uscript-tree
	@test -d "$(WORK)/scripts-dedup" || { echo "no $(WORK)/scripts-dedup: run make uscript-tree first"; exit 2; }
	@$(PYTHON) tools/uscript-constructs.py --tree "$(WORK)/scripts-dedup" -o inventory
	@$(PYTHON) tools/uscript-constructs.py --write-doc docs/COMPILE.md
	@echo "wrote inventory/uscript_constructs.csv"

# The operator rows `Core.Object` declares (`inventory/native_operators.csv`, 110 rows) joined to the disassembler's
# site census and the tree's spellings, with the emitter asked each token-bearing row a witness typed by its own
# declaration (`inventory/uscript_operator_rows.csv`, `docs/COMPILE.md`). `--check` re-probes every row. No dump.
operator-rows: uscript-tree
	@test -d "$(WORK)/scripts-dedup" || { echo "no $(WORK)/scripts-dedup: run make uscript-tree first"; exit 2; }
	@$(PYTHON) tools/uscript-operator-rows.py --tree "$(WORK)/scripts-dedup" -o inventory
	@$(PYTHON) tools/uscript-operator-rows.py --write-doc docs/COMPILE.md
	@echo "wrote inventory/uscript_operator_rows.csv"

# The type pairs the operator table holds and the pairs it lacks: the emitter's own resolutions over the 11,687
# bodies (`--op-pairs`, one record per emitted node) beside a synthetic probe of every `(symbol, pair)` over ten
# types (`inventory/uscript_operator_pairs.csv`, `docs/COMPILE.md`, U52). The corpus half is an ~8-minute emit; the
# probe is instant and dump-free, and `--check` recomputes it live against the artifact.
operator-pairs: uscript-tree
	@test -d "$(WORK)/scripts-dedup" || { echo "no $(WORK)/scripts-dedup: run make uscript-tree first"; exit 2; }
	@$(PYTHON) tools/uscript-emit.py --tree "$(WORK)/scripts-dedup" --dump "$(SYSTEM_DIR)" -o "$(WORK)/emit-pairs" \
		--op-pairs "$(WORK)/op_pairs.csv"
	@$(PYTHON) tools/uscript-operator-pairs.py --from-emit "$(WORK)/op_pairs.csv" -o inventory
	@$(PYTHON) tools/uscript-operator-pairs.py --write-doc docs/COMPILE.md
	@echo "wrote inventory/uscript_operator_pairs.csv"

# 6.1's middle removal walks a subobject's own property block too (`tools/uscript-package.py`; docs/UNKNOWNS U55).
# This is the census of that population -- non-standard exports, the blocks the scored subobject locator places
# and vouches for, and the object references they carry -- walked by the writer's own walker against the
# subobject's class, so the count cannot drift from the renumber it describes.
subobject-refs:
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@$(PYTHON) tools/uscript-subobj-refs.py --dump "$(SYSTEM_DIR)" -o inventory
	@$(PYTHON) tools/uscript-subobj-refs.py --write-doc docs/COMPILE.md
	@echo "wrote inventory/subobject_refs.csv"

# The 785 `Function` payloads a whole-package emit carries unchanged are the disassembler's non-scripted statuses.
# `package_emit.csv` and `matching_baseline.csv` are both committed, so the split is a join with no dump behind it
# (`inventory/package_carried.csv`; `--check` in `make ci`).
package-carried:
	@$(PYTHON) tools/package-carried.py -o inventory
	@echo "wrote inventory/package_carried.csv"

# An edited `defaultproperties` whose compiled stream changes length: text edit -> stream -> splice -> read back.
# Elsewhere the streams are the shipped bytes on the shipped tree; these three edits are the grow, shrink and
# same-length shapes a compile loop meets, and the written package is read back through the package reader and the
# defaults locator (`inventory/package_defaults_edit.csv`, `docs/COMPILE.md`). Needs the dump and a merged tree.
package-defaults-edit: uscript-tree
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@rm -rf "$(WORK)/defaults-edit-tree" && cp -a "$(WORK)/scripts-dedup" "$(WORK)/defaults-edit-tree"
	@$(PYTHON) tools/defaults-emit.py "$(SYSTEM_DIR)" --merge "$(WORK)/defaults-edit-tree"
	@$(PYTHON) tools/uscript-defaults-edit.py --dump "$(SYSTEM_DIR)" --tree "$(WORK)/defaults-edit-tree" \
		--write "$(WORK)/defaults-edit" -o inventory
	@echo "wrote inventory/package_defaults_edit.csv and $(WORK)/defaults-edit"

# 6.1's other declaration half: an edit that *adds* one. Everything the new record needs is a rule
# `inventory/export_front.csv` measured -- the name index the table already carries, the `Flags` field a `Function`
# record writes, the `Super` a same-named ancestor declares, the `Next` the declaration's text position implies (the
# member chain runs in descending text position), and the pair and size the text and body give. `--roundtrip` runs
# the two table edits against each other in both orders: drop then add must give back the shipped file, and add then
# drop must give back the dropped one, each a whole-file comparison (`inventory/package_add.csv`).
ADD ?= StargateMenus/SinglePlayerNewGame.DoNo
# A declaration's `local` records: the chain position, the kind, the word and the `ArrayDim` a local's record
# carries, joined to the declaration the class text spells (docs/COMPILE.md). The word table it adds is what lets
# `--add` write a local whose type no parameter census carries.
local-records: uscript-tree
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15)"; exit 2; }
	@$(PYTHON) tools/uscript-locals.py --system "$(SYSTEM_DIR)" --tree "$(WORK)/scripts-dedup" \
		-o inventory/local_records.csv --words inventory/local_words.csv --write-doc docs/COMPILE.md
	@echo "wrote inventory/local_records.csv, inventory/local_words.csv and the block in docs/COMPILE.md"

package-add: uscript-tree
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@test -d "$(EMIT)" || $(PYTHON) tools/uscript-emit.py --tree "$(WORK)/scripts-dedup" --dump "$(SYSTEM_DIR)" -o "$(EMIT)" --residue-out "$(EMIT)/res"
	@pkg=$$(echo "$(ADD)" | cut -d/ -f1); $(PYTHON) tools/uscript-package.py --package "$(SYSTEM_DIR)/$$pkg.u" \
		--emit-dir "$(EMIT)" --csv inventory/package_add.csv --roundtrip "$(ADD)" $(ADD_ARGS)
	@echo "wrote inventory/package_add.csv"

# The two refusals an added declaration used to hit were a body the corpus does not carry and a name the name table
# does not hold. The name is **appended** to the table with the word `tools/name-flags.py` measured; the body is
# compiled by the emitter from the source tree: `--compile-tree` runs the two-pass loop (the record with the bare
# trailer first, then the emitter over that one package, then its bytes), so `--body` is only for a body the text
# does not spell. The round trip adds the declaration and drops it again, so the shipped file has to come back byte
# for byte -- true only if the drop takes the appended name entries back as well (`inventory/package_newdecl.csv`,
# `docs/COMPILE.md`).
# Eight declarations, four empty-record shapes and four emitter-compiled bodies: a class-level no-arg declaration
# with a floor appended name (`NEWDECL`), the same inside a `state` body (`NEWDECL_STATE`, anchored at the end of
# the state by `state_anchor`), a state declaration that overrides a name the class also spells at class level
# (`NEWDECL_OVERRIDE`, which the writer separates by the state the spec names), and one that **takes arguments** and
# a local (`NEWDECL_ARGS`) -- four exports, three appended names (`DoStuff`, `Count`, `Tag`), and the drop's pop runs
# down the tail to the floor the add started from (`pop_name_tail`). The four compiled bodies are a plain return
# (`DoAnswer`), an arithmetic assignment to a parameter (`DoSum`), an `assert` whose line operand comes from the
# text (`DoCheck`), and a local, a float literal and a branch (`DoLocal`); each names its parameters and locals by
# the compact index of the record the add created.
NEWDECL ?= StargateMenus/SinglePlayerNewGame.DoNothingB
NEWDECL_STATE ?= AmbientCreatures/FishBase.Flopping.DoNothingB
NEWDECL_OVERRIDE ?= GUI/ExtendedConsole.ConsoleVisible.ConsoleToggle
NEWDECL_ARGS ?= StargateMenus/SinglePlayerNewGame.DoStuff
NEWDECL_ANSWER ?= StargateMenus/SinglePlayerNewGame.DoAnswer
NEWDECL_SUM ?= StargateMenus/SinglePlayerNewGame.DoSum
NEWDECL_CHECK ?= StargateMenus/SinglePlayerNewGame.DoCheck
NEWDECL_LOCAL ?= StargateMenus/SinglePlayerNewGame.DoLocal
BODY ?=
NEWDECL_FILE ?= $(WORK)/newdecl.uc
NEWDECL_STATE_FILE ?= $(WORK)/newdecl-state.uc
NEWDECL_OVERRIDE_FILE ?= $(WORK)/newdecl-override.uc
NEWDECL_ARGS_FILE ?= $(WORK)/newdecl-args.uc
NEWDECL_ANSWER_FILE ?= $(WORK)/newdecl-answer.uc
NEWDECL_SUM_FILE ?= $(WORK)/newdecl-sum.uc
NEWDECL_CHECK_FILE ?= $(WORK)/newdecl-check.uc
NEWDECL_LOCAL_FILE ?= $(WORK)/newdecl-local.uc
package-newdecl: uscript-tree
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@test -d "$(EMIT)" || $(PYTHON) tools/uscript-emit.py --tree "$(WORK)/scripts-dedup" --dump "$(SYSTEM_DIR)" -o "$(EMIT)" --residue-out "$(EMIT)/res"
	@mkdir -p "$(WORK)"
	@printf 'function DoNothingB()\r\n{\r\n}\r\n\r\n' > "$(NEWDECL_FILE)"
	@printf 'function DoNothingB()\r\n{\r\n}\r\n' > "$(NEWDECL_STATE_FILE)"
	@printf 'function ConsoleToggle()\r\n{\r\n}\r\n' > "$(NEWDECL_OVERRIDE_FILE)"
	@printf 'function DoStuff(int Count, string Tag)\r\n{\r\n\tlocal float Scale;\r\n}\r\n' > "$(NEWDECL_ARGS_FILE)"
	@printf 'function int DoAnswer()\r\n{\r\n\treturn 42;\r\n}\r\n' > "$(NEWDECL_ANSWER_FILE)"
	@printf 'function int DoSum(int Count)\r\n{\r\n\tCount = Count + 1;\r\n\treturn Count;\r\n}\r\n' > "$(NEWDECL_SUM_FILE)"
	@printf 'function int DoCheck(int Count)\r\n{\r\n\tassert(Count > 0);\r\n\treturn Count;\r\n}\r\n' > "$(NEWDECL_CHECK_FILE)"
	@printf 'function float DoLocal(int Count)\r\n{\r\n\tlocal float Scale;\r\n\tScale = 1.0;\r\n\tif (Count > 0)\r\n\t{\r\n\t\tScale = 2.0;\r\n\t}\r\n\treturn Scale;\r\n}\r\n' > "$(NEWDECL_LOCAL_FILE)"
	@$(PYTHON) tools/uscript-package.py --dump "$(SYSTEM_DIR)" --emit-dir "$(EMIT)" \
		--compile-tree "$(WORK)/scripts-dedup" $(if $(strip $(BODY)),--body "$(BODY)",) \
		--roundtrip-new "$(NEWDECL)=$(NEWDECL_FILE)" \
		--roundtrip-new "$(NEWDECL_STATE)=$(NEWDECL_STATE_FILE)" \
		--roundtrip-new "$(NEWDECL_OVERRIDE)=$(NEWDECL_OVERRIDE_FILE)" \
		--roundtrip-new "$(NEWDECL_ARGS)=$(NEWDECL_ARGS_FILE)" \
		--roundtrip-new "$(NEWDECL_ANSWER)=$(NEWDECL_ANSWER_FILE)" \
		--roundtrip-new "$(NEWDECL_SUM)=$(NEWDECL_SUM_FILE)" \
		--roundtrip-new "$(NEWDECL_CHECK)=$(NEWDECL_CHECK_FILE)" \
		--roundtrip-new "$(NEWDECL_LOCAL)=$(NEWDECL_LOCAL_FILE)" \
		--csv inventory/package_newdecl.csv
	@echo "wrote inventory/package_newdecl.csv and the declaration files in $(WORK)"

name-flags:
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@$(PYTHON) tools/name-flags.py --system "$(SYSTEM_DIR)" --csv inventory/name_flags.csv
	@echo "wrote inventory/name_flags.csv"

# The `FunctionFlags` word a declaration writes: the access bit, one bit per modifier, `Defined` for a body and the
# `Net`/`NetReliable` pair its `replication { }` entry carries (`tools/function-flags-rule.py`). `--add` derives a
# new record's word from this rather than taking `--flags`; `make ci` holds the artifact and its doc block.
function-flags-rule:
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@$(PYTHON) tools/function-flags-rule.py --system "$(SYSTEM_DIR)" -o inventory/function_flags_rule.csv --write-doc docs/COMPILE.md
	@echo "wrote inventory/function_flags_rule.csv"

# The front of an export's payload, resolved against the tables: the five compact values, the name, and the run --
# what a writer has to write to *invent* a record rather than copy one (`tools/uscript-front.py`). `make ci` holds
# the artifact's premises (v0/v3 zero on every function, every `Next` descending, every class front
# `[Super][0][ScriptText][Children]`) with the tool's own dump-free `--check`.
function-front:
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@$(PYTHON) tools/uscript-front.py "$(SYSTEM_DIR)" -o inventory
	@echo "wrote inventory/export_front.csv"

# 5b: the defaults half of the compiler's job. `package-emit` writes bodies and class texts; a rebuilt class also
# carries a binary property stream at the end of its `Class` export, and this compiles the tree's
# `defaultproperties` into one per class (the merge is the renderer's own, so the tree this reads is the one
# stage 4 would hand a compiler). `--write-dir` is what `uscript-package.py --defaults-dir` splices.
defaults-write: uscript-tree
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@rm -rf "$(WORK)/defaults-tree" && cp -a "$(WORK)/scripts-dedup" "$(WORK)/defaults-tree"
	@$(PYTHON) tools/defaults-emit.py "$(SYSTEM_DIR)" --merge "$(WORK)/defaults-tree"
	@$(PYTHON) tools/uscript-defaults.py "$(SYSTEM_DIR)" --tree "$(WORK)/defaults-tree" -o inventory --write-dir "$(WORK)/defaults-streams"
	@$(PYTHON) tools/uscript-defaults.py "$(SYSTEM_DIR)" --csv inventory/defaults_write.csv --write-doc docs/COMPILE.md
	@echo "wrote inventory/defaults_write.csv and $(WORK)/defaults-streams"

# `compile-readiness` calls seven classes `contradicted`: a located parse types a declared property as something
# its kind forbids. This target asks the other question -- is there a block anywhere in the payload? -- and
# answers it with a control: the same scan recovers 40 of 40 blocks the renderer already reads cleanly
# (`inventory/defaults_no_block.csv`, `docs/COMPILE.md` *What still has to be true*).
defaults-no-block:
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@$(PYTHON) tools/defaults-no-block.py --system "$(SYSTEM_DIR)" -o inventory/defaults_no_block.csv

# The delegate-value census reads every class's located defaults block and types every tag in it (PLAN 3.5, U18).
# `block_of` takes its guard by default, so this run is the guarded reading: 1,986 blocks over 2,319 classes and
# 15,853 tags, where the unguarded start this artifact was written against read 1,898 blocks and 16,012 tags --
# the 159 extra were the class record's front bytes, which is why the unguarded run's type-15 tag is gone.
delegate-value-census:
	@$(PYTHON) tools/delegate-value-census.py "$(SYSTEM_DIR)" --csv inventory/delegate_value_census.csv
	@echo "wrote inventory/delegate_value_census.csv"

# The receiver join reads the **emitter's** residue, which lives in $(WORK) and is never committed (its rows carry
# emitted and shipped bytes, so it cannot be), which is why the join was unbuildable from a clone. The target runs
# the emitter into $(WORK) and joins that run, reading its emit table too so the two halves come from one score.
receiver-join:
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15)"; exit 2; }
	@mkdir -p "$(WORK)/emit-recv" "$(WORK)/residue-recv"
	@$(PYTHON) tools/uscript-emit.py --tree "$(WORK)/scripts-dedup" --dump "$(SYSTEM_DIR)" -o "$(WORK)/emit-recv" --residue-out "$(WORK)/residue-recv"
	@$(PYTHON) tools/receiver-join.py --tree "$(WORK)/scripts-dedup" --residue "$(WORK)/residue-recv/residue.csv" --emit "$(WORK)/emit-recv/uscript_emit.csv" -o inventory --write-doc docs/COMPILER_FRONTEND.md
	@echo "wrote inventory/emit_receiver_join.csv and the receiver-join block"

artifact-hashes:
	@$(PYTHON) tools/artifact-hashes.py
	@echo "wrote inventory/artifact_hashes.csv"

# PLAN 0.5: the lock is checkable. CI verifies its shape; --strict verifies a machine that has the toolchain.
versions:
	@$(PYTHON) tools/versions-check.py
	@echo "a mismatch is a reproduction finding: update tools/versions.lock in its own commit"

# PLAN 6.2: the code behind the check file, so "bypass" has an address instead of an intention.
package-check-code:
	@$(PYTHON) tools/image-strings.py --topic package-check --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory

package-check-pairs:
	@$(PYTHON) tools/package-check-pairs.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15" -o inventory
	@echo "wrote inventory/package_check_code.csv"

# PLAN 6.2: the second field of every record, reproduced from the header and the name table.
package-check-quick:
	@$(PYTHON) tools/package-check-quick.py "$(GAME_DIR)" -o inventory
	@echo "wrote inventory/package_check_quick.csv"

# PLAN 6.2's writer half: assemble the database from the records instead of copying the cook's file.
package-check-emit:
	@$(PYTHON) tools/package-check-emit.py --dump "$(GAME_DIR)"

# U5: the save surface read out of the scripts the packages carry. Needs the extraction step first.
savegame-paths:
	@test -d "$(WORK)/UnrealScript" || { echo "savegame-paths: run the extraction first (tools/pkg-script-text.py --all)" >&2; exit 2; }
	@$(PYTHON) tools/savegame-paths.py --src "$(WORK)/UnrealScript" -o inventory
	@echo "wrote inventory/savegame_paths.csv"

gate-operands:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/gate-operands.py --dump "$(GAME_DIR)" -o inventory
	@$(PYTHON) tools/gate-operands.py --write-doc docs/systems/CHECKPOINTS.md
	@echo "wrote inventory/actor_gate_operands.csv"

savegame-events:
	@test -d "$(WORK)/scripts-dedup" || { echo "savegame-events: run tools/pkg-script-text.py DUMP/System --tree --write $(WORK)/scripts-dedup first" >&2; exit 2; }
	@$(PYTHON) tools/savegame-events.py --src "$(WORK)/scripts-dedup" -o inventory
	@$(PYTHON) tools/savegame-events.py --write-doc docs/systems/CHECKPOINTS.md
	@echo "wrote inventory/savegame_events.csv"

# 7.3/U15: what the console can run at all -- the exec declarations in the shipped scripts, joined to the binary's
# Exec flag. `stat` is in neither, which is why a zero on it is a fact about the engine's handler and not delivery.
console-commands:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/console-commands.py \
		--system "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" -o inventory --write-doc docs/XEMU.md
	@echo "wrote inventory/console_commands.csv"

# U15/7.3: what installs a GameHud on the player. `GameHudPtr` is written by `SetupInteractionsFor`, and the same
# routine writes four more fields, so the field walk's one `none` is five. Reads the extracted scripts, no boot.
interaction-setup:
	@test -d "$(WORK)/UnrealScript" || { echo "interaction-setup: run the extraction first (tools/pkg-script-text.py --all)" >&2; exit 2; }
	@$(PYTHON) tools/interaction-setup.py --src "$(WORK)/UnrealScript" -o inventory
	@echo "wrote inventory/interaction_setup.csv"

# The third topic of the same scanner: Karma's runtime, which is what the .ka ragdolls are loaded by.
karma-runtime:
	@$(PYTHON) tools/image-strings.py --topic karma --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory
	@echo "wrote inventory/karma_runtime.csv"

# U1's last open question: the names the binder looks up, and which declarations they can bind (`make native-binder`).
native-binder:
	@test -f "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" || \
		{ echo "native-binder: no default.xbe under $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/native-binder.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory
	@echo "wrote inventory/native_binder_names.csv"

# U1/U5: the registration table behind that lookup -- every name's body address, no boot (`make native-table`).
native-table:
	@test -f "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" || \
		{ echo "native-table: no default.xbe under $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/native-table.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory
	@echo "wrote inventory/native_targets.csv"

# PLAN 7.3's last question: what draws `stat fps`, the console's one readable output. No boot; docs/XEMU.md.
stat-fps:
	@$(PYTHON) tools/image-strings.py --topic stat-fps --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory
	@echo "wrote inventory/stat_fps_render.csv"

# PLAN 7.3: which console the live HUD holds, out of a RAM dump (`make hud-link DUMP=~/sg1/work/.../ram.bin`).
hud-link:
	@test -n "$(DUMP)" || { echo "hud-link: pass DUMP=<RAM image from monitor=pmemsave> CR3=$(or $(CR3),0xf000)"; exit 2; }
	@$(PYTHON) tools/xemu/hud-link.py "$(DUMP)" --cr3 $(or $(CR3),0xf000) --csv - -o inventory
	@echo "wrote inventory/hud_console_link.csv"

# PLAN 7.3/U15: which HUD class draws which message -- every class under `Engine.HUD`, what its `Message` and
# `DisplayMessages` bodies sink to, and whether `Super` ever runs. Reads the extracted scripts, so no boot.
hud-text:
	@echo "hud-text: needs a boot with a GDB stub -- tools/xemu/hud-text.py --port <stub> (see docs/HUD_TEXT.md)"
	@echo "          and tools/xemu/hud-say.sh runs one: it boots M00, submits a marker and watches the boxes"

# PLAN 7.2: merge `missions.sh` run directories into one committed load table, named from the disc.
# `missions.sh` truncates its missions.tsv on every invocation, so this is what makes a sweep cumulative.
map-loads:
	@test -n "$(ISO)" || { echo "map-loads: pass ISO=<disc image> RUNS='<missions.sh outdir> ...'" >&2; exit 2; }
	@$(PYTHON) tools/xemu/map-loads.py --iso "$(ISO)" $(RUNS) -o inventory/map_loads.csv

# PLAN 7.2: the question the load table cannot answer -- is a map that loads playable? -- read off the frame the
# verdict was taken from. The HUD's portrait-and-name corner is the witness; nothing here needs a boot.
map-frames:
	@test -d "$(WORK)" || { echo "map-frames: pass WORK=<the sg1 work directory holding the missions* run dirs>" >&2; exit 2; }
	@$(PYTHON) tools/xemu/map-frame.py --work "$(WORK)" -o inventory/map_frames.csv
	@$(PYTHON) tools/xemu/map-frame.py --write-doc docs/MAP_FRAMES.md

checkpoint-loads:
	@test -n "$(RUNS)" || { echo "checkpoint-loads: pass RUNS='<checkpoint-load.sh outdir> ...'" >&2; exit 2; }
	@$(PYTHON) tools/xemu/checkpoint-load.py $(addprefix --run ,$(RUNS)) -o inventory/checkpoint_loads.csv
	@$(PYTHON) tools/xemu/checkpoint-load.py --write-doc docs/systems/CHECKPOINTS.md

fmgr-dispatch:
	@$(PYTHON) tools/fmgr-dispatch.py --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" \
		-o inventory/fmgr_dispatch.csv
	@$(PYTHON) tools/fmgr-dispatch.py --write-doc docs/systems/CHECKPOINTS.md

fmgr-live-object:
	@$(PYTHON) tools/fmgr-live-object.py --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" \
		-o inventory/fmgr_singletons.csv
	@$(PYTHON) tools/fmgr-live-object.py --live "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" \
		--live-out inventory/fmgr_live_vtable.csv
	@echo "wrote inventory/fmgr_live_vtable.csv"
	@$(PYTHON) tools/fmgr-live-object.py --write-doc docs/systems/CHECKPOINTS.md

fmgr-installs:
	@$(PYTHON) tools/fmgr-installs.py --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" \
		-o inventory/fmgr_installs.csv
	@$(PYTHON) tools/fmgr-installs.py --write-doc docs/systems/CHECKPOINTS.md

linker-purge:
	@$(PYTHON) tools/linker-purge.py --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" \
		-o inventory/linker_purge.csv
	@$(PYTHON) tools/linker-purge.py --write-doc docs/systems/CHECKPOINTS.md

class-flag-word:
	@$(PYTHON) tools/class-flag-word.py --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" \
		-o inventory/class_flag_word.csv
	@$(PYTHON) tools/class-flag-word.py --write-doc docs/systems/CHECKPOINTS.md

class-flag-readers:
	@$(PYTHON) tools/class-flag-readers.py --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" \
		-o inventory/class_flag_readers.csv
	@$(PYTHON) tools/class-flag-readers.py --write-doc docs/systems/CHECKPOINTS.md

class-flag-stores:
	@$(PYTHON) tools/class-flag-stores.py --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" \
		-o inventory/class_flag_stores.csv
	@$(PYTHON) tools/class-flag-stores.py --write-doc docs/systems/CHECKPOINTS.md

class-registrations:
	@$(PYTHON) tools/class-registrations.py --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" \
		-o inventory/class_registrations.csv
	@$(PYTHON) tools/class-registrations.py --write-doc docs/systems/CLASS_REGISTRATION.md

class-size-sources:
	@$(PYTHON) tools/class-size-sources.py -o inventory
	@$(PYTHON) tools/class-size-sources.py --write-doc docs/systems/CLASS_REGISTRATION.md

class-orphan-tables:
	@$(PYTHON) tools/class-orphan-tables.py --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" \
		-o inventory
	@$(PYTHON) tools/class-orphan-tables.py --write-doc docs/systems/CLASS_REGISTRATION.md
# The 68 classes a `<Class>_vt<slot>` name needs that no shipped `.u` declares: the package is the
# registration site's body. Committed CSVs in, CSV out -- no dump.
native-class-packages:
	@$(PYTHON) tools/native-class-packages.py -o .
	@$(PYTHON) tools/native-class-packages.py --write-doc

# The 250 class tables no registration reaches, by the installer's own call sites (U40). Committed CSVs
# in, CSV out -- no dump.
class-table-installers:
	@$(PYTHON) tools/class-table-installers.py -o inventory
	@$(PYTHON) tools/class-table-installers.py --write-doc

# Where the 250's stores write: the object's own slot, a member field, a stack slot or a global (U40).
# Reads the image for the store operands; CSV and page block out.
class-table-store-fields:
	@$(PYTHON) tools/class-table-store-fields.py \
	    --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory
	@$(PYTHON) tools/class-table-store-fields.py \
	    --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" \
	    --write-doc docs/systems/CLASS_REGISTRATION.md

# What the member tables hold: the slots of the 49 tables a class ctor writes into a member field.
# Reads the image for the table contents; CSV and page block out.
# Where a class table's store pointer comes from -- the body's own this, a member of a caller, a
# frame slot, an allocation or a global -- over all 724 tables (U40). Reads the image; CSV and block out.
class-store-provenance:
	@$(PYTHON) tools/class-store-provenance.py \
	    --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory
	@$(PYTHON) tools/class-store-provenance.py \
	    --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" \
	    --write-doc docs/systems/CLASS_REGISTRATION.md

# The receiver an arithmetic `ecx` names -- an element of a dynamic array, a fixed object
# in .data, a pointer field, a temporary's size -- and the channel a callerless installer
# has, over the 108 mixed and 21 no-direct-call tables (U40). Reads the image.
class-receiver-reads:
	@$(PYTHON) tools/class-receiver-reads.py \
	    --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory
	@$(PYTHON) tools/class-receiver-reads.py --write-doc docs/systems/CLASS_REGISTRATION.md

class-member-tables:
	@$(PYTHON) tools/class-member-tables.py \
    --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory
	@$(PYTHON) tools/class-member-tables.py --write-doc docs/systems/CLASS_REGISTRATION.md

class-slot-declarers:
	@$(PYTHON) tools/class-slot-declarers.py \
    --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory
	@$(PYTHON) tools/class-slot-declarers.py --write-doc docs/systems/CLASS_REGISTRATION.md

# Which class a table's callers share: the nearest common ancestor over the image's own hierarchy, tested
# against the class map before it is used on a table the map does not name (docs/systems/CLASS_REGISTRATION.md).
# Dump-free: reads committed CSVs only.
class-table-lca:
	@$(PYTHON) tools/class-table-lca.py -o inventory
	@echo "wrote inventory/class_table_lca.csv"
	@$(PYTHON) tools/class-table-lca.py --write-doc docs/systems/CLASS_REGISTRATION.md

class-super-edges:
	@$(PYTHON) tools/class-super-edges.py \
    --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory
	@$(PYTHON) tools/class-super-edges.py --write-doc docs/systems/CLASS_REGISTRATION.md

declarer-residue:
	@$(PYTHON) tools/declarer-residue.py \
    --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory
	@$(PYTHON) tools/declarer-residue.py --write-doc docs/systems/CLASS_REGISTRATION.md

class-plain-tables:
	@$(PYTHON) tools/class-plain-tables.py \
    --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory
	@$(PYTHON) tools/class-plain-tables.py --write-doc docs/systems/CLASS_REGISTRATION.md

# Which .cpp each class table's slot bodies assert in: the engine's name for a body it does not
# name, and the only channel left for the 18 heads no registration names.
class-slot-tokens:
	@$(PYTHON) tools/class-slot-tokens.py \
	    --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory
	@$(PYTHON) tools/class-slot-tokens.py --write-doc docs/systems/CLASS_REGISTRATION.md

# Which of the 232 interfaces are the same one: the shape, the family, the role and the object size.
# The image read is one pass over the 232 slot vectors; CSV and page block out.
class-interface-shapes:
	@$(PYTHON) tools/class-interface-shapes.py \
	    --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory
	@$(PYTHON) tools/class-interface-shapes.py --write-doc docs/systems/CLASS_REGISTRATION.md

# What the 18 heads' rungs do to their parent's table: the measured parent edge as an inheritance link,
# with class_virtual_overrides.csv as the control. Reads the image for the slot vectors; CSV and block out.
class-ladder-rungs:
	@$(PYTHON) tools/class-ladder-rungs.py \
	    --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory
	@$(PYTHON) tools/class-ladder-rungs.py --write-doc docs/systems/CLASS_REGISTRATION.md

# One read per interface family: the representative each anonymous family owes, and where an exact repeat
# sits. Committed CSVs in, two CSVs and two page blocks out: no dump.
class-interface-families:
	@$(PYTHON) tools/class-interface-families.py -o inventory
	@$(PYTHON) tools/class-interface-families.py --write-doc docs/systems/CLASS_REGISTRATION.md

# What a nameless table's constructor carries: its literals, its named callees and its parent (U40).
# The image read is one pass over the installer bodies; CSV and page block out.
class-ctor-evidence:
	@$(PYTHON) tools/class-ctor-evidence.py \
	    --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory
	@$(PYTHON) tools/class-ctor-evidence.py --write-doc docs/systems/CLASS_REGISTRATION.md

# What installs a nameless table: the installer body's ctor/dtor shape over all 724 tables (U40).
# Reads the image for the bodies; CSV and page block out.
class-table-installer-shape:
	@$(PYTHON) tools/class-table-installer-shape.py \
	    --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory
	@$(PYTHON) tools/class-table-installer-shape.py --write-doc docs/systems/CLASS_REGISTRATION.md

# Who calls the body that installs a table: the caller channel over all 724 tables (U40).
# Reads the image for the call sites; CSV and page block out.
class-installer-callers:
	@$(PYTHON) tools/class-installer-callers.py \
	    --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory
	@$(PYTHON) tools/class-installer-callers.py --write-doc docs/systems/CLASS_REGISTRATION.md

native-island:
	@$(PYTHON) tools/native-island.py --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" \
	    -o inventory
	@$(PYTHON) tools/native-island.py --write-doc docs/systems/CLASS_REGISTRATION.md


native-island-gaps:
	@$(PYTHON) tools/native-island-gaps.py --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" \
		-o inventory
	@$(PYTHON) tools/native-island-gaps.py --write-doc docs/systems/CLASS_REGISTRATION.md

class-ctor-base:


gap-heads:
	@$(PYTHON) tools/gap-heads.py --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" \
		-o inventory
	@$(PYTHON) tools/gap-heads.py --write-doc docs/SYMBOLS.md
	@$(PYTHON) tools/class-ctor-base.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" \
		-o inventory
	@$(PYTHON) tools/class-ctor-base.py --write-doc docs/systems/CLASS_REGISTRATION.md

native-unreachable:
	@$(PYTHON) tools/native-unreachable.py --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" \
		-o inventory/native_unreachable.csv
	@$(PYTHON) tools/native-unreachable.py --write-doc docs/systems/CLASS_REGISTRATION.md

path-literals:
	@$(PYTHON) tools/path-literals.py --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" \
		-o inventory/path_literals.csv
	@$(PYTHON) tools/path-literals.py --write-doc docs/systems/CHECKPOINTS.md

save-path-compose:
	@$(PYTHON) tools/save-path-compose.py --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" \
		--dump "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15" -o inventory/save_path_compose.csv
	@$(PYTHON) tools/save-path-compose.py --write-doc docs/systems/CHECKPOINTS.md

hud-messages:
	@test -d "$(WORK)/UnrealScript" || { echo "hud-messages: run the extraction first (tools/pkg-script-text.py --all)" >&2; exit 2; }
	@$(PYTHON) tools/hud-messages.py --src "$(WORK)/UnrealScript"

# PLAN 7.3's other variable: which font the console's input line is drawn in. Reads the packages, so no boot.
hud-console-font:
	@test -d "$(SG1_DUMP)" || { echo "hud-console-font: SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/hud-console-font.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15" \
		--text-height $(or $(TEXT_HEIGHT),30) -o inventory
	@echo "wrote inventory/hud_console_font.csv"

# PLAN 4.5's input: which functions belong to which module, and an address list per module for the exporter.
module-split:
	@$(PYTHON) tools/module-split.py --plan inventory/module_export_plan.csv
	@echo "wrote inventory/function_modules.csv and inventory/module_export_plan.csv"

# PLAN 4.5: one address list per module for `ExportAt.java @<file>`. Derived work, so it lands in $(WORK);
# the plan artifact prices the pass (an address list is a run of 1.04 functions, not a region).
module-lists:
	@$(PYTHON) tools/module-split.py --plan inventory/module_export_plan.csv --lists "$(WORK)/module-lists"
	@echo "wrote $(WORK)/module-lists/<module>.txt -- the union the exporter takes, from the same plan"

# PLAN 4.8: what the 6,063 exported bodies are -- their section, their direct call fan-in, whether a
# vtable holds them, and what their literals say. Reads the export `export-module.sh` leaves under
# $(WORK) plus the image, so it is not part of `make ci`; its `--check` is, and it needs no dump.
# PLAN 4.8: read one module's exported bodies -- the translation unit each asserts, its literals, its
# callee modules and its vtable slots. Needs the export but not the image; its `--check` is in `make ci`.
body-name:
	@test -d "$(WORK)/module-export/Engine" || { echo "no export under $(WORK)/module-export -- run the exporter first"; exit 2; }
	@$(PYTHON) tools/body-name.py --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" \
		-o inventory/body_names.csv --write-doc docs/NAMING.md --write-overrides

library-bodies:
	@test -f "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" || { \
		echo "no default.xbe under $(SG1_DUMP) -- export SG1_DUMP to the dump's parent directory"; exit 2; }
	@$(PYTHON) tools/library-bodies.py \
		"$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" \
		-o inventory/library_bodies.csv --write-doc docs/LIBRARIES.md

body-read:
	@test -d "$(WORK)/module-export/D3DDrv" || { echo "no export under $(WORK)/module-export -- run the exporter first"; exit 2; }
	@$(PYTHON) tools/body-read.py --module D3DDrv --root "$(WORK)/module-export" \
		-o inventory/d3ddrv_bodies.csv --write-doc docs/systems/RENDERER.md
	@$(PYTHON) tools/body-read.py --module XboxDrv --root "$(WORK)/module-export" \
		-o inventory/xboxdrv_bodies.csv --write-doc docs/systems/XBOX_DRIVER.md

class-ctors:
	@test -f "$(GAME_DIR)/default.xbe" || { echo "no default.xbe under $(GAME_DIR)"; exit 2; }
	@$(PYTHON) tools/class-ctors.py "$(GAME_DIR)/default.xbe" -o inventory --apply --fix-stale
	@$(PYTHON) tools/native-summary.py --symbols symbols/xbox_functions.csv --overrides symbols/xbe_overrides.csv -o inventory/
	@$(PYTHON) tools/make-symbols.py $(if $(SG1_DUMP),--xbe "$(GAME_DIR)/default.xbe") -o symbols
	@echo "wrote inventory/class_constructors.csv and the names it earned"

class-ctor-receivers:
	@test -f "$(GAME_DIR)/default.xbe" || { echo "no default.xbe under $(GAME_DIR)"; exit 2; }
	@$(PYTHON) tools/class-ctors.py "$(GAME_DIR)/default.xbe" --receivers
	@echo "wrote inventory/class_ctor_receivers.csv"

class-table-parents:
	@test -f "$(GAME_DIR)/default.xbe" || { echo "no default.xbe under $(GAME_DIR)"; exit 2; }
	@$(PYTHON) tools/class-table-parents.py "$(GAME_DIR)/default.xbe" --csv inventory/class_table_parents.csv
	@echo "wrote inventory/class_table_parents.csv"

module-census:
	@test -f "$(GAME_DIR)/default.xbe" || { echo "no default.xbe under $(GAME_DIR)"; exit 2; }
	@test -d "$(WORK)/module-export" || { echo "no export under $(WORK)/module-export -- run the exporter first (docs/MODULE_SPLIT.md)"; exit 2; }
	@$(PYTHON) tools/module-export-census.py --root "$(WORK)/module-export" --xbe "$(GAME_DIR)/default.xbe" \
		-o inventory/module_export_census.csv --write-doc docs/MODULE_CENSUS.md

# PLAN 4.5: which translation unit each unattributed function belongs to. Address locality, measured against
# held-out asserts at 89.9% (docs/MODULE_ATTRIBUTION.md). Reads the image only; no Ghidra, no boot. A
# `--holdout` run scores the rules and writes nothing: the artifact is the full-seed run.
module-attribution:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }
	@$(PYTHON) tools/module-attribution.py \
		--xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory
	@echo "wrote inventory/function_module_attribution.csv"

# PLAN 3.6: why the block locator misses, measured instead of guessed (the question docs/CLASS_DEFAULTS.md left open).
defaults-misses:
	@$(PYTHON) tools/class-defaults.py --misses "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" -o inventory
	@echo "wrote inventory/class_defaults_misses.csv"

# The values the defaults renderer refuses, reported as shape rows rather than values (PLAN 3.5, U18).
defaults-residue:
	@$(PYTHON) tools/defaults-residue.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" --csv inventory/defaults_residue.csv
	@echo "wrote inventory/defaults_residue.csv"

# A delegate's default is two compact indices -- an object reference and the bound function's name -- not a
# string (PLAN 3.5, U18). 39 of the dump's 42 values are the class binding a handler it declares to itself.
delegate-defaults:
	@$(PYTHON) tools/delegate-defaults.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" --csv inventory/delegate_defaults.csv
	@echo "wrote inventory/delegate_defaults.csv"

# Where each delegate tag sits in its block, and whether its value is a run of streamed record units rather than a
# value at all (PLAN 3.5, U18). Width separates the 39 that decode from the three residues.
defaults-blockstart:
	@$(PYTHON) tools/defaults-blockstart.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" --csv inventory/delegate_blockstart.csv
	@echo "wrote inventory/delegate_blockstart.csv"

# Every located block start, asked the same question the delegate sweep asked its three residues: does the first value
# tile as whole streamed record units, and does the same grammar started 1-4 bytes later tile just as often? A test
# only calibrated against a control can say a start sits inside the record array (PLAN 3.5, U18).
defaults-blockstart-census:
	@$(PYTHON) tools/defaults-blockstart.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" --census --census-csv inventory/defaults_blockstart_census.csv
	@echo "wrote inventory/defaults_blockstart_census.csv"


# Which vtable slot of a property class serialises a value, and what a `delegate`'s own serialiser writes:
# `+0xa0` is the reader (the array classes dispatch it on their `Inner`), and `DelegateProperty`'s calls the
# archive's object operator then its name operator, so the value is `{object, FName}` (PLAN 3.5, U18).
property-serialisers:
	@$(PYTHON) tools/property-serialisers.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" -o inventory/property_serialisers.csv
	@echo "wrote inventory/property_serialisers.csv"
# The state bodies are not only in an extracted tree: each class ships its own `ScriptText`, and a `state` block
# is part of it. This reads the AI controllers' states, labels, overrides, gotos and sleeps straight out of the
# packages (PLAN 3.10, docs/systems/AI.md).
ai-states:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }; \
	$(PYTHON) tools/ai-states.py \
		--system "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" \
		-o inventory/ai_states.csv --write-doc docs/systems/AI.md

# A state's own statements and the handlers it overrides are different behaviour: the first is what the state
# runs, the second is code the engine calls while it is active. This walks a body as a statement tree and keeps
# kinds and callee names only -- never the code -- so the read is repeatable without publishing script (PLAN 3.10).
ai-state-body:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }; \
	$(PYTHON) tools/ai-state-body.py \
		--system "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" \
		-o inventory/ai_state_bodies.csv --write-doc docs/systems/AI.md

# The text is a floor on the source, not on the machine: a state whose body the text never declares is still a
# `UState` export, and its body is the `Function` exports its `Outer` names (PLAN 3.10, docs/systems/AI.md).
# A `GotoState` call is a byte in a payload: the target is a name-table index and the label a second one. This
# reads every site out of both export kinds -- a `Function` payload and a `State` payload, the latter anchored on
# its 22-byte record by tools/state-code.py -- so the text census above and the build's own calls can be quoted
# side by side, including the calls a `ScriptText` cannot name because their argument is an expression (PLAN 3.10).
state-entry:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }; \
	$(PYTHON) tools/state-entry.py \
		--system "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" \
		-o inventory/state_entry.csv --write-doc docs/systems/AI.md

# A `Goto('Label')` is a `Jump` whose operand is an offset into the object's script *as the loader widens it*, so a
# file-space reading of it lands nowhere. This tests all four readings over the whole corpus and counts the two
# label tokens the build never emits; `--cross-check` holds its census to inventory/jump_graph.csv (PLAN 3.7,
# docs/BYTECODE.md).
jump-census:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }; \
	$(PYTHON) tools/jump-census.py \
		--system "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" \
		-o inventory/jump_census.csv --write-doc docs/BYTECODE.md

# A jump operand is an offset into the buffer the loader *widened*: every index operand is four bytes there and the
# operand is written in that space, so the graph is computable from the file (PLAN 3.7, docs/BYTECODE.md).
jump-graph:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }; \
	$(PYTHON) tools/jump-graph.py \
		--system "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" \
		-o inventory/jump_graph.csv --write-doc docs/BYTECODE.md

# The graph's first consumer: an `if`/`else` is `JumpIfNot <else>` + then-arm + `Jump <end>`, so the statement in
# front of a target says whether the arm has an else (PLAN 3.7, docs/BYTECODE.md).
jump-branches:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }; \
	$(PYTHON) tools/jump-branches.py \
		--system "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" \
		-o inventory/jump_branches.csv --write-doc docs/BYTECODE.md

# The other side of the branch census: the live `ScriptText`'s `else` per class, the `&&`/`||` the bytecode cannot
# name, and the one-`JumpIfNot`-per-condition-term model (PLAN 3.7, docs/BYTECODE.md).
state-code:
	$(PYTHON) tools/state-code.py \
		--system $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System \
		-o inventory/state_code.csv --write-doc docs/systems/AI.md

# The state machine's native half: `GotoState`, `Goto`, `IsInState`, `GetStateName`, the state setter and the
# label lookup they share, read out of `default.xbe` body by body with the instruction that carries each claim
# (docs/systems/STATE_NATIVES.md). The corpus side is `make state-entry`.
state-natives:
	@test -f "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" || { echo "default.xbe not found under $(SG1_DUMP)"; exit 2; }; \
	$(PYTHON) tools/state-natives.py \
		--xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" \
		-o inventory/state_natives.csv --write-doc docs/systems/STATE_NATIVES.md

# The name reserve the three state slots are read from (docs/systems/STATE_NATIVES.md, *The names*). The append
# routine's callers are the seed; `--verify` re-reads all 325 rows, `--check` is the dump-free half in `make ci`.
gname-seed:
	@test -f "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" || { echo "default.xbe not found under $(SG1_DUMP)"; exit 2; }; \
	$(PYTHON) tools/gname-seed.py \
		--xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" \
		-o inventory/gname_seed.csv --write-doc docs/systems/STATE_NATIVES.md

# The members the image names, the 22-byte record's field order and the `0x2b2` sites
# (docs/systems/STATE_NATIVES.md, *The members*). `--verify` re-reads every row from the image.
state-members:
	@test -f "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" || { echo "default.xbe not found under $(SG1_DUMP)"; exit 2; }; \
	$(PYTHON) tools/state-members.py \
		--xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" \
		-o inventory/state_members.csv --write-doc docs/systems/STATE_NATIVES.md

# `--functions` writes the per-function artifact in the same read: the class columns are its sums, and
# `make ci` holds the two files to each other with `--check-functions` and no dump.
text-branches:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }; \
	$(PYTHON) tools/text-branches.py \
		--system "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" \
		--functions -o inventory/text_branches.csv \
		--functions-out inventory/text_branch_functions.csv \
		--write-doc docs/BYTECODE.md

# One row per `continue` statement, with the then-block form the landing rules read and the construct that holds
# it -- the artifact that names the sites `inventory/text_branch_functions.csv` only counts.
continue-sites:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }; \
	$(PYTHON) tools/text-branches.py \
		--system "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" \
		--continue-sites --continue-out inventory/continue_sites.csv

# One row per `break` statement, with the loop or `switch` it leaves and -- for a switch -- whether it is its
# arm's last statement or one the arm carries further code after (`inventory/switch_arms.csv`'s
# `interior_break` column is the same reading on the compiled side).
break-sites:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }; \
	$(PYTHON) tools/text-branches.py \
		--system "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" \
		--break-sites --break-out inventory/break_sites.csv

state-exports:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }; \
	$(PYTHON) tools/state-exports.py \
		--system "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" \
		-o inventory/state_exports.csv --write-doc docs/systems/AI.md

# A seat is a default property value, not behaviour, so this reads the emitter's tree rather than a boot: the
# two arrays are declared once on `StargateVehicle` and tile one tagged struct per slot.
vehicle-seats:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }; \
	$(PYTHON) tools/vehicle-seats.py \
		--system "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" \
		-o inventory/vehicle_seats.csv --write-doc docs/systems/VEHICLES.md

# A pawn's voice pack is a default property value, not a mission setting, so this reads the emitter's tree for
# every class under `StargatePawn` and joins it with the map actor table (docs/systems/AUDIO.md).
voice-packs:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }; \
	$(PYTHON) tools/voice-packs.py \
		--system "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" \
		-o inventory/voice_packs.csv --write-doc docs/systems/AUDIO.md

# A pack sets one default property, `VoiceSets`; this reads that array (the question `AUDIO.md` left open).
voice-sets:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }; \
	$(PYTHON) tools/voice-sets.py \
		--system "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" \
		-o inventory/voice_sets.csv --write-doc docs/systems/AUDIO.md

# A `VoiceSet` is an ordinary object, so its block starts at byte 0: `VDesc`, `VSounds`, `VSoundsDesc`. This
# reads the per-sound `VoiceDesc` elements (the question `AUDIO.md` still had open after `voice-sets`).
voice-descs:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }; \
	$(PYTHON) tools/voice-descs.py \
		--system "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" \
		-o inventory/voice_descs.csv --write-doc docs/systems/AUDIO.md

# A weapon names a bullet and the bullet names the shot: the reference graph the defaults block carries, read
# with the target classified by its own super chain (docs/systems/WEAPONS.md).
weapon-links:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }; \
	$(PYTHON) tools/weapon-links.py \
		--system "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" \
		-o inventory/weapon_links.csv --effective-out inventory/weapon_effective.csv \
		--write-doc docs/systems/WEAPONS.md

# A setting is not a value: this resolves each firing-chain hop through the super chain. It reads the
# settings table rather than the packages, so it needs no dump -- `make weapon-links` reads the dump.
weapon-effective:
	@$(PYTHON) tools/weapon-links.py --from-csv inventory/weapon_links.csv \
		--effective-out inventory/weapon_effective.csv --write-doc docs/systems/WEAPONS.md

# The opcodes above 0x5f call natives by slot; --native-calls reads every site against the caller's
# own declaration chain (docs/BYTECODE.md, "The opcodes above 0x5f are native calls").
native-opcodes:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }; \
	$(PYTHON) tools/uscript-dis.py --native-calls \
		"$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" -o inventory
	@echo "  class-table-parents  name a class table from the callers of the function that installs it"
	@echo "  class-table-residual  what a registration call pushes, and what slots 19/20 hold (needs the dump)"
	@echo "  vcall-dispatch  every .text site that dispatches slots 19/20 (needs the dump)"
	@echo "  vcall-dispatch-doc  render docs/NATIVE_CLASS_TREE.md's census block from the committed artifact"
	@echo "  vcall-receiver-doc  render the page's hit and origin blocks from the committed receiver artifact"
	@echo "  vcall-field-owner-doc  render the page's offset and base-origin blocks (no dump)"
	@echo "  vcall-provenance  what the object at each slot-19/20 site is (needs the dump)"
	@echo "  vcall-provenance-doc  render the page's provenance block (no dump)"
	@echo "  class-tree-docs  render the six class-tree tables from their committed artifacts (no dump)"
	@echo "  class-tree-vintages  rewrite the class map's named-each-revision CSV from git history"
	@echo "  vcall-field-owner  which field holds the object at each of those sites (needs the dump)"
	@echo "  field-objects  which class holds a live object at each of those offsets (needs a boot and PORT)"
	@echo "  live-class-tables  table_va,class,objects from the guest objects at the title (needs a boot and PORT)"
	@echo "  live-class-tables-m00  the same read with M00 loaded (needs a boot and PORT)"
	@echo "  class-scripttext-ref  the class record third field, resolved as a ScriptText export reference"
	@echo "  native-vtable  how long a native vtable really is, which rule carries it, who mentions it and what it shares (dump)"

# U8's two residuals (docs/NATIVE_CLASS_TREE.md): every registration call's argument list, and what slots 19/20
# hold in all 492 class tables. Needs the image; both artifacts are addresses and counts, no game data.
class-table-residual:
	@test -f "$(GAME_DIR)/default.xbe" || { echo "no default.xbe under $(GAME_DIR)"; exit 2; }
	@$(PYTHON) tools/class-table-residual.py sites --xbe "$(GAME_DIR)/default.xbe" -o inventory/registration_arguments.csv
	@$(PYTHON) tools/class-table-residual.py slots --xbe "$(GAME_DIR)/default.xbe" -o inventory/class_table_slot_pairs.csv
	@echo "wrote inventory/registration_arguments.csv and inventory/class_table_slot_pairs.csv"

# U8's third residual (docs/NATIVE_CLASS_TREE.md): which `.text` sites dispatch the two virtuals the Actor tables
# install. Pure decode of the image; the artifact is addresses and counts, no game data.
vcall-dispatch:
	@test -f "$(GAME_DIR)/default.xbe" || { echo "no default.xbe under $(GAME_DIR)"; exit 2; }
	@$(PYTHON) tools/vcall-dispatch.py --xbe "$(GAME_DIR)/default.xbe" -o inventory/vcall_dispatch_sites.csv
	@echo "wrote inventory/vcall_dispatch_sites.csv"

# The page's tables are generated from the committed artifacts, and `make ci` runs the three `--check-doc`
# gates beside them: a number on the page that an artifact can still answer is never hand-typed twice.
vcall-dispatch-doc:
	@$(PYTHON) tools/vcall-dispatch.py --write-doc
	@echo "rendered the census block in docs/NATIVE_CLASS_TREE.md"

vcall-receiver-doc:
	@$(PYTHON) tools/vcall-receiver.py --write-doc
	@echo "rendered the hit and origin blocks in docs/NATIVE_CLASS_TREE.md"

# U8's receiver half: what the object at each site *is*, one hop past its origin (docs/NATIVE_CLASS_TREE.md).
vcall-provenance:
	@test -f "$(GAME_DIR)/default.xbe" || { echo "no default.xbe under $(GAME_DIR)"; exit 2; }
	@$(PYTHON) tools/vcall-provenance.py --xbe "$(GAME_DIR)/default.xbe" --out inventory/vcall_receiver_provenance.csv
	@echo "wrote inventory/vcall_receiver_provenance.csv"

vcall-provenance-doc:
	@$(PYTHON) tools/vcall-provenance.py --write-doc docs/NATIVE_CLASS_TREE.md
	@echo "rendered the provenance block in docs/NATIVE_CLASS_TREE.md"

vcall-field-owner-doc:
	@$(PYTHON) tools/vcall-field-owner.py --write-doc
	@echo "rendered the offset and base-origin blocks in docs/NATIVE_CLASS_TREE.md"

# U8's field half: which member load hands the pair its object, and which static route can name that
# object's class (docs/NATIVE_CLASS_TREE.md). Decode of the image only; the artifact is offsets and counts.
vcall-field-owner:
	@test -f "$(GAME_DIR)/default.xbe" || { echo "no default.xbe under $(GAME_DIR)"; exit 2; }
	@$(PYTHON) tools/vcall-field-owner.py --xbe "$(GAME_DIR)/default.xbe" -o inventory/vcall_field_owners.csv
	@echo "wrote inventory/vcall_field_owners.csv"

# The +0x220 helper's table (docs/NATIVE_CLASS_TREE.md, U8): a run of code pointers can span two
# classes, and only the install store shows the split. Pure decode of the image; the artifact is
# addresses and counts, no game data.
native-vtable:
	@test -f "$(GAME_DIR)/default.xbe" || { echo "no default.xbe under $(GAME_DIR)"; exit 2; }
	@$(PYTHON) tools/native-vtable.py "$(GAME_DIR)/default.xbe" --block -o inventory/native_vtable_merges.csv
	@echo "wrote inventory/native_vtable_merges.csv"
	@$(PYTHON) tools/native-vtable.py "$(GAME_DIR)/default.xbe" --reach -o inventory/native_vtable_reach.csv
	@echo "wrote inventory/native_vtable_reach.csv"
	@$(PYTHON) tools/native-vtable.py "$(GAME_DIR)/default.xbe" --share -o inventory/native_vtable_shared.csv
	@echo "wrote inventory/native_vtable_shared.csv"

# U8's layout half: which class holds a live object at each of the six field offsets, read from a booted guest
# (docs/NATIVE_CLASS_TREE.md). It needs a run and that run's GDB stub, so it is not part of `make ci`.
field-objects:
	@test -n "$(PORT)" || { echo "set PORT to the guest's GDB stub (tools/xemu/drive.py --gdb=PORT --linger=SECS)"; exit 2; }
	@test -f "$(GAME_DIR)/default.xbe" || { echo "no default.xbe under $(GAME_DIR)"; exit 2; }
	@$(PYTHON) tools/xemu/field-objects.py --port $(PORT) --xbe "$(GAME_DIR)/default.xbe" \
		--from-csv inventory/vcall_field_owners.csv --csv inventory/field_object_owners.csv
	@echo "wrote inventory/field_object_owners.csv"

# U8's naming half, and the read later live tools quote: `table_va,class,objects` from the guest's own objects,
# taken at the title screen (`live-class-tables`) and with M00 loaded (`live-class-tables-m00`, the larger world
# that scored the same verdicts). Both are boot-side reads -- `tools/xemu/class-tables-live.py` needs a running
# guest with a GDB stub -- so neither target is part of `make ci`.
live-class-tables:
	@test -n "$(PORT)" || { echo "set PORT to the guest's GDB stub (tools/xemu/drive.py --gdb=PORT --linger=SECS)"; exit 2; }
	@test -f "$(GAME_DIR)/default.xbe" || { echo "no default.xbe under $(GAME_DIR)"; exit 2; }
	@$(PYTHON) tools/xemu/class-tables-live.py --port $(PORT) --xbe "$(GAME_DIR)/default.xbe" \
		--csv inventory/live_class_tables.csv
	@echo "wrote inventory/live_class_tables.csv"

live-class-tables-m00:
	@test -n "$(PORT)" || { echo "set PORT to the guest's GDB stub (tools/xemu/drive.py --gdb=PORT --linger=SECS)"; exit 2; }
	@test -f "$(GAME_DIR)/default.xbe" || { echo "no default.xbe under $(GAME_DIR)"; exit 2; }
	@$(PYTHON) tools/xemu/class-tables-live.py --port $(PORT) --xbe "$(GAME_DIR)/default.xbe" \
		--csv inventory/live_class_tables_m00.csv
	@echo "wrote inventory/live_class_tables_m00.csv"

# `UStruct::Serialize`'s third field, resolved through the archive's object-reference method rather than by width
# (docs/NATIVE_VM.md, *The prefix's third field is a ScriptText export*). Reads the packages; no boot.
class-scripttext-ref:
	python3 tools/class-scripttext-ref.py --dump $(SG1_DUMP) --sweep -o inventory
	@python3 tools/class-scripttext-ref.py --report

# The array head the writer's rule finds (after sixteen zero bytes) as the bound on the located block start
# (docs/NATIVE_VM.md, *The array's head sits after the sixteen zero bytes*). Reads the packages; no boot.
class-record-bound:
	python3 tools/class-record-bound.py --dump $(SG1_DUMP) --sweep -o inventory
	@python3 tools/class-record-bound.py --report

class-record-room:
	python3 tools/class-record-room.py --dump $(SG1_DUMP) --sweep -o inventory
	@python3 tools/class-record-room.py --report

class-tail-units:
	python3 tools/class-tail-units.py --dump $(SG1_DUMP) --sweep -o inventory
	@python3 tools/class-tail-units.py --report
	@python3 tools/class-tail-units.py --dump $(SG1_DUMP) --join

class-tail-run:
	python3 tools/class-tail-run.py --dump $(SG1_DUMP) --sweep -o inventory
	@python3 tools/class-tail-run.py --report

class-record-overshoot:
	python3 tools/class-record-overshoot.py --sweep -o inventory
	@python3 tools/class-record-overshoot.py --report

# The defaults stream read from the located block start: the one witness left on the rows whose array
# overshoots it and whose head census is silent (`docs/NATIVE_VM.md`, *The defaults stream closes on the
# block start*). The third mode reads the same stream at every offset inside a short row's trailer, which is
# how the three rows that stop 41-59 bytes short were settled. Needs the dump; `--check` is synthetic.
class-overshoot-stream:
	python3 tools/class-overshoot-stream.py --dump $(SG1_DUMP) --sweep -o inventory
	python3 tools/class-overshoot-stream.py --dump $(SG1_DUMP) --corpus -o inventory
	python3 tools/class-overshoot-stream.py --dump $(SG1_DUMP) --trailer 59 -o inventory
	@python3 tools/class-overshoot-stream.py --report
	@python3 tools/class-overshoot-stream.py --report-corpus
	@python3 tools/class-overshoot-stream.py --report-trailer

class-tail:
	python3 tools/class-tail.py $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System --sweep -o inventory

# The class record's prefix: `UStruct::Serialize`'s field order applied to the stream, scored against the
# package's own export table (`docs/NATIVE_VM.md`, *The class record's prefix*).
class-record-fields:
	python3 tools/class-record-fields.py --dump $(SG1_DUMP) --sweep -o inventory
	@python3 tools/class-record-fields.py --report

class-record-middle:
	python3 tools/class-record-middle.py --dump $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15 --sweep -o inventory
	@python3 tools/class-record-middle.py --report

# Whether the stride-9 record array has a head: what ends in front of its run, against the chance rate of the same
# test at every other byte of the same window (`docs/NATIVE_VM.md`, *The run has no head*).
class-record-run:
	python3 tools/class-record-run.py --dump $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15 --sweep -o inventory
	@python3 tools/class-record-run.py --report

class-record-group-anchor:
	python3 tools/class-record-group-anchor.py --dump $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15 --sweep -o inventory
	@python3 tools/class-record-group-anchor.py --report

# The same record read from the other end: the front's field list, then the array at the front's end, then the
# closing group at the array's end -- no anchor on the tail, so the classes whose group the tail misplaces can be
# read (`docs/NATIVE_VM.md`, *The record closes from the prefix's end*).
class-record-chain:
	python3 tools/class-record-chain.py --dump $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15 --sweep -o inventory
	@python3 tools/class-record-chain.py --report

# The record's fourth front field is the script's expanded size: walk the stored stream with the opcode table and
# add a four-byte slot for every compact operand -- the identity `UStruct::Serialize`'s reserve of `11/8 + 4`
# bounds (`docs/NATIVE_VM.md`, *The stored script is the executed script, with its references compact*).
class-script-expand:
	python3 tools/class-script-expand.py --dump $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15 --sweep -o inventory
	@python3 tools/class-script-expand.py --report

# Whether the stride-9 record array's body continues behind the run, and whether a count sits at the end of
# it: the walk at the writer's own element widths, against the same walk aimed one byte off
# (`docs/NATIVE_VM.md`, *The walk back continues the record's own widths*).
class-record-walkback:
	python3 tools/class-record-walkback.py --dump $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15 --sweep -o inventory
	@python3 tools/class-record-walkback.py --report

# Where the record's 12-byte-record array sits and what follows it: the head at the position `UClass::Serialize`
# gives it, the trailing name arrays the version gates, and the residue before the defaults
# (`docs/NATIVE_VM.md`, *The array's count is its own first field*).
class-record-array:
	python3 tools/class-record-array.py --dump $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15 --sweep -o inventory
	@python3 tools/class-record-array.py --report

class-record-array-head:
	python3 tools/class-record-array-head.py --dump $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15 --sweep -o inventory
	@python3 tools/class-record-array-head.py --report

class-record-array-search:
	python3 tools/class-record-array-search.py --dump $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15 --sweep -o inventory
	@python3 tools/class-record-array-search.py --report

class-record-array-blind:
	python3 tools/class-record-array-blind.py --dump $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15 --sweep -o inventory
	@python3 tools/class-record-array-blind.py --report

class-record-element-fields:
	python3 tools/class-record-element-fields.py --dump $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15 --sweep -o inventory
	@python3 tools/class-record-element-fields.py --report

class-record-element:
	python3 tools/class-record-element.py --dump $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15 --sweep -o inventory
	@python3 tools/class-record-element.py --report

class-member-map:
	python3 tools/class-member-map.py --xbe $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe -o inventory
	python3 tools/class-member-map.py --xbe $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe --targets -o inventory
	@python3 tools/class-member-map.py --report

member-access-census:
	python3 tools/member-access-census.py --xbe $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe \
		--disp 0x4b8 --disp 0x4c4 --disp 0x4d0 --disp 0x4e8 --disp 0x4f4 --disp 0x500 --disp 0x514 -o inventory
	python3 tools/member-access-census.py --xbe $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe \
		--disp 0x4b8 --disp 0x4c4 --disp 0x4d0 --disp 0x4e8 --disp 0x4f4 --disp 0x500 --disp 0x514 --report

class-array-head:
	python3 tools/member-access-census.py --xbe $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe \
		--disp 0x4c4 --disp 0x4c8 --disp 0x4cc -o inventory --artifact class_array_head_census.csv
	@python3 tools/member-access-census.py --xbe $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe \
		--disp 0x4c4 --disp 0x4c8 --disp 0x4cc --report

class-config-pair:
	python3 tools/member-access-census.py --xbe $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe \
		--disp 0x4b0 --disp 0x4b4 -o inventory --artifact class_config_pair_census.csv
	@python3 tools/member-access-census.py --xbe $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe \
		--disp 0x4b0 --disp 0x4b4 --report

member-assert-names:
	python3 tools/member-assert-names.py --xbe $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe -o inventory
	@python3 tools/member-assert-names.py --xbe $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe --report

class-record-tail:
	python3 tools/class-record-tail.py --dump $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15 --sweep -o inventory
	@python3 tools/class-record-tail.py --report

class-record-gap:
	python3 tools/class-record-gap.py --dump $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15 --sweep -o inventory
	@python3 tools/class-record-gap.py --report

class-record-order:
	python3 tools/class-record-order.py --dump $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15 --sweep -o inventory
	@python3 tools/class-record-order.py --report

class-record-gap-front:
	python3 tools/class-record-order.py --dump $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15 --gap-sweep -o inventory
	@python3 tools/class-record-order.py --gap-report

class-record-open-front:
	python3 tools/class-record-open-front.py --dump $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15 --sweep -o inventory
	@python3 tools/class-record-open-front.py --report

class-record-open-tail:
	python3 tools/class-record-open-tail.py --dump $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15 --sweep -o inventory
	@python3 tools/class-record-open-tail.py --report

class-record-no-shape:
	python3 tools/class-record-no-shape.py --dump $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15 --sweep -o inventory
	@python3 tools/class-record-no-shape.py --report

class-blockstart-guard:
	python3 tools/class-blockstart-guard.py --dump $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15 --sweep -o inventory
	@python3 tools/class-blockstart-guard.py --report

class-group-stop:
	python3 tools/class-group-stop.py --dump $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15 --sweep -o inventory
	@python3 tools/class-group-stop.py --report

class-group-after-scan:
	python3 tools/class-group-after-scan.py --dump $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15 --sweep -o inventory
	@python3 tools/class-group-after-scan.py --report

class-defaults-moved:
	python3 tools/class-defaults-moved.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" --sweep -o inventory
	@python3 tools/class-defaults-moved.py --report

class-defaults-silent:
	python3 tools/class-defaults-silent.py --dump $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15 --sweep -o inventory
	@python3 tools/class-defaults-silent.py --report

class-defaults-single:
	python3 tools/class-defaults-silent.py --dump $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15 --gained -o inventory   # writes inventory/class_defaults_single.csv
	@python3 tools/class-defaults-silent.py --report-gained
class-defaults-promoted:
	python3 tools/class-defaults-promoted.py $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System --sweep -o inventory
	@python3 tools/class-defaults-promoted.py --report
class-defaults-contradictions:
	python3 tools/class-defaults-contradictions.py $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15 --sweep -o inventory
	@python3 tools/class-defaults-contradictions.py --report
class-defaults-nostream:
	python3 tools/class-defaults-nostream.py $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System --sweep -o inventory
	@python3 tools/class-defaults-nostream.py --report
class-defaults-recordend:
	python3 tools/class-defaults-recordend.py $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System --sweep -o inventory
	@python3 tools/class-defaults-recordend.py --report

# The chooser's published block start against the record's own closing group. The two walks share no grammar -- one
# scans for a tag stream the class declares, the other reads the front, the array and the four-field group -- so a
# start that is both is witnessed twice. No dump: it joins the two committed artifacts, which is what lets `make ci`
# hold it (`docs/CLASS_DEFAULTS.md`, *The record's group end is the chooser's second witness*).
class-defaults-chain-join:
	python3 tools/class-defaults-chain-join.py --sweep -o inventory
	@python3 tools/class-defaults-chain-join.py --report
class-record-front:
	python3 tools/class-record-front.py --dump $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15 --sweep -o inventory
	@python3 tools/class-record-front.py --report
	python3 tools/class-record-front.py --dump $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15 --grammar -o inventory --lines "$(WORK)/scripts-all"
	@python3 tools/class-record-front.py --fields-report --lines "$(WORK)/scripts-all"

state-mask-readers:
	python3 tools/state-mask-readers.py --xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" \
		-o inventory/state_mask_readers.csv
	@python3 tools/state-mask-readers.py --report

state-mask-population:
	python3 tools/state-mask-population.py --dump $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15 -o inventory
	@python3 tools/state-mask-population.py --report

# The `ignores` clause as the mask's label table: a state may write `ignores Trigger, Timer;` and the compiler
# clears exactly those positions, so the shipped text is a labelled index space for a mask whose own table
# (`FuncMap`) arrives at version 160 and this build is 130. Ten positions named by implication, four co-ignored
# name-sets published as groups, and the other mask (`ProbeMask` against what a state declares) naming one of
# them independently. Reads the class text and two committed CSVs; no dump, no boot (docs/NATIVE_VM.md).
state-mask-labels:
	python3 tools/state-mask-labels.py --lines "$(WORK)/scripts-all" -o inventory --write-doc docs/NATIVE_VM.md
	@python3 tools/state-mask-labels.py --report

archive-slots:
	python3 tools/archive-slots.py --image $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe -o inventory
	@python3 tools/archive-slots.py --report

record-writer-calls:
	python3 tools/record-writer-calls.py --image $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe -o inventory
	@python3 tools/record-writer-calls.py --report

# Who calls the XDK audio entry points, and how each caller body is itself reached (PLAN 4.9)
xdk-entry-callers:
	@$(PYTHON) tools/xdk-entry-callers.py --image $(GAME_DIR)/default.xbe -o inventory
	@$(PYTHON) tools/xdk-entry-callers.py --report

xboxaudio-chain:
	@$(PYTHON) tools/xboxaudio-chain.py --image "$(GAME_DIR)/default.xbe" -o inventory
	@echo "wrote inventory/xboxaudio_chain.csv"
	@echo "  --check validates it without the dump (tool-check-contract)"

# U34's typing half, step one: the receiver census the audio module's slot-31 sites never had. The pair's
# instrument (U8) reads a displacement's register; here it reads the census's own `call [reg+0x7c]` rows.
audio-slot-receivers:
	@$(PYTHON) tools/vcall-receiver.py --xbe "$(GAME_DIR)/default.xbe" \
		--from-census inventory/xboxaudio_chain.csv --census-kind slot31 \
		-o inventory/audio_slot_receivers.csv
	@echo "wrote inventory/audio_slot_receivers.csv"

# ...step two: what each receiver types to. The class whose table holds the body, its own slot 31, and
# whether that slot is the device body (docs/systems/AUDIO.md, U34).
audio-slot-typing:
	@$(PYTHON) tools/audio-slot-typing.py --xbe "$(GAME_DIR)/default.xbe" -o inventory/audio_slot_typing.csv
	@echo "wrote inventory/audio_slot_typing.csv"
	@echo "  --check validates it without the dump (tool-check-contract)"

# The creation side of U34: the body that reads ini:Engine.Engine.AudioDevice, builds the subsystem into
# Engine.Audio (+0x34) and dispatches the device slot on it (docs/systems/AUDIO.md).
audio-engine-init:
	@$(PYTHON) tools/audio-engine-init.py --xbe "$(GAME_DIR)/default.xbe" \
		--ini "$(GAME_DIR)/System/Default.ini" -o inventory/audio_engine_init.csv
	@echo "wrote inventory/audio_engine_init.csv"
	@echo "  --check validates it without the dump (tool-check-contract)"

# What the subsystem does once it exists: the per-frame pump at slot 34, the field tests that gate it,
# the streaming read path it drives, and the block of named counters the device body registers
# (docs/systems/AUDIO.md, U34).
audio-runtime:
	@$(PYTHON) tools/xboxaudio-runtime.py --image "$(GAME_DIR)/default.xbe" -o inventory/audio_runtime.csv
	@echo "wrote inventory/audio_runtime.csv"
	@echo "  --check validates it without the dump (tool-check-contract)"

# The voice-mode family: four 27-slot vtables, the static object each is installed in, and the device
# each mode's non-virtual DSoundInitialize opens (docs/systems/AUDIO.md).
xvoice-modes:
	@$(PYTHON) tools/xvoice-modes.py --xbe "$(GAME_DIR)/default.xbe" -o inventory/xvoice_mode_vtables.csv
	@echo "wrote inventory/xvoice_mode_vtables.csv"
	@echo "  --check validates it without the dump (tool-check-contract)"

# What the engine's counter block 0x007b5dd8 is: a stat registry whose initializers register, not
# increment (three bodies: renderer/game 145, D3D 59, audio 8).
stat-registry:
	@$(PYTHON) tools/stat-registry.py --xbe "$(GAME_DIR)/default.xbe" -o inventory/stat_registry.csv
	@echo "wrote inventory/stat_registry.csv"
	@echo "  --check validates it without the dump (tool-check-contract)"

stat-scope-uses:
	@$(PYTHON) tools/stat-scope-uses.py --xbe "$(GAME_DIR)/default.xbe" -o inventory/stat_scope_uses.csv
	@echo "wrote inventory/stat_scope_uses.csv"
	@echo "  --check validates it without the dump (tool-check-contract), --selftest the parser"

# The six animation natives' bodies and the one method the three playback executors share, read out of the
# image: PlayAnim, LoopAnim and TweenAnim differ only in the arguments they build, and SetAnimFrame,
# AnimBlendToAlpha and PlayLIPSincAnim reach the mesh instance directly (docs/systems/ANIMATION.md).
.PHONY: anim-natives
anim-natives:
	@$(PYTHON) tools/animation-natives.py --xbe "$(GAME_DIR)/default.xbe" -o inventory
	@echo "wrote inventory/animation_natives.csv"
	@echo "  --check validates it without the dump (tool-check-contract)"

# The animation completion pair's dispatch slots and their readers: AnimEnd is class-table slot 58 and
# LIPSincAnimEnd slot 59, and both reach script through the receiver's ProcessEvent (docs/systems/ANIMATION.md).
.PHONY: anim-events
anim-events:
	@$(PYTHON) tools/animation-events.py --xbe "$(GAME_DIR)/default.xbe" -o inventory
	@echo "wrote inventory/animation_event_sites.csv"
	@echo "  --check validates it without the dump (tool-check-contract)"



class-prefix:
	python3 tools/class-prefix.py $(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System --sweep -o inventory
	@python3 tools/class-prefix.py --report -o inventory

class-table-parent-edge:
	@$(PYTHON) tools/class-table-parent-edge.py "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe" \
		-o inventory

class-name-pair:
	@$(PYTHON) tools/class-table-name-pair.py -o inventory
	@$(PYTHON) tools/class-table-name-pair.py --report

# The tree half reads four committed inventories and nothing else -- no dump, no boot -- so the counts its
# page quotes are regenerated here and gated by `--check-doc` in `make ci` instead of being typed.
class-tree-edges:
	@$(PYTHON) tools/class-tree-edges.py --write-doc docs/NATIVE_CLASS_TREE.md
	@$(PYTHON) tools/class-tree-edges.py --check-doc docs/NATIVE_CLASS_TREE.md

# Two boots, one artifact: the title read and the M00 read, each scored against the literal names. Reads the
# committed CSVs only, so the tally on the page is regenerated and checked without the dump or a guest.
class-table-reconcile:
	@$(PYTHON) tools/class-table-reconcile.py --write-doc docs/NATIVE_CLASS_TREE.md
	@$(PYTHON) tools/class-table-reconcile.py --check-doc docs/NATIVE_CLASS_TREE.md

# The slot-19/20 thread's four generated blocks: the census, the receiver hits, the receiver origins and the
# field owners. Every one is rendered from its committed artifact, so the gate is `--check-doc` in `make ci`.
vcall-docs:
	@$(PYTHON) tools/vcall-dispatch.py --write-doc
	@$(PYTHON) tools/vcall-receiver.py --write-doc
	@$(PYTHON) tools/vcall-field-owner.py --write-doc
	@$(PYTHON) tools/vcall-dispatch.py --check-doc
	@$(PYTHON) tools/vcall-receiver.py --check-doc
	@$(PYTHON) tools/vcall-field-owner.py --check-doc


# The six tables the two class-tree pages hand-typed, rendered from the artifacts that own them:
# the 492-table census, the override counts, the live-heap offsets, the native vtable census, the
# merge census and the reach census. Reads inventory/ only -- no dump, no boot -- and --check-doc
# never writes, so `make ci` can run it.
class-tree-docs:
	@$(PYTHON) tools/class-tree-docs.py --write-doc
	@echo "rendered the six class-tree tables in docs/NATIVE_VM.md and docs/NATIVE_CLASS_TREE.md"

# The vintages the class map passed through: every revision at which a name arrived, read out of
# the artifact's own history, so a page written against an older count can say which tables it
# meant. Needs the clone's git history and nothing else; --check is the `ci` half and needs neither
# the history nor the dump.
class-tree-vintages:
	@$(PYTHON) tools/class-tree-vintages.py --git
	@echo "wrote inventory/class_tree_vintages.csv"
# A declaration without a body: the shape, the owner, and whether the build compiled a script for it.
text-stubs:
	@test -d "$(SG1_DUMP)" || { echo "SG1_DUMP not found: $(SG1_DUMP)"; exit 2; }; \
	$(PYTHON) tools/text-stubs.py \
		--system "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/System" \
		-o inventory/text_stubs.csv --write-doc docs/PACKAGE_SCRIPT_TEXT.md

# Do the 232 interface vtables' slots vote for a source file the way a class table's do? (U40's naming
# half, the population the 89 representative reads owe.) Reads the image and the committed CSVs and
# writes inventory/class_interface_tokens.csv. The block is generated from that CSV, no dump needed.
class-interface-tokens:
	@$(PYTHON) tools/class-interface-tokens.py $(if $(SG1_DUMP),--xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe") -o inventory
	@$(PYTHON) tools/class-interface-tokens.py --write-doc docs/systems/CLASS_REGISTRATION.md

class-interface-behaviour:
	@$(PYTHON) tools/class-interface-behaviour.py $(if $(SG1_DUMP),--xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe") -o inventory
	@$(PYTHON) tools/class-interface-behaviour.py --write-doc docs/systems/CLASS_REGISTRATION.md

# Which class builds an interface object: the store site -> containing body -> class-constructors join, and
# the 89 owed representatives read one slot at a time. Reads the image and the committed CSVs and writes
# inventory/class_interface_installers.csv and inventory/class_interface_rep_bodies.csv; both doc blocks are
# generated from those CSVs, no dump needed.
class-interface-installers:
	@$(PYTHON) tools/class-interface-installers.py $(if $(SG1_DUMP),--xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe") -o inventory
	@$(PYTHON) tools/class-interface-installers.py --write-doc docs/systems/CLASS_REGISTRATION.md

# Does the image carry RTTI for a class table? Reads vftable[-1] for all 724 tables as an MSVC
# RTTICompleteObjectLocator, with the image's four decorated names as the control, and writes
# inventory/class_interface_rtti.csv; the block is generated from that CSV, no dump needed.
class-interface-rtti:
	@$(PYTHON) tools/class-interface-rtti.py $(if $(SG1_DUMP),--xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe") -o inventory
	@$(PYTHON) tools/class-interface-rtti.py --write-doc docs/systems/CLASS_REGISTRATION.md

# Which interface table does a supplied library's symbol name? Votes the class of every slot body the
# xdk library match named, over all 724 tables, with the 492 class tables and the ctor-symbol labels as the
# controls; writes inventory/interface_lib_names.csv, and the block is generated from that CSV, no dump.
interface-lib-names:
	@$(PYTHON) tools/interface-lib-names.py $(if $(SG1_DUMP),--xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe") -o inventory
	@$(PYTHON) tools/interface-lib-names.py --write-doc docs/systems/CLASS_REGISTRATION.md

# The interface population's last residue: the 27 default bodies the owed representatives hold, classified
# by what they return, and the four tables the installers census found no body for, walked back to their
# own constructors. Reads the image and the committed CSVs and writes
# inventory/class_interface_default_bodies.csv and inventory/class_interface_nosite.csv; both blocks are
# generated from those CSVs, no dump needed.
class-interface-residue:
	@$(PYTHON) tools/class-interface-residue.py $(if $(SG1_DUMP),--xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe") -o inventory
	@$(PYTHON) tools/class-interface-residue.py --write-doc docs/systems/CLASS_REGISTRATION.md

# What a body says about the file it was compiled in: the assert path it references by address, the strings
# it references and the named bodies it calls. Reads the image and the committed CSVs and writes
# inventory/gap_body_files.csv; the page block is generated from that CSV, no dump needed.
gap-body-files:
	@$(PYTHON) tools/gap-body-files.py $(if $(SG1_DUMP),--xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe") -o inventory
	@$(PYTHON) tools/gap-body-files.py --write-doc docs/systems/CLASS_REGISTRATION.md

# The residue of the gap census, read as families: the .text-internal reference channel the census's
# "outside .text" pointer scan cannot see, the walker family, the global slot installs, and both controls
# (docs/systems/CLASS_REGISTRATION.md; U40). Writes inventory/gap_body_families.csv.
gap-body-families:
	@$(PYTHON) tools/gap-body-families.py $(if $(SG1_DUMP),--xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe") -o inventory
	@$(PYTHON) tools/gap-body-families.py --write-doc docs/systems/CLASS_REGISTRATION.md
	@echo "  --check validates it without the dump (tool-check-contract)"

# The add (U40): the names the family census derives, written into the published symbol map. A gap head has no row
# at all, so this is an insert; every existing line is copied verbatim. `--check-symbols` (in `make ci`) fails if a
# recorded name leaves the map, or if the map holds the address under another name or another size.
gap-body-names:
	@$(PYTHON) tools/gap-body-families.py --apply-symbols
	@$(MAKE) --no-print-directory symbols

# U40's slot channel read at the store: who installs each global function pointer, what the slot ships before
# the store, and what the stored body is (docs/systems/CLASS_REGISTRATION.md).
global-slot-stores:
	@$(PYTHON) tools/global-slot-stores.py $(if $(SG1_DUMP),--xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe") \
		--slots 0x005ccadc:0x005ccb34 --slots 0x00630e20:0x00630f2c -o inventory
	@$(PYTHON) tools/global-slot-stores.py --write-doc docs/systems/CLASS_REGISTRATION.md
	@echo "  --check validates it without the dump (tool-check-contract)"

# U40's last unnamed bodies: the three populations read at the body, one kind per population
# (docs/systems/CLASS_REGISTRATION.md).
residue-bodies:
	@$(PYTHON) tools/residue-bodies.py $(if $(SG1_DUMP),--xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe") \
		-o inventory
	@$(PYTHON) tools/residue-bodies.py --write-doc docs/systems/CLASS_REGISTRATION.md
	@echo "  --check validates it without the dump (tool-check-contract)"

# The interface-held bodies read at the table, and the two parents of one class (docs/systems/CLASS_REGISTRATION.md).
interface-slot-bodies:
	@$(PYTHON) tools/interface-slot-bodies.py $(if $(SG1_DUMP),--xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe") \
		-o inventory
	@$(PYTHON) tools/interface-slot-bodies.py --write-doc docs/systems/CLASS_REGISTRATION.md
	@echo "  --check validates it without the dump (tool-check-contract)"

class-parent-relations:
	@$(PYTHON) tools/class-parent-relations.py -o inventory
	@$(PYTHON) tools/class-parent-relations.py --write-doc docs/systems/CLASS_REGISTRATION.md
	@echo "  --check joins the two committed censuses and compares them with the artifact (no dump)"

# The 427 bodies nothing names, read at their own bytes (docs/systems/CLASS_REGISTRATION.md).
silent-bodies:
	@$(PYTHON) tools/silent-bodies.py $(if $(SG1_DUMP),--xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe") \
		-o inventory
	@$(PYTHON) tools/silent-bodies.py --write-doc docs/systems/CLASS_REGISTRATION.md
	@echo "  --check validates it without the dump (tool-check-contract)"

# The map's own extents: every `.text` row's last instruction, the tails Ghidra's size column stops
# short of, and the resizes that close them (docs/SYMBOLS.md). `--write-boundaries` appends the
# repairs to symbols/xbe_boundaries.csv; `make boundaries` then moves the map.
symbol-extents:
	@$(PYTHON) tools/symbol-extents.py $(if $(SG1_DUMP),--xbe "$(SG1_DUMP)/Stargate_SG-1_-_The_Alliance-2005-12-15/default.xbe") \
		-o inventory
	@$(PYTHON) tools/symbol-extents.py --write-doc docs/SYMBOLS.md
	@echo "  --check proves every measured resize is applied to the map (no dump)"

# The two names the image states for its own slots (`--check-symbols` is the dump-free gate in `make ci`).
global-slot-names:
	@$(PYTHON) tools/global-slot-stores.py --apply-symbols

# Which record a `StructMember` names, and whether its `(struct, member)` key is unique in the package
# (docs/COMPILER_FRONTEND.md). Writes inventory/struct_field_records.csv and splices the page's block from it.
struct-records:
	@$(PYTHON) tools/struct-records.py --dump "$(GAME_DIR)/System" -o inventory
	@$(PYTHON) tools/struct-records.py --write-doc docs/COMPILER_FRONTEND.md
	@echo "  --check and --check-doc are the dump-free gates in make ci"

# What a `Context` size byte is, per node: a struct's slot from `STRUCT_SIZE`, and the structs the table does
# not carry (docs/COMPILER_FRONTEND.md). Writes the artifact and splices the page's block from the same file.
context-size:
	@$(PYTHON) tools/context-size.py --dump "$(GAME_DIR)/System" --tree "$(WORK)/scripts-all" -o inventory
	@$(PYTHON) tools/context-size.py --write-doc docs/COMPILER_FRONTEND.md
	@echo "  --check and --check-doc are the dump-free gates in make ci"

# The corpus's struct members and their declared types, beside `class_properties.csv` -- and the members a
# struct **inherits** from the one it extends (`Plane extends Vector`), written under the deriving struct with
# `via` naming the base (docs/COMPILER_FRONTEND.md). Writes inventory/struct_members.csv.
struct-members:
	@$(PYTHON) tools/struct-members.py --system "$(GAME_DIR)/System" -o inventory/struct_members.csv
	@echo "  --check and --report are the dump-free gates in make ci"

# The struct widths the corpus's own `Context` nodes write, against the emitter's `STRUCT_SIZE` table:
# which entries a node witnesses, which rest on a body's byte-identical match, and a failure when a node
# contradicts the table (docs/COMPILER_FRONTEND.md). Dump-free -- it joins two committed artifacts.
struct-widths:
	@$(PYTHON) tools/struct-widths.py -o inventory
	@$(PYTHON) tools/struct-widths.py --write-doc docs/COMPILER_FRONTEND.md
	@echo "  --check and --check-doc are the dump-free gates in make ci"

# A class declaration's modifier words -> its `ClassFlags` dword bits: own bits and inherited bits (the
# nearest declaration in the class chain wins, a negating word clears it), scored over all 2,319 located
# class records (`class_record_chain.csv` places every class through the prefix/closing-group fallback);
# `class_decl_words.csv`'s sixteen-zero witness is the control on every row (2,319 unique).
.PHONY: class-flags
class-flags:
	@$(PYTHON) tools/uscript-classflags.py --census "$(GAME_DIR)/System" -o inventory
	@echo "wrote inventory/class_decl_words.csv inventory/class_flags_rule.csv"
	@echo "  --check is the dump-free gate in make ci"

# The class record's closing group -- `ConfigName`, the categories list, `Within` -- against the class
# declaration, scored on the 984 classes whose group `inventory/class_tail_run.csv` parses; the writer compiles
# a `config(NAME)` / `hidecategories` / `showcategories` edit from the same rule.
.PHONY: class-group
class-group:
	@$(PYTHON) tools/uscript-classgroup.py --census "$(SYSTEM_DIR)" -o inventory
	@echo "wrote inventory/class_group_rule.csv"
	@echo "  --check is the dump-free gate in make ci"

# The class-rename cascade over all 503 foreign class-import targets: in-place vs appended name entries, the
# unrelated sites sharing an entry, and the tokens spelling the class in the importers' (and owner's) class
# texts split into class references (rewritten) and unrelated identifiers (left alone).
.PHONY: rename-cascade-census
rename-cascade-census:
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@$(PYTHON) tools/rename-cascade-census.py "$(SYSTEM_DIR)" -o inventory
	@echo "wrote inventory/rename_cascade_census.csv"

# The planner's answer over the same 503 targets: plan_class_edits then plan_rename_cascade on a real edit file,
# recorded per target against the census row (admitted, planned mode, importer and owner-text counts, agree).
.PHONY: rename-cascade-plan
rename-cascade-plan:
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@$(PYTHON) tools/rename-cascade-census.py --plan-sweep "$(SYSTEM_DIR)" -o inventory
	@echo "wrote inventory/rename_cascade_plan.csv"

# Apply every census target the way the build does: the plan step, then the stage-6 writer on the owner and every
# package the plan names, each on its own text tree, and every written package re-read and checked (exports equal
# the shipped count, the owner exports `Class OldX`, each importer imports it, at least one package changed).
# ~9 h of repack single-threaded; the tool's `--jobs` runs that in parallel and `--emit-dir` reuses an emitter
# output (`tools/uscript-emit.py` on the shipped tree is ~7 min).
.PHONY: rename-cascade-apply
rename-cascade-apply:
	@test -n "$(SG1_DUMP)" || { echo "set SG1_DUMP to the dump root (…/Stargate_SG-1_-_The_Alliance-2005-12-15), not its System directory"; exit 2; }
	@$(PYTHON) tools/rename-cascade-census.py --apply-sweep "$(SYSTEM_DIR)" -o inventory $(RENAME_APPLY_FLAGS)
	@echo "wrote inventory/rename_cascade_apply.csv"
