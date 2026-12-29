#!/usr/bin/env python3
# Written by `helen.py checks sync` from helen, by [checks] in helen's
# config.toml. Change it there: `helen.py check` fails on an edit here.
"""Keep a version and a date at the end of each skill.

  skill_stamps.py [check] [--base REF] [--folder DIR ...]
  skill_stamps.py update [--base REF] [--folder DIR ...]

The last two lines of a SKILL.md are its stamp:

  _Version: 3_
  _Last modified: 2026-12-27_

The stamp is for the whole folder of the skill, so a change to a script beside the SKILL.md
counts. The version goes up by one for each change that lands, and the date is that day on
the computer that ran `update`. With them, somebody who has two copies can see which one is
newer.

`check` fails when a skill has no stamp, when its date is not a real one or is in the future
(tomorrow is allowed, because it can be that day in another time zone already), and when the
skill differs from the base but its version is not higher.

`update` corrects all of these. It can run again: it adds one to the version at the base, and
sets the date of a skill that changed to today. A skill without a stamp gets version 1, and
the day of the last commit that changed it.

The base is the commit where the branch left --base, which is `origin/HEAD` without the
option. Many clones do not have that name, so give the branch that your work goes to. In a
pull request on GitHub Actions the base is the branch that the pull request goes to, whatever
--base says; the checkout needs `fetch-depth: 0`. Both commands stop when there is no base.

It reads each SKILL.md below `.agents/skills`, or below each --folder, that git does not
ignore. It does not read one behind a link, because that is a copy or has its own place.
A --folder that does not exist is wrong use, because a check of nothing would pass.

Exit status: 0 when each skill is right, 1 when one is not, 2 on wrong use.
"""
import argparse
import datetime
import os
import pathlib
import re
import subprocess
import sys

STAMP = re.compile(r"\n+_Version: (\d+)_\n_Last modified: (\d{4}-\d\d-\d\d)_\s*\Z")
# The date without a version, as it was in some repositories before.
DATE = re.compile(r"\n+_Last modified: (\d{4}-\d\d-\d\d)_\s*\Z")
FILE = "SKILL.md"


def git(repo, *args, text=True):
    """What git prints, or None when it fails."""
    result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=text,
                            errors="surrogateescape" if text else None)
    return result.stdout if result.returncode == 0 else None


def split_stamp(text):
    """(the text without its stamp, version, day). 0 and "" stand for what is not there."""
    stamp = STAMP.search(text)
    if stamp:
        return text[:stamp.start()], int(stamp[1]), stamp[2]
    date = DATE.search(text)
    if date:
        return text[:date.start()], 0, date[1]
    return text.rstrip(), 0, ""


class Skill:
    """The files of one skill, at the base or in the checkout: {name: bytes}."""

    def __init__(self, folder, files):
        self.folder, self.files = folder, dict(files)
        text = self.files.pop(FILE).decode(errors="replace")
        self.text, self.version, self.day = split_stamp(text)

    def content(self):
        return self.text, self.files


def by_skill(names):
    """{folder of a skill: [the files in it]}. `names` are paths in the repository."""
    folders = {name.removesuffix("/" + FILE) for name in names if name.endswith("/" + FILE)}
    found = {folder: [] for folder in folders}
    for name in names:
        for parent in map(str, pathlib.PurePosixPath(name).parents):
            if parent in found:
                found[parent].append(name)
                break
    return found


def skills_here(repo, folders):
    names = git(repo, "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--",
                *folders)
    if names is None:
        # Without a list of files there is nothing to check, and that would pass.
        sys.exit(f"skill_stamps: git cannot list the files in {', '.join(folders)}")
    skills = {}
    for folder, files in by_skill(sorted(set(names.split("\0")) - {""})).items():
        contents = {}
        for name in files:
            path = repo / name
            if path.is_symlink():
                contents[name[len(folder) + 1:]] = os.readlink(path).encode()
            elif path.is_file():
                contents[name[len(folder) + 1:]] = path.read_bytes()
        if FILE in contents:
            skills[folder] = Skill(folder, contents)
    return skills


def skills_at(repo, commit, folders):
    """{name of a skill: Skill}, because a skill that moved is still the same one."""
    names = git(repo, "ls-tree", "-rz", "--name-only", commit, "--", *folders)
    return {pathlib.PurePosixPath(folder).name: Skill(folder, {
        name[len(folder) + 1:]: git(repo, "show", f"{commit}:{name}", text=False) or b""
        for name in files})
        for folder, files in by_skill((names or "").split("\0")).items()}


