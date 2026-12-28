#!/usr/bin/env python3
"""List helen's skills, copy chosen ones into a repository, and check the
copies. Do the same for GitHub Actions workflows, the templates of pull
requests and issues, the hooks and rules of Claude Code, and check scripts.

  helen.py list
  helen.py add <skill> [--repo DIR] [--update] [--from DIR]
  helen.py sync  [--repo DIR] [--update] [--from DIR] [--force] [--all]
  helen.py check [--repo DIR]...
  helen.py actions list
  helen.py actions compare [--repo DIR] [--update] [--from DIR]
  helen.py actions sync    [--repo DIR] [--update] [--from DIR] [--force]
                           [--seen KEY]
  helen.py actions check   [--repo DIR]
  helen.py templates list | compare | sync | check     with the same options
  helen.py hooks     list | compare | sync | check
  helen.py rules     list | compare | sync | check
  helen.py checks    list | compare | sync | check

`compare` and `check` take --repo more than once, for several repositories.

`list` prints each skill of the helen checkout this file is in: its name,
the path of its SKILL.md, and its description.

`add`, `sync` and `check` act on a repository's config folder, `.helen/` or
`.agents/.helen/` at its top (having both is an error):

  config.toml             written by hand; see below
  lock.json               written by sync: the helen commit, file hashes
  helen.py                written by sync: a copy of this file, so the
                          repository can run `check` with no helen checkout
  skills/remote/<name>/   written by sync: exact copies of helen's skills
  skills/extensions/<name>.md   this repository's additions to a shared skill
  skills/local/<name>/    skills only this repository has

config.toml:

  skills = ["use-a-worktree"]                      # required
  source = "https://github.com/NireBryce/helen"   # optional, this default
  ref = "main"                                     # optional, this default

`sync` copies the listed skills from the commit in lock.json. With no lock
file, or with --update, it takes the commit `ref` names and records it. It
then links every remote and local skill into `.agents/skills/`, and creates
the `.claude/skills` link to that directory when the path is free. When it is
not, sync changes nothing there, and names the skills that Claude Code does not
see. --from copies from a local helen checkout instead, uncommitted edits
included; `check` fails on a copy of uncommitted edits, so that nobody commits
one by mistake. sync refuses to overwrite a remote copy that was edited, unless --force.

A shared skill ends with its version and its date, and VERSION below is that of helen as a
whole. sync records VERSION in the lock file. It refuses to replace a skill, or helen
itself, with an older version, unless --force, and prints each version that changed.

With --all, `sync` also runs `actions sync`, `templates sync` and so on, for each of
those tables that config.toml has, with the same --update and --force. It passes --from on
only to a table whose `source` is "helen". It uses the copy of this file that it has just
written, which can know more tables than the one that was started. A table that refuses
does not stop the others: sync names it at the end, and the exit status is 1.

`add` puts one more skill in the `skills` list of config.toml, removes the
repository's own skill of that name, and syncs. That skill is
`.agents/skills/<name>`, or `skills/local/<name>` in the config folder. It
refuses when that skill can be newer than helen's: when its date, or the day of the last
commit that changed it, is not before the date of helen's skill. --force replaces it. It
removes only what git can give back: it refuses when a file there is changed,
untracked or ignored. When it refuses, it has changed nothing. Without --update
it takes the skill from the commit in lock.json, so that no other skill
changes. Scripts and tests that the old skill kept elsewhere stay.

`check` changes nothing and uses no network. It fails when a file differs
from the lock, a listed skill is missing, a link is missing or wrong, an
extension names a skill that is not listed, or `.claude/skills` exists and a
skill cannot be reached through it. With an [actions], [templates],
[hooks], [rules] or [checks] table in config.toml it checks those too.

`actions` keeps workflows in `.github/workflows/`, by a table in config.toml:

  [actions]
  source = "helen"         # optional: where they come from; see below
  ref = "main"             # optional: the branch or tag of another repository
  trusted = []             # optional: repositories of other owners to accept
  pins = true              # optional: also set the versions of the actions that
                           # the repository's own workflows use
  workflows = ["update-flake-lock"]

  [actions.update-flake-lock]   # the settings of one; `actions list` has them
  base = "main"

`source` is one of these:
  "helen"        the workflows and versions in helen's `actions/`
  "owner/name"   another repository on GitHub. Its workflows are copied as they
                 are, and its versions are the ones that they use. Another owner
                 than this repository's has to be in `trusted`, because a workflow
                 can read the secrets of the repository
  "path.toml"    a file in this repository: `[workflows]` has a path for each
                 name, from the directory of the file, and `[pins."owner/name"]`
                 has a `commit` and a `version`

`actions sync` writes them, sets the versions, and records the commit of the
source and a hash of each file in actions-lock.json. Without --update it stays on
that commit. It refuses to write over an edited file, unless --force. A workflow
that is not listed any more is removed. It never changes a setting or a secret on
GitHub: it prints what is left to do there.

`actions compare` changes nothing. It is for a repository that has workflows
already. For a workflow that sync would replace, it prints what only the old one
does and what only the new one does: when it starts, its permissions, secrets,
jobs, the inputs of each action, messages, and commands. It names the places in
the repository that describe the old one, and each action whose version would
change. It reads the text of a workflow and does not run it, so read the old one
too. Then it prints a key. sync changes a file that it did not write only with
that key, --seen KEY, and only when git holds the workflow that it replaces. For a
file that sync wrote before, compare prints the whole change, and no key is needed.

`templates` works in the same way, with these differences:

  [templates]
  files = ["pull-request", "bug-report", "issue-config"]

  [templates.bug-report]        # `templates list` has the settings
  description = "It is broken."

It has no `pins`, and a written file has a [files] table. A file says where it goes
with a line `#: path: `. From another repository, the names are those of the files in
`.github/ISSUE_TEMPLATE/`, with `issue-config` for config.yml, and `pull-request`.
`compare` prints the sections, notes and fields that differ, and the whole change.
The forms that are not listed stay as they are.

`hooks` writes the scripts into `.agents/hooks/`, and adds what runs them to
`.claude/settings.json`, or to the file that it links to:

  [hooks]
  scripts = ["git-guard"]

  [hooks.git-guard]             # `hooks list` has the settings
  trunks = "main"

A script says when it runs with a line `#: on: <event> [<tools>] [<seconds>]`. sync adds
an entry only where none runs the script yet, and changes nothing else in the
settings. It takes the entry out again with the script. `check` fails when a hook does
not run any more, or when these settings turn all hooks off, because a guard that is off
looks the same as one that has nothing to say. It does not read a person's own settings.
From another repository, a name is that of the file, and the entries are those of its
settings.

`rules` writes files with `paths:` into `.claude/rules/helen/`, beside the rules of the
repository and never over them:

  [rules]
  topics = ["nix", "scripts"]

`checks` writes scripts into `.agents/checks/`, for the repository's CI, git hooks or
recipes to run. sync runs none of them, and does not change what does:

  [checks]
  names = ["no-faces"]

  [checks.short-names]          # `checks list` has the settings
  exclude = ["vendor/"]

It names each file elsewhere in the repository that has the name of one, because that is
often an older copy.

`actions check` changes nothing and uses no network. It fails when a file differs
from the lock, or [actions] changed since the last sync. With `pins` it reads every
workflow of the repository too, and fails when an action is not pinned to a commit, or
is not at the version in the lock.

Exit status: 0; 1 on a refusal or a failed check; 2 on usage.
Python 3.11+, standard library only.
"""
import argparse
import datetime
import difflib
import hashlib
import importlib.util
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

# The version of everything that helen shares, and its day. `scripts/stamp.py update`
# changes both, and CI fails when a shared file changed and they did not.
VERSION = "0.1.0"
VERSION_DATE = "2026-12-27"

CONFIG_DIRS = (".helen", ".agents/.helen")
DEFAULT_SOURCE = "https://github.com/NireBryce/helen"
SKILL_NAME = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
CACHE = "__pycache__"
# Set for each table by `sync --all`, which has printed the note about the commit already.
NOTED = "HELEN_NOTED"


def git(*args, cwd=None):
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True,
                            text=True)
    if result.returncode != 0:
        sys.exit(f"git {' '.join(args)} failed:\n{result.stderr.strip()}")
    return result.stdout.strip()


# ---- a helen checkout -------------------------------------------------

def frontmatter(skill_file):
    """The `key: value` lines of a SKILL.md's frontmatter."""
    lines = skill_file.read_text().splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        return {}
    fields = {}
    for line in lines[1:lines.index("---", 1)]:
        key, colon, value = line.partition(": ")
        if colon:
            fields[key] = value.strip()
    return fields


STAMP = re.compile(r"^_Version: (\d+)_\n_Last modified: (\d{4}-\d\d-\d\d)_\s*\Z", re.M)
DAY = re.compile(r"^_Last modified: (\d{4}-\d\d-\d\d)_\s*\Z", re.M)


def stamp_of(directory):
    """(version, day) from the end of a SKILL.md. The version is 0 when it has none, and
    the day is ""."""
    skill_file = directory / "SKILL.md"
    if not skill_file.is_file():
        return 0, ""
    text = skill_file.read_text(errors="replace")
    stamp, day = STAMP.search(text), DAY.search(text)
    return (int(stamp[1]) if stamp else 0), (day[1] if day else "")


def last_day(directory):
    """The day on which a skill changed last: the later one of the date in it and the day
    of the last commit that changed its folder. "" when neither is there."""
    committed = subprocess.run(
        ["git", "log", "-1", "--date=format-local:%Y-%m-%d", "--format=%cd", "--",
         directory.name], cwd=directory.parent, capture_output=True, text=True)
    return max(stamp_of(directory)[1], committed.stdout.strip())


def version_in(tool):
    """The VERSION in a copy of this file, without running it. "" when it has none."""
    found = tool.is_file() and re.search(r'^VERSION = "([\d.]+)"$', tool.read_text(), re.M)
    return found[1] if found else ""


def numbers(version):
    """A version that can be compared: 0.10.0 comes after 0.9.0."""
    return [int(part) for part in version.split(".") if part]


def shared_skills(checkout):
    """{skill name: directory} over every plugin of a helen checkout."""
    found = {}
    for skill_file in sorted(checkout.glob("plugins/*/skills/*/SKILL.md")):
        name = skill_file.parent.name
        if name in found:
            sys.exit(f"two plugins hold a skill named {name}")
        found[name] = skill_file.parent
    return found


