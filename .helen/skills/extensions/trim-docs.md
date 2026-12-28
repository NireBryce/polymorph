# trim-docs in polymorph

- **It covers** `README.md`, `docs/`, `wiki/`, `.agents/skills/*/SKILL.md`, and `AGENTS.md`,
  which is the file `.polymorph/basecamp/AGENTS.md`. A stale fact is for skill `docs-sync`,
  and unclear wording for skill `plain-prose`.
- **Steps 1 and 6:** run `just docs`, and `just preflight` at the end. Without `just`, run
  `python3 scripts/run_recipe.py <recipe>`. After a change to the lessons page, also run
  `factcheck lessons-index` and `factcheck lesson-refs`, as CI does.
- **`just docs` does not find a broken `#heading` link.** It looks only at whether the file
  exists. After you change a heading, run `factcheck anchors`, as CI does, or search with
  `git grep -n "#<anchor>"`.
- **After you trim a skill of this repo**, run `just stamps-update`. Do not trim the copies in
  `.helen/skills/remote/`: a shorter text goes to helen.

## What has to stay

- The notice "Experimental and unvetted" and the heading "Cost and responsibility" in
  `README.md`, and the links to that heading in `docs/cli.md` and `docs/discovery.md`.
- The name of each CLI subcommand in `docs/cli.md`, and a row for each skill in the table of
  `AGENTS.md`.
- The numbers of the lessons in `wiki/agents-lessons-learned.md`, and the parts of each entry.
- In `docs/observed-*.md`, `wiki/behavior-*.md`, and the comments of a mapping: the version of
  the harness, the date, and how each thing was seen. A mapping rests on them.
- The terms in `docs/vocabulary.md`.

Do not edit `docs/usage.md` or `man/polymorph.1`, which `just reference` writes, or
`wiki/agent-log/`, which is a record.
