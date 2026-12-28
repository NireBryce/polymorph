#!/usr/bin/env python3
"""Create and clean up git worktrees for agent sessions, in any repository.

  worktree.py [--repo DIR] new <branch> [<base>] [--root DIR]
  worktree.py [--repo DIR] prune [--yes] [--base REF] [--root DIR]
                                 [--min-age MIN] [--depth N]
  worktree.py [--repo DIR] scratch <ref> [--root DIR] [--name NAME]
  worktree.py reset <path>
  worktree.py drop <path>

--repo is any directory inside the repository to act on. It defaults to the
current directory. An agent started in another repository passes it.

Settings come from the [use-a-worktree] table of the target repository's
`.helen/config.toml` or `.agents/.helen/config.toml`. All are optional:

  base       the ref new branches start from and land on
  root       the directory for worktrees, relative to the main checkout
  protected  branch names prune never removes, besides those below

BASE is the argument, else `base` from the config, else the branch
`origin/HEAD` names. With none of those the script refuses, because
guessing would start a branch from the wrong place.

ROOT is --root, else $AGENT_SCRATCH, else `root` from the config, else
`<main checkout>/.claude/worktrees`, which Claude Code's EnterWorktree can
switch a session into. The script refuses a ROOT inside the repository that
git does not ignore, because the worktree would show up as untracked files.

`new` runs `git fetch origin`, then `git worktree add ROOT/wt-<name> -b
<branch> <base>`, where <name> is the branch minus its first `feat/`-style
component, with each remaining `/` as `-`. It prints only the absolute
path. It refuses when the branch exists (locally or on origin) or the path
does.

`prune` lists every linked worktree named ROOT/wt-*, one line each. It never
removes the main checkout, a worktree outside ROOT, one with another name,
the one it runs in, a locked one, or one on main, master, BASE's branch,
the branch `origin/HEAD` names or a `protected` branch. A worktree is
removable when it has no uncommitted changes and one of these holds:
  - landed: it has commits ahead of BASE and the patch-id of every
    non-merge one is in BASE's last --depth commits, so a rebased landing
    counts; or it has none ahead and `gh` records a merged PR from the
    branch whose head commit is the branch's tip; or it is detached with
    none ahead;
  - fresh: it has no commits ahead and was never pushed.
A worktree with no commits ahead is also kept until it has been untouched for
--min-age minutes (default 60), because another session's new worktree looks
the same as an abandoned one until its first commit. Files that git ignores
do not count as changes, and go with the worktree, so prune names them.
Without --yes, prune deletes nothing. With --yes it runs `git worktree remove` without --force,
then `git branch -D`: -d tests for a merge into HEAD or the upstream, and
refuses a branch that landed by rebase.

`scratch` makes a detached checkout of <ref> at ROOT/scratch-<name> for edits
nobody keeps, and prints its path. It writes a marker file into the
worktree's git admin directory. `reset` returns a scratch worktree to its
commit and deletes every other file in it, ignored ones included. `drop`
removes it. Both refuse a worktree `scratch` did not make, and `drop`
refuses the one it runs in.

Exit status: 0; 1 on a refusal or a failed removal; 2 on usage.
Python 3.11+, standard library only.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
import tomllib
from pathlib import Path
from urllib.parse import quote

CONFIG_PATHS = (".helen/config.toml", ".agents/.helen/config.toml")
DEFAULTS = {"base": "", "root": ".claude/worktrees", "protected": []}
ALWAYS_PROTECTED = {"main", "master"}
IGNORED_SHOWN = 5
LOCAL_GIT_VARIABLES = {
    "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
    "GIT_PREFIX", "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES"}
# Relative paths in arguments resolve against the caller's directory, which
# main() leaves when --repo is given.
START = Path.cwd()


def git(*args, cwd=None, check=True):
    result = subprocess.run(
        ["git", *([] if cwd is None else ["-C", str(cwd)]), *args],
        capture_output=True, text=True)
    if check and result.returncode != 0:
        sys.exit(f"git {' '.join(args)} failed:\n{result.stderr.strip()}")
    return result.stdout.strip() if check else result


def main_checkout():
    common = git("rev-parse", "--path-format=absolute", "--git-common-dir")
    return Path(common).parent


def read_table(top, name, defaults):
    """The settings of one skill: `defaults`, changed by its table in the repository's
    config. Other skills' scripts have a copy; helen's tests/test_copies.py fails when they
    differ."""
    found = [Path(top) / path for path in CONFIG_PATHS if (Path(top) / path).is_file()]
    if len(found) > 1:
        sys.exit(f"refusing: both {found[0]} and {found[1]} exist; keep one")
    table = {}
    if found:
        try:
            table = tomllib.loads(found[0].read_text()).get(name, {})
        except (OSError, ValueError) as error:
            sys.exit(f"refusing: cannot read {found[0]}: {error}")
    if not isinstance(table, dict) or set(table) - set(defaults):
        sys.exit(f"refusing: [{name}] in {found[0]} takes only " + ", ".join(defaults))
    for key, value in table.items():
        if type(value) is not type(defaults[key]) or (
                isinstance(value, list)
                and not all(isinstance(item, str) for item in value)):
            sys.exit(f"refusing: {key} in {found[0]} has the wrong type")
    return {**defaults, **table}


def read_settings():
    return read_table(git("rev-parse", "--show-toplevel"), "use-a-worktree", DEFAULTS)


def origin_head():
    """`origin/<default branch>` as this clone records it, or None."""
    result = git("symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD",
                 check=False)
    return result.stdout.strip() or None


def base_of(given, settings):
    base = given or settings["base"] or origin_head()
    if not base:
        sys.exit("refusing: no base branch. Name one, set `base` in the "
                 "[use-a-worktree] table of .helen/config.toml, or run "
                 "`git remote set-head origin --auto`")
    if git("rev-parse", "-q", "--verify", f"{base}^{{commit}}",
           check=False).returncode:
        sys.exit(f"refusing: base {base!r} names no commit")
    return base


def protected_branches(base, settings):
    named = {ref.removeprefix("origin/") for ref in (base, origin_head()) if ref}
    return ALWAYS_PROTECTED | named | set(settings["protected"])


def root_of(args, settings):
    checkout = main_checkout()
    given = args.root or os.environ.get("AGENT_SCRATCH")
    if given:
        root = Path(os.path.realpath(START / given))
    else:
        root = Path(os.path.realpath(
            checkout / settings["root"]))
    inside = root.is_relative_to(os.path.realpath(checkout))
    if inside and git("check-ignore", "-q", str(root / "wt-probe"),
                      cwd=checkout, check=False).returncode:
        sys.exit(f"refusing: {root} is inside the repository and git does not "
                 f"ignore it. Pass --root with a directory outside the "
                 f"repository, or add the directory to .gitignore")
    return root


def running_in():
    """The top of the worktree the caller's shell is in, or None."""
    result = git("rev-parse", "--show-toplevel", cwd=START, check=False)
    return (os.path.realpath(result.stdout.strip())
            if result.returncode == 0 else None)


