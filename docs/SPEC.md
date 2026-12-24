# polymorph spec (schema 1)

Origin: NireBryce/nixos-configs issue 597. polymorph reads a repo's Claude Code agent
config (`.agents/settings.json`, `.agents/hooks/`) and produces hook configs for other
coding harnesses, driven by declarative per-harness TOML mappings. Readers in, mappings
out; no control flow in mappings. Python 3.11+, stdlib only (`tomllib`, `json`, `argparse`).

## Module ownership (parallel work; do not edit another's files)

| Area | Files | Contract it exposes |
|---|---|---|
| core | `src/polymorph/canon.py`, `reader_claude.py`, `mapping.py`, `generate.py`, `cli.py`, `__main__.py` | `Canon`, `load_mapping`, `generate` |
| adapter | `src/polymorph/adapter.py`, `extractors.py`, `exprs.py` | `translate_in`, `translate_out`, `run_adapter` |
| conformance | `src/polymorph/conformance.py`, `validate.py`, `src/polymorph/fixtures/**`, `src/polymorph/mappings/**` | `validate_mapping`, `run_fixtures` |
| inventory | `src/polymorph/inventory.py`, `src/polymorph/coverage/*.toml` | `read_inventory`, `load_coverage`, `gaps` |
| adopt | `src/polymorph/adopt.py`, `links.py` | `adopt`, `plan`, `apply` |
| report | `.polymorph/basecamp/skills/report-harness/SKILL.md`, `.github/ISSUE_TEMPLATE/harness-report.yml` | none |

## Canonical config (`canon.py`)

```python
@dataclass(frozen=True)
class Hook:
    event: str          # "session_start" | "pre_tool" | "post_tool" | "stop" | "user_prompt_submit"
    classes: tuple[str, ...]   # subset of shell, edit, read, mcp, other; () = all (session_start)
    script: str         # path relative to repo root, must resolve under hooks_dir
    timeout: int | None

@dataclass(frozen=True)
class Canon:
    hooks: tuple[Hook, ...]
    unmapped: tuple[str, ...]   # human-readable settings keys with no cross-harness meaning
```

