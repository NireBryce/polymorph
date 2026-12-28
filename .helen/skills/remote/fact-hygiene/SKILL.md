---
name: fact-hygiene
description: Keeps facts, dated status, cross-references and copied values from going stale when you write them.
when_to_use: Writing a claim about an external system or live state, a status as of a date, a comment stating something about other code as current fact, or a count, version or config value copied from another file.
---

# Writing facts that stay true

**Form:** reference

## Applies to

Use this skill when you write one of these four kinds of claim, in a doc, a
comment, a commit message or a PR body:

1. **A specific fact about something outside the repository**, such as a host, a
   vendor's interface, an upstream behavior, a path or a version, stated with
   more confidence than you observed.
2. **A status "as of `<date>`"** of something that can change: a key is set, a
   service is reachable, a consumer has switched. A reader takes the date as a
   recent check, and no tool repeats the check.
3. **A cross-reference to something else in the repository**, stated as true now
   ("X and Y both do Z"). A later rename or removal does not update it.
4. **A derived fact that a command or the cited file already gives**: a count of
   files, a line count, an installed version, a config value copied from the
   file that sets it.

These need no special care:

- design rationale: why, trade-offs, rejected alternatives;
- the date of an event ("on `<date>` X was decided"), because a past event cannot
  go stale. Ask whether the sentence says that something happened, or that
  something is true now;
- plans, guesses and open questions that are labeled as such;
- a comment that describes the code beside it.

## Why this exists

A claim that is phrased as settled stops looking like something to check, and
the next writer copies it. One wrong sentence then becomes several that agree
with each other.

## Before you start

Find the target repository's top directory with `git rev-parse
--show-toplevel`, run in the repository you are writing in. Then read whichever
of these exists, and follow it where it differs from this file:

- `<top>/.helen/skills/extensions/fact-hygiene.md`
- `<top>/.agents/.helen/skills/extensions/fact-hygiene.md`

Other docs cite the numbers in this file, so an extension keeps them.

## The rule

- **Kind 1:** state only what you observed in this session by a method you can
  name: a command's output, a file you read, a screenshot. Give anything else a
  qualifier in the same sentence, such as `UNVERIFIED`, `not confirmed` or
  `assumed from ...`. A separate caveat gets lost when someone trims the text.
- **Kind 2:** a date says when someone last looked. If you can check now, check.
  If you cannot, write "last checked `<date>`, unconfirmed since".
- **Kind 3:** a name in prose stays as written when the thing it names changes.
  Item 7 below says what to do when you rename or remove something.
- **Kind 4:** do not write the value down. Point at the file or the command that
  gives it, or name the items and leave out the number. Keep a number only when
  it is the rule itself, part of a dated record, a reference to an issue, a pull
  request or a commit, the reason a value was chosen, or something a user types,
  such as a port. A number that a tool regenerates is fine.

## Preventing it

1. For each specific noun in a claim (a path, a version, a permission, a name),
   name what showed it to you in this session. If nothing did, mark it as
   inferred in the same sentence, or leave it out.
2. Do not join two facts that are each true into one that nobody observed, such
   as a label from one comment and a path from another.
3. Before you copy a "status as of" line forward, ask whether it could have
   changed. If you can check it now, do that and do not rely on the date.
4. If you cannot check because you have no access, do not guess, and do not put
   today's date on it. Write down the open question, or ask.
5. Do not be more precise than what you checked. If you saw only that a file is
   large, do not write its size.
6. When you condense a text, keep its qualifiers word for word. A qualifier can
   look like padding, but it says how sure the claim is. If there is no room for
   both the claim and its qualifier, drop the claim.
7. When you remove or rename something, search the whole repository for its exact
   name, and not only the files you changed. A mention that does not say "since
   removed" or "since renamed" was missed.

## When a claim turns out wrong

1. Search for every copy with `git grep -n "<part of the claim>"`. It matches
   within one line and reads only tracked files, so search for a short,
   distinctive part: a phrase that wraps onto the next line is not found.
2. Correct every copy in the same change, and correct how sure it sounds as well
   as what it says: write a fact that you checked, or say that it is unverified.
3. Keep a comment that records why the wrong claim was believed. It stops the
   next reader from making the same mistake.

_Version: 1_
_Last modified: 2026-12-27_
