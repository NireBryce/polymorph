# Changelog

polymorph is experimental. Anything here can change without notice; this file says what
changed and, from the first release that has users, how it breaks them.

## 0.0.1.dev1 (unreleased)

Changes since 0.0.1.dev0, including fixes from a review of it. Several break existing
use; each entry that does says what breaks.

- **`ship-land` runs helen's script (breaking, for work on this repo):** `just
  ship-ready` is new, checks a PR, and prints the `ship-land` command. `ship-land` now
  needs `--head SHA`, stops for comments that were not read, and takes its base from
  `.helen/config.toml`. Breaks: `--allow-base` is gone; pass `--base BRANCH` for a stacked
  PR. `scripts/ship_land.py` is removed.

- **The checks for faces, one-letter names, and trailers come from helen (for work on this
  repo):** they are in `.agents/checks/`. `just lint` and `just short-names` run them as
  before. Breaks: a call of `scripts/no_faces.py`, `scripts/short_names.py`, or
  `scripts/check_trailers.py`.

- **`manage adopt` leaves `.agents/skills/` in place (breaking):** it moves only memory
  files and rules into the store. Which skills a repo has now belongs to the repo or to a
  tool that keeps them, such as helen, whose links a move would break. Breaks: a script
  that expects `adopt` to create `.polymorph/basecamp/skills/`. A repo whose skills were
  moved before keeps working; `docs/cli.md`, `manage adopt`, says how to move them back.

- **`check` warns `skill-load-unrecorded`** for a target whose mapping has no
  `[skill_load]` while `skill_log` is set. Breaks: `check --strict` fails for such a
  target (today `zcode` and `gemini`). `generate` adds a `note:` that a `direct` target's
  skill-load hook needs `python3 -m polymorph`, and `equip` now prints the `warning:` and
  `note:` lines `generate` gives for its target, which it used to drop (#135 follow-up).

- **`polymorph manage scenarios`:** replays the hook scenarios in
  `.polymorph/basecamp/scenarios.toml` (script, tool, command or file path, expected
  `allow`/`ask`/`deny`/`warn`/`remind`) against the repo's hook scripts, with a harness's
  `GUARD_*` variables; one line per scenario, exit 1 on a mismatch. Skill scenarios are
  validated and listed as not run (#136).
- **The skill-load record:** `skill_log = "PATH"` in `.polymorph/basecamp/config.toml`
  makes `manage generate` add a hook that appends one `{harness, session, skill, ts}` line
  per skill load, through the new `polymorph record-skill-load`, for every target whose
  mapping has the new optional `[skill_load]` table (only `claude` today); other targets
  get a warning. Without `skill_log`, output does not change (#135).
- **`${CLAUDE_SKILL_DIR}` in a settings hook** is refused with a message that names
  `$CLAUDE_PROJECT_DIR`, instead of as a script outside `.agents/hooks/` (#137).

- **`equip --kinds A,B`:** equip only some kinds. The hook config is written only when
  `settings` or `hooks` is named; links and gaps cover only the kinds named. Without the
  flag, `equip` does what it did.
- **`context_file` and `skills_dir` removed from mappings (breaking):** both were validated
  and never read; what a harness reads for memory and skills is its coverage table's job
  (`src/polymorph/coverage/NAME.toml`). Breaks: a repository-local mapping that sets
  either is refused by `generate`, `validate`, `check`, and `equip`, with a message naming
  the coverage table; delete the two lines. The schema stays `1` (#123).
- **One list of kinds:** the paths polymorph reads and moves (settings, hooks, skills,
  rules, memory files, the `.claude` directory) now come from `KINDS` in
  `src/polymorph/kinds.py` instead of separate constants in `inventory.py`, `adopt.py`,
  and `reader_claude.py`. No output changes; `SKILLS_SOURCE`, `RULES_SOURCES`,
  `MEMORY_FILES`, and `CLAUDE_DIR` are gone from `inventory.py` (breaks only code that
  imported them).
- **The adapter fails closed (breaking):** a fault (bad payload, crashing or timed-out
  hook, unreadable or invalid mapping, usage error) used to let the call proceed with a
  `NOT checked` message. It now blocks the call with `BLOCKED because the guard hook could
  not run`, through the mapping's own deny route (else a JSON deny, else exit 2).
  `--fail-open` on `polymorph adapter` restores the old behaviour, and `fail_open = [NAME]`
  in `.polymorph/basecamp/config.toml` makes `manage generate` write the flag into that
  target's commands. Breaks: any setup that relied on a broken guard letting calls
  through now sees them blocked; a missing `python3 -m polymorph` is still the harness's
  to report. New `check` warnings: `fail-open-enabled`, and `direct-json-answers-ignored`
  (every `direct` mapping with `json_answers = false`, today `zcode`), so `check --strict`
  now fails on a `zcode` target.
- **Two more canonical events, `stop` and `user_prompt_submit`:** Claude's `Stop` and
  `UserPromptSubmit` hooks used to be reported as `unmapped`. They now map to the
  `claude` and `zcode` mappings (`gemini` has no such event: its hooks on them are
  `no-event` questions) and are written into those targets' configs. Breaks: a repo
  with such hooks and `zcode` enabled gets them written on the next `manage generate`
  (`check` shows `generated-drift` until then), and a repo-local mapping without the new
  `[events]` entries gets a `no-event` question per hook. ZCode dispatches both events but
  honours no answer from either (observed 2026-11-04), so those hooks run for side
  effects only. More events may follow; the list in SPEC "Canonical config" is where it
  stands today.
- **Hooks can declare the payload fields they read:** `.polymorph/basecamp/hook-reads.toml`
  (new, optional). polymorph does not read hook scripts and modelled a hook's needs by tool
  class only, so a guard reading `tool_response` or `cwd` went unnoticed on a mapping that
  does not map it. A declared field the mapping lacks now raises the `missing-field`
  question; a bad file is `hook-reads-invalid`. Breaks nothing unless you add the file.
- **`limits.md` corrected:** it said the adapter does not validate mappings (it does) and
  that `decisions/` is not built (it is).
- **The bug-report issue form parses again:** an unquoted description held `: `, so
  GitHub could not offer the form (blank issues are disabled). `just docs` now flags an
  unquoted YAML value holding `: ` in `.github/` files and skill frontmatter. The form
  gains an optional risk-and-impact field, and PR bodies and change-proposing issues end
  with a risk and an impact out of 10 (`wiki/risk-and-impact.md`).
- **`ship-land` closes the issues a PR resolves (issue 99):** after a confirmed merge,
  `scripts/ship_land.py` closes each issue the PR body names with `Closes`, `Fixes`, or
  `Resolves #N` (same repository only; an issue already closed is left alone) and comments
  the PR and merge commit on it. GitHub acts on those keywords only for PRs into the default
  branch, and work lands on `experimental`. Breaks: a PR body that used a closing keyword
  for an issue it did not resolve now closes that issue at `ship-land`; use `Refs #N`.
