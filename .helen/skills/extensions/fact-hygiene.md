# fact-hygiene in polymorph

- **Kind 1** is most often what a harness does: a file that it reads, the shape of a
  payload, or whether an answer blocks a tool call. Give the harness's version, the date,
  and how you saw it: a live session, a captured payload, or the harness's docs or source.
- **Kind 2:** the `verified` key of a mapping is such a claim. Skill `new-mapping` says what
  it needs. Do not copy its date or its text into prose.
- **Kind 3:** `just docs` finds a broken link, a step of a skill that does not exist, and a
  CLI subcommand that no doc names. It does not find the old name of a flag, a mapping key,
  or a module in prose.
- **Kind 4:** the ratings out of 10 (`wiki/risk-and-impact.md`) are judgments, so they stay.
- Item 7: search `*.toml`, `.github/`, `src/`, and `scripts/` too. Skill `docs-sync` has the
  table of which file owns a fact.
- When a claim is wrong, look for it in the comments of the mappings too, because they
  record what each mapping rests on.
