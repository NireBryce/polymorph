# AGENTS.md

> **Written by agents, for agents.** Working notes for a session with no
> memory of the last one. `README.md` is the human entry point.
>
> This file is canonical; `CLAUDE.md` is a symlink to it. Both resolve into
> the basecamp store: this file lives at `.polymorph/basecamp/AGENTS.md`, and
> skills are plain markdown at `.polymorph/basecamp/skills/<name>/SKILL.md`
> (`.agents/skills` is a symlink into the store, which Claude Code reads
> through the `.claude/skills` symlink); any agent can read them as files.

## What this is

polymorph reads a repo's Claude Code agent config (`.agents/settings.json`,
`.agents/hooks/`) and writes hook configs for other coding harnesses from
declarative per-harness TOML mappings. Python 3.11+, standard library only.
`docs/SPEC.md` is the contract; `docs/cli.md` the commands. The scope
pivot's vocabulary — equip (the verb), loadout (what equipping hands over),
loadout manager (its role), onboarding run, gap report — is fixed in
`docs/vocabulary.md`; use those words in docs, GitHub issues, and PR bodies.

## Hard rules

- **This project is experimental and unvetted.** Never describe it as
  stable, safe, or production-ready; keep the notice at the top of
  `README.md`. It sits on a safety path (guard hooks), where a wrong
  mapping can fail open. Say what a change breaks, since nothing here
  promises compatibility.
- **"push" means skill `ship`**: branch, PR, one confirmation covering
  merge and branch deletion. Work lands on `experimental` by default;
  `main` takes stabilized updates from it, by PR, once stable. Neither
  branch takes a direct push.
- **Branching work happens in its own worktree** (skill `use-a-worktree`).
- **File issues and PRs only in `NireBryce/polymorph`**, unless the user
  names another project in their own message (skill `propose-issue`).