def own_checkout():
    """The helen checkout that this file is in. The copy in another repository is in
    none, and has nothing to list."""
    checkout = Path(__file__).resolve().parent.parent
    if not shared_skills(checkout):
        sys.exit("this file is not in a helen checkout, so it has nothing to list; "
                 "run `list` from one")
    return checkout


def cmd_list(_args):
    for name, directory in shared_skills(own_checkout()).items():
        skill_file = directory / "SKILL.md"
        print(f"{name}\n  {skill_file}\n  "
              f"{frontmatter(skill_file).get('description', '')}")
    return 0


# ---- a repository's config folder --------------------------------------

class Target:
    """One repository: its config folder, settings and lock."""

    def __init__(self, repo):
        self.top = Path(git("rev-parse", "--show-toplevel", cwd=repo))
        found = [self.top / name for name in CONFIG_DIRS
                 if (self.top / name / "config.toml").is_file()]
        if len(found) != 1:
            sys.exit(f"{self.top} needs exactly one of "
                     + " and ".join(f"{name}/config.toml"
                                    for name in CONFIG_DIRS)
                     + f"; it has {len(found)}")
        self.folder = found[0]
        self.remote = self.folder / "skills" / "remote"
        self.local = self.folder / "skills" / "local"
        self.lock_file = self.folder / "lock.json"
        self.read_config()
        self.lock = read_lock(self.lock_file)

    def read_config(self):
        path = self.folder / "config.toml"
        try:
            config = tomllib.loads(path.read_text())
        except ValueError as error:
            sys.exit(f"cannot read {path}: {error}")
        self.skills = config.get("skills")
        self.source = config.get("source", DEFAULT_SOURCE)
        self.ref = config.get("ref", "main")
        if not isinstance(self.skills, list) or not all(
                isinstance(name, str) and SKILL_NAME.fullmatch(name)
                for name in self.skills):
            sys.exit(f"{path}: `skills` must be a list of skill names")
        for key in ("source", "ref"):
            value = getattr(self, key)
            if not isinstance(value, str) or value.startswith("-"):
                sys.exit(f"{path}: `{key}` is not usable: {value!r}")

    def local_skills(self):
        return sorted(path.parent.name
                      for path in self.local.glob("*/SKILL.md"))

    def written_files(self):
        """The files sync owns, as {path relative to the folder: hash}."""
        paths = [path for path in self.remote.rglob("*")
                 if (path.is_file() or path.is_symlink())
                 and CACHE not in path.parts]
        tool = self.folder / "helen.py"
        if tool.is_file():
            paths.append(tool)
        return {str(path.relative_to(self.folder)): digest(path)
                for path in sorted(paths)}

    def edited(self):
        """How the files sync owns differ from the lock, one line each."""
        locked, present = self.lock.get("files", {}), self.written_files()
        rows = []
        for name in sorted(set(locked) | set(present)):
            if name not in present:
                rows.append(f"missing: {name}")
            elif name not in locked:
                rows.append(f"not from helen: {name}")
            elif locked[name] != present[name]:
                rows.append(f"edited: {name}")
        return rows

    def links(self):
        """{link path: skill directory it must point at}."""
        directory = self.top / ".agents" / "skills"
        wanted = {name: self.remote / name for name in self.skills}
        wanted.update((name, self.local / name)
                      for name in self.local_skills())
        return {directory / name: path for name, path in wanted.items()}

    def unseen(self):
        """What to tell the user when `.claude/skills` is there and does not lead
        to every skill; "" otherwise. Claude Code reads only that directory."""
        claude = self.top / ".claude" / "skills"
        if not claude.is_symlink() and not claude.exists():
            return ""
        names = [link.name for link, skill in self.links().items()
                 if os.path.realpath(claude / link.name)
                 != os.path.realpath(skill)]
        if not names:
            return ""
        return ("Claude Code does not see " + ", ".join(names)
                + ": .claude/skills is not a link to .agents/skills. Move the "
                "skills that only this repository has to "
                + str(self.local.relative_to(self.top))
                + ", delete .claude/skills, and run sync; or link each skill there")

    def name_clashes(self):
        return sorted(set(self.skills) & set(self.local_skills()))


def read_lock(path):
    """What sync recorded in a lock file, or {} when there is none."""
    if not path.is_file():
        return {}
    try:
        lock = json.loads(path.read_text())
    except ValueError as error:
        sys.exit(f"cannot read {path}: {error}")
    if not isinstance(lock, dict) or not all(
            isinstance(lock.get(key, {}), dict) for key in ("files", "pins", "runs")):
        sys.exit(f"cannot read {path}: it is not a lock file. Restore it with git")
    return lock


def digest(path):
    if path.is_symlink():
        return "symlink:" + os.readlink(path)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def points_at(link, directory):
    return link.is_symlink() and (Path(os.path.realpath(link))
                                  == Path(os.path.realpath(directory)))


# ---- sync --------------------------------------------------------------

def fetch(target, update, scratch):
    """Check out the wanted helen commit under scratch -> (path, commit)."""
    return clone(target.source, target.ref,
                 None if update else target.lock.get("commit"), scratch)


def clone(source, wanted, commit, scratch):
    """Check out a commit of a repository under scratch, or the one that
    `wanted` names when there is none -> (path, commit)."""
    checkout = Path(scratch) / "source"
    git("clone", "-q", "--no-checkout", "--", source, str(checkout))
    if not commit:
        for ref in (f"origin/{wanted}", wanted):
            result = subprocess.run(
                ["git", "rev-parse", "-q", "--verify", f"{ref}^{{commit}}"],
                cwd=checkout, capture_output=True, text=True)
            if result.returncode == 0:
                commit = result.stdout.strip()
                break
        else:
            sys.exit(f"{source} has no ref {wanted!r}")
    git("checkout", "-q", "--detach", commit, cwd=checkout)
    return checkout, commit


def local_source(path):
    """A local helen checkout -> (path, commit, or None when it is dirty)."""
    checkout = Path(git("rev-parse", "--show-toplevel", cwd=path))
    if git("status", "--porcelain", cwd=checkout):
        return checkout, None
    commit = git("rev-parse", "HEAD", cwd=checkout)
    if NOTED not in os.environ and git("remote", cwd=checkout) and not git(
            "for-each-ref", "--contains", commit, "refs/remotes", cwd=checkout):
        print(f"note: {commit[:12]} is in no remote branch that {checkout} knows. Push it "
              "before you commit the copies, or the next sync fails for everybody else")
    return checkout, commit


def check_links_free(target, replaced):
    """Refuse before writing anything when a link's path is taken, unless it is
    one of the paths that are about to be removed."""
    directory = target.top / ".agents" / "skills"
    if not Path(os.path.realpath(directory)).is_relative_to(
            os.path.realpath(target.top)):
        sys.exit(f"{directory} points outside the repository")
    ours = Path(os.path.realpath(target.folder / "skills"))
    taken = [str(link) for link in target.links()
             if (link.is_symlink() or link.exists())
             and Path(os.path.realpath(link.parent)) / link.name not in replaced
             and not Path(os.path.realpath(link)).is_relative_to(ours)]
    if taken:
        sys.exit("already there and not made by sync:\n  " + "\n  ".join(taken)
                 + "\nMove a skill only this repository has to "
                 + f"{target.local}, or delete a copy the shared skill "
                 "replaces, after moving what is specific to this repository "
                 f"to {target.folder}/skills/extensions/")


def write_links(target):
    directory = target.top / ".agents" / "skills"
    directory.mkdir(parents=True, exist_ok=True)
    real_directory = Path(os.path.realpath(directory))
    ours = Path(os.path.realpath(target.folder / "skills"))
    wanted = target.links()
    for entry in directory.iterdir():
        if (entry.is_symlink() and entry not in wanted
                and Path(os.path.realpath(entry)).is_relative_to(ours)):
            entry.unlink()
            print(f"unlinked {entry.relative_to(target.top)}")
    for link, skill in wanted.items():
        if points_at(link, skill):
            continue
        if link.is_symlink():
            link.unlink()
        link.symlink_to(os.path.relpath(os.path.realpath(skill),
                                        real_directory))
        print(f"linked {link.relative_to(target.top)}")
    claude = target.top / ".claude" / "skills"
    if not claude.exists() and not claude.is_symlink():
        claude.parent.mkdir(exist_ok=True)
        claude.symlink_to("../.agents/skills")
        print("linked .claude/skills")


def cmd_sync(args):
    target = Target(args.repo)
    status = sync(target, args)
    return sync_kinds(target, args) if args.all and not status else status


def sync_kinds(target, args):
    """Run the sync of each kind that config.toml has a table for, with the helen.py that
    was just written."""
    tool, options = target.folder / "helen.py", ["--repo", str(target.top)]
    options += [word for word, given in (("--update", args.update), ("--force", args.force))
                if given]
    kinds = getattr(load_tool(tool), "KINDS", None)
    if kinds is None:
        sys.exit("this commit of helen has no other kinds of files; --update takes a "
                 "newer one")
    tables = read_toml(target.folder / "config.toml", "config.toml")
    refused = []
    for name in kinds:
        if name not in tables:
            continue
        print(f"== {name}", flush=True)
        command = [sys.executable, "-B", str(tool), name, "sync", *options]
        # The checkout is one of helen, and a table can have another source.
        if args.source_dir and isinstance(tables[name], dict) \
                and tables[name].get("source", "helen") == "helen":
            command += ["--from", args.source_dir]
        done = subprocess.run(command, stderr=subprocess.STDOUT,
                              env={**os.environ, NOTED: "1"})
        if done.returncode:
            refused.append(name)
    if refused:
        print("not synced: " + ", ".join(refused) + ". The reason is above")
    return 1 if refused else 0


def load_tool(path):
    """Another copy of this file, as a module, without leaving a compiled one."""
    specification = importlib.util.spec_from_file_location("other_helen", path)
    module = importlib.util.module_from_spec(specification)
    before, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        specification.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = before
    return module


