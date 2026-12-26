# plain-prose in polymorph

The step numbers here are the skill's.

- The writing rules are in `AGENTS.md`, "Writing". Two of them are not in the skill: a list of
  three or more takes the Oxford comma, and the words "robust", "seamless", and
  "comprehensive" are not used.
- Use the terms in `docs/vocabulary.md`, such as "equip", "loadout", and "gap report", as that
  page defines them. When a reader would not know a term, link to the page instead of replacing
  the word.
- For names and comments in code, follow `wiki/code-style.md`.
- Do not edit `docs/usage.md` or `man/polymorph.1`. `just reference` writes them from the `help=`
  strings in `src/polymorph/cli.py`. A better wording goes there, and a test or a doc can quote
  the old one.
- Do not shorten or soften the notice at the top of `README.md`, which says that this project is
  experimental and unvetted.
- Do not reword a quoted message, a mapping, or a fixture. Tests compare them.
- Steps 2 and 7: run `just docs` and `just lint`, and `just preflight` at the end. Without `just`,
  run `python3 scripts/run_recipe.py <recipe>`.
- A pull request body and an issue that proposes a change end with the ratings that
  `wiki/risk-and-impact.md` describes.
