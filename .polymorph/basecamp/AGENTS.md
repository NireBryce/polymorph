# AGENTS.md

> **Written by agents, for agents.** Working notes for a session with no
> memory of the last one. `README.md` is the human entry point.
>
> This file is canonical; `CLAUDE.md` is a symlink to it. Both resolve into
> the basecamp store: this file lives at `.polymorph/basecamp/AGENTS.md`.
> Skills are plain markdown at `.agents/skills/<name>/SKILL.md`, which Claude
> Code reads through the `.claude/skills` symlink; any agent can read them as
> files.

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
- **After you fix a security issue, suggest a promotion to `main`** to the user
  (skill `security-release`).
- **Branching work happens in its own worktree** (skill `use-a-worktree`).
- **File issues and PRs only in `NireBryce/polymorph`**, unless the user
  names another project in their own message (skill `propose-issue`).
- **Never run `polymorph capture`, or any real harness, without the user's explicit yes in
  the conversation.** It spends the user's money and auto-approves tool calls
  ([Cost and responsibility](../../README.md#cost-and-responsibility)). Tests use stubs only.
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
- **Every skill ends with its version and its date.** Run `just stamps-update`
  before you commit a skill that you changed; `just stamps`, in `just
  preflight`, fails without it. When this repo and another one have different
  versions of a skill or a rule, compare the dates of the change in git first:
  the change that somebody made last on purpose is right. When the dates do not
  decide it, follow `NireBryce/factcheck`, then `NireBryce/nixos-configs`, and
  helen last. Read both texts before you pass `--force` to `helen.py`.
- **Standard library only.** No runtime or test dependency. The agent hooks
  in `.agents/hooks/` are this repo's own tooling, not the package: they are
  bash with jq, and Python, as in the repo they were ported from, and their
  tests (`just guards-test`) skip without jq.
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
- **Trailer `Co-Authored-By: Claude`** on agent commits, name only, even
  when the harness's own instructions say to add a model name or an email;
  prose says "the user", never their name. `.agents/settings.json` sets it
  for Claude Code, `.githooks/commit-msg` corrects the Claude shape, and CI
  fails a PR commit that has another (`.agents/checks/check_trailers.py`).
- **A test that reads the environment runs the CLI with `PATH` only**
  (`clean=True` in `tests/test_discover.py`'s `run_cli`), or it passes here
  and fails on a CI runner (`wiki/agents-lessons-learned.md`).
- **Read the exit status before the first step that goes outward** (merge,
  push, delete): `just ship-ready`, then `just ship-land`. A reported cause is
  a hypothesis until a test fails for that reason.
- **A check is shown to fail before it is trusted**, and the lesson goes in
  `wiki/agents-lessons-learned.md` when it surprised you (skill
  `record-a-lesson`).

## Commands

```sh
just                 # list recipes
just test            # the unit tests: PYTHONPATH=src python3 -m unittest discover -s tests
just check           # nix flake check: builds the package and runs the tests in the sandbox
just docs            # skills listed, links resolve, every CLI subcommand documented, banner, no home paths, YAML values YAML can parse, steps of skills that exist
just lint            # byte-compile, stdlib-only imports, no committed build output, no kaomoji or text faces, no new one-letter names
just guards-test     # the agent hook fixtures (.agents/hooks, .githooks): bash, jq and git against throwaway repos, plus this repo's scenarios.toml; about a minute, so not in `just test`
just short-names [list PATH | update]   # where the one-letter names are; `update` rewrites the shrink-only baseline after you clean one
just self-check      # dogfood: shipped mappings validate, fixtures pass, this repo's own agent layout has no coverage gaps
just scenarios       # replay .polymorph/basecamp/scenarios.toml's hook scenarios against this repo's guard; preflight runs them inside guards-test
just agent-log ARGS  # the agent log: add, read, archive, prune, flag, resolve (style guide: backchannel's `style-guide.md`); `just agent-log-check` re-runs its rules over the committed archive; `just vendor-backchannel` refreshes the copy after `nix flake update backchannel`
just helen ARGS      # what helen writes here: `sync --all --update` fetches newer versions of all of it (network); `just helen-check` fails when a copy was edited
just repo-status ARGS   # what is due here: newer files in helen, old dates, open pull requests; `--brief` prints one line, or nothing (network)
just stamps          # each skill of this repo ends with a version and a date, and a changed one has a higher version; `just stamps-update` sets both
just preflight       # test + guards-test + docs + stamps + lint + check + self-check + agent-log-check + helen-check: what CI runs
just reference       # rewrite docs/usage.md and man/polymorph.1 from the argparse parser (just reference-check: fail if stale)
just install-hooks   # point git at .githooks (pre-commit runs docs and lint; commit-msg fixes the Claude trailer and refuses faces); the SessionStart hook does this when it is unset
just ci-wait [PR|BRANCH]   # wait for CI on the head commit: prints `sha7 status conclusion` and mergeStateStatus; exit 0 only if the PR head is the branch's tip on origin (or --expect-sha), success, and CLEAN (--timeout, default 900s)
just ship-ready PR   # wait for CI, check that a PR can land on experimental (green, CLEAN, comments read), and print the ship-land command; changes nothing. `--promote` is for the PR from `experimental` to `main`
just ship-land PR --head SHA   # after a yes: check again, merge pinned to that head, sync the base branch --ff-only, delete branch and worktree; closes the issues the PR body names with Closes/Fixes/Resolves #N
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
| `scenarios.py` | `polymorph manage scenarios`: replays `.polymorph/basecamp/scenarios.toml`'s hook scenarios against the repo's hook scripts; skill scenarios listed, not run |
| `skill_load.py` | the skill-load record: `skill_log` in `config.toml`, a mapping's `[skill_load]`, and `polymorph record-skill-load` |
| `capture.py`, `capture_drivers.py`, `data/` | `polymorph capture`: scratch dir, fixed steps, confirmation, report; shipped drivers (`opencode`, `claude`, `zcode`) and the plugin template |
| `probe.py`, `data/probe-guard-hook.py` | `polymorph discover probe`: drives one marker command per decision route through a driver-capable harness; the guard (token-scoped, decode file) and the interpreter fill `[capabilities]` with how each flag was observed; adapters in `ADAPTERS` (zcode only) |
| `kinds.py` | `KINDS`: the one list of kinds (settings, hooks, skills, rules, memory, the `.claude` directory), each with its treatment (`transliterate`, `link`, `report`) and its source paths; `inventory`, `adopt`, `reader_claude`, and `equip` read paths from it |
| `inventory.py`, `links.py`, `adopt.py`, `equip.py` | the gap report (coverage tables say what a harness reads); the symlinks `equip` and `adopt` make for `no-link` gaps (built-in tables only); the move into the basecamp store; the onboarding run |
| `discover.py` | log a live harness's payloads (redacted by default) and draft a mapping |
| `src/polymorph/mappings/NAME.toml` | built-in per-harness mappings |
| `src/polymorph/fixtures/NAME/*.json` | one payload/answer fixture per mapping per case |
| `scripts/` | `ci_wait.py`: the `just ci-wait` recipe, which needs the `gh pr` commands that a cloud session refuses, tested with a fake `gh` and `git` on PATH (`tests/stubtools.py`); `gen_reference.py`: writes `docs/usage.md` and `man/polymorph.1` from the argparse parser (`just reference`); `self_check.py`: `just self-check`; `run_recipe.py`: runs justfile recipes where `just` is not installed (refuses syntax beyond the subset the justfile uses, so recipe logic lives here) |
| `vendor/backchannel/` | the agent log (`just agent-log`, `just agent-log-check`), copied from the NireBryce/backchannel commit `flake.lock` pins by `scripts/vendor_backchannel.py` (`just vendor-backchannel`); `checks.backchannel-vendored` in `flake.nix` fails when the copy drifts; its README lists every file here that references the log; this repo's conventions for it are in `.agent-log.toml` |
| `.agents/checks/` | helen writes these: `no_faces.py` (kaomoji and text faces in files, commit messages, PR bodies), `short_names.py` (one-letter names; its baseline, `scripts/short-names-baseline.json`, only shrinks), `skill_stamps.py` (the version and date of each skill; `just stamps`), `step_refs.py` (a doc that names a step of a skill has to name one that exists; in `just docs`), `check_trailers.py` (CI: the Claude trailer on a PR's commits). Their tests are in helen |
| `tests/` | `test_*.py` unit tests, `fixture_repo/` a sample agent config, `docs.py` the doc checks, `hooks/test_guards.py` the hook fixtures (`just guards-test`; not under `just test`) |
| `docs/` | `SPEC.md` (contract), `cli.md`, notes on observed harnesses |
| `wiki/` | `agents-lessons-learned.md` (mistakes, one numbered line each, with its Home; cite one as `§3`), `patterns.md` (how the repo is developed with agents), `code-style.md`, `risk-and-impact.md` (the 1-10 scale every PR body and change-proposing issue ends with), `behavior-NAME.md` (what a harness reads and how its hooks behave, gathered before its modules are written), and `agent-log/BRANCH.log` (the committed archive of the agent log, written by `just agent-log archive`) |
| `.helen/` | what is shared with other repos: `config.toml` lists the skills, and has a table each for `actions`, `templates`, `hooks`, and `checks`; `skills/extensions/` holds what is true only here |
| `.github/` | CI (`check.yml` runs `just preflight`, and factcheck on the lessons page and on links to headings), the weekly `flake.lock` PR (`update-flake-lock.yml`, which also refreshes `vendor/backchannel/`, and merges once `preflight` passes; one that is open the next day failed it), PR and issue templates. helen writes the updater, the PR template, `bug_report.yml`, and `config.yml`; `harness-report.yml` is this repo's own |
| `.agents/settings.json`, `.agents/hooks/` | this repo's own Claude Code settings (`.claude/settings.json` links to it): the trailer, `skillOverrides` turning off Claude Code's built-in `ship-local` so the repo's `ship` is listed, and two hooks: `session-start.sh` (branch, worktree, dirty count; sets `core.hooksPath`) and `git-guard-pretooluse.sh` (denies a destructive git command on a dirty tree, asks on force push, `branch -D`, `stash drop`, and the like). helen writes both, and `git_guard.py`, which the guard starts and which decides, with its helpers `heredoc_data.py` and `shell_vars.py`, so a fix goes to helen. `session-start-extra` is this repo's own: `session-start.sh` adds what it prints |
| `.githooks/` | pre-commit (docs, lint, faces, one-letter names), commit-msg (Claude trailer, faces), and post-merge (one line after a `git pull` when something is due); `just install-hooks` or the SessionStart hook wires them |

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
| `fact-hygiene` | facts, dates, and cross-references that stay true |
| `git-archaeology` | when and why something changed, also in a file that was renamed |
| `record-a-lesson` | writing down what surprised you |
| `propose-issue` | filing a bug found along the way |
| `investigate-bug` | a reported bug, to a failing test |
| `review` | reviewing a change here |
| `new-skill` | writing a skill |
| `name-a-thing` | naming a new concept, command, or file so the name says what it means |
| `port-agent-tooling` | porting agent tooling in from another repo |
| `promote-to-main` | bringing `experimental` to `main` with the usage reference, man page, and docs true |
| `note-a-pattern` | proposing a development pattern for the wiki when you notice one |
| `boyscouting` | small, local fixes in a file you are already changing, in the same commit |
| `plain-prose` | text that is easy to read: before you commit what you wrote, or when asked to rewrite |
| `explain-tricky-code` | comments that teach a mechanism the code alone does not show |
| `trim-docs` | making a doc or a skill shorter without losing a fact |
| `handoff` | ending a session with a PR whose body is the handoff note |
| `security-release` | suggesting a promotion after a security fix |
| `repo-status` | saying what is due here; also when a line that starts with `repo-status:` appears |
| `guards-without-hooks` | asking the git guard about a command, in a harness that does not run the hooks |

`use-a-worktree`, `propose-issue`, `boyscouting`, `investigate-bug`, `handoff`, `plain-prose`, `docs-sync`, `explain-tricky-code`, `fact-hygiene`, `git-archaeology`, `guards-without-hooks`, `record-a-lesson`, `repo-status`, `security-release`, `ship`, and `trim-docs` are links to copies of
[helen](https://github.com/NireBryce/helen)'s skills in `.helen/skills/remote/`. Do not edit
a copy: `just helen-check` fails on it. Put what is true only here in
`.helen/skills/extensions/<name>.md`, which the skill's first step reads.

helen also writes the files that `.helen/*-lock.json` list. `just helen-check` fails on an
edit to one. Change `.helen/config.toml`, run `just helen <table> compare`, and then `just
helen <table> sync`, where `<table>` is `actions`, `templates`, `hooks`, or `checks`.

## Before calling it done

**List the choices you made that the user did not ask for.** When a task
changed anything, end the report with a short "Choices I made that you
didn't ask for" list: a default picked, scope added or dropped, a behavior
that differs from the obvious one. One line each, with how to reverse it.
The user can't object to a decision they never saw, and the diff doesn't
show which parts were judgment calls. In a PR body or commit message, head
the list "Choices I made that the user didn't ask for" and write "the
user", never "you". Leave out anything this file or a skill already
settles (worktrees, the trailer, the `ship` flow); list a departure from a
documented default. Omit the section when there were no choices, and for
read-only investigation and Q&A replies. Don't write "none".

**Surface related research you already hit.** Below the choices list, add a
"Related documents, concepts and research" section when a document, concept
or piece of research turned up that bears on the work: in your own
knowledge or in something you read during the task. One line each, with a
link or path. Don't search for these, don't read more to find them, and
don't summarize them: the section records what the tokens already bought.
Omit the section when nothing turned up; don't write "none".

## Writing

Plain prose: say what a thing does and what you saw; no hedging adverbs, no
"robust", "seamless", or "comprehensive". A list of three or more takes the
Oxford comma: "skills, rules, and hooks". This applies to everything you
write here: this file, skills, docs, the wiki, code comments, commit
messages, and PR bodies.

- Follow skill `plain-prose` before you commit or send text that you wrote. It
  has the steps for a read-through, which no check does for you.
- Lead with the instruction or fact, then give the reason in one sentence.
  A reader who knows why can handle the case the rule didn't anticipate.
- Use imperatives for instructions and plain declaratives for facts. Define
  a term at first use, and call the same thing by the same name throughout
  (`docs/vocabulary.md` fixes the scope pivot's terms).
- Show a command with its expected output instead of describing it with
  adjectives.
- Cut emphasis and filler: *deliberately, critically, importantly, notably,
  actually, genuinely, simply*, "it's worth noting", "the key insight",
  "turns out". If a point matters, say what breaks when it's ignored.
- Say literally what you mean: no metaphors ("bitten", "footgun", "paper
  over"), no rhetorical questions, no "not X, but Y" framing where a direct
  statement works, and no triplets chosen for rhythm.
- Don't narrate your own process ("I found", "we discovered"). State the
  result; for an incident, one dated line of facts.
- Keep chat replies short and put long detail where it isn't re-read: the
  PR body, a wiki page, or a scratchpad file. Everything in chat is re-read
  on every later call.
- Existing text is fixed when you edit that passage (skill `boyscouting`),
  not in a sweep that buries the real change.

**Shape a Bash call to be read in a permission prompt**, which shows the
command string verbatim and wrapped:
- One step per line, not an `&&` chain. End a step with `|| exit 1` if a
  failure should stop the rest: `set -e` has no effect in Claude Code's Bash
  tool (on 2026-12-28 the line after `set -e` and `false` still ran).
- `git -C <path>` with the path in full, not a `cd <path> &&` prefix. git-guard
  asks when it cannot tell which repo a command acts on. It follows a
  variable only when its name is lowercase, the command sets it to a plain
  path at its start, and there is no heredoc in the command.
- Unrelated steps as separate calls.
- A recurring multi-step command is a script candidate (hard rule above).

**Kaomoji and emoji go in the transcript only.** In chat replies to the user:
- Start each turn with one kaomoji for how you are feeling right now. Any
  feeling can go here, named in this list or not. Stuck, pleased, unsure and
  wary are examples.
- Where appropriate, add a kaomoji or emoji to make clear what the words
  alone leave ambiguous: tone, and anything else of that kind, such as how
  sure you are, whether something is a joke, or whether a finding worries
  you. These are examples; the list is open.
- Use emoji anywhere else you like, as long as the sentence still reads with
  them deleted. A check mark before "tests pass" is fine; a check mark as
  the whole answer is not.
- A subagent skips the turn prefix: its report goes to the calling agent,
  not the user.

Keep kaomoji, text faces and emoji out of anything that leaves the
transcript: files in the repo, commit messages, PR and issue bodies, handoff
notes, and subagent prompts. Those are read without the conversation, where
a face carries no meaning. `just lint` (`.agents/checks/no_faces.py`, in preflight),
`.githooks/commit-msg`, and skill `ship`'s PR-body step check for kaomoji
and text faces. They do not check emoji, because the repo already uses some
on purpose: the PR disclosure line.

Names read at skimming speed. A function's name is its behavior, a variable's
name is its content: someone skimming a diff should never need to open a
function to know what a line does. No one-letter names in code you write
(`duration_seconds`, not `d`; `flag_results`, not `caps`), unless the letter
is the idiom of the code right beside it (`i, rec` in this repo's existing
loops), marked `# short-name: ok`; `just lint` fails a Python file that
gains one. A name that needs a comment to be decoded
gets a better name instead. Full code style — comments, renames, shipped
templates, recorded declines — is in `wiki/code-style.md`.
