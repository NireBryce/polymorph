---
name: boyscouting
description: Fixes small, local problems in files you are already editing, as part of the main task.
when_to_use: Noticing a stale comment, dead import, unused variable or similar small flaw in a file you are changing for another reason.
---

# Boyscouting

**Form:** heuristics

"Boyscouting" means leaving code a little better than you found it, by fixing
small problems next to the code you are already changing.

## Applies to

Use this skill when you are editing a file for a real task and notice something
small and local beside your change: a stale comment, a dead import, a misnamed
variable, or a short block that is duplicated.

Do not use it for:

- a bug worth tracking; use skill `propose-issue`;
- a doc that your own change made wrong; correct it as part of the change;
- a broad tidy-up; say that is what you are doing, and make it the task.

## Before you start

Find the target repository's top directory with `git rev-parse
--show-toplevel`, run in the repository you are changing, which can differ from
the one the session started in. Then read whichever of these exists, and follow
it where it differs from this file:

- `<top>/.helen/skills/extensions/boyscouting.md`
- `<top>/.agents/.helen/skills/extensions/boyscouting.md`

If neither exists, use the defaults below.

## The rule

Fix only what your diff touches or sits next to. Put the fix in the same commit
as the main task, and say in the commit body that it is incidental. Leave
everything else you noticed alone.

## What qualifies

A fix has to meet all three:

- It is small, clearly correct, and can be reviewed in seconds beside the real
  change: a typo, an unused variable, a comment that describes older code,
  uneven formatting in a block you already rewrote.
- It is in a file you are already editing, on or near the lines you change. If
  you would have to open another file, it is a separate task.
- It changes no behavior, no interface, and nothing that other code depends on.
  If you cannot tell, it needs the same verification as the main change, and it
  is not a quick tidy.

## What does not qualify

- **A real bug**, however small, once you can say how it fails. Use skill
  `propose-issue`, unless the user is present and says to fix it now.
- **A rename or a restructure** because you would have written it differently.
  Skip it, or mention it.
- **A file you were not going to change.** Use `propose-issue` if the problem is
  a bug, and otherwise mention it in your reply.
- **Deleting a comment that explains a past bug or a design decision** because
  the code around it changed. Move it to where it still applies, or keep it.

## Why the boundary

A diff that outgrows its purpose is harder to review. A fix for one function
that also reformats an unrelated module hides the real change. A small fix that
the commit message names does not hide it.

## What to do

1. If the fix needs another file or changes behavior, stop. Use
   `propose-issue`, or mention it.
2. Otherwise make the fix, and keep it minimal.
3. Name it in your report ("also removed an unused import in the same file") and
   in a short clause in the commit body. Keep it out of the subject line.
4. If it grows past a few lines, take it out and propose it separately.

_Version: 1_
_Last modified: 2026-12-27_
