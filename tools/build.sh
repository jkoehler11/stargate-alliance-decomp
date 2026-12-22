#!/bin/sh
# The rebuild pipeline (PLAN 6.1): every stage in order, each one reporting PASS / FAIL / SKIP with a reason.
#
# Payload *generation* is `tools/uscript-emit.py`, which compiles every body it walks and proves the bytes equal
# the shipped ones; `tools/uscript-package.py` writes a whole package from that output. The default run keeps
# those two out because the emit is ~8 minutes over the corpus, so `--emit` is what turns stage 5 and 6 on — and
# on shipped source the packages it writes are the shipped files, which is the check that makes the rest mean
# something. Stage 6 itself fails only on a *refusal* (a body it cannot type, a table it cannot re-lay); the
# identity of the tree is the manifest's gate at the end, so "PASS repack" alone is not "18 of 18 identical".
#
# A compile loop starts with an edit. `--edit PACKAGE/CLASS=FILE` replaces one class's `.uc` in the source tree
# before stage 4 merges the defaults, and every package named this way becomes an **expected diff**: stage 6
# writes it, package-check and the manifest report it as the edit rather than failing the build, and every other
# package still has to be the source's own file. Without `--edit` the three gates stay strict.
#
# An edit to an **inherited** class-modifier word (`safereplace`, `instanced`, ...) moves `ClassFlags` on every
# descendant that does not spell the word itself, and those descendants can live in another package: the plan
# (`uscript-package.py --flag-cascade-plan`) adds each moved descendant's package to the touched set (emitted
# and written as an expected diff too) and passes its rows as `--flag-cascade`, which rewrites the descendant
# dwords alongside the edited class's (`docs/COMPILE.md`).
#
# `--drop PACKAGE/CLASS.FUNCTION` is the edit that removes a *declaration*: stage 6 drops its `Function` export and
# payload and rewrites the header's export count, and the class's text must lose the same block -- either from the
# `--edit` file above or, when no `--edit` names the class, by the writer's own cut (`--tree-drop`, stage 3's
# `tree-edit`), so a declaration edit with no replacement file is one flag. The package is an expected diff like an
# edited one. A record
# dropped from the middle renumbers every later record, a record another declaration overrides is remapped to that
# declaration's own `super`, and a record that owns exports takes them with it: a function's parameters and
# its return value are records of their own, removed in the same pass and renumbered once against the removed
# set -- indices are positions (`docs/COMPILE.md`, `make package-superdrop`, `make package-cascade`).
#
# `--default-edit PACKAGE/CLASS[.SUBOBJECT].PROPERTY[(INDEX)]=VALUE` is the third edit a compile loop makes: a
# `defaultproperties` value, on the class's own block or on one of its `Begin Object` default subobjects, one
# fixed-array element line when the property carries `(N)`, a line the block does not spell (added at its
# declaration rank), or a class whose payload carries no defaults block at all (the block is appended). Stage
# 4b compiles that block from the merged tree with the line rewritten (`uscript-defaults.py --edits-file`),
# writes the stream, and stage 6 splices it into the `Class` payload or the subobject export's payload -- that
# payload resizes when the compiled stream changes length, the tables re-lay, and the package is an expected
# diff. The value is the text as the block spells it, quotes included
# (`--default-edit PKG/CLASS.MSUPropText='"Advertise"'`, `--default-edit PKG/CLASS.cExitBN.Caption='"Return"'`).
# An `--edit` file may carry the class's `defaultproperties` block: the class source without the block is what
# stage 6 writes into the `ScriptText` payload (the payload does not carry one for 2,317 of 2,319 classes), and
# the block itself is compiled by stage 4b into the defaults stream and spliced into the `Class` payload. A
# `Begin Object` subobject block the file spells replaces that subobject's rendered lines; one it does not
# spell keeps the rendered block. This is the whole-block form of `--default-edit`; both may be combined (a
# `--default-edit` line edits the block's lines before compiling). A class whose shipped text already carries a
# block (`GUI.SGVertScrollBar`) keeps the edited block in its text payload too.
#
# `--add PACKAGE/CLASS.FUNCTION[=DECLFILE]` is the other half: stage 6 appends a `Function` record built from the
# rules `inventory/export_front.csv` measured, and the class's text has to carry the new declaration -- from the
# `--edit` file for that class, or from `=DECLFILE` inserted into the tree at the end of the class body or the
# named state's body (`--tree-add`, stage 3's `tree-edit`). `--add` without either is refused at stage 3. A declaration the corpus does not carry has no body in
# stage 5's output, because the emitter walks the packages' exports and the declaration has no record yet; stage 6
# compiles it from the same tree (two passes: the record with the bare trailer, the emitter over that one package,
# then its bytes in the real pass), so `--body HEX` is only for a body the source text does not spell. Which text
# is used is the tree's: when
# `--text-dir` is in play the class text is an input, so stage 6 builds the record from the tree's text and inserts
# nothing; without a tree it inserts the declaration into the shipped text. A declaration nested in a `state` body
# is named `PACKAGE/CLASS.STATE.FUNCTION` on both `--drop` and `--add`: its record's `Outer` is the `State` export,
# the state's own front carries the member-chain head, and the state's `Super` walk is the class chain
# (`make package-statedecl`).
#
#   tools/build.sh --dry-run                      # everything that needs no compiler
#   SG1_DUMP=~/sg1/dump tools/build.sh            # + the dump-side stages (target `full`)
#   SG1_DUMP=~/sg1/dump tools/build.sh --target hybrid   # the packages a hybrid build carries, with a manifest
#   SG1_DUMP=~/sg1/dump tools/build.sh --target hybrid --emit   # the same, from emitted payloads (stages 5-6)
#   SG1_DUMP=~/sg1/dump tools/build.sh --target full --emit     # the same tree, no place-by-copy stage
#   SG1_DUMP=~/sg1/dump tools/build.sh --target hybrid --emit \
#       --edit StargateMenus/MainMenu=$WORK/MainMenu.uc         # an edited class, the rest of the tree unchanged
#   SG1_DUMP=~/sg1/dump tools/build.sh --target hybrid --emit \
#       --edit StargateMenus/SinglePlayerNewGame=$WORK/SPNG.uc \
#       --drop StargateMenus/SinglePlayerNewGame.DoNo           # a declaration removed: its export and payload go
#   SG1_DUMP=~/sg1/dump tools/build.sh --target hybrid --emit \
#       --edit StargateMenus/SinglePlayerNewGame=$WORK/SPNG.uc \
#       --add StargateMenus/SinglePlayerNewGame.DoNewThing   # a declaration added; the emitter compiles its body
#   SG1_DUMP=~/sg1/dump tools/build.sh --target hybrid --emit \
#       --default-edit IpDrv/MasterServerUplink.MSUPropText='"Advertise Server X"'   # one default edited
#   SG1_DUMP=~/sg1/dump tools/build.sh --target hybrid --emit \
#       --default-edit 'StargateMenus/InGameMenu.cExitBN.Caption="Return to Main Menu X"'  # a subobject default
#   SG1_DUMP=~/sg1/dump tools/build.sh --target hybrid --emit --keep-size \
#       --edit StargateMenus/MainMenu=$WORK/MainMenu.uc   # every payload keeps its shipped size (L1_READINESS)
#
# `--keep-size` is the conservative shape a boot has accepted: every payload keeps its shipped serialised size
# (a payload may in fact change size once the header's size dword is rewritten with it -- `docs/L1_READINESS.md`).
# Stage 6 pads a shorter body with `Nothing` statements and a shorter class text with trailing spaces back to the
# shipped length and refuses any edit that would change a payload's size instead of resizing it. A compiled
# defaults stream has no padding form, so a default edit under `--keep-size` has to keep its block's shipped length.
#
# Two targets (PLAN 6.4): `hybrid` is our scripts + the original assets, `full` is our scripts + re-extracted
# assets. Both run the same compile/repack/describe stages; `hybrid` also places the shipped payloads when the
# emit is off, and `full` has nothing to place that way, so it reports the compile as SKIP and says why.
#
# Output: build/rebuild/<UTC>/ with one log per stage and summary.txt. Nothing is committed.
set -u

