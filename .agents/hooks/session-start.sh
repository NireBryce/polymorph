#!/usr/bin/env bash
# Written by `helen.py hooks sync` from helen, by [hooks] in helen's
# config.toml. Change it there: `helen.py check` fails on an edit here.
# SessionStart hook. It gives the agent what it would otherwise have to remember to
# check: the machine, the branch, whether this is the shared checkout or a worktree of
# its own, how much is changed, and whether the checkout is behind.
#
# It also turns on the git hooks of a repository that has a `.githooks` folder, with
# `git config core.hooksPath .githooks`, because without that they do not run and
# nothing says so. The setting is for this clone, and holds for all its worktrees. A
# path that is set to something else is reported and stays.
#
# A repository adds its own lines with `session-start-extra`, an executable beside this
# file in any language. It runs at the top of the repository with the same input, for 10
# seconds at most, and what it prints is added. Its input says in `source` whether this is
# a new session or one after a compaction.
#
# When the repository has the skill `repo-status`, it adds the one line that the skill's
# script prints about files that are out of date and dates that have passed. The script
# asks helen for its newest commit once the files are a week old, and nothing else here
# uses the network.
#
# It is fast and never stops a session: each call is guarded, and it always exits with 0. Without jq it prints the same text as it is, which Claude Code
# takes too.
set -uo pipefail
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE

trunk="experimental"
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd -P)
input=$(cat 2>/dev/null || true)
cwd=""
if command -v jq >/dev/null 2>&1; then
    cwd=$(jq -r '.cwd // empty' <<<"$input" 2>/dev/null || true)
fi
[ -n "$cwd" ] || cwd="${CLAUDE_PROJECT_DIR:-$PWD}"

lines=()
lines+=("hostname: $(hostname 2>/dev/null || uname -n 2>/dev/null)")

# Says whether the git hooks run, when the repository has any.
report_git_hooks() {
    local root=$1 main_checkout set_path real_path=""
    set_path=$(git -C "$root" config core.hooksPath 2>/dev/null || true)
    if [ -z "$set_path" ]; then
        [ -d "$root/.githooks" ] || return 0
        if git -C "$root" config core.hooksPath .githooks 2>/dev/null; then
            lines+=("core.hooksPath: was not set, set it to .githooks just now, so the git hooks of this repository run")
        else
            lines+=("core.hooksPath: not set, and setting it failed, so the git hooks of this repository do not run: git config core.hooksPath .githooks")
        fi
        return 0
    fi
    # The path counts as right when it leads to the hooks of this checkout or of the
    # main one.
    case "$set_path" in
        /*) real_path=$(cd "$set_path" 2>/dev/null && pwd -P) ;;
        *) real_path=$(cd "$root/$set_path" 2>/dev/null && pwd -P) ;;
    esac
    main_checkout=$(git -C "$root" worktree list --porcelain 2>/dev/null | sed -n '1s/^worktree //p')
    if [ -n "$real_path" ] \
        && { [ "$real_path" = "$(cd "$root/.githooks" 2>/dev/null && pwd -P)" ] \
            || [ "$real_path" = "$(cd "${main_checkout:-$root}/.githooks" 2>/dev/null && pwd -P)" ]; }; then
        lines+=("core.hooksPath: $set_path (this repo's .githooks; the git hooks run)")
    elif [ -z "$real_path" ]; then
        lines+=("core.hooksPath: '$set_path' does not exist, so no git hook runs")
    else
        lines+=("core.hooksPath: '$set_path', not .githooks -- left alone; the git hooks of this repository do not run")
    fi
}

if root=$(git -C "$cwd" rev-parse --show-toplevel 2>/dev/null); then
    branch=$(git -C "$root" branch --show-current 2>/dev/null || true)
    lines+=("branch: ${branch:-(detached at $(git -C "$root" rev-parse --short HEAD 2>/dev/null || echo '?'))}")

    git_dir=$(git -C "$root" rev-parse --absolute-git-dir 2>/dev/null || true)
    common_dir=$(cd "$root" 2>/dev/null && cd "$(git rev-parse --git-common-dir 2>/dev/null)" 2>/dev/null && pwd -P || true)
    if [ -n "$git_dir" ] && [ -n "$common_dir" ] && [ "$(cd "$git_dir" && pwd -P)" != "$common_dir" ]; then
        lines+=("worktree: $root is a LINKED worktree (main checkout's .git: $common_dir)")
    else
        lines+=("worktree: $root is the main checkout -- shared with other sessions; branch/commit work goes in a worktree (skill use-a-worktree)")
    fi

    dirty=$(git -C "$root" --no-optional-locks status --porcelain 2>/dev/null | grep -c . || true)
    lines+=("dirty paths (git status --porcelain): ${dirty:-?}")

    # Counted against what was fetched last, so no line does not mean up to date. Only on
    # the trunk: another branch is behind it by design.
    if [ "$branch" = "$trunk" ] \
        && behind=$(git -C "$root" --no-optional-locks rev-list --count "HEAD..origin/$trunk" 2>/dev/null) \
        && [ "${behind:-0}" -gt 0 ] 2>/dev/null; then
        lines+=("behind origin/$trunk: $behind commit(s) -- this checkout is stale; fetch before trusting it")
    fi

    lines+=("git worktree list:")
    while IFS= read -r worktree; do
        lines+=("  $worktree")
    done < <(git -C "$root" worktree list 2>/dev/null || true)

    report_git_hooks "$root"
else
    lines+=("git: $cwd is not inside a git repository")
fi

lines+=("guards: the hooks of Claude Code run only for the tools that .claude/settings.json names. Under another harness, shell or tool they do not run: say so to the user before a command that a guard would stop.")

# Prints what a command prints, with a limit of 10 seconds where `timeout` exists.
limited() {
    if command -v timeout >/dev/null 2>&1; then timeout 10 "$@"; else "$@"; fi
}

for folder in .helen .agents/.helen; do
    status_script="${root:-$cwd}/$folder/skills/remote/repo-status/scripts/repo_status.py"
    [ -f "$status_script" ] && command -v python3 >/dev/null 2>&1 || continue
    due=$(limited python3 -B "$status_script" --brief --repo "${root:-$cwd}" 2>/dev/null)
    status=$?
    [ -z "$due" ] || lines+=("$due -- tell the user")
    # 3 says that it could not check everything, and the line names what.
    case "$status" in 0 | 3) ;; *) lines+=("repo-status failed (exit $status): python3 ${status_script#"$root"/}") ;; esac
done

extra="$here/session-start-extra"
if [ -x "$extra" ]; then
    added=$(cd "${root:-$cwd}" 2>/dev/null && limited "$extra" 2>/dev/null <<<"$input")
    status=$?
    [ -z "$added" ] || lines+=("$added")
    [ "$status" = 0 ] || lines+=("session-start-extra failed (exit $status), so lines of it can be missing: $extra")
elif [ -e "$extra" ]; then
    lines+=("session-start-extra is not executable, so it did not run: $extra")
fi

text="Session start state (from .agents/hooks/session-start.sh; re-check before acting if time has passed):"
for line in "${lines[@]}"; do text+=$'\n'"$line"; done

if command -v jq >/dev/null 2>&1; then
    jq -n --arg context "$text" '{
        hookSpecificOutput: { hookEventName: "SessionStart", additionalContext: $context }
    }' 2>/dev/null && exit 0
fi
printf '%s\n%s\n' "$text" "jq not on PATH: the guard hooks cannot read their input, and check nothing until it is installed."
exit 0