def dir_name(branch):
    rest = branch.split("/", 1)[1] if "/" in branch else branch
    return "wt-" + rest.replace("/", "-")


def fetch():
    result = subprocess.run(["git", "fetch", "-q", "--prune", "origin"],
                            capture_output=True, text=True)
    if result.returncode != 0:
        print(f"warning: git fetch origin failed: {result.stderr.strip()}",
              file=sys.stderr)


def cmd_new(args):
    settings = read_settings()
    root = root_of(args, settings)
    path = root / dir_name(args.branch)
    if not re.fullmatch(r"[A-Za-z0-9._/-]+", args.branch) or git(
            "check-ref-format", "--branch", args.branch,
            check=False).returncode:
        sys.exit(f"refusing: {args.branch!r} is not a usable branch name")
    fetch()
    base = base_of(args.base, settings)
    for ref in (f"refs/heads/{args.branch}",
                f"refs/remotes/origin/{args.branch}"):
        if git("rev-parse", "-q", "--verify", ref, check=False).returncode == 0:
            sys.exit(f"refusing: {ref} already exists")
    if path.exists() or path.is_symlink():
        sys.exit(f"refusing: {path} already exists")
    root.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(["git", "worktree", "add", "-q", str(path), "-b",
                             args.branch, base],
                            capture_output=True, text=True)
    if result.returncode != 0:
        sys.exit(f"git worktree add failed:\n{result.stderr.strip()}")
    print(path)
    return 0


# ---- landed? -----------------------------------------------------------