def wanted_skills(target, checkout, locked_commit):
    """{skill name: directory in helen} for each skill in the list, or a refusal.
    `locked_commit` is the commit in lock.json, when it is the one that is used."""
    available = shared_skills(checkout)
    missing = [name for name in target.skills if name not in available]
    if missing:
        hint = (f" at {locked_commit[:12]}, the commit in lock.json. --update takes the "
                "newest commit, for every skill" if locked_commit else "")
        sys.exit("helen has no skill named " + ", ".join(missing) + hint)
    for name in target.skills:
        for path in available[name].rglob("*"):
            if path.is_symlink():
                sys.exit(f"helen's {name} holds a symlink: {path.name}")
    return {name: available[name] for name in target.skills}


def older_than_here(target, sources, checkout):
    """What sync would replace with an older version, one line each."""
    here, there = version_in(target.folder / "helen.py"), \
        version_in(checkout / "scripts" / "helen.py")
    rows = older_helen(here, there)
    for name, directory in sources.items():
        (version, day), (other, _) = map(stamp_of, (target.remote / name, directory))
        if other < version:
            rows.append(f"{name}: version {version} ({day}) is here, and helen has "
                        + (f"version {other}" if other else "no version"))
    return rows


def older_helen(here, there):
    """The line for an older version of helen as a whole, in a list, or an empty list."""
    if numbers(there) >= numbers(here):
        return []
    return [f"helen: version {here} is here, and the source has {there or 'no version'}"]


def newer_own_skills(target, sources, replaced):
    """The repository's own skills that `add` would remove and that are not older than
    helen's, one line each."""
    rows, top = [], Path(os.path.realpath(target.top))
    for path in replaced:
        # A link is removed, and what it leads to stays.
        if path.is_symlink():
            continue
        source = sources[path.name]
        day, shared = last_day(path), stamp_of(source)[1] or last_day(source)
        # Two changes on one day can have either order.
        if day and day >= shared:
            rows.append(f"{path.relative_to(top)} is from {day}, and helen's "
                        f"{path.name} is from {shared or 'an unknown day'}")
    return rows


def replace_copies(target, sources, checkout):
    """Write the skills and helen.py in place of the copies that are there."""
    if target.remote.exists():
        shutil.rmtree(target.remote)
    for name, directory in sources.items():
        shutil.copytree(directory, target.remote / name,
                        ignore=shutil.ignore_patterns(CACHE))
    shutil.copyfile(checkout / "scripts" / "helen.py", target.folder / "helen.py")


def compared(lock, at_locked_commit):
    """`updated` for a lock file: the day on which its files were last compared with the
    newest version. A sync at the commit of the lock file does not look for a newer one,
    so it keeps the day. The skill `repo-status` reads it."""
    if not at_locked_commit:
        return {"updated": datetime.datetime.now(datetime.timezone.utc).date().isoformat()}
    return {"updated": lock["updated"]} if "updated" in lock else {}


def sync(target, args, replaced=(), prepare=lambda: None):
    """Copy the skills in. `prepare` runs when nothing can be refused any more,
    and removes the paths in `replaced`."""
    local = Path(os.path.realpath(target.local))
    clashes = [name for name in target.name_clashes()
               if local / name not in replaced]
    if clashes:
        sys.exit("both shared and local: " + ", ".join(clashes))
    edits = target.edited()
    if edits and not args.force:
        sys.exit("refusing to overwrite:\n  " + "\n  ".join(edits)
                 + "\nMake the change in helen or in an extension, then "
                 "run sync with --force")
    check_links_free(target, replaced)
    with tempfile.TemporaryDirectory() as scratch:
        if args.source_dir:
            checkout, commit = local_source(args.source_dir)
        else:
            checkout, commit = fetch(target, args.update, scratch)
        at_locked_commit = not args.source_dir and not args.update \
            and target.lock.get("commit")
        sources = wanted_skills(target, checkout, commit if at_locked_commit else None)
        newer = [] if args.force else [*older_than_here(target, sources, checkout),
                                       *newer_own_skills(target, sources, replaced)]
        if newer:
            sys.exit("refusing to replace what can be newer:\n  " + "\n  ".join(newer)
                     + "\nCompare the two, and put what helen lacks in helen or in an "
                     "extension. Then use --force")
        prepare()
        before = {name: stamp_of(target.remote / name)[0] for name in sources}
        before["helen"] = version_in(target.folder / "helen.py")
        replace_copies(target, sources, checkout)
    version = version_in(target.folder / "helen.py")
    target.lock_file.write_text(json.dumps(
        {"commit": commit, **({"version": version} if version else {}),
         **compared(target.lock, at_locked_commit),
         "files": target.written_files()}, indent=2) + "\n")
    write_links(target)
    for name, old in before.items():
        new = version if name == "helen" else stamp_of(target.remote / name)[0]
        if old and new != old:
            print(f"{name}: version {old} -> {new}")
    print(f"synced {len(target.skills)} skill(s) from "
          + (f"helen {commit[:12]}" if commit else "uncommitted edits"))
    if target.unseen():
        print(f"left to do: {target.unseen()}")
    return 0


# ---- add ---------------------------------------------------------------

SKILLS_LIST = re.compile(r"^skills[ \t]*=[ \t]*\[([^\]]*)\]", re.M)
LIST_ITEM = re.compile(r"\"[^\"\n]*\"|'[^'\n]*'")
REST_OF_LINE = re.compile(r"(?P<comma>(?:[ \t]*,)?)(?P<comment>[ \t]*#[^\n]*)")


def gap_before(text, item):
    """What separates an item from the one in front of it: a space, or a new line with
    the same indentation when the item starts its line."""
    lead = text[text.rfind("\n", 0, item.start()) + 1:item.start()]
    return " " if lead.strip() else "\n" + lead


def with_skill(text, name):
    """The text of a config.toml with one more skill in its list, and every
    other character as it was. None when that cannot be done safely."""
    listed = SKILLS_LIST.search(text)
    if not listed:
        return None
    items = list(LIST_ITEM.finditer(text, listed.start(1), listed.end(1)))
    names = [item[0][1:-1] for item in items]
    later = [item for item in items if item[0][1:-1] > name]
    if not items:
        start = end = listed.start(1)
        added = f'"{name}"'
    elif later and names == sorted(names):
        start = end = later[0].start()
        added = f'"{name}",{gap_before(text, later[0])}'
        names.insert(names.index(later[0][0][1:-1]), name)
    else:
        gap, start, end = gap_before(text, items[-1]), items[-1].end(), items[-1].end()
        added = f',{gap}"{name}"'
        # A comment on the line of the last item belongs to that item.
        rest = REST_OF_LINE.match(text, end)
        if gap != " " and rest and rest["comment"]:
            end = rest.end()
            added = f',{rest["comment"]}{gap}"{name}"{rest["comma"]}'
        names.append(name)
    edited = text[:start] + added + text[end:]
    # The patterns above do not know all of TOML, so compare what it means.
    try:
        wanted = {**tomllib.loads(text), "skills": names or [name]}
        return edited if tomllib.loads(edited) == wanted else None
    except ValueError:
        return None


def old_skills(target, name):
    """The repository's own skills of this name: real paths, links not
    followed. A link that sync made is not one."""
    links = Path(os.path.realpath(target.top / ".agents" / "skills"))
    ours = Path(os.path.realpath(target.folder / "skills"))
    link, found = links / name, []
    if (link.is_symlink() or link.exists()) and not Path(
            os.path.realpath(link)).is_relative_to(ours):
        found.append(link)
    local = ours / "local" / name
    if local.is_symlink() or local.exists():
        found.append(local)
    return found


def not_in_git(path):
    """The files at a path that the last commit cannot give back."""
    rows = subprocess.run(
        ["git", "status", "--porcelain", "-z", "--no-renames", "--ignored",
         "--untracked-files=all", "--", path.name], cwd=path.parent,
        capture_output=True, text=True)
    if rows.returncode:
        sys.exit(f"cannot ask git about {path}: {rows.stderr.strip()}")
    return [row[3:] for row in rows.stdout.split("\0")
            if row and CACHE not in Path(row[3:]).parts]


def cmd_add(args):
    target, name = Target(args.repo), args.skill
    config = target.folder / "config.toml"
    if not SKILL_NAME.fullmatch(name):
        sys.exit(f"{name!r} is not the name of a skill")
    if name in target.skills:
        sys.exit(f"{config} lists one already: {name}. Run sync")
    edited = with_skill(config.read_text(), name)
    if edited is None:
        sys.exit(f"cannot edit `skills` in {config}; add {name} by hand, then "
                 "run sync")
    top = Path(os.path.realpath(target.top))
    replaced = old_skills(target, name)
    for path in replaced:
        if not path.is_relative_to(top):
            sys.exit(f"{path} is outside the repository")
        at_risk = not_in_git(path)
        if at_risk:
            sys.exit(f"refusing to remove {path.relative_to(top)}: the last "
                     "commit does not hold\n  " + "\n  ".join(at_risk))

    def prepare():
        config.write_text(edited)
        print(f"added {name} to {config.relative_to(target.top)}")
        for path in replaced:
            shown = path.relative_to(top)
            if path.is_symlink():
                kept = os.path.relpath(os.path.realpath(path), top)
                path.unlink()
                print(f"removed {shown}, a link; {kept} is still there")
                continue
            shutil.rmtree(path)
            print(f"removed {shown}; to read it, run git show "
                  f"HEAD:{shown}/SKILL.md")

    target.skills.append(name)
    sync(target, args, replaced, prepare)
    extension = target.folder / "skills" / "extensions" / f"{name}.md"
    if replaced and not extension.is_file():
        print("left to do: compare the old skill with the shared one, and put "
              "what is\ntrue only in this repository in "
              f"{extension.relative_to(target.top)}")
    if replaced:
        print(f"left to do: find what names the old files: git grep -n -e {name}")
    return 0


# ---- check -------------------------------------------------------------

def copy_problems(target):
    """What is wrong with the copies of the skills and with their extensions."""
    if not target.lock:
        return ["no lock.json; run sync"]
    problems = target.edited()
    if not target.lock.get("commit"):
        problems.append("synced from uncommitted edits; land them in helen "
                        "and run sync --update")
    for name in target.name_clashes():
        problems.append(f"both shared and local: {name}")
    for name in target.skills:
        if not (target.remote / name / "SKILL.md").is_file():
            problems.append(f"listed but not synced: {name}")
    for path in target.remote.glob("*"):
        if path.name not in target.skills:
            problems.append(f"synced but not listed: {path.name}")
    for path in (target.folder / "skills" / "extensions").glob("*"):
        if path.suffix != ".md" or path.stem not in target.skills:
            problems.append(f"extension of no listed skill: {path.name}")
    return problems


