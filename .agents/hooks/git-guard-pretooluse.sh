#!/usr/bin/env bash
# Written by `helen.py hooks sync` from helen, by [hooks] in helen's
# config.toml. Change it there: `helen.py check` fails on an edit here.
# PreToolUse hook for the Bash tool. It stops a git command that would discard
# uncommitted work, and asks before one that can lose commits, stashes or branches.
# It reads the text of the command and is not a parser of git or of the shell: it
# backs up the rule to confirm first, and does not replace it. It does not look at
# the name of a branch; that is for skill `ship`.
#
# 1. DECIDED BY THE STATE OF THE TREE -- `reset --hard`, `checkout .`, `clean -f`, a
#    forced `checkout` or `switch`, `checkout [<tree-ish>] [--] <paths>` and `rm -f`
#    without --cached. The hook runs `git status --porcelain` in the repository that
#    the command is for:
#    - a clean tree: allowed, with no message, because nothing can be lost;
#    - a dirty tree: denied, with the paths. An ask has no effect under
#      `--permission-mode auto`, and a deny reaches the agent in every mode;
#    - a repository that the hook cannot be sure of, or a status that fails: an ask.
#    The forms with paths look only at those paths when they are plain words, so an
#    unrelated change does not block them. `--pathspec-from-file` counts as the whole
#    tree. Taking paths from a tree-ish counts the untracked and ignored files that it
#    would overwrite too. `clean` counts what it deletes, the others tracked changes.
#    `checkout --ours` and `--theirs` do not count a path that a rebase, merge,
#    cherry-pick or revert left in conflict.
#    The repository is the payload's `cwd`, moved by each `cd <dir>` before the git
#    command, then by `git -C <dir>`. The status runs without GIT_DIR, GIT_WORK_TREE
#    and GIT_INDEX_FILE, with core.fsmonitor off so that it runs no program that the
#    repository names, and with --no-optional-locks so that it takes no lock. The
#    command itself inherits those variables, so when one is set the hook asks.
#
# 2. AN ASK -- a forced push, deleting a remote branch, push --mirror, branch -D,
#    filter-branch and filter-repo, stash drop and clear, restore onto the worktree,
#    read-tree -u, worktree remove --force, and `checkout -B`, `switch -C`,
#    `branch -f` or a forced `branch -M|-C` onto a branch that exists. Each has a
#    routine use and no status that settles it. The systemMessage reaches the person
#    in every permission mode.
#
#    A harness can take an ask for a yes. There, each of these is a deny, except two
#    steps that skills run as cleanup: deleting a remote branch that is not one of the
#    `trunks`, and removing a worktree. GUARD_ASK_ENFORCED says which kind of harness
#    it is: 0 when it does not enforce an ask, 1 when it does. Without it the hook
#    recognizes ZCode by its payload.
#
# A deny wins over an ask when a command has both. `stash push` is not here, because it
# moves work and does not drop it. Neither is `checkout <word>` when the word is a
# commit: git carries local changes over, or refuses.
#
# It needs jq. Without python3, or on an error in one of the two scripts beside it, the
# command is read as it was written.
set -euo pipefail

# Without jq the hook cannot read its input. Say so on each call (this JSON is written
# by hand), because a silent allow looks the same as a clean check.
if ! command -v jq >/dev/null 2>&1; then
    cat >/dev/null
    printf '%s\n' '{"systemMessage":"git-guard: jq not on PATH, so this Bash command was NOT checked for destructive git actions. Install jq to re-arm the guard."}'
    exit 0
fi

input=$(cat)
command=$(jq -r '.tool_input.command // empty' <<<"$input")
# A heredoc that only becomes a commit message is not code. heredoc_data.py drops its
# body, so a message that quotes a git command does not read as one. Every other
# heredoc stays, since `bash <<EOF` runs it.
if [[ $command == *'<<'* ]]; then
    if stripped=$(python3 "${BASH_SOURCE[0]%/*}/heredoc_data.py" <<<"$command" 2>/dev/null); then
        command=$stripped
    fi
fi
cwd=$(jq -r '.cwd // empty' <<<"$input")
[ -n "$cwd" ] || cwd="${CLAUDE_PROJECT_DIR:-$PWD}"

# ZCode adds fields of its own, in camelCase, to the input. An environment variable
# would not do: Claude Code started from a ZCode terminal inherits it.
case "${GUARD_ASK_ENFORCED:-}" in
    0) ask_unenforced=1 ;;
    1) ask_unenforced= ;;
    *) ask_unenforced=$(jq -r 'if has("hookEventName") or has("transcriptPath") then "1" else empty end' <<<"$input") ;;
