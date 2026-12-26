# vendor/backchannel

A copy of the agent log from [NireBryce/backchannel](https://github.com/NireBryce/backchannel),
at the commit in `REV`, which is the one `flake.lock` pins. Do not edit
`agent_log.py`, `LICENSE`, or `REV` here: change backchannel, then

```sh
nix flake update backchannel
just vendor-backchannel
```

and commit `flake.lock` and this directory together. `nix flake check` (in
`just check` and CI) fails while the copy and the pin disagree
(`checks.backchannel-vendored` in `flake.nix`). Running the tool needs only
Python 3.12 or later (it exits 2 on an older one; polymorph itself still runs on
3.11): `just agent-log ARGS` or `python3 vendor/backchannel/agent_log.py ARGS`.
Deactivated since 2026-12-08 (`docs/plan-next-phases.md`, T5): sessions do not use it until the user turns it back on. This repository's conventions for it are in `.agent-log.toml`; the procedure is
skill `agent-log`; the style guide is backchannel's `style-guide.md`.

## Files here that reference the log

If the tool's commands change, or it is removed, update or remove each of these
in the same change (skill `docs-sync`):

| Where | What it says about the log |
|---|---|
| skill `agent-log` | the whole procedure: when to read, claim, record, release, abandon and archive |
| skill `use-a-worktree` | nothing while the log is deactivated; when active, read the log and claim paths on entry, write `abandon` when dropping a worktree |
| skill `ship` | nothing while the log is deactivated; when active, archive the worktree's entries before the commit and `git add` the archive file |
| skill `review` | read archived lines in a diff by eye; whole-repo passes list `wiki/agent-log/flags/` and run `just agent-log check` |
| skill `docs-sync` | the row naming backchannel as the owner of the line format and guard rules |
| `.polymorph/basecamp/AGENTS.md` | the "agent log is deactivated" hard rule (when active: "log your work"), the `just agent-log` command line, the `vendor/backchannel/` and `wiki/` architecture rows, the skills-table row |
| `wiki/patterns.md` | the "shared log of what happened" row |
| `wiki/agents-lessons-learned.md` | the lessons that name backchannel's tests |
| `justfile` | the `agent-log`, `agent-log-check`, and `vendor-backchannel` recipes, and `agent-log-check` in `preflight` |
| `tests/test_run_recipe.py` | the preflight dependency list |
| `tests/test_vendor_backchannel.py` | the vendoring script, and the pin of `.agent-log.toml`'s archive path |
| `flake.nix`, `flake.lock` | the `backchannel` input and `checks.backchannel-vendored` |
| `.agent-log.toml` | the archive path, the sensitive words, and the identity hint for this repository |