def link_problems(target):
    """The skills that an agent cannot reach."""
    problems = [f"not linked: {link.relative_to(target.top)}"
                for link, skill in target.links().items() if not points_at(link, skill)]
    return problems + ([target.unseen()] if target.unseen() else [])


def kind_problems(target):
    """What is wrong with the other files, for each kind."""
    problems = []
    for kind in KINDS.values():
        managed = Managed(target, kind)
        if managed.table is not None:
            problems += managed.problems()
        elif managed.lock.get("files"):
            problems.append(
                f"[{kind.name}] is gone from config.toml, and what it wrote is still "
                f"here: put it back with `{kind.listing} = []` and run {kind.name} "
                "sync, which removes it")
    return problems


def cmd_check(args):
    target = Target(args.repo)
    problems = copy_problems(target) + link_problems(target) + kind_problems(target)
    for problem in problems:
        print(problem)
    if not problems:
        print(f"ok: {len(target.skills)} shared, "
              f"{len(target.local_skills())} local")
    return 1 if problems else 0


# ---- actions: where they come from -------------------------------------

WORKFLOWS = ".github/workflows"
CHECKS = ".agents/checks"


class Kind:
    """One kind of file that helen writes into a repository. `name` is its table
    in config.toml and its command, `listing` the key that lists what to write,
    and `word` what one is called. `find` gives the ones that another repository
    has: {name: path from its top}."""

    def __init__(self, name, listing, word, folder, place, find, **defaults):
        self.name, self.listing, self.word = name, listing, word
        self.folder, self.place, self.find = folder, place, find
        self.defaults = {"source": "helen", "ref": "main", "trusted": [],
                         listing: [], **defaults}


def names_of(paths, top):
    """{name: path}. A name has small letters and hyphens, as in config.toml."""
    return {re.sub(r"[_.]", "-", path.stem).lower(): str(path.relative_to(top))
            for path in paths}


def find_workflows(top):
    return {path.stem: str(path.relative_to(top)) for path in workflow_files(top)}


def find_templates(top):
    folder = top / ".github"
    found = names_of([path for path in sorted((folder / "ISSUE_TEMPLATE").glob("*"))
                      if path.is_file()], top)
    if "config" in found:
        found["issue-config"] = found.pop("config")
    for path in pull_request_templates(top)[:1]:
        found["pull-request"] = str(path.relative_to(top))
    return found


def pull_request_templates(top):
    """Every file that GitHub could take as the template for a pull request, the
    one that it takes first. It ignores the case of the letters."""
    return [path for folder in (top / ".github", top, top / "docs")
            if folder.is_dir() for path in sorted(folder.iterdir())
            if path.name.lower() == "pull_request_template.md" and path.is_file()]


def find_hooks(top):
    return names_of([path for place in (".agents/hooks", ".claude/hooks")
                     for path in sorted((top / place).glob("*")) if path.is_file()],
                    top)


def find_rules(top):
    return names_of([path for place in (".agents/rules", ".claude/rules")
                     for path in sorted((top / place).glob("*.md"))], top)


def find_checks(top):
    return names_of(sorted((top / CHECKS).glob("*.py")), top)


KINDS = {kind.name: kind for kind in (
    Kind("actions", "workflows", "workflow", "actions/workflows",
         WORKFLOWS + "/{name}.yml", find_workflows, pins=True),
    Kind("templates", "files", "template", "templates", None, find_templates),
    Kind("hooks", "scripts", "hook", "hooks", ".agents/hooks/{name}", find_hooks),
    # In a folder of their own, so that they never replace a repository's rule.
    Kind("rules", "topics", "rule", "rules", ".claude/rules/helen/{name}.md",
         find_rules),
    Kind("checks", "names", "check", "checks", CHECKS + "/{name}.py", find_checks))}
SETTINGS = ".claude/settings.json"
RULE_FOLDERS = (".agents/rules", ".claude/rules")
REPOSITORY = re.compile(r"[A-Za-z0-9][\w.-]*/[\w.-]+")
COMMIT = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
# A file below a folder such as `.agents` in a command, from that folder on. The path can
# be relative, and can have such a folder more than once.
NAMED_FILE = re.compile(r"(?<![\w.-])(?=(\.[\w-]+/[\w./-]+))")
RUNS = re.compile(r"^#: on: (\w+)(?: ([A-Za-z_][\w|.*]*))?(?: (\d+))?$", re.M)
# `uses:` with an action on GitHub. One that starts with `./` or `docker://` is
# not one, and neither is a line that is a comment.
USES = re.compile(r"^(?P<start>[ \t]*(?:-[ \t]+)?uses:[ \t]*)(?P<quote>[\"']?)"
                  r"(?P<name>[A-Za-z0-9][\w.-]*/[\w.-]+)(?P<below>(?:/[^\s@\"']+)?)"
                  r"@(?P<ref>[^\s\"'#]+)(?P=quote)[ \t]*(?:#[ \t]*(?P<note>.*))?$",
                  re.M)
OWN_FILE = re.compile(r"^[ \t]*(?:-[ \t]+)?uses:[ \t]*[\"']?\./", re.M)
PLACEHOLDER = re.compile(r"@([a-z][a-z-]*)@")
# A line of YAML whose whole value is one setting, which is then written as JSON.
WHOLE_VALUE = re.compile(r"([ \t]*(?:- )?[\w-]+: )@([a-z][a-z-]*)@")
# A value goes into YAML and into shell text, so it has none of their signs.
USABLE = re.compile(r"[A-Za-z0-9 .:/,*_+-]*")


class Setup:
    """What a source holds: the text of each file, where each one goes, and the
    versions of actions. `filled` is whether the files take settings. `bundles` has
    the files of each name, because a hook can have several. `runs` has when Claude
    Code runs a file: [(event, tools or "", seconds or 0)]. `version` is that of helen,
    and "" for another source."""
    version = ""

    def __init__(self, origin, pins, texts, places, filled, bundles=None, runs=None):
        self.origin, self.pins, self.texts = origin, pins, texts
        self.places, self.filled = places, filled
        self.bundles = bundles or {name: [name] for name in texts}
        self.runs = runs if runs is not None else {
            name: [(match[1], match[2] or "", int(match[3] or 0))
                   for match in RUNS.finditer(text)] for name, text in texts.items()}


def read_pins(table, where):
    """{action: (commit, version)}"""
    pins = {}
    for name, pin in table.items():
        if not REPOSITORY.fullmatch(name) or not isinstance(pin, dict) \
                or set(pin) != {"commit", "version"} \
                or not all(isinstance(value, str) for value in pin.values()) \
                or not COMMIT.fullmatch(pin["commit"]) \
                or not USABLE.fullmatch(pin["version"]):
            sys.exit(f"{where}: the pin of {name!r} needs a full commit and a "
                     "version")
        pins[name] = (pin["commit"], pin["version"])
    return pins


def read_toml(path, shown):
    try:
        return tomllib.loads(path.read_text())
    except (OSError, ValueError) as error:
        sys.exit(f"cannot read {shown}: {error}")


def place_of(kind, name, text, origin):
    """Where a file goes: what its `#: path: ` line says, or the kind's place."""
    match = re.search(r"^#: path: (.+)$", text, re.M)
    place = match[1].strip() if match else (kind.place or "").format(
        name=Path(name).name)
    if not place or Path(place).is_absolute() or ".." in Path(place).parts:
        sys.exit(f"{origin}: {name} does not say where it goes, with `#: path: ` "
                 "and a path in the repository")
    return place


def listed_files(folder):
    """What a folder holds, without what a computer puts there by itself."""
    return sorted(path for path in folder.iterdir()
                  if not path.name.startswith(".") and path.name != CACHE)


def helen_setup(kind, checkout):
    folder = checkout / kind.folder
    if not folder.is_dir():
        sys.exit(f"this helen has no {kind.folder}/; take a newer commit with "
                 "--update")
    texts, bundles, pins = {}, {}, {}
    for path in listed_files(folder):
        files = listed_files(path) if path.is_dir() else [path]
        found = {(f"{path.name}/{file.name}" if path.is_dir() else path.stem):
                 file.read_text() for file in files if file.is_file()}
        bundles[path.name if path.is_dir() else path.stem] = list(found)
        texts.update(found)
    if "pins" in kind.defaults:
        pins = read_pins(read_toml(checkout / "actions/pins.toml", "pins.toml"),
                         "pins.toml")
    setup = Setup("helen", pins, texts, {
        name: place_of(kind, name, text, "helen") for name, text in texts.items()},
        True, bundles)
    setup.version = version_in(checkout / "scripts/helen.py")
    return setup


def repository_setup(kind, checkout, origin):
    """The files of another repository, and the versions that its workflows use."""
    places, pins, texts = kind.find(checkout), {}, {}
    for name, place in list(places.items()):
        file = Path(os.path.realpath(checkout / place))
        if not file.is_relative_to(os.path.realpath(checkout)):
            sys.exit(f"{place} is a link out of {origin}")
        try:
            texts[name] = file.read_text()
        except UnicodeDecodeError:
            del places[name]
    for name in texts if "pins" in kind.defaults else ():
        for use in USES.finditer(texts[name]):
            if not COMMIT.fullmatch(use["ref"]):
                continue
            pin = (use["ref"], (use["note"] or "").strip())
            if pins.setdefault(use["name"], pin)[0] != pin[0]:
                sys.exit(f"{origin} uses two versions of {use['name']}, so there "
                         "is not one to take")
    runs = {name: [] for name in texts}
    if kind.name == "hooks":
        settings = ClaudeSettings(checkout)
        runs = {name: settings.runs_of(place) for name, place in places.items()}
    elif kind.name == "rules":
        places = {name: f".claude/rules/{origin.split('/')[1]}/{name}.md"
                  for name in texts}
    return Setup(origin, pins, texts, places, False, runs=runs)


