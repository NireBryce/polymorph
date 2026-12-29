# security-release in polymorph

- A release is a promotion of `experimental` to `main` (skill `promote-to-main`). There are no
  tags, so there is no number to raise. Give the fix a line in `CHANGELOG.md`.
- For step 2, `<released>` is `origin/main`, and `<base>` is `experimental`.
- A fix cannot be released by itself, because `main` takes only the pull request from
  `experimental`.
- A guard hook or a mapping that can fail open is a security issue here (`AGENTS.md`, "Hard
  rules").
