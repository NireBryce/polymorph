# git-archaeology in polymorph

- The skills and `AGENTS.md` have moved, so `git log -- <path>` shows only a part of their
  history. On 2026-11-01 (`297dbca`) both moved into `.polymorph/basecamp/`. On 2026-12-24
  (`80a2b78`) the skills moved back to `.agents/skills/`. `AGENTS.md` at the top is a link
  since the first move, so its later changes are under `.polymorph/basecamp/AGENTS.md`.
- `vendor/backchannel/` is a copy. Look in NireBryce/backchannel for why a line there
  changed. The files that `.helen/*lock.json` list come from NireBryce/helen.
- Step 4: this prints the pull request of a commit, also in a cloud session, where `gh pr`
  is refused:

  ```sh
  gh api "repos/{owner}/{repo}/commits/<sha>/pulls" --jq '.[] | "\(.number) \(.html_url)"'
  ```

- Do not search `wiki/agent-log/` for the reason of a change. The agent log is deactivated
  (`AGENTS.md`).
