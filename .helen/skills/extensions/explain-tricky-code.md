# explain-tricky-code in polymorph

- **Where it goes:** the module's docstring holds the explanation, up to 100 characters wide.
  `wiki/code-style.md`, "Comments", keeps the reason for one line at that line, as part 6 of
  the skill does. Ordinary code follows that page and needs no such docstring.
- **First paragraph:** keep it to one short sentence. Some scripts in `scripts/` print the
  first paragraph of their docstring as the text of `--help`.
- **What it is for here:** the path from a payload to an answer (`adapter.py`, `exprs.py`), a
  trust rule, or a place where a fault has to block the call. Say which way each one fails,
  closed or open, and what the user then sees. The trust rules are in `docs/SPEC.md`, "Trust":
  name the section, and do not explain it a second time.
- **A bug that a comment records stays**, where the skill keeps history out of the body
  (`wiki/code-style.md`).
- **Terms:** use those of `docs/vocabulary.md`.
- **Examples:** take a payload from `src/polymorph/fixtures/`. To check a diagram, call
  the function on that input. `PYTHONPATH=src python3 -m polymorph manage conformance` runs all
  fixtures. Do not start a harness for it (`AGENTS.md`, "Hard rules").
- **In `src/polymorph/data/`,** the files are templates. Leave the mark with `@@CONSTANTS@@` as
  it is, because `probe.py` and `capture_drivers.py` write the constants there.
- **Mappings:** what a mapping rests on is in its comments. An explanation does not replace the
  version, the date, or how a thing was seen.
- **Checks:** run `just test` and `just lint`, and `just preflight` at the end. Without `just`,
  run `python3 scripts/run_recipe.py <recipe>`.
