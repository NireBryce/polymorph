#!/usr/bin/env bash
# SessionStart hook. Hands the agent the repo state AGENTS.md otherwise asks
# it to check -- which machine, which branch, whether this is the shared
# checkout or a worktree (skill use-a-worktree), how dirty the tree is --
# as additionalContext, so it is in context before the first tool call.
#
# Also wires .githooks/ when it isn't: `git config core.hooksPath .githooks`
# is exactly what `just install-hooks` runs, repo-local and idempotent.
# Without it the commit-msg trailer fixup and the pre-commit docs and lint
# checks silently don't run. The config lives in the common .git/config, so
# one set covers every worktree. A hooksPath set to something else is
# reported and left alone.
#
# Ported from NireBryce/nixos-configs `.agents/hooks/session-start.sh`
# (2026-12-08, at fce92a56), without its `just agent` helper line and its
# guard-check line: this repo has neither. Issue numbers are that repo's.
#
# Cheap and never failing: no `set -e`, every git call guarded, exit 0
# always.
#
# Output: JSON hookSpecificOutput.additionalContext when jq exists; without
# jq, the same text as plain stdout, which SessionStart also adds to
# context, plus a line saying jq is missing -- the guard hooks in this
# directory are unarmed without it.
#
# Fixture tests: tests/test_guards.py.
set -uo pipefail
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE

input=$(cat 2>/dev/null || true)
cwd=""
if command -v jq >/dev/null 2>&1; then
    cwd=$(jq -r '.cwd // empty' <<<"$input" 2>/dev/null || true)
fi
[ -n "$cwd" ] || cwd="${CLAUDE_PROJECT_DIR:-$PWD}"

lines=()
lines+=("hostname: $(hostname 2>/dev/null || uname -n 2>/dev/null)")

if root=$(git -C "$cwd" rev-parse --show-toplevel 2>/dev/null); then
    branch=$(git -C "$root" branch --show-current 2>/dev/null || true)
    [ -n "$branch" ] || branch="(detached at $(git -C "$root" rev-parse --short HEAD 2>/dev/null || echo '?'))"
    lines+=("branch: $branch")

    gitdir=$(git -C "$root" rev-parse --absolute-git-dir 2>/dev/null || true)
    common=$(cd "$root" 2>/dev/null && cd "$(git rev-parse --git-common-dir 2>/dev/null)" 2>/dev/null && pwd -P || true)
    if [ -n "$gitdir" ] && [ -n "$common" ] && [ "$(cd "$gitdir" && pwd -P)" != "$common" ]; then
        lines+=("worktree: $root is a LINKED worktree (main checkout's .git: $common)")
    else
        lines+=("worktree: $root is the main checkout -- shared with other sessions; branch/commit work goes in a worktree (skill use-a-worktree)")
    fi

    dirty=$(git -C "$root" --no-optional-locks status --porcelain 2>/dev/null | grep -c . || true)
    lines+=("dirty paths (git status --porcelain): ${dirty:-?}")

    # A separate clone acts on stale state unless it says so (nixos-configs
    # #458). Counted against the last-fetched ref -- no network at session
    # start, so "no line" means "not behind what was last fetched". Only on
    # experimental itself: a feature branch is behind the trunk by design.
    if [ "$(git -C "$root" branch --show-current 2>/dev/null)" = experimental ] \
        && behind=$(git -C "$root" --no-optional-locks rev-list --count \
                HEAD..origin/experimental 2>/dev/null) \
        && [ "${behind:-0}" -gt 0 ] 2>/dev/null; then
        lines+=("behind origin/experimental: $behind commit(s) -- this checkout is stale; fetch before trusting it")
    fi

    lines+=("git worktree list:")
    while IFS= read -r wt; do
        lines+=("  $wt")
    done < <(git -C "$root" worktree list 2>/dev/null || true)

    hooks_path=$(git -C "$root" config core.hooksPath 2>/dev/null || true)
    # The value (relative to the worktree top, or absolute) counts as wired
    # when it resolves to this checkout's .githooks or the main checkout's.
    case "$hooks_path" in
        '') hp_real= ;;
        /*) hp_real=$(realpath -q "$hooks_path" || true) ;;
        *) hp_real=$(realpath -q "$root/$hooks_path" || true) ;;
    esac
    hp_main=$(git -C "$root" worktree list --porcelain 2>/dev/null | sed -n '1s/^worktree //p')
    if [ -n "$hp_real" ] && [ -d "$hp_real" ] \
        && { [ "$hp_real" = "$(realpath -q "$root/.githooks" || true)" ] \
            || [ "$hp_real" = "$(realpath -q "${hp_main:-$root}/.githooks" || true)" ]; }; then
        lines+=("core.hooksPath: $hooks_path (this repo's .githooks; commit-msg trailer and face checks and pre-commit docs and lint active)")
    elif [ -n "$hooks_path" ]; then
        lines+=("core.hooksPath: '$hooks_path', not .githooks -- left alone; the trailer fixup and pre-commit checks are not active ('just install-hooks' to switch)")
    elif [ -d "$root/.githooks" ] && git -C "$root" config core.hooksPath .githooks 2>/dev/null; then
        lines+=("core.hooksPath: was '${hooks_path:-unset}', set it to .githooks just now (what 'just install-hooks' does)")
    else
        lines+=("core.hooksPath: '${hooks_path:-unset}', not .githooks, and setting it failed -- run 'just install-hooks'")
    fi
else
    lines+=("git: $cwd is not inside a git repo")
fi

# Printed outside the git branch because it holds in any directory. No
# backticks in this string: bash would run them.
lines+=("guards: git-guard matches only the Bash tool. Under another harness, shell or tool it does not run: warn the user before any destructive git command.")

text="Session start state (from .agents/hooks/session-start.sh; re-check before acting if time has passed):"
for line in "${lines[@]}"; do text+=$'\n'"$line"; done

if command -v jq >/dev/null 2>&1; then
    jq -n --arg ctx "$text" '{
        hookSpecificOutput: { hookEventName: "SessionStart", additionalContext: $ctx }
    }' 2>/dev/null && exit 0
fi
printf '%s\n%s\n' "$text" "jq not on PATH: the guard hooks in .agents/hooks/ cannot read their input and are unarmed until it is installed."
exit 0