def find_base(repo, wanted):
    """The commit to compare with. It stops when there is none, because a check that
    compares nothing would pass."""
    head = (git(repo, "rev-parse", "HEAD") or "").strip()
    pull_request = os.environ.get("GITHUB_EVENT_NAME") == "pull_request"
    if pull_request and head == os.environ.get("GITHUB_SHA"):
        # GitHub's own merge commit, whose first parent is the other branch.
        parents = (git(repo, "rev-list", "--parents", "-n", "1", "HEAD") or "").split()
        if len(parents) == 3:
            return parents[1]
    name = wanted or "origin/HEAD"
    base = git(repo, "merge-base", "HEAD", name)
    if base is None:
        sys.exit(f"skill_stamps: there is no branch {name} here that has a commit in common "
                 "with this one. " + (
                     "Set `fetch-depth: 0` for actions/checkout" if pull_request else
                     "Fetch it, or name another one with --base"))
    return base.strip()


def today():
    return datetime.date.today()


def problem(skill, before):
    """What is wrong with the stamp of a skill, or None. `before` is the skill at the base."""
    if not skill.version or not skill.day:
        return "has no version and date at its end"
    try:
        day = datetime.date.fromisoformat(skill.day)
    except ValueError:
        return f"has a date that does not exist: {skill.day}"
    if day > today() + datetime.timedelta(days=1):
        return f"has a date in the future: {skill.day}"
    if before and skill.version < before.version:
        return f"went back from version {before.version} to {skill.version}"
    if before and skill.content() != before.content():
        if skill.version == before.version:
            return f"changed, and still has version {skill.version}"
        if skill.day < before.day:
            return f"changed, and its date went back from {before.day} to {skill.day}"
    return None


def corrected(repo, skill, before):
    """(version, day) for a skill that has a problem or that changed."""
    if before is None or skill.content() != before.content():
        version = max(skill.version, before.version + 1 if before else 1)
        return version, today().isoformat()
    day = skill.day or git(repo, "log", "-1", "--date=format-local:%Y-%m-%d",
                           "--format=%cd", "--", skill.folder)
    try:
        day = datetime.date.fromisoformat((day or "").strip())
    except ValueError:
        day = today()
    if day > today() + datetime.timedelta(days=1):
        day = today()
    return max(skill.version, before.version if before else 0, 1), day.isoformat()


def write_stamp(repo, skill, version, day):
    (repo / skill.folder / FILE).write_text(
        f"{skill.text}\n\n_Version: {version}_\n_Last modified: {day}_\n", encoding="utf-8")


def run(repo, update=False, wanted=None, folders=(".agents/skills",)):
    base = find_base(repo, wanted)
    before = skills_at(repo, base, folders)
    bad = 0
    for folder, skill in sorted(skills_here(repo, folders).items()):
        old = before.get(pathlib.PurePosixPath(folder).name)
        found = problem(skill, old)
        if update:
            if not found and old and skill.content() == old.content():
                continue
            version, day = corrected(repo, skill, old)
            if (version, day) != (skill.version, skill.day):
                write_stamp(repo, skill, version, day)
                print(f"{folder}: version {version}, {day}")
        elif found:
            print(f"{folder}/{FILE}: {found}")
            bad += 1
    return bad


def main():
    parser = argparse.ArgumentParser(prog="skill_stamps.py",
                                     description=__doc__.split("\n\n")[0])
    parser.add_argument("command", nargs="?", choices=("check", "update"), default="check")
    parser.add_argument("--base", metavar="REF",
                        help="the branch to compare with (default: origin/HEAD)")
    parser.add_argument("--folder", action="append", metavar="DIR",
                        help="where the skills are (default: .agents/skills)")
    args = parser.parse_args()
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
                 "GIT_PREFIX"):
        # A git hook exports these, and they would redirect every git call.
        os.environ.pop(name, None)
    top = git(pathlib.Path(__file__).resolve().parent, "rev-parse", "--show-toplevel")
    if top is None:
        sys.exit("skill_stamps: this file is not in a git repository")
    repo = pathlib.Path(top.strip())
    missing = [folder for folder in args.folder or () if not (repo / folder).is_dir()]
    if missing:
        parser.error(f"there is no folder {', '.join(missing)} in {repo}")
    bad = run(repo, args.command == "update", args.base,
              args.folder or [".agents/skills"])
    if bad:
        print("Run skill_stamps.py update with the same options")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
