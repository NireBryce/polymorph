---
name: security-release
description: Suggests a release after a security fix, so that the people and repositories that use the code can get it, and makes the release when the user agrees.
when_to_use: You fixed a security issue, or a security fix landed, such as in a guard, a permission, a workflow or a vulnerable dependency, and it is not released yet. Also when asked for a security release or a point release.
---

# Releasing a security fix

**Form:** procedure

## Applies to

Use this skill in the task in which you fixed a security issue, before you end it. Use it
too when you see that a security fix has landed and is not released.

A security fix is a change that stops something harmful which the old version allowed:

- a guard, a check or a permission that let through what it has to stop;
- a secret that the code could print, store or send;
- a dependency or a GitHub action that a security advisory names;
- input from outside that the code could run or trust.

"Release" means whatever makes the fix reach the users of the repository: a tag with a
version, a merge into the branch that others copy from, or a deployment.

Do not use it for:

- a bug without a security effect. It waits for the next release;
- a leaked secret. Tell the user at once, because it has to be replaced, and a release does
  not do that;
- a repository that nobody takes a version from. When the fix has landed, it is done.

## Why this exists

A fix that has landed can wait for weeks on a branch that nobody uses yet, while everybody
still runs the old version. The session that made the fix knows that it matters, and the
next one does not. The user decides about a release, because it is public and brings
everything else that is waiting, but has to hear that there is something to decide.

## Before you start

`<repo>` is the checkout with the fix. Read whichever of these exists, and follow it where it
differs from this file. `<top>` is what `git -C <repo> rev-parse --show-toplevel` prints:

- `<top>/.helen/skills/extensions/security-release.md`
- `<top>/.agents/.helen/skills/extensions/security-release.md`

If neither exists, look in `AGENTS.md` or `CLAUDE.md`, and for a skill or a doc about
releases, for these three things: what a release is here, which number it gets, and whether a
fix can be released without the other changes.

## Steps

1. **Land the fix first**, in the way of the repository (skill `ship`). Do not mix it with
   other changes, so that it can be released or taken back by itself.

2. **See what a release would bring.** `<released>` is the last tag, or the branch that users
   copy from, and `<base>` is the branch that the fix landed on:

   ```sh
   git -C <repo> fetch origin
   git -C <repo> log --oneline <released>..origin/<base>
   ```

   If the fix is not in the list, it is released already, or it did not land. Find out
   which.

3. **Suggest the release** in your report, and ask one question. Say:

   - what the fix enforces now, and who gets it with a release;
   - how urgent it is, and why: whether the problem can happen in normal use, and whether
     somebody has to do something first;
   - the number of the release. It is a point release, which raises only the last number,
     unless a user of the repository has to change something;
   - what else the list of step 2 has, and whether that was tried;
   - if the other changes are not ready, whether the fix can be released by itself.

   Wait for the answer. Do not release anything without it. If the user says no or later, say
   where the fix is waiting, and leave it.

4. **On a yes, make the release** as the repository does it. Its notes say what the fix
   enforces.

5. **Say what the users have to do to get it**, such as a sync or an update of a pinned
   version. Do not open a pull request in another repository for it, unless the user asks for
   that.

## What to write in public

A commit, a pull request, release notes and an issue are public in a public repository. Say
what the new version enforces and how you tested it. Do not say what got past the old version,
or which machine or repository is exposed, because the others still run the old version. Tell
the user those details in the chat.

## If something fails

- **The repository has no way to release one fix alone, and the other changes are not
  ready.** Say so. The user chooses between waiting, releasing everything, and a branch from
  the last release that has only the fix.
- **The checks of the release fail.** Do not go around them because the fix is urgent. Tell
  the user what fails.
- **You are not sure that it is a security issue.** Say what you know, and let the user decide
  how urgent it is.

_Version: 1_
_Last modified: 2026-12-28_