def written_setup(kind, target, name):
    """A file in the repository that lists the files and versions."""
    path = target.top / name
    table = {key: value for key, value in read_toml(path, name).items()
             # One file can hold the setup of several kinds.
             if key not in {other.listing for other in KINDS.values()}
             - {kind.listing}}
    listed = table.get(kind.listing, {})
    if set(table) - {kind.listing, "pins"} or not isinstance(listed, dict) \
            or not isinstance(table.get("pins", {}), dict):
        sys.exit(f"{name} takes only [pins] and "
                 + ", ".join(f"[{other.listing}]" for other in KINDS.values()))
    texts = {}
    for entry, place in listed.items():
        file = Path(os.path.realpath(path.parent / str(place)))
        if not file.is_relative_to(os.path.realpath(target.top)):
            sys.exit(f"{name}: {place} is outside the repository")
        try:
            texts[entry] = file.read_text()
        except (OSError, UnicodeDecodeError) as error:
            sys.exit(f"{name}: cannot read {place}: {error}")
    return Setup(name, read_pins(table.get("pins", {}), name), texts, {
        entry: place_of(kind, entry, text, name) for entry, text in texts.items()},
        True)


# ---- actions: the text of a workflow -----------------------------------

def split_template(text):
    """(settings, what the workflow is for, the directives and lines, the
    settings that are free text) of a workflow template. Its `#:` lines are for
    this script, and are not written."""
    settings, about, parts, free = {}, "", [], set()
    # Not splitlines(), which also ends a line at a form feed and others.
    for line in text.removesuffix("\n").split("\n"):
        if not line.startswith("#: "):
            parts.append(("line", line))
            continue
        word = line[3:]
        if word.startswith("about: "):
            about = word[7:]
        elif word.startswith(("path: ", "on: ")):
            continue
        elif word.startswith("needs: "):
            parts.append(("needs", word[7:]))
        elif word.startswith("if "):
            parts.append(("if", word[3:].strip()))
        elif word == "end":
            parts.append(("end", ""))
        else:
            setting = tomllib.loads(word.removeprefix("text "))
            if word.startswith("text "):
                free |= set(setting)
            settings.update(setting)
    return settings, about, parts, free


def chosen_settings(table, defaults, given, free):
    if set(given) - set(defaults):
        sys.exit(f"[{table}] takes only " + ", ".join(defaults))
    for key, value in given.items():
        items = value if isinstance(value, list) else [value]
        if type(value) is not type(defaults[key]) or (
                isinstance(value, list)
                and not all(isinstance(item, str) for item in items)):
            sys.exit(f"[{table}] {key} has the wrong type")
        for item in items:
            # Free text goes only where no shell reads it, or into a comment.
            usable = ("${{" not in item and "-->" not in item
                      and item.replace("\n", "").isprintable()
                      if key in free else
                      not isinstance(item, str) or USABLE.fullmatch(item))
            if isinstance(value, list) and not item.strip():
                usable = False
            if not usable:
                sys.exit(f"[{table}] {key}: {item!r} cannot be used here")
    chosen = {**defaults, **given}
    for key, value in chosen.items():
        if value in ("", []) and (key not in free or value != defaults[key]):
            sys.exit(f"[{table}] has to set `{key}`")
    return chosen


def render(table, text, given):
    """(the file, what is left to do on GitHub)"""
    defaults, _, parts, free = split_template(text)
    settings = chosen_settings(table, defaults, given, free)

    def filled(line):
        indent = line[:len(line) - len(line.lstrip())]

        def value_of(match):
            if match[1] not in settings:
                return match[0]
            value = settings[match[1]]
            if match[1] in free and isinstance(value, str):
                first, *others = value.strip().split("\n")
                return "\n".join([first, *(f"{indent}{other}" if other.strip()
                                           else "" for other in others)])
            return value if isinstance(value, str) else json.dumps(value)
        whole = WHOLE_VALUE.fullmatch(line)
        if whole and whole[2] in settings:
            return whole[1] + json.dumps(settings[whole[2]], ensure_ascii=False)
        return PLACEHOLDER.sub(value_of, line)

    lines, needs, shown = [], [], True
    for kind, word in parts:
        if kind == "if":
            shown = bool(settings[word])
        elif kind == "end":
            shown = True
        elif shown:
            (lines if kind == "line" else needs).append(filled(word))
    return "\n".join(lines) + "\n", needs


def pinned(text, pins):
    """(the text with each action at its pinned version, how many changed)"""
    changed = 0

    def pin(use):
        nonlocal changed
        if use["name"] not in pins:
            return use[0]
        commit, version = pins[use["name"]]
        line = (f"{use['start']}{use['name']}{use['below']}@{commit}"
                + (f" # {version}" if version else ""))
        changed += line != use[0]
        return line
    return USES.sub(pin, text), changed


def loose_uses(text):
    """[(line number, the use)] of each action that is not at a commit."""
    return [(text.count("\n", 0, use.start("name")) + 1,
             f"{use['name']}{use['below']}@{use['ref']}")
            for use in USES.finditer(text) if not COMMIT.fullmatch(use["ref"])]


def workflow_files(top):
    folder = top / WORKFLOWS
    return sorted(path for path in folder.glob("*.y*ml")
                  if path.suffix in (".yml", ".yaml") and path.is_file())


# ---- actions: what a workflow does -------------------------------------

KEY = re.compile(r"(?P<quote>[\"']?)(?P<key>[\w.-]+)(?P=quote):"
                 r"(?:[ \t]+(?P<value>.*))?$")
SECRET = re.compile(r"\bsecrets\.(\w+)")
MESSAGE = re.compile(r"::(error|warning|notice)(?: title=(.*?))?::")
COMMAND = re.compile(r"(?:^|[\s(|;&])((?:gh|nix|git|just|curl|npm|cargo|python3?)"
                     r"(?: [a-z][\w-]*){1,2})")
ISSUE_TITLE = re.compile(r"\btitle=\"([^\"$]+)\"")
SHOWN_VALUE = 400
SHOWN_PLACE = 160


def unquoted(value):
    """A text in double quotes, without them. JSON writes nearly the same."""
    quoted = re.match(r'"(?:[^"\\]|\\.)*"', value)[0]
    try:
        return json.loads(quoted)
    except ValueError:
        return quoted[1:-1]


def leaves(text):
    """[(keys that lead to a value, the value, the number of its list item)] of a
    workflow. This knows the YAML that workflows use, and not all of it."""
    lines, found, stack, item = text.splitlines(), [], [], 0
    position = 0
    while position < len(lines):
        line = lines[position]
        position += 1
        content = line.strip()
        if not content or content.startswith("#"):
            continue
        indent = len(line) - len(line.lstrip())
        while content.startswith("- "):
            item += 1
            indent += len(content) - len(content[2:].lstrip())
            content = content[2:].lstrip()
        match = KEY.match(content)
        while stack and stack[-1][0] >= indent:
            stack.pop()
        keys = [key for _, key in stack]
        if not match:
            found.append((keys, content.strip("\"'"), item))
            continue
        value = (match["value"] or "").strip()
        if value[:1] in ("|", ">"):
            block = []
            while position < len(lines) and (
                    not lines[position].strip() or len(lines[position])
                    - len(lines[position].lstrip()) > indent):
                block.append(lines[position])
                position += 1
            value = "\n".join(block)
        elif value[:1] == '"' and re.match(r'"(?:[^"\\]|\\.)*"', value):
            value = unquoted(value)
        elif value[:1] == "'" and value.find("'", 1) > 0:
            value = re.match(r"'((?:[^']|'')*)'", value)[1].replace("''", "'")
        else:
            value = re.split(r"(?:^|\s)#", value)[0].strip()
        try:
            # A list on one line is the same as one with a line for each item.
            listed = json.loads(value) if value[:1] == "[" else [value]
        except ValueError:
            listed = [value]
        found += [([*keys, match["key"]], str(entry), item) for entry in listed]
        stack.append((indent, match["key"]))
    return found


def behaviors(text):
    """What a workflow does, one line each, to compare it with another one."""
    found, uses = [], {}
    rows = leaves(text)
    for keys, value, item in rows:
        if keys[-1:] == ["uses"]:
            uses[item] = value.split("@")[0]
    for keys, value, item in rows:
        if not keys:
            continue
        short = " ".join(value.split())
        short = short[:SHOWN_VALUE] + ("..." if len(short) > SHOWN_VALUE else "")
        if keys[0] == "on":
            if keys[-1] == "cron":
                found.append(f"cron: {value}")
            for event in re.findall(r"\w+", value) if len(keys) == 1 else keys[1:2]:
                found.append(f"starts on: {event}")
        elif "permissions" in keys:
            where = "every job" if keys[0] == "permissions" else f"job {keys[1]}"
            name = f"{keys[-1]}: " if keys[-1] != "permissions" else ""
            if value:
                found.append(f"permission: {name}"
                             f"{'none' if value == '{}' else value} ({where})")
        elif "matrix" in keys[:-1]:
            if value:
                found.append(f"matrix {keys[-1]}: {short}")
        elif keys[0] == "jobs" and len(keys) == 2:
            found.append(f"job: {keys[1]}")
        elif keys[-1] == "uses":
            found.append(f"action: {uses[item]}")
        elif "with" in keys[:-1]:
            found.append(f"{uses.get(item, '?')} {keys[-1]}: {short}")
        elif keys[-1] == "TITLE":
            found.append(f"issue title: {value}")
        for name in SECRET.findall(value):
            found.append(f"secret: {name}")
        if keys[-1] == "run":
            script = "\n".join(line for line in value.splitlines()
                               if not line.strip().startswith("#"))
            found += [f"message: {kind}: {title or '(no title)'}"
                      for kind, title in MESSAGE.findall(script)]
            found += [f"command: {command}" for command in COMMAND.findall(script)]
            found += [f"issue title: {title}"
                      for title in ISSUE_TITLE.findall(script)]
    return list(dict.fromkeys(found))


def outline(text):
    """The parts of a template: its headings and notes, or the fields of a form."""
    if "\nbody:" not in text and re.search(r"^## ", text, re.M):
        return ([f"section: {name}" for name in re.findall(r"^## (.+)$", text, re.M)]
                + [f"note: {' '.join(note.split())}" for note
                   in re.findall(r"<!--(.*?)-->", text, re.S)
                   if "Written by `helen.py" not in note])
    found, fields = [], []
    for keys, value, _ in leaves(text):
        short = " ".join(value.split())
        if keys[:1] != ["body"]:
            if value:
                found.append(f"{' '.join(keys)}: {short}")
        elif keys[1:] == ["type"]:
            fields.append([value, []])
        elif fields and keys[1:] == ["id"]:
            fields[-1][0] += f" {value}"
        elif fields and value:
            fields[-1][1].append(f"{keys[-1]}: {short}")
    return found + [f"field {name}, {part}" for name, parts in fields
                    for part in parts or ["with nothing set"]]


