---
name: git-archaeology
description: Finds the commit that added, changed or removed something, even when the file has since been renamed or moved.
when_to_use: Asked when or why something changed or was removed, checking a date or commit a comment cites, git log on a file's current path comes back empty, or about to conclude no commit ever touched something.
---

# Finding a change in git history

**Form:** procedure

## Applies to

Use this skill when:

- the user asks when or why something changed, or when it was removed;
- you are about to record a date or a commit, or to check one that a comment or
  doc cites;
- `git log -- <path>` came back empty, and you are about to conclude that no
  commit ever touched the thing.

## Why this exists

`git log -- <path>` lists only commits in which that exact path changed. When a
file or its directory was renamed, every commit before the rename is under the
old path, so the result is empty or stops at the rename. Git prints no warning,
and the empty result reads as "this never happened".

## Before you start

This work only reads, so it needs no worktree. `<repo>` is the repository whose
history you search, which can differ from the one the session started in.
`<skill>` is the directory that holds this file.

## Steps

1. **Read the target repository's own conventions.** Find its top directory
   with `git -C <repo> rev-parse --show-toplevel`, then read whichever of these
   exists. Follow it where it differs from this file:

   - `<top>/.helen/skills/extensions/git-archaeology.md`
   - `<top>/.agents/.helen/skills/extensions/git-archaeology.md`

2. **Choose text that was there word for word**, such as the words of the
   removed line. A distinctive phrase works better than a common word.

3. **Search every file and branch for it:**

   ```sh
   python3 <skill>/scripts/find_change.py --repo <repo> '<text>'
   ```

   It prints one line for each commit that changed how often the text occurs,
   newest first:

   ```text
   4f1c2ab90d 2026-02-05 removed  old/area/conf.txt (-1)  drop the old limit
   91b0c77e3a 2026-02-01 added  old/area/conf.txt (+1)  add a limit
   ```

   `removed+added` marks a commit that took the text out of one file and put it
   in another. That is a move, or a removal that a document in the same commit
   quotes, so read which files it names.

   Do not narrow the search by path or date first. A wrong path is what gives an
   empty result; reading the list and skipping what is too old is safe.

4. **Read the commit before you name it.** The list says the text changed there,
   and only the diff says how:

   ```sh
   git -C <repo> show <hash> -- <file>
   ```

   For "why", read the commit message, then the pull request that brought it in.

5. **Record the hash together with the date**, and say what the date is the date of.
   With the hash, somebody can check the claim after the next rename. With only a
   date, they cannot. The date in the list is the committer date, which is when the
   commit landed. The author date is when it was written, and after a rebase the two
   differ.

## Other searches

| To find | Run |
| --- | --- |
| one file's history, through its renames | `git log --follow -- <path>` |
| a line that moved within one file, or a pattern | `git log --all -G '<regex>'` |
| when a file was deleted or renamed away | `git log --all --no-renames --diff-filter=D -- '*<filename>'` |
| a file as it was at a commit | `git show <hash>:<path>` |
| who last wrote each line, through moves | `git blame -w -C <path>` |

In a pathspec, `*` also matches `/`, so `'*<filename>'` finds the file in every
directory it was in. It does not find the file under an earlier filename; use
`--follow` for that. The `:(glob)` form stops `*` at one directory. Without
`--no-renames`, git shows a move to another directory as a rename, and
`--diff-filter=D` leaves it out.

## If something fails

- **Nothing is found.** The text was never in one line, word for word, on a
  branch that this clone has. Go back to step 2 and choose another line.
- **The script says the clone is shallow.** With exit status 3, it found nothing, and
  the text can be in a commit that is missing. The older commits are not on this
  machine, so do not conclude from an empty result that the text never existed, and a
  commit marked `history starts here` did not add the text. Run
  `git -C <repo> fetch --unshallow`, then search again.
- **There are hits, and none is the change you want.** It is likely a reword or
  a move within one file. Search for the words that were replaced, or use `-G`.
- **The history starts too late.** The code can come from another repository.
  Look for the commit that imported it, and search there.

_Version: 1_
_Last modified: 2026-12-27_