def patch_id(commit):
    """The diff's identity, stable across rebase. None for a merge commit,
    which `git patch-id` gives nothing for. The diff stays bytes, because a file
    can have any encoding."""
    show = subprocess.run(["git", "show", commit], capture_output=True)
    pid = subprocess.run(["git", "patch-id", "--stable"], input=show.stdout,
                         capture_output=True)
    fields = pid.stdout.decode().split()
    return fields[0] if fields else None


def trunk_patch_ids(base, depth):
    ids = set()
    for commit in git("log", "--no-show-signature", "--format=%H", f"-{depth}",
                      base).splitlines():
        patch = patch_id(commit)
        if patch:
            ids.add(patch)
    return ids


def pr_merged(branch, tip):
    """True when gh records a MERGED PR from `branch` whose head commit is
    exactly `tip`. The name alone is not enough: a new branch can reuse the
    name of one merged long ago, and its tip, cut from the base,
    then has that old head as an ancestor. Returns None when gh is missing,
    fails or prints something else, so the worktree is kept. `gh api`, because
    a Claude Code cloud session refuses `gh pr`."""
    path = ("repos/{owner}/{repo}/pulls?state=closed&per_page=100"
            f"&head={{owner}}:{quote(branch, safe='')}")
    try:
        result = subprocess.run(["gh", "api", path], capture_output=True,
                                text=True)
        if result.returncode != 0:
            return None
        return any(pr["merged_at"] and pr["head"]["sha"] == tip
                   for pr in json.loads(result.stdout))
    except (OSError, ValueError, KeyError, TypeError):
        return None


class Landed:
    """The patch-ids of the base's commits, computed on first use."""

    def __init__(self, base, depth):
        self.base, self.depth, self.ids = base, depth, None

    def check(self, commits):
        if self.ids is None:
            self.ids = trunk_patch_ids(self.base, self.depth)
        pids = [patch_id(commit) for commit in commits]
        readable = [patch for patch in pids if patch]
        # Merge commits have no patch-id. A branch with only merge commits
        # can't be verified, so it does not count as landed.
        return bool(readable) and all(patch in self.ids for patch in readable)


# ---- prune -------------------------------------------------------------

def linked_worktrees():
    """[{path, branch|None, locked, prunable}] for linked worktrees."""
    rows, cur = [], None
    for line in git("worktree", "list", "--porcelain").splitlines() + [""]:
        if line.startswith("worktree "):
            cur = dict(path=line[9:], branch=None, locked=False,
                       prunable=False)
        elif cur is None:
            continue
        elif line.startswith("branch refs/heads/"):
            cur["branch"] = line[len("branch refs/heads/"):]
        elif line.startswith("locked"):
            cur["locked"] = True
        elif line.startswith("prunable"):
            cur["prunable"] = True
        elif line == "":
            rows.append(cur)
            cur = None
    return rows[1:]  # the first entry is always the main checkout


def age_minutes(path):
    """Minutes since the worktree's HEAD/index last changed."""
    gitdir = Path(git("rev-parse", "--absolute-git-dir", cwd=path))
    times = [os.path.getmtime(git_file)
             for git_file in (gitdir / "HEAD", gitdir / "index")
             if git_file.exists()]
    return (time.time() - max(times)) / 60 if times else 0


def verdict(worktree, landed, min_age, protected):
    """-> (removable, description)."""
    path, branch = worktree["path"], worktree["branch"]
    if branch in protected:
        # prune deletes the branch with -D after removing the worktree, and
        # a PR can have a long-lived branch as its head, so pr_merged can
        # return True for one.
        return False, f"protected branch {branch}; never pruned"
    dirty = bool(git("status", "--porcelain", cwd=path))
    ahead = git("rev-list", f"{landed.base}..HEAD", cwd=path).split()
    pushed = branch is not None and git(
        "rev-parse", "-q", "--verify", f"refs/remotes/origin/{branch}",
        check=False).returncode == 0
    if ahead:
        why = "landed" if landed.check(ahead) else "NOT landed"
    else:
        # Nothing ahead: the age guard applies to every verdict that could
        # remove it, the PR record included.
        age = age_minutes(path)
        young = (f", but touched {age:.0f}m ago (< --min-age {min_age:g})"
                 if age < min_age else "")
        merged = branch is not None and pr_merged(
            branch, git("rev-parse", "HEAD", cwd=path))
        if branch is None:
            why = "landed" + young  # detached at or behind the base
        elif merged:
            why = "landed (PR merged)" + young
        elif not pushed:
            why = "fresh" + young
        else:
            why = "pushed, nothing ahead"
            if merged is None:
                why += ", and gh could not say whether its PR merged"
    desc = (f"{'dirty' if dirty else 'clean'}  {branch or '(detached)'}  "
            f"{len(ahead)} ahead, {why}; "
            + ("on origin" if pushed else "not on origin"))
    ok = not dirty and why in ("landed", "landed (PR merged)", "fresh")
    return ok, desc