def major(version):
    match = re.match(r"v?(\d+)(?:\.|$)", version)
    return match[1] if match and len(match[1]) < 4 else None


# ---- hooks: the settings of Claude Code --------------------------------

def real_place(top, place):
    """The path from the top, with the links to its folder followed, so that git and
    the lock know it by the name of the file and not of a link."""
    top = Path(os.path.realpath(top))
    path = Path(os.path.realpath((top / place).parent)) / Path(place).name
    if not path.is_relative_to(top):
        sys.exit(f"{place} is outside the repository, through a link")
    return str(path.relative_to(top))


class ClaudeSettings:
    """The settings file that a repository shares, and the hooks in it."""

    def __init__(self, top):
        self.top = Path(top)
        self.path = Path(os.path.realpath(top / SETTINGS))
        if not self.path.is_relative_to(os.path.realpath(top)):
            sys.exit(f"{SETTINGS} is outside the repository, through a link")
        self.shown = str(self.path.relative_to(os.path.realpath(top)))
        self.text = self.path.read_text() if self.path.is_file() else ""
        try:
            self.data = json.loads(self.text or "{}")
            for groups in self.data.get("hooks", {}).values():
                for group in groups:
                    if not isinstance(group.get("matcher") or "", str):
                        raise TypeError("a matcher is not text")
                    for hook in group.get("hooks", []):
                        hook.get("command")
        except (ValueError, AttributeError, TypeError) as error:
            sys.exit(f"cannot read {self.shown}: {error}")

    def all_off(self):
        """What to tell the user when no hook runs, or ""."""
        return (f"{self.shown} turns every hook off, with `disableAllHooks`"
                if self.data.get("disableAllHooks") is True else "")

    def commands(self, place):
        """[(event, group, hook)] of the hooks that run this file."""
        file = os.path.realpath(self.top / place)
        return [(event, group, hook)
                for event, groups in self.data.get("hooks", {}).items()
                for group in groups for hook in group.get("hooks", [])
                # The folder in the command can be a link to the one of the file.
                if any(os.path.realpath(self.top / named) == file for named
                       in NAMED_FILE.findall(str(hook.get("command"))))]

    def runs_of(self, place):
        return [(event, group.get("matcher") or "", hook.get("timeout", 0))
                for event, group, hook in self.commands(place)]

    def has(self, place, event, tools):
        """Whether the file runs on the event, for each of the tools."""
        matchers = [group.get("matcher") or "" for found, group, _
                    in self.commands(place) if found == event]
        return bool(matchers) and all(
            any(matcher in ("", "*", tool) or matches(matcher, tool)
                for matcher in matchers) for tool in tools.split("|"))

    def add(self, place, event, tools, seconds):
        groups = self.data.setdefault("hooks", {}).setdefault(event, [])
        group = next((group for group in groups
                      if (group.get("matcher") or "") == tools), None)
        if group is None:
            group = {**({"matcher": tools} if tools else {}), "hooks": []}
            groups.append(group)
        group.setdefault("hooks", []).append(
            {"type": "command", "command": f'"$CLAUDE_PROJECT_DIR/{place}"',
             **({"timeout": seconds} if seconds else {})})

    def drop(self, place):
        """Take out what runs a file that goes, because each call would fail."""
        for event, group, hook in self.commands(place):
            group["hooks"].remove(hook)
            if not group["hooks"]:
                self.data["hooks"][event].remove(group)
            if not self.data["hooks"][event]:
                del self.data["hooks"][event]
        if self.data.get("hooks") == {}:
            del self.data["hooks"]

    def write(self):
        indent = re.search(r"^( +)\S", self.text, re.M)
        text = json.dumps(self.data, indent=len(indent[1]) if indent else 2,
                          ensure_ascii=False) + "\n"
        if self.data != json.loads(self.text or "{}"):
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(text)
            print(f"wrote {self.shown}")


def matches(matcher, tool):
    try:
        return bool(re.fullmatch(matcher, tool))
    except re.error:
        return False


def when(event, tools):
    return f"{event} ({tools})" if tools else event


# ---- actions: one repository -------------------------------------------

class Managed:
    """One kind's table in a repository's config.toml, and what sync recorded."""

    def __init__(self, target, kind):
        self.target, self.kind = target, kind
        self.lock_file = target.folder / f"{kind.name}-lock.json"
        config = read_toml(target.folder / "config.toml", "config.toml")
        self.table = config.get(kind.name)
        self.lock = read_lock(self.lock_file)

    def read(self):
        table, kind, shown = self.table, self.kind, f"[{self.kind.name}]"
        if not isinstance(table, dict):
            sys.exit(f"config.toml has no {shown} table")
        self.settings = {key: value for key, value in table.items()
                         if isinstance(value, dict)}
        plain = {key: value for key, value in table.items()
                 if key not in self.settings}
        if set(plain) - set(kind.defaults):
            sys.exit(f"{shown} takes only " + ", ".join(kind.defaults)
                     + f", and a table for each {kind.word}")
        names = plain.get(kind.listing, [])
        if not isinstance(names, list) or not all(
                isinstance(name, str) and SKILL_NAME.fullmatch(name)
                for name in names):
            sys.exit(f"{shown} `{kind.listing}` must be a list of {kind.word} names")
        for key, value in plain.items():
            if type(value) is not type(kind.defaults[key]) or (
                    isinstance(value, list)
                    and not all(isinstance(item, str) for item in value)):
                sys.exit(f"{shown} {key} has the wrong type")
        for name in set(self.settings) - set(names):
            sys.exit(f"[{kind.name}.{name}] is for a {kind.word} that is not listed")
        chosen = {**kind.defaults, **plain}
        self.names = chosen[kind.listing]
        self.source, self.ref = chosen["source"], chosen["ref"]
        self.trusted, self.pins = chosen["trusted"], chosen.get("pins", False)
        if self.source.startswith("-") or self.ref.startswith("-"):
            sys.exit(f"{shown} source and ref cannot start with -")

    def owner(self):
        url = subprocess.run(["git", "remote", "get-url", "origin"],
                             cwd=self.target.top, capture_output=True, text=True)
        match = re.search(r"github\.com[:/]([\w.-]+)/", url.stdout)
        return match[1].lower() if match else None

    def edited(self):
        rows = []
        for shown, known in self.lock.get("files", {}).items():
            path = self.target.top / shown
            if not path.is_file():
                rows.append(f"missing: {shown}")
            elif digest(path) != known:
                rows.append(f"edited: {shown}")
        return rows

    def problems(self):
        """What `check` finds."""
        shown, command = f"[{self.kind.name}]", f"run {self.kind.name} sync"
        if not isinstance(self.table, dict):
            return [f"{shown} in config.toml is not a table"]
        if not self.lock:
            return [f"{shown} was never synced; {command}"]
        self.read()
        found = self.edited()
        if self.lock.get("config") != self.table:
            found.append(f"{shown} changed since the last sync; {command}")
        if not self.lock.get("commit") and not self.source.endswith(".toml"):
            found.append(f"{shown} was synced from uncommitted edits; land them "
                         f"and {command} --update")
        if self.pins:
            for path in workflow_files(self.target.top):
                found += self.pin_problems(path)
        if self.lock.get("runs"):
            settings = ClaudeSettings(self.target.top)
            found += filter(None, [settings.all_off()])
            for place, runs in self.lock["runs"].items():
                found += [f"{Path(place).name} does not run on {when(event, tools)}, "
                          f"by {settings.shown}; {command}"
                          for event, tools, _ in runs
                          if not settings.has(place, event, tools)]
                if runs and not os.access(self.target.top / place, os.X_OK):
                    found.append(f"{place} is not executable")
        return found

    def pin_problems(self, path):
        text, shown = path.read_text(), path.relative_to(self.target.top)
        found = [f"{shown}:{number}: {use} is not pinned to a commit"
                 for number, use in loose_uses(text)]
        known = self.lock.get("pins", {})
        for use in USES.finditer(text):
            if COMMIT.fullmatch(use["ref"]) and use["name"] in known \
                    and known[use["name"]][0] != use["ref"]:
                found.append(f"{shown}: {use['name']} is not at the version in "
                             "the lock; run actions sync")
        return found


def load_setup(managed, args, scratch):
    """(what the source holds, its commit or None)"""
    target, source, kind = managed.target, managed.source, managed.kind
    if source.endswith(".toml"):
        if args.source_dir:
            sys.exit("--from is for a source that is a repository")
        return written_setup(kind, target, source), None
    if source != "helen":
        if not REPOSITORY.fullmatch(source):
            sys.exit(f"[{kind.name}] source is \"helen\", \"owner/name\" or a .toml "
                     f"file, and not {source!r}")
        if source.split("/")[0].lower() != managed.owner() \
                and source not in managed.trusted:
            sys.exit(f"{source} belongs to another owner, who could change what "
                     "runs here. Read what you would take from it, and then add "
                     f"it to `trusted` in [{kind.name}]")
    if args.source_dir:
        checkout, commit = local_source(args.source_dir)
    else:
        same = managed.lock.get("source") == source
        update = args.update or not same
        checkout, commit = clone(
            target.source if source == "helen" else f"https://github.com/{source}",
            managed.ref if source != "helen" else target.ref,
            None if update else managed.lock.get("commit"), scratch)
    return (helen_setup(kind, checkout) if source == "helen"
            else repository_setup(kind, checkout, source)), commit


