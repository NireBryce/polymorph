#!/usr/bin/env bash
# Written by `helen.py hooks sync` from helen, by [hooks] in helen's
# config.toml. Change it there: `helen.py check` fails on an edit here.
# PreToolUse hook for the Bash tool. It stops a git command that would discard
# uncommitted work, and asks before one that can lose commits, stashes or branches. It
# backs up the rule to confirm first, and does not replace it. It does not look at the
# name of a branch; that is for skill `ship`.
#
# git_guard.py, beside this file, decides. Its first lines say how. Two modules beside it
# read a part of a command: shell_vars.py the variables that it assigns at its start, and
# heredoc_data.py the text of a commit message.
#
# 1. DECIDED BY THE STATE OF THE TREE -- `reset --hard`, `checkout .`, `clean -f`, a forced
#    `checkout`, `switch` or `checkout-index`, `checkout [<tree-ish>] [--] <paths>`, a
#    `restore` that writes files, `rm -f` without --cached, and `mv -f`:
#    - nothing would be lost: allowed, with no message. Only a reset that would leave
#      commits in no branch, tag or remote branch asks;
#    - something would be lost: denied, with the paths;
#    - the hook cannot be sure: an ask.
#
# 2. AN ASK -- a forced push, with an option or a `+` before the refspec, deleting a
#    remote branch, push --mirror and --prune, branch -D, filter-branch and filter-repo,
#    stash drop and clear, `restore .` and `restore --worktree` also in a clean tree,
#    read-tree -u, worktree remove --force, `reflog expire` and `delete`,
#    `gc --prune=<when>`, `update-ref -d`, and `checkout -B`, `switch -C`, `branch -f`,
#    `update-ref` or a forced `branch -M|-C` onto a branch that exists.
#
#    A harness can take an ask for a yes. There, each of these is a deny, except two steps
#    that skills run as cleanup: deleting a remote branch that is not one of the `trunks`,
#    and removing a worktree. GUARD_ASK_ENFORCED says which kind of harness it is: 0 when
#    it does not enforce an ask, 1 when it does. Without it the hook recognizes ZCode by
#    its payload.
#
# This file is for the shell because Claude Code runs a command when its hook fails. When
# Python is missing, too old or stops with an error, it says that nothing was checked:
# a silent allow looks the same as a clean check. The JSON is written by hand.
here=${BASH_SOURCE[0]%/*}
if answer=$(python3 -E -s -B "$here/git_guard.py" 2>/dev/null); then
    [ -z "$answer" ] || printf '%s\n' "$answer"
else
    cat >/dev/null
    printf '%s\n' '{"systemMessage":"git-guard: python3 is missing or git_guard.py failed, so this Bash command was NOT checked for destructive git actions. Install Python 3.9 or newer, or run git_guard.py by hand to see its error."}'
fi
exit 0
