# Plan: the phases after the agent log

_Status: proposal with decisions recorded, 2026-11-10. Nothing here is built unless it says landed. polymorph is experimental and unvetted ([Limits](limits.md)); every phase says what it could break. This plan follows the [loadout pivot plan](plan-loadout-pivot.md) and does not replace it._

This page is written to be worked from without the conversation that produced it. Start at [How to pick up a task](#how-to-pick-up-a-task), then the [task list](#task-list).

## Decisions so far

| Date | Decision | By |
|---|---|---|
| 2026-11-10 | The agent log archive keeps `decision`, `gotcha`, `abandon`, and `sops` entries and drops `done` (`git log` has it). | user |
| 2026-11-10 | Agents run on more than one machine, so cross-machine sharing (stage 2) stays on the plan. | user |
| 2026-11-10 | Order: cleanup, then the log trial with the read-only work beside it, then stage 2 ahead of the transliteration refactor. Reasoning in [Order](#order). | agent proposed, user agreed |
| 2026-11-10 | Forks are out of the agent flow: skill `ship` pushes `feat/...` branches to `origin`, and `just ship-land` refuses a PR whose head is in another repository. Stage 2 pushing refs to the upstream repository is inside that flow; fork contributors stay out of scope (they cannot push upstream refs). | read from the skills and `scripts/ship_land.py` |
| 2026-11-10 | "Say what happened, not what to do" in log entries is a convention, not a rule the script enforces. | recorded in the [style guide](https://github.com/NireBryce/backchannel/blob/main/style-guide.md) |
| 2026-12-08 | The agent log's repository is `NireBryce/backchannel` (public, secret scanning and push protection on). | user |
| 2026-12-08 | polymorph gets the tool as a vendored copy pinned by a nix flake input: `just vendor-backchannel` copies the locked commit into `vendor/backchannel/`, and a flake check fails when the copy drifts. Running it needs only `python3`; updating and checking need nix. | user asked for nix, agent proposed vendoring through it |
| 2026-12-08 | Secret scanning and push protection turned on for `NireBryce/polymorph`; both were off. | user |
| 2026-12-08 | Stage 2 (T8 to T10) moves to backchannel's issues (#1 to #3): it changes only that repository's code; polymorph takes it through the vendored copy. | user |
| 2026-12-08 | The [artifact kinds proposal](proposal-artifact-kinds.md) (T13) is accepted in full; built as T15a to T15e. Names (T14): kind, treatment, transform. | user |
| 2026-12-08 | T5: keep the agent log, deactivated. Sessions stop reading, claiming, writing, and archiving it; the tool, the vendored copy, the skill, and the archive check stay. Reasons: day-to-day cost was small (about 2,000 to 3,500 tokens per PR) but the trial never tested its main purpose, claims between concurrent agents, and its two open claim bugs cost cleanups. To turn it back on, revert the PR that recorded this. Stage 2 (T8 to T10) waits for that. | user |
| 2026-12-08 | #111: the agent log becomes a composable tool in its own repository (option 2). polymorph keeps only its skill and `AGENTS.md` rows; stage 2 is built in the new repository, after extraction, so no push code sits in polymorph's trust model. | user |

Open, waiting on the user: nothing.

## Where things stand

Landed on `experimental`:

- The plan (#114) and the lessons from the agent-log work (#113): T1 and T2.

- The agent log, now in its own repository, [NireBryce/backchannel](https://github.com/NireBryce/backchannel) and vendored into `vendor/backchannel/` (T17) ([README](https://github.com/NireBryce/backchannel#readme), [style guide](https://github.com/NireBryce/backchannel/blob/main/style-guide.md)): a shared one-line-per-event log for agents in separate worktrees of one clone, archived into the PR, with rules that keep secrets and instruction-shaped text out of it. `AGENTS.md` tells every session to use it.
- The rule that a step repeated the same way is a script, not prose, with room for an agent to tell the user when a skill would be a big gain.

Open GitHub items: #108 (split transliteration by artifact kind), #105 (a harness-neutral canonical format), #76 (extracting skills and scripts across repos).

## Order

1. Merge the two small text PRs (T1, T2).
2. In parallel, all cheap or read-only: the log trial (T4), the skills-versus-scripts audit (T11), the survey of what each artifact kind does today (T12), the stage 2 design on paper (done, in [stage-2.md](https://github.com/NireBryce/backchannel/blob/main/stage-2.md)), and the secret-scanning test (T6).
3. #111 is decided (T7): the log becomes its own tool. Extract it first (T16, then T17) so the push code never sits in polymorph's trust model.
4. Stage 2 (T8 to T10) is tracked in the agent log's own repository, as [backchannel#1 to #3](https://github.com/NireBryce/backchannel/issues), and built there only if the log is turned back on (T5 deactivated it). polymorph takes the result by `just vendor-backchannel`.
5. Then the transliteration proposal (T13, T14); build it only after the user accepts the proposal (T15).

Why stage 2 before the refactor: the single-clone log helps agents on one machine, and on separate machines work is seen only through archives in merged PRs, so a conflict shows up at PR time. Stage 2 is the coordination feature; the refactor has no deadline.

## Task list

State is `open`, `blocked`, `in progress`, or `done`. Change a task's state in the same PR that does the work.

| ID | Task | Depends on | Done when | State |
|---|---|---|---|---|
| T1 | Merge #113 (lessons, and two skill lines that carry them) | CI green | merged | done |
| T2 | Merge this plan's PR | CI green | merged | done |
| T3 | Fix `ci-wait` so it cannot pass for a stale head (#112): take the expected sha (a flag, or the PR branch's remote tip) and keep polling while the PR head differs | none | a stub-`gh` test returns the old head first and the new head second, and exit 0 happens only for the new one; the `ship` skill's compare-the-sha line is removed or kept as a backstop | done (kept as a backstop) |
| T4 | Run the agent log as the standard way of working for about five PRs, on every machine in use. Log each surprise as a `gotcha`. Fill the [trial notes](#trial-notes) table after each PR | T1 | five rows in the table | done |
| T5 | Trial exit decision: keep, trim (name the kind or rule), or remove (the style guide's "Undoing this") | T4 | the decision and its reasons are recorded under Decisions | done (keep, deactivated) |
| T6 | Test whether GitHub's secret scanning looks at custom refs: in a throwaway repository (public: secret scanning is not offered on a private personal repository without a paid add-on), push a ref holding a runtime-built, token-shaped fake, and see whether GitHub flags it; delete the repository after | the user's yes | the result is written under "Unverified" in [stage-2.md](https://github.com/NireBryce/backchannel/blob/main/stage-2.md) | done (push protection refuses custom refs; scanning after a push untested); the throwaway repository is the user's to delete |
| T7 | Decide #111: polymorph module or composable tool (or stays here) | T4 under way | the decision is recorded on #111 and under Decisions | done (composable tool) |
| T8 | Stage 2, step 1, in the agent log's own repository: `sync --dry-run`. Per-agent refs under `refs/agent-log/`, entries as commits with fixed metadata, the rules run over every commit that would be pushed; nothing is pushed | the log turned back on (T5), T6, T17 | tests, including a planted violation that refuses the whole run | moved: [NireBryce/backchannel#1](https://github.com/NireBryce/backchannel/issues/1) |
| T9 | Stage 2, step 2: push the agent's own ref and fetch everyone's; first `sync` of a session asks the user; a `pre-push` hook refuses `refs/agent-log/*` unless the script pushes | T8 | tests against a local bare remote; one hand-run against a throwaway repository | moved: [NireBryce/backchannel#2](https://github.com/NireBryce/backchannel/issues/2) |
| T10 | Stage 2, step 3: claims through `sync`, with the overlap report and the back-off rule | T9 | two clones claim the same path within one fetch window and both see the overlap | moved: [NireBryce/backchannel#3](https://github.com/NireBryce/backchannel/issues/3) |
| T11 | D0, the skills-versus-scripts audit: every skill, every step, a verdict (script, keep as skill, ask the user), and the recipe each script row would need | none | the table is in this repository and the "script" rows are filed or done | postponed by the user (2026-12-08) |
| T12 | D1, the survey: fill the [survey table](#survey-table) from the code and the three shipped mappings; read-only | none | the table is filled with the file and line each row comes from | done |
| T13 | D2, the proposal for composable transliteration: what a kind declares, how kinds compose in `equip`, how a transform is expressed, what #105 and #76 are assumed to be | T12 | a proposal page the user accepts or rejects | done (accepted in full) |
| T14 | D3, the name check against [Vocabulary](vocabulary.md) (skill `name-a-thing`) | T13 | the name and the rejected names are recorded in `docs/vocabulary.md` | done: kind, treatment, transform |
| T15 | D4, build the accepted proposal one kind at a time, each behind a test on a case the kind should catch | T13 accepted, T14 | one task per kind, added here when accepted | split into T15a to T15e below |
| T15a | The list of kinds, `KINDS` in `src/polymorph/kinds.py`, read by `inventory`, `adopt`, and `equip` instead of their own lists | T14 | the gap report, `adopt --dry-run`, and `equip --dry-run` give byte-identical output on a fixture repository with every kind | done: output byte-identical before and after on a scratch repository with every kind (ran the CLI); `tests/test_kinds.py` pins the paths and the adopt order |
| T15b | Remove `context_file` and `skills_dir` from the mapping schema (#123), with the docs examples and `coverage/zcode.toml`'s basis (skill `change-the-schema`) | T15a | validation refuses the fields; the shipped mappings validate without them | done: `parse_mapping` and `validate_mapping` refuse both, naming the coverage table (`tests/test_core.py`) |
| T15c | `equip --kinds A,B` runs a subset of kinds | T15a | a run with `--kinds skills` writes no hook config and reports only skill gaps | done: `tests/test_equip_kinds.py` |
| T15d | A gemini coverage table | T15b, a recorded basis for what Gemini CLI reads | `equip gemini` links `GEMINI.md`; a gap report fixture for gemini | postponed by the user (2026-12-08); also needs a recorded basis for what Gemini CLI reads |
| T15e | The transform hook | a harness that needs changed content | built with that case | blocked |
| T16 | Make the agent log extractable here: this repository's conventions (the archive path, the forbidden words, the vocabulary that forces the strict grammar) move from code into flags or a small config file, and nothing in `agent_log.py` names polymorph | T7 | `tests/test_agent_log.py` passes with a config that names another archive path and word list; `grep` finds no polymorph-specific value in the code | done |
| T17 | Move the agent log into its own repository. The user creates and names the repository (skill `name-a-thing` for the name); polymorph keeps the skill, the `AGENTS.md` rows, and the `just` recipes, which call a vendored copy or an installed one, chosen with the user (no runtime or test dependency either way) | T16, the user | the prototype directory is gone from polymorph, every row in the agent log README's "Skills and files that reference it" table is updated, and `just preflight` passes | done (a nix flake input pins backchannel; `vendor/backchannel/` is checked against it) |

## How to pick up a task

1. Read, in order: this page, the [agent log README](https://github.com/NireBryce/backchannel#readme), the open issues named above, and `AGENTS.md`.
2. Work in your own worktree (skill `use-a-worktree`).
3. Check the task's "Depends on" column. A `blocked` task whose dependencies are `done` becomes `open` in your PR.
4. Land through skill `ship`. Say which rung you reached (unit tests, ran the CLI, or ran in a live harness).
5. In the same PR: set the task's state, add a row to Decisions if a decision was made, and fix any doc the change made stale (skill `docs-sync`).

The agent log is deactivated (T5); do not use it unless the user turns it back on.

## Trial notes

Fill one row per PR during T4. A rejected entry counts only if the rule fired on an ordinary sentence.

| PR | Machine | Entries written | Rejections | Of those, false positives | Surprises (as gotcha entries) |
|---|---|---|---|---|---|
| #115 (T3) | machine A | 3 (claim, decision, done) | 0 | 0 | none |
| #116 (T7) | machine A | 8 (claim, 2 release, 3 gotcha, decision, done) | 0 by a rule; 1 entry broke the `just` recipe's shell quoting | 0 | a claim stayed open after `ship-land` removed its worktree; a release naming another worktree's claim closed nothing; an apostrophe broke the recipe |
| #117 (recipe quoting) | machine A | 4 (claim, decision, done, release) | 0 | 0 | none new; the bug fixed here was a #116 gotcha, reproduced in a scratch log directory |
| #118 (T16) | machine A | 4 (claim, decision, done, release) | 0 | 0 | none |
| #119 (T6) | machine A | 5 (claim, decision, gotcha, done, release) | 1 (the strict-grammar rule, on an ordinary sentence with a sensitive word and a digit) | 1 | none |

Token cost to compare against: the estimate before the trial is 3,500 to 5,500 tokens per session, mostly input (reads at session start and before editing a shared path, 6 to 10 writes).

## Survey table

For T12. One row per artifact kind; every cell names the file it comes from. Read from `experimental` on 2026-12-08 (after #121); line numbers are as of then. "Not recorded" means no file in the repository says the harness reads it, which the gap report treats as not read.

Since T15a, the source paths in the "Source in a repo" and "hard-codes" columns live in one place, `KINDS` in `src/polymorph/kinds.py`; `inventory.py`, `adopt.py`, `reader_claude.py`, and `equip.py` read them from there. The line numbers below are the survey's, not today's.

| Kind | Source in a repo | What claude reads | What zcode reads | What gemini reads | What the code does today (translate, link, report) | Where `equip` or `generate` hard-codes this kind |
|---|---|---|---|---|---|---|
| settings | `.agents/settings.json` (`reader_claude.py:17`) | `.claude/settings.json`, Claude Code's own shape (`mappings/claude.toml:12`, template `claude-settings` at `:15`) | `.zcode/config.json`, the wrapped shape `hooks.enabled` plus `hooks.events` (`mappings/zcode.toml:52`, template `claude-like` at `:55`; shape at `generate.py:172`) | `.gemini/settings.json` with the same wrapped shape as zcode (`mappings/gemini.toml:6`, `:8`); a draft, and whether Gemini CLI reads that shape is unverified (`gemini.toml:1-3`) | **Translate**, the `hooks` key only. Every other key (`permissions.*`, the rest) is listed as unmapped (`reader_claude.py:104-113`) and reported in a note (`generate.py:157`), never written. An existing target file's other keys are kept (`generate.py:217`) | `reader_claude.py:17` (`SETTINGS`); `equip.py:159` (the manifest's source string); the two templates, both Claude-shaped (`generate.py:170-230`) |
| hooks | `.agents/hooks/` scripts, named in settings (`reader_claude.py:16`, trust check at `:79-81`) | registered bare, `delivery = "direct"` (`claude.toml:14`) | registered bare, `delivery = "direct"` (`zcode.toml:54`); the only mapping with `verified` (`zcode.toml:51`) | run behind the adapter: no `delivery` line, so the default `adapter` (`mapping.py:46`, `:81`); events `BeforeTool`, `AfterTool`, `SessionStart` (`gemini.toml:16-19`) | **Translate**: events, tool classes, and decisions per mapping (`generate.py:110-150`, `:170-219`); the command is bare or wrapped in `polymorph adapter` (`generate.py:55-77`) | `reader_claude.py:16` (`HOOKS_DIR`); `generate.py:72` (`hook_command`) |
| skills | `.agents/skills/` (`inventory.py:23`) | `.claude/skills` (`coverage/claude.toml:16`) | `.agents/skills` (`coverage/zcode.toml:14`) | not recorded: no `coverage/gemini.toml` | **Link** and **report**: `adopt` moves the directory into the store (`adopt.py:27`); `equip` and `adopt` symlink only a `no-link` gap from a built-in coverage table (`links.py:60-86`, `equip.py:168-181`, `adopt.py:74-90`); the gap report names the rest (`gaps`, `inventory.py:294`). No content is changed | `inventory.py:23` (`SKILLS_SOURCE`); `adopt.py:27`; the `skills` key of each coverage table |
| memory files | `AGENTS.md`, `CLAUDE.md` (`inventory.py:25`) | `CLAUDE.md` (`coverage/claude.toml:18`); also `AGENTS.md` from v2.1.277 when no `CLAUDE.md` exists, a comment only (`coverage/claude.toml:6-9`) | `AGENTS.md` (`coverage/zcode.toml:15`) | not recorded; the mapping names `GEMINI.md` (`gemini.toml:9`) but nothing reads that field (below) | **Link** and **report**, as for skills; `adopt` moves both files (`adopt.py:25-26`); memory compares file to file, not directory (`inventory.py:244`, `:258`, `:266`, `:281`) | `inventory.py:25` (`MEMORY_FILES`); `adopt.py:25-26`; the `memory` key of each coverage table |
| rules | `.claude/rules/`, `.agents/rules/` (`inventory.py:24`) | `.claude/rules` (`coverage/claude.toml:17`) | not recorded (`coverage/zcode.toml:7-9`) | not recorded | **Link** and **report**, as for skills; `adopt` moves both directories (`adopt.py:28-29`) | `inventory.py:24` (`RULES_SOURCES`); `adopt.py:28-29`; the `rules` key of each coverage table |
| `.claude/` directory (not in the plan's first draft) | `.claude` (`inventory.py:26`) | `.claude` (`coverage/claude.toml:19`) | not recorded | not recorded | **Report** only: an inventory kind (`inventory.py:21`) that `adopt` does not move (`adopt.py:22-30`) | `inventory.py:21`, `:26` |

### What the survey shows

- **Only hooks are translated.** Settings are translated for their `hooks` key only; the rest is reported and dropped. Skills, memory files, and rules are moved and linked, never changed: no harness in the three mappings needs a transform for them today, so "keep linking" stays a valid result for T13 (Phase D below).
- **Two places say what a harness reads, and one is not read.** Each mapping has `context_file` and `skills_dir` (`claude.toml:16-17`, `zcode.toml:56-57`, `gemini.toml:9`); they are loaded and validated (`mapping.py:39-40`, `:87`; `validate.py:22`, `:100`, `:105`) and no other code reads them. The coverage tables (`src/polymorph/coverage/`) are what the gap report and the links use. For claude and zcode the two agree; for gemini only the mapping says anything, so the gap report knows nothing about gemini. (T15b removed both fields.)
- **The source paths are listed twice.** `inventory.py:23-26` and `adopt.py:25-29` each list the same kinds and paths; a new kind needs both, plus a coverage key and `KINDS` (`inventory.py:21`).
- **Both generate templates are Claude-shaped.** A harness whose config is not Claude-shaped needs a new template in `generate.py` (shipped code, as mapping data is never code); gemini's draft reuses zcode's wrapped shape without a live check.

## Phase B: what the trial could break

A rule with a false positive blocks a ship until the entry is rewritten. The rules are heuristics, so a leak is still possible, and the README says so. Exit by keep, trim, or remove; a removal is a normal outcome.

## Phase C: what stage 2 could break

A pushed line cannot be recalled, so this is the first step that cannot be undone. Fork contributors are left out. GitHub push protection refuses a known secret type on a custom ref as on a branch (T6), only where it is turned on. The full design, and what was deliberately not designed, is in [stage-2.md](https://github.com/NireBryce/backchannel/blob/main/stage-2.md).

## Phase D: what the refactor could break

`generate.py` and `equip.py` are on the safety path; a wrong mapping can fail open, and a refactor can change what `equip` writes for repositories that use it today. Constraints that stay: mapping content is data, never code; transforms are named built-ins in `src/`; the trust boundaries in [SPEC](SPEC.md) do not widen. Nothing is built until the survey is read and the proposal accepted. If the survey shows no current harness needs a transform for skills or rules, "keep linking" is a valid result.