class Plan:
    """What sync would write, and what the repository has that would change."""

    def __init__(self, managed, args):
        self.managed = managed
        with tempfile.TemporaryDirectory() as scratch:
            self.setup, self.commit = load_setup(managed, args, scratch)
        self.places = {name: real_place(managed.target.top, place)
                       for name, place in self.setup.places.items()}
        at_locked_commit = managed.lock and not args.update and not args.source_dir
        # Another source than the one of the lock file is read at its newest commit.
        self.at_locked_commit = at_locked_commit \
            and managed.lock.get("source") == managed.source
        self.texts, self.needs = self.wanted_files(at_locked_commit)
        owned = managed.lock.get("files", {})
        self.replaced = [
            name for name in self.texts if self.shown(name) not in owned
            and (self.path(name).exists() or self.path(name).is_symlink())]
        # What sync wrote before, and would change or remove now.
        self.rewritten = [
            name for name, text in self.texts.items() if self.shown(name) in owned
            and self.path(name).is_file()
            and self.path(name).read_text(errors="replace") != text]
        self.removed = sorted(set(owned) - set(map(self.shown, self.texts)))
        self.notes = {"actions": self.version_notes, "rules": self.rule_notes,
                      "templates": self.template_notes, "checks": self.check_notes}.get(
                          managed.kind.name, list)()
        self.versions = self.version_changes() if managed.pins else []
        self.runs, self.added, self.claude = {}, [], None
        if managed.kind.name == "hooks":
            self.plan_hooks()

    def wanted_files(self, at_locked_commit):
        """({file: what to write}, what is left to do on GitHub) for each name in the
        list, or a refusal."""
        texts, needs = {}, []
        for name in self.managed.names:
            if name not in self.setup.bundles:
                sys.exit(f"{self.setup.origin} has no {self.managed.kind.word} named {name}"
                         + (". --update takes its newest commit" if at_locked_commit
                            else ""))
            check_settings(name, self.setup, self.managed)
            for entry in self.setup.bundles[name]:
                texts[entry], left = file_text(name, entry, self.setup, self.managed)
                needs += left
        return texts, needs

    def plan_hooks(self):
        """When Claude Code runs each script, and the entries that its settings lack."""
        self.check_neighbors()
        self.claude = ClaudeSettings(self.managed.target.top)
        self.runs = {self.shown(name): self.setup.runs[name] for name in self.texts}
        self.added = [(place, *run) for place, runs in self.runs.items()
                      for run in runs if not self.claude.has(place, *run[:2])]
        if self.runs and self.claude.all_off():
            self.notes = [*self.notes, self.claude.all_off()]

    def check_neighbors(self):
        """Refuse a script that uses one beside it which is not listed."""
        for name, text in self.texts.items():
            code = "\n".join(line for line in text.splitlines()
                             if not line.lstrip().startswith("#"))
            for other in set(self.setup.texts) - set(self.texts):
                file = Path(self.setup.places[other])
                if not self.setup.filled and re.search(
                        rf"(?<![\w-]){re.escape(file.name)}(?![\w-])"
                        rf"|^\s*(?:import|from) {re.escape(file.stem)}\b", code, re.M):
                    sys.exit(f"{name} uses {file.name}, so list {other} too")

    def rule_notes(self):
        """The rules of the repository with the name of a shared one."""
        top, written = self.managed.target.top, set(map(self.shown, self.texts))
        names = {Path(shown).name for shown in written}
        own = {real_place(top, path.relative_to(top)) for folder in RULE_FOLDERS
               for path in (top / folder).rglob("*.md") if path.name in names}
        return [f"{place} is about the same as a shared rule: take out what both say"
                for place in sorted(own - written)]

    def check_notes(self):
        """The files elsewhere in the repository with the name of a shared check."""
        written = set(map(self.shown, self.texts))
        tracked = subprocess.run(["git", "ls-files", "-z"], capture_output=True, text=True,
                                 cwd=self.managed.target.top, errors="replace")
        return [f"{place} has the name of a shared check: if it is an older copy, delete "
                "it and its tests, and change what runs it"
                for place in tracked.stdout.split("\0") if place not in written
                and Path(place).name in {Path(shown).name for shown in written}]

    def shown(self, name):
        return self.places[name]

    def path(self, name):
        return self.managed.target.top / self.shown(name)

    def version_changes(self):
        """[(file, action, old version, new version, uses)] in the workflows that
        sync does not write, without the versions that sync set there before."""
        written, known = set(map(self.path, self.texts)), \
            self.managed.lock.get("pins", {})
        counted = {}
        for path in workflow_files(self.managed.target.top):
            if path in written:
                continue
            for use in USES.finditer(path.read_text()):
                name, ref = use["name"], use["ref"]
                commit, version = self.setup.pins.get(name, (ref, ""))
                if ref in (commit, known.get(name, [None])[0]):
                    continue
                old = ((use["note"] or "").strip() or ref[:12]
                       if COMMIT.fullmatch(ref) else ref)
                row = (path, name, old, version or commit[:12])
                counted[row] = counted.get(row, 0) + 1
        return [(*row, count) for row, count in counted.items()]

    def key(self):
        """Names what the repository has now, and what it would get. "" when sync
        changes only what it wrote itself."""
        added = self.added if self.claude and self.claude.text else []
        if not self.replaced and not self.versions and not added:
            return ""
        parts = [[name, digest(self.path(name)), self.texts[name]]
                 for name in self.replaced]
        parts += [[str(path), digest(path), name, new]
                  for path, name, _, new, _ in self.versions]
        parts += [[self.claude.text, *run] for run in added]
        return hashlib.sha256(json.dumps(parts).encode()).hexdigest()[:10]

    def template_notes(self):
        """The other templates for a pull request that GitHub can take instead."""
        if "pull-request" not in self.texts:
            return []
        return [f"{path.relative_to(self.managed.target.top)} is a template for "
                "pull requests too, and GitHub uses one of them: delete it"
                for path in pull_request_templates(self.managed.target.top)
                if path != self.path("pull-request")]

    def version_notes(self):
        """What to say when Dependabot changes the same versions."""
        for name in ("dependabot.yml", "dependabot.yaml"):
            path = self.managed.target.top / ".github" / name
            text = path.read_text() if path.is_file() else ""
            if "github-actions" not in text:
                continue
            problem = (f"Dependabot changes the versions of actions too (.github/{name}"
                       "), and `check` fails on its pull requests. ")
            # With no pins it can keep every workflow but the ones that sync writes.
            left = [shown for shown in map(self.shown, self.texts) if shown not in text]
            if self.managed.pins:
                return [problem
                        + "Take github-actions out of it, or set `pins = false`"]
            if left:
                return [problem + "There, add " + " and ".join(
                    f'"{shown}"' for shown in left) + " to `exclude-paths`"]
        return []


def show_change(old, new):
    for line in difflib.unified_diff(old.splitlines(), new.splitlines(), "old", "new",
                                     lineterm="", n=1):
        print(f"    {line}")


def show_comparison(plan, name):
    managed, shown = plan.managed, plan.shown(name)
    # A link can lead to nothing.
    texts = (plan.path(name).read_text(errors="replace")
             if plan.path(name).exists() else ""), plan.texts[name]
    describe = {"actions": behaviors, "templates": outline}.get(managed.kind.name)
    old, new = map(describe, texts) if describe else ([], [])
    gone = [line for line in old if line not in new]
    print(f"{shown} would be replaced by the one from {plan.setup.origin}")
    if describe:
        print("  only in this repository's:")
        for line in gone or ["(nothing)"]:
            print(f"  - {line}")
        print("  only in the new one:")
        for line in [line for line in new if line not in old] or ["(nothing)"]:
            print(f"  + {line}")
    if describe is not behaviors:
        print("  the whole change:")
        show_change(*texts)
        name_sections(managed.target, gone)
    name_places(managed.target, shown, gone)


def name_places(target, shown, gone):
    """Say where the repository names the old file, or an issue title or a branch that
    goes with it."""
    terms = [Path(shown).name]
    for line in gone:
        kind, _, value = line.partition(": ")
        if (kind == "issue title" or kind.endswith(" branch")) and "$" not in value:
            terms.append(value)
    listed = subprocess.run(
        ["git", "grep", "-nIF", *(word for term in terms for word in ("-e", term)),
         "--", ".", f":(exclude){shown}",
         f":(exclude){target.folder.relative_to(target.top)}"],
        cwd=target.top, capture_output=True, text=True, errors="replace")
    places = listed.stdout.splitlines()
    if places:
        print("  named in, so read whether it stays true:")
        for place in places:
            print(f"    {place[:SHOWN_PLACE]}")


def name_sections(target, gone):
    """Say which skill settings name a section that goes."""
    config = read_toml(target.folder / "config.toml", "config.toml")
    for table, key in (("handoff", "sections"), ("propose-issue", "headings")):
        for section in config.get(table, {}).get(key, []):
            if f"section: {section}" in gone:
                print(f"  [{table}] in config.toml names the section {section}")


def each_repository(function):
    """The command, for every --repo that was given."""
    def command(args):
        places, worst = args.repo or ["."], 0
        for place in places:
            if len(places) > 1:
                print(f"== {place}", flush=True)
            try:
                status = function(argparse.Namespace(**{**vars(args),
                                                        "repo": place}))
            except SystemExit as stop:
                if len(places) == 1:
                    raise
                print(stop.code)
                status = 1
            worst = max(worst, status)
        return worst
    return command


def cmd_compare(args):
    managed = Managed(Target(args.repo), args.kind)
    managed.read()
    plan = Plan(managed, args)
    for name in plan.replaced:
        show_comparison(plan, name)
    for path, name, old, new, count in plan.versions:
        jump = ", another major version" if None not in (major(old), major(new)) \
            and major(old) != major(new) else ""
        print(f"{path.relative_to(managed.target.top)}: {name} {old} -> {new}{jump}"
              + (f" ({count} uses)" if count > 1 else ""))
    for place, event, tools, _ in plan.added:
        print(f"{plan.claude.shown} would run {Path(place).name} on "
              + when(event, tools))
    for name in plan.rewritten:
        print(f"{plan.shown(name)}, which sync wrote, would change:")
        show_change(plan.path(name).read_text(errors="replace"), plan.texts[name])
    for shown in plan.removed:
        print(f"{shown}, which sync wrote, would be removed")
    for note in plan.notes:
        print(note)
    if plan.key():
        command = managed.kind.name
        print("\nRead the old file too: this reads its text and does not know all "
              f"of it.\nA setting can keep what it has (`{command} list` has them). "
              f"To go on, run {command} sync\nwith the same options and --seen "
              + plan.key())
    elif plan.rewritten or plan.removed:
        print(f"\nTo go on, run {managed.kind.name} sync with the same options. It needs "
              "no key,\nbecause it changes only what sync wrote")
    else:
        print("nothing that this repository has changes")
    return 0


