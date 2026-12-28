---
name: use-a-worktree
description: Sets up an isolated git worktree so work does not happen in a checkout another session may share.
when_to_use: Before any task that will branch, commit, merge or check out, at the first git command that moves a branch or changes what is checked out.
---

# Working in your own worktree

**Form:** procedure

## Applies to

Use a worktree from the first git command in a session that changes what is
checked out or where a branch points, such as `switch -c`, `commit`, `merge` or
`branch -d`. Read-only work does not need one.

Stay in the current checkout when:

- the user names it or tells you to work there;
- the task is about that checkout's own state;
- you already made a worktree for this branch in this conversation. Use one
  worktree per branch, not one per command.

## Why this exists

Two sessions that share a checkout disturb each other: files change back, the
current branch changes, and `git branch -d` fails because the other session has
the branch checked out. A worktree has its own files and its own `HEAD`. It
shares the repository's branches and objects.

## Before you start

The target repository is the one you will change. It can differ from the one
the session started in. Use its path as `<repo>` in every command below.

`<skill>` is the directory that holds this file.

## Steps

1. **Read the target repository's own conventions.** Find its top directory,
   then read whichever of these exists:

   ```sh
   git -C <repo> rev-parse --show-toplevel
   ```

   - `<top>/.helen/skills/extensions/use-a-worktree.md`
   - `<top>/.agents/.helen/skills/extensions/use-a-worktree.md`

   Follow the extension where it differs from this file. If neither exists,
   read the repository's `AGENTS.md` or `CLAUDE.md` for the branch that work
   lands on, and say in your report that the repository has no extension.

2. **Create the worktree**, on the branch you will ship:

   ```sh
   python3 <skill>/scripts/worktree.py --repo <repo> new feat/<thing> [<base>]
   ```

   It fetches, branches from `<base>` and prints one line, the new path. Pass
   `<base>` (such as `origin/main`) when step 1 named a landing branch and the
   repository's `.helen/config.toml` does not set one. Without either, the
   script uses the branch `origin/HEAD` names, which can be out of date in an
   old clone.

   The default location is `.claude/worktrees/` in the main checkout. The
   variable `$AGENT_SCRATCH`, or `root` in the config, changes it. If the script
   refuses because git does not ignore that directory, pass `--root <dir>` with
   your scratch directory, or `/tmp` if you have none.

3. **Confirm where you are** before any command that changes state:

   ```sh
   git -C <worktree> status -sb
   ```

   The first line names your branch and its base:
   `## feat/<thing>...origin/main`.

4. **Work there.** Use `git -C <worktree>` and absolute paths, because a shell
   tool that resets its directory between calls puts you back in the shared
   checkout. In Claude Code, when the session started in the target repository
   and the worktree is under its `.claude/worktrees/`, call `EnterWorktree`
   with `path=<worktree>` and plain commands then run in it. `EnterWorktree`
   with `name=` makes a different branch from its own base, so do not use it
   for work you will ship.

5. **Clean up** once the branch has landed or been abandoned, and remove only the
   worktree that you made. If you entered it with `EnterWorktree`, call `ExitWorktree`
   with `action: "keep"` first. Then look at its line in this list, which changes
   nothing:

   ```sh
   python3 <skill>/scripts/worktree.py --repo <repo> prune
   ```

   Remove it by its path, and then its branch, if that still exists:

   ```sh
   git -C <repo> worktree remove <worktree>
   git -C <repo> branch -D <branch>
   ```

   - Do not remove another worktree in the list, also when its line says `remove`. A
     session can still be using it. Tell the user about it. Run `prune --yes`, which
     removes every worktree marked `remove`, only when the user asks for that after they
     have seen the list.
   - Pass the same `--root` as in step 2. If you passed `<base>` there, add `--base
     <base>`. Without it, `prune` compares with another branch and calls landed work
     `NOT landed`.
   - Your own worktree can say `keep` and `touched 5m ago` when its work has landed,
     because `prune` leaves a worktree alone for an hour. You know that you are done with
     it, so remove it by its path all the same.
   - Removing a worktree deletes the files in it that git ignores. `git -C <worktree>
     status --short --ignored` marks them with `!!`. Copy a file that you still need,
     such as `.env`, first.
   - `git worktree remove` refuses when there are uncommitted changes. Do not add
     `--force`: tell the user which files they are.
   - `branch -D` also deletes commits that did not land. Before you run it, check that
     the line says `landed` or `fresh`, or that the user gave the work up. A branch whose
     several commits landed as one squashed commit says `NOT landed`, because `prune`
     compares commit by commit. For that one, check that the work is in the base.

## Other cases

**You already edited files in the shared checkout.** Move the edits when every
changed path is yours. If `status` shows one that is not, stop and ask.

```sh
git -C <repo> status --short
git -C <repo> add -N <new files>
git -C <repo> diff --binary HEAD > <scratch>/moved.patch
git -C <worktree> apply <scratch>/moved.patch
```

Check the worktree holds the edits, then clear the shared copies. Reset the new
files first, because `git stash` can fail on a file added with `add -N`:

```sh
git -C <repo> reset -q -- <new files>
git -C <repo> stash push --include-untracked -m "<what>" -- <your paths>
```

A stash can be recovered; edits dropped with `git checkout --` cannot.

**You need a checkout to edit and throw away**, for example to plant a defect
or test one commit alone:

```sh
python3 <skill>/scripts/worktree.py --repo <repo> scratch <ref>
python3 <skill>/scripts/worktree.py reset <path>
python3 <skill>/scripts/worktree.py drop <path>
```

`reset` deletes everything in it that the commit does not hold. `reset` and
`drop` refuse a worktree that `scratch` did not make.

**You are starting a subagent in Claude Code** that will edit files in the
repository the session started in: pass `isolation: "worktree"` to the Agent
tool. This needs `.claude/` to be a real directory, not a symlink.

## If something fails

- **A relative path landed in the wrong place.** `git -C <repo> worktree add
  <path>` resolves `<path>` against `<repo>`, not your shell's directory. Give
  absolute paths, and read `git -C <repo> worktree list` to see where it went.
- **A new file does not exist to Nix.** A flake in a git repository sees only
  files git knows, so run `git add` on it before `nix eval` or `nix flake
  check`.
- **A git hook adds files under the wrong path.** In a linked worktree a hook
  inherits `GIT_DIR` without `GIT_WORK_TREE`, so after a `cd` git takes the
  current directory as the top. In the hook, run `git -C "$repo_root"` with
  paths relative to the root. Unsetting every git variable also clears
  `GIT_INDEX_FILE`, which `git add` needs during a commit.
- **`git worktree list` shows one you do not recognize.** It may belong to a
  running session. Leave it, and tell the user.
- **Git's state does not match your last action.** Read `git reflog` before
  concluding something is broken; another session may have moved it.

_Version: 3_
_Last modified: 2026-12-28_
