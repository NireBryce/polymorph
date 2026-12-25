# handoff in polymorph

- Step 1: never commit on `experimental` or `main`.
- Step 2: use the trailer that `AGENTS.md` gives.
- Step 3: use the sections of `.github/PULL_REQUEST_TEMPLATE.md`, with the disclosure line
  first and last, as skill `ship` says. Add **Risk and impact**, scored as skill `ship`
  step 4 describes. **Verified** names the rung reached (unit tests, ran the CLI, ran in a
  live harness).
- Before step 4, check the note for faces: `python3 scripts/no_faces.py message
  <note-file>`.
- Step 6: the line for the next session is `Continue PR #<n>: read it with gh pr view <n>
  --comments and gh pr diff <n>, then do its Next step.`