- **Never run `polymorph capture`, or any real harness, without the user's explicit yes in
  the conversation.** It spends the user's money and auto-approves tool calls
  ([Cost and responsibility](README.md#cost-and-responsibility)). Tests use stubs only.
- **Mapping content is data, never code.** Never run, `eval`, `exec`,
  shell-expand, or import anything that came from a mapping, a discovery log,
  or a harness report, and never add a code path that does. Mapping fields
  are dotted paths and `{placeholder}`s only; extractors and templates are
  named built-ins shipped in `src/`.
- **Trust model** (`docs/SPEC.md`, "Trust"): hook scripts must resolve under
  `.agents/hooks/`; mappings load only from the repo's
  `.polymorph/basecamp/mappings/`, the built-in `src/polymorph/mappings/`, or a directory
  given with `--trust-dir`. Do not widen any of these.
- **A mapping without `verified` stays without it** until its block
  semantics were seen in a live session (skill `new-mapping`).
- **Standard library only.** No runtime or test dependency.
- **A step you would repeat the same way is a script, not prose.** Put it in
  `scripts/` (standard library, tested with stubs or a temp directory) behind
  a `just` recipe, and have the skill or this file name the recipe; keep prose
  for judgment: what to pick, when to stop, what to ask. A prose procedure is
  re-derived by every session and drifts; a script is run and tested. Before
  writing a numbered list of shell commands into a skill, write the script.
  Scripts are repo tooling and follow the same rules as `src/`; nothing from a
  mapping, a discovery log, or a harness report reaches one as code. This is a
  default, not a ban: when a skill would be a big gain over a script for some
  step (it has to read context, it differs case by case, or a script for it
  would be brittle), tell the user and propose the skill instead of choosing
  silently either way, and do not write a script only to satisfy this rule.
- **The agent log is deactivated** (2026-12-08, task T5 in
  `docs/plan-next-phases.md`): do not read, claim, write, or archive it unless
  the user turns it back on. The tool (`vendor/backchannel/`, skill
  `agent-log`) stays, and `just agent-log-check` stays in `just preflight`, so
  the committed archive in `wiki/agent-log/` is still held to its rules.
- **Say which rung you reached**: *unit tests* (`just test`), *ran the CLI*
  (you ran the subcommand and read its output), *ran in a live harness*
  (a real session fired the hook). Never claim more than you saw.
- **A change that makes a doc stale fixes it in the same change** (skill
  `docs-sync`).
- **Examples are generic** (`REPO`, `/home/USER`, `NAME`), never a real
  person's machine, path, or repository.
- **Trailer `Co-Authored-By: Claude`** on agent commits, name only; prose
  says "the user", never their name.
- **A test that reads the environment runs the CLI with `PATH` only**
  (`clean=True` in `tests/test_discover.py`'s `run_cli`), or it passes here
  and fails on a CI runner (`wiki/agents-lessons-learned.md`).
- **Read the exit status before the first step that goes outward** (merge,
  push, delete): `just ci-wait`, then `just ship-land`. A reported cause is
  a hypothesis until a test fails for that reason.
- **A check is shown to fail before it is trusted**, and the lesson goes in
  `wiki/agents-lessons-learned.md` when it surprised you (skill
  `record-a-lesson`).

## Commands

```sh
just                 # list recipes
just test            # the unit tests: PYTHONPATH=src python3 -m unittest discover -s tests
just check           # nix flake check: builds the package and runs the tests in the sandbox
just docs            # skills listed, links resolve, every CLI subcommand documented, banner, no home paths, YAML values YAML can parse
just lint            # byte-compile, stdlib-only imports, no committed build output
just self-check      # dogfood: shipped mappings validate, fixtures pass, this repo's own agent layout has no coverage gaps
just agent-log ARGS  # the agent log: add, read, archive, prune, flag, resolve (style guide: backchannel's `style-guide.md`); `just agent-log-check` re-runs its rules over the committed archive; `just vendor-backchannel` refreshes the copy after `nix flake update backchannel`
just preflight       # test + docs + lint + check + self-check + agent-log-check: what CI runs
just reference       # rewrite docs/usage.md and man/polymorph.1 from the argparse parser (just reference-check: fail if stale)
just install-hooks   # point git at .githooks (pre-commit runs docs and lint)
just ci-wait [PR|BRANCH]   # wait for CI on the head commit: prints `sha7 status conclusion` and mergeStateStatus; exit 0 only if the PR head is the branch's tip on origin (or --expect-sha), success, and CLEAN (--timeout, default 900s)
just ship-land PR    # merge pinned to the head, sync the base branch --ff-only, delete branch and worktree; refuses unless ci-wait would pass; closes the issues the PR body names with Closes/Fixes/Resolves #N
python3 scripts/run_recipe.py [RECIPE ...]   # without just: lists or runs justfile recipes (same file, same order); `preflight` is what CI runs
```

`git add` a new file before `just check` or `just docs`: flakes and the docs
check (`git ls-files`) ignore untracked files, so a new test, fixture, or page
silently does not exist to them. Do not pipe a check into a
filter — `tail`, `head`, `grep`: the pipe's exit status is the filter's, and
a failed stage reads as passed. Write the output to a file and read the
exit status separately, or use `set -o pipefail`.

## Architecture

| Path | Role |
|---|---|
| `src/polymorph/cli.py`, `__main__.py` | argparse front end; one function per subcommand |
| `canon.py`, `reader_claude.py` | the canonical config (`Hook`, `Canon`) and the Claude Code settings reader |
| `mapping.py`, `validate.py` | load a TOML mapping; validate it against schema 1 (unknown keys are errors) |
| `generate.py` | canonical config + mapping + decisions -> the harness's config file (`generate`, `--check`); finds mismatches |
| `adapter.py`, `exprs.py`, `extractors.py` | run a hook script behind a mapping: translate payload in, answer out |
| `conformance.py` | replay `src/polymorph/fixtures/<harness>/*.json` through a mapping |
| `decisions.py` | `.polymorph/basecamp/decisions/NAME.toml`: validate, `Mismatch`/`Decision`, the question format |
| `check.py` | static analysis of a repo's agent config (`polymorph manage check`); runs nothing |
| `capture.py`, `capture_drivers.py`, `data/` | `polymorph capture`: scratch dir, fixed steps, confirmation, report; shipped drivers (`opencode`, `claude`, `zcode`) and the plugin template |
| `probe.py`, `data/probe-guard-hook.py` | `polymorph discover probe`: drives one marker command per decision route through a driver-capable harness; the guard (token-scoped, decode file) and the interpreter fill `[capabilities]` with how each flag was observed; adapters in `ADAPTERS` (zcode only) |
| `kinds.py` | `KINDS`: the one list of kinds (settings, hooks, skills, rules, memory, the `.claude` directory), each with its treatment (`transliterate`, `link`, `report`) and its source paths; `inventory`, `adopt`, `reader_claude`, and `equip` read paths from it |
| `inventory.py`, `links.py`, `adopt.py`, `equip.py` | the gap report (coverage tables say what a harness reads); the symlinks `equip` and `adopt` make for `no-link` gaps (built-in tables only); the move into the basecamp store; the onboarding run |
| `discover.py` | log a live harness's payloads (redacted by default) and draft a mapping |
| `src/polymorph/mappings/NAME.toml` | built-in per-harness mappings |
| `src/polymorph/fixtures/NAME/*.json` | one payload/answer fixture per mapping per case |
| `scripts/` | `ci_wait.py`, `ship_land.py`: the `just ci-wait` / `just ship-land` recipes, tested with a fake `gh` and `git` on PATH (`tests/stubtools.py`); `gen_reference.py`: writes `docs/usage.md` and `man/polymorph.1` from the argparse parser (`just reference`); `self_check.py`: `just self-check`; `run_recipe.py`: runs justfile recipes where `just` is not installed (refuses syntax beyond the subset the justfile uses, so recipe logic lives here) |
| `vendor/backchannel/` | the agent log (`just agent-log`, `just agent-log-check`), copied from the NireBryce/backchannel commit `flake.lock` pins by `scripts/vendor_backchannel.py` (`just vendor-backchannel`); `checks.backchannel-vendored` in `flake.nix` fails when the copy drifts; its README lists every file here that references the log; this repo's conventions for it are in `.agent-log.toml` |
| `tests/` | `test_*.py` unit tests, `fixture_repo/` a sample agent config, `docs.py` the doc checks |
| `docs/` | `SPEC.md` (contract), `cli.md`, notes on observed harnesses |
| `wiki/` | `agents-lessons-learned.md` (mistakes, one line each, with its Home), `patterns.md` (how the repo is developed with agents), `code-style.md`, `risk-and-impact.md` (the 1-10 scale every PR body and change-proposing issue ends with), `behavior-NAME.md` (what a harness reads and how its hooks behave, gathered before its modules are written), and `agent-log/BRANCH.log` (the committed archive of the agent log, written by `just agent-log archive`) |
| `.github/` | CI (`check.yml` runs `just preflight`), PR and issue templates |
| `.githooks/` | opt-in pre-commit (`just install-hooks`) |

## Skills

| Skill | For |
|---|---|
| `ship` | landing work through a branch, a PR, and one confirmation |
| `use-a-worktree` | branching work in isolation |
| `agent-log` | the shared agent log; deactivated: only when the user turns it back on, or to flag a committed archive line |
| `new-mapping` | adding a harness: discover, draft, review, fixtures, live check |
| `change-the-schema` | changing the mapping schema or the canonical config |
| `report-harness` | describing your own harness in an issue |
| `docs-sync` | keeping docs true in the same change |
| `record-a-lesson` | writing down what surprised you |
| `propose-issue` | filing a bug found along the way |
| `investigate-bug` | a reported bug, to a failing test |
| `review` | reviewing a change here |
| `new-skill` | writing a skill |
| `name-a-thing` | naming a new concept, command, or file so the name says what it means |
| `port-agent-tooling` | porting agent tooling in from another repo |
| `promote-to-main` | bringing `experimental` to `main` with the usage reference, man page, and docs true |
| `note-a-pattern` | proposing a development pattern for the wiki when you notice one |

Plain prose: say what a thing does and what you saw; no hedging adverbs, no
"robust", "seamless", or "comprehensive". A list of three or more takes the
Oxford comma: "skills, rules, and hooks".

Names read at skimming speed. A function's name is its behavior, a variable's
name is its content: someone skimming a diff should never need to open a
function to know what a line does. No one-letter names in code you write
(`duration_seconds`, not `d`; `flag_results`, not `caps`), unless the letter
is the idiom of the code right beside it (`rc` for a return code, `i, rec`
in this repo's existing loops). A name that needs a comment to be decoded
gets a better name instead. Full code style — comments, renames, shipped
templates, recorded declines — is in `wiki/code-style.md`.
