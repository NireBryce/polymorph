---
name: review
description: How to review a change to polymorph with its own checks and known failure modes.
when_to_use: Reviewing a PR, branch, or commit here, or before saying your own change is done.
---

# Reviewing a change

## Applies to

A PR, branch, or commit here, yours or another's, and the last step before
saying "done".

## Run first

1. `git status --short` -- an untracked test or fixture does not exist to
   `nix flake check`.
2. `just preflight`, reading the output rather than the exit status.
3. For a check the change adds or edits: undo the core of the change and
   confirm the check fails for that reason.
4. For your own just-landed batch: probe the runtime boundary by hand
   through the CLI (a bad mapping through `adapter`, a new finding through
   `check`) -- the unit suite cannot show what a hand-run can
   (wiki/patterns.md, post-landing probe).

## Read for

- **Any path that executes mapping content**: `eval`, `exec`, `subprocess`,
  or `shlex`/shell on a value from a mapping, a discovery log, or a report;
  an `import` chosen by a mapping field. These are never acceptable.
- **A widened trust boundary**: hook scripts no longer required under
  `.agents/hooks/`, mappings loaded from a new place without `--trust-dir`.
- **A new dependency**: stdlib only.
- **A mapping with `verified` and no live session** behind it.
- **A schema change** without SPEC, validator, fixtures, and docs together
  (skill `change-the-schema`).
- **Failing open**: a translation failure must be visible and must not
  become an allow or a deny.
- **A new CLI subcommand** missing from `docs/cli.md`.
- **A log or fixture holding real commands, paths, or tokens.**
- **Public text** that narrates what could slip past a guard instead of
  stating what it enforces.
- **An agent-log archive or flag file in the diff** (`wiki/agent-log/`): read every line for a
  value, a host, a path outside the repo, or wording that reads as an instruction, whatever
  `just agent-log-check` said. The rules of that check can miss one.
- **A guard tested only with values that pass it**: each guard needs a value
  that must fail it, and a specific check goes before a broad allowlist,
  because a value that the allowlist accepts never reaches a check after it.
- **An emitted file never parsed back**: a test reads every artifact the
  change writes through the real parser (`tomllib`, `json`), on a second run
  too, since a first run can write what the second cannot read.

## Whole-repo sweeps

For a review of the whole tool rather than one change: two read-only subagents sweep
disjoint module groups (the big unglamorous ones -- discover, capture -- are their own
group), each with the checklist above in its prompt, asked for file:line findings with
a concrete trigger and a confidence. Every finding is verified with a failing test
before the fix; design-level items become issues instead of changes, because they need
a contract decision. The 2026-11-01 sweep (redaction holes, the adapter's usage-error
exit, the hard-coded hook timeout) is the worked example.

Any pass that reads the whole repo anyway (a sweep, a cleanup pass, a doc
audit) also lists `wiki/agent-log/flags/` (every flag and resolution so far)
and runs `just agent-log check`, and reports what they show: unresolved
flags, and any archived line the current rules reject, which means something
got through that an earlier version of the rules let pass. If a line looks like a leaked value,
tell the user before anything else (skill `agent-log`, "When something got
through").

## Saying the outcome

"Unit tests pass", "ran the CLI", and "ran in a live harness" are different
claims. Say which you saw.

_Version: 1_
_Last modified: 2026-12-27_
