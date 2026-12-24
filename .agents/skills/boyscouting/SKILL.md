---
name: boyscouting
description: Fixes small, local problems in files you are already editing, in the same commit as the main task.
when_to_use: Noticing a stale comment, dead import, unused variable, or similar small flaw in a file you are changing for another reason.
---

# Boyscouting

## Applies to

You are editing a file for a real task and notice something small and
local next to the code you are changing: a stale comment, a dead import, a
misnamed variable, a duplicated three-liner. Not for:

- a defect worth tracking: skill `propose-issue`;
- a doc your change made stale: skill `docs-sync`, in the same change;
- a deliberate broad tidy-up: state it and make it the task.

Ported from NireBryce/nixos-configs `.agents/skills/boyscouting/SKILL.md`
(2026-12-08), nouns rewritten.

## The rule

Fix only what the diff touches or sits next to. Put the fix in the same
commit as the main task and say in the commit message that it is
incidental. Leave everything else you noticed alone.

## What qualifies

- Small, obviously correct, and reviewable in seconds next to the real
  change: a typo, an unused variable, a comment describing code three edits
  ago, inconsistent formatting in a block you already rewrote.
- In a file, or adjacent lines, you are editing anyway. If you have to open
  a file you otherwise would not, it is a separate task.
- No change to behavior, an interface, a mapping's semantics, or anything
  another module depends on. If you cannot tell that it is behavior-neutral,
  it needs the main change's verification and is not a quick tidy.

## What doesn't

- **A real bug**, even a tiny one, once it has a failure scenario: skill
  `propose-issue`, unless the user is present and says to fix it now. A
  guard or mapping bug here can fail open (AGENTS.md, hard rules).
- **A rename or restructure** because you would have written it differently:
  skip it or mention it. Renaming one-letter names is its own change
  (`wiki/code-style.md`), unless they are in lines you are rewriting.
- **A file you were not going to touch**: separate task; `propose-issue` if
  it is a bug, otherwise mention it in your reply.

## Why the boundary

A diff that outgrows its purpose is harder to review: a "fix the zcode
fixture" PR that also reformats an unrelated module buries the real
change. A small, labeled fix fits `ship`'s one-purpose branch.

## Steps

1. Spot something small in a file you are already changing.
2. If it needs a file you were not opening, or changes behavior, stop: skill
   `propose-issue`, `docs-sync`, or a mention.
3. Make the fix, minimal and local.
4. Report it ("also removed an unused import in the same file") and add a
   short trailing clause to the commit message, not the subject line.
5. If it is bigger than a drive-by (more than a few lines, or a second
   file), propose it separately.
