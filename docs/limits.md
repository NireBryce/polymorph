# Limits

polymorph is experimental, unvetted, and sits on a safety path. This page lists what is not
established, in plain terms, so you can decide how much to lean on it. Read it before you
trust a generated hook config.

**Cost:** this runs a real AI model on your account and spends tokens (money or plan usage). Read [Cost and responsibility](../README.md#cost-and-responsibility) before running it. `polymorph capture` is the only command that does this.

## What `check` does and does not tell you

A clean `polymorph manage check` means: the hook scripts named in your settings exist, are
executable, and live under `.agents/hooks/`; each mapping is valid; the generated files on
disk match what `generate` would write; the shipped fixtures replay.

It does **not** mean:

- the harness reads the generated file, or reads it when you expect,
- the harness calls the hook for the tools you think it does,
- a deny from the hook stops the call,
- an `ask` prompts the user,
- the hook script itself is correct,
- the mapping's tool names and payload paths are right for the version you run.

`check` raises a `mapping-untested-live` note on every run to remind you of this. It never
fails the build, by design: it is a reminder, not a result.

## What "verified" means

The `verified` field of a mapping is free text. polymorph checks only that it is present;
it does not read it, and nothing stops anyone writing it for a mapping that was not tested.
The convention this project follows:

- **Absent** means unverified. Drafts, the `claude` and `gemini` mappings, and anything written from an
  issue report start here. `generate` warns and `check` raises `mapping-unverified`.
- **Present** means a named person looked at a named source on a named date, and the text
  says what and how: for example, "payload shape from a captured session on DATE" or "read
  from hook-script comments, not a live run". The text should claim only what was checked.
- **Verified for real use** needs a live session: the generated config loaded in the actual
  harness, a hook seen to fire, and a deny seen to stop a tool call. Capture of payloads
  alone is not that.

Things a live test needs to settle for a mapping, because payloads cannot show them: does
exit 2 block; does a JSON decision field block, and what is its name; is `ask` enforced or
treated as allow; does a post-tool event exist and fire; can a hook rewrite input; do
background tools fire hooks; does a changed hook file need a restart
(`discover reload-check` helps with the last). Until then the capability flags are claims,
and the safe default is `false`.

### Where the shipped mappings stand

| Mapping | `verified` | Basis |
|---|---|---|
| `claude` | absent | Hook files running under Claude Code with these field names, plus a captured session via t3code (see [observed-t3code.md](observed-t3code.md)) and a live VS Code session whose payloads matched `payload_in`. No deny seen to stop a call, so no `verified`. |
| `zcode` | present | Comments in hook scripts that already run under ZCode (payload shape, `ask` treated as allow), plus two live probe rounds on 2026-11-04 (see [observed-zcode-session.md](observed-zcode-session.md)): exit 2 blocks, JSON answers are ignored, the post event fires, input rewrites are not honoured. What it reads for memory and skills is in `coverage/zcode.toml`. |
| `gemini` | absent | A draft from an issue sketch. Every name is a guess. No fixtures. |

Read the mapping's own header comment before relying on it; it states what is and is not
covered.

## Known gaps

**Behaviour**

- The adapter has run in unit tests and a hand-fed run, never as the command of a real
  harness. Discovery has not been run against a live harness by this repository's tests.
- **The adapter fails closed by default, and not for every fault.** A malformed payload, a
  hook that crashes or prints non-JSON, a 60 second timeout, or an internal fault blocks
  the call with `polymorph adapter: this tool call was BLOCKED because the guard hook could
  not run (...)`. Opting into `--fail-open` (or `fail_open` in `config.toml`) turns that
  into a visible `NOT checked` message and lets the call run. Neither covers a fault before
  the adapter starts: for an adapter-delivered hook, a failing `python -m polymorph` (not
  on `PATH`, not importable) is the harness's problem to report, and the harness may treat
  it as non-blocking, so a missing install can still remove the guard. Fail-closed also
  rests on the harness honouring the block (exit 2 or a JSON deny), which only a live test
  shows; see `json_answers` below.
- **`direct` delivery has no fault handling at all.** The hook runs bare. On a harness with
  `json_answers = false` (ZCode) a guard that denies with JSON runs the call anyway;
  `check` reports `direct-json-answers-ignored`. Only exit 2 blocks there.
- The adapter validates the mapping it loads (`validate_mapping`) and treats an invalid
  one as a fault, but it re-reads the file at run time: `loadout-drift` shows a mapping
  that changed after `equip`.
- `permissions` allow/deny rules, `attribution`, other top-level settings, and hook events
  other than SessionStart, PreToolUse, PostToolUse, Stop, and UserPromptSubmit (such as `PermissionRequest` or `Notification`) are reported as
  unmapped and not carried over. Another harness will not inherit your deny list.
- `mcp` and `other` tool classes: no shipped mapping names tools for them. A hook scoped
  only to them is skipped for those targets and reported as a gap.
- `generate` rewrites the whole `hooks` key of the target file; hooks added there by hand
  are lost.
- A mapping's `format` may validate as `toml` or `yaml`, but only `json` can be generated,
  and only with the `claude-settings` and `claude-like` templates.
- Hooks must be a single bare script path; commands with arguments are refused.

### What reaches the model on a denied call

A hook that delivers a reminder through `additionalContext` and records it as shown can
lose the reminder when the same call is denied, depending on the harness (issue #138).
polymorph generates no deny output of its own and does not merge a reminder into a deny
reason; a guard that needs the reminder delivered puts it in the deny reason itself. What
is known per channel:

| Channel on a denied `PreToolUse` call | Claude Code | ZCode |
|---|---|---|
| deny with a reason (issue #138 does not say whether JSON or exit 2) | the reason reaches the model (2.1.314) | see the next two rows |
| JSON `permissionDecision: "deny"` with `permissionDecisionReason` | blocks; the reason reaches the model (Claude Code's hook documentation; not observed here) | ignored: the call runs, no text reaches the model (3.17.2, 2026-11-04) |
| exit 2 with stderr | blocks; stderr reaches the model (Claude Code's hook documentation; not observed here) | blocks; the stderr line is the whole tool result (3.17.2, 2026-11-04) |
| `additionalContext` from a second hook on the same call | reaches the model with the deny reason (2.1.314, two parallel `PreToolUse` hooks, one deny and one context) | not observed; with an exit 2 deny, unknown |
| `additionalContext` from the denying hook itself | not observed | not observed |
| `systemMessage` | not observed on a denied call | not observed on a denied call |

The ZCode cells rest on [observed-zcode-session.md](observed-zcode-session.md): JSON
permission answers were ignored, and an injected `UserPromptSubmit` stdout line never
landed, so a reminder that depends on JSON output should be assumed lost there until a
live session shows otherwise. Under ZCode the one channel seen to reach the model on a
block is the stderr of an exit 2.

### Skill-scoped paths: `${CLAUDE_SKILL_DIR}`

Claude Code substitutes `${CLAUDE_SKILL_DIR}`, the directory that holds a skill's
`SKILL.md`, in the skill's own text and frontmatter: its hooks and its `allowed-tools`
rules, such as `Bash("${CLAUDE_SKILL_DIR}/scripts/render.sh" *)`. A hook in
`.agents/settings.json` runs outside any skill, where only `$CLAUDE_PROJECT_DIR` is set.
polymorph reads settings hooks only, so it refuses a settings hook command that names
`${CLAUDE_SKILL_DIR}` and says to use `"$CLAUDE_PROJECT_DIR/.agents/hooks/<script>"`
(issue #137). It does not read skill frontmatter: a hook or `allowed-tools` rule declared
in a `SKILL.md` is not carried to another harness, and no gap report names it.

When `.claude/skills` is a symlink (the layout `adopt` and `equip` make, `.claude/skills
-> ../.agents/skills`), Claude Code reported the link path, `.claude/skills/<name>`, as the
skill's base directory, not the resolved target: seen in two sessions, the one issue #137
describes and the 2026-12-15 session that wrote this section. That the variable takes the
same value is inferred from the base directory line, not observed. A script named through
the variable resolves either way, since the link leads to the same files.

`claude plugin validate` reported an error and checked nothing when the `skills`
directory it was given, or the `.claude` directory above it, was a symlink (issue #137).
Give it the resolved directory, such as `.agents/skills` or the store path the link
points to.

### Built-in memory

polymorph's output — and the loadouts the [loadout pivot plan](plan-loadout-pivot.md)
proposes: sets of initial conditions meant to be loaded at every agent launch — is
as-yet untested on agents whose harness has a built-in memory that persists across
launches, and it probably never will be tested. Loading the same conditions at every
launch can make such a memory accumulate, duplicate, or contradict them, so the
combination may cause adverse effects.

**Not built**

- `.polymorph/basecamp/generated/`, code-generating targets, plugin
  packaging, and capability or timing notes beyond what payloads show.
- Only a Claude Code reader exists. Canonical config comes from `.agents/settings.json`.

**Security posture**

- Guards in this ecosystem are usually string matchers. They are not a security boundary,
  and polymorph, which copies them to more places, does not make them one.
- polymorph's own protections (scripts confined to `.agents/hooks/`, mappings as data,
  strict name patterns when drafting) limit what a mapping file or log can make polymorph
  do. They do not review your hook scripts.
- Nobody outside the author has reviewed the code.

## Where the code and the spec differ

[SPEC.md](SPEC.md) is the contract. Where the code does something it does not say:

- The spec says fixtures cover deny, ask, warn, and remind "for each mapping"; `gemini` has
  none.
