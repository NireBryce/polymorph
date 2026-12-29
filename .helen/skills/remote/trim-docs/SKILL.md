---
name: trim-docs
description: Tightens docs, skills and agent instructions without losing a fact that matters or breaking what checks and links rely on.
when_to_use: Asked to tighten, trim, shorten, lint or make more concise a README, a wiki, a skill or AGENTS.md.
---

# Tightening docs

**Form:** procedure

## Applies to

Use this skill when the user asks to tighten, trim, shorten or make more concise a
README, a wiki, a `SKILL.md`, `AGENTS.md` or another doc.

Do not use it for:

- a claim that is wrong or out of date, when that is the task: correct it;
- comments in code. For code that is hard to follow, use skill
  `explain-tricky-code`;
- wording that is unclear, when shorter text is not the goal; use skill `plain-prose`.

## Why this exists

Much of the text in a doc looks like padding and is not: an exact option name, a date,
a word that says how sure a claim is, or a heading that other pages link to. If you
cut one of these, the doc is easier to read but tells the reader less.

## Before you start

- `<repo>` is the checkout that holds the docs. Read whichever of these exists, and
  follow it where it differs from this file. `<top>` is what `git -C <repo>
  rev-parse --show-toplevel` prints:

  - `<top>/.helen/skills/extensions/trim-docs.md`
  - `<top>/.agents/.helen/skills/extensions/trim-docs.md`

  If neither exists, look in `AGENTS.md` or `CLAUDE.md` for the command that checks
  the docs, and for how text is written here.
- Do all the work in a worktree (skill `use-a-worktree`).

## Steps

1. **Run the repository's checks on its docs before you edit**, and keep the
   output. After the trim, a finding that is not in this output comes from your edit.

2. **Rank the files** with `wc -w`, and start with the largest. Rewrite the worst
   ones, and make small edits where the text is short already.

3. **Read the whole file before you edit it.** What looks like padding can be what
   another section relies on.

4. **Edit** by the sections below: keep what "Keep" lists, cut what "Cut" lists, and
   fix the tone by "Write plainly". "How far to go" says when to stop.

5. **Correct a false claim that you notice** in the same change, and name it in the
   commit message.

6. **Run the checks again**, and compare with step 1. Also run each command that is
   still in the text and that you edited.

7. **Read the diff once more, sentence by sentence**, and look for a claim that
   changed its meaning. A check can find a broken link or name, but not a changed
   meaning.

Say how far you got: "the doc checks pass" says nothing about whether the text is
true.

## Keep

- Mechanisms, and what breaks when a rule is ignored.
- Exact names: options, flags, keys, commands, units, files, and the text of error
  messages.
- Dates, how something was verified, and what was not.
- Each word that says how sure a claim is, such as "likely" or "not confirmed"
  (skill `fact-hygiene`).
- Differences between cases that look alike.

If you are not sure whether a sentence matters, keep it.

Keep what other files and tools point at, too:

- **A heading is the target of links.** GitHub makes the anchor from its text, so a
  renamed heading breaks each `page.md#anchor` link to it. The link still opens the
  page, so nobody sees an error. Search for `#<anchor>` first, or do not rename it.
- **Other pages quote headings and the first words of a rule** as plain text. Search
  for the old wording before you change it.
- **Numbers of steps, lessons and list items** are cited elsewhere. Never renumber or
  merge them without correcting each citation.
- **A generated part**, between marker comments, is written by a tool. Change its
  source, and not the text.
- **A line that a check or a script reads** has to keep its shape, such as a date
  line, a table of contents or frontmatter.

## Cut

- The same explanation in several places: keep the fullest one, and point to it from
  the others.
- The story of how something came to be: replace it with one dated line.
- Text about the text: "as explained above", "this page covers ...", or a rule that
  the linked file already states.
- Several cross-references for one fact: one is enough.

## Write plainly

The reader has not seen the history and needs to act on the text. In each passage
that you edit:

- Lead with the instruction or the fact, then give the reason in one sentence.
- Replace emphasis and filler ("importantly", "actually", "simply", "it's worth
  noting") with what breaks if the point is ignored, or delete it.
- Say literally what you mean, without metaphors, rhetorical questions, or groups of
  three chosen for rhythm.
- Define a term when you first use it, and use one name for one thing.
- State the result, and not how you found it.
- Show a command with its output instead of describing it.

Do not shorten a text so far that the reader has to guess. Fix only the passages that
you are trimming: a change of tone across the repository hides the real change in the
diff.

## How far to go

Judge a text by how many facts each sentence gives, and not by its number of words.
Text that is built from real incidents, such as a lessons page or a hard rule, keeps
its content; trim its story and its introduction. A skill can be terser than a page
that people read for the explanation.

When a page has a version for people and a short one for agents, trim each for its
own reader. Do not make the page for people shorter by moving a fact from it to the one
for agents, because its explanation is then incomplete.

## If something fails

- **A link or an anchor broke.** A heading was renamed. Restore it, or correct every
  link to it.
- **A check complains about a generated part.** Restore it, and change its source.
- **There are more warnings than in step 1.** Find the file that gained one, and undo
  that cut.

_Version: 1_
_Last modified: 2026-12-27_