def ignored_files(path):
    """What git ignores in a worktree, in a few words. `git worktree remove` deletes it
    without a question, and a file such as `.env` is in no commit."""
    names = [line[3:] for line in git("status", "--porcelain", "--ignored",
                                      cwd=path).split("\n")
             if line.startswith("!! ")]
    more = len(names) - IGNORED_SHOWN
    return ", ".join(names[:IGNORED_SHOWN]) + (f", and {more} more" if more > 0 else "")


def cmd_prune(args):
    settings = read_settings()
    root = root_of(args, settings)
    here = running_in()
    fetch()
    base = base_of(args.base, settings)
    protected = protected_branches(base, settings)
    landed = Landed(base, args.depth)
    todo, candidates = [], 0
    for worktree in linked_worktrees():
        real = os.path.realpath(worktree["path"])
        if (os.path.dirname(real) != str(root)
                or not os.path.basename(real).startswith("wt-")):
            continue
        candidates += 1
        if worktree["prunable"]:
            print(f"keep    {worktree['path']}  missing on disk"
                  " (git worktree prune clears it)")
            continue
        if worktree["locked"] or real == here:
            print(f"keep    {worktree['path']}  "
                  + ("locked" if worktree["locked"]
                     else "the worktree this runs in"))
            continue
        ok, desc = verdict(worktree, landed, args.min_age, protected)
        ignored = ignored_files(worktree["path"]) if ok else ""
        if ignored:
            desc += f"; its ignored files go too: {ignored}"
        print(f"{'remove' if ok else 'keep  '}  {worktree['path']}  {desc}",
              flush=True)
        if ok:
            todo.append(worktree)
    if not candidates:
        print(f"no linked worktrees under {root}")
        return 0
    if not todo:
        print("\nnothing to remove")
        return 0
    if not args.yes:
        print(f"\n{len(todo)} removable; nothing done. Re-run with --yes.")
        return 0
    failed = 0
    for worktree in todo:
        result = git("worktree", "remove", worktree["path"], check=False)
        if result.returncode:
            failed += 1
            print(f"FAILED  git worktree remove {worktree['path']}:"
                  f" {result.stderr.strip()}")
            continue
        print(f"removed {worktree['path']}")
        if worktree["branch"]:
            result = git("branch", "-D", worktree["branch"], check=False)
            print(f"deleted branch {worktree['branch']}"
                  if result.returncode == 0 else
                  f"FAILED  git branch -D {worktree['branch']}:"
                  f" {result.stderr.strip()}")
            failed += bool(result.returncode)
    return 1 if failed else 0


# ---- scratch, reset, drop ---------------------------------------------

MARKER = "agent-scratch.json"


def scratch_name(name):
    """`scratch-<name>`, with every character but letters, digits, `.`, `_`
    and `-` replaced, so the result is one directory directly under the
    root. A name that already starts with `scratch-` is not prefixed twice."""
    name = name.removeprefix("scratch-")
    return "scratch-" + re.sub(r"[^A-Za-z0-9._-]", "-", name)


def cmd_scratch(args):
    root = root_of(args, read_settings())
    path = root / scratch_name(args.name or args.ref)
    found = git("rev-parse", "-q", "--verify", f"{args.ref}^{{commit}}",
                check=False)
    if found.returncode != 0:
        sys.exit(f"refusing: {args.ref!r} names no commit")
    commit = found.stdout.strip()
    if path.exists() or path.is_symlink():
        sys.exit(f"refusing: {path} already exists")
    root.mkdir(parents=True, exist_ok=True)
    result = git("worktree", "add", "-q", "--detach", str(path), commit,
                 check=False)
    if result.returncode != 0:
        sys.exit(f"git worktree add failed:\n{result.stderr.strip()}")
    admin = Path(git("rev-parse", "--absolute-git-dir", cwd=path))
    real = os.path.realpath(path)
    (admin / MARKER).write_text(json.dumps(
        {"commit": commit, "ref": args.ref, "path": real}) + "\n")
    print(real)
    return 0


