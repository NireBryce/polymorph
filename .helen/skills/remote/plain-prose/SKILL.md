---
name: plain-prose
description: Rewrites sentences in docs, skills, comments and messages so that a reader understands them on the first read, without changing what they say.
when_to_use: Having written or rewritten a doc, a wiki page, a skill, an issue or a pull request body, before committing or sending it. Also when asked to make text plainer, or to lint prose that is mannered, indirect, unclear or sounds like an LLM.
---

# Writing plain prose

**Form:** procedure

## Applies to

Use this skill in two cases:

- **You wrote text that other people or agents will read**, such as a doc, a wiki page, a
  skill, an issue, a pull request body or a long comment. Follow the steps before you commit
  or send it.
- **The user asks you to improve text that exists**: to make it plainer, or to lint it for
  mannered, indirect or unclear wording. That rewrite is then the whole task.

Do not use it for:

- shorter text; use skill `trim-docs`;
- a claim that is wrong or out of date; use skill `docs-sync` or `wiki-fact-check`;
- code that is hard to understand and needs a longer comment; use skill
  `explain-tricky-code`;
- old text in a file that you are editing for another reason. Improve only the passage that
  you change (skill `boyscouting`).

## Why this exists

LLMs often write sentences that sound finished but that the reader has to decode: a rule
told as a saying, a file that "knows" something, or a sentence that makes sense only
together with its heading. Every reader spends time on such a sentence, and a reader who
misunderstands it follows the wrong rule. The checks of a repository do not report this,
because they compare links and names and cannot judge wording.

A rewrite can also change what a sentence says, which is worse than leaving it alone. Step
5 looks for that.

## Before you start

- `<repo>` is the checkout that contains the text, and `<skill>` is the directory that
  contains this file. Read whichever of these files exists, and follow it where it differs
  from this one. `<top>` is what `git -C <repo> rev-parse --show-toplevel` prints:

  - `<top>/.helen/skills/extensions/plain-prose.md`
  - `<top>/.agents/.helen/skills/extensions/plain-prose.md`

- Read the repository's own rules for writing. Look for them in the extension, in `AGENTS.md`
  or `CLAUDE.md`, and in a style guide. Follow them where they differ from this skill.
- Make changes in a worktree (skill `use-a-worktree`).

## Steps

1. **List the text to read.** For text that you wrote, use the files in your diff, and the
   issue, pull request or commit message that you are about to send. For a request, use the
   files that the user named.

2. **Run the repository's checks on its docs**, and keep the output for step 7.

3. **Read each text from start to end.** Imagine a reader who found it with a search, has not
   seen any other page, and does not know what happened in your session. For each sentence,
   ask whether this reader understands it and can act on it after reading it once.

   Do not search for words instead of reading. Most of the problems below contain no typical
   word that you could search for.

   For the comments in Python, shell and Nix files, this prints each comment and docstring
   with its file and line:

   ```sh
   python3 <skill>/scripts/comments.py --repo <repo> [<path> ...]
   ```

   In shell and Nix files, it leaves out a comment that follows code on the same line, and in
   Nix files a `/* */` comment. It ignores all other files. Read those comments yourself.

4. **Rewrite each sentence that fails the test.** "What to rewrite" shows the common problems.
   Make the smallest edit that solves the problem. Do not add content, and do not move sections
   around. If a sentence is short but clear, leave it.

5. **Compare every new sentence with the old one**, using `git diff -U1`. For text that you have
   not committed yet, compare each sentence with the code or the source that it describes. "Check
   that the meaning is the same" lists the usual mistakes.

6. **Wrap the lines that you changed** to the same width as the lines around them. Do not wrap
   lines in an issue or a pull request body, because GitHub shows every line break there.

7. **Run the checks again**, and compare the output with step 2.

8. **Say what you did**: which files you read in full, and that no check can confirm the wording.

## What to rewrite

