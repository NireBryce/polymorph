# Proposal: artifact kinds as composable pieces

_Status: accepted, 2026-12-08 (task T13 in [the plan](plan-next-phases.md)); being built as T15a to T15e. Nothing here is built. polymorph is experimental and unvetted ([Limits](limits.md)). Answers #108; assumes what is said below about #105 and #76. Accepted by the user in full on 2026-12-08; the names are settled in [Vocabulary](vocabulary.md) (T14): **kind**, **treatment**, **transform**, and the list of kinds is `KINDS` in `src/polymorph/kinds.py`._

## The question

#108 asks whether each artifact kind (settings, hooks, skills, memory files, rules) should be its own piece: what a kind declares, how kinds compose in `equip`, and how a transform is expressed when a harness needs changed content rather than a link.

## What the survey found

From the [T12 survey](plan-next-phases.md#survey-table), with sources there:

1. Only hooks are translated, and settings only for their `hooks` key. Skills, memory files, and rules are moved into the store and linked, never changed.
2. None of the three shipped mappings needs changed content for skills, memory files, or rules. Gemini needs `GEMINI.md`, which is a link with another file name, and a coverage table can already say that (`memory = ["GEMINI.md"]`).
3. What a harness reads is said twice: the mapping's `context_file` and `skills_dir`, which nothing reads, and the coverage table, which the gap report and links use (#123).
4. The list of kinds and their source paths is written twice, in `inventory.py:21-26` and `adopt.py:25-29`.
5. Both `generate` templates write Claude Code's settings format.

So the split #108 describes ("hooks go through mappings, everything else through symlinks") is what the harnesses need today, and the cost of the current layout is duplication and two sources of truth, not a missing transform.

## Proposal

**1. One list of kinds, in code.** A single table, `KINDS` in `src/polymorph/kinds.py`, lists every kind once: its name, its source paths in a repository, its path in the basecamp store, and its treatment (`transliterate`, `link`, or `report`). `inventory.py`, `adopt.py`, and `equip.py` read it instead of their own lists. It is code, not data, because adding a kind changes what polymorph reads and moves in a repository, which is a trust decision ([SPEC](SPEC.md), "Trust"), the same reason templates are code.

**2. One place says what a harness reads.** For `link` and `report` kinds that place is the coverage table; the mapping keeps only what hook translation needs. `context_file` and `skills_dir` leave the mapping schema (#123, its first option), through skill `change-the-schema`. Gemini gets a coverage table once a harness report or its documentation records what it reads, the standard the existing tables use.

**3. Transforms are named built-ins, added with the first real case.** If a harness ever needs changed content (different skill frontmatter, merged instruction files), the transform is a function in `src/` registered under a name, as the `generate` templates are (`generate.py:230`), and a coverage table selects it by name for a kind (for example `[transforms] skills = "NAME"`). Its output is an equipped artifact, recorded in `loadout.toml` with a hash of what it was made from, as a generated config records its mapping's hash. No transform is built until a harness needs one; today none does.

**4. `equip` composes kinds.** `equip --harness NAME` runs every kind, in the order transliterate, then link, then report, as it does now. A `--kinds A,B` option runs a subset. The gap report already names each gap's kind (`Gap.kind`), so attribution needs no change.

## What this assumes about #105 and #76

- **#105 (a harness-neutral canonical format):** not needed for this. The list of kinds holds kinds and paths; the Claude-shaped canon stays the source for the `transliterate` kinds (settings and hooks). A neutral canon, if it comes, replaces the reader for those two kinds and leaves the table alone.
- **#76 (extracting skills and scripts across repositories):** out of scope. Moving tooling between repositories is not a kind. The list of kinds makes "what a repository provides" listable in one place, which #76 could read, and that is all this assumes.

## Build order, if accepted

One task each in the plan (T15); each lands with a test on a case it should catch.

| Step | Change | Behaviour change | Test |
|---|---|---|---|
| a | The list of kinds; `inventory`, `adopt`, and `equip` read it | none | the gap report, `adopt --dry-run`, and `equip --dry-run` give the same output as before on the fixture repo with every kind |
| b | Remove `context_file` and `skills_dir` (#123) | breaking: a repository-local mapping that sets them fails validation | validation refuses the fields; the shipped mappings validate without them |
| c | `equip --kinds` | new option; default unchanged | a run with `--kinds skills` writes no hook config and reports only skill gaps |
| d | A gemini coverage table | `equip gemini` links `GEMINI.md` and reports skills and rules | only after its basis is recorded; the gap report fixture for gemini |
| e | The transform hook | none until a transform exists | built with the first real case, not before |

The smallest useful acceptance is steps a and b: they remove the duplication and the second source of truth, change nothing `equip` writes, and leave "keep linking" as the policy. Step b still breaks a repository-local mapping that sets the two fields.

## What it could break

- Steps a and c touch `equip`, `adopt`, and `inventory`, which decide what is written and linked in a repository; a mistake changes what `equip` does for repositories using it today. Step a is held to identical output.
- Step b breaks any repository-local mapping that sets the two fields (unknown keys are errors in schema 1). In this repository they are set in the three shipped mappings and in the examples in `docs/SPEC.md` and `docs/writing-a-mapping.md`; `docs/limits.md` and `docs/writing-a-mapping.md` already say they are unused. `coverage/zcode.toml` names them as its basis, so its comment has to restate the basis (the live session and ZCode's documentation it also cites).
- Step d makes `equip` create a `GEMINI.md` link for a harness whose reads were never observed live, if its basis is documentation only.
- Unchanged: links come only from built-in coverage tables; mapping and coverage content stay data; the trust boundaries in [SPEC](SPEC.md) do not widen.

## Rejected

- **One mapping file per kind per harness.** More files with the same content the coverage table already holds, and no kind other than hooks has anything to translate.
- **Transforms declared as data** (templates or expressions in a mapping): mapping content is data, never code (`AGENTS.md`).
- **Building the transform hook now:** no harness needs it, so it would be untested against a real case.

## Decision

Accepted in full by the user on 2026-12-08. The names were settled in T14 ([Vocabulary](vocabulary.md)); the steps are tasks T15a to T15e in [the plan](plan-next-phases.md).
