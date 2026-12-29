# docs-sync in polymorph

- Use it at the end of any change to behaviour, the schema, the CLI, a mapping, or the
  layout.
- Step 1: run `git diff --stat`. For each changed area, open its owner in the table below,
  and read the claims that it makes.
- Step 2: search for the old name, flag, key, or path in `*.md`, `*.toml`, and `.github/`
  too.
- Step 4: do not copy counts, versions, or `verified` dates into prose. Name the file or the
  command.
- Step 6: run `just docs`. It checks links, that skills are listed, that every CLI
  subcommand is documented, and the banner. It does not check links to headings, which CI
  does with `factcheck anchors`.
- Step 7: say what you checked, and what you could not, such as what only a live harness can
  show.

## Where a fact lives

| Fact | Owner | Others point to it |
|---|---|---|
| mapping schema, canonical config, trust rules | `docs/SPEC.md` | `README.md`, `AGENTS.md` |
| CLI subcommands and flags | `docs/cli.md`, `src/polymorph/cli.py` | `README.md` |
| flag names and help text, the man page | `cli.py` `help=` strings; `just reference` writes `docs/usage.md` and `man/polymorph.1` | never edited by hand |
| what each module does | `AGENTS.md` architecture table | |
| check codes (`polymorph manage check`) | `docs/SPEC.md` | `docs/cli.md` restates the table: change both |
| agent-log line format, kinds, and guard rules | NireBryce/backchannel (`agent_log.py` and `style-guide.md`; changed there, then `nix flake update backchannel` and `just vendor-backchannel` here) | skill `agent-log`, `AGENTS.md`, `vendor/backchannel/README.md` |
| which mappings are verified | the `verified` key in `src/polymorph/mappings/*.toml` | never copied into prose |