out_root="${REBUILD_OUT:-build/rebuild}"
stamp=$(date -u +%Y%m%dT%H%M%SZ)
out="$out_root/$stamp"
mkdir -p "$out"
summary="$out/summary.txt"
fail=0
dry=0

target=full
emit=0
keep=0
edits=""
edited=""
edit_targets=""
drops=""
adds=""
body_hex=""
default_edits="$out/default-edits.txt"
: > "$default_edits"
block_edits_file="$out/block-edits.txt"
: > "$block_edits_file"
while [ "$#" -gt 0 ]; do
    case "$1" in
        --dry-run) dry=1 ;;
        --emit) emit=1 ;;
        --keep-size) keep=1 ;;
        --edit)
            shift
            case "${1:-}" in
                *=*) edits="$edits $1" ;;
                *) echo "--edit takes PACKAGE/CLASS=FILE"; exit 2 ;;
            esac
            ;;
        --drop)
            shift
            case "${1:-}" in
                */*.*) drops="$drops $1" ;;
                *) echo "--drop takes PACKAGE/CLASS[.STATE].FUNCTION"; exit 2 ;;
            esac
            ;;
        --add)
            shift
            case "${1:-}" in
                */*.*) adds="$adds $1" ;;
                *) echo "--add takes PACKAGE/CLASS[.STATE].FUNCTION[=DECLFILE]"; exit 2 ;;
            esac
            ;;
        --default-edit)
            shift
            case "${1:-}" in
                */*.*=*)
                    # `PACKAGE/CLASS.PROPERTY=VALUE` -> the tool's `PACKAGE.CLASS.PROPERTY=VALUE`, one per line so
                    # a value with spaces or quotes crosses no shell word-splitting below.
                    printf '%s=%s\n' "$(printf '%s' "${1%%=*}" | tr '/' '.')" "${1#*=}" >> "$default_edits"
                    ;;
                *) echo "--default-edit takes PACKAGE/CLASS[.SUBOBJECT].PROPERTY[(INDEX)]=VALUE"; exit 2 ;;
            esac
            ;;
        --body)
            shift
            body_hex=${1:-}
            case "$body_hex" in
                ""|*[!0-9a-fA-F]*) echo "--body takes the script in hex"; exit 2 ;;
            esac
            shift
            continue
            ;;
        --target)
            shift
            case "${1:-}" in
                hybrid|full) target=$1 ;;
                *) echo "--target takes hybrid or full"; exit 2 ;;
            esac
            ;;
        --target=*) target=${1#--target=}
            case "$target" in hybrid|full) ;; *) echo "--target takes hybrid or full"; exit 2 ;; esac ;;
        *) echo "unknown argument: $1"; exit 2 ;;
    esac
    shift
done

if [ "$keep" = 1 ] && [ "$emit" != 1 ]; then
    echo "--keep-size needs --emit: without a compiler stage there are no new bodies or texts to fit"
    exit 2
fi
if [ -n "$edits" ] && [ "$emit" != 1 ]; then
    echo "--edit needs --emit: without a compiler stage the edited tree is never written"
    exit 2
fi
if [ -n "$drops" ] && [ "$emit" != 1 ]; then
    echo "--drop needs --emit: the declaration's export goes away in stage 6, which --emit turns on"
    exit 2
fi
if [ -n "$adds" ] && [ "$emit" != 1 ]; then
    echo "--add needs --emit: the declaration's export is written in stage 6, which --emit turns on"
    exit 2
fi
if [ -s "$default_edits" ] && [ "$emit" != 1 ]; then
    echo "--default-edit needs --emit: without a compiler stage the edited defaults stream is never written"
    exit 2
fi
# An **inherited** class-modifier word's change (`safereplace`, `instanced`, ...) moves the `ClassFlags`
# expectation of every descendant that does not spell the word itself, across packages. The plan reads the
# edited declarations against `inventory/class_decl_words.csv` and names the packages to emit and write as
# well; its rows are the writer's cascade input (`--flag-cascade`). An edit with no moved descendant prints
# nothing and writes a header-only CSV, so the whole thing is one empty pass on every other edit.
cascade_plan="$out/flag-cascade.csv"
group_plan="$out/group-cascade.csv"
super_edits="$out/super-edits.csv"
rename_plan="$out/rename-cascade.csv"
const_plan="$out/const-cascade.csv"
decl_plan="$out/decl-edits.csv"
cascade_pkgs=""
system="${SG1_DUMP:-$HOME/sg1/dump}/Stargate_SG-1_-_The_Alliance-2005-12-15/System"
if [ -n "$edits" ]; then
    # shellcheck disable=SC2086
    cascade_specs=$(for e in $edits; do printf -- '--flag-cascade-plan %s --const-cascade-plan %s ' "$e" "$e"; done)
    cascade_pkgs=$(python3 tools/uscript-package.py $cascade_specs \
        --flag-cascade-out "$cascade_plan" --group-cascade-out "$group_plan" \
        --super-edits-out "$super_edits" --rename-cascade-out "$rename_plan" \
        --const-cascade-out "$const_plan" --decl-edits-out "$decl_plan" \
        --dump "$system") || {
        # The planner's own FAIL line is its diagnosis (`refused the edit` alone names no class, no
        # declaration and no descendant) and it was captured into the variable and dropped.
        [ -n "$cascade_pkgs" ] && printf '%s\n' "$cascade_pkgs"
        echo "FAIL  flag-cascade-plan refused the edit"
        exit 2
    }
fi
# A change loop edits one package (or a few). Everything from emitted bodies is a function of the source tree,
# so the compile stage only has to walk the packages an `--edit`/`--drop`/`--add` names: `--only` on the emitter
# and the writer, and the untouched packages are placed from the shipped payloads through the writer's own
# assembly (stage 4's `place-others`). The manifest still requires the untouched seventeen to be identical.
touched=""
for spec in $edits $drops $adds; do
    pkg=${spec%%/*}
    case " $touched " in *" $pkg "*) ;; *) touched="$touched $pkg" ;; esac
done
if [ -s "$default_edits" ]; then
    while IFS= read -r line; do
        pkg=${line%%.*}
        case " $touched " in *" $pkg "*) ;; *) touched="$touched $pkg" ;; esac
    done < "$default_edits"
fi
for pkg in $cascade_pkgs; do
    case " $touched " in *" $pkg "*) ;; *) touched="$touched $pkg" ;; esac
done
# The same packages are stage 4b's filter: without `--only` there every change-loop run compiled all 1,981 class
# blocks and 1,697 subobject blocks (~27 s) even when the edit touched no defaults. `uscript-defaults.py --only`
# restricts the sweep to the packages the edit names, and the manifest rows it writes for them are the full
# run's own (`docs/COMPILE.md`).
only_arg=""
for spec in $touched; do
    only_arg="${only_arg:+$only_arg,}${spec%.u}"
done

say() { printf '%s\n' "$*" | tee -a "$summary"; }

# An edited package is named once in `edited`, however many flags name it: an `--edit` and an `--add` on the same
# class used to pass `--expect-diff` twice, the same answer printed twice.
add_edited() {  # add_edited PKG
    case " $edited " in *" $1 "*) ;; *) edited="$edited $1" ;; esac
}
# A drop is a table edit as well as a text one, so its package is an expected diff like an `--edit` one: the writer
# takes the class's text from the *unmerged* tree, so the tree has to lose the declaration too or stage 6 refuses
# the pair (the derived text and the tree's text disagree). Without an `--edit` for the class the text half is
# applied to the tree by the writer's own cut (`--tree-drop`), so `--drop PACKAGE/CLASS.FUNCTION` is one flag.
for spec in $drops; do
    pkg=${spec%%/*}
    add_edited "$pkg"
    say "DROP  $spec  (expected to differ: $pkg.u)"
done
for spec in $adds; do
    pkg=${spec%%/*}
    add_edited "$pkg"
    say "ADD   $spec  (expected to differ: $pkg.u)"
done
if [ -s "$default_edits" ]; then
    while IFS= read -r line; do
        pkg=${line%%.*}
        add_edited "$pkg"
        say "DEFAULT $line  (expected to differ: $pkg.u)"
    done < "$default_edits"
fi
for pkg in $cascade_pkgs; do
    add_edited "$pkg"
    say "CASCADE $pkg  (an edited class declaration moves an inherited field or an imported class name in $pkg.u; expected to differ)"
done

stage() {  # stage NAME COMMAND...
    name=$1; shift
    log="$out/$name.log"
    say "RUN   $name: $*"
    if "$@" > "$log" 2>&1; then
        say "PASS  $name"
    else
        rc=$?
        say "FAIL  $name  rc=$rc  see $log"
        fail=1
    fi
}

skip() { say "SKIP  $1  ($2)"; }

# Stages 7-8 describe whatever tree a target placed. The database the tree hands the engine is *written*, not
# copied: the cook's file is a record set about the whole game and predates UPreview.u, so a copy describes a
# tree half of which the build does not place (`docs/PACKAGE_CHECK.md`). The records are the same function of
# header + name table the quick transform reproduces, the stage reads its own output back, and the cook's
# records stay the independent reference. Both targets place the same 18 packages, so both describe them the
# same way -- a `full` build used to skip this half entirely and hand back a tree with no manifest at all.
describe_tree() {  # describe_tree SYSTEM-DIR
    dtsystem=$1
    # Every edited package is a *named* difference: the two gates that hash a tree against the cook's records
    # answer "this one is the edit" for it and stay strict for the other seventeen.
    expect_flags=$(for p in $edited; do printf -- '--expect-diff %s ' "$p"; done)
    if [ -d "$out/workdir/System" ]; then
        stage write-check-data python3 tools/package-check-emit.py --tree "$out/workdir/System" \
            --out "$out/workdir/System/Packages.md5" \
            $([ -f "$dtsystem/Packages.md5" ] && printf -- '--records %s' "$dtsystem/Packages.md5")
    else
        skip write-check-data "no repacked tree was placed (compile/repack did not run)"
    fi
    if [ -d "$out/workdir/System" ] && [ -f "$dtsystem/Packages.md5" ]; then
        # Every record whose package is in this tree must still hash to its stored digest, so a rebuild that
        # moves a name table or an export offset fails here instead of at the title screen.
        stage package-check python3 tools/package-check-quick.py "$out/workdir/System" \
            --records "$dtsystem/Packages.md5" $expect_flags -o "$out"
    else
        skip package-check "needs a repacked tree and the cook's Packages.md5 to check it against"
    fi
    if [ -d "$out/workdir/System" ]; then
        stage manifest python3 tools/build-manifest.py "$out/workdir/System" "$dtsystem" $expect_flags -o "$out"
    else
        skip manifest "no repacked tree to describe"
    fi
    if [ -d "$out/source-tree" ]; then
        stage source-count sh -c "test \$(find '$out/source-tree' -name '*.uc' | wc -l) -eq 2319"
    else
        skip source-count "no source tree was written"
    fi
}

say "rebuild $stamp  target $target"
say "repository $(git rev-parse --short HEAD 2>/dev/null || echo 'not a git checkout')"
say "python $(python3 -V 2>&1 | cut -d' ' -f2)"
say "dump ${SG1_DUMP:-<unset>}"
say "compiler this project's front end (tools/uscript-emit.py)"
say ""

# 1. The container format. Proven by a round trip, not by inspection: every package is re-laid through the
#    writer's own placement path and must come back byte-identical.
stage writer-relay python3 tools/pkg-write.py "$system" --relay

# 2. Rebuild identity (PLAN 6.1/6.3). The writer assembles each package from its own model and must reproduce the
#    original byte for byte. That is also why determinism needs no separate test for a *copy*: there is nothing
#    that could differ between runs. The generated-payload determinism test is stage 6's own report; 6.3's
#    timestamps half is retired (the format carries no clock) and its ordering half is measured by
#    `tools/package-order.py` -- what stays with a real compiler is which order it would have chosen.
if [ -d "$system" ]; then
    stage rebuild-identity sh -c 'python3 tools/pkg-write.py "'"$system"'" --rebuild > "'"$out"'/rebuild.txt" 2>&1 &&
        grep -q "18 of 18 packages rebuild byte for byte" "'"$out"'/rebuild.txt"'
else
    skip rebuild-identity "no package directory at ${SG1_DUMP:-$HOME/sg1/dump}"
fi

# 3. The source tree the compiler would consume: one .uc per class, plus the defaults the packages carry.
#    The tree is written once and copied before the merge, because the two consumers want different things: the
#    compiler reads the merged tree, and a class's `ScriptText` payload does **not** carry its `defaultproperties`
#    block, so stage 6 writes the text from the unmerged copy (`--text-dir`).
if [ -d "$system" ]; then
    stage source-tree python3 tools/pkg-script-text.py "$system" --tree --write "$out/text-tree"
    mkdir -p "$out/edit-blocks"
    # A compile loop's input is an edit. It lands in the *pre-merge* tree, so stage 4's copy carries it into the
    # tree the compiler reads and `--text-dir` still writes the ScriptText payload from the same edited text.
    for spec in $edits; do
        dest=${spec%%=*}; src=${spec#*=}
        pkg=${dest%%/*}; cls=${dest#*/}
        target="$out/text-tree/$pkg/$cls.uc"
        if [ ! -f "$target" ]; then
            say "FAIL  edit: no $dest in the source tree"
            fail=1
            continue
        fi
        # The file may carry the class's `defaultproperties` block. Split it once for the text payload (the base,
        # which is what ScriptText holds -- two of 2,319 classes ship a block in their text) and once for the
        # merged block itself, which stage 4b compiles instead of the rendered one.
        base_tmp="$out/edit-blocks/$pkg.$cls.base.uc"
        block_tmp="$out/edit-blocks/$pkg.$cls.block.uc"
        kind=$(python3 tools/uscript-defaults.py --split-edit-source "$src" "$base_tmp" "$block_tmp") || {
            fail=1
            continue
        }
        if [ "$kind" = "block" ]; then
            tgt_base="$out/edit-blocks/$pkg.$cls.target-base.uc"
            tgt_block="$out/edit-blocks/$pkg.$cls.target-block.uc"
            tkind=$(python3 tools/uscript-defaults.py --split-edit-source "$target" "$tgt_base" "$tgt_block") || {
                fail=1
                continue
            }
            printf '%s.%s=%s\n' "$pkg" "$cls" "$block_tmp" >> "$block_edits_file"
            if [ "$tkind" = "block" ]; then
                cp "$src" "$target" || fail=1
            else
                cp "$base_tmp" "$target" || fail=1
            fi
            say "BLOCK $pkg.$cls  (defaults block compiled from the edit; expected to differ: $pkg.u)"
        else
            cp "$src" "$target" || fail=1
        fi
        add_edited "$pkg"
        edit_targets="$edit_targets $pkg/$cls"
        say "EDIT  $dest  <- $src  (expected to differ: $pkg.u)"
    done
    # A declaration edit's text half when no `--edit` names the class: the cut / the new declaration goes into the
    # tree with the writer's own rule (`--tree-drop` / `--tree-add`), so `--drop PACKAGE/CLASS.FUNCTION` is one flag
    # and `--add PACKAGE/CLASS.FUNCTION=DECLFILE` is one flag. An `--add` with no declaration file has no text to
    # insert, so it is refused here rather than at stage 6's tree/derived comparison.
    tree_flags=""
    for spec in $drops; do
        pkg=${spec%%/*}; dcls=${spec#*/}; dcls=${dcls%%.*}
        case " $edit_targets " in *" $pkg/$dcls "*) continue ;; esac
        tree_flags="$tree_flags --tree-drop $spec"
    done
    for spec in $adds; do
        pkg=${spec%%/*}; acls=${spec#*/}; acls=${acls%%.*}
        case " $edit_targets " in *" $pkg/$acls "*) continue ;; esac
        case "$spec" in
            *=*) tree_flags="$tree_flags --tree-add $spec" ;;
            *) say "FAIL  add: --add $spec with no --edit needs =DECLFILE for its text"; fail=1 ;;
        esac
    done
    if [ -n "$tree_flags" ]; then
        stage tree-edit python3 tools/uscript-package.py --tree "$out/text-tree" $tree_flags
    fi
    cp -a "$out/text-tree" "$out/source-tree"
    stage merge-defaults python3 tools/defaults-emit.py "$system" --merge "$out/source-tree"
    # A dropped `var` whose class `defaultproperties` block sets it loses its tag too: the merged block is
    # compiled with that line cut (an `@DROP` edit, `uscript-defaults.py`), so the stream stage 6 splices
    # carries no tag for a declaration that is gone (docs/COMPILE.md). Only a class whose merged block names
    # the property gets the edit; a dropped var the block does not set needs no defaults stream at all.
    for dspec in $drops; do
        case "$dspec" in
            *.var:*) ;;
            *) continue ;;
        esac
        dpk=${dspec%%/*}
        drest=${dspec#*/}
        dvar=${drest##*.var:}
        dcls=${drest%%.var:*}
        if python3 tools/uscript-defaults.py --block-has "$out/source-tree/$dpk/$dcls.uc" "$dvar" >/dev/null 2>&1; then
            printf '%s.%s.%s=@DROP\n' "$dpk" "$dcls" "$dvar" >> "$default_edits"
            say "DEFAULT $dpk.$dcls.$dvar=@DROP  (a dropped var's default line: expected to differ: $dpk.u)"
        fi
    done
    # 4b: the defaults half of the compiler's job, written rather than rendered. Every class's
    # `defaultproperties` is compiled into the binary property stream its `Class` export carries, and each
    # default subobject's `Begin Object` block into that export's own stream; the streams that reproduce the
    # shipped bytes are what stage 6 splices, and the stream writer refuses a block it cannot type. The change
    # loop passes `--only`, so stage 4b compiles the packages the edit names rather than the whole corpus.
    defaults_edit_flag=""
    [ -s "$default_edits" ] && defaults_edit_flag="--edits-file $default_edits"
    defaults_block_flag=""
    [ -s "$block_edits_file" ] && defaults_block_flag="--block-edits-file $block_edits_file"
    only_flag=""
    [ -n "$only_arg" ] && only_flag="--only $only_arg"
    stage defaults-streams python3 tools/uscript-defaults.py "$system" --tree "$out/source-tree" \
        -o "$out/defaults" --write-dir "$out/defaults-streams" $defaults_edit_flag $defaults_block_flag $only_flag
else
    skip source-tree "needs the dump (the classes ship their own source inside the packages)"
    skip merge-defaults "needs the dump"
    skip defaults-streams "needs the dump and a merged source tree"
fi

# 4. A hybrid build without `--emit` places the writer's own assembly of the shipped payloads: a copy, proven
#    by the manifest. The `full` target generates its packages instead (stage 5), so it has nothing to place here.
if [ "$target" = hybrid ] && [ "$emit" != 1 ] && [ -d "$system" ]; then
    mkdir -p "$out/workdir/System"
    stage place-packages python3 tools/pkg-write.py "$system" --rebuild --write "$out/workdir/System"
else
    if [ "$emit" = 1 ]; then
        skip place-packages "the packages are written from the emitter, not copied"
    else
        skip place-packages "target $target has no payload source without --emit"
    fi
fi

# 5-6. Compile and repack. `tools/uscript-emit.py` is this project's front end -- no `ucc` reads a 130/4 package
#    (a stock UE2 Runtime 2226 stops in `SerializeExpr`, docs/COMPILER.md) -- and it compiles the 11,689 bodies
#    it walks to the shipped bytes. It is behind `--emit` because the walk is ~8 minutes. Stage 6 writes every
#    payload from that output, recomputes the header's size dword and re-lays the tables; it fails on any package
#    that is not the shipped file, so on shipped source its PASS *is* "18 of 18 identical".
if [ "$dry" = 1 ]; then
    skip compile "dry run: would walk the source tree with tools/uscript-emit.py"
    skip repack "dry run: would write every payload with tools/uscript-package.py"
elif [ "$emit" = 1 ] && [ -d "$out/source-tree" ] && [ -d "$system" ]; then
    mkdir -p "$out/workdir/System"
    drop_flags=$(for spec in $drops; do printf -- '--drop %s ' "$spec"; done)
    add_flags=$(for spec in $adds; do printf -- '--add %s ' "$spec"; done)
    body_flag=""
    [ -n "$body_hex" ] && body_flag="--body $body_hex"
    keep_flag=""
    [ "$keep" = 1 ] && keep_flag="--keep-payload-sizes"
    cascade_flag=""
    [ -s "$cascade_plan" ] && cascade_flag="--flag-cascade $cascade_plan"
    group_flag=""
    [ -s "$group_plan" ] && group_flag="--group-cascade $group_plan"
    super_flag=""
    [ -s "$super_edits" ] && super_flag="--super-edits $super_edits"
    rename_flag=""
    [ -s "$rename_plan" ] && rename_flag="--rename-cascade $rename_plan"
    const_flag=""
    [ -s "$const_plan" ] && const_flag="--const-cascade $const_plan"
    decl_flag=""
    [ -s "$decl_plan" ] && decl_flag="--decl-edits $decl_plan"
    if [ -n "$only_arg" ]; then
        # The change loop: one package's bodies are compiled (the walk over the whole tree is ~8 minutes, over one
        # package ~12 seconds), the other seventeen are placed from the shipped payloads by the writer's own
        # assembly. Stage 6 overwrites the compiled packages; `manifest` requires the rest to be identical.
        say "ONLY  $only_arg  (change loop: stage 5 and 6 read and write only the edited package(s))"
        stage compile python3 tools/uscript-emit.py --tree "$out/source-tree" --dump "$system" \
            -o "$out/emit" --residue-out "$out/emit/res" --only "$only_arg" $super_flag
        stage place-others python3 tools/pkg-write.py "$system" --rebuild --write "$out/workdir/System"
        stage repack python3 tools/uscript-package.py --dump "$system" --emit-dir "$out/emit" --only "$only_arg" \
            --write "$out/workdir/System" --text-dir "$out/text-tree" --compile-tree "$out/text-tree" \
            --csv "$out/package_emit.csv" --defaults-dir "$out/defaults-streams" $drop_flags $add_flags $body_flag $keep_flag $cascade_flag $group_flag $rename_flag $const_flag $decl_flag
    else
        stage compile python3 tools/uscript-emit.py --tree "$out/source-tree" --dump "$system" \
            -o "$out/emit" --residue-out "$out/emit/res" $super_flag
        stage repack python3 tools/uscript-package.py --dump "$system" --emit-dir "$out/emit" \
            --write "$out/workdir/System" --text-dir "$out/text-tree" --compile-tree "$out/text-tree" \
            --csv "$out/package_emit.csv" --defaults-dir "$out/defaults-streams" $drop_flags $add_flags $body_flag $keep_flag $cascade_flag $group_flag $rename_flag $const_flag $decl_flag
    fi
elif [ "$emit" = 1 ]; then
    skip compile "--emit needs the dump and a source tree (stage 3)"
    skip repack "needs stage 5"
else
    skip compile "the shipped payloads are placed as they are; --emit writes every body from the emitter instead"
    skip repack "needs emitted payloads (--emit)"
fi

# 7-8. What the placed tree is: its own Packages.md5, the cook's records checked against it, a manifest, and the
#    source count. Then boot, which needs a disc and the runtime instrument rather than another tool here.
describe_tree "$system"
skip boot "build the disc from this tree with tools/xemu/iso-overlay.sh OUT.iso PATH=FILE, then boot it with tools/xemu/checkpoint-load.sh (docs/systems/CHECKPOINTS.md)"

say ""
say "stages that ran: $([ "$fail" = 0 ] && echo PASS || echo FAIL)"
say "RESULT $([ "$fail" = 0 ] && echo PASS || echo FAIL)"
say "log directory: $out"
exit "$fail"