def check_allowed(plan, seen):
    """Refuse a plan that changes what the repository has, when nobody has read it or
    git could not give it back."""
    target, command = plan.managed.target, plan.managed.kind.name
    if plan.key() and seen != plan.key():
        sys.exit("this changes what this repository has: "
                 + ", ".join(dict.fromkeys(
                     [*map(plan.shown, plan.replaced),
                      *(str(path.relative_to(target.top))
                        for path, *_ in plan.versions),
                      *([plan.claude.shown] if plan.added else [])]))
                 + f"\nRun {command} compare with the same options, read it, and "
                 "pass the key that it prints with --seen")
    for name in plan.replaced:
        if not_in_git(plan.path(name)):
            sys.exit(f"refusing to replace {plan.shown(name)}: the last commit "
                     "does not hold it as it is")
    if plan.added and plan.claude.text and not_in_git(plan.claude.path):
        sys.exit(f"refusing to change {plan.claude.shown}: the last commit does not "
                 "hold it as it is")


def remove_unlisted(plan):
    """Remove the files that sync wrote before and that are not listed any more."""
    owned = set(plan.managed.lock.get("files", {}))
    for shown in sorted(owned - {plan.shown(name) for name in plan.texts}):
        (plan.managed.target.top / shown).unlink(missing_ok=True)
        if plan.claude:
            plan.claude.drop(shown)
        print(f"removed {shown}, which is not listed any more")


def write_files(plan):
    for name, text in plan.texts.items():
        path, link = plan.path(name), ""
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.is_symlink():
            # Writing through it would change the file that it leads to, which can be
            # outside the repository (§21).
            link = os.readlink(path)
            path.unlink()
        if not path.is_file() or path.read_text() != text:
            path.write_text(text)
            print(f"wrote {plan.shown(name)}")
        if text.startswith("#!"):
            path.chmod(path.stat().st_mode | 0o111)
        if link:
            print(f"  it was a link to {link}, which is still there"
                  if (path.parent / link).exists() else f"  it was a link to {link}")
        elif name in plan.replaced:
            print(f"  to read the old one, run git show HEAD:{plan.shown(name)}")


def write_lock(plan):
    managed = plan.managed
    managed.lock_file.write_text(json.dumps({
        "source": managed.source, "commit": plan.commit,
        **({"version": plan.setup.version} if plan.setup.version else {}),
        **compared(managed.lock, plan.at_locked_commit), "config": managed.table,
        "pins": plan.setup.pins, **({"runs": plan.runs} if plan.runs else {}),
        "files": {plan.shown(name): digest(plan.path(name))
                  for name in sorted(plan.texts)}}, indent=2) + "\n")


def cmd_write(args):
    target, command = Target(args.repo), args.kind.name
    managed = Managed(target, args.kind)
    managed.read()
    edits = managed.edited()
    if edits and not args.force:
        sys.exit("refusing to overwrite:\n  " + "\n  ".join(edits)
                 + f"\nPut the change in the source or in [{command}], then run "
                 f"{command} sync with --force")
    plan = Plan(managed, args)
    if managed.source == "helen" and managed.lock.get("source") == "helen" \
            and not args.force:
        older = older_helen(managed.lock.get("version", ""), plan.setup.version)
        if older:
            sys.exit(f"refusing to replace what is newer:\n  {older[0]}\nTo go back to an "
                     f"older version, run {command} sync with --force")
    check_allowed(plan, args.seen)
    # Nothing is refused from here on.
    remove_unlisted(plan)
    write_files(plan)
    if managed.pins:
        pin_own_workflows(target, set(map(plan.path, plan.texts)), plan.setup.pins)
    if plan.claude:
        for run in plan.added:
            plan.claude.add(*run)
        plan.claude.write()
    write_lock(plan)
    # A list in this repository has no commit of its own.
    version = f" {plan.commit[:12]}" if plan.commit else ""
    if plan.commit or managed.source.endswith(".toml"):
        origin = plan.setup.origin + version
    else:
        origin = "uncommitted edits"
    print(f"synced {len(managed.names)} {managed.kind.word}(s) from {origin}")
    if plan.claude and plan.rewritten:
        print("left to do: read what changed in the hooks, because Claude Code runs them "
              "from now on: git diff -- "
              + shlex.join(plan.shown(name) for name in plan.rewritten))
    for need in [*plan.needs, *plan.notes]:
        print(f"left to do: {need}")
    return 0


def check_settings(name, setup, managed):
    given = managed.settings.get(name, {})
    if given and not setup.filled:
        sys.exit(f"{name} is a copy from {setup.origin}, which takes no settings")
    known = [key for entry in setup.bundles[name]
             for key in split_template(setup.texts[entry])[0]] if given else []
    if set(given) - set(known):
        sys.exit(f"[{managed.kind.name}.{name}] takes only "
                 + (", ".join(known) or "its name in the list"))


def file_text(name, entry, setup, managed):
    """(what to write, what is left to do on GitHub)"""
    text, needs = setup.texts[entry], []
    if setup.filled:
        known = split_template(text)[0]
        text, needs = render(f"{managed.kind.name}.{name}", text, {
            key: value for key, value in managed.settings.get(name, {}).items()
            if key in known})
    if managed.kind.name == "actions":
        if not setup.filled and OWN_FILE.search(text):
            sys.exit(f"{setup.origin}'s {name} uses a file of its own repository, "
                     "which is not copied")
        text, _ = pinned(text, setup.pins)
        loose = loose_uses(text)
        if loose:
            sys.exit(f"{name}: {loose[0][1]} is not pinned to a commit in "
                     f"{setup.origin}")
    return with_note(text, setup, entry, managed.kind), needs


def with_note(text, setup, name, kind):
    """The text, with a comment on top that says where to change it."""
    lines = (f"Written by `helen.py {kind.name} sync` from {setup.origin}, by "
             f"[{kind.name}] in helen's",
             "config.toml. Change it there: `helen.py check` fails on an edit here.")
    if setup.places[name].endswith(".md"):
        note = f"<!-- {lines[0]}\n{lines[1]} -->\n"
        first = re.match(r"---\n.*?\n---\n", text, re.S)
    else:
        note = "".join(f"# {line}\n" for line in lines)
        first = re.match(r"#!.*\n", text)
    # What starts a rule or a script has to stay its first line.
    end = first.end() if first else 0
    return text[:end] + note + text[end:]


def pin_own_workflows(target, written, pins):
    for path in workflow_files(target.top):
        if path in written:
            continue
        shown, text = path.relative_to(target.top), path.read_text()
        text, changed = pinned(text, pins)
        if changed:
            path.write_text(text)
            print(f"pinned {changed} use(s) in {shown}")
        for number, use in loose_uses(text):
            print(f"left to do: {shown}:{number}: {use} is not pinned to a commit, "
                  "and the source has no version of it")


def cmd_verify(args):
    managed = Managed(Target(args.repo), args.kind)
    managed.read()
    problems = managed.problems()
    for problem in problems:
        print(problem)
    if not problems:
        print(f"ok: {len(managed.names)} {managed.kind.word}(s) from "
              f"{managed.source}")
    return 1 if problems else 0


def cmd_offer(args):
    setup = helen_setup(args.kind, own_checkout())
    for name, entries in setup.bundles.items():
        settings, about, free = {}, "", set()
        for entry in entries:
            more, said, _, text_keys = split_template(setup.texts[entry])
            settings, about, free = {**settings, **more}, about or said, \
                free | text_keys
        print(f"{name}\n  {about}")
        for key, value in settings.items():
            print(f"    {key} = {json.dumps(value)}"
                  + ("  (has to be set)" if value in ("", [])
                     and key not in free else ""))
    if setup.pins:
        print("versions")
    for name, (_, version) in setup.pins.items():
        print(f"  {name} {version}")
    return 0


def add_kind(commands, kind):
    """The command line of one kind of file."""
    parts = commands.add_parser(
        kind.name, help=f"compare, write and check {kind.word}s"
        ).add_subparsers(dest="part", required=True)
    made = {}
    for name, function, text in (
            ("list", cmd_offer, f"list this checkout's {kind.word}s"),
            ("compare", cmd_compare, "say what sync would change in what is there"),
            ("sync", cmd_write, f"write the configured {kind.word}s"),
            ("check", cmd_verify, f"check the {kind.word}s")):
        made[name] = parts.add_parser(name, help=text)
        several = name in ("compare", "check")
        made[name].set_defaults(
            run=each_repository(function) if several else function, kind=kind)
        if several:
            made[name].add_argument("--repo", action="append",
                                    help="the repository; repeat it for more")
        elif name == "sync":
            made[name].add_argument("--repo", default=".", help="the repository")
    for command in (made["compare"], made["sync"]):
        command.add_argument("--update", action="store_true",
                             help="move to the newest commit of the source")
        command.add_argument("--from", dest="source_dir", metavar="DIR",
                             help="take them from this checkout of the source")
    made["sync"].add_argument("--force", action="store_true",
                              help="overwrite edited files that sync wrote, and newer ones")
    made["sync"].add_argument("--seen", metavar="KEY",
                              help="the key that compare printed")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="helen.py",
                                     description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="list this checkout's skills")
    listing.set_defaults(run=cmd_list)
    adding = commands.add_parser(
        "add", help="list one more skill, remove the old copy, and sync")
    adding.add_argument("skill", help="the name of one of helen's skills")
    adding.add_argument("--force", action="store_true",
                        help="replace a skill that is newer, and edited copies")
    adding.set_defaults(run=cmd_add)
    syncing = commands.add_parser("sync", help="copy the configured skills in")
    syncing.add_argument("--force", action="store_true",
                         help="overwrite edited copies, and newer ones")
    syncing.add_argument("--all", action="store_true",
                         help="also sync the workflows, templates, hooks and so on")
    syncing.set_defaults(run=cmd_sync)
    for command in (adding, syncing):
        command.add_argument("--repo", default=".",
                             help="the repository to write to")
        command.add_argument("--update", action="store_true",
                             help="move to the commit `ref` names now")
        command.add_argument("--from", dest="source_dir", metavar="DIR",
                             help="copy from this local helen checkout")
    check = commands.add_parser("check", help="check the copies and links")
    check.add_argument("--repo", action="append",
                       help="the repository to check; repeat it for more")
    check.set_defaults(run=each_repository(cmd_check))
    for kind in KINDS.values():
        add_kind(commands, kind)
    args = parser.parse_args(argv)
    for name in list(os.environ):
        # A git hook exports these, and they would redirect every git call.
        if name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE",
                    "GIT_COMMON_DIR", "GIT_PREFIX"):
            del os.environ[name]
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