Claude reader: matcher regex `Bash`->shell, `Edit|Write|MultiEdit`->edit,
`Read|Grep|Glob`->read, `mcp__*`->mcp, else other. `permissions.*` and `attribution`
are reported in `unmapped`, never dropped silently. A script outside `.agents/hooks/`
(after `realpath`) is refused with an error. The resolved script path is embedded in
generated command lines, so it may contain only plain path characters; quotes, whitespace,
`$`, backticks, or other shell metacharacters are refused with an error. A command that
names `${CLAUDE_SKILL_DIR}` is refused with an error that names `$CLAUDE_PROJECT_DIR`:
Claude Code sets that variable only inside a skill's text and frontmatter, never for a
settings hook (issue #137). Skill frontmatter (its hooks and `allowed-tools`) is not read.

Events. The canonical events are `session_start`, `pre_tool`, `post_tool`, `stop`, and
`user_prompt_submit` (Claude's `SessionStart`, `PreToolUse`, `PostToolUse`, `Stop`,
`UserPromptSubmit`). The last three have no tool class, so a hook on them is always for
all and a matcher on them is ignored. This list is where it stands, not a limit: further
events, such as `PermissionRequest` (seen once under ZCode, with no known trigger beyond
question prompts), are added when a harness's behaviour for them is observed, and until
then a Claude settings entry for one is reported as `unmapped`. Adding an event is a
schema change; see skill `change-the-schema`. A harness that has an event but does not
honour its answer (ZCode's `Stop` and `UserPromptSubmit`) still maps it: the mapping
header says what is unhonoured, and the hook runs for its side effects only.

## Mapping file (TOML, `schema = 1`)

```toml
schema = 1
name = "zcode"
verified = "2026-10-30, live session"      # absent => generator warns
config_path = ".zcode/config.json"
format = "json"
template = "claude-like"                   # shipped writer: claude-like (hooks.enabled + hooks.events) or claude-settings (hooks.<Event>)
delivery = "direct"                        # optional: "adapter" (default) or "direct"; see below

[tools]                 # class -> native tool names (str or list)
shell = "Bash"
edit  = ["Edit", "Write", "MultiEdit"]
read  = ["Read", "Grep", "Glob"]

[events]                # canonical event -> native event; missing => reported gap
session_start = "SessionStart"
pre_tool = "PreToolUse"
post_tool = "PostToolUse"
stop = "Stop"
user_prompt_submit = "UserPromptSubmit"

[capabilities]
ask = false             # exported as GUARD_ASK_ENFORCED=0/1
post_event = true       # GUARD_POST_EVENT
exit_2_blocks = true    # GUARD_EXIT2_BLOCKS
rewrites_input = false  # GUARD_REWRITES_INPUT
json_answers = true     # GUARD_JSON_ANSWERS

[payload_in]            # canonical key = "native.dotted.path"
tool_name = "tool_name"
"shell.command" = "tool_input.command"
"edit.file_path" = "tool_input.file_path"
cwd = "cwd"
# extractor = "apply_patch_paths"   # optional; named built-in, never code

[payload_out]
deny = { exit = 2, stderr = "{reason}" }
```

`delivery` (optional, default `"adapter"`): how `generate` writes the hook command.
`"adapter"` emits `python3 -m polymorph adapter --harness NAME -- "$CLAUDE_PROJECT_DIR/<script>"`.
`"direct"` emits just `"$CLAUDE_PROJECT_DIR/<script>"`, for a harness that already speaks the
canonical protocol. It is only valid for an identity translation: `payload_out` empty and every
`payload_in` value equal to the canonical Claude path (`tool_name`, `cwd`, `session_id`,
`shell.command`, and `edit.file_path` -> `tool_input.command`/`tool_input.file_path`,
`read.file_path` -> `tool_input.file_path`, `read.path`/`read.pattern`/`read.glob` ->
`tool_input.path`/`.pattern`/`.glob`). Any other `payload_in` key (including `extractor`) or
a non-empty `payload_out` makes `delivery = "direct"` a validation error (`polymorph manage check`
reports `mapping-invalid`). A direct mapping's `[tools]` names are matchers the harness
evaluates itself, so the classed kinds must be the canonical names (`Bash`; `Edit`, `Write`,
`MultiEdit`; `Read`, `Grep`, `Glob`; `mcp__*`) -- a renamed tool would silently never match.
`other` is unconstrained.

Required: `schema`, `name`, `config_path`, `format`, `template`, and the tables `[tools]`,
`[events]`, `[capabilities]` (all five keys), `[payload_in]`, `[payload_out]`; an empty table
is valid. `generate`, `validate`, and `check` apply the same rule (loading a mapping runs
`validate_mapping`), so a mapping missing one is refused by all three. Optional: `verified`,
`delivery`, `[skill_load]` (see "The skill-load record"). `context_file` and `skills_dir` were removed: a mapping that sets either is
refused, and what a harness reads (memory files, skills) is said by its coverage table
("Inventory and coverage tables").

A classed `payload_in` key must be one of the canonical fields (`shell.command`,
`edit.file_path`, `read.file_path`, `read.path`, `read.pattern`, `read.glob`); any other
`CLASS.field` key is a validation error, because the adapter would place its value at a
top-level dotted path nothing in the canonical payload reads.

A `payload_out.deny` or `payload_out.ask` entry must set `exit = 2`, the canonical block
exit: the adapter defaults a missing exit to 0, which renders the answer as an allow, and
no other code is documented to block. `allow`, `warn`, and `remind` entries are unconstrained
(they are not block claims).

Expressions are dotted paths and `{placeholder}` substitution only; output is
JSON-encoded, never string-pasted. Unknown keys are a validation error. No field is
ever executed, shell-expanded, or loaded as code.

## Wire protocol

Canonical = Claude Code hook protocol: stdin JSON with `tool_name`, `tool_input`,
`tool_response`, `cwd`, `session_id`; answers via `hookSpecificOutput.permissionDecision`
(`allow|ask|deny`) + `permissionDecisionReason`, `additionalContext`, `systemMessage`,
post-call `decision:"block"`, or exit 2 with stderr.

Adapter invocation: `python3 -m polymorph adapter --harness NAME [--mappings DIR] -- SCRIPT`.
Sets `GUARD_*` capability env vars, runs the script with the canonical payload, maps the
answer to native form. A fault (translation failure, bad payload, crashing or timed-out
hook, unreadable mapping, usage error) fails closed by default: the call is blocked with a
visible reason, rendered through the mapping's `payload_out.deny` route (else a JSON deny
when `json_answers`, else exit 2 and stderr). `--fail-open` (or `fail_open` in
`config.toml`, which `generate` writes into the command) is the opt-in other way: the call
proceeds with a visible "NOT checked" message (a `systemMessage` with exit 0 when
`json_answers`, else stderr with exit 1). Neither is silent. A hook answer polymorph cannot
translate (an unknown decision shape) is such a fault too: never a silent allow. `ask` on a harness
with `ask = false` is hardened to deny by the *hook* reading `GUARD_ASK_ENFORCED`, not by
the adapter, so `validate` rejects any `payload_out.ask` entry on such a mapping.

## Repo layout (everything polymorph stores in a repo)

```
.polymorph/basecamp/
  config.toml            # enabled = ["zcode", ...]  (targets to generate); fail_open = [...] (optional: targets whose adapter commands carry --fail-open); skill_log = "PATH" (optional: see "The skill-load record")
  mappings/NAME.toml     # repo-local mapping; overrides a built-in of the same name, with a warning
  coverage/NAME.toml     # what one harness honours of the discover-and-report kinds; overrides built-in, with a warning
  decisions/NAME.toml    # answers to generation-time mismatches; see "Decisions"
  hook-reads.toml        # fields a hook script reads beyond its tool classes' defaults; see "Decisions"
  scenarios.toml         # hook and skill evaluation scenarios; see "Evaluation scenarios"
  loadout.toml           # equip's provenance manifest: per issued artifact its sha256, source, and the mapping-path + mapping-hash it was generated from; per made symlink its target
  generated/NAME/        # generated shims and plugin files (planned)
```

Generated harness configs stay where the harness reads them (the mapping's `config_path`).
Discovery logs go to `.polymorph/discovery/` (by default under the current directory, or
`--log-dir`). polymorph edits `.gitignore` only when `equip --gitignore` appends the issued
artifact path; add `.polymorph/discovery/` yourself so a
raw log is not one `git add` away from being committed. `--full` (on `discover init` and
`capture`) is refused without an explicit `--log-dir` / `--out`, and without
`--i-really-want-this-in-the-repo-raw`; with both it still asks for a typed `yes`. The log is
plain text: nothing encrypts or hides it.

## Inventory and coverage tables

The discover-and-report kinds (skills, rules, memory, `.claude/`) are read as paths and
symlink targets only; file contents are never opened, and every found path is reported --
nothing is dropped for lacking a `SKILL.md` or any other marker. What a harness honours of
those kinds is data, not code: `coverage/NAME.toml`, schema 1, closed-world (an unknown key
or kind is an error), with `load_mapping`'s lookup rules (the repo-local file overrides the
built-in with a warning; an explicit dir must be the repo's, the built-in's, or trusted). A
harness with no coverage table means nothing is known about it: the gap report claims
nothing rather than claiming a gap. The gap report lists each provided path the table gives
no way of honouring. A symlink whose resolved target is already honoured content is a
pointer, not a gap (issue #31): a memory file the table names, or a path inside (or equal
to) a directory the table honours for some kind -- `.claude/skills` -> `.agents/skills`
when the table honours skills at `.agents/skills` -- is read by the harness through that
other path, so it is not reported. So is a symlink into a transliterated kind's source
(`.claude/settings.json` -> `.agents/settings.json`): every harness gets those settings
and hooks through generate, never by reading the file. A memory item is honoured only by resolving to a named
memory file; a real second copy stays `unlinked-copy`, and a symlink to anything else stays
a gap. Owner: `inventory.py`.

`adopt` converts a repo at rest into store-and-symlink form: it moves `AGENTS.md`,
`CLAUDE.md`, `.claude/rules/`, and `.agents/rules/` into the basecamp
store and replaces each original path with a relative symlink into it. It refuses a path
that is already a symlink (reporting where it points), a path with uncommitted changes or ignored by git
(`git status --porcelain --ignored`; a directory that is not a git worktree refuses everything), and
a store copy that already exists beside the file at rest. A second run is a no-op.
Hook scripts, `.agents/settings.json`, and `.agents/skills/` are never moved: they stay
where the harness reads them. Which skills a repo has is up to the repo, or to a tool that
keeps them, such as [helen](https://github.com/NireBryce/helen), which links each skill
from `.agents/skills/` into its own directory. adopt never edits a file through a symlink -- the store copy is the only one
written -- and writes nothing outside the repository. Owner: `adopt.py`.

Links (`links.py`, issue #39). `equip` (for its harness) and `adopt` (for every harness with a
coverage table) create the symlink that closes each `no-link` gap: the path the harness reads
is made a relative link to the provided file or directory (`CLAUDE.md -> AGENTS.md`,
`.claude/skills -> ../.agents/skills`, `.claude/rules -> ../.agents/rules`). Only `no-link`
is acted on. A real file or directory at the read path (`unlinked-copy`) and a symlink to
somewhere else (`points-elsewhere`) are never replaced or rewritten; the gap report names
them. Links are made only from built-in coverage tables: a repo-local table is data the
repository ships, and it does not get to choose where polymorph creates a symlink. A link
path under `.git` or `.polymorph`, or below a symlink that leaves the repository, is refused,
and so is a path two harnesses want linked to different targets. Each link made is recorded
in `loadout.toml` as `[links.NAME]` `"PATH" = {target, kind}`, so a link polymorph made can be
told from one the user made. `--no-links` on both commands skips this.

## The env contract

`.polymorph/basecamp/env.toml` holds host facts: the machine agent key's rendered path
(and optional scope), the environment variable names a harness session must not inherit
(`[vault] unset`), and per-harness session markers (`[harness.NAME] exports`). Schema 1,
closed-world like everything else. The key path is embedded in `GIT_SSH_COMMAND`, which
git runs through a shell, so it may contain only plain path characters; exports are
NAME=value with a plain variable name, and loader, interpreter, and shell variables
(`PATH`, `LD_*`, `DYLD_*`, `NODE_OPTIONS`, `PYTHONPATH`, `BASH_ENV`, `GIT_SSH_COMMAND`, ...)
are refused. `polymorph env` emits the contract as shell exports
(a comment header, the key info line, the unsets, `GIT_SSH_COMMAND`, the harness's
exports, values shell-quoted); `--exec CMD` runs CMD under `sh -c` with the contract
applied and exits with its status. A `--harness` name must appear in the host facts or
resolve to a mapping.

Emit-only: the key is referenced by path and its contents are never read, printed, or
moved; no file is written; there is no daemon. A missing harness section that a mapping
backs is valid but emits no markers. Owner: `env.py`.

## Evaluation scenarios

`.polymorph/basecamp/scenarios.toml` (schema 1, closed-world: an unknown key is an error)
lists what a repository's hooks should decide and which prompts should load which skill
(issue #136). It is data, validated and never executed.

```toml
schema = 1

[[hook]]
name = "force push asks"                          # unique among hook scenarios
script = ".agents/hooks/git-guard-pretooluse.sh"  # must resolve to a file under .agents/hooks/
event = "pre_tool"                                # canonical event; default pre_tool
tool = "Bash"                                     # canonical tool name (optional)
command = "git push --force origin feat/x"        # tool_input.command (optional)
file_path = "src/app.py"                          # tool_input.file_path (optional)
cwd = "."                                         # repo-relative; default the repo root
expect = "ask"                                    # allow | ask | deny | warn | remind

[[skill]]
name = "a bare push goes through ship"
skills = ["ship"]
query = "push"
files = ["README.md"]                             # optional
expected_behavior = ["loads the ship skill"]
```

`polymorph manage scenarios [--repo .] [--harness NAME]` runs each hook scenario offline:
it hands the script the canonical payload (`session_id`, `cwd`, `hook_event_name`,
`tool_name`, `tool_input`) on stdin, with the `GUARD_*` variables of the harness's mapping
(default `claude`, looked up as the adapter does) and `CLAUDE_PROJECT_DIR` set to the repo.
The outcome is the canonical answer's kind: exit 2 is `deny`; a JSON answer is classified as
the adapter does (`permissionDecision`, `decision: "block"`, `additionalContext` -> `warn`,
`systemMessage` -> `remind`); no output, or an explicit allow, is `allow`. A missing
script, another exit code, a 60 second timeout, or stdout that is not a JSON object is
`error`, which matches no expectation. It prints one line per scenario (`ok`, `FAIL` with
the wanted and observed outcome and the reason, or `skip` for a skill scenario) and a
summary, and exits 0 when every hook scenario matched, 1 when one did not, 2 on an invalid
or missing file. It runs the repository's hook scripts, which `check` never does, and no
model or harness. Skill scenarios need a live harness and are listed as not run: no runner
for them is built, because it would spend the user's money. Owner: `scenarios.py`.

## The skill-load record

A repository that ships skills can ask every harness it generates for to append one line
per skill load to a file, so one reader of one format counts which skills fire (issue
#135). `config.toml` names the file:

```toml
skill_log = ".polymorph/skill-loads.jsonl"   # repo-relative, plain path characters only
```

A mapping says where that harness signals a load, in an optional `[skill_load]` table of
data only:

```toml
[skill_load]
event = "PostToolUse"        # native event the recorder hook is registered on (required)
matcher = "Skill"            # native tool matcher (optional)
skill = "tool_input.skill"   # dotted path to the skill name in the payload (required)
session = "session_id"       # dotted path to the session id (optional)
```

With `skill_log` set, `generate` adds one hook entry on `event`/`matcher` that runs
`python3 -m polymorph record-skill-load --harness NAME -- "$CLAUDE_PROJECT_DIR/<skill_log>"`,
beside the guard hooks; for a target whose mapping has no `[skill_load]` it prints a
`warning:` that skill loads are not recorded there and writes no entry; `check` reports the
same target as `skill-load-unrecorded`. The recorder
appends `{"harness", "session", "skill", "ts"}` (`session` null when absent, `skill` cut at
200 characters, `ts` UTC to the second) and nothing else: no skill arguments and no tool
output. It never blocks: every fault (usage error, no mapping, no table, a payload with no
skill name) is one stderr line and exit 0. The recorder needs `python3 -m polymorph`
importable where the harness runs hooks, which a `delivery = "direct"` target otherwise
does not; where it is not, the hook fails, the call goes on, and nothing is recorded.
`generate` prints a `note:` saying so for each direct target it writes a recorder into.
Only the `claude` mapping has a `[skill_load]`
table; for `zcode` and `gemini` a skill-load signal has not been observed. Owner:
`skill_load.py`.

## Trust

Hook scripts must resolve under `<repo>/.agents/hooks/`. A mapping's `config_path` must
resolve inside the repository: a symlinked component that leaves it is refused, for the
generated-config read and the write alike. Extractors and templates are
looked up by name in code shipped with polymorph. `--trust-dir` is required to load
mappings from outside the repo's `.polymorph/basecamp/mappings/` or the built-in `src/polymorph/mappings/`.

## CLI

```
polymorph manage generate [--repo .] [--harness NAME ...] [--check] [--mappings DIR] [--trust-dir DIR ...]   # --check: exit 1 on drift
polymorph adapter --harness NAME [--mappings DIR] [--trust-dir DIR ...] [--fail-open] -- SCRIPT
polymorph record-skill-load --harness NAME [--repo DIR] -- LOG   # a generated hook runs it: appends one skill-load line; always exit 0
polymorph manage validate FILE.toml
polymorph manage scenarios [--repo .] [--harness NAME]   # replays hook scenarios against the repo's hook scripts; skill scenarios listed, not run
polymorph manage conformance [--harness NAME]
polymorph manage check [--repo .] [--harness NAME ...] [--format text|json|sarif] [--strict]
polymorph equip --harness NAME [--repo .] [--dry-run] [--gitignore] [--no-links]
                        # the onboarding run: writes the loadout, reports honoured surface, gaps, env; records provenance
polymorph inventory [--repo .] [--harness NAME ...] [--json]
                        # discover-and-report kinds and per-harness gaps; reads paths and symlink targets, never file contents
polymorph manage adopt [--repo .] [--dry-run] [--no-links]
                        # moves agent files at rest into the basecamp store and symlinks back, then links what harnesses read; refuses dirty trees and symlinks
polymorph env [--repo .] [--harness NAME] [--exec CMD]
                        # emits the env contract from host facts (.polymorph/basecamp/env.toml) as shell exports, or runs CMD under it; emit-only
polymorph discover init --harness NAME --config-path P [--event-name E] [--matcher M]
                        [--shape claude-settings|claude-like] [--log-dir DIR] [--full] [--i-really-want-this-in-the-repo-raw] [--env-be-very-careful]
                        # adds the logger as its own matcher group; keeps other hooks; refuses unparsable hooks
polymorph discover log [--full] [--env-be-very-careful] [--plugin-version V] [--location LOC] --out FILE   # stdin -> one JSON line; silent, exit 0 always
polymorph discover summary FILE.jsonl [--include EVENT ...] [--event EVENT ...]
                        # per-event/per-tool key tables, counts, sessions; tool events by default, sorted by ts, paired by id
polymorph discover reload-check --config-path P --scratch-log F [--finish]
                        [--event-name E] [--matcher M] [--shape claude-settings|claude-like]
polymorph discover draft FILE.jsonl --name NAME [--include EVENT ...] [--event EVENT ...]
                        # prints draft mapping, no `verified`
polymorph capture --harness NAME [--yes] [--keep] [--steps STEP ...] [--step-timeout S] [--total-timeout S]
                  [--out DIR] [--full] [--i-really-want-this-in-the-repo-raw]   # runs a real harness headless in a scratch dir; typed `yes` unless --yes
polymorph capture --print-prompts        # prints the manual prompt kit, runs nothing
```

Discovery log line: `{schema (1; older lines lack it and still read), ts, event, tool_name, session_id, env_keys (empty unless `--env-be-very-careful`; then PROJECT/WORKSPACE/HARNESS-like names only), redacted, raw
(parsed JSON or text), keys, tool_input_keys}`; event/tool_name/session_id are null when absent.
`plugin_version` and `location` (issue #23) appear only when the calling plugin passed
`--plugin-version`/`--location`: a value is kept verbatim when short and free of shell
characters, becomes `<invalid>` when it is not, and a missing key reads as unmarked in the
summary, which marks both the way it marks the schema.
By default every value in `raw` except structural ones (event, tool name, ids that look like ids, permission mode) becomes `{type, length}`; output-like objects (`tool_response`, `output`, `result`) keep nested key names to three levels with `{type, length}` leaves; `--full` logs raw payloads. A value under an id-named key that looks like a credential (GitHub, OpenAI, AWS, Slack, GitLab tokens; JWTs) does not look like an id: it is reduced like any other value.
Logger failures go to `<name>.errors.jsonl` beside the log (best effort; exit 0, no stdout).
The default log is redacted as above; a `--full` log holds full commands and file contents and must not be shared.
The log is untrusted data: draft copies back only values matching strict name patterns,
never command text or paths, and omits what it did not observe. Comments carry evidence
counts, `guessed from name` marks, unclassified tools, and inferred config_path/template. Owner: `discover.py`.

Generate output lists, per target: unmapped settings, the questions for undecided mismatches,
applied decisions (`weakened:` for the weakening ones), stale decisions, notes, and a warning
that sessions already running will not load the new hooks (equip prints the same warning; not
on `--check` or a dry run, which write nothing). Exit codes of
`generate`: 0 ok, 1 `--check` found drift, 2 usage or internal error (including an invalid
decision file), 3 undecided mismatches.

## Decisions

When a target harness has more or fewer fields or events than a hook needs, `generate` does
not guess and does not drop the hook silently. Each mismatch is *undecided* until
`.polymorph/basecamp/decisions/NAME.toml` answers it. The file is data: validated, never executed.

```toml
schema = 2

[decisions.".agents/hooks/edit-check.sh:post_tool:no-event"]   # id = <hook-script>:<event>:<kind>
choice = "substitute:BeforeTool"
date = "2026-10-30"
note = "optional free text"
```

Top-level keys are `schema` (must be 2) and `decisions`; unknown keys are errors. An entry has
`choice` and `date` (`YYYY-MM-DD`) and may have `note`. The id is the hook script path relative
to the repo root, a colon, the hook's canonical event (`session_start`, `pre_tool`, `post_tool`, `stop`, `user_prompt_submit`, or
`post_tool`), a colon, and the kind. One decision covers every hook of that script on that
event that has that mismatch in that target. (Schema 1 ids had no event: one script
registered under several events produced the same id for each, and one decision answered
every event it was registered under, with `generate` recording only the first
application's weakening. The event dimension is the schema 2 break.)

To migrate a schema 1 file by hand: set `schema = 2`, then for each old `<script>:<kind>`
entry, find the events `.agents/settings.json` registers `<script>` under (the event keys
whose matcher groups carry its command), map `SessionStart`/`PreToolUse`/`PostToolUse` to
`session_start`/`pre_tool`/`post_tool`, and write one `[decisions."<script>:<event>:<kind>"]`
per event with the same `choice`, `date`, and `note`. A script registered under both tool
events becomes two entries, which is the point: they can now be decided separately. An id
for an event the script is not registered under simply matches no mismatch and reads as
`decision-stale`, not an error.

| Kind | Fires when | Choices |
|---|---|---|
| `no-event` | the hook's canonical event has no entry in the mapping's `[events]` | `skip` (hook not generated); `substitute:<native event>` (register it on that event; the name must be a value of the mapping's `[events]`) |
| `no-tool-class` | a class the hook is scoped to has no entry in `[tools]` | `skip` (hook is registered for the remaining classes; not at all if none remain) |
| `missing-field` | the hook is scoped to a class whose payload field the mapping's `[payload_in]` does not map | `skip` (hook not generated); `run-empty` (generated; the hook sees the field empty) |

Which fields a hook reads is modelled by tool class, not by scanning the script: `shell` reads
`shell.command`, `edit` reads `edit.file_path` (an `extractor` counts), `read` reads any of
`read.file_path`, `read.path`, `read.pattern`, `read.glob`; `mcp`, `other`, and a hook with no
class read none. A guard that reads more says so in `.polymorph/basecamp/hook-reads.toml`
(`schema = 1`; `[hooks."SCRIPT"]` with `reads = [...]`, each a canonical `payload_in` key such
as `tool_response`, `cwd`, or `read.path`). The file is data, validated and never executed,
and closed-world: an unknown key, an unknown field, or a script no registered hook uses is
an error (`hook-reads-invalid`). A declared field the mapping's `payload_in` does not map
raises the same `missing-field` question as a class field. `missing-field` is not checked for
`delivery = "direct"` mappings, whose hooks get the Claude payload unchanged.

Undecided means: `generate` writes nothing for that target, prints each item as a block

```
  question: <id>
    hook:    <script> (<event>, classes <c,...>)
    problem: <what the target lacks>
    options: <choice> | <choice>
    default: skip
    answer:  in .polymorph/basecamp/decisions/NAME.toml add [decisions."<id>"] with choice = ..., date = ...
```

and exits 3. Other targets are still written. polymorph never prompts; an agent relays the
questions to its user and writes the answers. With `--check`, undecided items also exit 3.

Once decided, `generate` applies the choice and prints `decided:` or, for a weakening one,
`weakened:` per id. Weakening means `run-empty`, or a `substitute` whose native event belongs to
a different canonical event than the hook's own (always so, since the hook's event is the one
that is missing). `check` reports it as `decision-weakens-guard`. A decision whose id matches
nothing now is `decision-stale`. An invalid entry is `decision-invalid` and makes `generate` exit
2 before writing.

The decision is recorded in the decision file and in the `generate` output only. It is not
written into the generated harness config: that format is JSON, which has no comments, and a
`_polymorph` key in a harness's settings file is not known to be tolerated by any shipped
target (none is verified for unknown top-level keys), so none is added.

Extra payload fields a mapping maps that no hook reads are printed once per target as
`note:`, never as a question.

## Fixtures

`src/polymorph/fixtures/<harness>/<case>.json`:
`{"native_in": {...}, "canonical_in": {...}, "hook_answer": {...}|null, "native_out": {"stdout": ..., "exit": N}}`
covering deny, ask, warn(additionalContext), remind(systemMessage) for each mapping.

The `gemini` mapping is an unverified draft written from a sketch, not from a captured session,
so it has no fixtures; `check` reports `fixtures-missing` for it until a harness report supplies
real ones. Invented fixtures would only restate the guess.

## polymorph manage check

`polymorph manage check [--repo .] [--harness NAME ...] [--format text|json|sarif] [--strict]`
(`check.py`). Static: never executes a hook script, a harness, or the network; writes nothing.
Finding: `{severity: error|warning|note, code, target|null, message, file|null}`.

| Code | Severity | Fires when |
|---|---|---|
| `no-targets` | error | nothing enabled and no `--harness` |
| `settings-invalid` | error | `.agents/settings.json` missing or not a JSON object |
| `mapping-invalid` | error | mapping fails `validate_mapping`, or cannot be loaded |
| `mapping-unverified` | warning | mapping has no `verified` |
| `mapping-untested-live` | note | every target: block semantics, ask enforcement unproven |
| `direct-ask-unenforceable` | warning | a `delivery = "direct"` mapping sets `ask = false`: the hook runs bare, no adapter sets `GUARD_ASK_ENFORCED`, and the hardening claim is unobservable by the hook (#34) |
| `direct-json-answers-ignored` | warning | a `delivery = "direct"` mapping sets `json_answers = false`: the harness ignores a hook's JSON deny or ask, so a guard answering JSON fails open there and only exit 2 blocks |
| `hook-reads-invalid` | error | `hook-reads.toml` fails validation, or names a script no registered hook uses |
| `skill-load-unrecorded` | warning | `skill_log` is set in `config.toml` and the target's mapping has no `[skill_load]` table: its skill loads are not recorded (#135) |
| `fail-open-enabled` | warning | a target is listed under `fail_open` in `config.toml`: a guard fault lets the call proceed |
| `exit2-unhonoured` | warning | an adapter mapping's `payload_out.deny`/`.ask` route renders as exit 2 while `exit_2_blocks` is false: the route relies on the one code the mapping itself says does not block (#49) |
| `hook-outside-hooks-dir` | error | hook command is not a bare script resolving under `.agents/hooks/` |
| `hook-missing` / `hook-not-executable` | error | script absent / lacks the execute bit |
| `decision-undecided` | error | a hook needs an event, tool class, or field the target lacks and no decision answers it |
| `decision-weakens-guard` | warning | an applied decision is `run-empty`, or a `substitute` whose event is not the hook's own |
| `decision-stale` | warning | a decision id matches no mismatch now |
| `decision-invalid` | error | the decision file or an entry fails validation |
| `setting-unmapped` | note | `canon.unmapped` entries |
| `generated-drift` | error | generated file differs from `generate` output; a missing file is drift |
| `loadout-drift` | warning | a loadout entry's pinned mapping hash no longer matches that mapping file, or the file is gone (the adapter re-reads mappings at run time) |
| `loadout-invalid` | error | loadout.toml fails validation |
| `fixtures-missing` | warning | built-in mapping has no `src/polymorph/fixtures/<name>/*.json` |
| `fixtures-skipped` | note | repo-local mapping: fixtures not checked |
| `fixture-failed` | error | a fixture does not replay (via `polymorph.conformance`) |

Exit: 0 no errors (and, with `--strict`, no warnings); 1 findings fail; 2 usage or internal
error. `text`: grouped by target, `severity code target: message`, then a summary line.
`json`: `{findings, summary: {error, warning, note}}`. `sarif`: SARIF 2.1.0, driver `polymorph`,
rules from the codes seen, `artifactLocation.uri` when `file` is known. Hook-script and
drift checks need a readable settings file; if a hook command is rejected, canon-derived
checks (decisions, unmapped, drift) are skipped for that run.

## Phase scope

Built now: phases 0-3 (schema, canon + Claude reader, `zcode` and `claude` mappings,
capability env, adapter, conformance), plus the report-harness skill (self-report mode).
Not built: discovery mode capture beyond the logger generator, code-generating targets,
plugin packaging, edits to nixos-configs hooks (the capability swap is a separate PR there).