esac

# A path held in a variable the command assigns at its start
# (`t=/abs/path` then `git -C "$t" ...`) is substituted in, so the checks
# below see the repo the shell will use. shell_vars.py's header says which
# assignments count; anything else is left as written, and the hook asks.
if [[ $command == *'$'* && $command =~ (^|[[:space:]\;\&])[a-z_][a-z0-9_]*= ]]; then
    if resolved=$(python3 "${BASH_SOURCE[0]%/*}/shell_vars.py" <<<"$command" 2>/dev/null); then
        command=$resolved
    fi
fi

# A short-option cluster or long flag carrying -f/--force (e.g. -f, -uf,
# -fd, --force), but not the safe long forms that refuse to overwrite work
# they haven't seen.
force_flag_re='(^|[[:space:]])-[a-zA-Z]*f[a-zA-Z]*([[:space:]]|$)|(^|[[:space:]])--force([[:space:]]|$)'
safe_force_re='--force-with-lease|--force-if-includes'

# --- Tier 1: state-checked ----------------------------------------------

# resolve_dir <path-word> <base>: print an absolute dir, or nothing when it
# can't be known without running the shell (variables, substitutions, `-`).
resolve_dir() {
    local p=$1 base=$2
    p=${p%\"}; p=${p#\"}; p=${p%\'}; p=${p#\'}
    case "$p" in
        ''|-|*'$'*|*'`'*) return 0 ;;
        '~') p=$HOME ;;
        '~/'*) p=$HOME/${p#\~/} ;;
    esac
    case "$p" in
        /*) printf '%s\n' "$p" ;;
        *) [ -n "$base" ] && printf '%s\n' "$base/$p" ;;
    esac
    return 0
}

# sub_args <text> <subcommand>: for each `git [global opts] <subcommand>` in
# <text>, print the words after the subcommand up to the next shell
# separator, one invocation per line. The subcommand must sit in git's
# subcommand position, so a commit message mentioning it doesn't count.
sub_args() {
    local line i
    local -a w
    while IFS= read -r line; do
        read -ra w <<<"$line"
        for i in "${!w[@]}"; do
            if [ "${w[$i]}" = "$2" ]; then
                printf '%s\n' "${w[*]:i+1}"
                break
            fi
        done
    done < <(grep -oE "(^|[^[:alnum:]_-])git(([[:space:]]+-[Cc][[:space:]]+[^[:space:]]+)|([[:space:]]+-[^[:space:]]+))*[[:space:]]+$2([[:space:]][^;&|()<>]*)?" <<<"$1" || true)
}

co_first=""; co_paths=(); co_whole=0; co_single=0; co_side=0; rm_paths=()

# parse_checkout <args>: succeed when `git checkout <args>` may write paths
# into the worktree (`checkout [<tree-ish>] [--] <paths>`), setting
#   co_first  -- a word that is the tree-ish if it resolves as one (else a path)
#   co_paths  -- the remaining pathspecs (empty: unknown, check the whole tree)
#   co_whole  -- 1 when --pathspec-from-file names the paths: the whole tree
#                is the target, and the option's value is neither a pathspec
#                nor a tree-ish
#   co_single -- 1 for a lone word with no `--`: a branch switch when it
#                resolves as a commit, a path discard otherwise (the caller
#                decides, in the target repo)
#   co_side   -- 1 for --ours or --theirs, which take one side of a conflict
# -b/-B/--orphan take a start point, never paths.
parse_checkout() {
    local t dd=0 pathopt=0 skip=0
    local -a w pos=() after=()
    read -ra w <<<"$1"
    co_first=""; co_paths=(); co_whole=0; co_single=0; co_side=0
    for t in "${w[@]}"; do
        if [ "$skip" = 1 ]; then skip=0; continue; fi
        if [ "$dd" = 1 ]; then after+=("$t"); continue; fi
        case "$t" in
            --) dd=1 ;;
            -b|-B|--orphan|--orphan=*|-[a-zA-Z]*[bB]) return 1 ;;
            --pathspec-from-file) co_whole=1; skip=1 ;;
            --pathspec-from-file=*) co_whole=1 ;;
            --ours|--theirs) pathopt=1; co_side=1 ;;
            --conflict=*|-p|--patch) pathopt=1 ;;
            -*) ;;
            *) pos+=("$t") ;;
        esac
    done
    if [ "$co_whole" = 1 ]; then
        co_first=${pos[0]:-}
    elif [ "$dd" = 1 ] && [ "${#after[@]}" -gt 0 ]; then
        co_first=${pos[0]:-}
        co_paths=("${pos[@]:1}" "${after[@]}")
    elif [ "${#pos[@]}" -ge 2 ]; then
        co_first=${pos[0]}
        co_paths=("${pos[@]:1}")
    elif [ "$pathopt" = 1 ]; then
        co_paths=("${pos[@]}")
    elif [ "$dd" = 0 ] && [ "${#pos[@]}" = 1 ]; then
        co_single=1
        co_paths=("${pos[0]}")
    else
        return 1
    fi
    return 0
}

# parse_rm <args>: succeed when `git rm <args>` deletes worktree files it
# would otherwise refuse to (-f, without --cached or a dry run), setting
# rm_paths to the named pathspecs (empty: unknown, check the whole tree --
# always so under --pathspec-from-file, whose value is not a pathspec).
parse_rm() {
    local t dd=0 force=0 whole=0 skip=0
    local -a w
    read -ra w <<<"$1"
    rm_paths=()
    for t in "${w[@]}"; do
        if [ "$skip" = 1 ]; then skip=0; continue; fi
        if [ "$dd" = 1 ]; then rm_paths+=("$t"); continue; fi
        case "$t" in
            --) dd=1 ;;
            --cached|-n|--dry-run) return 1 ;;
            --force) force=1 ;;
            --pathspec-from-file) whole=1; skip=1 ;;
            --pathspec-from-file=*) whole=1 ;;
            --*) ;;
            -*f*) force=1 ;;
            -*) ;;
            *) rm_paths+=("$t") ;;
        esac
    done
    [ "$whole" = 0 ] || rm_paths=()
    [ "$force" = 1 ]
}

# branch_reset <text>: print the branch a command would force onto a new
# commit, if any: `checkout -B <b>`, `switch -C <b>` (--force-create),
# `branch -f <b> [<start>]` (--force), and the target of a forced rename or
# copy, `branch -M|-C [<old>] <new>` (or -m/-c with -f).
branch_reset() {
    local args t prev sub force move skip
    local -a w pos
    for sub in checkout switch; do
        while IFS= read -r args; do
            read -ra w <<<"$args"
            prev=""
            for t in "${w[@]}"; do
                case "$sub:$prev" in
                    checkout:-B|checkout:-[a-zA-Z]*B|switch:-C|switch:-[a-zA-Z]*C|switch:--force-create)
                        printf '%s\n' "$t"; return 0 ;;
                esac
                prev=$t
            done
        done < <(sub_args "$1" "$sub")
    done
    while IFS= read -r args; do
        read -ra w <<<"$args"
        force=0; move=0; skip=0; pos=()
        for t in "${w[@]}"; do
            if [ "$skip" = 1 ]; then skip=0; continue; fi
            case "$t" in
                --force) force=1 ;;
                --move|--copy) move=1 ;;
                -d|--delete) move=2 ;;
                -u|--set-upstream-to|--contains|--no-contains|--merged|--no-merged|--points-at|--sort|--format) skip=1 ;;
                --*) ;;
                -*)
                    case "$t" in *f*) force=1 ;; esac
                    case "$t" in *[MC]*) force=1; move=1 ;; *[mc]*) move=1 ;; esac
                    case "$t" in *[dD]*) move=2 ;; esac
                    ;;
                *) pos+=("$t") ;;
            esac
        done
        if [ "$force" = 1 ] && [ "$move" != 2 ] && [ "${#pos[@]}" -gt 0 ]; then
            if [ "$move" = 1 ]; then
                printf '%s\n' "${pos[${#pos[@]}-1]}"
            else
                printf '%s\n' "${pos[0]}"
            fi
            return 0
        fi
    done < <(sub_args "$1" branch)
}

# classify <segment> [loose]: which tier-1 operation this git segment is, if
# any, keyed on git's subcommand position (sub_args).
#   tracked   -- loses tracked changes (reset --hard, checkout ., forced
#                checkout/switch)
#   untracked -- loses untracked files (clean -f); untracked+ignored with -x
#   paths     -- overwrites named paths (checkout [<tree-ish>] [--] <paths>,
#                or a lone checkout word that may not be a commit)
#   rmpaths   -- deletes named paths even when modified (rm -f)
# With `loose`, a tier-1 verb and its flag anywhere in the text also count
# (as `loose`): that is the whole-command test that decides whether the
# whitelist walk runs, so a git spelled through a variable or alias still
# can't be allowed silently. The per-segment state check uses the strict
# form only.
classify() {
    local seg=$1 a
    while IFS= read -r a; do
        if [[ " $a " =~ [[:space:]]--ha(r|rd)?[[:space:]] ]]; then echo tracked; return; fi
    done < <(sub_args "$seg" reset)
    while IFS= read -r a; do
        if [[ $a =~ ^(--[[:space:]]+)?\.([[:space:]]|$) ]]; then echo tracked; return; fi
    done < <(sub_args "$seg" checkout)
    while IFS= read -r a; do
        if grep -qE -- "$force_flag_re|--discard-changes\b" <<<"$a"; then echo tracked; return; fi
    done < <(sub_args "$seg" checkout; sub_args "$seg" switch)
    while IFS= read -r a; do
        if grep -qE -- "$force_flag_re" <<<"$a"; then
            if grep -qE -- '(^|[[:space:]])-[a-zA-Z]*[xX][a-zA-Z]*([[:space:]]|$)' <<<"$a"; then
                echo ignored
            else
                echo untracked
            fi
            return
        fi
    done < <(sub_args "$seg" clean)
    while IFS= read -r a; do
        if parse_checkout "$a"; then echo paths; return; fi
    done < <(sub_args "$seg" checkout)
    while IFS= read -r a; do
        if parse_rm "$a"; then echo rmpaths; return; fi
    done < <(sub_args "$seg" rm)
    [ "${2:-}" = loose ] || return 0
    # An `rm` where a program name goes -- the start of a line or a list
    # element, or the program a launcher runs (find -exec, xargs, sudo) --
    # is the shell's rm, not `git rm`, so its force flag is no git op.
    # `git rm`, and git through a variable (`$g rm -f`), keep a word before
    # `rm` that is not a launcher, and still count. The placeholder has no
    # word boundary in it, so `\brm\b` below cannot match inside it.
    local git_seg
    git_seg=$(sed -E \
        -e 's/(^|[^[:alnum:]_-])(-exec|-execdir|-ok|-okdir|xargs|sudo|doas|command|exec|nohup|time|nice)[[:space:]]+rm([[:space:]]|$)/\1\2 shellrm\3/g' \
        -e 's/(^|[;&|(])[[:space:]]*rm([[:space:]]|$)/\1 shellrm\2/g' <<<"$seg")
    if { grep -qE '\breset\b' <<<"$seg" && grep -qE -- '--ha(rd?)?\b' <<<"$seg"; } \
        || grep -qE '\bcheckout\b[[:space:]]+(--[[:space:]]+)?\.([[:space:]]|$)' <<<"$seg" \
        || { grep -qE '\b(checkout|switch|clean|rm)\b' <<<"$git_seg" \
             && grep -qE -- "$force_flag_re|--discard-changes\b" <<<"$git_seg"; }; then
        echo loose
    fi
}

# Only look at commands that invoke git -- however it's spelled -- or carry
# a tier-1 verb even with no git word in sight (git through a variable or
# alias). The shell's own `rm` is not one: classify skips it.
git_word_re='(^|[^[:alnum:]_-])git([[:space:]]|$)'
if ! [[ $command =~ $git_word_re ]] && [ -z "$(classify "$command" loose)" ]; then
    exit 0
fi

dirty_lines=""    # "in <repo>:" then "  <porcelain line>" per dirty path
count=0
unverified=""     # human-readable why, when a tier-1 op's repo can't be read
dir=$cwd

# A clean-tree verdict is only as good as the guard's idea of which repo the
# command acts on. The segment walk below models exactly two ways to move it:
# a bare `cd <path>` and a `git -C <path>` right after `git`. This is
# a list of what it can follow, and not of what it cannot: when a tier-1 verb appears
# anywhere, a silent allow needs EVERY segment (split on && ; newline only) to be one of
#     cd <word>
#     git [-C <word>] <subcommand> <word>...
#     set <-flags|+flags|-[flags]o name>...    (shell options only: they move
#                                               no repo)
# with <word> free of quotes, $, backticks, globs, redirects and | & ( ) { }.
# Anything else makes the op unverified -> ask. A dirty repo the walk CAN resolve still denies.
plain_word='[A-Za-z0-9_./:@=+,~^%-]+'
plain_cd="^cd[[:space:]]+${plain_word}\$"
plain_git="^git([[:space:]]+-C[[:space:]]+${plain_word})?[[:space:]]+[a-z][a-z-]*([[:space:]]+${plain_word})*\$"
plain_set='^set([[:space:]]+([-+][a-zA-Z]*o[[:space:]]+[a-z]+|[-+][a-zA-Z]+))+$'
unmodeled=""
tier1=$(classify "$command" loose)
resets=$(branch_reset "$command")
if [ -n "$tier1" ] || [ -n "$resets" ]; then
    while IFS= read -r s; do
        s=$(sed -E 's/^[[:space:]]+//; s/[[:space:]]+$//' <<<"$s")
        [ -n "$s" ] || continue
        if ! [[ $s =~ $plain_cd || $s =~ $plain_git || $s =~ $plain_set ]]; then
            unmodeled="'$s' is outside the plain 'cd <path>' / 'git [-C <path>] <subcommand> <args>' shapes the guard can follow"
            break
        fi
    done < <(awk '{ gsub(/&&|;/, "\n"); print }' <<<"$command")
fi
# The status below runs with these cleared; the command itself inherits
# them, and git then acts on the repo they name, not the one checked.
inherited=""
for v in GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE; do
    if [ -n "${!v:-}" ]; then inherited+="${inherited:+, }$v"; fi
done
inherited_why=""
[ -z "$inherited" ] || inherited_why="runs with $inherited set in its environment, so git acts on the repo that names rather than the one checked"
# Set up front, not when the walk reaches the op: a shape outside the
# grammar can hide the op from the walk entirely. The walk still runs, so a
# dirty repo it can resolve still denies.
unverified=""
[ -z "$tier1" ] || unverified=${unmodeled:-$inherited_why}
# Every git call below runs with the inherited repo-selecting variables
# cleared and core.fsmonitor off, so the check never runs a program the
# repo's config names. status/rev-parse/ls-tree/show-ref run no hooks.
gitq=(env -u GIT_DIR -u GIT_WORK_TREE -u GIT_INDEX_FILE git -c core.fsmonitor=false)
branch_why=""     # tier-2 reason for checkout -B / switch -C / branch -f
plain_word_re="^${plain_word}\$"

# all_plain <word>...: every word is a plain literal, usable as a pathspec.
all_plain() {
    local p
    for p in "$@"; do [[ $p =~ $plain_word_re ]] || return 1; done
}

while IFS= read -r seg; do
    seg=$(sed -E 's/^[[:space:]]+//; s/[[:space:]]+$//' <<<"$seg")
    [ -n "$seg" ] || continue
    if [[ $seg =~ ^cd([[:space:]]+([^[:space:]]+))?[[:space:]]*$ ]]; then
        if [ -n "${BASH_REMATCH[2]:-}" ]; then
            dir=$(resolve_dir "${BASH_REMATCH[2]}" "$dir")
        else
            dir=$HOME
        fi
        continue
    fi
    if [[ $seg =~ ^cd([[:space:]]|$) ]]; then
        # A cd the regex above can't read (quoted path with a space, extra
        # args): every later segment's repo is unknown.
        dir=""
        continue
    fi
    [[ $seg =~ $git_word_re ]] || continue

    gdir=$dir
    if [[ $seg =~ (^|[[:space:]])git[[:space:]]+-C[[:space:]]+([^[:space:]]+) ]]; then
        gdir=$(resolve_dir "${BASH_REMATCH[2]}" "$gdir")
    fi

    # checkout -B / switch -C / branch -f: asks when the branch already exists, or when
    # the repo it would be looked up in isn't known.
    b=$(branch_reset "$seg")
    if [ -n "$b" ] && [ -z "$branch_why" ]; then
        if [ -n "$unmodeled$inherited_why" ] || [ -z "$gdir" ] || ! [[ $b =~ $plain_word_re ]]; then
            branch_why="the guard can't tell whether branch '$b' already exists"
        else
            rc=0
            "${gitq[@]}" -C "$gdir" show-ref --verify -q "refs/heads/$b" 2>/dev/null || rc=$?
            if [ "$rc" = 0 ]; then
                branch_why="branch '$b' already exists"
            elif [ "$rc" != 1 ]; then
                branch_why="the guard couldn't look up branch '$b' in $gdir"
            fi
        fi
    fi

    op=$(classify "$seg")
    [ -n "$op" ] || continue

    # Global options before the subcommand: only a lone `-C <path>` is modelled.
    if [[ $seg =~ (^|[[:space:]])git[[:space:]]+- ]] \
        && ! [[ $seg =~ (^|[[:space:]])git[[:space:]]+-C[[:space:]]+[^-[:space:]][^[:space:]]*[[:space:]]+[a-z] ]]; then
        unverified="'$seg' passes git options before the subcommand that the guard doesn't model"
        continue
    fi
    if [ -z "$gdir" ]; then
        unverified="couldn't tell which repo '$seg' runs in (a variable, substitution or 'cd -' in the path; a variable is followed only when the command assigns it a plain path at its start)"
        continue
    fi
    g=("${gitq[@]}" -C "$gdir" --no-optional-locks)

    # Which changes the op destroys, scoped to its pathspecs when they are
    # plain words (otherwise the whole tree).
    treeish=""
    pathspec=()
    case "$op" in
        tracked)   uflags=(-uno) ;;
        untracked) uflags=(-unormal) ;;
        ignored)   uflags=(-unormal --ignored) ;;
        paths)
            uflags=(-uno)
            parse_checkout "$(sub_args "$seg" checkout | head -n 1)" || true
            # A lone word that resolves as a commit is a branch switch, which
            # carries local changes or refuses; otherwise git reads it as a
            # pathspec and discards its changes.
            if [ "$co_single" = 1 ] \
                && "${g[@]}" rev-parse -q --verify "${co_paths[0]}^{commit}" >/dev/null 2>&1; then
                continue
            fi
            p=("${co_paths[@]}")
            if [ -n "$co_first" ]; then
                if "${g[@]}" rev-parse -q --verify "$co_first^{tree}" >/dev/null 2>&1; then
                    treeish=$co_first
                else
                    p=("$co_first" "${p[@]}")
                fi
            fi
            if [ "$co_whole" = 0 ] && [ "${#p[@]}" -gt 0 ] && all_plain "${p[@]}"; then
                pathspec=(-- "${p[@]}")
            fi
            ;;
        rmpaths)
            uflags=(-uno)
            parse_rm "$(sub_args "$seg" rm | head -n 1)" || true
            if [ "${#rm_paths[@]}" -gt 0 ] && all_plain "${rm_paths[@]}"; then
                pathspec=(-- "${rm_paths[@]}")
            fi
            ;;
    esac
    if ! status=$("${g[@]}" status --porcelain "${uflags[@]}" "${pathspec[@]}" 2>/dev/null); then
        unverified="'git status' failed in $gdir, so the tree's state is unknown"
        continue
    fi
    # Taking one side of a conflict, in paths that the command names, during a
    # rebase, merge, cherry-pick or revert: the commits have both sides, and
    # `checkout -m` makes the conflict again. Every other change still counts.
    if [ "$op" = paths ] && [ "$co_side" = 1 ] && [ -z "$treeish" ] \
        && [ "${#pathspec[@]}" -gt 0 ]; then
        for ref in REBASE_HEAD MERGE_HEAD CHERRY_PICK_HEAD REVERT_HEAD; do
            if "${g[@]}" rev-parse -q --verify "$ref" >/dev/null 2>&1; then
                status=$(grep -vE '^(DD|AU|UD|UA|DU|AA|UU) ' <<<"$status" || true)
                break
            fi
        done
    fi
    # clean leaves tracked changes alone: count only what it deletes.
    if [ "$op" = untracked ] || [ "$op" = ignored ]; then
        status=$(grep -E '^(\?\?|!!) ' <<<"$status" || true)
    fi
    # Checking paths out of a tree-ish also overwrites untracked and ignored
    # files that exist in that tree-ish.
    if [ -n "$treeish" ]; then
        if ! untracked=$("${g[@]}" status --porcelain -uall --ignored=traditional "${pathspec[@]}" 2>/dev/null) \
            || ! intree=$("${g[@]}" ls-tree -r --name-only --full-tree "$treeish" 2>/dev/null); then
            unverified="'git status' failed in $gdir, so the tree's state is unknown"
            continue
        fi
        hit=$(sed -nE 's/^(\?\?|!!) //p' <<<"$untracked" | grep -Fx -f <(printf '%s\n' "$intree") || true)
        if [ -n "$hit" ]; then
            hit=$(grep -Fx -f <(sed 's/^/?? /' <<<"$hit"; sed 's/^/!! /' <<<"$hit") <<<"$untracked" || true)
            status+="${status:+$'\n'}$hit"
        fi
    fi
    if [ -n "$status" ]; then
        count=$((count + $(grep -c . <<<"$status")))
        dirty_lines+="in $gdir:"$'\n'$(sed 's/^/  /' <<<"$status")$'\n'
    fi
done < <(awk '{ gsub(/&&|\|\||;|\|/, "\n"); print }' <<<"$command")

if [ "$count" -gt 0 ]; then
    # awk, not `grep . | head -n 21`: head exits after 21 lines, grep is still
    # writing, takes SIGPIPE, and under pipefail the assignment's status (141)
    # kills this hook before it answers. awk reads all of it and prints 21.
    listing=$(awk 'length && n++ < 21' <<<"$dirty_lines")
    if [ "$count" -gt 20 ]; then listing+=$'\n'"  ... ($count dirty paths in all)"; fi
    reason="This git command would discard uncommitted work -- the working tree is dirty ($count path(s), from git status --porcelain):
$listing
Denied rather than asked: an ask is a silent no-op under auto permission mode. Do not retry around this. Ask the user whether these changes can be lost -- they may be another session's work in a shared checkout -- or commit/stash them first."
    jq -n --arg reason "$reason" --arg count "$count" '{
        systemMessage: ("⛔ DESTRUCTIVE GIT COMMAND DENIED: dirty tree (" + $count + " path(s)); the agent was told to ask you first."),
        hookSpecificOutput: {
            hookEventName: "PreToolUse",
            permissionDecision: "deny",
            permissionDecisionReason: $reason,
            additionalContext: $reason
        }
    }'
    exit 0
fi

# --- Tier 2: ask -------------------------------------------------------

reason=""
# A routine step is one git command, and never deletes a trunk branch.
routine=""
trunks="main experimental"
single_segment=""
[[ $command == *[\;\&\|]* || $command == *$'\n'* ]] || single_segment=1
if [ -n "$unverified" ]; then
    reason="This git command discards uncommitted work if the tree is dirty, and the guard $unverified. Run 'git status --short' in that repo first; if anything is listed that isn't yours to drop, stop and ask the user."
fi

# git checkout -B / switch -C / branch -f (or a forced branch rename/copy)
# onto an existing branch: moves its pointer, leaving commits only on the old
# tip reachable from the reflog alone.
if [ -z "$reason" ] && [ -n "$branch_why" ]; then
    reason="This resets a branch pointer ('checkout -B' / 'switch -C' / 'branch -f' / 'branch -M|-C') and $branch_why. Commits only on its current tip stop being reachable from any branch. Confirm they are safe to drop, or create a new branch instead."
fi

# git read-tree -u (with -m or --reset): writes the read tree into the
# working tree, overwriting local changes to the paths it updates.
if [ -z "$reason" ]; then
    while IFS= read -r a; do
        if [[ " $a " =~ [[:space:]](-[a-zA-Z]*u[a-zA-Z]*|--update)[[:space:]] ]]; then
            reason="'git read-tree -u' writes the tree it reads into the working tree, overwriting uncommitted changes to the paths it updates. Confirm nothing uncommitted is about to be lost."
            break
        fi
    done < <(sub_args "$command" read-tree)
fi

# git push --force / -f
if [ -z "$reason" ] && grep -qE '\bpush\b' <<<"$command" \
    && grep -qE -- "$force_flag_re" <<<"$command" \
    && ! grep -qE -- "$safe_force_re" <<<"$command"; then
    reason="This looks like a force push (--force/-f, not --force-with-lease) -- it can overwrite remote history and silently discard someone else's commits. Confirm this is intended, or use --force-with-lease so it fails instead of overwriting unseen work."
fi

# git push --delete / -d <ref>, or the :branch colon-refspec deletion form
if [ -z "$reason" ] && grep -qE '\bpush\b' <<<"$command" \
    && grep -qE -- '--delete\b|(^|[[:space:]])-d([[:space:]]|$)|[[:space:]]:[A-Za-z]' <<<"$command"; then
    reason="This looks like it deletes a remote branch or tag. Confirm the ref is actually meant to go -- this is the routine post-merge cleanup step in the ship skill, but is otherwise hard to undo once someone else has fetched it."
    if [ -n "$single_segment" ] \
        && ! grep -qE "(^|[[:space:]:/'\"])(${trunks// /|})(['\"[:space:]]|\$)" <<<"$command"; then
        routine=1
    fi
fi

# git branch -D (force delete, unlike the plain -d the ship skill uses for
# its own already-merged post-PR cleanup)
# -d/--delete together with -f/--force is the same force delete.
branch_force_delete() {
    local a
    while IFS= read -r a; do
        a=" $a "
        if [[ $a =~ [[:space:]](-[a-zA-Z]*d[a-zA-Z]*|--delete)[[:space:]] ]] \
            && [[ $a =~ [[:space:]](-[a-zA-Z]*f[a-zA-Z]*|--force)[[:space:]] ]]; then
            return 0
        fi
    done < <(sub_args "$1" branch)
    return 1
}
if [ -z "$reason" ] && { { grep -qE '\bbranch\b' <<<"$command" \
    && grep -qE -- '(^|[[:space:]])-[a-zA-Z]*D[a-zA-Z]*([[:space:]]|$)' <<<"$command"; } \
    || branch_force_delete "$command"; }; then
    reason="'-D' force-deletes a branch even if it has commits not merged anywhere else -- unlike the plain '-d' the ship skill uses for its already-merged post-PR cleanup. Confirm the branch's commits are actually safe to lose."
fi

# history rewriting
if [ -z "$reason" ] && grep -qE '\b(filter-branch|filter-repo)\b' <<<"$command"; then
    reason="This rewrites repository history wholesale. Confirm this is really intended -- it changes commit hashes for everything downstream and can't be undone once pushed."
fi

# git stash drop / clear
if [ -z "$reason" ] && grep -qE '\bstash\b' <<<"$command" && grep -qE '\b(drop|clear)\b' <<<"$command"; then
    reason="This permanently discards stashed changes with no undo. Confirm the stash isn't still needed."
fi

# git restore onto the working tree -- the modern spelling of `checkout -- .`,
# which tier 1 state-checks. A bare dot asks whatever the other flags are, --staged
# too, which only unstages: these patterns read the whole command and not each part of
# it, and one ask too many is the safe direction. --worktree/-w asks even on a single
# file.
# `restore` is anchored to a following space/EOL, not `\brestore\b`, so a
# path like .../restore-root/ doesn't read as the verb.
# --pathspec-from-file makes the target every path the file lists, so it is
# treated as the whole tree, like a dot.
if [ -z "$reason" ] && grep -qE '\brestore([[:space:]]|$)' <<<"$command" \
    && { grep -qE -- '(^|[[:space:]])--worktree([[:space:]]|$)|(^|[[:space:]])-[wW]([[:space:]]|$)|(^|[[:space:]])--pathspec-from-file([[:space:]=]|$)' <<<"$command" \
         || grep -qE '\brestore([[:space:]]([^;|&]*[[:space:]])?)\.([[:space:]]|$)' <<<"$command"; }; then
    reason="'git restore' onto the working tree discards uncommitted changes with no undo -- the modern spelling of 'git checkout -- .', which this hook also catches. Confirm nothing uncommitted is about to be lost ('--staged .' only unstages but trips too; '--staged <file>' without a dot does not trip)."
fi

# git worktree remove --force: deletes a worktree even when it holds
# uncommitted or unpushed work. Plain `remove` refuses those -- which is what
# makes the forced form worth a pause, and why only it is matched. This is
# also `use-a-worktree`'s documented cleanup step, so expect it when tearing
# down a finished worktree.
if [ -z "$reason" ] && grep -qE '\bworktree([[:space:]]|$)' <<<"$command" \
    && grep -qE '\bremove([[:space:]]|$)' <<<"$command" \
    && grep -qE -- "$force_flag_re" <<<"$command"; then
    reason="'git worktree remove --force' deletes a worktree even when it holds uncommitted or unpushed changes -- plain 'remove' refuses those. Confirm the worktree has nothing unsaved (this is also the use-a-worktree skill's documented cleanup step, so it's expected then)."
    [ -z "$single_segment" ] || routine=1
fi

# git push --mirror: makes the remote exactly match local, deleting every
# remote branch and tag that does not exist locally -- far wider than
# --force, which only rewrites the refs actually named.
if [ -z "$reason" ] && grep -qE '\bpush\b' <<<"$command" \
    && grep -qE -- '(^|[[:space:]])--mirror([[:space:]]|$)' <<<"$command"; then
    reason="'git push --mirror' makes the remote exactly match local -- it deletes every remote branch and tag that does not exist locally, not just the refs named. Confirm that is really intended."
fi

if [ -n "$reason" ]; then
    decision=ask
    if [ -n "$ask_unenforced" ] && [ -z "$routine" ]; then
        decision=deny
        reason="$reason

Denied rather than asked: this harness does not enforce an ask, so a deny is the only pause that holds. Do not retry around this. Stop and report; if the command is really intended, the user can run it by hand."
    fi
    jq -n --arg reason "$reason" --arg decision "$decision" '{
        systemMessage: ("⚠️  DESTRUCTIVE GIT COMMAND: " + $reason),
        hookSpecificOutput: {
            hookEventName: "PreToolUse",
            permissionDecision: $decision,
            permissionDecisionReason: $reason,
            additionalContext: $reason
        }
    }'
fi

exit 0