def scratch_marker(path_arg):
    """(real path, marker, the repository's common git dir) of a scratch
    worktree, or exit refusing when <path_arg> is not one."""
    real = os.path.realpath(START / path_arg)
    if not os.path.isdir(real):
        sys.exit(f"refusing: {path_arg} is not a directory")
    top = git("rev-parse", "--show-toplevel", cwd=real, check=False)
    if top.returncode != 0 or os.path.realpath(top.stdout.strip()) != real:
        sys.exit(f"refusing: {path_arg} is not the top of a git worktree")
    admin = Path(git("rev-parse", "--absolute-git-dir", cwd=real))
    common = Path(git("rev-parse", "--path-format=absolute",
                      "--git-common-dir", cwd=real))
    if admin == common:
        sys.exit(f"refusing: {path_arg} is a main checkout, not a scratch "
                 f"worktree")
    try:
        marker = json.loads((admin / MARKER).read_text())
    except (OSError, ValueError):
        sys.exit(f"refusing: {path_arg} has no {MARKER}; `scratch` did not "
                 f"make it")
    if not isinstance(marker, dict) or marker.get("path") != real:
        sys.exit(f"refusing: the {MARKER} of {path_arg} names another path")
    return real, marker, common


def cmd_reset(args):
    real, marker, _common = scratch_marker(args.path)
    git("reset", "-q", "--hard", marker["commit"], cwd=real)
    # With one -f, git keeps a repository inside this one.
    git("clean", "-ffdxq", cwd=real)
    print(f"reset {real} to {marker['commit'][:12]}")
    return 0


def cmd_drop(args):
    real, _marker, common = scratch_marker(args.path)
    if running_in() == real:
        sys.exit(f"refusing: {args.path} is the worktree this runs in")
    result = subprocess.run(["git", f"--git-dir={common}", "worktree",
                             "remove", "--force", real],
                            capture_output=True, text=True, check=False)
    if result.returncode != 0:
        sys.exit(f"git worktree remove failed:\n{result.stderr.strip()}")
    print(f"removed {real}")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="worktree.py",
                                     description=__doc__.split("\n")[0])
    parser.add_argument("--repo", default=".",
                        help="a directory in the repository to act on "
                             "(default: the current directory)")
    commands = parser.add_subparsers(dest="command", required=True)
    root_help = "directory for worktrees (the script's docstring has the default)"

    new = commands.add_parser("new", help="create ROOT/wt-<name> on a new branch")
    new.add_argument("branch", help="new branch name, such as feat/x")
    new.add_argument("base", nargs="?", help="ref the branch starts from")
    new.add_argument("--root", help=root_help)
    new.set_defaults(run=cmd_new)

    prune = commands.add_parser(
        "prune", help="list removable wt-* worktrees; remove them with --yes")
    prune.add_argument("--yes", action="store_true", help="remove them")
    prune.add_argument("--base", help="ref that landed work is on")
    prune.add_argument("--root", help=root_help)
    prune.add_argument("--min-age", type=float, default=60, metavar="MIN",
                       help="keep a worktree with no commits ahead until it has "
                            "been untouched this many minutes (default 60)")
    prune.add_argument("--depth", type=int, default=400,
                       help="how many base commits to search for matching "
                            "patch ids (default 400)")
    prune.set_defaults(run=cmd_prune)

    scratch = commands.add_parser(
        "scratch", help="create a throwaway detached checkout")
    scratch.add_argument("ref")
    scratch.add_argument("--root", help=root_help)
    scratch.add_argument("--name", help="directory name (default: the ref)")
    scratch.set_defaults(run=cmd_scratch)

    reset = commands.add_parser(
        "reset", help="return a scratch worktree to its commit")
    reset.add_argument("path")
    reset.set_defaults(run=cmd_reset)
    drop = commands.add_parser("drop", help="remove a scratch worktree")
    drop.add_argument("path")
    drop.set_defaults(run=cmd_drop)

    args = parser.parse_args(argv)
    # A git hook exports GIT_DIR and related variables. Inherited here, they
    # would point every git call at the hook's repository, not --repo's.
    for name in list(os.environ):
        if name in LOCAL_GIT_VARIABLES:
            del os.environ[name]
    if args.command not in ("reset", "drop"):
        if git("rev-parse", "--show-toplevel", cwd=args.repo,
               check=False).returncode:
            sys.exit(f"refusing: {args.repo} is not in a git working tree")
        os.chdir(args.repo)
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