| Problem | Before | After |
| --- | --- | --- |
| The reader has to work out what the sentence means | Assuming *no* is the mistake this flow exists to prevent. | If you are not sure whether the user means `main`, ask. |
| A saying stands in place of an instruction | The name of a branch proves nothing. | Do not decide from its name whether a branch was merged. |
| "It", "neither" or "the second" refers to something further up | The tool touches neither. | The tool does not change files in either folder. |
| The sentence needs its heading | under "Before you start": a worktree | Do all work in a worktree. |
| A term is used before it is explained | the ancestor tool | the script that this program replaced |
| The subject or the verb is missing | Not a bare `git stash`: it leaves new files. | Do not use a bare `git stash`, because it leaves new files in the tree. |
| The sentence does not say who acts | Checked lazily, when something reads the option. | Nix checks the option only when something reads it. |
| A thing has thoughts or wishes | A later rename can't know that the sentence exists. | A later rename does not update the sentence. |
| "X, and not Y" says something that X says alone | Give the command, and not a description of it. | Write the exact command. |
| The point comes after the story | After two failed runs we saw that the lock was stale, so delete it first. | Delete the stale lock first. Otherwise the run fails. |
| Emphasis stands in place of a reason | It is critically important to run this first. | Run this first. Without it, the next step deletes your changes. |
| The text says that nothing reports a problem that a tool does report | A rename breaks the links, and nothing reports it. | Git does not report links that a rename breaks. This check does. |

Rewrite these as well:

- metaphors, rhetorical questions, and groups of three that are there for the rhythm;
- filler such as "actually", "simply", "notably", "it's worth noting" and "turns out";
- your own story, such as "I found" or "we discovered". State the result;
- a sentence that repeats the last one, announces the next one, or says what the section will
  say;
- two names for one thing. Use the same name every time.

helen's wiki has [longer examples](https://github.com/NireBryce/helen/blob/main/wiki/meta/language-examples.md)
of most of these.

## Rules for some kinds of text

- **An issue**: say what is wrong and where in the first sentences. Show the evidence as a
  command with its output. State each fact once, and leave out how you came across the problem,
  apart from one line with the date.
- **A pull request body**: under "Why", say what was wrong or missing before the change. A
  description of the change belongs under "What changed". Compare each number, file name and claim
  with the final diff.
- **A commit message**: say why the change was needed and how you tested it. Describe only what
  this commit contains.
- **A table cell**: a short phrase is fine, but it has to make sense without the header of its
  column.
- **A comment in code**: change only the comment. Do not change a string or a message, because
  tests and docs can quote it.

## What to leave

- Exact names, commands, error messages, dates and version numbers.
- Words that say how certain a claim is, such as "likely" or "not tested" (skill `fact-hygiene`).
- Headings, because other pages link to them. If you have to change one, search for `#<anchor>` and
  correct the links in the same change.
- Text that a tool generates or copies. Change its source.

If you are not sure whether a sentence is a problem, leave it.

## Check that the meaning is the same

These mistakes are common in a rewrite:

- **You guessed what a word refers to.** Before you replace "it" or "a file" with a name, find out in
  the code or in the text around it which one is meant.
- **The verb changed.** "See each other's files" does not mean "change each other's files".
- **The claim became stronger or weaker.** "Puts you back" and "can put you back" are different claims,
  and so are "reports nothing" and "reports neither of the two that I tried".
- **A condition was lost.** "Fails on a tree that has a loop" does not say that any tree has one now.
- **The new sentence is not clearer.** Restore the old one.

## Working with several agents

Do this only if the user asked for agents. Give each agent its own files in the same checkout, the
sections from "What to rewrite" on, and an instruction to run no git command. Read each agent's diff
yourself and compare the meaning, because an agent does not always report where it guessed.

## If something fails

- **A check reports a problem that is not in the output of step 2.** Your edit caused it. A common cause
  is a changed heading, a changed line in generated text, or a link that is now split over two lines.
- **A test fails because a doc quotes different output.** You changed a command or its output. Restore it.
- **`comments.py` exits with 1.** It names the files that it could not read. Read the comments in those
  files yourself.

_Version: 1_
_Last modified: 2026-12-27_