- **`scripts/run_recipe.py` runs justfile recipes without `just` (issue 98):**
  `python3 scripts/run_recipe.py preflight` runs what CI runs. It reads the justfile and
  refuses syntax beyond the subset the file uses; `self-check`'s inline script moved to
  `scripts/self_check.py` so every recipe is in that subset.
- **`ci-wait` waits for the pushed head (issue 112):** right after a push GitHub can still
  report the previous commit as the PR head, and `ci-wait` exited 0 on that commit's green
  run. It now compares the PR head with the branch's tip on `origin` (`git ls-remote`) on
  every poll, or with `--expect-sha SHA`, and judges nothing while they differ. Breaks:
  `ci-wait` and `ship-land` exit 2 when `git ls-remote origin` cannot be read, and a PR
  head that never catches up times out instead of passing.
- **The agent log is deactivated (T5):** `AGENTS.md` no longer tells sessions to log, and
  skills `use-a-worktree` and `ship` drop their read, claim, abandon, and archive steps.
  The tool, the vendored copy, skill `agent-log`, and `just agent-log-check` in
  `preflight` stay. Reverting the change turns it back on.
- **The agent log moved to its own repository, NireBryce/backchannel (T17, #111):**
  `prototypes/agent-log/` and `tests/test_agent_log.py` are gone; the tool runs from
  `vendor/backchannel/agent_log.py`, a copy of the commit `flake.lock` pins (new flake input
  `backchannel`). `just vendor-backchannel` refreshes the copy after
  `nix flake update backchannel`, and `checks.backchannel-vendored` fails `nix flake check`
  while the copy and the pin disagree. Its style guide, stage 2 design, and tests live in
  backchannel. Breaks: `python3 prototypes/agent-log/agent_log.py` no longer exists (use
  `just agent-log` or `python3 vendor/backchannel/agent_log.py`); `nix flake check` now
  fetches backchannel from GitHub.
- **The agent log reads this repository's conventions from `.agent-log.toml` (T16):** the
  archive path, the words that force the strict grammar, and the hint after a git-identity
  rejection moved out of `prototypes/agent-log/agent_log.py`, which now holds only generic
  defaults, so it can move to its own repository (#111). `--config FILE` names another
  file. Breaks: without `.agent-log.toml` the tool archives to `agent-log/` and `check`
  reads that; a bad file exits 2 before anything is written.
- **Recipe arguments reach the tool unchanged:** the justfile pasted `{{args}}` into the
  command unquoted, so the shell read an argument's quotes and `$(...)` first: an
  apostrophe in a `just agent-log` entry broke the call, and a single-quoted `$(...)`
  ran before the agent log's rule against it could see it. The justfile now starts with
  `set positional-arguments` and passes `"$@"`; `scripts/run_recipe.py` does the same and
  refuses any `{{ }}` in a recipe body. Breaks: a justfile recipe written with
  `{{PARAM}}` is refused by `run_recipe.py` and by `tests/test_run_recipe.py`.

- **Maintainer commands moved under `manage` (breaking):** `polymorph generate`, `check`,
  `validate`, and `conformance` are now `polymorph manage generate`, `manage check`, `manage
  validate`, and `manage conformance` (the new `adopt` lives there too); the old top-level
  names are a usage error (exit 2). Breaks: every script, CI job, and pre-commit hook that
  calls the old names. `adapter`, `discover`, and `capture` stay top-level, as do the new
  `equip`, `inventory`, and `env`. Hook configs written by an older `generate` call
  `polymorph adapter`, which did not move. The `generated-drift` finding now names
  `polymorph manage generate`; it named the old command.
- **`validate` refuses a deny that cannot block:** a mapping with no `payload_out.deny` and
  neither `json_answers` nor `exit_2_blocks` is rejected, because the adapter would have sent
  the deny as exit 0 (allow); the adapter now reports that case as "NOT checked". Breaks: `discover
  draft` output fails `validate` for this reason until the reviewer records how the harness
  blocks. `payload_out` strings may use only `{reason}`, `{context}`, and `{message}`; a typo
  such as `{reasn}` used to pass validation and turn every deny into "NOT checked".
  The `check` code `deny-unenforceable` (issue #35), which warned about the same shape,
  is removed: such a mapping is now `mapping-invalid`, an error.
- **Redacted discovery logs drop key names that are not plain names** (letters, digits, `_`,
  `-`): a file path used as a `tool_input` key became visible in `tool_input_keys` and the
  raw record. Such keys are now `<invalid key>`; `--full` is unchanged.
- **`capture` keeps partial results:** Ctrl-C, SIGTERM, or SIGHUP after some steps used to
  discard the log (and, without `--keep`, the scratch directory with it). It now writes
  `report.md`, `summary.txt`, `draft.toml`, and `log.jsonl` from what was logged, marking the
  cut step `interrupted` and the rest `not run`, then exits with the signal's status.
- **Review sweep, second pass:** `polymorph adapter` (the command `generate` writes into harness
  configs) now accepts `--timeout` and `--repo`, and hands its whole command line to the adapter,
  so a usage error is a visible NOT-checked message and not argparse's exit 2 (a deny on some
  harnesses; before, a hook with a `timeout` in the settings was written with a flag the CLI
  rejected). A deny the mapping cannot express (no `payload_out.deny`, `exit_2_blocks` and
  `json_answers` false) is NOT checked instead of exit 0. `apply_patch_paths` raises again on a
  `*** Begin Patch` envelope with no file header (it still returns nothing for text that only
  mentions `*** `). `check` reports malformed hook groups as `settings-invalid` instead of
  crashing. `equip` keeps other harnesses' entries in `loadout.toml` and reports an invalid
  `env.toml` instead of printing "no env.toml". Redacted discovery logs no longer keep raw
  `event`, `tool_name`, or `session_id` text under the alias keys; a value that is not a plain
  name or id is logged as `<invalid>`. `discover init` no longer removes another harness's
  logger whose name ends with its own. `generate` refuses an existing config that is not a JSON
  object; the reader refuses a hook `timeout` that is not above 0; `env.toml` `exports` must be
  a list; `adopt` refuses a gitignored file.
- **Trusted-output refusals:** polymorph refuses to emit what it cannot guarantee. A hook
  script whose resolved repo-relative path contains a quote, whitespace, `$`, a backtick, or
  another shell metacharacter is refused by the reader (the path is embedded in generated
  command lines, where such a name could smuggle a second command). A mapping's `config_path`
  that resolves outside the repository -- through a symlinked component -- is refused for the
  generated-config read and the write alike (`equip` included; a repo that kept `.claude` as
  a symlink out of the repo now fails loudly instead of writing the config outside). A hook
  answer polymorph cannot translate (e.g. a `decision` verb it does not know) is a visible
  NOT-checked fault, never a silent allow. `validate_mapping` rejects a `payload_out` string
  referencing an unknown placeholder (a typo used to fail open at runtime) and a `deny` or
  `ask` route with `exit = 0`.
- **Hardening follow-ups:** the deferred items from the same security pass. `env` refuses a
  `[key] path` with anything a shell would interpret (it is embedded in `GIT_SSH_COMMAND`,
  which git executes through a shell) and refuses to export loader, interpreter, or shell
  variables (`PATH`, `LD_*`, `DYLD_*`, `NODE_OPTIONS`, `PYTHONPATH`, `BASH_ENV`, `IFS`,
  `GIT_SSH_COMMAND`, ...). Generated commands say `python3`, not `python` (a bare `python`
  on a python3-only system fails with exit 127 before polymorph runs, which harnesses read
  as non-blocking). A `delivery = "direct"` mapping's `[tools]` names must be the canonical
  ones for their class (`Bash`; `Edit`, `Write`, `MultiEdit`; `Read`, `Grep`, `Glob`;
  `mcp__*`) -- a renamed tool used to pass validation and silently never fire the hook.
  `equip` pins the mapping bytes it consumed (`mapping-path` + `mapping-hash` in
  `loadout.toml`), `check` reports `loadout-drift` (warning) when that file changes or
  disappears -- the adapter re-reads mappings at run time, so a swap after equip used to be
  invisible -- and `loadout-invalid` (error) instead of a raw traceback on a malformed
  manifest. Redacted discovery logs reduce credential-shaped values under id-named keys
  (GitHub, OpenAI, AWS, Slack, GitLab token formats; JWTs) instead of keeping them as "ids".
- **Links:** `equip` and `manage adopt` create the symlinks that close `no-link` gaps
  (`CLAUDE.md -> AGENTS.md`, `.claude/skills -> ../.agents/skills`, `.claude/rules ->
  ../.agents/rules`), as relative links, only where nothing exists at the path the harness
  reads. A real file or directory and a symlink to somewhere else are left alone. Only
  built-in coverage tables create links. Each link is recorded in `loadout.toml` under
  `[links.NAME]`. `--no-links` on both commands skips this. The `fix` text of a `no-link` gap is
  now the command (`polymorph equip --harness claude links CLAUDE.md -> AGENTS.md`). Claude Code
  is the harness that needs them; ZCode reads `AGENTS.md` and `.agents/skills` itself.
- **Gap report (breaking, experimental):** the report now compares the path a harness reads
  with where the repo keeps the file. Each gap carries a `reason`: `unsupported`, `no-link`
  (Claude Code reads `CLAUDE.md`, `.claude/skills`, and `.claude/rules`, and the repo has
  `AGENTS.md`, `.agents/skills`, `.agents/rules` with no link), `unlinked-copy` (both exist as
  separate real files or directories: drift) or `points-elsewhere`, and a `fix` text naming the
  link. `inventory --json` gains `reason`, `reads`, `fix`; `inventory.gaps()` takes the repo as
  a third argument. The built-in `claude` coverage table no longer lists `AGENTS.md` as read.
  polymorph does not make the links yet.
- **Discovery logs live in `.polymorph/discovery/`** (was `.polymorph-discovery/`). `--full` on
  `discover init` and `capture` now needs an explicit `--log-dir` / `--out` (else a loud
  refusal), the long `--i-really-want-this-in-the-repo-raw` flag (also spelled
  `--i-really-want-this-in-the-repo`), and then a typed `yes`; with no terminal it is refused.
  The log stays plain text: no encryption, so secret scanners can still see a leak.
- **Command reference:** `docs/usage.md` and `man/polymorph.1` are written from the argparse
  parser by `scripts/gen_reference.py` (`just reference`); `just docs` and the unit tests fail
  when they are stale. Every flag now has help text. Skill `promote-to-main` covers bringing
  `experimental` to `main`. The man page text is checked against the parser; it has not been
  rendered by `man` here.
- **`inventory` and coverage tables:** the discover-and-report kinds (skills, rules,
  memory, `.claude/`) are read as paths and symlink targets only, never contents; every
  found path is reported. Per-harness coverage tables (`src/polymorph/coverage/*.toml`,
  repo-local overrides at `.polymorph/basecamp/coverage/`, same lookup and trust rules as
  mappings) say what each harness honours; `polymorph inventory` prints the surface plus
  each harness's gap report — provided paths the harness will silently ignore. A harness
  with no coverage table is unknown, never a gap. Shipped for `claude` and `zcode`.
- **`adopt`:** moves a repo's agent files at rest (`AGENTS.md`, `CLAUDE.md`,
  `.agents/skills/`, `.claude/rules/`, `.agents/rules/`) into the basecamp store and
  replaces each original path with a relative symlink. Refuses a path that is already a
  symlink, uncommitted changes (git status; a non-git directory refuses everything) and a
  store copy that already exists beside the at-rest file; a second run is a no-op; hook
  scripts and `.agents/settings.json` are never moved.
- **`env`, the env contract:** host facts in `.polymorph/basecamp/env.toml` (the machine
  key's rendered path and scope, the vault-socket names a session must not inherit,
  per-harness session markers) become shell exports — `polymorph env [--harness NAME]`
  emits them, `--exec CMD` runs CMD under them and exits with its status. Emit-only: the
  key is referenced by path, its contents are never read; nothing is written; no daemon.
  Harness names come from the host facts and the mappings, never a hardcoded list.
- **`equip`, the onboarding run (slice 3):** `polymorph equip --harness NAME` composes
  the loadout -- `manage generate`'s config files, the inventory's honoured surface and
  gap report, and the env contract -- into one summary, and records a provenance
  manifest (`.polymorph/basecamp/loadout.toml`: per issued artifact, its sha256 and
  source). Posture-aware: a committed basecamp gets committed artifacts; in a
  contributor checkout the artifacts are regenerable and `--gitignore` appends a marked,
  idempotent `.gitignore` section. `--dry-run` writes nothing. The maintainer half is
  now a command group -- `polymorph manage generate|check|validate|conformance|adopt`
  (the old top-level names are gone); `equip`, `inventory`, `env`, `adapter`,
  `discover`, and `capture` stay top-level.
- **Decision ids gain the event dimension (breaking):** a decision id is now
  `<hook-script>:<event>:<kind>` and the decisions file schema is 2. Schema 1 ids had no
  event, so one script registered under two events fired the same mismatch id twice and a
  single decision answered both, with `generate` recording only the first application and
  its weakening. Existing decision files must move to schema 2 and rename their entries.
- **`check` flags mappings whose claims are unenforceable:** `direct-ask-unenforceable`
  (warning) for `delivery = "direct"` with `ask = false` -- direct hooks run bare, so
  nothing sets `GUARD_ASK_ENFORCED` and the hardening claim is unobservable by the hook
  (the shipped `zcode` mapping is this shape and now warns) -- and `deny-unenforceable`
  (warning) for an adapter mapping with no `payload_out.deny` and `exit_2_blocks` and
  `json_answers` both false, where a guard deny becomes a visible NOT-checked fault and
  the call proceeds.
- **Classed `payload_in` keys must be canonical (breaking):** a `payload_in` key with a
  tool-class prefix is accepted only when it is one of the six canonical fields
  (`shell.command`, `edit.file_path`, `read.file_path`, `read.path`, `read.pattern`,
  `read.glob`); anything else was stored by the adapter at a top-level dotted path nothing
  reads. Typos such as `shell.cmd` and invented `mcp.*` keys are now validation errors.
- **Gap report drops pointers:** a symlink whose resolved target is already honoured
  content -- a memory file the coverage table names, or a path inside a directory it
  honours for some kind (`.claude/skills` -> `.agents/skills`) -- is no longer reported as
  a gap the harness will silently ignore; the harness reads those bytes through the other
  path. A real second copy is still `unlinked-copy` drift.
- **Discover provenance:** `discover log` takes `--plugin-version` and `--location` and
  records them verbatim alongside `schema` (kept only when short and shell-free, else
  `<invalid>`; absent reads as unmarked), and `discover summary` marks both the way it
  marks the schema. The OpenCode discovery plugin sends its own generation (the polymorph
  version `capture` bakes in) and `ctx.location`, read defensively.
- **`payload_out.deny`/`ask` must set `exit = 2` (breaking, found in review):** the
  adapter defaults a missing exit to 0, so a deny or ask entry without one -- or with any
  code but 2, the only one documented to block -- rendered as an allow or a non-blocking
  error and passed validation silently, the same fail-open shape issue #35 closed for a
  missing entry. `validate` now requires the explicit `exit = 2`, so the adapter (which
  re-validates at load) refuses such a mapping with a visible NOT-checked fault instead.
  `allow`, `warn`, and `remind` entries are unconstrained.
- **Provenance values match as a whole string (found in review):** a trailing newline
  slipped past the `--plugin-version`/`--location` safe-value pattern (a `$` anchor also
  matches before one); the check now uses `fullmatch`, and such a value records as
  `<invalid>` like any other unsafe value.
- **`check` flags a deny route on an unhonoured exit 2 (issue #49):** `exit2-unhonoured`
  (warning) when an adapter mapping's `payload_out.deny`/`.ask` entry -- which must render
  as exit 2 -- is paired with `exit_2_blocks = false`: the route relies on the one code the
  mapping itself says does not block, so the call would proceed. The shipped mappings are
  all coherent and do not warn.
- **`claude` payloads checked against a live VS Code session:** a fresh Claude Code session
  with the `discover init` logger fired PreToolUse and PostToolUse, and the payloads matched
  the mapping's `payload_in` (tool_name, tool_input.command/.file_path, cwd, session_id); the
  pairing of before/after lines by call id worked on real data.
- **`claude` loses `verified`:** no deny has been seen to stop a call in a live session,
  which `verified` requires (AGENTS.md); the basis moves to the header comment. Breaks:
  `generate` now warns and `check --strict` fails (`mapping-unverified`) for a `claude`
  target.
- **`ask` is hardened by the hook only (issue 70):** the `gemini` draft no longer maps `ask`
  to exit 2, and `validate` rejects any `payload_out.ask` when `capabilities.ask` is `false`.
  Breaks: on `gemini`, an `ask` from a hook that does not read `GUARD_ASK_ENFORCED` is now
  passed through as JSON instead of blocking; a repo-local mapping with such an entry fails
  `validate`.
- **Discovery name and id patterns match the whole string (issue #50):** `_safe` and
  `_id_shaped` (and the call/message-id picker behind pairing) used `$`-anchored `re.match`,
  which also matches before a trailing newline; a value ending in one was kept verbatim as
  a name or id. `fullmatch` now, so it reduces to `<invalid>` or a `{type, length}`
  descriptor like any other unsafe value.
- **`discover probe` (new):** `polymorph discover probe --harness NAME` drives a scripted
  session through a capture driver, one marker command per decision route (allow, deny, json,
  ask, rewrite), with a guard hook that denies only commands carrying that run's random token.
  It prints `[capabilities]` with one evidence comment per flag (observed, derived, or untested
  and left `false`); `--into DRAFT.toml` replaces only that block and leaves `verified` alone.
  It spends tokens and drives a real harness; `zcode` is the only adapter.
- **`capture --harness zcode` (new, blocked):** the driver wires the discovery logger into a
  scratch `.zcode/config.json` and knows the headless invocation (the app's own bundle under
  `ELECTRON_RUN_AS_NODE`, paths derived from the `zcode` wrapper on `PATH`), but refuses to run
  (exit 2): no headless session has yet reached a tool call, so whether hooks fire headlessly
  is unconfirmed. `--print-prompts` still works.
- **Running sessions do not load new hooks:** `manage generate` (under each target it wrote or
  left unchanged) and `equip` (once) print a warning that a session already open will not pick
  up the new hooks. Output only. Not printed by `--check` or `--dry-run`.
- **`discover summary` per session:** a log holding more than one session id gets a
  `per session:` block (payloads, per-event counts, pairing). An id that fails the id shape
  prints as `<invalid>`, so an old-format line cannot forge a summary line. Behaviour change:
  an empty-string session id reads `<invalid>`, not `<no session id>`.
- **`discover summary` slowest deltas:** after the pairing line, the five slowest
  before-to-after deltas by call id (delta, tool name, call id). They approximate how long the
  harness waited on the pre-tool hook, from logger write times.
- **Hook timeouts are stored unchanged:** a fractional `timeout` in `.agents/settings.json`
  was truncated (2.5 became 2) and a numeric string was coerced. A positive int or float is
  now kept as written; anything else is refused with the timeout message. Breaks: a string
  timeout such as `"30"` is now an error.
- **Adapter trust check resolves every root:** the repo's own mappings directory reached
  through a symlinked repo path was refused as outside the trusted dirs (a NOT-checked fault,
  never an allow). Both sides of the comparison now resolve; a directory outside every trusted
  root is still refused.

## 0.0.1.dev0

First state of the project. Python 3.11+, standard library only.

- **Directory:** the repo-side basecamp lives at `.polymorph/basecamp/` (`config.toml`,
  `mappings/` overrides, `decisions/`) — outside `.agents/`, so harnesses and inventory
  tools do not read a manager's storage as repo-provided agent config. The directory is
  named for the basecamp concept, not the tool: polymorph is one basecamp manager among
  potential others.
- **Reader:** reads `.agents/settings.json` and hook scripts under `.agents/hooks/` into a
  canonical config (three events, five tool classes). Settings with no cross-harness
  meaning are reported as unmapped, not dropped. Hook commands must be bare script paths
  that resolve under `.agents/hooks/`.
- **Mappings:** TOML, `schema = 1`, with `delivery = "direct"` or `"adapter"`. Shipped:
  `zcode` (with `verified` text stating its basis), `claude` (basis in its header comment,
  no `verified`) and a `gemini` draft with no `verified`.
- **`generate`:** writes JSON hook configs using the `claude-settings` and `claude-like`
  templates, with `--check` for drift. Lookup of mappings from the repo's
  `.polymorph/basecamp/mappings/` overrides the built-in ones with a warning.
- **`check`:** static analysis with stable finding codes; text, JSON, and SARIF 2.1.0 output;
  `--strict`.
- **Decisions:** a hook that needs an event, tool class, or payload field the target lacks is
  an undecided item until `.polymorph/basecamp/decisions/NAME.toml` answers it. `generate`
  writes nothing for that target and exits 3 (it used to skip and report, exit 0); `check`
  gains `decision-undecided`, `decision-weakens-guard`, `decision-stale`, `decision-invalid`
  and drops `hook-no-equivalent`.
- **`adapter`:** runtime shim translating native payloads to the canonical protocol and
  answers back, exporting `GUARD_*` capability variables; faults produce a visible
  "NOT checked" message and never a deny.
- **`validate` and `conformance`:** mapping validation and fixture replay, with fixtures for
  `claude` and `zcode`.
- **`discover`:** `init`, `log`, `summary`, `draft`, `reload-check`. Logs are redacted by
  default; `--full` and `--env-be-very-careful` are opt-ins. Drafts are unverified and
  built only from observed names.
- **`capture`:** `polymorph capture --harness NAME` runs the discovery procedure itself:
  scratch directory, logger installed by a shipped driver (`opencode`; `claude`, blocked until confirmed live),
  fixed steps through the harness's headless mode, then `summary.txt`, `draft.toml`,
  `report.md`, and `log.jsonl`, and cleanup. It spends tokens, so nothing runs without a typed
  `yes` after a cost warning (`--yes` still prints a notice; a non-interactive stdin without it
  refuses). The harness runs with `PATH`, `HOME`, and `XDG_*` only. Acceptance for issue 16, as
  met so far: the stub-harness tests cover confirmation, cancel, cleanup, timeouts, Ctrl-C,
  scratch-only writes, and the environment; it has not been run against a real harness.
  `--print-prompts` prints the manual prompt kit. README gains "Cost and responsibility".
- **`capture` and signals:** SIGTERM and SIGHUP now run the same cleanup as Ctrl-C (kill the
  harness's process group, remove the scratch directory) and exit 143 and 129; the previous
  handlers are restored afterwards. A signal that arrives during that cleanup no longer cuts
  it short: the cleanup runs again to the end, and the exit status is the signal's.
- **`capture` keeps late log lines:** when the harness exits by itself, its process group is no
  longer killed at once (that killed the plugin's logger children before they wrote); the
  step waits, up to 10s, until the group is empty and the log has stopped growing. A timeout
  or a signal still kills it immediately.
- **`capture` scratch directory:** made with `mkdtemp` directly in the system temp dir
  (`polymorph-capture-NAME-XXXXXXXX`), no shared `/tmp/polymorph-capture` parent. Cancelling
  with `--keep` no longer prints both "no scratch directory was left" and "kept scratch directory".
- **`capture` argument checks:** `--out` that cannot be created or written, and a
  `--step-timeout` or `--total-timeout` that is not finite and above 0, exit 2 before the
  question and before any step runs.
- **OpenCode capture plugin:** tool-hook registration is wrapped in try/catch so a synchronous
  throw cannot escape `setup()`; the logger is spawned as `sys.executable` directly (no
  `/usr/bin/env`), with `PYTHONPATH` as its entire environment via the spawn `env` option. The
  example in `docs/examples/` gains the matching `POLYMORPH_ENV` constant. The JavaScript was
  not run (no node in the tests); the tests read the rendered text.
- **`ship-land` refusals:** before merging it now refuses a PR whose head is in another
  repository, whose head branch equals the base or is `main`, `master`, `experimental`, or the
  repo's default branch, or whose base is not the default branch (`--allow-base BRANCH` for a
  stacked PR). The local branch is deleted with `-d`, or `-D` only when it is exactly the
  verified head; the remote branch is kept while another open PR is based on it.
- **`discover` event names:** names may contain `.`, `-`, and `:` (OpenCode sends
  `execute.before`, `execute.after`, `session.created`); the draft guesses `pre_tool` and
  `post_tool` from a trailing `before` / `after`, marked `guessed from name`, lists other
  observed names in a comment under `[events]`, and `summary` shows the real names. Mapping
  validation accepts the same characters in `[events]` values.
- **`discover summary` and `draft` on noisy captures:** tool events only by default
  (`--include EVENT` adds, `--event EVENT` selects); lines sorted by `ts`; `before` and
  `after` paired by call id and message id with unpaired ones reported; output-like objects
  keep nested key paths (depth-limited, values still `{type, length}`) and the draft lists
  them under `[payload_out]`; boolean `tool_input` keys such as `background` are listed;
  log lines carry `schema: 1` (older lines still read). Call and message ids that look like
  ids are now logged verbatim so pairing works.
- **Docs:** `docs/observed-opencode.md` (what a live OpenCode v2.0.32 capture showed, with
  documented, binary-only, and untested claims kept apart) and an example discovery plugin.
- **Report path:** a `report-harness` agent skill and a Harness report issue form.
- **Docs:** getting started, concepts, writing a mapping, CLI reference, discovery, CI, and
  limits.
- Packaging: a Nix flake and `pyproject.toml`. Built-in mappings and fixtures are package
  data under `src/polymorph/`, so a plain `pip install .` works.
- **Docs:** `docs/observed-zcode-session.md` — what the author's own live ZCode 3.16.2
  session showed (session markers, no inherited agent socket, AGENTS.md ingestion,
  skills loading through the basecamp-store symlink), claims kept apart by how they
  were observed; the zcode coverage table's basis note cites it.
