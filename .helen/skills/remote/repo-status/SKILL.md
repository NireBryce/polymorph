---
name: repo-status
description: Lists what a repository is waiting for, such as newer files in helen, dates that have passed, pull requests that stay open, and docs whose code changed.
when_to_use: Asked what is outstanding, due, overdue or out of date in a repository, or for its status. Also when the line repo-status at the start of a session says that something is due, and when setting up that reminder.
---

# Saying what is due in a repository

**Form:** reference

## Applies to

Use this skill in these cases:

- the user asks what is outstanding, due or out of date in a repository;
- a line that starts with `repo-status:` says that something is due;
- a repository should remind people and agents of these things ("Set up the reminders").

Do not use it for the state of the working tree, which `git status` shows, or for the state of
a machine.

## Why this exists

Nothing in a repository changes when helen gets a newer version, when a token is about to
expire, or when an update waits in a pull request. So nobody looks until something fails. The
script finds such things from the dates and commits that are in the repository already.

## Before you start

`<repo>` is the checkout that you are working in, and `<skill>` is the folder that contains
this file. Read whichever of these files exists, and follow it where it differs from this
one. `<top>` is what `git -C <repo> rev-parse --show-toplevel` prints:

- `<top>/.helen/skills/extensions/repo-status.md`
- `<top>/.agents/.helen/skills/extensions/repo-status.md`

The extension can name a shorter command for the script.

## Get the list

```console
$ python3 <skill>/scripts/repo_status.py --repo <repo>
2 due:
  - wiki/tokens.md:12 "Last checked": 3 entries, the oldest from 118 days ago (limit 90)
  - the files from helen (skills, hooks) are out of date: helen has newer commits. They were last compared with it 9 days ago
      python3 .helen/helen.py sync --all --update
looked at: 2 lock file(s) of helen, 8 dated entries, 1 open pull request(s)
```

The script changes nothing. It exits with 3 when it could not check something, and the line
`not checked` says what. The list can then be incomplete, so do not say that nothing is due.
With `--offline` it uses no network. The settings are in the `[repo-status]` table of
`config.toml`, and the first lines of the script describe them.

Tell the user what is due, and ask before you start on it, unless they asked for the work too.

## What to do about each entry

| Entry | What to do |
| --- | --- |
| The files from helen are out of date | Run the command below the entry in a worktree. Read the diff, because hooks run on the user's computer. Land it as its own pull request (skill `ship`), and not as a part of another change. |
| A date with a label, such as "Last checked" | Check what the line describes, and then change the date. Do not change it without a check. For a token or a key, use skill `maintenance-schedule`. |
| Something expires | Tell the user first. Often only they can renew it (skill `maintenance-schedule`). |
| A pull request is open | Look at its checks and comments, and say why it is still open. |
| Docs may be out of date | Compare each doc with the files that it cites (skill `docs-sync`, or `docs-audit-all` for many). Correct it if it is wrong. The entry stays until the `_Last modified:_` line of the doc, or its last commit, is newer than the changes. |

An entry disappears from the list when it is dealt with. There is no date of the last review,
because somebody could change such a date without doing the work.

## Set up the reminders

Do each of these that the repository does not have:

1. **For agents in Claude Code**, list the hook `session-start` in the `[hooks]` table of
   `config.toml`, and run `helen.py hooks sync`. The hook adds one line when something is due.
2. **For people**, add an executable file `.githooks/post-merge`. Git runs it after a `git pull`
   that brings something new, if `core.hooksPath` is `.githooks`:

   ```sh
   #!/bin/sh
   # Says in one line what is due, after a git pull (skill repo-status).
   top=$(git rev-parse --show-toplevel) || exit 0
   python3 -B "$top/.helen/skills/remote/repo-status/scripts/repo_status.py" --brief --repo "$top"
   exit 0
   ```

3. **For everybody**, add a recipe `repo-status` to the `justfile` if there is one, and set
   `command = "just repo-status"`.
4. **For agents in other programs**, add a line to `AGENTS.md`: "At the start of a task, run
   `just repo-status --brief`, and tell the user what it says."

`--brief` prints nothing when nothing is due. It leaves out the pull requests and the docs, and
it asks helen for its newest commit only when `helen-days` have passed.

## If something fails

- **`not checked: helen`.** The script could not reach helen. The files may still be current.
- **`not checked: pull requests`.** `gh` is missing, is not logged in, or `origin` is not on
  GitHub.
- **An old date is not in the list.** The date has to follow its label on the same line, with
  only signs such as `**` and `:` between them. The label has to be in `dates`, with the same
  capital letters.

_Version: 1_
_Last modified: 2026-12-27_
