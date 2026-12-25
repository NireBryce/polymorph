#!/usr/bin/env python3
"""List helen's skills, copy chosen ones into a repository, and check the
copies.

  helen.py list
  helen.py add <skill> [--repo DIR] [--update] [--from DIR]
  helen.py sync  [--repo DIR] [--update] [--from DIR] [--force]
  helen.py check [--repo DIR]

`list` prints each skill of the helen checkout this file is in: its name,
the path of its SKILL.md, and its description.

`add`, `sync` and `check` act on a repository's config folder, `.helen/` or
`.agents/.helen/` at its top (having both is an error):

  config.toml             written by hand; see below
  lock.json               written by sync: the helen commit, file hashes
  helen.py               written by sync: a copy of this file, so the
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
see. --from
copies from a local helen checkout instead, uncommitted edits included;
`check` fails on a copy of uncommitted edits, so one cannot land unnoticed.
sync refuses to overwrite a remote copy that was edited, unless --force.

`add` puts one more skill in the `skills` list of config.toml, removes the
repository's own skill of that name, and syncs. That skill is
`.agents/skills/<name>`, or `skills/local/<name>` in the config folder. It
removes only what git can give back: it refuses when a file there is changed,
untracked or ignored. When it refuses, it has changed nothing. Without --update
it takes the skill from the commit in lock.json, so that no other skill
changes. Scripts and tests that the old skill kept elsewhere stay.

`check` changes nothing and uses no network. It fails when a file differs
from the lock, a listed skill is missing, a link is missing or wrong, an
extension names a skill that is not listed, or `.claude/skills` exists and a
skill cannot be reached through it.

Exit status: 0; 1 on a refusal or a failed check; 2 on usage.
Python 3.11+, standard library only.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

CONFIG_DIRS = (".helen", ".agents/.helen")
DEFAULT_SOURCE = "https://github.com/NireBryce/helen"
SKILL_NAME = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
CACHE = "__pycache__"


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


def shared_skills(checkout):
    """{skill name: directory} over every plugin of a helen checkout."""
    found = {}
    for skill_file in sorted(checkout.glob("plugins/*/skills/*/SKILL.md")):
        name = skill_file.parent.name
        if name in found:
            sys.exit(f"two plugins hold a skill named {name}")
        found[name] = skill_file.parent
    return found


def cmd_list(_args):
    skills = shared_skills(Path(__file__).resolve().parent.parent)
    if not skills:
        sys.exit("no skills here; run `list` from a helen checkout")
    for name, directory in skills.items():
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
        self.lock = {}
        if self.lock_file.is_file():
            try:
                self.lock = json.loads(self.lock_file.read_text())
            except ValueError as error:
                sys.exit(f"cannot read {self.lock_file}: {error}")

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
                "skills it holds to " + str(self.local.relative_to(self.top))
                + ", delete it, and run sync; or link each one there")

    def name_clashes(self):
        return sorted(set(self.skills) & set(self.local_skills()))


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
    checkout = Path(scratch) / "helen"
    git("clone", "-q", "--no-checkout", "--", target.source, str(checkout))
    commit = None if update else target.lock.get("commit")
    if not commit:
        for ref in (f"origin/{target.ref}", target.ref):
            result = subprocess.run(
                ["git", "rev-parse", "-q", "--verify", f"{ref}^{{commit}}"],
                cwd=checkout, capture_output=True, text=True)
            if result.returncode == 0:
                commit = result.stdout.strip()
                break
        else:
            sys.exit(f"{target.source} has no ref {target.ref!r}")
    git("checkout", "-q", "--detach", commit, cwd=checkout)
    return checkout, commit


def local_source(path):
    """A local helen checkout -> (path, commit, or None when it is dirty)."""
    checkout = Path(git("rev-parse", "--show-toplevel", cwd=path))
    dirty = git("status", "--porcelain", cwd=checkout)
    return checkout, None if dirty else git("rev-parse", "HEAD", cwd=checkout)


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
    return sync(Target(args.repo), args)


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
        available = shared_skills(checkout)
        missing = [name for name in target.skills if name not in available]
        if missing:
            sys.exit("helen has no skill named " + ", ".join(missing)
                     + (f" at {commit[:12]}, the commit in lock.json. --update "
                        "takes the newest commit, for every skill"
                        if not args.source_dir and not args.update
                        and target.lock.get("commit") else ""))
        for name in target.skills:
            for path in available[name].rglob("*"):
                if path.is_symlink():
                    sys.exit(f"helen's {name} holds a symlink: {path.name}")
        prepare()
        if target.remote.exists():
            shutil.rmtree(target.remote)
        for name in target.skills:
            shutil.copytree(available[name], target.remote / name,
                            ignore=shutil.ignore_patterns(CACHE))
        shutil.copyfile(checkout / "scripts" / "helen.py",
                        target.folder / "helen.py")
    target.lock_file.write_text(json.dumps(
        {"commit": commit, "files": target.written_files()}, indent=2) + "\n")
    write_links(target)
    print(f"synced {len(target.skills)} skill(s) from "
          + (f"helen {commit[:12]}" if commit else "uncommitted edits"))
    if target.unseen():
        print(f"left to do: {target.unseen()}")
    return 0


# ---- add ---------------------------------------------------------------

SKILLS_LIST = re.compile(r"^skills[ \t]*=[ \t]*\[([^\]]*)\]", re.M)
LIST_ITEM = re.compile(r"\"[^\"\n]*\"|'[^'\n]*'")


def with_skill(text, name):
    """The text of a config.toml with one more skill in its list, and every
    other character as it was. None when that cannot be done safely."""
    listed = SKILLS_LIST.search(text)
    if not listed:
        return None
    items = list(LIST_ITEM.finditer(text, listed.start(1), listed.end(1)))
    names = [item[0][1:-1] for item in items]
    if not items:
        position, added = listed.start(1), f'"{name}"'
    else:
        later = [item for item in items if item[0][1:-1] > name]
        in_front = bool(later) and names == sorted(names)
        beside = later[0] if in_front else items[-1]
        # An item that starts its line gets the new one on a line of its own.
        lead = text[text.rfind("\n", 0, beside.start()) + 1:beside.start()]
        gap = " " if lead.strip() else "\n" + lead
        position = beside.start() if in_front else beside.end()
        added = f'"{name}",{gap}' if in_front else f',{gap}"{name}"'
        names.insert(names.index(beside[0][1:-1]) if in_front else len(names),
                     name)
    edited = text[:position] + added + text[position:]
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

def cmd_check(args):
    target = Target(args.repo)
    problems = target.edited()
    if not target.lock:
        problems = ["no lock.json; run sync"]
    elif not target.lock.get("commit"):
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
    for link, skill in target.links().items():
        if not points_at(link, skill):
            problems.append(f"not linked: {link.relative_to(target.top)}")
    if target.unseen():
        problems.append(target.unseen())
    for problem in problems:
        print(problem)
    if not problems:
        print(f"ok: {len(target.skills)} shared, "
              f"{len(target.local_skills())} local")
    return 1 if problems else 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="helen.py",
                                     description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list", help="list this checkout's skills")
    listing.set_defaults(run=cmd_list)
    adding = commands.add_parser(
        "add", help="list one more skill, remove the old copy, and sync")
    adding.add_argument("skill", help="the name of one of helen's skills")
    adding.set_defaults(run=cmd_add, force=False)
    syncing = commands.add_parser("sync", help="copy the configured skills in")
    syncing.add_argument("--force", action="store_true",
                         help="overwrite edited copies")
    syncing.set_defaults(run=cmd_sync)
    for command in (adding, syncing):
        command.add_argument("--repo", default=".",
                             help="the repository to write to")
        command.add_argument("--update", action="store_true",
                             help="move to the commit `ref` names now")
        command.add_argument("--from", dest="source_dir", metavar="DIR",
                             help="copy from this local helen checkout")
    check = commands.add_parser("check", help="check the copies and links")
    check.add_argument("--repo", default=".", help="the repository to check")
    check.set_defaults(run=cmd_check)
    args = parser.parse_args(argv)
    for name in list(os.environ):
        # A git hook exports these, and they would redirect every git call.
        if name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE",
                    "GIT_COMMON_DIR", "GIT_PREFIX"):
            del os.environ[name]
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
