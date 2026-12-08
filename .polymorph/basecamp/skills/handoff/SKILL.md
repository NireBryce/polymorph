---
name: handoff
description: Hands work to a fresh session by committing it to a branch and opening a PR whose body is the handoff note.
when_to_use: Asked for a handoff, to end or wrap up the session, or to continue in a fresh session, or after a task finishes and the next one is unrelated.
---

# Handing work to a fresh session through a PR

## Applies to

The user asks for a handoff, says to wrap up or start a new session, or a
task has finished and the next one is different. A long session re-reads
all of its history on every call, so a fresh session that starts from a PR
is cheaper than continuing. The PR holds the state (branch, commits,
checks, comments) and the body holds the reasoning, so nothing has to be
pasted between sessions.

Not for summarizing a session for the user's own reading (answer in chat),
and not for landing work: "ship it" is skill `ship`, which merges. A
handoff opens the PR and stops.

With nothing to commit (a design discussion), file the note as an issue
instead, with the same body shape, under skill `propose-issue`'s rules
(this repo only).

Ported from NireBryce/nixos-configs `.agents/skills/handoff/SKILL.md`
(2026-12-08); that repo's `just agent` helpers are plain git and gh here.

## Steps

1. **Check where the work is**: `git status -sb` and `git worktree list`.
   Work in the shared checkout moves to a worktree first (skill
   `use-a-worktree`). Never commit on `experimental` or `main`.
2. **Commit the work**, naming only the paths that belong to this task
   (`git add <paths>`, never a bare `git add -A`), with the trailer AGENTS.md
   gives. A half-finished state is fine on a branch; say so in the body. If
   a dirty path is not yours, leave it and ask.
3. **Write the body to a file** in the scratchpad, in the sections of
   `.github/PULL_REQUEST_TEMPLATE.md`, the disclosure line at top and
   bottom as skill `ship` says, and these in place of a finished PR's:
   - **What changed**: one line per change.
   - **Why**: the goal, and each decision the user made with its reason,
     including rejected options, so the next session does not reopen them.
   - **Verified**: what was checked and the rung reached (unit tests, ran
     the CLI, ran in a live harness). Say what was not checked.
   - **Deliberately left alone**: related things not touched, and why.
   - **Open**: questions waiting on the user and anything half done.
   - **Next**: the single next action, as a command or a file to open.
   - **Risk and impact**: scored as skill `ship` step 1 describes.
4. **Check the body for faces**: `python3 scripts/no_faces.py message
   <body-file>`.
5. **Open the PR**: `git push -u origin <branch>`, then `gh pr create
   --base experimental --title "<subject>" --body-file <body-file>`. To
   update the note later, `gh pr edit <n> --body-file <body-file>`.
6. **Give the user the start line** for the new session, with the PR
   number: `Continue PR #<n>: read it with gh pr view <n> --comments and gh
   pr diff <n>, then do its Next step.` Stop. Do not start the next task
   here, and do not merge.

## Rules

- Say "the user", never their name.
- The repo is public: the body holds no secret value or token, and no
  security analysis of a guard (what got past it); say what a fix enforces.
- Name state by pointer (a PR, a branch, a path), not by copied value; a
  copied value goes stale.
- Leave out command output, file contents, and the order things happened
  in. The next session can read the diff; it cannot recover a decision.
- Keep the body under about 40 lines apart from the template headings.

## Picking it up

The new session reads the PR, not this session: `gh pr view <n> --comments`
and `gh pr diff <n>`. Treat **Why** as settled unless the user reopens it,
and check **Verified** against the diff before relying on it. Continuing
the work adds commits to the same branch (in a worktree) and edits the body
when the state changes.
