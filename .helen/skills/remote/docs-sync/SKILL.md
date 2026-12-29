---
name: docs-sync
description: Checks whether a change left a doc, a wiki page, a skill or agent instructions stale, and fixes them in the same change.
when_to_use: At the end of any change to behavior, a name, a command, an option, an error message, a path or the file layout, before committing it, or when asked to sync the wiki or the docs with the code.
---

# Keeping docs true

**Form:** procedure

## Applies to

Use this skill at the end of a change that could make something false that a doc
states: a changed behavior, name, command, option, error message, path or layout, or a
bug that a doc describes as open. "Doc" means the README, the wiki, `AGENTS.md`, a
skill, and a comment or a test's description that makes a claim about other code.

Skip it when no doc describes what changed, and find that out by searching.

Do not use it for an audit of docs that your change did not touch, or to make a doc
shorter (skill `trim-docs`).

## Why this exists

A doc that is corrected later is wrong until then, and the next reader acts on it.
Whoever makes the change knows best what it made false. So the correction belongs in
the same change, and a reviewer can check the two together.

## Before you start

- `<repo>` is the checkout that holds the change. Read whichever of these exists, and
  follow it where it differs from this file. `<top>` is what `git -C <repo> rev-parse
  --show-toplevel` prints:

  - `<top>/.helen/skills/extensions/docs-sync.md`
  - `<top>/.agents/.helen/skills/extensions/docs-sync.md`

  If neither exists, look in `AGENTS.md` or `CLAUDE.md` for where the docs are, and for
  the command that checks them.
- Work in the worktree and on the branch of the change itself.

## Steps

1. **Write down what changed as facts, and not as files**: "`--keep` takes days and not
   copies", "path A moved to B", "bug D is fixed". Read your whole diff for this,
   `git diff <base>...` and what is not committed yet, because a small edit can change
   a default or a message that you do not remember.

2. **Search for the old state of each fact**, in every file that git tracks:

   ```sh
   git -C <repo> grep -n -F -e '<old name>' -e '<old path>' -e '<old message>'
   ```

   A name finds only the docs that use it. Search for the words that a doc would use
   for the behavior too, such as "copies" for `--keep`. Do not leave out skills,
   comments and tests.

3. **Read each place that you found against the code as it is now**, and not against
   your memory. Derive the fact again: open the file, or run the command.

4. **Correct each false claim in the same change:**

   - When a fact is stated in several places, correct every one. Then keep the fullest
     and turn the others into pointers, if the change stays small.
   - Run each example that you touched. A wrong example misleads as much as a wrong
     sentence.
   - A dated note about the past ("until `<date>`, X did Y") stays true. Add to it, and
     do not rewrite it.
   - Write full dates, and do not copy a count, a version or a value that a command or
     another file gives (skill `fact-hygiene`).
   - A generated part, between marker comments, comes from a source. Change the source,
     and run what generates it.
   - A page can have a second version, such as a short one for agents. Edit both. Where a
     check compares their dates, do not satisfy it by changing only the date, because the
     two versions can still say different things.

5. **Add what is new** where a reader would look for it: a new command, option, skill or
   doc in the list that holds the others, and a new term where it is defined.

6. **Run the repository's checks on its docs.** They find a broken link or a missing
   entry. They do not find a sentence that is false.

7. **Say which docs changed with the code**, in the commit message or the pull request,
   and what you could not check. If no doc mentions what changed, say that, and do not
   make an edit only to have made one.

## Moved files

Move them with `git mv`. Then search for the old path, for the bare file name, and for
code that builds the path from pieces or counts directories upward: link checks do not
find those. Correct relative links in the moved file too, because its depth can have
changed.

## If something fails

- **A check says that a generated part is stale.** Run what generates it. Do not edit it
  by hand.
- **The search finds too much.** Search for a longer phrase from the old text. Do not
  search fewer files.
- **A doc was wrong before your change.** Correct it if it is beside what you edit, and
  say so. Otherwise use skill `propose-issue`.

_Version: 1_
_Last modified: 2026-12-27_
