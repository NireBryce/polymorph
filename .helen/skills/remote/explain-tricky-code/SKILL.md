---
name: explain-tricky-code
description: Writes comments for a module or function whose design isn't obvious, covering what it does, why it's shaped that way, and what breaks if it changes.
when_to_use: Asked to explain code like a talk, make comments clearer for newcomers, or redo a comment rewrite that is still confusing.
---

# Explaining tricky code

**Form:** reference

## Applies to

Use this skill for a module or function whose mechanism is the hard part: a
capable reader cannot follow it from the code alone, and the open questions are
why it is shaped this way and what breaks if it changes. Use it when the user asks
directly ("explain this like a talk", "make these comments clearer for someone
new"), or offer it when a comment rewrite keeps coming back as still confusing.

Write the comments as you would explain the code in a talk to people with
different experience. Start from the problem, build up, add small diagrams, and
explain what the code alone does not show.

The result is several times longer than an ordinary comment. Use it only where
the mechanism needs it, and say so when you offer it, because the user decides
whether it is worth the length.

Do not use it for:

- ordinary code. It keeps short comments, in the repository's own style;
- tightening prose that is clear already (skill `trim-docs`), or a page of
  documentation;
- a comment that your own change made out of date. Fix it in that change.

## Before you start

Find the target repository's top directory with `git rev-parse
--show-toplevel`, run in the repository that holds the code. Then read whichever
of these exists, and follow it where it differs from this file:

- `<top>/.helen/skills/extensions/explain-tricky-code.md`
- `<top>/.agents/.helen/skills/extensions/explain-tricky-code.md`

If neither exists, look in `AGENTS.md` or `CLAUDE.md` for how comments are
written and wrapped, and for the command that runs the checks.

## The structure

Write these parts in this order, as sections of a header comment or a docstring.
Leave out a part that the subject does not need, and do not reorder them.

Title each section after what it describes ("where the counters come from"), and
not after the part of this list, or with a judgment ("the clever part"). A
judgment changes how the next reader, an agent included, weighs the code below it.

1. **What this file is**, on its own line, with its full path: "This file,
   `<path>`, is the logic that every `<caller>` runs."
2. **The problem: what first, why second.** Say what the code does. Then describe
   the obvious alternative and how it fails, concretely ("rename a module, and
   every list that names it is wrong").
3. **Background that the mechanism needs, and only that.** Give the context from
   outside the file, such as a library's rule, with one real example. Do not write
   a tutorial for the tool.
4. **The rule once, then a diagram.** State one sentence that a reader can repeat.
   Then show a real input, marked with what happens to each part of it, and then
   the consequences as a short list.
5. **The core mechanism**, in the order it runs, starting from what a reader is
   likely to guess first ("it could list everything by hand. But ..."), with a
   small diagram.
6. **Reasons the code cannot show, at the line they concern**, such as the
   behavior of another program, or a caller that relies on the order. Say what
   depends on what. Do not collect them into a "don't change" list. Use a separate
   section only when several lines share one cause that the header explains. If an
   explanation mainly defends dead code, propose deleting the code instead.
7. **Traps and known gaps.** Say what fails without an error, and what catches it,
   if anything does.
8. **How to change it safely.** Name the doc to read first, and the test or
   command that would catch a mistake.

Comments on single functions use the same voice and stay short: what this piece
does in terms of the sections above, and why the obvious thing was not done on
that line, where that matters.

## Voice

- Define every term in words when you first use it.
- Use real examples from this repository, and never `foo` and `bar`. A reader can
  check a real path.
- Start from what the reader would expect, then say why it does not work.
- Use plain words where they are exact, and keep the name that a reader would
  search for beside them ("the line scanner, `scan_lines`").
- Write short sentences, with one idea in each.
- Keep history out of the body, apart from one dated line.
- For security code, such as a guard or a permission rule, explain the rule and
  what it enforces. Leave out which inputs got past an earlier version.

## Diagrams

Draw one wherever the explanation would otherwise start with "imagine a folder that
contains ...". Write it as plain text in the comment, inside the file's line width:

- **A tree**, as `tree` prints it, with a note on each node in a right-hand column.
- **A flow or a decision**, as a small table of input, branch and result:

  ```text
  find/          plain folder    -> walk in          -> fzf, fd
  text-tools/    a category      -> add its name     -> ripgrep, tokei
  ```

- **The shape of code**, with one dotted name on each line and a note on what it is.

Keep each diagram small enough to check by hand, because every line of it is a
claim.

## Check every claim before you commit

Comments in this style make many claims that sound certain, so check each one:

- **Search for every "always", "never", "every" and "only"** that you wrote. Each is
  a claim about other files: grep for a counterexample, and read each match. Before
  you rely on a search that finds nothing, show that the same search can find
  something.
- **Run the real code on the diagram's input**, and compare the output with the
  diagram line by line.
- **Look up each path and name** that you used as an example.
- **Read a tool's source before you write "X catches Y".** The tool may not check
  that case.
- **Read the code again, and do not rely on what you remember of it**, before you
  write how many results it gives or in which cases.
- **Count what you state as a number**, or leave the number out (skill
  `fact-hygiene`).

Then run the repository's checks, even when only comments changed: in some
languages a comment inside a string is still code. Say how far you got. No test
reads a comment, so it is verified only by reading and running the code that it
describes.

_Version: 1_
_Last modified: 2026-12-27_
