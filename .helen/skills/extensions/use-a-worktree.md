# use-a-worktree in polymorph

- Branch from `origin/experimental`, where work lands by default (skill `ship`) and
  where the promotion to `main` starts (skill `promote-to-main`). `.helen/config.toml`
  sets it, so leave `<base>` out. Pass `origin/main` only when the user asks for a change
  based on `main`.
- Pass `--root <scratch>` with the session's scratch directory. Without it the worktree
  goes to `/tmp`. Git does not ignore `.claude/worktrees/` here, so do not put one there.
- A worktree does not isolate a harness's workspace config, such as
  `.zcode/config.json`. Let one session at a time write its hook wiring. A running
  session keeps the wiring it started with, so another session's write lands on disk
  unseen: diff the file before you trust a run's setup.
- `git add` a new file before `just check` or `just docs`, or neither sees it.
- `just ship-land PR --head <commit>` deletes the branch and its worktree after the merge. For an
  abandoned branch, run `git worktree remove <path>`, then `git worktree prune`.
